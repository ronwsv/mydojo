<!--
  SiteHeader — cabeçalho único do site público: landing (/), blog e páginas
  avulsas (/precos, /faq, /sobre, /termos, /privacidade).

  Os itens de seção (Funcionalidades, Como funciona, Planos, Dúvidas, Contato)
  são links para "/#<id>": na landing rolam suavemente até a seção; nas outras
  páginas levam para a landing já na seção.

  `fixed`: a landing usa header fixo sobre o hero; as demais páginas usam
  sticky, para o conteúdo começar abaixo dele.
-->
<script lang="ts">
  import { page } from '$app/stores';
  import { isAuthenticated } from '$lib/stores/auth';
  import { SITE_NAME } from '$lib/seo/constants';

  export let fixed = false;

  const sections = [
    { id: 'features',     label: 'Funcionalidades' },
    { id: 'how-it-works', label: 'Como funciona' },
    { id: 'plans',        label: 'Planos' },
    { id: 'faq',          label: 'Dúvidas' },
    { id: 'contact',      label: 'Contato' },
  ];

  let menuOpen = false;
  let loginDropdownOpen = false;

  $: onHome = $page.url.pathname === '/';
  $: onBlog = $page.url.pathname.startsWith('/blog');

  function closeAll() {
    menuOpen = false;
    loginDropdownOpen = false;
  }

  // Na landing, rola até a seção sem recarregar; fora dela, deixa o link
  // navegar para "/#id" normalmente.
  function goToSection(e: MouseEvent, id: string) {
    closeAll();
    if (!onHome) return;
    const el = document.getElementById(id);
    if (!el) return;
    e.preventDefault();
    el.scrollIntoView({ behavior: 'smooth' });
    history.replaceState(history.state, '', `#${id}`);
  }
</script>

<header
  class="{fixed ? 'fixed left-0 right-0 top-0' : 'sticky top-0'} z-50 border-b border-white/5 bg-[#0b1829]/95 backdrop-blur-sm"
