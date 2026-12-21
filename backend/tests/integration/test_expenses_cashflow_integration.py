"""
Testes de integração — despesas (status/pagamento), recorrentes e fluxo de caixa.

  POST  /api/v1/financial/expenses/{id}/pay
  PATCH /api/v1/financial/expenses/{id}
  *     /api/v1/financial/recurring-expenses/
  GET   /api/v1/financial/cash-flow

Roda com:
  docker compose -f docker-compose.dev.yml exec backend python -m unittest tests.integration.test_expenses_cashflow_integration -v
"""

import unittest
from datetime import date, timedelta

from sqlmodel import Session, select

from app.core.timezone import today_sp
from app.models.financial import Expense, ExpenseCategory, RecurringExpense
from app.models.tenant import SubscriptionStatus, Tenant
from app.models.user import UserRole
from tests.integration.conftest_helpers import (
    TEST_SUBDOMAIN,
    _make_engine,
    auth_headers,
    make_client,
    patch_tenant,
    seed_tenant,
    seed_user,
    teardown_client,
)

BASE = "/api/v1/financial"


def _fake_tenant(tenant_id: int) -> Tenant:
    return Tenant(
        id=tenant_id, name="t", subdomain=TEST_SUBDOMAIN, contact_email="x@x.com",
        is_active=True, subscription_status=SubscriptionStatus.ACTIVE,
    )


class _Base(unittest.TestCase):
    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            owner = seed_user(s, tenant.id)
            teacher = seed_user(s, tenant.id, role=UserRole.TEACHER, email="prof@escola-teste.com")
            other = seed_tenant(s, subdomain="outro")
            other_owner = seed_user(s, other.id, email="dono@outro.com")
            self.tenant_id, self.owner_id, self.teacher_id = tenant.id, owner.id, teacher.id
            self.other_id, self.other_owner_id = other.id, other_owner.id
        patch_tenant(self, _fake_tenant(self.tenant_id))
        self.h = auth_headers(self.owner_id, self.tenant_id)

    def tearDown(self):
        teardown_client(self.engine)

    def _expense(self, tenant_id=None, status="paid", paid_at=None, expense_date=None) -> int:
        with Session(self.engine) as s:
            e = Expense(
                tenant_id=tenant_id or self.tenant_id, description="Desp", amount=100.0,
                category=ExpenseCategory.OTHER, expense_date=expense_date or today_sp(),
                status=status, paid_at=paid_at,
            )
            s.add(e)
            s.commit()
            s.refresh(e)
            return e.id

    def _recurring(self, **kw) -> int:
        r = self.client.post(f"{BASE}/recurring-expenses/", headers=self.h, json={
            "description": "Prof Ana", "amount": 2500, "category": "teacher_payment",
            "day_of_month": 31, "start_date": "2020-01-01", **kw,
        })
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]


class TestExpensePayAndStatus(_Base):
    def test_pay_sets_paid_and_paid_at(self):
        eid = self._expense(status="pending")
        r = self.client.post(f"{BASE}/expenses/{eid}/pay", headers=self.h, json={})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "paid")
        self.assertIsNotNone(r.json()["paid_at"])

    def test_pay_twice_is_400(self):
        eid = self._expense(status="pending")
        self.client.post(f"{BASE}/expenses/{eid}/pay", headers=self.h, json={})
        r = self.client.post(f"{BASE}/expenses/{eid}/pay", headers=self.h, json={})
        self.assertEqual(r.status_code, 400)

    def test_pay_other_tenant_is_404(self):
        eid = self._expense(tenant_id=self.other_id, status="pending")
        r = self.client.post(f"{BASE}/expenses/{eid}/pay", headers=self.h, json={})
        self.assertEqual(r.status_code, 404)

    def test_pay_requires_owner_or_admin(self):
        eid = self._expense(status="pending")
        h = auth_headers(self.teacher_id, self.tenant_id)
        r = self.client.post(f"{BASE}/expenses/{eid}/pay", headers=h, json={})
        self.assertEqual(r.status_code, 403)

    def test_editing_legacy_paid_expense_keeps_paid_at_null(self):
        """Regressão: reenviar status=paid não pode empurrar o pagamento pra hoje."""
        eid = self._expense(status="paid", paid_at=None, expense_date=today_sp() - timedelta(days=90))
        r = self.client.patch(f"{BASE}/expenses/{eid}", headers=self.h,
                              json={"description": "Editada", "status": "paid"})
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()["paid_at"])

    def test_patch_status_transitions_set_and_clear_paid_at(self):
        eid = self._expense(status="pending")
        r = self.client.patch(f"{BASE}/expenses/{eid}", headers=self.h, json={"status": "paid"})
        self.assertIsNotNone(r.json()["paid_at"])
        r = self.client.patch(f"{BASE}/expenses/{eid}", headers=self.h, json={"status": "pending"})
        self.assertIsNone(r.json()["paid_at"])

    def test_create_pending_expense(self):
        r = self.client.post(f"{BASE}/expenses/", headers=self.h, json={
            "description": "Material", "amount": 80, "expense_date": today_sp().isoformat(), "status": "pending",
        })
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["status"], "pending")


