import { BLOG_CACHE_CONTROL, listPublishedPosts } from '$lib/server/platform-blog';

// O grupo (public) é prerenderizado; o blog não: os artigos vêm do banco
// (editados em /admin/blog) e precisam aparecer sem rebuild.
export const prerender = false;

export async function load({ fetch, setHeaders }) {
  const posts = await listPublishedPosts(fetch);
  setHeaders({ 'cache-control': BLOG_CACHE_CONTROL });
  return { posts };
}
