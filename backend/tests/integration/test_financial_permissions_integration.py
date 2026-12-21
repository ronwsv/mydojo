"""
Testes de integração — permissões de leitura financeira e de billing.

  GET  /financial/invoices/, /invoices/{id}, /stats, /defaulters
       -> OWNER, ADMIN e ACCOUNTANT leem; TEACHER não (dados de cobrança de todos os alunos)
  POST /subscription/upgrade
       -> só OWNER (billing é do dono)

Roda com:
  docker compose -f docker-compose.dev.yml exec backend python -m unittest tests.integration.test_financial_permissions_integration -v
"""

import unittest
from datetime import date

from sqlmodel import Session

from app.models.financial import Invoice, InvoiceStatus
from app.models.tenant import SubscriptionStatus, Tenant
from app.models.user import UserRole
from tests.integration.conftest_helpers import (
    TEST_SUBDOMAIN,
    _make_engine,
    auth_headers,
    make_client,
    patch_tenant,
    seed_student,
    seed_tenant,
    seed_user,
    teardown_client,
)


def _fake_tenant(tenant_id: int) -> Tenant:
    return Tenant(
        id=tenant_id, name="t", subdomain=TEST_SUBDOMAIN, contact_email="x@x.com",
        is_active=True, subscription_status=SubscriptionStatus.ACTIVE,
    )


class TestFinancialReadPermissions(unittest.TestCase):
    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            self.tenant_id = tenant.id
            self.users = {
                role: seed_user(s, tenant.id, role=role, email=f"{role.value}@escola-teste.com").id
                for role in (UserRole.OWNER, UserRole.ADMIN, UserRole.TEACHER, UserRole.ACCOUNTANT)
            }
            student = seed_student(s, tenant.id)
            inv = Invoice(tenant_id=tenant.id, student_id=student.id, amount=500.0, due_date=date.today(),
                          invoice_type="monthly", billing_type="MANUAL", status=InvoiceStatus.PENDING)
            s.add(inv)
            s.commit()
            s.refresh(inv)
            self.invoice_id = inv.id
        patch_tenant(self, _fake_tenant(self.tenant_id))

    def tearDown(self):
        teardown_client(self.engine)

    def _paths(self):
        return [
            "/api/v1/financial/invoices/",
            f"/api/v1/financial/invoices/{self.invoice_id}",
            "/api/v1/financial/stats",
            "/api/v1/financial/defaulters",
        ]

    def _get(self, role, path):
        return self.client.get(path, headers=auth_headers(self.users[role], self.tenant_id))

    def test_teacher_cannot_read_billing(self):
        for path in self._paths():
            self.assertEqual(self._get(UserRole.TEACHER, path).status_code, 403, path)

    def test_owner_admin_and_accountant_can_read_billing(self):
        for role in (UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT):
            for path in self._paths():
                self.assertEqual(self._get(role, path).status_code, 200, f"{role.value} {path}")


class TestUpgradeOnlyOwner(unittest.TestCase):
    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            self.tenant_id = tenant.id
            self.admin_id = seed_user(s, tenant.id, role=UserRole.ADMIN, email="adm@escola-teste.com").id
            self.teacher_id = seed_user(s, tenant.id, role=UserRole.TEACHER, email="prof@escola-teste.com").id
        patch_tenant(self, _fake_tenant(self.tenant_id))

    def tearDown(self):
        teardown_client(self.engine)

    def test_admin_and_teacher_cannot_upgrade(self):
        body = {"plan": "basic", "billing_type": "PIX", "billing_day": 10}
        for uid in (self.admin_id, self.teacher_id):
            r = self.client.post("/api/v1/subscription/upgrade", json=body,
                                 headers=auth_headers(uid, self.tenant_id))
            self.assertEqual(r.status_code, 403, r.text)
            self.assertIn("dono", r.json()["detail"])


if __name__ == "__main__":
    unittest.main()
