<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { currentTenant } from '$lib/stores/tenant';
  import { listPosts, createPost, type PostListItem } from '$lib/api/site-posts';
  import { formatDateSP } from '$lib/util/datetime';

  let posts: PostListItem[] = [];
  let loading = true;
  let error = '';

  // Novo artigo — pede só o título; o resto é no editor.
  let showNew = false;
  let newTitle = '';
  let creating = false;
  let createError = '';

  $: siteUrl = $currentTenant?.public_site_url ?? null;
  $: published = posts.filter((p) => p.status === 'published').length;

  onMount(load);

  async function load() {
    loading = true;
    error = '';
    try {
      posts = await listPosts();
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar artigos.';
    } finally {
      loading = false;
    }
  }

  async function handleCreate() {
    if (newTitle.trim().length < 3) {
      createError = 'Escreva um título com pelo menos 3 caracteres.';
      return;
    }
    creating = true;
    createError = '';
    try {
      const post = await createPost({ title: newTitle.trim() });
      goto(`/app/artigos/${post.id}`);
    } catch (e: any) {
      createError = e?.message ?? 'Erro ao criar artigo.';
      creating = false;
    }
  }
</script>

<svelte:head><title>Artigos — Bazarof</title></svelte:head>

<div class="mx-auto max-w-4xl">
  <div class="mb-6 flex flex-wrap items-center justify-between gap-3">
    <div class="min-w-0 flex-1">
      <h1 class="truncate text-lg font-bold text-gray-900">Artigos</h1>
      <p class="text-sm text-gray-500">
        Textos publicados no seu site para ser encontrado no Google e em respostas de IA.
      </p>
    </div>
    {#if siteUrl}
      <div class="flex items-center gap-2">
        <a href="{siteUrl}/artigos/" target="_blank" rel="noopener noreferrer"
          class="flex items-center gap-1.5 rounded-lg border border-gray-200 px-3 py-2 text-xs font-medium text-gray-600 transition hover:bg-gray-50">
          <svg class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"/>
          </svg>
          Ver no site
        </a>
        <button on:click={() => { showNew = true; createError = ''; }}
          class="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-blue-700">
          Novo artigo
        </button>
      </div>
    {/if}
  </div>

  {#if !siteUrl}
    <div class="rounded-2xl bg-white p-6 text-sm text-gray-600 shadow-sm">
      Os artigos são publicados no site próprio da sua escola, e ele ainda não está configurado.
      Fale com o suporte para ativar.
    </div>
  {:else}
    {#if showNew}
      <form on:submit|preventDefault={handleCreate} class="mb-6 space-y-3 rounded-2xl bg-white p-5 shadow-sm">
        <label for="new-title" class="block text-sm font-medium text-gray-700">Título do artigo</label>
        <!-- svelte-ignore a11y-autofocus -->
        <input id="new-title" type="text" bind:value={newTitle} maxlength="200" autofocus
          placeholder="Ex.: Como apresentar resultados ao conselho sem perder a sala"
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
        <p class="text-xs text-gray-400">Dá para mudar depois. O artigo começa como rascunho e só vai ao ar quando você publicar.</p>
        {#if createError}
          <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{createError}</div>
        {/if}
        <div class="flex justify-end gap-2">
          <button type="button" on:click={() => { showNew = false; newTitle = ''; }}
            class="rounded-lg px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100">Cancelar</button>
          <button type="submit" disabled={creating}
            class="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-blue-700 disabled:opacity-60">
            {#if creating}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"></span>{/if}
            Criar e começar a escrever
          </button>
        </div>
      </form>
    {/if}

    {#if loading}
      <div class="flex items-center justify-center py-16">
        <div class="h-7 w-7 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div>
      </div>
    {:else if error}
      <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{error}</div>
    {:else if posts.length === 0}
      <div class="rounded-2xl bg-white p-10 text-center shadow-sm">
        <p class="font-medium text-gray-900">Nenhum artigo ainda</p>
        <p class="mt-1 text-sm text-gray-500">
          Cada artigo é uma porta de entrada para quem procura no Google o problema que você resolve.
        </p>
        {#if !showNew}
          <button on:click={() => (showNew = true)}
            class="mt-5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-blue-700">
            Escrever o primeiro artigo
          </button>
        {/if}
      </div>
    {:else}
      <p class="mb-3 text-xs text-gray-400">{published} publicado(s) · {posts.length - published} rascunho(s)</p>
      <ul class="divide-y divide-gray-100 overflow-hidden rounded-2xl bg-white shadow-sm">
        {#each posts as p (p.id)}
          <li class="flex flex-wrap items-center gap-3 px-5 py-4 transition hover:bg-gray-50">
            <a href="/app/artigos/{p.id}" class="min-w-0 flex-1">
              <p class="truncate font-medium text-gray-900">{p.title}</p>
              <p class="mt-0.5 text-xs text-gray-500">
                {#if p.category}{p.category} · {/if}
                {#if p.status === 'published' && p.published_at}
                  Publicado em {formatDateSP(p.published_at)}
                {:else}
                  Editado em {formatDateSP(p.updated_at)}
                {/if}
              </p>
            </a>
            <span class="rounded-full px-2.5 py-0.5 text-xs font-medium
                         {p.status === 'published' ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-500'}">
              {p.status === 'published' ? 'Publicado' : 'Rascunho'}
            </span>
            {#if p.public_url}
              <a href={p.public_url} target="_blank" rel="noopener noreferrer"
                class="text-xs font-medium text-blue-600 hover:underline">Ver</a>
            {/if}
            <a href="/app/artigos/{p.id}" class="text-xs font-medium text-gray-600 hover:underline">Editar</a>
          </li>
        {/each}
      </ul>
    {/if}
  {/if}
</div>
