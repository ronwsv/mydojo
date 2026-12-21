from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.models.notification import NotificationChannel, NotificationStatus, NotificationTemplate


class NotificationResult(BaseModel):
    """Resultado de um envio de notificação manual."""
    sent: bool
    channel: NotificationChannel
    recipient: str                      # email ou telefone
    error: Optional[str] = None         # Preenchido se sent=False


class AnnouncementRequest(BaseModel):
    """Comunicado/aviso livre disparado pelo owner/admin para todos os alunos."""
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)
    channels: list[NotificationChannel] = Field(min_length=1)


class AnnouncementResult(BaseModel):
    """Resultado de um comunicado em lote (escola→alunos ou plataforma→escolas)."""
    total_recipients: int               # destinatários elegíveis (alunos ativos / escolas ativas)
    sent_email: int
    sent_whatsapp: int
    failed: int
    skipped: int                        # sem e-mail/telefone para o canal escolhido


class PlatformBroadcastRequest(BaseModel):
    """Comunicado do super-admin para todas as escolas ativas."""
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)
    channels: list[NotificationChannel] = Field(min_length=1)


class BulkReminderResult(BaseModel):
    """Resultado do envio em lote de lembretes de aula."""
    total_eligible: int                 # Aulas elegíveis (nas próximas 24h, com email)
    sent: int
    failed: int
    skipped: int                        # Já teve lembrete enviado recentemente


class NotificationLogRead(BaseModel):
    id: int
    tenant_id: int
    channel: NotificationChannel
    template: NotificationTemplate
    recipient_email: Optional[str]
    recipient_phone: Optional[str]
    ref_type: Optional[str]
    ref_id: Optional[int]
    status: NotificationStatus
    error_detail: Optional[str]
    sent_at: datetime
    created_by: Optional[int]

    model_config = {"from_attributes": True}


class NotificationConfigRead(BaseModel):
    id: int
    tenant_id: int
    event_type: NotificationTemplate
    email_enabled: bool
    whatsapp_enabled: bool
    custom_email_subject: Optional[str]
    custom_email_html: Optional[str]
    custom_whatsapp_text: Optional[str]
    updated_at: datetime

    model_config = {"from_attributes": True}


class NotificationConfigUpdate(BaseModel):
    email_enabled: Optional[bool] = None
    whatsapp_enabled: Optional[bool] = None
    custom_email_subject: Optional[str] = None
    custom_email_html: Optional[str] = None
    custom_whatsapp_text: Optional[str] = None


class TestSendRequest(BaseModel):
    email: Optional[str] = None
    phone: Optional[str] = None
