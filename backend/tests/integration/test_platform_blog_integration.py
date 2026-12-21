"""
Testes de integração — blog da plataforma (bazarof.com.br/blog).

  Super-admin:  /api/v1/admin/blog/...
  Público:      /api/v1/public/blog/...

Roda com:
  docker exec bizcore_backend python -m unittest tests.integration.test_platform_blog_integration -v
"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlmodel import Session, select

from app.models.site import PlatformPost, PostStatus
from app.models.user import UserRole
from tests.integration.conftest_helpers import (
    _make_engine,
    auth_headers,
    make_client,
    seed_tenant,
    seed_user,
    superadmin_auth_headers,
    teardown_client,
)

ADMIN = "/api/v1/admin/blog"
PUBLIC = "/api/v1/public/blog"
BODY = " ".join(["Cobrar aluno sem desgastar a relação depende de combinado prévio."] * 12)


class _Base(unittest.TestCase):
    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.super_id = seed_user(s, None, role=UserRole.SUPERADMIN, email="super@plataforma.com").id
        self.h = superadmin_auth_headers(self.super_id)
        # Nunca pingar o IndexNow de verdade em teste.
        p = patch("app.services.site_blog.ping_indexnow_platform")
        self.ping = p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        teardown_client(self.engine)

    def create(self, **kw):
        payload = {"title": "Como cobrar aluno atrasado sem estragar a relação", "body_md": BODY, **kw}
        r = self.client.post(f"{ADMIN}/", json=payload, headers=self.h)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def publish(self, post_id):
        return self.client.post(f"{ADMIN}/{post_id}/publish", headers=self.h)


class TestAcesso(_Base):
    def test_sem_token_da_401(self):
        self.assertEqual(self.client.get(f"{ADMIN}/").status_code, 401)
        self.assertEqual(self.client.post(f"{ADMIN}/", json={"title": "Qualquer título"}).status_code, 401)

    def test_token_de_escola_nao_entra(self):
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            owner_id = seed_user(s, tenant.id, with_availability=False).id
            tenant_id = tenant.id
        # Só o Bearer (sem X-Tenant-Subdomain): o painel admin não roda em subdomínio de escola.
        h = {"Authorization": auth_headers(owner_id, tenant_id)["Authorization"]}
        post = self.create()
        for method, path in [
            ("get", f"{ADMIN}/"),
            ("get", f"{ADMIN}/{post['id']}"),
            ("patch", f"{ADMIN}/{post['id']}"),
            ("delete", f"{ADMIN}/{post['id']}"),
            ("post", f"{ADMIN}/{post['id']}/publish"),
        ]:
            kwargs = {"json": {"title": "Invasão"}} if method == "patch" else {}
            r = getattr(self.client, method)(path, headers=h, **kwargs)
            self.assertIn(r.status_code, (401, 403), f"{method} {path} → {r.status_code}")
        # nada mudou
        r = self.client.get(f"{ADMIN}/{post['id']}", headers=self.h)
        self.assertEqual(r.json()["status"], "draft")


class TestCrudEPublicacao(_Base):
    def test_cria_rascunho_com_autor_padrao(self):
        post = self.create()
        self.assertEqual(post["slug"], "como-cobrar-aluno-atrasado-sem-estragar-a-relacao")
        self.assertEqual(post["status"], "draft")
        self.assertEqual(post["author_name"], "Equipe Bazarof")
        self.assertIsNone(post["public_url"])

    def test_rascunho_nao_aparece_no_publico(self):
        post = self.create()
        self.assertEqual(self.client.get(f"{PUBLIC}/").json(), [])
        self.assertEqual(self.client.get(f"{PUBLIC}/{post['slug']}").status_code, 404)

    def test_publicar_deixa_visivel_e_pinga_indexnow(self):
        post = self.create(author_name="Dennis George Viera", excerpt="Resumo.",
                           faq=[{"q": "Posso cobrar juros?", "a": "Sim, 1% ao mês é o padrão."}])
        r = self.publish(post["id"])
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["public_url"], f"https://bazarof.com.br/blog/{post['slug']}")
        self.ping.assert_called_once()

        lst = self.client.get(f"{PUBLIC}/").json()
        self.assertEqual([p["slug"] for p in lst], [post["slug"]])
        self.assertEqual(lst[0]["author_name"], "Dennis George Viera")
        self.assertIsNone(lst[0]["body_md"])
        self.assertTrue(lst[0]["published_at"].endswith("Z"))

        full = self.client.get(f"{PUBLIC}/", params={"include_body": "true"}).json()
        self.assertEqual(full[0]["body_md"], BODY)

        d = self.client.get(f"{PUBLIC}/{post['slug']}")
        self.assertEqual(d.status_code, 200)
        data = d.json()
        self.assertIn("<p>", data["html"])
        self.assertEqual(data["faq"], [{"q": "Posso cobrar juros?", "a": "Sim, 1% ao mês é o padrão."}])
        self.assertGreater(data["word_count"], 50)

    def test_slug_travado_depois_de_publicar(self):
        post = self.create()
        r = self.client.patch(f"{ADMIN}/{post['id']}", headers=self.h, json={"slug": "antes-de-publicar"})
        self.assertEqual(r.json()["slug"], "antes-de-publicar")
        self.publish(post["id"])
        r = self.client.patch(f"{ADMIN}/{post['id']}", headers=self.h, json={"slug": "outro-endereco"})
        self.assertEqual(r.status_code, 409)
        # despublicar não destrava
        self.client.post(f"{ADMIN}/{post['id']}/unpublish", headers=self.h)
        r = self.client.patch(f"{ADMIN}/{post['id']}", headers=self.h, json={"slug": "outro-endereco"})
        self.assertEqual(r.status_code, 409)

    def test_editar_publicado_marca_atualizacao(self):
        post = self.create()
        self.publish(post["id"])
        self.ping.reset_mock()
        r = self.client.patch(f"{ADMIN}/{post['id']}", headers=self.h, json={"focus_keyword": "cobrança"})
        self.assertIsNone(r.json()["content_updated_at"])
        self.ping.assert_not_called()
        r = self.client.patch(f"{ADMIN}/{post['id']}", headers=self.h, json={"author_name": "Ron Williams Viera"})
        self.assertIsNotNone(r.json()["content_updated_at"])
        self.ping.assert_called_once()
        pub = self.client.get(f"{PUBLIC}/{post['slug']}").json()
        self.assertEqual(pub["content_updated_at"], r.json()["content_updated_at"])

    def test_despublicar_tira_do_publico(self):
        post = self.create()
        self.publish(post["id"])
        self.client.post(f"{ADMIN}/{post['id']}/unpublish", headers=self.h)
        self.assertEqual(self.client.get(f"{PUBLIC}/{post['slug']}").status_code, 404)
        self.assertEqual(self.client.get(f"{PUBLIC}/").json(), [])

    def test_publicar_exige_texto_minimo(self):
        post = self.create(body_md="curto demais")
        self.assertEqual(self.publish(post["id"]).status_code, 422)

    def test_excluir(self):
        post = self.create()
        self.assertEqual(self.client.delete(f"{ADMIN}/{post['id']}", headers=self.h).status_code, 204)
        self.assertEqual(self.client.get(f"{ADMIN}/{post['id']}", headers=self.h).status_code, 404)

    def test_preview_renderiza_rascunho(self):
        post = self.create(body_md="## Seção\n\nTexto <script>alert(1)</script>")
        r = self.client.get(f"{ADMIN}/{post['id']}/preview", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertIn('<h2 id="secao">Seção</h2>', r.json()["html"])
        self.assertNotIn("<script>", r.json()["html"])

    def test_chave_indexnow_publica(self):
        r = self.client.get(f"{PUBLIC}/indexnow-key")
        self.assertEqual(r.status_code, 200)
        self.assertRegex(r.text, r"^[0-9a-f]{32}$")
        from app.services import site_blog
        self.assertNotEqual(r.text, site_blog.indexnow_key(1))


class TestImportacaoMarkdown(unittest.TestCase):
    def test_importa_publicado_com_data_original_e_e_idempotente(self):
        from scripts.import_platform_blog_md import import_dir

        engine = _make_engine()
        with tempfile.TemporaryDirectory() as d:
            Path(d, "meu-artigo.md").write_text(
                "---\ntitle: Meu artigo\ndescription: Resumo do artigo\ndate: 2026-09-01\n"
                "author: Dennis George Viera\ntags: cobrança, contrato\ndraft: false\n---\n\n"
                "Corpo do artigo.\n", encoding="utf-8")
            with Session(engine) as s:
                self.assertEqual(import_dir(s, Path(d))["created"], ["meu-artigo"])
            with Session(engine) as s:
                self.assertEqual(import_dir(s, Path(d))["skipped"], ["meu-artigo"])
                post = s.exec(select(PlatformPost)).one()
        self.assertEqual(post.status, PostStatus.PUBLISHED)
        self.assertEqual(post.published_at.date().isoformat(), "2026-09-01")
        self.assertEqual(post.author_name, "Dennis George Viera")
        self.assertEqual(post.excerpt, "Resumo do artigo")
        self.assertEqual(post.body_md, "Corpo do artigo.\n")
        self.assertEqual(post.category, "Cobrança")


if __name__ == "__main__":
    unittest.main()
