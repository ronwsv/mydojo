"""
Artigos do site (blog) — renderização server-side.

Os artigos saem como HTML pronto (não SPA) porque os crawlers de IA (GPTBot,
ClaudeBot, PerplexityBot) e boa parte do rastreamento do Bing não executam JS.

Temas: templates em app/templates/blog/default/. Uma escola pode sobrescrever
qualquer template criando app/templates/blog/tenants/<subdominio>/<arquivo>
(o loader procura lá primeiro) e ajustar metadados em theme.json na mesma pasta.

Segurança: o corpo vem em Markdown escrito pela escola e é publicado no domínio
dela, então passa por nh3 (allowlist) depois do Markdown. Todo o resto entra nos
templates com autoescape.
"""

import hashlib
import hmac
import json
import logging
import math
import re
import unicodedata
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlsplit
from xml.sax.saxutils import escape as xml_escape

import httpx
import markdown
import nh3
from jinja2 import ChoiceLoader, Environment, FileSystemLoader

from sqlmodel import Session, select

from app.core.config import settings
from app.models.site import SiteContent

logger = logging.getLogger(__name__)

TEMPLATES_ROOT = Path(__file__).resolve().parent.parent / "templates" / "blog"
POSTS_PATH = "/artigos"

_MONTHS_PT = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]

def site_url_for(session: Session, tenant_id: int) -> Optional[str]:
    """URL pública do site da escola (sem barra final), ou None se artigos desligados."""
    content = session.exec(select(SiteContent).where(SiteContent.tenant_id == tenant_id)).first()
    if not content or not content.public_site_url:
        return None
    return content.public_site_url.rstrip("/")


# ---------------------------------------------------------------------------
# Slug
# ---------------------------------------------------------------------------

def slugify(text: str, max_len: int = 80) -> str:
    """'Oratória no Tribunal: guia' → 'oratoria-no-tribunal-guia'."""
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", norm.lower()).strip("-")
    if len(slug) > max_len:
        slug = slug[:max_len].rsplit("-", 1)[0] or slug[:max_len]
    return slug or "artigo"


# ---------------------------------------------------------------------------
# Markdown → HTML seguro
# ---------------------------------------------------------------------------

_ALLOWED_TAGS = {
    "p", "br", "hr", "h2", "h3", "h4", "h5", "h6",
    "strong", "em", "b", "i", "u", "s", "del", "ins", "mark", "sub", "sup", "small",
    "blockquote", "ul", "ol", "li", "dl", "dt", "dd",
    "a", "img", "figure", "figcaption",
    "code", "pre", "kbd", "abbr",
    "table", "thead", "tbody", "tr", "th", "td", "caption",
    "div",  # rodapé de notas do Markdown (class="footnote")
}
_ALLOWED_ATTRS = {
    "a": {"href", "title", "id"},
    "img": {"src", "alt", "title", "width", "height"},
    "h2": {"id"}, "h3": {"id"}, "h4": {"id"},
    "li": {"id"}, "sup": {"id"},
    "abbr": {"title"},
    "ol": {"start"},
    "th": {"colspan", "rowspan"}, "td": {"colspan", "rowspan"},
    "div": {"class"},
}
_URL_SCHEMES = {"http", "https", "mailto"}


def _demote_h1(html: str) -> str:
    # O título do artigo já é o <h1> da página; "# Seção" no corpo vira <h2>.
    return re.sub(r"<(/?)h1\b", r"<\1h2", html)


def render_markdown(md_text: str) -> str:
    md = markdown.Markdown(
        extensions=["extra", "sane_lists", "toc"],
        extension_configs={"toc": {"slugify": lambda value, sep: slugify(value)}},
        output_format="html",
    )
    raw = _demote_h1(md.convert(md_text or ""))
    return nh3.clean(
        raw,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRS,
        url_schemes=_URL_SCHEMES,
        link_rel="noopener",
        set_tag_attribute_values={"img": {"loading": "lazy", "decoding": "async"}},
        strip_comments=True,
    )


def word_count(md_text: str) -> int:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", md_text or "")   # imagens
    text = re.sub(r"\]\([^)]*\)", "]", text)                       # urls de links
    return len(re.findall(r"\w+", text))


def reading_minutes(md_text: str) -> int:
    words = word_count(md_text)
    return max(1, math.ceil(words / 200)) if words else 0


_MD_IMG_RE = re.compile(r"!\[[^\]]*\]\(\s*(?:<)?([^)\s>]+)")
_HTML_IMG_RE = re.compile(r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"']", re.IGNORECASE)


