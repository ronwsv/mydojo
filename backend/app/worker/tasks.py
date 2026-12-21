"""
Módulo 12 — Tarefas Agendadas (Celery)

Tarefas:
  1. generate_monthly_invoices   — gera mensalidades para alunos com contrato MONTHLY
  2. mark_overdue_invoices       — marca faturas PENDING vencidas como OVERDUE
  3. send_lesson_reminders_batch — envia lembretes de aula (email + WhatsApp)
  4. send_payment_reminders      — envia lembretes de faturas OVERDUE

Todas as tarefas:
  - Aceitam `tenant_id` opcional (None = processa todos os tenants ativos)
  - Retornam um dict serializável com o resultado (para Celery result backend)
  - Criam sua própria sessão de banco — não dependem do ciclo de vida FastAPI
  - Logam erros por aluno/fatura sem interromper o lote inteiro
"""

import asyncio
import calendar
import logging
from datetime import date, datetime, timedelta
from typing import Optional

from sqlmodel import Session, select

from app.core.config import settings
from app.core.timezone import today_sp
from app.database import engine, system_session
from app.models.contract import Contract, ContractStatus
from app.models.financial import BillingType, Invoice, InvoiceStatus, InvoiceType
from app.models.notification import (
    NotificationChannel,
    NotificationLog,
    NotificationStatus,
    NotificationTemplate,
)
from app.models.schedule import Lesson, LessonStatus
from app.models.student import ContractType, Student, StudentStatus
from app.models.tenant import Tenant, SubscriptionStatus
from app.models.user import User  # noqa: F401 — registra o mapper (Tenant.users → User)
from app.services import notification_service
from app.services.notifications import _platform_email_layout, email_service
from app.services.payment_gateway import AsaasError, AsaasNotConfiguredError, asaas_for
from app.services.waha import waha_service
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


def _before_overdue_billing(due_date: date) -> bool:
    """True se a fatura vence antes do corte OVERDUE_BILLING_FROM (pendência antiga)."""
    start = settings.OVERDUE_BILLING_FROM
    return start is not None and due_date < start


def _overdue_billing_cutoff() -> list:
    """Filtro SQL do corte OVERDUE_BILLING_FROM (lista vazia = sem corte)."""
    start = settings.OVERDUE_BILLING_FROM
    return [Invoice.due_date >= start] if start is not None else []


# ---------------------------------------------------------------------------
# Helper assíncrono — chamado via asyncio.run() no contexto Celery (prefork)
# ---------------------------------------------------------------------------

async def _send_invoices_to_asaas_async(
    tenant: Tenant, invoice_data: list[dict]
) -> list[dict]:
    """
    Envia uma lista de cobranças ao Asaas DA ESCOLA `tenant`.
    Cada item: {invoice_id, student_id, student_asaas_id, student_name,
                student_email, student_phone, billing_type, amount, due_date, description}
    Retorna lista de resultados com: invoice_id, student_id, ok, new_customer_id,
    payment_id, invoice_url, pix_qrcode, pix_copy_paste, error.
    """
    client = asaas_for(tenant)
    results: list[dict] = []
    for d in invoice_data:
        r: dict = {"invoice_id": d["invoice_id"], "student_id": d["student_id"], "ok": False}
        try:
            customer_id = d.get("student_asaas_id")
            r["new_customer_id"] = None
            if not customer_id:
                c = await client.create_customer(
                    name=d["student_name"],
                    email=d.get("student_email"),
                    phone=d.get("student_phone"),
                    # CPF agora preenchido: dict vem da query do worker que
                    # inclui student.cpf. Antes era None hardcoded — customer
                    # ficava incompleto e Asaas rejeitava boleto na sequência.
                    cpf_cnpj=d.get("student_cpf"),
                )
                customer_id = c["id"]
                r["new_customer_id"] = customer_id

            payment = await client.create_payment(
                customer_id=customer_id,
                billing_type=d["billing_type"],
                value=d["amount"],
                due_date=d["due_date"],
                description=d["description"],
                external_reference=str(d["invoice_id"]),
                interest_rate=d.get("interest_rate"),
                fine_rate=d.get("fine_rate"),
                discount_rate=d.get("discount_rate"),
                discount_days=d.get("discount_days"),
            )
            r["payment_id"] = payment.get("id")
            r["invoice_url"] = payment.get("invoiceUrl") or payment.get("bankSlipUrl")

            if d["billing_type"] == "PIX" and r.get("payment_id"):
                try:
                    pix = await client.get_pix_qrcode(r["payment_id"])
                    r["pix_qrcode"] = pix.get("encodedImage")
                    r["pix_copy_paste"] = pix.get("payload")
                except Exception:
                    pass

            r["ok"] = True
        except Exception as exc:
            r["error"] = str(exc)
        results.append(r)
    return results


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _active_tenants(session: Session, tenant_id: Optional[int]) -> list[Tenant]:
    """Retorna a lista de tenants a processar."""
    q = select(Tenant).where(Tenant.is_active == True)
    if tenant_id is not None:
        q = q.where(Tenant.id == tenant_id)
    return session.exec(q).all()


def _already_notified(
    session: Session,
    tenant_id: int,
    template: NotificationTemplate,
    ref_type: str,
    ref_id: int,
    within_hours: int,
) -> bool:
    """True se já foi enviada notificação para este ref nas últimas `within_hours` horas."""
    cutoff = datetime.utcnow() - timedelta(hours=within_hours)
    return session.exec(
        select(NotificationLog).where(
            NotificationLog.tenant_id == tenant_id,
            NotificationLog.template == template,
            NotificationLog.ref_type == ref_type,
            NotificationLog.ref_id == ref_id,
            NotificationLog.status == NotificationStatus.SENT,
            NotificationLog.sent_at >= cutoff,
        )
    ).first() is not None


def _log_notification(
    session: Session,
    tenant_id: int,
    channel: NotificationChannel,
    template: NotificationTemplate,
    ok: bool,
    error: Optional[str],
    ref_type: str,
    ref_id: int,
    recipient_email: Optional[str] = None,
    recipient_phone: Optional[str] = None,
) -> None:
    """Adiciona o log à sessão sem commitar — o chamador é responsável pelo commit."""
    log = NotificationLog(
        tenant_id=tenant_id,
        channel=channel,
        template=template,
        recipient_email=recipient_email,
        recipient_phone=recipient_phone,
        ref_type=ref_type,
        ref_id=ref_id,
        status=NotificationStatus.SENT if ok else NotificationStatus.FAILED,
        error_detail=error,
    )
    session.add(log)


