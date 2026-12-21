from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.core.email_validation import external_email_field
from app.models.site import CtaType
from app.schemas import (
    TEXT_LINE_MAX,
    TEXT_LONG_MAX,
    TEXT_NAME_MAX,
    TEXT_PARAGRAPH_MAX,
    TEXT_SHORT_MAX,
    sanitize_text,
)


# ---------------------------------------------------------------------------
# SiteContent
# ---------------------------------------------------------------------------

class SiteContentUpdate(BaseModel):
    """Atualização parcial do conteúdo do site vitrine."""
    display_name: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    title: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    bio: Optional[str] = Field(default=None, max_length=TEXT_PARAGRAPH_MAX)
    photo_url: Optional[str] = None
    video_url: Optional[str] = None
    gallery_image_1: Optional[str] = None
    gallery_image_2: Optional[str] = None
    gallery_image_3: Optional[str] = None
    whatsapp: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    contact_email: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    instagram_url: Optional[str] = None
    linkedin_url: Optional[str] = None
    facebook_url: Optional[str] = None
    primary_cta: Optional[CtaType] = None
    primary_color: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    meta_title: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    meta_description: Optional[str] = Field(default=None, max_length=TEXT_LINE_MAX)
    google_place_id: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    google_maps_embed_url: Optional[str] = None

    @field_validator(
        "display_name",
        "title",
        "bio",
        "meta_title",
        "meta_description",
    )
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)

    @field_validator("primary_color")
    @classmethod
    def validate_color(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            if not v.startswith("#") or len(v) not in (4, 7):
                raise ValueError("primary_color deve ser uma cor hexadecimal válida (ex: #4F46E5).")
        return v

    @field_validator("whatsapp")
    @classmethod
    def validate_whatsapp(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            digits = "".join(c for c in v if c.isdigit())
            if not (10 <= len(digits) <= 15):
                raise ValueError("whatsapp deve conter entre 10 e 15 dígitos.")
        return v

    # URL allowlist (http/https) em TODOS os campos URL editáveis pelo tenant.
    # Sem isso, professor mal-intencionado salva javascript:alert(stealCookies())
    # no campo Instagram do site vitrine — quando outro user (aluno potencial,
    # parceiro) clica no link da página pública, executa JS no origin do site.
    @field_validator(
        "photo_url",
        "video_url",
        "gallery_image_1",
        "gallery_image_2",
        "gallery_image_3",
        "instagram_url",
        "linkedin_url",
        "facebook_url",
        "google_maps_embed_url",
    )
    @classmethod
    def validate_safe_urls(cls, v: Optional[str]) -> Optional[str]:
        from app.schemas import validate_safe_url_optional
        return validate_safe_url_optional(v)


class SiteContentRead(BaseModel):
    id: int
    tenant_id: int
    display_name: Optional[str]
    title: Optional[str]
    bio: Optional[str]
    photo_url: Optional[str]
    video_url: Optional[str]
    gallery_image_1: Optional[str]
    gallery_image_2: Optional[str]
    gallery_image_3: Optional[str]
    whatsapp: Optional[str]
    contact_email: Optional[str]
    instagram_url: Optional[str]
    linkedin_url: Optional[str]
    facebook_url: Optional[str]
    primary_cta: CtaType
    primary_color: str
    is_published: bool
    meta_title: Optional[str]
    meta_description: Optional[str]
    google_place_id: Optional[str]
    google_maps_embed_url: Optional[str]
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# SiteService
# ---------------------------------------------------------------------------

class ServiceCreate(BaseModel):
    title: str = Field(..., max_length=TEXT_NAME_MAX)
    description: Optional[str] = Field(default=None, max_length=TEXT_PARAGRAPH_MAX)
    price_display: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    order_index: int = 0

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        v = sanitize_text(v).strip()
        if not v:
            raise ValueError("title não pode ser vazio.")
        return v

    @field_validator("description", "price_display")
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)


class ServiceUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    description: Optional[str] = Field(default=None, max_length=TEXT_PARAGRAPH_MAX)
    price_display: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    order_index: Optional[int] = None
    is_active: Optional[bool] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = sanitize_text(v).strip()
            if not v:
                raise ValueError("title não pode ser vazio.")
        return v

    @field_validator("description", "price_display")
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)


