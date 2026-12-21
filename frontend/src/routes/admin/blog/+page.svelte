<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { listPlatformPosts, createPlatformPost, type PlatformPostListItem } from '$lib/api/admin-blog';
  import { formatDateSP } from '$lib/util/datetime';
  import { SITE_URL } from '$lib/seo/constants';

  let posts: PlatformPostListItem[] = [];
  let loading = true;
  let error = '';

  // Novo artigo — pede só o título; o resto é no editor.
  let showNew = false;
  let newTitle = '';
  let creating = false;
  let createError = '';

  $: published = posts.filter((p) => p.status === 'published').length;

  onMount(load);

  async function load() {
    loading = true;
    error = '';
    try {
      posts = await listPlatformPosts();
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
      const post = await createPlatformPost({ title: newTitle.trim() });
      goto(`/admin/blog/${post.id}`);
    } catch (e: any) {
      createError = e?.message ?? 'Erro ao criar artigo.';
      creating = false;
    }
  }
</script>

<svelte:head><title>Blog — Painel Admin</title></svelte:head>

<div class="min-h-screen bg-gray-950 p-6 text-gray-100">
  <div class="mx-auto max-w-4xl">
    <div class="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div class="min-w-0 flex-1">
        <h1 class="text-2xl font-bold text-white">Blog</h1>
        <p class="mt-1 text-sm text-gray-400">
          Artigos de {SITE_URL.replace('https://', '')}/blog — escritos para o Google e para respostas de IA.
        </p>
      </div>
      <div class="flex items-center gap-2">
        <a href="{SITE_URL}/blog" target="_blank" rel="noopener noreferrer"
          class="rounded-lg border border-gray-700 px-3 py-2 text-xs font-medium text-gray-300 transition hover:bg-gray-800">
          Ver blog ↗
        </a>
        <button on:click={() => { showNew = true; createError = ''; }}
          class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-700">
          Novo artigo
        </button>
      </div>
    </div>

    {#if showNew}
      <form on:submit|preventDefault={handleCreate} class="mb-6 space-y-3 rounded-xl border border-gray-800 bg-gray-900 p-5">
        <label for="new-title" class="block text-sm font-medium text-gray-300">Título do artigo</label>
        <!-- svelte-ignore a11y-autofocus -->
        <input id="new-title" type="text" bind:value={newTitle} maxlength="200" autofocus
          placeholder="Ex.: Como cobrar um aluno atrasado sem estragar a relação"
          class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white placeholder-gray-500 focus:border-indigo-500 focus:outline-none" />
        <p class="text-xs text-gray-500">Dá para mudar depois. O artigo começa como rascunho e só vai ao ar quando você publicar.</p>
        {#if createError}
          <div class="rounded-lg border border-red-700 bg-red-900/30 px-3 py-2 text-sm text-red-300">{createError}</div>
        {/if}
        <div class="flex justify-end gap-2">
          <button type="button" on:click={() => { showNew = false; newTitle = ''; }}
            class="rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-300 hover:bg-gray-800">Cancelar</button>
          <button type="submit" disabled={creating}
            class="flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-60">
            {#if creating}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"></span>{/if}
            Criar e começar a escrever
          </button>
        </div>
      </form>
    {/if}

    {#if loading}
      <div class="flex justify-center py-20">
        <div class="h-8 w-8 animate-spin rounded-full border-4 border-indigo-500 border-t-transparent"></div>
      </div>
    {:else if error}
      <div class="rounded-lg border border-red-700 bg-red-900/30 p-4 text-red-300">{error}</div>
    {:else if posts.length === 0}
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-10 text-center">
        <p class="font-medium text-white">Nenhum artigo ainda</p>
        <p class="mt-1 text-sm text-gray-400">Cada artigo é uma porta de entrada para quem procura no Google o problema que o Bazarof resolve.</p>
      </div>
    {:else}
      <p class="mb-3 text-xs text-gray-500">{published} publicado(s) · {posts.length - published} rascunho(s)</p>
      <ul class="divide-y divide-gray-800 overflow-hidden rounded-xl border border-gray-800 bg-gray-900">
        {#each posts as p (p.id)}
          <li class="flex flex-wrap items-center gap-3 px-5 py-4 transition hover:bg-gray-800/50">
            <a href="/admin/blog/{p.id}" class="min-w-0 flex-1">
              <p class="truncate font-medium text-white">{p.title}</p>
              <p class="mt-0.5 text-xs text-gray-500">
                {p.author_name}
                {#if p.category} · {p.category}{/if}
                ·
                {#if p.status === 'published' && p.published_at}
                  Publicado em {formatDateSP(p.published_at)}
                {:else}
                  Editado em {formatDateSP(p.updated_at)}
                {/if}
              </p>
            </a>
            <span class="rounded-full px-2.5 py-0.5 text-xs font-medium
                         {p.status === 'published' ? 'bg-green-900/40 text-green-300' : 'bg-gray-800 text-gray-400'}">
              {p.status === 'published' ? 'Publicado' : 'Rascunho'}
            </span>
            {#if p.public_url}
              <a href={p.public_url} target="_blank" rel="noopener noreferrer"
                class="text-xs font-medium text-indigo-400 hover:underline">Ver ↗</a>
            {/if}
            <a href="/admin/blog/{p.id}" class="text-xs font-medium text-gray-300 hover:underline">Editar</a>
          </li>
        {/each}
      </ul>
    {/if}
  </div>
</div>
