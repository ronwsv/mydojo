import { error } from '@sveltejs/kit';
import { founderBySlug, postAuthors } from '$lib/seo/constants';
import { BLOG_CACHE_CONTROL, listPublishedPosts, type BlogPostSummary } from '$lib/server/platform-blog';

// Dinâmico: a lista de artigos do autor vem do banco (editado em /admin/blog).
export const prerender = false;

export async function load({ fetch, params, setHeaders }) {
  const founder = founderBySlug(params.slug);
  if (!founder) throw error(404, 'Autor não encontrado');

  // Backend fora do ar não derruba a página: sai só com a biografia.
  const all = await listPublishedPosts(fetch).catch(() => [] as BlogPostSummary[]);
  const posts = all.filter((p) => postAuthors(p.author_name).includes(founder.name));

  setHeaders({ 'cache-control': BLOG_CACHE_CONTROL });
  return { founder, posts };
}
