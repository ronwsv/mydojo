"""
Blog da plataforma (https://bazarof.com.br/blog).

  admin_router  → /api/v1/admin/blog/...   CRUD do super-admin
  public_router → /api/v1/public/blog/...  leitura pública (sem auth), consumida
                  pelo SvelteKit no SSR de /blog, /sitemap.xml, RSS e llms.txt

Regras iguais às dos artigos das escolas (site_posts.py): slug editável só
antes da 1ª publicação; editar conteúdo de artigo publicado marca
content_updated_at (dateModified) e avisa o IndexNow.

/api/v1/public/ passa pelo TenantMiddleware sem resolver escola (ver
app/core/middleware.py), então a leitura pública funciona em qualquer host.
"""

import logging
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import PlainTextResponse
from sqlmodel import Session, select

from app.api.deps import CurrentSuperadmin, SessionDep
from app.api.v1.endpoints.site_posts import _CONTENT_FIELDS
from app.core.config import settings
from app.core.upload import validate_upload
from app.models.site import DEFAULT_PLATFORM_AUTHOR, PlatformPost, PostStatus
from app.schemas.platform_posts import (
    PlatformPostCreate,
    PlatformPostListItem,
    PlatformPostPreview,
    PlatformPostRead,
    PlatformPostUpdate,
    PublicPostDetail,
    PublicPostSummary,
)
from app.schemas.site_posts import dump_faq, parse_faq
from app.services import site_blog

logger = logging.getLogger(__name__)

admin_router = APIRouter()
public_router = APIRouter()

BLOG_PATH = "/blog"

# author_name aparece no artigo e no JSON-LD: mudar conta como conteúdo.
_PLATFORM_CONTENT_FIELDS = _CONTENT_FIELDS | {"author_name"}

_UPLOADS_DIR = Path("/app/uploads")
_ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
_EXT_MAP = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
_MAX_SIZE = 5 * 1024 * 1024  # 5 MB


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _site_url() -> str:
    return settings.PLATFORM_SITE_URL.rstrip("/")


def post_url(slug: str) -> str:
    return f"{_site_url()}{BLOG_PATH}/{slug}"


