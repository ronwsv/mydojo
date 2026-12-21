"""
Serviço admin — lógica de negócio do painel super-admin desacoplada do router.

Responsabilidades:
  - Cálculo de MRR, ARR, owner shares
  - Montagem de TenantAdminSummary e dashboard KPIs
  - Query de visão financeira da plataforma
  - Helpers de contagem cross-tenant
"""

from datetime import datetime, timedelta
from typing import Optional

from sqlmodel import Session, func, select

from app.models.contract import Contract
from app.models.financial import Invoice
from app.models.platform import PlatformPayment, PlatformPaymentStatus
from app.models.student import Student
from app.models.tenant import PlanType, SubscriptionStatus, Tenant
from app.models.user import User, UserRole
from app.schemas.admin import (
    AdminDashboard,
    AdminFinancial,
    OwnerShare,
    PLAN_PRICES,
    PlanDistribution,
    PlatformPaymentRead,
    StatusDistribution,
    TenantAdminDetail,
    TenantAdminSummary,
    UserAdminSummary,
)


# ---------------------------------------------------------------------------
# Helpers de cálculo
# ---------------------------------------------------------------------------

def mrr_for_tenant(plan: PlanType) -> float:
    return PLAN_PRICES.get(plan.value, 0.0)


def build_owner_shares(mrr: float, superadmins: list[User]) -> list[OwnerShare]:
    return [
        OwnerShare(
            name=u.full_name,
            email=u.email,
            split_percent=u.split_percent,
            mrr_share=round(mrr * u.split_percent / 100, 2),
            arr_share=round(mrr * u.split_percent / 100 * 12, 2),
        )
        for u in superadmins
    ]


def count_students(tenant_id: int, session: Session) -> int:
    return session.exec(
        select(func.count(Student.id)).where(Student.tenant_id == tenant_id, Student.is_active == True)
    ).one()


def count_users(tenant_id: int, session: Session) -> int:
    return session.exec(
        select(func.count(User.id)).where(User.tenant_id == tenant_id, User.is_active == True)
    ).one()


def tenant_to_summary(t: Tenant, session: Session) -> TenantAdminSummary:
    return TenantAdminSummary(
        id=t.id,
        name=t.name,
        subdomain=t.subdomain,
        contact_email=t.contact_email,
        phone=t.phone,
        plan=t.plan,
        subscription_status=t.subscription_status,
        trial_ends_at=t.trial_ends_at,
        is_active=t.is_active,
        created_at=t.created_at,
        student_count=count_students(t.id, session),
        user_count=count_users(t.id, session),
        mrr_contribution=(
            mrr_for_tenant(t.plan)
            if t.subscription_status == SubscriptionStatus.ACTIVE and not t.billing_exempt
            else 0.0
        ),
        last_payment_status=t.last_payment_status,
        next_billing_date=t.next_billing_date,
        billing_exempt=t.billing_exempt,
    )


def _payment_to_read(p: PlatformPayment, tenants_map: dict[int, str]) -> PlatformPaymentRead:
    return PlatformPaymentRead(
        id=p.id,
        tenant_id=p.tenant_id,
        tenant_name=tenants_map.get(p.tenant_id),
        amount=p.amount,
        plan=p.plan,
        reference_month=p.reference_month,
        status=p.status,
        paid_at=p.paid_at,
        created_at=p.created_at,
        asaas_invoice_url=p.asaas_invoice_url,
    )


def _build_tenants_map(tenant_ids: list[int], session: Session) -> dict[int, str]:
    if not tenant_ids:
        return {}
    rows = session.exec(select(Tenant.id, Tenant.name).where(Tenant.id.in_(tenant_ids))).all()
    return {r[0]: r[1] for r in rows}


def _status_distribution(tenants: list[Tenant]) -> StatusDistribution:
    return StatusDistribution(
        trial=sum(1 for t in tenants if t.subscription_status == SubscriptionStatus.TRIAL),
        active=sum(1 for t in tenants if t.subscription_status == SubscriptionStatus.ACTIVE),
        inactive=sum(1 for t in tenants if t.subscription_status == SubscriptionStatus.INACTIVE),
        cancelled=sum(1 for t in tenants if t.subscription_status == SubscriptionStatus.CANCELLED),
    )


def _plan_distribution(tenants: list[Tenant]) -> PlanDistribution:
    return PlanDistribution(
        basic=sum(1 for t in tenants if t.plan == PlanType.BASIC),
        standard=sum(1 for t in tenants if t.plan == PlanType.STANDARD),
        pro=sum(1 for t in tenants if t.plan == PlanType.PRO),
    )


def _compute_mrr(tenants: list[Tenant]) -> float:
    # Isentos não geram receita real (escolas-modelo, parcerias), portanto não
    # entram no MRR/ARR — caso contrário a métrica fica inflada vs. caixa.
    return sum(
        mrr_for_tenant(t.plan) for t in tenants
        if t.subscription_status == SubscriptionStatus.ACTIVE and not t.billing_exempt
    )


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