# ---------------------------------------------------------------------------
# Tarefa 1 — Geração de Mensalidades
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.generate_monthly_invoices", bind=True)
def generate_monthly_invoices(self, tenant_id: Optional[int] = None, send_to_asaas: bool = False):
    """
    Gera faturas mensais para todos os alunos ACTIVE com contrato MONTHLY.
    Executa no 1º de cada mês às 06:00 (Brasília).
    Pode ser acionada manualmente via POST /tasks/generate-invoices.

    Retorna: {"created": N, "skipped": N, "errors": N}
    """
    now = datetime.utcnow()
    reference_month = now.strftime("%Y-%m")
    created = skipped = errors = 0
    asaas_sent = asaas_errors = 0

    with system_session() as session:
        tenants = _active_tenants(session, tenant_id)

        for tenant in tenants:
            tenant_invoice_data: list[dict] = []

            students = session.exec(
                select(Student).where(
                    Student.tenant_id == tenant.id,
                    Student.is_active == True,
                    Student.status == StudentStatus.ACTIVE,
                    Student.contract_type == ContractType.MONTHLY,  # apenas mensalistas
                )
            ).all()

            for student in students:
                try:
                    if not student.monthly_value:
                        logger.warning(
                            "Aluno id=%d sem monthly_value — pulado", student.id
                        )
                        skipped += 1
                        continue

                    # Evita duplicata: uma mensalidade por aluno por mês
                    existing = session.exec(
                        select(Invoice).where(
                            Invoice.student_id == student.id,
                            Invoice.reference_month == reference_month,
                            Invoice.invoice_type == InvoiceType.MONTHLY,
                        )
                    ).first()

                    if existing:
                        skipped += 1
                        continue

                    # Dia de vencimento respeitando dias do mês (ex: 31 → último dia de fev)
                    max_day = calendar.monthrange(now.year, now.month)[1]
                    due_day = min(student.billing_day, max_day)
                    due_date = date(now.year, now.month, due_day)

                    invoice = Invoice(
                        tenant_id=tenant.id,
                        student_id=student.id,
                        amount=student.monthly_value,
                        invoice_type=InvoiceType.MONTHLY,
                        billing_type=BillingType.PIX,
                        due_date=due_date,
                        reference_month=reference_month,
                        status=InvoiceStatus.PENDING,
                        description=f"Mensalidade {reference_month}",
                    )
                    session.add(invoice)
                    # flush obtém o id gerado sem commitar — commit único por tenant abaixo
                    session.flush()
                    created += 1
                    tenant_invoice_data.append({
                        "invoice_id": invoice.id,
                        "student_id": student.id,
                        "student_asaas_id": student.asaas_customer_id,
                        "student_name": student.full_name,
                        "student_email": student.email,
                        "student_phone": student.phone,
                        # CPF é OBRIGATÓRIO pro Asaas criar customer válido
                        # (sem isso, customer vira incompleto e cobrança falha).
                        # Antes só era preenchido em fluxo manual; agora exigido
                        # em todos os cadastros novos.
                        "student_cpf": student.cpf,
                        "billing_type": invoice.billing_type.value,
                        "amount": invoice.amount,
                        "due_date": invoice.due_date,
                        "description": invoice.description or f"Mensalidade {reference_month}",
                        "interest_rate": student.default_interest_rate,
                        "fine_rate": student.default_fine_rate,
                        "discount_rate": student.default_discount_rate,
                        "discount_days": student.default_discount_days,
                    })

                    logger.info(
                        "Fatura gerada: invoice_id=%d student_id=%d tenant_id=%d ref=%s",
                        invoice.id, student.id, tenant.id, reference_month,
                    )

                except Exception as exc:
                    session.rollback()
                    tenant_invoice_data.clear()
                    logger.error(
                        "Erro ao gerar fatura student_id=%d: %s", student.id, exc
                    )
                    errors += 1

            # Commit único por tenant — reduz roundtrips de N para 1
            try:
                session.commit()
            except Exception as exc:
                session.rollback()
                tenant_invoice_data.clear()
                logger.error("Erro no commit para tenant_id=%d: %s", tenant.id, exc)

            # ── Envio ao Asaas (opcional) ─────────────────────────────────
            # Cada escola usa a própria conta. Se não tem Asaas conectado, pula
            # silenciosamente — fatura fica PENDING para envio manual depois.
            if send_to_asaas and tenant.asaas_api_key_enc and tenant_invoice_data:
                try:
                    asaas_results = asyncio.run(
                        _send_invoices_to_asaas_async(tenant, tenant_invoice_data)
                    )
                    need_commit = False
                    for r in asaas_results:
                        # Sempre salva o customer_id quando criado — independente
                        # do resultado do payment, para evitar duplicatas no Asaas.
                        if r.get("new_customer_id"):
                            stu = session.get(Student, r["student_id"])
                            if stu:
                                stu.asaas_customer_id = r["new_customer_id"]
                                stu.updated_at = datetime.utcnow()
                                session.add(stu)
                                need_commit = True

                        if not r.get("ok"):
                            logger.warning(
                                "Asaas falhou para invoice_id=%d: %s",
                                r["invoice_id"], r.get("error"),
                            )
                            asaas_errors += 1
                            continue

                        inv = session.get(Invoice, r["invoice_id"])
                        if not inv:
                            asaas_errors += 1
                            continue

                        inv.asaas_payment_id = r.get("payment_id")
                        inv.asaas_invoice_url = r.get("invoice_url")
                        inv.asaas_pix_qrcode = r.get("pix_qrcode")
                        inv.asaas_pix_copy_paste = r.get("pix_copy_paste")
                        inv.updated_at = datetime.utcnow()
                        session.add(inv)
                        asaas_sent += 1
                        need_commit = True

                    if need_commit:
                        session.commit()
                except Exception as exc:
                    logger.error(
                        "Erro no bloco Asaas para tenant_id=%d: %s", tenant.id, exc
                    )

    result = {
        "reference_month": reference_month,
        "created": created,
        "skipped": skipped,
        "errors": errors,
        "asaas_sent": asaas_sent,
        "asaas_errors": asaas_errors,
    }
    logger.info("generate_monthly_invoices concluído: %s", result)
    return result


# ---------------------------------------------------------------------------
# Tarefa 2 — Marcar Faturas Vencidas
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.mark_overdue_invoices", bind=True)
def mark_overdue_invoices(self, tenant_id: Optional[int] = None):
    """
    Marca como OVERDUE todas as faturas PENDING com due_date < hoje.
    Atualiza o status do aluno para DEFAULTER se tiver faturas vencidas.
    Executa diariamente às 03:00.

    Retorna: {"marked_overdue": N, "defaulters_updated": N}
    """
    today = today_sp()
    marked = defaulters = 0

    with system_session() as session:
        tenants = _active_tenants(session, tenant_id)
        tenant_ids = [t.id for t in tenants]

        # Busca todas as faturas PENDING vencidas de uma vez (respeitando o
        # corte OVERDUE_BILLING_FROM — pendências antigas ficam de fora)
        overdue_invoices = session.exec(
            select(Invoice).where(
                Invoice.tenant_id.in_(tenant_ids),
                Invoice.status == InvoiceStatus.PENDING,
                Invoice.due_date < today,
                *_overdue_billing_cutoff(),
            )
        ).all()

        affected_students: set[int] = set()

        for invoice in overdue_invoices:
            try:
                invoice.status = InvoiceStatus.OVERDUE
                invoice.updated_at = datetime.utcnow()
                session.add(invoice)
                affected_students.add(invoice.student_id)
                marked += 1
            except Exception as exc:
                logger.error("Erro ao marcar invoice_id=%d: %s", invoice.id, exc)

        session.commit()

        # Atualiza status dos alunos afetados para DEFAULTER e notifica
        # Mapeia student_id → primeira invoice OVERDUE para usar na notificação
        first_overdue: dict[int, Invoice] = {}
        for inv in overdue_invoices:
            if inv.student_id not in first_overdue:
                first_overdue[inv.student_id] = inv

        for student_id in affected_students:
            try:
                student = session.get(Student, student_id)
                if student and student.status == StudentStatus.ACTIVE:
                    student.status = StudentStatus.DEFAULTER
                    student.updated_at = datetime.utcnow()
                    session.add(student)
                    defaulters += 1
                    session.commit()  # grava o status antes de notificar: falha no e-mail não pode desfazê-lo

                    inv = first_overdue.get(student_id)
                    if inv and student.email:
                        try:
                            notification_service.send_invoice_reminder_email(
                                invoice_id=inv.id,
                                tenant_id=inv.tenant_id,
                                user_id=None,  # envio automático: sem usuário (0 violava a FK de created_by)
                                session=session,
                            )
                        except Exception as exc:
                            logger.warning("Falha ao notificar inadimplência student_id=%d: %s", student_id, exc)
                            session.rollback()
            except Exception as exc:
                logger.error("Erro ao atualizar student_id=%d: %s", student_id, exc)

        session.commit()

    result = {"date": str(today), "marked_overdue": marked, "defaulters_updated": defaulters}
    logger.info("mark_overdue_invoices concluído: %s", result)
    return result


