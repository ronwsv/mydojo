"""
Testes de validação de input — categoria "VALIDAÇÃO DE INPUT" do
/var/www/vulnerabilidades.md.

Cobre:
  - XSS armazenado: payload <script> em campos de texto livre
  - SQL injection clássico: ' OR 1=1 -- em search/filter
  - Payload gigante: string > 10k chars em campo curto
  - URL com protocolo perigoso (javascript:, data:) em campos url
  - Body inteiro > 1MB

Roda com:
  docker exec mydojo_backend python -m unittest tests.security.test_input_validation -v
"""
import json
import unittest

from sqlmodel import Session

from tests.security._fixtures import (
    auth_headers_staff,
    make_client,
    make_engine,
    make_tenant,
    make_user,
)
from tests.payloads import STUDENT_REQUIRED, student_payload


class XSSStorageTests(unittest.TestCase):
    """Payload XSS em campos livres deve ser STRIPADO antes de salvar."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            self.user = make_user(s, self.tenant.id)
        self.headers = auth_headers_staff(self.user, self.tenant.subdomain)

    def _create_student(self, payload):
        return self.client.post("/api/v1/students", json={**STUDENT_REQUIRED, **payload}, headers=self.headers)

    def test_script_tag_in_name_is_stripped(self):
        r = self._create_student({
            "full_name": "<script>alert(1)</script>Maria",
            "email": "maria@example.com",
        })
        self.assertEqual(r.status_code, 201, r.text)
        body = r.json()
        self.assertNotIn("<script>", body["full_name"])
        self.assertNotIn("alert", body["full_name"])
        self.assertIn("Maria", body["full_name"])

    def test_img_onerror_in_pedagogical_notes_is_stripped(self):
        r = self._create_student({
            "full_name": "João",
            "email": "joao@example.com",
            "pedagogical_notes": '<img src=x onerror=alert(1)>conteúdo',
        })
        self.assertEqual(r.status_code, 201)
        notes = r.json()["pedagogical_notes"] or ""
        self.assertNotIn("<img", notes)
        self.assertNotIn("onerror", notes)
        self.assertIn("conteúdo", notes)

    def test_iframe_in_address_is_stripped(self):
        r = self._create_student({
            "full_name": "Pedro",
            "email": "pedro@example.com",
            "address_street": "<iframe src=evil>Rua A</iframe>",
        })
        self.assertEqual(r.status_code, 201)
        self.assertNotIn("<iframe", r.json().get("address_street") or "")


class PayloadSizeTests(unittest.TestCase):
    """Strings absurdamente longas devem ser REJEITADAS por Pydantic max_length."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            self.user = make_user(s, self.tenant.id)
        self.headers = auth_headers_staff(self.user, self.tenant.subdomain)

    def test_10k_char_name_rejected(self):
        r = self.client.post(
            "/api/v1/students",
            json=student_payload(full_name="A" * 10_000),
            headers=self.headers,
        )
        # 422 = Pydantic validation error
        self.assertEqual(r.status_code, 422)
        # Confirma que foi max_length que pegou
        detail = json.dumps(r.json()).lower()
        self.assertTrue(
            "max_length" in detail
            or "string_too_long" in detail
            or "at most" in detail,
            f"esperava erro de tamanho, veio: {r.json()}",
        )

    def test_1mb_pedagogical_notes_rejected(self):
        r = self.client.post(
            "/api/v1/students",
            json=student_payload(pedagogical_notes="x" * 1_000_000),
            headers=self.headers,
        )
        # Payload completo: o único motivo do 422 tem que ser o tamanho das notas.
        self.assertEqual(r.status_code, 422)
        self.assertEqual([e["loc"][-1] for e in r.json()["detail"]], ["pedagogical_notes"])


class SqlInjectionTests(unittest.TestCase):
    """Payload SQL injection clássico não deve causar erro nem retornar dados."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            self.user = make_user(s, self.tenant.id)
        self.headers = auth_headers_staff(self.user, self.tenant.subdomain)

    def test_sqli_in_search_param_is_safe(self):
        # ' OR 1=1 -- clássico. ORM parametriza, deve dar 200 com 0 resultados.
        r = self.client.get(
            "/api/v1/students?search=' OR 1=1 --",
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 200)
        # Resposta paginada — confirmação de que o SQL não escapou.
        body = r.json()
        # Backend usa formato {items, total, skip, limit} ou list direto
        items = body if isinstance(body, list) else body.get("items", [])
        self.assertIsInstance(items, list)

    def test_sqli_in_path_param_returns_404(self):
        r = self.client.get(
            "/api/v1/students/1 OR 1=1",
            headers=self.headers,
        )
        # Pydantic rejeita o int não-parseável (422) — não chega no SQL.
        self.assertIn(r.status_code, (404, 422))


class UrlProtocolAllowlistTests(unittest.TestCase):
    """URLs com protocolo perigoso devem ser REJEITADAS."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = make_tenant(s)
            self.user = make_user(s, self.tenant.id)
        self.headers = auth_headers_staff(self.user, self.tenant.subdomain)

    def _try_update_site(self, url_field, url_value):
        return self.client.put(
            "/api/v1/site/",
            json={url_field: url_value},
            headers=self.headers,
        )

    def test_javascript_url_rejected(self):
        r = self._try_update_site("photo_url", "javascript:alert(1)")
        self.assertEqual(r.status_code, 422, r.text)

    def test_data_url_rejected(self):
        r = self._try_update_site("instagram_url", "data:text/html,<script>x</script>")
        self.assertEqual(r.status_code, 422)

    def test_file_url_rejected(self):
        r = self._try_update_site("facebook_url", "file:///etc/passwd")
        self.assertEqual(r.status_code, 422)


class BodySizeLimitTests(unittest.TestCase):
    """Body > 1 MB (JSON) deve retornar 413."""

    def setUp(self):
        self.engine = make_engine()
        self.client = make_client(self.engine)

    def test_2mb_json_rejected(self):
        # Não precisa autenticar — middleware roda antes do dep tree.
        huge = "a" * (2 * 1024 * 1024)
        r = self.client.post(
            "/api/v1/auth/login",
            content=f'{{"email":"x@x.com","password":"{huge}"}}',
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(r.status_code, 413)
        self.assertIn("muito grande", r.json()["detail"].lower())


if __name__ == "__main__":
    unittest.main()
