from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, List, Optional

from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.user import User


class PlanType(str, Enum):
    BASIC = "basic"        # R$ 97,00 — Bazarof Complete (único plano vendido hoje, tudo ilimitado)
    STANDARD = "standard"  # R$ 147,00 — Profissional (legado/grandfather, não vendido)
    PRO = "pro"            # R$ 197,00 — Escola (legado/grandfather, não vendido)


class SubscriptionStatus(str, Enum):
    TRIAL = "trial"
    ACTIVE = "active"
    INACTIVE = "inactive"
    CANCELLED = "cancelled"


class AsaasEnvironment(str, Enum):
    """
    Ambiente da conta Asaas da escola.
    Determina a base URL usada nas chamadas (sandbox vs produção).
    """
    SANDBOX = "sandbox"
    PRODUCTION = "production"


class Tenant(SQLModel, table=True):
    """
    Representa um professor/escola cadastrado na plataforma My Business.
    Cada tenant tem subdomínio único e dados isolados por tenant_id.
    """

    __tablename__ = "tenants"

    id: Optional[int] = Field(default=None, primary_key=True)

    # Identificação
    name: str = Field(index=True)
    subdomain: str = Field(unique=True, index=True)
    contact_email: str = Field(unique=True)
    phone: Optional[str] = None
    logo_url: Optional[str] = None

    # Dados empresariais
    razao_social: Optional[str] = None
    cnpj: Optional[str] = None

    # Auto cadastro de alunos
    signup_token: Optional[str] = Field(default=None, unique=True, index=True)
    signup_enabled: bool = Field(default=True)

    # Endereço
    address_zip: Optional[str] = None
    address_street: Optional[str] = None
    address_number: Optional[str] = None
    address_neighborhood: Optional[str] = None
    address_complement: Optional[str] = None
    address_city: Optional[str] = None
    address_state: Optional[str] = None

    # Plano e assinatura
    plan: PlanType = Field(default=PlanType.BASIC)
    subscription_status: SubscriptionStatus = Field(default=SubscriptionStatus.TRIAL)
    trial_ends_at: Optional[datetime] = None

    # ── Cobrança da PLATAFORMA → ESCOLA (você cobra a escola pelo SaaS) ────
    # Estes campos referem-se ao Asaas DA PLATAFORMA, onde a escola é cliente.
    platform_asaas_customer_id: Optional[str] = None       # ID da escola no Asaas da plataforma
    platform_asaas_subscription_id: Optional[str] = None   # ID da assinatura recorrente
    next_billing_date: Optional[datetime] = None           # Próxima cobrança
    billing_day: Optional[int] = None                      # Dia do mês (1–28) escolhido pelo cliente no upgrade
    last_payment_at: Optional[datetime] = None
    last_payment_status: Optional[str] = None              # confirmed | pending | failed
    # Isenção total da cobrança recorrente da plataforma. Casos: escolas-modelo
    # operadas pelos próprios sócios para validação, parcerias institucionais.
    # Quando True, `generate_platform_invoices` ignora o tenant — não cria
    # PlatformPayment nem cobrança Asaas. MRR/ARR/dashboard também não contam
    # o tenant isento (não é receita real).
    billing_exempt: bool = Field(default=False, index=True)

    # ── Conta Asaas DA ESCOLA → ALUNOS (escola cobra os alunos dela) ───────
    # Cada escola conecta a própria conta Asaas. Chave criptografada com Fernet.
    asaas_api_key_enc: Optional[str] = None                # ciphertext Fernet
    asaas_environment: Optional[AsaasEnvironment] = None   # sandbox | production
    asaas_webhook_token: Optional[str] = Field(            # token único no path do webhook
        default=None, unique=True, index=True
    )
    asaas_connected_at: Optional[datetime] = None
    asaas_disconnected_at: Optional[datetime] = None       # auditoria — preserva histórico

    # Limites por plano. Em ambos, None = ilimitado.
    # Sincronizados a partir de PLAN_LIMITS quando o plano é alterado — ver
    # apply_plan_limits() em schemas/admin.py.
    max_students: Optional[int] = Field(default=None)
    max_users: Optional[int] = Field(default=None)

    # Site vitrine
    site_enabled: bool = Field(default=False)

    # Onboarding — lista de steps concluídos, ex: ["school_data","asaas","first_student"]
    onboarding_steps: Optional[str] = Field(default=None)  # JSON array serializado

    # Horário de funcionamento — JSON array de {weekday: int, open: "HH:MM", close: "HH:MM"}
    # Dias ausentes = escola fechada. 0=Seg…6=Dom (mesmo padrão de AvailabilitySlot).
    business_hours: Optional[str] = Field(default=None)

    # Controle
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    # Relacionamentos
    users: List["User"] = Relationship(back_populates="tenant")


class TenantCreate(SQLModel):
    name: str
    subdomain: str
    contact_email: str
    phone: Optional[str] = None
    plan: PlanType = PlanType.BASIC


class TenantRead(SQLModel):
    id: int
    name: str
    subdomain: str
    contact_email: str
    phone: Optional[str]
    logo_url: Optional[str]
    plan: PlanType
    subscription_status: SubscriptionStatus
    trial_ends_at: Optional[datetime]
    billing_exempt: bool = False
    max_students: Optional[int]
    max_users: Optional[int]
    site_enabled: bool
    is_active: bool
    created_at: datetime

    # Dados empresariais
    razao_social: Optional[str]
    cnpj: Optional[str]

    # Endereço
    address_zip: Optional[str]
    address_street: Optional[str]
    address_number: Optional[str]
    address_neighborhood: Optional[str]
    address_complement: Optional[str]
    address_city: Optional[str]
    address_state: Optional[str]
    business_hours: Optional[str] = None

    # Calculado (não é coluna): SiteContent.public_site_url. Preenchido = artigos
    # do site ligados (controla o item "Artigos" no menu do painel).
    public_site_url: Optional[str] = None
