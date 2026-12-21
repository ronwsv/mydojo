"""Troca de senha no primeiro acesso: senha definida por outra pessoa => must_change_password."""
import unittest

from sqlmodel import Session

from app.models.user import User, UserRole
from tests.security._fixtures import auth_headers_staff, make_client, make_engine, make_tenant, make_user


class MustChangePasswordTests(unittest.TestCase):
    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            self.owner = make_user(s, self.tenant.id, email="dono@x.com", role=UserRole.OWNER)

    def _create_teacher(self):
        r = self.client.post(
            "/api/v1/users",
            json={"email": "prof@x.com", "full_name": "Prof", "role": "teacher"},
            headers=auth_headers_staff(self.owner, self.tenant.subdomain),
        )
        self.assertIn(r.status_code, (200, 201), r.text)
        return r.json()

    def _login(self, email, password):
        r = self.client.post("/api/v1/auth/login", json={"email": email, "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        return {"Authorization": f"Bearer {r.json()['access_token']}", "X-Tenant-Subdomain": self.tenant.subdomain}

    def test_created_member_must_change_then_flag_clears(self):
        created = self._create_teacher()
        self.assertTrue(created["must_change_password"])
        headers = self._login("prof@x.com", created["temp_password"])

        self.assertTrue(self.client.get("/api/v1/auth/me", headers=headers).json()["must_change_password"])

        r = self.client.post(
            "/api/v1/users/me/change-password",
            json={"current_password": created["temp_password"], "new_password": "NovaSenha@2026x"},
            headers=headers,
        )
        self.assertEqual(r.status_code, 204, r.text)
        self.assertFalse(self.client.get("/api/v1/auth/me", headers=headers).json()["must_change_password"])

    def test_owner_is_not_forced(self):
        headers = auth_headers_staff(self.owner, self.tenant.subdomain)
        self.assertFalse(self.client.get("/api/v1/auth/me", headers=headers).json()["must_change_password"])

    def test_admin_reset_forces_change_again(self):
        created = self._create_teacher()
        headers = self._login("prof@x.com", created["temp_password"])
        self.client.post(
            "/api/v1/users/me/change-password",
            json={"current_password": created["temp_password"], "new_password": "NovaSenha@2026x"},
            headers=headers,
        )
        r = self.client.post(
            f"/api/v1/users/{created['id']}/reset-password",
            headers=auth_headers_staff(self.owner, self.tenant.subdomain),
        )
        self.assertEqual(r.status_code, 200, r.text)
        with Session(self.engine) as s:
            self.assertTrue(s.get(User, created["id"]).must_change_password)


if __name__ == "__main__":
    unittest.main()
