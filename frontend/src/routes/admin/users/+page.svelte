<script lang="ts">
  import { onMount } from 'svelte';
  import { getUsers, type UserAdminSummary } from '$lib/api/admin';

  let users: UserAdminSummary[] = [];
  let error = '';
  let search = '';
  let filterRole = '';
  let loading = false;

  async function load() {
    loading = true;
    error = '';
    try {
      users = await getUsers({
        search: search || undefined,
        role: filterRole || undefined,
        limit: 300,
      });
    } catch (err: any) {
      error = err.message ?? 'Erro ao carregar usuários.';
    } finally {
      loading = false;
    }
  }

  onMount(load);

  function fmtDate(d: string | null | undefined) {
    if (!d) return '—';
    return new Date(d).toLocaleDateString('pt-BR');
  }

  const ROLE_COLORS: Record<string, string> = {
    owner: 'text-purple-400 bg-purple-900/30',
    admin: 'text-blue-400 bg-blue-900/30',
    teacher: 'text-indigo-400 bg-indigo-900/30',
    student: 'text-gray-400 bg-gray-800',
    superadmin: 'text-amber-400 bg-amber-900/30',
  };

  let searchTimeout: ReturnType<typeof setTimeout>;
  function onSearchInput() {
    clearTimeout(searchTimeout);
    searchTimeout = setTimeout(load, 400);
  }
</script>

<div class="p-8">
  <div class="mb-6 flex items-center justify-between">
    <h1 class="text-2xl font-bold text-white">Usuários</h1>
    <span class="text-sm text-gray-500">{users.length} usuário(s)</span>
  </div>

  <!-- Filtros -->
  <div class="mb-5 flex flex-wrap gap-3">
    <input
      type="text"
      bind:value={search}
      on:input={onSearchInput}
      placeholder="Buscar por nome ou e-mail…"
      class="w-64 rounded-lg border border-gray-700 bg-gray-800 px-4 py-2 text-sm text-white placeholder-gray-500 focus:border-indigo-500 focus:outline-none"
    />

    <select
      bind:value={filterRole}
      on:change={load}
      class="rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
    >
      <option value="">Todos os roles</option>
      <option value="owner">Owner</option>
      <option value="admin">Admin</option>
      <option value="teacher">Teacher</option>
    </select>
  </div>

  {#if error}
    <p class="rounded-lg bg-red-900/40 px-4 py-3 text-sm text-red-300">{error}</p>
  {:else if loading && users.length === 0}
    <div class="flex items-center gap-2 text-gray-400">
      <div class="h-5 w-5 animate-spin rounded-full border-2 border-indigo-500 border-t-transparent"></div>
      Carregando…
    </div>
  {:else}
    <!-- overflow-x-auto pra scroll horizontal em viewports estreitos. -->
    <div class="overflow-x-auto rounded-xl border border-gray-800 bg-gray-900">
      <table class="w-full min-w-[640px] text-sm">
        <thead class="border-b border-gray-800">
          <tr class="text-left text-xs text-gray-500">
            <th class="px-4 py-3">Usuário</th>
            <th class="px-4 py-3">Role</th>
            <th class="px-4 py-3">Escola</th>
            <th class="px-4 py-3">Último login</th>
            <th class="px-4 py-3">Cadastro</th>
            <th class="px-4 py-3">Ativo</th>
          </tr>
        </thead>
        <tbody>
          {#each users as u}
            <tr class="border-b border-gray-800/60 hover:bg-gray-800/40">
              <td class="px-4 py-3">
                <p class="font-medium text-white">{u.full_name}</p>
                <p class="text-xs text-gray-500">{u.email}</p>
              </td>
              <td class="px-4 py-3">
                <span class="rounded px-2 py-0.5 text-xs capitalize {ROLE_COLORS[u.role] ?? 'text-gray-400 bg-gray-800'}">
                  {u.role}
                </span>
              </td>
              <td class="px-4 py-3">
                {#if u.tenant_id}
                  <a href="/admin/tenants/{u.tenant_id}" class="text-gray-300 hover:text-indigo-400">{u.tenant_name ?? '—'}</a>
                {:else}
                  <span class="text-gray-600">—</span>
                {/if}
              </td>
              <td class="px-4 py-3 text-gray-500">{fmtDate(u.last_login)}</td>
              <td class="px-4 py-3 text-gray-500">{fmtDate(u.created_at)}</td>
              <td class="px-4 py-3">
                {#if u.is_active}
                  <span class="text-green-400">✓</span>
                {:else}
                  <span class="text-red-400">✗</span>
                {/if}
              </td>
            </tr>
          {:else}
            <tr>
              <td colspan="6" class="px-4 py-8 text-center text-gray-500">Nenhum usuário encontrado.</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</div>
