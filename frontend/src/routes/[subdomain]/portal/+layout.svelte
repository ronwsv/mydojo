<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { page } from '$app/stores';
  import {
    getStudentAccessToken, getStudentRefreshToken,
    clearStudentTokens, getStudentProfile, notifyStudentLogout,
    type StudentPortalProfileRead,
  } from '$lib/api/student-portal';

  export let data: { subdomain: string; siteData: any };

  let student: StudentPortalProfileRead | null = null;
  let loading = true;

  $: site = data.siteData?.content;
  $: primary = site?.primary_color ?? '#4F46E5';
  $: subdomain = data.subdomain;

  onMount(async () => {
    if ($page.url.pathname === `/${subdomain}/portal/login`) { loading = false; return; }

    const hasToken = getStudentAccessToken() || getStudentRefreshToken();
    if (!hasToken) {
      goto(`/${subdomain}/portal/login`);
      return;
    }
    try {
      student = await getStudentProfile(subdomain);
    } catch {
      clearStudentTokens();
      goto(`/${subdomain}/portal/login`);
      return;
    }
    loading = false;
  });

  function logout() {
    student = null;
    notifyStudentLogout();  // best-effort, lê tokens ANTES do clear (PR security/logout)
    clearStudentTokens();
    goto(`/${subdomain}/portal/login`);
  }

  // Limpa estado de autenticação ao navegar para login (sem re-mount do layout)
  $: if ($page.url.pathname === `/${subdomain}/portal/login`) {
    student = null;
    loading = false;
  }

  type NavItem = { href: string; label: string };
  $: navItems = [
    { href: `/${subdomain}/portal`,           label: 'Início'    },
    { href: `/${subdomain}/portal/lessons`,   label: 'Agenda'    },
    { href: `/${subdomain}/portal/invoices`,  label: 'Faturas'   },
    { href: `/${subdomain}/portal/contracts`, label: 'Contratos' },
    { href: `/${subdomain}/portal/materials`, label: 'Materiais' },
    { href: `/${subdomain}/portal/notes`,     label: 'Progresso' },
    { href: `/${subdomain}/portal/profile`,   label: 'Perfil'    },
  ] satisfies NavItem[];

</script>

{#if $page.url.pathname === `/${subdomain}/portal/login`}
  <slot />
{:else if loading}
  <div class="flex min-h-screen items-center justify-center bg-gray-50">
    <div class="h-7 w-7 animate-spin rounded-full border-4 border-t-transparent"
      style="border-color: {primary}; border-top-color: transparent"></div>
  </div>
{:else if student}
  <div class="min-h-screen bg-gray-100" style="--p: {primary}">

    <!-- Topbar colorido -->
    <header class="sticky top-0 z-40 shadow-md" style="background-color: {primary}">
      <div class="mx-auto flex max-w-4xl items-center justify-between px-4 py-3">
        <!-- Logo + nome da escola -->
        <div class="flex items-center gap-3">
          {#if site?.photo_url}
            <img src={site.photo_url} alt={site?.display_name ?? 'Escola'}
              class="h-8 w-8 rounded-full object-cover ring-2 ring-white/30" />
          {:else}
            <div class="flex h-8 w-8 items-center justify-center rounded-full bg-white/20 text-sm font-bold text-white">
              {(site?.display_name ?? 'E')[0].toUpperCase()}
            </div>
          {/if}
          <span class="text-sm font-semibold text-white">{site?.display_name ?? 'Escola'}</span>
        </div>

        <!-- Nome do aluno + sair -->
        <div class="flex items-center gap-3">
          <span class="hidden text-xs text-white/80 sm:block">{student.full_name}</span>
          <button on:click={logout}
            class="rounded-lg border border-white/40 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-white/10">
            Sair
          </button>
        </div>
      </div>

      <!-- Nav tabs — {$page.url.pathname} força reatividade do bloco inteiro -->
      <nav class="mx-auto flex max-w-4xl overflow-x-auto px-2" style="background-color: rgba(0,0,0,0.15)">
        {#each navItems as item (item.href)}
          <a href={item.href}
            class="flex-shrink-0 px-4 py-2.5 text-sm font-medium transition rounded-t-md
                   {$page.url.pathname === item.href || $page.url.pathname === item.href + '/'
                     ? 'bg-white font-semibold'
                     : 'text-white/80 hover:text-white hover:bg-white/10'}"
            style={$page.url.pathname === item.href || $page.url.pathname === item.href + '/'
              ? `color: ${primary}` : ''}
          >{item.label}</a>
        {/each}
      </nav>
    </header>

    <main class="mx-auto max-w-4xl px-4 py-8">
      <slot />
    </main>
  </div>
{/if}
