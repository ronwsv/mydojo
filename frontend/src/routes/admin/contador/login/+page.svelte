<script lang="ts">
  import { goto } from '$app/navigation';
  import { accountantAuthStore } from '$lib/stores/accountantAuth';

  let email = '';
  let password = '';
  let showPassword = false;
  let loading = false;
  let error = '';

  async function handleLogin() {
    error = '';
    loading = true;
    try {
      // O store grava tokens em sessionStorage (isolado por aba) e marca
      // admin_kind=accountant. Não cruza com a sessão super-admin de outra aba.
      await accountantAuthStore.login(email, password);
      // Contador parceiro entra direto na lista de escolas vinculadas —
      // o DRE da plataforma é exclusivo dos sócios.
      goto('/admin/contador/escolas');
    } catch (e: any) {
      error = e.message || 'Credenciais inválidas.';
    } finally {
      loading = false;
    }
  }
</script>

<svelte:head>
  <title>Acesso Contador — Bazarof</title>
</svelte:head>

<div class="min-h-screen flex items-center justify-center" style="background-color: #111827;">
  <div class="w-full max-w-sm px-4">

    <!-- Logo -->
    <div class="mb-8 text-center">
      <div class="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl" style="background-color: #d97706;">
        <svg class="h-6 w-6 text-white" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M9 7h6m0 10v-3m-3 3h.01M9 17h.01M9 11h.01M12 11h.01M15 11h.01M4 19h16a1 1 0 001-1V6a1 1 0 00-1-1H4a1 1 0 00-1 1v12a1 1 0 001 1z"/>
        </svg>
      </div>
      <h1 class="text-xl font-bold text-white">Portal do Contador</h1>
      <p class="mt-1 text-sm" style="color: rgba(255,255,255,0.45);">Bazarof — Acesso Parceiro</p>
    </div>

    <!-- Card -->
    <div class="rounded-2xl border p-6 shadow-xl" style="background-color: #1f2937; border-color: rgba(255,255,255,0.08);">
      {#if error}
        <div class="mb-4 rounded-lg bg-red-900/40 border border-red-700/50 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      {/if}

      <form on:submit|preventDefault={handleLogin} class="space-y-4">
        <div>
          <label for="email" class="block text-xs font-medium mb-1.5" style="color: rgba(255,255,255,0.6);">E-mail</label>
          <input
            id="email" type="email" bind:value={email} required autocomplete="email"
            class="w-full rounded-lg border px-3 py-2.5 text-sm text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-amber-500"
            style="background-color: #111827; border-color: rgba(255,255,255,0.12);"
            placeholder="seu@email.com"
          />
        </div>

        <div>
          <label for="password" class="block text-xs font-medium mb-1.5" style="color: rgba(255,255,255,0.6);">Senha</label>
          <div class="relative">
            {#if showPassword}
              <input
                id="password"
                type="text"
                bind:value={password} required autocomplete="current-password"
                class="w-full rounded-lg border px-3 py-2.5 pr-10 text-sm text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-amber-500"
                style="background-color: #111827; border-color: rgba(255,255,255,0.12);"
                placeholder="••••••••"
              />
            {:else}
              <input
                id="password"
                type="password"
                bind:value={password} required autocomplete="current-password"
                class="w-full rounded-lg border px-3 py-2.5 pr-10 text-sm text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-amber-500"
                style="background-color: #111827; border-color: rgba(255,255,255,0.12);"
                placeholder="••••••••"
              />
            {/if}
            <button
              type="button"
              on:click={() => showPassword = !showPassword}
              class="absolute inset-y-0 right-0 flex items-center px-3 text-gray-500 hover:text-gray-300"
              aria-label={showPassword ? 'Ocultar senha' : 'Mostrar senha'}
            >
              {#if showPassword}
                <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21"/>
                </svg>
              {:else}
                <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/>
                  <path stroke-linecap="round" stroke-linejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/>
                </svg>
              {/if}
            </button>
          </div>
        </div>

        <button
          type="submit" disabled={loading}
          class="w-full rounded-lg py-2.5 text-sm font-semibold text-white transition disabled:opacity-60"
          style="background-color: #d97706;"
        >
          {loading ? 'Entrando...' : 'Entrar'}
        </button>
      </form>

      <p class="mt-4 text-center text-xs" style="color: rgba(255,255,255,0.3);">
        Acesso restrito a contadores parceiros
      </p>
    </div>

    <p class="mt-6 text-center text-xs" style="color: rgba(255,255,255,0.2);">
      <a href="/" class="hover:underline" style="color: rgba(255,255,255,0.3);">← Início</a>
      <span class="mx-2" style="color: rgba(255,255,255,0.15);">·</span>
      <a href="/admin/login" class="hover:underline" style="color: rgba(255,255,255,0.3);">Admin / Sócios</a>
      <span class="mx-2" style="color: rgba(255,255,255,0.15);">·</span>
      <a href="/login" class="hover:underline" style="color: rgba(255,255,255,0.3);">Painel da escola</a>
    </p>
  </div>
</div>
