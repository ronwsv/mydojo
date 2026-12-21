<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { adminApi, getAdminRefreshToken } from '$lib/api/admin-client';
  import { getAccountantRefreshToken } from '$lib/api/accountant-client';
  import { resolveSessionKind } from '$lib/api/session-kind';

  interface PlatformDREMonth {
    year: number;
    month: number;
    mrr: number;
    fixed_costs: number;
    variable_costs: number;
    total_expenses: number;
    net_profit: number;
    margin_percent: number;
  }

  let dre: PlatformDREMonth | null = null;
  let monthly: PlatformDREMonth[] = [];
  let loading = true;
  let error = '';

  const monthNames = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];

  function fmt(val: number) {
    return val.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  }

  function monthLabel(m: PlatformDREMonth) {
    return `${monthNames[m.month - 1]}/${String(m.year).slice(2)}`;
  }

  function barHeight(val: number, max: number) {
    if (max === 0) return 0;
    return Math.max(4, Math.round((val / max) * 100));
  }

  // DRE da plataforma é exclusivo de super-admin — só o adminApi acessa.
  // O backend rejeita token de contador parceiro neste endpoint (401).
  onMount(async () => {
    // Contador parceiro que chegou aqui pela URL: manda pra área dele em vez
    // de deixar o 401 do adminApi jogá-lo no login de super-admin.
    const kind = resolveSessionKind(
      () => !!getAdminRefreshToken(),
      () => !!getAccountantRefreshToken(),
    );
    if (kind === 'accountant') {
      goto('/admin/contador/escolas');
      return;
    }
    try {
      const [dreRes, monthlyRes] = await Promise.all([
        adminApi.get<PlatformDREMonth>('/api/v1/admin/controllership/dre'),
        adminApi.get<{ months: PlatformDREMonth[] }>('/api/v1/admin/controllership/dre/monthly?months=6'),
      ]);
      dre = dreRes;
      monthly = monthlyRes.months;
    } catch (e: any) {
      error = e.message || 'Erro ao carregar dados.';
    } finally {
      loading = false;
    }
  });

  $: maxAll = Math.max(...monthly.map(m => Math.max(m.mrr, m.total_expenses)), 1);
</script>

<div class="space-y-6 p-6">
  <!-- Cabeçalho -->
  <div>
    <h1 class="text-2xl font-bold" style="color: #fbbf24;">Controladoria da Plataforma</h1>
    <p class="mt-1 text-sm" style="color: rgba(255,255,255,0.45);">DRE — Receita vs. Despesas da Bazarof</p>
  </div>

  {#if loading}
    <div class="flex justify-center py-12">
      <div class="h-8 w-8 animate-spin rounded-full border-4 border-amber-500 border-t-transparent"></div>
    </div>
  {:else if error}
    <div class="rounded-lg border border-red-700/50 bg-red-900/30 p-4 text-sm text-red-300">{error}</div>
  {:else if dre}

    <!-- DRE do mês atual -->
    <div class="overflow-hidden rounded-xl border shadow-sm" style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;">
      <div class="border-b px-6 py-4" style="border-color: rgba(255,255,255,0.06); background-color: rgba(0,0,0,0.2);">
        <h2 class="text-sm font-semibold uppercase tracking-wide" style="color: rgba(255,255,255,0.5);">
          {monthNames[dre.month - 1]} {dre.year}
        </h2>
      </div>

      <table class="w-full text-sm">
        <tbody>
          <tr class="border-b" style="border-color: rgba(255,255,255,0.05);">
            <td class="px-6 py-3" style="color: rgba(255,255,255,0.6);">MRR (Receita da Plataforma)</td>
            <td class="px-6 py-3 text-right font-medium text-white">{fmt(dre.mrr)}</td>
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
      <div class="rounded-xl border p-6 shadow-sm" style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;">
        <h2 class="mb-4 text-sm font-semibold uppercase tracking-wide" style="color: rgba(255,255,255,0.5);">Últimos 6 meses</h2>

        <div class="flex items-end gap-3 h-40">
          {#each monthly as m}
            <div class="flex flex-1 flex-col items-center gap-1">
              <div class="flex items-end gap-0.5 h-32 w-full">
                <div
                  class="flex-1 rounded-t transition-all"
                  style="height: {barHeight(m.mrr, maxAll)}%; background-color: #d97706;"
                  title="MRR: {fmt(m.mrr)}"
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
          <span class="flex items-center gap-1.5"><span class="h-2.5 w-2.5 rounded-sm" style="background-color: #d97706;"></span>MRR</span>
          <span class="flex items-center gap-1.5"><span class="h-2.5 w-2.5 rounded-sm bg-red-600"></span>Despesas</span>
        </div>
      </div>

      <!-- Tabela comparativa -->
      <div class="rounded-xl border overflow-hidden shadow-sm" style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;">
        <table class="w-full text-sm">
          <thead>
            <tr class="border-b" style="border-color: rgba(255,255,255,0.08); background-color: rgba(0,0,0,0.2);">
              <th class="px-4 py-3 text-left text-xs font-semibold uppercase" style="color: rgba(255,255,255,0.4);">Mês</th>
              <th class="px-4 py-3 text-right text-xs font-semibold uppercase" style="color: rgba(255,255,255,0.4);">MRR</th>
              <th class="px-4 py-3 text-right text-xs font-semibold uppercase" style="color: rgba(255,255,255,0.4);">C. Fixos</th>
              <th class="px-4 py-3 text-right text-xs font-semibold uppercase" style="color: rgba(255,255,255,0.4);">C. Variáveis</th>
              <th class="px-4 py-3 text-right text-xs font-semibold uppercase" style="color: rgba(255,255,255,0.4);">Lucro</th>
              <th class="px-4 py-3 text-right text-xs font-semibold uppercase" style="color: rgba(255,255,255,0.4);">Margem</th>
            </tr>
          </thead>
          <tbody>
            {#each monthly as m, i}
              <tr class="border-b last:border-0" style="border-color: rgba(255,255,255,0.05); {i % 2 !== 0 ? 'background-color: rgba(0,0,0,0.1);' : ''}">
                <td class="px-4 py-2.5 font-medium text-white">{monthLabel(m)}</td>
                <td class="px-4 py-2.5 text-right" style="color: rgba(255,255,255,0.6);">{fmt(m.mrr)}</td>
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

  {/if}
</div>
