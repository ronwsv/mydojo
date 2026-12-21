"""
Módulo 3 — Financeiro

Fluxo principal:
  1. Gerar faturas mensais automáticas (POST /financial/invoices/generate-monthly)
  2. Enviar para Asaas (POST /financial/invoices/{id}/send-to-asaas) → retorna PIX/boleto
  3. Asaas confirma pagamento via webhook (POST /financial/webhooks/asaas/{token})
  4. Ou: marcar como pago manualmente (POST /financial/invoices/{id}/mark-paid)

Asaas multi-tenant: cada escola conecta a própria conta. Ver app/services/payment_gateway.py.
"""

import logging
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlmodel import func, select

from app.api.deps import CurrentUser, FinancialReader, OwnerOrAdmin, SessionDep
from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.text_search import fold_sql, like_pattern
from app.models.financial import (
    BillingType, Expense, ExpenseCategory, ExpenseStatus, Invoice, InvoiceStatus,
    RecurringExpense, default_cost_type,
)
from app.models.student import Student
from app.models.tenant import Tenant
from app.schemas.financial import (
    AsaasFailure,
    AsaasWebhookPayload,
    BulkInvoiceCreate,
    BulkInvoiceResult,
    DefaulterItem,
    CashFlow,
    ExpenseCreate,
    ExpensePay,
    ExpenseRead,
    ExpenseUpdate,
    FinancialReport,
    FinancialStats,
    GenerateMonthlyRequest,
    GenerateMonthlyResult,
    InvoiceCreate,
    InvoiceList,
    InvoiceMarkPaid,
    InvoiceRead,
    InvoiceUpdate,
    RecurringExpenseCreate,
    RecurringExpenseRead,
    RecurringExpenseUpdate,
)
from app.schemas.lifecycle import CancelInvoiceRequest
from app.schemas.pagination import Page
from app.services import cash_flow_service, financial_service, lifecycle_service, notification_service
from app.services.financial_service import FinancialError
from app.services.payment_gateway import AsaasError, AsaasNotConfiguredError, asaas_for

logger = logging.getLogger(__name__)
router = APIRouter()


def _handle(fn):
    try:
        return fn()
    except FinancialError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


# ---------------------------------------------------------------------------
# Faturas — listagem e detalhe
# ---------------------------------------------------------------------------

@router.get("/invoices/", response_model=Page[InvoiceList])
def list_invoices(
    current_user: FinancialReader,
    session: SessionDep,
    student_id: Optional[int] = Query(default=None),
    invoice_status: Optional[InvoiceStatus] = Query(default=None, alias="status"),
    exclude_status: Optional[InvoiceStatus] = Query(
        default=None,
        description=(
            "Excluir cobranças de um status específico. Mutuamente exclusivo "
            "com `status`: quando ambos vêm, `status` ganha. Usado pela aba "
            "'Mensalidades' do frontend pra esconder canceladas sem precisar "
            "listar todos os outros 4 status na querystring."
        ),
    ),
    reference_month: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=100, description="Nome do aluno (sem diferenciar acentos)"),
    order: str = Query(default="due_date", pattern="^(due_date|student)$"),
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
):
    base_filter = [Invoice.tenant_id == current_user.tenant_id]
    if student_id is not None:
        base_filter.append(Invoice.student_id == student_id)
    if search and search.strip():
        base_filter.append(Invoice.student_id.in_(  # type: ignore[union-attr]
            select(Student.id).where(
                Student.tenant_id == current_user.tenant_id,
                fold_sql(Student.full_name).like(like_pattern(search), escape="\\"),
            )
        ))
    if invoice_status:
        base_filter.append(Invoice.status == invoice_status)
    elif exclude_status:
        # Só aplica quando `status` não foi informado — evita combinações
        # ambíguas tipo "status=paid&exclude_status=paid" que voltariam zero.
        base_filter.append(Invoice.status != exclude_status)
    if reference_month:
        base_filter.append(Invoice.reference_month == reference_month)
    total = session.exec(select(func.count(Invoice.id)).where(*base_filter)).one()
    # OUTER join porque student_id pode ser NULL (entrada avulsa). Devolver
    # student_name aqui evita o frontend ter que carregar students separado
    # e cair em race / arquivados ausentes da lista ativa. Mesmo padrão de
    # financial_service.list_defaulters.
    rows = session.exec(
        select(Invoice, Student.full_name)
        .outerjoin(Student, Student.id == Invoice.student_id)
        .where(*base_filter)
        .order_by(*(
            # Alfabética por aluno (avulsas sem aluno no fim), depois vencimento.
            (fold_sql(Student.full_name).asc().nulls_last(), Invoice.due_date.desc())  # type: ignore[attr-defined]
            if order == "student" else
            (Invoice.due_date.desc(),)  # type: ignore[attr-defined]
        ))
        .offset(skip).limit(limit)
    ).all()
    items = [
        InvoiceList.model_validate(inv, from_attributes=True).model_copy(
            update={"student_name": name}
        )
        for inv, name in rows
    ]
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/invoices/{invoice_id}", response_model=InvoiceRead)
def get_invoice(invoice_id: int, current_user: FinancialReader, session: SessionDep):
    invoice = _handle(lambda: financial_service.get_invoice(invoice_id, current_user.tenant_id, session))
    # Resolve student_name pra coerência com a listagem. Lookup isolado é
    # barato e evita refatorar o service só pra isso.
    student_name = None
    if invoice.student_id is not None:
        student_name = session.exec(
            select(Student.full_name).where(Student.id == invoice.student_id)
        ).first()
    return InvoiceRead.model_validate(invoice, from_attributes=True).model_copy(
        update={"student_name": student_name}
    )


