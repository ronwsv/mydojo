"""
Serviço de notificações — lógica de negócio desacoplada do router.

Responsabilidades:
  - Buscar e validar entidades (lesson, invoice, student, contract, tenant)
  - Decidir canal e template (customizado vs padrão)
  - Chamar email_service / waha_service
  - Gravar NotificationLog
  - Retornar resultado sem depender de FastAPI

O router apenas autentica, chama o serviço e retorna HTTP.
"""

import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from sqlmodel import Session, select

from app.core.timezone import format_sp, today_sp
from app.models.contract import Contract
from app.models.financial import Invoice, InvoiceStatus
from app.models.notification import (
    NotificationChannel,
    NotificationLog,
    NotificationStatus,
    NotificationTemplate,
    TenantNotificationConfig,
)
from app.models.schedule import Lesson, LessonStatus
from app.models.student import Student, StudentStatus
from app.models.tenant import Tenant
from app.schemas.notifications import AnnouncementResult, BulkReminderResult, NotificationResult
from app.services.notifications import FOOTER_SCHOOL, _base_layout, email_service
from app.services.waha import waha_service

import html as _html

logger = logging.getLogger(__name__)

_DEFAULT_CONFIGS: dict[NotificationTemplate, dict] = {
    NotificationTemplate.WELCOME:                    {"email_enabled": True,  "whatsapp_enabled": False},
    NotificationTemplate.LESSON_REMINDER:            {"email_enabled": True,  "whatsapp_enabled": False},
    NotificationTemplate.INVOICE:                    {"email_enabled": True,  "whatsapp_enabled": False},
    NotificationTemplate.INVOICE_REMINDER:           {"email_enabled": True,  "whatsapp_enabled": False},
    NotificationTemplate.PAYMENT_CONFIRMATION:       {"email_enabled": True,  "whatsapp_enabled": False},
    NotificationTemplate.CONTRACT_SIGNATURE_REQUEST: {"email_enabled": True,  "whatsapp_enabled": True},
    NotificationTemplate.CONTRACT_RENEWAL:           {"email_enabled": True,  "whatsapp_enabled": False},
    NotificationTemplate.TRIAL_EXPIRING:             {"email_enabled": True,  "whatsapp_enabled": False},
    # Escola → Alunos: comunicado livre (canais escolhidos no envio).
    NotificationTemplate.ANNOUNCEMENT:               {"email_enabled": True,  "whatsapp_enabled": True},
    # Plataforma → Escola (sem WhatsApp por enquanto, owner usa e-mail).
    NotificationTemplate.PLATFORM_PAYMENT_FAILED:    {"email_enabled": True,  "whatsapp_enabled": False},
    NotificationTemplate.PLATFORM_WELCOME:           {"email_enabled": True,  "whatsapp_enabled": False},
    NotificationTemplate.PLATFORM_BROADCAST:         {"email_enabled": True,  "whatsapp_enabled": True},
}


# ---------------------------------------------------------------------------
# Erros de domínio (sem depender de FastAPI)
# ---------------------------------------------------------------------------

class NotificationError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _get_tenant_name(tenant_id: int, session: Session) -> str:
    tenant = session.get(Tenant, tenant_id)
    return tenant.name if tenant and hasattr(tenant, "name") else "Bazarof"


def _log(
    session: Session,
    tenant_id: int,
    channel: NotificationChannel,
    template: NotificationTemplate,
    ok: bool,
    error: Optional[str],
    recipient_email: Optional[str] = None,
    recipient_phone: Optional[str] = None,
    ref_type: Optional[str] = None,
    ref_id: Optional[int] = None,
    created_by: Optional[int] = None,
) -> NotificationLog:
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
        created_by=created_by,
    )
    session.add(log)
    session.commit()
    return log


def _already_reminded(lesson_id: int, tenant_id: int, session: Session, within_hours: int = 6) -> bool:
    cutoff = datetime.utcnow() - timedelta(hours=within_hours)
    existing = session.exec(
        select(NotificationLog).where(
            NotificationLog.tenant_id == tenant_id,
            NotificationLog.template == NotificationTemplate.LESSON_REMINDER,
            NotificationLog.ref_type == "lesson",
            NotificationLog.ref_id == lesson_id,
            NotificationLog.status == NotificationStatus.SENT,
            NotificationLog.sent_at >= cutoff,
        )
    ).first()
    return existing is not None


def _substitute_vars(template: str, vars: dict) -> str:
    try:
        return template.format_map(vars)
    except (KeyError, ValueError):
        return template


def _get_global_config(event_type: NotificationTemplate, session: Session) -> Optional[TenantNotificationConfig]:
    return session.exec(
        select(TenantNotificationConfig).where(
            TenantNotificationConfig.tenant_id.is_(None),
            TenantNotificationConfig.event_type == event_type,
        )
    ).first()


_GLOBAL_TEMPLATE_DEFAULTS: dict[NotificationTemplate, dict] = {}


def get_or_create_global_config(
    event_type: NotificationTemplate,
    session: Session,
    defaults: Optional[dict] = None,
) -> TenantNotificationConfig:
    """Retorna (ou cria) o template global da plataforma para o evento dado.

    `defaults` permite que o endpoint injete subject/whatsapp_text padrão sem
    criar uma dependência circular entre service e endpoint.
    """
    cfg = _get_global_config(event_type, session)
    if cfg:
        return cfg
    d = defaults or {}
    cfg = TenantNotificationConfig(
        tenant_id=None,
        event_type=event_type,
        email_enabled=True,
        whatsapp_enabled=False,
        custom_email_subject=d.get("default_email_subject"),
        custom_email_html=None,
        custom_whatsapp_text=d.get("default_whatsapp_text"),
    )
    session.add(cfg)
    session.commit()
    session.refresh(cfg)
    return cfg


