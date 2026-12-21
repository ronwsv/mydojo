<script lang="ts">
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { goto } from '$app/navigation';
  import { accountantApi } from '$lib/api/accountant-client';

  interface DREMonth {
    year: number;
    month: number;
    gross_revenue: number;
    fixed_costs: number;
    variable_costs: number;
    total_expenses: number;
    net_profit: number;
    margin_percent: number;
  }

  interface TenantDREMonth extends DREMonth {
    tenant_id: number;
    tenant_name: string;
  }

  interface TenantDREMonthly {
    tenant_id: number;
    tenant_name: string;
    months: DREMonth[];
  }

  interface TenantFinancialSummary {
    tenant_id: number;
    tenant_name: string;
    invoices_pending: number;
    invoices_pending_amount: number;
    invoices_paid: number;
    invoices_paid_amount: number;
    invoices_overdue: number;
    invoices_overdue_amount: number;
    students_total: number;
    students_defaulter: number;
    defaulter_rate: number;
    platform_payment_status: string | null;
    platform_payment_amount: number | null;
    platform_payment_reference: string | null;
    platform_payment_paid_at: string | null;
  }

  $: tenantId = $page.params.tenant_id;

  let dre: TenantDREMonth | null = null;
  let monthly: DREMonth[] = [];
  let financial: TenantFinancialSummary | null = null;
  let tenantName = '';
  let loading = true;
  let error = '';
  let activeTab: 'dre' | 'financeiro' = 'dre';

  const monthNames = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];

  function fmt(val: number) {
    return val.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  }

  function monthLabel(m: DREMonth) {
    return `${monthNames[m.month - 1]}/${String(m.year).slice(2)}`;
  }

  function barHeight(val: number, max: number) {
    if (max === 0) return 0;
    return Math.max(4, Math.round((val / max) * 100));
  }

  const platformStatusLabel: Record<string, { label: string; color: string }> = {
    pending:   { label: 'Pendente',   color: '#f59e0b' },
    confirmed: { label: 'Confirmado', color: '#34d399' },
    failed:    { label: 'Falhou',     color: '#f87171' },
    refunded:  { label: 'Reembolsado',color: '#a78bfa' },
  };

  // Usa o client do contador: injeta o Bearer, faz refresh automático em 401
  // e, em caso de sessão inválida, redireciona pro login do contador.
  onMount(async () => {
    try {
      const [dreRes, monthlyRes, finRes] = await Promise.all([
        accountantApi.get<TenantDREMonth>(`/api/v1/admin/controllership/tenant/${tenantId}/dre`),
        accountantApi.get<TenantDREMonthly>(`/api/v1/admin/controllership/tenant/${tenantId}/dre/monthly?months=6`),
        accountantApi.get<TenantFinancialSummary>(`/api/v1/admin/controllership/tenant/${tenantId}/financeiro`),
      ]);
      dre = dreRes;
      tenantName = dreRes.tenant_name;
      monthly = monthlyRes.months;
      financial = finRes;
    } catch (e: any) {
      error = e.message || 'Erro ao carregar dados.';
    } finally {
      loading = false;
    }
  });

  $: maxAll = Math.max(...monthly.map(m => Math.max(m.gross_revenue, m.total_expenses)), 1);
  $: ppStatus = financial?.platform_payment_status
    ? (platformStatusLabel[financial.platform_payment_status] ?? { label: financial.platform_payment_status, color: '#9ca3af' })
    : null;
</script>

<svelte:head><title>{tenantName || 'Escola'} — Contador | Portal Contador</title></svelte:head>

