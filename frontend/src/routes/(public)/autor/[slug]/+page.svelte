<script lang="ts">
  import SeoHead from '$lib/components/seo/SeoHead.svelte';
  import { breadcrumbListSchema, profilePageSchema } from '$lib/seo/schemas';
  import { formatDateLongSP } from '$lib/util/datetime';

  export let data;
  $: f = data.founder;
  $: posts = data.posts;

  $: schemas = [
    profilePageSchema(f),
    breadcrumbListSchema([
      { name: 'Início', path: '/' },
      { name: 'Blog', path: '/blog' },
      { name: f.name, path: `/autor/${f.slug}` },
    ]),
  ];

  // Descrição para o Google: até ~155 caracteres, cortando em palavra inteira.
  function metaDescription(text: string): string {
    if (text.length <= 155) return text;
    return text.slice(0, 152).replace(/\s+\S*$/, '') + '…';
  }

  function linkLabel(url: string): string {
    if (url.includes('linkedin.com')) return 'LinkedIn';
    if (url.includes('instagram.com')) return 'Instagram';
    return 'Perfil';
  }
</script>

<SeoHead
  title="{f.name} — {f.jobTitle} | Bazarof"
  description={metaDescription(f.bio[0])}
  path="/autor/{f.slug}"
  ogImage={f.image}
  ogImageAlt={f.name}
  {schemas}
/>

<div class="bg-[#0b1829] pb-20 pt-10 md:pt-14">
  <div class="mx-auto max-w-7xl px-4 sm:px-6">

    <nav aria-label="Trilha de navegação" class="text-sm text-white/40">
      <a href="/blog" class="transition hover:text-accent-400">← Blog</a>
      <span aria-hidden="true" class="mx-1.5">·</span>
      <span>Autor</span>
    </nav>

    <header class="mt-8 grid items-start gap-8 md:grid-cols-[auto_minmax(0,1fr)] md:gap-10">
      <img
        src={f.image}
        alt={f.name}
        width="160"
        height="160"
        class="h-28 w-28 rounded-full object-cover ring-2 ring-accent-500/30 md:h-40 md:w-40"
      />
      <div class="min-w-0 max-w-3xl">
        <p class="text-xs font-semibold uppercase tracking-[0.2em] text-accent-500">{f.jobTitle}</p>
        <h1 class="mt-2 font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
          {f.name}
        </h1>
        <p class="mt-2 text-sm text-white/45">{f.role}</p>
        <div class="mt-5 space-y-4 text-base leading-relaxed text-white/65">
          {#each f.bio as paragraph}
            <p>{paragraph}</p>
          {/each}
        </div>
        {#if f.sameAs.length}
          <div class="mt-6 flex flex-wrap gap-3">
            {#each f.sameAs as url}
              <a
                href={url}
                target="_blank"
                rel="me noopener noreferrer"
                class="rounded-lg border border-white/15 px-4 py-2 text-sm font-medium text-white/80 transition hover:border-white/30 hover:text-white"
              >
                {linkLabel(url)} ↗
              </a>
            {/each}
          </div>
        {/if}
      </div>
    </header>

    <section class="mt-16" aria-labelledby="artigos-titulo">
      <h2 id="artigos-titulo" class="text-xs font-semibold uppercase tracking-[0.2em] text-white/40">
        Artigos de {f.name.split(' ')[0]}
      </h2>
      {#if posts.length}
        <ul class="mt-5 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {#each posts as post (post.slug)}
            <li>
              <a
                href="/blog/{post.slug}"
                class="group flex h-full flex-col overflow-hidden rounded-2xl border border-white/5 bg-white/3 transition hover:border-accent-500/30 hover:bg-white/5"
              >
                <div class="relative aspect-[1200/630] overflow-hidden">
                  {#if post.cover_image_url}
                    <img
                      src={post.cover_image_url}
                      alt={post.cover_image_alt ?? ''}
                      loading="lazy"
                      width="1200"
                      height="630"
                      class="absolute inset-0 h-full w-full object-cover transition duration-500 group-hover:scale-105"
                    />
                  {:else}
                    <div class="cover-fallback absolute inset-0" aria-hidden="true"></div>
                  {/if}
                </div>
                <div class="flex flex-1 flex-col p-5">
                  {#if post.category}
                    <span class="mb-2 w-fit rounded-full bg-accent-500/10 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-accent-400">{post.category}</span>
                  {/if}
                  <h3 class="font-display text-lg font-semibold leading-snug text-white transition group-hover:text-accent-300">{post.title}</h3>
                  <p class="mt-auto pt-4 text-xs text-white/35">
                    <time datetime={post.published_at}>{formatDateLongSP(post.published_at)}</time>
                    · {post.reading_minutes} min de leitura
                  </p>
                </div>
              </a>
            </li>
          {/each}
        </ul>
      {:else}
        <p class="mt-5 text-sm text-white/50">Os artigos aparecem aqui assim que forem publicados.</p>
      {/if}
    </section>

  </div>
</div>

<style>
  .cover-fallback {
    background:
      radial-gradient(120% 90% at 100% 0%, rgba(249, 115, 22, 0.55) 0%, rgba(249, 115, 22, 0) 55%),
      radial-gradient(90% 80% at 0% 100%, rgba(56, 189, 248, 0.18) 0%, rgba(56, 189, 248, 0) 60%),
      linear-gradient(135deg, #13243b 0%, #0b1829 100%);
  }
</style>