# ---------------------------------------------------------------------------
# Tarefa 3 — Lembretes de Aula em Lote
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.send_lesson_reminders_batch", bind=True)
def send_lesson_reminders_batch(
    self,
    tenant_id: Optional[int] = None,
    hours_ahead: int = 24,
):
    """
    Envia lembretes de aula (email + WhatsApp) para aulas nas próximas `hours_ahead` horas.
    Evita reenvios: pula aulas que já receberam lembrete nas últimas 6h.
    Executa a cada hora.

    Retorna: {"lessons_checked": N, "email_sent": N, "whatsapp_sent": N, "skipped": N}
    """
    now = datetime.utcnow()
    deadline = now + timedelta(hours=hours_ahead)
    lessons_checked = email_sent = whatsapp_sent = skipped = 0

    with system_session() as session:
        tenants = _active_tenants(session, tenant_id)

        for tenant in tenants:
            tenant_name = tenant.name

            upcoming = session.exec(
                select(Lesson).where(
                    Lesson.tenant_id == tenant.id,
                    Lesson.status == LessonStatus.SCHEDULED,
                    Lesson.scheduled_at >= now,
                    Lesson.scheduled_at <= deadline,
                )
            ).all()

            # Batch-load alunos
            student_ids = list({l.student_id for l in upcoming})
            student_map: dict[int, Student] = {}
            if student_ids:
                for s in session.exec(select(Student).where(Student.id.in_(student_ids))).all():
                    student_map[s.id] = s

            for lesson in upcoming:
                lessons_checked += 1
                student = student_map.get(lesson.student_id)
                if not student:
                    continue

                already = _already_notified(
                    session, tenant.id,
                    NotificationTemplate.LESSON_REMINDER, "lesson", lesson.id, within_hours=6,
                )
                if already:
                    skipped += 1
                    continue

                # Email
                if student.email:
                    ok, error = email_service.send_lesson_reminder(
                        to=student.email,
                        student_name=student.full_name,
                        lesson_dt=lesson.scheduled_at,
                        duration_minutes=lesson.duration_minutes,
                        lesson_type=lesson.lesson_type.value,
                        tenant_name=tenant_name,
                        online_link=lesson.online_link,
                    )
                    _log_notification(
                        session, tenant.id, NotificationChannel.EMAIL,
                        NotificationTemplate.LESSON_REMINDER, ok, error,
                        "lesson", lesson.id, recipient_email=student.email,
                    )
                    if ok:
                        email_sent += 1

                # WhatsApp
                if student.phone:
                    ok, error = waha_service.send_lesson_reminder(
                        to=student.phone,
                        student_name=student.full_name,
                        lesson_dt=lesson.scheduled_at,
                        duration_minutes=lesson.duration_minutes,
                        lesson_type=lesson.lesson_type.value,
                        tenant_name=tenant_name,
                        online_link=lesson.online_link,
                    )
                    _log_notification(
                        session, tenant.id, NotificationChannel.WHATSAPP,
                        NotificationTemplate.LESSON_REMINDER, ok, error,
                        "lesson", lesson.id, recipient_phone=student.phone,
                    )
                    if ok:
                        whatsapp_sent += 1

            # Commit único por tenant — persiste todos os logs de uma vez
            session.commit()

    result = {
        "lessons_checked": lessons_checked,
        "email_sent": email_sent,
        "whatsapp_sent": whatsapp_sent,
        "skipped": skipped,
    }
    logger.info("send_lesson_reminders_batch concluído: %s", result)
    return result


# ---------------------------------------------------------------------------
# Tarefa 4 — Lembretes de Pagamento
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.send_payment_reminders", bind=True)
def send_payment_reminders(
    self,
    tenant_id: Optional[int] = None,
    min_days_overdue: int = 3,
):
    """
    Envia lembretes de pagamento para faturas OVERDUE há pelo menos `min_days_overdue` dias.
    Evita spam: pula faturas que já receberam lembrete nos últimos 7 dias.
    Executa toda segunda-feira às 09:00.

    Retorna: {"invoices_checked": N, "email_sent": N, "whatsapp_sent": N, "skipped": N}
    """
    today = today_sp()
    cutoff_date = today - timedelta(days=min_days_overdue)
    invoices_checked = email_sent = whatsapp_sent = skipped = 0

    with system_session() as session:
        tenants = _active_tenants(session, tenant_id)

        for tenant in tenants:
            tenant_name = tenant.name

            overdue = session.exec(
                select(Invoice).where(
                    Invoice.tenant_id == tenant.id,
                    Invoice.status == InvoiceStatus.OVERDUE,
                    Invoice.due_date <= cutoff_date,
                    *_overdue_billing_cutoff(),
                )
            ).all()

            student_ids = list({inv.student_id for inv in overdue})
            student_map: dict[int, Student] = {}
            if student_ids:
                for s in session.exec(select(Student).where(Student.id.in_(student_ids))).all():
                    student_map[s.id] = s

            for invoice in overdue:
                invoices_checked += 1
                student = student_map.get(invoice.student_id)
                if not student:
                    continue

                already = _already_notified(
                    session, tenant.id,
                    NotificationTemplate.INVOICE_REMINDER, "invoice", invoice.id, within_hours=168,  # 7 dias
                )
                if already:
                    skipped += 1
                    continue

                days_overdue = max(0, (today - invoice.due_date).days)

                # Email
                if student.email:
                    ok, error = email_service.send_invoice_reminder(
                        to=student.email,
                        student_name=student.full_name,
                        amount=invoice.amount,
                        due_date=invoice.due_date,
                        days_overdue=days_overdue,
                        tenant_name=tenant_name,
                    )
                    _log_notification(
                        session, tenant.id, NotificationChannel.EMAIL,
                        NotificationTemplate.INVOICE_REMINDER, ok, error,
                        "invoice", invoice.id, recipient_email=student.email,
                    )
                    if ok:
                        email_sent += 1

                # WhatsApp
                if student.phone:
                    ok, error = waha_service.send_invoice_reminder(
                        to=student.phone,
                        student_name=student.full_name,
                        amount=invoice.amount,
                        due_date=invoice.due_date,
                        days_overdue=days_overdue,
                        tenant_name=tenant_name,
                    )
                    _log_notification(
                        session, tenant.id, NotificationChannel.WHATSAPP,
                        NotificationTemplate.INVOICE_REMINDER, ok, error,
                        "invoice", invoice.id, recipient_phone=student.phone,
                    )
                    if ok:
                        whatsapp_sent += 1

            # Commit único por tenant — persiste todos os logs de uma vez
            session.commit()

    result = {
        "invoices_checked": invoices_checked,
        "email_sent": email_sent,
        "whatsapp_sent": whatsapp_sent,
        "skipped": skipped,
    }
    logger.info("send_payment_reminders concluído: %s", result)
    return result


