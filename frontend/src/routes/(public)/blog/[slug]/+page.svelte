<script lang="ts">
  import SeoHead from '$lib/components/seo/SeoHead.svelte';
  import { articleSchema, breadcrumbListSchema, faqPageSchema } from '$lib/seo/schemas';
  import { DEFAULT_OG_IMAGE, SITE_URL, founderByName, postAuthors } from '$lib/seo/constants';
  import { formatDateLongSP } from '$lib/util/datetime';

  export let data;
  $: post = data.post;
  // Autor principal + coautores fixos; fundadores ganham link e foto.
  $: authors = postAuthors(post.author_name).map((name) => ({ name, founder: founderByName(name) }));

  $: modified = post.content_updated_at;
  $: description = post.excerpt ?? '';
  $: ogImage = post.cover_image_url ?? DEFAULT_OG_IMAGE;
  $: imageUrl = ogImage.startsWith('http') ? ogImage : `${SITE_URL}${ogImage}`;

  $: schemas = [
    articleSchema({
      title: post.title,
      description,
      slug: post.slug,
      datePublished: post.published_at,
      dateModified: modified,
      author: post.author_name,
      image: imageUrl,
      section: post.category,
      keywords: post.focus_keyword,
      wordCount: post.word_count,
    }),
    breadcrumbListSchema([
      { name: 'Início', path: '/' },
      { name: 'Blog', path: '/blog' },
      { name: post.title, path: `/blog/${post.slug}` },
    ]),
    ...(post.faq.length
      ? [faqPageSchema(post.faq.map((f) => ({ question: f.q, answer: f.a })))]
      : []),
  ];
</script>

<SeoHead
  title={post.title}
  {description}
  path="/blog/{post.slug}"
  ogType="article"
  {ogImage}
  ogImageAlt={post.cover_image_url ? post.cover_image_alt : null}
  article={{
    publishedTime: post.published_at,
    modifiedTime: modified,
    author: post.author_name,
    section: post.category,
  }}
  {schemas}
/>

