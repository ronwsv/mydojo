"""
Serviço financeiro — lógica de negócio desacoplada do router.

Responsabilidades:
  - Queries de stats, relatório, inadimplentes
  - Transições de status de faturas (pagar, cancelar, vencer)
  - Sincronização de status overdue
  - State machine do webhook Asaas (pura, sem FastAPI)
  - Criação de faturas com validação de duplicata
"""

import logging
from calendar import monthrange
from datetime import date, datetime, time
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from app.core.timezone import combine_sp_to_utc, today_sp
from app.models.financial import (
    BillingType,
    Expense,
    Invoice,
    InvoiceStatus,
    InvoiceType,
)
from app.models.student import ContractType, Student, StudentStatus
from app.models.tenant import Tenant
from app.schemas.financial import (
    DefaulterItem,
    ExpenseRead,
    FinancialReport,
    FinancialReportSummary,
    FinancialStats,
    GenerateMonthlyResult,
    IncomeItem,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Erros de domínio
# ---------------------------------------------------------------------------

class FinancialError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


# ---------------------------------------------------------------------------
# Helpers de busca
# ---------------------------------------------------------------------------

def get_invoice(invoice_id: int, tenant_id: int, session: Session) -> Invoice:
    invoice = session.exec(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == tenant_id)
    ).first()
    if not invoice:
        raise FinancialError("Fatura não encontrada.", 404)
    return invoice


def get_student_in_tenant(student_id: int, tenant_id: int, session: Session) -> Student:
    student = session.exec(
        select(Student).where(
            Student.id == student_id,
            Student.tenant_id == tenant_id,
            Student.is_active == True,
        )
    ).first()
    if not student:
        raise FinancialError("Aluno não encontrado.", 404)
    return student


def has_other_overdue(student_id: int, exclude_invoice_id: int, session: Session) -> bool:
    count = session.exec(
        select(func.count(Invoice.id)).where(
            Invoice.student_id == student_id,
            Invoice.status == InvoiceStatus.OVERDUE,
            Invoice.id != exclude_invoice_id,
        )
    ).one()
    return count > 0


# ---------------------------------------------------------------------------
# Stats e relatórios
# ---------------------------------------------------------------------------

def get_financial_stats(tenant_id: int, reference_month: Optional[str], session: Session) -> FinancialStats:
    if not reference_month:
        # Mês civil em SP — entre 21h e 00h SP do dia 30/31, `datetime.utcnow()`
        # já passou pra meia-noite UTC e devolvia o mês seguinte. Usar today_sp()
        # mantém o mês operacional certo.
        reference_month = today_sp().strftime("%Y-%m")

    rows = session.exec(
        select(
            Invoice.status,
            func.count(Invoice.id),
            func.coalesce(func.sum(Invoice.amount), 0),
        )
        .where(Invoice.tenant_id == tenant_id, Invoice.reference_month == reference_month)
        .group_by(Invoice.status)
    ).all()

    totals: dict[str, tuple[int, float]] = {}
    for row_status, count, total in rows:
        totals[row_status] = (count, float(total))

    def _get(s: InvoiceStatus) -> tuple[int, float]:
        return totals.get(s, (0, 0.0))

    paid_count, paid_total = _get(InvoiceStatus.PAID)
    pending_count, pending_total = _get(InvoiceStatus.PENDING)
    overdue_count, overdue_total = _get(InvoiceStatus.OVERDUE)
    total_invoiced = paid_total + pending_total + overdue_total

    return FinancialStats(
        month=reference_month,
        total_invoiced=round(total_invoiced, 2),
        total_received=round(paid_total, 2),
        total_pending=round(pending_total, 2),
        total_overdue=round(overdue_total, 2),
        invoices_count=paid_count + pending_count + overdue_count,
        paid_count=paid_count,
        pending_count=pending_count,
        overdue_count=overdue_count,
    )


