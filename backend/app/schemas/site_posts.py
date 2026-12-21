"""Schemas dos artigos do site (SitePost)."""

import json
import re
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_serializer, field_validator

from app.schemas._datetime import fmt_utc_z

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

MAX_BODY_CHARS = 100_000
MAX_FAQ_ITEMS = 15


class FaqItem(BaseModel):
    q: str = Field(min_length=3, max_length=300)
    a: str = Field(min_length=3, max_length=3000)


def _clean_optional(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    v = v.strip()
    return v or None


def _validate_https_url(v: Optional[str]) -> Optional[str]:
    v = _clean_optional(v)
    if v is None:
        return None
    if not v.startswith("https://") or any(c.isspace() for c in v):
        raise ValueError("A URL da imagem precisa começar com https://")
    return v


class _PostFields(BaseModel):
    """Campos editáveis comuns a create/update (todos opcionais aqui)."""

    excerpt: Optional[str] = Field(default=None, max_length=300)
    focus_keyword: Optional[str] = Field(default=None, max_length=100)
    category: Optional[str] = Field(default=None, max_length=60)
    cover_image_url: Optional[str] = Field(default=None, max_length=500)
    cover_image_alt: Optional[str] = Field(default=None, max_length=200)
    body_md: Optional[str] = Field(default=None, max_length=MAX_BODY_CHARS)
    faq: Optional[list[FaqItem]] = Field(default=None, max_length=MAX_FAQ_ITEMS)

    @field_validator("excerpt", "focus_keyword", "category", "cover_image_alt")
    @classmethod
    def _strip(cls, v: Optional[str]) -> Optional[str]:
        return _clean_optional(v)

    @field_validator("cover_image_url")
    @classmethod
    def _https(cls, v: Optional[str]) -> Optional[str]:
        return _validate_https_url(v)


class _SlugMixin(BaseModel):
    slug: Optional[str] = Field(default=None, max_length=120)

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: Optional[str]) -> Optional[str]:
        v = _clean_optional(v)
        if v is not None and not _SLUG_RE.match(v):
            raise ValueError(
                "Slug inválido: use só letras minúsculas sem acento, números e hífen."
            )
        return v


class PostCreate(_PostFields, _SlugMixin):
    title: str = Field(min_length=3, max_length=200)

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        return v.strip()


class PostUpdate(_PostFields, _SlugMixin):
    title: Optional[str] = Field(default=None, min_length=3, max_length=200)

    @field_validator("title")
    @classmethod
    def _title(cls, v: Optional[str]) -> Optional[str]:
        return v.strip() if v is not None else None


class PostListItem(BaseModel):
    id: int
    slug: str
    title: str
    category: Optional[str]
    status: str
    published_at: Optional[datetime]
    updated_at: datetime
    public_url: Optional[str] = None  # Preenchido quando publicado e o site tem URL pública

    model_config = {"from_attributes": True}

    @field_serializer("published_at", "updated_at")
    def _dt(self, v: Optional[datetime]) -> Optional[str]:
        return fmt_utc_z(v)


class PostRead(PostListItem):
    excerpt: Optional[str]
    focus_keyword: Optional[str]
    cover_image_url: Optional[str]
    cover_image_alt: Optional[str]
    body_md: str
    faq: list[FaqItem] = []
    content_updated_at: Optional[datetime]
    created_at: datetime
    word_count: int = 0
    reading_minutes: int = 0

    @field_serializer("content_updated_at", "created_at")
    def _dt2(self, v: Optional[datetime]) -> Optional[str]:
        return fmt_utc_z(v)


def parse_faq(faq_json: Optional[str]) -> list[FaqItem]:
    """Lê faq_json do banco tolerando lixo (retorna lista vazia)."""
    if not faq_json:
        return []
    try:
        return [FaqItem.model_validate(i) for i in json.loads(faq_json)]
    except (ValueError, TypeError):
        return []


def dump_faq(items: Optional[list[FaqItem]]) -> Optional[str]:
    if not items:
        return None
    return json.dumps([i.model_dump() for i in items], ensure_ascii=False)


