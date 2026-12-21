<script lang="ts">
  import { onMount } from 'svelte';
  import { adminUser } from '$lib/stores/adminAuth';
  import {
    activateMfa,
    disableMfa,
    getMfaStatus,
    regenerateBackupCodes,
    setupMfa,
    type MfaSetup,
    type MfaStatus,
  } from '$lib/api/admin';
  import { ApiError } from '$lib/api/client';
  import PasswordInput from '$lib/components/shared/PasswordInput.svelte';

  let status: MfaStatus | null = null;
  let loading = true;
  let error = '';

  // Wizard de SETUP: secret/QR vindos do backend, code de confirmação,
  // backup codes mostrados 1× e acknowledge antes de fechar.
  type SetupStep = 'idle' | 'qr' | 'verify' | 'backup_codes' | 'done';
  let setupStep: SetupStep = 'idle';
  let setupData: MfaSetup | null = null;
  let setupCode = '';
  let backupCodesShown: string[] = [];
  let acknowledged = false;
  let busy = false;

  // Disable / regenerate (mesma UX: senha + code, num modal pequeno).
  type SensitiveAction = null | 'disable' | 'regenerate';
  let sensitiveAction: SensitiveAction = null;
  let sensPassword = '';
  let sensCode = '';
  let sensError = '';

  async function refresh() {
    loading = true;
    error = '';
    try {
      status = await getMfaStatus();
    } catch (err) {
      error = (err instanceof ApiError ? err.message : 'Erro ao carregar status MFA.');
    } finally {
      loading = false;
    }
  }

  onMount(refresh);

  async function startSetup() {
    busy = true;
    error = '';
    try {
      setupData = await setupMfa();
      setupStep = 'qr';
    } catch (err) {
      error = err instanceof ApiError ? err.message : 'Erro ao iniciar setup MFA.';
    } finally {
      busy = false;
    }
  }

  async function verifySetupCode() {
    if (!setupCode || setupCode.length !== 6) {
      error = 'Código deve ter 6 dígitos.';
      return;
    }
    busy = true;
    error = '';
    try {
      const resp = await activateMfa(setupCode);
      backupCodesShown = resp.backup_codes;
      setupStep = 'backup_codes';
    } catch (err) {
      error = err instanceof ApiError ? err.message : 'Código inválido.';
    } finally {
      busy = false;
    }
  }

  function finishSetup() {
    setupStep = 'done';
    setupData = null;
    setupCode = '';
    backupCodesShown = [];
    acknowledged = false;
    refresh();
  }

  function cancelSetup() {
    // Antes do activate, o backend tem só pending_secret; expira em 10min.
    setupStep = 'idle';
    setupData = null;
    setupCode = '';
    error = '';
  }

  function copyBackupCodes() {
    const txt = backupCodesShown.join('\n');
    navigator.clipboard.writeText(txt).catch(() => {});
  }

  function downloadBackupCodes() {
    const txt =
      `Bazarof — códigos de recuperação MFA\n` +
      `Usuário: ${$adminUser?.email ?? ''}\n` +
      `Gerados em: ${new Date().toLocaleString('pt-BR')}\n\n` +
      backupCodesShown.join('\n') + '\n';
    const blob = new Blob([txt], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `bazarof-backup-codes-${new Date().toISOString().slice(0, 10)}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function openSensitive(action: 'disable' | 'regenerate') {
    sensitiveAction = action;
    sensPassword = '';
    sensCode = '';
    sensError = '';
  }

  function closeSensitive() {
    sensitiveAction = null;
    sensPassword = '';
    sensCode = '';
    sensError = '';
  }

  async function submitSensitive() {
    if (!sensitiveAction) return;
    sensError = '';
    busy = true;
    try {
      if (sensitiveAction === 'disable') {
        await disableMfa(sensPassword, sensCode);
        closeSensitive();
        // Disable revoga o token atual no backend — força re-login.
        window.location.href = '/admin/login';
      } else {
        const resp = await regenerateBackupCodes(sensPassword, sensCode);
        backupCodesShown = resp.backup_codes;
        setupStep = 'backup_codes';  // reusa o mesmo modal de exibição
        closeSensitive();
        await refresh();
      }
    } catch (err) {
      sensError = err instanceof ApiError ? err.message : 'Erro na operação.';
    } finally {
      busy = false;
    }
  }
</script>

<svelte:head><title>Perfil — Bazarof Admin</title></svelte:head>

<div class="p-8 max-w-3xl">
  <h1 class="mb-1 text-2xl font-bold text-white">Perfil</h1>
  <p class="mb-6 text-sm text-gray-500">
    {$adminUser?.full_name ?? ''} · {$adminUser?.email ?? ''}
  </p>

  <!-- Card: Autenticação de 2 fatores -->
  <div class="rounded-xl border border-gray-800 bg-gray-900 p-6">
    <div class="mb-4 flex items-center justify-between gap-4">
      <div>
        <h2 class="text-base font-semibold text-white">🔒 Autenticação de 2 fatores (MFA)</h2>
        <p class="mt-1 text-sm text-gray-500">
          Camada extra de proteção: além da senha, exige um código de 6 dígitos
          do seu app autenticador a cada login.
        </p>
      </div>
      {#if status?.enabled}
        <span class="shrink-0 rounded-full bg-green-900/40 px-3 py-1 text-xs font-medium text-green-300">Ativado</span>
      {:else}
        <span class="shrink-0 rounded-full bg-gray-800 px-3 py-1 text-xs font-medium text-gray-400">Não ativado</span>
      {/if}
    </div>

    {#if loading}
      <p class="text-sm text-gray-500">Carregando…</p>
    {:else if error}
      <p class="rounded-lg bg-red-900/40 px-4 py-2.5 text-sm text-red-300">{error}</p>
    {:else if status?.enabled}
      <div class="mb-4 rounded-lg border border-gray-800 bg-gray-950 p-4 text-sm">
        <p class="text-gray-300">
          Códigos de backup restantes:
          <span class="font-mono font-semibold text-white">{status.backup_codes_remaining}</span> / 10
        </p>
        {#if status.backup_codes_remaining <= 3}
          <p class="mt-1 text-xs text-amber-400">
            Restam poucos códigos de backup — gere novos antes que acabem.
          </p>
        {/if}
      </div>

      <div class="flex flex-wrap gap-2">
        <button
          on:click={() => openSensitive('regenerate')}
          class="rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-300 hover:bg-gray-800"
        >
          Gerar novos códigos de backup
        </button>
        <button
          on:click={() => openSensitive('disable')}
          class="rounded-lg border border-red-900/40 px-4 py-2 text-sm text-red-300 hover:bg-red-900/20"
        >
          Desativar MFA
        </button>
      </div>
    {:else}
      <div class="mb-4 rounded-lg border border-amber-900/40 bg-amber-950/20 p-4 text-sm text-amber-200">
        <strong>Recomendação:</strong> ative MFA agora. Sua conta vê dados
        financeiros de todas as escolas — comprometer só a senha hoje =
        acesso total.
      </div>
      <button
        on:click={startSetup}
        disabled={busy}
        class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
      >
        {busy ? 'Carregando…' : 'Ativar MFA'}
      </button>
    {/if}
  </div>
</div>


<!-- Wizard de SETUP (modal) -->
{#if setupStep !== 'idle' && setupStep !== 'done'}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
    <div class="w-full max-w-md rounded-xl border border-gray-800 bg-gray-900 p-6">
      {#if setupStep === 'qr' && setupData}
        <h3 class="mb-1 text-lg font-bold text-white">Step 1 de 4 — Escaneie o QR code</h3>
        <p class="mb-4 text-xs text-gray-500">
          Abra o Google Authenticator, 1Password, Bitwarden ou similar e
          escaneie o código abaixo.
        </p>
        <div class="mb-4 flex justify-center rounded-lg bg-white p-3">
          <img src="data:image/png;base64,{setupData.qr_png_base64}" alt="QR code MFA" class="h-48 w-48" />
        </div>
        <details class="mb-4 text-xs text-gray-400">
          <summary class="cursor-pointer text-gray-300">Não consegue escanear? Cole o código manualmente</summary>
          <code class="mt-2 block break-all rounded bg-gray-950 p-2 font-mono text-[11px] text-indigo-300">
            {setupData.secret}
          </code>
        </details>
        <div class="flex justify-end gap-2">
          <button on:click={cancelSetup} class="rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-300 hover:bg-gray-800">
            Cancelar
          </button>
          <button on:click={() => (setupStep = 'verify')} class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700">
            Continuar →
          </button>
        </div>

      {:else if setupStep === 'verify'}
        <h3 class="mb-1 text-lg font-bold text-white">Step 2 de 4 — Confirme com o código</h3>
        <p class="mb-4 text-xs text-gray-500">
          Digite o código de 6 dígitos que aparece no seu app:
        </p>
        <form on:submit|preventDefault={verifySetupCode}>
          <input
            bind:value={setupCode}
            inputmode="numeric"
            maxlength="6"
            placeholder="123456"
            autofocus
            class="mb-3 w-full rounded-lg border border-gray-700 bg-gray-800 px-4 py-2.5 text-center text-lg tracking-widest text-white focus:border-indigo-500 focus:outline-none"
          />
          {#if error}
            <p class="mb-3 rounded-lg bg-red-900/40 px-3 py-2 text-xs text-red-300">{error}</p>
          {/if}
          <div class="flex justify-end gap-2">
            <button type="button" on:click={cancelSetup} class="rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-300 hover:bg-gray-800">
              Cancelar
            </button>
            <button type="submit" disabled={busy} class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60">
              {busy ? 'Verificando…' : 'Confirmar'}
            </button>
          </div>
        </form>

      {:else if setupStep === 'backup_codes'}
        <h3 class="mb-1 text-lg font-bold text-white">Step 3 de 4 — Seus códigos de backup</h3>
        <p class="mb-3 text-xs text-amber-300">
          ⚠️ Estes 10 códigos só aparecem AGORA. Cada um vale uma vez —
          use se você perder o celular. Salve em um gerenciador de senhas
          ou baixe o arquivo.
        </p>
        <div class="mb-3 grid grid-cols-2 gap-2 rounded-lg border border-gray-800 bg-gray-950 p-3 font-mono text-sm text-gray-200">
          {#each backupCodesShown as code}
            <span>{code}</span>
          {/each}
        </div>
        <div class="mb-4 flex gap-2">
          <button on:click={copyBackupCodes} class="flex-1 rounded-lg border border-gray-700 px-3 py-1.5 text-xs text-gray-300 hover:bg-gray-800">
            Copiar tudo
          </button>
          <button on:click={downloadBackupCodes} class="flex-1 rounded-lg border border-gray-700 px-3 py-1.5 text-xs text-gray-300 hover:bg-gray-800">
            Baixar .txt
          </button>
        </div>
        <label class="mb-3 flex cursor-pointer items-start gap-2 text-sm text-gray-300">
          <input type="checkbox" bind:checked={acknowledged} class="mt-0.5 rounded border-gray-600" />
          <span>Salvei meus códigos em local seguro</span>
        </label>
        <div class="flex justify-end">
          <button
            on:click={finishSetup}
            disabled={!acknowledged}
            class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-40"
          >
            Concluir
          </button>
        </div>
      {/if}
    </div>
  </div>
{/if}


<!-- Modal de DISABLE / REGENERATE -->
{#if sensitiveAction}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
    <div class="w-full max-w-sm rounded-xl border border-gray-800 bg-gray-900 p-6">
      <h3 class="mb-1 text-lg font-bold text-white">
        {sensitiveAction === 'disable' ? 'Desativar MFA' : 'Gerar novos códigos de backup'}
      </h3>
      <p class="mb-4 text-xs text-gray-500">
        Confirme com sua senha e um código MFA (6 dígitos do app OU código
        de backup).
      </p>
      <form on:submit|preventDefault={submitSensitive} class="space-y-3">
        <PasswordInput
          bind:value={sensPassword}
          required
          autocomplete="current-password"
          className="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
        />
        <input
          bind:value={sensCode}
          placeholder="123456 ou abcd-1234"
          required
          autocomplete="one-time-code"
          class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm tracking-widest text-white focus:border-indigo-500 focus:outline-none"
        />
        {#if sensError}
          <p class="rounded-lg bg-red-900/40 px-3 py-2 text-xs text-red-300">{sensError}</p>
        {/if}
        <div class="flex justify-end gap-2 pt-1">
          <button type="button" on:click={closeSensitive} class="rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-300 hover:bg-gray-800">
            Cancelar
          </button>
          <button type="submit" disabled={busy} class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60">
            {busy ? 'Processando…' : sensitiveAction === 'disable' ? 'Desativar' : 'Gerar'}
          </button>
        </div>
      </form>
    </div>
  </div>
{/if}
