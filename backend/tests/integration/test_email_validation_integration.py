"""
Testes de integração — validação de e-mail nos pontos de entrada públicos.

  POST /api/v1/auth/register          (escola: owner_email + contact_email)
  POST /api/v1/public/signup/{token}  (auto cadastro do aluno)
  POST /api/v1/site/contact           (formulário do site vitrine)

E garante que login / esqueci-a-senha / reenvio de verificação NÃO passam pelo
filtro (precisam aceitar o que já está no banco, sem revelar se a conta existe).

DNS sempre mockado (`app.core.email_validation._resolve`); nada de rede.

Roda com:
  python -m unittest tests.integration.test_email_validation_integration -v
"""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import dns.resolver
from sqlmodel import Session, select

from app.core import email_validation as ev
from app.core.config import settings
from app.models.student import Student
from app.models.tenant import Tenant
from tests.integration.conftest_helpers import (
    TEST_PASSWORD,
    _make_engine,
    make_client,
    patch_tenant,
    seed_tenant,
    seed_user,
    teardown_client,
)

_DNS_TABLE = {
    ("gmail.com", "MX"): [SimpleNamespace(preference=5, exchange="gmail-smtp-in.l.google.com.")],
    ("dominio-inexistente-xyz.com.br", "MX"): dns.resolver.NXDOMAIN(),
    ("lento.com.br", "MX"): dns.resolver.LifetimeTimeout(timeout=3.0, errors=[]),
}


def _fake_resolve(domain, rdtype):
    value = _DNS_TABLE.get((domain, rdtype), dns.resolver.NoAnswer())
    if isinstance(value, BaseException):
        raise value
    return value


