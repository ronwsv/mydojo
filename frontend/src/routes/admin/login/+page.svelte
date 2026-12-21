<script lang="ts">
  import { goto } from '$app/navigation';
  import { adminAuthStore } from '$lib/stores/adminAuth';
  import { ApiError } from '$lib/api/client';
  import { MfaRequiredError } from '$lib/api/admin';
  import PasswordInput from '$lib/components/shared/PasswordInput.svelte';

  // step: 'credentials' = email/senha. 'mfa' = backend pediu o segundo fator,
  // mostramos input do TOTP. Reenvia o mesmo (email, password) + totp_code.
  let step: 'credentials' | 'mfa' = 'credentials';

  let email = '';
  let password = '';
  let totpCode = '';
  let error = '';
  let loading = false;

  async function handleSubmit() {
    error = '';
    loading = true;
    try {
      await adminAuthStore.login(email, password, step === 'mfa' ? totpCode : undefined);
      goto('/admin/dashboard');
    } catch (err) {
      if (err instanceof MfaRequiredError) {
        // Backend retornou 401 com code=mfa_required. NÃO é erro pro usuário —
        // troca pra step 2 e pede o TOTP.
        step = 'mfa';
        error = '';
      } else if (err instanceof ApiError) {
        error = err.message;
      } else {
        error = 'Erro ao conectar ao servidor.';
      }
    } finally {
      loading = false;
    }
  }

  function backToCredentials() {
    step = 'credentials';
    totpCode = '';
    error = '';
  }
</script>

<div class="flex min-h-screen items-center justify-center bg-gray-950 px-4">
  <div class="w-full max-w-sm">
    <div class="mb-8 text-center">
      <p class="text-xs font-semibold uppercase tracking-widest text-indigo-400">Bazarof</p>
      <h1 class="mt-1 text-2xl font-bold text-white">Painel Admin</h1>
      <p class="mt-1 text-sm text-gray-500">Acesso restrito aos donos da plataforma</p>
    </div>

    <form on:submit|preventDefault={handleSubmit} class="space-y-4">
      {#if step === 'credentials'}
        <div>
          <label for="email" class="mb-1 block text-sm font-medium text-gray-300">E-mail</label>
          <input
            id="email"
            type="email"
            bind:value={email}
            required
            autocomplete="email"
            class="w-full rounded-lg border border-gray-700 bg-gray-800 px-4 py-2.5 text-sm text-white placeholder-gray-500 focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
            placeholder="seu@email.com"
          />
        </div>

        <div>
          <label for="password" class="mb-1 block text-sm font-medium text-gray-300">Senha</label>
          <PasswordInput
            id="password"
            bind:value={password}
            required
            autocomplete="current-password"
            className="w-full rounded-lg border border-gray-700 bg-gray-800 px-4 py-2.5 text-sm text-white placeholder-gray-500 focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
          />
        </div>
      {:else}
        <!-- Step 2: TOTP -->
        <div class="rounded-lg border border-indigo-900/40 bg-indigo-950/30 p-3 text-xs text-indigo-300">
          Digite o código de 6 dígitos do seu app autenticador
          (Google Authenticator, 1Password, etc.) ou um dos seus
          códigos de backup.
        </div>
        <div>
          <label for="totp" class="mb-1 block text-sm font-medium text-gray-300">Código MFA</label>
          <input
            id="totp"
            type="text"
            bind:value={totpCode}
            required
            inputmode="text"
            autocomplete="one-time-code"
            placeholder="123456 ou abcd-1234"
            class="w-full rounded-lg border border-gray-700 bg-gray-800 px-4 py-2.5 text-sm tracking-widest text-white placeholder-gray-500 focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
          />
        </div>
      {/if}

      {#if error}
        <p class="rounded-lg bg-red-900/40 px-4 py-2.5 text-sm text-red-300">{error}</p>
      {/if}

      <button
        type="submit"
        disabled={loading}
        class="w-full rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-indigo-700 disabled:opacity-60"
      >
        {loading ? 'Entrando…' : step === 'mfa' ? 'Verificar' : 'Entrar'}
      </button>

      {#if step === 'mfa'}
        <button
          type="button"
          on:click={backToCredentials}
          class="block w-full text-center text-xs text-gray-500 hover:text-gray-300"
        >
          ← Voltar e trocar de conta
        </button>
      {/if}
    </form>

    <p class="mt-6 text-center text-xs text-gray-600">
      <a href="/" class="hover:text-gray-400">← Início</a>
      <span class="mx-2 text-gray-700">·</span>
      <a href="/admin/contador/login" class="hover:text-gray-400">Contador</a>
      <span class="mx-2 text-gray-700">·</span>
      <a href="/login" class="hover:text-gray-400">Painel da escola</a>
    </p>
  </div>
</div>
