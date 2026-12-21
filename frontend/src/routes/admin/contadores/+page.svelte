<script lang="ts">
  import { onMount } from 'svelte';
  import {
    getPlatformAccountants,
    createPlatformAccountant,
    updatePlatformAccountant,
    deactivatePlatformAccountant,
    activatePlatformAccountant,
    resetPlatformAccountantPassword,
    deletePlatformAccountant,
    getAccountantTenants,
    grantAccountantTenant,
    revokeAccountantTenant,
    getTenants,
    type PlatformAccountantRead,
    type AccountantTenantAccessRead,
    type TenantAdminSummary,
  } from '$lib/api/admin';

  let accountants: PlatformAccountantRead[] = [];
  let loading = true;
  let error = '';

  // ---------------------------------------------------------------------------
  // Modal: criar
  // ---------------------------------------------------------------------------
  let showCreate = false;
  let createForm = { email: '', full_name: '', password: '' };
  let createError = '';
  let createSaving = false;

  // ---------------------------------------------------------------------------
  // Modal: editar
  // ---------------------------------------------------------------------------
  let editTarget: PlatformAccountantRead | null = null;
  let editForm = { full_name: '', email: '' };
  let editError = '';
  let editSaving = false;

  // ---------------------------------------------------------------------------
  // Confirm: desativar
  // ---------------------------------------------------------------------------
  let deactivateTarget: PlatformAccountantRead | null = null;
  let deactivating = false;

  // ---------------------------------------------------------------------------
  // Reset de senha
  // ---------------------------------------------------------------------------
  let resetTarget: PlatformAccountantRead | null = null;
  let resetResult: string | null = null;
  let resetting = false;

  async function handleResetPassword() {
    if (!resetTarget) return;
    resetting = true;
    resetResult = null;
    try {
      const data = await resetPlatformAccountantPassword(resetTarget.id);
      resetResult = data.new_password;
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao resetar senha.');
      resetTarget = null;
    } finally {
      resetting = false;
    }
  }

  onMount(load);

  async function load() {
    loading = true;
    error = '';
    try {
      accountants = await getPlatformAccountants();
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar contadores.';
    } finally {
      loading = false;
    }
  }

  async function handleCreate() {
    if (!createForm.email || !createForm.full_name || !createForm.password) {
      createError = 'Preencha todos os campos.';
      return;
    }
    createSaving = true;
    createError = '';
    try {
      const novo = await createPlatformAccountant(createForm);
      accountants = [...accountants, novo];
      showCreate = false;
      createForm = { email: '', full_name: '', password: '' };
    } catch (e: any) {
      createError = e?.message ?? 'Erro ao criar contador.';
    } finally {
      createSaving = false;
    }
  }

  function openEdit(a: PlatformAccountantRead) {
    editTarget = a;
    editForm = { full_name: a.full_name, email: a.email };
    editError = '';
  }

  async function handleEdit() {
    if (!editTarget) return;
    editSaving = true;
    editError = '';
    try {
      const updated = await updatePlatformAccountant(editTarget.id, editForm);
      accountants = accountants.map(a => a.id === updated.id ? updated : a);
      editTarget = null;
    } catch (e: any) {
      editError = e?.message ?? 'Erro ao salvar.';
    } finally {
      editSaving = false;
    }
  }

  async function handleDeactivate() {
    if (!deactivateTarget) return;
    deactivating = true;
    try {
      const updated = await deactivatePlatformAccountant(deactivateTarget.id);
      accountants = accountants.map(a => a.id === updated.id ? updated : a);
      deactivateTarget = null;
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao desativar.');
    } finally {
      deactivating = false;
    }
  }

  async function handleActivate(a: PlatformAccountantRead) {
    try {
      const updated = await activatePlatformAccountant(a.id);
      accountants = accountants.map(x => x.id === updated.id ? updated : x);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao reativar.');
    }
  }

  function formatDate(iso: string | null) {
    if (!iso) return 'Nunca';
    return new Date(iso).toLocaleDateString('pt-BR');
  }

  // ---------------------------------------------------------------------------
  // Painel de vínculos por escola
  // ---------------------------------------------------------------------------
  let vinculos: { [accountantId: number]: AccountantTenantAccessRead[] } = {};
  let vinculosLoading: { [accountantId: number]: boolean } = {};
  let vinculosExpanded: { [accountantId: number]: boolean } = {};
  let allTenants: TenantAdminSummary[] = [];
  let grantingTenantId: { [accountantId: number]: number | null } = {};
  let grantSelectValue: { [accountantId: number]: string } = {};

  async function toggleVinculos(a: PlatformAccountantRead) {
    if (vinculosExpanded[a.id]) {
      vinculosExpanded[a.id] = false;
      return;
    }
    vinculosExpanded = { ...vinculosExpanded, [a.id]: true };
    vinculosLoading = { ...vinculosLoading, [a.id]: true };
    try {
      if (allTenants.length === 0) {
        allTenants = await getTenants({ active_only: true, limit: 200 });
      }
      vinculos[a.id] = await getAccountantTenants(a.id);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao carregar vínculos.');
    } finally {
      vinculosLoading = { ...vinculosLoading, [a.id]: false };
    }
  }

  async function handleGrant(accountantId: number) {
    const tenantId = parseInt(grantSelectValue[accountantId] ?? '');
    if (!tenantId) return;
    try {
      const novo = await grantAccountantTenant(accountantId, tenantId);
      vinculos[accountantId] = [...(vinculos[accountantId] ?? []), novo];
      grantSelectValue = { ...grantSelectValue, [accountantId]: '' };
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao liberar acesso.');
    }
  }

  async function handleRevoke(accountantId: number, tenantId: number) {
    try {
      await revokeAccountantTenant(accountantId, tenantId);
      vinculos[accountantId] = (vinculos[accountantId] ?? []).map(v =>
        v.tenant_id === tenantId ? { ...v, is_active: false } : v
      );
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao revogar acesso.');
    }
  }

  $: availableTenants = (accountantId: number) => {
    const active = (vinculos[accountantId] ?? []).filter(v => v.is_active).map(v => v.tenant_id);
    return allTenants.filter(t => !active.includes(t.id));
  };

  // ---------------------------------------------------------------------------
  // Excluir contador
  // ---------------------------------------------------------------------------
  let deleteTarget: PlatformAccountantRead | null = null;
  let deleteConfirmEmail = '';
  let deleting = false;
  let deleteError = '';

  async function handleDelete() {
    if (!deleteTarget || deleteConfirmEmail !== deleteTarget.email) return;
    deleting = true;
    deleteError = '';
    try {
      await deletePlatformAccountant(deleteTarget.id);
      accountants = accountants.filter(a => a.id !== deleteTarget!.id);
      deleteTarget = null;
    } catch (e: any) {
      deleteError = e?.message ?? 'Erro ao excluir contador.';
      deleting = false;
    }
  }
