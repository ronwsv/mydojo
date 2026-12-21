<!--
  Editor de artigo do blog da plataforma (bazarof.com.br/blog).
  Porte do editor das escolas (/app/artigos/[id]) para o painel super-admin:
  mesmo checklist de SEO/GEO, FAQ, capa e pré-visualização, mais o autor.
-->
<script lang="ts">
  import { onMount, tick } from 'svelte';
  import { page } from '$app/stores';
  import { goto, beforeNavigate } from '$app/navigation';
  import {
    BLOG_AUTHORS,
    getPlatformPost, updatePlatformPost, deletePlatformPost, publishPlatformPost,
    unpublishPlatformPost, previewPlatformPost, uploadBlogImage,
    type PlatformPostRead, type PlatformPostWrite, type FaqItem,
  } from '$lib/api/admin-blog';
  import { buildChecklist } from '$lib/util/seo-checklist';
  import { formatDateTimeSP } from '$lib/util/datetime';
  import { SITE_URL } from '$lib/seo/constants';

  const CATEGORIES = ['Cobrança', 'Contratos', 'Agenda', 'Gestão', 'Captação de alunos', 'Previsibilidade'];
  const CHECK_HINTS = {
    keyword: 'Defina o termo que um professor de idiomas digitaria no Google para achar este artigo.',
    internalLink: 'Inclua um link para outra página do site (ex.: [veja os preços](/precos) ou outro artigo do blog).',
  };

  $: postId = Number($page.params.id);

  let post: PlatformPostRead | null = null;
  let loading = true;
  let loadError = '';

  // Formulário (strings simples; null ↔ '' na hora de salvar)
  let title = '';
  let slug = '';
  let excerpt = '';
  let focusKeyword = '';
  let category = '';
  let authorName = '';
  let coverUrl = '';
  let coverAlt = '';
  let bodyMd = '';
  let faq: FaqItem[] = [];

  let saved = '';  // snapshot JSON do último estado salvo
  $: current = JSON.stringify({ title, slug, excerpt, focusKeyword, category, authorName, coverUrl, coverAlt, bodyMd, faq });
  $: dirty = !!post && current !== saved;

  let saving = false;
  let publishing = false;
  let actionError = '';
  let notice = '';  // feedback curto ("Rascunho salvo")

  let tab: 'write' | 'preview' = 'write';
  let previewHtml = '';
  let previewLoading = false;

  let coverUploading = false;
  let imageUploading = false;
  let textarea: HTMLTextAreaElement;
  let showHelp = false;

  $: slugLocked = !!post?.published_at;
  $: isPublished = post?.status === 'published';
  $: checks = buildChecklist(
    { title, excerpt, focusKeyword, bodyMd, faqCount: faq.filter((f) => f.q.trim() && f.a.trim()).length, coverUrl, coverAlt },
    SITE_URL,
    CHECK_HINTS,
  );
  $: okCount = checks.filter((c) => c.status === 'ok').length;

  // ---------------------------------------------------------------------------
  // Carregar / salvar
  // ---------------------------------------------------------------------------

  onMount(async () => {
    try {
      fill(await getPlatformPost(postId));
    } catch (e: any) {
      loadError = e?.status === 404 ? 'Artigo não encontrado.' : (e?.message ?? 'Erro ao carregar o artigo.');
    } finally {
      loading = false;
    }
  });

  function fill(p: PlatformPostRead) {
    post = p;
    title = p.title;
    slug = p.slug;
    excerpt = p.excerpt ?? '';
    focusKeyword = p.focus_keyword ?? '';
    category = p.category ?? '';
    authorName = p.author_name;
    coverUrl = p.cover_image_url ?? '';
    coverAlt = p.cover_image_alt ?? '';
    bodyMd = p.body_md;
    faq = p.faq.map((f) => ({ ...f }));
    saved = JSON.stringify({ title, slug, excerpt, focusKeyword, category, authorName, coverUrl, coverAlt, bodyMd, faq });
  }

  function payload(): PlatformPostWrite {
    const body: PlatformPostWrite = {
      title: title.trim(),
      excerpt: excerpt.trim() || null,
      focus_keyword: focusKeyword.trim() || null,
      category: category.trim() || null,
      cover_image_url: coverUrl.trim() || null,
      cover_image_alt: coverAlt.trim() || null,
      body_md: bodyMd,
      faq: faq.filter((f) => f.q.trim() && f.a.trim()).map((f) => ({ q: f.q.trim(), a: f.a.trim() })),
    };
    if (authorName.trim()) body.author_name = authorName.trim();
    if (!slugLocked && post && slug !== post.slug) body.slug = slug;
    return body;
  }

  function flash(msg: string) {
    notice = msg;
    setTimeout(() => { if (notice === msg) notice = ''; }, 4000);
  }

  /** Salva se houver alteração. Retorna false se falhou. */
  async function save(silent = false): Promise<boolean> {
    if (!post) return false;
    if (!dirty) return true;
    if (title.trim().length < 3) {
      actionError = 'O título precisa ter pelo menos 3 caracteres.';
      return false;
    }
    saving = true;
    actionError = '';
    try {
      fill(await updatePlatformPost(post.id, payload()));
      if (!silent) flash(isPublished ? 'Alterações publicadas (o site atualiza em até 1 minuto)' : 'Rascunho salvo');
      return true;
    } catch (e: any) {
      actionError = e?.message ?? 'Erro ao salvar.';
      return false;
    } finally {
      saving = false;
    }
  }

  async function handlePublish() {
    if (!post || !(await save(true))) return;
    publishing = true;
    actionError = '';
    try {
      fill(await publishPlatformPost(post.id));
      flash('Artigo publicado! O Bing foi avisado na hora; o Google encontra pelo sitemap.');
    } catch (e: any) {
      actionError = e?.message ?? 'Erro ao publicar.';
    } finally {
      publishing = false;
    }
  }

  async function handleUnpublish() {
    if (!post || !confirm('Tirar este artigo do ar? Ele volta a ser rascunho e o endereço continua reservado.')) return;
    publishing = true;
    actionError = '';
    try {
      fill(await unpublishPlatformPost(post.id));
      flash('Artigo despublicado');
    } catch (e: any) {
      actionError = e?.message ?? 'Erro ao despublicar.';
    } finally {
      publishing = false;
    }
  }

  async function handleDelete() {
    if (!post || !confirm(`Excluir definitivamente "${post.title}"? Não dá para desfazer.`)) return;
    try {
      await deletePlatformPost(post.id);
      saved = current;  // não perguntar sobre alterações ao sair
      goto('/admin/blog');
    } catch (e: any) {
      actionError = e?.message ?? 'Erro ao excluir.';
    }
  }

  async function openPreview() {
    tab = 'preview';
    if (!post || !(await save(true))) return;
    previewLoading = true;
    try {
      previewHtml = (await previewPlatformPost(post.id)).html;
    } catch (e: any) {
      actionError = e?.message ?? 'Erro ao gerar a pré-visualização.';
    } finally {
      previewLoading = false;
    }
  }

  // Ctrl/Cmd+S salva
  function onKeydown(e: KeyboardEvent) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
      e.preventDefault();
      save();
    }
  }

  function onBeforeUnload(e: BeforeUnloadEvent) {
    if (dirty) {
      e.preventDefault();
      e.returnValue = '';
    }
  }

  beforeNavigate(({ cancel }) => {
    if (dirty && !confirm('Há alterações não salvas. Sair mesmo assim?')) cancel();
  });

  // ---------------------------------------------------------------------------
  // Slug
  // ---------------------------------------------------------------------------

  function normalizeSlug() {
    slug = slug.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
      .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 120);
    if (!slug && post) slug = post.slug;
  }

  // ---------------------------------------------------------------------------
  // Barra de formatação (Markdown)
  // ---------------------------------------------------------------------------

  async function wrap(before: string, after = before, placeholder = 'texto') {
    const { selectionStart: s, selectionEnd: e } = textarea;
    const sel = bodyMd.slice(s, e) || placeholder;
    bodyMd = bodyMd.slice(0, s) + before + sel + after + bodyMd.slice(e);
    await tick();
    textarea.focus();
    textarea.setSelectionRange(s + before.length, s + before.length + sel.length);
  }

  async function prefixLines(prefix: string | ((i: number) => string)) {
    const { selectionStart: s, selectionEnd: e } = textarea;
    const lineStart = bodyMd.lastIndexOf('\n', s - 1) + 1;
    const block = bodyMd.slice(lineStart, e) || 'texto';
    const out = block.split('\n').map((l, i) => (typeof prefix === 'function' ? prefix(i) : prefix) + l).join('\n');
    bodyMd = bodyMd.slice(0, lineStart) + out + bodyMd.slice(Math.max(e, lineStart));
    await tick();
    textarea.focus();
    textarea.setSelectionRange(lineStart, lineStart + out.length);
  }

  async function insertLink() {
    const url = prompt('Endereço do link (ex.: https://... ou /precos):');
    if (url) await wrap('[', `](${url.trim()})`, 'texto do link');
  }

  async function insertAtCursor(text: string) {
    const s = textarea?.selectionStart ?? bodyMd.length;
    bodyMd = bodyMd.slice(0, s) + text + bodyMd.slice(s);
    await tick();
    textarea?.focus();
  }

  async function handleBodyImage(e: Event) {
    const input = e.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    imageUploading = true;
    try {
      const { url } = await uploadBlogImage(file);
      await insertAtCursor(`\n\n![Descreva a imagem](${url})\n\n`);
    } catch (err: any) {
      actionError = err?.message ?? 'Erro ao enviar a imagem.';
    } finally {
      imageUploading = false;
      input.value = '';
    }
  }

  async function handleCover(e: Event) {
    const input = e.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    coverUploading = true;
    try {
      coverUrl = (await uploadBlogImage(file)).url;
    } catch (err: any) {
      actionError = err?.message ?? 'Erro ao enviar a imagem.';
    } finally {
      coverUploading = false;
      input.value = '';
    }
  }

  // ---------------------------------------------------------------------------
  // FAQ
  // ---------------------------------------------------------------------------

  function addFaq() {
    faq = [...faq, { q: '', a: '' }];
  }

  function removeFaq(i: number) {
    faq = faq.filter((_, j) => j !== i);
  }

  function moveFaq(i: number, d: -1 | 1) {
    const j = i + d;
    if (j < 0 || j >= faq.length) return;
    const next = [...faq];
    [next[i], next[j]] = [next[j], next[i]];
    faq = next;
  }

  const inputCls = 'w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white placeholder-gray-500 focus:border-indigo-500 focus:outline-none';
  const card = 'rounded-xl border border-gray-800 bg-gray-900';
  const toolBtn = 'rounded px-2 py-1 text-xs font-semibold text-gray-300 hover:bg-gray-800 disabled:opacity-50';
