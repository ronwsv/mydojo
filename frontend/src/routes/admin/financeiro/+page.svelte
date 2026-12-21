<script lang="ts">
  import { onMount } from 'svelte';
  import { getFinancial, getPlatformPayments, type AdminFinancial, type PlatformPaymentRead } from '$lib/api/admin';

  let financial: AdminFinancial | null = null;
  let payments: PlatformPaymentRead[] = [];
  let error = '';
  let filterStatus = '';

  onMount(async () => {
    try {
      [financial, payments] = await Promise.all([
        getFinancial(),
        getPlatformPayments({ limit: 100 }),
      ]);
    } catch (err: any) {
      error = err.message ?? 'Erro ao carregar dados financeiros.';
    }
  });

  async function loadPayments() {
    try {
      payments = await getPlatformPayments({ status: filterStatus || undefined, limit: 100 });
    } catch (err: any) {
      error = err?.message ?? 'Erro ao carregar pagamentos.';
    }
  }

  function fmt(n: number) {
    return n.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function fmtDate(d: string | null | undefined) {
    if (!d) return '—';
    return new Date(d).toLocaleDateString('pt-BR');
  }

  const PAYMENT_STATUS_COLORS: Record<string, string> = {
    confirmed: 'text-green-400 bg-green-900/30',
    pending: 'text-amber-400 bg-amber-900/30',
    failed: 'text-red-400 bg-red-900/30',
    refunded: 'text-gray-400 bg-gray-800',
  };

  const STATUS_LABELS: Record<string, string> = {
    confirmed: 'Confirmado', pending: 'Pendente', failed: 'Falhou', refunded: 'Estornado',
  };
</script>

<div class="p-8">
  <h1 class="mb-6 text-2xl font-bold text-white">Financeiro</h1>

  {#if error}
    <p class="rounded-lg bg-red-900/40 px-4 py-3 text-sm text-red-300">{error}</p>
  {:else if !financial}
    <div class="flex items-center gap-2 text-gray-400">
      <div class="h-5 w-5 animate-spin rounded-full border-2 border-indigo-500 border-t-transparent"></div>
      Carregando…
    </div>
  {:else}
    <!-- KPIs -->
    <div class="mb-6 grid grid-cols-2 gap-4 xl:grid-cols-4">
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
        <p class="text-xs text-gray-500">MRR</p>
        <p class="mt-1 text-2xl font-bold text-white">R$ {fmt(financial.mrr)}</p>
      </div>
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
        <p class="text-xs text-gray-500">ARR</p>
        <p class="mt-1 text-2xl font-bold text-white">R$ {fmt(financial.arr)}</p>
      </div>
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
        <p class="text-xs text-gray-500">Receita confirmada</p>
        <p class="mt-1 text-2xl font-bold text-green-400">R$ {fmt(financial.total_confirmed_revenue)}</p>
      </div>
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
        <p class="text-xs text-gray-500">Total de cobranças</p>
        <p class="mt-1 text-2xl font-bold text-indigo-400">{financial.total_platform_payments}</p>
      </div>
    </div>

    <!-- Split -->
    <div class="mb-6">
      <h2 class="mb-3 text-sm font-semibold uppercase tracking-wider text-gray-500">Split entre donos</h2>
      <div class="grid gap-4 sm:grid-cols-2">
        {#each financial.owner_shares as owner}
          <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
            <p class="font-semibold text-white">{owner.name}</p>
            <p class="text-xs text-gray-500">{owner.email} · {owner.split_percent}%</p>
            <div class="mt-3 grid grid-cols-3 gap-3">
              <div>
                <p class="text-xs text-gray-500">MRR</p>
                <p class="text-lg font-bold text-indigo-400">R$ {fmt(owner.mrr_share)}</p>
              </div>
              <div>
                <p class="text-xs text-gray-500">ARR</p>
                <p class="text-lg font-bold text-indigo-300">R$ {fmt(owner.arr_share)}</p>
              </div>
            </div>
          </div>
        {/each}
      </div>
    </div>

    <!-- Distribuição por plano -->
    <div class="mb-6 grid gap-4 sm:grid-cols-2">
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
        <p class="mb-3 text-sm font-semibold text-gray-300">Assinantes por plano</p>
        <div class="space-y-2 text-sm">
          <div class="flex justify-between"><span class="text-gray-400">Bazarof Complete (R$ 97,00)</span><span class="text-white">{financial.tenants_by_plan.basic}</span></div>
          {#if financial.tenants_by_plan.standard > 0}
            <div class="flex justify-between"><span class="text-gray-500">Profissional <span class="text-xs text-gray-600">(legado)</span></span><span class="text-white">{financial.tenants_by_plan.standard}</span></div>
          {/if}
          {#if financial.tenants_by_plan.pro > 0}
            <div class="flex justify-between"><span class="text-gray-500">Escola <span class="text-xs text-gray-600">(legado)</span></span><span class="text-white">{financial.tenants_by_plan.pro}</span></div>
          {/if}
        </div>
      </div>
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
        <p class="mb-3 text-sm font-semibold text-gray-300">Por status</p>
        <div class="space-y-2 text-sm">
          <div class="flex justify-between"><span class="text-amber-400">Trial</span><span class="text-white">{financial.tenants_by_status.trial}</span></div>
          <div class="flex justify-between"><span class="text-green-400">Ativo</span><span class="text-white">{financial.tenants_by_status.active}</span></div>
          <div class="flex justify-between"><span class="text-gray-400">Inativo</span><span class="text-white">{financial.tenants_by_status.inactive}</span></div>
          <div class="flex justify-between"><span class="text-red-400">Cancelado</span><span class="text-white">{financial.tenants_by_status.cancelled}</span></div>
        </div>
      </div>
    </div>

    <!-- Cobranças -->
    <div>
      <div class="mb-3 flex items-center gap-3">
        <h2 class="text-sm font-semibold uppercase tracking-wider text-gray-500">Cobranças de plataforma</h2>
        <select
          bind:value={filterStatus}
          on:change={loadPayments}
          class="rounded-lg border border-gray-700 bg-gray-800 px-3 py-1.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
        >
          <option value="">Todos</option>
          <option value="confirmed">Confirmados</option>
          <option value="pending">Pendentes</option>
          <option value="failed">Falhos</option>
          <option value="refunded">Estornados</option>
        </select>
      </div>

      <!-- overflow-x-auto pra scroll horizontal em viewports estreitos. -->
      <div class="overflow-x-auto rounded-xl border border-gray-800 bg-gray-900">
        <table class="w-full min-w-[640px] text-sm">
          <thead class="border-b border-gray-800">
            <tr class="text-left text-xs text-gray-500">
              <th class="px-4 py-3">Escola</th>
              <th class="px-4 py-3">Mês ref.</th>
              <th class="px-4 py-3">Plano</th>
              <th class="px-4 py-3">Valor</th>
              <th class="px-4 py-3">Status</th>
              <th class="px-4 py-3">Pago em</th>
            </tr>
          </thead>
          <tbody>
            {#each payments as p}
              <tr class="border-b border-gray-800/60 hover:bg-gray-800/40">
                <td class="px-4 py-3">
                  <a href="/admin/tenants/{p.tenant_id}" class="text-white hover:text-indigo-400">{p.tenant_name ?? p.tenant_id}</a>
                </td>
                <td class="px-4 py-3 text-gray-300">{p.reference_month}</td>
                <td class="px-4 py-3 capitalize text-gray-300">{p.plan}</td>
                <td class="px-4 py-3 text-white">R$ {fmt(p.amount)}</td>
                <td class="px-4 py-3">
                  <span class="rounded px-2 py-0.5 text-xs {PAYMENT_STATUS_COLORS[p.status] ?? 'text-gray-400 bg-gray-800'}">
                    {STATUS_LABELS[p.status] ?? p.status}
                  </span>
                </td>
                <td class="px-4 py-3 text-gray-500">{fmtDate(p.paid_at)}</td>
              </tr>
            {:else}
              <tr><td colspan="6" class="px-4 py-8 text-center text-gray-500">Nenhum pagamento encontrado.</td></tr>
            {/each}
          </tbody>
        </table>
      </div>
    </div>
  {/if}
</div>
