"""
Testes de integração — artigos do site.

  CRUD autenticado:  /api/v1/site/posts/...
  Páginas públicas:  /artigos/, /artigos/{slug}, /artigos/feed.xml,
                     /artigos/indexnow-key.txt, /sitemap.xml

Roda com:
  docker exec bizcore_backend python -m unittest tests.integration.test_site_posts_integration -v
"""

import unittest
from unittest.mock import patch

from sqlmodel import Session, select

from app.models.site import SiteContent
from app.models.tenant import SubscriptionStatus, Tenant
from app.models.user import UserRole
from tests.integration.conftest_helpers import (
    _make_engine,
    auth_headers,
    make_client,
    patch_tenant,
    seed_tenant,
    seed_user,
    teardown_client,
)

SITE = "https://escola.exemplo.com.br"


def _detached_tenant(tenant: Tenant) -> Tenant:
    """Cópia solta da sessão (o seed expira o objeto no commit seguinte)."""
    return Tenant(id=tenant.id, name=tenant.name, subdomain=tenant.subdomain,
                  contact_email=tenant.contact_email, is_active=True,
                  subscription_status=SubscriptionStatus.ACTIVE)
HOST = {"host": "escola.exemplo.com.br"}
BODY = " ".join(["Comunicação executiva exige clareza, estrutura e presença."] * 12)


class _Base(unittest.TestCase):
    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            self.tenant = _detached_tenant(seed_tenant(s))
            self.owner_id = seed_user(s, self.tenant.id, with_availability=False).id
        patch_tenant(self, self.tenant)
        self.h = auth_headers(self.owner_id, self.tenant.id)
        # Nunca pingar o IndexNow de verdade em teste.
        p = patch("app.services.site_blog.ping_indexnow")
        self.ping = p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        teardown_client(self.engine)

    def set_site_url(self, url=SITE):
        with Session(self.engine) as s:
            s.add(SiteContent(tenant_id=self.tenant.id, public_site_url=url))
            s.commit()

    def create(self, **kw):
        payload = {"title": "Oratória para executivos: o guia", "body_md": BODY, **kw}
        r = self.client.post("/api/v1/site/posts/", json=payload, headers=self.h)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def publish(self, post_id):
        return self.client.post(f"/api/v1/site/posts/{post_id}/publish", headers=self.h)


class TestCrud(_Base):
    def test_cria_rascunho_com_slug_do_titulo(self):
        post = self.create()
        self.assertEqual(post["slug"], "oratoria-para-executivos-o-guia")
        self.assertEqual(post["status"], "draft")
        self.assertIsNone(post["public_url"])
        self.assertGreater(post["word_count"], 50)

    def test_slug_duplicado_ganha_sufixo(self):
        self.create()
        self.assertEqual(self.create()["slug"], "oratoria-para-executivos-o-guia-2")

    def test_slug_invalido_e_url_de_capa_http_sao_rejeitados(self):
        r = self.client.post("/api/v1/site/posts/", headers=self.h,
                             json={"title": "Título ok", "slug": "Com Espaço"})
        self.assertEqual(r.status_code, 422)
        r = self.client.post("/api/v1/site/posts/", headers=self.h,
                             json={"title": "Título ok", "cover_image_url": "javascript:alert(1)"})
        self.assertEqual(r.status_code, 422)

    def test_faq_ida_e_volta(self):
        post = self.create(faq=[{"q": "Quanto tempo leva?", "a": "Depende do objetivo."}])
        r = self.client.get(f"/api/v1/site/posts/{post['id']}", headers=self.h)
        self.assertEqual(r.json()["faq"], [{"q": "Quanto tempo leva?", "a": "Depende do objetivo."}])

    def test_teacher_nao_acessa(self):
        with Session(self.engine) as s:
            teacher_id = seed_user(s, self.tenant.id, role=UserRole.TEACHER,
                                   email="prof@escola-teste.com", with_availability=False).id
        r = self.client.get("/api/v1/site/posts/", headers=auth_headers(teacher_id, self.tenant.id, "teacher"))
        self.assertEqual(r.status_code, 403)

    def test_outra_escola_nao_ve_o_artigo(self):
        post = self.create()
        with Session(self.engine) as s:
            other = _detached_tenant(seed_tenant(s, subdomain="outra-escola"))
            other_owner_id = seed_user(s, other.id, email="dono@outra.com", with_availability=False).id
        patch_tenant(self, other)
        h = auth_headers(other_owner_id, other.id, subdomain="outra-escola")
        self.assertEqual(self.client.get(f"/api/v1/site/posts/{post['id']}", headers=h).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/v1/site/posts/{post['id']}", headers=h).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/site/posts/", headers=h).json(), [])


