<!--
  TerminateStudentModal — encerramento consolidado de vínculo do aluno.

  Mobile-first: full-screen em <md:, centralizado em >=md:.
  Carrega o lifecycle-summary ao abrir e mostra preview do impacto
  (X cobranças, Y contratos). Permite desmarcar partes individuais
  da cascata. Obriga texto livre quando motivo = "outro".
-->
<script lang="ts">
  import { createEventDispatcher, onMount } from 'svelte';
  import {
    getStudentLifecycleSummary,
    terminateStudent,
    TERMINATION_REASON_LABELS,
    type FutureLessonItem,
    type LifecycleSummary,
    type TerminationReason,
    type TerminationResult,
  } from '$lib/api/students';

  export let studentId: number;
  export let studentName: string = '';

  const dispatch = createEventDispatcher<{
    close: void;
    done: TerminationResult;
  }>();

  let summary: LifecycleSummary | null = null;
  let loading = true;
  let submitting = false;
  let error: string | null = null;
  let partialResult: TerminationResult | null = null;

  let reasonCategory: TerminationReason = 'aluno_desistiu';
  let reasonText = '';
  let cancelInvoices = true;
  let cancelContracts = true;
  let archiveStudent = true;
  // IDs das aulas marcadas para cancelar (subset de summary.future_lessons).
  // Default: todas. O operador desmarca para cobrir aviso prévio (mantém aulas
  // do mês corrente, cancela só as do mês seguinte em diante).
  let selectedLessonIds: Set<number> = new Set();
  // Quais séries estão expandidas (mostrando aulas individuais).
  let expandedSeries: Set<string> = new Set();

  const brl = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
  const dtFmt = new Intl.DateTimeFormat('pt-BR', {
    weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
  });
  function formatLessonDateTime(iso: string): string {
    return dtFmt.format(new Date(iso));
  }
  function weekdayTimeLabel(iso: string): string {
    const d = new Date(iso);
    const wd = ['Dom','Seg','Ter','Qua','Qui','Sex','Sáb'][d.getDay()];
    const hh = String(d.getHours()).padStart(2, '0');
    const mm = String(d.getMinutes()).padStart(2, '0');
    return `${wd} ${hh}:${mm}`;
  }

  // Agrupa as future_lessons por recurrence_group_id. Aulas avulsas
  // (recurrence_group_id === null) ficam em um grupo virtual com key 'avulsas'.
  type LessonGroup = {
    key: string;
    label: string;       // "Toda terça às 14:00" ou "Aulas avulsas"
    lessons: FutureLessonItem[];
  };
  $: groups = ((): LessonGroup[] => {
    if (!summary) return [];
    const map = new Map<string, FutureLessonItem[]>();
    for (const l of summary.future_lessons) {
      const k = l.recurrence_group_id == null ? 'avulsas' : `g${l.recurrence_group_id}`;
      if (!map.has(k)) map.set(k, []);
      map.get(k)!.push(l);
    }
    const out: LessonGroup[] = [];
    for (const [k, lessons] of map) {
      if (k === 'avulsas') {
        out.push({ key: k, label: 'Aulas avulsas', lessons });
      } else {
        out.push({ key: k, label: `Série semanal — ${weekdayTimeLabel(lessons[0].scheduled_at)} (${lessons.length} aulas)`, lessons });
      }
    }
    // Avulsas por último.
    return out.sort((a, b) => (a.key === 'avulsas' ? 1 : b.key === 'avulsas' ? -1 : 0));
  })();

  // Quantos da série estão marcados? Usado para tri-state do checkbox da série.
  function groupSelectionState(g: LessonGroup): 'all' | 'none' | 'some' {
    let on = 0;
    for (const l of g.lessons) if (selectedLessonIds.has(l.id)) on++;
    if (on === 0) return 'none';
    if (on === g.lessons.length) return 'all';
    return 'some';
  }

  function toggleGroup(g: LessonGroup) {
    const state = groupSelectionState(g);
    if (state === 'all') {
      for (const l of g.lessons) selectedLessonIds.delete(l.id);
    } else {
      for (const l of g.lessons) selectedLessonIds.add(l.id);
    }
    selectedLessonIds = selectedLessonIds;  // trigger reactivity
  }
  function toggleLesson(id: number) {
    if (selectedLessonIds.has(id)) selectedLessonIds.delete(id);
    else selectedLessonIds.add(id);
    selectedLessonIds = selectedLessonIds;
  }
  function toggleExpand(key: string) {
    if (expandedSeries.has(key)) expandedSeries.delete(key);
    else expandedSeries.add(key);
    expandedSeries = expandedSeries;
  }
  function toggleAllLessons() {
    if (!summary) return;
    if (selectedLessonIds.size === summary.future_lessons.length) {
      selectedLessonIds = new Set();
    } else {
      selectedLessonIds = new Set(summary.future_lessons.map((l) => l.id));
    }
  }

  onMount(async () => {
    try {
      summary = await getStudentLifecycleSummary(studentId);
      // ajusta defaults com base no que existe
      if (summary.pending_invoices_count === 0) cancelInvoices = false;
      if (summary.active_contracts_count === 0) cancelContracts = false;
      // Default: todas as aulas futuras marcadas (caso mais comum)
      selectedLessonIds = new Set(summary.future_lessons.map((l) => l.id));
    } catch (e: any) {
      error = e?.message ?? 'Falha ao carregar resumo do aluno.';
    } finally {
      loading = false;
    }
  });

  $: needsText = reasonCategory === 'outro';
  $: canSubmit =
    !submitting &&
    (cancelInvoices || cancelContracts || archiveStudent || selectedLessonIds.size > 0) &&
    (!needsText || reasonText.trim().length > 0);

  async function handleSubmit() {
    if (!canSubmit) return;
    submitting = true;
    error = null;
    partialResult = null;
    try {
      const result = await terminateStudent(studentId, {
        reason_category: reasonCategory,
        reason_text: reasonText.trim() || null,
        cancel_invoices: cancelInvoices,
        cancel_contracts: cancelContracts,
        cancel_lesson_ids: selectedLessonIds.size > 0 ? Array.from(selectedLessonIds) : null,
        archive_student: archiveStudent,
      });
      // Se Asaas falhou parcialmente, mostra aviso antes de fechar
      // para o usuário entender que há follow-up na tela de Mensalidades.
      if (result.invoices_pending_asaas > 0) {
        partialResult = result;
        submitting = false;
        // Mantém modal aberto por 2.5s para o usuário ver o aviso, depois fecha.
        setTimeout(() => dispatch('done', result), 2500);
        return;
      }
      dispatch('done', result);
    } catch (e: any) {
      error = e?.message ?? 'Falha ao encerrar vínculo.';
      submitting = false;
    }
  }

  function close() {
    if (!submitting) dispatch('close');
  }
