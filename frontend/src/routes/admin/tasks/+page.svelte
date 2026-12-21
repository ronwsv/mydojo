<script lang="ts">
  import {
    triggerGenerateInvoices,
    triggerMarkOverdue,
    triggerLessonReminders,
    triggerPaymentReminders,
    getTaskStatus,
    type TaskQueued,
    type TaskStatus,
  } from '$lib/api/tasks';

  // ---------------------------------------------------------------------------
  // Estado por tarefa
  // ---------------------------------------------------------------------------

  interface TaskState {
    loading: boolean;
    error: string;
    queued: TaskQueued | null;
    status: TaskStatus | null;
    polling: boolean;
  }

  function emptyTask(): TaskState {
    return { loading: false, error: '', queued: null, status: null, polling: false };
  }

  let tasks: Record<string, TaskState> = {
    generateInvoices: emptyTask(),
    markOverdue:      emptyTask(),
    lessonReminders:  emptyTask(),
    paymentReminders: emptyTask(),
  };

  // Mês de referência para geração de mensalidades
  function currentYearMonth() {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
  }
  let refMonth = currentYearMonth();

  // ---------------------------------------------------------------------------
  // Polling de status
  // ---------------------------------------------------------------------------

  async function pollStatus(key: string) {
    const state = tasks[key];
    if (!state.queued) return;
    state.polling = true;
    tasks = { ...tasks };

    let attempts = 0;
    const maxAttempts = 30; // ~30s timeout

    while (attempts < maxAttempts) {
      await new Promise(r => setTimeout(r, 1000));
      try {
        const status = await getTaskStatus(state.queued.task_id);
        tasks[key].status = status;
        tasks = { ...tasks };
        if (status.state === 'SUCCESS' || status.state === 'FAILURE') break;
      } catch { break; }
      attempts++;
    }
    tasks[key].polling = false;
    tasks = { ...tasks };
  }

  // ---------------------------------------------------------------------------
  // Trigger genérico
  // ---------------------------------------------------------------------------

  const CONFIRM_MSGS: Record<string, string> = {
    generateInvoices: 'Gerar mensalidades para TODOS os tenants ativos no mês selecionado?\n\nA task é idempotente (não duplica faturas já existentes), mas afeta toda a plataforma.',
    markOverdue:      'Marcar como vencidas TODAS as faturas pendentes fora do prazo, em todos os tenants?',
    lessonReminders:  'Enviar lembretes de aula (email + WhatsApp) para TODOS os alunos da plataforma com aula nas próximas 24h?\n\nIsto pode gerar um pico de envios.',
    paymentReminders: 'Enviar lembretes de pagamento para TODOS os alunos inadimplentes da plataforma?\n\nIsto pode gerar um pico de envios.',
  };

  async function trigger(key: string, fn: () => Promise<TaskQueued>) {
    if (typeof window !== 'undefined' && !window.confirm(CONFIRM_MSGS[key] ?? 'Executar para todos os tenants?')) return;
    tasks[key] = { ...emptyTask(), loading: true };
    tasks = { ...tasks };
    try {
      const queued = await fn();
      tasks[key] = { ...emptyTask(), queued, polling: true };
      tasks = { ...tasks };
      pollStatus(key);
    } catch (e: any) {
      tasks[key] = { ...emptyTask(), error: e?.message ?? 'Erro ao acionar tarefa.' };
      tasks = { ...tasks };
    }
  }

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------

  function stateColor(state: string | undefined) {
    if (!state) return 'bg-gray-100 text-gray-500';
    if (state === 'SUCCESS')  return 'bg-green-100 text-green-700';
    if (state === 'FAILURE')  return 'bg-red-100 text-red-600';
    return 'bg-amber-100 text-amber-700'; // PENDING, STARTED, RETRY
  }

  const STATE_LABELS: Record<string, string> = {
    PENDING: 'Aguardando…',
    STARTED: 'Executando…',
    SUCCESS: 'Concluído',
    FAILURE: 'Falhou',
    RETRY:   'Retentando…',
  };
</script>