# ---------------------------------------------------------------------------
# Stats e relatórios
# ---------------------------------------------------------------------------

@router.get("/stats", response_model=FinancialStats)
def get_financial_stats(
    current_user: FinancialReader,
    session: SessionDep,
    reference_month: Optional[str] = Query(default=None),
):
    return financial_service.get_financial_stats(current_user.tenant_id, reference_month, session)


@router.get("/report", response_model=FinancialReport)
def get_financial_report(
    current_user: OwnerOrAdmin,
    session: SessionDep,
    start_date: date = Query(...),
    end_date: date = Query(...),
    status: Optional[InvoiceStatus] = Query(default=None),
):
    return financial_service.get_financial_report(
        current_user.tenant_id, start_date, end_date, status, session
    )


# ---------------------------------------------------------------------------
# Inadimplentes e sync
# ---------------------------------------------------------------------------

@router.get("/defaulters", response_model=Page[DefaulterItem])
def list_defaulters(
    current_user: FinancialReader,
    session: SessionDep,
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
):
    items, total = financial_service.list_defaulters(current_user.tenant_id, session, skip=skip, limit=limit)
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.post("/sync-overdue", status_code=status.HTTP_200_OK)
def sync_overdue_invoices(current_user: OwnerOrAdmin, session: SessionDep):
    return financial_service.sync_overdue_invoices(current_user.tenant_id, session)


# ---------------------------------------------------------------------------
# CRUD de faturas
# ---------------------------------------------------------------------------

@router.post("/invoices/", response_model=InvoiceRead, status_code=status.HTTP_201_CREATED)
def create_invoice(body: InvoiceCreate, current_user: OwnerOrAdmin, session: SessionDep):
    return _handle(lambda: financial_service.create_invoice_with_dedup(
        tenant_id=current_user.tenant_id,
        student_id=body.student_id,
        amount=body.amount,
        description=body.description,
        invoice_type=body.invoice_type,
        billing_type=body.billing_type,
        due_date=body.due_date,
        reference_month=body.reference_month,
        session=session,
        discount_rate=body.discount_rate,
        discount_days=body.discount_days,
        fine_rate=body.fine_rate,
        interest_rate=body.interest_rate,
    ))


@router.post(
    "/invoices/bulk-monthly",
    response_model=BulkInvoiceResult,
    status_code=status.HTTP_201_CREATED,
)
def create_bulk_monthly(
    body: BulkInvoiceCreate,
    current_user: OwnerOrAdmin,
    session: SessionDep,
):
    """Cria N mensalidades consecutivas (1 ≤ repeat_months ≤ 24).

    Para `repeat_months=1` o efeito é equivalente ao POST /invoices/ — útil
    pra UI mandar sempre por aqui sem ter que escolher endpoint.
    Pula meses já existentes em vez de falhar tudo.
    """
    created, skipped, errors = financial_service.create_bulk_monthly_invoices(
        tenant_id=current_user.tenant_id,
        student_id=body.student_id,
        amount=body.amount,
        description=body.description,
        invoice_type=body.invoice_type,
        billing_type=body.billing_type,
        due_date=body.due_date,
        reference_month=body.reference_month,
        repeat_months=body.repeat_months,
        session=session,
        discount_rate=body.discount_rate,
        discount_days=body.discount_days,
        fine_rate=body.fine_rate,
        interest_rate=body.interest_rate,
    )
    return BulkInvoiceResult(
        created=[InvoiceRead.model_validate(inv, from_attributes=True) for inv in created],
        skipped=skipped,
        errors=errors,
    )


