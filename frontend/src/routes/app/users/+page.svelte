<script lang="ts">
  import { onMount } from 'svelte';
  import { currentUser } from '$lib/stores/auth';
  import {
    listUsers, createUser, updateUser, updateRole, deactivateUser, activateUser, resetPassword,
    ROLE_LABELS, ROLE_COLORS,
    type UserRead, type StaffCreateResponse, type UserRole,
  } from '$lib/api/users';
  import RowActionsMenu from '$lib/components/shared/RowActionsMenu.svelte';

  // ---------------------------------------------------------------------------
  // Estado
  // ---------------------------------------------------------------------------

  let users: UserRead[] = [];
  let loading = true;
  let error = '';

  $: isOwner = $currentUser?.role === 'OWNER';
  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  // ---------------------------------------------------------------------------
  // Modal: criar usuário
  // ---------------------------------------------------------------------------

  let showCreate = false;
  let saving = false;
  let createError = '';
  let createResult: StaffCreateResponse | null = null;
  let createForm = { email: '', full_name: '', role: 'TEACHER' as UserRole, phone: '' };

  // ---------------------------------------------------------------------------
  // Modal: editar usuário
  // ---------------------------------------------------------------------------

  let editTarget: UserRead | null = null;
  let editForm = { full_name: '', phone: '' };
  let editError = '';
  let editSaving = false;

  // ---------------------------------------------------------------------------
  // Modal: resetar senha
  // ---------------------------------------------------------------------------

  let resetTarget: UserRead | null = null;
  let resetResult: string | null = null;
  let resetting = false;

  // ---------------------------------------------------------------------------
  // Confirm: desativar
  // ---------------------------------------------------------------------------

  let deactivateTarget: UserRead | null = null;
  let deactivating = false;

  // ---------------------------------------------------------------------------
  // Carga de dados
  // ---------------------------------------------------------------------------

  onMount(loadUsers);

  async function loadUsers() {
    loading = true;
    error = '';
    try {
      users = await listUsers({ limit: 100 });
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar usuários.';
    } finally {
      loading = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Criar usuário
  // ---------------------------------------------------------------------------

  function openCreate() {
    createForm = { email: '', full_name: '', role: 'TEACHER', phone: '' };
    createError = '';
    createResult = null;
    showCreate = true;
  }

  async function handleCreate() {
    if (!createForm.email || !createForm.full_name) {
      createError = 'Preencha nome e e-mail.';
      return;
    }
    saving = true;
    createError = '';
    try {
      const result = await createUser({
        email: createForm.email,
        full_name: createForm.full_name,
        role: createForm.role,
        phone: createForm.phone || undefined,
      });
      createResult = result;
      users = [...users, result];
    } catch (e: any) {
      createError = e?.message ?? 'Erro ao criar usuário.';
    } finally {
      saving = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Editar usuário
  // ---------------------------------------------------------------------------

  function openEdit(u: UserRead) {
    editTarget = u;
    editForm = { full_name: u.full_name, phone: u.phone ?? '' };
    editError = '';
    editSaving = false;
  }

  async function handleEdit() {
    if (!editTarget) return;
    editSaving = true;
    editError = '';
    try {
      const updated = await updateUser(editTarget.id, {
        full_name: editForm.full_name || undefined,
        phone: editForm.phone || undefined,
      });
      users = users.map(u => u.id === updated.id ? updated : u);
      editTarget = null;
    } catch (e: any) {
      editError = e?.message ?? 'Erro ao salvar.';
    } finally {
      editSaving = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Alterar papel (OWNER only)
  // ---------------------------------------------------------------------------

  async function handleRoleChange(u: UserRead, newRole: UserRole) {
    if (newRole === u.role) return;
    try {
      const updated = await updateRole(u.id, newRole);
      users = users.map(x => x.id === updated.id ? updated : x);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao alterar papel.');
    }
  }

  // ---------------------------------------------------------------------------
  // Desativar / Ativar
  // ---------------------------------------------------------------------------

  async function handleDeactivate() {
    if (!deactivateTarget) return;
    deactivating = true;
    try {
      const updated = await deactivateUser(deactivateTarget.id);
      users = users.map(u => u.id === updated.id ? updated : u);
      deactivateTarget = null;
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao desativar.');
    } finally {
      deactivating = false;
    }
  }

  async function handleActivate(u: UserRead) {
    try {
      const updated = await activateUser(u.id);
      users = users.map(x => x.id === updated.id ? updated : x);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao reativar.');
    }
  }

  // ---------------------------------------------------------------------------
  // Reset de senha
  // ---------------------------------------------------------------------------

  async function handleResetPassword() {
    if (!resetTarget) return;
    resetting = true;
    resetResult = null;
    try {
      const r = await resetPassword(resetTarget.id);
      resetResult = r.new_password;
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao resetar senha.');
      resetTarget = null;
    } finally {
      resetting = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------

  function initials(name: string) {
    return name.split(' ').slice(0, 2).map(n => n[0]).join('').toUpperCase();
  }

  function formatDate(iso: string | null) {
    if (!iso) return 'Nunca';
    return new Date(iso).toLocaleDateString('pt-BR');
  }

  // Papéis disponíveis para o select de criação, considerando quem é o usuário atual
  $: creatableRoles = isOwner
    ? [['ADMIN', 'Administrador'], ['TEACHER', 'Professor'], ['ACCOUNTANT', 'Contador']]
    : [['TEACHER', 'Professor']];

  $: assignableRoles = [['ADMIN', 'Administrador'], ['TEACHER', 'Professor'], ['ACCOUNTANT', 'Contador']] as [string, string][];

  function changeRole(u: UserRead, e: Event) {
    const val = (e.currentTarget as HTMLSelectElement).value as UserRole;
    handleRoleChange(u, val);
  }
</script>

<svelte:head><title>Usuários — Bazarof</title></svelte:head>

<!-- Modelo Relatórios: cresce natural; scroll page-level. -->
<div class="flex flex-col">

  <!-- Cabeçalho -->
  <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 bg-white px-6 py-4">
    <div>
      <h1 class="text-lg font-bold text-gray-900">Equipe</h1>
      <p class="text-sm text-gray-500">Professores e administradores</p>
    </div>
    {#if isOwnerOrAdmin}
      <button
        on:click={openCreate}
        class="flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 transition"
      >
        <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
        </svg>
        Novo usuário
      </button>
    {/if}
  </div>

  <!-- Conteúdo: cresce natural; scroll page-level. -->
  <div class="p-6">

    {#if loading}
      <div class="space-y-3">
        {#each [0,1,2] as _}
          <div class="h-20 animate-pulse rounded-xl bg-gray-100"></div>
        {/each}
      </div>

    {:else if error}
      <div class="rounded-xl bg-red-50 p-4 text-sm text-red-600">{error}</div>

    {:else}
      <div class="space-y-2">
        {#each users as u (u.id)}
          <div class="flex items-center gap-4 rounded-xl bg-white p-4 shadow-sm transition hover:shadow-md
                       {!u.is_active ? 'opacity-60' : ''}">

            <!-- Avatar -->
            <div class="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-full bg-blue-600 text-sm font-semibold text-white">
              {initials(u.full_name)}
            </div>

            <!-- Info -->
            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-center gap-2">
                <p class="text-sm font-semibold text-gray-900">{u.full_name}</p>
                <span class="rounded-full px-2 py-0.5 text-xs font-medium {ROLE_COLORS[u.role]}">
                  {ROLE_LABELS[u.role]}
                </span>
                {#if !u.is_active}
                  <span class="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-500">Inativo</span>
                {/if}
              </div>
              <p class="text-xs text-gray-500">{u.email}</p>
              {#if u.phone}
                <p class="text-xs text-gray-400">{u.phone}</p>
              {/if}
            </div>

            <!-- Último acesso -->
            <div class="hidden flex-shrink-0 text-right sm:block">
              <p class="text-xs text-gray-400">Último acesso</p>
              <p class="text-xs text-gray-600">{formatDate(u.last_login)}</p>
            </div>

            <!-- Alterar papel inline (OWNER only, exceto si mesmo).
                 Em mobile o select sobrepunha o nome/badge do usuário; é
                 oculto em <md. Mudança de papel em mobile pode ser feita
                 pelo modal "Editar" (no menu de ações). -->
            {#if isOwner && u.role !== 'OWNER' && u.id !== $currentUser?.id}
              <select
                value={u.role}
                on:change={(e) => changeRole(u, e)}
                class="hidden md:block flex-shrink-0 rounded-lg border border-gray-200 px-2 py-1.5 text-xs text-gray-700 focus:border-blue-500 focus:outline-none"
              >
                {#each assignableRoles as [val, lbl]}
                  <option value={val}>{lbl}</option>
                {/each}
              </select>
            {/if}

            <!-- Ações (menu compacto: bottom sheet em mobile, popover em desktop) -->
            {#if u.id !== $currentUser?.id || isOwnerOrAdmin}
              <div class="flex-shrink-0">
                <RowActionsMenu label="Mais ações de {u.full_name}">
                  {#if isOwnerOrAdmin || u.id === $currentUser?.id}
                    <button on:click={() => openEdit(u)}>✏️ Editar</button>
                  {/if}
                  {#if isOwnerOrAdmin && u.id !== $currentUser?.id && u.role !== 'OWNER'}
                    <button on:click={() => { resetTarget = u; resetResult = null; }}>
                      🔑 Reset senha
                    </button>
                  {/if}
                  {#if isOwner && u.role !== 'OWNER'}
                    {#if u.is_active}
                      <button class="text-red-600" on:click={() => { deactivateTarget = u; }}>
                        🚫 Desativar
                      </button>
                    {:else}
                      <button class="text-green-600" on:click={() => handleActivate(u)}>
                        ✅ Reativar
                      </button>
                    {/if}
                  {/if}
                </RowActionsMenu>
              </div>
            {/if}

          </div>
        {/each}
      </div>
    {/if}

  </div>
</div>

<!-- =========================================================================
     Modal: criar usuário
     ========================================================================= -->
{#if showCreate}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
    <div class="w-full max-w-md rounded-2xl bg-white shadow-2xl">
      <div class="flex items-center justify-between border-b border-gray-100 px-6 py-4">
        <h2 class="font-semibold text-gray-900">Novo usuário</h2>
        <button on:click={() => { showCreate = false; }} class="text-gray-400 hover:text-gray-600 transition">
          <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
          </svg>
        </button>
      </div>

      {#if createResult}
        <!-- Resultado com senha temporária -->
        <div class="space-y-4 p-6">
          <div class="rounded-xl bg-green-50 p-4">
            <p class="text-sm font-semibold text-green-800">Usuário criado com sucesso!</p>
            <p class="mt-1 text-sm text-green-700">{createResult.full_name} · {createResult.email}</p>
          </div>

          {#if createResult.temp_password}
            <div class="rounded-xl border border-amber-200 bg-amber-50 p-4">
              <p class="text-xs font-semibold uppercase tracking-wide text-amber-700">Senha temporária (mostrada uma única vez)</p>
              <p class="mt-2 font-mono text-lg font-bold text-amber-900">{createResult.temp_password}</p>
              <p class="mt-1 text-xs text-amber-600">Anote esta senha e compartilhe com o usuário por canal seguro. Ele deverá trocá-la no primeiro acesso.</p>
            </div>
          {/if}

          <button
            on:click={() => { showCreate = false; }}
            class="w-full rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 transition"
          >Fechar</button>
        </div>

      {:else}
        <form on:submit|preventDefault={handleCreate} class="space-y-4 p-6">
          {#if createError}
            <p class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{createError}</p>
          {/if}

          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-600">Nome completo *</label>
            <input type="text" bind:value={createForm.full_name} required placeholder="Maria Silva"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>

          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-600">E-mail *</label>
            <input type="email" bind:value={createForm.email} required placeholder="maria@exemplo.com"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-600">Papel</label>
              <select bind:value={createForm.role}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
                {#each creatableRoles as [val, lbl]}<option value={val}>{lbl}</option>{/each}
              </select>
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-600">Telefone</label>
              <input type="tel" bind:value={createForm.phone} placeholder="(11) 99999-9999"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
            </div>
          </div>

          <p class="text-xs text-gray-400">
            Uma senha temporária será gerada automaticamente e exibida após a criação.
          </p>

          <div class="flex gap-2 pt-1">
            <button type="button" on:click={() => { showCreate = false; }}
              class="flex-1 rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Cancelar</button>
            <button type="submit" disabled={saving}
              class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
              {#if saving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
              Criar usuário
            </button>
          </div>
        </form>
      {/if}
    </div>
  </div>
{/if}

<!-- =========================================================================
     Modal: editar usuário
     ========================================================================= -->
{#if editTarget}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
    <div class="w-full max-w-sm rounded-2xl bg-white shadow-2xl">
      <div class="flex items-center justify-between border-b border-gray-100 px-6 py-4">
        <div>
          <h2 class="font-semibold text-gray-900">Editar usuário</h2>
          <p class="text-xs text-gray-500">{editTarget.email}</p>
        </div>
        <button on:click={() => { editTarget = null; }} class="text-gray-400 hover:text-gray-600 transition">
          <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
          </svg>
        </button>
      </div>
      <form on:submit|preventDefault={handleEdit} class="space-y-4 p-6">
        {#if editError}
          <p class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{editError}</p>
        {/if}
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Nome completo</label>
          <input type="text" bind:value={editForm.full_name}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Telefone</label>
          <input type="tel" bind:value={editForm.phone} placeholder="(11) 99999-9999"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>
        <div class="flex gap-2 pt-1">
          <button type="button" on:click={() => { editTarget = null; }}
            class="flex-1 rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Cancelar</button>
          <button type="submit" disabled={editSaving}
            class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
            {#if editSaving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
            Salvar
          </button>
        </div>
      </form>
    </div>
  </div>
{/if}

<!-- =========================================================================
     Modal: reset de senha
     ========================================================================= -->
{#if resetTarget}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
    <div class="w-full max-w-sm rounded-2xl bg-white p-6 shadow-2xl">

      {#if resetResult}
        <p class="font-semibold text-gray-900">Senha resetada</p>
        <p class="mt-1 text-sm text-gray-500">{resetTarget.full_name}</p>
        <div class="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4">
          <p class="text-xs font-semibold uppercase tracking-wide text-amber-700">Nova senha temporária (uma única vez)</p>
          <p class="mt-2 font-mono text-lg font-bold text-amber-900">{resetResult}</p>
          <p class="mt-1 text-xs text-amber-600">Compartilhe com o usuário por canal seguro.</p>
        </div>
        <button
          on:click={() => { resetTarget = null; resetResult = null; }}
          class="mt-4 w-full rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 transition"
        >Fechar</button>

      {:else}
        <h2 class="font-semibold text-gray-900">Resetar senha?</h2>
        <p class="mt-1 text-sm text-gray-500">{resetTarget.full_name} · {resetTarget.email}</p>
        <p class="mt-3 text-sm text-gray-600">Uma nova senha temporária será gerada e exibida. O usuário deverá trocá-la no próximo acesso.</p>
        <div class="mt-4 flex gap-2">
          <button on:click={() => { resetTarget = null; }}
            class="flex-1 rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Cancelar</button>
          <button on:click={handleResetPassword} disabled={resetting}
            class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-amber-500 px-4 py-2 text-sm font-semibold text-white hover:bg-amber-600 disabled:opacity-60 transition">
            {#if resetting}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
            Confirmar
          </button>
        </div>
      {/if}

    </div>
  </div>
{/if}

<!-- =========================================================================
     Confirm: desativar usuário
     ========================================================================= -->
{#if deactivateTarget}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
    <div class="w-full max-w-sm rounded-2xl bg-white p-6 shadow-2xl">
      <h2 class="font-semibold text-gray-900">Desativar usuário?</h2>
      <p class="mt-1 text-sm text-gray-500">{deactivateTarget.full_name} · {ROLE_LABELS[deactivateTarget.role]}</p>
      <p class="mt-3 text-sm text-gray-600">O usuário perderá acesso imediatamente. Você pode reativá-lo depois.</p>
      <div class="mt-4 flex gap-2">
        <button on:click={() => { deactivateTarget = null; }}
          class="flex-1 rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Cancelar</button>
        <button on:click={handleDeactivate} disabled={deactivating}
          class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-60 transition">
          {#if deactivating}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
          Desativar
        </button>
      </div>
    </div>
  </div>
{/if}
