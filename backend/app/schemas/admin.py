"""
Schemas de resposta do Painel Super-Admin (Módulo 16).
Todos os dados são cross-tenant — sem filtro de tenant_id.
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from app.models.platform import PlatformPaymentStatus
from app.models.tenant import PlanType, SubscriptionStatus


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

class AdminLoginRequest(BaseModel):
    email: str
    password: str
    # MFA opcional: ausente quando o user não tem TOTP ativo (fast path)
    # OU quando é o primeiro round do step 2 (frontend recebe 401
    # mfa_required e reenvia com totp_code).
    totp_code: Optional[str] = None


class AdminTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class AdminRefreshRequest(BaseModel):
    refresh_token: str


# ---------------------------------------------------------------------------
# MFA TOTP do super-admin (fase 2 de hardening)
# ---------------------------------------------------------------------------

class MfaStatusResponse(BaseModel):
    enabled: bool
    backup_codes_remaining: int


class MfaSetupResponse(BaseModel):
    """Devolvido por POST /mfa/setup. O secret e o URI são intermediários —
    persistidos em `totp_pending_secret` com TTL de 10min até `/activate`
    confirmar com o code."""
    secret: str
    otpauth_uri: str
    qr_png_base64: str


class MfaActivateRequest(BaseModel):
    code: str


class MfaActivateResponse(BaseModel):
    """Backup codes em plain — mostrados ao usuário UMA vez. Frontend deve
    forçar acknowledge antes de fechar o modal."""
    backup_codes: list[str]


class MfaSensitiveActionRequest(BaseModel):
    """Body comum para `/disable` e `/regenerate-backup-codes`. Aceita
    `code` como TOTP de 6 dígitos OU backup code (formato `abcd-1234`)."""
    password: str
    code: str


class AdminMe(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    split_percent: float   # percentual deste dono no split de receita


# ---------------------------------------------------------------------------
# Tenants
# ---------------------------------------------------------------------------

# Fonte única da verdade dos planos. A estratégia comercial atual é PLANO ÚNICO:
# só `basic` (R$ 97,00, "Bazarof Complete") é contratável — ver AVAILABLE_PLAN_KEYS
# em endpoints/subscription.py. `standard`/`pro` permanecem aqui apenas como LEGADO
# (tenants antigos continuam ativos e são cobrados no preço deles); não são oferecidos
# em /upgrade nem na landing.
PLAN_NAMES: dict[str, str] = {
    "basic": "Bazarof Complete",
    "standard": "Profissional",   # legado
    "pro": "Escola",              # legado
}

PLAN_PRICES: dict[str, float] = {
    "basic": 97.00,
    "standard": 147.00,   # legado
    "pro": 197.00,        # legado
}


# Limites por plano. None = ilimitado.
# Aplicado no auto-register (/auth/register) e ao mudar plano via super-admin.
# Edição manual posterior pelo super-admin SOBRESCREVE estes defaults.
PLAN_LIMITS: dict[str, dict[str, "int | None"]] = {
    "basic":    {"max_students": None, "max_users": None},  # Bazarof Complete — tudo ilimitado
    "standard": {"max_students": None, "max_users": 5},     # Profissional (legado)
    "pro":      {"max_students": None, "max_users": None},  # Escola (legado)
}


def apply_plan_limits(tenant, plan_value: str) -> None:
    """
    Define max_students e max_users do tenant a partir do plano.
    Mutação in-place — caller deve commitar a sessão.
    """
    limits = PLAN_LIMITS.get(plan_value)
    if not limits:
        return  # plano desconhecido — não toca nos limites
    tenant.max_students = limits["max_students"]
    tenant.max_users = limits["max_users"]


class TenantAdminSummary(BaseModel):
    id: int
    name: str
    subdomain: str
    contact_email: str
    phone: Optional[str]
    plan: PlanType
    subscription_status: SubscriptionStatus
    trial_ends_at: Optional[datetime]
    is_active: bool
    created_at: datetime
    student_count: int
    user_count: int
    mrr_contribution: float          # preço do plano (contribuição ao MRR; 0 se isento)
    last_payment_status: Optional[str]
    next_billing_date: Optional[datetime]
    billing_exempt: bool = False


class UserAdminSummary(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    last_login: Optional[datetime]
    created_at: datetime
    tenant_id: Optional[int]
    tenant_name: Optional[str]


class PlatformPaymentRead(BaseModel):
    id: int
    tenant_id: int
    tenant_name: Optional[str]
    amount: float
    plan: str
    reference_month: str
    status: PlatformPaymentStatus
    paid_at: Optional[datetime]
    created_at: datetime
    asaas_invoice_url: Optional[str]

    model_config = {"from_attributes": True}


class TenantAdminDetail(BaseModel):
    # Identificação
    id: int
    name: str
    subdomain: str
    contact_email: str
    phone: Optional[str]
    logo_url: Optional[str]
    razao_social: Optional[str]
    cnpj: Optional[str]

    # Endereço
    address_city: Optional[str]
    address_state: Optional[str]

    # Plano
    plan: PlanType
    subscription_status: SubscriptionStatus
    trial_ends_at: Optional[datetime]
    is_active: bool
    created_at: datetime

    # Billing plataforma (você cobra a escola pelo SaaS)
    platform_asaas_customer_id: Optional[str]
    platform_asaas_subscription_id: Optional[str]
    next_billing_date: Optional[datetime]
    last_payment_at: Optional[datetime]
    last_payment_status: Optional[str]
    billing_exempt: bool = False

    # Métricas
    student_count: int
    user_count: int
    contract_count: int
    invoice_count: int
    mrr_contribution: float

    # Relacionados
    users: list[UserAdminSummary]
    recent_payments: list[PlatformPaymentRead]


class TenantAdminUpdate(BaseModel):
    plan: Optional[PlanType] = None
    subscription_status: Optional[SubscriptionStatus] = None
    is_active: Optional[bool] = None
    max_students: Optional[int] = None
    max_users: Optional[int] = None
    billing_exempt: Optional[bool] = None


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

class PlanDistribution(BaseModel):
    basic: int
    standard: int
    pro: int


class StatusDistribution(BaseModel):
    trial: int
    active: int
    inactive: int
    cancelled: int


class OwnerShare(BaseModel):
    name: str
    email: str
    split_percent: float
    mrr_share: float
    arr_share: float


class AdminDashboard(BaseModel):
    # Tenants
    total_tenants: int
    active_tenants: int
    tenants_by_status: StatusDistribution
    tenants_by_plan: PlanDistribution
    new_tenants_this_month: int
    trial_expiring_soon: int          # trial expira em ≤ 7 dias

    # Receita
    mrr: float                        # Monthly Recurring Revenue
    arr: float                        # Annual Run Rate (MRR × 12)
    owner_shares: list[OwnerShare]    # Parte de cada dono

    # Volume
    total_students: int
    total_users: int

    # Últimas escolas cadastradas
    recent_tenants: list[TenantAdminSummary]


# ---------------------------------------------------------------------------
# Financeiro
# ---------------------------------------------------------------------------

class AdminFinancial(BaseModel):
    mrr: float
    arr: float
    owner_shares: list[OwnerShare]
    tenants_by_plan: PlanDistribution
    tenants_by_status: StatusDistribution
    total_platform_payments: int
    total_confirmed_revenue: float    # soma de todos os PlatformPayment confirmados
    recent_payments: list[PlatformPaymentRead]