@router.post("/invoices/{invoice_id}/mark-paid", response_model=InvoiceRead)
async def mark_paid(invoice_id: int, body: InvoiceMarkPaid, current_user: OwnerOrAdmin, session: SessionDep):
    invoice = _handle(lambda: financial_service.mark_invoice_paid(
        invoice_id, current_user.tenant_id, body.paid_at, body.paid_amount, session
    ))
    # Pago por fora (PIX direto etc.) com cobrança aberta no Asaas: dá baixa lá
    # também, senão o aluno segue recebendo lembretes e pode pagar duas vezes
    # (ticket #23). Melhor esforço: a baixa local já está gravada e vale.
    tenant = session.get(Tenant, current_user.tenant_id)
    if invoice.asaas_payment_id and tenant and tenant.asaas_api_key_enc:
        try:
            await asaas_for(tenant).receive_in_cash(
                invoice.asaas_payment_id,
                (invoice.paid_at or datetime.utcnow()).date(),
                invoice.paid_amount if invoice.paid_amount is not None else invoice.amount,
            )
            invoice.asaas_last_error = None
        except AsaasNotConfiguredError:
            pass
        except Exception as exc:  # AsaasError, rede, cobrança já recebida no Asaas...
            invoice.asaas_last_error = f"baixa no Asaas: {exc}"[:500]
            logger.warning("mark-paid invoice=%d: baixa no Asaas falhou: %s", invoice.id, exc)
        session.add(invoice)
        session.commit()
        session.refresh(invoice)
    return invoice


@router.patch("/invoices/{invoice_id}", response_model=InvoiceRead)
def update_invoice(
    invoice_id: int,
    body: InvoiceUpdate,
    current_user: OwnerOrAdmin,
    session: SessionDep,
):
    """Edita campos de uma fatura existente. Por enquanto só `due_date`.

    Restrições:
      - Só PENDING — paga/cancelada não faz sentido editar.
      - Não pode ter sido enviada ao Asaas (asaas_payment_id IS NULL).
        Mudar dueDate de boleto/PIX vivo precisaria PUT /payments/{id} no
        Asaas, que o projeto não usa hoje. Fica pra outro PR se rolar.
    """
    invoice = _handle(lambda: financial_service.get_invoice(invoice_id, current_user.tenant_id, session))

    if invoice.status != InvoiceStatus.PENDING:
        raise HTTPException(
            status_code=400,
            detail=f"Só é possível editar faturas pendentes. Status atual: {invoice.status.value}.",
        )
    if invoice.asaas_payment_id:
        raise HTTPException(
            status_code=400,
            detail="Esta fatura já foi enviada ao Asaas. Cancele e crie uma nova com a data correta.",
        )

    invoice.due_date = body.due_date
    invoice.updated_at = datetime.utcnow()
    session.add(invoice)
    session.commit()
    session.refresh(invoice)
    return invoice


@router.post("/invoices/{invoice_id}/cancel", response_model=InvoiceRead)
async def cancel_invoice(
    invoice_id: int,
    current_user: OwnerOrAdmin,
    session: SessionDep,
    body: Optional[CancelInvoiceRequest] = None,
):
    """Cancela uma fatura individual. Falha no Asaas → status PENDING_CANCEL com retry automático."""
    invoice = _handle(lambda: financial_service.get_invoice(invoice_id, current_user.tenant_id, session))

    if invoice.status in (InvoiceStatus.PAID, InvoiceStatus.CANCELLED):
        raise HTTPException(
            status_code=400,
            detail=f"Não é possível cancelar uma fatura com status '{invoice.status.value}'.",
        )

    tenant = session.get(Tenant, current_user.tenant_id)
    body = body or CancelInvoiceRequest()
    await lifecycle_service.cancel_invoice_with_asaas(
        invoice, tenant,
        reason_category=body.reason_category,
        reason_text=body.reason_text,
        session=session,
    )
    session.commit()
    session.refresh(invoice)
    return invoice


@router.post("/invoices/{invoice_id}/retry-asaas-cancel", response_model=InvoiceRead)
async def retry_asaas_cancel_endpoint(
    invoice_id: int,
    current_user: OwnerOrAdmin,
    session: SessionDep,
    force: bool = False,
):
    """
    Tenta de novo cancelar no Asaas uma fatura presa em PENDING_CANCEL.

    Depois de `MAX_ASAAS_CANCEL_ATTEMPTS` tentativas, retorna 409 — passe
    `?force=true` para insistir mesmo assim (uso restrito, ex.: o operador
    cancelou manualmente no painel do Asaas e quer fechar a fatura aqui).
    """
    try:
        await lifecycle_service.retry_asaas_cancel(
            invoice_id, current_user.tenant_id, session=session, force=force,
        )
    except lifecycle_service.MaxRetriesExceeded as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    invoice = _handle(lambda: financial_service.get_invoice(invoice_id, current_user.tenant_id, session))
    return invoice


# ---------------------------------------------------------------------------
# Integração Asaas
# ---------------------------------------------------------------------------

