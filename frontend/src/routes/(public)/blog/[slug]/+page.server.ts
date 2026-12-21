import { BLOG_CACHE_CONTROL, getPublishedPost, listPublishedPosts } from '$lib/server/platform-blog';

// SSR a cada request (com cache): o artigo vem do banco, editado em /admin/blog.
// Slug inexistente ou rascunho → 404.
export const prerender = false;

const RECENT_LIMIT = 5;

export async function load({ fetch, params, setHeaders }) {
  const post = await getPublishedPost(fetch, params.slug);
  // A lista já foi buscada (e está no cache de 60 s) por getPublishedPost:
  // os "últimos artigos" da lateral não geram requisição extra ao backend.
  const recent = (await listPublishedPosts(fetch))
    .filter((p) => p.slug !== post.slug)
    .slice(0, RECENT_LIMIT);
  setHeaders({ 'cache-control': BLOG_CACHE_CONTROL });
  return { post, recent };
}
