"""
Testes do app.services.site_blog — slug, Markdown seguro, JSON-LD, sitemap/RSS.

Roda com: docker exec bizcore_backend python -m unittest tests.test_site_blog -v
"""

import json
import unittest
from datetime import datetime
from types import SimpleNamespace

from app.services import site_blog


class TestSlugify(unittest.TestCase):
    def test_remove_acentos_e_pontuacao(self):
        self.assertEqual(
            site_blog.slugify("Oratória no Tribunal: o que os ministros percebem?"),
            "oratoria-no-tribunal-o-que-os-ministros-percebem",
        )

    def test_corta_em_palavra_inteira(self):
        slug = site_blog.slugify("palavra " * 40, max_len=30)
        self.assertLessEqual(len(slug), 30)
        self.assertFalse(slug.endswith("-"))
        self.assertTrue(slug.endswith("palavra"))

    def test_texto_sem_letras_vira_artigo(self):
        self.assertEqual(site_blog.slugify("!!!"), "artigo")


class TestRenderMarkdown(unittest.TestCase):
    def test_remove_script_e_handlers(self):
        html = site_blog.render_markdown(
            'Oi <script>alert(1)</script>\n\n<img src="https://x/a.png" onerror="alert(1)">'
        )
        self.assertNotIn("<script", html)
        self.assertNotIn("onerror", html)
        self.assertNotIn("alert(1)</script", html)

    def test_bloqueia_javascript_href(self):
        html = site_blog.render_markdown("[clique](javascript:alert(1))")
        self.assertNotIn("javascript:", html)

    def test_remove_iframe_e_style(self):
        html = site_blog.render_markdown('<iframe src="https://evil"></iframe><p style="color:red">x</p>')
        self.assertNotIn("<iframe", html)
        self.assertNotIn("style=", html)

    def test_h1_do_corpo_vira_h2_com_id(self):
        html = site_blog.render_markdown("# Comunicação sob pressão\n\ntexto")
        self.assertNotIn("<h1", html)
        self.assertIn('<h2 id="comunicacao-sob-pressao">', html)

    def test_imagem_lazy_e_link_noopener(self):
        html = site_blog.render_markdown("![alt](https://x/a.png) [site](https://exemplo.com)")
        self.assertIn('loading="lazy"', html)
        self.assertIn('rel="noopener"', html)

    def test_tabela_e_lista(self):
        html = site_blog.render_markdown("| a | b |\n|---|---|\n| 1 | 2 |\n\n- um\n- dois")
        self.assertIn("<table>", html)
        self.assertIn("<li>dois</li>", html)


class TestContagem(unittest.TestCase):
    def test_ignora_urls_de_links_e_imagens(self):
        md = "Uma frase curta [link](https://muito.longo/caminho/com/varias/partes) ![img](https://x/y.png)"
        self.assertEqual(site_blog.word_count(md), 4)

    def test_minutos_de_leitura(self):
        self.assertEqual(site_blog.reading_minutes(""), 0)
        self.assertEqual(site_blog.reading_minutes("palavra " * 10), 1)
        self.assertEqual(site_blog.reading_minutes("palavra " * 401), 3)


class TestJsonLd(unittest.TestCase):
    def test_escapa_fechamento_de_script(self):
        out = site_blog.jsonld({"headline": "</script><script>alert(1)</script>"})
        self.assertNotIn("</script>", out)
        self.assertEqual(json.loads(out)["headline"], "</script><script>alert(1)</script>")

    def test_post_jsonld_liga_autor_e_publisher_por_id(self):
        theme = dict(site_blog._THEME_DEFAULTS, site_name="E2L", org_id="/#org", author_id="/#dennis")
        post = SimpleNamespace(
            title="Título", excerpt="Resumo", category="Executivos", focus_keyword="oratória",
            published_at=datetime(2026, 10, 15, 12), content_updated_at=None,
        )
        faq = [SimpleNamespace(q="Pergunta?", a="Resposta.")]
        graph = site_blog.post_jsonld(
            site_url="https://site.com", theme=theme, post=post, faq=faq, author_name="Dennis",
            url="https://site.com/artigos/titulo", image=None, words=500,
        )
        article = graph[0]
        self.assertEqual(article["author"]["@id"], "https://site.com/#dennis")
        self.assertEqual(article["publisher"]["@id"], "https://site.com/#org")
        self.assertEqual(article["dateModified"], "2026-10-15T12:00:00Z")
        self.assertEqual([g["@type"] for g in graph], ["BlogPosting", "BreadcrumbList", "FAQPage"])


class TestSitemapRss(unittest.TestCase):
    def _post(self, slug, title="T & <b>"):
        return SimpleNamespace(slug=slug, title=title, excerpt="E & F",
                               published_at=datetime(2026, 10, 1), content_updated_at=datetime(2026, 10, 5))

    def test_sitemap(self):
        theme = dict(site_blog._THEME_DEFAULTS, site_name="X")
        xml = site_blog.build_sitemap("https://site.com", theme, [self._post("a")])
        self.assertIn("<loc>https://site.com/</loc>", xml)
        self.assertIn("<loc>https://site.com/artigos/a</loc><lastmod>2026-10-05</lastmod>", xml)
        self.assertIn("<loc>https://site.com/artigos/</loc>", xml)

    def test_sitemap_sem_artigos_nao_lista_indice(self):
        theme = dict(site_blog._THEME_DEFAULTS, site_name="X")
        xml = site_blog.build_sitemap("https://site.com", theme, [])
        self.assertNotIn("/artigos/", xml)

    def test_rss_escapa_xml(self):
        theme = dict(site_blog._THEME_DEFAULTS, site_name="X")
        xml = site_blog.build_rss("https://site.com", theme, [self._post("a")])
        self.assertIn("<title>T &amp; &lt;b&gt;</title>", xml)
        self.assertNotIn("<b>", xml)


class TestIndexNowKey(unittest.TestCase):
    def test_chave_estavel_e_distinta_por_escola(self):
        self.assertEqual(site_blog.indexnow_key(2), site_blog.indexnow_key(2))
        self.assertNotEqual(site_blog.indexnow_key(2), site_blog.indexnow_key(3))
        self.assertRegex(site_blog.indexnow_key(2), r"^[0-9a-f]{32}$")


if __name__ == "__main__":
    unittest.main()