def get_or_create_config(tenant_id: int, event_type: NotificationTemplate, session: Session) -> TenantNotificationConfig:
    """
    Retorna config do tenant. Se não existir, usa o template global (tenant_id IS NULL)
    como base — herdando subject, html e whatsapp_text do super-admin.
    """
    cfg = session.exec(
        select(TenantNotificationConfig).where(
            TenantNotificationConfig.tenant_id == tenant_id,
            TenantNotificationConfig.event_type == event_type,
        )
    ).first()
    if cfg:
        return cfg

    # Herda do template global se existir
    global_cfg = _get_global_config(event_type, session)
    defaults = _DEFAULT_CONFIGS[event_type]
    cfg = TenantNotificationConfig(
        tenant_id=tenant_id,
        event_type=event_type,
        email_enabled=global_cfg.email_enabled if global_cfg else defaults["email_enabled"],
        whatsapp_enabled=global_cfg.whatsapp_enabled if global_cfg else defaults["whatsapp_enabled"],
        custom_email_subject=global_cfg.custom_email_subject if global_cfg else None,
        custom_email_html=global_cfg.custom_email_html if global_cfg else None,
        custom_whatsapp_text=global_cfg.custom_whatsapp_text if global_cfg else None,
    )
    session.add(cfg)
    session.commit()
    session.refresh(cfg)
    return cfg


def _get_lesson(lesson_id: int, tenant_id: int, session: Session) -> Lesson:
    lesson = session.exec(
        select(Lesson).where(Lesson.id == lesson_id, Lesson.tenant_id == tenant_id)
    ).first()
    if not lesson:
        raise NotificationError("Aula não encontrada.", 404)
    return lesson


def _get_invoice(invoice_id: int, tenant_id: int, session: Session) -> Invoice:
    invoice = session.exec(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == tenant_id)
    ).first()
    if not invoice:
        raise NotificationError("Fatura não encontrada.", 404)
    return invoice


def _get_student_with_email(student_id: int, session: Session) -> Student:
    student = session.get(Student, student_id)
    if not student or not student.email:
        raise NotificationError("Aluno não possui e-mail cadastrado.", 422)
    return student


def _get_student_with_phone(student_id: int, session: Session) -> Student:
    student = session.get(Student, student_id)
    if not student or not student.phone:
        raise NotificationError("Aluno não possui telefone cadastrado.", 422)
    return student


def _get_contract(contract_id: int, tenant_id: int, session: Session) -> Contract:
    contract = session.exec(
        select(Contract).where(Contract.id == contract_id, Contract.tenant_id == tenant_id)
    ).first()
    if not contract:
        raise NotificationError("Contrato não encontrado.", 404)
    return contract


# ---------------------------------------------------------------------------
# Lembretes de aula — Email
# ---------------------------------------------------------------------------

def _lesson_vars(lesson, student, tenant_name: str) -> dict:
    return {
        "nome_aluno": student.full_name,
        "escola": tenant_name,
        "data_aula": format_sp(lesson.scheduled_at, "%d/%m/%Y às %H:%M"),
        "duracao": str(lesson.duration_minutes),
        "tipo_aula": lesson.lesson_type.value,
        "link_aula": lesson.online_link or "",
    }


def send_lesson_reminder_email(
    lesson_id: int, tenant_id: int, user_id: int, session: Session,
    teacher_id: Optional[int] = None,
    override_recipient: Optional[str] = None,
    skip_log: bool = False,
) -> NotificationResult:
    """Envia o lembrete da aula por email.

    Parâmetros opcionais:
      - override_recipient: redireciona o envio pra outro email (usado pelo
        endpoint /remind-self pro professor receber e validar o horário sem
        spammar o aluno).
      - skip_log: não grava em NotificationLog (testes pra mim não devem
        contar nas métricas de notificações enviadas pro aluno).
    """
    lesson = _get_lesson(lesson_id, tenant_id, session)

    if teacher_id is not None and lesson.teacher_id != teacher_id:
        raise NotificationError("Acesso negado.", 403)
    if lesson.status != LessonStatus.SCHEDULED:
        raise NotificationError("Lembretes só podem ser enviados para aulas com status SCHEDULED.")

    student = _get_student_with_email(lesson.student_id, session)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.LESSON_REMINDER, session)

    recipient = override_recipient or student.email

    if cfg.custom_email_html and cfg.custom_email_subject:
        vars_map = _lesson_vars(lesson, student, tenant_name)
        ok, error = email_service.send_raw(
            recipient,
            _substitute_vars(cfg.custom_email_subject, vars_map),
            _substitute_vars(cfg.custom_email_html, vars_map),
        )
    else:
        ok, error = email_service.send_lesson_reminder(
            to=recipient,
            student_name=student.full_name,
            lesson_dt=lesson.scheduled_at,
            duration_minutes=lesson.duration_minutes,
            lesson_type=lesson.lesson_type.value,
            tenant_name=tenant_name,
            online_link=lesson.online_link,
        )
    if not skip_log:
        _log(session, tenant_id, NotificationChannel.EMAIL, NotificationTemplate.LESSON_REMINDER,
             ok, error, recipient_email=recipient, ref_type="lesson", ref_id=lesson_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.EMAIL, recipient=recipient, error=error)