</script>

<svelte:window on:keydown={onKeydown} on:beforeunload={onBeforeUnload} />
<svelte:head><title>{title || 'Artigo'} — Blog — Painel Admin</title></svelte:head>

<div class="min-h-screen bg-gray-950 p-6 text-gray-100">
  <div class="mx-auto max-w-6xl">
    <a href="/admin/blog" class="mb-4 inline-flex items-center gap-1 text-sm text-gray-400 hover:text-white">
      <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/></svg>
      Blog
    </a>

    {#if loading}
      <div class="flex justify-center py-20">
        <div class="h-8 w-8 animate-spin rounded-full border-4 border-indigo-500 border-t-transparent"></div>
      </div>
    {:else if loadError || !post}
      <div class="rounded-lg border border-red-700 bg-red-900/30 p-4 text-red-300">{loadError}</div>
    {:else}
      <div class="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">

        <!-- ===================== Coluna principal ===================== -->
        <div class="min-w-0 space-y-5">
          <div class="space-y-4 {card} p-5">
            <div>
              <label for="title" class="block text-sm font-medium text-gray-300">Título</label>
              <input id="title" type="text" bind:value={title} maxlength="200"
                class="mt-1 w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-lg font-semibold text-white focus:border-indigo-500 focus:outline-none" />
            </div>
            <div>
              <label for="excerpt" class="block text-sm font-medium text-gray-300">
                Resumo <span class="font-normal text-gray-500">(aparece no Google embaixo do título)</span>
              </label>
              <textarea id="excerpt" rows="2" bind:value={excerpt} maxlength="300"
                placeholder="Em uma ou duas frases: o que o leitor vai aprender e para quem é."
                class="mt-1 resize-y {inputCls}"></textarea>
              <p class="mt-1 text-right text-xs
                        {excerpt.length >= 120 && excerpt.length <= 160 ? 'text-green-400' : 'text-gray-500'}">
                {excerpt.length} caracteres · ideal 120–160
              </p>
            </div>
          </div>

          <!-- Corpo -->
          <div class={card}>
            <div class="flex items-center justify-between border-b border-gray-800 px-3">
              <div class="flex">
                <button on:click={() => (tab = 'write')}
                  class="border-b-2 px-3 py-2.5 text-sm font-medium transition
                         {tab === 'write' ? 'border-indigo-500 text-indigo-300' : 'border-transparent text-gray-400 hover:text-white'}">
                  Escrever
                </button>
                <button on:click={openPreview}
                  class="border-b-2 px-3 py-2.5 text-sm font-medium transition
                         {tab === 'preview' ? 'border-indigo-500 text-indigo-300' : 'border-transparent text-gray-400 hover:text-white'}">
                  Pré-visualizar
                </button>
              </div>
              <span class="text-xs text-gray-500">{post.word_count && !dirty ? `${post.word_count} palavras · ${post.reading_minutes} min de leitura` : ''}</span>
            </div>

            {#if tab === 'write'}
              <div class="flex flex-wrap items-center gap-0.5 border-b border-gray-800 px-2 py-1.5">
                <button type="button" class={toolBtn} title="Subtítulo" on:click={() => prefixLines('## ')}>Subtítulo</button>
                <button type="button" class={toolBtn} title="Subtítulo menor" on:click={() => prefixLines('### ')}>Subtítulo menor</button>
                <span class="mx-1 h-4 w-px bg-gray-700"></span>
                <button type="button" class="{toolBtn} font-bold" title="Negrito" on:click={() => wrap('**')}>N</button>
                <button type="button" class="{toolBtn} italic" title="Itálico" on:click={() => wrap('*')}>I</button>
                <button type="button" class={toolBtn} title="Link" on:click={insertLink}>Link</button>
                <span class="mx-1 h-4 w-px bg-gray-700"></span>
                <button type="button" class={toolBtn} title="Lista" on:click={() => prefixLines('- ')}>• Lista</button>
                <button type="button" class={toolBtn} title="Lista numerada" on:click={() => prefixLines((i) => `${i + 1}. `)}>1. Lista</button>
                <button type="button" class={toolBtn} title="Citação" on:click={() => prefixLines('> ')}>“ Citação</button>
                <label class="{toolBtn} cursor-pointer" title="Inserir imagem">
                  {imageUploading ? 'Enviando…' : 'Imagem'}
                  <input type="file" accept="image/png,image/jpeg,image/webp" class="hidden" on:change={handleBodyImage} disabled={imageUploading} />
                </label>
                <button type="button" class="{toolBtn} ml-auto font-normal text-gray-500" on:click={() => (showHelp = !showHelp)}>
                  Como formatar?
                </button>
              </div>
              {#if showHelp}
                <div class="border-b border-gray-800 bg-gray-800/40 px-4 py-3 text-xs leading-relaxed text-gray-400">
                  <p><code>## Subtítulo</code> no começo da linha cria um subtítulo. <code>**negrito**</code>, <code>*itálico*</code>.</p>
                  <p><code>- item</code> cria lista; <code>1. item</code> lista numerada; <code>&gt; texto</code> citação.</p>
                  <p><code>[texto](https://endereco)</code> cria link. Deixe uma linha em branco entre parágrafos.</p>
                </div>
              {/if}
              <textarea bind:this={textarea} bind:value={bodyMd} rows="26" spellcheck="true"
                placeholder="Comece com 2 ou 3 frases que respondam direto à pergunta do título.&#10;&#10;## Primeiro subtítulo&#10;&#10;Desenvolva a ideia..."
                class="block w-full resize-y rounded-b-xl border-0 bg-gray-900 px-5 py-4 font-mono text-sm leading-relaxed text-gray-100 placeholder-gray-600 focus:outline-none focus:ring-0"></textarea>
            {:else}
              <div class="p-3">
                {#if previewLoading || saving}
                  <div class="flex justify-center py-24">
                    <div class="h-7 w-7 animate-spin rounded-full border-4 border-indigo-500 border-t-transparent"></div>
                  </div>
                {:else if previewHtml}
                  <!-- Mesmo fundo e mesma classe da página pública. O HTML vem
                       sanitizado pelo backend (nh3). -->
                  <div class="max-h-[75vh] overflow-auto rounded-lg bg-[#0b1829] px-6 py-10">
                    <div class="mx-auto max-w-2xl">
                      <h1 class="font-display text-[2rem] font-semibold leading-[1.15] text-white">{title}</h1>
                      <p class="mt-3 text-sm text-white/35">{authorName}</p>
                      {#if coverUrl}
                        <img src={coverUrl} alt={coverAlt} class="mt-8 aspect-[1200/630] w-full rounded-2xl object-cover" />
                      {/if}
                      <div class="prose-bazarof mt-8">{@html previewHtml}</div>
                      {#if faq.some((f) => f.q.trim() && f.a.trim())}
                        <h2 class="mt-12 text-2xl font-semibold text-white">Perguntas frequentes</h2>
                        {#each faq.filter((f) => f.q.trim() && f.a.trim()) as item}
                          <div class="mt-3 rounded-2xl border border-white/5 p-5">
                            <h3 class="font-semibold text-white/90">{item.q}</h3>
                            <p class="mt-2 whitespace-pre-line text-sm text-white/60">{item.a}</p>
                          </div>
                        {/each}
                      {/if}
                    </div>
                  </div>
                {/if}
              </div>
            {/if}
          </div>

          <!-- FAQ -->
          <div class="{card} p-5">
            <div class="mb-3">
              <h2 class="text-sm font-semibold text-white">Perguntas frequentes</h2>
              <p class="text-xs text-gray-500">Perguntas reais de professores, com respostas curtas. Aparecem no fim do artigo e ajudam o texto a ser citado por IAs.</p>
            </div>
            <div class="space-y-3">
              {#each faq as item, i}
                <div class="rounded-lg border border-gray-800 p-3">
                  <div class="flex items-start gap-2">
                    <div class="min-w-0 flex-1 space-y-2">
                      <input type="text" bind:value={item.q} maxlength="300" placeholder="Pergunta" class={inputCls} />
                      <textarea rows="2" bind:value={item.a} maxlength="3000" placeholder="Resposta (2 a 4 frases)" class="resize-y {inputCls}"></textarea>
                    </div>
                    <div class="flex flex-col gap-1">
                      <button type="button" class={toolBtn} title="Subir" on:click={() => moveFaq(i, -1)} disabled={i === 0}>↑</button>
                      <button type="button" class={toolBtn} title="Descer" on:click={() => moveFaq(i, 1)} disabled={i === faq.length - 1}>↓</button>
                      <button type="button" class="{toolBtn} text-red-400" title="Remover" on:click={() => removeFaq(i)}>✕</button>
                    </div>
                  </div>
                </div>
              {/each}
            </div>
            <button type="button" on:click={addFaq} disabled={faq.length >= 15}
              class="mt-3 rounded-lg border border-dashed border-gray-700 px-3 py-2 text-sm text-gray-400 transition hover:border-gray-500 disabled:opacity-50">
              + Adicionar pergunta
            </button>
          </div>
        </div>

        <!-- ===================== Coluna lateral ===================== -->
        <aside class="space-y-5 lg:sticky lg:top-4 lg:self-start">
          <!-- Status e ações -->
          <div class="space-y-3 {card} p-5">
            <div class="flex items-center gap-2 text-sm">
              <span class="inline-block h-2 w-2 rounded-full {isPublished ? 'bg-green-500' : 'bg-gray-500'}"></span>
              <span class="font-medium {isPublished ? 'text-green-300' : 'text-gray-300'}">{isPublished ? 'Publicado' : 'Rascunho'}</span>
              {#if dirty}<span class="ml-auto text-xs text-amber-400">alterações não salvas</span>{/if}
            </div>
            {#if isPublished && post.published_at}
              <p class="text-xs text-gray-500">No ar desde {formatDateTimeSP(post.published_at)}</p>
            {/if}
            {#if post.content_updated_at}
              <p class="text-xs text-gray-500">Atualizado em {formatDateTimeSP(post.content_updated_at)}</p>
            {/if}

            {#if actionError}
              <div class="rounded-lg border border-red-700 bg-red-900/30 px-3 py-2 text-xs text-red-300">{actionError}</div>
            {/if}
            {#if notice}
              <div class="rounded-lg bg-green-900/30 px-3 py-2 text-xs text-green-300">{notice}</div>
            {/if}

            <div class="flex flex-col gap-2">
              {#if isPublished}
                <button on:click={() => save()} disabled={saving || !dirty}
                  class="flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-50">
                  {#if saving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"></span>{/if}
                  Atualizar no site
                </button>
                {#if post.public_url}
                  <a href={post.public_url} target="_blank" rel="noopener noreferrer"
                    class="rounded-lg border border-gray-700 px-4 py-2 text-center text-sm font-medium text-gray-300 transition hover:bg-gray-800">
                    Ver no site ↗
                  </a>
                {/if}
                <button on:click={handleUnpublish} disabled={publishing}
                  class="rounded-lg px-4 py-2 text-sm font-medium text-amber-400 transition hover:bg-amber-900/20 disabled:opacity-50">
                  Despublicar
                </button>
              {:else}
                <button on:click={handlePublish} disabled={publishing || saving}
                  class="flex items-center justify-center gap-2 rounded-lg bg-green-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-green-700 disabled:opacity-50">
                  {#if publishing}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"></span>{/if}
                  Publicar
                </button>
                <button on:click={() => save()} disabled={saving || !dirty}
                  class="rounded-lg border border-gray-700 px-4 py-2 text-sm font-medium text-gray-300 transition hover:bg-gray-800 disabled:opacity-50">
                  {saving ? 'Salvando…' : 'Salvar rascunho'}
                </button>
              {/if}
            </div>
            <p class="text-center text-xs text-gray-600">Ctrl+S salva</p>
          </div>

          <!-- Checklist -->
          <div class="{card} p-5">
            <div class="mb-3 flex items-center justify-between">
              <h2 class="text-sm font-semibold text-white">Checklist Google e IA</h2>
              <span class="text-xs font-medium {okCount === checks.length ? 'text-green-400' : 'text-gray-500'}">{okCount}/{checks.length}</span>
            </div>
            <ul class="space-y-2.5">
              {#each checks as c (c.id)}
                <li class="flex gap-2 text-xs">
                  <span class="mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px] font-bold
                               {c.status === 'ok' ? 'bg-green-900/50 text-green-300' : c.status === 'warn' ? 'bg-amber-900/50 text-amber-300' : 'bg-red-900/50 text-red-300'}">
                    {c.status === 'ok' ? '✓' : '!'}
                  </span>
                  <div>
                    <p class="font-medium text-gray-200">{c.label}</p>
                    {#if c.status !== 'ok'}<p class="mt-0.5 text-gray-500">{c.hint}</p>{/if}
                  </div>
                </li>
              {/each}
            </ul>
          </div>

          <!-- Configurações -->
          <div class="space-y-4 {card} p-5">
            <h2 class="text-sm font-semibold text-white">Configurações</h2>

            <div>
              <label for="author" class="block text-xs font-medium text-gray-300">Autor</label>
              <input id="author" type="text" list="author-options" bind:value={authorName} maxlength="120" class="mt-1 {inputCls}" />
              <datalist id="author-options">
                {#each BLOG_AUTHORS as a}<option value={a}></option>{/each}
              </datalist>
              <p class="mt-1 text-xs text-gray-500">Uma pessoa real assinando pesa mais para o Google e para as IAs.</p>
            </div>

            <div>
              <label for="kw" class="block text-xs font-medium text-gray-300">Palavra-chave principal</label>
              <input id="kw" type="text" bind:value={focusKeyword} maxlength="100" placeholder="Ex.: cobrar aluno atrasado" class="mt-1 {inputCls}" />
              <p class="mt-1 text-xs text-gray-500">O termo que o professor digitaria no Google.</p>
            </div>

            <div>
              <label for="cat" class="block text-xs font-medium text-gray-300">Categoria</label>
              <input id="cat" type="text" list="cat-options" bind:value={category} maxlength="60" class="mt-1 {inputCls}" />
              <datalist id="cat-options">
                {#each CATEGORIES as c}<option value={c}></option>{/each}
              </datalist>
            </div>

            <div>
              <label for="slug" class="block text-xs font-medium text-gray-300">Endereço</label>
              <p class="mt-1 break-all text-xs text-gray-500">{SITE_URL}/blog/</p>
              <input id="slug" type="text" bind:value={slug} on:blur={normalizeSlug} disabled={slugLocked} maxlength="120"
                class="mt-1 font-mono {inputCls} disabled:opacity-60" />
              {#if slugLocked}
                <p class="mt-1 text-xs text-gray-500">Fixo depois da primeira publicação, para não quebrar links já compartilhados.</p>
              {/if}
            </div>

            <div>
              <span class="block text-xs font-medium text-gray-300">Imagem de capa</span>
              {#if coverUrl}
                <img src={coverUrl} alt={coverAlt} class="mt-2 aspect-video w-full rounded-lg object-cover" />
              {/if}
              <div class="mt-2 flex gap-2">
                <label class="cursor-pointer rounded-lg border border-gray-700 px-3 py-1.5 text-xs font-medium text-gray-300 transition hover:bg-gray-800">
                  {coverUploading ? 'Enviando…' : coverUrl ? 'Trocar' : 'Enviar imagem'}
                  <input type="file" accept="image/png,image/jpeg,image/webp" class="hidden" on:change={handleCover} disabled={coverUploading} />
                </label>
                {#if coverUrl}
                  <button type="button" on:click={() => { coverUrl = ''; coverAlt = ''; }}
                    class="rounded-lg px-3 py-1.5 text-xs font-medium text-red-400 hover:bg-red-900/20">Remover</button>
                {/if}
              </div>
              <p class="mt-1 text-xs text-gray-500">Horizontal, ideal 1200×630. Vira a imagem do link no LinkedIn e no WhatsApp; sem capa, usa a imagem padrão do site.</p>
              {#if coverUrl}
                <input type="text" bind:value={coverAlt} maxlength="200" placeholder="Descreva a imagem" class="mt-2 {inputCls}" />
              {/if}
            </div>
          </div>

          <button on:click={handleDelete} class="w-full rounded-lg px-4 py-2 text-xs font-medium text-red-400 transition hover:bg-red-900/20">
            Excluir artigo
          </button>
        </aside>
      </div>
    {/if}
  </div>
</div>