# ---------------------------------------------------------------------------
# Tarefa 5 — Expiração de Trials
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.expire_trials", bind=True)
def expire_trials(self):
    """
    Roda diariamente às 02:00.
    1. Muda TRIAL → INACTIVE para tenants com trial_ends_at < agora.
    2. Envia emails de aviso nos dias 7, 3 e 0 restantes (para tenants ainda em TRIAL).

    Retorna: {"expired": N, "emails_sent": N}
    """
    now = datetime.utcnow()
    expired_count = emails_sent = 0

    # /app/upgrade é rota do FRONTEND (APP_BASE_URL). Antes usava PUBLIC_API_URL
    # (api.bazarof.com.br) e o link dos e-mails de trial dava 404.
    upgrade_url = f"{settings.APP_BASE_URL.rstrip('/')}/app/upgrade"

    with system_session() as session:
        trials = session.exec(
            select(Tenant).where(
                Tenant.is_active == True,
                Tenant.subscription_status == SubscriptionStatus.TRIAL,
                Tenant.trial_ends_at != None,
                # Isentos não devem ser expirados nem receber lembretes — sem
                # esse filtro, expire_trials flipa TRIAL→INACTIVE e o owner
                # cai no /upgrade que cobraria a escola-modelo.
                Tenant.billing_exempt == False,
            )
        ).all()

        for tenant in trials:
            try:
                delta = (tenant.trial_ends_at - now).total_seconds()
                days_remaining = max(0, int(delta / 86400))

                # Expirado: muda status e envia email de encerramento (dia 0)
                if delta <= 0:
                    tenant.subscription_status = SubscriptionStatus.INACTIVE
                    tenant.updated_at = now
                    session.add(tenant)
                    session.commit()
                    expired_count += 1

                    if tenant.contact_email:
                        already = session.exec(
                            select(NotificationLog).where(
                                NotificationLog.tenant_id == tenant.id,
                                NotificationLog.template == NotificationTemplate.TRIAL_EXPIRING,
                                NotificationLog.ref_type == "trial_days",
                                NotificationLog.ref_id == 0,
                                NotificationLog.status == NotificationStatus.SENT,
                                NotificationLog.sent_at >= now - timedelta(hours=20),
                            )
                        ).first()
                        if not already:
                            ok, error = email_service.send_trial_expiring(
                                to=tenant.contact_email,
                                tenant_name=tenant.name,
                                days_remaining=0,
                                upgrade_url=upgrade_url,
                            )
                            log = NotificationLog(
                                tenant_id=tenant.id,
                                channel=NotificationChannel.EMAIL,
                                template=NotificationTemplate.TRIAL_EXPIRING,
                                ref_type="trial_days",
                                ref_id=0,
                                recipient_email=tenant.contact_email,
                                status=NotificationStatus.SENT if ok else NotificationStatus.FAILED,
                                error_detail=error,
                            )
                            session.add(log)
                            session.commit()
                            if ok:
                                emails_sent += 1
                    continue

                # Aviso nos dias 7, 3 e 1 restantes (dia 0 cai no branch acima)
                if days_remaining in (7, 3, 1) and tenant.contact_email:
                    already = session.exec(
                        select(NotificationLog).where(
                            NotificationLog.tenant_id == tenant.id,
                            NotificationLog.template == NotificationTemplate.TRIAL_EXPIRING,
                            NotificationLog.ref_type == "trial_days",
                            NotificationLog.ref_id == days_remaining,
                            NotificationLog.status == NotificationStatus.SENT,
                            NotificationLog.sent_at >= now - timedelta(hours=20),
                        )
                    ).first()
                    if not already:
                        ok, error = email_service.send_trial_expiring(
                            to=tenant.contact_email,
                            tenant_name=tenant.name,
                            days_remaining=days_remaining,
                            upgrade_url=upgrade_url,
                        )
                        log = NotificationLog(
                            tenant_id=tenant.id,
                            channel=NotificationChannel.EMAIL,
                            template=NotificationTemplate.TRIAL_EXPIRING,
                            ref_type="trial_days",
                            ref_id=days_remaining,
                            recipient_email=tenant.contact_email,
                            status=NotificationStatus.SENT if ok else NotificationStatus.FAILED,
                            error_detail=error,
                        )
                        session.add(log)
                        session.commit()
                        if ok:
                            emails_sent += 1
            except Exception as exc:
                logger.error("Erro ao processar trial tenant_id=%d: %s", tenant.id, exc)

    result = {"expired": expired_count, "emails_sent": emails_sent}
    logger.info("expire_trials concluído: %s", result)
    return result


# ---------------------------------------------------------------------------
# Tarefa 6 — Marcar Contratos Vencidos
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.mark_expired_contracts", bind=True)
def mark_expired_contracts(self, tenant_id: Optional[int] = None):
    """
    Marca como EXPIRED todos os contratos com valid_until < hoje e status
    diferente de CANCELLED ou EXPIRED.
    Executa diariamente às 03:30.

    Retorna: {"date": str, "marked_expired": N}
    """
    today = today_sp()
    marked = 0

    with system_session() as session:
        tenants = _active_tenants(session, tenant_id)
        tenant_ids = [t.id for t in tenants]

        expirable = session.exec(
            select(Contract).where(
                Contract.tenant_id.in_(tenant_ids),
                Contract.is_active == True,
                Contract.valid_until < today,
                Contract.status.in_([ContractStatus.ACTIVE, ContractStatus.SIGNED]),
            )
        ).all()

        for contract in expirable:
            try:
                contract.status = ContractStatus.EXPIRED
                contract.updated_at = datetime.utcnow()
                session.add(contract)
                marked += 1
            except Exception as exc:
                logger.error("Erro ao expirar contrato_id=%d: %s", contract.id, exc)

        session.commit()

    result = {"date": str(today), "marked_expired": marked}
    logger.info("mark_expired_contracts concluído: %s", result)
    return result


