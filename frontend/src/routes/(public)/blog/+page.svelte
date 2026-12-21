<script lang="ts">
  import SeoHead from '$lib/components/seo/SeoHead.svelte';
  import { breadcrumbListSchema } from '$lib/seo/schemas';
  import { SITE_NAME, SITE_URL, postAuthors } from '$lib/seo/constants';
  import { formatDateLongSP } from '$lib/util/datetime';

  export let data;
  $: posts = data.posts;
  // Mais recente em destaque; o resto em grade.
  $: featured = posts[0];
  $: rest = posts.slice(1);

  // Blog + lista dos artigos: ajuda buscadores e IAs a entender a coleção.
  $: blogSchema = {
    '@context': 'https://schema.org',
    '@type': 'Blog',
    '@id': `${SITE_URL}/blog#blog`,
    url: `${SITE_URL}/blog`,
    name: `Blog do ${SITE_NAME}`,
    inLanguage: 'pt-BR',
    publisher: { '@type': 'Organization', name: SITE_NAME, url: SITE_URL },
    blogPost: posts.slice(0, 50).map((p) => ({
      '@type': 'BlogPosting',
      headline: p.title,
      url: `${SITE_URL}/blog/${p.slug}`,
      datePublished: p.published_at,
      dateModified: p.content_updated_at ?? p.published_at,
      author: postAuthors(p.author_name).map((name) => ({ '@type': 'Person', name })),
    })),
  };
</script>

<svelte:head>
  <link rel="alternate" type="application/rss+xml" title="Blog do {SITE_NAME}" href="{SITE_URL}/blog/feed.xml" />
</svelte:head>

<SeoHead
  title="Blog do Bazarof — gestão para professores de idiomas"
  description="Textos práticos sobre cobrar sem desgastar a relação, organizar a agenda, formalizar contratos e ter previsibilidade dando aula de idiomas."
  path="/blog"
  schemas={[blogSchema, breadcrumbListSchema([
    { name: 'Início', path: '/' },
    { name: 'Blog', path: '/blog' },
  ])]}
/>

