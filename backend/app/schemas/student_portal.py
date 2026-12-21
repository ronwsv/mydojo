"""
Schemas da Área do Aluno (Módulo 10).
"""

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, field_serializer, field_validator

from app.models.financial import InvoiceStatus
from app.models.schedule import LessonStatus, LessonType
from app.models.student import ContractType, Language, LanguageLevel, StudentStatus
from app.schemas._datetime import fmt_utc_z


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

class StudentLoginRequest(BaseModel):
    email: str
    password: str


class StudentTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class StudentRefreshRequest(BaseModel):
    refresh_token: str


# ---------------------------------------------------------------------------
# Perfil
# ---------------------------------------------------------------------------

class StudentPortalProfileRead(BaseModel):
    id: int
    full_name: str
    email: Optional[str]
    phone: Optional[str]
    avatar_url: Optional[str]
    language: Language
    level: LanguageLevel
    contract_type: ContractType
    status: StudentStatus
    start_date: Optional[date]
    tenant_id: int
    last_login: Optional[datetime]

    model_config = {"from_attributes": True}


class StudentPortalProfileUpdate(BaseModel):
    """Campos que o aluno pode atualizar no próprio perfil."""
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    email: Optional[EmailStr] = None


class StudentPortalChangePassword(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def validate_new(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Nova senha deve ter pelo menos 8 caracteres.")
        return v


class StudentPortalAnonymizeRequest(BaseModel):
    """Confirmação para anonimização LGPD. Senha atual obrigatória.

    `confirm_text` impede acidente — usuário precisa digitar uma frase fixa
    que o frontend exige. Ambos os campos defendem contra CSRF + clique
    acidental: anonimização é irreversível."""
    current_password: str
    confirm_text: str

    @field_validator("confirm_text")
    @classmethod
    def must_match(cls, v: str) -> str:
        if v.strip().lower() != "anonimizar meus dados":
            raise ValueError("Digite exatamente a frase de confirmação.")
        return v


# ---------------------------------------------------------------------------
# Aulas
# ---------------------------------------------------------------------------

class StudentPortalLesson(BaseModel):
    id: int
    scheduled_at: datetime
    duration_minutes: int
    lesson_type: LessonType
    status: LessonStatus
    online_link: Optional[str]
    notes: Optional[str]   # Notas do professor, visíveis após conclusão

    model_config = {"from_attributes": True}

    @field_serializer("scheduled_at")
    def serialize_scheduled_at(self, v: datetime) -> str:
        return fmt_utc_z(v) or ""


# ---------------------------------------------------------------------------
# Faturas
# ---------------------------------------------------------------------------

class StudentPortalInvoice(BaseModel):
    id: int
    amount: float
    due_date: date
    status: InvoiceStatus
    reference_month: Optional[str]
    paid_at: Optional[datetime]
    paid_amount: Optional[float]
    asaas_invoice_url: Optional[str]
    asaas_pix_copy_paste: Optional[str]
    asaas_pix_qrcode: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Notas pedagógicas (read-only para o aluno)
# ---------------------------------------------------------------------------

class StudentPortalNote(BaseModel):
    id: int
    content: str
    tags: Optional[str]
    lesson_date: Optional[date]
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Staff — gestão de acesso ao portal
# ---------------------------------------------------------------------------

class PortalAccessResponse(BaseModel):
    """Retornado quando o staff define/reseta a senha do portal do aluno."""
    student_id: int
    temp_password: str   # Exibida uma única vez; aluno deve trocar no primeiro acesso
    portal_enabled: bool = True


class PortalAccessSetRequest(BaseModel):
    """Opcional: staff pode fornecer senha manual. Se omitido, gera automaticamente."""
    password: Optional[str] = None

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and len(v) < 8:
            raise ValueError("Senha deve ter pelo menos 8 caracteres.")
        return v


# ---------------------------------------------------------------------------
# Contratos — visão do aluno no portal
# ---------------------------------------------------------------------------

class StudentPortalContract(BaseModel):
    """Contrato exibido no portal do aluno, com link de assinatura DocuSeal."""
    id: int
    title: str
    status: str                       # draft | sent | signed | active | cancelled | expired
    contract_type: str                # monthly | package | single
    monthly_value: Optional[float] = None
    lesson_value: Optional[float] = None
    valid_from: date
    valid_until: Optional[date] = None
    sign_url: Optional[str] = None     # link DocuSeal — preenchido quando status=sent
    signed_at: Optional[datetime] = None
    created_at: datetime
