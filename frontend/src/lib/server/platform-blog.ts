/**
 * Leitura do blog da plataforma (bazarof.com.br/blog) no SERVIDOR do SvelteKit.
 *
 * Os artigos são escritos no painel super-admin (/admin/blog) e ficam no banco;
 * as páginas /blog, /blog/[slug], /blog/feed.xml, /sitemap.xml, /llms.txt e
 * /llms-full.txt leem de GET /api/v1/public/blog no SSR — o HTML sai pronto
 * para Google e crawlers de IA, que não executam JS.
 *
 * Base da API: `API_INTERNAL_URL` (rede interna do compose, ex. http://backend:8000,
 * sem dar a volta pela internet/Caddy). Sem ela, cai na URL pública do build
 * (VITE_API_BASE_URL) — útil em dev.
 *
 * Cache em memória de 60 s: toda leitura SSR sai do mesmo IP (este container),
 * então sem cache um crawler varrendo o blog gastaria o rate limit por IP do
 * backend (300/min) de todo mundo. Pelo mesmo motivo, slug que não está na
 * lista publicada vira 404 aqui sem consultar o backend. Efeito colateral
 * aceito: publicar/editar leva até 1 minuto para aparecer no site.
 */
import { env } from '$env/dynamic/private';
import { error } from '@sveltejs/kit';

export interface BlogFaqItem {
  q: string;
  a: string;
}

export interface BlogPostSummary {
  slug: string;
  title: string;
  excerpt: string | null;
  category: string | null;
  cover_image_url: string | null;
  cover_image_alt: string | null;
  author_name: string;
  /** ISO UTC com Z. */
  published_at: string;
  content_updated_at: string | null;
  reading_minutes: number;
  /** Só presente com includeBody (llms-full.txt). */
  body_md: string | null;
}

export interface BlogPostDetail extends BlogPostSummary {
  focus_keyword: string | null;
  /** Corpo já renderizado e sanitizado pelo backend (nh3). */
  html: string;
  faq: BlogFaqItem[];
  word_count: number;
}

const TTL_MS = 60_000;
const cache = new Map<string, { at: number; value: unknown }>();

function apiBase(): string {
  const base = env.API_INTERNAL_URL || import.meta.env.VITE_API_BASE_URL || 'http://backend:8000';
  return base.replace(/\/+$/, '');
}

async function getJson<T>(fetchFn: typeof fetch, path: string): Promise<T> {
  const hit = cache.get(path);
  if (hit && Date.now() - hit.at < TTL_MS) return hit.value as T;

  let res: Response;
  try {
    res = await fetchFn(`${apiBase()}${path}`, { headers: { Accept: 'application/json' } });
  } catch (e) {
    // Backend fora: serve o último valor conhecido em vez de derrubar o blog.
    if (hit) return hit.value as T;
    console.error(`[blog] falha ao buscar ${path}`, e);
    throw error(503, 'Blog temporariamente indisponível.');
  }
  if (res.status === 404) throw error(404, 'Artigo não encontrado');
  if (!res.ok) {
    if (hit) return hit.value as T;
    console.error(`[blog] ${path} → HTTP ${res.status}`);
    throw error(503, 'Blog temporariamente indisponível.');
  }
  const value = (await res.json()) as T;
  cache.set(path, { at: Date.now(), value });
  return value;
}

/** Artigos publicados, mais recentes primeiro. */
export function listPublishedPosts(fetchFn: typeof fetch, opts: { includeBody?: boolean } = {}) {
  const path = opts.includeBody ? '/api/v1/public/blog/?include_body=true' : '/api/v1/public/blog/';
  return getJson<BlogPostSummary[]>(fetchFn, path);
}

/** Artigo publicado pelo slug, ou erro 404 do SvelteKit. */
export async function getPublishedPost(fetchFn: typeof fetch, slug: string): Promise<BlogPostDetail> {
  if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug)) throw error(404, 'Artigo não encontrado');
  const posts = await listPublishedPosts(fetchFn);
  if (!posts.some((p) => p.slug === slug)) throw error(404, 'Artigo não encontrado');
  return getJson<BlogPostDetail>(fetchFn, `/api/v1/public/blog/${slug}`);
}

/** Chave IndexNow do site (texto puro). */
export async function getIndexNowKey(fetchFn: typeof fetch): Promise<string> {
  const path = '/api/v1/public/blog/indexnow-key';
  const hit = cache.get(path);
  if (hit) return hit.value as string;
  const res = await fetchFn(`${apiBase()}${path}`);
  if (!res.ok) throw error(503, 'Indisponível.');
  const key = (await res.text()).trim();
  cache.set(path, { at: Date.now(), value: key });
  return key;
}

/** Data de "última modificação" honesta: edição de conteúdo ou publicação. */
export function lastModified(p: Pick<BlogPostSummary, 'published_at' | 'content_updated_at'>): string {
  return p.content_updated_at ?? p.published_at;
}

export const BLOG_CACHE_CONTROL = 'public, max-age=300';
