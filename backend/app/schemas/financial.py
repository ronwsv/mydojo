from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.timezone import today_sp
from app.models.financial import BillingType, ExpenseCategory, InvoiceStatus, InvoiceType
from app.schemas import TEXT_LINE_MAX, TEXT_PARAGRAPH_MAX, sanitize_text


# ---------------------------------------------------------------------------
# Invoice
# ---------------------------------------------------------------------------

class InvoiceCreate(BaseModel):
    student_id: Optional[int] = None
    amount: float
    description: Optional[str] = Field(default=None, max_length=TEXT_LINE_MAX)
    invoice_type: InvoiceType = InvoiceType.MANUAL
    billing_type: BillingType = BillingType.PIX
    due_date: date
    reference_month: Optional[str] = None  # Formato: "YYYY-MM"
    # Política de cobrança (opcional). Quando None, o backend copia de
    # Student.default_* na hora da criação. Permite override por fatura
    # no modal Nova cobrança sem mexer no cadastro do aluno.
    discount_rate: Optional[float] = Field(default=None, ge=0, le=100)
    discount_days: Optional[int] = Field(default=None, ge=0, le=365)
    fine_rate: Optional[float] = Field(default=None, ge=0, le=100)
    interest_rate: Optional[float] = Field(default=None, ge=0, le=100)

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("Valor deve ser maior que zero.")
        return round(v, 2)

    @field_validator("description")
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)

    @field_validator("reference_month")
    @classmethod
    def validate_reference_month(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        try:
            datetime.strptime(v, "%Y-%m")
        except ValueError:
            raise ValueError("reference_month deve estar no formato YYYY-MM (ex: 2024-10).")
        return v

    @field_validator("due_date")
    @classmethod
    def validate_due_date(cls, v: date) -> date:
        # Permite até 90 dias no passado para cobranças retroativas (ex: mês anterior)
        from datetime import timedelta
        if v < today_sp() - timedelta(days=90):
            raise ValueError("A data de vencimento não pode ser anterior a 90 dias atrás.")
        return v


class InvoiceUpdate(BaseModel):
    """Atualização parcial de fatura. Só `due_date` por ora — escopo apertado
    pra evitar acoplar a UI a mudanças arriscadas (valor, tipo). Use o endpoint
    PATCH /invoices/{id}. Cobranças já enviadas ao Asaas não são editáveis
    aqui — cancele e crie outra com a data correta."""
    due_date: date

    @field_validator("due_date")
    @classmethod
    def validate_due_date(cls, v: date) -> date:
        # Mesma regra do POST /invoices: até 90 dias no passado.
        from datetime import timedelta
        if v < today_sp() - timedelta(days=90):
            raise ValueError("A data de vencimento não pode ser anterior a 90 dias atrás.")
        return v


class BulkInvoiceCreate(InvoiceCreate):
    """Cria N mensalidades consecutivas a partir de um payload base.

    - O `due_date`/`reference_month` informados são da 1ª cobrança; as demais
      incrementam mês a mês mantendo o dia (clipa pro último dia se o mês alvo
      não tiver o dia original).
    - Dedup via UniqueConstraint(student_id, reference_month, invoice_type)
      pula meses já existentes em vez de falhar tudo.
    - `repeat_months=1` cria só a primeira (mesma semântica do POST /invoices/).
    """
    repeat_months: int = Field(default=1, ge=1, le=24)


class InvoiceMarkPaid(BaseModel):
    paid_amount: Optional[float] = None   # Se diferente do valor original
    paid_at: Optional[datetime] = None    # Se diferente do momento atual

    @field_validator("paid_amount")
    @classmethod
    def validate_paid_amount(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and v <= 0:
            raise ValueError("Valor pago deve ser maior que zero.")
        return v


class InvoiceRead(BaseModel):
    id: int
    tenant_id: int
    student_id: Optional[int]
    # Resolvido server-side via JOIN com Student.full_name. None pra entradas
    # avulsas (student_id NULL); o frontend exibe "Entrada avulsa" nesse caso.
    student_name: Optional[str] = None
    amount: float
    description: Optional[str]
    invoice_type: InvoiceType
    billing_type: BillingType
    due_date: date
    paid_at: Optional[datetime]
    # Líquido recebido (após taxa do gateway). Asaas: netValue.
    paid_amount: Optional[float]
    # Bruto cobrado ao cliente. Asaas: value. Diferença vs paid_amount =
    # custo da plataforma. Null pra cobranças manuais/legadas.
    gross_amount: Optional[float] = None
    reference_month: Optional[str]
    status: InvoiceStatus
    asaas_payment_id: Optional[str]
    asaas_invoice_url: Optional[str]
    asaas_pix_qrcode: Optional[str]
    asaas_pix_copy_paste: Optional[str]
    # Cancelamento / lifecycle
    cancelled_at: Optional[datetime] = None
    cancel_reason_category: Optional[str] = None
    cancel_reason: Optional[str] = None
    asaas_cancel_attempts: int = 0
    asaas_last_error: Optional[str] = None
    # Política de cobrança snapshot (ver Invoice no models). Permite UI calcular
    # resumo de "valor bruto vs líquido com desconto" sem ler o Student.
    discount_rate: Optional[float] = None
    discount_days: Optional[int] = None
    fine_rate: Optional[float] = None
    interest_rate: Optional[float] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class InvoiceList(BaseModel):
    """Versão resumida para listagens."""
    id: int
    student_id: Optional[int]
    # Resolvido server-side via JOIN com Student.full_name. None pra entradas
    # avulsas (student_id NULL); o frontend exibe "Entrada avulsa" nesse caso.
    student_name: Optional[str] = None
    amount: float
    paid_amount: Optional[float]
    gross_amount: Optional[float] = None
    due_date: date
    paid_at: Optional[datetime]
    status: InvoiceStatus
    billing_type: BillingType
    invoice_type: InvoiceType
    reference_month: Optional[str]
    asaas_invoice_url: Optional[str]
    # Política de cobrança — só usado pra render do indicador "↓ R$ X antecipado"
    # na lista. Veja InvoiceRead pra documentação completa.
    discount_rate: Optional[float] = None
    discount_days: Optional[int] = None
    fine_rate: Optional[float] = None
    interest_rate: Optional[float] = None

    model_config = {"from_attributes": True}


class BulkInvoiceResult(BaseModel):
    """Resultado de um POST /invoices/bulk-monthly.

    - `created`: faturas criadas com sucesso (mês a mês).
    - `skipped`: lista de `reference_month` que já existiam (formato "YYYY-MM").
    - `errors`: mensagens de erro inesperado por mês (formato "YYYY-MM: motivo").
    """
    created: list[InvoiceRead]
    skipped: list[str]
    errors: list[str]


# ---------------------------------------------------------------------------
# Stats financeiro (dashboard)
# ---------------------------------------------------------------------------

class FinancialStats(BaseModel):
    month: str                   # "YYYY-MM"
    total_invoiced: float        # Soma de todas as faturas do mês
    total_received: float        # Soma das pagas
    total_pending: float         # Soma das pendentes
    total_overdue: float         # Soma das vencidas
    invoices_count: int
    paid_count: int
    pending_count: int
    overdue_count: int


class DefaulterItem(BaseModel):
    student_id: int
    student_name: str
    invoice_id: int
    amount: float
    due_date: date
    days_overdue: int


# ---------------------------------------------------------------------------
# Geração automática de mensalidades
# ---------------------------------------------------------------------------

class GenerateMonthlyRequest(BaseModel):
    reference_month: str         # "YYYY-MM"
    billing_type: BillingType = BillingType.PIX
    due_day: Optional[int] = None  # Sobrescreve o billing_day do aluno
    send_to_asaas: bool = False   # Se True, envia cada cobrança criada ao Asaas automaticamente

    @field_validator("reference_month")
    @classmethod
    def validate_reference_month(cls, v: str) -> str:
        try:
            datetime.strptime(v, "%Y-%m")
        except ValueError:
            raise ValueError("reference_month deve estar no formato YYYY-MM (ex: 2024-10).")
        return v

    @field_validator("due_day")
    @classmethod
    def validate_due_day(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and not 1 <= v <= 28:
            raise ValueError("Dia de vencimento deve estar entre 1 e 28.")
        return v


class AsaasFailure(BaseModel):
    """Detalha por que uma fatura não foi enviada ao Asaas — surfaça pro
    operador saber qual aluno corrigir (CPF ausente, sem endereço, etc.)
    antes do próximo batch."""
    invoice_id: int
    student_id: Optional[int] = None
    student_name: str
    reason: str             # Curto, mostrável: "Sem CPF cadastrado"


class GenerateMonthlyResult(BaseModel):
    reference_month: str
    created: int            # Faturas criadas
    skipped: int            # Ignoradas (já existiam)
    errors: int             # Falhas (aluno sem valor configurado, etc.)
    invoice_ids: list[int]
    asaas_sent: int = 0     # Cobranças enviadas ao Asaas com sucesso
    asaas_errors: int = 0   # Falhas no envio ao Asaas
    asaas_failures: list[AsaasFailure] = []  # Detalhe por fatura (qual aluno e por quê)


# ---------------------------------------------------------------------------
# Webhook Asaas
# ---------------------------------------------------------------------------

class AsaasWebhookPayload(BaseModel):
    """
    Payload recebido pelo Asaas via POST no endpoint de webhook.
    Documentação: https://docs.asaas.com/reference/webhook
    """
    event: str                    # Ex: "PAYMENT_RECEIVED", "PAYMENT_OVERDUE"
    payment: Optional[dict] = None

    model_config = {"extra": "allow"}  # Asaas envia campos extras — não rejeitar


# ---------------------------------------------------------------------------
# Expense
# ---------------------------------------------------------------------------

class ExpenseCreate(BaseModel):
    description: str = Field(..., max_length=TEXT_LINE_MAX)
    amount: float
    category: ExpenseCategory = ExpenseCategory.OTHER
    expense_date: date
    notes: Optional[str] = Field(default=None, max_length=TEXT_PARAGRAPH_MAX)
    status: Literal["pending", "paid"] = "paid"

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("Valor deve ser maior que zero.")
        return round(v, 2)

    @field_validator("description")
    @classmethod
    def validate_description(cls, v: str) -> str:
        v = sanitize_text(v).strip()
        if not v:
            raise ValueError("Descrição não pode estar vazia.")
        return v

    @field_validator("notes")
    @classmethod
    def _strip_notes_html(cls, v):
        return sanitize_text(v)


class ExpenseUpdate(BaseModel):
    description: Optional[str] = Field(default=None, max_length=TEXT_LINE_MAX)
    amount: Optional[float] = None
    category: Optional[ExpenseCategory] = None
    expense_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=TEXT_PARAGRAPH_MAX)
    status: Optional[Literal["pending", "paid"]] = None

    @field_validator("description", "notes")
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)


class ExpenseRead(BaseModel):
    id: int
    tenant_id: int
    description: str
    amount: float
    category: ExpenseCategory
    expense_date: date
    notes: Optional[str]
    status: str = "paid"
    paid_at: Optional[datetime] = None
    recurring_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ExpensePay(BaseModel):
    paid_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Despesa recorrente + fluxo de caixa projetado
# ---------------------------------------------------------------------------

class RecurringExpenseCreate(BaseModel):
    description: str = Field(..., max_length=TEXT_LINE_MAX)
    amount: float
    category: ExpenseCategory = ExpenseCategory.OTHER
    day_of_month: int = Field(default=1, ge=1, le=31)
    start_date: date
    end_date: Optional[date] = None

    @field_validator("amount")
    @classmethod
    def _amount_positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("Valor deve ser maior que zero.")
        return round(v, 2)

    @field_validator("description")
    @classmethod
    def _clean_description(cls, v: str) -> str:
        v = sanitize_text(v).strip()
        if not v:
            raise ValueError("Descrição não pode ser vazia.")
        return v

    @model_validator(mode="after")
    def _end_after_start(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("Fim não pode ser anterior ao início.")
        return self


class RecurringExpenseUpdate(BaseModel):
    description: Optional[str] = Field(default=None, max_length=TEXT_LINE_MAX)
    amount: Optional[float] = Field(default=None, gt=0)
    category: Optional[ExpenseCategory] = None
    day_of_month: Optional[int] = Field(default=None, ge=1, le=31)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    is_active: Optional[bool] = None

    @field_validator("description")
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)


class RecurringExpenseRead(BaseModel):
    id: int
    description: str
    amount: float
    category: ExpenseCategory
    day_of_month: int
    start_date: date
    end_date: Optional[date]
    is_active: bool

    model_config = {"from_attributes": True}


class CashFlowMonth(BaseModel):
    month: str                  # "YYYY-MM"
    is_future: bool             # mês posterior ao atual (100% previsão)
    income_realized: float      # faturas PAID por paid_at
    income_expected: float      # faturas PENDING por due_date
    income_overdue: float       # faturas OVERDUE por due_date
    expense_realized: float     # despesas pagas
    expense_expected: float     # despesas pendentes + recorrentes ainda não lançadas
    balance: float              # (realizado + previsto + vencido) entradas - saídas
    cumulative_balance: float   # saldo acumulado desde o 1º mês da janela


class CashFlow(BaseModel):
    months: list[CashFlowMonth]


# ---------------------------------------------------------------------------
# Relatório financeiro (Entradas e Saídas)
# ---------------------------------------------------------------------------

class IncomeItem(BaseModel):
    id: int
    student_name: str
    description: Optional[str]
    amount: float
    paid_amount: Optional[float]
    paid_at: Optional[datetime]
    reference_month: Optional[str]
    billing_type: str
    status: str


class FinancialReportSummary(BaseModel):
    total_income: float
    total_expenses: float
    balance: float


class FinancialReport(BaseModel):
    period_start: date
    period_end: date
    income: list[IncomeItem]
    expenses: list[ExpenseRead]
    summary: FinancialReportSummary
