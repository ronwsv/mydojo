<script lang="ts">
  import { onMount, tick } from 'svelte';
  import { page } from '$app/stores';
  import { goto, beforeNavigate } from '$app/navigation';
  import { currentTenant } from '$lib/stores/tenant';
  import { toast } from '$lib/stores/toast';
  import {
    getPost, updatePost, deletePost, publishPost, unpublishPost, getPostPreviewHtml,
    type PostRead, type PostWrite, type FaqItem,
  } from '$lib/api/site-posts';
  import { uploadImage } from '$lib/api/site';
  import { buildChecklist } from '$lib/util/seo-checklist';
  import { formatDateTimeSP } from '$lib/util/datetime';

  const CATEGORIES = ['Executivos', 'Carreiras jurídicas', 'Empresas', 'Comunicação em inglês', 'Comunicação em espanhol'];

  $: postId = Number($page.params.id);
  $: siteUrl = $currentTenant?.public_site_url ?? null;

  let post: PostRead | null = null;
  let loading = true;
  let loadError = '';

  // Formulário (strings simples; null ↔ '' na hora de salvar)
  let title = '';
  let slug = '';
  let excerpt = '';
  let focusKeyword = '';
  let category = '';
  let coverUrl = '';
  let coverAlt = '';
  let bodyMd = '';
  let faq: FaqItem[] = [];

  let saved = '';  // snapshot JSON do último estado salvo
  $: current = JSON.stringify({ title, slug, excerpt, focusKeyword, category, coverUrl, coverAlt, bodyMd, faq });
  $: dirty = !!post && current !== saved;

  let saving = false;
  let publishing = false;
  let actionError = '';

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
    siteUrl,
  );
  $: okCount = checks.filter((c) => c.status === 'ok').length;

  // ---------------------------------------------------------------------------
  // Carregar / salvar
  // ---------------------------------------------------------------------------

  onMount(async () => {
    try {
      fill(await getPost(postId));
    } catch (e: any) {
      loadError = e?.status === 404 ? 'Artigo não encontrado.' : (e?.message ?? 'Erro ao carregar o artigo.');
    } finally {
      loading = false;
    }
  });

  function fill(p: PostRead) {
    post = p;
    title = p.title;
    slug = p.slug;
    excerpt = p.excerpt ?? '';
    focusKeyword = p.focus_keyword ?? '';
    category = p.category ?? '';
    coverUrl = p.cover_image_url ?? '';
    coverAlt = p.cover_image_alt ?? '';
    bodyMd = p.body_md;
    faq = p.faq.map((f) => ({ ...f }));
    saved = JSON.stringify({ title, slug, excerpt, focusKeyword, category, coverUrl, coverAlt, bodyMd, faq });
  }

  function payload(): PostWrite {
    const body: PostWrite = {
      title: title.trim(),
      excerpt: excerpt.trim() || null,
      focus_keyword: focusKeyword.trim() || null,
      category: category.trim() || null,
      cover_image_url: coverUrl.trim() || null,
      cover_image_alt: coverAlt.trim() || null,
      body_md: bodyMd,
      faq: faq.filter((f) => f.q.trim() && f.a.trim()).map((f) => ({ q: f.q.trim(), a: f.a.trim() })),
    };
    if (!slugLocked && post && slug !== post.slug) body.slug = slug;
    return body;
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
      fill(await updatePost(post.id, payload()));
      if (!silent) toast.success(isPublished ? 'Alterações publicadas no site' : 'Rascunho salvo');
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
      fill(await publishPost(post.id));
      toast.success('Artigo publicado! O Bing foi avisado na hora; o Google encontra pelo sitemap.');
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
      fill(await unpublishPost(post.id));
      toast.info('Artigo despublicado');
    } catch (e: any) {
      actionError = e?.message ?? 'Erro ao despublicar.';
    } finally {
      publishing = false;
    }
  }

  async function handleDelete() {
    if (!post || !confirm(`Excluir definitivamente "${post.title}"? Não dá para desfazer.`)) return;
    try {
      await deletePost(post.id);
      saved = current;  // não perguntar sobre alterações ao sair
      toast.info('Artigo excluído');
      goto('/app/artigos');
    } catch (e: any) {
      actionError = e?.message ?? 'Erro ao excluir.';
    }
  }

  async function openPreview() {
    tab = 'preview';
    if (!post || !(await save(true))) return;
    previewLoading = true;
    try {
      previewHtml = await getPostPreviewHtml(post.id);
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
    const url = prompt('Endereço do link (ex.: https://... ou /#programas):');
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
      const { url } = await uploadImage(file);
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
      coverUrl = (await uploadImage(file)).url;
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

  const inputCls = 'w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500';
  const toolBtn = 'rounded px-2 py-1 text-xs font-semibold text-gray-600 hover:bg-gray-100 disabled:opacity-50';
</script>

<svelte:window on:keydown={onKeydown} on:beforeunload={onBeforeUnload} />
<svelte:head><title>{title || 'Artigo'} — Bazarof</title></svelte:head>

<div class="mx-auto max-w-6xl">
  <a href="/app/artigos" class="mb-4 inline-flex items-center gap-1 text-sm text-gray-500 hover:text-gray-800">
    <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/></svg>
    Artigos
  </a>

  {#if loading}
    <div class="flex items-center justify-center py-16">
      <div class="h-7 w-7 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div>
    </div>
  {:else if loadError || !post}
    <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{loadError}</div>
  {:else}
    <div class="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">

      <!-- ===================== Coluna principal ===================== -->
      <div class="min-w-0 space-y-5">
        <div class="space-y-4 rounded-2xl bg-white p-5 shadow-sm">
          <div>
            <label for="title" class="block text-sm font-medium text-gray-700">Título</label>
            <input id="title" type="text" bind:value={title} maxlength="200"
              class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-lg font-semibold text-gray-900 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
          </div>
          <div>
            <label for="excerpt" class="block text-sm font-medium text-gray-700">
              Resumo <span class="font-normal text-gray-400">(aparece no Google embaixo do título)</span>
            </label>
            <textarea id="excerpt" rows="2" bind:value={excerpt} maxlength="300"
              placeholder="Em uma ou duas frases: o que o leitor vai aprender e para quem é."
              class="mt-1 resize-y {inputCls}"></textarea>
            <p class="mt-1 text-right text-xs
                      {excerpt.length >= 120 && excerpt.length <= 160 ? 'text-green-600' : 'text-gray-400'}">
              {excerpt.length} caracteres · ideal 120–160
            </p>
          </div>
        </div>

        <!-- Corpo -->
        <div class="rounded-2xl bg-white shadow-sm">
          <div class="flex items-center justify-between border-b border-gray-100 px-3">
            <div class="flex">
              <button on:click={() => (tab = 'write')}
                class="border-b-2 px-3 py-2.5 text-sm font-medium transition
                       {tab === 'write' ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-800'}">
                Escrever
              </button>
              <button on:click={openPreview}
                class="border-b-2 px-3 py-2.5 text-sm font-medium transition
                       {tab === 'preview' ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-800'}">
                Pré-visualizar
              </button>
            </div>
            <span class="text-xs text-gray-400">{post.word_count && !dirty ? `${post.reading_minutes} min de leitura` : ''}</span>
          </div>

          {#if tab === 'write'}
            <div class="flex flex-wrap items-center gap-0.5 border-b border-gray-100 px-2 py-1.5">
              <button type="button" class={toolBtn} title="Subtítulo" on:click={() => prefixLines('## ')}>Subtítulo</button>
              <button type="button" class={toolBtn} title="Subtítulo menor" on:click={() => prefixLines('### ')}>Subtítulo menor</button>
              <span class="mx-1 h-4 w-px bg-gray-200"></span>
              <button type="button" class="{toolBtn} font-bold" title="Negrito" on:click={() => wrap('**')}>N</button>
              <button type="button" class="{toolBtn} italic" title="Itálico" on:click={() => wrap('*')}>I</button>
              <button type="button" class={toolBtn} title="Link" on:click={insertLink}>Link</button>
              <span class="mx-1 h-4 w-px bg-gray-200"></span>
              <button type="button" class={toolBtn} title="Lista" on:click={() => prefixLines('- ')}>• Lista</button>
              <button type="button" class={toolBtn} title="Lista numerada" on:click={() => prefixLines((i) => `${i + 1}. `)}>1. Lista</button>
              <button type="button" class={toolBtn} title="Citação" on:click={() => prefixLines('> ')}>“ Citação</button>
              <label class="{toolBtn} cursor-pointer" title="Inserir imagem">
                {imageUploading ? 'Enviando…' : 'Imagem'}
                <input type="file" accept="image/png,image/jpeg,image/webp" class="hidden" on:change={handleBodyImage} disabled={imageUploading} />
              </label>
              <button type="button" class="{toolBtn} ml-auto font-normal text-gray-400" on:click={() => (showHelp = !showHelp)}>
                Como formatar?
              </button>
            </div>
            {#if showHelp}
              <div class="border-b border-gray-100 bg-gray-50 px-4 py-3 text-xs leading-relaxed text-gray-600">
                <p><code>## Subtítulo</code> no começo da linha cria um subtítulo. <code>**negrito**</code>, <code>*itálico*</code>.</p>
                <p><code>- item</code> cria lista; <code>1. item</code> lista numerada; <code>&gt; texto</code> citação.</p>
                <p><code>[texto](https://endereco)</code> cria link. Deixe uma linha em branco entre parágrafos.</p>
              </div>
            {/if}
            <textarea bind:this={textarea} bind:value={bodyMd} rows="26" spellcheck="true"
              placeholder="Comece com 2 ou 3 frases que respondam direto à pergunta do título.&#10;&#10;## Primeiro subtítulo&#10;&#10;Desenvolva a ideia..."
              class="block w-full resize-y rounded-b-2xl border-0 px-5 py-4 font-mono text-sm leading-relaxed text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-0"></textarea>
          {:else}
            <div class="p-3">
              {#if previewLoading || saving}
                <div class="flex items-center justify-center py-24">
                  <div class="h-7 w-7 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div>
                </div>
              {:else if previewHtml}
                <iframe title="Pré-visualização do artigo" srcdoc={previewHtml} sandbox=""
                  class="h-[75vh] w-full rounded-xl border border-gray-100"></iframe>
              {/if}
            </div>
          {/if}
        </div>

        <!-- FAQ -->
        <div class="rounded-2xl bg-white p-5 shadow-sm">
          <div class="mb-3 flex items-center justify-between">
            <div>
              <h2 class="text-sm font-semibold text-gray-900">Perguntas frequentes</h2>
              <p class="text-xs text-gray-500">Perguntas reais de clientes, com respostas curtas. Aparecem no fim do artigo e ajudam o texto a ser citado por IAs.</p>
            </div>
          </div>
          <div class="space-y-3">
            {#each faq as item, i}
              <div class="rounded-xl border border-gray-100 p-3">
                <div class="flex items-start gap-2">
                  <div class="min-w-0 flex-1 space-y-2">
                    <input type="text" bind:value={item.q} maxlength="300" placeholder="Pergunta" class={inputCls} />
                    <textarea rows="2" bind:value={item.a} maxlength="3000" placeholder="Resposta (2 a 4 frases)" class="resize-y {inputCls}"></textarea>
                  </div>
                  <div class="flex flex-col gap-1">
                    <button type="button" class={toolBtn} title="Subir" on:click={() => moveFaq(i, -1)} disabled={i === 0}>↑</button>
                    <button type="button" class={toolBtn} title="Descer" on:click={() => moveFaq(i, 1)} disabled={i === faq.length - 1}>↓</button>
                    <button type="button" class="{toolBtn} text-red-500" title="Remover" on:click={() => removeFaq(i)}>✕</button>
                  </div>
                </div>
              </div>
            {/each}
          </div>
          <button type="button" on:click={addFaq} disabled={faq.length >= 15}
            class="mt-3 rounded-lg border border-dashed border-gray-300 px-3 py-2 text-sm text-gray-600 transition hover:border-gray-400 disabled:opacity-50">
            + Adicionar pergunta
          </button>
        </div>
      </div>

      <!-- ===================== Coluna lateral ===================== -->
      <aside class="space-y-5 lg:sticky lg:top-4 lg:self-start">
        <!-- Status e ações -->
        <div class="space-y-3 rounded-2xl bg-white p-5 shadow-sm">
          <div class="flex items-center gap-2 text-sm">
            <span class="inline-block h-2 w-2 rounded-full {isPublished ? 'bg-green-500' : 'bg-gray-400'}"></span>
            <span class="font-medium {isPublished ? 'text-green-700' : 'text-gray-600'}">{isPublished ? 'Publicado' : 'Rascunho'}</span>
            {#if dirty}<span class="ml-auto text-xs text-amber-600">alterações não salvas</span>{/if}
          </div>
          {#if isPublished && post.published_at}
            <p class="text-xs text-gray-500">No ar desde {formatDateTimeSP(post.published_at)}</p>
          {/if}

          {#if actionError}
            <div class="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-600 ring-1 ring-red-200">{actionError}</div>
          {/if}

          <div class="flex flex-col gap-2">
            {#if isPublished}
              <button on:click={() => save()} disabled={saving || !dirty}
                class="flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-blue-700 disabled:opacity-50">
                {#if saving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"></span>{/if}
                Atualizar no site
              </button>
              {#if post.public_url}
                <a href={post.public_url} target="_blank" rel="noopener noreferrer"
                  class="rounded-lg border border-gray-200 px-4 py-2 text-center text-sm font-medium text-gray-700 transition hover:bg-gray-50">
                  Ver no site
                </a>
              {/if}
              <button on:click={handleUnpublish} disabled={publishing}
                class="rounded-lg px-4 py-2 text-sm font-medium text-amber-700 transition hover:bg-amber-50 disabled:opacity-50">
                Despublicar
              </button>
            {:else}
              <button on:click={handlePublish} disabled={publishing || saving}
                class="flex items-center justify-center gap-2 rounded-lg bg-green-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-green-700 disabled:opacity-50">
                {#if publishing}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"></span>{/if}
                Publicar
              </button>
              <button on:click={() => save()} disabled={saving || !dirty}
                class="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-700 transition hover:bg-gray-50 disabled:opacity-50">
                {saving ? 'Salvando…' : 'Salvar rascunho'}
              </button>
            {/if}
          </div>
          <p class="text-center text-xs text-gray-400">Ctrl+S salva</p>
        </div>

        <!-- Checklist -->
        <div class="rounded-2xl bg-white p-5 shadow-sm">
          <div class="mb-3 flex items-center justify-between">
            <h2 class="text-sm font-semibold text-gray-900">Checklist Google e IA</h2>
            <span class="text-xs font-medium {okCount === checks.length ? 'text-green-600' : 'text-gray-500'}">{okCount}/{checks.length}</span>
          </div>
          <ul class="space-y-2.5">
            {#each checks as c (c.id)}
              <li class="flex gap-2 text-xs">
                <span class="mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px] font-bold
                             {c.status === 'ok' ? 'bg-green-100 text-green-700' : c.status === 'warn' ? 'bg-amber-100 text-amber-700' : 'bg-red-100 text-red-700'}">
                  {c.status === 'ok' ? '✓' : '!'}
                </span>
                <div>
                  <p class="font-medium text-gray-800">{c.label}</p>
                  {#if c.status !== 'ok'}<p class="mt-0.5 text-gray-500">{c.hint}</p>{/if}
                </div>
              </li>
            {/each}
          </ul>
        </div>

        <!-- Configurações -->
        <div class="space-y-4 rounded-2xl bg-white p-5 shadow-sm">
          <h2 class="text-sm font-semibold text-gray-900">Configurações</h2>

          <div>
            <label for="kw" class="block text-xs font-medium text-gray-700">Palavra-chave principal</label>
            <input id="kw" type="text" bind:value={focusKeyword} maxlength="100" placeholder="Ex.: apresentação para conselho" class="mt-1 {inputCls}" />
            <p class="mt-1 text-xs text-gray-400">O termo que seu cliente digitaria no Google.</p>
          </div>

          <div>
            <label for="cat" class="block text-xs font-medium text-gray-700">Categoria</label>
            <input id="cat" type="text" list="cat-options" bind:value={category} maxlength="60" class="mt-1 {inputCls}" />
            <datalist id="cat-options">
              {#each CATEGORIES as c}<option value={c}></option>{/each}
            </datalist>
          </div>

          <div>
            <label for="slug" class="block text-xs font-medium text-gray-700">Endereço</label>
            <p class="mt-1 break-all text-xs text-gray-400">{siteUrl}/artigos/</p>
            <input id="slug" type="text" bind:value={slug} on:blur={normalizeSlug} disabled={slugLocked} maxlength="120"
              class="mt-1 font-mono {inputCls} disabled:bg-gray-50 disabled:text-gray-500" />
            {#if slugLocked}
              <p class="mt-1 text-xs text-gray-400">Fixo depois da primeira publicação, para não quebrar links já compartilhados.</p>
            {/if}
          </div>

          <div>
            <span class="block text-xs font-medium text-gray-700">Imagem de capa</span>
            {#if coverUrl}
              <img src={coverUrl} alt={coverAlt} class="mt-2 aspect-video w-full rounded-lg object-cover" />
            {/if}
            <div class="mt-2 flex gap-2">
              <label class="cursor-pointer rounded-lg border border-gray-200 px-3 py-1.5 text-xs font-medium text-gray-700 transition hover:bg-gray-50">
                {coverUploading ? 'Enviando…' : coverUrl ? 'Trocar' : 'Enviar imagem'}
                <input type="file" accept="image/png,image/jpeg,image/webp" class="hidden" on:change={handleCover} disabled={coverUploading} />
              </label>
              {#if coverUrl}
                <button type="button" on:click={() => { coverUrl = ''; coverAlt = ''; }}
                  class="rounded-lg px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50">Remover</button>
              {/if}
            </div>
            <p class="mt-1 text-xs text-gray-400">Horizontal, ideal 1200×630. Aparece ao compartilhar no LinkedIn e no WhatsApp.</p>
            {#if coverUrl}
              <input type="text" bind:value={coverAlt} maxlength="200" placeholder="Descreva a imagem" class="mt-2 {inputCls}" />
            {/if}
          </div>
        </div>

        <button on:click={handleDelete} class="w-full rounded-lg px-4 py-2 text-xs font-medium text-red-600 transition hover:bg-red-50">
          Excluir artigo
        </button>
      </aside>
    </div>
  {/if}
</div>
