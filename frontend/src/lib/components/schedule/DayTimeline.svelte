<!--
  DayTimeline — grade horária 08h–22h para a vista Dia.

  Props:
    - lessons:    LessonList[]     — aulas do dia (qualquer status)
    - blocks:     TimeBlockRead[]  — bloqueios do professor neste dia
    - date:       Date             — dia exibido
    - studentName: (id: number) => string
    - onLessonClick: (lesson) => void
    - onSlotClick:   (time: string) => void    — "HH:MM" no fuso local
    - onBlockRemove: (block) => void

  Cada slot é de 30 minutos: 08:00–22:00 = 28 slots.
  Aulas com duration > 30min esticam visualmente ocupando N slots.
-->
<script lang="ts">
  import type { LessonList, TimeBlockRead } from '$lib/api/schedule';
  import { LESSON_TYPE_LABELS } from '$lib/api/schedule';
  import { formatTimeSP } from '$lib/util/datetime';

  export let lessons: LessonList[] = [];
  export let blocks: TimeBlockRead[] = [];
  export let date: Date = new Date();
  export let studentName: (id: number) => string = (id) => `Aluno #${id}`;
  export let onLessonClick: ((lesson: LessonList) => void) | null = null;
  export let onSlotClick: ((time: string) => void) | null = null;
  export let onBlockRemove: ((block: TimeBlockRead) => void) | null = null;
  export let isOwnerOrAdmin = false;

  const HOUR_START = 8;
  const HOUR_END = 22;
  const SLOT_MINUTES = 30;

  // Gera todos os slots do dia
  $: slots = buildSlots();

  function buildSlots() {
    const result: { hour: number; minute: number; label: string }[] = [];
    for (let h = HOUR_START; h < HOUR_END; h++) {
      for (let m = 0; m < 60; m += SLOT_MINUTES) {
        result.push({
          hour: h,
          minute: m,
          label: `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`,
        });
      }
    }
    return result;
  }

  // Indexa aulas que começam em cada slot (label "HH:MM" local)
  $: lessonBySlot = indexLessons(lessons);

  const _spFmt = new Intl.DateTimeFormat('pt-BR', {
    timeZone: 'America/Sao_Paulo',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });

  function toLocalLabel(isoStr: string): string {
    return formatTimeSP(isoStr);
  }

  function dateToSPLabel(d: Date): string {
    return _spFmt.format(d);
  }

  function indexLessons(ls: LessonList[]) {
    const map = new Map<string, LessonList[]>();
    for (const l of ls) {
      const label = toLocalLabel(l.scheduled_at);
      if (!map.has(label)) map.set(label, []);
      map.get(label)!.push(l);
    }
    return map;
  }

  // Determina quantos slots uma aula ocupa
  function slotsUsed(duration: number): number {
    return Math.ceil(duration / SLOT_MINUTES);
  }

  // Conjunto de labels ocupados por aulas (para não mostrar slot livre)
  $: occupiedLabels = computeOccupied(lessons);

  function computeOccupied(ls: LessonList[]): Set<string> {
    const s = new Set<string>();
    for (const l of ls) {
      if (l.status === 'cancelled') continue;
      const start = new Date(l.scheduled_at);
      const slotCount = slotsUsed(l.duration_minutes);
      for (let i = 0; i < slotCount; i++) {
        const d = new Date(start.getTime() + i * SLOT_MINUTES * 60000);
        s.add(dateToSPLabel(d));
      }
    }
    return s;
  }

  // Bloqueios: mapeia labels cobertos
  $: blockedLabels = computeBlocked(blocks, date);

  function computeBlocked(bks: TimeBlockRead[], d: Date): Map<string, TimeBlockRead> {
    const m = new Map<string, TimeBlockRead>();
    const dateLabelSP = _spFmt.format(d).slice(0, 10); // não usado mas mantém coerência
    for (const b of bks) {
      const start = new Date(b.starts_at);
      const end = new Date(b.ends_at);
      const cursor = new Date(start);
      while (cursor < end) {
        // Compara datas em SP para evitar discrepância de fuso
        const cursorDateSP = new Intl.DateTimeFormat('pt-BR', { timeZone: 'America/Sao_Paulo', year: 'numeric', month: '2-digit', day: '2-digit' }).format(cursor);
        const refDateSP    = new Intl.DateTimeFormat('pt-BR', { timeZone: 'America/Sao_Paulo', year: 'numeric', month: '2-digit', day: '2-digit' }).format(d);
        if (cursorDateSP === refDateSP) {
          m.set(dateToSPLabel(cursor), b);
        }
        cursor.setMinutes(cursor.getMinutes() + SLOT_MINUTES);
      }
    }
    return m;
  }

  function lessonStatusColor(status: string): string {
    const map: Record<string, string> = {
      scheduled: 'bg-blue-50 border-blue-200 text-blue-800',
      completed: 'bg-green-50 border-green-200 text-green-800',
      no_show: 'bg-red-50 border-red-200 text-red-700',
      rescheduled: 'bg-orange-50 border-orange-200 text-orange-700',
      cancelled: 'bg-gray-50 border-gray-200 text-gray-400 opacity-60',
    };
    return map[status] ?? 'bg-gray-50 border-gray-200';
  }

  // Slots que foram "consumidos" por aulas multi-slot (renderizamos só o 1º)
  let skipLabels = new Set<string>();

  $: {
    skipLabels = new Set<string>();
    for (const l of lessons) {
      if (l.status === 'cancelled') continue;
      const start = new Date(l.scheduled_at);
      const slotCount = slotsUsed(l.duration_minutes);
      for (let i = 1; i < slotCount; i++) {
        const d = new Date(start.getTime() + i * SLOT_MINUTES * 60000);
        skipLabels.add(dateToSPLabel(d));
      }
    }
  }