# ---------------------------------------------------------------------------
# Tarefa 6 — Alertas de Renovação de Contrato
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.send_contract_renewal_alerts", bind=True)
def send_contract_renewal_alerts(self, tenant_id: Optional[int] = None):
    """
    Envia alertas (email + WhatsApp) para contratos que vencem dentro do
    período de `renewal_alert_days` configurado no próprio contrato.
    Evita spam: pula contratos que já receberam alerta nos últimos 7 dias.
    Executa diariamente às 09:30.

    Retorna: {"contracts_checked": N, "email_sent": N, "whatsapp_sent": N, "skipped": N}
    """
    today = today_sp()
    contracts_checked = email_sent = whatsapp_sent = skipped = 0

    with system_session() as session:
        tenants = _active_tenants(session, tenant_id)

        for tenant in tenants:
            tenant_name = tenant.name

            # Contratos ACTIVE ou SIGNED com valid_until definido
            contracts = session.exec(
                select(Contract).where(
                    Contract.tenant_id == tenant.id,
                    Contract.is_active == True,
                    Contract.valid_until != None,
                    Contract.status.in_([ContractStatus.ACTIVE, ContractStatus.SIGNED]),
                )
            ).all()

            student_ids = list({c.student_id for c in contracts})
            student_map: dict[int, Student] = {}
            if student_ids:
                for s in session.exec(select(Student).where(Student.id.in_(student_ids))).all():
                    student_map[s.id] = s

            for contract in contracts:
                contracts_checked += 1
                days_until = (contract.valid_until - today).days

                # Alerta apenas dentro da janela configurada e antes de vencer
                if not (0 < days_until <= contract.renewal_alert_days):
                    continue

                student = student_map.get(contract.student_id)
                if not student:
                    continue

                already = _already_notified(
                    session, tenant.id,
                    NotificationTemplate.CONTRACT_RENEWAL, "contract", contract.id, within_hours=168,
                )
                if already:
                    skipped += 1
                    continue

                # Email
                if student.email:
                    ok, error = email_service.send_contract_renewal_alert(
                        to=student.email,
                        student_name=student.full_name,
                        contract_title=contract.title,
                        valid_until=contract.valid_until,
                        days_until=days_until,
                        tenant_name=tenant_name,
                    )
                    _log_notification(
                        session, tenant.id, NotificationChannel.EMAIL,
                        NotificationTemplate.CONTRACT_RENEWAL, ok, error,
                        "contract", contract.id, recipient_email=student.email,
                    )
                    if ok:
                        email_sent += 1

                # WhatsApp
                if student.phone:
                    ok, error = waha_service.send_contract_renewal_alert(
                        to=student.phone,
                        student_name=student.full_name,
                        contract_title=contract.title,
                        valid_until=contract.valid_until,
                        days_until=days_until,
                        tenant_name=tenant_name,
                    )
                    _log_notification(
                        session, tenant.id, NotificationChannel.WHATSAPP,
                        NotificationTemplate.CONTRACT_RENEWAL, ok, error,
                        "contract", contract.id, recipient_phone=student.phone,
                    )
                    if ok:
                        whatsapp_sent += 1

            session.commit()

    result = {
        "contracts_checked": contracts_checked,
        "email_sent": email_sent,
        "whatsapp_sent": whatsapp_sent,
        "skipped": skipped,
    }
    logger.info("send_contract_renewal_alerts concluído: %s", result)
    return result


# ---------------------------------------------------------------------------
# Retry de cancelamento no Asaas (faturas presas em PENDING_CANCEL)
# ---------------------------------------------------------------------------

async def _retry_pending_cancel_batch(candidates, session) -> dict:
    """Loop async sobre candidatos compartilhando uma única event loop."""
    from app.services.lifecycle_service import retry_asaas_cancel

    retried = succeeded = failed = stuck = 0
    for inv in candidates:
        retried += 1
        try:
            asaas_ok, _err = await retry_asaas_cancel(inv.id, inv.tenant_id, session=session)
            if asaas_ok:
                succeeded += 1
            else:
                failed += 1
                if (inv.asaas_cancel_attempts or 0) >= 5:
                    stuck += 1
        except Exception as exc:
            failed += 1
            logger.error("retry_pending_cancel_invoices invoice=%d falhou: %s", inv.id, exc)
    return {"retried": retried, "succeeded": succeeded, "failed": failed, "stuck": stuck}


@celery_app.task(name="app.worker.tasks.retry_pending_cancel_invoices", bind=True)
def retry_pending_cancel_invoices(self, max_attempts: int = 5, min_age_minutes: int = 15):
    """Tenta de novo cancelar no Asaas faturas que ficaram em PENDING_CANCEL.

    Critérios:
      - status == PENDING_CANCEL
      - asaas_cancel_attempts < max_attempts (default 5)
      - cancelled_at >= min_age_minutes atrás (espalha tentativas)

    Processa invoices de TODOS os tenants — cada chamada de retry valida tenant_id
    internamente em retry_asaas_cancel, então não há vazamento cross-tenant.

    Após max_attempts a fatura fica "stuck" — aparece em filtro próprio para
    intervenção manual via /retry-asaas-cancel pelo painel.
    """
    cutoff = datetime.utcnow() - timedelta(minutes=min_age_minutes)

    with system_session() as session:
        candidates = session.exec(
            select(Invoice).where(
                Invoice.status == InvoiceStatus.PENDING_CANCEL,
                Invoice.asaas_cancel_attempts < max_attempts,
                # cancelled_at pode ser NULL em dados antigos — trata como elegível
                (Invoice.cancelled_at <= cutoff) | (Invoice.cancelled_at.is_(None)),
            )
        ).all()

        # Único event loop para todo o batch (não criar/destruir N vezes).
        result = asyncio.run(_retry_pending_cancel_batch(candidates, session))

    logger.info("retry_pending_cancel_invoices concluído: %s", result)
    return result