<div class="bg-[#0b1829] pb-20 pt-10 md:pt-14">
  <div class="mx-auto grid max-w-7xl gap-12 px-4 sm:px-6 lg:grid-cols-[minmax(0,1fr)_300px] xl:grid-cols-[minmax(0,1fr)_320px] xl:gap-16">

  <!-- Coluna do artigo: largura cheia no celular; no desktop ocupa o espaço
       ao lado da lateral (cerca de 820 px de texto em telas de 1280 px). -->
  <article class="min-w-0">

    <nav aria-label="Trilha de navegação" class="text-sm text-white/40">
      <a href="/blog" class="transition hover:text-accent-400">← Blog</a>
      {#if post.category}
        <span aria-hidden="true" class="mx-1.5">·</span>
        <span>{post.category}</span>
      {/if}
    </nav>

    <h1 class="mt-5 font-display text-[1.75rem] font-semibold leading-[1.15] tracking-[-0.015em] text-white sm:text-[2rem] md:text-[2.5rem] xl:text-[2.75rem]">
      {post.title}
    </h1>

    <div class="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-white/35">
      <span>
        {#each authors as a, i}
          {#if i > 0}<span class="text-white/25">{i === authors.length - 1 ? ' e ' : ', '}</span>{/if}
          <a
            href={a.founder ? `/autor/${a.founder.slug}` : '/sobre'}
            rel="author"
            class="transition hover:text-white/60"
          >{a.name}</a>
        {/each}
      </span>
      <span aria-hidden="true">·</span>
      <time datetime={post.published_at}>{formatDateLongSP(post.published_at)}</time>
      <span aria-hidden="true">·</span>
      <span>{post.reading_minutes} min de leitura</span>
    </div>
    {#if modified}
      <p class="mt-1 text-xs text-white/30">
        Atualizado em <time datetime={modified}>{formatDateLongSP(modified)}</time>
      </p>
    {/if}

    {#if post.cover_image_url}
      <img
        src={post.cover_image_url}
        alt={post.cover_image_alt ?? ''}
        width="1200"
        height="630"
        class="mt-8 aspect-[1200/630] w-full rounded-2xl object-cover md:mt-10"
      />
    {/if}

    <!-- `prose-bazarof` vive em app.css: estiliza o HTML vindo do Markdown,
         que não passa pelo escopo de estilo do Svelte. O HTML já vem
         sanitizado pelo backend (nh3, allowlist de tags). -->
    <div class="prose-bazarof mt-10 lg:text-[1.0625rem]">
      {@html post.html}
    </div>

    {#if post.faq.length}
      <section class="mt-14" aria-labelledby="faq-titulo">
        <h2 id="faq-titulo" class="font-display text-2xl font-semibold text-white">Perguntas frequentes</h2>
        <!-- Sempre aberto (não <details> fechado): o FAQPage do JSON-LD precisa
             corresponder a conteúdo visível na página. -->
        <div class="mt-6 grid gap-3 xl:grid-cols-2">
          {#each post.faq as item}
            <div class="rounded-2xl border border-white/5 bg-white/3 p-5">
              <h3 class="font-semibold text-white/90">{item.q}</h3>
              <p class="mt-3 whitespace-pre-line text-sm leading-relaxed text-white/60">{item.a}</p>
            </div>
          {/each}
        </div>
      </section>
    {/if}

    {#if authors.some((a) => a.founder)}
      <section class="mt-14 border-t border-white/5 pt-10" aria-labelledby="autores-titulo">
        <h2 id="autores-titulo" class="text-xs font-semibold uppercase tracking-[0.2em] text-white/40">
          Sobre {authors.length > 1 ? 'os autores' : 'o autor'}
        </h2>
        <div class="mt-5 grid gap-4 md:grid-cols-2">
          {#each authors as a}
            {#if a.founder}
              <a
                href="/autor/{a.founder.slug}"
                class="group flex gap-4 rounded-2xl border border-white/5 bg-white/3 p-5 transition hover:border-accent-500/30 hover:bg-white/5"
              >
                <img
                  src={a.founder.image}
                  alt={a.founder.name}
                  width="56"
                  height="56"
                  loading="lazy"
                  class="h-14 w-14 flex-shrink-0 rounded-full object-cover ring-2 ring-white/10"
                />
                <div class="min-w-0">
                  <p class="font-semibold text-white transition group-hover:text-accent-300">{a.founder.name}</p>
                  <p class="mt-0.5 text-xs text-white/40">{a.founder.role}</p>
                  <p class="mt-2 line-clamp-3 text-sm leading-relaxed text-white/55">{a.founder.bio[0]}</p>
                </div>
              </a>
            {/if}
          {/each}
        </div>
      </section>
    {/if}

    <div class="mt-16 rounded-2xl border border-accent-500/30 bg-accent-500/5 p-6 text-center sm:p-8">
      <p class="font-display text-xl font-semibold text-white">
        Cansado de administrar no improviso?
      </p>
      <p class="mx-auto mt-3 max-w-md text-sm leading-relaxed text-white/55">
        O Bazarof organiza alunos, agenda, contratos e cobrança em um lugar só.
        R$ 97 por mês, com quantos alunos você tiver.
      </p>
      <a
        href="/register"
        class="mt-6 inline-block rounded-xl bg-accent-500 px-8 py-3.5 text-sm font-semibold text-white transition hover:bg-accent-600"
      >
        Testar grátis por 7 dias
      </a>
    </div>

  </article>

  <!-- Lateral: últimos artigos + atalho para a calculadora. No desktop fica
       à direita e acompanha a rolagem (sticky); no celular aparece depois do
       artigo. -->
  <aside aria-label="Mais do Bazarof" class="min-w-0 lg:sticky lg:top-24 lg:self-start">
    {#if data.recent.length}
      <h2 id="recentes-titulo" class="text-xs font-semibold uppercase tracking-[0.2em] text-white/40">
        Últimos artigos
      </h2>
      <ul class="mt-5 flex flex-col gap-3">
        {#each data.recent as item (item.slug)}
          <li>
            <a
              href="/blog/{item.slug}"
              class="group flex gap-4 rounded-2xl border border-white/5 bg-white/3 p-3 transition hover:border-accent-500/30 hover:bg-white/5"
            >
              <div class="relative aspect-[4/3] w-24 flex-shrink-0 overflow-hidden rounded-xl">
                {#if item.cover_image_url}
                  <img
                    src={item.cover_image_url}
                    alt=""
                    loading="lazy"
                    width="96"
                    height="72"
                    class="absolute inset-0 h-full w-full object-cover transition duration-500 group-hover:scale-105"
                  />
                {:else}
                  <div class="cover-fallback absolute inset-0" aria-hidden="true"></div>
                {/if}
              </div>
              <div class="min-w-0 flex-1 py-0.5">
                {#if item.category}
                  <p class="truncate text-[10px] font-semibold uppercase tracking-wider text-accent-400">{item.category}</p>
                {/if}
                <p class="mt-1 line-clamp-3 text-sm font-semibold leading-snug text-white/90 transition group-hover:text-accent-300">
                  {item.title}
                </p>
                <p class="mt-1.5 text-xs text-white/35">{item.reading_minutes} min de leitura</p>
              </div>
            </a>
          </li>
        {/each}
      </ul>
      <a href="/blog" class="mt-4 inline-block text-sm font-medium text-accent-400 transition hover:text-accent-300">
        Ver todos os artigos →
      </a>
    {/if}

    <a
      href="/ferramentas/calculadora-preco-aula"
      class="group {data.recent.length ? 'mt-8' : ''} block rounded-2xl border border-accent-500/30 bg-accent-500/5 p-5 transition hover:border-accent-500/60 hover:bg-accent-500/10"
    >
      <div class="flex items-center gap-3">
        <span class="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl border border-accent-500/30 bg-accent-500/10 text-accent-400" aria-hidden="true">
          <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 7h6m0 10v-3m-3 3h.01M9 17h.01M9 14h.01M12 14h.01M15 11h.01M12 11h.01M9 11h.01M7 21h10a2 2 0 002-2V5a2 2 0 00-2-2H7a2 2 0 00-2 2v14a2 2 0 002 2z"/>
          </svg>
        </span>
        <p class="text-[10px] font-semibold uppercase tracking-wider text-accent-400">Ferramenta grátis</p>
      </div>
      <p class="mt-3 font-display text-lg font-semibold leading-snug text-white transition group-hover:text-accent-300">
        Calculadora de hora-aula
      </p>
      <p class="mt-1.5 text-sm leading-relaxed text-white/55">
        Descubra quanto cobrar por hora ou quanto você vai ganhar com o preço que já cobra.
      </p>
      <span class="mt-3 inline-block text-sm font-medium text-accent-400 transition group-hover:text-accent-300">
        Calcular minha hora-aula →
      </span>
    </a>

    <a
      href="/ferramentas/gerador-politica-cancelamento"
      class="group mt-4 block rounded-2xl border border-accent-500/30 bg-accent-500/5 p-5 transition hover:border-accent-500/60 hover:bg-accent-500/10"
    >
      <div class="flex items-center gap-3">
        <span class="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl border border-accent-500/30 bg-accent-500/10 text-accent-400" aria-hidden="true">
          <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
          </svg>
        </span>
        <p class="text-[10px] font-semibold uppercase tracking-wider text-accent-400">Ferramenta grátis</p>
      </div>
      <p class="mt-3 font-display text-lg font-semibold leading-snug text-white transition group-hover:text-accent-300">
        Gerador de política de cancelamento
      </p>
      <p class="mt-1.5 text-sm leading-relaxed text-white/55">
        Escolha prazos e limites e copie uma política de faltas pronta para o contrato.
      </p>
      <span class="mt-3 inline-block text-sm font-medium text-accent-400 transition group-hover:text-accent-300">
        Gerar minha política →
      </span>
    </a>

    {#if post.slug !== 'planilha-controle-aulas-particulares'}
      <a
        href="/blog/planilha-controle-aulas-particulares"
        class="group mt-4 block rounded-2xl border border-accent-500/30 bg-accent-500/5 p-5 transition hover:border-accent-500/60 hover:bg-accent-500/10"
      >
        <div class="flex items-center gap-3">
          <span class="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl border border-accent-500/30 bg-accent-500/10 text-accent-400" aria-hidden="true">
            <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M3 10h18M3 14h18M10 3v18M5 21h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v14a2 2 0 002 2z"/>
            </svg>
          </span>
          <p class="text-[10px] font-semibold uppercase tracking-wider text-accent-400">Modelo grátis</p>
        </div>
        <p class="mt-3 font-display text-lg font-semibold leading-snug text-white transition group-hover:text-accent-300">
          Planilha de controle de aulas particulares
        </p>
        <p class="mt-1.5 text-sm leading-relaxed text-white/55">
          Alunos, faltas, reposições e mensalidades, com o resumo do mês. Excel ou Google Planilhas.
        </p>
        <span class="mt-3 inline-block text-sm font-medium text-accent-400 transition group-hover:text-accent-300">
          Baixar a planilha →
        </span>
      </a>
    {/if}
  </aside>

  </div>
</div>

<style>
  /* Mesma capa padrão da lista do blog, para artigo sem imagem. */
  .cover-fallback {
    background:
      radial-gradient(120% 90% at 100% 0%, rgba(249, 115, 22, 0.55) 0%, rgba(249, 115, 22, 0) 55%),
      radial-gradient(90% 80% at 0% 100%, rgba(56, 189, 248, 0.18) 0%, rgba(56, 189, 248, 0) 60%),
      linear-gradient(135deg, #13243b 0%, #0b1829 100%);
  }
</style>
