"""
Módulo 7 — Notificações (Email)
Módulo 9 — Notificações (WhatsApp via WAHA)

Canais disponíveis: EMAIL (Resend) e WHATSAPP (WAHA)

Regras de acesso:
  - OWNER/ADMIN: todos os endpoints
  - TEACHER: apenas lembrete de aula (suas próprias aulas)
"""

from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.models.notification import NotificationLog, NotificationStatus, NotificationTemplate
from app.models.user import UserRole
from app.schemas.notifications import (
    AnnouncementRequest,
    AnnouncementResult,
    BulkReminderResult,
    NotificationConfigRead,
    NotificationConfigUpdate,
    NotificationLogRead,
    NotificationResult,
    TestSendRequest,
)
from app.services import notification_service
from app.services.notification_service import NotificationError, get_or_create_config

router = APIRouter()


def _require_owner_or_admin(current_user) -> None:
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Apenas OWNER ou ADMIN podem executar esta ação.")


def _handle(result_fn):
    """Converte NotificationError em HTTPException."""
    try:
        return result_fn()
    except NotificationError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


# ---------------------------------------------------------------------------
# Disponibilidade do canal WhatsApp (sessão WAHA global da plataforma)
# ---------------------------------------------------------------------------

@router.get("/whatsapp-availability")
def whatsapp_availability(_: CurrentUser) -> dict:
    """As telas desabilitam as opções de WhatsApp quando `available` é False."""
    from app.services.waha import waha_service
    return {"available": waha_service.is_available()}


# ---------------------------------------------------------------------------
# Lembretes de aula
# ---------------------------------------------------------------------------

@router.post("/lessons/{lesson_id}/remind", response_model=NotificationResult)
def send_lesson_reminder(lesson_id: int, current_user: CurrentUser, session: SessionDep):
    teacher_id = current_user.id if current_user.role == UserRole.TEACHER else None
    return _handle(lambda: notification_service.send_lesson_reminder_email(
        lesson_id, current_user.tenant_id, current_user.id, session, teacher_id=teacher_id
    ))


@router.post("/lessons/{lesson_id}/remind-self", response_model=NotificationResult)
def send_lesson_reminder_self(lesson_id: int, current_user: CurrentUser, session: SessionDep):
    """Envia o lembrete da aula pro email do próprio usuário logado.

    Útil pra validar end-to-end que o horário sai correto no fuso de SP
    sem spammar o aluno. Não grava em NotificationLog (não conta como
    notificação real). TEACHER só consegue testar suas próprias aulas.
    """
    if not current_user.email:
        raise HTTPException(status_code=400, detail="Seu usuário não tem email cadastrado.")
    teacher_id = current_user.id if current_user.role == UserRole.TEACHER else None
    return _handle(lambda: notification_service.send_lesson_reminder_email(
        lesson_id, current_user.tenant_id, current_user.id, session,
        teacher_id=teacher_id,
        override_recipient=current_user.email,
        skip_log=True,
    ))


@router.post("/lessons/remind-bulk", response_model=BulkReminderResult)
def send_bulk_lesson_reminders(
    current_user: CurrentUser, session: SessionDep,
    hours_ahead: int = Query(default=24, ge=1, le=72),
):
    _require_owner_or_admin(current_user)
    return _handle(lambda: notification_service.send_bulk_lesson_reminders_email(
        current_user.tenant_id, current_user.id, hours_ahead, session
    ))


@router.post("/lessons/{lesson_id}/remind-whatsapp", response_model=NotificationResult)
def send_lesson_reminder_whatsapp(lesson_id: int, current_user: CurrentUser, session: SessionDep):
    teacher_id = current_user.id if current_user.role == UserRole.TEACHER else None
    return _handle(lambda: notification_service.send_lesson_reminder_whatsapp(
        lesson_id, current_user.tenant_id, current_user.id, session, teacher_id=teacher_id
    ))


# ---------------------------------------------------------------------------
# Comunicado / aviso livre — escola → todos os alunos ativos
# ---------------------------------------------------------------------------

@router.post("/announcements", response_model=AnnouncementResult)
def send_announcement(body: AnnouncementRequest, current_user: CurrentUser, session: SessionDep):
    """OWNER/ADMIN envia um comunicado livre a todos os alunos ativos do tenant."""
    _require_owner_or_admin(current_user)
    return _handle(lambda: notification_service.send_announcement_to_students(
        current_user.tenant_id, current_user.id, body.subject, body.body, body.channels, session
    ))


@router.post("/lessons/remind-bulk-whatsapp", response_model=BulkReminderResult)
def send_bulk_lesson_reminders_whatsapp(
    current_user: CurrentUser, session: SessionDep,
    hours_ahead: int = Query(default=24, ge=1, le=72),
):
    _require_owner_or_admin(current_user)
    return _handle(lambda: notification_service.send_bulk_lesson_reminders_whatsapp(
        current_user.tenant_id, current_user.id, hours_ahead, session
    ))


# ---------------------------------------------------------------------------
# Notificações financeiras
# ---------------------------------------------------------------------------

