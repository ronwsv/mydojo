<!--
  ScheduleForm — formulário compartilhado para agendar aula avulsa ou recorrente.

  Usado em:
    - /app/schedule (modal "Agendar aula")
    - /app/students/enroll (etapa 4 opcional do wizard de matrícula)

  Props:
    - students:   StudentList[] — lista de alunos disponíveis
    - teachers:   UserRead[]    — lista de professores (apenas se isOwnerOrAdmin)
    - isOwnerOrAdmin: boolean   — se false, teacher_id é forçado ao current user
    - currentUserId: number     — id do usuário logado (para TEACHER auto-fill)
    - fixedStudentId?: number   — se passado, o aluno é fixado e o select some
    - initialDate?: string      — pré-preenche o campo "Data" (YYYY-MM-DD)
    - submitLabel?: string      — override do label do botão (default: "Agendar" / "Criar recorrência")
    - onSuccess?: (info) => void — callback após sucesso. info: { type, count }
    - onCancel?:  () => void    — callback para o botão Cancelar
-->
<script lang="ts">
  import { onMount } from 'svelte';
  import {
    createLesson,
    createRecurringLessons,
    LESSON_TYPE_LABELS,
    WEEKDAY_SHORT,
    type LessonType,
  } from '$lib/api/schedule';
  import { listContracts } from '$lib/api/contracts';
  import type { StudentList } from '$lib/api/students';
  import type { UserRead } from '$lib/api/users';
  import { toLocalISO, localTimeToUTC, toISODate, addMonths } from '$lib/util/datetime';

  export let students: StudentList[] = [];
  export let teachers: UserRead[] = [];
  export let isOwnerOrAdmin = false;
  export let currentUserId: number | null = null;
  export let fixedStudentId: number | null = null;
  export let initialDate: string = toISODate(new Date());
  export let onSuccess: ((info: { type: 'single' | 'recurring'; count: number }) => void) | null = null;
  export let onCancel: (() => void) | null = null;

  let mode: 'single' | 'recurring' = 'single';
  let saving = false;
  let info = '';
  let error = '';

  // Lista de alunos selecionados. 1 = avulsa, 2+ = dupla/turma.
  let selectedStudentIds: string[] = fixedStudentId ? [String(fixedStudentId)] : [''];

  let form = {
    teacher_id: !isOwnerOrAdmin && currentUserId ? String(currentUserId) : '',
    lesson_type: 'online' as LessonType,
    date: initialDate,
    time: '09:00',
    duration_minutes: '60',
    online_link: '',
  };

  function addStudent() {
    selectedStudentIds = [...selectedStudentIds, ''];
  }

  function removeStudent(idx: number) {
    selectedStudentIds = selectedStudentIds.filter((_, i) => i !== idx);
  }

  let recurring = {
    weekdays: [new Date(initialDate + 'T00:00:00').getDay() === 0 ? 6 : new Date(initialDate + 'T00:00:00').getDay() - 1],
    end_date: toISODate(addMonths(new Date(initialDate + 'T00:00:00'), 6)),
    max_occurrences: '' as string | number,
  };

  // Auto-refresh end_date da recorrência quando o aluno muda — usa valid_until
  // do contrato ACTIVE/SIGNED mais distante, se houver. Fallback: 6 meses.
  async function refreshEndDate() {
    const firstId = selectedStudentIds[0];
    if (!firstId) return;
    const baseDate = form.date ? new Date(form.date + 'T00:00:00') : new Date();
    const fallback = toISODate(addMonths(baseDate, 6));
    try {
      const contracts = (await listContracts({ student_id: Number(firstId) })).items;
      const vigent = contracts
        .filter((c) => (c.status === 'active' || c.status === 'signed') && c.valid_until)
        .sort((a, b) => (b.valid_until! > a.valid_until! ? 1 : -1));
      recurring.end_date = vigent[0]?.valid_until ?? fallback;
    } catch {
      recurring.end_date = fallback;
    }
  }

  // Quando o componente monta com fixedStudentId, refresca end_date com base no contrato.
  onMount(() => {
    if (fixedStudentId) refreshEndDate();
  });

  function toggleWeekday(idx: number) {
    if (recurring.weekdays.includes(idx)) {
      recurring.weekdays = recurring.weekdays.filter((d) => d !== idx);
    } else {
      recurring.weekdays = [...recurring.weekdays, idx].sort((a, b) => a - b);
    }
  }

  async function handleSubmit() {
    const validStudentIds = selectedStudentIds.map(Number).filter(Boolean);
    if (!validStudentIds.length || !form.teacher_id || !form.date || !form.time) {
      error = 'Preencha ao menos um aluno, professor, data e horário.';
      return;
    }
    saving = true;
    error = '';
    info = '';
    try {
      const studentPayload = validStudentIds.length === 1
        ? { student_id: validStudentIds[0] }
        : { student_ids: validStudentIds };

      if (mode === 'single') {
        const resp = await createLesson({
          ...studentPayload,
          teacher_id: Number(form.teacher_id),
          lesson_type: form.lesson_type,
          scheduled_at: toLocalISO(form.date, form.time),
          duration_minutes: Number(form.duration_minutes),
          online_link: form.online_link || undefined,
        });
        info = resp.created_count > 1
          ? `${resp.created_count} aulas agendadas (turma).`
          : 'Aula agendada.';
        if (onSuccess) onSuccess({ type: 'single', count: resp.created_count });
      } else {
        if (!recurring.weekdays.length) {
          error = 'Selecione ao menos um dia da semana.';
          saving = false;
          return;
        }
        if (!recurring.end_date && !recurring.max_occurrences) {
          error = 'Informe data final ou quantidade máxima de aulas.';
          saving = false;
          return;
        }
        const resp = await createRecurringLessons({
          ...studentPayload,
          teacher_id: Number(form.teacher_id),
          lesson_type: form.lesson_type,
          duration_minutes: Number(form.duration_minutes),
          online_link: form.online_link || undefined,
          weekdays: recurring.weekdays,
          start_date: form.date,
          end_date: recurring.end_date || undefined,
          start_time: localTimeToUTC(form.time),
          max_occurrences: recurring.max_occurrences ? Number(recurring.max_occurrences) : undefined,
        });
        const isGroup = validStudentIds.length > 1;
        const summary = `Recorrência criada: ${resp.created_count} aula(s)` +
          (isGroup ? ` para ${validStudentIds.length} alunos` : '') +
          (resp.skipped_count > 0 ? ` (${resp.skipped_count} conflito(s) pulado(s))` : '') + '.';
        info = resp.created_count <= 2 && resp.skipped_count === 0
          ? `${summary} Verifique se a "Data final" cobre o período desejado.`
          : summary;
        if (onSuccess) onSuccess({ type: 'recurring', count: resp.created_count });
      }
    } catch (e: any) {
      error = e?.message ?? 'Erro ao agendar aula.';
    } finally {
      saving = false;
    }
  }
