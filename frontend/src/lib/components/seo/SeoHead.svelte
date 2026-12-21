<!--
  <SeoHead> — meta tags, OG, Twitter Card e schemas JSON-LD em <svelte:head>.

  Renderiza tudo server-side (SvelteKit faz SSR/SSG do <svelte:head>),
  então crawlers e LLMs sem JS recebem tudo pronto no HTML inicial.

  Uso típico:
    <SeoHead
      title="Preços — Bazarof"
      description="..."
      path="/precos"
      schemas={[softwareApplicationSchema(), breadcrumbListSchema([...])]}
    />
-->
<script lang="ts">
  import { DEFAULT_OG_IMAGE, LOCALE, SITE_NAME, SITE_URL } from '$lib/seo/constants';

  /** Texto do <title>. Mantenha entre 50–60 chars para SERPs. */
  export let title: string;
  /** Description. 140–160 chars para SERPs. */
  export let description: string;
  /** Path da página (ex: "/precos"). Usado em canonical e og:url. */
  export let path: string = '/';
  /** Caminho da OG image. Default: og-image.png na raiz. */
  export let ogImage: string = DEFAULT_OG_IMAGE;
  /** Tipo OG. "website" para landing/páginas estáticas, "article" para blog. */
  export let ogType: 'website' | 'article' | 'product' = 'website';
  /** Marca a página como noindex (rejeita indexação). */
  export let noindex: boolean = false;
  /** Schemas JSON-LD para incluir. Cada item vira um <script application/ld+json>. */
  export let schemas: Array<Record<string, unknown>> = [];
  /** Só para ogType="article": metadados article:* do Open Graph. */
  export let article: {
    publishedTime: string;
    modifiedTime?: string | null;
    author?: string | null;
    section?: string | null;
  } | null = null;
  /** Texto alternativo da og:image (capa do artigo). */
  export let ogImageAlt: string | null = null;

  $: canonicalUrl = `${SITE_URL}${path}`;
  $: ogImageUrl = ogImage.startsWith('http') ? ogImage : `${SITE_URL}${ogImage}`;
  $: robotsContent = noindex ? 'noindex, nofollow' : 'index, follow';
</script>

<svelte:head>
  <title>{title}</title>
  <meta name="description" content={description} />
  <meta name="robots" content={robotsContent} />
  <link rel="canonical" href={canonicalUrl} />

  <!-- Open Graph -->
  <meta property="og:title" content={title} />
  <meta property="og:description" content={description} />
  <meta property="og:url" content={canonicalUrl} />
  <meta property="og:image" content={ogImageUrl} />
  <meta property="og:type" content={ogType} />
  <meta property="og:locale" content={LOCALE} />
  <meta property="og:site_name" content={SITE_NAME} />
  {#if ogImageAlt}
    <meta property="og:image:alt" content={ogImageAlt} />
  {/if}
  {#if article}
    <meta property="article:published_time" content={article.publishedTime} />
    {#if article.modifiedTime}
      <meta property="article:modified_time" content={article.modifiedTime} />
    {/if}
    {#if article.author}
      <meta property="article:author" content={article.author} />
    {/if}
    {#if article.section}
      <meta property="article:section" content={article.section} />
    {/if}
  {/if}

  <!-- Twitter Card -->
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content={title} />
  <meta name="twitter:description" content={description} />
  <meta name="twitter:image" content={ogImageUrl} />

  <!-- JSON-LD: um <script> por schema. Evitar duplicação no mesmo array. -->
  {#each schemas as schema (schema)}
    {@html `<script type="application/ld+json">${JSON.stringify(schema)}</script>`}
  {/each}
</svelte:head>
