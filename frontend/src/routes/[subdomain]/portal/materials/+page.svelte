<script lang="ts">
  import { onMount } from 'svelte';
  import { getStudentMaterials, type StudentPortalMaterial } from '$lib/api/student-portal';

  export let data: { subdomain: string; siteData: any };

  let materials: StudentPortalMaterial[] = [];
  let loading = true;
  let error = '';

  onMount(async () => {
    try {
      materials = await getStudentMaterials(data.subdomain);
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar materiais.';
    } finally {
      loading = false;
    }
  });

  // timeZone forçado em SP — aluno acessando do exterior veria deslocado.
  function formatDate(iso: string) {
    return new Date(iso).toLocaleDateString('pt-BR', {
      timeZone: 'America/Sao_Paulo',
      day: '2-digit', month: 'long', year: 'numeric',
    });
  }

  $: site = data.siteData?.content;
  $: primary = site?.primary_color ?? '#4F46E5';
</script>

<svelte:head><title>Materiais — Área do Aluno</title></svelte:head>

<div class="space-y-6">
  <div>
    <h1 class="border-l-4 pl-3 text-lg font-bold text-gray-900"
      style="border-color: {primary}">Materiais</h1>
    <p class="mt-1 pl-3 text-sm text-gray-500">Links e recursos compartilhados pelo seu professor</p>
  </div>

  {#if loading}
    <div class="flex justify-center py-12">
      <div class="h-6 w-6 animate-spin rounded-full border-4 border-t-transparent"
        style="border-color:{primary};border-top-color:transparent"></div>
    </div>
  {:else if error}
    <p class="text-sm text-red-500">{error}</p>
  {:else if materials.length === 0}
    <div class="rounded-2xl bg-white p-10 text-center shadow-sm">
      <p class="text-3xl">📂</p>
      <p class="mt-3 text-sm font-medium text-gray-500">Nenhum material disponível ainda.</p>
      <p class="text-xs text-gray-400">Seu professor vai compartilhar links e recursos aqui.</p>
    </div>
  {:else}
    <div class="space-y-3">
      {#each materials as m}
        <a
          href={m.url}
          target="_blank"
          rel="noopener noreferrer"
          class="flex items-start gap-4 rounded-2xl bg-white p-5 shadow-sm transition hover:shadow-md"
        >
          <div class="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl"
            style="background-color:{primary}20">
            <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"
              style="color:{primary}">
              <path stroke-linecap="round" stroke-linejoin="round"
                d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"/>
            </svg>
          </div>
          <div class="min-w-0 flex-1">
            <p class="text-sm font-semibold text-gray-800">{m.title}</p>
            {#if m.description}
              <p class="mt-0.5 text-xs text-gray-500">{m.description}</p>
            {/if}
            <p class="mt-1 text-xs text-gray-400">{formatDate(m.created_at)}</p>
          </div>
        </a>
      {/each}
    </div>
  {/if}
</div>