def get_financial_report(
    tenant_id: int,
    start_date: date,
    end_date: date,
    status_filter: Optional[InvoiceStatus],
    session: Session,
) -> FinancialReport:
    inv_query = (
        select(Invoice, Student.full_name)
        .join(Student, Invoice.student_id == Student.id)
        .where(
            Invoice.tenant_id == tenant_id,
            Invoice.due_date >= start_date,
            Invoice.due_date <= end_date,
        )
        .order_by(Invoice.due_date)
    )
    if status_filter:
        inv_query = inv_query.where(Invoice.status == status_filter)

    income_items = [
        IncomeItem(
            id=inv.id,
            student_name=student_name,
            description=inv.description,
            amount=inv.amount,
            paid_amount=inv.paid_amount,
            paid_at=inv.paid_at,
            reference_month=inv.reference_month,
            billing_type=inv.billing_type,
            status=inv.status,
        )
        for inv, student_name in session.exec(inv_query).all()
    ]

    expenses = session.exec(
        select(Expense).where(
            Expense.tenant_id == tenant_id,
            Expense.expense_date >= start_date,
            Expense.expense_date <= end_date,
        ).order_by(Expense.expense_date)
    ).all()

    paid_rows = session.exec(
        select(Invoice).where(
            Invoice.tenant_id == tenant_id,
            Invoice.due_date >= start_date,
            Invoice.due_date <= end_date,
            Invoice.status == InvoiceStatus.PAID,
        )
    ).all()
    total_income = sum((i.paid_amount or i.amount) for i in paid_rows)
    total_expenses = sum(e.amount for e in expenses)

    return FinancialReport(
        period_start=start_date,
        period_end=end_date,
        income=income_items,
        expenses=expenses,
        summary=FinancialReportSummary(
            total_income=round(total_income, 2),
            total_expenses=round(total_expenses, 2),
            balance=round(total_income - total_expenses, 2),
        ),
    )


# ---------------------------------------------------------------------------
# Inadimplentes e sync de vencidos
# ---------------------------------------------------------------------------

def list_defaulters(
    tenant_id: int, session: Session, skip: int = 0, limit: int = 50,
) -> tuple[list[DefaulterItem], int]:
    today = today_sp()
    base_filter = [Invoice.tenant_id == tenant_id, Invoice.status == InvoiceStatus.OVERDUE]
    total = session.exec(select(func.count(Invoice.id)).where(*base_filter)).one()
    rows = session.exec(
        select(Invoice, Student)
        .join(Student, Invoice.student_id == Student.id)
        .where(*base_filter)
        .order_by(Invoice.due_date)
        .offset(skip).limit(limit)
    ).all()
    items = [
        DefaulterItem(
            student_id=student.id,
            student_name=student.full_name,
            invoice_id=invoice.id,
            amount=invoice.amount,
            due_date=invoice.due_date,
            days_overdue=(today - invoice.due_date).days,
        )
        for invoice, student in rows
    ]
    return items, total


def sync_overdue_invoices(tenant_id: int, session: Session) -> dict:
    today = today_sp()
    now = datetime.utcnow()

    pending_overdue = session.exec(
        select(Invoice).where(
            Invoice.tenant_id == tenant_id,
            Invoice.status == InvoiceStatus.PENDING,
            Invoice.due_date < today,
        )
    ).all()

    updated_invoices = 0
    updated_students: set[int] = set()

    for inv in pending_overdue:
        inv.status = InvoiceStatus.OVERDUE
        inv.updated_at = now
        session.add(inv)
        updated_invoices += 1

        student = session.get(Student, inv.student_id)
        if student and student.status == StudentStatus.ACTIVE and student.id not in updated_students:
            student.status = StudentStatus.DEFAULTER
            student.updated_at = now
            session.add(student)
            updated_students.add(student.id)

    if updated_invoices:
        session.commit()

    return {"updated_invoices": updated_invoices, "updated_students": len(updated_students)}


# ---------------------------------------------------------------------------
# Criação e transições de faturas
# ---------------------------------------------------------------------------