class TestPublicacao(_Base):
    def test_publicar_exige_url_publica(self):
        post = self.create()
        self.assertEqual(self.publish(post["id"]).status_code, 409)

    def test_publicar_exige_texto_minimo(self):
        self.set_site_url()
        post = self.create(body_md="curto demais")
        self.assertEqual(self.publish(post["id"]).status_code, 422)

    def test_publica_pinga_indexnow_e_trava_slug(self):
        self.set_site_url()
        post = self.create()
        r = self.publish(post["id"])
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["status"], "published")
        self.assertEqual(data["public_url"], f"{SITE}/artigos/{post['slug']}")
        self.ping.assert_called_once()

        r = self.client.patch(f"/api/v1/site/posts/{post['id']}", headers=self.h, json={"slug": "outro-endereco"})
        self.assertEqual(r.status_code, 409)

    def test_editar_publicado_marca_atualizacao(self):
        self.set_site_url()
        post = self.create()
        self.publish(post["id"])
        r = self.client.patch(f"/api/v1/site/posts/{post['id']}", headers=self.h, json={"excerpt": "Novo resumo"})
        self.assertIsNotNone(r.json()["content_updated_at"])
        # editar só a palavra-chave (não é conteúdo visível) não conta como atualização
        post2 = self.create(title="Outro artigo publicado")
        self.publish(post2["id"])
        r = self.client.patch(f"/api/v1/site/posts/{post2['id']}", headers=self.h, json={"focus_keyword": "x"})
        self.assertIsNone(r.json()["content_updated_at"])

    def test_preview_de_rascunho_tem_noindex(self):
        self.set_site_url()
        post = self.create()
        r = self.client.get(f"/api/v1/site/posts/{post['id']}/preview", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertIn('content="noindex, nofollow"', r.text)
        self.assertIn("rascunho", r.text)


class TestPaginasPublicas(_Base):
    def setUp(self):
        super().setUp()
        self.set_site_url()

    def test_artigo_publicado_renderiza_com_seo(self):
        post = self.create(excerpt="Resumo do artigo.", faq=[{"q": "Pergunta?", "a": "Resposta."}])
        self.publish(post["id"])
        r = self.client.get(f"/artigos/{post['slug']}", headers=HOST)
        self.assertEqual(r.status_code, 200)
        html = r.text
        self.assertIn(f'<link rel="canonical" href="{SITE}/artigos/{post["slug"]}">', html)
        self.assertIn('"@type": "BlogPosting"', html)
        self.assertIn('"@type": "FAQPage"', html)
        self.assertIn("<h1>Oratória para executivos: o guia</h1>", html)
        self.assertEqual(r.headers["cache-control"], "public, max-age=300")

    def test_rascunho_nao_e_publico(self):
        post = self.create()
        r = self.client.get(f"/artigos/{post['slug']}", headers=HOST)
        self.assertEqual(r.status_code, 404)
        self.assertIn("noindex", r.text)

    def test_despublicar_tira_do_ar(self):
        post = self.create()
        self.publish(post["id"])
        self.client.post(f"/api/v1/site/posts/{post['id']}/unpublish", headers=self.h)
        self.assertEqual(self.client.get(f"/artigos/{post['slug']}", headers=HOST).status_code, 404)

    def test_titulo_com_html_e_escapado(self):
        post = self.create(title='<img src=x onerror="alert(1)"> Título')
        self.publish(post["id"])
        html = self.client.get(f"/artigos/{post['slug']}", headers=HOST).text
        self.assertNotIn('<img src=x onerror="alert(1)">', html)
        self.assertIn("&lt;img src=x", html)

    def test_outro_host_redireciona_para_url_publica(self):
        r = self.client.get("/artigos/", headers={"host": "api.bazarof.com.br"}, follow_redirects=False)
        self.assertEqual(r.status_code, 301)
        self.assertEqual(r.headers["location"], f"{SITE}/artigos/")

    def test_sem_barra_redireciona(self):
        r = self.client.get("/artigos", headers=HOST, follow_redirects=False)
        self.assertEqual(r.status_code, 301)
        self.assertEqual(r.headers["location"], f"{SITE}/artigos/")

    def test_indice_sitemap_feed_e_chave(self):
        post = self.create()
        self.publish(post["id"])
        self.create(title="Rascunho que não aparece")

        idx = self.client.get("/artigos/", headers=HOST).text
        self.assertIn(post["title"].split(":")[0], idx)
        self.assertNotIn("Rascunho que não aparece", idx)

        sm = self.client.get("/sitemap.xml", headers=HOST)
        self.assertEqual(sm.headers["content-type"], "application/xml; charset=utf-8")
        self.assertIn(f"<loc>{SITE}/artigos/{post['slug']}</loc>", sm.text)
        self.assertNotIn("rascunho-que-nao-aparece", sm.text)

        feed = self.client.get("/artigos/feed.xml", headers=HOST)
        self.assertIn("application/rss+xml", feed.headers["content-type"])
        self.assertIn(f"{SITE}/artigos/{post['slug']}", feed.text)

        key = self.client.get("/artigos/indexnow-key.txt", headers=HOST)
        self.assertRegex(key.text, r"^[0-9a-f]{32}$")

    def test_slug_com_lixo_da_404_sem_erro(self):
        r = self.client.get("/artigos/..%2F..%2Fetc", headers=HOST)
        self.assertEqual(r.status_code, 404)

    def test_escola_sem_url_publica_nao_expoe_nada(self):
        with Session(self.engine) as s:
            content = s.exec(select(SiteContent).where(SiteContent.tenant_id == self.tenant.id)).one()
            content.public_site_url = None
            s.add(content)
            s.commit()
        self.assertEqual(self.client.get("/artigos/", headers=HOST).status_code, 404)
        self.assertEqual(self.client.get("/sitemap.xml", headers=HOST).status_code, 404)


class TestTenantPublicSiteUrl(_Base):
    def test_flag_acompanha_url_publica(self):
        self.assertIsNone(self.client.get("/api/v1/tenants/me", headers=self.h).json()["public_site_url"])
        self.set_site_url(SITE + "/")
        self.assertEqual(self.client.get("/api/v1/tenants/me", headers=self.h).json()["public_site_url"], SITE)
        r = self.client.patch("/api/v1/tenants/me", headers=self.h, json={"phone": "11999999999"})
        self.assertEqual(r.json()["public_site_url"], SITE)


if __name__ == "__main__":
    unittest.main()
