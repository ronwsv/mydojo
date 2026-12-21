<script lang="ts">
  import { onMount } from 'svelte';
  import { currentUser } from '$lib/stores/auth';
  import { getWhatsAppAvailability, WHATSAPP_UNAVAILABLE_HINT } from '$lib/api/notifications';
  import {
    sendBulkLessonReminder,
    sendBulkLessonReminderWhatsApp,
    getNotificationLogs,
    TEMPLATE_LABELS, CHANNEL_LABELS, STATUS_COLORS,
    type BulkReminderResult,
    type NotificationLogRead,
  } from '$lib/api/notifications';

  // ---------------------------------------------------------------------------
  // Tabs
  // ---------------------------------------------------------------------------

  type Tab = 'send' | 'log';
  let activeTab: Tab = 'send';

  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  // ---------------------------------------------------------------------------
  // Envio em lote
  // ---------------------------------------------------------------------------

  let bulkEmailLoading = false;
  let bulkEmailResult: BulkReminderResult | null = null;
  let bulkEmailError = '';

  let bulkWaLoading = false;
  let bulkWaResult: BulkReminderResult | null = null;
  let bulkWaError = '';

  async function handleBulkEmail() {
    bulkEmailLoading = true;
    bulkEmailError = '';
    bulkEmailResult = null;
    try {
      bulkEmailResult = await sendBulkLessonReminder();
    } catch (e: any) {
      bulkEmailError = e?.message ?? 'Erro ao enviar.';
    } finally {
      bulkEmailLoading = false;
    }
  }

  async function handleBulkWhatsApp() {
    bulkWaLoading = true;
    bulkWaError = '';
    bulkWaResult = null;
    try {
      bulkWaResult = await sendBulkLessonReminderWhatsApp();
    } catch (e: any) {
      bulkWaError = e?.message ?? 'Erro ao enviar.';
    } finally {
      bulkWaLoading = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Log de notificações
  // ---------------------------------------------------------------------------

  let logs: NotificationLogRead[] = [];
  let logsLoading = false;
  let logsError = '';
  let logsLoaded = false;

  async function loadLogs() {
    logsLoading = true;
    logsError = '';
    try {
      logs = await getNotificationLogs(100);
      logsLoaded = true;
    } catch (e: any) {
      logsError = e?.message ?? 'Erro ao carregar histórico.';
    } finally {
      logsLoading = false;
    }
  }

  let whatsappAvailable = true;

  onMount(() => {
    getWhatsAppAvailability().then((ok) => (whatsappAvailable = ok));
    loadLogs();
  });

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------

  function formatDate(iso: string) {
    return new Date(iso).toLocaleString('pt-BR', {
      day: '2-digit', month: '2-digit', year: '2-digit',
      hour: '2-digit', minute: '2-digit',
    });
  }

  function switchTab(tab: string) { activeTab = tab as Tab; }
</script>

<svelte:head><title>Notificações — Bazarof</title></svelte:head>

<div class="mx-auto max-w-3xl">

  <div class="mb-6">
    <h1 class="text-lg font-bold text-gray-900">Notificações</h1>
    <p class="text-sm text-gray-500">Envie mensagens e consulte o histórico de comunicações</p>
  </div>

  <!-- Tabs -->
  <div class="mb-6 flex border-b border-gray-200">
    <button
      on:click={() => switchTab('send')}
      class="mr-1 px-4 py-2.5 text-sm font-medium transition border-b-2
             {activeTab === 'send' ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-800'}"
    >Envios rápidos</button>

    <button
      on:click={() => switchTab('log')}
      class="px-4 py-2.5 text-sm font-medium transition border-b-2
             {activeTab === 'log' ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-800'}"
    >Histórico</button>
  </div>

  <!-- ========== Envios rápidos ========== -->
  {#if activeTab === 'send'}
    <div class="space-y-4">

      {#if !isOwnerOrAdmin}
        <div class="rounded-2xl bg-white p-6 shadow-sm">
          <p class="text-sm text-gray-400">Os envios em lote são disponíveis para administradores. Para enviar lembretes de aulas individuais, acesse a <a href="/app/schedule" class="text-blue-600 hover:underline">Agenda</a>.</p>
        </div>
      {:else}
        <!-- Lembrete de aula — E-mail em lote -->
        <div class="rounded-2xl bg-white p-6 shadow-sm">
          <div class="mb-4 flex items-start gap-3">
            <span class="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-xl bg-blue-50">
              <svg class="h-5 w-5 text-blue-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"/>
              </svg>
            </span>
            <div>
              <h2 class="text-sm font-semibold text-gray-800">Lembrete de aula em lote — E-mail</h2>
              <p class="text-xs text-gray-400">Envia e-mail para todos os alunos com aulas nas próximas 24h que ainda não receberam lembrete.</p>
            </div>
          </div>

          {#if bulkEmailError}
            <div class="mb-3 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{bulkEmailError}</div>
          {/if}
          {#if bulkEmailResult}
            <div class="mb-3 rounded-lg bg-green-50 p-3 text-sm ring-1 ring-green-200">
              <p class="font-semibold text-green-800">Envio concluído</p>
              <div class="mt-2 grid grid-cols-4 gap-2 text-center">
                {#each [
                  ['Elegíveis', bulkEmailResult.total_eligible, 'text-gray-700'],
                  ['Enviados',  bulkEmailResult.sent,           'text-green-700'],
                  ['Falharam',  bulkEmailResult.failed,         'text-red-600'],
                  ['Pulados',   bulkEmailResult.skipped,        'text-amber-600'],
                ] as [label, count, color]}
                  <div>
                    <p class="text-lg font-bold {color}">{count}</p>
                    <p class="text-xs text-gray-500">{label}</p>
                  </div>
                {/each}
              </div>
            </div>
          {/if}

          <button
            on:click={handleBulkEmail}
            disabled={bulkEmailLoading}
            class="flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition"
          >
            {#if bulkEmailLoading}
              <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
            {/if}
            Enviar lembretes por e-mail
          </button>
        </div>

        <!-- Lembrete de aula — WhatsApp em lote -->
        <div class="rounded-2xl bg-white p-6 shadow-sm">
          <div class="mb-4 flex items-start gap-3">
            <span class="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-xl bg-green-50">
              <svg class="h-5 w-5 text-green-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z"/>
              </svg>
            </span>
            <div>
              <h2 class="text-sm font-semibold text-gray-800">Lembrete de aula em lote — WhatsApp</h2>
              <p class="text-xs text-gray-400">Envia mensagem via WhatsApp (WAHA) para alunos com aulas nas próximas 24h. Requer telefone cadastrado.</p>
            </div>
          </div>

          {#if bulkWaError}
            <div class="mb-3 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{bulkWaError}</div>
          {/if}
          {#if bulkWaResult}
            <div class="mb-3 rounded-lg bg-green-50 p-3 text-sm ring-1 ring-green-200">
              <p class="font-semibold text-green-800">Envio concluído</p>
              <div class="mt-2 grid grid-cols-4 gap-2 text-center">
                {#each [
                  ['Elegíveis', bulkWaResult.total_eligible, 'text-gray-700'],
                  ['Enviados',  bulkWaResult.sent,           'text-green-700'],
                  ['Falharam',  bulkWaResult.failed,         'text-red-600'],
                  ['Pulados',   bulkWaResult.skipped,        'text-amber-600'],
                ] as [label, count, color]}
                  <div>
                    <p class="text-lg font-bold {color}">{count}</p>
                    <p class="text-xs text-gray-500">{label}</p>
                  </div>
                {/each}
              </div>
            </div>
          {/if}

          <button
            on:click={handleBulkWhatsApp}
            disabled={bulkWaLoading || !whatsappAvailable}
            title={whatsappAvailable ? undefined : WHATSAPP_UNAVAILABLE_HINT}
            class="flex items-center gap-2 rounded-lg bg-green-600 px-5 py-2 text-sm font-semibold text-white hover:bg-green-700 disabled:opacity-60 transition"
          >
            {#if bulkWaLoading}
              <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
            {/if}
            Enviar lembretes por WhatsApp
          </button>
        </div>
      {/if}

      <div class="rounded-2xl bg-white p-6 shadow-sm">
        <h2 class="mb-2 text-sm font-semibold text-gray-800">Notificações individuais</h2>
        <p class="text-sm text-gray-400">
          Para enviar lembretes ou cobranças para um aluno/aula específico, acesse:
        </p>
        <ul class="mt-3 space-y-1.5 text-sm">
          <li>
            <a href="/app/schedule" class="text-blue-600 hover:underline">Agenda</a>
            <span class="text-gray-400"> — lembrete de aula individual</span>
          </li>
          <li>
            <a href="/app/financial" class="text-blue-600 hover:underline">Financeiro</a>
            <span class="text-gray-400"> — envio de cobrança ou lembrete de pagamento</span>
          </li>
          <li>
            <a href="/app/students" class="text-blue-600 hover:underline">Alunos</a>
            <span class="text-gray-400"> — boas-vindas para novo aluno</span>
          </li>
        </ul>
      </div>

    </div>

  <!-- ========== Histórico ========== -->
  {:else if activeTab === 'log'}
    <div class="rounded-2xl bg-white shadow-sm">
      <div class="flex items-center justify-between border-b border-gray-100 px-5 py-4">
        <h2 class="text-sm font-semibold text-gray-800">Histórico de notificações</h2>
        <button
          on:click={loadLogs}
          disabled={logsLoading}
          class="flex items-center gap-1.5 rounded-lg border border-gray-200 px-3 py-1.5 text-xs text-gray-600 hover:bg-gray-50 disabled:opacity-50 transition"
        >
          {#if logsLoading}
            <span class="h-3 w-3 animate-spin rounded-full border-2 border-gray-400 border-t-transparent"></span>
          {:else}
            <svg class="h-3 w-3" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
            </svg>
          {/if}
          Atualizar
        </button>
      </div>

      {#if logsLoading && !logsLoaded}
        <div class="flex items-center justify-center py-12">
          <div class="h-6 w-6 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div>
        </div>
      {:else if logsError}
        <p class="px-5 py-8 text-center text-sm text-red-500">{logsError}</p>
      {:else if logs.length === 0}
        <p class="px-5 py-8 text-center text-sm text-gray-400">Nenhuma notificação enviada ainda.</p>
      {:else}
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead>
              <tr class="border-b border-gray-100 text-left text-xs font-semibold text-gray-500">
                <th class="px-5 py-3">Data/Hora</th>
                <th class="px-3 py-3">Canal</th>
                <th class="px-3 py-3">Tipo</th>
                <th class="px-3 py-3">Destinatário</th>
                <th class="px-3 py-3">Status</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-50">
              {#each logs as log (log.id)}
                <tr class="hover:bg-gray-50/50">
                  <td class="px-5 py-3 text-xs text-gray-500">{formatDate(log.sent_at)}</td>
                  <td class="px-3 py-3">
                    <span class="text-xs font-medium text-gray-700">
                      {CHANNEL_LABELS[log.channel] ?? log.channel}
                    </span>
                  </td>
                  <td class="px-3 py-3 text-xs text-gray-600">
                    {TEMPLATE_LABELS[log.template] ?? log.template}
                  </td>
                  <td class="px-3 py-3 text-xs text-gray-600 max-w-[180px] truncate">
                    {log.recipient_email ?? log.recipient_phone ?? '—'}
                  </td>
                  <td class="px-3 py-3">
                    <span class="inline-flex rounded-full px-2 py-0.5 text-xs font-semibold {STATUS_COLORS[log.status]}">
                      {log.status === 'sent' ? 'Enviado' : 'Falhou'}
                    </span>
                    {#if log.error_detail}
                      <p class="mt-0.5 text-xs text-red-400 truncate max-w-[140px]" title={log.error_detail}>
                        {log.error_detail}
                      </p>
                    {/if}
                  </td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {/if}
    </div>
  {/if}

</div>