class TestRecurringExpenses(_Base):
    def test_launch_creates_pending_expense_once_per_month(self):
        rid = self._recurring()
        month = today_sp().strftime("%Y-%m")
        r = self.client.post(f"{BASE}/recurring-expenses/{rid}/launch?month={month}", headers=self.h, json={})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["status"], "pending")
        self.assertEqual(r.json()["recurring_id"], rid)
        r = self.client.post(f"{BASE}/recurring-expenses/{rid}/launch?month={month}", headers=self.h, json={})
        self.assertEqual(r.status_code, 409)

    def test_launch_validates_month(self):
        rid = self._recurring()
        self.assertEqual(self.client.post(f"{BASE}/recurring-expenses/{rid}/launch?month=2026-13",
                                          headers=self.h, json={}).status_code, 422)
        self.assertEqual(self.client.post(f"{BASE}/recurring-expenses/{rid}/launch?month=2019-12",
                                          headers=self.h, json={}).status_code, 400)

    def test_launch_uses_current_category_cost_type(self):
        """Regressão: trocar a categoria da recorrente não pode deixar cost_type velho."""
        rid = self._recurring()  # teacher_payment -> fixo
        self.client.patch(f"{BASE}/recurring-expenses/{rid}", headers=self.h, json={"category": "material"})
        month = today_sp().strftime("%Y-%m")
        r = self.client.post(f"{BASE}/recurring-expenses/{rid}/launch?month={month}", headers=self.h, json={})
        self.assertEqual(r.status_code, 201)
        with Session(self.engine) as s:
            exp = s.get(Expense, r.json()["id"])
            self.assertEqual(exp.cost_type.value, "variable")

    def test_delete_keeps_launched_expenses_unlinked(self):
        rid = self._recurring()
        month = today_sp().strftime("%Y-%m")
        eid = self.client.post(f"{BASE}/recurring-expenses/{rid}/launch?month={month}",
                               headers=self.h, json={}).json()["id"]
        self.assertEqual(self.client.delete(f"{BASE}/recurring-expenses/{rid}", headers=self.h).status_code, 204)
        with Session(self.engine) as s:
            exp = s.get(Expense, eid)
            self.assertIsNotNone(exp)
            self.assertIsNone(exp.recurring_id)

    def test_other_tenant_recurring_is_404(self):
        with Session(self.engine) as s:
            r = RecurringExpense(tenant_id=self.other_id, description="x", amount=1, day_of_month=1,
                                 start_date=date(2020, 1, 1))
            s.add(r)
            s.commit()
            s.refresh(r)
            rid = r.id
        self.assertEqual(self.client.patch(f"{BASE}/recurring-expenses/{rid}", headers=self.h,
                                           json={"amount": 5}).status_code, 404)
        self.assertEqual(self.client.delete(f"{BASE}/recurring-expenses/{rid}", headers=self.h).status_code, 404)
        self.assertEqual(self.client.post(f"{BASE}/recurring-expenses/{rid}/launch", headers=self.h,
                                          json={}).status_code, 404)
        self.assertEqual(self.client.get(f"{BASE}/recurring-expenses/", headers=self.h).json(), [])

    def test_end_before_start_is_422(self):
        r = self.client.post(f"{BASE}/recurring-expenses/", headers=self.h, json={
            "description": "x", "amount": 1, "day_of_month": 5,
            "start_date": "2026-05-01", "end_date": "2026-01-01",
        })
        self.assertEqual(r.status_code, 422)


