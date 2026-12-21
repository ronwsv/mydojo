// Landing pública prerendered no build — HTML estático servido pelo Caddy
// com máxima velocidade e crawlabilidade. Não há dados de runtime/sessão
// necessários no SSR (o `isAuthenticated` store só importa no client).
export const prerender = true;