def first_image(md_text: str) -> Optional[str]:
    """Primeira imagem do corpo do artigo (Markdown ou HTML), se houver."""
    for regex in (_MD_IMG_RE, _HTML_IMG_RE):
        match = regex.search(md_text or "")
        if match:
            return match.group(1)
    return None


def plain_excerpt(md_text: str, limit: int = 180) -> str:
    """Resumo de emergência quando o artigo não tem excerpt preenchido."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", md_text or "")
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[#>*_`~]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(".,;:") + "…"


def format_date_pt(dt: Optional[datetime]) -> str:
    if not dt:
        return ""
    return f"{dt.day} de {_MONTHS_PT[dt.month - 1]} de {dt.year}"


def iso_z(dt: Optional[datetime]) -> Optional[str]:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def jsonld(obj: Any) -> str:
    """JSON pra <script type=application/ld+json>; '</' escapado p/ não fechar a tag."""
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


# ---------------------------------------------------------------------------
# Tema por escola
# ---------------------------------------------------------------------------

_SAFE_DIR = re.compile(r"^[a-z0-9-]+$")

_THEME_DEFAULTS: dict[str, Any] = {
    "site_name": None,          # fallback: SiteContent.display_name / Tenant.name
    "lang": "pt-BR",
    "og_locale": "pt_BR",
    "org_id": None,             # "/#org" → @id do publisher (casa com o JSON-LD da home)
    "author_id": None,          # "/#dennis" → @id do autor
    "author_name": None,        # fallback: nome do usuário que criou o artigo
    "author_same_as": [],
    "author_role": None,        # Bloco "Sobre o autor" só aparece com author_bio
    "author_bio": None,
    "author_photo": None,       # caminho no site da escola, ex: "/assets/img/autor.jpg"
    "default_image": None,      # og:image quando o artigo não tem capa
    "logo": None,
    "sitemap_static": ["/"],    # páginas fixas do site incluídas no sitemap
    "umami_website_id": None,
    "index_title": "Artigos",
    "index_description": None,
}


def _tenant_dir(subdomain: Optional[str]) -> Optional[Path]:
    if not subdomain or not _SAFE_DIR.match(subdomain):
        return None
    d = TEMPLATES_ROOT / "tenants" / subdomain
    return d if d.is_dir() else None


@lru_cache(maxsize=64)
def get_theme(subdomain: Optional[str]) -> dict[str, Any]:
    theme = dict(_THEME_DEFAULTS)
    d = _tenant_dir(subdomain)
    if d and (d / "theme.json").is_file():
        try:
            theme.update(json.loads((d / "theme.json").read_text(encoding="utf-8")))
        except ValueError:
            logger.exception("theme.json inválido para tenant %s", subdomain)
    return theme


@lru_cache(maxsize=64)
def get_env(subdomain: Optional[str]) -> Environment:
    loaders = []
    d = _tenant_dir(subdomain)
    if d:
        loaders.append(FileSystemLoader(str(d)))
    loaders.append(FileSystemLoader(str(TEMPLATES_ROOT / "default")))
    # Raiz: permite ao tema da escola estender "default/base.html" explicitamente.
    loaders.append(FileSystemLoader(str(TEMPLATES_ROOT)))
    env = Environment(loader=ChoiceLoader(loaders), autoescape=True, trim_blocks=True, lstrip_blocks=True)
    env.filters["date_pt"] = format_date_pt
    env.filters["iso_z"] = iso_z
    env.filters["reading_minutes"] = reading_minutes
    env.filters["first_image"] = first_image
    env.filters["plain_excerpt"] = plain_excerpt
    return env


def abs_url(site_url: str, path_or_url: Optional[str]) -> Optional[str]:
    if not path_or_url:
        return None
    if path_or_url.startswith(("http://", "https://")):
        return path_or_url
    return site_url + (path_or_url if path_or_url.startswith("/") else "/" + path_or_url)


# ---------------------------------------------------------------------------
# JSON-LD
# ---------------------------------------------------------------------------

def _publisher(site_url: str, theme: dict) -> dict:
    pub: dict[str, Any] = {"@type": "Organization", "name": theme["site_name"], "url": site_url + "/"}
    if theme.get("org_id"):
        pub["@id"] = abs_url(site_url, theme["org_id"])
    if theme.get("logo"):
        pub["logo"] = abs_url(site_url, theme["logo"])
    return pub


def _author(site_url: str, theme: dict, author_name: Optional[str]) -> dict:
    author: dict[str, Any] = {"@type": "Person", "name": theme.get("author_name") or author_name or theme["site_name"]}
    if theme.get("author_id"):
        author["@id"] = abs_url(site_url, theme["author_id"])
    if theme.get("author_same_as"):
        author["sameAs"] = theme["author_same_as"]
    return author


def post_jsonld(*, site_url: str, theme: dict, post, faq: list, author_name: Optional[str],
                url: str, image: Optional[str], words: int) -> list[dict]:
    article = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "@id": url + "#artigo",
        "mainEntityOfPage": url,
        "url": url,
        "headline": post.title[:110],
        "description": post.excerpt or "",
        "inLanguage": theme["lang"],
        "datePublished": iso_z(post.published_at),
        "dateModified": iso_z(post.content_updated_at or post.published_at),
        "author": _author(site_url, theme, author_name),
        "publisher": _publisher(site_url, theme),
        "wordCount": words,
    }
    if image:
        article["image"] = image
    if post.category:
        article["articleSection"] = post.category
    if post.focus_keyword:
        article["keywords"] = post.focus_keyword

    graph = [
        article,
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Início", "item": site_url + "/"},
                {"@type": "ListItem", "position": 2, "name": theme["index_title"], "item": site_url + POSTS_PATH + "/"},
                {"@type": "ListItem", "position": 3, "name": post.title, "item": url},
            ],
        },
    ]
    if faq:
        graph.append({
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": i.q, "acceptedAnswer": {"@type": "Answer", "text": i.a}}
                for i in faq
            ],
        })
    return graph


# ---------------------------------------------------------------------------
# Páginas
# ---------------------------------------------------------------------------

def post_url(site_url: str, slug: str) -> str:
    return f"{site_url}{POSTS_PATH}/{slug}"


def render_post_page(*, subdomain: str, site_url: str, theme: dict, post, faq: list,
                     author_name: Optional[str], related: list, preview: bool = False) -> str:
    url = post_url(site_url, post.slug)
    image = abs_url(site_url, post.cover_image_url or theme.get("default_image"))
    words = word_count(post.body_md)
    return get_env(subdomain).get_template("post.html").render(
        site_url=site_url,
        theme=theme,
        post=post,
        body_html=render_markdown(post.body_md),
        faq=faq,
        author_name=theme.get("author_name") or author_name,
        canonical=url,
        og_image=image,
        reading_minutes=reading_minutes(post.body_md),
        jsonld_blocks=[jsonld(b) for b in post_jsonld(
            site_url=site_url, theme=theme, post=post, faq=faq,
            author_name=author_name, url=url, image=image, words=words)],
        related=related,
        posts_path=POSTS_PATH,
        preview=preview,
    )


def render_index_page(*, subdomain: str, site_url: str, theme: dict, posts: list,
                      cards: Optional[list] = None, page: int = 1, total_pages: int = 1,
                      tenant_subdomain: Optional[str] = None) -> str:
    canonical = site_url + POSTS_PATH + "/" + (f"?page={page}" if page > 1 else "")
    blog = {
        "@context": "https://schema.org",
        "@type": "Blog",
        "@id": canonical + "#blog",
        "url": canonical,
        "name": f'{theme["index_title"]} — {theme["site_name"]}',
        "inLanguage": theme["lang"],
        "publisher": _publisher(site_url, theme),
        "blogPost": [
            {"@type": "BlogPosting", "headline": p.title, "url": post_url(site_url, p.slug),
             "datePublished": iso_z(p.published_at)}
            for p in posts[:50]
        ],
    }
    return get_env(subdomain).get_template("index.html").render(
        site_url=site_url,
        theme=theme,
        posts=posts,
        cards=cards or [],
        page=page,
        total_pages=total_pages,
        tenant_subdomain=tenant_subdomain or subdomain,
        canonical=canonical,
        og_image=abs_url(site_url, theme.get("default_image")),
        jsonld_blocks=[jsonld(blog)],
        posts_path=POSTS_PATH,
    )


def render_not_found(*, subdomain: str, site_url: str, theme: dict) -> str:
    return get_env(subdomain).get_template("404.html").render(
        site_url=site_url, theme=theme, posts_path=POSTS_PATH, canonical=None,
        og_image=None, jsonld_blocks=[],
    )


# ---------------------------------------------------------------------------
# Sitemap e RSS
# ---------------------------------------------------------------------------

def build_sitemap(site_url: str, theme: dict, posts: list) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path in theme.get("sitemap_static") or ["/"]:
        lines.append(f"  <url><loc>{xml_escape(abs_url(site_url, path))}</loc></url>")
    if posts:
        newest = max(p.content_updated_at or p.published_at for p in posts)
        lines.append(f"  <url><loc>{xml_escape(site_url + POSTS_PATH + '/')}</loc>"
                     f"<lastmod>{newest.strftime('%Y-%m-%d')}</lastmod></url>")
    for p in posts:
        last = p.content_updated_at or p.published_at
        lines.append(f"  <url><loc>{xml_escape(post_url(site_url, p.slug))}</loc>"
                     f"<lastmod>{last.strftime('%Y-%m-%d')}</lastmod></url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def build_rss(site_url: str, theme: dict, posts: list) -> str:
    def rfc822(dt: datetime) -> str:
        return dt.strftime("%a, %d %b %Y %H:%M:%S +0000")

    items = []
    for p in posts[:20]:
        url = post_url(site_url, p.slug)
        items.append(
            "    <item>\n"
            f"      <title>{xml_escape(p.title)}</title>\n"
            f"      <link>{xml_escape(url)}</link>\n"
            f"      <guid isPermaLink=\"true\">{xml_escape(url)}</guid>\n"
            f"      <pubDate>{rfc822(p.published_at)}</pubDate>\n"
            f"      <description>{xml_escape(p.excerpt or '')}</description>\n"
            "    </item>"
        )
    title = f'{theme["index_title"]} — {theme["site_name"]}'
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        f"    <title>{xml_escape(title)}</title>\n"
        f"    <link>{xml_escape(site_url + POSTS_PATH + '/')}</link>\n"
        f'    <atom:link href="{xml_escape(site_url + POSTS_PATH + "/feed.xml")}" rel="self" type="application/rss+xml"/>\n'
        f"    <description>{xml_escape(theme.get('index_description') or title)}</description>\n"
        f"    <language>{xml_escape(theme['lang'])}</language>\n"
        + ("\n".join(items) + "\n" if items else "")
        + "  </channel>\n</rss>\n"
    )


# ---------------------------------------------------------------------------
# IndexNow (Bing, Yandex, Seznam…) — avisa na hora que uma URL mudou
# ---------------------------------------------------------------------------

INDEXNOW_KEY_PATH = POSTS_PATH + "/indexnow-key.txt"


def _derive_indexnow_key(scope: str) -> str:
    # HMAC: a chave é pública (fica num .txt no site), o SECRET_KEY não vaza.
    return hmac.new(settings.SECRET_KEY.encode(), f"indexnow:{scope}".encode(),
                    hashlib.sha256).hexdigest()[:32]


def indexnow_key(tenant_id: int) -> str:
    """Chave estável por escola, derivada do SECRET_KEY (nada pra configurar)."""
    return _derive_indexnow_key(str(tenant_id))


def platform_indexnow_key() -> str:
    """Chave do site da plataforma (bazarof.com.br). Escopo distinto das escolas."""
    return _derive_indexnow_key("platform")


# Na raiz do host: cobre qualquer URL de bazarof.com.br (regra do keyLocation).
PLATFORM_INDEXNOW_KEY_PATH = "/indexnow-key.txt"


def _send_indexnow(site_url: str, key: str, key_location: str, urls: list[str], label: str) -> None:
    if not settings.INDEXNOW_ENABLED or not urls:
        return
    payload = {
        "host": urlsplit(site_url).hostname,
        "key": key,
        "keyLocation": key_location,
        "urlList": urls,
    }
    try:
        r = httpx.post("https://api.indexnow.org/indexnow", json=payload, timeout=10)
        logger.info("IndexNow %s %s → HTTP %d", label, urls, r.status_code)
    except httpx.HTTPError as exc:
        logger.warning("IndexNow falhou %s: %s", label, exc)


def ping_indexnow(site_url: str, tenant_id: int, urls: list[str]) -> None:
    """Best-effort; roda em BackgroundTasks. Falha só loga."""
    _send_indexnow(site_url, indexnow_key(tenant_id), site_url + INDEXNOW_KEY_PATH,
                   urls, f"tenant_id={tenant_id}")


def ping_indexnow_platform(urls: list[str]) -> None:
    """IndexNow do blog da plataforma. Best-effort, como ping_indexnow."""
    site_url = settings.PLATFORM_SITE_URL.rstrip("/")
    _send_indexnow(site_url, platform_indexnow_key(), site_url + PLATFORM_INDEXNOW_KEY_PATH,
                   urls, "plataforma")