def _get_or_404(post_id: int, session: Session) -> PlatformPost:
    post = session.get(PlatformPost, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Artigo não encontrado.")
    return post


def _unique_slug(session: Session, base: str, exclude_id: Optional[int] = None) -> str:
    slug, n = base, 2
    while True:
        q = select(PlatformPost.id).where(PlatformPost.slug == slug)
        if exclude_id is not None:
            q = q.where(PlatformPost.id != exclude_id)
        if not session.exec(q).first():
            return slug
        suffix = f"-{n}"
        slug = base[: 120 - len(suffix)] + suffix
        n += 1


def _public_url(post: PlatformPost) -> Optional[str]:
    return post_url(post.slug) if post.status == PostStatus.PUBLISHED else None


def _to_list_item(post: PlatformPost) -> PlatformPostListItem:
    item = PlatformPostListItem.model_validate(post)
    item.public_url = _public_url(post)
    return item


def _to_read(post: PlatformPost) -> PlatformPostRead:
    return PlatformPostRead(
        id=post.id,
        slug=post.slug,
        title=post.title,
        category=post.category,
        status=post.status,
        published_at=post.published_at,
        updated_at=post.updated_at,
        public_url=_public_url(post),
        author_name=post.author_name,
        excerpt=post.excerpt,
        focus_keyword=post.focus_keyword,
        cover_image_url=post.cover_image_url,
        cover_image_alt=post.cover_image_alt,
        body_md=post.body_md,
        faq=parse_faq(post.faq_json),
        content_updated_at=post.content_updated_at,
        created_at=post.created_at,
        word_count=site_blog.word_count(post.body_md),
        reading_minutes=site_blog.reading_minutes(post.body_md),
    )


def _schedule_ping(bg: BackgroundTasks, slug: str) -> None:
    # Lê o slug ANTES (no delete o objeto expira depois do commit).
    bg.add_task(site_blog.ping_indexnow_platform, [post_url(slug), _site_url() + BLOG_PATH])


# ---------------------------------------------------------------------------
# Super-admin: CRUD
# ---------------------------------------------------------------------------

@admin_router.get("/", response_model=list[PlatformPostListItem])
def list_posts(admin: CurrentSuperadmin, session: SessionDep):
    """Todos os artigos (rascunhos e publicados), editados mais recentemente primeiro."""
    posts = session.exec(
        select(PlatformPost).order_by(PlatformPost.updated_at.desc())  # type: ignore[attr-defined]
    ).all()
    return [_to_list_item(p) for p in posts]


@admin_router.post("/", response_model=PlatformPostRead, status_code=status.HTTP_201_CREATED)
def create_post(body: PlatformPostCreate, admin: CurrentSuperadmin, session: SessionDep):
    """Cria um rascunho. Slug vem do título se não informado."""
    data = body.model_dump(exclude_unset=True, exclude={"faq", "slug", "title", "author_name"})
    post = PlatformPost(
        author_user_id=admin.id,
        author_name=body.author_name or DEFAULT_PLATFORM_AUTHOR,
        title=body.title,
        slug=_unique_slug(session, body.slug or site_blog.slugify(body.title)),
        faq_json=dump_faq(body.faq),
        **{k: v for k, v in data.items() if v is not None},
    )
    session.add(post)
    session.commit()
    session.refresh(post)
    logger.info("Artigo da plataforma criado id=%d admin_id=%d", post.id, admin.id)
    return _to_read(post)


@admin_router.post("/upload-image")
async def upload_image(request: Request, admin: CurrentSuperadmin, file: UploadFile = File(...)):
    """Capa / imagem do corpo. PNG/JPG/WebP até 5 MB (magic bytes validados)."""
    data, detected_mime = await validate_upload(file, _ALLOWED_TYPES, _MAX_SIZE)
    filename = f"blog-{uuid.uuid4().hex}.{_EXT_MAP[detected_mime]}"
    _UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    (_UPLOADS_DIR / filename).write_bytes(data)
    base = settings.PUBLIC_API_URL.rstrip("/") if settings.PUBLIC_API_URL else str(request.base_url).rstrip("/")
    return {"url": f"{base}/uploads/{filename}"}


@admin_router.get("/{post_id}", response_model=PlatformPostRead)
def get_post(post_id: int, admin: CurrentSuperadmin, session: SessionDep):
    return _to_read(_get_or_404(post_id, session))


@admin_router.patch("/{post_id}", response_model=PlatformPostRead)
def update_post(post_id: int, body: PlatformPostUpdate, bg: BackgroundTasks,
                admin: CurrentSuperadmin, session: SessionDep):
    post = _get_or_404(post_id, session)
    data = body.model_dump(exclude_unset=True)

    if "slug" in data:
        new_slug = data.pop("slug")
        if new_slug and new_slug != post.slug:
            if post.published_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="O endereço (slug) não pode mudar depois que o artigo foi publicado.",
                )
            post.slug = _unique_slug(session, new_slug, exclude_id=post.id)

    for required in ("title", "author_name"):
        if required in data and data[required] is None:
            data.pop(required)  # obrigatório; null = não mexer

    content_changed = bool(_PLATFORM_CONTENT_FIELDS & data.keys())
    if "faq" in data:
        post.faq_json = dump_faq(body.faq)
        data.pop("faq")
    if "body_md" in data and data["body_md"] is None:
        data["body_md"] = ""
    for field, value in data.items():
        setattr(post, field, value)

    now = datetime.utcnow()
    post.updated_at = now
    published = post.status == PostStatus.PUBLISHED
    if content_changed and published:
        post.content_updated_at = now
    session.add(post)
    session.commit()
    session.refresh(post)

    if content_changed and published:
        _schedule_ping(bg, post.slug)
    return _to_read(post)