</script>

<form on:submit|preventDefault={handleSubmit} class="space-y-4">
  {#if info}
    <p class="rounded-lg bg-green-50 px-3 py-2 text-sm text-green-700">{info}</p>
  {/if}
  {#if error}
    <p class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>
  {/if}

  <div class="rounded-lg border border-gray-200 p-1">
    <div class="grid grid-cols-2 gap-1">
      <button
        type="button"
        on:click={() => (mode = 'single')}
        class="rounded-md px-3 py-2 text-xs font-semibold transition {mode === 'single' ? 'bg-blue-600 text-white' : 'text-gray-600 hover:bg-gray-50'}"
      >
        Aula única
      </button>
      <button
        type="button"
        on:click={() => (mode = 'recurring')}
        class="rounded-md px-3 py-2 text-xs font-semibold transition {mode === 'recurring' ? 'bg-blue-600 text-white' : 'text-gray-600 hover:bg-gray-50'}"
      >
        Agenda fixa
      </button>
    </div>
  </div>

  {#if !fixedStudentId}
    <div class="space-y-1.5">
      <div class="flex items-center justify-between">
        <p class="text-xs font-semibold text-gray-600">Aluno(s) *</p>
        {#if selectedStudentIds.length > 1}
          <span class="rounded-full bg-blue-100 px-2 py-0.5 text-[10px] font-semibold text-blue-700">
            {selectedStudentIds.length > 1 ? 'Turma' : ''}
          </span>
        {/if}
      </div>
      {#each selectedStudentIds as sid, idx}
        <div class="flex items-center gap-1.5">
          <select bind:value={selectedStudentIds[idx]} on:change={() => idx === 0 && refreshEndDate()} required
            class="flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
            <option value="">Selecione...</option>
            {#each students as s}
              <option value={s.id}
                disabled={selectedStudentIds.some((id, i) => i !== idx && Number(id) === s.id)}>
                {s.full_name}
              </option>
            {/each}
          </select>
          {#if selectedStudentIds.length > 1}
            <button type="button" on:click={() => removeStudent(idx)}
              class="rounded-md p-1 text-gray-400 hover:bg-red-50 hover:text-red-500 transition">
              <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg>
            </button>
          {/if}
        </div>
      {/each}
      {#if selectedStudentIds.length < 8}
        <button type="button" on:click={addStudent}
          class="flex items-center gap-1 rounded-md px-2 py-1 text-xs font-semibold text-blue-600 hover:bg-blue-50 transition">
          <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"/></svg>
          Adicionar aluno
        </button>
      {/if}
      {#if selectedStudentIds.length > 1 && mode === 'recurring'}
        <p class="rounded-md bg-blue-50 px-2 py-1 text-[11px] text-blue-600">
          Turma recorrente: cada aluno terá sua própria série, todas no mesmo horário.
        </p>
      {/if}
    </div>
  {/if}

  {#if isOwnerOrAdmin}
    <div>
      <p class="mb-1 block text-xs font-semibold text-gray-600">Professor *</p>
      <select bind:value={form.teacher_id} required
        class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
        <option value="">Selecione...</option>
        {#each teachers as t}<option value={t.id}>{t.full_name}</option>{/each}
      </select>
    </div>
  {/if}

  <div class="grid grid-cols-2 gap-3">
    <div>
      <p class="mb-1 block text-xs font-semibold text-gray-600">Data *</p>
      <input type="date" bind:value={form.date} required
        class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
    </div>
    <div>
      <p class="mb-1 block text-xs font-semibold text-gray-600">Horário *</p>
      <input type="time" bind:value={form.time} required
        class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
    </div>
  </div>

  {#if mode === 'recurring'}
    <div class="space-y-3 rounded-lg border border-blue-100 bg-blue-50/40 p-3">
      <p class="text-xs font-semibold text-blue-700">Recorrência semanal</p>
      <div>
        <p class="mb-1 block text-xs font-semibold text-gray-600">Dias da semana *</p>
        <div class="grid grid-cols-7 gap-1">
          {#each WEEKDAY_SHORT as day, idx}
            <button
              type="button"
              on:click={() => toggleWeekday(idx)}
              class="rounded-md px-1 py-1.5 text-[11px] font-semibold transition {recurring.weekdays.includes(idx) ? 'bg-blue-600 text-white' : 'bg-white text-gray-600 hover:bg-blue-100'}"
            >
              {day}
            </button>
          {/each}
        </div>
      </div>

      <div class="grid grid-cols-2 gap-3">
        <div>
          <p class="mb-1 block text-xs font-semibold text-gray-600">Data final</p>
          <input type="date" bind:value={recurring.end_date}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"/>
        </div>
        <div>
          <p class="mb-1 block text-xs font-semibold text-gray-600">Máx. de aulas</p>
          <input type="number" min="1" max="120" bind:value={recurring.max_occurrences} placeholder="Ex.: 8"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"/>
        </div>
      </div>
    </div>
  {/if}

  <div class="grid grid-cols-2 gap-3">
    <div>
      <p class="mb-1 block text-xs font-semibold text-gray-600">Duração</p>
      <select bind:value={form.duration_minutes}
        class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
        <option value="30">30 min</option>
        <option value="45">45 min</option>
        <option value="60">60 min</option>
      </select>
    </div>
    <div>
      <p class="mb-1 block text-xs font-semibold text-gray-600">Tipo</p>
      <select bind:value={form.lesson_type}
        class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
        {#each Object.entries(LESSON_TYPE_LABELS) as [val, lbl]}<option value={val}>{lbl}</option>{/each}
      </select>
    </div>
  </div>

  {#if form.lesson_type === 'online' || form.lesson_type === 'conversation'}
    <div>
      <p class="mb-1 block text-xs font-semibold text-gray-600">Link da aula</p>
      <input type="url" bind:value={form.online_link} placeholder="https://meet.google.com/..."
        class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
    </div>
  {/if}

  <div class="flex gap-2 pt-1">
    {#if onCancel}
      <button type="button" on:click={onCancel}
        class="flex-1 rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">
        Cancelar
      </button>
    {/if}
    <button type="submit" disabled={saving}
      class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
      {#if saving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
      {mode === 'single' ? 'Agendar' : 'Criar recorrência'}
    </button>
  </div>
</form>
