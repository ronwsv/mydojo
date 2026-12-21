<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { page } from '$app/stores';
  import { adminAuthStore, adminUser, adminInitialized } from '$lib/stores/adminAuth';
  import { accountantAuthStore, accountantUser } from '$lib/stores/accountantAuth';
  import { resolveSessionKind } from '$lib/api/session-kind';
  import { getAdminRefreshToken } from '$lib/api/admin-client';
  import { getAccountantRefreshToken } from '$lib/api/accountant-client';

  // Caminhos públicos que não exigem autenticação
  const PUBLIC_PATHS = ['/admin/login', '/admin/contador/login'];

  $: isPublicRoute = PUBLIC_PATHS.some((p) => $page.url.pathname.startsWith(p));

  // kind REATIVO: reconciliado com os tokens efetivamente presentes nesta aba
  // (não confia só no flag admin_kind, que pode divergir numa aba duplicada).
  // Precisa ser reativo — o layout é persistente entre rotas filhas, então um
  // login que acontece DEPOIS do mount (ex: contador/login -> contador/escolas)
  // não dispara onMount; sem reatividade, kind ficaria stale e o bloco de
  // redirect abaixo expulsaria o contador pro login de super-admin.
  function computeKind(_a: unknown, _b: unknown): string | null {
    // _a/_b: dependências reativas ($accountantUser/$adminUser) — forçam
    // recálculo quando um login conclui; o valor em si vem dos tokens.
    return resolveSessionKind(
      () => !!getAdminRefreshToken(),
      () => !!getAccountantRefreshToken(),
    );
  }
  $: kind = computeKind($accountantUser, $adminUser);

  // Controla se o init() inicial já rodou, pra não disparar redirect antes.
  let bootstrapped = false;

  onMount(async () => {
    const initialKind = resolveSessionKind(
      () => !!getAdminRefreshToken(),
      () => !!getAccountantRefreshToken(),
    );

    if (initialKind === 'accountant') {
      // O store valida o token, faz refresh automático e, em falha,
      // limpa tokens + admin_kind (sem estado stale).
      const ok = await accountantAuthStore.init();
      bootstrapped = true;
      if (!ok && !isPublicRoute) goto('/admin/contador/login');
      return;
    }

    // Fluxo de super-admin
    if (!$adminInitialized) {
      const ok = await adminAuthStore.init();
      bootstrapped = true;
      if (!ok && !isPublicRoute) goto('/admin/login');
      return;
    }
    bootstrapped = true;
  });

  // Guarda de rota: só redireciona depois do bootstrap e quando NÃO há nenhuma
  // sessão (nem contador, nem super-admin). Manda pro login conforme o kind.
  $: if (bootstrapped && !isPublicRoute && !$adminUser && !$accountantUser) {
    goto(kind === 'accountant' ? '/admin/contador/login' : '/admin/login');
  }

  // Nav para superadmin
  const superadminNav = [
    { href: '/admin/dashboard',      label: 'Dashboard',      icon: '📊' },
    { href: '/admin/tenants',        label: 'Escolas',        icon: '🏫' },
    { href: '/admin/financeiro',     label: 'Financeiro',     icon: '💰' },
    { href: '/admin/controladoria',  label: 'Controladoria',  icon: '📈' },
    { href: '/admin/users',          label: 'Usuários',       icon: '👥' },
    { href: '/admin/contadores',     label: 'Contadores',     icon: '🧾' },
    { href: '/admin/whatsapp',       label: 'WhatsApp',       icon: '💬' },
    { href: '/admin/notificacoes',   label: 'Notificações',   icon: '🔔' },
    { href: '/admin/blog',           label: 'Blog',           icon: '📝' },
    { href: '/admin/leads',          label: 'Leads',          icon: '📬' },
    { href: '/admin/support',        label: 'Suporte',        icon: '🎫' },
    { href: '/admin/tasks',          label: 'Tarefas',        icon: '⚙️' },
    { href: '/admin/profile',        label: 'Perfil',         icon: '🔒' },
  ];

  // Nav para contador da plataforma — só as escolas vinculadas a ele.
  // O DRE da plataforma (/admin/controladoria) é exclusivo dos sócios.
  // `match`: prefixo de destaque — cobre a rota de detalhe /escola/[id], cujo
  // path não começa com /escolas (startsWith falharia pelo "s").
  const accountantNav = [
    { href: '/admin/contador/escolas', label: 'Escolas', icon: '🏫', match: '/admin/contador/escola' },
  ];

  $: navItems = kind === 'accountant' ? accountantNav : superadminNav;

  // Item ativo: usa `match` se definido, senão o próprio href.
  function isActiveNav(item: { href: string; match?: string }, pathname: string) {
    return pathname.startsWith(item.match ?? item.href);
  }

  function logout() {
    if (kind === 'accountant') {
      accountantAuthStore.logout();
      goto('/admin/contador/login');
    } else {
      adminAuthStore.logout();
      goto('/admin/login');
    }
  }

  $: displayUser = kind === 'accountant'
    ? ($accountantUser ? { full_name: $accountantUser.full_name, email: $accountantUser.email } : null)
    : ($adminUser ? { full_name: $adminUser.full_name, email: $adminUser.email } : null);
</script>

{#if isPublicRoute}
  <slot />
{:else if $adminUser || (kind === 'accountant' && $accountantUser)}
  <div class="flex h-screen bg-gray-950 text-gray-100">
    <!-- Sidebar -->
    <aside class="flex w-56 flex-col border-r border-gray-800 bg-gray-900">
      <div class="border-b border-gray-800 px-5 py-4">
        <p class="text-xs font-semibold uppercase tracking-widest" style="color: {kind === 'accountant' ? '#d97706' : '#818cf8'};">
          Bazarof
        </p>
        <p class="mt-0.5 text-sm font-bold text-white">
          {kind === 'accountant' ? 'Portal Contador' : 'Painel Admin'}
        </p>
      </div>

      <nav class="flex-1 space-y-1 p-3">
        {#each navItems as item}
          <a
            href={item.href}
            class="flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors
              {isActiveNav(item, $page.url.pathname)
                ? (kind === 'accountant' ? 'bg-amber-700 text-white' : 'bg-indigo-600 text-white')
                : 'text-gray-400 hover:bg-gray-800 hover:text-white'}"
          >
            <span>{item.icon}</span>
            {item.label}
          </a>
        {/each}
      </nav>

      <div class="border-t border-gray-800 p-3">
        <div class="mb-2 px-3 py-2">
          <p class="truncate text-sm font-medium text-white">{displayUser?.full_name ?? ''}</p>
          <p class="truncate text-xs text-gray-500">{displayUser?.email ?? ''}</p>
          {#if kind === 'accountant'}
            <p class="mt-0.5 text-xs" style="color: #d97706;">Contador Parceiro</p>
          {/if}
        </div>
        <button
          on:click={logout}
          class="w-full rounded-lg px-3 py-2 text-left text-sm text-gray-400 transition-colors hover:bg-gray-800 hover:text-white"
        >
          Sair
        </button>
      </div>
    </aside>

    <!-- Main content -->
    <main class="flex-1 overflow-auto">
      <slot />
    </main>
  </div>
{:else}
  <!-- Loading state -->
  <div class="flex h-screen items-center justify-center bg-gray-950">
    <div class="h-8 w-8 animate-spin rounded-full border-4 border-indigo-500 border-t-transparent"></div>
  </div>
{/if}
