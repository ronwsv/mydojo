<script lang="ts">
  import { onMount, onDestroy } from 'svelte';
  import {
    getWhatsAppStatus,
    startWhatsAppSession,
    logoutWhatsAppSession,
    getWhatsAppQrObjectUrl,
    type WhatsAppStatus,
  } from '$lib/api/admin';

  let status: WhatsAppStatus | null = null;
  let qrUrl: string | null = null;
  let loading = true;
  let actionBusy = false;
  let error = '';

  // Polling: enquanto a sessão está em SCAN_QR_CODE o QR regenera a cada
  // poucos segundos no WAHA — recarregamos status + QR em loop até parear.
  let pollTimer: ReturnType<typeof setInterval> | null = null;
  const POLL_MS = 5000;

  function revokeQr() {
    if (qrUrl) {
      URL.revokeObjectURL(qrUrl);
      qrUrl = null;
    }
  }

  async function refresh() {
    try {
      status = await getWhatsAppStatus();
      error = status.error ?? '';
      if (status.status === 'SCAN_QR_CODE') {
        // QR fresco a cada ciclo; revoga o anterior pra não vazar blobs.
        const next = await getWhatsAppQrObjectUrl();
        revokeQr();
        qrUrl = next;
      } else {
        revokeQr();
      }
    } catch (e: any) {
      error = e?.message || 'Erro ao consultar status do WhatsApp.';
    } finally {
      loading = false;
    }
  }

  function startPolling() {
    if (pollTimer) return;
    pollTimer = setInterval(refresh, POLL_MS);
  }

  function stopPolling() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  // Liga/desliga o polling conforme o estado: só faz sentido enquanto
  // aguarda o scan ou a sessão está subindo.
  $: if (status) {
    if (status.status === 'SCAN_QR_CODE' || status.status === 'STARTING') {
      startPolling();
    } else {
      stopPolling();
    }
  }

  async function handleStart() {
    actionBusy = true;
    error = '';
    try {
      status = await startWhatsAppSession();
      await refresh();
    } catch (e: any) {
      error = e?.message || 'Falha ao iniciar a sessão.';
    } finally {
      actionBusy = false;
    }
  }

  async function handleLogout() {
    if (!confirm('Desconectar o WhatsApp? As notificações deixarão de ser enviadas até parear de novo.')) return;
    actionBusy = true;
    error = '';
    try {
      status = await logoutWhatsAppSession();
      await refresh();
    } catch (e: any) {
      error = e?.message || 'Falha ao desconectar.';
    } finally {
      actionBusy = false;
    }
  }

  onMount(refresh);
  onDestroy(() => {
    stopPolling();
    revokeQr();
  });

  // Rótulos amigáveis por estado.
  const labels: Record<string, { text: string; color: string }> = {
    NOT_CONFIGURED: { text: 'Não configurado', color: '#9ca3af' },
    STOPPED:        { text: 'Desconectado',    color: '#9ca3af' },
    STARTING:       { text: 'Iniciando…',      color: '#f59e0b' },
    SCAN_QR_CODE:   { text: 'Aguardando leitura do QR', color: '#f59e0b' },
    WORKING:        { text: 'Conectado',       color: '#34d399' },
    FAILED:         { text: 'Falhou',          color: '#f87171' },
    ERROR:          { text: 'Erro de conexão', color: '#f87171' },
  };
  $: badge = status ? (labels[status.status] ?? { text: status.status, color: '#9ca3af' }) : null;
</script>

<svelte:head><title>WhatsApp — Painel Admin</title></svelte:head>

