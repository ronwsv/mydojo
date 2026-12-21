import type { Handle, HandleServerError } from '@sveltejs/kit';
import { env } from '$env/dynamic/private';

// ---------------------------------------------------------------------------
// Soft 404 do site da escola (/[subdomain])
//
// Qualquer caminho de um nível (/qualquer-coisa) casa com a rota [subdomain],
// que tem `ssr = false`: o servidor devolve só a casca do SPA com status 200,
// e o "Site não encontrado" aparece depois, no navegador. Para o Google isso é
// um soft 404 — página vazia com 200.
//
// Aqui o servidor pergunta à API se a escola tem site público; se a resposta
// for 404, a mesma casca sai com status 404. Nada muda para quem abre no
// navegador (o SPA continua renderizando, inclusive o preview de rascunho do
// dono, que usa o token do localStorage). Só a rota raiz do site: o portal do
// aluno (/[subdomain]/portal/...) não é indexado e não passa por aqui.
//
// Cache em memória de 5 min: o SSR sai todo do mesmo IP e o backend limita por
// IP — um scanner batendo em /wp-admin, /.env... não pode gastar o rate limit.
// ---------------------------------------------------------------------------
const SITE_CACHE_TTL_MS = 5 * 60 * 1000;
const SITE_CACHE_MAX = 500;
const siteExistsCache = new Map<string, { exists: boolean; at: number }>();

async function schoolSiteExists(subdomain: string): Promise<boolean | null> {
  const key = subdomain.toLowerCase();
  const hit = siteExistsCache.get(key);
  if (hit && Date.now() - hit.at < SITE_CACHE_TTL_MS) return hit.exists;

  const base = (env.API_INTERNAL_URL || import.meta.env.VITE_API_BASE_URL || 'http://backend:8000').replace(/\/$/, '');
  try {
    const res = await fetch(`${base}/api/v1/site/public`, {
      headers: { 'X-Tenant-Subdomain': subdomain },
      signal: AbortSignal.timeout(3000),
    });
    // Só 200 e 404 são respostas definitivas; erro/rate limit não muda o status.
    if (res.status !== 200 && res.status !== 404) return null;
    const exists = res.status === 200;
    if (siteExistsCache.size >= SITE_CACHE_MAX) siteExistsCache.clear();
    siteExistsCache.set(key, { exists, at: Date.now() });
    return exists;
  } catch {
    return null;
  }
}

export const handle: Handle = async ({ event, resolve }) => {
  const response = await resolve(event);

  if (event.route.id === '/[subdomain]' && event.request.method === 'GET' && response.status === 200) {
    const exists = await schoolSiteExists(event.params.subdomain ?? '');
    if (exists === false) {
      const headers = new Headers(response.headers);
      headers.set('X-Robots-Tag', 'noindex');
      return new Response(response.body, { status: 404, headers });
    }
  }

  return response;
};

// Erro inesperado no SSR. Loga com código + rota no stdout do container (`docker logs`),
// onde antes só aparecia a stack sem contexto, e devolve o código para +error.svelte.
export const handleError: HandleServerError = ({ error, event, status }) => {
  // 404 de rota inexistente (scanner, favicon…) é ruído, não erro.
  if (status === 404) return { message: 'Página não encontrada.' };
  const errorId = Math.random().toString(36).slice(2, 10);
  console.error(`[${errorId}] ${status} em ${event.request.method} ${event.url.pathname}`, error);
  return { message: 'Algo deu errado do nosso lado.', errorId };
};
