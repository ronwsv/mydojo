"""Schemas do blog da plataforma (PlatformPost).

Reaproveitam os de SitePost (mesmos campos editoriais e validações) e
acrescentam `author_name`. Os schemas públicos (`Public*`) são o que o
SvelteKit lê para montar /blog, o sitemap, o RSS e o llms.txt.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_serializer, field_validator

from app.schemas._datetime import fmt_utc_z
from app.schemas.site_posts import FaqItem, PostCreate, PostListItem, PostRead, PostUpdate


def _clean_author(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    v = " ".join(v.split())
    return v or None


class PlatformPostCreate(PostCreate):
    author_name: Optional[str] = Field(default=None, max_length=120)

    @field_validator("author_name")
    @classmethod
    def _author(cls, v: Optional[str]) -> Optional[str]:
        return _clean_author(v)


class PlatformPostUpdate(PostUpdate):
    author_name: Optional[str] = Field(default=None, max_length=120)

    @field_validator("author_name")
    @classmethod
    def _author(cls, v: Optional[str]) -> Optional[str]:
        return _clean_author(v)


class PlatformPostListItem(PostListItem):
    author_name: str


class PlatformPostRead(PostRead):
    author_name: str


class PlatformPostPreview(BaseModel):
    html: str


# ---------------------------------------------------------------------------
# Leitura pública (sem auth)
# ---------------------------------------------------------------------------

class PublicPostSummary(BaseModel):
    slug: str
    title: str
    excerpt: Optional[str]
    category: Optional[str]
    cover_image_url: Optional[str]
    cover_image_alt: Optional[str]
    author_name: str
    published_at: datetime
    content_updated_at: Optional[datetime]
    reading_minutes: int
    # Só com ?include_body=true (llms-full.txt precisa do texto inteiro).
    body_md: Optional[str] = None

    @field_serializer("published_at", "content_updated_at")
    def _dt(self, v: Optional[datetime]) -> Optional[str]:
        return fmt_utc_z(v)


class PublicPostDetail(PublicPostSummary):
    focus_keyword: Optional[str]
    html: str
    faq: list[FaqItem] = []
    word_count: int


class IndexNowKey(BaseModel):
    key: str
    key_location: str