</script>

<!-- Backdrop + container responsivo.
     Mobile (<sm): full-screen (h-[100dvh]).
     Desktop (sm+): flutuante centralizado com max-h-[90dvh]. -->
<div
  class="fixed inset-0 z-[60] flex items-end justify-center bg-black/50 sm:items-center sm:p-4"
  on:click|self={close}
  role="dialog"
  aria-modal="true"
  aria-labelledby="terminate-title"
>
  <div
    class="flex h-[100dvh] w-full flex-col overflow-hidden bg-white shadow-2xl sm:h-auto sm:max-h-[90dvh] sm:max-w-md sm:rounded-2xl"
  >
    <!-- Header -->
    <header class="flex items-start justify-between border-b border-gray-100 px-5 py-4">
      <div>
        <h2 id="terminate-title" class="text-base font-semibold text-gray-900">
          Encerrar vínculo
        </h2>
        {#if studentName}
          <p class="mt-0.5 text-sm text-gray-500">{studentName}</p>
        {/if}
      </div>
      <button
        on:click={close}
        disabled={submitting}
        aria-label="Fechar"
        class="-mr-1 -mt-1 rounded-lg p-2 text-gray-400 hover:bg-gray-100 hover:text-gray-600 disabled:opacity-50"
      >
        <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
        </svg>
      </button>
    </header>

    <!-- Conteúdo (scroll) -->
    <div class="flex-1 overflow-y-auto px-5 py-4">
      {#if loading}
        <div class="flex items-center gap-2 text-sm text-gray-500">
          <span class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-gray-600"></span>
          Carregando resumo…
        </div>
      {:else if error && !summary}
        <p class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>
      {:else if summary}
        <!-- Preview do impacto -->
        <p class="mb-3 text-sm text-gray-600">
          Selecione o que será encerrado para <strong class="text-gray-900">{summary.student_name}</strong>:
        </p>

        <div class="space-y-2.5">
          <!-- Cobranças -->
          <label class="flex items-start gap-3 rounded-xl border border-gray-200 p-3 hover:border-gray-300">
            <input
              type="checkbox"
              bind:checked={cancelInvoices}
              disabled={summary.pending_invoices_count === 0}
              class="mt-0.5 h-5 w-5 rounded border-gray-300 text-red-600 focus:ring-red-500"
            />
            <span class="flex-1">
              <span class="block text-sm font-medium text-gray-900">
                💰 Cancelar {summary.pending_invoices_count} cobrança{summary.pending_invoices_count === 1 ? '' : 's'} pendente{summary.pending_invoices_count === 1 ? '' : 's'}
              </span>
              {#if summary.pending_invoices_count > 0}
                <span class="block text-xs text-gray-500">
                  Total: {brl.format(summary.pending_invoices_total)} · revoga PIX/boleto no Asaas
                </span>
              {:else}
                <span class="block text-xs text-gray-400">Nenhuma cobrança pendente.</span>
              {/if}
            </span>
          </label>

          <!-- Contratos -->
          <label class="flex items-start gap-3 rounded-xl border border-gray-200 p-3 hover:border-gray-300">
            <input
              type="checkbox"
              bind:checked={cancelContracts}
              disabled={summary.active_contracts_count === 0}
              class="mt-0.5 h-5 w-5 rounded border-gray-300 text-red-600 focus:ring-red-500"
            />
            <span class="flex-1">
              <span class="block text-sm font-medium text-gray-900">
                📄 Cancelar {summary.active_contracts_count} contrato{summary.active_contracts_count === 1 ? '' : 's'} ativo{summary.active_contracts_count === 1 ? '' : 's'}
              </span>
              {#if summary.active_contracts_count === 0}
                <span class="block text-xs text-gray-400">Nenhum contrato ativo.</span>
              {:else}
                <span class="block text-xs text-gray-500">Inclui rascunhos, enviados e assinados</span>
              {/if}
            </span>
          </label>

          <!-- Aulas futuras: linha sempre visível (mesmo padrão de cobranças/contratos).
               Quando há aulas, expande para mostrar agrupamento por série. -->
          {#if summary.future_lessons.length === 0}
            <label class="flex items-start gap-3 rounded-xl border border-gray-200 p-3">
              <input
                type="checkbox"
                disabled
                class="mt-0.5 h-5 w-5 rounded border-gray-300 text-red-600 focus:ring-red-500"
              />
              <span class="flex-1">
                <span class="block text-sm font-medium text-gray-900">📅 Cancelar aulas futuras</span>
                <span class="block text-xs text-gray-400">Nenhuma aula futura agendada.</span>
              </span>
            </label>
          {:else}
            <div class="rounded-xl border border-gray-200 p-3">
              <div class="flex items-start gap-3">
                <input
                  type="checkbox"
                  checked={selectedLessonIds.size === summary.future_lessons.length}
                  indeterminate={selectedLessonIds.size > 0 && selectedLessonIds.size < summary.future_lessons.length}
                  on:change={toggleAllLessons}
                  class="mt-0.5 h-5 w-5 rounded border-gray-300 text-red-600 focus:ring-red-500"
                />
                <div class="flex-1">
                  <p class="text-sm font-medium text-gray-900">
                    📅 Cancelar {selectedLessonIds.size} de {summary.future_lessons.length} aula{summary.future_lessons.length === 1 ? '' : 's'} futura{summary.future_lessons.length === 1 ? '' : 's'}
                  </p>
                  <p class="text-xs text-gray-500">
                    Desmarque as que o aluno ainda vai ter (ex: aviso prévio de 30 dias).
                  </p>
                </div>
              </div>

              <ul class="mt-3 space-y-1.5">
                {#each groups as g}
                  {@const state = groupSelectionState(g)}
                  {@const expanded = expandedSeries.has(g.key)}
                  <li class="rounded-lg bg-gray-50">
                    <div class="flex items-center gap-2 px-2.5 py-1.5">
                      <input
                        type="checkbox"
                        checked={state === 'all'}
                        indeterminate={state === 'some'}
                        on:change={() => toggleGroup(g)}
                        class="h-4 w-4 rounded border-gray-300 text-red-600 focus:ring-red-500"
                      />
                      <button
                        type="button"
                        class="flex-1 text-left text-xs text-gray-700 hover:text-gray-900"
                        on:click={() => toggleExpand(g.key)}
                      >
                        {g.label}
                      </button>
                      <button
                        type="button"
                        class="text-gray-400 hover:text-gray-600"
                        on:click={() => toggleExpand(g.key)}
                        aria-label={expanded ? 'Recolher' : 'Expandir'}
                      >
                        <svg class="h-4 w-4 transition-transform {expanded ? 'rotate-180' : ''}" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                          <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7" />
                        </svg>
                      </button>
                    </div>
                    {#if expanded}
                      <ul class="space-y-1 pb-2 pl-9 pr-2.5">
                        {#each g.lessons as l}
                          <li>
                            <label class="flex items-center gap-2 text-xs text-gray-600">
                              <input
                                type="checkbox"
                                checked={selectedLessonIds.has(l.id)}
                                on:change={() => toggleLesson(l.id)}
                                class="h-3.5 w-3.5 rounded border-gray-300 text-red-600 focus:ring-red-500"
                              />
                              {formatLessonDateTime(l.scheduled_at)} · {l.duration_minutes}min
                            </label>
                          </li>
                        {/each}
                      </ul>
                    {/if}
                  </li>
                {/each}
              </ul>
            </div>
          {/if}

          <!-- Arquivar aluno -->
          <label class="flex items-start gap-3 rounded-xl border border-gray-200 p-3 hover:border-gray-300">
            <input
              type="checkbox"
              bind:checked={archiveStudent}
              class="mt-0.5 h-5 w-5 rounded border-gray-300 text-red-600 focus:ring-red-500"
            />
            <span class="flex-1">
              <span class="block text-sm font-medium text-gray-900">👤 Arquivar aluno</span>
              <span class="block text-xs text-gray-500">
                {#if selectedLessonIds.size > 0 && selectedLessonIds.size < (summary.future_lessons?.length ?? 0)}
                  Aulas mantidas continuam visíveis na agenda mesmo após arquivar.
                {:else}
                  Pode ser reativado depois em "Arquivados".
                {/if}
              </span>
            </span>
          </label>
        </div>

        <!-- Motivo -->
        <div class="mt-5">
          <label class="block text-sm font-medium text-gray-700" for="reason-category">Motivo</label>
          <select
            id="reason-category"
            bind:value={reasonCategory}
            class="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm text-gray-900 focus:border-red-500 focus:ring-red-500"
          >
            {#each Object.entries(TERMINATION_REASON_LABELS) as [value, label]}
              <option value={value}>{label}</option>
            {/each}
          </select>
        </div>

        {#if needsText}
          <div class="mt-3">
            <label class="block text-sm font-medium text-gray-700" for="reason-text">
              Detalhe <span class="text-red-600">*</span>
            </label>
            <textarea
              id="reason-text"
              bind:value={reasonText}
              rows="3"
              maxlength="500"
              placeholder="Descreva o motivo…"
              class="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-red-500 focus:ring-red-500"
            ></textarea>
          </div>
        {:else}
          <div class="mt-3">
            <label class="block text-sm font-medium text-gray-700" for="reason-text-opt">
              Observação <span class="text-xs text-gray-400">(opcional)</span>
            </label>
            <textarea
              id="reason-text-opt"
              bind:value={reasonText}
              rows="2"
              maxlength="500"
              class="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-red-500 focus:ring-red-500"
            ></textarea>
          </div>
        {/if}

        <p class="mt-4 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
          ⚠️ Se a revogação no Asaas falhar, a cobrança fica em "Aguardando Asaas" e tenta de novo automaticamente.
        </p>

        {#if partialResult && partialResult.invoices_pending_asaas > 0}
          <div class="mt-3 rounded-lg bg-yellow-50 px-3 py-2 text-xs text-yellow-900">
            ⏳ <strong>{partialResult.invoices_pending_asaas}</strong> cobrança(s) ficaram em "Aguardando Asaas".
            Vão tentar de novo automaticamente, ou você pode ir em
            <a href="/app/financial?status=pending_cancel" class="underline">Mensalidades</a>
            e clicar em "Tentar agora".
          </div>
        {/if}

        {#if error}
          <p class="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>
        {/if}
      {/if}
    </div>

    <!-- Footer (botões fixos) -->
    <footer class="flex gap-2 border-t border-gray-100 px-5 py-3 md:py-4">
      <button
        on:click={close}
        disabled={submitting}
        class="flex-1 rounded-lg border border-gray-200 px-4 py-2.5 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50"
      >
        Voltar
      </button>
      <button
        on:click={handleSubmit}
        disabled={!canSubmit || loading}
        class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-red-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-50"
      >
        {#if submitting}
          <span class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
        {/if}
        Encerrar vínculo
      </button>
    </footer>
  </div>
</div>
