from datetime import date, datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


class BillingType(str, Enum):
    PIX = "PIX"
    BOLETO = "BOLETO"
    CREDIT_CARD = "CREDIT_CARD"
    MANUAL = "MANUAL"       # Registrado manualmente, sem gateway
    PRO_BONO = "PRO_BONO"   # Aula gratuita / isenção — não vai pro Asaas,
                            # nasce já como PAID com paid_amount=0.


class InvoiceStatus(str, Enum):
    PENDING = "pending"               # Aguardando pagamento
    PAID = "paid"                     # Pago
    OVERDUE = "overdue"               # Vencido sem pagamento
    PENDING_CANCEL = "pending_cancel" # Cancelada localmente, aguardando confirmação Asaas
    CANCELLED = "cancelled"           # Cancelado


class InvoiceType(str, Enum):
    MONTHLY = "monthly"   # Mensalidade recorrente
    PACKAGE = "package"   # Pacote de aulas
    SINGLE = "single"     # Aula avulsa
    MANUAL = "manual"     # Cobrança manual avulsa


class Invoice(SQLModel, table=True):
    """
    Cobrança gerada para um aluno.

    Pode ser criada manualmente ou via geração automática mensal.
    Integra com Asaas para PIX/boleto — campos asaas_* preenchidos após envio.
    Isolamento multi-tenant garantido por tenant_id em todas as queries.

    Restrição: um aluno só pode ter uma mensalidade VIVA por mês — múltiplas
    canceladas são permitidas, pra que o professor possa cancelar e recriar.
    A unicidade (uma MENSALIDADE viva por aluno/mês; avulsas, aulas avulsas
    e pacotes podem se repetir no mês) é via partial unique index do Postgres
    criado em
    `database.py::_pg_migrate_invoice_dedup_ignore_cancelled`
    (`WHERE status != 'CANCELLED'`), não via UniqueConstraint do SQLModel.
    """

    __tablename__ = "invoices"

    id: Optional[int] = Field(default=None, primary_key=True)

    # Multi-tenant + vínculos
    tenant_id: int = Field(foreign_key="tenants.id", index=True)
    student_id: int = Field(foreign_key="students.id", index=True)

    # Dados da cobrança
    amount: float
    description: Optional[str] = None
    invoice_type: InvoiceType = Field(default=InvoiceType.MONTHLY)
    billing_type: BillingType = Field(default=BillingType.PIX)

    # Datas
    due_date: date
    paid_at: Optional[datetime] = None
    # Valor LÍQUIDO recebido (após taxa do gateway). Para Asaas vem do
    # campo `netValue` do webhook/GET payment. Em pagamentos manuais
    # (BillingType.MANUAL), o operador preenche o valor real recebido.
    # Para PRO_BONO nasce 0.
    paid_amount: Optional[float] = None
    # Valor BRUTO cobrado ao cliente (antes de taxa). Para Asaas vem do
    # campo `value` do webhook. Diferença vs paid_amount = taxa da
    # plataforma de pagamento. Útil pra reconciliação contábil e
    # relatórios de custo. Null pra cobrança manual e pra faturas antigas.
    gross_amount: Optional[float] = None

    # Referência para mensalidades — formato: "YYYY-MM", ex: "2024-10"
    reference_month: Optional[str] = Field(default=None, index=True)

    # Status
    status: InvoiceStatus = Field(default=InvoiceStatus.PENDING, index=True)

    # Integração Asaas (preenchidos após `send_to_asaas`)
    asaas_payment_id: Optional[str] = Field(default=None, unique=True)
    asaas_invoice_url: Optional[str] = None    # Link do boleto/fatura
    asaas_pix_qrcode: Optional[str] = None     # QR Code PIX (base64)
    asaas_pix_copy_paste: Optional[str] = None  # Código PIX copia-e-cola

    # Cancelamento (auditoria + retry Asaas)
    cancelled_at: Optional[datetime] = None
    cancel_reason_category: Optional[str] = Field(default=None, index=True)
    cancel_reason: Optional[str] = None
    asaas_cancel_attempts: int = Field(default=0)
    asaas_last_error: Optional[str] = None

    # Política de cobrança snapshot — gravada na fatura pra UI/notificação
    # poderem mostrar o resumo sem ler o Student de novo (e blindar contra
    # mudança futura da política do aluno). Resolvida no momento da criação:
    # se o caller passar None, copia do Student.default_*.
    discount_rate: Optional[float] = None       # % desconto antecipado (0-100)
    discount_days: Optional[int] = None         # dias antes do venc. (0 = só no dia)
    fine_rate: Optional[float] = None           # % multa de atraso
    interest_rate: Optional[float] = None       # % juros ao mês de atraso

    # Controle
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class ExpenseCategory(str, Enum):
    RENT       = "rent"        # Aluguel
    UTILITIES  = "utilities"   # Água / Luz / Internet
    SALARY     = "salary"      # Salários / Honorários
    PRO_LABORE = "pro_labore"  # Pró-labore dos sócios
    TEACHER_PAYMENT = "teacher_payment"  # Pagamento de professores
    MATERIAL   = "material"    # Material didático
    MARKETING  = "marketing"   # Marketing / Publicidade
    TAX        = "tax"         # Impostos / Taxas
    OTHER      = "other"       # Outros