def send_bulk_lesson_reminders_email(
    tenant_id: int, user_id: int, hours_ahead: int, session: Session,
) -> BulkReminderResult:
    now = datetime.utcnow()
    deadline = now + timedelta(hours=hours_ahead)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.LESSON_REMINDER, session)

    upcoming = session.exec(
        select(Lesson).where(
            Lesson.tenant_id == tenant_id,
            Lesson.status == LessonStatus.SCHEDULED,
            Lesson.scheduled_at >= now,
            Lesson.scheduled_at <= deadline,
        )
    ).all()

    student_ids = list({l.student_id for l in upcoming})
    student_map: dict[int, Student] = {}
    if student_ids:
        for s in session.exec(select(Student).where(Student.id.in_(student_ids))).all():
            student_map[s.id] = s

    sent = failed = skipped = eligible = 0
    for lesson in upcoming:
        student = student_map.get(lesson.student_id)
        if not student or not student.email:
            continue
        eligible += 1
        if _already_reminded(lesson.id, tenant_id, session):
            skipped += 1
            continue

        if cfg.custom_email_html and cfg.custom_email_subject:
            vars_map = _lesson_vars(lesson, student, tenant_name)
            ok, error = email_service.send_raw(
                student.email,
                _substitute_vars(cfg.custom_email_subject, vars_map),
                _substitute_vars(cfg.custom_email_html, vars_map),
            )
        else:
            ok, error = email_service.send_lesson_reminder(
                to=student.email,
                student_name=student.full_name,
                lesson_dt=lesson.scheduled_at,
                duration_minutes=lesson.duration_minutes,
                lesson_type=lesson.lesson_type.value,
                tenant_name=tenant_name,
                online_link=lesson.online_link,
            )
        _log(session, tenant_id, NotificationChannel.EMAIL, NotificationTemplate.LESSON_REMINDER,
             ok, error, recipient_email=student.email, ref_type="lesson", ref_id=lesson.id, created_by=user_id)
        sent += ok
        failed += not ok

    logger.info("Lembretes e-mail em lote tenant_id=%d: %d elegíveis, %d enviados, %d falhas, %d pulados",
                tenant_id, eligible, sent, failed, skipped)
    return BulkReminderResult(total_eligible=eligible, sent=sent, failed=failed, skipped=skipped)


# ---------------------------------------------------------------------------
# Lembretes de aula — WhatsApp
# ---------------------------------------------------------------------------

def send_lesson_reminder_whatsapp(
    lesson_id: int, tenant_id: int, user_id: int, session: Session,
    teacher_id: Optional[int] = None,
) -> NotificationResult:
    lesson = _get_lesson(lesson_id, tenant_id, session)

    if teacher_id is not None and lesson.teacher_id != teacher_id:
        raise NotificationError("Acesso negado.", 403)
    if lesson.status != LessonStatus.SCHEDULED:
        raise NotificationError("Lembretes só podem ser enviados para aulas com status SCHEDULED.")

    student = _get_student_with_phone(lesson.student_id, session)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.LESSON_REMINDER, session)

    if cfg.custom_whatsapp_text:
        vars_map = _lesson_vars(lesson, student, tenant_name)
        ok, error = waha_service.send_raw(student.phone, _substitute_vars(cfg.custom_whatsapp_text, vars_map))
    else:
        ok, error = waha_service.send_lesson_reminder(
            to=student.phone,
            student_name=student.full_name,
            lesson_dt=lesson.scheduled_at,
            duration_minutes=lesson.duration_minutes,
            lesson_type=lesson.lesson_type.value,
            tenant_name=tenant_name,
            online_link=lesson.online_link,
        )
    _log(session, tenant_id, NotificationChannel.WHATSAPP, NotificationTemplate.LESSON_REMINDER,
         ok, error, recipient_phone=student.phone, ref_type="lesson", ref_id=lesson_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.WHATSAPP, recipient=student.phone, error=error)


def send_bulk_lesson_reminders_whatsapp(
    tenant_id: int, user_id: int, hours_ahead: int, session: Session,
) -> BulkReminderResult:
    now = datetime.utcnow()
    deadline = now + timedelta(hours=hours_ahead)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.LESSON_REMINDER, session)

    upcoming = session.exec(
        select(Lesson).where(
            Lesson.tenant_id == tenant_id,
            Lesson.status == LessonStatus.SCHEDULED,
            Lesson.scheduled_at >= now,
            Lesson.scheduled_at <= deadline,
        )
    ).all()

    student_ids = list({l.student_id for l in upcoming})
    student_map: dict[int, Student] = {}
    if student_ids:
        for s in session.exec(select(Student).where(Student.id.in_(student_ids))).all():
            student_map[s.id] = s

    sent = failed = skipped = eligible = 0
    for lesson in upcoming:
        student = student_map.get(lesson.student_id)
        if not student or not student.phone:
            continue
        eligible += 1
        if _already_reminded(lesson.id, tenant_id, session):
            skipped += 1
            continue

        if cfg.custom_whatsapp_text:
            vars_map = _lesson_vars(lesson, student, tenant_name)
            ok, error = waha_service.send_raw(student.phone, _substitute_vars(cfg.custom_whatsapp_text, vars_map))
        else:
            ok, error = waha_service.send_lesson_reminder(
                to=student.phone,
                student_name=student.full_name,
                lesson_dt=lesson.scheduled_at,
                duration_minutes=lesson.duration_minutes,
                lesson_type=lesson.lesson_type.value,
                tenant_name=tenant_name,
                online_link=lesson.online_link,
            )
        _log(session, tenant_id, NotificationChannel.WHATSAPP, NotificationTemplate.LESSON_REMINDER,
             ok, error, recipient_phone=student.phone, ref_type="lesson", ref_id=lesson.id, created_by=user_id)
        sent += ok
        failed += not ok

    logger.info("Lembretes WhatsApp em lote tenant_id=%d: %d elegíveis, %d enviados, %d falhas, %d pulados",
                tenant_id, eligible, sent, failed, skipped)
    return BulkReminderResult(total_eligible=eligible, sent=sent, failed=failed, skipped=skipped)


