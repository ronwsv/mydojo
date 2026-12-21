/**
 * Checklist de SEO/GEO do editor de artigos (/app/artigos/[id]).
 *
 * Heurísticas simples e explicáveis pra quem escreve, não um score opaco:
 * cada item diz o que está faltando e por quê. Nenhum item bloqueia a
 * publicação — o backend só exige o mínimo de 50 palavras.
 */

export type CheckStatus = 'ok' | 'warn' | 'bad';

export interface Check {
  id: string;
  status: CheckStatus;
  label: string;
  hint: string;
}

export interface ChecklistInput {
  title: string;
  excerpt: string;
  focusKeyword: string;
  bodyMd: string;
  faqCount: number;
  coverUrl: string;
  coverAlt: string;
}

/** minúsculas e sem acento, pra comparar "Oratória" com "oratoria". */
export function normalize(s: string): string {
  return s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
}

export function countWords(md: string): number {
  const text = md
    .replace(/!\[[^\]]*\]\([^)]*\)/g, ' ')  // imagens
    .replace(/\]\([^)]*\)/g, ']');           // urls de links
  return (text.match(/[\p{L}\p{N}_]+/gu) ?? []).length;
}

/** Primeiro bloco de texto corrido (pula títulos, listas, citações, imagens, tabelas). */
export function firstParagraph(md: string): string {
  for (const block of md.split(/\n\s*\n/)) {
    const b = block.trim();
    if (!b) continue;
    if (/^(#|!\[|>|[-*+]\s|\d+\.\s|\|)/.test(b)) continue;
    return b;
  }
  return '';
}

export function subheadings(md: string): string[] {
  return [...md.matchAll(/^#{1,3}\s+(.+)$/gm)].map((m) => m[1].trim());
}

export function hasInternalLink(md: string, siteUrl: string | null): boolean {
  const links = [...md.matchAll(/\]\(([^)\s]+)/g)].map((m) => m[1]);
  return links.some((href) => href.startsWith('/') || (!!siteUrl && href.startsWith(siteUrl)));
}

/** Textos de ajuda que dependem do público do site (escola vs. plataforma). */
export interface ChecklistHints {
  keyword?: string;
  internalLink?: string;
}

export function buildChecklist(input: ChecklistInput, siteUrl: string | null, hints: ChecklistHints = {}): Check[] {
  const checks: Check[] = [];
  const add = (id: string, status: CheckStatus, label: string, hint: string) =>
    checks.push({ id, status, label, hint });

  const titleLen = input.title.trim().length;
  add('title', titleLen >= 30 && titleLen <= 65 ? 'ok' : 'warn',
    `Título com ${titleLen} caracteres`,
    'Entre 30 e 65 caracteres: o Google corta títulos longos e títulos curtos demais dizem pouco.');

  const exLen = input.excerpt.trim().length;
  add('excerpt', exLen === 0 ? 'bad' : exLen >= 120 && exLen <= 160 ? 'ok' : 'warn',
    exLen === 0 ? 'Resumo vazio' : `Resumo com ${exLen} caracteres`,
    'É o texto que aparece no Google embaixo do título. Ideal entre 120 e 160 caracteres.');

  const words = countWords(input.bodyMd);
  add('length', words >= 800 ? 'ok' : words >= 500 ? 'warn' : 'bad',
    `${words} palavras`,
    'Artigos a partir de 800 palavras costumam ranquear melhor e são mais citados por IAs.');

  const first = firstParagraph(input.bodyMd);
  const firstWords = countWords(first);
  add('direct-answer', firstWords >= 25 && firstWords <= 80 ? 'ok' : 'warn',
    'Abertura com resposta direta',
    'Comece com 2 ou 3 frases que já respondam a pergunta do título. É esse trecho que ChatGPT, Gemini e Perplexity costumam citar.');

  const heads = subheadings(input.bodyMd);
  add('headings', heads.length >= 2 ? 'ok' : 'warn',
    `${heads.length} subtítulo(s)`,
    'Divida o texto com pelo menos 2 subtítulos (## no começo da linha). Ajuda a leitura e o Google.');

  const kw = normalize(input.focusKeyword);
  if (!kw) {
    add('keyword', 'warn', 'Palavra-chave não definida',
      hints.keyword ?? 'Defina o termo que um CEO ou executivo digitaria no Google para achar este artigo.');
  } else {
    add('kw-title', normalize(input.title).includes(kw) ? 'ok' : 'warn',
      'Palavra-chave no título', 'Use a palavra-chave no título, de preferência no começo.');
    add('kw-excerpt', normalize(input.excerpt).includes(kw) ? 'ok' : 'warn',
      'Palavra-chave no resumo', 'O Google destaca em negrito no resultado os termos buscados.');
    add('kw-intro', normalize(first).includes(kw) ? 'ok' : 'warn',
      'Palavra-chave no primeiro parágrafo', 'Mostra logo de cara do que o texto trata.');
    add('kw-heading', heads.some((h) => normalize(h).includes(kw)) ? 'ok' : 'warn',
      'Palavra-chave em um subtítulo', 'Repita a palavra-chave (ou uma variação) em pelo menos um subtítulo.');
  }

  add('faq', input.faqCount >= 2 ? 'ok' : 'warn',
    input.faqCount ? `${input.faqCount} pergunta(s) frequente(s)` : 'Sem perguntas frequentes',
    'Pelo menos 2 perguntas e respostas curtas. O Google e as IAs usam esse bloco diretamente nas respostas.');

  add('internal-link', hasInternalLink(input.bodyMd, siteUrl) ? 'ok' : 'warn',
    'Link para outra página do site',
    hints.internalLink ?? 'Inclua um link para outro artigo ou para os programas (ex.: [conheça os programas](/#programas)).');

  add('cover', input.coverUrl && input.coverAlt.trim() ? 'ok' : 'warn',
    input.coverUrl ? (input.coverAlt.trim() ? 'Imagem de capa com descrição' : 'Capa sem descrição') : 'Sem imagem de capa',
    'A capa aparece quando o link é compartilhado no LinkedIn e no WhatsApp. Descreva a imagem para acessibilidade e SEO.');

  return checks;
}
