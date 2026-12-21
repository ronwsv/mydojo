import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [sveltekit()],
  server: {
    port: 5173,
    // Hosts permitidos no dev server (Vite bloqueia por DNS rebinding por padrão).
    // Inclui o domínio público + IP do servidor pra dev e produção (atrás do Caddy).
    allowedHosts: [
      'mydojo.com.br',
      'www.mydojo.com.br',
      '.mydojo.com.br',           // wildcard → subdomínios futuros (escola1, escola2...)
      'localhost',
      '127.0.0.1',
      '187.127.251.125',
    ],
    proxy: {
      // Proxy de requisições da API para o backend durante desenvolvimento
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
});
