// HTML estático como as páginas públicas. Os cabeçalhos que liberam o iframe
// (sem X-Frame-Options, frame-ancestors *) e o noindex vêm do Caddy, só para /embed/*.
export const prerender = true;