def create_invoice_with_dedup(
    tenant_id: int,
    student_id: Optional[int],
    amount: float,
    description: Optional[str],
    invoice_type: InvoiceType,
    billing_type: BillingType,
    due_date: date,
    reference_month: Optional[str],
    session: Session,
    discount_rate: Optional[float] = None,
    discount_days: Optional[int] = None,
    fine_rate: Optional[float] = None,
    interest_rate: Optional[float] = None,
) -> Invoice:
    student: Optional[Student] = None
    if student_id is not None:
        student = get_student_in_tenant(student_id, tenant_id, session)

    if reference_month and invoice_type == InvoiceType.MONTHLY:
        # Dedup ignora canceladas — cobrança CANCELLED de um mês não deve
        # bloquear o professor de criar outra pro mesmo mês (caso comum:
        # cancelou por engano ou por inadimplência e o aluno voltou).
        existing = session.exec(
            select(Invoice).where(
                Invoice.tenant_id == tenant_id,
                Invoice.student_id == student_id,
                Invoice.reference_month == reference_month,
                Invoice.invoice_type == InvoiceType.MONTHLY,
                Invoice.status != InvoiceStatus.CANCELLED,
            )
        ).first()
        if existing:
            raise FinancialError(
                f"Já existe mensalidade de {reference_month} para este aluno.", 409
            )

    # Fallback pra Student.default_* quando o caller não passou explicitamente.
    # `is None` (não `or`) porque 0 é valor válido pra "sem desconto/multa" e
    # significa "professor explicitamente zerou" — não devemos sobrescrever com
    # o default do aluno.
    if discount_rate is None and student is not None:
        discount_rate = student.default_discount_rate
    if discount_days is None and student is not None:
        discount_days = student.default_discount_days
    if fine_rate is None and student is not None:
        fine_rate = student.default_fine_rate
    if interest_rate is None and student is not None:
        interest_rate = student.default_interest_rate

    invoice = Invoice(
        tenant_id=tenant_id,
        student_id=student_id,
        amount=amount,
        description=description,
        invoice_type=invoice_type,
        billing_type=billing_type,
        due_date=due_date,
        reference_month=reference_month,
        discount_rate=discount_rate,
        discount_days=discount_days,
        fine_rate=fine_rate,
        interest_rate=interest_rate,
    )
    # Pró bono = isenção: nasce já como paga com paid_amount=0. Não vai pro
    # Asaas, não pode atrasar, não conta como receita recebida. Aparece na
    # aba Pago como registro histórico de aula gratuita.
    if billing_type == BillingType.PRO_BONO:
        invoice.status = InvoiceStatus.PAID
        invoice.paid_amount = 0.0
        invoice.paid_at = datetime.utcnow()
    session.add(invoice)
    try:
        session.commit()
    except IntegrityError:
        # Corrida com outro request (ex.: duplo clique) que criou a mesma
        # mensalidade entre o SELECT de dedup e o INSERT — o índice único
        # barra; devolve o mesmo 409 do dedup em vez de 500.
        session.rollback()
        raise FinancialError(
            f"Já existe mensalidade de {reference_month} para este aluno.", 409
        )
    session.refresh(invoice)
    return invoice


def add_months_clip(d: date, n: int) -> date:
    """`d + n meses` mantendo o dia, clipando pro último dia do mês alvo.

    Ex: add_months_clip(2026-01-31, 1) → 2026-02-28. Usado na geração em lote
    de mensalidades pra manter o `billing_day` quando o mês alvo é mais curto.
    """
    total = d.month - 1 + n
    new_year = d.year + total // 12
    new_month = total % 12 + 1
    _, last_day = monthrange(new_year, new_month)
    return date(new_year, new_month, min(d.day, last_day))


def create_bulk_monthly_invoices(
    tenant_id: int,
    student_id: Optional[int],
    amount: float,
    description: Optional[str],
    invoice_type: InvoiceType,
    billing_type: BillingType,
    due_date: date,
    reference_month: Optional[str],
    repeat_months: int,
    session: Session,
    discount_rate: Optional[float] = None,
    discount_days: Optional[int] = None,
    fine_rate: Optional[float] = None,
    interest_rate: Optional[float] = None,
) -> tuple[list[Invoice], list[str], list[str]]:
    """Cria N cobranças mês a mês a partir do payload base.

    Mês i (0-indexed): `due_date_i = add_months_clip(due_date, i)`,
    `reference_month_i = "YYYY-MM" derivado de due_date_i`.
    Dedup por aluno+mês+tipo (UniqueConstraint) é absorvida — meses já existentes
    entram em `skipped` em vez de falhar tudo. Retorna (created, skipped, errors).
    """
    created: list[Invoice] = []
    skipped: list[str] = []
    errors: list[str] = []

    for i in range(repeat_months):
        due_i = add_months_clip(due_date, i)
        # Se o caller passou reference_month explícito, deriva os subsequentes
        # do due_date_i (mês/ano do vencimento). Mantém consistência com o
        # padrão de generate_monthly_invoices_local que usa o ano-mês do venc.
        ref_i = f"{due_i.year:04d}-{due_i.month:02d}" if reference_month else None
        try:
            inv = create_invoice_with_dedup(
                tenant_id=tenant_id,
                student_id=student_id,
                amount=amount,
                description=description,
                invoice_type=invoice_type,
                billing_type=billing_type,
                due_date=due_i,
                reference_month=ref_i,
                session=session,
                discount_rate=discount_rate,
                discount_days=discount_days,
                fine_rate=fine_rate,
                interest_rate=interest_rate,
            )
            created.append(inv)
        except FinancialError as exc:
            # 409 = "Já existe mensalidade de YYYY-MM para este aluno" → skip
            if exc.status_code == 409 and ref_i:
                skipped.append(ref_i)
            else:
                tag = ref_i or due_i.isoformat()
                errors.append(f"{tag}: {exc.message}")

    return created, skipped, errors


