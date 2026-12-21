<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import type { LessonList, LessonStatus } from '$lib/api/schedule';
  import { addDays, isSameDay, startOfGridWeek, toISODate } from '$lib/util/datetime';

  /** Qualquer dia do mês que deve ser renderizado. */
  export let monthDate: Date;
  /** Aulas em (gridStart..gridEnd). O componente filtra por dia internamente. */
  export let lessons: LessonList[] = [];
  /** Dia destacado em destaque (YYYY-MM-DD). */
  export let selectedDate: string | null = null;

  const dispatch = createEventDispatcher<{ dayClick: { date: string } }>();

  // Cabeçalho começa em domingo (D S T Q Q S S) pra bater com calendários
  // padrão de celular (Samsung/iOS). A vista semanal do schedule continua
  // segunda-domingo — decisões independentes.
  const WEEKDAY_LABELS = ['D', 'S', 'T', 'Q', 'Q', 'S', 'S'];

  // Pinta o dot conforme status. Mantém a paleta consistente com
  // LESSON_STATUS_COLORS (bg-*-100 lá vs bg-*-500 aqui para destaque
  // do dot pequeno).
  const STATUS_DOT: Record<LessonStatus, string> = {
    scheduled: 'bg-blue-500',
    completed: 'bg-green-500',
    cancelled: 'bg-gray-400',
    no_show:   'bg-red-500',
  };

  $: today = new Date();
  $: monthFirst = new Date(monthDate.getFullYear(), monthDate.getMonth(), 1);
  $: gridStart = startOfGridWeek(monthFirst);
  // 6 semanas × 7 dias = 42 células. Cobre meses que começam em domingo
  // e estendem 31 dias (worst case: mar/2026 começa dom, precisa 6 linhas).
  $: cells = buildCells(gridStart);

  function buildCells(start: Date) {
    return Array.from({ length: 42 }, (_, i) => addDays(start, i));
  }

  // Pré-indexa aulas por YYYY-MM-DD pra evitar O(N×M) no loop. Cada bucket fica
  // ordenado cronologicamente pra os dots refletirem a ordem das aulas do dia
  // (e o "+N" cobrir só as aulas mais tarde).
  $: lessonsByDay = (() => {
    const map = new Map<string, LessonList[]>();
    for (const l of lessons) {
      const d = new Date(l.scheduled_at);
      const key = toISODate(d);
      const arr = map.get(key) ?? [];
      arr.push(l);
      map.set(key, arr);
    }
    for (const arr of map.values()) {
      arr.sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at));
    }
    return map;
  })();

  function dotsFor(date: Date): { color: string; key: string }[] {
    const key = toISODate(date);
    const ls = lessonsByDay.get(key) ?? [];
    return ls.slice(0, 3).map((l, i) => ({
      color: STATUS_DOT[l.status] ?? 'bg-gray-400',
      key: `${key}-${l.id}-${i}`,
    }));
  }

  function extraCountFor(date: Date): number {
    const key = toISODate(date);
    return Math.max(0, (lessonsByDay.get(key)?.length ?? 0) - 3);
  }

  function isOtherMonth(d: Date): boolean {
    return d.getMonth() !== monthFirst.getMonth();
  }

  function isSelected(d: Date): boolean {
    return selectedDate !== null && toISODate(d) === selectedDate;
  }
</script>

<div class="rounded-xl bg-white p-2 shadow-sm ring-1 ring-gray-100 sm:p-3">
  <!-- Cabeçalho dos dias da semana -->
  <div class="grid grid-cols-7 border-b border-gray-100 pb-2 text-center">
    {#each WEEKDAY_LABELS as label, i}
      <div class="text-xs font-semibold {i === 0 ? 'text-red-500' : 'text-gray-500'}">{label}</div>
    {/each}
  </div>

  <!-- 6 linhas × 7 colunas -->
  <div class="mt-1 grid grid-cols-7 gap-px">
    {#each cells as day (toISODate(day))}
      {@const otherMonth = isOtherMonth(day)}
      {@const isToday = isSameDay(day, today)}
      {@const selected = isSelected(day)}
      {@const dots = dotsFor(day)}
      {@const extra = extraCountFor(day)}
      <button
        type="button"
        on:click={() => dispatch('dayClick', { date: toISODate(day) })}
        class="flex aspect-square flex-col items-center justify-start gap-0.5 rounded-md p-1 text-xs transition
               hover:bg-gray-50 active:bg-gray-100
               sm:min-h-[64px] sm:aspect-auto sm:py-1.5
               {selected ? 'bg-blue-50 ring-1 ring-blue-500' : ''}"
        aria-label={`Dia ${day.getDate()}`}
        aria-pressed={selected}
      >
        <!-- Número do dia. Hoje ganha ring azul; dias de mês adjacente ficam pálidos. -->
        <span class="flex h-6 w-6 items-center justify-center rounded-full text-sm leading-none
                     {isToday ? 'bg-blue-600 font-bold text-white' : ''}
                     {!isToday && otherMonth ? 'text-gray-300' : ''}
                     {!isToday && !otherMonth ? (day.getDay() === 0 ? 'text-red-500' : 'text-gray-800') : ''}">
          {day.getDate()}
        </span>

        <!-- Dots de aulas. Em mês adjacente, ainda mostra mas semi-transparente. -->
        {#if dots.length > 0}
          <div class="flex items-center gap-0.5 {otherMonth ? 'opacity-50' : ''}">
            {#each dots as dot (dot.key)}
              <span class="inline-block h-1.5 w-1.5 rounded-full {dot.color}"></span>
            {/each}
            {#if extra > 0}
              <span class="ml-0.5 text-[9px] font-medium leading-none text-gray-500">+{extra}</span>
            {/if}
          </div>
        {/if}
      </button>
    {/each}
  </div>
</div>
