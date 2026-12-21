"""
Configuração automática do webhook Asaas da escola.

  - ensure_tenant_webhook: cria / reaproveita / atualiza sem duplicar
  - endpoints /asaas/connect, /regenerate-token, /webhook/sync, /disconnect
    (inclui regressão do 500 por asaas_status() sem `response`)

Roda com:
  docker exec bizcore_backend python -m unittest tests.test_asaas_webhook -v
"""

import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from sqlmodel import Session

from app.core.config import settings
from app.models.tenant import AsaasEnvironment, Tenant
from app.services.asaas_webhook import REQUIRED_EVENTS, ensure_tenant_webhook
from app.services.payment_gateway import AsaasError
from tests.integration.conftest_helpers import (
    _make_engine,
    auth_headers,
    make_client,
    patch_tenant,
    seed_tenant,
    seed_user,
    teardown_client,
)

URL = "https://api.exemplo.com.br/api/v1/financial/webhooks/asaas/TOKEN_NOVO"
OLD_URL = "https://api.exemplo.com.br/api/v1/financial/webhooks/asaas/TOKEN_VELHO"


class FakeClient:
    def __init__(self, hooks=None, fail=None):
        self.hooks = hooks or []
        self.fail = fail
        self.created = []
        self.updated = []

    async def list_webhooks(self):
        if self.fail:
            raise self.fail
        return self.hooks

    async def create_webhook(self, payload):
        self.created.append(payload)
        return {"id": "novo", **payload}

    async def update_webhook(self, webhook_id, payload):
        self.updated.append((webhook_id, payload))
        return {"id": webhook_id, **payload}


def run(coro):
    return asyncio.run(coro)


class TestEnsureTenantWebhook(unittest.TestCase):
    def setUp(self):
        p = patch.object(settings, "ASAAS_WEBHOOK_SECRET", "segredo-global")
        p.start()
        self.addCleanup(p.stop)

    def test_cria_quando_nao_existe(self):
        c = FakeClient()
        r = run(ensure_tenant_webhook(c, URL, False, "dono@escola.com"))
        self.assertEqual(r.status, "created")
        self.assertEqual(len(c.created), 1)
        payload = c.created[0]
        self.assertEqual(payload["url"], URL)
        self.assertEqual(payload["authToken"], "segredo-global")
        self.assertEqual(payload["email"], "dono@escola.com")
        self.assertTrue(payload["enabled"])
        self.assertFalse(payload["interrupted"])
        self.assertEqual(set(payload["events"]), set(REQUIRED_EVENTS))
        self.assertIn("PAYMENT_CONFIRMED", payload["events"])

    def test_reaproveita_webhook_manual_sem_duplicar(self):
        """Escola que já colou a URL à mão (caso Enjoy2learn): atualiza, não cria."""
        manual = {"id": "w1", "name": "Minha escola", "url": URL, "enabled": False,
                  "interrupted": True, "events": ["PAYMENT_RECEIVED", "PAYMENT_CREATED"]}
        c = FakeClient([manual])
        r = run(ensure_tenant_webhook(c, URL, False, None))
        self.assertEqual(r.status, "updated")
        self.assertEqual(c.created, [])
        wid, payload = c.updated[0]
        self.assertEqual(wid, "w1")
        self.assertEqual(payload["name"], "Minha escola")  # não renomeia o da escola
        self.assertTrue(payload["enabled"])
        self.assertFalse(payload["interrupted"])
        # preserva o evento extra que a escola marcou + garante os obrigatórios
        self.assertTrue(set(REQUIRED_EVENTS) <= set(payload["events"]))
        self.assertIn("PAYMENT_CREATED", payload["events"])
        self.assertNotIn("email", payload)

    def test_token_regenerado_atualiza_url_do_webhook_antigo(self):
        c = FakeClient([{"id": "w1", "url": OLD_URL, "events": list(REQUIRED_EVENTS)}])
        r = run(ensure_tenant_webhook(c, URL, False, None))
        self.assertEqual(r.status, "updated")
        self.assertEqual(c.updated[0][0], "w1")
        self.assertEqual(c.updated[0][1]["url"], URL)
        self.assertEqual(c.created, [])

    def test_nao_toca_webhook_de_outro_sistema(self):
        outro = {"id": "x", "url": "https://erp.exemplo.com/hook", "events": ["PAYMENT_RECEIVED"]}
        c = FakeClient([outro])
        r = run(ensure_tenant_webhook(c, URL, False, None))
        self.assertEqual(r.status, "created")
        self.assertEqual(c.updated, [])

    def test_placeholder_nao_chama_asaas(self):
        c = FakeClient(fail=AssertionError("não devia chamar o Asaas"))
        r = run(ensure_tenant_webhook(c, URL, True, None))
        self.assertEqual(r.status, "skipped")

    def test_erro_do_asaas_vira_failed(self):
        c = FakeClient(fail=AsaasError("Chave sem permissão", status_code=403))
        r = run(ensure_tenant_webhook(c, URL, False, None))
        self.assertEqual(r.status, "failed")
        self.assertIn("Chave sem permissão", r.message)

    def test_erro_de_rede_vira_failed(self):
        c = FakeClient(fail=httpx.ConnectTimeout("timeout"))
        r = run(ensure_tenant_webhook(c, URL, False, None))
        self.assertEqual(r.status, "failed")

    def test_sem_secret_nao_manda_auth_token(self):
        with patch.object(settings, "ASAAS_WEBHOOK_SECRET", ""):
            c = FakeClient()
            run(ensure_tenant_webhook(c, URL, False, None))
        self.assertNotIn("authToken", c.created[0])


