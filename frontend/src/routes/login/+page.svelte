<script lang="ts">
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { authStore, isAuthenticated } from '$lib/stores/auth';
  import { ApiError } from '$lib/api/client';
  import { MfaRequiredError } from '$lib/api/staff-mfa';
  import PasswordInput from '$lib/components/shared/PasswordInput.svelte';
  import { onMount } from 'svelte';

  // step: 'credentials' = email/senha. 'mfa' = backend pediu 2º fator, pede TOTP.
  let step: 'credentials' | 'mfa' = 'credentials';

  let email = '';
  let password = '';
  let totpCode = '';
  let error = '';
  let loading = false;

  // Exibido quando o usuário vem de /register com conta criada mas auto-login falhou
  $: registeredNotice = page.url.searchParams.get('registered') === '1';

  onMount(() => {
    if ($isAuthenticated) goto('/app/dashboard');
  });

  async function handleSubmit(e: SubmitEvent) {
    e.preventDefault();
    error = '';
    loading = true;
    try {
      const result = await authStore.login(
        email,
        password,
        step === 'mfa' ? totpCode : undefined,
      );
      goto(result.upgradeRequired ? '/app/upgrade' : '/app/dashboard');
    } catch (err) {
      if (err instanceof MfaRequiredError) {
        // Backend pediu o 2º fator — não é erro, troca pra step 'mfa'.
        step = 'mfa';
        error = '';
      } else {
        error = err instanceof ApiError ? err.message : 'Erro inesperado. Tente novamente.';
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

<svelte:head>
  <title>Login — Bazarof</title>
</svelte:head>

<div class="flex min-h-screen">

  <!-- ── Painel esquerdo — identidade da marca (oculto em mobile) ── -->
  <div class="hidden lg:flex lg:w-5/12 flex-col justify-between p-12 text-white"
       style="background-color: #1e3a5f;">

    <!-- Marca -->
    <a href="/" class="flex items-center gap-3">
      <div class="flex h-9 w-9 items-center justify-center rounded-xl p-1"
           style="background-color: #f07b30;">
        <img src="/logo.svg" alt="Bazarof" class="h-full w-full object-contain"/>
      </div>
      <span class="text-lg tracking-tight text-white">
        <span class="font-bold">Bazarof</span>
      </span>
    </a>

    <!-- Conteúdo central -->
    <div>
      <h2 class="text-3xl font-bold leading-snug">
        Organize o seu negócio.<br/>
        Foque no que faz de melhor.
      </h2>
      <p class="mt-4 text-base leading-relaxed" style="color: rgba(255,255,255,0.65);">
        Gestão completa de alunos, agenda, finanças e site vitrine — tudo em um só lugar para professores de idiomas.
      </p>

      <!-- Três pilares da plataforma -->
      <div class="mt-8 space-y-3">
        {#each [
          { label: 'Alunos & Contratos', icon: 'M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z' },
          { label: 'Agenda & Aulas',     icon: 'M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z' },
          { label: 'Financeiro',         icon: 'M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z' },
        ] as item}
          <div class="flex items-center gap-3">
            <div class="flex h-8 w-8 items-center justify-center rounded-lg"
                 style="background-color: rgba(255,255,255,0.1);">
              <svg class="h-4 w-4" style="color: #f07b30;" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d={item.icon}/>
              </svg>
            </div>
            <span class="text-sm font-medium" style="color: rgba(255,255,255,0.85);">{item.label}</span>
          </div>
        {/each}
      </div>
    </div>

    <!-- Rodapé do painel -->
    <p class="text-xs" style="color: rgba(255,255,255,0.3);">
      © {new Date().getFullYear()} Bazarof — Plataforma para professores de idiomas
    </p>
  </div>

  <!-- ── Painel direito — formulário ── -->
  <div class="flex flex-1 flex-col items-center justify-center bg-gray-50 px-6 py-12">

    <!-- Marca visível apenas em mobile -->
    <a href="/" class="mb-8 flex items-center gap-2.5 lg:hidden">
      <div class="flex h-9 w-9 items-center justify-center rounded-xl p-1"
           style="background-color: #f07b30;">
        <img src="/logo.svg" alt="Bazarof" class="h-full w-full object-contain"/>
      </div>
      <span class="text-xl tracking-tight text-gray-900">
        <span class="font-bold">Bazarof</span>
      </span>
    </a>

    <div class="w-full max-w-sm">

      <div class="mb-8">
        <h1 class="text-2xl font-bold text-gray-900">Bem-vindo de volta</h1>
        <p class="mt-1 text-sm text-gray-500">Entre na sua conta para continuar</p>
      </div>

      {#if registeredNotice}
        <div class="mb-4 rounded-xl bg-green-50 px-4 py-3 text-sm text-green-700 ring-1 ring-green-200">
          <strong>Conta criada com sucesso!</strong> Faça login para acessar o painel.
        </div>
      {/if}

      <!-- Card -->
      <div class="rounded-2xl bg-white p-8 shadow-sm ring-1 ring-gray-200/80">

        {#if error}
          <div class="mb-5 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">
            {error}
          </div>
        {/if}

        <form on:submit={handleSubmit} class="space-y-4">
          {#if step === 'credentials'}
            <div>
              <label for="email" class="block text-sm font-medium text-gray-700">E-mail</label>
              <input
                id="email"
                type="email"
                bind:value={email}
                required
                autocomplete="email"
                placeholder="voce@escola.com"
                class="mt-1.5 block w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm
                       placeholder-gray-400 shadow-sm transition
                       focus:outline-none focus:ring-2 focus:border-transparent
                       disabled:opacity-50"
                style="--tw-ring-color: #1e3a5f;"
                class:focus-brand={true}
                disabled={loading}
              />
            </div>

            <div>
              <div class="flex items-center justify-between">
                <label for="password" class="block text-sm font-medium text-gray-700">Senha</label>
                <a href="/forgot-password" class="text-xs text-gray-400 hover:underline">Esqueceu a senha?</a>
              </div>
              <PasswordInput
                id="password"
                bind:value={password}
                required
                autocomplete="current-password"
                disabled={loading}
                className="mt-1.5 block w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm
                       placeholder-gray-400 shadow-sm transition
                       focus:outline-none focus:ring-2 focus:border-transparent
                       disabled:opacity-50"
              />
            </div>
          {:else}
            <!-- Step 2: TOTP -->
            <div class="rounded-lg border border-blue-100 bg-blue-50 px-3 py-2 text-xs text-blue-700">
              Digite o código de 6 dígitos do seu app autenticador
              (Google Authenticator, 1Password, etc.) ou um dos seus códigos de backup.
            </div>
            <div>
              <label for="totp" class="block text-sm font-medium text-gray-700">Código MFA</label>
              <input
                id="totp"
                type="text"
                bind:value={totpCode}
                required
                inputmode="text"
                autocomplete="one-time-code"
                placeholder="123456 ou abcd-1234"
                disabled={loading}
                class="mt-1.5 block w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm tracking-widest
                       placeholder-gray-400 shadow-sm transition
                       focus:outline-none focus:ring-2 focus:border-transparent
                       disabled:opacity-50"
              />
            </div>
          {/if}

          <button
            type="submit"
            disabled={loading}
            class="login-btn mt-2 flex w-full items-center justify-center gap-2 rounded-lg px-4 py-2.5
                   text-sm font-semibold text-white shadow-sm transition
                   disabled:cursor-not-allowed disabled:opacity-60"
          >
            {#if loading}
              <span class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
              {step === 'mfa' ? 'Verificando...' : 'Entrando...'}
            {:else}
              {step === 'mfa' ? 'Verificar' : 'Entrar'}
            {/if}
          </button>

          {#if step === 'mfa'}
            <button
              type="button"
              on:click={backToCredentials}
              class="block w-full text-center text-xs text-gray-500 hover:text-gray-700"
            >
              ← Voltar e trocar de conta
            </button>
          {/if}
        </form>

        <p class="mt-6 text-center text-sm text-gray-500">
          Ainda não tem conta?
          <a href="/register" class="font-semibold hover:underline" style="color: #f07b30;">Cadastre-se grátis</a>
        </p>
      </div>

    </div>
  </div>

</div>

<style>
  .login-btn {
    background-color: #1e3a5f;
  }
  .login-btn:hover:not(:disabled) {
    background-color: #25497a;
  }

  input:focus {
    border-color: #1e3a5f;
    box-shadow: 0 0 0 2px rgba(30, 58, 95, 0.2);
  }
</style>
