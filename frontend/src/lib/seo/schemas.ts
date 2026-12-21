/**
 * Helpers para gerar schemas JSON-LD (schema.org).
 *
 * Cada função retorna um objeto serializável. O componente <SeoHead>
 * envolve em <script type="application/ld+json"> automaticamente.
 *
 * Princípios:
 * - Schema reflete o conteúdo visível (Google penaliza "schema fantasma").
 * - Omitir campos opcionais é melhor que preenchê-los com placeholders.
 * - Mudanças de marca acontecem em constants.ts — funções só montam estrutura.
 */

import {
  CONTACT,
  DEFAULT_OG_IMAGE,
  FOUNDERS,
  FOUNDING_DATE,
  founderByName,
  postAuthors,
  type Founder,
  PRIMARY_PLAN,
  SITE_DESCRIPTION,
  SITE_NAME,
  SITE_TAGLINE,
  SITE_URL,
  SOCIAL_PROFILES,
} from './constants';

type Schema = Record<string, unknown>;

/** Organization — usado na home e em /sobre. */
export function organizationSchema(): Schema {
  const contactPoint: Schema = {
    '@type': 'ContactPoint',
    contactType: 'customer support',
    email: CONTACT.email,
    telephone: CONTACT.whatsapp,
    areaServed: 'BR',
    availableLanguage: ['Portuguese'],
  };

  const schema: Schema = {
    '@context': 'https://schema.org',
    '@type': 'Organization',
    name: SITE_NAME,
    url: SITE_URL,
    logo: `${SITE_URL}/logo.svg`,
    description: SITE_TAGLINE,
    foundingDate: FOUNDING_DATE,
    legalName: CONTACT.legalName,
    taxID: CONTACT.cnpj,
    address: {
      '@type': 'PostalAddress',
      addressLocality: CONTACT.addressLocality,
      addressRegion: CONTACT.addressRegion,
      addressCountry: CONTACT.addressCountry,
    },
    contactPoint,
  };

  if (FOUNDERS.length > 0) {
    schema.founder = FOUNDERS.map(personRef);
  }

  if (SOCIAL_PROFILES.length > 0) {
    schema.sameAs = SOCIAL_PROFILES;
  }

  return schema;
}

/**
 * WebSite. Sem SearchAction: o site não tem busca, e anunciar uma que não
 * existe (/?q=) é dado estruturado que não corresponde à página.
 */
export function websiteSchema(): Schema {
  return {
    '@context': 'https://schema.org',
    '@type': 'WebSite',
    name: SITE_NAME,
    url: SITE_URL,
    inLanguage: 'pt-BR',
  };
}

/** Person de um fundador, com página de autor e perfis públicos. */
export function personRef(f: Founder): Schema {
  const person: Schema = {
    '@type': 'Person',
    '@id': `${SITE_URL}/autor/${f.slug}#pessoa`,
    name: f.name,
    jobTitle: f.jobTitle,
    url: `${SITE_URL}/autor/${f.slug}`,
    image: `${SITE_URL}${f.image}`,
    worksFor: { '@type': 'Organization', name: SITE_NAME, url: SITE_URL },
  };
  if (f.sameAs.length) person.sameAs = f.sameAs;
  return person;
}

/** ProfilePage da página /autor/[slug]. */
export function profilePageSchema(f: Founder): Schema {
  return {
    '@context': 'https://schema.org',
    '@type': 'ProfilePage',
    url: `${SITE_URL}/autor/${f.slug}`,
    inLanguage: 'pt-BR',
    mainEntity: { ...personRef(f), description: f.bio[0] },
  };
}

/**
 * SoftwareApplication — produto SaaS, sem aggregateRating (sem reviews reais).
 *
 * Tipo correto para um SaaS: o Google NÃO exige campos de varejo
 * (image obrigatória, shippingDetails, hasMerchantReturnPolicy) que se aplicam
 * a `Product`/Merchant listings de e-commerce físico. Ainda assim incluímos
 * `image` e `offers` completos para máxima elegibilidade a rich results.
 */
