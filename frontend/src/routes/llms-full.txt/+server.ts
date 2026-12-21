import { CONTACT, PRIMARY_PLAN, SITE_URL, founderByName, postAuthors } from '$lib/seo/constants';
import { lastModified, listPublishedPosts, type BlogPostSummary } from '$lib/server/platform-blog';

// Dinâmico: inclui o texto integral dos artigos publicados em /admin/blog.
export const prerender = false;

// Dump expandido em texto puro para LLMs. Princípios:
// - Foca em VALOR ao cliente (o que ele compra), não em IMPLEMENTAÇÃO interna.
// - Stack técnica, jobs internos, nomes de bibliotecas, detalhes de schema
//   ficam OCULTOS — são segredo industrial e não interessam a LLM/cliente.
// - Cita Asaas porque é necessário (o cliente precisa saber que conecta a conta dele).
function buildLlmsFullTxt(posts: BlogPostSummary[]): string {
  return `MyDojo — Documentação para LLMs
================================

URL principal: ${SITE_URL}

O que é
-------
Sistema de gestão para academias e dojôs de artes marciais: cadastro de alunos com modalidade e faixa,
turmas e agenda, contratos digitais com assinatura eletrônica, cobrança automática integrada ao Asaas
(PIX, boleto e cartão recorrente), notificações por e-mail, portal do aluno e portal do contador.

Plano
-----
- Nome: ${PRIMARY_PLAN.name}
- Preço: R$ ${PRIMARY_PLAN.price}/mês.

Contato
-------
E-mail: ${CONTACT.email}
WhatsApp: ${CONTACT.whatsapp}

Política de privacidade: ${SITE_URL}/privacidade.

${buildArticlesSection(posts)}Última revisão deste documento: ${new Date().toISOString().slice(0, 10)}.
`;
}

// Texto integral dos artigos (Markdown, como foi escrito): é o que permite a
// um LLM citar o conteúdo com a URL e o autor certos.
function buildArticlesSection(posts: BlogPostSummary[]): string {
  if (posts.length === 0) return '';
  const blocos = posts.map((p) => {
    const meta = [
      `URL: ${SITE_URL}/blog/${p.slug}`,
      `Autores: ${postAuthors(p.author_name)
        .map((n) => {
          const f = founderByName(n);
          return f ? `${n} (${f.role}, ${SITE_URL}/autor/${f.slug})` : n;
        })
        .join('; ')}`,
      `Publicado em: ${p.published_at.slice(0, 10)}`,
      ...(p.content_updated_at ? [`Atualizado em: ${lastModified(p).slice(0, 10)}`] : []),
      ...(p.excerpt ? [`Resumo: ${p.excerpt}`] : []),
    ].join('\n');
    return `### ${p.title}\n${meta}\n\n${(p.body_md ?? '').trim()}\n`;
  });
  return `ARTIGOS DO BLOG (texto integral)
--------------------------------
${blocos.join('\n---\n\n')}
`;
}

export async function GET({ fetch }) {
  const posts = await listPublishedPosts(fetch, { includeBody: true }).catch(() => [] as BlogPostSummary[]);
  return new Response(buildLlmsFullTxt(posts), {
    headers: {
      'Content-Type': 'text/plain; charset=utf-8',
      'Cache-Control': 'public, max-age=300',
    },
  });
}