def mark_invoice_paid(
    invoice_id: int,
    tenant_id: int,
    paid_at: Optional[datetime],
    paid_amount: Optional[float],
    session: Session,
) -> Invoice:
    invoice = get_invoice(invoice_id, tenant_id, session)

    if invoice.status == InvoiceStatus.PAID:
        raise FinancialError("Esta fatura já está paga.")
    if invoice.status == InvoiceStatus.CANCELLED:
        raise FinancialError("Não é possível pagar uma fatura cancelada.")

    now = datetime.utcnow()
    invoice.status = InvoiceStatus.PAID
    invoice.paid_at = paid_at if paid_at is not None else now
    invoice.paid_amount = paid_amount if paid_amount is not None else invoice.amount
    invoice.updated_at = now
    session.add(invoice)
    session.flush()

    student = session.get(Student, invoice.student_id)
    if student and student.status == StudentStatus.DEFAULTER:
        if not has_other_overdue(student.id, invoice.id, session):
            student.status = StudentStatus.ACTIVE
            student.updated_at = now
            session.add(student)

    session.commit()
    session.refresh(invoice)
    return invoice


# ---------------------------------------------------------------------------
# State machine do webhook Asaas (sem FastAPI — testável de forma isolada)
# ---------------------------------------------------------------------------

def resolve_webhook_status(
    current: InvoiceStatus, event: str
) -> tuple[Optional[InvoiceStatus], str]:
    """
    State machine pura do webhook. Retorna (target_status, reason).

    Reasons:
      - "apply"         → aplicar transição para target_status
      - "idempotent"    → invoice já está no estado-alvo (no-op)
      - "invalid"       → transição bloqueada (downgrade suspeito)
      - "unknown_event" → evento que não mapeamos
    """
    # PAYMENT_CONFIRMED = pagamento garantido, ainda não compensado (cartão leva
    # ~30 dias até o RECEIVED; boleto, 1-2 dias). Sem tratar o CONFIRMED, quem
    # pagou no cartão ficava PENDING → OVERDUE e recebia cobrança. Mesmo critério
    # do ASAAS_STATUS_TO_EVENT (CONFIRMED → recebido); o RECEIVED que chega
    # depois cai no idempotente.
    if event in ("PAYMENT_RECEIVED", "PAYMENT_CONFIRMED"):
        if current == InvoiceStatus.PAID:
            return (None, "idempotent")
        if current in (InvoiceStatus.PENDING, InvoiceStatus.OVERDUE):
            return (InvoiceStatus.PAID, "apply")
        # PENDING_CANCEL → PAID: race rara onde o aluno pagou antes da nossa
        # solicitação de cancelamento chegar ao Asaas. Aceita o pagamento
        # (auditoria fica via cancelled_at + paid_at preenchidos).
        if current == InvoiceStatus.PENDING_CANCEL:
            return (InvoiceStatus.PAID, "apply")
        # CANCELLED → PAID seria estranho (Asaas reativando fatura cancelada).
        # Bloqueia por segurança — se for caso real, requer intervenção manual.
        return (None, "invalid")

    if event == "PAYMENT_OVERDUE":
        if current == InvoiceStatus.OVERDUE:
            return (None, "idempotent")
        if current == InvoiceStatus.PENDING:
            return (InvoiceStatus.OVERDUE, "apply")
        # PAID → OVERDUE é o vetor de ataque principal (com token comprometido,
        # atacante poderia "desfazer" pagamentos). CANCELLED → OVERDUE também
        # não faz sentido.
        return (None, "invalid")

    if event in ("PAYMENT_DELETED", "PAYMENT_REFUNDED"):
        if current == InvoiceStatus.CANCELLED:
            return (None, "idempotent")
        # Fatura já paga + cobrança excluída no Asaas = o aluno pagou por fora
        # (PIX direto) e a escola apagou a cobrança p/ ele não pagar de novo.
        # Cancelar aqui sumia com o recebimento (ticket #23). Estorno de
        # verdade continua cancelando. "idempotent" (não "invalid"): é fluxo
        # legítimo, não deve ir pro log como evento de segurança.
        if current == InvoiceStatus.PAID and event == "PAYMENT_DELETED":
            return (None, "idempotent")
        # PENDING_CANCEL → CANCELLED é exatamente a confirmação que esperávamos do Asaas
        # após chamarmos cancel_payment localmente (caminho feliz do retry).
        return (InvoiceStatus.CANCELLED, "apply")

    return (None, "unknown_event")


