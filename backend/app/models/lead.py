from datetime import datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.student import Modality


class LeadSource(str, Enum):
    SITE      = "site"       # formulário do site vitrine (automático)
    INSTAGRAM = "instagram"
    INDICACAO = "indicacao"  # indicação de aluno
    WHATSAPP  = "whatsapp"
    GOOGLE    = "google"
    OUTRO     = "outro"


class LeadStage(str, Enum):
    NOVO     = "novo"     # acabou de entrar
    CONTATO  = "contato"  # primeiro contato feito
    PROPOSTA = "proposta" # proposta enviada
    FECHADO  = "fechado"  # convertido em aluno
    PERDIDO  = "perdido"  # descartado


class Lead(SQLModel, table=True):
    """
    Lead no funil de vendas — representa um potencial aluno antes da matrícula.
    Isolamento multi-tenant por tenant_id.
    """

    __tablename__ = "leads"

    id: Optional[int] = Field(default=None, primary_key=True)

    tenant_id: int = Field(foreign_key="tenants.id", index=True)

    full_name: str = Field(index=True)
    email: Optional[str] = Field(default=None, index=True)
    phone: Optional[str] = None

    stage: LeadStage = Field(default=LeadStage.NOVO, index=True)
    source: LeadSource = Field(default=LeadSource.OUTRO)
    modality: Modality = Field(default=Modality.JIU_JITSU)

    notes: Optional[str] = None

    # Rastreabilidade de origem e conversão
    contact_message_id: Optional[int] = Field(default=None, foreign_key="contact_messages.id")
    converted_student_id: Optional[int] = Field(default=None, foreign_key="students.id")
    created_by: Optional[int] = Field(default=None, foreign_key="users.id")  # None = automático via site

    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
