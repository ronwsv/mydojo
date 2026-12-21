<script lang="ts">
  import { onMount } from 'svelte';
  import { getStudentLessons, type StudentPortalLesson } from '$lib/api/student-portal';
  import { formatTimeSP } from '$lib/util/datetime';

  export let data: { subdomain: string; siteData: any };

  let lessons: StudentPortalLesson[] = [];
  let loading = true;
  let error = '';

  const STATUS_LABELS: Record<string, string> = {
    scheduled: 'Agendada', completed: 'Realizada',
    no_show: 'Falta', cancelled: 'Cancelada',
  };
  const STATUS_COLORS: Record<string, string> = {
    completed: 'bg-green-100 text-green-700',
    no_show:   'bg-red-100 text-red-600',
    cancelled: 'bg-gray-100 text-gray-500',
  };
  const TYPE_LABELS: Record<string, string> = {
    individual: 'Individual', group: 'Grupo', trial: 'Experimental',
    online: 'Online', conversation_class: 'Conversação',
    online_individual: 'Online Individual', online_group: 'Online Grupo',
  };

  onMount(async () => {
    try {
      lessons = (await getStudentLessons(data.subdomain))
        .sort((a, b) => b.scheduled_at.localeCompare(a.scheduled_at));
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar aulas.';
    } finally {
      loading = false;
    }
  });

  // timeZone forçado em SP — aluno acessando do exterior veria deslocado.
  function formatDate(iso: string) {
    return new Date(iso).toLocaleDateString('pt-BR', {
      timeZone: 'America/Sao_Paulo',
      weekday: 'short', day: '2-digit', month: 'short', year: 'numeric',
    });
  }
  const formatTime = formatTimeSP;

  $: site = data.siteData?.content;
  $: primary = site?.primary_color ?? '#4F46E5';
  $: upcoming = lessons.filter(l => l.status === 'scheduled');
  $: past = lessons.filter(l => l.status !== 'scheduled');
</script>

<svelte:head><title>Agenda — Área do Aluno</title></svelte:head>

<div class="space-y-6">
  <h1 class="border-l-4 pl-3 text-lg font-bold text-gray-900"
    style="border-color: {primary}">Agenda</h1>

  {#if loading}
    <div class="flex justify-center py-12">
      <div class="h-6 w-6 animate-spin rounded-full border-4 border-t-transparent"
        style="border-color:{primary};border-top-color:transparent"></div>
    </div>
  {:else if error}
    <p class="text-sm text-red-500">{error}</p>
  {:else}

    <!-- Próximas -->
    {#if upcoming.length > 0}
      <div class="overflow-hidden rounded-2xl bg-white shadow-md"
        style="border-top: 4px solid {primary}">
        <div class="p-5">
          <h2 class="mb-4 text-sm font-semibold text-gray-700">Próximas aulas</h2>
          <ul class="divide-y divide-gray-50">
            {#each upcoming as lesson}
              <li class="py-4">
                <div class="flex items-start justify-between gap-4">
                  <div>
                    <p class="text-sm font-semibold capitalize text-gray-800">{formatDate(lesson.scheduled_at)}</p>
                    <p class="text-xs text-gray-500">{formatTime(lesson.scheduled_at)} · {lesson.duration_minutes} min · {TYPE_LABELS[lesson.lesson_type] ?? lesson.lesson_type}</p>
                    {#if lesson.online_link}
                      <a href={lesson.online_link} target="_blank" rel="noopener noreferrer"
                        class="mt-1.5 inline-flex items-center gap-1 text-xs font-medium hover:underline"
                        style="color:{primary}">
                        <svg class="h-3 w-3" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"/>
                        </svg>
                        Abrir link da aula
                      </a>
                    {/if}
                  </div>
                  <!-- Badge "Agendada" usa a cor primária da escola -->
                  <span class="flex-shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold"
                    style="background-color:{primary}20; color:{primary}">
                    {STATUS_LABELS[lesson.status] ?? lesson.status}
                  </span>
                </div>
              </li>
            {/each}
          </ul>
        </div>
      </div>
    {/if}

    <!-- Histórico -->
    <div class="rounded-2xl bg-white p-5 shadow-sm">
      <h2 class="mb-4 text-sm font-semibold text-gray-700">Histórico</h2>
      {#if past.length === 0}
        <p class="text-sm text-gray-400">Nenhuma aula no histórico ainda.</p>
      {:else}
        <ul class="divide-y divide-gray-50">
          {#each past as lesson}
            <li class="py-3">
              <div class="flex items-start justify-between gap-4">
                <div>
                  <p class="text-sm font-medium capitalize text-gray-700">{formatDate(lesson.scheduled_at)}</p>
                  <p class="text-xs text-gray-400">{formatTime(lesson.scheduled_at)} · {lesson.duration_minutes} min · {TYPE_LABELS[lesson.lesson_type] ?? lesson.lesson_type}</p>
                  {#if lesson.notes && lesson.status === 'completed'}
                    <p class="mt-1 text-xs italic text-gray-500">"{lesson.notes}"</p>
                  {/if}
                </div>
                <span class="flex-shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold {STATUS_COLORS[lesson.status] ?? 'bg-gray-100 text-gray-500'}">
                  {STATUS_LABELS[lesson.status] ?? lesson.status}
                </span>
              </div>
            </li>
          {/each}
        </ul>
      {/if}
    </div>
  {/if}
</div>