@router.post("/invoices/{invoice_id}/send-to-asaas", response_model=InvoiceRead)
async def send_to_asaas(invoice_id: int, current_user: OwnerOrAdmin, session: SessionDep):
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant or not tenant.asaas_api_key_enc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Conta Asaas não conectada. Vá em Configurações → Financeiro para conectar.",
        )

    invoice = _handle(lambda: financial_service.get_invoice(invoice_id, current_user.tenant_id, session))

    if invoice.status != InvoiceStatus.PENDING:
        raise HTTPException(status_code=400, detail=f"Apenas faturas PENDING podem ser enviadas ao Asaas. Status atual: {invoice.status}.")
    if invoice.billing_type in (BillingType.MANUAL, BillingType.PRO_BONO):
        # Pró bono nasce PAID e nunca deveria chegar aqui (gate de status acima
        # pega), mas mantém a checagem por defesa em profundidade.
        raise HTTPException(
            status_code=400,
            detail=f"Cobranças do tipo {invoice.billing_type.value} não podem ser enviadas ao Asaas.",
        )
    if invoice.asaas_payment_id:
        raise HTTPException(status_code=409, detail="Esta fatura já foi enviada ao Asaas.")

    from app.models.student import Student
    student = session.get(Student, invoice.student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Aluno não encontrado.")

    try:
        asaas = asaas_for(tenant)
    except AsaasNotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=exc.message)

    if not student.asaas_customer_id:
        # Pre-flight: Asaas exige CPF/CNPJ pra criar customer. Sem isso,
        # cai num 400 genérico ("CPF/CNPJ é obrigatório") que vira 502 e o
        # operador não sabe o que faltou. Validar aqui dá mensagem clara
        # apontando exatamente o campo do aluno.
        if not student.cpf or not student.cpf.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"O aluno {student.full_name} não tem CPF cadastrado. "
                    "Abra o aluno em Alunos → Editar → Dados para cobrança e "
                    "preencha o CPF antes de enviar ao Asaas."
                ),
            )
        try:
            customer = await asaas.create_customer(name=student.full_name, email=student.email, phone=student.phone, cpf_cnpj=student.cpf)
        except AsaasError as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Erro ao criar cliente no Asaas: {exc.message}")
        student.asaas_customer_id = customer["id"]
        student.updated_at = datetime.utcnow()
        session.add(student)
        session.commit()

    try:
        # Política da fatura (snapshot) ganha do padrão do aluno. Quando a
        # fatura nasceu sem política explícita o service já copiou do Student,
        # então essa expressão `if ... else` é redundante mas defensiva: cobre
        # faturas criadas ANTES da migração (campos NULL).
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
            # Eventual consistency do Asaas: o QR pode levar 1-2s para ficar
            # disponível após create_payment. Tenta algumas vezes com backoff.
            import asyncio as _asyncio
            last_err: AsaasError | None = None
            for delay in (0.0, 1.0, 2.0):
                if delay:
                    await _asyncio.sleep(delay)
                try:
                    pix_data = await asaas.get_pix_qrcode(invoice.asaas_payment_id)
                    invoice.asaas_pix_qrcode = pix_data.get("encodedImage")
                    invoice.asaas_pix_copy_paste = pix_data.get("payload")
                    last_err = None
                    break
                except AsaasError as exc:
                    last_err = exc
            if last_err is not None:
                logger.warning(
                    "QR Code PIX não disponível para payment_id=%s (HTTP %s): %s",
                    invoice.asaas_payment_id, last_err.status_code, last_err.message,
                )

        invoice.updated_at = datetime.utcnow()
        session.add(invoice)
        session.commit()
        session.refresh(invoice)
        return invoice

    except AsaasError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Erro ao criar cobrança no Asaas: {exc.message}")


@router.post("/invoices/{invoice_id}/sync-with-asaas", response_model=InvoiceRead)
@limiter.limit("10/minute")
async def sync_invoice_with_asaas(
    request: Request,
    invoice_id: int,
    current_user: OwnerOrAdmin,
    session: SessionDep,
):
    """Consulta status atual no Asaas e atualiza a fatura local.

    Útil quando o webhook não chegou (config errada, queda do gateway,
    etc) e o aluno já pagou. Aplica a mesma state machine usada pelo
    webhook handler — sem brecha pra setar PAID arbitrário.

    Restrições:
      - Só faturas com asaas_payment_id setado.
      - Asaas conectado no tenant.
    """
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant or not tenant.asaas_api_key_enc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Conta Asaas não conectada.")

    invoice = _handle(lambda: financial_service.get_invoice(invoice_id, current_user.tenant_id, session))
    if not invoice.asaas_payment_id:
        raise HTTPException(status_code=400,
                            detail="Esta fatura ainda não foi enviada ao Asaas (sem asaas_payment_id).")

    try:
        asaas = asaas_for(tenant)
    except AsaasNotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=exc.message)

    try:
        payment_data = await asaas.get_payment(invoice.asaas_payment_id)
    except AsaasError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY,
                            detail=f"Erro ao consultar Asaas: {exc.message}")

    remote_status = (payment_data.get("status") or "").upper()
    event = financial_service.ASAAS_STATUS_TO_EVENT.get(remote_status)

    if event is None:
        # Status sem mapeamento (PENDING ou intermediário) — não atualiza.
        return invoice

    target, reason = financial_service.resolve_webhook_status(invoice.status, event)
    if reason == "apply" and target is not None:
        financial_service.apply_webhook_payment(invoice, target, payment_data, session)
        session.refresh(invoice)
    # idempotent/invalid/unknown_event: deixa como está, devolve estado atual.
    return invoice


