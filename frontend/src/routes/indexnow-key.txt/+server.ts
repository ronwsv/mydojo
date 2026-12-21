import { getIndexNowKey } from '$lib/server/platform-blog';

// Arquivo de verificação do IndexNow (https://www.indexnow.org/documentation):
// o backend avisa o Bing ao publicar/editar artigos do blog com
// keyLocation=https://bazarof.com.br/indexnow-key.txt, e o Bing confere que
// este arquivo devolve a mesma chave. Na raiz do host, cobre qualquer URL do site.
// A chave é um HMAC derivado no backend — não expõe o SECRET_KEY.
export const prerender = false;

export async function GET({ fetch }) {
  const key = await getIndexNowKey(fetch);
  return new Response(key, {
    headers: {
      'Content-Type': 'text/plain; charset=utf-8',
      'Cache-Control': 'public, max-age=86400',
    },
  });
}