# ---------------------------------------------------------------------------
# 7b. sync_pending_invoices_with_asaas — recovery quando webhook não chega
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.sync_pending_invoices_with_asaas", bind=True)
def sync_pending_invoices_with_asaas(self, max_invoices_per_run: int = 200):
    """Sincroniza com o Asaas faturas PENDING que já foram enviadas.

    Caso de uso: o webhook não chegou (config errada do tenant, queda do
    gateway, restart no meio do POST). O cron pega cada Invoice com
    asaas_payment_id != null e status PENDING, consulta o status real
    no Asaas, e aplica a state machine se houve mudança.

    Cap em 200 invoices/run pra não sobrecarregar — Asaas tem rate limit
    e cada chamada custa 1 requisição. Se o backlog crescer muito,
    aumentar pra 500 ou dividir por tenant.

    Reusa apply_webhook_payment do service — mesma lógica do webhook,
    sem duplicação de regras.
    """
    from app.services.payment_gateway import asaas_for, AsaasError, AsaasNotConfiguredError
    from app.services import financial_service

    synced = 0
    changed = 0
    errors = 0

    with system_session() as session:
        # Pega invoices PENDING/OVERDUE com payment_id setado.
        # Não inclui PENDING_CANCEL (esse tem cron próprio) nem PAID/CANCELLED.
        # ORDER BY updated_at ASC garante progresso: se o backlog cresce
        # além do cap, as faturas mais antigas são processadas primeiro
        # e em runs subsequentes as próximas vão entrando. Sem isso,
        # postgres pode devolver os mesmos N invoices a cada execução.
        candidates = session.exec(
            select(Invoice).where(
                Invoice.status.in_([InvoiceStatus.PENDING, InvoiceStatus.OVERDUE]),
                Invoice.asaas_payment_id.is_not(None),
            ).order_by(Invoice.updated_at.asc()).limit(max_invoices_per_run)
        ).all()

        # Agrupa por tenant pra reusar o cliente Asaas (1 instância por tenant)
        by_tenant: dict[int, list[Invoice]] = {}
        for inv in candidates:
            by_tenant.setdefault(inv.tenant_id, []).append(inv)

        async def _sync_tenant(tenant_id: int, invoices: list[Invoice]):
            nonlocal synced, changed, errors
            tenant = session.get(Tenant, tenant_id)
            if not tenant or not tenant.asaas_api_key_enc:
                return
            try:
                asaas = asaas_for(tenant)
            except AsaasNotConfiguredError:
                return
            for inv in invoices:
                synced += 1
                try:
                    pdata = await asaas.get_payment(inv.asaas_payment_id)
                except AsaasError as exc:
                    errors += 1
                    logger.warning(
                        "sync_pending_invoices: invoice=%d Asaas error: %s",
                        inv.id, exc.message,
                    )
                    continue
                remote = (pdata.get("status") or "").upper()
                event = financial_service.ASAAS_STATUS_TO_EVENT.get(remote)
                if event is None:
                    continue
                target, reason = financial_service.resolve_webhook_status(inv.status, event)
                if target == InvoiceStatus.OVERDUE and _before_overdue_billing(inv.due_date):
                    # Pendência antiga: não vira OVERDUE nem deixa o aluno
                    # inadimplente. Pagamento/cancelamento seguem valendo.
                    continue
                if reason == "apply" and target is not None:
                    financial_service.apply_webhook_payment(inv, target, pdata, session)
                    changed += 1
                    logger.info(
                        "sync_pending_invoices: invoice=%d %s → %s via Asaas (recovery webhook).",
                        inv.id, reason, target.value,
                    )

        async def _run():
            for tid, invs in by_tenant.items():
                await _sync_tenant(tid, invs)

        asyncio.run(_run())

    result = {"synced": synced, "changed": changed, "errors": errors, "tenants": len(by_tenant)}
    logger.info("sync_pending_invoices_with_asaas concluído: %s", result)
    return result


# ---------------------------------------------------------------------------
# 7c. cleanup_webhook_logs — retention 90d (LGPD + tamanho)
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.cleanup_webhook_logs", bind=True)
def cleanup_webhook_logs(self, retention_days: int = 90):
    """Apaga webhook_logs > N dias.

    Razões:
      - LGPD: webhook_logs contém payload com PII (já mascarado pelo helper
        mask_asaas_payload_pii, mas mantém event/asaas_payment_id/timestamp).
        90d cobre disputas/chargebacks típicos sem reter histórico infinito.
      - Tamanho: estimativa 30 webhooks/dia/tenant → ~1M registros/ano em 100
        tenants. Sem TTL cresceria pra sempre.

    Default 90d — cobre 99% dos casos de chargeback (60d via cartão). Se
    contestação real precisar de mais, restaurar do backup do banco.
    """
    from app.models.financial import WebhookLog
    cutoff = datetime.utcnow() - timedelta(days=retention_days)
    with system_session() as session:
        from sqlalchemy import delete as sql_delete
        result = session.exec(
            sql_delete(WebhookLog).where(WebhookLog.received_at < cutoff)
        )
        # rowcount funciona em DELETE
        deleted = result.rowcount if result is not None else 0
        session.commit()
    logger.info("cleanup_webhook_logs: %d logs apagados (cutoff=%s)", deleted, cutoff.isoformat())
    return {"deleted": deleted, "cutoff": cutoff.isoformat()}


# ---------------------------------------------------------------------------
# 7d. cleanup_token_blacklist — purga tokens já expirados
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.cleanup_token_blacklist", bind=True)
def cleanup_token_blacklist(self):
    """Remove da blacklist os tokens cujo expires_at já passou.

    Um token expirado é rejeitado pela validação de JWT de qualquer forma —
    mantê-lo na blacklist não adiciona segurança, só ocupa espaço e deixa as
    consultas mais lentas.

    A função `cleanup_expired` existia desde o início em
    `app.core.token_blacklist`, com a docstring mandando rodar via Celery
    beat, mas nunca foi agendada: a tabela chegou a 1178 linhas com 1164
    já expiradas (98%) antes disso ser notado.
    """
    from app.core.token_blacklist import cleanup_expired
    deleted = cleanup_expired()
    logger.info("cleanup_token_blacklist: %d tokens expirados apagados", deleted)
    return {"deleted": deleted}


# ---------------------------------------------------------------------------
# 7e. cleanup_ghost_tenants — escolas que nunca confirmaram e-mail nem logaram
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.cleanup_ghost_tenants", bind=True)
def cleanup_ghost_tenants(self, dry_run: bool = False, min_age_days: int = 7):
    """Apaga escolas "fantasma" (>7 dias, ninguém confirmou o e-mail nem logou,
    sem aluno/fatura/pagamento/Asaas). Critério completo e salvaguardas em
    app/services/ghost_tenant_cleanup.py. dry_run=True só lista no log.

    Inspeção manual: python scripts/cleanup_ghost_tenants.py --dry-run
    """
    from app.services.ghost_tenant_cleanup import cleanup_ghost_tenants as _cleanup
    return _cleanup(dry_run=dry_run, min_age_days=min_age_days)