@router.post("/invoices/generate-monthly", response_model=GenerateMonthlyResult)
async def generate_monthly_invoices(body: GenerateMonthlyRequest, current_user: OwnerOrAdmin, session: SessionDep):
    created_ids, skipped, errors = financial_service.generate_monthly_invoices_local(
        tenant_id=current_user.tenant_id,
        reference_month=body.reference_month,
        billing_type=body.billing_type,
        due_day=body.due_day,
        session=session,
    )

    asaas_sent = asaas_errors = 0
    asaas_failures: list[dict] = []
    tenant = session.get(Tenant, current_user.tenant_id)

    if (
        body.send_to_asaas
        and bool(tenant and tenant.asaas_api_key_enc)
        and body.billing_type not in (BillingType.MANUAL, BillingType.PRO_BONO)
    ):
        # Inclui as pendentes pré-existentes do mês que NUNCA foram enviadas
        # ao Asaas (asaas_payment_id IS NULL). Caso real Bazarof 26/06: usuário
        # clicou "Gerar mensalidades" várias vezes sem marcar "Enviar ao Asaas",
        # acumulando faturas locais sem cobrança. Agora a próxima geração com
        # checkbox marcado também resgata o backlog do mês.
        pending_in_month = session.exec(
            select(Invoice.id).where(
                Invoice.tenant_id == current_user.tenant_id,
                Invoice.reference_month == body.reference_month,
                Invoice.status == InvoiceStatus.PENDING,
                Invoice.asaas_payment_id.is_(None),  # type: ignore[union-attr]
                Invoice.billing_type.notin_([BillingType.MANUAL, BillingType.PRO_BONO]),  # type: ignore[union-attr]
            )
        ).all()
        # Union (sem duplicar): created_ids cobre as novas; pending_in_month cobre as antigas.
        invoice_ids = list({*created_ids, *pending_in_month})
        if invoice_ids:
            try:
                asaas_sent, asaas_errors, asaas_failures = await financial_service.send_invoices_to_asaas_batch(
                    invoice_ids=invoice_ids,
                    tenant=tenant,
                    session=session,
                )
            except AsaasNotConfiguredError as exc:
                logger.warning("Asaas indisponível no batch: %s", exc.message)
                asaas_errors = len(invoice_ids)

    return GenerateMonthlyResult(
        reference_month=body.reference_month,
        created=len(created_ids),
        skipped=skipped,
        errors=errors,
        invoice_ids=created_ids,
        asaas_sent=asaas_sent,
        asaas_errors=asaas_errors,
        asaas_failures=asaas_failures,
    )


# ---------------------------------------------------------------------------
# Envio em lote pro Asaas (resgate de pendentes sem asaas_payment_id)
# ---------------------------------------------------------------------------

class SendPendingResult(BaseModel):
    asaas_sent: int = 0
    asaas_errors: int = 0
    asaas_failures: list[AsaasFailure] = []
    skipped_no_pending: bool = False


@router.post("/invoices/send-pending-to-asaas", response_model=SendPendingResult)
@limiter.limit("3/minute")  # batch operation — caro; segura clique repetido
async def send_pending_invoices_to_asaas(
    request: Request,
    current_user: OwnerOrAdmin,
    session: SessionDep,
    reference_month: Optional[str] = Query(
        default=None,
        description="Filtro opcional 'YYYY-MM'. Omitido = todas pendentes sem asaas_payment_id.",
    ),
):
    """Pega todas faturas PENDING sem asaas_payment_id e tenta criar cobrança
    no Asaas. Usado pra remediar batches anteriores onde "Enviar ao Asaas"
    ficou desmarcado, ou faturas criadas avulso que nunca foram enviadas.
    Idempotente: faturas com asaas_payment_id são puladas pelo helper."""
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant or not tenant.asaas_api_key_enc:
        raise HTTPException(status_code=400, detail="Asaas não conectado.")

    filters = [
        Invoice.tenant_id == current_user.tenant_id,
        Invoice.status == InvoiceStatus.PENDING,
        Invoice.asaas_payment_id.is_(None),  # type: ignore[union-attr]
        Invoice.billing_type.notin_([BillingType.MANUAL, BillingType.PRO_BONO]),  # type: ignore[union-attr]
    ]
    if reference_month:
        filters.append(Invoice.reference_month == reference_month)

    invoice_ids = session.exec(select(Invoice.id).where(*filters)).all()
    if not invoice_ids:
        return SendPendingResult(skipped_no_pending=True)

    try:
        asaas_sent, asaas_errors, asaas_failures = await financial_service.send_invoices_to_asaas_batch(
            invoice_ids=list(invoice_ids),
            tenant=tenant,
            session=session,
        )
    except AsaasNotConfiguredError as exc:
        raise HTTPException(status_code=400, detail=exc.message)

    return SendPendingResult(
        asaas_sent=asaas_sent,
        asaas_errors=asaas_errors,
        asaas_failures=asaas_failures,
    )