</script>

<div class="flex flex-col divide-y divide-gray-100">
  {#each slots as slot}
    {@const label = slot.label}
    {@const slotLessons = lessonBySlot.get(label) ?? []}
    {@const block = blockedLabels.get(label)}
    {@const isOccupied = occupiedLabels.has(label)}
    {@const isSkipped = skipLabels.has(label)}
    {@const showHour = slot.minute === 0}

    {#if !isSkipped}
      <div class="flex min-h-[40px] items-stretch gap-0">
        <!-- Marcador de hora -->
        <div class="flex w-14 shrink-0 items-start justify-end pr-2 pt-1.5">
          {#if showHour}
            <span class="text-[11px] font-medium text-gray-400">{slot.label}</span>
          {:else}
            <span class="text-[10px] text-gray-200">{slot.label}</span>
          {/if}
        </div>

        <!-- Conteúdo do slot -->
        <div class="flex flex-1 items-stretch border-l border-gray-100">
          {#if block}
            <!-- Slot bloqueado (TimeBlock) -->
            <div class="flex flex-1 items-center justify-between bg-gray-100 px-3 py-1.5"
              style="background: repeating-linear-gradient(45deg, #f3f4f6, #f3f4f6 4px, #e5e7eb 4px, #e5e7eb 8px);">
              <span class="text-[11px] font-medium text-gray-500">
                {block.reason ?? 'Bloqueado'}
              </span>
              {#if isOwnerOrAdmin && onBlockRemove}
                <button
                  type="button"
                  on:click={() => onBlockRemove?.(block)}
                  class="ml-2 rounded p-0.5 text-gray-400 hover:bg-red-50 hover:text-red-500 transition"
                  title="Remover bloqueio"
                >
                  <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg>
                </button>
              {/if}
            </div>

          {:else if slotLessons.length > 0}
            <!-- Slot com aula(s) -->
            <div class="flex flex-1 flex-col gap-0.5 px-2 py-1">
              {#each slotLessons as lesson (lesson.id)}
                {@const span = slotsUsed(lesson.duration_minutes)}
                <button
                  type="button"
                  on:click={() => onLessonClick?.(lesson)}
                  class="w-full rounded-md border px-2.5 py-1 text-left text-xs transition hover:opacity-80 {lessonStatusColor(lesson.status)}"
                  style="min-height: {span * 36}px"
                >
                  <span class="block font-semibold leading-tight truncate">{studentName(lesson.student_id)}</span>
                  <span class="block text-[10px] opacity-70">
                    {LESSON_TYPE_LABELS[lesson.lesson_type] ?? lesson.lesson_type} · {lesson.duration_minutes}min
                    {#if lesson.group_id}<span class="ml-1">👥</span>{/if}
                  </span>
                </button>
              {/each}
            </div>

          {:else if !isOccupied && onSlotClick}
            <!-- Slot livre — clicável para agendar -->
            <button
              type="button"
              on:click={() => onSlotClick?.(label)}
              class="flex flex-1 items-center px-3 py-1 text-[11px] text-gray-300 transition hover:bg-blue-50 hover:text-blue-400"
            >
              + Agendar {label}
            </button>

          {:else}
            <!-- Slot ocupado por aula de duração maior (span) — renderizado no slot inicial -->
            <div class="flex-1"></div>
          {/if}
        </div>
      </div>
    {/if}
  {/each}
</div>