<div class="space-y-6 p-6">
  <!-- Cabeçalho -->
  <div>
    <h1 class="text-2xl font-bold" style="color: #818cf8;">WhatsApp da Plataforma</h1>
    <p class="mt-1 text-sm" style="color: rgba(255,255,255,0.45);">
      Conta única usada para enviar lembretes, cobranças e notificações às escolas.
    </p>
  </div>

  {#if loading}
    <div class="flex justify-center py-12">
      <div class="h-8 w-8 animate-spin rounded-full border-4 border-indigo-500 border-t-transparent"></div>
    </div>
  {:else}
    <div class="rounded-xl border p-6 shadow-sm"
         style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;">

      <!-- Status -->
      <div class="flex items-center justify-between gap-4">
        <div class="flex items-center gap-3">
          <span class="text-sm" style="color: rgba(255,255,255,0.5);">Status:</span>
          {#if badge}
            <span class="inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm font-semibold"
                  style="background-color: {badge.color}22; color: {badge.color};">
              <span class="h-2 w-2 rounded-full" style="background-color: {badge.color};"></span>
              {badge.text}
            </span>
          {/if}
        </div>
        <button
          on:click={refresh}
          class="rounded-lg px-3 py-1.5 text-sm transition hover:bg-gray-800"
          style="color: rgba(255,255,255,0.5);"
        >
          Atualizar
        </button>
      </div>

      {#if error}
        <div class="mt-4 rounded-lg border border-red-700/50 bg-red-900/30 p-3 text-sm text-red-300">
          {error}
        </div>
      {/if}

      <!-- Conteúdo por estado -->
      {#if status?.status === 'WORKING'}
        <div class="mt-6 rounded-lg border border-green-700/40 bg-green-900/20 p-5">
          <p class="text-sm font-semibold text-green-300">✅ WhatsApp conectado</p>
          {#if status.me}
            <p class="mt-1 text-sm" style="color: rgba(255,255,255,0.6);">
              Número: <span class="font-medium text-white">{status.me.id ?? '—'}</span>
              {#if status.me.pushName}<span style="color: rgba(255,255,255,0.4);"> · {status.me.pushName}</span>{/if}
            </p>
          {/if}
          <button
            on:click={handleLogout}
            disabled={actionBusy}
            class="mt-4 rounded-lg border border-red-700/50 px-4 py-2 text-sm font-medium text-red-300 transition hover:bg-red-900/30 disabled:opacity-60"
          >
            {actionBusy ? 'Processando…' : 'Desconectar'}
          </button>
        </div>

      {:else if status?.status === 'SCAN_QR_CODE'}
        <div class="mt-6 flex flex-col items-center">
          <p class="mb-3 text-sm" style="color: rgba(255,255,255,0.6);">
            Abra o WhatsApp → <strong>Aparelhos conectados</strong> → <strong>Conectar um aparelho</strong>
            e escaneie o código abaixo.
          </p>
          {#if qrUrl}
            <div class="rounded-xl bg-white p-3">
              <img src={qrUrl} alt="QR code do WhatsApp" width="256" height="256" />
            </div>
          {:else}
            <div class="flex h-[280px] w-[280px] items-center justify-center rounded-xl"
                 style="background-color: rgba(0,0,0,0.3);">
              <div class="h-8 w-8 animate-spin rounded-full border-4 border-indigo-500 border-t-transparent"></div>
            </div>
          {/if}
          <p class="mt-3 text-xs" style="color: rgba(255,255,255,0.35);">
            O código atualiza sozinho a cada poucos segundos — não precisa recarregar a página.
          </p>
        </div>

      {:else if status?.status === 'NOT_CONFIGURED'}
        <div class="mt-6 rounded-lg border border-amber-700/40 bg-amber-900/20 p-4 text-sm text-amber-200">
          A integração WAHA não está configurada (<code>WAHA_BASE_URL</code> vazia no backend).
        </div>

      {:else}
        <!-- STOPPED / STARTING / FAILED / ERROR -->
        <div class="mt-6">
          <p class="text-sm" style="color: rgba(255,255,255,0.55);">
            {#if status?.status === 'STARTING'}
              A sessão está iniciando — aguarde o QR code aparecer.
            {:else}
              A sessão não está ativa. Inicie para gerar o QR code de pareamento.
            {/if}
          </p>
          <button
            on:click={handleStart}
            disabled={actionBusy || status?.status === 'STARTING'}
            class="mt-4 rounded-lg px-4 py-2 text-sm font-semibold text-white transition disabled:opacity-60"
            style="background-color: #4f46e5;"
          >
            {actionBusy ? 'Processando…' : 'Iniciar sessão'}
          </button>
        </div>
      {/if}
    </div>
  {/if}
</div>