<section class="bg-[#0b1829] pb-20 pt-10 md:pt-14">
  <div class="mx-auto max-w-7xl px-4 sm:px-6">

    <!-- Cabeçalho: título à esquerda, chamada à direita (lado a lado no desktop). -->
    <div class="grid gap-4 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] lg:items-end lg:gap-12">
      <div>
        <p class="mb-3 text-xs font-semibold uppercase tracking-[0.18em] text-accent-500">Blog</p>
        <h1 class="font-display text-[1.85rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white sm:text-[2.25rem] lg:text-[2.75rem]">
          A parte do trabalho que ninguém ensinou você a fazer.
        </h1>
      </div>
      <p class="text-[15px] leading-relaxed text-white/55 sm:text-base lg:pb-1">
        Você aprendeu a dar aula. Cobrar, contratar, prever o mês e organizar a
        operação vieram junto sem manual. É sobre isso que a gente escreve.
      </p>
    </div>

    {#if posts.length === 0}
      <p class="mt-12 text-white/40">Em breve, os primeiros textos.</p>
    {:else}
      <!-- Destaque: o artigo mais recente, imagem grande à esquerda no desktop. -->
      <a
        href="/blog/{featured.slug}"
        class="group mt-8 grid overflow-hidden rounded-2xl border border-white/5 bg-white/3 transition hover:border-accent-500/30 hover:bg-white/5 md:mt-10 md:grid-cols-[1.35fr_1fr]"
      >
        <div class="relative aspect-[16/10] overflow-hidden md:aspect-auto md:min-h-[340px] lg:min-h-[380px]">
          {#if featured.cover_image_url}
            <img
              src={featured.cover_image_url}
              alt={featured.cover_image_alt ?? ''}
              class="absolute inset-0 h-full w-full object-cover transition duration-500 group-hover:scale-[1.03]"
              loading="eager"
              decoding="async"
            />
          {:else}
            <div class="cover-fallback absolute inset-0 flex items-end p-6" aria-hidden="true">
              <span class="font-display text-2xl font-semibold leading-tight text-white/90">{featured.category ?? 'Blog do Bazarof'}</span>
            </div>
          {/if}
        </div>
        <div class="flex flex-col justify-center p-5 sm:p-6 lg:p-10">
          {#if featured.category}
            <span class="mb-3 w-fit rounded-full bg-accent-500/10 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-accent-400">{featured.category}</span>
          {/if}
          <h2 class="font-display text-xl font-semibold leading-snug text-white transition group-hover:text-accent-300 sm:text-2xl lg:text-[2rem]">
            {featured.title}
          </h2>
          {#if featured.excerpt}
            <p class="mt-3 text-sm leading-relaxed text-white/55 lg:text-base">{featured.excerpt}</p>
          {/if}
          <div class="mt-5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-white/35">
            <span>{featured.author_name}</span>
            <span aria-hidden="true">·</span>
            <time datetime={featured.published_at}>{formatDateLongSP(featured.published_at)}</time>
            <span aria-hidden="true">·</span>
            <span>{featured.reading_minutes} min de leitura</span>
          </div>
          <span class="mt-5 text-sm font-semibold text-accent-400 transition group-hover:translate-x-0.5">Ler artigo →</span>
        </div>
      </a>

      {#if rest.length > 0}
        <h2 class="mt-12 text-xs font-semibold uppercase tracking-[0.18em] text-white/40 md:mt-14">Mais artigos</h2>
        <!-- 1 artigo: card horizontal na largura toda. 2: duas colunas. 3+: três colunas no desktop. -->
        <ul class="mt-4 grid gap-5 lg:gap-6 {rest.length === 2 ? 'sm:grid-cols-2' : rest.length > 2 ? 'sm:grid-cols-2 lg:grid-cols-3' : ''}">
          {#each rest as post (post.slug)}
            <li>
              <a
                href="/blog/{post.slug}"
                class="group flex h-full flex-col overflow-hidden rounded-2xl border border-white/5 bg-white/3 transition hover:border-accent-500/30 hover:bg-white/5 {rest.length === 1 ? 'md:flex-row' : ''}"
              >
                <div class="relative aspect-[16/9] shrink-0 overflow-hidden {rest.length === 1 ? 'md:aspect-auto md:min-h-[220px] md:w-[42%]' : ''}">
                  {#if post.cover_image_url}
                    <img
                      src={post.cover_image_url}
                      alt={post.cover_image_alt ?? ''}
                      class="absolute inset-0 h-full w-full object-cover transition duration-500 group-hover:scale-[1.03]"
                      loading="lazy"
                      decoding="async"
                    />
                  {:else}
                    <div class="cover-fallback absolute inset-0 flex items-end p-5" aria-hidden="true">
                      <span class="font-display text-lg font-semibold leading-tight text-white/90">{post.category ?? 'Blog do Bazarof'}</span>
                    </div>
                  {/if}
                </div>
                <div class="flex flex-1 flex-col p-5 {rest.length === 1 ? 'md:justify-center md:p-8' : ''}">
                  {#if post.category}
                    <span class="mb-2 w-fit rounded-full bg-accent-500/10 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-accent-400">{post.category}</span>
                  {/if}
                  <h3 class="font-display text-lg font-semibold leading-snug text-white transition group-hover:text-accent-300 {rest.length === 1 ? 'md:text-2xl' : ''}">
                    {post.title}
                  </h3>
                  {#if post.excerpt}
                    <p class="mt-2 line-clamp-3 text-sm leading-relaxed text-white/55">{post.excerpt}</p>
                  {/if}
                  <div class="mt-auto flex flex-wrap items-center gap-x-3 gap-y-1 pt-4 text-xs text-white/35 {rest.length === 1 ? 'md:mt-0' : ''}">
                    <span>{post.author_name}</span>
                    <span aria-hidden="true">·</span>
                    <time datetime={post.published_at}>{formatDateLongSP(post.published_at)}</time>
                    <span aria-hidden="true">·</span>
                    <span>{post.reading_minutes} min de leitura</span>
                  </div>
                </div>
              </a>
            </li>
          {/each}
        </ul>
      {/if}
    {/if}

  </div>
</section>

<style>
  /* Capa padrão para artigo sem imagem: gradiente da marca + "B" do logo ao fundo. */
  .cover-fallback {
    background:
      radial-gradient(120% 90% at 100% 0%, rgba(249, 115, 22, 0.55) 0%, rgba(249, 115, 22, 0) 55%),
      radial-gradient(90% 80% at 0% 100%, rgba(56, 189, 248, 0.18) 0%, rgba(56, 189, 248, 0) 60%),
      linear-gradient(135deg, #13243b 0%, #0b1829 100%);
  }
  .cover-fallback::before {
    content: 'B';
    position: absolute;
    right: 6%;
    top: 50%;
    transform: translateY(-50%);
    font-family: inherit;
    font-weight: 800;
    font-size: clamp(7rem, 16vw, 12rem);
    line-height: 1;
    color: rgba(255, 255, 255, 0.06);
  }
</style>