class ServiceRead(BaseModel):
    id: int
    tenant_id: int
    title: str
    description: Optional[str]
    price_display: Optional[str]
    order_index: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# SiteTestimonial
# ---------------------------------------------------------------------------

class TestimonialCreate(BaseModel):
    student_name: str = Field(..., max_length=TEXT_NAME_MAX)
    text: str = Field(..., max_length=TEXT_PARAGRAPH_MAX)
    level_before: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    level_after: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    photo_url: Optional[str] = None
    order_index: int = 0

    @field_validator("student_name", "text")
    @classmethod
    def validate_nonempty(cls, v: str) -> str:
        v = sanitize_text(v).strip()
        if not v:
            raise ValueError("Campo não pode ser vazio.")
        return v

    @field_validator("level_before", "level_after")
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)


class TestimonialUpdate(BaseModel):
    student_name: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    text: Optional[str] = Field(default=None, max_length=TEXT_PARAGRAPH_MAX)
    level_before: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    level_after: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    photo_url: Optional[str] = None
    order_index: Optional[int] = None
    is_active: Optional[bool] = None

    @field_validator("student_name", "text")
    @classmethod
    def validate_nonempty(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = sanitize_text(v).strip()
            if not v:
                raise ValueError("Campo não pode ser vazio.")
        return v

    @field_validator("level_before", "level_after")
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)


class TestimonialRead(BaseModel):
    id: int
    tenant_id: int
    student_name: str
    text: str
    level_before: Optional[str]
    level_after: Optional[str]
    photo_url: Optional[str]
    order_index: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Endpoint público — agrega tudo para renderização do site
# ---------------------------------------------------------------------------

class PublicAvailabilitySlot(BaseModel):
    weekday: int        # 0 = segunda … 6 = domingo
    start_time: str     # "HH:MM"
    end_time: str       # "HH:MM"


class PublicTenantInfo(BaseModel):
    """Informações públicas do tenant exibidas no site vitrine (endereço, contato)."""
    name: str
    address_street: Optional[str] = None
    address_number: Optional[str] = None
    address_complement: Optional[str] = None
    address_neighborhood: Optional[str] = None
    address_city: Optional[str] = None
    address_state: Optional[str] = None
    address_zip: Optional[str] = None


class PublicSiteRead(BaseModel):
    """Dados completos do site vitrine para renderização pública (sem auth)."""
    content: SiteContentRead
    services: list[ServiceRead]
    testimonials: list[TestimonialRead]
    availability_slots: list[PublicAvailabilitySlot]
    tenant_info: PublicTenantInfo


# ---------------------------------------------------------------------------
# Formulário de contato — site vitrine
# ---------------------------------------------------------------------------

class ContactMessageCreate(BaseModel):
    name: str = Field(..., max_length=100)
    email: str = Field(..., max_length=TEXT_NAME_MAX)
    phone: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    message: str = Field(..., max_length=2000)

    @field_validator("name", "email", "message")
    @classmethod
    def validate_nonempty(cls, v: str) -> str:
        v = sanitize_text(v).strip()
        if not v:
            raise ValueError("Campo obrigatório não pode ser vazio.")
        return v

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        # Sintaxe + domínio descartável (sem rede); o DNS é checado no endpoint.
        return external_email_field(v)

    @field_validator("name")
    @classmethod
    def validate_name_length(cls, v: str) -> str:
        if len(v) > 100:
            raise ValueError("Nome muito longo (máx. 100 caracteres).")
        return v

    @field_validator("message")
    @classmethod
    def validate_message_length(cls, v: str) -> str:
        if len(v) > 2000:
            raise ValueError("Mensagem muito longa (máx. 2000 caracteres).")
        return v


class ContactMessageRead(BaseModel):
    id: int
    tenant_id: int
    name: str
    email: str
    phone: Optional[str]
    message: str
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}
