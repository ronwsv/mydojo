<script lang="ts">
  import { onMount } from 'svelte';
  import { currentUser } from '$lib/stores/auth';
  import { currentTenant, type BusinessHour } from '$lib/stores/tenant';
  import {
    listAvailability, createAvailability, deleteAvailability,
    listBlocks, createBlock, deleteBlock,
    WEEKDAY_FULL,
    type AvailabilitySlotRead,
    type TimeBlockRead,
    type TimeBlockCreateResponse,
  } from '$lib/api/schedule';
  import { toLocalISO } from '$lib/util/datetime';
  import { listUsers, type UserRead } from '$lib/api/users';

  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  // ---------------------------------------------------------------------------
  // Estado
  // ---------------------------------------------------------------------------

  let teachers: UserRead[] = [];
  let selectedTeacherId: number | null = null;
  let slots: AvailabilitySlotRead[] = [];
  let loading = false;
  let error = '';
  let saving = false;
  let saveError = '';

  // Dia com mini-form aberto; null = nenhum
  let openFormDay: number | null = null;
  let addForm = { start_time: '08:00', end_time: '12:00' };

  // Horário de funcionamento da escola (referência visual)
  $: schoolHours = (() => {
    if (!$currentTenant?.business_hours) return new Map<number, BusinessHour>();
    try {
      const parsed: BusinessHour[] = JSON.parse($currentTenant.business_hours);
      return new Map(parsed.map(h => [h.weekday, h]));
    } catch { return new Map<number, BusinessHour>(); }
  })();

  // Slots agrupados por dia
  $: slotsByDay = slots.reduce((m, s) => {
    m.set(s.weekday, [...(m.get(s.weekday) ?? []), s]);
    return m;
  }, new Map<number, AvailabilitySlotRead[]>());

  // ---------------------------------------------------------------------------
  // Carregamento
  // ---------------------------------------------------------------------------

  async function loadTeachers() {
    if (!isOwnerOrAdmin) return;
    try {
      const all = await listUsers();
      teachers = all.filter(u => u.role === 'TEACHER' || u.role === 'OWNER' || u.role === 'ADMIN');
    } catch { teachers = []; }
  }

  async function loadSlots() {
    loading = true;
    error = '';
    try {
      const tid = isOwnerOrAdmin ? (selectedTeacherId ?? undefined) : ($currentUser?.id ?? undefined);
      slots = await listAvailability(tid);
    } catch {
      error = 'Erro ao carregar disponibilidade.';
    } finally {
      loading = false;
    }
  }

  onMount(async () => {
    await loadTeachers();
    if (isOwnerOrAdmin && teachers.length) {
      selectedTeacherId = teachers[0].id;
    }
    await Promise.all([loadSlots(), loadBlocks()]);
  });

  async function onTeacherChange() {
    await Promise.all([loadSlots(), loadBlocks()]);
  }

  // ---------------------------------------------------------------------------
  // Adicionar slot
  // ---------------------------------------------------------------------------

  async function handleAdd(weekday: number) {
    if (!addForm.start_time || !addForm.end_time) return;
    const teacherId = isOwnerOrAdmin
      ? (selectedTeacherId ?? $currentUser?.id ?? 0)
      : ($currentUser?.id ?? 0);
    saving = true;
    saveError = '';
    try {
      const created = await createAvailability({
        teacher_id: teacherId,
        weekday,
        start_time: addForm.start_time,
        end_time: addForm.end_time,
      });
      slots = [...slots, created];
      openFormDay = null;
      addForm = { start_time: '08:00', end_time: '12:00' };
    } catch (e: any) {
      saveError = e?.message ?? 'Erro ao salvar horário.';
    } finally {
      saving = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Remover slot
  // ---------------------------------------------------------------------------

  async function handleDelete(slotId: number) {
    try {
      await deleteAvailability(slotId);
      slots = slots.filter(s => s.id !== slotId);
    } catch (e: any) {
      saveError = e?.message ?? 'Erro ao remover horário.';
    }
  }

  function fmtTime(t: string) {
    return t.substring(0, 5);  // "HH:MM:SS" → "HH:MM"
  }

  // ---------------------------------------------------------------------------
  // TimeBlocks (bloqueios pontuais)
  // ---------------------------------------------------------------------------

  let timeBlocks: TimeBlockRead[] = [];
  let blocksLoading = false;
  let showBlockForm = false;
  let blockForm = { date: '', start_time: '08:00', end_time: '18:00', reason: '' };
  let blockSaving = false;
  let blockError = '';

  async function loadBlocks() {
    blocksLoading = true;
    try {
      const tid = isOwnerOrAdmin ? (selectedTeacherId ?? undefined) : ($currentUser?.id ?? undefined);
      timeBlocks = await listBlocks({ teacher_id: tid });
    } catch { timeBlocks = []; }
    finally { blocksLoading = false; }
  }

  async function handleBlockCreate() {
    if (!blockForm.date || !blockForm.start_time || !blockForm.end_time) {
      blockError = 'Preencha data, início e fim.';
      return;
    }
    const teacherId = isOwnerOrAdmin
      ? (selectedTeacherId ?? $currentUser?.id ?? 0)
      : ($currentUser?.id ?? 0);
    blockSaving = true;
    blockError = '';
    try {
      const resp = await createBlock({
        teacher_id: teacherId,
        starts_at: toLocalISO(blockForm.date, blockForm.start_time),
        ends_at: toLocalISO(blockForm.date, blockForm.end_time),
        reason: blockForm.reason || undefined,
      });
      timeBlocks = [...timeBlocks, resp];
      showBlockForm = false;
      blockForm = { date: '', start_time: '08:00', end_time: '18:00', reason: '' };
      if (resp.affected_lessons_count > 0) {
        blockError = `Atenção: ${resp.affected_lessons_count} aula(s) existente(s) no período bloqueado.`;
      }
    } catch (e: any) {
      blockError = e?.message ?? 'Erro ao criar bloqueio.';
    } finally {
      blockSaving = false;
    }
  }

  async function handleBlockDelete(blockId: number) {
    if (!confirm('Remover este bloqueio?')) return;
    try {
      await deleteBlock(blockId);
      timeBlocks = timeBlocks.filter(b => b.id !== blockId);
    } catch (e: any) {
      blockError = e?.message ?? 'Erro ao remover bloqueio.';
    }
  }

  function fmtDateTime(iso: string) {
    const d = new Date(iso);
    return d.toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  }
</script>

<svelte:head><title>Disponibilidade — Bazarof</title></svelte:head>

<div class="mx-auto max-w-2xl">

  <!-- Cabeçalho -->
  <div class="mb-6 flex items-center justify-between">
    <div>
      <div class="mb-1 flex items-center gap-2">
        <a href="/app/schedule" class="text-sm text-gray-400 hover:text-gray-600">← Agenda</a>
      </div>
      <h1 class="text-lg font-bold text-gray-900">Disponibilidade</h1>
      <p class="text-sm text-gray-500">Defina os horários semanais disponíveis para aulas</p>
    </div>

    {#if isOwnerOrAdmin && teachers.length > 1}
      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-500">Professor</label>
        <select
          bind:value={selectedTeacherId}
          on:change={onTeacherChange}
          class="rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
        >
          <option value={null}>Todos</option>
          {#each teachers as t (t.id)}
            <option value={t.id}>{t.full_name}</option>
          {/each}
        </select>
      </div>
    {/if}
  </div>

  {#if saveError}
    <div class="mb-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{saveError}</div>
  {/if}

  {#if loading}
    <div class="space-y-3">
      {#each Array(7) as _}
        <div class="h-16 animate-pulse rounded-xl bg-gray-100"></div>
      {/each}
    </div>

  {:else if error}
    <p class="text-sm text-gray-400">{error}</p>

  {:else}
    <div class="space-y-3">
      {#each WEEKDAY_FULL as dayName, i}
        {@const daySlots = slotsByDay.get(i) ?? []}
        {@const schoolDay = schoolHours.get(i)}

        <div class="rounded-xl bg-white ring-1 ring-gray-100">
          <!-- Cabeçalho do dia -->
          <div class="flex items-center justify-between px-4 py-3">
            <div class="flex items-center gap-2">
              <span class="text-sm font-semibold text-gray-700">{dayName}</span>
              {#if schoolDay}
                <span class="rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-400">
                  Escola: {schoolDay.open}–{schoolDay.close}
                </span>
              {:else if $currentTenant?.business_hours}
                <span class="text-xs text-gray-300">Escola fechada</span>
              {/if}
            </div>
            <button
              type="button"
              on:click={() => { openFormDay = openFormDay === i ? null : i; saveError = ''; }}
              class="flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-blue-600 hover:bg-blue-50 transition"
            >
              <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.5">
                <path stroke-linecap="round" stroke-linejoin="round" d="M12 4.5v15m7.5-7.5h-15"/>
              </svg>
              Adicionar
            </button>
          </div>

          <!-- Chips de slots existentes -->
          {#if daySlots.length > 0}
            <div class="flex flex-wrap gap-2 border-t border-gray-50 px-4 pb-3 pt-2">
              {#each daySlots as slot (slot.id)}
                <span class="flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
                  {fmtTime(slot.start_time)} – {fmtTime(slot.end_time)}
                  <button
                    type="button"
                    on:click={() => handleDelete(slot.id)}
                    class="ml-0.5 rounded-full p-0.5 text-indigo-400 hover:bg-indigo-100 hover:text-indigo-600 transition"
                    aria-label="Remover"
                  >
                    <svg class="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.5">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
                    </svg>
                  </button>
                </span>
              {/each}
            </div>
          {/if}

          <!-- Mini-form inline -->
          {#if openFormDay === i}
            <div class="flex items-center gap-2 border-t border-gray-50 px-4 pb-3 pt-2">
              <input
                type="time"
                bind:value={addForm.start_time}
                class="rounded-lg border border-gray-200 px-2 py-1.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
              <span class="text-xs text-gray-400">às</span>
              <input
                type="time"
                bind:value={addForm.end_time}
                class="rounded-lg border border-gray-200 px-2 py-1.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
              <button
                type="button"
                on:click={() => handleAdd(i)}
                disabled={saving}
                class="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition"
              >
                {saving ? 'Salvando…' : 'Salvar'}
              </button>
              <button
                type="button"
                on:click={() => { openFormDay = null; saveError = ''; }}
                class="rounded-lg px-3 py-1.5 text-xs font-medium text-gray-500 hover:bg-gray-100 transition"
              >
                Cancelar
              </button>
            </div>
          {/if}
        </div>
      {/each}
    </div>
  {/if}

  <!-- ======================================================================
       Bloqueios pontuais (TimeBlocks)
       ====================================================================== -->
  <div class="mt-8">
    <div class="mb-4 flex items-center justify-between">
      <div>
        <h2 class="text-base font-bold text-gray-800">Bloqueios pontuais</h2>
        <p class="text-xs text-gray-400">Férias, consultas, feriados — períodos onde não há aulas</p>
      </div>
      <button
        type="button"
        on:click={() => { showBlockForm = !showBlockForm; blockError = ''; }}
        class="flex items-center gap-1.5 rounded-lg bg-gray-800 px-3 py-2 text-xs font-semibold text-white hover:bg-gray-900 transition"
      >
        <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.5">
          <path stroke-linecap="round" stroke-linejoin="round" d="M12 4.5v15m7.5-7.5h-15"/>
        </svg>
        Novo bloqueio
      </button>
    </div>

    {#if blockError}
      <div class="mb-3 rounded-lg bg-amber-50 px-4 py-2 text-xs text-amber-700">{blockError}</div>
    {/if}

    {#if showBlockForm}
      <div class="mb-4 rounded-xl border border-gray-200 bg-white p-4 shadow-sm">
        <p class="mb-3 text-sm font-semibold text-gray-700">Novo bloqueio</p>
        <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div class="col-span-2 sm:col-span-1">
            <label class="mb-1 block text-[11px] font-semibold text-gray-500">Data</label>
            <input type="date" bind:value={blockForm.date}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
          <div>
            <label class="mb-1 block text-[11px] font-semibold text-gray-500">Início</label>
            <input type="time" bind:value={blockForm.start_time}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"/>
          </div>
          <div>
            <label class="mb-1 block text-[11px] font-semibold text-gray-500">Fim</label>
            <input type="time" bind:value={blockForm.end_time}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"/>
          </div>
          <div class="col-span-2 sm:col-span-4">
            <label class="mb-1 block text-[11px] font-semibold text-gray-500">Motivo (opcional)</label>
            <input type="text" bind:value={blockForm.reason} placeholder="Ex.: Férias, Médico, Feriado…"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
        </div>
        <div class="mt-3 flex gap-2">
          <button type="button" on:click={handleBlockCreate} disabled={blockSaving}
            class="rounded-lg bg-gray-800 px-4 py-2 text-xs font-semibold text-white hover:bg-gray-900 disabled:opacity-60 transition">
            {blockSaving ? 'Salvando…' : 'Criar bloqueio'}
          </button>
          <button type="button" on:click={() => { showBlockForm = false; blockError = ''; }}
            class="rounded-lg px-4 py-2 text-xs font-medium text-gray-500 hover:bg-gray-100 transition">
            Cancelar
          </button>
        </div>
      </div>
    {/if}

    {#if blocksLoading}
      <div class="space-y-2">
        {#each Array(3) as _}
          <div class="h-12 animate-pulse rounded-xl bg-gray-100"></div>
        {/each}
      </div>
    {:else if timeBlocks.length === 0}
      <div class="rounded-xl border border-dashed border-gray-200 py-10 text-center">
        <p class="text-sm text-gray-300">Nenhum bloqueio cadastrado</p>
      </div>
    {:else}
      <div class="space-y-2">
        {#each timeBlocks as block (block.id)}
          <div class="flex items-center justify-between rounded-xl bg-white px-4 py-3 ring-1 ring-gray-100">
            <div>
              <p class="text-sm font-semibold text-gray-700">{block.reason ?? 'Bloqueio'}</p>
              <p class="text-xs text-gray-400">
                {fmtDateTime(block.starts_at)} → {fmtDateTime(block.ends_at)}
              </p>
            </div>
            <button
              type="button"
              on:click={() => handleBlockDelete(block.id)}
              class="rounded-lg p-2 text-gray-300 hover:bg-red-50 hover:text-red-500 transition"
              title="Remover bloqueio"
            >
              <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/>
              </svg>
            </button>
          </div>
        {/each}
      </div>
    {/if}
  </div>

</div>