class CostType(str, Enum):
    FIXED    = "fixed"    # Custo fixo (aluguel, salário, internet)
    VARIABLE = "variable" # Custo variável (material, marketing, outros)


def default_cost_type(category: ExpenseCategory) -> CostType:
    """Heurística: categorias estruturais são fixas; as demais são variáveis."""
    fixed_categories = {ExpenseCategory.RENT, ExpenseCategory.UTILITIES, ExpenseCategory.SALARY,
                        ExpenseCategory.PRO_LABORE, ExpenseCategory.TEACHER_PAYMENT}
    return CostType.FIXED if category in fixed_categories else CostType.VARIABLE


class ExpenseStatus(str, Enum):
    PENDING = "pending"  # A pagar (previsão)
    PAID    = "paid"     # Paga (realizada)


class Expense(SQLModel, table=True):
    """Despesa operacional do tenant."""

    __tablename__ = "expenses"

    id:          Optional[int] = Field(default=None, primary_key=True)
    tenant_id:   int           = Field(foreign_key="tenants.id", index=True)

    description: str
    amount:      float
    category:    ExpenseCategory = Field(default=ExpenseCategory.OTHER)
    cost_type:   Optional[CostType] = Field(default=None)  # preenchido server-side se omitido
    expense_date: date           = Field(index=True)
    notes:       Optional[str]   = None
    # String simples (não enum PG). Linhas antigas migram como 'paid' (DEFAULT da coluna).
    status:      str             = Field(default=ExpenseStatus.PAID.value, index=True)
    paid_at:     Optional[datetime] = None
    # Preenchido quando a despesa foi lançada a partir de uma RecurringExpense.
    recurring_id: Optional[int]  = Field(default=None, foreign_key="recurring_expenses.id", index=True)

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class RecurringExpense(SQLModel, table=True):
    """Despesa que se repete todo mês. A projeção é calculada na hora (sem gerar linhas)."""

    __tablename__ = "recurring_expenses"

    id:          Optional[int] = Field(default=None, primary_key=True)
    tenant_id:   int           = Field(foreign_key="tenants.id", index=True)

    description: str
    amount:      float
    category:    ExpenseCategory = Field(default=ExpenseCategory.OTHER)
    cost_type:   Optional[CostType] = Field(default=None)
    day_of_month: int          = Field(default=1)  # 1-31; clipado ao último dia do mês
    start_date:  date
    end_date:    Optional[date] = None
    is_active:   bool          = Field(default=True)

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class WebhookLog(SQLModel, table=True):
    """Log imutável de cada webhook recebido (do Asaas, hoje).

    Permite diagnosticar problemas — quando um evento chega mas a fatura
    não atualiza (state machine bloqueia, payment_id desconhecido, etc),
    o log mostra o payload bruto pra investigação. Também serve como
    confirmação que o webhook está recebendo eventos (vs. silenciosamente
    falhando antes de chegar no backend).

    Retenção: por enquanto sem expiração — volume baixo (~poucos por dia
    por tenant). Se virar problema, adicionar cron de delete > 90 dias.
    """

    __tablename__ = "webhook_logs"

    id: Optional[int] = Field(default=None, primary_key=True)
    # Pode ser None quando o token do webhook não casa com nenhum tenant
    # (chamada lixo, scan, ou token revogado) — ainda guardamos pra audit.
    tenant_id: Optional[int] = Field(default=None, foreign_key="tenants.id", index=True)

    source: str = Field(default="asaas", index=True)  # "asaas", "platform_asaas", futuro
    event: Optional[str] = Field(default=None, index=True)  # "PAYMENT_RECEIVED", etc.

    # Resultado do processamento — preenchido após o handler rodar.
    processed: bool = Field(default=False, index=True)
    # "ok" | "transition_blocked" | "payment_unknown" | "token_invalid" | "error"
    outcome: Optional[str] = None
    error_detail: Optional[str] = None

    # Vínculos opcionais com a fatura impactada (quando identificável).
    invoice_id: Optional[int] = Field(default=None, foreign_key="invoices.id", index=True)
    asaas_payment_id: Optional[str] = Field(default=None, index=True)

    payload_json: str  # body bruto serializado pra inspeção

    received_at: datetime = Field(default_factory=datetime.utcnow, index=True)
