<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { page } from '$app/stores';
  import { API_BASE_URL } from '$lib/api/client';
  import { authStore } from '$lib/stores/auth';

  type State = 'verifying' | 'success' | 'error' | 'no_token';

  let state: State = 'verifying';
  let errorMessage = '';

  onMount(async () => {
    const token = $page.url.searchParams.get('token');
    if (!token) {
      state = 'no_token';
      return;
    }

    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/auth/verify-email?token=${encodeURIComponent(token)}`);
      const body = await res.json();

      if (!res.ok) {
        errorMessage = body.detail ?? 'Link inválido ou expirado.';
        state = 'error';
        return;
      }

      // Backend retorna tokens — loga automaticamente
      await authStore.loginWithTokens(body.access_token, body.refresh_token);
      state = 'success';

      setTimeout(() => goto('/app/dashboard'), 2500);
    } catch {
      errorMessage = 'Erro ao conectar com o servidor. Tente novamente.';
      state = 'error';
    }
  });
</script>

<svelte:head>
  <title>Verificar e-mail — Bazarof</title>
</svelte:head>

<div class="flex min-h-screen items-center justify-center bg-gray-50 px-4">
  <div class="w-full max-w-sm text-center">

    <a href="/" class="mb-8 flex items-center justify-center gap-2.5">
      <div class="flex h-9 w-9 items-center justify-center rounded-xl p-1"
           style="background-color: #f07b30;">
        <img src="/logo.svg" alt="Bazarof" class="h-full w-full object-contain"/>
      </div>
      <span class="text-xl font-bold tracking-tight text-gray-900">Bazarof</span>
    </a>

    <div class="rounded-2xl bg-white p-8 shadow-sm ring-1 ring-gray-200/80">

      {#if state === 'verifying'}
        <div class="flex flex-col items-center gap-4">
          <div class="h-10 w-10 animate-spin rounded-full border-4 border-gray-200 border-t-[#1e3a5f]"></div>
          <p class="text-sm font-medium text-gray-700">Verificando seu e-mail…</p>
        </div>

      {:else if state === 'success'}
        <div class="flex flex-col items-center gap-4">
          <div class="flex h-14 w-14 items-center justify-center rounded-full bg-green-100">
            <svg class="h-7 w-7 text-green-600" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
            </svg>
          </div>
          <h1 class="text-lg font-bold text-gray-900">E-mail verificado!</h1>
          <p class="text-sm text-gray-500">Sua conta está ativa. Redirecionando para o painel…</p>
        </div>

      {:else if state === 'error'}
        <div class="flex flex-col items-center gap-4">
          <div class="flex h-14 w-14 items-center justify-center rounded-full bg-red-100">
            <svg class="h-7 w-7 text-red-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
            </svg>
          </div>
          <h1 class="text-lg font-bold text-gray-900">Link inválido</h1>
          <p class="text-sm text-gray-500">{errorMessage}</p>
          <a href="/login"
            class="mt-2 inline-block rounded-lg px-5 py-2.5 text-sm font-semibold text-white transition hover:opacity-90"
            style="background-color: #1e3a5f;">
            Ir para o login
          </a>
        </div>

      {:else if state === 'no_token'}
        <div class="flex flex-col items-center gap-4">
          <div class="flex h-14 w-14 items-center justify-center rounded-full bg-amber-100">
            <svg class="h-7 w-7 text-amber-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
          </div>
          <h1 class="text-lg font-bold text-gray-900">Link incompleto</h1>
          <p class="text-sm text-gray-500">Acesse o link diretamente pelo e-mail que enviamos.</p>
          <a href="/login"
            class="mt-2 inline-block rounded-lg px-5 py-2.5 text-sm font-semibold text-white transition hover:opacity-90"
            style="background-color: #1e3a5f;">
            Ir para o login
          </a>
        </div>
      {/if}

    </div>
  </div>
</div>
