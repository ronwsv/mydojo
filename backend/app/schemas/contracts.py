from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.models.contract import ContractStatus
from app.schemas import (
    TEXT_LINE_MAX,
    TEXT_NAME_MAX,
    TEXT_PARAGRAPH_MAX,
    TEXT_SHORT_MAX,
    sanitize_text,
)


# ---------------------------------------------------------------------------
# Criação de contrato
# ---------------------------------------------------------------------------

class ContractCreate(BaseModel):
    student_id: int

    title: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)

    # ── Dados do PDF / template ──────────────────────────────────────────────
    # Descrição do serviço (ex: "Inglês e Espanhol Corporativo")
    service_description: str = Field(default="Inglês", max_length=TEXT_LINE_MAX)

    # Label da modalidade (ex: "VIP – 1 aula semanal").
    # Se omitido, o endpoint escolhe a primeira modalidade ativa do tenant.
    modality: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)

    # Formato das aulas
    session_duration_minutes: int = 60
    format_online: bool = True

    # Termos operacionais (Anexo I / identificação) — todos opcionais
    teacher_name: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    class_platform: Optional[str] = Field(default=None, max_length=TEXT_LINE_MAX)
    class_weekday: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    class_time: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)

    # Financeiro (opcional — se omitido usa o do aluno)
    punctuality_discount_percent: Optional[float] = None  # ex: 2.0
    interest_rate: Optional[float] = None                 # % ao mês (default 1)
    fine_rate: Optional[float] = None                     # % multa (default 2)

    # Foro (se omitido usa a cidade da escola)
    jurisdiction_city: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)

    # ── Vigência ─────────────────────────────────────────────────────────────
    valid_from: date
    valid_until: Optional[date] = None

    # ── Rescisão ─────────────────────────────────────────────────────────────
    cancellation_fee_percent: float = 30.0
    notice_days: int = 30
    renewal_alert_days: int = 30

    notes: Optional[str] = Field(default=None, max_length=TEXT_PARAGRAPH_MAX)

    @field_validator(
        "title",
        "service_description",
        "modality",
        "teacher_name",
        "class_platform",
        "class_weekday",
        "class_time",
        "jurisdiction_city",
        "notes",
    )
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)

    @field_validator("cancellation_fee_percent")
    @classmethod
    def fee_range(cls, v: float) -> float:
        if not (0 <= v <= 100):
            raise ValueError("cancellation_fee_percent deve estar entre 0 e 100.")
        return v

    @field_validator("valid_until")
    @classmethod
    def until_after_from(cls, v: Optional[date], info) -> Optional[date]:
        vf = info.data.get("valid_from")
        if v and vf and v <= vf:
            raise ValueError("valid_until deve ser posterior a valid_from.")
        return v


# ---------------------------------------------------------------------------
# Leitura / resposta
# ---------------------------------------------------------------------------

class ContractRead(BaseModel):
    id: int
    tenant_id: int
    student_id: int
    created_by: int
    title: str
    status: ContractStatus
    contract_type: str
    monthly_value: Optional[float]
    lesson_value: Optional[float]
    package_lessons: Optional[int]
    billing_day: Optional[int]
    teacher_name: Optional[str] = None
    class_platform: Optional[str] = None
    class_weekday: Optional[str] = None
    class_time: Optional[str] = None
    cancellation_fee_percent: float
    notice_days: int
    valid_from: date
    valid_until: Optional[date]
    renewal_alert_days: int
    pdf_path: Optional[str]
    signed_pdf_path: Optional[str] = None
    docuseal_sign_url: Optional[str]
    signed_at: Optional[datetime]
    notes: Optional[str]
    # Cancelamento / lifecycle
    cancelled_at: Optional[datetime] = None
    cancel_reason_category: Optional[str] = None
    cancel_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    # Origem do contrato (importado vs gerado pela plataforma)
    source: str = "internal"
    imported_at: Optional[datetime] = None
    imported_file_original_name: Optional[str] = None
    external_contractor_name: Optional[str] = None
    external_contractee_name: Optional[str] = None
    external_total_value: Optional[float] = None

    # Dados desnormalizados (injetados no endpoint)
    student_name: Optional[str] = None
    student_phone: Optional[str] = None
    download_url: Optional[str] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Listagem resumida
# ---------------------------------------------------------------------------

class ContractList(BaseModel):
    id: int
    student_id: int
    student_name: Optional[str] = None
    title: str
    status: ContractStatus
    contract_type: str
    source: str = "internal"
    valid_from: date
    valid_until: Optional[date]
    signed_at: Optional[datetime]
    created_at: datetime
    days_until_expiry: Optional[int] = None  # calculado no endpoint

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Atualização de status (ex: cancelar, marcar como ativo)
# ---------------------------------------------------------------------------

class ContractStatusUpdate(BaseModel):
    status: ContractStatus
    notes: Optional[str] = Field(default=None, max_length=TEXT_PARAGRAPH_MAX)

    @field_validator("notes")
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)


# ---------------------------------------------------------------------------
# Atualização de dados do rascunho (edição antes de enviar para assinatura)
# ---------------------------------------------------------------------------

class ContractUpdate(BaseModel):
    valid_until: Optional[date] = None
    clear_valid_until: bool = False   # True → zera valid_until independente do campo acima
    notes: Optional[str] = Field(default=None, max_length=TEXT_PARAGRAPH_MAX)  # None = não altera; "" = limpa

    # Termos operacionais editáveis no rascunho (None = não altera)
    teacher_name: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    class_platform: Optional[str] = Field(default=None, max_length=TEXT_LINE_MAX)
    class_weekday: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    class_time: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)

    @field_validator(
        "notes",
        "teacher_name",
        "class_platform",
        "class_weekday",
        "class_time",
    )
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)
