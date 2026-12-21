<script lang="ts">
  import { goto } from '$app/navigation';
  import { studentLogin } from '$lib/api/student-portal';
  import PasswordInput from '$lib/components/shared/PasswordInput.svelte';

  export let data: { subdomain: string; siteData: any };

  let email = '';
  let password = '';
  let loading = false;
  let error = '';

  $: site = data.siteData?.content;

  async function handleLogin() {
    if (!email || !password) { error = 'Preencha e-mail e senha.'; return; }
    loading = true;
    error = '';
    try {
      await studentLogin(data.subdomain, email, password);
      goto(`/${data.subdomain}/portal`);
    } catch (e: any) {
      error = e?.message ?? 'Erro ao fazer login.';
    } finally {
      loading = false;
    }
  }
</script>

<svelte:head>
  <title>Área do Aluno — {site?.display_name ?? 'Portal'}</title>
</svelte:head>

<div class="flex min-h-screen items-center justify-center bg-gray-50 px-4">
  <div class="w-full max-w-sm">

    <!-- Logo / nome -->
    <div class="mb-8 text-center">
      {#if site?.photo_url}
        <img src={site.photo_url} alt={site?.display_name ?? 'Escola'}
          class="mx-auto mb-4 h-16 w-16 rounded-2xl object-cover shadow-sm ring-1 ring-gray-200"/>
      {:else}
        <!-- Fallback: quadrado colorido com a inicial — usado por tenants que ainda
             não subiram logo. Mesmo padrão do +layout.svelte do portal. -->
        <div class="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl text-lg font-bold text-white"
          style="background-color: {site?.primary_color ?? '#4F46E5'}">
          {(site?.display_name ?? 'E')[0].toUpperCase()}
        </div>
      {/if}
      <h1 class="text-xl font-bold text-gray-900">{site?.display_name ?? 'Escola'}</h1>
      <p class="mt-1 text-sm text-gray-500">Área do Aluno</p>
    </div>

    <div class="rounded-2xl bg-white p-8 shadow-sm">
      <h2 class="mb-6 text-base font-semibold text-gray-800">Entrar</h2>

      {#if error}
        <div class="mb-4 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{error}</div>
      {/if}

      <form on:submit|preventDefault={handleLogin} class="space-y-4">
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">E-mail</label>
          <input type="email" bind:value={email} required autocomplete="email"
            class="w-full rounded-lg border border-gray-200 px-3 py-2.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Senha</label>
          <PasswordInput bind:value={password} required autocomplete="current-password"
            className="w-full rounded-lg border border-gray-200 px-3 py-2.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
        </div>
        <button type="submit" disabled={loading}
          class="flex w-full items-center justify-center gap-2 rounded-lg py-2.5 text-sm font-semibold text-white transition disabled:opacity-60 hover:opacity-90"
          style="background-color: {site?.primary_color ?? '#4F46E5'}">
          {#if loading}
            <span class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
          {/if}
          Entrar
        </button>
      </form>

      <p class="mt-4 text-center text-xs text-gray-400">
        Acesso fornecido pelo professor. Dúvidas? Entre em contato.
      </p>
    </div>

    <p class="mt-6 text-center text-xs text-gray-400">
      <a href="/{data.subdomain}" class="hover:text-gray-600 transition">← Voltar ao site</a>
    </p>
  </div>
</div>