# ---------------------------------------------------------------------------
# 8. generate_platform_invoices — cobrança mensal recorrente da plataforma
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.generate_platform_invoices", bind=True)
def generate_platform_invoices(self):
    """
    Roda diariamente. Gera cobranças mensais da PLATAFORMA para cada escola
    com plano ACTIVE cujo `next_billing_date` já chegou. Para cada uma:
      1. Cria PlatformPayment (PENDING) com referência ao mês corrente.
      2. Cria cobrança no Asaas da plataforma (PIX por padrão).
      3. Avança next_billing_date para o mês seguinte (mesmo billing_day).

    Idempotente: se já existe PlatformPayment PENDING/CONFIRMED para o
    mesmo tenant + reference_month, pula.

    Retorna: {"generated": N, "skipped": N, "errors": N}
    """
    from app.models.platform import PlatformPayment, PlatformPaymentStatus
    from app.schemas.admin import PLAN_NAMES, PLAN_PRICES
    from app.services.payment_gateway import build_platform_split, platform_asaas
    from app.services.platform_billing import ensure_platform_customer, next_billing_after, tenant_document

    now = datetime.utcnow()
    generated = skipped = errors = 0

    with system_session() as session:
        due_tenants = session.exec(
            select(Tenant).where(
                Tenant.is_active == True,
                Tenant.subscription_status == SubscriptionStatus.ACTIVE,
                Tenant.next_billing_date != None,
                Tenant.next_billing_date <= now,
                Tenant.billing_exempt == False,  # escolas-modelo / parcerias não são cobradas
            )
        ).all()

        for tenant in due_tenants:
            try:
                reference_month = now.strftime("%Y-%m")

                already = session.exec(
                    select(PlatformPayment).where(
                        PlatformPayment.tenant_id == tenant.id,
                        PlatformPayment.reference_month == reference_month,
                        PlatformPayment.status.in_([
                            PlatformPaymentStatus.PENDING,
                            PlatformPaymentStatus.CONFIRMED,
                        ]),
                    )
                ).first()
                if already:
                    skipped += 1
                    tenant.next_billing_date = next_billing_after(now, tenant.billing_day or 10)
                    session.add(tenant)
                    session.commit()
                    continue

                # Cobrança recorrente sempre usa o plan que o tenant TEM hoje, não
                # o catálogo AVAILABLE_PLAN_KEYS (que controla o que pode ser
                # CONTRATADO via /upgrade). Tenants legados em standard/pro continuam
                # sendo cobrados no preço deles — não fazemos downgrade automático.
                # Migração consciente passa por /admin/tenants ou suporte.
                plan_key = tenant.plan.value if hasattr(tenant.plan, "value") else str(tenant.plan)
                amount = PLAN_PRICES.get(plan_key)
                if amount is None:
                    logger.warning("Tenant %d sem preço para plano %s — pulando", tenant.id, plan_key)
                    errors += 1
                    continue

                document = tenant_document(tenant)
                if not document:
                    logger.warning("Tenant %d sem CPF/CNPJ — Asaas recusaria a cobrança, pulando", tenant.id)
                    errors += 1
                    continue

                payment = PlatformPayment(
                    tenant_id=tenant.id,
                    amount=amount,
                    plan=plan_key,
                    reference_month=reference_month,
                    status=PlatformPaymentStatus.PENDING,
                )
                session.add(payment)
                session.commit()
                session.refresh(payment)

                async def _create_asaas_charge():
                    client = platform_asaas()
                    await ensure_platform_customer(client, tenant, document, session)

                    due = today_sp() + timedelta(days=3)
                    return await client.create_payment(
                        customer_id=tenant.platform_asaas_customer_id,
                        billing_type="PIX",
                        value=amount,
                        due_date=due,
                        description=f"Bazarof — Plano {PLAN_NAMES.get(plan_key, plan_key)} ({reference_month})",
                        external_reference=str(payment.id),
                        split=build_platform_split(),
                    )

                try:
                    asaas_resp = asyncio.run(_create_asaas_charge())
                    payment.asaas_payment_id = asaas_resp.get("id")
                    payment.asaas_invoice_url = asaas_resp.get("invoiceUrl") or asaas_resp.get("bankSlipUrl")
                    payment.updated_at = now
                    session.add(payment)
                except AsaasError as exc:
                    # Cobrança criada no banco mas falhou no Asaas — registra erro,
                    # mas avança next_billing_date pra não tentar de novo no mesmo dia.
                    logger.error("Asaas error tenant=%d: %s", tenant.id, exc.message)
                    errors += 1

                tenant.next_billing_date = next_billing_after(now, tenant.billing_day or 10)
                tenant.updated_at = now
                session.add(tenant)
                session.commit()
                generated += 1

            except Exception as exc:  # noqa: BLE001
                logger.exception("Erro ao gerar cobrança plataforma tenant=%d: %s", tenant.id, exc)
                errors += 1
                session.rollback()

    result = {"generated": generated, "skipped": skipped, "errors": errors}
    logger.info("generate_platform_invoices concluído: %s", result)
    return result


@celery_app.task(name="app.worker.tasks.broadcast_platform_announcement", bind=True)
def broadcast_platform_announcement(self, subject: str, body: str, channels: list[str], created_by: int = None):
    """Comunicado do super-admin → todas as escolas ativas (e-mail e/ou WhatsApp).

    Disparado via .delay() pelo endpoint /admin/notification-broadcast. Assíncrono
    porque pode crescer para centenas de tenants e o WhatsApp é lento (retry embutido).
    Grava um NotificationLog por tenant×canal (template=PLATFORM_BROADCAST).
    """
    import html as _html

    want_email = "email" in channels
    want_whatsapp = "whatsapp" in channels
    escaped = _html.escape(body).replace("\n", "<br>")
    email_html = _platform_email_layout(
        f'<div style="color:#374151;line-height:1.6;font-size:15px;">{escaped}</div>'
    ) if want_email else None

    sent_email = sent_whatsapp = failed = 0
    with system_session() as session:
        tenants = session.exec(select(Tenant).where(Tenant.is_active == True)).all()  # noqa: E712
        for tenant in tenants:
            try:
                if want_email and tenant.contact_email:
                    ok, error = email_service.send_raw(tenant.contact_email, f"[Bazarof] {subject}", email_html)
                    _log_notification(
                        session, tenant.id, NotificationChannel.EMAIL, NotificationTemplate.PLATFORM_BROADCAST,
                        ok, error, ref_type="broadcast", ref_id=0, recipient_email=tenant.contact_email,
                    )
                    sent_email += ok
                    failed += not ok
                if want_whatsapp and tenant.phone:
                    ok, error = waha_service.send_raw(tenant.phone, f"*{subject}*\n\n{body}")
                    _log_notification(
                        session, tenant.id, NotificationChannel.WHATSAPP, NotificationTemplate.PLATFORM_BROADCAST,
                        ok, error, ref_type="broadcast", ref_id=0, recipient_phone=tenant.phone,
                    )
                    sent_whatsapp += ok
                    failed += not ok
                session.commit()
            except Exception as exc:  # noqa: BLE001
                logger.exception("Erro no broadcast p/ tenant=%d: %s", tenant.id, exc)
                failed += 1
                session.rollback()

    result = {"tenants": len(tenants), "sent_email": sent_email, "sent_whatsapp": sent_whatsapp, "failed": failed}
    logger.info("broadcast_platform_announcement concluído: %s", result)
    return result


# ---------------------------------------------------------------------------
# Reenvio de WhatsApp que falhou por timeout transitório do WAHA
# ---------------------------------------------------------------------------

# Marcadores no error_detail que indicam falha TRANSITÓRIA (vale re-tentar):
# timeout/rede + sessão morta do WAHA (Chromium travado, recuperável).
_WA_RETRYABLE_MARKERS = (
    "timed out", "timeout", "network", "connection", "connect",
    "target closed", "targetclose", "protocol error",
    "session status is not as expected",
    "waha http 5", "waha http 408", "waha http 429",
)

