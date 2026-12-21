<script lang="ts">
  import { onMount } from 'svelte';
  import { getStudentNotes, type StudentPortalNote } from '$lib/api/student-portal';
  import { formatPlainDateBR } from '$lib/util/datetime';

  export let data: { subdomain: string; siteData: any };

  let notes: StudentPortalNote[] = [];
  let loading = true;
  let error = '';

  onMount(async () => {
    try {
      notes = (await getStudentNotes(data.subdomain))
        .sort((a, b) => b.created_at.localeCompare(a.created_at));
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar notas.';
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
  function parseTags(raw: string | null): string[] {
    if (!raw) return [];
    try { return JSON.parse(raw); } catch { return raw.split(',').map(t => t.trim()).filter(Boolean); }
  }

  $: site = data.siteData?.content;
  $: primary = site?.primary_color ?? '#4F46E5';
</script>

<svelte:head><title>Progresso — Área do Aluno</title></svelte:head>

<div class="space-y-6">
  <div>
    <h1 class="border-l-4 pl-3 text-lg font-bold text-gray-900"
      style="border-color: {primary}">Meu progresso</h1>
    <p class="mt-1 pl-3 text-sm text-gray-500">Anotações e feedbacks do seu professor</p>
  </div>

  {#if loading}
    <div class="flex justify-center py-12">
      <div class="h-6 w-6 animate-spin rounded-full border-4 border-t-transparent"
        style="border-color:{primary};border-top-color:transparent"></div>
    </div>
  {:else if error}
    <p class="text-sm text-red-500">{error}</p>
  {:else if notes.length === 0}
    <div class="rounded-2xl bg-white p-10 text-center shadow-sm">
      <p class="text-3xl">📚</p>
      <p class="mt-3 text-sm font-medium text-gray-500">Nenhuma anotação ainda.</p>
      <p class="text-xs text-gray-400">Continue praticando — seu professor vai registrar o seu progresso aqui!</p>
    </div>
  {:else}
    <div class="space-y-4">
      {#each notes as note}
        <div class="rounded-2xl bg-white p-5 shadow-sm border-l-4"
          style="border-color: {primary}">
          <div class="mb-2 flex items-center justify-between">
            <p class="text-xs text-gray-400">{formatDate(note.created_at)}</p>
            {#if note.lesson_date}
              <p class="text-xs text-gray-400">
                Aula de {formatPlainDateBR(note.lesson_date)}
              </p>
            {/if}
          </div>
          <p class="text-sm leading-relaxed text-gray-700 whitespace-pre-wrap">{note.content}</p>
          {#if parseTags(note.tags).length > 0}
            <div class="mt-3 flex flex-wrap gap-1.5">
              {#each parseTags(note.tags) as tag}
                <span class="rounded-full px-2.5 py-0.5 text-xs font-medium"
                  style="background-color:{primary}20; color:{primary}">
                  {tag}
                </span>
              {/each}
            </div>
          {/if}
        </div>
      {/each}
    </div>
  {/if}
</div>
