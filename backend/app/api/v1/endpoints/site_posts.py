"""
Artigos do site (blog) — CRUD autenticado.

Regras de acesso: OWNER/ADMIN do tenant. A leitura pública é em
app/api/public_site_pages.py (HTML pronto em /artigos/).

Slug: gerado do título; editável só enquanto o artigo nunca foi publicado
(mudar depois quebraria links já indexados e compartilhados).
"""

import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response, status
from fastapi.responses import HTMLResponse
from sqlmodel import Session, select

from app.api.deps import OwnerOrAdmin, SessionDep
from app.api.public_site_pages import related_posts, theme_for
from app.models.site import PostStatus, SitePost
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.site_posts import (
    PostCreate,
    PostListItem,
    PostRead,
    PostUpdate,
    dump_faq,
    parse_faq,
)
from app.services import site_blog
from app.services.site_blog import site_url_for

logger = logging.getLogger(__name__)
router = APIRouter()

# Campos cuja mudança conta como "conteúdo atualizado" (dateModified / IndexNow).
_CONTENT_FIELDS = {"title", "excerpt", "body_md", "faq", "cover_image_url", "cover_image_alt", "category"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_post_or_404(post_id: int, tenant_id: int, session: Session) -> SitePost:
    post = session.exec(
        select(SitePost).where(SitePost.id == post_id, SitePost.tenant_id == tenant_id)
    ).first()
    if not post:
        raise HTTPException(status_code=404, detail="Artigo não encontrado.")
    return post


def _unique_slug(session: Session, tenant_id: int, base: str, exclude_id: Optional[int] = None) -> str:
    slug, n = base, 2
    while True:
        q = select(SitePost.id).where(SitePost.tenant_id == tenant_id, SitePost.slug == slug)
        if exclude_id is not None:
            q = q.where(SitePost.id != exclude_id)
        if not session.exec(q).first():
            return slug
        suffix = f"-{n}"
        slug = base[: 120 - len(suffix)] + suffix
        n += 1


def _public_url(post: SitePost, site_url: Optional[str]) -> Optional[str]:
    if site_url and post.status == PostStatus.PUBLISHED:
        return site_blog.post_url(site_url, post.slug)
    return None


def _to_list_item(post: SitePost, site_url: Optional[str]) -> PostListItem:
    item = PostListItem.model_validate(post)
    item.public_url = _public_url(post, site_url)
    return item


def _to_read(post: SitePost, site_url: Optional[str]) -> PostRead:
    return PostRead(
        id=post.id,
        slug=post.slug,
        title=post.title,
        category=post.category,
        status=post.status,
        published_at=post.published_at,
        updated_at=post.updated_at,
        public_url=_public_url(post, site_url),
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


def _schedule_ping(bg: BackgroundTasks, site_url: Optional[str], tenant_id: int, post: SitePost) -> None:
    if site_url:
        bg.add_task(
            site_blog.ping_indexnow, site_url, tenant_id,
            [site_blog.post_url(site_url, post.slug), site_url + site_blog.POSTS_PATH + "/"],
        )


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

@router.get("/", response_model=list[PostListItem])
def list_posts(current_user: OwnerOrAdmin, session: SessionDep):
    """Todos os artigos do tenant (rascunhos e publicados), mais recentes primeiro."""
    posts = session.exec(
        select(SitePost)
        .where(SitePost.tenant_id == current_user.tenant_id)
        .order_by(SitePost.updated_at.desc())  # type: ignore[attr-defined]
    ).all()
    site_url = site_url_for(session, current_user.tenant_id)
    return [_to_list_item(p, site_url) for p in posts]


@router.post("/", response_model=PostRead, status_code=status.HTTP_201_CREATED)
def create_post(body: PostCreate, current_user: OwnerOrAdmin, session: SessionDep):
    """Cria um rascunho. Slug vem do título se não informado."""
    data = body.model_dump(exclude_unset=True, exclude={"faq", "slug", "title"})
    post = SitePost(
        tenant_id=current_user.tenant_id,
        author_user_id=current_user.id,
        title=body.title,
        slug=_unique_slug(session, current_user.tenant_id, body.slug or site_blog.slugify(body.title)),
        faq_json=dump_faq(body.faq),
        **{k: v for k, v in data.items() if v is not None},
    )
    session.add(post)
    session.commit()
    session.refresh(post)
    logger.info("Artigo criado id=%d tenant_id=%d user_id=%d", post.id, post.tenant_id, current_user.id)
    return _to_read(post, site_url_for(session, current_user.tenant_id))


@router.get("/{post_id}", response_model=PostRead)
def get_post(post_id: int, current_user: OwnerOrAdmin, session: SessionDep):
    post = _get_post_or_404(post_id, current_user.tenant_id, session)
    return _to_read(post, site_url_for(session, current_user.tenant_id))


@router.patch("/{post_id}", response_model=PostRead)
def update_post(post_id: int, body: PostUpdate, bg: BackgroundTasks,
                current_user: OwnerOrAdmin, session: SessionDep):
    post = _get_post_or_404(post_id, current_user.tenant_id, session)
    data = body.model_dump(exclude_unset=True)

    if "slug" in data:
        new_slug = data.pop("slug")
        if new_slug and new_slug != post.slug:
            if post.published_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="O endereço (slug) não pode mudar depois que o artigo foi publicado.",
                )
            post.slug = _unique_slug(session, post.tenant_id, new_slug, exclude_id=post.id)

    if "title" in data and data["title"] is None:
        data.pop("title")  # título é obrigatório; null = não mexer

    content_changed = bool(_CONTENT_FIELDS & data.keys())
    if "faq" in data:
        post.faq_json = dump_faq(body.faq)
        data.pop("faq")
    if "body_md" in data and data["body_md"] is None:
        data["body_md"] = ""
    for field, value in data.items():
        setattr(post, field, value)

    now = datetime.utcnow()
    post.updated_at = now
    if content_changed and post.status == PostStatus.PUBLISHED:
        post.content_updated_at = now
    session.add(post)
    session.commit()
    session.refresh(post)

    site_url = site_url_for(session, current_user.tenant_id)
    if content_changed and post.status == PostStatus.PUBLISHED:
        _schedule_ping(bg, site_url, post.tenant_id, post)
    return _to_read(post, site_url)


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(post_id: int, bg: BackgroundTasks, current_user: OwnerOrAdmin, session: SessionDep):
    post = _get_post_or_404(post_id, current_user.tenant_id, session)
    was_published = post.status == PostStatus.PUBLISHED
    site_url = site_url_for(session, current_user.tenant_id)
    # Avisa o IndexNow com os dados lidos ANTES do delete (depois do commit o
    # objeto expira e acessar post.slug levanta ObjectDeletedError).
    if was_published:
        _schedule_ping(bg, site_url, current_user.tenant_id, post)
    session.delete(post)
    session.commit()
    logger.info("Artigo removido id=%d tenant_id=%d user_id=%d", post_id, current_user.tenant_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Publicação
# ---------------------------------------------------------------------------

@router.post("/{post_id}/publish", response_model=PostRead)
def publish_post(post_id: int, bg: BackgroundTasks, current_user: OwnerOrAdmin, session: SessionDep):
    post = _get_post_or_404(post_id, current_user.tenant_id, session)
    site_url = site_url_for(session, current_user.tenant_id)
    if not site_url:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="O site desta escola ainda não tem endereço público configurado para artigos.",
        )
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
        logger.info("Artigo publicado id=%d tenant_id=%d user_id=%d", post.id, post.tenant_id, current_user.id)
        _schedule_ping(bg, site_url, post.tenant_id, post)
    return _to_read(post, site_url)


@router.post("/{post_id}/unpublish", response_model=PostRead)
def unpublish_post(post_id: int, bg: BackgroundTasks, current_user: OwnerOrAdmin, session: SessionDep):
    """Volta para rascunho. Mantém published_at (e portanto o slug travado)."""
    post = _get_post_or_404(post_id, current_user.tenant_id, session)
    site_url = site_url_for(session, current_user.tenant_id)
    if post.status == PostStatus.PUBLISHED:
        post.status = PostStatus.DRAFT
        post.updated_at = datetime.utcnow()
        session.add(post)
        session.commit()
        session.refresh(post)
        logger.info("Artigo despublicado id=%d tenant_id=%d user_id=%d", post.id, post.tenant_id, current_user.id)
        _schedule_ping(bg, site_url, post.tenant_id, post)
    return _to_read(post, site_url)


@router.get("/{post_id}/preview", response_class=HTMLResponse)
def preview_post(post_id: int, current_user: OwnerOrAdmin, session: SessionDep):
    """HTML do artigo como ficará publicado (inclusive rascunho), com noindex.
    O editor exibe num <iframe srcdoc>."""
    post = _get_post_or_404(post_id, current_user.tenant_id, session)
    site_url = site_url_for(session, current_user.tenant_id)
    if not site_url:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="O site desta escola ainda não tem endereço público configurado para artigos.",
        )
    tenant = session.get(Tenant, current_user.tenant_id)
    theme = theme_for(session, tenant)
    author = session.get(User, post.author_user_id) if post.author_user_id else None
    html = site_blog.render_post_page(
        subdomain=tenant.subdomain, site_url=site_url, theme=theme, post=post,
        faq=parse_faq(post.faq_json), author_name=author.full_name if author else None,
        related=related_posts(session, post), preview=True,
    )
    return HTMLResponse(html, headers={"X-Robots-Tag": "noindex", "Cache-Control": "no-store"})