<svelte:head><title>Tarefas — Bazarof</title></svelte:head>

<div class="mx-auto max-w-2xl space-y-6">

  <div>
    <h1 class="text-lg font-bold text-gray-900">Tarefas administrativas</h1>
    <p class="text-sm text-gray-500">Acione manualmente as rotinas do sistema</p>
  </div>

  <div class="rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">
    <strong>Atenção:</strong> estas ações são executadas para <strong>TODOS os tenants ativos</strong> da plataforma.
    O Celery Beat já dispara essas rotinas automaticamente — use apenas em casos excepcionais (cron falhou, debug, novo ambiente).
  </div>

  <!-- ========== Gerar mensalidades ========== -->
  <div class="rounded-2xl bg-white p-6 shadow-sm">
    <h2 class="mb-1 text-sm font-semibold text-gray-800">Gerar mensalidades</h2>
    <p class="mb-4 text-xs text-gray-400">Cria cobranças mensais para todos os alunos com plano ativo que ainda não têm fatura no mês informado.</p>

    <div class="mb-4 flex items-center gap-3">
      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">Mês de referência</label>
        <input type="month" bind:value={refMonth}
          class="rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
      </div>
    </div>

    {#if tasks.generateInvoices.error}
      <p class="mb-3 text-sm text-red-500">{tasks.generateInvoices.error}</p>
    {/if}
    {#if tasks.generateInvoices.status}
      <div class="mb-3 rounded-lg bg-gray-50 p-3 text-xs font-mono">
        <span class="inline-flex rounded-full px-2 py-0.5 text-xs font-semibold {stateColor(tasks.generateInvoices.status.state)}">
          {STATE_LABELS[tasks.generateInvoices.status.state] ?? tasks.generateInvoices.status.state}
        </span>
        {#if tasks.generateInvoices.status.result}
          <pre class="mt-2 whitespace-pre-wrap text-gray-600">{JSON.stringify(tasks.generateInvoices.status.result, null, 2)}</pre>
        {/if}
        {#if tasks.generateInvoices.status.error}
          <p class="mt-1 text-red-500">{tasks.generateInvoices.status.error}</p>
        {/if}
      </div>
    {/if}

    <button
      on:click={() => trigger('generateInvoices', () => triggerGenerateInvoices(refMonth))}
      disabled={tasks.generateInvoices.loading || tasks.generateInvoices.polling}
      class="flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition"
    >
      {#if tasks.generateInvoices.loading || tasks.generateInvoices.polling}
        <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
      {/if}
      Executar
    </button>
  </div>

  <!-- ========== Marcar vencidos ========== -->
  <div class="rounded-2xl bg-white p-6 shadow-sm">
    <h2 class="mb-1 text-sm font-semibold text-gray-800">Marcar cobranças vencidas</h2>
    <p class="mb-4 text-xs text-gray-400">Atualiza o status de faturas pendentes que passaram da data de vencimento para "vencido".</p>

    {#if tasks.markOverdue.error}
      <p class="mb-3 text-sm text-red-500">{tasks.markOverdue.error}</p>
    {/if}
    {#if tasks.markOverdue.status}
      <div class="mb-3 rounded-lg bg-gray-50 p-3 text-xs font-mono">
        <span class="inline-flex rounded-full px-2 py-0.5 text-xs font-semibold {stateColor(tasks.markOverdue.status.state)}">
          {STATE_LABELS[tasks.markOverdue.status.state] ?? tasks.markOverdue.status.state}
        </span>
        {#if tasks.markOverdue.status.result}
          <pre class="mt-2 whitespace-pre-wrap text-gray-600">{JSON.stringify(tasks.markOverdue.status.result, null, 2)}</pre>
        {/if}
        {#if tasks.markOverdue.status.error}
          <p class="mt-1 text-red-500">{tasks.markOverdue.status.error}</p>
        {/if}
      </div>
    {/if}

    <button
      on:click={() => trigger('markOverdue', triggerMarkOverdue)}
      disabled={tasks.markOverdue.loading || tasks.markOverdue.polling}
      class="flex items-center gap-2 rounded-lg bg-amber-600 px-5 py-2 text-sm font-semibold text-white hover:bg-amber-700 disabled:opacity-60 transition"
    >
      {#if tasks.markOverdue.loading || tasks.markOverdue.polling}
        <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
      {/if}
      Executar
    </button>
  </div>

  <!-- ========== Lembretes de aula ========== -->
  <div class="rounded-2xl bg-white p-6 shadow-sm">
    <h2 class="mb-1 text-sm font-semibold text-gray-800">Enviar lembretes de aula</h2>
    <p class="mb-4 text-xs text-gray-400">Envia e-mail de lembrete para alunos com aulas nas próximas 24 horas que ainda não receberam notificação.</p>

    {#if tasks.lessonReminders.error}
      <p class="mb-3 text-sm text-red-500">{tasks.lessonReminders.error}</p>
    {/if}
    {#if tasks.lessonReminders.status}
      <div class="mb-3 rounded-lg bg-gray-50 p-3 text-xs font-mono">
        <span class="inline-flex rounded-full px-2 py-0.5 text-xs font-semibold {stateColor(tasks.lessonReminders.status.state)}">
          {STATE_LABELS[tasks.lessonReminders.status.state] ?? tasks.lessonReminders.status.state}
        </span>
        {#if tasks.lessonReminders.status.result}
          <pre class="mt-2 whitespace-pre-wrap text-gray-600">{JSON.stringify(tasks.lessonReminders.status.result, null, 2)}</pre>
        {/if}
        {#if tasks.lessonReminders.status.error}
          <p class="mt-1 text-red-500">{tasks.lessonReminders.status.error}</p>
        {/if}
      </div>
    {/if}

    <button
      on:click={() => trigger('lessonReminders', triggerLessonReminders)}
      disabled={tasks.lessonReminders.loading || tasks.lessonReminders.polling}
      class="flex items-center gap-2 rounded-lg bg-purple-600 px-5 py-2 text-sm font-semibold text-white hover:bg-purple-700 disabled:opacity-60 transition"
    >
      {#if tasks.lessonReminders.loading || tasks.lessonReminders.polling}
        <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
      {/if}
      Executar
    </button>
  </div>

  <!-- ========== Lembretes de pagamento ========== -->
  <div class="rounded-2xl bg-white p-6 shadow-sm">
    <h2 class="mb-1 text-sm font-semibold text-gray-800">Enviar lembretes de pagamento</h2>
    <p class="mb-4 text-xs text-gray-400">Envia e-mail de cobrança para alunos com faturas pendentes ou vencidas que ainda não receberam lembrete hoje.</p>

    {#if tasks.paymentReminders.error}
      <p class="mb-3 text-sm text-red-500">{tasks.paymentReminders.error}</p>
    {/if}
    {#if tasks.paymentReminders.status}
      <div class="mb-3 rounded-lg bg-gray-50 p-3 text-xs font-mono">
        <span class="inline-flex rounded-full px-2 py-0.5 text-xs font-semibold {stateColor(tasks.paymentReminders.status.state)}">
          {STATE_LABELS[tasks.paymentReminders.status.state] ?? tasks.paymentReminders.status.state}
        </span>
        {#if tasks.paymentReminders.status.result}
          <pre class="mt-2 whitespace-pre-wrap text-gray-600">{JSON.stringify(tasks.paymentReminders.status.result, null, 2)}</pre>
        {/if}
        {#if tasks.paymentReminders.status.error}
          <p class="mt-1 text-red-500">{tasks.paymentReminders.status.error}</p>
        {/if}
      </div>
    {/if}

    <button
      on:click={() => trigger('paymentReminders', triggerPaymentReminders)}
      disabled={tasks.paymentReminders.loading || tasks.paymentReminders.polling}
      class="flex items-center gap-2 rounded-lg bg-red-600 px-5 py-2 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-60 transition"
    >
      {#if tasks.paymentReminders.loading || tasks.paymentReminders.polling}
        <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
      {/if}
      Executar
    </button>
  </div>

</div>
