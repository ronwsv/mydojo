<script lang="ts">
  import { goto } from '$app/navigation';
  import { API_BASE_URL, ApiError } from '$lib/api/client';
  import PasswordInput from '$lib/components/shared/PasswordInput.svelte';

  let code = '';
  let newPassword = '';
  let confirmPassword = '';
  let loading = false;
  let error = '';
  let success = false;

  async function handleSubmit(e: SubmitEvent) {
    e.preventDefault();
    error = '';

    if (newPassword !== confirmPassword) {
      error = 'As senhas não coincidem.';
      return;
    }
    if (newPassword.length < 8) {
      error = 'A senha deve ter pelo menos 8 caracteres.';
      return;
    }

    loading = true;
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/auth/reset-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: code.replace(/\s/g, ''), new_password: newPassword }),
      });

      const body = await res.json().catch(() => ({}));

      if (!res.ok) {
        throw new Error(body.detail ?? 'Erro ao redefinir a senha.');
      }

      success = true;
      setTimeout(() => goto('/login'), 3000);
    } catch (err: any) {
      error = err instanceof ApiError ? err.message : (err.message ?? 'Erro inesperado.');
    } finally {
      loading = false;
    }
  }
</script>

<svelte:head>
  <title>Nova senha — Bazarof</title>
</svelte:head>

<div class="flex min-h-screen items-center justify-center bg-gray-50 px-6 py-12">
  <div class="w-full max-w-sm">

    <a href="/login" class="mb-8 flex items-center gap-2.5">
      <div class="flex h-9 w-9 items-center justify-center rounded-xl p-1" style="background-color:#f07b30;">
        <img src="/logo.svg" alt="Bazarof" class="h-full w-full object-contain"/>
      </div>
      <span class="text-xl tracking-tight text-gray-900">
        <span class="font-bold">Bazarof</span>
      </span>
    </a>

    <div class="rounded-2xl bg-white p-8 shadow-sm ring-1 ring-gray-200/80">

      {#if success}
        <div class="text-center">
          <div class="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-green-100">
            <svg class="h-7 w-7 text-green-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
            </svg>
          </div>
          <h1 class="text-xl font-bold text-gray-900">Senha redefinida!</h1>
          <p class="mt-2 text-sm text-gray-500">Sua senha foi atualizada com sucesso. Redirecionando para o login...</p>
        </div>

      {:else}
        <h1 class="mb-1 text-2xl font-bold text-gray-900">Nova senha</h1>
        <p class="mb-6 text-sm text-gray-500">Digite o código de 6 dígitos que enviamos por e-mail e escolha uma nova senha.</p>

        {#if error}
          <div class="mb-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">{error}</div>
        {/if}

        <form on:submit={handleSubmit} class="space-y-4">
          <div>
            <label for="code" class="block text-sm font-medium text-gray-700">Código de verificação</label>
            <input
              id="code"
              type="text"
              inputmode="numeric"
              bind:value={code}
              required
              maxlength="6"
              placeholder="000000"
              disabled={loading}
              class="mt-1.5 block w-full rounded-lg border border-gray-300 px-3 py-2.5 text-center
                     text-2xl font-bold tracking-widest text-gray-900 shadow-sm transition
                     focus:outline-none disabled:opacity-50"
            />
          </div>

          <div>
            <label for="password" class="block text-sm font-medium text-gray-700">Nova senha</label>
            <PasswordInput
              id="password"
              bind:value={newPassword}
              required
              minlength={8}
              autocomplete="new-password"
              placeholder="Mínimo 8 caracteres"
              disabled={loading}
              className="mt-1.5 block w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm
                     placeholder-gray-400 shadow-sm transition focus:outline-none disabled:opacity-50"
            />
          </div>

          <div>
            <label for="confirm" class="block text-sm font-medium text-gray-700">Confirmar nova senha</label>
            <PasswordInput
              id="confirm"
              bind:value={confirmPassword}
              required
              autocomplete="new-password"
              placeholder="Repita a nova senha"
              disabled={loading}
              className="mt-1.5 block w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm
                     placeholder-gray-400 shadow-sm transition focus:outline-none disabled:opacity-50"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            class="flex w-full items-center justify-center gap-2 rounded-lg px-4 py-2.5
                   text-sm font-semibold text-white shadow-sm transition disabled:cursor-not-allowed disabled:opacity-60"
            style="background-color:#1e3a5f;"
          >
            {#if loading}
              <span class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
              Redefinindo...
            {:else}
              Redefinir senha
            {/if}
          </button>
        </form>

        <a href="/forgot-password" class="mt-4 block text-center text-sm text-gray-500 hover:underline">
          Reenviar código
        </a>
      {/if}

    </div>
  </div>
</div>