# ---------------------------------------------------------------------------
# Notificações financeiras — Email
# ---------------------------------------------------------------------------

def _invoice_vars(invoice, student, tenant_name: str) -> dict:
    return {
        "nome_aluno": student.full_name,
        "escola": tenant_name,
        "valor": f"R$ {invoice.amount:.2f}",
        "vencimento": invoice.due_date.strftime("%d/%m/%Y"),
        "mes_referencia": invoice.reference_month or "",
    }


def send_invoice_email(invoice_id: int, tenant_id: int, user_id: int, session: Session) -> NotificationResult:
    invoice = _get_invoice(invoice_id, tenant_id, session)
    if invoice.status not in (InvoiceStatus.PENDING,):
        raise NotificationError("Só é possível enviar faturas com status PENDING.")
    student = _get_student_with_email(invoice.student_id, session)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.INVOICE, session)

    if cfg.custom_email_html and cfg.custom_email_subject:
        vars_map = _invoice_vars(invoice, student, tenant_name)
        ok, error = email_service.send_raw(
            student.email,
            _substitute_vars(cfg.custom_email_subject, vars_map),
            _substitute_vars(cfg.custom_email_html, vars_map),
        )
    else:
        # Política de cobrança snapshot da fatura (ver Invoice.discount_rate etc).
        # Fallback pro Student.default_* só pra cobrir faturas legacy criadas
        # antes da migração — novas já gravam o snapshot direto.
        ok, error = email_service.send_invoice(
            to=student.email, student_name=student.full_name,
            amount=invoice.amount, due_date=invoice.due_date,
            tenant_name=tenant_name, reference_month=invoice.reference_month,
            pix_copy_paste=invoice.asaas_pix_copy_paste, invoice_url=invoice.asaas_invoice_url,
            discount_rate=invoice.discount_rate if invoice.discount_rate is not None else student.default_discount_rate,
            discount_days=invoice.discount_days if invoice.discount_days is not None else student.default_discount_days,
            fine_rate=invoice.fine_rate if invoice.fine_rate is not None else student.default_fine_rate,
            interest_rate=invoice.interest_rate if invoice.interest_rate is not None else student.default_interest_rate,
        )
    _log(session, tenant_id, NotificationChannel.EMAIL, NotificationTemplate.INVOICE,
         ok, error, recipient_email=student.email, ref_type="invoice", ref_id=invoice_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.EMAIL, recipient=student.email, error=error)


def send_invoice_reminder_email(invoice_id: int, tenant_id: int, user_id: Optional[int], session: Session) -> NotificationResult:
    invoice = _get_invoice(invoice_id, tenant_id, session)
    if invoice.status not in (InvoiceStatus.PENDING, InvoiceStatus.OVERDUE):
        raise NotificationError("Lembretes só podem ser enviados para faturas PENDING ou OVERDUE.")
    student = _get_student_with_email(invoice.student_id, session)
    days_overdue = max(0, (today_sp() - invoice.due_date).days)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.INVOICE_REMINDER, session)

    if cfg.custom_email_html and cfg.custom_email_subject:
        vars_map = {**_invoice_vars(invoice, student, tenant_name), "dias_atraso": str(days_overdue)}
        ok, error = email_service.send_raw(
            student.email,
            _substitute_vars(cfg.custom_email_subject, vars_map),
            _substitute_vars(cfg.custom_email_html, vars_map),
        )
    else:
        ok, error = email_service.send_invoice_reminder(
            to=student.email, student_name=student.full_name,
            amount=invoice.amount, due_date=invoice.due_date,
            days_overdue=days_overdue, tenant_name=tenant_name,
        )
    _log(session, tenant_id, NotificationChannel.EMAIL, NotificationTemplate.INVOICE_REMINDER,
         ok, error, recipient_email=student.email, ref_type="invoice", ref_id=invoice_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.EMAIL, recipient=student.email, error=error)


def send_payment_confirmation_email(invoice_id: int, tenant_id: int, user_id: Optional[int], session: Session) -> NotificationResult:
    invoice = _get_invoice(invoice_id, tenant_id, session)
    if invoice.status not in (InvoiceStatus.PAID,):
        raise NotificationError("Confirmação de pagamento só pode ser enviada para faturas PAID.")
    student = _get_student_with_email(invoice.student_id, session)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.PAYMENT_CONFIRMATION, session)
    paid_at = invoice.paid_at or datetime.utcnow()

    if cfg.custom_email_html and cfg.custom_email_subject:
        vars_map = {
            "nome_aluno": student.full_name, "escola": tenant_name,
            "valor": f"R$ {invoice.amount:.2f}",
            "data_pagamento": format_sp(paid_at, "%d/%m/%Y às %H:%M"),
            "mes_referencia": invoice.reference_month or "",
        }
        ok, error = email_service.send_raw(
            student.email,
            _substitute_vars(cfg.custom_email_subject, vars_map),
            _substitute_vars(cfg.custom_email_html, vars_map),
        )
    else:
        ok, error = email_service.send_payment_confirmation(
            to=student.email, student_name=student.full_name,
            amount=invoice.amount, paid_at=paid_at, tenant_name=tenant_name,
        )
    _log(session, tenant_id, NotificationChannel.EMAIL, NotificationTemplate.PAYMENT_CONFIRMATION,
         ok, error, recipient_email=student.email, ref_type="invoice", ref_id=invoice_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.EMAIL, recipient=student.email, error=error)


# ---------------------------------------------------------------------------
# Notificações financeiras — WhatsApp
# ---------------------------------------------------------------------------