# ---------------------------------------------------------------------------
# Webhook Asaas (multi-tenant)
# ---------------------------------------------------------------------------
#
# Cada escola registra no painel Asaas dela uma URL única:
#     https://api.SEUDOMINIO.com.br/api/v1/financial/webhooks/asaas/{token}
#
# Onde {token} === tenant.asaas_webhook_token (gerado no /asaas/connect).
# A posse do token autentica o request — não validamos header adicional.
#
# Defesa em duas camadas:
#   1. Cross-tenant: lookup da Invoice é escopado por tenant_id
#   2. Transição inválida: state machine bloqueia replay/spoofing mesmo com token comprometido
# ---------------------------------------------------------------------------

@router.post("/webhooks/asaas/{webhook_token}", status_code=status.HTTP_200_OK)
async def asaas_webhook(webhook_token: str, request: Request, session: SessionDep):
    # Body lido antes de qualquer outra checagem pra poder logar TUDO (mesmo
    # quando token é inválido — ajuda diagnosticar configuração errada).
    raw_body = await request.body()
    # Mascara PII conhecida (LGPD) — Asaas manda customer.cpfCnpj/email/phone
    # no payload de PAYMENT_*. Sem máscara, webhook_logs vira PII storage
    # sem TTL. Cron de retention de 90 dias é outra camada — ver tasks.py.
    payload_text = financial_service.mask_asaas_payload_pii(raw_body)[:8000]

    def _log(tenant_id, event, outcome, error=None, invoice_id=None, asaas_payment_id=None):
        try:
            from app.models.financial import WebhookLog
            log = WebhookLog(
                tenant_id=tenant_id,
                source="asaas",
                event=event,
                processed=(outcome == "ok"),
                outcome=outcome,
                error_detail=error,
                invoice_id=invoice_id,
                asaas_payment_id=asaas_payment_id,
                payload_json=payload_text,
            )
            session.add(log)
            session.commit()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Falha ao persistir webhook_log: %s", exc)
            try: session.rollback()
            except Exception: pass

    # Valida token de autenticação do Asaas se configurado (campo "Token de autenticação" no painel)
    if settings.ASAAS_WEBHOOK_SECRET:
        token_header = request.headers.get("asaas-access-token", "")
        if token_header != settings.ASAAS_WEBHOOK_SECRET:
            _log(None, None, "token_invalid", error="auth header mismatch")
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido.")

    tenant = session.exec(
        select(Tenant).where(
            Tenant.asaas_webhook_token == webhook_token,
            Tenant.is_active == True,
        )
    ).first()
    if not tenant:
        _log(None, None, "tenant_not_found", error=f"webhook_token={webhook_token[:8]}...")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook não encontrado.")

    if not tenant.asaas_api_key_enc:
        logger.info("Webhook ignorado tenant=%d: conta Asaas desconectada", tenant.id)
        _log(tenant.id, None, "asaas_disconnected")
        return {"received": True}

    try:
        payload = AsaasWebhookPayload.model_validate_json(raw_body)
    except Exception as exc:
        _log(tenant.id, None, "payload_invalid", error=str(exc)[:500])
        raise HTTPException(status_code=400, detail="Payload inválido.")

    payment_data = payload.payment or {}
    asaas_payment_id = payment_data.get("id")
    if not asaas_payment_id:
        _log(tenant.id, payload.event, "no_payment_id")
        return {"received": True}

    invoice = session.exec(
        select(Invoice).where(
            Invoice.asaas_payment_id == asaas_payment_id,
            Invoice.tenant_id == tenant.id,
        )
    ).first()
    if not invoice:
        logger.warning("Webhook Asaas tenant=%d: payment_id=%s não encontrado.", tenant.id, asaas_payment_id)
        _log(tenant.id, payload.event, "payment_unknown",
             error=f"asaas_payment_id={asaas_payment_id} not found", asaas_payment_id=asaas_payment_id)
        return {"received": True}

    event = payload.event
    target, reason = financial_service.resolve_webhook_status(invoice.status, event)

    if reason == "idempotent":
        logger.info("Webhook idempotente tenant=%d invoice=%d evento=%s", tenant.id, invoice.id, event)
        _log(tenant.id, event, "idempotent", invoice_id=invoice.id, asaas_payment_id=asaas_payment_id)
        return {"received": True}

    if reason == "invalid":
        # SECURITY EVENT: transição inválida — possível replay ou spoofing.
        # Retorna 200 para Asaas não fazer retry infinito.
        logger.warning(
            "Webhook BLOQUEADO: transição inválida tenant=%d invoice=%d status_atual=%s evento=%s",
            tenant.id, invoice.id, invoice.status.value, event,
        )
        _log(tenant.id, event, "transition_blocked",
             error=f"current={invoice.status.value}", invoice_id=invoice.id, asaas_payment_id=asaas_payment_id)
        return {"received": True}

    if reason == "unknown_event":
        logger.info("Webhook evento desconhecido tenant=%d evento=%s", tenant.id, event)
        _log(tenant.id, event, "unknown_event", invoice_id=invoice.id, asaas_payment_id=asaas_payment_id)
        return {"received": True}

    # Try/except pra que mesmo se apply_webhook_payment lançar exceção,
    # o _log capture o erro. Sem isso, falha no apply deixaria o webhook
    # "invisível" no log (que é o que mais importa pra diagnóstico).
    try:
        financial_service.apply_webhook_payment(invoice, target, payment_data, session)
        logger.info(
            "Webhook Asaas tenant=%d: evento=%s payment_id=%s processado (status=%s).",
            tenant.id, event, asaas_payment_id, target.value,
        )
        _log(tenant.id, event, "ok", invoice_id=invoice.id, asaas_payment_id=asaas_payment_id)
    except Exception as exc:  # noqa: BLE001
        try: session.rollback()
        except Exception: pass
        logger.error(
            "Falha ao aplicar webhook tenant=%d invoice=%d: %s",
            tenant.id, invoice.id, exc,
        )
        _log(tenant.id, event, "error",
             error=str(exc)[:500], invoice_id=invoice.id, asaas_payment_id=asaas_payment_id)
        return {"received": True}

    if target == InvoiceStatus.PAID:
        invoice_id = invoice.id  # captura antes de qualquer erro/rollback invalidar o objeto
        try:
            notification_service.send_payment_confirmation_email(
                invoice_id=invoice_id,
                tenant_id=tenant.id,
                user_id=None,  # disparado pelo sistema (webhook), não por um user logado
                session=session,
            )
        except Exception as exc:
            # Se a session entrou em PendingRollbackError (ex: FK violation no notification_logs),
            # precisamos abortar para não estourar 500 no return — o evento já foi processado.
            try:
                session.rollback()
            except Exception:  # noqa: BLE001
                pass
            logger.warning("Falha ao enviar confirmação de pagamento invoice=%d: %s", invoice_id, exc)

    return {"received": True}


