<script lang="ts">
  import { goto } from '$app/navigation';
  import { page } from '$app/stores';
  import { onMount } from 'svelte';
  import { authStore, currentUser, isAuthenticated, authInitialized } from '$lib/stores/auth';
  import { currentTenant, loadTenant } from '$lib/stores/tenant';
  import { BLOCKED_ALLOWED_ROUTES } from '$lib/api/client';
  import { getOnboardingSteps } from '$lib/api/onboarding';
  import WelcomeModal from '$lib/components/WelcomeModal.svelte';
  import ToastHost from '$lib/components/ToastHost.svelte';

  // Guard: aguarda inicialização antes de redirecionar — evita redirect falso-positivo
  // no primeiro render (quando o store ainda não rodou initFromRefreshToken)
  $: if ($authInitialized && !$isAuthenticated) {
    goto('/login');
  }

  // Carrega o tenant do usuário atual. Trackeia o último tenant_id pelo qual
  // tentamos carregar — se a tentativa falhar, não re-tentamos infinitamente
  // pro mesmo id; mas se o usuário trocar (logout + login com outra conta),
  // o tenant_id muda, dispara o load do novo, e o currentTenant velho é
  // substituído.
  let loadAttemptedForTenantId: number | null = null;
  $: if ($currentUser && loadAttemptedForTenantId !== $currentUser.tenant_id) {
    const targetId = $currentUser.tenant_id;
    loadAttemptedForTenantId = targetId;
    loadTenant(targetId);
  }

  function handleLogout() {
    authStore.logout();
    goto('/login');
  }

  // ---------------------------------------------------------------------------
  // Dropdown de perfil
  // ---------------------------------------------------------------------------

  let profileMenuOpen = false;
  let profileMenuEl: HTMLElement | null = null;

  function toggleProfileMenu() { profileMenuOpen = !profileMenuOpen; }

  // ---------------------------------------------------------------------------
  // Sidebar mobile (drawer) + colapso desktop (modo só-ícones)
  // ---------------------------------------------------------------------------

  let sidebarOpen = false;  // controla translate-x em <md (drawer)
  let sidebarCollapsed = false;  // controla width em md+ (60 ↔ 16)
  const SIDEBAR_COLLAPSED_KEY = 'bazarof_sidebar_collapsed';

  function toggleSidebar() { sidebarOpen = !sidebarOpen; }
  function closeSidebar() { sidebarOpen = false; }

  function toggleSidebarCollapsed() {
    sidebarCollapsed = !sidebarCollapsed;
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(SIDEBAR_COLLAPSED_KEY, sidebarCollapsed ? '1' : '0');
    }
  }

  onMount(() => {
    if (typeof localStorage !== 'undefined') {
      sidebarCollapsed = localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === '1';
    }
  });

  // Fecha ao navegar — compara com o pathname anterior para não disparar em
  // atualizações de $page.data que não mudam a rota (ex: form actions)
  let _lastPath = '';
  $: {
    const p = $page.url.pathname;
    if (p !== _lastPath) { _lastPath = p; sidebarOpen = false; }
  }

  function handleWindowClick(e: MouseEvent) {
    if (profileMenuOpen && profileMenuEl && !profileMenuEl.contains(e.target as Node)) {
      profileMenuOpen = false;
    }
  }

  function handleKeydown(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      sidebarOpen = false;
      profileMenuOpen = false;
    }
  }

  function navigateTo(href: string) {
    profileMenuOpen = false;
    goto(href);
  }

  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';
  $: isAccountant   = $currentUser?.role === 'ACCOUNTANT';

  type NavItem  = { href: string; label: string; icon: string };
  type NavGroup = { groupLabel?: string; items: NavItem[] };

  // Navegação agrupada por contexto
  const navGroups: NavGroup[] = [
    {
      items: [
        { href: '/app/dashboard', label: 'Dashboard', icon: 'M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6' },
      ],
    },
    {
      groupLabel: 'Alunos',
      items: [
        { href: '/app/students',  label: 'Alunos', icon: 'M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z' },
        { href: '/app/schedule',  label: 'Agenda',  icon: 'M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z' },
        { href: '/app/crm',       label: 'CRM',     icon: 'M3 4a1 1 0 011-1h4a1 1 0 011 1v4a1 1 0 01-1 1H4a1 1 0 01-1-1V4zm0 8a1 1 0 011-1h4a1 1 0 011 1v4a1 1 0 01-1 1H4a1 1 0 01-1-1v-4zm8-8a1 1 0 011-1h4a1 1 0 011 1v4a1 1 0 01-1 1h-4a1 1 0 01-1-1V4zm0 8a1 1 0 011-1h4a1 1 0 011 1v4a1 1 0 01-1 1h-4a1 1 0 01-1-1v-4z' },
      ],
    },
    {
      groupLabel: 'Financeiro',
      items: [
        { href: '/app/financial',     label: 'Mensalidades',  icon: 'M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z' },
        { href: '/app/controladoria', label: 'Controladoria', icon: 'M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z' },
      ],
    },
    {
      groupLabel: 'Escola',
      items: [
        { href: '/app/contracts',     label: 'Contratos',    icon: 'M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z' },
        { href: '/app/notifications', label: 'Notificações', icon: 'M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9' },
        { href: '/app/comunicados',   label: 'Comunicados',  icon: 'M11 5.882V19.24a1.76 1.76 0 01-3.417.592l-2.147-6.15M18 13a3 3 0 100-6M5.436 13.683A4.001 4.001 0 017 6h1.832c4.1 0 7.625-1.234 9.168-3v14c-1.543-1.766-5.067-3-9.168-3H7a3.988 3.988 0 01-1.564-.317z' },
        { href: '/app/site',          label: 'Site Vitrine', icon: 'M21 12a9 9 0 01-9 9m9-9a9 9 0 00-9-9m9 9H3m9 9a9 9 0 01-9-9m9 9c1.657 0 3-4.03 3-9s-1.343-9-3-9m0 18c-1.657 0-3-4.03-3-9s1.343-9 3-9m-9 9a9 9 0 019-9' },
        { href: '/app/artigos',       label: 'Artigos',      icon: 'M19 20H5a2 2 0 01-2-2V6a2 2 0 012-2h10a2 2 0 012 2v1m2 13a2 2 0 01-2-2V7m2 13a2 2 0 002-2V9a2 2 0 00-2-2h-2m-4-3H9M7 16h6M7 8h6v4H7V8z' },
        { href: '/app/certificates',  label: 'Certificados', icon: 'M9 12l2 2 4-4M7.835 4.697a3.42 3.42 0 001.946-.806 3.42 3.42 0 014.438 0 3.42 3.42 0 001.946.806 3.42 3.42 0 013.138 3.138 3.42 3.42 0 00.806 1.946 3.42 3.42 0 010 4.438 3.42 3.42 0 00-.806 1.946 3.42 3.42 0 01-3.138 3.138 3.42 3.42 0 00-1.946.806 3.42 3.42 0 01-4.438 0 3.42 3.42 0 00-1.946-.806 3.42 3.42 0 01-3.138-3.138 3.42 3.42 0 00-.806-1.946 3.42 3.42 0 010-4.438 3.42 3.42 0 00.806-1.946 3.42 3.42 0 013.138-3.138z' },
      ],
    },
    {
      groupLabel: 'Gestão',
      items: [
        { href: '/app/users',   label: 'Usuários',   icon: 'M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z' },
        { href: '/app/reports', label: 'Relatórios', icon: 'M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z' },
      ],
    },
    {
      groupLabel: 'Suporte',
      items: [
        { href: '/app/support', label: 'Suporte', icon: 'M18.364 5.636l-3.536 3.536m0 5.656l3.536 3.536M9.172 9.172L5.636 5.636m3.536 9.192l-3.536 3.536M21 12a9 9 0 11-18 0 9 9 0 0118 0zm-5 0a4 4 0 11-8 0 4 4 0 018 0z' },
      ],
    },
    {
      items: [
        { href: '/app/settings', label: 'Configurações', icon: 'M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z M15 12a3 3 0 11-6 0 3 3 0 016 0z' },
      ],
    },
  ];

  // Regras de acesso por role (inalteradas)
  const ownerOnly           = ['/app/users', '/app/reports', '/app/comunicados', '/app/certificates', '/app/artigos'];
  const hiddenForAccountant = ['/app/dashboard', '/app/students', '/app/schedule', '/app/contracts', '/app/notifications', '/app/comunicados', '/app/site', '/app/artigos', '/app/users', '/app/reports', '/app/settings', '/app/crm'];

  $: visibleGroups = navGroups
    .map(group => ({
      ...group,
      items: group.items.filter(item => {
        const role = $currentUser?.role;
        if (isAccountant) return !hiddenForAccountant.includes(item.href);
        // Artigos só para escolas com site próprio configurado (public_site_url)
        if (item.href === '/app/artigos' && !$currentTenant?.public_site_url) return false;
        if (ownerOnly.includes(item.href)) return role === 'OWNER' || role === 'ADMIN';
        if (role === 'TEACHER' && ['/app/financial', '/app/controladoria', '/app/users'].includes(item.href)) return false;
        return true;
      }),
    }))
    .filter(group => group.items.length > 0);

  $: currentPath = $page.url.pathname;

  function isActive(href: string) {
    return currentPath === href || currentPath.startsWith(href + '/');
  }

  // Derivação reativa pro breadcrumb. Lê `currentPath` diretamente — Svelte
  // rastreia e re-executa sempre que a rota muda. Antes, o template usava
  // {#each}+isActive() e o `isActive` chamado em função não era reativo,
  // deixando o breadcrumb "preso" no label da rota anterior.
  $: activeItem = allVisibleItems.find(item =>
    currentPath === item.href || currentPath.startsWith(item.href + '/')
  );

  // Estado de colapso dos grupos — inicia todos colapsados
  let collapsedGroups: string[] = navGroups
    .map(g => g.groupLabel)
    .filter((l): l is string => !!l);

  function toggleGroup(label: string | undefined) {
    if (!label) return;
    collapsedGroups = collapsedGroups.includes(label)
      ? collapsedGroups.filter(l => l !== label)
      : [...collapsedGroups, label];
  }


  // Lista flat para o breadcrumb
  $: allVisibleItems = visibleGroups.flatMap(g => g.items);

  // ---------------------------------------------------------------------------
  // Banner de trial
  // ---------------------------------------------------------------------------

  $: trialDaysRemaining = (() => {
    const t = $currentTenant;
    if (!t || t.subscription_status !== 'trial' || !t.trial_ends_at) return null;
    const diff = parseUtc(t.trial_ends_at) - Date.now();
    return Math.max(0, Math.floor(diff / 86400000));
  })();

  // Backend devolve datetime UTC sem 'Z' — sem isso o browser interpreta como horário local.
  function parseUtc(iso: string): number {
    return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`).getTime();
  }

  // Assinatura bloqueada: trial vencido ou escola INACTIVE (espelha
  // subscription_blocked() em backend/app/core/middleware.py). A escola só
  // consegue abrir as telas de BLOCKED_ALLOWED_ROUTES.
  $: subscriptionBlocked = (() => {
    const t = $currentTenant;
    if (!t || t.billing_exempt) return false;
    if (t.subscription_status === 'inactive') return true;
    return t.subscription_status === 'trial' && !!t.trial_ends_at && parseUtc(t.trial_ends_at) < Date.now();
  })();

  $: if (subscriptionBlocked && !BLOCKED_ALLOWED_ROUTES.some((r) => $page.url.pathname.startsWith(r))) {
    goto('/app/upgrade');
  }

  // Senha definida por outra pessoa (conta criada ou redefinida pelo dono): leva à troca no 1º acesso.
  $: if ($currentUser?.must_change_password && !$page.url.pathname.startsWith('/app/settings')) {
    goto('/app/settings?tab=password');
  }

  $: isOwner = $currentUser?.role === 'OWNER';

  $: showTrialBanner = trialDaysRemaining !== null && isOwnerOrAdmin && !subscriptionBlocked;

  // Iniciais do usuário para avatar
  $: initials = $currentUser
    ? $currentUser.full_name
        .split(' ')
        .slice(0, 2)
        .map((n) => n[0])
        .join('')
        .toUpperCase()
    : '?';

  const roleLabels: Record<string, string> = {
    OWNER: 'Proprietário',
    ADMIN: 'Administrador',
    TEACHER: 'Professor',
    STUDENT: 'Aluno',
    ACCOUNTANT: 'Contador',
  };

  // ---------------------------------------------------------------------------
  // Modal de boas-vindas (first-run)
  // Aparece quando o tenant ainda não iniciou o onboarding (steps === null/vazio
  // e nunca foi dispensado). Dispensar salva [] no backend — nunca mais exibe.
  // ---------------------------------------------------------------------------

  let showWelcome = false;
  let welcomeChecked = false;

  // Só verifica para OWNER/ADMIN — outros roles não fazem onboarding
  $: if (isOwnerOrAdmin && !welcomeChecked && $currentUser) {
    welcomeChecked = true;
    getOnboardingSteps()
      .then(res => {
        // null (campo vazio no banco) = nunca visto → mostra
        // [] (array vazio) = dispensado → não mostra
        // ['step1', ...] = em progresso/concluído → não mostra
        if (res.completed_steps === null) showWelcome = true;
      })
      .catch(() => { /* silencia — não bloqueia a UI */ });
  }
</script>

<svelte:window on:click={handleWindowClick} on:keydown={handleKeydown} />

{#if !$isAuthenticated}
  <!-- Evita flash antes do redirect reativo -->
  <div class="flex h-screen items-center justify-center bg-gray-50">
    <div class="h-7 w-7 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div>
  </div>
{:else}
  {#if showWelcome}
    <WelcomeModal on:dismiss={() => { showWelcome = false; }} />
  {/if}

  <!-- Em md+ flex-row + altura travada para sidebar fixa + main com scroll interno.
       Em mobile a sidebar é overlay `fixed` (sai do flow), então o shell é só um
       container normal (block) que cresce com o conteúdo, deixando o body rolar. -->
  <div class="min-h-screen bg-gray-100 md:flex md:h-screen md:overflow-hidden">

    <!-- Backdrop mobile — fecha o sidebar ao tocar fora -->
    {#if sidebarOpen}
      <div
        class="fixed inset-0 z-30 bg-black/50 md:hidden"
        on:click={closeSidebar}
        role="presentation"
        aria-hidden="true"
      ></div>
    {/if}

    <!-- ------------------------------------------------------------------ -->
    <!-- Sidebar — azul-petróleo da marca                                    -->
    <!-- ------------------------------------------------------------------ -->
    <aside
      id="main-sidebar"
      data-collapsed={sidebarCollapsed}
      class="fixed inset-y-0 left-0 z-40 flex w-72 flex-col
             transition-[transform,width] duration-300 ease-in-out
             md:relative md:z-auto md:translate-x-0
             {sidebarCollapsed ? 'md:w-16' : 'md:w-60'}
             {sidebarOpen ? 'translate-x-0' : '-translate-x-full'}"
      style="background-color: #1e3a5f;"
    >

      <!-- Logo / escola — nome+subdomínio escondidos em md+ quando colapsado -->
      <div class="flex h-16 flex-shrink-0 items-center gap-2.5
                  {sidebarCollapsed ? 'md:justify-center md:px-0' : 'px-5'}"
           style="border-bottom: 1px solid rgba(255,255,255,0.08);">
        <div class="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg overflow-hidden"
             style="background-color: #f07b30;">
          <img src="/logo.svg" alt="Bazarof" class="h-5 w-5 object-contain" style="filter: brightness(0) invert(1);" />
        </div>
        <div class="min-w-0 {sidebarCollapsed ? 'md:hidden' : ''}">
          <p class="truncate text-sm font-semibold text-white">
            {$currentTenant?.name ?? 'Bazarof'}
          </p>
          <p class="truncate text-xs" style="color: rgba(255,255,255,0.45);">
            {$currentTenant?.subdomain ? `${$currentTenant.subdomain}.bazarof.com.br` : 'bazarof.com.br'}
          </p>
        </div>
      </div>

      <!-- Navegação agrupada.
           Quando sidebarCollapsed=true em md+: oculta group labels, labels dos
           itens e usa title="" para tooltip nativo no hover. Em mobile (<md)
           o sidebar nunca colapsa — labels sempre visíveis. -->
      <nav class="sidebar-scroll flex-1 overflow-y-auto py-3 px-2">
        {#each visibleGroups as group, i}
          {#if i > 0}
            <div class="mx-3 my-2" style="border-top: 1px solid rgba(255,255,255,0.07)"></div>
          {/if}
          {#if group.groupLabel}
            <!-- Group label button: oculto inteiramente em md+ quando colapsado.
                 Em <md aparece normal porque sidebar nunca colapsa lá. -->
            <button
              type="button"
              on:click={() => toggleGroup(group.groupLabel)}
              class="group-label-btn mb-1 flex w-full items-center justify-between px-3 py-0.5
                     {sidebarCollapsed ? 'md:hidden' : ''}"
            >
              <span class="text-[10px] font-semibold uppercase tracking-widest"
                    style="color: rgba(255,255,255,0.3)">{group.groupLabel}</span>
              <svg
                class="h-3 w-3 transition-transform duration-200 {collapsedGroups.includes(group.groupLabel) ? 'rotate-180' : ''}"
                style="color: rgba(255,255,255,0.25)"
                fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"
              >
                <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
              </svg>
            </button>
            <!-- Itens do grupo: em md+ colapsado, sempre mostra (ignora collapsedGroups
                 porque o group label desapareceu). Em md+ expandido ou em <md, respeita
                 o estado normal de collapsedGroups. -->
            {#if sidebarCollapsed || !collapsedGroups.includes(group.groupLabel)}
              {#each group.items as item}
                <a
                  href={item.href}
                  title={item.label}
                  class="nav-item mb-0.5 flex items-center gap-3 rounded-lg py-2 text-sm font-medium transition-colors
                         {sidebarCollapsed ? 'md:justify-center md:px-2' : 'px-3'}
                         {isActive(item.href) ? 'nav-item--active' : 'nav-item--idle'}"
                >
                  <svg class="nav-item__icon h-4 w-4 flex-shrink-0" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d={item.icon} />
                  </svg>
                  <span class={sidebarCollapsed ? 'md:hidden' : ''}>{item.label}</span>
                </a>
              {/each}
            {/if}
          {:else}
            {#each group.items as item}
              <a
                href={item.href}
                title={item.label}
                class="nav-item mb-0.5 flex items-center gap-3 rounded-lg py-2 text-sm font-medium transition-colors
                       {sidebarCollapsed ? 'md:justify-center md:px-2' : 'px-3'}
                       {isActive(item.href) ? 'nav-item--active' : 'nav-item--idle'}"
              >
                <svg class="nav-item__icon h-4 w-4 flex-shrink-0" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d={item.icon} />
                </svg>
                <span class={sidebarCollapsed ? 'md:hidden' : ''}>{item.label}</span>
              </a>
            {/each}
          {/if}
        {/each}
      </nav>

      <!-- Perfil do usuário — abre dropdown -->
      <div class="relative p-3" style="border-top: 1px solid rgba(255,255,255,0.08);"
           bind:this={profileMenuEl}>

        <!-- Botão de perfil — quando colapsado em md+, só mostra o avatar centralizado -->
        <button
          on:click={toggleProfileMenu}
          title={$currentUser?.full_name ?? ''}
          class="profile-btn flex w-full items-center gap-3 rounded-lg py-2 transition
                 {sidebarCollapsed ? 'md:justify-center md:px-0' : 'px-2'}"
        >
          <div class="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full text-xs font-bold text-white"
               style="background-color: #f07b30;">
            {initials}
          </div>
          <div class="min-w-0 flex-1 text-left {sidebarCollapsed ? 'md:hidden' : ''}">
            <p class="truncate text-sm font-medium text-white">{$currentUser?.full_name ?? ''}</p>
            <p class="truncate text-xs" style="color: rgba(255,255,255,0.45);">{roleLabels[$currentUser?.role ?? ''] ?? ''}</p>
          </div>
          <svg
            class="h-4 w-4 flex-shrink-0 transition-transform {sidebarCollapsed ? 'md:hidden' : ''} {profileMenuOpen ? 'rotate-180' : ''}"
            style="color: rgba(255,255,255,0.4);"
            fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"
          >
            <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
          </svg>
        </button>

        <!-- Dropdown menu (abre para cima).
             Quando sidebar colapsada em md+, o aside tem só 64px e left/right-2
             cortaria o dropdown. Em md+ colapsado, usa left-2 + width fixa de
             ~240px ancorada no botão. Caso normal mantém left-2 right-2. -->
        {#if profileMenuOpen}
          <div class="absolute bottom-full mb-2 rounded-xl border border-gray-100 bg-white shadow-lg ring-1 ring-black/5
                      {sidebarCollapsed ? 'md:left-2 md:w-60 left-2 right-2' : 'left-2 right-2'}">

            <!-- Header: escola + e-mail -->
            <div class="border-b border-gray-100 px-4 py-3">
              <div class="flex items-center gap-2.5">
                <div class="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg overflow-hidden"
                     style="background-color: #1e3a5f;">
                  <img src="/logo.svg" alt="Bazarof" class="h-5 w-5 object-contain" style="filter: brightness(0) invert(1);" />
                </div>
                <div class="min-w-0">
                  <p class="truncate text-xs font-semibold text-gray-800">
                    {$currentTenant?.name ?? 'Minha Escola'}
                  </p>
                  <p class="truncate text-xs text-gray-400">{$currentUser?.email ?? ''}</p>
                </div>
              </div>
            </div>

            <!-- Grupo: Conta -->
            <div class="py-1.5">
              <p class="px-4 pb-1 pt-0.5 text-[10px] font-semibold uppercase tracking-wider text-gray-400">Conta</p>

              <button on:click={() => navigateTo('/app/settings')}
                class="flex w-full items-center gap-2.5 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 transition">
                <svg class="h-4 w-4 text-gray-400" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/>
                </svg>
                Meu perfil
              </button>

              <button on:click={() => navigateTo('/app/settings?tab=password')}
                class="flex w-full items-center gap-2.5 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 transition">
                <svg class="h-4 w-4 text-gray-400" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"/>
                </svg>
                Alterar senha
              </button>

              <button on:click={() => navigateTo('/app/settings?tab=security')}
                class="flex w-full items-center gap-2.5 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 transition">
                <svg class="h-4 w-4 text-gray-400" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z"/>
                </svg>
                Segurança (MFA)
              </button>
            </div>

            <!-- Grupo: Escola (OWNER/ADMIN) -->
            {#if isOwnerOrAdmin}
              <div class="border-t border-gray-100 py-1.5">
                <p class="px-4 pb-1 pt-0.5 text-[10px] font-semibold uppercase tracking-wider text-gray-400">Escola</p>

                <button on:click={() => navigateTo('/app/settings?tab=tenant')}
                  class="flex w-full items-center gap-2.5 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 transition">
                  <svg class="h-4 w-4 text-gray-400" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4"/>
                  </svg>
                  Dados da escola
                </button>

                <button on:click={() => navigateTo('/app/users')}
                  class="flex w-full items-center gap-2.5 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 transition">
                  <svg class="h-4 w-4 text-gray-400" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z"/>
                  </svg>
                  Usuários
                </button>
              </div>
            {/if}

            <!-- Sair -->
            <div class="border-t border-gray-100 py-1.5">
              <button on:click={handleLogout}
                class="flex w-full items-center gap-2.5 px-4 py-2 text-sm text-red-600 hover:bg-red-50 transition">
                <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1"/>
                </svg>
                Sair
              </button>
            </div>

          </div>
        {/if}

      </div>

    </aside>

    <!-- ------------------------------------------------------------------ -->
    <!-- Conteúdo principal                                                  -->
    <!-- ------------------------------------------------------------------ -->
    <!-- Em md+ é flex item (flex-1 + flex-col + overflow-hidden para scroll interno).
         Em mobile é block normal — sem display:flex, evita que flex-shrink encolha
         o slot wrapper quando o conteúdo é maior que o viewport (causa do scroll
         travado em landscape: <main> ficava em 100vh e o .p-6 era encolhido). -->
    <main class="md:flex md:flex-1 md:flex-col md:overflow-hidden">

      <!-- Header -->
      <header class="flex h-16 flex-shrink-0 items-center justify-between border-b border-gray-200 bg-white px-4 md:px-6">
        <div class="flex items-center gap-3">
          <!-- Botão hambúrguer — apenas no mobile (drawer) -->
          <button
            on:click={toggleSidebar}
            class="flex h-9 w-9 items-center justify-center rounded-lg text-gray-500 transition hover:bg-gray-100 hover:text-gray-700 md:hidden"
            aria-label={sidebarOpen ? 'Fechar menu' : 'Abrir menu'}
            aria-expanded={sidebarOpen}
            aria-controls="main-sidebar"
          >
            {#if sidebarOpen}
              <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
              </svg>
            {:else}
              <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M4 6h16M4 12h16M4 18h16"/>
              </svg>
            {/if}
          </button>

          <!-- Botão colapsar/expandir — apenas no desktop (md+) -->
          <button
            on:click={toggleSidebarCollapsed}
            class="hidden h-9 w-9 items-center justify-center rounded-lg text-gray-500 transition hover:bg-gray-100 hover:text-gray-700 md:flex"
            aria-label={sidebarCollapsed ? 'Expandir menu lateral' : 'Recolher menu lateral'}
            aria-expanded={!sidebarCollapsed}
            aria-controls="main-sidebar"
            title={sidebarCollapsed ? 'Expandir menu lateral' : 'Recolher menu lateral'}
          >
            {#if sidebarCollapsed}
              <!-- Ícone "expandir" (chevron com linha) -->
              <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M4 6h16M4 12h10m-10 6h16M16 9l3 3-3 3"/>
              </svg>
            {:else}
              <!-- Ícone "recolher" -->
              <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M4 6h16M4 12h10m-10 6h16M19 9l-3 3 3 3"/>
              </svg>
            {/if}
          </button>

          <!-- Breadcrumb -->
          <nav class="flex items-center gap-2 text-sm">
            <span class="text-gray-400">Bazarof</span>
            {#if activeItem}
              <svg class="h-3.5 w-3.5 text-gray-300" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
              </svg>
              <span class="font-semibold text-gray-900">{activeItem.label}</span>
            {/if}
          </nav>
        </div>
      </header>

      <!-- Banner de assinatura bloqueada (trial vencido / INACTIVE) -->
      {#if subscriptionBlocked}
        <div class="flex-shrink-0 border-b border-red-200 bg-red-50 px-4 py-2.5">
          <div class="flex items-center justify-between gap-4">
            <p class="text-sm text-red-700">
              {#if isOwner}
                <strong>Sua assinatura está inativa.</strong> Seus dados estão preservados — assine para voltar a usar o sistema.
              {:else}
                <strong>A assinatura da escola está inativa.</strong> Peça ao responsável pela escola para assinar o Bazarof.
              {/if}
            </p>
            {#if isOwner && !$page.url.pathname.startsWith('/app/upgrade')}
              <a
                href="/app/upgrade"
                class="flex-shrink-0 rounded-lg bg-red-600 px-4 py-1.5 text-xs font-bold text-white transition hover:bg-red-700"
              >
                Assinar agora
              </a>
            {/if}
          </div>
        </div>
      {/if}

      <!-- Banner de trial -->
      {#if showTrialBanner}
        <div class="flex-shrink-0 border-b px-4 py-2.5
                    {trialDaysRemaining === 0
                      ? 'border-red-200 bg-red-50'
                      : trialDaysRemaining <= 3
                        ? 'border-orange-200 bg-orange-50'
                        : 'border-amber-100 bg-amber-50'}">
          <div class="flex items-center justify-between gap-4">
            <p class="text-sm {trialDaysRemaining === 0 ? 'text-red-700' : trialDaysRemaining <= 3 ? 'text-orange-700' : 'text-amber-700'}">
              {#if trialDaysRemaining === 0}
                <strong>Seu período de teste encerrou hoje.</strong> Faça upgrade para manter o acesso aos seus dados.
              {:else if trialDaysRemaining === 1}
                <strong>Último dia de teste!</strong> Seu acesso encerra amanhã.
              {:else}
                Período de teste: <strong>{trialDaysRemaining} dias restantes.</strong> Continue usando sem interrupção.
              {/if}
            </p>
            <a
              href="/app/upgrade"
              class="flex-shrink-0 rounded-lg px-4 py-1.5 text-xs font-bold text-white transition
                     {trialDaysRemaining === 0 ? 'bg-red-600 hover:bg-red-700' : trialDaysRemaining <= 3 ? 'bg-orange-500 hover:bg-orange-600' : 'bg-amber-500 hover:bg-amber-600'}"
            >
              {trialDaysRemaining === 0 ? 'Fazer upgrade agora' : 'Ver planos'}
            </a>
          </div>
        </div>
      {/if}

      <!-- Página: em md+ scrolla internamente; em mobile cresce e o body rola. -->
      <div class="p-6 md:flex-1 md:overflow-y-auto">
        <slot />
      </div>

    </main>

  </div>

  <!-- Toast host — notificações não-bloqueantes (sucesso/erro/info).
       Posicionado fora do <main> pra ficar acima de qualquer overflow. -->
  <ToastHost />
{/if}

<style>
  /* ── Itens de navegação do sidebar ── */
  .nav-item {
    color: rgba(255, 255, 255, 0.6);
    position: relative;
  }
  .nav-item:hover {
    background-color: rgba(255, 255, 255, 0.07);
    color: white;
  }
  .nav-item--active {
    background-color: rgba(255, 255, 255, 0.12);
    color: white;
    font-weight: 600;
  }
  .nav-item--active .nav-item__icon {
    color: #f07b30;
  }
  /* Indicador laranja na borda esquerda do item ativo */
  .nav-item--active::before {
    content: '';
    position: absolute;
    left: 0;
    top: 50%;
    transform: translateY(-50%);
    width: 3px;
    height: 18px;
    background-color: #f07b30;
    border-radius: 0 3px 3px 0;
  }

  /* ── Label de grupo colapsável ── */
  .group-label-btn {
    cursor: pointer;
    border-radius: 4px;
  }
  .group-label-btn:hover span {
    color: rgba(255, 255, 255, 0.55) !important;
  }
  .group-label-btn:hover svg {
    color: rgba(255, 255, 255, 0.45) !important;
  }

  /* ── Botão de perfil no rodapé do sidebar ── */
  .profile-btn {
    color: rgba(255, 255, 255, 0.75);
  }
  .profile-btn:hover {
    background-color: rgba(255, 255, 255, 0.07);
    color: white;
  }
</style>
