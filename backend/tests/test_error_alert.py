"""
Testes do alerta de erro 500 por e-mail (app/core/error_alert.py).

Roda com:
  docker compose -f docker-compose.dev.yml exec backend python -m unittest tests.test_error_alert -v
"""
import unittest
from unittest.mock import MagicMock, patch

from app.core import error_alert
from app.core.config import settings


class _SyncThread:
    """Substitui threading.Thread: roda o alvo na hora, para o teste ser determinístico."""

    def __init__(self, target, args=(), daemon=None):
        self._target, self._args = target, args

    def start(self):
        self._target(*self._args)


def _prod(email="alerta@exemplo.com"):
    return patch.multiple(settings, ENVIRONMENT="production", ERROR_ALERT_EMAIL=email,
                          ERROR_ALERT_THROTTLE_SECONDS=3600)


class TestGating(unittest.TestCase):
    def setUp(self):
        error_alert._local.clear()

    def test_never_sends_outside_production(self):
        with patch.multiple(settings, ENVIRONMENT="development", ERROR_ALERT_EMAIL="a@b.com"), \
             patch.object(error_alert, "_send") as send:
            self.assertFalse(error_alert.alert_server_error("abc", "GET", "/x"))
            send.assert_not_called()

    def test_disabled_when_email_blank(self):
        with _prod(email=""), patch.object(error_alert, "_send") as send:
            self.assertFalse(error_alert.alert_server_error("abc", "GET", "/x"))
            send.assert_not_called()


class TestThrottle(unittest.TestCase):
    def setUp(self):
        error_alert._local.clear()

    def test_one_email_per_route_per_window_with_redis(self):
        redis_set = MagicMock(side_effect=[True, None])  # 1º ganha a chave; 2º já existe (NX falha)
        with _prod(), patch.object(error_alert._redis, "set", redis_set), \
             patch.object(error_alert.threading, "Thread", _SyncThread), \
             patch.object(error_alert, "_send") as send:
            self.assertTrue(error_alert.alert_server_error("e1", "POST", "/api/v1/invoices/1/cancel"))
            self.assertFalse(error_alert.alert_server_error("e2", "POST", "/api/v1/invoices/1/cancel"))
            self.assertEqual(send.call_count, 1)
            # a chave usa a rota normalizada (ids agrupados)
            self.assertIn("POST:/api/v1/invoices/{id}/cancel", redis_set.call_args_list[0].args[0])

    def test_falls_back_to_memory_when_redis_is_down(self):
        with _prod(), patch.object(error_alert._redis, "set", side_effect=ConnectionError("fora")), \
             patch.object(error_alert.threading, "Thread", _SyncThread), \
             patch.object(error_alert, "_send") as send:
            self.assertTrue(error_alert.alert_server_error("e1", "GET", "/api/v1/students/"))
            self.assertFalse(error_alert.alert_server_error("e2", "GET", "/api/v1/students/"))
            self.assertTrue(error_alert.alert_server_error("e3", "GET", "/api/v1/schedule/week"))  # outra rota
            self.assertEqual(send.call_count, 2)

    def test_normalize_route(self):
        self.assertEqual(error_alert.normalize_route("/a/12/b/345"), "/a/{id}/b/{id}")
        self.assertEqual(error_alert.normalize_route("/api/v1/students/"), "/api/v1/students/")


class TestEmailContent(unittest.TestCase):
    def test_email_has_code_and_route_but_no_exception_message(self):
        sent = {}

        def fake_send_raw(to, subject, html, attachments=None):
            sent.update(to=to, subject=subject, html=html)
            return True, None

        with _prod("alvo@exemplo.com"), \
             patch("app.services.notifications.email_service.send_raw", side_effect=fake_send_raw):
            # _send recebe só o TIPO da exceção — a mensagem (que pode ter PII) nem chega aqui.
            error_alert._send("abc12345", "GET", "/api/v1/students/{id}", "ValueError")
        self.assertEqual(sent["to"], "alvo@exemplo.com")
        self.assertIn("abc12345", sent["subject"])
        self.assertIn("/api/v1/students/{id}", sent["html"])
        self.assertIn("ValueError", sent["html"])

    def test_send_failure_never_raises(self):
        with _prod(), patch("app.services.notifications.email_service.send_raw", side_effect=RuntimeError("smtp caiu")):
            error_alert._send("abc", "GET", "/x", "E")  # não pode levantar


class TestHandlerIntegration(unittest.TestCase):
    def test_500_handler_triggers_alert_with_same_error_id(self):
        from fastapi.testclient import TestClient
        from app.main import app

        @app.get("/__teste_alerta_500")
        def boom():
            raise RuntimeError("segredo-do-cliente@x.com")

        try:
            client = TestClient(app, raise_server_exceptions=False)
            with patch("app.main.alert_server_error") as alert:
                r = client.get("/__teste_alerta_500")
            self.assertEqual(r.status_code, 500)
            self.assertEqual(alert.call_count, 1)
            error_id, method, path = alert.call_args.args[:3]
            self.assertEqual(error_id, r.json()["error_id"])
            self.assertEqual((method, path), ("GET", "/__teste_alerta_500"))
            self.assertNotIn("segredo-do-cliente", r.text)  # a resposta também não vaza a mensagem
        finally:
            app.router.routes[:] = [x for x in app.router.routes if getattr(x, "path", "") != "/__teste_alerta_500"]


if __name__ == "__main__":
    unittest.main()