# template → (função de re-render em notification_service, ref_type esperado).
# Só templates TRANSACIONAIS reconstruíveis via ref_id. ANNOUNCEMENT e
# PLATFORM_BROADCAST (texto livre, não persistido) ficam de fora de propósito.
_WA_RETRY_RENDERERS = {
    NotificationTemplate.LESSON_REMINDER:            ("send_lesson_reminder_whatsapp", "lesson"),
    NotificationTemplate.INVOICE:                    ("send_invoice_whatsapp", "invoice"),
    NotificationTemplate.INVOICE_REMINDER:           ("send_invoice_reminder_whatsapp", "invoice"),
    NotificationTemplate.PAYMENT_CONFIRMATION:       ("send_payment_confirmation_whatsapp", "invoice"),
    NotificationTemplate.WELCOME:                    ("send_welcome_whatsapp", "student"),
    NotificationTemplate.CONTRACT_RENEWAL:           ("send_contract_renewal_whatsapp", "contract"),
    NotificationTemplate.CONTRACT_SIGNATURE_REQUEST: ("send_contract_signature_request_whatsapp", "contract"),
}


def _wa_error_is_retryable(error_detail: Optional[str]) -> bool:
    if not error_detail:
        return False
    p = error_detail.lower()
    return any(m in p for m in _WA_RETRYABLE_MARKERS)


@celery_app.task(name="app.worker.tasks.retry_failed_whatsapp", bind=True)
def retry_failed_whatsapp(self, max_retry: int = 6, min_age_minutes: int = 5, limit: int = 50):
    """Reenvia mensagens de WhatsApp que falharam por timeout transitório do WAHA.

    Critérios do log candidato:
      - channel == WHATSAPP, status == FAILED
      - retry_count < max_retry (teto — evita loop infinito)
      - sent_at <= min_age_minutes atrás (não retenta no mesmo minuto da falha)
      - error_detail casa marcador transitório (timeout/rede/sessão morta)
      - template reconstruível via ref_id (mapa _WA_RETRY_RENDERERS)

    Ordena por sent_at ASC e limita o batch (garante progresso, não trava sempre
    nos mesmos). Reusa as funções send_*_whatsapp do service (re-render via ref_id)
    e a dedup _already_notified (que só conta SENT) para não duplicar entregas.
    """
    cutoff = datetime.utcnow() - timedelta(minutes=min_age_minutes)
    reenviados = esgotados = pulados = sem_regra = 0

    with system_session() as session:
        candidates = session.exec(
            select(NotificationLog)
            .where(
                NotificationLog.channel == NotificationChannel.WHATSAPP,
                NotificationLog.status == NotificationStatus.FAILED,
                NotificationLog.retry_count < max_retry,
                NotificationLog.sent_at <= cutoff,
            )
            .order_by(NotificationLog.sent_at.asc())
            .limit(limit)
        ).all()

        for log in candidates:
            # Erro permanente (número inválido, HTTP 4xx não-transitório) → esgota
            # já para sair da fila sem gastar tentativa real.
            if not _wa_error_is_retryable(log.error_detail):
                log.retry_count = max_retry
                session.add(log)
                session.commit()
                esgotados += 1
                continue

            renderer = _WA_RETRY_RENDERERS.get(log.template)
            if not renderer or log.ref_id is None:
                # Template não reconstruível (announcement/broadcast) ou sem ref.
                log.retry_count = max_retry
                session.add(log)
                session.commit()
                sem_regra += 1
                continue

            fn_name, ref_type = renderer

            # Dedup: se já houve SENT recente para este ref, não reenviar.
            if _already_notified(session, log.tenant_id, log.template, ref_type, log.ref_id, within_hours=6):
                log.retry_count = max_retry
                session.add(log)
                session.commit()
                pulados += 1
                continue

            # Incrementa ANTES de enviar (loop-safe: mesmo se morrer no envio, subiu).
            prev_count = log.retry_count
            log.retry_count = prev_count + 1
            session.add(log)
            session.commit()

            fn = getattr(notification_service, fn_name)
            try:
                # Assinatura uniforme: (ref_id, tenant_id, user_id, session).
                result = fn(log.ref_id, log.tenant_id, None, session)
            except notification_service.NotificationError as exc:
                # Guard de negócio (aula não-SCHEDULED, invoice paga, etc.) → desistir.
                logger.info("retry_failed_whatsapp: %s ref=%s não aplicável: %s",
                            log.template, log.ref_id, exc.message)
                log.retry_count = max_retry
                session.add(log)
                session.commit()
                esgotados += 1
                continue
            except Exception as exc:  # noqa: BLE001
                logger.warning("retry_failed_whatsapp: erro reenviando %s ref=%s: %s",
                               log.template, log.ref_id, str(exc)[:150])
                session.rollback()
                continue

            # A função send_*_whatsapp criou um NOVO log (SENT ou FAILED).
            # Se FAILED, propaga o contador para o novo log (teto global por mensagem).
            if not result.sent:
                new_log = session.exec(
                    select(NotificationLog).where(
                        NotificationLog.tenant_id == log.tenant_id,
                        NotificationLog.template == log.template,
                        NotificationLog.channel == NotificationChannel.WHATSAPP,
                        NotificationLog.ref_id == log.ref_id,
                        NotificationLog.status == NotificationStatus.FAILED,
                    ).order_by(NotificationLog.sent_at.desc()).limit(1)
                ).first()
                if new_log and new_log.id != log.id:
                    new_log.retry_count = prev_count + 1
                    session.add(new_log)
                    session.commit()
            reenviados += 1

    result = {"reenviados": reenviados, "esgotados": esgotados, "pulados_dedup": pulados, "sem_regra": sem_regra}
    logger.info("retry_failed_whatsapp concluído: %s", result)
    return result


# ---------------------------------------------------------------------------
# E-mail recebido em @bazarof.com.br → encaminhar para INBOUND_FORWARD_TO
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.forward_inbound_email", bind=True, max_retries=6)
def forward_inbound_email(self, email_id: str):
    """Encaminha um e-mail recebido (ver app/services/inbound_email.py).

    Erro transitório (rede, 5xx, 429) → retry com backoff 1, 2, 4, 8, 16, 32 min.
    Erro permanente → loga e desiste (o e-mail continua no painel do Resend).
    """
    from app.services.inbound_email import ForwardError, forward_received_email

    try:
        return forward_received_email(email_id)
    except ForwardError as exc:
        if exc.transient and self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))
        logger.error("forward_inbound_email %s falhou (definitivo): %s", email_id, exc)
        return ""


# ---------------------------------------------------------------------------
# Ferramentas grátis do site: "Receber por e-mail"
# ---------------------------------------------------------------------------

@celery_app.task(name="app.worker.tasks.send_tool_policy_email")
def send_tool_policy_email(lead_id: int, politica: dict):
    """Envia a política gerada no site (ver app/services/tool_leads.py).

    Sem retry da task: o envio já tenta 3 vezes em erro transitório, e quem
    pediu pode pedir de novo (ou copiar/baixar na própria página).
    """
    from app.services.tool_leads import send_policy_email

    with system_session() as session:
        return send_policy_email(session, lead_id, politica)


@celery_app.task(name="app.worker.tasks.send_tool_calc_email")
def send_tool_calc_email(lead_id: int, calculo: dict):
    """Envia o resultado da calculadora de faturamento (mesma política de retry acima)."""
    from app.services.tool_leads import send_calculo_email

    with system_session() as session:
        return send_calculo_email(session, lead_id, calculo)