class TestAccountantReadOnly(_Base):
    """Contador lê despesas, recorrentes e fluxo de caixa, mas não altera nada."""

    def setUp(self):
        super().setUp()
        with Session(self.engine) as s:
            self.acc_id = seed_user(s, self.tenant_id, role=UserRole.ACCOUNTANT,
                                    email="contador@escola-teste.com").id
        self.ha = auth_headers(self.acc_id, self.tenant_id)

    def test_accountant_can_read(self):
        for path in ("/expenses/", "/recurring-expenses/", "/cash-flow"):
            self.assertEqual(self.client.get(f"{BASE}{path}", headers=self.ha).status_code, 200, path)

    def test_teacher_cannot_read(self):
        ht = auth_headers(self.teacher_id, self.tenant_id)
        for path in ("/expenses/", "/recurring-expenses/", "/cash-flow"):
            self.assertEqual(self.client.get(f"{BASE}{path}", headers=ht).status_code, 403, path)

    def test_accountant_cannot_write(self):
        eid = self._expense(status="pending")
        rid = self._recurring()
        today = today_sp().isoformat()
        calls = [
            self.client.post(f"{BASE}/expenses/", headers=self.ha,
                             json={"description": "x", "amount": 1, "expense_date": today}),
            self.client.patch(f"{BASE}/expenses/{eid}", headers=self.ha, json={"amount": 5}),
            self.client.post(f"{BASE}/expenses/{eid}/pay", headers=self.ha, json={}),
            self.client.delete(f"{BASE}/expenses/{eid}", headers=self.ha),
            self.client.post(f"{BASE}/recurring-expenses/", headers=self.ha,
                             json={"description": "x", "amount": 1, "day_of_month": 5, "start_date": today}),
            self.client.patch(f"{BASE}/recurring-expenses/{rid}", headers=self.ha, json={"amount": 5}),
            self.client.post(f"{BASE}/recurring-expenses/{rid}/launch", headers=self.ha, json={}),
            self.client.delete(f"{BASE}/recurring-expenses/{rid}", headers=self.ha),
        ]
        self.assertEqual([r.status_code for r in calls], [403] * len(calls))


class TestCashFlowEndpoint(_Base):
    def test_requires_auth_and_owner_or_admin(self):
        self.assertEqual(self.client.get(f"{BASE}/cash-flow",
                                         headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN}).status_code, 401)
        h = auth_headers(self.teacher_id, self.tenant_id)
        self.assertEqual(self.client.get(f"{BASE}/cash-flow", headers=h).status_code, 403)

    def test_window_size_and_bounds(self):
        r = self.client.get(f"{BASE}/cash-flow?past=3&future=6", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()["months"]), 10)
        self.assertEqual(self.client.get(f"{BASE}/cash-flow?past=99", headers=self.h).status_code, 422)

    def test_launched_month_not_double_counted(self):
        rid = self._recurring()
        month = today_sp().strftime("%Y-%m")
        self.client.post(f"{BASE}/recurring-expenses/{rid}/launch?month={month}", headers=self.h, json={})
        months = {m["month"]: m for m in
                  self.client.get(f"{BASE}/cash-flow?past=0&future=1", headers=self.h).json()["months"]}
        self.assertEqual(months[month]["expense_expected"], 2500)  # lançada, sem projeção extra

    def test_other_tenant_expenses_not_in_my_cash_flow(self):
        with Session(self.engine) as s:
            s.add(Expense(tenant_id=self.other_id, description="x", amount=9999.0,
                          category=ExpenseCategory.OTHER, expense_date=today_sp(), status="pending"))
            s.commit()
        months = self.client.get(f"{BASE}/cash-flow?past=0&future=0", headers=self.h).json()["months"]
        self.assertEqual(months[0]["expense_expected"], 0)


if __name__ == "__main__":
    unittest.main()