# ---------------------------------------------------------------------------
# Despesas
# ---------------------------------------------------------------------------

@router.get("/expenses/", response_model=list[ExpenseRead])
def list_expenses(
    current_user: FinancialReader,
    session: SessionDep,
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    category: Optional[ExpenseCategory] = Query(default=None),
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=100, ge=1, le=500),
):
    from app.models.financial import Expense
    query = select(Expense).where(Expense.tenant_id == current_user.tenant_id)
    if start_date:
        query = query.where(Expense.expense_date >= start_date)
    if end_date:
        query = query.where(Expense.expense_date <= end_date)
    if category:
        query = query.where(Expense.category == category)
    query = query.order_by(Expense.expense_date.desc()).offset(skip).limit(limit)
    return session.exec(query).all()


@router.post("/expenses/", response_model=ExpenseRead, status_code=status.HTTP_201_CREATED)
def create_expense(body: ExpenseCreate, current_user: OwnerOrAdmin, session: SessionDep):
    expense = Expense(tenant_id=current_user.tenant_id, **body.model_dump())
    session.add(expense)
    session.commit()
    session.refresh(expense)
    return expense


@router.patch("/expenses/{expense_id}", response_model=ExpenseRead)
def update_expense(expense_id: int, body: ExpenseUpdate, current_user: OwnerOrAdmin, session: SessionDep):
    expense = session.exec(
        select(Expense).where(Expense.id == expense_id, Expense.tenant_id == current_user.tenant_id)
    ).first()
    if not expense:
        raise HTTPException(status_code=404, detail="Despesa não encontrada.")
    was_paid = expense.status == ExpenseStatus.PAID.value
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(expense, k, v)
    # Só mexe em paid_at quando o status MUDA. Reenviar "paid" numa despesa legada
    # (paid_at NULL = pago em expense_date) não pode empurrá-la pro mês de hoje.
    if body.status == ExpenseStatus.PENDING.value:
        expense.paid_at = None
    elif body.status == ExpenseStatus.PAID.value and not was_paid:
        expense.paid_at = datetime.utcnow()
    expense.updated_at = datetime.utcnow()
    session.add(expense)
    session.commit()
    session.refresh(expense)
    return expense


def _get_expense(expense_id: int, tenant_id: int, session) -> Expense:
    expense = session.exec(
        select(Expense).where(Expense.id == expense_id, Expense.tenant_id == tenant_id)
    ).first()
    if not expense:
        raise HTTPException(status_code=404, detail="Despesa não encontrada.")
    return expense


@router.post("/expenses/{expense_id}/pay", response_model=ExpenseRead)
def pay_expense(
    expense_id: int, current_user: OwnerOrAdmin, session: SessionDep,
    body: Optional[ExpensePay] = None,
):
    expense = _get_expense(expense_id, current_user.tenant_id, session)
    if expense.status == ExpenseStatus.PAID.value:
        raise HTTPException(status_code=400, detail="Esta despesa já está paga.")
    now = datetime.utcnow()
    expense.status = ExpenseStatus.PAID.value
    expense.paid_at = (body.paid_at if body and body.paid_at else now)
    expense.updated_at = now
    session.add(expense)
    session.commit()
    session.refresh(expense)
    return expense


