"""
Testes de integração — módulo Auth.

Testa os endpoints HTTP reais:
  POST /api/v1/auth/login
  POST /api/v1/auth/refresh
  GET  /api/v1/auth/me
  POST /api/v1/auth/register

Roda com:
  docker exec bizcore_backend python -m unittest tests.integration.test_auth_integration -v
"""

import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from sqlmodel import Session

from tests.integration.conftest_helpers import (
    _make_engine,
    auth_headers,
    make_client,
    patch_tenant,
    seed_tenant,
    seed_user,
    seed_student,
    teardown_client,
    TEST_PASSWORD,
    TEST_SUBDOMAIN,
)
from app.models.tenant import SubscriptionStatus
from app.models.user import UserRole
from app.core.security import create_refresh_token, create_student_access_token
from app.core.config import settings
import jwt


class TestAuthLogin(unittest.TestCase):
    """POST /api/v1/auth/login"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id)
            self.tenant_id = tenant.id
            self.user_id = user.id
        # /api/v1/auth/ é bypassado pelo middleware — não precisa do patch_tenant

    def tearDown(self):
        teardown_client(self.engine)

    def test_login_success(self):
        resp = self.client.post("/api/v1/auth/login", json={
            "email": "owner@escola-teste.com",
            "password": TEST_PASSWORD,
        })
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("access_token", body)
        self.assertIn("refresh_token", body)

    def test_login_wrong_password(self):
        resp = self.client.post("/api/v1/auth/login", json={
            "email": "owner@escola-teste.com",
            "password": "SenhaErrada!",
        })
        self.assertEqual(resp.status_code, 401)

    def test_login_user_not_found(self):
        resp = self.client.post("/api/v1/auth/login", json={
            "email": "naoexiste@escola-teste.com",
            "password": TEST_PASSWORD,
        })
        self.assertEqual(resp.status_code, 401)

    def test_login_unverified_user(self):
        with Session(self.engine) as s:
            seed_user(s, self.tenant_id, email="novo@escola-teste.com", verified=False)
        resp = self.client.post("/api/v1/auth/login", json={
            "email": "novo@escola-teste.com",
            "password": TEST_PASSWORD,
        })
        self.assertEqual(resp.status_code, 403)

    def test_login_superadmin_blocked(self):
        with Session(self.engine) as s:
            seed_user(
                s, None, role=UserRole.SUPERADMIN,
                email="super@plataforma.com",
            )
        resp = self.client.post("/api/v1/auth/login", json={
            "email": "super@plataforma.com",
            "password": TEST_PASSWORD,
        })
        self.assertEqual(resp.status_code, 403)

    def test_login_inactive_tenant(self):
        with Session(self.engine) as s:
            tenant2 = seed_tenant(s, subdomain="inativa")
            tenant2.is_active = False
            s.add(tenant2)
            s.commit()
            tenant2_id = tenant2.id
            seed_user(s, tenant2_id, email="inativo@escola-teste.com")
        resp = self.client.post("/api/v1/auth/login", json={
            "email": "inativo@escola-teste.com",
            "password": TEST_PASSWORD,
        })
        self.assertEqual(resp.status_code, 403)

    def test_login_cancelled_tenant(self):
        with Session(self.engine) as s:
            tenant2 = seed_tenant(s, subdomain="cancelada")
            tenant2.subscription_status = SubscriptionStatus.CANCELLED
            s.add(tenant2)
            s.commit()
            tenant2_id = tenant2.id
            seed_user(s, tenant2_id, email="cancelado@escola-teste.com")
        resp = self.client.post("/api/v1/auth/login", json={
            "email": "cancelado@escola-teste.com",
            "password": TEST_PASSWORD,
        })
        self.assertEqual(resp.status_code, 403)

    def test_login_case_insensitive_email(self):
        resp = self.client.post("/api/v1/auth/login", json={
            "email": "OWNER@ESCOLA-TESTE.COM",
            "password": TEST_PASSWORD,
        })
        self.assertEqual(resp.status_code, 200)

    def test_login_trial_expired_returns_upgrade_flag(self):
        with Session(self.engine) as s:
            tenant2 = seed_tenant(s, subdomain="trial-exp")
            tenant2.subscription_status = SubscriptionStatus.TRIAL
            tenant2.trial_ends_at = datetime.utcnow() - timedelta(days=1)
            s.add(tenant2)
            s.commit()
            tenant2_id = tenant2.id
            seed_user(s, tenant2_id, email="trial@escola-teste.com")
        resp = self.client.post("/api/v1/auth/login", json={
            "email": "trial@escola-teste.com",
            "password": TEST_PASSWORD,
        })
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json().get("upgrade_required"))


class TestAuthRefresh(unittest.TestCase):
    """POST /api/v1/auth/refresh"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id)
            self.tenant_id = tenant.id
            self.user_id = user.id

    def tearDown(self):
        teardown_client(self.engine)

    def _get_refresh_token(self):
        resp = self.client.post("/api/v1/auth/login", json={
            "email": "owner@escola-teste.com",
            "password": TEST_PASSWORD,
        })
        return resp.json()["refresh_token"]

    def test_refresh_valid_token(self):
        refresh = self._get_refresh_token()
        resp = self.client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("access_token", body)
        self.assertIn("refresh_token", body)

    def test_refresh_invalid_token(self):
        resp = self.client.post("/api/v1/auth/refresh", json={"refresh_token": "token.invalido.aqui"})
        self.assertEqual(resp.status_code, 401)

    def test_refresh_with_access_token_rejected(self):
        # Access token não pode ser usado no lugar de refresh token
        headers = auth_headers(self.user_id, self.tenant_id)
        access = headers["Authorization"].split(" ")[1]
        resp = self.client.post("/api/v1/auth/refresh", json={"refresh_token": access})
        self.assertEqual(resp.status_code, 401)

    def test_refresh_inactive_user(self):
        refresh = self._get_refresh_token()
        with Session(self.engine) as s:
            from app.models.user import User
            user = s.get(User, self.user_id)
            user.is_active = False
            s.add(user)
            s.commit()
        resp = self.client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
        self.assertEqual(resp.status_code, 401)

    def test_refresh_superadmin_token_rejected(self):
        # Token com type=superadmin_refresh não pode refrescar via rota de staff
        payload = {
            "sub": str(self.user_id),
            "tenant_id": self.tenant_id,
            "type": "superadmin_refresh",
            "exp": datetime.utcnow() + timedelta(minutes=30),
        }
        bad_token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
        resp = self.client.post("/api/v1/auth/refresh", json={"refresh_token": bad_token})
        self.assertEqual(resp.status_code, 401)