<div class="space-y-6 p-6">
  <!-- Cabeçalho -->
  <div class="flex items-center gap-3">
    <button
      on:click={() => goto('/admin/contador/escolas')}
      class="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm transition hover:bg-gray-800"
      style="color: rgba(255,255,255,0.45);"
    >
      <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
        <path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/>
      </svg>
      Escolas
    </button>
    <span style="color: rgba(255,255,255,0.2);">/</span>
    <div>
      <h1 class="text-2xl font-bold" style="color: #fbbf24;">{tenantName || '...'}</h1>
      <p class="mt-0.5 text-sm" style="color: rgba(255,255,255,0.45);">Somente leitura</p>
    </div>
  </div>

  {#if loading}
    <div class="flex justify-center py-12">
      <div class="h-8 w-8 animate-spin rounded-full border-4 border-amber-500 border-t-transparent"></div>
    </div>
  {:else if error}
    <div class="rounded-lg border border-red-700/50 bg-red-900/30 p-4 text-sm text-red-300">{error}</div>
  {:else}

    <!-- Tabs -->
    <div class="flex gap-1 rounded-lg p-1" style="background-color: rgba(0,0,0,0.3); width: fit-content;">
      <button
        on:click={() => activeTab = 'dre'}
        class="rounded-md px-4 py-2 text-sm font-medium transition"
        style="{activeTab === 'dre' ? 'background-color: #d97706; color: #fff;' : 'color: rgba(255,255,255,0.5);'}"
      >
        DRE
      </button>
      <button
        on:click={() => activeTab = 'financeiro'}
        class="rounded-md px-4 py-2 text-sm font-medium transition"
        style="{activeTab === 'financeiro' ? 'background-color: #d97706; color: #fff;' : 'color: rgba(255,255,255,0.5);'}"
      >
        Financeiro
      </button>
    </div>

    <!-- Tab: DRE -->
    {#if activeTab === 'dre' && dre}

      <!-- DRE do mês atual -->
      <div class="overflow-hidden rounded-xl border shadow-sm"
           style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;">
        <div class="border-b px-6 py-4"
             style="border-color: rgba(255,255,255,0.06); background-color: rgba(0,0,0,0.2);">
          <h2 class="text-sm font-semibold uppercase tracking-wide" style="color: rgba(255,255,255,0.5);">
            {monthNames[dre.month - 1]} {dre.year}
          </h2>
        </div>

        <table class="w-full text-sm">
          <tbody>
            <tr class="border-b" style="border-color: rgba(255,255,255,0.05);">
              <td class="px-6 py-3" style="color: rgba(255,255,255,0.6);">Receita Bruta</td>
              <td class="px-6 py-3 text-right font-medium text-white">{fmt(dre.gross_revenue)}</td>
            </tr>
            <tr class="border-b" style="border-color: rgba(255,255,255,0.05); background-color: rgba(0,0,0,0.1);">
              <td class="px-6 py-3 pl-10" style="color: rgba(255,255,255,0.4);">(-) Custos Fixos</td>
              <td class="px-6 py-3 text-right text-red-400">({fmt(dre.fixed_costs)})</td>
            </tr>
            <tr class="border-b" style="border-color: rgba(255,255,255,0.05); background-color: rgba(0,0,0,0.1);">
              <td class="px-6 py-3 pl-10" style="color: rgba(255,255,255,0.4);">(-) Despesas Variáveis</td>
              <td class="px-6 py-3 text-right text-red-400">({fmt(dre.variable_costs)})</td>
            </tr>
            <tr class="border-b" style="border-color: rgba(255,255,255,0.08);">
              <td class="px-6 py-3 font-medium" style="color: rgba(255,255,255,0.7);">Total de Despesas</td>
              <td class="px-6 py-3 text-right font-medium text-red-400">({fmt(dre.total_expenses)})</td>
            </tr>
            <tr style="background-color: rgba(217,119,6,0.1);">
              <td class="px-6 py-4 font-bold text-white">Lucro Líquido</td>
              <td class="px-6 py-4 text-right font-bold {dre.net_profit >= 0 ? 'text-green-400' : 'text-red-400'}">
                {fmt(dre.net_profit)}
                <span class="ml-2 text-xs font-normal" style="color: rgba(255,255,255,0.4);">({dre.margin_percent}%)</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Gráfico comparativo -->
      {#if monthly.length > 0}
        <div class="rounded-xl border p-6 shadow-sm"
             style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;">
          <h2 class="mb-4 text-sm font-semibold uppercase tracking-wide" style="color: rgba(255,255,255,0.5);">Últimos 6 meses</h2>

          <div class="flex items-end gap-3 h-40">
            {#each monthly as m}
              <div class="flex flex-1 flex-col items-center gap-1">
                <div class="flex items-end gap-0.5 h-32 w-full">
                  <div
                    class="flex-1 rounded-t transition-all"
                    style="height: {barHeight(m.gross_revenue, maxAll)}%; background-color: #d97706;"
                    title="Receita: {fmt(m.gross_revenue)}"
                  ></div>
                  <div
                    class="flex-1 rounded-t transition-all bg-red-600"
                    style="height: {barHeight(m.total_expenses, maxAll)}%"
                    title="Despesas: {fmt(m.total_expenses)}"
                  ></div>
                </div>
                <span class="text-xs" style="color: rgba(255,255,255,0.4);">{monthLabel(m)}</span>
              </div>
            {/each}
          </div>

          <div class="mt-3 flex gap-4 text-xs" style="color: rgba(255,255,255,0.4);">
            <span class="flex items-center gap-1.5">
              <span class="h-2.5 w-2.5 rounded-sm" style="background-color: #d97706;"></span>Receita
            </span>
            <span class="flex items-center gap-1.5">
              <span class="h-2.5 w-2.5 rounded-sm bg-red-600"></span>Despesas
            </span>
          </div>
        </div>

        <!-- Tabela comparativa -->
        <div class="rounded-xl border overflow-hidden shadow-sm"
             style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;">
          <table class="w-full text-sm">
            <thead>
              <tr class="border-b"
                  style="border-color: rgba(255,255,255,0.08); background-color: rgba(0,0,0,0.2);">
                <th class="px-4 py-3 text-left text-xs font-semibold uppercase" style="color: rgba(255,255,255,0.4);">Mês</th>
                <th class="px-4 py-3 text-right text-xs font-semibold uppercase" style="color: rgba(255,255,255,0.4);">Receita</th>
                <th class="px-4 py-3 text-right text-xs font-semibold uppercase" style="color: rgba(255,255,255,0.4);">C. Fixos</th>
                <th class="px-4 py-3 text-right text-xs font-semibold uppercase" style="color: rgba(255,255,255,0.4);">C. Variáveis</th>
                <th class="px-4 py-3 text-right text-xs font-semibold uppercase" style="color: rgba(255,255,255,0.4);">Lucro</th>
                <th class="px-4 py-3 text-right text-xs font-semibold uppercase" style="color: rgba(255,255,255,0.4);">Margem</th>
              </tr>
            </thead>
            <tbody>
              {#each monthly as m, i}
                <tr class="border-b last:border-0"
                    style="border-color: rgba(255,255,255,0.05); {i % 2 !== 0 ? 'background-color: rgba(0,0,0,0.1);' : ''}">
                  <td class="px-4 py-2.5 font-medium text-white">{monthLabel(m)}</td>
                  <td class="px-4 py-2.5 text-right" style="color: rgba(255,255,255,0.6);">{fmt(m.gross_revenue)}</td>
                  <td class="px-4 py-2.5 text-right" style="color: rgba(255,255,255,0.6);">{fmt(m.fixed_costs)}</td>
                  <td class="px-4 py-2.5 text-right" style="color: rgba(255,255,255,0.6);">{fmt(m.variable_costs)}</td>
                  <td class="px-4 py-2.5 text-right font-medium {m.net_profit >= 0 ? 'text-green-400' : 'text-red-400'}">{fmt(m.net_profit)}</td>
                  <td class="px-4 py-2.5 text-right" style="color: rgba(255,255,255,0.4);">{m.margin_percent}%</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {/if}

    <!-- Tab: Financeiro -->
    {:else if activeTab === 'financeiro' && financial}

      <!-- Cards de faturas -->
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <!-- Pendentes -->
        <div class="rounded-xl border p-5"
             style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;">
          <p class="text-xs font-semibold uppercase tracking-wide" style="color: rgba(255,255,255,0.4);">Faturas Pendentes</p>
          <p class="mt-2 text-2xl font-bold text-amber-400">{financial.invoices_pending}</p>
          <p class="mt-0.5 text-sm" style="color: rgba(255,255,255,0.5);">{fmt(financial.invoices_pending_amount)}</p>
        </div>
        <!-- Pagas -->
        <div class="rounded-xl border p-5"
             style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;">
          <p class="text-xs font-semibold uppercase tracking-wide" style="color: rgba(255,255,255,0.4);">Faturas Pagas</p>
          <p class="mt-2 text-2xl font-bold text-green-400">{financial.invoices_paid}</p>
          <p class="mt-0.5 text-sm" style="color: rgba(255,255,255,0.5);">{fmt(financial.invoices_paid_amount)}</p>
        </div>
        <!-- Vencidas -->
        <div class="rounded-xl border p-5"
             style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;">
          <p class="text-xs font-semibold uppercase tracking-wide" style="color: rgba(255,255,255,0.4);">Faturas Vencidas</p>
          <p class="mt-2 text-2xl font-bold text-red-400">{financial.invoices_overdue}</p>
          <p class="mt-0.5 text-sm" style="color: rgba(255,255,255,0.5);">{fmt(financial.invoices_overdue_amount)}</p>
        </div>
      </div>

      <!-- Inadimplência -->
      <div class="rounded-xl border p-5"
           style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;">
        <h2 class="mb-4 text-sm font-semibold uppercase tracking-wide" style="color: rgba(255,255,255,0.5);">Alunos</h2>
        <div class="flex items-center gap-6">
          <div>
            <p class="text-xs" style="color: rgba(255,255,255,0.4);">Total ativos</p>
            <p class="text-2xl font-bold text-white">{financial.students_total}</p>
          </div>
          <div>
            <p class="text-xs" style="color: rgba(255,255,255,0.4);">Inadimplentes</p>
            <p class="text-2xl font-bold text-red-400">{financial.students_defaulter}</p>
          </div>
          <div>
            <p class="text-xs" style="color: rgba(255,255,255,0.4);">Taxa de inadimplência</p>
            <p class="text-2xl font-bold {financial.defaulter_rate > 20 ? 'text-red-400' : financial.defaulter_rate > 10 ? 'text-amber-400' : 'text-green-400'}">
              {financial.defaulter_rate}%
            </p>
          </div>
        </div>
      </div>

      <!-- Última cobrança da plataforma -->
      <div class="rounded-xl border p-5"
           style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;">
        <h2 class="mb-4 text-sm font-semibold uppercase tracking-wide" style="color: rgba(255,255,255,0.5);">
          Assinatura Bazarof
        </h2>
        {#if financial.platform_payment_status}
          <div class="flex flex-wrap items-center gap-6">
            <div>
              <p class="text-xs" style="color: rgba(255,255,255,0.4);">Referência</p>
              <p class="text-base font-medium text-white">{financial.platform_payment_reference ?? '—'}</p>
            </div>
            <div>
              <p class="text-xs" style="color: rgba(255,255,255,0.4);">Valor</p>
              <p class="text-base font-medium text-white">{financial.platform_payment_amount != null ? fmt(financial.platform_payment_amount) : '—'}</p>
            </div>
            <div>
              <p class="text-xs" style="color: rgba(255,255,255,0.4);">Status</p>
              <span class="mt-1 inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold"
                    style="background-color: {ppStatus?.color ?? '#9ca3af'}22; color: {ppStatus?.color ?? '#9ca3af'};">
                {ppStatus?.label ?? financial.platform_payment_status}
              </span>
            </div>
            {#if financial.platform_payment_paid_at}
              <div>
                <p class="text-xs" style="color: rgba(255,255,255,0.4);">Pago em</p>
                <p class="text-base font-medium text-white">
                  {new Date(financial.platform_payment_paid_at).toLocaleDateString('pt-BR')}
                </p>
              </div>
            {/if}
          </div>
        {:else}
          <p class="text-sm" style="color: rgba(255,255,255,0.4);">Nenhuma cobrança de plataforma registrada.</p>
        {/if}
      </div>

    {/if}

  {/if}
</div>
