"""
Testes do HoneypotMiddleware — categoria "HONEYPOTS E DEFESA ATIVA" do
/var/www/vulnerabilidades.md.

Cobre:
  - Paths conhecidos de probe (WordPress, phpMyAdmin, .env, etc.) → 404
  - Paths legítimos do app NÃO são flagged
  - Resposta de honeypot é indistinguível de 404 normal (não vaza que
    o path foi sinalizado)

Roda com:
  docker exec bizcore_backend python -m unittest tests.security.test_honeypot -v
"""
import unittest

from fastapi.testclient import TestClient

from app.core.honeypot import _is_honeypot
from app.main import app as fastapi_app


class HoneypotPathDetectionTests(unittest.TestCase):
    """Verifica que a função pura `_is_honeypot` cobre os paths esperados."""

    def test_env_file_detected(self):
        self.assertTrue(_is_honeypot("/.env"))
        self.assertTrue(_is_honeypot("/.env.production"))
        self.assertTrue(_is_honeypot("/.env.staging"))

    def test_wordpress_detected(self):
        self.assertTrue(_is_honeypot("/wp-admin/"))
        self.assertTrue(_is_honeypot("/wp-login.php"))
        self.assertTrue(_is_honeypot("/wp-config.php"))

    def test_phpmyadmin_detected(self):
        self.assertTrue(_is_honeypot("/phpmyadmin/index.php"))
        self.assertTrue(_is_honeypot("/pma/"))

    def test_git_dotfiles_detected(self):
        self.assertTrue(_is_honeypot("/.git/config"))
        self.assertTrue(_is_honeypot("/.git/refs/heads/main"))
        self.assertTrue(_is_honeypot("/.aws/credentials"))
        self.assertTrue(_is_honeypot("/.ssh/id_rsa"))

    def test_internal_api_detected(self):
        self.assertTrue(_is_honeypot("/api/v1/internal"))
        self.assertTrue(_is_honeypot("/api/admin"))
        self.assertTrue(_is_honeypot("/debug"))

    def test_backup_dumps_detected(self):
        self.assertTrue(_is_honeypot("/backup.sql"))
        self.assertTrue(_is_honeypot("/dump.sql"))
        self.assertTrue(_is_honeypot("/database.sql"))

    def test_actuator_detected(self):
        self.assertTrue(_is_honeypot("/actuator/health"))
        self.assertTrue(_is_honeypot("/actuator/env"))

    def test_legitimate_paths_not_flagged(self):
        """Paths reais da API não podem cair em honeypot."""
        legitimate = [
            "/health",
            "/api/v1/auth/login",
            "/api/v1/auth/me",
            "/api/v1/students",
            "/api/v1/student-portal/me",
            "/api/v1/site/",
            "/uploads/foo.jpg",
            "/docs",
            "/openapi.json",
        ]
        for path in legitimate:
            self.assertFalse(
                _is_honeypot(path),
                f"path legítimo {path!r} foi flagado como honeypot",
            )


class HoneypotMiddlewareIntegrationTests(unittest.TestCase):
    """Verifica que requests pra honeypots retornam 404 indistinguível.

    Não precisa de DB (honeypot intercepta antes do routing) — TestClient
    direto contra o app real.
    """

    def setUp(self):
        self.client = TestClient(fastapi_app)

    def test_env_returns_404(self):
        r = self.client.get("/.env")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json(), {"detail": "Not Found"})

    def test_wp_login_returns_404(self):
        r = self.client.get("/wp-login.php")
        self.assertEqual(r.status_code, 404)

    def test_aws_credentials_returns_404(self):
        r = self.client.get("/.aws/credentials")
        self.assertEqual(r.status_code, 404)

    def test_internal_api_returns_404(self):
        r = self.client.get("/api/v1/internal")
        self.assertEqual(r.status_code, 404)

    def test_honeypot_response_identical_to_real_404(self):
        # Path desconhecido normal — FastAPI devolve mesmo body
        r_normal = self.client.get("/does-not-exist-anywhere")
        r_honey = self.client.get("/.env")
        # Mesmo status code + mesmo corpo = atacante não distingue
        self.assertEqual(r_normal.status_code, r_honey.status_code)
        self.assertEqual(r_normal.json(), r_honey.json())


if __name__ == "__main__":
    unittest.main()