class _Base(unittest.TestCase):
    """DNS ligado com resolvedor falso; e-mails nunca saem."""

    def setUp(self):
        ev.clear_dns_cache()
        self.addCleanup(ev.clear_dns_cache)
        resolve_patch = patch.object(ev, "_resolve", side_effect=_fake_resolve)
        for p in (
            patch.object(settings, "EMAIL_DNS_CHECK_ENABLED", True),
            patch("app.api.v1.endpoints.auth.email_service.send_raw"),
            patch("app.services.notifications.email_service._send", return_value=(True, None)),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.resolve_mock = resolve_patch.start()
        self.addCleanup(resolve_patch.stop)
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        self.addCleanup(teardown_client, self.engine)

    def assertEmailError(self, resp, field, msg):
        self.assertEqual(resp.status_code, 422, resp.text)
        detail = resp.json()["detail"]
        self.assertIsInstance(detail, list)
        hits = [d for d in detail if d["loc"][-1] == field]
        self.assertTrue(hits, detail)
        self.assertEqual(hits[0]["msg"], msg)


class TestRegisterEmail(_Base):
    def _payload(self, owner_email="dono@gmail.com", contact_email="contato@gmail.com", subdomain="novaescola"):
        return {
            "tenant_name": "Nova Escola",
            "subdomain": subdomain,
            "contact_email": contact_email,
            "owner_email": owner_email,
            "owner_name": "Dono",
            "owner_password": "Senha@123",
        }

    def _tenants(self):
        with Session(self.engine) as s:
            return s.exec(select(Tenant)).all()

    def test_gmail_aceito(self):
        resp = self.client.post("/api/v1/auth/register", json=self._payload())
        self.assertEqual(resp.status_code, 201, resp.text)

    def test_owner_descartavel_recusado(self):
        resp = self.client.post("/api/v1/auth/register", json=self._payload(owner_email="x@fldubai.com"))
        self.assertEmailError(resp, "owner_email", ev.MSG_DISPOSABLE)
        self.assertEqual(self._tenants(), [])

    def test_contato_subdominio_descartavel_recusado(self):
        resp = self.client.post("/api/v1/auth/register", json=self._payload(contact_email="x@mx.fldubai.com"))
        self.assertEmailError(resp, "contact_email", ev.MSG_DISPOSABLE)

    def test_dominio_inexistente_recusado(self):
        resp = self.client.post("/api/v1/auth/register", json=self._payload(owner_email="dono@dominio-inexistente-xyz.com.br"))
        self.assertEmailError(resp, "owner_email", ev.MSG_DOMAIN)
        self.assertEqual(self._tenants(), [])

    def test_contato_inexistente_recusado(self):
        resp = self.client.post("/api/v1/auth/register", json=self._payload(contact_email="c@dominio-inexistente-xyz.com.br"))
        self.assertEmailError(resp, "contact_email", ev.MSG_DOMAIN)

    def test_timeout_de_dns_nao_bloqueia(self):
        resp = self.client.post("/api/v1/auth/register", json=self._payload(owner_email="dono@lento.com.br"))
        self.assertEqual(resp.status_code, 201, resp.text)

    def test_sintaxe_invalida_mensagem_pt(self):
        resp = self.client.post("/api/v1/auth/register", json=self._payload(owner_email="dono@"))
        self.assertEmailError(resp, "owner_email", ev.MSG_INVALID)


class TestPublicStudentSignupEmail(_Base):
    TOKEN = "tok-auto-cadastro"

    def setUp(self):
        super().setUp()
        with Session(self.engine) as s:
            t = seed_tenant(s)
            t.signup_token = self.TOKEN
            t.signup_enabled = True
            s.add(t)
            s.commit()

    def _payload(self, email):
        return {
            "full_name": "Aluno Novo",
            "email": email,
            "phone": "11999990000",
            "cpf": "52998224725",
            "address_zip": "01001000",
            "address_street": "Praça da Sé",
            "address_number": "1",
            "address_neighborhood": "Sé",
            "address_city": "São Paulo",
            "address_state": "SP",
        }

    def _students(self):
        with Session(self.engine) as s:
            return s.exec(select(Student)).all()

    def test_gmail_aceito(self):
        resp = self.client.post(f"/api/v1/public/signup/{self.TOKEN}", json=self._payload("aluno@gmail.com"))
        self.assertEqual(resp.status_code, 201, resp.text)

    def test_descartavel_recusado(self):
        resp = self.client.post(f"/api/v1/public/signup/{self.TOKEN}", json=self._payload("aluno@fldubai.com"))
        self.assertEmailError(resp, "email", ev.MSG_DISPOSABLE)
        self.assertEqual(self._students(), [])

    def test_dominio_inexistente_recusado(self):
        resp = self.client.post(f"/api/v1/public/signup/{self.TOKEN}", json=self._payload("aluno@dominio-inexistente-xyz.com.br"))
        self.assertEmailError(resp, "email", ev.MSG_DOMAIN)
        self.assertEqual(self._students(), [])


class TestSiteContactEmail(_Base):
    def setUp(self):
        super().setUp()
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            s.expunge(tenant)
        patch_tenant(self, tenant)

    def _post(self, email):
        return self.client.post("/api/v1/site/contact", json={
            "name": "Visitante", "email": email, "message": "Quero saber dos horários.",
        })

    def test_gmail_aceito(self):
        self.assertEqual(self._post("visitante@gmail.com").status_code, 201)

    def test_descartavel_recusado(self):
        self.assertEmailError(self._post("v@fldubai.com"), "email", ev.MSG_DISPOSABLE)

    def test_dominio_inexistente_recusado(self):
        self.assertEmailError(self._post("v@dominio-inexistente-xyz.com.br"), "email", ev.MSG_DOMAIN)


class TestFluxosDeContaExistenteNaoFiltram(_Base):
    """Usuário antigo com e-mail descartável continua conseguindo entrar/recuperar."""

    EMAIL = "antigo@fldubai.com"

    def setUp(self):
        super().setUp()
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            seed_user(s, tenant.id, email=self.EMAIL)
            seed_user(s, tenant.id, email="pendente@dominio-inexistente-xyz.com.br", verified=False)

    def test_login_com_dominio_descartavel(self):
        resp = self.client.post("/api/v1/auth/login", json={"email": self.EMAIL, "password": TEST_PASSWORD})
        self.assertEqual(resp.status_code, 200, resp.text)
        self.resolve_mock.assert_not_called()

    def test_forgot_password_com_dominio_descartavel(self):
        resp = self.client.post("/api/v1/auth/forgot-password", json={"email": self.EMAIL})
        self.assertEqual(resp.status_code, 200, resp.text)
        # Conta inexistente com domínio descartável: mesma resposta (anti-enumeração).
        resp2 = self.client.post("/api/v1/auth/forgot-password", json={"email": "ninguem@fldubai.com"})
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(resp.json(), resp2.json())
        self.resolve_mock.assert_not_called()

    def test_resend_verification_com_dominio_inexistente(self):
        resp = self.client.post("/api/v1/auth/resend-verification", json={"email": "pendente@dominio-inexistente-xyz.com.br"})
        self.assertEqual(resp.status_code, 200, resp.text)
        self.resolve_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