def apply_webhook_payment(
    invoice: Invoice,
    target: InvoiceStatus,
    payment_data: dict,
    session: Session,
) -> None:
    """Aplica a transição de status vinda do webhook e atualiza o aluno se necessário."""
    now = datetime.utcnow()
    invoice.status = target
    invoice.updated_at = now

    if target == InvoiceStatus.PAID:
        # Asaas separa value (bruto cobrado) e netValue (líquido recebido
        # após taxa). Convenção do projeto:
        #  - paid_amount = LÍQUIDO recebido (o que entra no caixa)
        #  - gross_amount = BRUTO cobrado (pra auditoria/reconciliação)
        # Fallback: netValue ausente (Asaas raríssimo) → usa value.
        # Tudo ausente → usa Invoice.amount (cobertura defensiva).
        gross = payment_data.get("value")
        net = payment_data.get("netValue")
        if net is not None:
            invoice.paid_amount = net
            invoice.gross_amount = gross if gross is not None else net
        elif gross is not None:
            invoice.paid_amount = gross  # sem netValue, melhor esforço
            invoice.gross_amount = gross
        else:
            invoice.paid_amount = invoice.amount
            invoice.gross_amount = invoice.amount
        # paid_at: prefere clientPaymentDate (quando aluno pagou) sobre
        # confirmedDate (quando compensou no banco). Sem nenhum dos dois,
        # usa o now do servidor — caso de webhook sem detalhe de data.
        date_str = payment_data.get("clientPaymentDate") or payment_data.get("paymentDate") or payment_data.get("confirmedDate")
        if date_str:
            from datetime import date as _date
            try:
                d = _date.fromisoformat(date_str)
                # Meio-dia de SP em UTC naive: meia-noite "ingênua" seria lida como UTC
                # (= 21h do dia anterior em SP) e jogaria pagamentos do dia 1º pro mês anterior.
                invoice.paid_at = combine_sp_to_utc(d, time(12, 0)).replace(tzinfo=None)
            except ValueError:
                invoice.paid_at = now
        else:
            invoice.paid_at = now
        session.add(invoice)
        session.flush()

        student = session.get(Student, invoice.student_id)
        if student and student.status == StudentStatus.DEFAULTER:
            if not has_other_overdue(student.id, invoice.id, session):
                student.status = StudentStatus.ACTIVE
                student.updated_at = now
                session.add(student)

    elif target == InvoiceStatus.OVERDUE:
        session.add(invoice)
        student = session.get(Student, invoice.student_id)
        if student and student.status == StudentStatus.ACTIVE:
            student.status = StudentStatus.DEFAULTER
            student.updated_at = now
            session.add(student)

    else:  # CANCELLED
        session.add(invoice)

    session.commit()


