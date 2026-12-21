"""
Testes de autenticação — categoria "AUTENTICAÇÃO" do
/var/www/vulnerabilidades.md.

Cobre:
  - Token expirado → 401
  - Token malformado → 401
  - Token com assinatura inválida → 401
  - Login com mensagem genérica (não vaza se usuário existe)
  - Password muito longo (>128 chars) rejeitado antes do bcrypt

Roda com:
  docker exec bizcore_backend python -m unittest tests.security.test_authentication -v
"""
import unittest
from datetime import datetime, timedelta

import jwt as pyjwt
from sqlmodel import Session

from app.core.config import settings
from tests.security._fixtures import (
    make_client,
    make_engine,
    make_tenant,
    make_user,
)


class TokenIntegrityTests(unittest.TestCase):
    """JWT manipulado ou expirado é rejeitado com 401."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            self.user = make_user(s, self.tenant.id)
        self.subdomain = self.tenant.subdomain

    def test_malformed_token_rejected(self):
        r = self.client.get(
            "/api/v1/auth/me",
            headers={
                "Authorization": "Bearer not-a-jwt",
                "X-Tenant-Subdomain": self.subdomain,
            },
        )
        self.assertEqual(r.status_code, 401)

    def test_token_with_wrong_signature_rejected(self):
        # Mesmo payload, secret diferente
        payload = {
            "sub": str(self.user.id),
            "type": "access",
            "tenant_id": self.tenant.id,
            "exp": datetime.utcnow() + timedelta(minutes=30),
        }
        forged = pyjwt.encode(payload, "outro-secret", algorithm="HS256")
        r = self.client.get(
            "/api/v1/auth/me",
            headers={
                "Authorization": f"Bearer {forged}",
                "X-Tenant-Subdomain": self.subdomain,
            },
        )
        self.assertEqual(r.status_code, 401)

    def test_expired_token_rejected(self):
        # Token expirado 1 minuto atrás — assinado com a chave correta
        payload = {
            "sub": str(self.user.id),
            "type": "access",
            "tenant_id": self.tenant.id,
            "role": "owner",
            "exp": datetime.utcnow() - timedelta(minutes=1),
        }
        expired = pyjwt.encode(
            payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM
        )
        r = self.client.get(
            "/api/v1/auth/me",
            headers={
                "Authorization": f"Bearer {expired}",
                "X-Tenant-Subdomain": self.subdomain,
            },
        )
        self.assertEqual(r.status_code, 401)

    def test_wrong_token_type_rejected(self):
        # Token tipo 'refresh' não vale como 'access'
        payload = {
            "sub": str(self.user.id),
            "type": "refresh",
            "tenant_id": self.tenant.id,
            "exp": datetime.utcnow() + timedelta(minutes=30),
        }
        wrong_type = pyjwt.encode(
            payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM
        )
        r = self.client.get(
            "/api/v1/auth/me",
            headers={
                "Authorization": f"Bearer {wrong_type}",
                "X-Tenant-Subdomain": self.subdomain,
            },
        )
        self.assertEqual(r.status_code, 401)


class LoginEnumerationTests(unittest.TestCase):
    """Mensagens de erro do login não devem vazar existência do usuário."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            make_user(s, self.tenant.id, email="real@example.com", password="senha1234")
        self.subdomain = self.tenant.subdomain
        # Reset rate-limit pra não cair em 429 entre asserts
        from app.core.rate_limit import limiter
        limiter.reset()

    def test_unknown_email_returns_generic_message(self):
        r = self.client.post(
            "/api/v1/auth/login",
            json={"email": "ghost@example.com", "password": "xxxxxxxx"},
            headers={"X-Tenant-Subdomain": self.subdomain},
        )
        self.assertEqual(r.status_code, 401)
        msg = r.json()["detail"].lower()
        # Mensagem deve ser indistinta entre "usuário inexistente" e "senha errada"
        self.assertNotIn("não encontrado", msg)
        self.assertNotIn("inexistente", msg)
        self.assertNotIn("usuário não", msg)

    def test_wrong_password_returns_same_message_as_unknown(self):
        # Reset limite por IP entre os 2 requests pra não cair em 429.
        # SlowAPI usa storage in-memory por padrão em testes.
        from app.core.rate_limit import limiter
        limiter.reset()

        r1 = self.client.post(
            "/api/v1/auth/login",
            json={"email": "ghost@example.com", "password": "xxxxxxxx"},
            headers={"X-Tenant-Subdomain": self.subdomain},
        )
        limiter.reset()
        r2 = self.client.post(
            "/api/v1/auth/login",
            json={"email": "real@example.com", "password": "senha-errada"},
            headers={"X-Tenant-Subdomain": self.subdomain},
        )
        self.assertEqual(r1.status_code, r2.status_code)
        self.assertEqual(r1.json()["detail"], r2.json()["detail"])


class PasswordLengthTests(unittest.TestCase):
    """Password > 128 chars é rejeitado pelo Pydantic antes de chegar no bcrypt."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
        self.subdomain = self.tenant.subdomain

    def test_oversized_password_rejected(self):
        r = self.client.post(
            "/api/v1/auth/login",
            json={"email": "x@x.com", "password": "a" * 200},
            headers={"X-Tenant-Subdomain": self.subdomain},
        )
        # 422 = Pydantic max_length kick-in
        self.assertEqual(r.status_code, 422)


class ForgotPasswordEnumerationTests(unittest.TestCase):
    """/forgot-password sempre devolve a mesma resposta — não vaza se o email existe."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            make_user(s, self.tenant.id, email="real@example.com")
        self.subdomain = self.tenant.subdomain

    def test_existing_and_unknown_email_same_response(self):
        r_real = self.client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "real@example.com"},
            headers={"X-Tenant-Subdomain": self.subdomain},
        )
        r_ghost = self.client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "ghost@example.com"},
            headers={"X-Tenant-Subdomain": self.subdomain},
        )
        # Mesmo status code + mesmo corpo = sem enumeration
        self.assertEqual(r_real.status_code, r_ghost.status_code)
        self.assertEqual(r_real.json(), r_ghost.json())


if __name__ == "__main__":
    unittest.main()
