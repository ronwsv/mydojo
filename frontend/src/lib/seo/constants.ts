/**
 * Constantes únicas usadas por todos os helpers de SEO, schemas, OG e llms.txt.
 * Qualquer mudança de marca/dados de contato acontece aqui — um lugar só.
 */

export const SITE_URL = 'https://mydojo.com.br';
export const SITE_NAME = 'MyDojo';
export const SITE_TAGLINE = 'Gestão completa para academias de artes marciais';
export const SITE_DESCRIPTION =
  'MyDojo: gestão para academias e dojôs de artes marciais. Alunos, turmas, graduações, contratos digitais com assinatura, cobrança automática (PIX, boleto, cartão) e portal do aluno.';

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
  name: 'MyDojo Professor',
  price: '97.00',
  priceCurrency: 'BRL',
  description: 'Para professores e profissionais que administram sua própria operação. Alunos ilimitados, sem cobrança por aluno.',
} as const;

// Contato (espelha src/routes/+page.svelte — WHATSAPP_NUMBER e email do footer).
export const CONTACT = {
  email: 'contato@mydojo.com.br',
  whatsapp: '+5511957898152',
  // Empresa dona da marca MyDojo (aparece em termos, privacidade e no schema Organization).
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
    name: 'Ron Williams Viera',
    slug: 'ron-williams-viera',
    jobTitle: 'Software Engineer',
    role: 'Software engineer e fundador do MyDojo',
    // TODO(conteúdo): bio definitiva do fundador
    bio: ['Ron Williams Viera é software engineer e fundador do MyDojo.'],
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

// Perfis oficiais do MyDojo fora do site (redes e diretórios). Viram `sameAs`
// no schema Organization e a linha "Encontre o MyDojo no…" dos rodapés: o
// buscador (e o LLM) amarra site e perfis como a MESMA entidade, e o crawler
// que lê o site chega aos perfis seguindo os links. Adicionar novos aqui basta.
// Só entra perfil PUBLICADO (link quebrado no rodapé/schema atrapalha).
export const BRAND_PROFILES: { name: string; url: string }[] = [
  { name: 'LinkedIn', url: 'https://www.linkedin.com/company/mydojo/' },
  { name: 'YouTube', url: 'https://www.youtube.com/@mydojotech' },
  { name: 'Instagram', url: 'https://www.instagram.com/mydojo.tech/' },
  { name: 'G2', url: 'https://www.g2.com/products/mydojo/reviews' },
  { name: 'Wellfound', url: 'https://wellfound.com/company/mydojo' },
  { name: 'StartupBase', url: 'https://startupbase.app/startup/u-mydojo' },
];

export const SOCIAL_PROFILES: string[] = BRAND_PROFILES.map((p) => p.url);

// Desenvolvimento começou em março/2026; a empresa (CNPJ, São Carlos/SP) foi aberta depois, no mesmo ano.
export const FOUNDING_DATE = '2026';
