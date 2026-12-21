"""
Páginas públicas dos artigos — HTML pronto, fora do prefixo /api.

Rotas (montadas na raiz do app):
  /artigos/                   índice
  /artigos/{slug}             artigo
  /artigos/feed.xml           RSS
  /artigos/indexnow-key.txt   chave do IndexNow
  /sitemap.xml                home + páginas fixas do tema + artigos

O tenant vem do TenantMiddleware. No site próprio da escola (ex:
enjoy2learn-idiomas.com.br) o Caddy injeta `X-Tenant-Subdomain` nessas rotas.
Só respondem se SiteContent.public_site_url estiver preenchido; requests com
outro Host levam 301 pra URL pública (um único endereço canônico por artigo).
"""

import math
from typing import Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, Path, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from sqlmodel import Session, select

from app.api.deps import SessionDep
from app.models.site import PostStatus, SiteContent, SitePost
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.site_posts import parse_faq
from app.services import site_blog

router = APIRouter(include_in_schema=False)

_CACHE = {"Cache-Control": "public, max-age=300"}


class _Site:
    def __init__(self, tenant: Tenant, site_url: str, theme: dict):
        self.tenant = tenant
        self.site_url = site_url
        self.theme = theme


def theme_for(session: Session, tenant: Tenant) -> dict:
    theme = dict(site_blog.get_theme(tenant.subdomain))
    if not theme.get("site_name"):
        content = session.exec(select(SiteContent).where(SiteContent.tenant_id == tenant.id)).first()
        theme["site_name"] = (content.display_name if content else None) or tenant.name
    return theme


def _resolve(request: Request, session: Session) -> "_Site | Response":
    """Site da escola deste request, ou a resposta a devolver (404/301)."""
    tenant: Optional[Tenant] = getattr(request.state, "tenant", None)
    if tenant is None:
        return PlainTextResponse("Not Found", status_code=404)
    site_url = site_blog.site_url_for(session, tenant.id)
    if not site_url:
        return PlainTextResponse("Not Found", status_code=404)

    if request.headers.get("host", "") != urlsplit(site_url).netloc:
        target = site_url + request.url.path + (f"?{request.url.query}" if request.url.query else "")
        return RedirectResponse(target, status_code=301)
    return _Site(tenant, site_url, theme_for(session, tenant))


def _published(session: Session, tenant_id: int) -> list[SitePost]:
    return list(session.exec(
        select(SitePost)
        .where(SitePost.tenant_id == tenant_id, SitePost.status == PostStatus.PUBLISHED)
        .order_by(SitePost.published_at.desc())  # type: ignore[union-attr]
        .limit(500)
    ).all())


POSTS_PER_PAGE = 6


def post_cards(session: Session, site: "_Site", posts: list[SitePost]) -> list[dict]:
    """Dados prontos para o feed: capa, autor, resumo e tempo de leitura."""
    author_ids = {p.author_user_id for p in posts if p.author_user_id}
    authors: dict[int, str] = {}
    if author_ids:
        for user in session.exec(select(User).where(User.id.in_(author_ids))).all():
            authors[user.id] = user.full_name

    cards = []
    for post in posts:
        image = post.cover_image_url or site_blog.first_image(post.body_md) or site.theme.get("default_image")
        cards.append({
            "slug": post.slug,
            "title": post.title,
            "excerpt": post.excerpt or site_blog.plain_excerpt(post.body_md),
            "category": post.category,
            "published_at": post.published_at,
            "reading_minutes": site_blog.reading_minutes(post.body_md),
            "author_name": authors.get(post.author_user_id) if post.author_user_id else None,
            "image_url": site_blog.abs_url(site.site_url, image),
            "image_alt": post.cover_image_alt or post.title,
        })
    return cards


def related_posts(session: Session, post: SitePost, limit: int = 3) -> list[SitePost]:
    """Mesma categoria primeiro, completando com os mais recentes."""
    others = [p for p in _published(session, post.tenant_id) if p.id != post.id]
    same = [p for p in others if post.category and p.category == post.category]
    rest = [p for p in others if p not in same]
    return (same + rest)[:limit]


# ---------------------------------------------------------------------------
# Rotas
# ---------------------------------------------------------------------------

@router.api_route("/artigos", methods=["GET", "HEAD"])
def posts_no_slash(request: Request, session: SessionDep):
    site = _resolve(request, session)
    if isinstance(site, Response):
        return site
    return RedirectResponse(site.site_url + site_blog.POSTS_PATH + "/", status_code=301)


@router.api_route("/artigos/", methods=["GET", "HEAD"], response_class=HTMLResponse)
def posts_index(request: Request, session: SessionDep, page: int = Query(1, ge=1)):
    site = _resolve(request, session)
    if isinstance(site, Response):
        return site
    all_posts = _published(session, site.tenant.id)
    total_pages = max(1, math.ceil(len(all_posts) / POSTS_PER_PAGE))
    page = min(page, total_pages)
    posts = all_posts[(page - 1) * POSTS_PER_PAGE: page * POSTS_PER_PAGE]
    html = site_blog.render_index_page(
        subdomain=site.tenant.subdomain, site_url=site.site_url, theme=site.theme,
        posts=posts, cards=post_cards(session, site, posts),
        page=page, total_pages=total_pages, tenant_subdomain=site.tenant.subdomain,
    )
    return HTMLResponse(html, headers=_CACHE)


@router.api_route("/artigos/feed.xml", methods=["GET", "HEAD"])
def posts_feed(request: Request, session: SessionDep):
    site = _resolve(request, session)
    if isinstance(site, Response):
        return site
    xml = site_blog.build_rss(site.site_url, site.theme, _published(session, site.tenant.id))
    return Response(xml, media_type="application/rss+xml; charset=utf-8", headers=_CACHE)


@router.api_route("/artigos/indexnow-key.txt", methods=["GET", "HEAD"])
def indexnow_key(request: Request, session: SessionDep):
    site = _resolve(request, session)
    if isinstance(site, Response):
        return site
    return PlainTextResponse(site_blog.indexnow_key(site.tenant.id))


@router.api_route("/artigos/{slug}", methods=["GET", "HEAD"], response_class=HTMLResponse)
def post_page(request: Request, session: SessionDep,
              slug: str = Path(max_length=120)):
    site = _resolve(request, session)
    if isinstance(site, Response):
        return site

    post = None
    if site_blog.slugify(slug, max_len=120) == slug:  # rejeita lixo antes de ir ao banco
        post = session.exec(
            select(SitePost).where(
                SitePost.tenant_id == site.tenant.id,
                SitePost.slug == slug,
                SitePost.status == PostStatus.PUBLISHED,
            )
        ).first()
    if not post:
        html = site_blog.render_not_found(subdomain=site.tenant.subdomain, site_url=site.site_url, theme=site.theme)
        return HTMLResponse(html, status_code=404)

    author = session.get(User, post.author_user_id) if post.author_user_id else None
    html = site_blog.render_post_page(
        subdomain=site.tenant.subdomain, site_url=site.site_url, theme=site.theme, post=post,
        faq=parse_faq(post.faq_json), author_name=author.full_name if author else None,
        related=related_posts(session, post),
    )
    return HTMLResponse(html, headers=_CACHE)


@router.api_route("/sitemap.xml", methods=["GET", "HEAD"])
def sitemap(request: Request, session: SessionDep):
    site = _resolve(request, session)
    if isinstance(site, Response):
        return site
    xml = site_blog.build_sitemap(site.site_url, site.theme, _published(session, site.tenant.id))
    return Response(xml, media_type="application/xml; charset=utf-8", headers=_CACHE)
