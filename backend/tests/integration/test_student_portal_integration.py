"""
Testes de integração — módulo Student Portal.

Testa os endpoints HTTP reais:
  POST /api/v1/student-portal/auth/login
  POST /api/v1/student-portal/auth/refresh
  GET  /api/v1/student-portal/me
  POST /api/v1/student-portal/me/change-password
  GET  /api/v1/student-portal/invoices
  GET  /api/v1/student-portal/materials

Roda com:
  docker exec bizcore_backend python -m unittest tests.integration.test_student_portal_integration -v
"""

import unittest
from datetime import date

from sqlmodel import Session

from app.models.financial import Invoice, InvoiceStatus
from app.models.tenant import SubscriptionStatus, Tenant
from tests.integration.conftest_helpers import (
    TEST_PASSWORD,
    TEST_SUBDOMAIN,
    _make_engine,
    auth_headers,
    make_client,
    patch_tenant,
    seed_student,
    seed_tenant,
    seed_user,
    student_auth_headers,
    teardown_client,
)


def _fake_tenant(tenant_id: int, subdomain: str = TEST_SUBDOMAIN) -> Tenant:
    return Tenant(
        id=tenant_id,
        name="t",
        subdomain=subdomain,
        contact_email=f"x@{subdomain}.com",
        is_active=True,
        subscription_status=SubscriptionStatus.ACTIVE,
    )


class TestStudentPortalAuth(unittest.TestCase):
    """POST /api/v1/student-portal/auth/login e /refresh"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id)
            student = seed_student(s, tenant.id, email="portal@t.com", with_portal=True)
            self.tenant_id = tenant.id
            self.user_id = user.id
            self.student_id = student.id
        patch_tenant(self, _fake_tenant(self.tenant_id))

    def tearDown(self):
        teardown_client(self.engine)

    def test_login_success(self):
        resp = self.client.post(
            "/api/v1/student-portal/auth/login",
            json={"email": "portal@t.com", "password": TEST_PASSWORD},
            headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("access_token", body)
        self.assertIn("refresh_token", body)

    def test_login_wrong_password(self):
        resp = self.client.post(
            "/api/v1/student-portal/auth/login",
            json={"email": "portal@t.com", "password": "SenhaErrada!"},
            headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN},
        )
        self.assertEqual(resp.status_code, 401)

    def test_login_portal_not_enabled(self):
        with Session(self.engine) as s:
            sem_portal = seed_student(s, self.tenant_id, email="semportal@t.com", with_portal=False)
        resp = self.client.post(
            "/api/v1/student-portal/auth/login",
            json={"email": "semportal@t.com", "password": TEST_PASSWORD},
            headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN},
        )
        self.assertEqual(resp.status_code, 401)

    def test_login_case_insensitive_email(self):
        resp = self.client.post(
            "/api/v1/student-portal/auth/login",
            json={"email": "PORTAL@T.COM", "password": TEST_PASSWORD},
            headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN},
        )
        self.assertEqual(resp.status_code, 200)

    def test_refresh_valid_token(self):
        login = self.client.post(
            "/api/v1/student-portal/auth/login",
            json={"email": "portal@t.com", "password": TEST_PASSWORD},
            headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN},
        )
        refresh_token = login.json()["refresh_token"]
        resp = self.client.post(
            "/api/v1/student-portal/auth/refresh",
            json={"refresh_token": refresh_token},
            headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("access_token", resp.json())

    def test_refresh_invalid_token(self):
        resp = self.client.post(
            "/api/v1/student-portal/auth/refresh",
            json={"refresh_token": "token.invalido.aqui"},
            headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN},
        )
        self.assertEqual(resp.status_code, 401)

    def test_staff_access_token_rejected_on_portal(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get("/api/v1/student-portal/me", headers=headers)
        self.assertEqual(resp.status_code, 401)

    def test_student_token_rejected_on_staff_endpoint(self):
        headers = student_auth_headers(self.student_id, self.tenant_id)
        resp = self.client.get("/api/v1/students/", headers=headers)
        self.assertEqual(resp.status_code, 401)


class TestStudentPortalMe(unittest.TestCase):
    """GET /api/v1/student-portal/me e change-password"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            seed_user(s, tenant.id)
            student = seed_student(s, tenant.id, email="me@t.com", with_portal=True)
            self.tenant_id = tenant.id
            self.student_id = student.id
        patch_tenant(self, _fake_tenant(self.tenant_id))

    def tearDown(self):
        teardown_client(self.engine)

    def test_me_returns_profile(self):
        headers = student_auth_headers(self.student_id, self.tenant_id)
        resp = self.client.get("/api/v1/student-portal/me", headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["email"], "me@t.com")

    def test_me_no_token(self):
        resp = self.client.get(
            "/api/v1/student-portal/me",
            headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN},
        )
        self.assertEqual(resp.status_code, 401)

    def test_change_password_success(self):
        headers = student_auth_headers(self.student_id, self.tenant_id)
        resp = self.client.post(
            "/api/v1/student-portal/me/change-password",
            json={"current_password": TEST_PASSWORD, "new_password": "NovaSenh@456"},
            headers=headers,
        )
        self.assertEqual(resp.status_code, 204)

    def test_change_password_wrong_current(self):
        headers = student_auth_headers(self.student_id, self.tenant_id)
        resp = self.client.post(
            "/api/v1/student-portal/me/change-password",
            json={"current_password": "Errada@999", "new_password": "NovaSenh@456"},
            headers=headers,
        )
        self.assertEqual(resp.status_code, 400)


