"""
Encaminhamento de e-mail recebido (Resend Receiving → Gmail).

Sem rede: assinatura e montagem são puras; as chamadas ao Resend usam
httpx.MockTransport; o endpoint roda com a task do Celery substituída.

Roda com:
  docker exec bizcore_backend python -m unittest tests.test_inbound_email -v
"""
import base64
import hashlib
import hmac
import json
import time
import unittest
from unittest import mock

import httpx
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services import inbound_email as ie

SECRET_BYTES = b"segredo-de-teste-123"
SECRET = "whsec_" + base64.b64encode(SECRET_BYTES).decode()


def sign(body: bytes, msg_id: str = "msg_1", ts: int | None = None, key: bytes = SECRET_BYTES):
    ts = int(time.time()) if ts is None else ts
    sig = base64.b64encode(hmac.new(key, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()).decode()
    return {"svix-id": msg_id, "svix-timestamp": str(ts), "svix-signature": f"v1,{sig}"}


class SignatureTests(unittest.TestCase):
    body = b'{"type":"email.received","data":{"email_id":"e1"}}'

    def check(self, headers, body=None, secret=SECRET):
        return ie.verify_svix_signature(
            secret, headers.get("svix-id"), headers.get("svix-timestamp"),
            headers.get("svix-signature"), self.body if body is None else body,
        )

    def test_valid(self):
        self.assertTrue(self.check(sign(self.body)))

    def test_tampered_body(self):
        self.assertFalse(self.check(sign(self.body), body=self.body + b" "))

    def test_wrong_secret(self):
        self.assertFalse(self.check(sign(self.body, key=b"outra-chave")))

    def test_expired_timestamp(self):
        self.assertFalse(self.check(sign(self.body, ts=int(time.time()) - 600)))

    def test_one_of_several_signatures(self):
        h = sign(self.body)
        h["svix-signature"] = "v1,AAAA " + h["svix-signature"]
        self.assertTrue(self.check(h))

    def test_missing_headers(self):
        self.assertFalse(self.check({}))
        self.assertFalse(self.check(sign(self.body), secret=""))


EMAIL = {
    "id": "e1",
    "from": "Maria <maria@exemplo.com>",
    "to": ["contato@bazarof.com.br"],
    "cc": [],
    "reply_to": [],
    "subject": "Dúvida <b>preço</b>",
    "html": "<p>Olá</p>",
    "text": "Olá",
    "created_at": "2026-11-30T12:00:00Z",
    "headers": {"from": "maria@exemplo.com"},
    "attachments": [],
}


class PayloadTests(unittest.TestCase):
    def build(self, email=None, atts=None, skipped=None):
        return ie.build_forward_payload(
            email or EMAIL, atts or [], skipped or [], "dest@gmail.com", "noreply@bazarof.com.br"
        )

    def test_basics(self):
        p = self.build()
        self.assertEqual(p["to"], ["dest@gmail.com"])
        self.assertEqual(p["reply_to"], ["Maria <maria@exemplo.com>"])
        self.assertEqual(p["subject"], "[contato@bazarof.com.br] Dúvida <b>preço</b>")
        self.assertIn("noreply@bazarof.com.br", p["from"])
        self.assertEqual(p["headers"][ie.FORWARD_MARK_HEADER], "1")
        # Cabeçalho que nós montamos é escapado; o corpo original segue intacto.
        self.assertIn("Dúvida &lt;b&gt;preço&lt;/b&gt;", p["html"])
        self.assertTrue(p["html"].endswith("<p>Olá</p>"))

    def test_reply_to_from_original(self):
        p = self.build({**EMAIL, "reply_to": ["outro@exemplo.com"]})
        self.assertEqual(p["reply_to"], ["outro@exemplo.com"])

    def test_text_only_is_escaped(self):
        p = self.build({**EMAIL, "html": None, "text": "a <script>x</script>"})
        self.assertIn("a &lt;script&gt;x&lt;/script&gt;", p["html"])

    def test_attachments_and_skipped(self):
        p = self.build(atts=[ie.Attachment("a.pdf", b"%PDF", "application/pdf")], skipped=["video.mp4"])
        self.assertEqual(p["attachments"][0]["content"], base64.b64encode(b"%PDF").decode())
        self.assertEqual(p["attachments"][0]["content_type"], "application/pdf")
        self.assertIn("video.mp4", p["html"])


def _settings(**over):
    base = dict(
        RESEND_INBOUND_API_KEY="re_test",
        RESEND_INBOUND_WEBHOOK_SECRET=SECRET,
        INBOUND_FORWARD_TO="dest@gmail.com",
    )
    base.update(over)
    return mock.patch.multiple(settings, **base)


class ForwardTests(unittest.TestCase):
    def run_with(self, handler):
        sent = []
        real_client = httpx.Client

        def factory(*a, **kw):
            kw["transport"] = httpx.MockTransport(lambda req: handler(req, sent))
            return real_client(*a, **kw)

        with _settings(), mock.patch.object(ie.httpx, "Client", factory):
            result = ie.forward_received_email("e1")
        return result, sent

    def test_happy_path_with_attachment(self):
        email = {**EMAIL, "attachments": [{"id": "a1", "filename": "a.pdf"}]}

        def handler(req, sent):
            url = str(req.url)
            if url.endswith("/emails/receiving/e1"):
                return httpx.Response(200, json=email)
            if "/emails/receiving/e1/attachments" in url:
                return httpx.Response(200, json={"data": [{
                    "filename": "a.pdf", "size": 4, "content_type": "application/pdf",
                    "download_url": "https://cdn.resend.app/a1",
                }]})
            if url == "https://cdn.resend.app/a1":
                return httpx.Response(200, content=b"%PDF")
            if url.endswith("/emails") and req.method == "POST":
                sent.append((dict(req.headers), json.loads(req.content)))
                return httpx.Response(200, json={"id": "sent1"})
            return httpx.Response(404)

        result, sent = self.run_with(handler)
        self.assertEqual(result, "sent1")
        headers, payload = sent[0]
        self.assertEqual(headers["idempotency-key"], "fwd-e1")
        self.assertEqual(payload["attachments"][0]["filename"], "a.pdf")

    def test_skips_our_own_forward(self):
        def handler(req, sent):
            if str(req.url).endswith("/emails/receiving/e1"):
                return httpx.Response(200, json={**EMAIL, "headers": {"X-Bazarof-Forwarded": "1"}})
            sent.append(1)
            return httpx.Response(200, json={"id": "x"})

        result, sent = self.run_with(handler)
        self.assertEqual((result, sent), ("", []))

    def test_5xx_is_transient(self):
        with self.assertRaises(ie.ForwardError) as ctx:
            self.run_with(lambda req, sent: httpx.Response(502))
        self.assertTrue(ctx.exception.transient)

    def test_404_is_permanent(self):
        with self.assertRaises(ie.ForwardError) as ctx:
            self.run_with(lambda req, sent: httpx.Response(404))
        self.assertFalse(ctx.exception.transient)

    def test_refuses_forward_to_own_domain(self):
        with _settings(INBOUND_FORWARD_TO="x@bazarof.com.br"):
            with self.assertRaises(ie.ForwardError) as ctx:
                ie.forward_received_email("e1")
        self.assertFalse(ctx.exception.transient)


class EndpointTests(unittest.TestCase):
    URL = "/api/v1/public/inbound-email/resend"

    def setUp(self):
        from app.main import app
        self.client = TestClient(app)

    def post(self, body: bytes, headers: dict):
        return self.client.post(self.URL, content=body, headers={**headers, "content-type": "application/json"})

    def test_not_configured_is_503(self):
        with _settings(RESEND_INBOUND_API_KEY=""):
            r = self.post(b"{}", {})
        self.assertEqual(r.status_code, 503)

    def test_bad_signature_is_401_and_nothing_queued(self):
        body = b'{"type":"email.received","data":{"email_id":"e1"}}'
        with _settings(), mock.patch("app.worker.tasks.forward_inbound_email.delay") as delay:
            r = self.post(body, sign(body, key=b"errada"))
        self.assertEqual(r.status_code, 401)
        delay.assert_not_called()

    def test_valid_event_is_queued(self):
        body = b'{"type":"email.received","data":{"email_id":"e1"}}'
        with _settings(), mock.patch("app.worker.tasks.forward_inbound_email.delay") as delay:
            r = self.post(body, sign(body))
        self.assertEqual(r.status_code, 200)
        delay.assert_called_once_with("e1")

    def test_other_event_is_ignored(self):
        body = b'{"type":"email.sent","data":{}}'
        with _settings(), mock.patch("app.worker.tasks.forward_inbound_email.delay") as delay:
            r = self.post(body, sign(body))
        self.assertEqual(r.status_code, 200)
        delay.assert_not_called()


if __name__ == "__main__":
    unittest.main()