@router.delete("/expenses/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(expense_id: int, current_user: OwnerOrAdmin, session: SessionDep):
    expense = session.exec(
        select(Expense).where(Expense.id == expense_id, Expense.tenant_id == current_user.tenant_id)
    ).first()
    if not expense:
        raise HTTPException(status_code=404, detail="Despesa não encontrada.")
    session.delete(expense)
    session.commit()


# ---------------------------------------------------------------------------
# Despesas recorrentes + fluxo de caixa projetado
# ---------------------------------------------------------------------------

def _get_recurring(rec_id: int, tenant_id: int, session) -> RecurringExpense:
    rec = session.exec(
        select(RecurringExpense).where(
            RecurringExpense.id == rec_id, RecurringExpense.tenant_id == tenant_id
        )
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Despesa recorrente não encontrada.")
    return rec


@router.get("/recurring-expenses/", response_model=list[RecurringExpenseRead])
def list_recurring_expenses(current_user: FinancialReader, session: SessionDep):
    return session.exec(
        select(RecurringExpense)
        .where(RecurringExpense.tenant_id == current_user.tenant_id)
        .order_by(RecurringExpense.description)
    ).all()


@router.post("/recurring-expenses/", response_model=RecurringExpenseRead, status_code=status.HTTP_201_CREATED)
def create_recurring_expense(body: RecurringExpenseCreate, current_user: OwnerOrAdmin, session: SessionDep):
    rec = RecurringExpense(
        tenant_id=current_user.tenant_id,
        cost_type=default_cost_type(body.category),
        **body.model_dump(),
    )
    session.add(rec)
    session.commit()
    session.refresh(rec)
    return rec


@router.patch("/recurring-expenses/{rec_id}", response_model=RecurringExpenseRead)
def update_recurring_expense(
    rec_id: int, body: RecurringExpenseUpdate, current_user: OwnerOrAdmin, session: SessionDep,
):
    rec = _get_recurring(rec_id, current_user.tenant_id, session)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(rec, k, v)
    if rec.end_date and rec.end_date < rec.start_date:
        raise HTTPException(status_code=422, detail="Fim não pode ser anterior ao início.")
    rec.updated_at = datetime.utcnow()
    session.add(rec)
    session.commit()
    session.refresh(rec)
    return rec


@router.delete("/recurring-expenses/{rec_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recurring_expense(rec_id: int, current_user: OwnerOrAdmin, session: SessionDep):
    rec = _get_recurring(rec_id, current_user.tenant_id, session)
    # Despesas já lançadas ficam (histórico); só perdem o vínculo.
    for exp in session.exec(select(Expense).where(
        Expense.tenant_id == current_user.tenant_id, Expense.recurring_id == rec.id
    )).all():
        exp.recurring_id = None
        session.add(exp)
    session.delete(rec)
    session.commit()


@router.post("/recurring-expenses/{rec_id}/launch", response_model=ExpenseRead, status_code=status.HTTP_201_CREATED)
def launch_recurring_expense(
    rec_id: int, current_user: OwnerOrAdmin, session: SessionDep,
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
):
    """Lança a ocorrência do mês (padrão: atual) como despesa PENDENTE. Idempotente por mês."""
    from calendar import monthrange
    from app.core.timezone import today_sp
    rec = _get_recurring(rec_id, current_user.tenant_id, session)
    today = today_sp()
    y, m = map(int, (month or today.strftime("%Y-%m")).split("-"))
    occ = date(y, m, min(rec.day_of_month, monthrange(y, m)[1]))
    if occ < rec.start_date or (rec.end_date and occ > rec.end_date):
        raise HTTPException(status_code=400, detail="Mês fora do período da recorrência.")
    exists = session.exec(select(Expense).where(
        Expense.tenant_id == current_user.tenant_id, Expense.recurring_id == rec.id,
        Expense.expense_date >= date(y, m, 1), Expense.expense_date <= date(y, m, monthrange(y, m)[1]),
    )).first()
    if exists:
        raise HTTPException(status_code=409, detail="Este mês já foi lançado.")
    expense = Expense(
        tenant_id=current_user.tenant_id, description=rec.description, amount=rec.amount,
        category=rec.category, cost_type=default_cost_type(rec.category), expense_date=occ,
        status=ExpenseStatus.PENDING.value, recurring_id=rec.id,
    )
    session.add(expense)
    session.commit()
    session.refresh(expense)
    return expense


@router.get("/cash-flow", response_model=CashFlow)
def get_cash_flow(
    current_user: FinancialReader, session: SessionDep,
    past: int = Query(default=3, ge=0, le=24),
    future: int = Query(default=6, ge=0, le=24),
):
    """Fluxo de caixa mês a mês: realizado + previsto + saldo acumulado (regime de caixa)."""
    return cash_flow_service.get_cash_flow(current_user.tenant_id, session, past, future)