>
  <div class="mx-auto flex h-16 max-w-7xl items-center justify-between px-6">

    <!-- Logo -->
    <a href="/" class="flex items-center gap-2" on:click={closeAll}>
      <div class="flex h-12 w-12 flex-shrink-0 items-center justify-center rounded-xl bg-accent-500 p-1.5">
        <img src="/logo.svg" alt={SITE_NAME} class="h-full w-full object-contain" />
      </div>
      <span class="text-xl font-bold text-white">Bazar<span class="text-accent-500">of</span></span>
    </a>

    <!-- Nav links — desktop -->
    <nav class="hidden items-center gap-6 md:flex">
      {#each sections as s}
        <a href="/#{s.id}" on:click={(e) => goToSection(e, s.id)} class="text-sm text-white/60 transition hover:text-white">{s.label}</a>
      {/each}
      <a
        href="/blog"
        class="text-sm transition hover:text-white {onBlog ? 'text-white' : 'text-white/60'}"
        aria-current={onBlog ? 'page' : undefined}
      >Blog</a>
    </nav>

    <!-- CTA + Login — desktop -->
    <div class="hidden items-center gap-3 md:flex">
      <div class="relative">
        <button
          type="button"
          on:click={() => (loginDropdownOpen = !loginDropdownOpen)}
          aria-expanded={loginDropdownOpen}
          class="flex items-center gap-1.5 rounded-lg border border-white/15 px-4 py-2 text-sm font-medium text-white/80 transition hover:border-white/30 hover:text-white"
        >
          Entrar
          <svg class="h-3.5 w-3.5 transition-transform {loginDropdownOpen ? 'rotate-180' : ''}" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
          </svg>
        </button>

        {#if loginDropdownOpen}
          <!-- svelte-ignore a11y-click-events-have-key-events -->
          <!-- svelte-ignore a11y-no-static-element-interactions -->
          <div class="absolute right-0 top-full mt-2 w-48 rounded-xl border border-white/10 bg-[#0f1e33] shadow-xl"
               on:click|stopPropagation>
            <a href="/login" on:click={closeAll} class="flex items-center gap-2.5 rounded-t-xl px-4 py-3 text-sm text-white/80 transition hover:bg-white/5 hover:text-white">
              <svg class="h-4 w-4 text-accent-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M5.121 17.804A13.937 13.937 0 0112 16c2.5 0 4.847.655 6.879 1.804M15 10a3 3 0 11-6 0 3 3 0 016 0z"/>
              </svg>
              Login Sistema
            </a>
            <a href="/login?portal=1" on:click={closeAll} class="flex items-center gap-2.5 px-4 py-3 text-sm text-white/80 transition hover:bg-white/5 hover:text-white">
              <svg class="h-4 w-4 text-accent-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/>
              </svg>
              Portal do Aluno
            </a>
            <a href="/admin/contador/login" on:click={closeAll} class="flex items-center gap-2.5 rounded-b-xl px-4 py-3 text-sm text-white/80 transition hover:bg-white/5 hover:text-white">
              <svg class="h-4 w-4 text-accent-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
              </svg>
              Portal do Contador
            </a>
          </div>
        {/if}
      </div>

      {#if $isAuthenticated}
        <a href="/app/dashboard" class="rounded-lg bg-accent-500 px-4 py-2 text-sm font-semibold text-white transition hover:bg-accent-600">
          Ir ao Dashboard →
        </a>
      {:else}
        <a href="/#plans" on:click={(e) => goToSection(e, 'plans')} class="rounded-lg bg-accent-500 px-4 py-2 text-sm font-semibold text-white transition hover:bg-accent-600">
          Testar grátis
        </a>
      {/if}
    </div>

    <!-- Hamburguer — mobile -->
    <button
      type="button"
      on:click={() => { menuOpen = !menuOpen; loginDropdownOpen = false; }}
      aria-label={menuOpen ? 'Fechar menu' : 'Abrir menu'}
      aria-expanded={menuOpen}
      class="text-white/70 md:hidden"
    >
      <svg class="h-6 w-6" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        {#if menuOpen}
          <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
        {:else}
          <path stroke-linecap="round" stroke-linejoin="round" d="M4 6h16M4 12h16M4 18h16"/>
        {/if}
      </svg>
    </button>
  </div>

  <!-- Menu mobile -->
  {#if menuOpen}
    <div class="border-t border-white/5 bg-[#0b1829] px-6 pb-4 pt-3 md:hidden">
      <nav class="flex flex-col gap-1">
        {#each sections as s}
          <a href="/#{s.id}" on:click={(e) => goToSection(e, s.id)} class="rounded-lg px-3 py-2.5 text-left text-sm text-white/70 hover:bg-white/5 hover:text-white">{s.label}</a>
        {/each}
        <a href="/blog" on:click={closeAll} class="rounded-lg px-3 py-2.5 text-left text-sm hover:bg-white/5 hover:text-white {onBlog ? 'text-white' : 'text-white/70'}">Blog</a>
        <div class="mt-2 flex flex-col gap-2 border-t border-white/5 pt-2">
          {#if $isAuthenticated}
            <a href="/app/dashboard" class="rounded-lg bg-accent-500 px-3 py-2.5 text-center text-sm font-semibold text-white">Ir ao Dashboard →</a>
          {:else}
            <a href="/login" class="rounded-lg border border-white/15 px-3 py-2.5 text-center text-sm text-white/80">Login Sistema</a>
            <a href="/login?portal=1" class="rounded-lg border border-white/15 px-3 py-2.5 text-center text-sm text-white/80">Portal do Aluno</a>
            <a href="/admin/contador/login" class="rounded-lg border border-amber-500/30 px-3 py-2.5 text-center text-sm text-amber-400/80 hover:border-amber-500/60 hover:text-amber-300">Portal do Contador</a>
            <a href="/#plans" on:click={(e) => goToSection(e, 'plans')} class="rounded-lg bg-accent-500 px-3 py-2.5 text-center text-sm font-semibold text-white">Testar grátis</a>
          {/if}
        </div>
      </nav>
    </div>
  {/if}
</header>

<!-- Fecha o dropdown ao clicar fora -->
{#if loginDropdownOpen}
  <!-- svelte-ignore a11y-click-events-have-key-events -->
  <!-- svelte-ignore a11y-no-static-element-interactions -->
  <div class="fixed inset-0 z-40" on:click={closeAll}></div>
{/if}