class TestAsaasSettingsEndpoints(unittest.TestCase):
    """Os endpoints respondem 200 (antes: 500 depois do commit) e expõem webhook_sync."""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id)
            self.tenant_id, self.user_id = tenant.id, user.id
            patch_tenant(self, tenant)
        self.headers = auth_headers(self.user_id, self.tenant_id)
        for target, value in (
            ("app.api.v1.endpoints.asaas_settings.settings.PUBLIC_API_URL", "https://api.exemplo.com.br"),
            ("app.api.v1.endpoints.asaas_settings.encrypt", lambda v: "enc:" + v),
            ("app.services.payment_gateway.decrypt", lambda v: v.removeprefix("enc:")),
            ("app.services.payment_gateway.AsaasClient.ping", AsyncMock(return_value={})),
        ):
            p = patch(target, value)
            p.start()
            self.addCleanup(p.stop)
        self.fake = FakeClient()
        for name in ("list_webhooks", "create_webhook", "update_webhook"):
            p = patch(f"app.services.payment_gateway.AsaasClient.{name}", getattr(self.fake, name))
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        teardown_client(self.engine)

    def _connect(self):
        return self.client.post(
            "/api/v1/asaas/connect",
            json={"api_key": "$aact_teste_1234567890", "environment": "sandbox"},
            headers=self.headers,
        )

    def test_connect_responde_200_e_cria_webhook(self):
        r = self._connect()
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["connected"])
        self.assertEqual(body["webhook_sync"]["status"], "created")
        self.assertEqual(r.headers.get("cache-control"), "no-store, no-cache, must-revalidate")
        self.assertEqual(len(self.fake.created), 1)
        with Session(self.engine) as s:
            token = s.get(Tenant, self.tenant_id).asaas_webhook_token
        self.assertTrue(self.fake.created[0]["url"].endswith("/" + token))

    def test_connect_salva_mesmo_se_webhook_falhar(self):
        self.fake.fail = AsaasError("indisponível", status_code=503)
        r = self._connect()
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["connected"])
        self.assertEqual(r.json()["webhook_sync"]["status"], "failed")

    def test_regenerate_atualiza_webhook_existente(self):
        self._connect()
        self.fake.hooks = [{"id": "w1", **self.fake.created[0]}]
        r = self.client.post("/api/v1/asaas/regenerate-token", headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["webhook_sync"]["status"], "updated")
        self.assertEqual(self.fake.updated[-1][1]["url"], r.json()["webhook_url"])
        self.assertEqual(len(self.fake.created), 1)

    def test_sync_exige_conta_conectada(self):
        r = self.client.post("/api/v1/asaas/webhook/sync", headers=self.headers)
        self.assertEqual(r.status_code, 400)

    def test_sync_reconfigura(self):
        self._connect()
        r = self.client.post("/api/v1/asaas/webhook/sync", headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn(r.json()["webhook_sync"]["status"], ("created", "updated"))

    def test_disconnect_responde_200(self):
        self._connect()
        r = self.client.delete("/api/v1/asaas/disconnect", headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(r.json()["connected"])
        self.assertIsNone(r.json()["webhook_sync"])


if __name__ == "__main__":
    unittest.main()
