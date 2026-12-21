"""
Support tickets — canal interno para usuários autenticados reportarem bugs,
sugerirem melhorias ou tirarem dúvidas para o time da plataforma.

Diferente de ContactMessage (leads anônimos do site vitrine por-tenant), aqui o
remetente é sempre um usuário autenticado e o destinatário é a plataforma.
"""

from datetime import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import Column, DateTime, ForeignKey, Integer
from sqlmodel import Field, SQLModel


class TicketCategory(str, Enum):
    BUG = "bug"
    SUGGESTION = "sugestao"
    HELP = "duvida"
    OTHER = "outro"


class TicketStatus(str, Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"


class SupportTicket(SQLModel, table=True):
    __tablename__ = "support_tickets"

    id: Optional[int] = Field(default=None, primary_key=True)

    # ON DELETE SET NULL: preserva histórico de suporte mesmo se o tenant/user
    # for removido. O ticket fica órfão mas legível para auditoria.
    tenant_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("tenants.id", ondelete="SET NULL"), index=True, nullable=True),
    )
    created_by: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True),
    )

    category: TicketCategory = Field(default=TicketCategory.OTHER)
    subject: str = Field(max_length=200)
    message: str
    status: TicketStatus = Field(default=TicketStatus.OPEN, index=True)

    # Lista de URLs de imagens anexadas (prints). Armazenada como JSON em coluna TEXT
    # para evitar migração JSONB num banco existente. Sempre serializar via
    # _serialize_image_urls / _deserialize_image_urls em support.py endpoints.
    image_urls: Optional[str] = None

    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    resolved_at: Optional[datetime] = None
