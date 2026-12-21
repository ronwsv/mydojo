<script lang="ts">
  import { onMount } from 'svelte';
  import {
    getAsaasStatus,
    connectAsaas,
    testAsaas,
    regenerateAsaasWebhookToken,
    syncAsaasWebhook,
    disconnectAsaas,
    type AsaasStatus,
    type AsaasEnvironment,
    type AsaasWebhookSync,
  } from '$lib/api/asaas';
  import { currentUser } from '$lib/stores/auth';

  // ---------------------------------------------------------------------------
  // State
  // ---------------------------------------------------------------------------

  let status: AsaasStatus | null = null;
  let loading = true;
  let error = '';

  // Form (connect)
  let apiKey = '';
  let environment: AsaasEnvironment = 'sandbox';
  let connecting = false;
  let connectError = ''; // só erro do form de conexão (mostrado no form)

  // Banner global de feedback da última ação (visível em qualquer estado).
  // Usamos isso pra mensagens que precisam sobreviver à mudança de status
  // (ex: "Conectado!" tem que aparecer DEPOIS do form sumir).
  let banner: { kind: 'success' | 'error'; text: string } | null = null;
  function showBanner(kind: 'success' | 'error', text: string, ms = 4000) {
    banner = { kind, text };
    setTimeout(() => {
      if (banner?.text === text) banner = null;
    }, ms);
  }

  // Operations
  let testing = false;
  let testMsg = '';
  let regenerating = false;
  let disconnecting = false;
  let copyMsg = '';

  // Webhook: o backend configura sozinho na conta Asaas da escola (connect,
  // regenerate, "Verificar webhook"). Guardamos o último resultado porque o
  // GET /status não chama o Asaas — sem isso o card esqueceria no reload.
  let syncing = false;
  let webhookSync: AsaasWebhookSync | null = null;
  const syncOk = (w: AsaasWebhookSync | null | undefined) =>
    w?.status === 'created' || w?.status === 'updated';
  $: webhookOk = syncOk(webhookSync);
  $: showManual = webhookSync?.status === 'failed' || webhookSync?.status === 'skipped';

  // Devolve se o webhook ficou OK — dentro do handler o `$: webhookOk` ainda
  // não foi recalculado (Svelte só reavalia no próximo tick).
  function applyStatus(s: AsaasStatus): boolean {
    status = s;
    if (s.webhook_sync) webhookSync = s.webhook_sync;
    return syncOk(s.webhook_sync);
  }

  // Limpa mensagens efêmeras quando o estado de conexão muda — evita
  // mostrar feedback velho (ex: "✓ Conexão OK" de uma sessão anterior)
  // depois que o usuário desconecta e reconecta.
  let prevConnected = false;
  $: if (status && status.connected !== prevConnected) {
    testMsg = '';
    connectError = '';
    copyMsg = '';
    prevConnected = status.connected;
  }

  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  onMount(async () => {
    if (!isOwnerOrAdmin) {
      error = 'Apenas OWNER ou ADMIN podem acessar esta página.';
      loading = false;
      return;
    }
    try {
      status = await getAsaasStatus();
    } catch (err: any) {
      error = err.message ?? 'Erro ao carregar status.';
    } finally {
      loading = false;
    }
  });

  async function handleConnect() {
    connectError = '';
    if (!apiKey.trim() || apiKey.trim().length < 10) {
      connectError = 'Cole a chave de API do Asaas.';
      return;
    }
    connecting = true;
    try {
      const ok = applyStatus(await connectAsaas(apiKey.trim(), environment));
      apiKey = '';
      // O form some assim que status.connected vira true, então usamos o banner
      // global pra a mensagem sobreviver à troca de estado.
      showBanner(
        'success',
        ok
          ? 'Conta Asaas conectada e webhook configurado automaticamente!'
          : 'Conta Asaas conectada. Veja abaixo como finalizar o webhook.',
        6000
      );
    } catch (err: any) {
      connectError = err.message ?? 'Falha ao conectar.';
    } finally {
      connecting = false;
    }
  }

  async function handleTest() {
    testing = true;
    testMsg = '';
    try {
      const r = await testAsaas();
      testMsg = (r.ok ? '✓ ' : '✗ ') + r.message;
    } catch (err: any) {
      testMsg = '✗ ' + (err.message ?? 'Erro ao testar.');
    } finally {
      testing = false;
    }
  }

  async function handleRegenerate() {
    if (
      !confirm(
        'Gerar um novo token vai INVALIDAR o atual. O webhook na sua conta Asaas será atualizado automaticamente. Continuar?'
      )
    )
      return;
    regenerating = true;
    try {
      const ok = applyStatus(await regenerateAsaasWebhookToken());
      showBanner(
        ok ? 'success' : 'error',
        ok
          ? 'Novo token gerado e webhook do Asaas atualizado.'
          : 'Novo token gerado, mas o webhook não foi atualizado — configure manualmente abaixo.',
        6000
      );
    } catch (err: any) {
      showBanner('error', err.message ?? 'Erro ao regenerar.');
    } finally {
      regenerating = false;
    }
  }

  async function handleSyncWebhook() {
    syncing = true;
    try {
      applyStatus(await syncAsaasWebhook());
    } catch (err: any) {
      webhookSync = { status: 'failed', message: err.message ?? 'Erro ao configurar o webhook.' };
    } finally {
      syncing = false;
    }
  }

  async function handleDisconnect() {
    if (
      !confirm(
        'Desconectar a conta Asaas.\n\n' +
        '• As faturas já enviadas continuam no banco mas não receberão mais atualizações automáticas.\n' +
        '• Se você for trocar para OUTRA conta Asaas (não é só uma reconexão), REMOVA o webhook do painel da conta antiga ' +
        'antes de reconectar — caso contrário, eventos da conta antiga vão atualizar suas invoices.\n\n' +
        'Continuar?'
      )
    )
      return;
    disconnecting = true;
    try {
      status = await disconnectAsaas();
      webhookSync = null;
      showBanner('success', 'Conta Asaas desconectada.');
    } catch (err: any) {
      showBanner('error', err.message ?? 'Erro ao desconectar.');
    } finally {
      disconnecting = false;
    }
  }

  async function copyWebhook() {
    if (!status?.webhook_url) return;
    try {
      await navigator.clipboard.writeText(status.webhook_url);
      copyMsg = 'URL copiada!';
      setTimeout(() => (copyMsg = ''), 2000);
    } catch {
      copyMsg = 'Falha ao copiar.';
    }
  }

  let copyAuthMsg = '';
  let showAuthToken = false;
  async function copyAuthToken() {
    if (!status?.webhook_auth_token) return;
    try {
      await navigator.clipboard.writeText(status.webhook_auth_token);
      copyAuthMsg = 'Token copiado!';
      setTimeout(() => (copyAuthMsg = ''), 2000);
    } catch {
      copyAuthMsg = 'Falha ao copiar.';
    }
  }

  function formatDate(iso: string | null): string {
    if (!iso) return '—';
    return new Date(iso).toLocaleString('pt-BR');
  }
