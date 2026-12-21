<script lang="ts">
  /**
   * Card de MFA para staff (OWNER/ADMIN/TEACHER/ACCOUNTANT).
   *
   * Reutiliza UX do super-admin (frontend/src/routes/admin/profile/+page.svelte)
   * mas usa endpoints do staff (/api/v1/auth/me/mfa) via api/staff-mfa.ts.
   *
   * Fluxo de ativação:
   *   idle → qr (escaneia) → verify (digita 6 dígitos) → backup_codes (salva 10
   *   códigos de uma vez) → done.
   *
   * Modal de ação sensível (disable / regenerate) exige re-autenticação por
   * senha + código (TOTP ou backup code).
   */
  import { onMount } from 'svelte';
  import {
    activateStaffMfa,
    disableStaffMfa,
    getStaffMfaStatus,
    regenerateStaffBackupCodes,
    setupStaffMfa,
    type MfaSetup,
    type MfaStatus,
  } from '$lib/api/staff-mfa';
  import { ApiError } from '$lib/api/client';
  import { currentUser } from '$lib/stores/auth';
  import PasswordInput from './PasswordInput.svelte';

  let status: MfaStatus | null = null;
  let loading = true;
  let error = '';

  type SetupStep = 'idle' | 'qr' | 'verify' | 'backup_codes' | 'done';
  let setupStep: SetupStep = 'idle';
  let setupData: MfaSetup | null = null;
  let setupCode = '';
  let backupCodesShown: string[] = [];
  let acknowledged = false;
  let busy = false;

  type SensitiveAction = null | 'disable' | 'regenerate';
  let sensitiveAction: SensitiveAction = null;
  let sensPassword = '';
  let sensCode = '';
  let sensError = '';

  async function refresh() {
    loading = true;
    error = '';
    try {
      status = await getStaffMfaStatus();
    } catch (err) {
      error = err instanceof ApiError ? err.message : 'Erro ao carregar status MFA.';
    } finally {
      loading = false;
    }
  }

  onMount(refresh);

  async function startSetup() {
    busy = true;
    error = '';
    try {
      setupData = await setupStaffMfa();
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
      const resp = await activateStaffMfa(setupCode);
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
      `Usuário: ${$currentUser?.email ?? ''}\n` +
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
        await disableStaffMfa(sensPassword, sensCode);
        closeSensitive();
        // Disable revoga tokens atuais — força re-login.
        window.location.href = '/login';
      } else {
        const resp = await regenerateStaffBackupCodes(sensPassword, sensCode);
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

<!-- Card principal -->
<div class="rounded-2xl bg-white p-6 shadow-sm">
  <div class="mb-4 flex items-start justify-between gap-4">
    <div>
      <h2 class="text-sm font-semibold text-gray-700">
        🔒 Autenticação de 2 fatores (MFA)
      </h2>
      <p class="mt-1 text-xs text-gray-500">
        Camada extra de proteção: além da senha, exige um código de 6 dígitos
        do seu app autenticador a cada login.
      </p>
    </div>
    {#if status?.enabled}
      <span class="shrink-0 rounded-full bg-green-100 px-3 py-1 text-xs font-medium text-green-700">
        Ativado
      </span>
    {:else}
      <span class="shrink-0 rounded-full bg-gray-100 px-3 py-1 text-xs font-medium text-gray-600">
        Não ativado
      </span>
    {/if}
  </div>

  {#if loading}
    <p class="text-sm text-gray-500">Carregando…</p>
  {:else if error}
    <p class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600 ring-1 ring-red-200">{error}</p>
  {:else if status?.enabled}
    <div class="mb-4 rounded-lg border border-gray-100 bg-gray-50 p-3 text-sm">
      <p class="text-gray-700">
        Códigos de backup restantes:
        <span class="font-mono font-semibold text-gray-900">{status.backup_codes_remaining}</span>
        / 10
      </p>
      {#if status.backup_codes_remaining <= 3}
        <p class="mt-1 text-xs text-amber-600">
          Restam poucos códigos — gere novos antes que acabem.
        </p>
      {/if}
    </div>

    <div class="flex flex-wrap gap-2">
      <button
        on:click={() => openSensitive('regenerate')}
        class="rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
      >
        Gerar novos códigos de backup
      </button>
      <button
        on:click={() => openSensitive('disable')}
        class="rounded-lg border border-red-200 px-4 py-2 text-sm text-red-600 hover:bg-red-50"
      >
        Desativar MFA
      </button>
    </div>
  {:else}
    <div class="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
      <strong>Recomendação:</strong>
      ative MFA agora. Comprometer só a senha hoje = acesso total à conta da sua escola.
    </div>
    <button
      on:click={startSetup}
      disabled={busy}
      class="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
    >
      {busy ? 'Carregando…' : 'Ativar MFA'}
    </button>
  {/if}
</div>

<!-- Wizard de SETUP -->
{#if setupStep !== 'idle' && setupStep !== 'done'}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
    <div class="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
      {#if setupStep === 'qr' && setupData}
        <h3 class="mb-1 text-lg font-bold text-gray-900">Passo 1 de 3 — Escaneie o QR code</h3>
        <p class="mb-4 text-xs text-gray-500">
          Abra o Google Authenticator, 1Password, Bitwarden ou similar e escaneie o código.
        </p>
        <div class="mb-4 flex justify-center rounded-lg bg-gray-50 p-3">
          <img
            src="data:image/png;base64,{setupData.qr_png_base64}"
            alt="QR code MFA"
            class="h-48 w-48"
          />
        </div>
        <details class="mb-4 text-xs text-gray-500">
          <summary class="cursor-pointer text-gray-700">
            Não consegue escanear? Cole o código manualmente
          </summary>
          <code class="mt-2 block break-all rounded bg-gray-100 p-2 font-mono text-[11px] text-blue-700">
            {setupData.secret}
          </code>
        </details>
        <div class="flex justify-end gap-2">
          <button
            on:click={cancelSetup}
            class="rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
          >
            Cancelar
          </button>
          <button
            on:click={() => (setupStep = 'verify')}
            class="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
          >
            Continuar →
          </button>
        </div>

      {:else if setupStep === 'verify'}
        <h3 class="mb-1 text-lg font-bold text-gray-900">Passo 2 de 3 — Confirme com o código</h3>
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
            class="mb-3 w-full rounded-lg border border-gray-200 px-4 py-2.5 text-center text-lg tracking-widest focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
          {#if error}
            <p class="mb-3 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-600 ring-1 ring-red-200">{error}</p>
          {/if}
          <div class="flex justify-end gap-2">
            <button
              type="button"
              on:click={cancelSetup}
              class="rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={busy}
              class="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
            >
              {busy ? 'Verificando…' : 'Confirmar'}
            </button>
          </div>
        </form>

      {:else if setupStep === 'backup_codes'}
        <h3 class="mb-1 text-lg font-bold text-gray-900">Passo 3 de 3 — Seus códigos de backup</h3>
        <p class="mb-3 text-xs text-amber-700">
          ⚠️ Estes 10 códigos só aparecem AGORA. Cada um vale uma vez —
          use se perder o celular. Salve em gerenciador de senhas ou baixe o arquivo.
        </p>
        <div class="mb-3 grid grid-cols-2 gap-2 rounded-lg border border-gray-100 bg-gray-50 p-3 font-mono text-sm text-gray-700">
          {#each backupCodesShown as code}
            <span>{code}</span>
          {/each}
        </div>
        <div class="mb-4 flex gap-2">
          <button
            on:click={copyBackupCodes}
            class="flex-1 rounded-lg border border-gray-200 px-3 py-1.5 text-xs text-gray-700 hover:bg-gray-50"
          >
            Copiar tudo
          </button>
          <button
            on:click={downloadBackupCodes}
            class="flex-1 rounded-lg border border-gray-200 px-3 py-1.5 text-xs text-gray-700 hover:bg-gray-50"
          >
            Baixar .txt
          </button>
        </div>
        <label class="mb-3 flex cursor-pointer items-start gap-2 text-sm text-gray-700">
          <input type="checkbox" bind:checked={acknowledged} class="mt-0.5 rounded border-gray-300" />
          <span>Salvei meus códigos em local seguro</span>
        </label>
        <div class="flex justify-end">
          <button
            on:click={finishSetup}
            disabled={!acknowledged}
            class="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-40"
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
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
    <div class="w-full max-w-sm rounded-2xl bg-white p-6 shadow-xl">
      <h3 class="mb-1 text-lg font-bold text-gray-900">
        {sensitiveAction === 'disable' ? 'Desativar MFA' : 'Gerar novos códigos de backup'}
      </h3>
      <p class="mb-4 text-xs text-gray-500">
        Confirme com sua senha e um código MFA (6 dígitos do app OU código de backup).
      </p>
      <form on:submit|preventDefault={submitSensitive} class="space-y-3">
        <PasswordInput
          bind:value={sensPassword}
          required
          autocomplete="current-password"
          className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
        />
        <input
          bind:value={sensCode}
          placeholder="123456 ou abcd-1234"
          required
          autocomplete="one-time-code"
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm tracking-widest focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
        />
        {#if sensError}
          <p class="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-600 ring-1 ring-red-200">{sensError}</p>
        {/if}
        <div class="flex justify-end gap-2 pt-1">
          <button
            type="button"
            on:click={closeSensitive}
            class="rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
          >
            Cancelar
          </button>
          <button
            type="submit"
            disabled={busy}
            class="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
          >
            {busy ? 'Processando…' : sensitiveAction === 'disable' ? 'Desativar' : 'Gerar'}
          </button>
        </div>
      </form>
    </div>
  </div>
{/if}
