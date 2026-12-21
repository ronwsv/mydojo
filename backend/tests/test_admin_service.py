"""
Testes do admin_service — helpers de cálculo, dashboard, distribuições.

Roda com:
  docker exec bizcore_backend python -m unittest tests.test_admin_service -v
"""

import unittest
from datetime import datetime, timedelta

from sqlmodel import Session, SQLModel, create_engine

from app.models.platform import PlatformPayment, PlatformPaymentStatus
from app.models.student import ContractType, Student, StudentStatus
from app.models.tenant import PlanType, SubscriptionStatus, Tenant
from app.models.user import User, UserRole
from app.services.admin_service import (
    _compute_mrr,
    _plan_distribution,
    _status_distribution,
    build_owner_shares,
    count_students,
    count_users,
    get_admin_dashboard,
    get_admin_financial,
    mrr_for_tenant,
    tenant_to_summary,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _engine():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    import app.models.contract   # noqa: F401
    import app.models.financial  # noqa: F401
    import app.models.platform   # noqa: F401
    import app.models.student    # noqa: F401
    import app.models.tenant     # noqa: F401
    import app.models.user       # noqa: F401
    SQLModel.metadata.create_all(engine)
    return engine


def _seed(session: Session, plan: PlanType = PlanType.STANDARD,
          status: SubscriptionStatus = SubscriptionStatus.ACTIVE) -> tuple[Tenant, User]:
    tenant = Tenant(
        name="Escola Teste",
        subdomain="teste",
        contact_email="escola@teste.com",
        plan=plan,
        subscription_status=status,
    )
    session.add(tenant)
    session.flush()

    owner = User(
        tenant_id=tenant.id,
        full_name="Owner Teste",
        email="owner@teste.com",
        hashed_password="hash",
        role=UserRole.OWNER,
    )
    session.add(owner)
    session.commit()
    session.refresh(tenant)
    session.refresh(owner)
    return tenant, owner


def _superadmin(session: Session, name: str, email: str, split: float = 50.0) -> User:
    u = User(
        tenant_id=None,
        full_name=name,
        email=email,
        hashed_password="hash",
        role=UserRole.SUPERADMIN,
        split_percent=split,
    )
    session.add(u)
    session.commit()
    session.refresh(u)
    return u


# ---------------------------------------------------------------------------
# mrr_for_tenant
# ---------------------------------------------------------------------------

class TestMrrForTenant(unittest.TestCase):

    def test_basic_plan(self):
        mrr = mrr_for_tenant(PlanType.BASIC)
        self.assertGreater(mrr, 0)

    def test_pro_greater_than_standard(self):
        self.assertGreater(mrr_for_tenant(PlanType.PRO), mrr_for_tenant(PlanType.STANDARD))

    def test_standard_greater_than_basic(self):
        self.assertGreater(mrr_for_tenant(PlanType.STANDARD), mrr_for_tenant(PlanType.BASIC))


# ---------------------------------------------------------------------------
# build_owner_shares
# ---------------------------------------------------------------------------

class TestBuildOwnerShares(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_single_owner_100_percent(self):
        with Session(self.engine) as s:
            sa = _superadmin(s, "Admin", "admin@p.com", split=100.0)
            shares = build_owner_shares(1000.0, [sa])
            self.assertEqual(len(shares), 1)
            self.assertAlmostEqual(shares[0].mrr_share, 1000.0)
            self.assertAlmostEqual(shares[0].arr_share, 12000.0)

    def test_two_owners_split(self):
        with Session(self.engine) as s:
            sa1 = _superadmin(s, "Admin1", "a1@p.com", split=60.0)
            sa2 = _superadmin(s, "Admin2", "a2@p.com", split=40.0)
            shares = build_owner_shares(1000.0, [sa1, sa2])
            total = sum(sh.mrr_share for sh in shares)
            self.assertAlmostEqual(total, 1000.0)

    def test_zero_mrr(self):
        with Session(self.engine) as s:
            sa = _superadmin(s, "Admin", "admin@p.com", split=100.0)
            shares = build_owner_shares(0.0, [sa])
            self.assertEqual(shares[0].mrr_share, 0.0)


# ---------------------------------------------------------------------------
# count_students / count_users
# ---------------------------------------------------------------------------

class TestCountHelpers(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_count_students(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s)
            for i in range(3):
                s.add(Student(
                    tenant_id=tenant.id, full_name=f"Aluno {i}",
                    contract_type=ContractType.MONTHLY, monthly_value=500.0, billing_day=10,
                ))
            s.commit()
            self.assertEqual(count_students(tenant.id, s), 3)

    def test_count_students_ignores_inactive(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s)
            s.add(Student(
                tenant_id=tenant.id, full_name="Ativo",
                contract_type=ContractType.MONTHLY, monthly_value=500.0, billing_day=10,
                is_active=True,
            ))
            s.add(Student(
                tenant_id=tenant.id, full_name="Inativo",
                contract_type=ContractType.MONTHLY, monthly_value=500.0, billing_day=10,
                is_active=False,
            ))
            s.commit()
            self.assertEqual(count_students(tenant.id, s), 1)

    def test_count_users(self):
        with Session(self.engine) as s:
            tenant, owner = _seed(s)
            # owner já foi criado pelo seed
            self.assertEqual(count_users(tenant.id, s), 1)

    def test_count_users_ignores_inactive(self):
        with Session(self.engine) as s:
            tenant, owner = _seed(s)
            owner.is_active = False
            s.add(owner)
            s.commit()
            self.assertEqual(count_users(tenant.id, s), 0)


# ---------------------------------------------------------------------------
# Distribuições
# ---------------------------------------------------------------------------

class TestDistributions(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_status_distribution(self):
        with Session(self.engine) as s:
            t1 = Tenant(name="A", subdomain="a", contact_email="a@t.com",
                        subscription_status=SubscriptionStatus.ACTIVE)
            t2 = Tenant(name="B", subdomain="b", contact_email="b@t.com",
                        subscription_status=SubscriptionStatus.TRIAL)
            t3 = Tenant(name="C", subdomain="c", contact_email="c@t.com",
                        subscription_status=SubscriptionStatus.INACTIVE)
            for t in [t1, t2, t3]:
                s.add(t)
            s.commit()
            dist = _status_distribution([t1, t2, t3])
            self.assertEqual(dist.active, 1)
            self.assertEqual(dist.trial, 1)
            self.assertEqual(dist.inactive, 1)
            self.assertEqual(dist.cancelled, 0)

    def test_plan_distribution(self):
        with Session(self.engine) as s:
            t1 = Tenant(name="A", subdomain="a", contact_email="a@t.com", plan=PlanType.BASIC)
            t2 = Tenant(name="B", subdomain="b", contact_email="b@t.com", plan=PlanType.PRO)
            t3 = Tenant(name="C", subdomain="c", contact_email="c@t.com", plan=PlanType.PRO)
            for t in [t1, t2, t3]:
                s.add(t)
            s.commit()
            dist = _plan_distribution([t1, t2, t3])
            self.assertEqual(dist.basic, 1)
            self.assertEqual(dist.pro, 2)
            self.assertEqual(dist.standard, 0)

    def test_compute_mrr_only_active(self):
        t_active = Tenant(name="A", subdomain="a", contact_email="a@t.com",
                          plan=PlanType.STANDARD, subscription_status=SubscriptionStatus.ACTIVE)
        t_trial = Tenant(name="B", subdomain="b", contact_email="b@t.com",
                         plan=PlanType.STANDARD, subscription_status=SubscriptionStatus.TRIAL)
        mrr = _compute_mrr([t_active, t_trial])
        self.assertEqual(mrr, mrr_for_tenant(PlanType.STANDARD))


# ---------------------------------------------------------------------------
# tenant_to_summary
# ---------------------------------------------------------------------------

class TestTenantToSummary(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_summary_fields(self):
        with Session(self.engine) as s:
            tenant, owner = _seed(s, plan=PlanType.PRO, status=SubscriptionStatus.ACTIVE)
            summary = tenant_to_summary(tenant, s)
            self.assertEqual(summary.id, tenant.id)
            self.assertEqual(summary.name, tenant.name)
            self.assertEqual(summary.user_count, 1)
            self.assertGreater(summary.mrr_contribution, 0)

    def test_inactive_tenant_zero_mrr(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s, status=SubscriptionStatus.INACTIVE)
            summary = tenant_to_summary(tenant, s)
            self.assertEqual(summary.mrr_contribution, 0.0)


# ---------------------------------------------------------------------------
# get_admin_dashboard
# ---------------------------------------------------------------------------

class TestGetAdminDashboard(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_dashboard_empty_db(self):
        with Session(self.engine) as s:
            result = get_admin_dashboard(s)
            self.assertEqual(result.total_tenants, 0)
            self.assertEqual(result.mrr, 0.0)
            self.assertEqual(result.total_students, 0)

    def test_dashboard_counts_tenants(self):
        with Session(self.engine) as s:
            _seed(s)
            result = get_admin_dashboard(s)
            self.assertEqual(result.total_tenants, 1)
            self.assertEqual(result.active_tenants, 1)

    def test_dashboard_trial_expiring_soon(self):
        with Session(self.engine) as s:
            soon = datetime.utcnow() + timedelta(days=3)
            t = Tenant(
                name="Trial", subdomain="trial", contact_email="trial@t.com",
                subscription_status=SubscriptionStatus.TRIAL,
                trial_ends_at=soon,
            )
            s.add(t)
            s.commit()
            result = get_admin_dashboard(s)
            self.assertEqual(result.trial_expiring_soon, 1)

    def test_dashboard_owner_shares(self):
        with Session(self.engine) as s:
            _seed(s, plan=PlanType.STANDARD, status=SubscriptionStatus.ACTIVE)
            _superadmin(s, "SA", "sa@p.com", split=100.0)
            result = get_admin_dashboard(s)
            self.assertEqual(len(result.owner_shares), 1)
            self.assertGreater(result.owner_shares[0].mrr_share, 0)


# ---------------------------------------------------------------------------
# get_admin_financial
# ---------------------------------------------------------------------------

class TestGetAdminFinancial(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_financial_empty(self):
        with Session(self.engine) as s:
            result = get_admin_financial(s)
            self.assertEqual(result.mrr, 0.0)
            self.assertEqual(result.total_platform_payments, 0)
            self.assertEqual(result.total_confirmed_revenue, 0.0)

    def test_financial_confirmed_revenue(self):
        with Session(self.engine) as s:
            tenant, _ = _seed(s)
            p = PlatformPayment(
                tenant_id=tenant.id,
                amount=299.0,
                plan=PlanType.STANDARD,
                reference_month="2025-01",
                status=PlatformPaymentStatus.CONFIRMED,
            )
            s.add(p)
            s.commit()
            result = get_admin_financial(s)
            self.assertEqual(result.total_platform_payments, 1)
            self.assertAlmostEqual(result.total_confirmed_revenue, 299.0)


if __name__ == "__main__":
    unittest.main()