</script>

<div class="p-6 md:p-8">
  <div class="mb-2">
    <a href="/app/settings" class="text-sm text-indigo-400 hover:text-indigo-300">
      ← Voltar para Configurações
    </a>
  </div>
  <h1 class="mb-1 text-2xl font-bold text-gray-900">Financeiro — Asaas</h1>
  <p class="mb-6 text-sm text-gray-400">
    Conecte sua conta Asaas para que as faturas geradas aqui sejam cobradas automaticamente
    via PIX, boleto ou cartão. Cada escola usa a própria conta Asaas — recebimentos vão
    direto para o seu banco.
  </p>

  {#if banner}
    <div
      class="mb-4 rounded-xl border p-3 text-sm"
      class:border-green-700={banner.kind === 'success'}
      class:bg-green-950={banner.kind === 'success'}
      class:text-green-300={banner.kind === 'success'}
      class:border-red-800={banner.kind === 'error'}
      class:bg-red-950={banner.kind === 'error'}
      class:text-red-300={banner.kind === 'error'}
    >{banner.text}</div>
  {/if}

  {#if loading}
    <div class="flex items-center gap-2 text-gray-400">
      <div class="h-5 w-5 animate-spin rounded-full border-2 border-indigo-500 border-t-transparent"></div>
      Carregando...
    </div>
  {:else if error}
    <div class="rounded-xl border border-red-800 bg-red-950/40 p-4 text-red-300">{error}</div>
  {:else if status}
    {#if !status.connected}
      <!-- Estado: NÃO CONECTADO — mostra formulário -->
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-6">
        <h2 class="mb-1 text-lg font-semibold text-white">Conectar conta Asaas</h2>
        {#if status.disconnected_at}
          <p class="mb-4 text-xs text-gray-500">
            Última desconexão: {formatDate(status.disconnected_at)}
          </p>
        {:else}
          <p class="mb-4 text-xs text-gray-500">Você ainda não conectou uma conta Asaas.</p>
        {/if}

        <div class="mb-4">
          <label class="mb-1 block text-sm font-medium text-gray-300" for="env">Ambiente</label>
          <select
            id="env"
            bind:value={environment}
            class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-white"
            disabled={connecting}
          >
            <option value="sandbox">Sandbox (testes)</option>
            <option value="production">Produção</option>
          </select>
          <p class="mt-1 text-xs text-gray-500">
            Comece em Sandbox. Quando estiver tudo funcionando, troque para Produção e cole a chave de produção.
          </p>
        </div>

        <div class="mb-4">
          <label class="mb-1 block text-sm font-medium text-gray-300" for="key">Chave de API</label>
          <input
            id="key"
            type="password"
            bind:value={apiKey}
            placeholder="$aact_..."
            autocomplete="off"
            class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 font-mono text-sm text-white"
            disabled={connecting}
          />
          <p class="mt-1 text-xs text-gray-500">
            No painel Asaas: Configurações → Integrações → Chave de API
          </p>
        </div>

        <button
          on:click={handleConnect}
          disabled={connecting || !apiKey.trim()}
          class="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          {connecting ? 'Validando...' : 'Conectar e testar'}
        </button>

        {#if connectError}
          <p class="mt-3 text-sm text-red-400">{connectError}</p>
        {/if}
      </div>
    {:else}
      <!-- Estado: CONECTADO -->
      <div class="space-y-4">
        <!-- Card de status -->
        <div class="rounded-xl border border-green-800/40 bg-green-950/20 p-5">
          <div class="flex items-center justify-between">
            <div>
              <div class="flex items-center gap-2">
                <span class="h-2 w-2 rounded-full bg-green-500"></span>
                <span class="font-medium text-green-300">Conectado</span>
              </div>
              <p class="mt-1 text-sm text-gray-400">
                Ambiente: <span class="font-mono uppercase">{status.environment}</span>
                · Conectado em {formatDate(status.connected_at)}
              </p>
            </div>
            <button
              on:click={handleTest}
              disabled={testing}
              class="rounded-lg border border-gray-700 px-3 py-1.5 text-sm text-gray-200 hover:bg-gray-800 disabled:opacity-50"
            >
              {testing ? 'Testando...' : 'Testar conexão'}
            </button>
          </div>
          {#if testMsg}
            <p
              class="mt-3 text-sm"
              class:text-green-400={testMsg.startsWith('✓')}
              class:text-red-400={testMsg.startsWith('✗')}
            >{testMsg}</p>
          {/if}
        </div>

        <!-- Card de webhook -->
        <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
          <h2 class="mb-1 text-lg font-semibold text-white">Webhook do Asaas</h2>
          <p class="mb-3 text-sm text-gray-400">
            É por ele que o Asaas avisa quando o aluno paga. Configuramos automaticamente
            na sua conta Asaas — não precisa copiar nada.
          </p>

          {#if webhookSync}
            <div
              class="mb-3 rounded-lg border p-3 text-sm"
              class:border-green-800={webhookOk}
              class:bg-green-950={webhookOk}
              class:text-green-300={webhookOk}
              class:border-yellow-700={!webhookOk}
              class:bg-yellow-950={!webhookOk}
              class:text-yellow-300={!webhookOk}
            >
              {webhookOk ? '✓' : '⚠️'} {webhookSync.message}
            </div>
          {/if}

          <button
            on:click={handleSyncWebhook}
            disabled={syncing}
            class="mb-4 rounded-lg bg-indigo-600 px-3 py-1.5 text-sm text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {syncing ? 'Verificando...' : 'Verificar / reconfigurar webhook'}
          </button>

          <details class="mb-1" open={showManual}>
            <summary class="cursor-pointer text-sm text-gray-400 hover:text-gray-300">
              Configurar manualmente (se a configuração automática falhar)
            </summary>
          <p class="mb-3 mt-3 text-sm text-gray-400">
            No painel Asaas (<strong>Configurações → Integrações → Webhooks</strong>),
            crie um webhook com os dois valores abaixo e marque os eventos:
            <code class="text-indigo-300">PAYMENT_RECEIVED, PAYMENT_CONFIRMED, PAYMENT_OVERDUE, PAYMENT_DELETED, PAYMENT_REFUNDED</code>.
          </p>

          {#if status.webhook_url_is_placeholder}
            <div class="mb-3 rounded-lg border border-yellow-700 bg-yellow-950/30 p-3 text-sm text-yellow-300">
              ⚠️ O domínio público ainda não foi configurado neste servidor. A URL abaixo é
              um placeholder — só cole no Asaas depois que o admin do sistema definir
              <code>PUBLIC_API_URL</code>.
            </div>
          {/if}

          <label class="block text-xs font-medium uppercase tracking-wide text-gray-400 mb-1">
            URL do webhook
          </label>
          <div class="flex gap-2">
            <input
              readonly
              value={status.webhook_url ?? ''}
              class="flex-1 rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 font-mono text-xs text-white"
            />
            <button
              on:click={copyWebhook}
              class="rounded-lg bg-indigo-600 px-3 py-2 text-sm text-white hover:bg-indigo-500"
            >
              Copiar
            </button>
          </div>
          {#if copyMsg}
            <p class="mt-2 text-xs text-gray-400">{copyMsg}</p>
          {/if}

          <label class="mt-4 block text-xs font-medium uppercase tracking-wide text-gray-400 mb-1">
            Token de autenticação
          </label>
          <p class="mb-2 text-xs text-gray-500">
            Cole este valor no campo <em>"Token de autenticação"</em> do Asaas. Sem ele, o
            servidor rejeita os eventos com HTTP 401.
          </p>
          {#if status.webhook_auth_token}
            <div class="flex gap-2">
              <input
                readonly
                type={showAuthToken ? 'text' : 'password'}
                value={status.webhook_auth_token}
                autocomplete="off"
                class="flex-1 rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 font-mono text-xs text-white"
              />
              <button
                on:click={() => (showAuthToken = !showAuthToken)}
                class="rounded-lg border border-gray-700 px-3 py-2 text-sm text-gray-200 hover:bg-gray-800"
                title={showAuthToken ? 'Ocultar' : 'Mostrar'}
                type="button"
              >
                {showAuthToken ? 'Ocultar' : 'Mostrar'}
              </button>
              <button
                on:click={copyAuthToken}
                class="rounded-lg bg-indigo-600 px-3 py-2 text-sm text-white hover:bg-indigo-500"
                type="button"
              >
                Copiar
              </button>
            </div>
            {#if copyAuthMsg}
              <p class="mt-2 text-xs text-gray-400">{copyAuthMsg}</p>
            {/if}
          {:else}
            <div class="rounded-lg border border-yellow-700 bg-yellow-950/30 p-3 text-sm text-yellow-300">
              ⚠️ Token global do servidor ainda não configurado. Peça ao administrador
              para definir <code>ASAAS_WEBHOOK_SECRET</code> no servidor antes de
              configurar o webhook no Asaas.
            </div>
          {/if}
          </details>

          <div class="mt-4 flex flex-wrap gap-2">
            <button
              on:click={handleRegenerate}
              disabled={regenerating}
              class="rounded-lg border border-gray-700 px-3 py-1.5 text-sm text-gray-200 hover:bg-gray-800 disabled:opacity-50"
            >
              {regenerating ? 'Gerando...' : 'Regenerar token'}
            </button>
            <button
              on:click={handleDisconnect}
              disabled={disconnecting}
              class="rounded-lg border border-red-800 px-3 py-1.5 text-sm text-red-300 hover:bg-red-950/40 disabled:opacity-50"
            >
              {disconnecting ? 'Desconectando...' : 'Desconectar conta'}
            </button>
          </div>
        </div>
      </div>
    {/if}
  {/if}
</div>
