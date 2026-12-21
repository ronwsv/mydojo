from datetime import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import Index, UniqueConstraint
from sqlmodel import Field, SQLModel


class NotificationChannel(str, Enum):
    EMAIL = "email"
    WHATSAPP = "whatsapp"


class NotificationStatus(str, Enum):
    SENT = "sent"
    FAILED = "failed"


class NotificationTemplate(str, Enum):
    WELCOME = "welcome"
    LESSON_REMINDER = "lesson_reminder"
    INVOICE = "invoice"
    INVOICE_REMINDER = "invoice_reminder"
    PAYMENT_CONFIRMATION = "payment_confirmation"
    CONTRACT_SIGNATURE_REQUEST = "contract_signature_request"  # link de assinatura DocuSeal
    CONTRACT_RENEWAL = "contract_renewal"
    TRIAL_EXPIRING = "trial_expiring"
    # Escola → Alunos: comunicado/aviso livre disparado pelo owner/admin.
    ANNOUNCEMENT = "announcement"
    # Plataforma → Escola (Bazarof → Tenant.contact_email).
    PLATFORM_PAYMENT_FAILED = "platform_payment_failed"  # mensalidade da escola vencida
    PLATFORM_WELCOME = "platform_welcome"                # boas-vindas ao registrar tenant
    PLATFORM_BROADCAST = "platform_broadcast"            # comunicado do super-admin a todas as escolas


class NotificationLog(SQLModel, table=True):
    """
    Registro imutável de cada notificação enviada (ou com falha).
    Permite auditoria, deduplicação e relatório de entrega.
    """

    __tablename__ = "notification_logs"

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)

    channel: NotificationChannel
    template: NotificationTemplate

    # Destinatário
    recipient_email: Optional[str] = None
    recipient_phone: Optional[str] = None

    # Referência ao objeto que originou a notificação
    ref_type: Optional[str] = None     # "lesson" | "invoice" | "student"
    ref_id: Optional[int] = Field(default=None, index=True)

    status: NotificationStatus
    error_detail: Optional[str] = None     # Mensagem de erro se status=FAILED

    # Reenvio automático de WhatsApp com falha transitória (timeout do WAHA).
    # Incrementado pela task retry_failed_whatsapp; para de tentar ao atingir o teto.
    retry_count: int = Field(default=0)

    sent_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    created_by: Optional[int] = Field(default=None, foreign_key="users.id")


class TenantNotificationConfig(SQLModel, table=True):
    """Configuração de canais e templates customizados por tenant × evento."""

    __tablename__ = "tenant_notification_configs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "event_type", name="uq_notif_config_tenant_event"),
        # Partial unique index for global templates (tenant_id IS NULL)
        Index(
            "uq_notif_config_global_event",
            "event_type",
            unique=True,
            postgresql_where="tenant_id IS NULL",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: Optional[int] = Field(default=None, index=True)
    event_type: NotificationTemplate

    email_enabled: bool = Field(default=True)
    whatsapp_enabled: bool = Field(default=False)

    custom_email_subject: Optional[str] = None
    custom_email_html: Optional[str] = None
    custom_whatsapp_text: Optional[str] = None

    updated_at: datetime = Field(default_factory=datetime.utcnow)
