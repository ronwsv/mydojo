import { SITE_URL } from '$lib/seo/constants';

// Prerendered no build — Caddy serve como static asset.
export const prerender = true;

// Bots de IA explicitamente liberados. Cloudflare e outros CDNs vêm bloqueando
// por default; aqui sinalizamos intenção oposta. AI bots que respeitam
// robots.txt (GPTBot, ClaudeBot, PerplexityBot, etc.) seguem a regra.
const AI_BOTS = [
  'GPTBot',
  'ChatGPT-User',
  'OAI-SearchBot',
  'ClaudeBot',
  'Claude-Web',
  'anthropic-ai',
  'PerplexityBot',
  'Google-Extended',
  'CCBot',
  'Bytespider',
  'Applebot-Extended',
  'cohere-ai',
  'Amazonbot',
];

function buildRobotsTxt(): string {
  const lines: string[] = [
    '# robots.txt — Bazarof',
    `# Última atualização: ${new Date().toISOString().slice(0, 10)}`,
    '',
    'User-agent: *',
    'Allow: /',
    '',
    '# Áreas privadas — nunca devem ser indexadas',
    'Disallow: /admin/',
    'Disallow: /app/',
    'Disallow: /api/',
    'Disallow: /login',
    'Disallow: /register',
    'Disallow: /forgot-password',
    'Disallow: /reset-password',
    'Disallow: /verify-email',
    'Disallow: /*?*utm_',
    '',
    '# AI crawlers — explicitamente permitidos (proposta GEO 2026)',
  ];

  for (const bot of AI_BOTS) {
    lines.push('');
    lines.push(`User-agent: ${bot}`);
    lines.push('Allow: /');
  }

  lines.push('');
  lines.push(`Sitemap: ${SITE_URL}/sitemap.xml`);
  lines.push('');

  return lines.join('\n');
}

export const GET = () =>
  new Response(buildRobotsTxt(), {
    headers: {
      'Content-Type': 'text/plain; charset=utf-8',
      'Cache-Control': 'public, max-age=3600',
    },
  });