def mask_asaas_payload_pii(raw_body: bytes) -> str:
    """Mascara PII conhecida do payload Asaas antes de salvar em webhook_logs.

    Asaas manda no payload o objeto `customer` aninhado com cpfCnpj, email,
    mobilePhone, postalCode, etc. Sem máscara, webhook_logs se transforma
    em base de PII sem TTL — risco LGPD.

    Estratégia: decode → JSON parse → substitui campos conhecidos por
    "***" → re-serializa. Se o parse falhar (corpo malformado), devolve
    o decode raw com replacement chars (não perde diagnóstico).

    Não persiste nada — só transforma. Cap de tamanho fica por conta do
    caller (default 8KB).
    """
    import json
    text = raw_body.decode("utf-8", errors="replace")
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return text
    PII_KEYS = {
        "cpfCnpj", "email", "mobilePhone", "phone",
        "postalCode", "addressNumber", "address", "complement",
        "name",  # nome do aluno também é PII em LGPD
    }
    def _scrub(obj):
        if isinstance(obj, dict):
            return {k: ("***" if k in PII_KEYS and v else _scrub(v)) for k, v in obj.items()}
        if isinstance(obj, list):
            return [_scrub(x) for x in obj]
        return obj
    return json.dumps(_scrub(data), ensure_ascii=False)


# Mapeamento Asaas status (GET /payments/{id}) → evento equivalente do webhook.
# Usado pelo "sync manual" (botão "Forçar sync com Asaas" no detalhe da fatura)
# pra reusar a state machine `resolve_webhook_status` sem duplicar regras.
# Público (sem underscore) — importado de endpoints e worker/tasks.
ASAAS_STATUS_TO_EVENT = {
    "PENDING":            None,                  # sem mudança — fatura local também PENDING
    "RECEIVED":           "PAYMENT_RECEIVED",
    "CONFIRMED":          "PAYMENT_RECEIVED",    # Asaas usa CONFIRMED quando ainda não compensou; tratamos como recebido
    "RECEIVED_IN_CASH":   "PAYMENT_RECEIVED",    # pagamento manual marcado no Asaas
    "OVERDUE":            "PAYMENT_OVERDUE",
    "DELETED":            "PAYMENT_DELETED",
    "REFUNDED":           "PAYMENT_REFUNDED",
    "REFUND_REQUESTED":   None,                  # ainda em processamento — não atualiza
    "REFUND_IN_PROGRESS": None,
    "CHARGEBACK_REQUESTED":          None,
    "CHARGEBACK_DISPUTE":            None,
    "AWAITING_CHARGEBACK_REVERSAL":  None,
    "DUNNING_REQUESTED":  None,
    "DUNNING_RECEIVED":   None,
    "AWAITING_RISK_ANALYSIS":        None,
}


# ---------------------------------------------------------------------------
# Geração de mensalidades (lógica pura — sem chamadas ao Asaas)
# ---------------------------------------------------------------------------

def generate_monthly_invoices_local(
    tenant_id: int,
    reference_month: str,
    billing_type: BillingType,
    due_day: Optional[int],
    session: Session,
) -> tuple[list[int], int, int]:
    """
    Cria faturas mensais localmente. Retorna (created_ids, skipped, errors).
    O envio ao Asaas fica no router (é async e depende do gateway).
    """
    year, month = map(int, reference_month.split("-"))
    _, last_day = monthrange(year, month)

    active_students = session.exec(
        select(Student).where(
            Student.tenant_id == tenant_id,
            Student.is_active == True,
            Student.status == StudentStatus.ACTIVE,
            Student.contract_type == ContractType.MONTHLY,
        )
    ).all()

    if not active_students:
        return [], 0, 0

    student_ids = [s.id for s in active_students]
    # Dedup ignora canceladas — geração mensal não deve pular alunos cuja
    # única fatura daquele mês foi cancelada.
    existing_ids = set(
        session.exec(
            select(Invoice.student_id).where(
                Invoice.tenant_id == tenant_id,
                Invoice.student_id.in_(student_ids),  # type: ignore[attr-defined]
                Invoice.reference_month == reference_month,
                Invoice.invoice_type == InvoiceType.MONTHLY,
                Invoice.status != InvoiceStatus.CANCELLED,
            )
        ).all()
    )

    created_ids: list[int] = []
    skipped = errors = 0

    for student in active_students:
        if student.monthly_value is None:
            errors += 1
            continue
        if student.id in existing_ids:
            skipped += 1
            continue

        day = min(due_day or student.billing_day, last_day)
        invoice = Invoice(
            tenant_id=tenant_id,
            student_id=student.id,
            amount=student.monthly_value,
            description=f"Mensalidade {reference_month} — {student.full_name}",
            invoice_type=InvoiceType.MONTHLY,
            billing_type=billing_type,
            due_date=date(year, month, day),
            reference_month=reference_month,
        )
        session.add(invoice)
        session.flush()
        created_ids.append(invoice.id)

    session.commit()
    return created_ids, skipped, errors