def send_invoice_whatsapp(invoice_id: int, tenant_id: int, user_id: int, session: Session) -> NotificationResult:
    invoice = _get_invoice(invoice_id, tenant_id, session)
    if invoice.status not in (InvoiceStatus.PENDING,):
        raise NotificationError("Só é possível enviar faturas com status PENDING.")
    student = _get_student_with_phone(invoice.student_id, session)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.INVOICE, session)

    if cfg.custom_whatsapp_text:
        vars_map = _invoice_vars(invoice, student, tenant_name)
        ok, error = waha_service.send_raw(student.phone, _substitute_vars(cfg.custom_whatsapp_text, vars_map))
    else:
        ok, error = waha_service.send_invoice(
            to=student.phone, student_name=student.full_name,
            amount=invoice.amount, due_date=invoice.due_date,
            tenant_name=tenant_name, reference_month=invoice.reference_month,
            pix_copy_paste=invoice.asaas_pix_copy_paste, invoice_url=invoice.asaas_invoice_url,
        )
    _log(session, tenant_id, NotificationChannel.WHATSAPP, NotificationTemplate.INVOICE,
         ok, error, recipient_phone=student.phone, ref_type="invoice", ref_id=invoice_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.WHATSAPP, recipient=student.phone, error=error)


def send_invoice_reminder_whatsapp(invoice_id: int, tenant_id: int, user_id: int, session: Session) -> NotificationResult:
    invoice = _get_invoice(invoice_id, tenant_id, session)
    if invoice.status not in (InvoiceStatus.PENDING, InvoiceStatus.OVERDUE):
        raise NotificationError("Lembretes só podem ser enviados para faturas PENDING ou OVERDUE.")
    student = _get_student_with_phone(invoice.student_id, session)
    days_overdue = max(0, (today_sp() - invoice.due_date).days)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.INVOICE_REMINDER, session)

    if cfg.custom_whatsapp_text:
        vars_map = {**_invoice_vars(invoice, student, tenant_name), "dias_atraso": str(days_overdue)}
        ok, error = waha_service.send_raw(student.phone, _substitute_vars(cfg.custom_whatsapp_text, vars_map))
    else:
        ok, error = waha_service.send_invoice_reminder(
            to=student.phone, student_name=student.full_name,
            amount=invoice.amount, due_date=invoice.due_date,
            days_overdue=days_overdue, tenant_name=tenant_name,
        )
    _log(session, tenant_id, NotificationChannel.WHATSAPP, NotificationTemplate.INVOICE_REMINDER,
         ok, error, recipient_phone=student.phone, ref_type="invoice", ref_id=invoice_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.WHATSAPP, recipient=student.phone, error=error)


def send_payment_confirmation_whatsapp(invoice_id: int, tenant_id: int, user_id: int, session: Session) -> NotificationResult:
    invoice = _get_invoice(invoice_id, tenant_id, session)
    if invoice.status not in (InvoiceStatus.PAID,):
        raise NotificationError("Confirmação de pagamento só pode ser enviada para faturas PAID.")
    student = _get_student_with_phone(invoice.student_id, session)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.PAYMENT_CONFIRMATION, session)

    if cfg.custom_whatsapp_text:
        vars_map = {
            "nome_aluno": student.full_name, "escola": tenant_name,
            "valor": f"R$ {invoice.amount:.2f}",
            "data_pagamento": format_sp(invoice.paid_at or datetime.utcnow(), "%d/%m/%Y às %H:%M"),
            "mes_referencia": invoice.reference_month or "",
        }
        ok, error = waha_service.send_raw(student.phone, _substitute_vars(cfg.custom_whatsapp_text, vars_map))
    else:
        ok, error = waha_service.send_payment_confirmation(
            to=student.phone, student_name=student.full_name,
            amount=invoice.amount, reference_month=invoice.reference_month, tenant_name=tenant_name,
        )
    _log(session, tenant_id, NotificationChannel.WHATSAPP, NotificationTemplate.PAYMENT_CONFIRMATION,
         ok, error, recipient_phone=student.phone, ref_type="invoice", ref_id=invoice_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.WHATSAPP, recipient=student.phone, error=error)


# ---------------------------------------------------------------------------
# Boas-vindas
# ---------------------------------------------------------------------------

def send_welcome_email(student_id: int, tenant_id: int, user_id: int, session: Session) -> NotificationResult:
    student = session.exec(
        select(Student).where(Student.id == student_id, Student.tenant_id == tenant_id, Student.is_active == True)
    ).first()
    if not student:
        raise NotificationError("Aluno não encontrado.", 404)
    if not student.email:
        raise NotificationError("Aluno não possui e-mail cadastrado.", 422)

    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.WELCOME, session)

    if cfg.custom_email_html and cfg.custom_email_subject:
        vars_map = {"nome_aluno": student.full_name, "escola": tenant_name}
        ok, error = email_service.send_raw(
            student.email,
            _substitute_vars(cfg.custom_email_subject, vars_map),
            _substitute_vars(cfg.custom_email_html, vars_map),
        )
    else:
        ok, error = email_service.send_welcome(to=student.email, student_name=student.full_name, tenant_name=tenant_name)
    _log(session, tenant_id, NotificationChannel.EMAIL, NotificationTemplate.WELCOME,
         ok, error, recipient_email=student.email, ref_type="student", ref_id=student_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.EMAIL, recipient=student.email, error=error)


