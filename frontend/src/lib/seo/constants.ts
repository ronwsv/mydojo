/**
 * Constantes únicas usadas por todos os helpers de SEO, schemas, OG e llms.txt.
 * Qualquer mudança de marca/dados de contato acontece aqui — um lugar só.
 */

export const SITE_URL = 'https://bazarof.com.br';
export const SITE_NAME = 'Bazarof';
export const SITE_TAGLINE = 'O sistema operacional para professores de idiomas';
export const SITE_DESCRIPTION =
  'Bazarof: sistema operacional para professores de idiomas. Site de captação, CRM, contratos digitais com assinatura, cobrança automática (PIX, boleto, cartão), agenda e portal do aluno. R$ 97/mês com alunos ilimitados. 7 dias grátis, sem cartão.';

export const DEFAULT_OG_IMAGE = '/og-image.png';
export const BRAND_COLOR = '#0b1829';
export const LOCALE = 'pt_BR';
export const LOCALE_HREFLANG = 'pt-BR';

// Planos públicos (espelham `launchPlan` em src/routes/+page.svelte).
//
// A âncora "De R$ 197" foi removida de propósito: desconto de lançamento sem
// data de fim não convence e ancorava o produto em R$ 97 para sempre — no dia
// de cobrar R$ 197 pareceria aumento de 100%. O argumento que ficou no lugar
// é preço fixo com alunos ilimitados, enquanto o mercado cobra por aluno.
//
// Estes valores alimentam o JSON-LD (schemas.ts) e o llms.txt. O Google exige
// que o dado estruturado bata com o conteúdo visível, então mexer aqui sem
// mexer na página — ou o contrário — vira penalidade no rich result.
export const PRIMARY_PLAN = {
  name: 'Bazarof Professor',
  price: '97.00',
  priceCurrency: 'BRL',
  description: 'Para professores e profissionais que administram sua própria operação. Alunos ilimitados, sem cobrança por aluno.',
} as const;

// Contato (espelha src/routes/+page.svelte — WHATSAPP_NUMBER e email do footer).
export const CONTACT = {
  email: 'contato@bazarof.com.br',
  whatsapp: '+5511957898152',
  // Empresa dona da marca Bazarof (aparece em termos, privacidade e no schema Organization).
  legalName: 'V2B TECH',
  cnpj: '68.890.365/0001-72',
  addressLocality: 'São Carlos',
  addressRegion: 'SP',
  addressCountry: 'BR',
} as const;

// Fundadores — espelham a seção "Quem criou" da home, com foto e cargo.
// Alimentam `founder` no schema Organization, a autoria dos artigos e as
// páginas /autor/[slug]: sinal de E-E-A-T, que pesa tanto em busca
// tradicional quanto em citação por LLM. `sameAs` amarra a pessoa aos perfis
// públicos dela (o buscador entende que é a mesma pessoa).
export interface Founder {
  name: string;
  slug: string;
  jobTitle: string;
  /** Uma linha para a assinatura e o card. */
  role: string;
  /** Parágrafos da página do autor. */
  bio: string[];
  image: string;
  sameAs: string[];
}

export const FOUNDERS: readonly Founder[] = [
  {
    name: 'Dennis George Viera',
    slug: 'dennis-george-viera',
    jobTitle: 'Language Coach',
    role: 'Language coach e cofundador do Bazarof',
    bio: [
      'Dennis George Viera é language coach, empreendedor e cofundador do Bazarof. Dá aulas de inglês e comanda a Enjoy2learn Idiomas, onde atende executivos, C-levels e empresários.',
      'Foi da rotina da própria escola, com cadastro de alunos, agenda, contratos, mensalidades e cobrança, que saiu a ideia do Bazarof. No blog, escreve sobre o lado do trabalho de professor que ninguém ensina: preço, contrato, cobrança e organização da operação.',
    ],
    image: '/dennis.png',
    sameAs: ['https://www.linkedin.com/in/enjoy2learn-idiomas/'],
  },
  {
    name: 'Ron Williams Viera',
    slug: 'ron-williams-viera',
    jobTitle: 'Software Engineer',
    role: 'Software engineer e cofundador do Bazarof',
    bio: [
      'Ron Williams Viera é software engineer e cofundador do Bazarof. Transformou a operação real de uma escola de idiomas em produto: código, design e a infraestrutura que sustenta a plataforma.',
      'No blog, é coautor dos artigos e cuida de que cada orientação corresponda ao que o professor consegue fazer na prática, com as ferramentas que tem.',
    ],
    image: '/ron.jpg',
    sameAs: ['https://www.linkedin.com/in/ron-williams-viera/'],
  },
];

export function founderByName(name: string): Founder | undefined {
  return FOUNDERS.find((f) => f.name === name);
}

export function founderBySlug(slug: string): Founder | undefined {
  return FOUNDERS.find((f) => f.slug === slug);
}

// Coautores fixos dos artigos do blog: entram na assinatura e no JSON-LD de
// todo artigo (exceto quando já são o autor principal).
export const BLOG_COAUTHORS = ['Ron Williams Viera'] as const;

/** Autores de um artigo, na ordem de exibição: principal + coautores. */
export function postAuthors(authorName: string): string[] {
  return [authorName, ...BLOG_COAUTHORS.filter((n) => n !== authorName)];
}

// Perfis oficiais do Bazarof fora do site (redes e diretórios). Viram `sameAs`
// no schema Organization e a linha "Encontre o Bazarof no…" dos rodapés: o
// buscador (e o LLM) amarra site e perfis como a MESMA entidade, e o crawler
// que lê o site chega aos perfis seguindo os links. Adicionar novos aqui basta.
// Só entra perfil PUBLICADO (link quebrado no rodapé/schema atrapalha).
export const BRAND_PROFILES: { name: string; url: string }[] = [
  { name: 'LinkedIn', url: 'https://www.linkedin.com/company/bazarof/' },
  { name: 'YouTube', url: 'https://www.youtube.com/@bazaroftech' },
  { name: 'Instagram', url: 'https://www.instagram.com/bazarof.tech/' },
  { name: 'G2', url: 'https://www.g2.com/products/bazarof/reviews' },
  { name: 'Wellfound', url: 'https://wellfound.com/company/bazarof' },
  { name: 'StartupBase', url: 'https://startupbase.app/startup/u-bazarof' },
];

export const SOCIAL_PROFILES: string[] = BRAND_PROFILES.map((p) => p.url);

// Desenvolvimento começou em março/2026; a empresa (CNPJ, São Carlos/SP) foi aberta depois, no mesmo ano.
export const FOUNDING_DATE = '2026';
