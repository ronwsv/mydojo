<script lang="ts">
  import { API_BASE_URL, ApiError } from '$lib/api/client';

  let email = '';
  let loading = false;
  let sent = false;
  let error = '';

  async function handleSubmit(e: SubmitEvent) {
    e.preventDefault();
    error = '';
    loading = true;
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/auth/forgot-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail ?? 'Erro ao enviar o e-mail.');
      }
      sent = true;
    } catch (err: any) {
      error = err instanceof ApiError ? err.message : (err.message ?? 'Erro inesperado.');
    } finally {
      loading = false;
    }
  }
</script>

<svelte:head>
  <title>Recuperar senha — Bazarof</title>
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

      {#if sent}
        <div class="text-center">
          <div class="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-green-100">
            <svg class="h-7 w-7 text-green-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
            </svg>
          </div>
          <h1 class="text-xl font-bold text-gray-900">Verifique seu e-mail</h1>
          <p class="mt-2 text-sm text-gray-500">
            Se o e-mail <strong>{email}</strong> estiver cadastrado, você receberá um código de 6 dígitos em instantes.
          </p>
          <p class="mt-1 text-xs text-gray-400">O código expira em 15 minutos.</p>
          <a
            href="/reset-password"
            class="mt-6 block w-full rounded-lg px-4 py-2.5 text-center text-sm font-semibold text-white transition"
            style="background-color:#1e3a5f;"
          >
            Inserir o código
          </a>
          <a href="/login" class="mt-3 block text-center text-sm text-gray-500 hover:underline">
            Voltar ao login
          </a>
        </div>

      {:else}
        <h1 class="mb-1 text-2xl font-bold text-gray-900">Recuperar senha</h1>
        <p class="mb-6 text-sm text-gray-500">Informe seu e-mail e enviaremos um código para redefinir sua senha.</p>

        {#if error}
          <div class="mb-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">{error}</div>
        {/if}

        <form on:submit={handleSubmit} class="space-y-4">
          <div>
            <label for="email" class="block text-sm font-medium text-gray-700">E-mail</label>
            <input
              id="email"
              type="email"
              bind:value={email}
              required
              autocomplete="email"
              placeholder="voce@escola.com"
              disabled={loading}
              class="mt-1.5 block w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm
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
              Enviando...
            {:else}
              Enviar código
            {/if}
          </button>
        </form>

        <a href="/login" class="mt-4 block text-center text-sm text-gray-500 hover:underline">
          Voltar ao login
        </a>
      {/if}

    </div>
  </div>
</div>