def send_welcome_whatsapp(student_id: int, tenant_id: int, user_id: int, session: Session) -> NotificationResult:
    student = session.exec(
        select(Student).where(Student.id == student_id, Student.tenant_id == tenant_id, Student.is_active == True)
    ).first()
    if not student:
        raise NotificationError("Aluno não encontrado.", 404)
    if not student.phone:
        raise NotificationError("Aluno não possui telefone cadastrado.", 422)

    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.WELCOME, session)

    if cfg.custom_whatsapp_text:
        vars_map = {"nome_aluno": student.full_name, "escola": tenant_name}
        ok, error = waha_service.send_raw(student.phone, _substitute_vars(cfg.custom_whatsapp_text, vars_map))
    else:
        ok, error = waha_service.send_welcome(to=student.phone, student_name=student.full_name, tenant_name=tenant_name)
    _log(session, tenant_id, NotificationChannel.WHATSAPP, NotificationTemplate.WELCOME,
         ok, error, recipient_phone=student.phone, ref_type="student", ref_id=student_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.WHATSAPP, recipient=student.phone, error=error)


# ---------------------------------------------------------------------------
# Confirmação de contrato assinado
# ---------------------------------------------------------------------------

def _signed_contract_attachment(contract) -> Optional[list[tuple[str, bytes]]]:
    """Monta o anexo do PDF assinado, ou None se ele ainda não existir em disco.

    O anexo é opcional de propósito: se o DocuSeal ainda não gerou o arquivo
    (leva alguns segundos após a assinatura), o e-mail sai mesmo assim, só
    que sem a cópia. Melhor avisar sem anexo do que não avisar.
    """
    if not contract.signed_pdf_path:
        return None
    pdf_file = Path("/app/uploads") / contract.signed_pdf_path
    if not pdf_file.exists():
        return None
    safe_title = "".join(c for c in contract.title if c.isalnum() or c in " -_").strip()
    return [(f"Contrato_Assinado_{safe_title}.pdf", pdf_file.read_bytes())]


def send_contract_signed_email(contract_id: int, tenant_id: int, session: Session) -> NotificationResult:
    """Notifica o aluno quando o contrato é assinado via DocuSeal.

    Envia a via assinada em anexo para o aluno e uma cópia para a escola
    (professor), de modo que os dois lados fiquem com o documento sem
    precisar entrar no sistema.
    """
    contract = _get_contract(contract_id, tenant_id, session)
    student = session.get(Student, contract.student_id)
    if not student or not student.email:
        return NotificationResult(sent=False, channel=NotificationChannel.EMAIL, recipient=None, error="Aluno sem e-mail")

    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.CONTRACT_RENEWAL, session)
    attachments = _signed_contract_attachment(contract)

    if cfg.custom_email_html and cfg.custom_email_subject:
        vars_map = {
            "nome_aluno": student.full_name, "escola": tenant_name,
            "titulo_contrato": contract.title,
            "vencimento": contract.valid_until.strftime("%d/%m/%Y") if contract.valid_until else "—",
            "dias_restantes": "—",
        }
        ok, error = email_service.send_raw(
            student.email,
            _substitute_vars(cfg.custom_email_subject, vars_map),
            _substitute_vars(cfg.custom_email_html, vars_map),
            attachments=attachments,
        )
    else:
        from app.services.notifications import _base_layout
        anexo_line = (
            "<p>Segue em anexo a via assinada do contrato, para os seus registros.</p>"
            if attachments else ""
        )
        html = _base_layout(
            f"<p>Olá, <strong>{student.full_name}</strong>!</p>"
            f"<p>Seu contrato <strong>{contract.title}</strong> foi assinado com sucesso.</p>"
            f"{anexo_line}"
            f"<p>Bem-vindo(a) à <strong>{tenant_name}</strong>! Em breve entraremos em contato.</p>",
            tenant_name,
        )
        ok, error = email_service.send_raw(
            student.email,
            f"Contrato assinado — {tenant_name}",
            html,
            attachments=attachments,
        )
    _log(session, tenant_id, NotificationChannel.EMAIL, NotificationTemplate.CONTRACT_RENEWAL,
         ok, error, recipient_email=student.email, ref_type="contract", ref_id=contract_id)

    # Cópia para a escola/professor. Isolada em try/except e sem afetar o
    # resultado retornado: o destinatário principal é o aluno, e uma falha
    # aqui não pode mascarar o envio bem-sucedido pra ele.
    # `contract.teacher_name` é texto livre, sem e-mail associado — por isso
    # o alvo é o contato da escola.
    try:
        tenant = session.get(Tenant, tenant_id)
        school_email = (tenant.contact_email or "").strip() if tenant else ""
        if school_email and school_email.lower() != (student.email or "").strip().lower():
            teacher = contract.teacher_name or "—"
            school_html = _base_layout(
                f"<p><strong>{student.full_name}</strong> assinou o contrato "
                f"<strong>{contract.title}</strong>.</p>"
                f"<p>Professor(a): <strong>{teacher}</strong><br>"
                f"E-mail do aluno: {student.email}</p>"
                + ("<p>A via assinada segue em anexo.</p>" if attachments else
                   "<p>A via assinada ainda está sendo gerada pelo DocuSeal.</p>"),
                tenant_name,
                footer=FOOTER_SCHOOL,
            )
            school_ok, school_error = email_service.send_raw(
                school_email,
                f"Contrato assinado por {student.full_name}",
                school_html,
                attachments=attachments,
            )
            _log(session, tenant_id, NotificationChannel.EMAIL, NotificationTemplate.CONTRACT_RENEWAL,
                 school_ok, school_error, recipient_email=school_email,
                 ref_type="contract", ref_id=contract_id)
    except Exception as exc:
        logger.warning(
            "Contrato %s: falha ao enviar cópia assinada para a escola: %s",
            contract_id, exc,
        )

    return NotificationResult(sent=ok, channel=NotificationChannel.EMAIL, recipient=student.email, error=error)


# ---------------------------------------------------------------------------
# Alertas de contrato
# ---------------------------------------------------------------------------

