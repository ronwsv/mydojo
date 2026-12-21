from datetime import datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel, UniqueConstraint


class CtaType(str, Enum):
    SCHEDULE = "schedule"   # "Agendar aula experimental"
    WHATSAPP = "whatsapp"   # "Falar no WhatsApp"
    PLANS = "plans"         # "Ver planos"


class SiteContent(SQLModel, table=True):
    """
    Conteúdo editável do site vitrine de cada tenant.
    Relação 1:1 com Tenant — garantida por UniqueConstraint em tenant_id.
    Criado automaticamente no primeiro acesso ao editor.
    """

    __tablename__ = "site_contents"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_site_content_tenant"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)

    # Perfil público
    display_name: Optional[str] = None         # Nome exibido no site
    title: Optional[str] = None                # Tagline: "Professora de Inglês | Conversação"
    bio: Optional[str] = None                  # Texto de apresentação (markdown suportado)
    photo_url: Optional[str] = None            # URL da foto de perfil (logo/avatar)
    video_url: Optional[str] = None            # URL de vídeo de apresentação (opcional)

    # Galeria — 3 imagens independentes para as seções do site
    gallery_image_1: Optional[str] = None      # Seção Hero (imagem principal)
    gallery_image_2: Optional[str] = None      # Seção Sobre Nós
    gallery_image_3: Optional[str] = None      # Banner CTA

    # Contato público
    whatsapp: Optional[str] = None             # Número WhatsApp (ex: "5511999999999")
    contact_email: Optional[str] = None        # Email público (pode diferir do email da conta)
    instagram_url: Optional[str] = None
    linkedin_url: Optional[str] = None
    facebook_url: Optional[str] = None

    # Configurações do site
    primary_cta: CtaType = Field(default=CtaType.SCHEDULE)
    primary_color: str = Field(default="#4F46E5")   # Hex para personalização visual
    is_published: bool = Field(default=False)        # True = site visível ao público

    # SEO
    meta_title: Optional[str] = None
    meta_description: Optional[str] = None

    # Google
    google_place_id: Optional[str] = None          # ID do local no Google (para importar avaliações)
    google_maps_embed_url: Optional[str] = None    # URL de embed do Google Maps (Share → Embed)

    # Artigos (/artigos/) — URL pública do site próprio da escola, sem barra final
    # (ex: "https://enjoy2learn-idiomas.com.br"). Vazio = artigos públicos desligados.
    # É a base dos canonicals, do sitemap e do IndexNow; requests vindos de outro
    # host levam 301 pra cá (evita conteúdo duplicado via api.bazarof.com.br).
    public_site_url: Optional[str] = None

    # Controle
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class SiteService(SQLModel, table=True):
    """
    Serviço/pacote ofertado pelo professor no site vitrine.
    Ex: "Inglês para Viagens — R$ 90/aula", "Preparação IELTS".
    """

    __tablename__ = "site_services"

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)

    title: str                                  # Nome do serviço
    description: Optional[str] = None          # Descrição livre
    price_display: Optional[str] = None        # Texto livre: "R$ 90/aula" ou "A partir de R$ 280"
    order_index: int = Field(default=0)        # Ordem de exibição (crescente)
    is_active: bool = Field(default=True)      # False = oculto no site público

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class SiteTestimonial(SQLModel, table=True):
    """
    Depoimento de aluno exibido no site vitrine.
    """

    __tablename__ = "site_testimonials"

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)

    student_name: str                           # Nome exibido (pode ser abreviado: "João P.")
    text: str                                   # Texto do depoimento
    level_before: Optional[str] = None         # Nível antes: "A1"
    level_after: Optional[str] = None          # Nível conquistado: "B1"
    photo_url: Optional[str] = None            # Foto do aluno (opcional)
    order_index: int = Field(default=0)
    is_active: bool = Field(default=True)

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class ContactMessage(SQLModel, table=True):
    """
    Mensagem enviada pelo formulário de contato do site vitrine.
    Vinculada ao tenant — visível apenas para OWNER/ADMIN no painel.
    """

    __tablename__ = "contact_messages"

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)

    name: str
    email: str
    phone: Optional[str] = None
    message: str

    is_read: bool = Field(default=False)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class PostStatus:
    """Status de SitePost. Strings simples (não Enum do Postgres) pra não exigir
    _pg_add_enum_value se um dia surgir um status novo (ex: agendado)."""

    DRAFT = "draft"
    PUBLISHED = "published"
    ALL = (DRAFT, PUBLISHED)


class SitePost(SQLModel, table=True):
    """
    Artigo do blog público da escola, servido como HTML pronto em /artigos/{slug}
    (renderizado no servidor pra crawlers de busca e de IA, que não executam JS).
    """

    __tablename__ = "site_posts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug", name="uq_site_post_tenant_slug"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)
    author_user_id: Optional[int] = Field(default=None, foreign_key="users.id")

    slug: str = Field(max_length=120)            # Travado depois da 1ª publicação
    title: str = Field(max_length=200)
    excerpt: Optional[str] = None                # Resumo / meta description
    focus_keyword: Optional[str] = None          # Palavra-chave principal (só p/ checklist de SEO)
    category: Optional[str] = None               # Ex: "Executivos", "Carreiras jurídicas", "Empresas"
    cover_image_url: Optional[str] = None
    cover_image_alt: Optional[str] = None
    body_md: str = Field(default="")             # Corpo em Markdown
    faq_json: Optional[str] = None               # JSON serializado: [{"q": "...", "a": "..."}]

    status: str = Field(default=PostStatus.DRAFT, max_length=20, index=True)
    published_at: Optional[datetime] = None      # Fixado na 1ª publicação
    content_updated_at: Optional[datetime] = None  # Última edição de conteúdo já publicado (dateModified)

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


DEFAULT_PLATFORM_AUTHOR = "Equipe Bazarof"


class PlatformPost(SQLModel, table=True):
    """
    Artigo do blog de marketing da PLATAFORMA (https://bazarof.com.br/blog).

    Sem tenant_id: quem escreve é o super-admin. Mesmos campos editoriais de
    SitePost (o editor e as regras de slug/dateModified são os mesmos), mais
    `author_name` — o Google e os motores de IA pesam autoria humana
    identificável (E-E-A-T), então o artigo mostra uma pessoa, não a marca.

    A página pública é renderizada pelo SvelteKit (rota /blog), que lê de
    GET /api/v1/public/blog.
    """

    __tablename__ = "platform_posts"

    id: Optional[int] = Field(default=None, primary_key=True)
    author_user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    author_name: str = Field(default=DEFAULT_PLATFORM_AUTHOR, max_length=120)

    slug: str = Field(max_length=120, unique=True, index=True)  # Travado depois da 1ª publicação
    title: str = Field(max_length=200)
    excerpt: Optional[str] = None
    focus_keyword: Optional[str] = None
    category: Optional[str] = None
    cover_image_url: Optional[str] = None
    cover_image_alt: Optional[str] = None
    body_md: str = Field(default="")
    faq_json: Optional[str] = None               # JSON serializado: [{"q": "...", "a": "..."}]

    status: str = Field(default=PostStatus.DRAFT, max_length=20, index=True)
    published_at: Optional[datetime] = None
    content_updated_at: Optional[datetime] = None

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
