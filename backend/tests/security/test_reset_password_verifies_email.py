"""Redefinir a senha pelo código enviado por e-mail também confirma o e-mail da conta."""
import re
import unittest
from unittest.mock import patch

from sqlmodel import Session

from app.models.user import User, UserRole
from tests.security._fixtures import make_client, make_engine, make_tenant, make_user


class ResetPasswordVerifiesEmailTests(unittest.TestCase):
    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            u = make_user(s, self.tenant.id, email="prof@x.com", role=UserRole.TEACHER)
            self.user_id = u.id
            db_user = s.get(User, u.id)
            db_user.is_verified = False
            db_user.verified_at = None
            s.add(db_user)
            s.commit()

    def _request_code(self) -> str:
        sent = {}

        def fake_send_raw(to, subject, html, **_kw):
            sent["to"], sent["html"] = to, html
            return True, None

        with patch("app.api.v1.endpoints.auth.email_service.send_raw", side_effect=fake_send_raw):
            r = self.client.post("/api/v1/auth/forgot-password", json={"email": "prof@x.com"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(sent.get("to"), "prof@x.com")
        return re.search(r">(\d{6})<", sent["html"]).group(1)

    def test_unverified_user_is_blocked_before_reset(self):
        r = self.client.post("/api/v1/auth/login", json={"email": "prof@x.com", "password": "test1234"})
        self.assertEqual(r.status_code, 403, r.text)

    def test_reset_with_email_code_verifies_and_allows_login(self):
        code = self._request_code()
        r = self.client.post(
            "/api/v1/auth/reset-password",
            json={"token": code, "new_password": "NovaSenha@2026x"},
        )
        self.assertEqual(r.status_code, 200, r.text)

        with Session(self.engine) as s:
            u = s.get(User, self.user_id)
            self.assertTrue(u.is_verified)
            self.assertIsNotNone(u.verified_at)
            self.assertFalse(u.must_change_password)

        r = self.client.post("/api/v1/auth/login", json={"email": "prof@x.com", "password": "NovaSenha@2026x"})
        self.assertEqual(r.status_code, 200, r.text)

    def test_wrong_code_does_not_verify(self):
        code = self._request_code()
        wrong = str((int(code) + 1) % 1_000_000).zfill(6)
        r = self.client.post(
            "/api/v1/auth/reset-password",
            json={"token": wrong, "new_password": "NovaSenha@2026x"},
        )
        self.assertEqual(r.status_code, 400, r.text)
        with Session(self.engine) as s:
            self.assertFalse(s.get(User, self.user_id).is_verified)


if __name__ == "__main__":
    unittest.main()
