"""Usuário criado pelo dono/admin já nasce verificado e consegue fazer login.

Bug (04/11/2026, TheBananaCourse): o login exige is_verified, mas POST /users
criava o membro com is_verified=False e não enviava e-mail de verificação —
o usuário ficava travado em "E-mail não verificado".
"""
import unittest

from sqlmodel import Session

from app.models.user import User, UserRole
from tests.security._fixtures import auth_headers_staff, make_client, make_engine, make_tenant, make_user


class StaffCreatedVerifiedTests(unittest.TestCase):
    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            self.owner = make_user(s, self.tenant.id, email="dono@x.com", role=UserRole.OWNER)

    def test_staff_created_by_owner_is_verified_and_can_login(self):
        r = self.client.post(
            "/api/v1/users",
            json={"email": "prof@x.com", "full_name": "Prof", "role": "teacher"},
            headers=auth_headers_staff(self.owner, self.tenant.subdomain),
        )
        self.assertIn(r.status_code, (200, 201), r.text)
        temp_password = r.json()["temp_password"]
        self.assertTrue(temp_password)

        with Session(self.engine) as s:
            user = s.get(User, r.json()["id"])
            self.assertTrue(user.is_verified)
            self.assertIsNotNone(user.verified_at)

        login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "prof@x.com", "password": temp_password},
        )
        self.assertEqual(login.status_code, 200, login.text)
        self.assertIn("access_token", login.json())


if __name__ == "__main__":
    unittest.main()