@router.post("/invoices/{invoice_id}/send", response_model=NotificationResult)
def send_invoice_email(invoice_id: int, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    return _handle(lambda: notification_service.send_invoice_email(
        invoice_id, current_user.tenant_id, current_user.id, session
    ))


@router.post("/invoices/{invoice_id}/remind", response_model=NotificationResult)
def send_invoice_reminder(invoice_id: int, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    return _handle(lambda: notification_service.send_invoice_reminder_email(
        invoice_id, current_user.tenant_id, current_user.id, session
    ))


@router.post("/invoices/{invoice_id}/payment-confirmation", response_model=NotificationResult)
def send_payment_confirmation_email(invoice_id: int, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    return _handle(lambda: notification_service.send_payment_confirmation_email(
        invoice_id, current_user.tenant_id, current_user.id, session
    ))


@router.post("/invoices/{invoice_id}/send-whatsapp", response_model=NotificationResult)
def send_invoice_whatsapp(invoice_id: int, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    return _handle(lambda: notification_service.send_invoice_whatsapp(
        invoice_id, current_user.tenant_id, current_user.id, session
    ))


@router.post("/invoices/{invoice_id}/remind-whatsapp", response_model=NotificationResult)
def send_invoice_reminder_whatsapp(invoice_id: int, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    return _handle(lambda: notification_service.send_invoice_reminder_whatsapp(
        invoice_id, current_user.tenant_id, current_user.id, session
    ))


@router.post("/invoices/{invoice_id}/payment-confirmation-whatsapp", response_model=NotificationResult)
def send_payment_confirmation_whatsapp(invoice_id: int, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    return _handle(lambda: notification_service.send_payment_confirmation_whatsapp(
        invoice_id, current_user.tenant_id, current_user.id, session
    ))


# ---------------------------------------------------------------------------
# Boas-vindas
# ---------------------------------------------------------------------------

@router.post("/students/{student_id}/welcome", response_model=NotificationResult)
def send_welcome(student_id: int, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    return _handle(lambda: notification_service.send_welcome_email(
        student_id, current_user.tenant_id, current_user.id, session
    ))


@router.post("/students/{student_id}/welcome-whatsapp", response_model=NotificationResult)
def send_welcome_whatsapp(student_id: int, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    return _handle(lambda: notification_service.send_welcome_whatsapp(
        student_id, current_user.tenant_id, current_user.id, session
    ))


# ---------------------------------------------------------------------------
# Alertas de contrato
# ---------------------------------------------------------------------------

@router.post("/contracts/{contract_id}/renewal-alert", response_model=NotificationResult)
def send_contract_renewal_alert_email(contract_id: int, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    return _handle(lambda: notification_service.send_contract_renewal_email(
        contract_id, current_user.tenant_id, current_user.id, session
    ))


@router.post("/contracts/{contract_id}/renewal-alert-whatsapp", response_model=NotificationResult)
def send_contract_renewal_alert_whatsapp(contract_id: int, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    return _handle(lambda: notification_service.send_contract_renewal_whatsapp(
        contract_id, current_user.tenant_id, current_user.id, session
    ))


# ---------------------------------------------------------------------------
# Configuração de notificações
# ---------------------------------------------------------------------------

@router.get("/configs", response_model=list[NotificationConfigRead])
def list_notification_configs(current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    return [get_or_create_config(current_user.tenant_id, et, session) for et in NotificationTemplate]


@router.patch("/configs/{event_type}", response_model=NotificationConfigRead)
def update_notification_config(
    event_type: NotificationTemplate,
    body: NotificationConfigUpdate,
    current_user: CurrentUser,
    session: SessionDep,
):
    from datetime import datetime
    _require_owner_or_admin(current_user)
    cfg = get_or_create_config(current_user.tenant_id, event_type, session)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(cfg, k, v)
    cfg.updated_at = datetime.utcnow()
    session.add(cfg)
    session.commit()
    session.refresh(cfg)
    return cfg


@router.post("/configs/{event_type}/test-email", response_model=NotificationResult)
def test_notification_email(
    event_type: NotificationTemplate, body: TestSendRequest,
    current_user: CurrentUser, session: SessionDep,
):
    _require_owner_or_admin(current_user)
    if not body.email:
        raise HTTPException(status_code=422, detail="Campo 'email' obrigatório para teste de e-mail.")
    return _handle(lambda: notification_service.send_test_email(
        event_type, body.email, current_user.tenant_id, session
    ))


@router.post("/configs/{event_type}/test-whatsapp", response_model=NotificationResult)
def test_notification_whatsapp(
    event_type: NotificationTemplate, body: TestSendRequest,
    current_user: CurrentUser, session: SessionDep,
):
    _require_owner_or_admin(current_user)
    if not body.phone:
        raise HTTPException(status_code=422, detail="Campo 'phone' obrigatório para teste de WhatsApp.")
    return _handle(lambda: notification_service.send_test_whatsapp(
        event_type, body.phone, current_user.tenant_id, session
    ))


# ---------------------------------------------------------------------------
# Log de notificações
# ---------------------------------------------------------------------------

@router.get("/logs", response_model=list[NotificationLogRead])
def list_notification_logs(
    current_user: CurrentUser, session: SessionDep,
    template: Optional[NotificationTemplate] = Query(default=None),
    ref_type: Optional[str] = Query(default=None),
    ref_id: Optional[int] = Query(default=None),
    only_failed: bool = Query(default=False),
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
):
    _require_owner_or_admin(current_user)
    query = select(NotificationLog).where(NotificationLog.tenant_id == current_user.tenant_id)
    if template:
        query = query.where(NotificationLog.template == template)
    if ref_type:
        query = query.where(NotificationLog.ref_type == ref_type)
    if ref_id is not None:
        query = query.where(NotificationLog.ref_id == ref_id)
    if only_failed:
        query = query.where(NotificationLog.status == NotificationStatus.FAILED)
    query = query.order_by(NotificationLog.sent_at.desc()).offset(skip).limit(limit)
    return session.exec(query).all()