# ---------------------------------------------------------------------------
# Envio em lote pro Asaas — compartilhado entre "Gerar mensalidades"
# e "Enviar pendentes ao Asaas". Mantém o try/except + asaas_failures
# num único lugar.
# ---------------------------------------------------------------------------

async def send_invoices_to_asaas_batch(
    invoice_ids: list[int],
    tenant,
    session: Session,
) -> tuple[int, int, list[dict]]:
    """Tenta enviar cada fatura ao Asaas. Retorna (asaas_sent, asaas_errors,
    asaas_failures). Pula faturas que já têm asaas_payment_id (idempotente).
    Pula alunos sem CPF com motivo claro. asaas_failures é uma lista de dicts
    {invoice_id, student_id, student_name, reason} pronta pra serializar."""
    import asyncio as _asyncio
    from app.models.student import Student
    from app.services.payment_gateway import AsaasError, asaas_for

    asaas_sent = 0
    asaas_errors = 0
    asaas_failures: list[dict] = []
    asaas = asaas_for(tenant)

    for invoice_id in invoice_ids:
        invoice = session.get(Invoice, invoice_id)
        if not invoice:
            continue
        # Idempotente: nunca reenvia o que já foi enviado.
        if invoice.asaas_payment_id:
            continue
        student = session.get(Student, invoice.student_id) if invoice.student_id else None
        if not student:
            continue
        try:
            if not student.asaas_customer_id:
                if not student.cpf or not student.cpf.strip():
                    logger.warning(
                        "Pulando aluno %s (#%d): sem CPF cadastrado.",
                        student.full_name, student.id,
                    )
                    asaas_errors += 1
                    asaas_failures.append({
                        "invoice_id": invoice_id,
                        "student_id": student.id,
                        "student_name": student.full_name,
                        "reason": "Sem CPF cadastrado",
                    })
                    continue
                customer = await asaas.create_customer(
                    name=student.full_name,
                    email=student.email,
                    phone=student.phone,
                    cpf_cnpj=student.cpf,
                )
                student.asaas_customer_id = customer["id"]
                student.updated_at = datetime.utcnow()
                session.add(student)
                session.commit()

            payment = await asaas.create_payment(
                customer_id=student.asaas_customer_id,
                billing_type=invoice.billing_type,
                value=invoice.amount,
                due_date=invoice.due_date,
                description=invoice.description or f"{tenant.name} — Fatura #{invoice.id}",
                external_reference=str(invoice.id),
                interest_rate=invoice.interest_rate if invoice.interest_rate is not None else student.default_interest_rate,
                fine_rate=invoice.fine_rate if invoice.fine_rate is not None else student.default_fine_rate,
                discount_rate=invoice.discount_rate if invoice.discount_rate is not None else student.default_discount_rate,
                discount_days=invoice.discount_days if invoice.discount_days is not None else student.default_discount_days,
            )
            invoice.asaas_payment_id = payment.get("id")
            invoice.asaas_invoice_url = payment.get("invoiceUrl") or payment.get("bankSlipUrl")

            if invoice.billing_type == BillingType.PIX and invoice.asaas_payment_id:
                # Eventual consistency: QR pode levar 1-2s após create_payment.
                for delay in (0.0, 1.0, 2.0):
                    if delay:
                        await _asyncio.sleep(delay)
                    try:
                        pix = await asaas.get_pix_qrcode(invoice.asaas_payment_id)
                        invoice.asaas_pix_qrcode = pix.get("encodedImage")
                        invoice.asaas_pix_copy_paste = pix.get("payload")
                        break
                    except AsaasError:
                        continue

            invoice.updated_at = datetime.utcnow()
            session.add(invoice)
            asaas_sent += 1

        except (AsaasError, Exception) as exc:
            msg = exc.message if isinstance(exc, AsaasError) else str(exc)
            logger.warning("Asaas falhou para invoice_id=%d: %s", invoice_id, msg)
            asaas_errors += 1
            asaas_failures.append({
                "invoice_id": invoice_id,
                "student_id": student.id,
                "student_name": student.full_name,
                "reason": msg[:200],
            })

    if asaas_sent > 0:
        session.commit()

    return asaas_sent, asaas_errors, asaas_failures