def get_admin_dashboard(session: Session) -> AdminDashboard:
    tenants = session.exec(select(Tenant)).all()
    now = datetime.utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    trial_threshold = now + timedelta(days=7)

    mrr = _compute_mrr(tenants)
    superadmins = session.exec(
        select(User).where(User.role == UserRole.SUPERADMIN, User.is_active == True)
    ).all()

    total_students = session.exec(
        select(func.count(Student.id)).where(Student.is_active == True)
    ).one()
    total_users = session.exec(
        select(func.count(User.id)).where(User.is_active == True, User.role != UserRole.SUPERADMIN)
    ).one()

    recent = sorted(tenants, key=lambda t: t.created_at, reverse=True)[:5]

    return AdminDashboard(
        total_tenants=len(tenants),
        active_tenants=sum(1 for t in tenants if t.subscription_status == SubscriptionStatus.ACTIVE),
        tenants_by_status=_status_distribution(tenants),
        tenants_by_plan=_plan_distribution(tenants),
        new_tenants_this_month=sum(1 for t in tenants if t.created_at >= month_start),
        trial_expiring_soon=sum(
            1 for t in tenants
            if t.subscription_status == SubscriptionStatus.TRIAL
            and t.trial_ends_at
            and now <= t.trial_ends_at <= trial_threshold
        ),
        mrr=round(mrr, 2),
        arr=round(mrr * 12, 2),
        owner_shares=build_owner_shares(mrr, superadmins),
        total_students=total_students or 0,
        total_users=total_users or 0,
        recent_tenants=[tenant_to_summary(t, session) for t in recent],
    )


# ---------------------------------------------------------------------------
# Detalhe de tenant
# ---------------------------------------------------------------------------

def get_tenant_detail(tenant_id: int, session: Session) -> TenantAdminDetail:
    tenant = session.get(Tenant, tenant_id)
    if not tenant:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Escola não encontrada.")

    users = session.exec(select(User).where(User.tenant_id == tenant_id).order_by(User.created_at)).all()
    user_summaries = [
        UserAdminSummary(
            id=u.id, email=u.email, full_name=u.full_name, role=u.role.value,
            is_active=u.is_active, last_login=u.last_login, created_at=u.created_at,
            tenant_id=u.tenant_id, tenant_name=tenant.name,
        )
        for u in users
    ]

    payments = session.exec(
        select(PlatformPayment).where(PlatformPayment.tenant_id == tenant_id)
        .order_by(PlatformPayment.created_at.desc()).limit(10)
    ).all()
    tenants_map = {tenant.id: tenant.name}
    payment_reads = [_payment_to_read(p, tenants_map) for p in payments]

    contract_count = session.exec(
        select(func.count(Contract.id)).where(Contract.tenant_id == tenant_id, Contract.is_active == True)
    ).one() or 0
    invoice_count = session.exec(
        select(func.count(Invoice.id)).where(Invoice.tenant_id == tenant_id)
    ).one() or 0

    return TenantAdminDetail(
        id=tenant.id, name=tenant.name, subdomain=tenant.subdomain,
        contact_email=tenant.contact_email, phone=tenant.phone,
        logo_url=tenant.logo_url, razao_social=tenant.razao_social, cnpj=tenant.cnpj,
        address_city=tenant.address_city, address_state=tenant.address_state,
        plan=tenant.plan, subscription_status=tenant.subscription_status,
        trial_ends_at=tenant.trial_ends_at, is_active=tenant.is_active, created_at=tenant.created_at,
        platform_asaas_customer_id=tenant.platform_asaas_customer_id,
        platform_asaas_subscription_id=tenant.platform_asaas_subscription_id,
        next_billing_date=tenant.next_billing_date,
        last_payment_at=tenant.last_payment_at, last_payment_status=tenant.last_payment_status,
        billing_exempt=tenant.billing_exempt,
        student_count=count_students(tenant_id, session),
        user_count=len(users),
        contract_count=contract_count, invoice_count=invoice_count,
        mrr_contribution=(
            mrr_for_tenant(tenant.plan)
            if tenant.subscription_status == SubscriptionStatus.ACTIVE and not tenant.billing_exempt
            else 0.0
        ),
        users=user_summaries, recent_payments=payment_reads,
    )


# ---------------------------------------------------------------------------
# Visão financeira da plataforma
# ---------------------------------------------------------------------------

def get_admin_financial(session: Session) -> AdminFinancial:
    tenants = session.exec(select(Tenant)).all()
    mrr = _compute_mrr(tenants)

    superadmins = session.exec(
        select(User).where(User.role == UserRole.SUPERADMIN, User.is_active == True)
    ).all()

    payments = session.exec(
        select(PlatformPayment).order_by(PlatformPayment.created_at.desc()).limit(20)
    ).all()
    tenants_map = _build_tenants_map(list({p.tenant_id for p in payments}), session)
    payment_reads = [_payment_to_read(p, tenants_map) for p in payments]

    total_confirmed = session.exec(
        select(func.sum(PlatformPayment.amount)).where(PlatformPayment.status == PlatformPaymentStatus.CONFIRMED)
    ).one() or 0.0
    total_count = session.exec(select(func.count(PlatformPayment.id))).one() or 0

    return AdminFinancial(
        mrr=round(mrr, 2),
        arr=round(mrr * 12, 2),
        owner_shares=build_owner_shares(mrr, superadmins),
        tenants_by_plan=_plan_distribution(tenants),
        tenants_by_status=_status_distribution(tenants),
        total_platform_payments=total_count,
        total_confirmed_revenue=round(total_confirmed, 2),
        recent_payments=payment_reads,
    )


# ---------------------------------------------------------------------------
# Histórico de pagamentos
# ---------------------------------------------------------------------------

def list_platform_payments(
    tenant_id_filter: Optional[int],
    status_filter: Optional[PlatformPaymentStatus],
    skip: int,
    limit: int,
    session: Session,
) -> list[PlatformPaymentRead]:
    query = select(PlatformPayment)
    if tenant_id_filter:
        query = query.where(PlatformPayment.tenant_id == tenant_id_filter)
    if status_filter:
        query = query.where(PlatformPayment.status == status_filter)

    payments = session.exec(query.order_by(PlatformPayment.created_at.desc()).offset(skip).limit(limit)).all()
    tenants_map = _build_tenants_map(list({p.tenant_id for p in payments}), session)
    return [_payment_to_read(p, tenants_map) for p in payments]