def send_contract_renewal_email(contract_id: int, tenant_id: int, user_id: int, session: Session) -> NotificationResult:
    contract = _get_contract(contract_id, tenant_id, session)
    if not contract.valid_until:
        raise NotificationError("Contrato sem data de vencimento definida.")
    student = _get_student_with_email(contract.student_id, session)
    days_until = max(0, (contract.valid_until - today_sp()).days)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.CONTRACT_RENEWAL, session)

    if cfg.custom_email_html and cfg.custom_email_subject:
        vars_map = {
            "nome_aluno": student.full_name, "escola": tenant_name,
            "titulo_contrato": contract.title,
            "vencimento": contract.valid_until.strftime("%d/%m/%Y"),
            "dias_restantes": str(days_until),
        }
        ok, error = email_service.send_raw(
            student.email,
            _substitute_vars(cfg.custom_email_subject, vars_map),
            _substitute_vars(cfg.custom_email_html, vars_map),
        )
    else:
        ok, error = email_service.send_contract_renewal_alert(
            to=student.email, student_name=student.full_name, contract_title=contract.title,
            valid_until=contract.valid_until, days_until=days_until, tenant_name=tenant_name,
        )
    _log(session, tenant_id, NotificationChannel.EMAIL, NotificationTemplate.CONTRACT_RENEWAL,
         ok, error, recipient_email=student.email, ref_type="contract", ref_id=contract_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.EMAIL, recipient=student.email, error=error)


def send_contract_renewal_whatsapp(contract_id: int, tenant_id: int, user_id: int, session: Session) -> NotificationResult:
    contract = _get_contract(contract_id, tenant_id, session)
    if not contract.valid_until:
        raise NotificationError("Contrato sem data de vencimento definida.")
    student = _get_student_with_phone(contract.student_id, session)
    days_until = max(0, (contract.valid_until - today_sp()).days)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.CONTRACT_RENEWAL, session)

    if cfg.custom_whatsapp_text:
        vars_map = {
            "nome_aluno": student.full_name, "escola": tenant_name,
            "titulo_contrato": contract.title,
            "vencimento": contract.valid_until.strftime("%d/%m/%Y"),
            "dias_restantes": str(days_until),
        }
        ok, error = waha_service.send_raw(student.phone, _substitute_vars(cfg.custom_whatsapp_text, vars_map))
    else:
        ok, error = waha_service.send_contract_renewal_alert(
            to=student.phone, student_name=student.full_name, contract_title=contract.title,
            valid_until=contract.valid_until, days_until=days_until, tenant_name=tenant_name,
        )
    _log(session, tenant_id, NotificationChannel.WHATSAPP, NotificationTemplate.CONTRACT_RENEWAL,
         ok, error, recipient_phone=student.phone, ref_type="contract", ref_id=contract_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.WHATSAPP, recipient=student.phone, error=error)


# ---------------------------------------------------------------------------
# Pedido de assinatura (CONTRACT_SIGNATURE_REQUEST) — usado pelo endpoint
# POST /contracts/{id}/send logo após criar a submission no DocuSeal.
# ---------------------------------------------------------------------------

def send_contract_signature_request_email(
    contract_id: int, tenant_id: int, user_id: Optional[int], session: Session,
) -> NotificationResult:
    """Envia ao aluno o link de assinatura digital do contrato."""
    contract = _get_contract(contract_id, tenant_id, session)
    if not contract.docuseal_sign_url:
        raise NotificationError("Contrato ainda não tem link de assinatura (envie para o DocuSeal primeiro).")
    student = _get_student_with_email(contract.student_id, session)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.CONTRACT_SIGNATURE_REQUEST, session)

    if cfg.custom_email_html and cfg.custom_email_subject:
        vars_map = {
            "nome_aluno": student.full_name, "escola": tenant_name,
            "titulo_contrato": contract.title,
            "link_assinatura": contract.docuseal_sign_url,
        }
        ok, error = email_service.send_raw(
            student.email,
            _substitute_vars(cfg.custom_email_subject, vars_map),
            _substitute_vars(cfg.custom_email_html, vars_map),
        )
    else:
        ok, error = email_service.send_contract_signature_request(
            to=student.email, student_name=student.full_name, contract_title=contract.title,
            sign_url=contract.docuseal_sign_url, tenant_name=tenant_name,
        )
    _log(session, tenant_id, NotificationChannel.EMAIL, NotificationTemplate.CONTRACT_SIGNATURE_REQUEST,
         ok, error, recipient_email=student.email, ref_type="contract", ref_id=contract_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.EMAIL, recipient=student.email, error=error)


def send_contract_signature_request_whatsapp(
    contract_id: int, tenant_id: int, user_id: Optional[int], session: Session,
) -> NotificationResult:
    """Envia ao aluno o link de assinatura digital do contrato via WhatsApp."""
    contract = _get_contract(contract_id, tenant_id, session)
    if not contract.docuseal_sign_url:
        raise NotificationError("Contrato ainda não tem link de assinatura (envie para o DocuSeal primeiro).")
    student = _get_student_with_phone(contract.student_id, session)
    tenant_name = _get_tenant_name(tenant_id, session)
    cfg = get_or_create_config(tenant_id, NotificationTemplate.CONTRACT_SIGNATURE_REQUEST, session)

    if cfg.custom_whatsapp_text:
        vars_map = {
            "nome_aluno": student.full_name, "escola": tenant_name,
            "titulo_contrato": contract.title,
            "link_assinatura": contract.docuseal_sign_url,
        }
        ok, error = waha_service.send_raw(student.phone, _substitute_vars(cfg.custom_whatsapp_text, vars_map))
    else:
        ok, error = waha_service.send_contract_signature_request(
            to=student.phone, student_name=student.full_name, contract_title=contract.title,
            sign_url=contract.docuseal_sign_url, tenant_name=tenant_name,
        )
    _log(session, tenant_id, NotificationChannel.WHATSAPP, NotificationTemplate.CONTRACT_SIGNATURE_REQUEST,
         ok, error, recipient_phone=student.phone, ref_type="contract", ref_id=contract_id, created_by=user_id)
    return NotificationResult(sent=ok, channel=NotificationChannel.WHATSAPP, recipient=student.phone, error=error)


