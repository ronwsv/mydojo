import { SITE_NAME, SITE_URL } from '$lib/seo/constants';
import { BLOG_CACHE_CONTROL, listPublishedPosts } from '$lib/server/platform-blog';

// RSS 2.0 dos artigos publicados em /admin/blog. Dinâmico (sem rebuild).
export const prerender = false;

const esc = (s: string) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

const rfc822 = (iso: string) => new Date(iso).toUTCString();

export async function GET({ fetch }) {
  const posts = await listPublishedPosts(fetch);
  const items = posts.slice(0, 30).map((p) => {
    const url = `${SITE_URL}/blog/${p.slug}`;
    return `    <item>
      <title>${esc(p.title)}</title>
      <link>${url}</link>
      <guid isPermaLink="true">${url}</guid>
      <pubDate>${rfc822(p.published_at)}</pubDate>
      <dc:creator>${esc(p.author_name)}</dc:creator>${p.category ? `
      <category>${esc(p.category)}</category>` : ''}
      <description>${esc(p.excerpt ?? '')}</description>
    </item>`;
  });
  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/elements/1.1/">
  <channel>
    <title>Blog do ${esc(SITE_NAME)}</title>
    <link>${SITE_URL}/blog</link>
    <atom:link href="${SITE_URL}/blog/feed.xml" rel="self" type="application/rss+xml"/>
    <description>Textos práticos sobre a parte administrativa de dar aula de idiomas: cobrança, contratos, agenda e previsibilidade.</description>
    <language>pt-BR</language>${posts.length ? `
    <lastBuildDate>${rfc822(posts[0].content_updated_at ?? posts[0].published_at)}</lastBuildDate>` : ''}
${items.join('\n')}
  </channel>
</rss>
`;
  return new Response(xml, {
    headers: {
      'Content-Type': 'application/rss+xml; charset=utf-8',
      'Cache-Control': BLOG_CACHE_CONTROL,
    },
  });
}
