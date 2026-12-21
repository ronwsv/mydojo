<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '$lib/api/client';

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

  interface DREMonthly {
    months: DREMonth[];
  }

  let dre: DREMonth | null = null;
  let monthly: DREMonth[] = [];
  let loading = true;
  let error = '';

  const monthNames = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];

  function fmt(val: number) {
    return val.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  }

  function monthLabel(m: DREMonth) {
    return `${monthNames[m.month - 1]}/${String(m.year).slice(2)}`;
  }

  // Calcula altura da barra do gráfico relativa ao maior valor
  function barHeight(val: number, max: number) {
    if (max === 0) return 0;
    return Math.max(4, Math.round((val / max) * 100));
  }

  onMount(async () => {
    try {
      const [dreRes, monthlyRes] = await Promise.all([
        api.get<DREMonth>('/api/v1/financial/controllership/dre'),
        api.get<DREMonthly>('/api/v1/financial/controllership/dre/monthly?months=6'),
      ]);
      dre = dreRes;
      monthly = monthlyRes.months;
    } catch (e: any) {
      error = e.message || 'Erro ao carregar dados.';
    } finally {
      loading = false;
    }
  });

  $: maxRevenue = Math.max(...monthly.map(m => m.gross_revenue), 1);
  $: maxExpense = Math.max(...monthly.map(m => m.total_expenses), 1);
  $: maxAll = Math.max(maxRevenue, maxExpense);
</script>

<div class="space-y-6">
  <!-- Cabeçalho -->
  <div>
    <h1 class="text-2xl font-bold text-gray-900">Controladoria</h1>
    <p class="mt-1 text-sm text-gray-500">DRE — Demonstrativo de Resultado do Exercício</p>
  </div>

  {#if loading}
    <div class="flex justify-center py-12">
      <div class="h-8 w-8 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div>
    </div>
  {:else if error}
    <div class="rounded-lg bg-red-50 border border-red-200 p-4 text-red-700">{error}</div>
  {:else if dre}

    <!-- DRE do mês atual -->
    <div class="overflow-hidden rounded-xl border border-gray-200 bg-white shadow-sm">
      <div class="border-b border-gray-100 bg-gray-50 px-6 py-4">
        <h2 class="text-sm font-semibold text-gray-700 uppercase tracking-wide">
          {monthNames[dre.month - 1]} {dre.year}
        </h2>
      </div>

      <table class="w-full text-sm">
        <tbody>
          <tr class="border-b border-gray-50">
            <td class="px-6 py-3 text-gray-600">Receita Bruta</td>
            <td class="px-6 py-3 text-right font-medium text-gray-900">{fmt(dre.gross_revenue)}</td>
          </tr>
          <tr class="border-b border-gray-50 bg-gray-50/50">
            <td class="px-6 py-3 pl-10 text-gray-500">(-) Custos Fixos</td>
            <td class="px-6 py-3 text-right text-red-600">({fmt(dre.fixed_costs)})</td>
          </tr>
          <tr class="border-b border-gray-50 bg-gray-50/50">
            <td class="px-6 py-3 pl-10 text-gray-500">(-) Despesas Variáveis</td>
            <td class="px-6 py-3 text-right text-red-600">({fmt(dre.variable_costs)})</td>
          </tr>
          <tr class="border-b border-gray-100">
            <td class="px-6 py-3 font-medium text-gray-700">Total de Despesas</td>
            <td class="px-6 py-3 text-right font-medium text-red-700">({fmt(dre.total_expenses)})</td>
          </tr>
          <tr class="bg-blue-50">
            <td class="px-6 py-4 font-bold text-gray-900">Lucro Líquido</td>
            <td class="px-6 py-4 text-right font-bold {dre.net_profit >= 0 ? 'text-green-700' : 'text-red-700'}">
              {fmt(dre.net_profit)}
              <span class="ml-2 text-xs font-normal text-gray-500">({dre.margin_percent}%)</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Gráfico comparativo -->
    {#if monthly.length > 0}
      <div class="rounded-xl border border-gray-200 bg-white shadow-sm p-6">
        <h2 class="mb-4 text-sm font-semibold text-gray-700 uppercase tracking-wide">Últimos 6 meses</h2>

        <div class="flex items-end gap-3 h-40">
          {#each monthly as m}
            <div class="flex flex-1 flex-col items-center gap-1">
              <div class="flex items-end gap-0.5 h-32 w-full">
                <!-- Receita -->
                <div
                  class="flex-1 rounded-t bg-blue-500 transition-all"
                  style="height: {barHeight(m.gross_revenue, maxAll)}%"
                  title="Receita: {fmt(m.gross_revenue)}"
                ></div>
                <!-- Despesas -->
                <div
                  class="flex-1 rounded-t bg-red-400 transition-all"
                  style="height: {barHeight(m.total_expenses, maxAll)}%"
                  title="Despesas: {fmt(m.total_expenses)}"
                ></div>
              </div>
              <span class="text-xs text-gray-500">{monthLabel(m)}</span>
            </div>
          {/each}
        </div>

        <div class="mt-3 flex gap-4 text-xs text-gray-500">
          <span class="flex items-center gap-1.5"><span class="h-2.5 w-2.5 rounded-sm bg-blue-500"></span>Receita</span>
          <span class="flex items-center gap-1.5"><span class="h-2.5 w-2.5 rounded-sm bg-red-400"></span>Despesas</span>
        </div>
      </div>

      <!-- Tabela comparativa -->
      <div class="rounded-xl border border-gray-200 bg-white shadow-sm overflow-hidden">
        <table class="w-full text-sm">
          <thead>
            <tr class="bg-gray-50 border-b border-gray-200">
              <th class="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase">Mês</th>
              <th class="px-4 py-3 text-right text-xs font-semibold text-gray-500 uppercase">Receita</th>
              <th class="px-4 py-3 text-right text-xs font-semibold text-gray-500 uppercase">C. Fixos</th>
              <th class="px-4 py-3 text-right text-xs font-semibold text-gray-500 uppercase">C. Variáveis</th>
              <th class="px-4 py-3 text-right text-xs font-semibold text-gray-500 uppercase">Lucro</th>
              <th class="px-4 py-3 text-right text-xs font-semibold text-gray-500 uppercase">Margem</th>
            </tr>
          </thead>
          <tbody>
            {#each monthly as m, i}
              <tr class="{i % 2 === 0 ? '' : 'bg-gray-50/50'} border-b border-gray-100 last:border-0">
                <td class="px-4 py-2.5 font-medium text-gray-700">{monthLabel(m)}</td>
                <td class="px-4 py-2.5 text-right text-gray-600">{fmt(m.gross_revenue)}</td>
                <td class="px-4 py-2.5 text-right text-gray-600">{fmt(m.fixed_costs)}</td>
                <td class="px-4 py-2.5 text-right text-gray-600">{fmt(m.variable_costs)}</td>
                <td class="px-4 py-2.5 text-right font-medium {m.net_profit >= 0 ? 'text-green-700' : 'text-red-700'}">{fmt(m.net_profit)}</td>
                <td class="px-4 py-2.5 text-right text-gray-500">{m.margin_percent}%</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {/if}

  {/if}
</div>
