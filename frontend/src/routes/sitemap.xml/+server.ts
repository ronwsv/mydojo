import { FOUNDERS, SITE_URL } from '$lib/seo/constants';
import { lastModified, listPublishedPosts, type BlogPostSummary } from '$lib/server/platform-blog';

// Dinâmico (não prerender): artigos publicados em /admin/blog entram no
// sitemap sem rebuild.
export const prerender = false;

// URLs públicas indexáveis. Auto_cadastro fica de fora — é fluxo de signup,
// não conteúdo. Subdomínios de tenant (`/[subdomain]/*`) ficam para uma
// fase futura de sitemap dinâmico por tenant.
const PUBLIC_ROUTES: Array<{ path: string; priority: number; changefreq: string }> = [
  { path: '/',             priority: 1.0, changefreq: 'weekly' },
  { path: '/precos',       priority: 0.9, changefreq: 'monthly' },
  { path: '/sobre',        priority: 0.7, changefreq: 'monthly' },
  { path: '/faq',          priority: 0.8, changefreq: 'monthly' },
  { path: '/blog',         priority: 0.8, changefreq: 'weekly' },
  { path: '/ferramentas',  priority: 0.8, changefreq: 'monthly' },
  { path: '/ferramentas/calculadora-preco-aula', priority: 0.8, changefreq: 'monthly' },
  { path: '/ferramentas/gerador-politica-cancelamento', priority: 0.8, changefreq: 'monthly' },
  { path: '/ajuda/asaas-chave-api', priority: 0.6, changefreq: 'monthly' },
  { path: '/termos',       priority: 0.3, changefreq: 'yearly' },
  { path: '/privacidade',  priority: 0.3, changefreq: 'yearly' },
];

// BUILD_DATE: opcionalmente injetada pelo build (ex: `BUILD_DATE=2026-06-09 npm run build`).
// Fallback para hoje — `lastmod` honesto evita penalização do Google.
const LAST_MOD = (typeof process !== 'undefined' && process.env?.BUILD_DATE)
  ? process.env.BUILD_DATE
  : new Date().toISOString().slice(0, 10);

function buildSitemapXml(posts: BlogPostSummary[]): string {
  const entries = PUBLIC_ROUTES.map((route) => `
  <url>
    <loc>${SITE_URL}${route.path}</loc>
    <lastmod>${LAST_MOD}</lastmod>
    <changefreq>${route.changefreq}</changefreq>
    <priority>${route.priority.toFixed(1)}</priority>
  </url>`).join('');

  // Artigos do blog (publicados no painel /admin/blog). `lastmod` usa a
  // última edição de conteúdo (ou a publicação), não a data do deploy: é a
  // informação honesta e evita sinalizar ao Google que tudo mudou.
  const postEntries = posts.map((post) => `
  <url>
    <loc>${SITE_URL}/blog/${post.slug}</loc>
    <lastmod>${lastModified(post).slice(0, 10)}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>`).join('');

  // Páginas de autor (/autor/[slug]): mudam quando sai artigo novo.
  const newestPost = posts.length ? lastModified(posts[0]).slice(0, 10) : LAST_MOD;
  const authorEntries = FOUNDERS.map((f) => `
  <url>
    <loc>${SITE_URL}/autor/${f.slug}</loc>
    <lastmod>${newestPost}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.5</priority>
  </url>`).join('');

  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${entries}${postEntries}${authorEntries}
</urlset>
`;
}

export async function GET({ fetch }) {
  // Backend fora do ar não derruba o sitemap: sai só com as páginas fixas.
  const posts = await listPublishedPosts(fetch).catch(() => [] as BlogPostSummary[]);
  return new Response(buildSitemapXml(posts), {
    headers: {
      'Content-Type': 'application/xml; charset=utf-8',
      'Cache-Control': 'public, max-age=300',
    },
  });
}