class TestAuthMe(unittest.TestCase):
    """GET /api/v1/auth/me"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id)
            self.tenant_id = tenant.id
            self.user_id = user.id
            # Guarda tenant como objeto para o patch_tenant (dentro do with, ainda attached)
            self._tenant_obj = tenant
        # patch_tenant precisa do objeto Tenant; usa o id salvo para reconstituir
        # Note: passamos None aqui pois /auth/me usa CurrentUser que não depende do tenant
        # do middleware — só precisa do JWT. Mas o middleware ainda roda.
        # Usamos um Tenant "fake" com o subdomain correto.
        from app.models.tenant import Tenant as TenantModel
        fake_tenant = TenantModel(id=self.tenant_id, name="t", subdomain=TEST_SUBDOMAIN,
                                   contact_email="x@x.com", is_active=True,
                                   subscription_status=SubscriptionStatus.ACTIVE)
        patch_tenant(self, fake_tenant)

    def tearDown(self):
        teardown_client(self.engine)

    def test_me_authenticated(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get("/api/v1/auth/me", headers=headers)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["email"], "owner@escola-teste.com")

    def test_me_no_token(self):
        resp = self.client.get("/api/v1/auth/me")
        self.assertEqual(resp.status_code, 401)

    def test_me_student_token_rejected(self):
        with Session(self.engine) as s:
            student = seed_student(s, self.tenant_id)
            student_id = student.id
        token = create_student_access_token(student_id, self.tenant_id)
        resp = self.client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}", "X-Tenant-Subdomain": TEST_SUBDOMAIN},
        )
        self.assertEqual(resp.status_code, 401)


class TestAuthRegister(unittest.TestCase):
    """POST /api/v1/auth/register"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)

    def tearDown(self):
        teardown_client(self.engine)

    def _payload(self, subdomain="novaescola", contact_email="c@nova.com", owner_email="o@nova.com"):
        return {
            "tenant_name": "Nova Escola",
            "subdomain": subdomain,
            "contact_email": contact_email,
            "owner_email": owner_email,
            "owner_name": "Dono",
            "owner_password": "Senha@123",
            "phone": "11999990000",
        }

    @patch("app.api.v1.endpoints.auth.email_service.send_raw")
    def test_register_success(self, mock_send):
        resp = self.client.post("/api/v1/auth/register", json=self._payload())
        self.assertEqual(resp.status_code, 201)
        mock_send.assert_called_once()

    @patch("app.api.v1.endpoints.auth.email_service.send_raw")
    def test_register_duplicate_subdomain(self, mock_send):
        self.client.post("/api/v1/auth/register", json=self._payload())
        resp = self.client.post("/api/v1/auth/register", json=self._payload(
            contact_email="outro@email.com", owner_email="outro@login.com"
        ))
        self.assertEqual(resp.status_code, 409)

    @patch("app.api.v1.endpoints.auth.email_service.send_raw")
    def test_register_duplicate_owner_email(self, mock_send):
        self.client.post("/api/v1/auth/register", json=self._payload())
        resp = self.client.post("/api/v1/auth/register", json=self._payload(
            subdomain="outra", contact_email="outro@email.com"
        ))
        self.assertEqual(resp.status_code, 409)

    @patch("app.api.v1.endpoints.auth.email_service.send_raw")
    def test_register_normalizes_email_lowercase(self, mock_send):
        payload = self._payload()
        payload["owner_email"] = "DONO@NOVA.COM"
        payload["contact_email"] = "CONTATO@NOVA.COM"
        resp = self.client.post("/api/v1/auth/register", json=payload)
        self.assertEqual(resp.status_code, 201)
        # Usuário ainda não verificou email, então login retorna 403
        resp2 = self.client.post("/api/v1/auth/login", json={
            "email": "dono@nova.com",
            "password": "Senha@123",
        })
        self.assertEqual(resp2.status_code, 403)


if __name__ == "__main__":
    unittest.main()
