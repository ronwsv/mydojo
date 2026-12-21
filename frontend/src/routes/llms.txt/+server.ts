import { SITE_URL } from '$lib/seo/constants';
import { listPublishedPosts, type BlogPostSummary } from '$lib/server/platform-blog';

// Dinâmico: lista os artigos publicados em /admin/blog.
export const prerender = false;

// Especificação: https://llmstxt.org/
// Markdown enxuto, foco em sub-páginas-chave com descrição curta.
// LLMs (ChatGPT, Claude, Perplexity, Gemini) usam para se orientar no site.
// TODO(conteúdo): descrição definitiva, preço e dados da empresa.
function buildLlmsTxt(posts: BlogPostSummary[]): string {
  return `# MyDojo

> **MyDojo** é um sistema de gestão para academias e dojôs de artes marciais: alunos, turmas, graduações, contratos digitais com assinatura, cobrança automática (PIX, boleto e cartão), notificações e portal do aluno.

## Produto

- [Início](${SITE_URL}/): Visão geral, funcionalidades e teste gratuito.
- [Blog](${SITE_URL}/blog): Textos sobre gestão de academias de artes marciais.
- [Preços](${SITE_URL}/precos): Planos do MyDojo.
- [FAQ](${SITE_URL}/faq): Perguntas frequentes sobre cobrança, contratos, Asaas, portal do aluno e LGPD.

${posts.length ? `## Artigos do blog

${posts.map((p) => `- [${p.title}](${SITE_URL}/blog/${p.slug})${p.excerpt ? `: ${p.excerpt}` : ''}`).join('\n')}

` : ''}## Empresa

- [Sobre](${SITE_URL}/sobre): História, fundadores, missão e contexto do produto.

## Legal

- [Termos de uso](${SITE_URL}/termos): Condições de uso do serviço.
- [Política de Privacidade](${SITE_URL}/privacidade): Tratamento de dados pessoais conforme LGPD.
`;
}

export async function GET({ fetch }) {
  const posts = await listPublishedPosts(fetch).catch(() => [] as BlogPostSummary[]);
  return new Response(buildLlmsTxt(posts), {
    headers: {
      'Content-Type': 'text/markdown; charset=utf-8',
      'Cache-Control': 'public, max-age=300',
    },
  });
}
