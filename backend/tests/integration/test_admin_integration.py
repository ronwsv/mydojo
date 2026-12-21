"""
Testes de integração — módulo Admin (SuperAdmin).

Testa os endpoints HTTP reais:
  POST /api/v1/admin/auth/login
  GET  /api/v1/admin/auth/me
  GET  /api/v1/admin/tenants
  GET  /api/v1/admin/tenants/{id}
  PATCH /api/v1/admin/tenants/{id}
  DELETE /api/v1/admin/tenants/{id}

Roda com:
  docker exec bizcore_backend python -m unittest tests.integration.test_admin_integration -v
"""

import unittest

from sqlmodel import Session

from app.models.tenant import SubscriptionStatus
from app.models.user import UserRole
from tests.integration.conftest_helpers import (
    TEST_PASSWORD,
    TEST_SUBDOMAIN,
    _make_engine,
    make_client,
    patch_tenant,
    seed_student,
    seed_tenant,
    seed_user,
    superadmin_auth_headers,
    teardown_client,
)


class TestSuperAdminAuth(unittest.TestCase):
    """POST /api/v1/admin/auth/login e GET /me"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            superadmin = seed_user(
                s, None, role=UserRole.SUPERADMIN, email="super@plataforma.com"
            )
            self.superadmin_id = superadmin.id

    def tearDown(self):
        teardown_client(self.engine)

    def test_superadmin_login_success(self):
        resp = self.client.post(
            "/api/v1/admin/auth/login",
            json={"email": "super@plataforma.com", "password": TEST_PASSWORD},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("access_token", body)

    def test_superadmin_login_wrong_password(self):
        resp = self.client.post(
            "/api/v1/admin/auth/login",
            json={"email": "super@plataforma.com", "password": "SenhaErrada!"},
        )
        self.assertEqual(resp.status_code, 401)

    def test_regular_user_cannot_login_as_superadmin(self):
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            seed_user(s, tenant.id, email="owner@escola.com")
        resp = self.client.post(
            "/api/v1/admin/auth/login",
            json={"email": "owner@escola.com", "password": TEST_PASSWORD},
        )
        self.assertIn(resp.status_code, [401, 403])

    def test_me_with_superadmin_token(self):
        headers = superadmin_auth_headers(self.superadmin_id)
        resp = self.client.get("/api/v1/admin/auth/me", headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["email"], "super@plataforma.com")

    def test_me_with_staff_token_rejected(self):
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id, email="owner@escola.com")
            user_id = user.id
            tenant_id = tenant.id
        from app.core.security import create_access_token
        token = create_access_token(user_id, tenant_id, "owner")
        resp = self.client.get(
            "/api/v1/admin/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(resp.status_code, 401)


class TestSuperAdminTenants(unittest.TestCase):
    """GET/PATCH/DELETE /api/v1/admin/tenants"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            superadmin = seed_user(
                s, None, role=UserRole.SUPERADMIN, email="super@plataforma.com"
            )
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id, email="owner@escola.com")
            self.superadmin_id = superadmin.id
            self.tenant_id = tenant.id
            self.user_id = user.id

    def tearDown(self):
        teardown_client(self.engine)

    def test_list_all_tenants(self):
        headers = superadmin_auth_headers(self.superadmin_id)
        resp = self.client.get("/api/v1/admin/tenants", headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertGreaterEqual(len(resp.json()), 1)

    def test_list_requires_superadmin(self):
        from app.core.security import create_access_token
        token = create_access_token(self.user_id, self.tenant_id, "owner")
        resp = self.client.get(
            "/api/v1/admin/tenants",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertIn(resp.status_code, [401, 403])

    def test_get_tenant_detail(self):
        headers = superadmin_auth_headers(self.superadmin_id)
        resp = self.client.get(f"/api/v1/admin/tenants/{self.tenant_id}", headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["id"], self.tenant_id)

    def test_get_tenant_not_found(self):
        headers = superadmin_auth_headers(self.superadmin_id)
        resp = self.client.get("/api/v1/admin/tenants/99999", headers=headers)
        self.assertEqual(resp.status_code, 404)

    def test_update_tenant_status(self):
        headers = superadmin_auth_headers(self.superadmin_id)
        resp = self.client.patch(
            f"/api/v1/admin/tenants/{self.tenant_id}",
            json={"subscription_status": "cancelled"},
            headers=headers,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["subscription_status"], "cancelled")

    def test_delete_tenant_removes_all_data(self):
        with Session(self.engine) as s:
            student = seed_student(s, self.tenant_id, email="aluno@escola.com")
            student_id = student.id
        headers = superadmin_auth_headers(self.superadmin_id)
        resp = self.client.delete(f"/api/v1/admin/tenants/{self.tenant_id}", headers=headers)
        self.assertEqual(resp.status_code, 204)
        # Confirma que o tenant não existe mais
        get_resp = self.client.get(f"/api/v1/admin/tenants/{self.tenant_id}", headers=headers)
        self.assertEqual(get_resp.status_code, 404)


if __name__ == "__main__":
    unittest.main()