@admin_router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(post_id: int, bg: BackgroundTasks, admin: CurrentSuperadmin, session: SessionDep):
    post = _get_or_404(post_id, session)
    if post.status == PostStatus.PUBLISHED:
        _schedule_ping(bg, post.slug)
    session.delete(post)
    session.commit()
    logger.info("Artigo da plataforma removido id=%d admin_id=%d", post_id, admin.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@admin_router.post("/{post_id}/publish", response_model=PlatformPostRead)
def publish_post(post_id: int, bg: BackgroundTasks, admin: CurrentSuperadmin, session: SessionDep):
    post = _get_or_404(post_id, session)
    if site_blog.word_count(post.body_md) < 50:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="O artigo está muito curto para publicar (mínimo de 50 palavras).",
        )
    if post.status != PostStatus.PUBLISHED:
        now = datetime.utcnow()
        if post.published_at is None:
            post.published_at = now
        else:
            post.content_updated_at = now  # republicação após despublicar
        post.status = PostStatus.PUBLISHED
        post.updated_at = now
        session.add(post)
        session.commit()
        session.refresh(post)
        logger.info("Artigo da plataforma publicado id=%d admin_id=%d", post.id, admin.id)
        _schedule_ping(bg, post.slug)
    return _to_read(post)


@admin_router.post("/{post_id}/unpublish", response_model=PlatformPostRead)
def unpublish_post(post_id: int, bg: BackgroundTasks, admin: CurrentSuperadmin, session: SessionDep):
    """Volta para rascunho. Mantém published_at (e portanto o slug travado)."""
    post = _get_or_404(post_id, session)
    if post.status == PostStatus.PUBLISHED:
        post.status = PostStatus.DRAFT
        post.updated_at = datetime.utcnow()
        session.add(post)
        session.commit()
        session.refresh(post)
        logger.info("Artigo da plataforma despublicado id=%d admin_id=%d", post.id, admin.id)
        _schedule_ping(bg, post.slug)
    return _to_read(post)


@admin_router.get("/{post_id}/preview", response_model=PlatformPostPreview)
def preview_post(post_id: int, admin: CurrentSuperadmin, session: SessionDep):
    """Corpo renderizado (o mesmo HTML sanitizado da página pública), inclusive de rascunho."""
    post = _get_or_404(post_id, session)
    return PlatformPostPreview(html=site_blog.render_markdown(post.body_md))


# ---------------------------------------------------------------------------
# Público (sem auth)
# ---------------------------------------------------------------------------

def _summary_fields(post: PlatformPost, include_body: bool) -> dict:
    return dict(
        slug=post.slug,
        title=post.title,
        excerpt=post.excerpt,
        category=post.category,
        cover_image_url=post.cover_image_url,
        cover_image_alt=post.cover_image_alt,
        author_name=post.author_name,
        published_at=post.published_at,
        content_updated_at=post.content_updated_at,
        reading_minutes=site_blog.reading_minutes(post.body_md),
        body_md=post.body_md if include_body else None,
    )


@public_router.get("/", response_model=list[PublicPostSummary])
def public_list(session: SessionDep, response: Response, include_body: bool = False):
    """Artigos publicados, mais recentes primeiro."""
    posts = session.exec(
        select(PlatformPost)
        .where(PlatformPost.status == PostStatus.PUBLISHED)
        .order_by(PlatformPost.published_at.desc())  # type: ignore[union-attr]
    ).all()
    response.headers["Cache-Control"] = "public, max-age=60"
    return [PublicPostSummary(**_summary_fields(p, include_body)) for p in posts]


@public_router.get("/indexnow-key", response_class=PlainTextResponse)
def public_indexnow_key():
    """Chave IndexNow do site da plataforma, servida pelo SvelteKit em /indexnow-key.txt."""
    return PlainTextResponse(site_blog.platform_indexnow_key(),
                             headers={"Cache-Control": "public, max-age=86400"})


@public_router.get("/{slug}", response_model=PublicPostDetail)
def public_detail(slug: str, session: SessionDep, response: Response):
    post = session.exec(
        select(PlatformPost).where(PlatformPost.slug == slug, PlatformPost.status == PostStatus.PUBLISHED)
    ).first()
    if not post:
        raise HTTPException(status_code=404, detail="Artigo não encontrado.")
    response.headers["Cache-Control"] = "public, max-age=60"
    return PublicPostDetail(
        **_summary_fields(post, include_body=True),
        focus_keyword=post.focus_keyword,
        html=site_blog.render_markdown(post.body_md),
        faq=parse_faq(post.faq_json),
        word_count=site_blog.word_count(post.body_md),
    )
