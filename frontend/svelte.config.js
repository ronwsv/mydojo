// adapter-node: servidor próprio (Caddy + Node). Gera build/index.js para `node build/`.
// adapter-auto não detecta runtime fora de Vercel/Netlify/Cloudflare.
import adapter from '@sveltejs/adapter-node';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';

/** @type {import('@sveltejs/kit').Config} */
const config = {
  preprocess: vitePreprocess(),

  kit: {
    adapter: adapter(),
    alias: {
      $lib: './src/lib',
    },
    // CSP é controlado pelo Caddy (snippet `security_headers_frontend`).
    // Não usamos `kit.csp` porque o modo `hash` não funciona com prerender
    // (gera meta-tag só em respostas SSR puras), e as páginas públicas são
    // todas prerendered. Manter aqui só leva à divergência.
  },
};

export default config;