</script>

<svelte:head><title>Contadores — Bazarof Admin</title></svelte:head>

<div class="flex h-full flex-col overflow-hidden">

  <!-- Cabeçalho -->
  <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-800 bg-gray-900 px-6 py-4">
    <div>
      <h1 class="text-lg font-bold text-white">Contadores da Plataforma</h1>
      <p class="text-sm text-gray-400">Acesso cross-tenant à controladoria</p>
    </div>
    <button
      on:click={() => { showCreate = true; createError = ''; createForm = { email: '', full_name: '', password: '' }; }}
      class="flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-semibold text-white transition"
      style="background-color: #d97706;"
    >
      <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
        <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
      </svg>
      Novo contador
    </button>
  </div>

  <!-- Conteúdo -->
  <div class="flex-1 overflow-y-auto bg-gray-950 p-6">

    {#if loading}
      <div class="space-y-3">
        {#each [0,1,2] as _}
          <div class="h-16 animate-pulse rounded-xl bg-gray-800"></div>
        {/each}
      </div>

    {:else if error}
      <div class="rounded-xl bg-red-900/40 border border-red-700/50 p-4 text-sm text-red-300">{error}</div>

    {:else if accountants.length === 0}
      <div class="flex flex-col items-center justify-center py-20 text-center">
        <div class="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl" style="background-color: #1f2937;">
          <svg class="h-7 w-7 text-gray-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.5">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 7h6m0 10v-3m-3 3h.01M9 17h.01M9 11h.01M12 11h.01M15 11h.01M4 19h16a1 1 0 001-1V6a1 1 0 00-1-1H4a1 1 0 00-1 1v12a1 1 0 001 1z"/>
          </svg>
        </div>
        <p class="text-sm font-medium text-gray-400">Nenhum contador cadastrado</p>
        <p class="mt-1 text-xs text-gray-600">Clique em "Novo contador" para adicionar.</p>
      </div>

    {:else}
      <div class="space-y-2">
        {#each accountants as a (a.id)}
          <div class="flex items-center gap-4 rounded-xl border p-4 transition
                       {a.is_active ? 'border-gray-800 bg-gray-900' : 'border-gray-800 bg-gray-900 opacity-60'}"
          >
            <!-- Avatar -->
            <div class="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-full text-sm font-semibold text-white"
                 style="background-color: #d97706;">
              {a.full_name.split(' ').slice(0,2).map(n => n[0]).join('').toUpperCase()}
            </div>

            <!-- Info -->
            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-center gap-2">
                <p class="text-sm font-semibold text-white">{a.full_name}</p>
                {#if a.is_active}
                  <span class="rounded-full bg-green-900/50 px-2 py-0.5 text-xs font-medium text-green-400">Ativo</span>
                {:else}
                  <span class="rounded-full bg-gray-800 px-2 py-0.5 text-xs font-medium text-gray-500">Inativo</span>
                {/if}
              </div>
              <p class="text-xs text-gray-500">{a.email}</p>
            </div>

            <!-- Último acesso -->
            <div class="hidden flex-shrink-0 text-right sm:block">
              <p class="text-xs text-gray-600">Último acesso</p>
              <p class="text-xs text-gray-400">{formatDate(a.last_login)}</p>
            </div>

            <!-- Cadastro -->
            <div class="hidden flex-shrink-0 text-right lg:block">
              <p class="text-xs text-gray-600">Cadastrado em</p>
              <p class="text-xs text-gray-400">{formatDate(a.created_at)}</p>
            </div>

            <!-- Ações -->
            <div class="flex flex-shrink-0 items-center gap-2">
              <button
                on:click={() => openEdit(a)}
                class="rounded-lg border border-gray-700 px-2.5 py-1.5 text-xs text-gray-300 transition hover:bg-gray-800"
              >Editar</button>

              <button
                on:click={() => toggleVinculos(a)}
                class="rounded-lg border px-2.5 py-1.5 text-xs transition
                  {vinculosExpanded[a.id]
                    ? 'border-amber-700 bg-amber-900/20 text-amber-400'
                    : 'border-gray-700 text-gray-300 hover:bg-gray-800'}"
              >Escolas</button>

              <button
                on:click={() => { resetTarget = a; resetResult = null; }}
                class="rounded-lg border border-gray-700 px-2.5 py-1.5 text-xs text-gray-300 transition hover:bg-gray-800"
              >Reset senha</button>

              {#if a.is_active}
                <button
                  on:click={() => { deactivateTarget = a; }}
                  class="rounded-lg border border-red-800 px-2.5 py-1.5 text-xs text-red-400 transition hover:bg-red-900/30"
                >Desativar</button>
              {:else}
                <button
                  on:click={() => handleActivate(a)}
                  class="rounded-lg border border-green-800 px-2.5 py-1.5 text-xs text-green-400 transition hover:bg-green-900/30"
                >Reativar</button>
              {/if}

              <button
                on:click={() => { deleteTarget = a; deleteConfirmEmail = ''; deleteError = ''; deleting = false; }}
                class="rounded-lg border border-red-900 px-2.5 py-1.5 text-xs text-red-600 transition hover:bg-red-950/60"
                title="Excluir permanentemente"
              >Excluir</button>
            </div>
          </div>

          <!-- Painel de vínculos por escola -->
          {#if vinculosExpanded[a.id]}
            <div class="mt-3 rounded-xl border p-4"
                 style="border-color: rgba(255,255,255,0.06); background-color: rgba(0,0,0,0.2);">
              <p class="mb-3 text-xs font-semibold uppercase tracking-wide" style="color: rgba(255,255,255,0.4);">
                Escolas com acesso
              </p>

              {#if vinculosLoading[a.id]}
                <div class="flex justify-center py-3">
                  <div class="h-5 w-5 animate-spin rounded-full border-2 border-amber-500 border-t-transparent"></div>
                </div>
              {:else}
                <!-- Lista de vínculos ativos -->
                {@const ativos = (vinculos[a.id] ?? []).filter(v => v.is_active)}
                {#if ativos.length === 0}
                  <p class="text-xs text-gray-600 mb-3">Nenhuma escola vinculada.</p>
                {:else}
                  <div class="mb-3 flex flex-wrap gap-2">
                    {#each ativos as v (v.id)}
                      <span class="flex items-center gap-1.5 rounded-full border border-amber-700/40 bg-amber-900/20 px-2.5 py-1 text-xs text-amber-300">
                        {v.tenant_name}
                        <button
                          on:click={() => handleRevoke(a.id, v.tenant_id)}
                          class="ml-0.5 text-amber-500 hover:text-red-400 transition"
                          title="Revogar acesso"
                        >×</button>
                      </span>
                    {/each}
                  </div>
                {/if}

                <!-- Adicionar nova escola -->
                {@const available = availableTenants(a.id)}
                {#if available.length > 0}
                  <div class="flex gap-2">
                    <select
                      bind:value={grantSelectValue[a.id]}
                      class="flex-1 rounded-lg border px-3 py-1.5 text-xs text-white focus:outline-none focus:ring-1 focus:ring-amber-500"
                      style="background-color: #111827; border-color: rgba(255,255,255,0.12);"
                    >
                      <option value="">Adicionar escola...</option>
                      {#each available as t (t.id)}
                        <option value={String(t.id)}>{t.name}</option>
                      {/each}
                    </select>
                    <button
                      on:click={() => handleGrant(a.id)}
                      disabled={!grantSelectValue[a.id]}
                      class="rounded-lg px-3 py-1.5 text-xs font-semibold text-white transition disabled:opacity-40"
                      style="background-color: #d97706;"
                    >Liberar</button>
                  </div>
                {/if}
              {/if}
            </div>
          {/if}
        {/each}
      </div>
    {/if}

  </div>
</div>

<!-- Modal: criar contador -->
{#if showCreate}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
    <div class="w-full max-w-md rounded-2xl shadow-2xl" style="background-color: #1f2937; border: 1px solid rgba(255,255,255,0.08);">
      <div class="flex items-center justify-between border-b px-6 py-4" style="border-color: rgba(255,255,255,0.08);">
        <h2 class="font-semibold text-white">Novo contador</h2>
        <button on:click={() => { showCreate = false; }} class="text-gray-500 transition hover:text-gray-300">
          <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
          </svg>
        </button>
      </div>

      <form on:submit|preventDefault={handleCreate} class="space-y-4 p-6">
        {#if createError}
          <p class="rounded-lg bg-red-900/40 border border-red-700/50 px-3 py-2 text-sm text-red-300">{createError}</p>
        {/if}

        <div>
          <label for="c-name" class="mb-1.5 block text-xs font-medium text-gray-400">Nome completo *</label>
          <input id="c-name" type="text" bind:value={createForm.full_name} required placeholder="João Contador"
            class="w-full rounded-lg border px-3 py-2.5 text-sm text-white placeholder-gray-600 focus:outline-none focus:ring-2 focus:ring-amber-500"
            style="background-color: #111827; border-color: rgba(255,255,255,0.12);" />
        </div>

        <div>
          <label for="c-email" class="mb-1.5 block text-xs font-medium text-gray-400">E-mail *</label>
          <input id="c-email" type="email" bind:value={createForm.email} required placeholder="contador@escritorio.com"
            class="w-full rounded-lg border px-3 py-2.5 text-sm text-white placeholder-gray-600 focus:outline-none focus:ring-2 focus:ring-amber-500"
            style="background-color: #111827; border-color: rgba(255,255,255,0.12);" />
        </div>

        <div>
          <label for="c-password" class="mb-1.5 block text-xs font-medium text-gray-400">Senha inicial *</label>
          <input id="c-password" type="password" bind:value={createForm.password} required placeholder="••••••••"
            class="w-full rounded-lg border px-3 py-2.5 text-sm text-white placeholder-gray-600 focus:outline-none focus:ring-2 focus:ring-amber-500"
            style="background-color: #111827; border-color: rgba(255,255,255,0.12);" />
          <p class="mt-1 text-xs text-gray-600">O contador acessará via /admin/contador/login.</p>
        </div>

        <div class="flex gap-2 pt-1">
          <button type="button" on:click={() => { showCreate = false; }}
            class="flex-1 rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-400 transition hover:bg-gray-800">Cancelar</button>
          <button type="submit" disabled={createSaving}
            class="flex flex-1 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold text-white transition disabled:opacity-60"
            style="background-color: #d97706;">
            {#if createSaving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
            Criar
          </button>
        </div>
      </form>
    </div>
  </div>
{/if}

<!-- Modal: editar contador -->
{#if editTarget}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
    <div class="w-full max-w-sm rounded-2xl shadow-2xl" style="background-color: #1f2937; border: 1px solid rgba(255,255,255,0.08);">
      <div class="flex items-center justify-between border-b px-6 py-4" style="border-color: rgba(255,255,255,0.08);">
        <div>
          <h2 class="font-semibold text-white">Editar contador</h2>
          <p class="text-xs text-gray-500">{editTarget.email}</p>
        </div>
        <button on:click={() => { editTarget = null; }} class="text-gray-500 transition hover:text-gray-300">
          <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
          </svg>
        </button>
      </div>

      <form on:submit|preventDefault={handleEdit} class="space-y-4 p-6">
        {#if editError}
          <p class="rounded-lg bg-red-900/40 border border-red-700/50 px-3 py-2 text-sm text-red-300">{editError}</p>
        {/if}

        <div>
          <label for="e-name" class="mb-1.5 block text-xs font-medium text-gray-400">Nome completo</label>
          <input id="e-name" type="text" bind:value={editForm.full_name}
            class="w-full rounded-lg border px-3 py-2.5 text-sm text-white focus:outline-none focus:ring-2 focus:ring-amber-500"
            style="background-color: #111827; border-color: rgba(255,255,255,0.12);" />
        </div>

        <div>
          <label for="e-email" class="mb-1.5 block text-xs font-medium text-gray-400">E-mail</label>
          <input id="e-email" type="email" bind:value={editForm.email}
            class="w-full rounded-lg border px-3 py-2.5 text-sm text-white focus:outline-none focus:ring-2 focus:ring-amber-500"
            style="background-color: #111827; border-color: rgba(255,255,255,0.12);" />
        </div>

        <div class="flex gap-2 pt-1">
          <button type="button" on:click={() => { editTarget = null; }}
            class="flex-1 rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-400 transition hover:bg-gray-800">Cancelar</button>
          <button type="submit" disabled={editSaving}
            class="flex flex-1 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold text-white transition disabled:opacity-60"
            style="background-color: #d97706;">
            {#if editSaving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
            Salvar
          </button>
        </div>
      </form>
    </div>
  </div>
{/if}

<!-- Confirm: desativar -->
{#if deactivateTarget}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
    <div class="w-full max-w-sm rounded-2xl p-6 shadow-2xl" style="background-color: #1f2937; border: 1px solid rgba(255,255,255,0.08);">
      <h2 class="font-semibold text-white">Desativar contador?</h2>
      <p class="mt-1 text-sm text-gray-400">{deactivateTarget.full_name}</p>
      <p class="mt-3 text-sm text-gray-500">O acesso será bloqueado imediatamente. Você pode reativar depois.</p>
      <div class="mt-5 flex gap-2">
        <button on:click={() => { deactivateTarget = null; }}
          class="flex-1 rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-400 transition hover:bg-gray-800">Cancelar</button>
        <button on:click={handleDeactivate} disabled={deactivating}
          class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-red-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-red-800 disabled:opacity-60">
          {#if deactivating}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
          Desativar
        </button>
      </div>
    </div>
  </div>
{/if}

<!-- Modal: reset de senha -->
{#if resetTarget}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
    <div class="w-full max-w-sm rounded-2xl p-6 shadow-2xl" style="background-color: #1f2937; border: 1px solid rgba(255,255,255,0.08);">

      {#if resetResult}
        <p class="font-semibold text-white">Senha resetada</p>
        <p class="mt-1 text-sm text-gray-400">{resetTarget.full_name}</p>
        <div class="mt-4 rounded-xl border border-amber-700/50 bg-amber-900/20 p-4">
          <p class="text-xs font-semibold uppercase tracking-wide" style="color: #d97706;">Nova senha temporária (uma única vez)</p>
          <p class="mt-2 font-mono text-lg font-bold text-white">{resetResult}</p>
          <p class="mt-1 text-xs text-gray-500">Compartilhe por canal seguro. O contador deve trocá-la no próximo acesso.</p>
        </div>
        <button
          on:click={() => { resetTarget = null; resetResult = null; }}
          class="mt-4 w-full rounded-lg px-4 py-2 text-sm font-semibold text-white transition"
          style="background-color: #d97706;"
        >Fechar</button>

      {:else}
        <h2 class="font-semibold text-white">Resetar senha?</h2>
        <p class="mt-1 text-sm text-gray-400">{resetTarget.full_name} · {resetTarget.email}</p>
        <p class="mt-3 text-sm text-gray-500">Uma nova senha temporária será gerada e exibida aqui uma única vez.</p>
        <div class="mt-5 flex gap-2">
          <button on:click={() => { resetTarget = null; }}
            class="flex-1 rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-400 transition hover:bg-gray-800">Cancelar</button>
          <button on:click={handleResetPassword} disabled={resetting}
            class="flex flex-1 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold text-white transition disabled:opacity-60"
            style="background-color: #d97706;">
            {#if resetting}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
            Confirmar
          </button>
        </div>
      {/if}

    </div>
  </div>
{/if}

<!-- Modal: excluir contador -->
{#if deleteTarget}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
    <div class="w-full max-w-md rounded-xl border border-red-900 bg-gray-950 p-6">
      <h2 class="mb-1 text-lg font-bold text-red-400">Excluir contador</h2>
      <p class="mb-4 text-sm text-gray-400">
        Esta ação é irreversível. Digite o e-mail do contador para confirmar:
        <span class="font-semibold text-white"> {deleteTarget.email}</span>
      </p>
      <input
        type="email"
        bind:value={deleteConfirmEmail}
        placeholder="E-mail do contador"
        class="mb-3 w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white focus:border-red-500 focus:outline-none"
      />
      {#if deleteError}
        <p class="mb-3 text-xs text-red-400">{deleteError}</p>
      {/if}
      <div class="flex gap-3">
        <button
          on:click={() => deleteTarget = null}
          class="flex-1 rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-300 hover:bg-gray-800"
        >Cancelar</button>
        <button
          on:click={handleDelete}
          disabled={deleting || deleteConfirmEmail !== deleteTarget.email}
          class="flex-1 rounded-lg bg-red-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-red-800 disabled:opacity-40"
        >
          {deleting ? 'Excluindo…' : 'Excluir permanentemente'}
        </button>
      </div>
    </div>
  </div>
{/if}
