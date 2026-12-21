<script lang="ts">
  import { page } from '$app/stores';

  $: status = $page.status;
  $: errorId = $page.error?.errorId;
  $: notFound = status === 404;
  $: title = notFound ? 'Página não encontrada' : 'Algo deu errado';
  $: text = notFound
    ? 'O endereço não existe ou foi movido.'
    : 'Já registramos o problema. Tente novamente em instantes.';
  $: inApp = $page.url.pathname.startsWith('/app');
</script>

<svelte:head>
  <title>{title} — Bazarof</title>
  <meta name="robots" content="noindex" />
</svelte:head>

<main class="flex min-h-screen items-center justify-center bg-gray-50 px-6">
  <div class="w-full max-w-md rounded-2xl bg-white p-8 text-center shadow-sm ring-1 ring-gray-200">
    <p class="text-5xl font-bold text-gray-300">{status}</p>
    <h1 class="mt-3 text-xl font-semibold text-gray-900">{title}</h1>
    <p class="mt-2 text-sm text-gray-600">{text}</p>

    {#if errorId && !notFound}
      <p class="mt-4 rounded-lg bg-gray-50 px-3 py-2 text-xs text-gray-500">
        Se o problema continuar, informe ao suporte o código
        <strong class="select-all font-mono text-gray-800">{errorId}</strong>.
      </p>
    {/if}

    <div class="mt-6 flex flex-col gap-2 sm:flex-row sm:justify-center">
      <button on:click={() => location.reload()}
        class="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700">
        Tentar de novo
      </button>
      <a href={inApp ? '/app/dashboard' : '/'}
        class="rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50">
        {inApp ? 'Ir para o painel' : 'Voltar ao início'}
      </a>
      {#if inApp && !notFound}
        <a href="/app/support"
          class="rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50">
          Falar com o suporte
        </a>
      {/if}
    </div>
  </div>
</main>