class TestStudentPortalData(unittest.TestCase):
    """GET invoices/materials — isolamento de dados"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id)
            student = seed_student(s, tenant.id, email="dados@t.com", with_portal=True)
            # Cria fatura para o aluno
            inv = Invoice(
                tenant_id=tenant.id,
                student_id=student.id,
                amount=400.0,
                description="Mensalidade",
                invoice_type="monthly",
                billing_type="MANUAL",
                due_date=date.today(),
                status=InvoiceStatus.PENDING,
            )
            s.add(inv)
            s.commit()
            self.tenant_id = tenant.id
            self.user_id = user.id
            self.student_id = student.id
        patch_tenant(self, _fake_tenant(self.tenant_id))

    def tearDown(self):
        teardown_client(self.engine)

    def test_student_sees_own_invoices(self):
        headers = student_auth_headers(self.student_id, self.tenant_id)
        resp = self.client.get("/api/v1/student-portal/invoices", headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 1)

    def test_student_cannot_see_other_student_invoices(self):
        with Session(self.engine) as s:
            other = seed_student(s, self.tenant_id, email="outro@t.com", with_portal=True)
            inv2 = Invoice(
                tenant_id=self.tenant_id,
                student_id=other.id,
                amount=300.0,
                description="Outro aluno",
                invoice_type="monthly",
                billing_type="MANUAL",
                due_date=date.today(),
                status=InvoiceStatus.PENDING,
            )
            s.add(inv2)
            s.commit()
            other_id = other.id
        # Primeiro aluno só deve ver as suas faturas
        headers = student_auth_headers(self.student_id, self.tenant_id)
        resp = self.client.get("/api/v1/student-portal/invoices", headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 1)

    def test_student_sees_own_materials(self):
        # Cria material via endpoint staff
        staff_headers = auth_headers(self.user_id, self.tenant_id)
        self.client.post(
            f"/api/v1/students/{self.student_id}/materials",
            json={"title": "Material X", "url": "https://drive.google.com/file/abc"},
            headers=staff_headers,
        )
        portal_headers = student_auth_headers(self.student_id, self.tenant_id)
        resp = self.client.get("/api/v1/student-portal/materials", headers=portal_headers)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 1)
        self.assertEqual(resp.json()[0]["title"], "Material X")

    def test_student_sees_only_own_invoices_not_cancelled(self):
        # Fatura cancelada não deve aparecer no portal
        with Session(self.engine) as s:
            cancelled = Invoice(
                tenant_id=self.tenant_id,
                student_id=self.student_id,
                amount=200.0,
                description="Cancelada",
                invoice_type="monthly",
                billing_type="MANUAL",
                due_date=date.today(),
                status=InvoiceStatus.CANCELLED,
            )
            s.add(cancelled)
            s.commit()
        headers = student_auth_headers(self.student_id, self.tenant_id)
        resp = self.client.get("/api/v1/student-portal/invoices", headers=headers)
        self.assertEqual(resp.status_code, 200)
        statuses = [i["status"] for i in resp.json()]
        self.assertNotIn("cancelled", statuses)


if __name__ == "__main__":
    unittest.main()