# ---------------------------------------------------------------------------
# Teste de template
# ---------------------------------------------------------------------------

_TEST_VARS: dict = {
    "nome_aluno": "Aluno Teste",
    "escola": "",
    "data_hora_aula": "01/01/2025 às 10:00",
    "duracao": "60",
    "tipo_aula": "Online",
    "link_aula": "https://meet.example.com",
    "valor": "R$ 150,00",
    "vencimento": "10/01/2025",
    "mes_referencia": "Jan/2025",
    "dias_atraso": "0",
    "data_pagamento": "01/01/2025 às 14:00",
    "titulo_contrato": "Contrato Mensal",
    "dias_restantes": "30",
    "link_fatura": "",
    "link_assinatura": "https://docuseal.example.com/sign/test",
}


# ---------------------------------------------------------------------------
# Comunicado / aviso livre — escola → alunos (owner/admin dispara)
# ---------------------------------------------------------------------------

def _announcement_body_html(body: str) -> str:
    """Converte o texto livre do comunicado em HTML seguro (escapado, com <br>)."""
    escaped = _html.escape(body).replace("\n", "<br>")
    return f'<div style="color:#374151;line-height:1.6;font-size:15px;">{escaped}</div>'


def send_announcement_to_students(
    tenant_id: int,
    user_id: int,
    subject: str,
    body: str,
    channels: list[NotificationChannel],
    session: Session,
) -> AnnouncementResult:
    """Envia um comunicado livre para todos os alunos ATIVOS do tenant.

    Reaproveita email_service.send_raw / waha_service.send_raw e grava um
    NotificationLog por aluno×canal (template=ANNOUNCEMENT). Síncrono — o
    volume por escola é pequeno (dezenas de alunos).
    """
    tenant_name = _get_tenant_name(tenant_id, session)
    want_email = NotificationChannel.EMAIL in channels
    want_whatsapp = NotificationChannel.WHATSAPP in channels

    students = session.exec(
        select(Student).where(
            Student.tenant_id == tenant_id,
            Student.is_active == True,  # noqa: E712
            Student.status != StudentStatus.INACTIVE,
        )
    ).all()

    email_html = _base_layout(_announcement_body_html(body), tenant_name) if want_email else None

    sent_email = sent_whatsapp = failed = skipped = 0
    for student in students:
        reached = False
        if want_email and student.email:
            ok, error = email_service.send_raw(student.email, f"[{tenant_name}] {subject}", email_html)
            _log(session, tenant_id, NotificationChannel.EMAIL, NotificationTemplate.ANNOUNCEMENT,
                 ok, error, recipient_email=student.email, ref_type="student", ref_id=student.id, created_by=user_id)
            sent_email += ok
            failed += not ok
            reached = True
        if want_whatsapp and student.phone:
            ok, error = waha_service.send_raw(student.phone, f"*{subject}*\n\n{body}")
            _log(session, tenant_id, NotificationChannel.WHATSAPP, NotificationTemplate.ANNOUNCEMENT,
                 ok, error, recipient_phone=student.phone, ref_type="student", ref_id=student.id, created_by=user_id)
            sent_whatsapp += ok
            failed += not ok
            reached = True
        if not reached:
            skipped += 1

    logger.info(
        "Comunicado tenant_id=%d: %d alunos, %d email, %d whatsapp, %d falhas, %d pulados",
        tenant_id, len(students), sent_email, sent_whatsapp, failed, skipped,
    )
    return AnnouncementResult(
        total_recipients=len(students),
        sent_email=sent_email,
        sent_whatsapp=sent_whatsapp,
        failed=failed,
        skipped=skipped,
    )


def send_test_email(
    event_type: NotificationTemplate, to: str, tenant_id: int, session: Session,
) -> NotificationResult:
    cfg = get_or_create_config(tenant_id, event_type, session)
    tenant_name = _get_tenant_name(tenant_id, session)
    vars_map = {**_TEST_VARS, "escola": tenant_name}

    if cfg.custom_email_html and cfg.custom_email_subject:
        subject = _substitute_vars(cfg.custom_email_subject, vars_map)
        html = _substitute_vars(cfg.custom_email_html, vars_map)
        ok, error = email_service.send_raw(to, subject, html)
    else:
        html = _base_layout(
            f"<p>Este é um e-mail de teste para o evento <strong>{event_type.value}</strong>.</p>"
            f"<p>Configure um template personalizado para ver sua mensagem aqui.</p>",
            tenant_name,
        )
        ok, error = email_service.send_raw(to, f"[Teste] {event_type.value} — {tenant_name}", html)
    return NotificationResult(sent=ok, channel=NotificationChannel.EMAIL, recipient=to, error=error)


def send_test_whatsapp(
    event_type: NotificationTemplate, to: str, tenant_id: int, session: Session,
) -> NotificationResult:
    cfg = get_or_create_config(tenant_id, event_type, session)
    tenant_name = _get_tenant_name(tenant_id, session)
    vars_map = {**_TEST_VARS, "escola": tenant_name}

    if cfg.custom_whatsapp_text:
        text = _substitute_vars(cfg.custom_whatsapp_text, vars_map)
    else:
        text = f"[Teste] Notificação de *{event_type.value}* — _{tenant_name}_"
    ok, error = waha_service.send_raw(to, text)
    return NotificationResult(sent=ok, channel=NotificationChannel.WHATSAPP, recipient=to, error=error)