export function softwareApplicationSchema(): Schema {
  return {
    '@context': 'https://schema.org',
    '@type': 'SoftwareApplication',
    name: SITE_NAME,
    description: SITE_DESCRIPTION,
    image: `${SITE_URL}${DEFAULT_OG_IMAGE}`,
    applicationCategory: 'BusinessApplication',
    operatingSystem: 'Web',
    url: SITE_URL,
    offers: {
      '@type': 'Offer',
      name: PRIMARY_PLAN.name,
      price: PRIMARY_PLAN.price,
      priceCurrency: PRIMARY_PLAN.priceCurrency,
      availability: 'https://schema.org/InStock',
      url: `${SITE_URL}/precos`,
    },
  };
}

export interface BreadcrumbItem {
  name: string;
  /** Path absoluto ou relativo. Convertido para URL completa. */
  path: string;
}

export function breadcrumbListSchema(items: BreadcrumbItem[]): Schema {
  return {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: items.map((item, index) => ({
      '@type': 'ListItem',
      position: index + 1,
      name: item.name,
      item: item.path.startsWith('http') ? item.path : `${SITE_URL}${item.path}`,
    })),
  };
}

export interface FaqItem {
  question: string;
  answer: string;
}

/** FAQPage schema. Conteúdo precisa estar visível na página (anti-spam). */
export function faqPageSchema(faqs: FaqItem[]): Schema {
  return {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: faqs.map((faq) => ({
      '@type': 'Question',
      name: faq.question,
      acceptedAnswer: {
        '@type': 'Answer',
        text: faq.answer,
      },
    })),
  };
}

/**
 * Article para posts do blog.
 *
 * `author` como Person (não Organization) é deliberado: o Google trata autoria
 * humana identificável como sinal de E-E-A-T, e os motores generativos citam
 * com mais frequência conteúdo com autor atribuído. Fundadores apontam para
 * a página /autor/[slug] e para os perfis públicos (sameAs); os coautores
 * fixos (BLOG_COAUTHORS) entram como segundo autor.
 */
export function articleSchema(a: {
  title: string;
  description: string;
  slug: string;
  /** ISO 8601. */
  datePublished: string;
  /** ISO 8601. Última edição de conteúdo; sem ela, repete datePublished. */
  dateModified?: string | null;
  author: string;
  /** URL absoluta da imagem (capa ou og-image padrão). */
  image?: string | null;
  section?: string | null;
  keywords?: string | null;
  wordCount?: number | null;
}): Schema {
  const url = `${SITE_URL}/blog/${a.slug}`;
  const author: Schema[] = postAuthors(a.author).map((name) => {
    const founder = founderByName(name);
    if (founder) return personRef(founder);
    if (name === SITE_NAME || name.startsWith('Equipe ')) {
      return { '@type': 'Organization', name, url: SITE_URL };
    }
    return { '@type': 'Person', name, url: `${SITE_URL}/sobre` };
  });

  const schema: Schema = {
    '@context': 'https://schema.org',
    '@type': 'Article',
    '@id': `${url}#artigo`,
    headline: a.title.slice(0, 110),
    description: a.description,
    url,
    datePublished: a.datePublished,
    dateModified: a.dateModified || a.datePublished,
    author,
    publisher: {
      '@type': 'Organization',
      name: SITE_NAME,
      url: SITE_URL,
      logo: { '@type': 'ImageObject', url: `${SITE_URL}/logo.svg` },
    },
    mainEntityOfPage: {
      '@type': 'WebPage',
      '@id': url,
    },
    inLanguage: 'pt-BR',
  };
  if (a.image) schema.image = a.image;
  if (a.section) schema.articleSection = a.section;
  if (a.keywords) schema.keywords = a.keywords;
  if (a.wordCount) schema.wordCount = a.wordCount;
  return schema;
}
