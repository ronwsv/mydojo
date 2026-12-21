from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.models.financial import BillingType
from app.models.lead import LeadSource, LeadStage
from app.models.student import ContractType, Language, LanguageLevel
from app.schemas import TEXT_NAME_MAX, TEXT_PARAGRAPH_MAX, TEXT_SHORT_MAX, sanitize_text


class LeadCreate(BaseModel):
    full_name: str = Field(..., max_length=TEXT_NAME_MAX)
    email: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    phone: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    stage: LeadStage = LeadStage.NOVO
    source: LeadSource = LeadSource.OUTRO
    language: Language = Language.ENGLISH
    notes: Optional[str] = Field(default=None, max_length=TEXT_PARAGRAPH_MAX)

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        v = sanitize_text(v).strip()
        if len(v) < 2:
            raise ValueError("Nome deve ter pelo menos 2 caracteres.")
        return v

    @field_validator("notes")
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)


class LeadUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    email: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    phone: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    stage: Optional[LeadStage] = None
    source: Optional[LeadSource] = None
    language: Optional[Language] = None
    notes: Optional[str] = Field(default=None, max_length=TEXT_PARAGRAPH_MAX)

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = sanitize_text(v).strip()
            if len(v) < 2:
                raise ValueError("Nome deve ter pelo menos 2 caracteres.")
        return v

    @field_validator("notes")
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)


class LeadRead(BaseModel):
    id: int
    tenant_id: int
    full_name: str
    email: Optional[str]
    phone: Optional[str]
    stage: LeadStage
    source: LeadSource
    language: Language
    notes: Optional[str]
    contact_message_id: Optional[int]
    converted_student_id: Optional[int]
    created_by: Optional[int]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class LeadList(BaseModel):
    """Versão resumida para listagens."""
    id: int
    full_name: str
    email: Optional[str]
    phone: Optional[str]
    stage: LeadStage
    source: LeadSource
    language: Language
    converted_student_id: Optional[int]
    created_at: datetime

    model_config = {"from_attributes": True}


class LeadConvertRequest(BaseModel):
    """Campos de matrícula necessários para converter um Lead em Aluno."""
    start_date: date
    contract_type: ContractType = ContractType.MONTHLY
    monthly_value: Optional[float] = None
    lesson_value: Optional[float] = None
    package_lessons: Optional[int] = None
    billing_day: int = 5
    first_due_date: date
    billing_type: BillingType = BillingType.PIX
    num_invoices: int = 1
    level: LanguageLevel = LanguageLevel.A1
    weekly_frequency: int = 2

    @field_validator("billing_day")
    @classmethod
    def validate_billing_day(cls, v: int) -> int:
        if not 1 <= v <= 28:
            raise ValueError("Dia de cobrança deve ser entre 1 e 28.")
        return v

    @field_validator("num_invoices")
    @classmethod
    def validate_num_invoices(cls, v: int) -> int:
        if not 1 <= v <= 24:
            raise ValueError("Número de faturas deve ser entre 1 e 24.")
        return v
