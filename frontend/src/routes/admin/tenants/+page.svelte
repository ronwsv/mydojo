<script lang="ts">
  import { onMount } from 'svelte';
  import { getTenants, type TenantAdminSummary } from '$lib/api/admin';

  let tenants: TenantAdminSummary[] = [];
  let error = '';
  let search = '';
  let filterStatus = '';
  let filterPlan = '';
  let loading = false;

  async function load() {
    loading = true;
    error = '';
    try {
      tenants = await getTenants({
        search: search || undefined,
        status: filterStatus || undefined,
        plan: filterPlan || undefined,
        limit: 200,
      });
    } catch (err: any) {
      error = err.message ?? 'Erro ao carregar escolas.';
    } finally {
      loading = false;
    }
  }

  onMount(load);

  function fmt(n: number) {
    return n.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function fmtDate(d: string | null | undefined) {
    if (!d) return '—';
    return new Date(d).toLocaleDateString('pt-BR');
  }

  const STATUS_COLORS: Record<string, string> = {
    trial: 'text-amber-400 bg-amber-900/30',
    active: 'text-green-400 bg-green-900/30',
    inactive: 'text-gray-400 bg-gray-800',
    cancelled: 'text-red-400 bg-red-900/30',
  };

  const STATUS_LABELS: Record<string, string> = {
    trial: 'Trial', active: 'Ativo', inactive: 'Inativo', cancelled: 'Cancelado',
  };

  let searchTimeout: ReturnType<typeof setTimeout>;
  function onSearchInput() {
    clearTimeout(searchTimeout);
    searchTimeout = setTimeout(load, 400);
  }
</script>

<div class="p-8">
  <div class="mb-6 flex items-center justify-between">
    <h1 class="text-2xl font-bold text-white">Escolas</h1>
    <span class="text-sm text-gray-500">{tenants.length} escola(s)</span>
  </div>

  <!-- Filtros -->
  <div class="mb-5 flex flex-wrap gap-3">
    <input
      type="text"
      bind:value={search}
      on:input={onSearchInput}
      placeholder="Buscar por nome, subdomínio ou e-mail…"
      class="w-72 rounded-lg border border-gray-700 bg-gray-800 px-4 py-2 text-sm text-white placeholder-gray-500 focus:border-indigo-500 focus:outline-none"
    />

    <select
      bind:value={filterStatus}
      on:change={load}
      class="rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
    >
      <option value="">Todos os status</option>
      <option value="trial">Trial</option>
      <option value="active">Ativo</option>
      <option value="inactive">Inativo</option>
      <option value="cancelled">Cancelado</option>
    </select>

    <select
      bind:value={filterPlan}
      on:change={load}
      class="rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
    >
      <option value="">Todos os planos</option>
      <option value="basic">Bazarof Complete</option>
      <option value="standard">Profissional (legado)</option>
      <option value="pro">Escola (legado)</option>
    </select>
  </div>

  {#if error}
    <p class="rounded-lg bg-red-900/40 px-4 py-3 text-sm text-red-300">{error}</p>
  {:else if loading && tenants.length === 0}
    <div class="flex items-center gap-2 text-gray-400">
      <div class="h-5 w-5 animate-spin rounded-full border-2 border-indigo-500 border-t-transparent"></div>
      Carregando…
    </div>
  {:else}
    <!-- overflow-x-auto pra permitir scroll horizontal da tabela em viewports
         estreitos sem cortar conteúdo. Em md+ a tabela cabe natural. -->
    <div class="overflow-x-auto rounded-xl border border-gray-800 bg-gray-900">
      <table class="w-full min-w-[640px] text-sm">
        <thead class="border-b border-gray-800">
          <tr class="text-left text-xs text-gray-500">
            <th class="px-4 py-3">Escola</th>
            <th class="px-4 py-3">Plano</th>
            <th class="px-4 py-3">Status</th>
            <th class="px-4 py-3">Alunos</th>
            <th class="px-4 py-3">Usuários</th>
            <th class="px-4 py-3">MRR</th>
            <th class="px-4 py-3">Próx. cobrança</th>
            <th class="px-4 py-3">Cadastro</th>
          </tr>
        </thead>
        <tbody>
          {#each tenants as t}
            <tr class="border-b border-gray-800/60 hover:bg-gray-800/40">
              <td class="px-4 py-3">
                <a href="/admin/tenants/{t.id}" class="font-medium text-white hover:text-indigo-400">{t.name}</a>
                <p class="text-xs text-gray-500">{t.subdomain} · {t.contact_email}</p>
              </td>
              <td class="px-4 py-3 capitalize text-gray-300">
                {t.plan}
                {#if t.billing_exempt}
                  <span class="ml-1 rounded bg-amber-900/30 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">isenta</span>
                {/if}
              </td>
              <td class="px-4 py-3">
                <span class="rounded px-2 py-0.5 text-xs {STATUS_COLORS[t.subscription_status] ?? 'text-gray-400 bg-gray-800'}">
                  {STATUS_LABELS[t.subscription_status] ?? t.subscription_status}
                </span>
              </td>
              <td class="px-4 py-3 text-gray-300">{t.student_count}</td>
              <td class="px-4 py-3 text-gray-300">{t.user_count}</td>
              <td class="px-4 py-3 text-gray-300">R$ {fmt(t.mrr_contribution)}</td>
              <td class="px-4 py-3 text-gray-500">{fmtDate(t.next_billing_date)}</td>
              <td class="px-4 py-3 text-gray-500">{fmtDate(t.created_at)}</td>
            </tr>
          {:else}
            <tr>
              <td colspan="8" class="px-4 py-8 text-center text-gray-500">Nenhuma escola encontrada.</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</div>
