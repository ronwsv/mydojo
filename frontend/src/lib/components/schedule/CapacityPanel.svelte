<script lang="ts">
  import { getScheduleCapacity, type ScheduleCapacityResponse } from '$lib/api/schedule';
  import { authInitialized } from '$lib/stores/auth';
  import { currentWeekRangeSP } from '$lib/util/datetime';

  export let fromDate: string;   // "YYYY-MM-DD" — usado quando period='month'
  export let toDate: string;
  export let isOwnerOrAdmin: boolean;

  // Período selecionado: 'week' (segunda-domingo de SP) ou 'month' (passado por props).
  // Persistido em localStorage pra preservar a escolha entre navegações.
  type Period = 'week' | 'month';
  const PERIOD_KEY = 'bazarof_capacity_period';
  let period: Period = 'month';
  if (typeof localStorage !== 'undefined') {
    const stored = localStorage.getItem(PERIOD_KEY);
    if (stored === 'week' || stored === 'month') period = stored;
  }

  function setPeriod(p: Period) {
    period = p;
    if (typeof localStorage !== 'undefined') localStorage.setItem(PERIOD_KEY, p);
  }

  let data: ScheduleCapacityResponse | null = null;
  let loading = false;
  let error = false;
  let expanded = isOwnerOrAdmin;
  let _requestId = 0;

  // Range efetivo enviado pra API depende do período.
  $: weekRange = currentWeekRangeSP();
  $: effectiveFrom = period === 'week' ? weekRange.fromDate : fromDate;
  $: effectiveTo   = period === 'week' ? weekRange.toDate   : toDate;

  const BRL = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });

  function fmtPct(v: number | null): string {
    if (v === null || v === undefined) return '—';
    return `${Math.round(v * 100)}%`;
  }

  function rateColor(v: number | null): string {
    if (v === null) return 'text-gray-400';
    if (v >= 0.8)  return 'text-emerald-600';
    if (v >= 0.5)  return 'text-amber-600';
    return 'text-red-600';
  }

  function rateBarColor(v: number | null): string {
    if (v === null) return 'bg-gray-200';
    if (v >= 0.8)  return 'bg-emerald-500';
    if (v >= 0.5)  return 'bg-amber-500';
    return 'bg-red-500';
  }

  async function load() {
    if (!effectiveFrom || !effectiveTo) return;
    const id = ++_requestId;
    loading = true;
    error = false;
    try {
      const result = await getScheduleCapacity({ from_date: effectiveFrom, to_date: effectiveTo });
      if (id === _requestId) data = result;
    } catch {
      if (id === _requestId) error = true;
    } finally {
      if (id === _requestId) loading = false;
    }
  }

  // Só dispara após a autenticação estar inicializada (token restaurado do localStorage).
  // Sem isso, apiFetch recebe _accessToken=null e lança 401 imediatamente.
  $: if ($authInitialized) effectiveFrom, effectiveTo, load();

  $: multiTeacher = isOwnerOrAdmin && (data?.teachers?.length ?? 0) > 1;

  function monthLabel(from: string): string {
    if (!from) return '';
    const [y, m] = from.split('-');
    const d = new Date(Number(y), Number(m) - 1, 1);
    return d.toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' });
  }

  function weekLabel(from: string, to: string): string {
    if (!from || !to) return '';
    const parse = (s: string) => {
      const [y, m, d] = s.split('-').map(Number);
      return new Date(y, m - 1, d);
    };
    const fmt = (d: Date) => d.toLocaleDateString('pt-BR', { day: '2-digit', month: 'short' });
    return `Semana de ${fmt(parse(from))} a ${fmt(parse(to))}`;
  }
</script>

<div class="mb-4 rounded-xl bg-white ring-1 ring-gray-100">
  <!-- Header clicável -->
  <button
    class="flex w-full items-center justify-between px-5 py-3 text-left"
    on:click={() => (expanded = !expanded)}
    type="button"
  >
    <div class="flex items-center gap-2">
      <span class="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-50">
        <svg class="h-4 w-4 text-indigo-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 12 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
        </svg>
      </span>
      <span class="text-sm font-semibold text-gray-700">
        Capacidade — <span class="capitalize">{period === 'week' ? weekLabel(effectiveFrom, effectiveTo) : monthLabel(effectiveFrom)}</span>
      </span>
      {#if data && !loading && data.totals.capacity_total > 0}
        <span class="rounded-full px-2 py-0.5 text-xs font-semibold {rateColor(data.totals.occupation_rate)} bg-gray-50">
          {fmtPct(data.totals.occupation_rate)} ocupado
        </span>
      {:else if data && !loading && data.totals.capacity_total === 0}
        <span class="rounded-full px-2 py-0.5 text-xs font-semibold text-gray-400 bg-gray-50">
          Sem disponibilidade
        </span>
      {/if}
    </div>
    <svg
      class="h-4 w-4 text-gray-400 transition-transform {expanded ? 'rotate-180' : ''}"
      fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"
    >
      <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7" />
    </svg>
  </button>

  {#if expanded}
    <div class="border-t border-gray-100 px-5 pb-5 pt-4">

      <!-- Toggle Semana / Mês + legenda -->
      <div class="mb-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div class="inline-flex rounded-lg bg-gray-100 p-0.5 text-xs font-semibold">
          <button
            type="button"
            on:click|stopPropagation={() => setPeriod('week')}
            class="rounded-md px-3 py-1 transition {period === 'week' ? 'bg-white text-indigo-700 shadow-sm' : 'text-gray-500 hover:text-gray-700'}"
          >Semana</button>
          <button
            type="button"
            on:click|stopPropagation={() => setPeriod('month')}
            class="rounded-md px-3 py-1 transition {period === 'month' ? 'bg-white text-indigo-700 shadow-sm' : 'text-gray-500 hover:text-gray-700'}"
          >Mês</button>
        </div>
        <p class="text-[11px] text-gray-400">
          Capacidade = horários cadastrados na disponibilidade do professor (não usa o horário de funcionamento da escola).
        </p>
      </div>

      {#if loading}
        <!-- Skeleton: mesma estrutura dos cards reais (4 + receita span-2) -->
        <div class="grid grid-cols-2 gap-3 lg:grid-cols-5">
          {#each Array(4) as _}
            <div class="h-20 animate-pulse rounded-xl bg-gray-100"></div>
          {/each}
          <div class="col-span-2 h-20 animate-pulse rounded-xl bg-gray-100 lg:col-span-1"></div>
        </div>

      {:else if error}
        <p class="text-sm text-gray-400">Não foi possível carregar os dados de capacidade.</p>

      {:else if data}
        <!-- 5 cards de totais -->
        <div class="grid grid-cols-2 gap-3 lg:grid-cols-5">
          <!-- Capacidade -->
          <div class="rounded-xl bg-gray-50 p-4">
            <p class="text-xs font-semibold uppercase tracking-wider text-gray-400">Capacidade</p>
            <p class="mt-1 text-2xl font-bold text-gray-800">{data.totals.capacity_total}</p>
            <p class="mt-0.5 text-xs text-gray-400">horários</p>
          </div>
          <!-- Ocupados -->
          <div class="rounded-xl bg-indigo-50 p-4">
            <p class="text-xs font-semibold uppercase tracking-wider text-indigo-400">Ocupados</p>
            <p class="mt-1 text-2xl font-bold text-indigo-700">{data.totals.occupied}</p>
            <p class="mt-0.5 text-xs text-indigo-400">aulas vinculadas</p>
          </div>
          <!-- Livres -->
          <div class="rounded-xl bg-emerald-50 p-4">
            <p class="text-xs font-semibold uppercase tracking-wider text-emerald-500">Livres</p>
            <p class="mt-1 text-2xl font-bold text-emerald-700">{data.totals.available}</p>
            <p class="mt-0.5 text-xs text-emerald-500">podem gerar receita</p>
          </div>
          <!-- Taxa -->
          <div class="rounded-xl p-4 {
            data.totals.occupation_rate === null ? 'bg-gray-50' :
            data.totals.occupation_rate >= 0.8 ? 'bg-emerald-50' :
            data.totals.occupation_rate >= 0.5 ? 'bg-amber-50' : 'bg-red-50'
          }">
            <p class="text-xs font-semibold uppercase tracking-wider {
              data.totals.occupation_rate === null ? 'text-gray-400' :
              data.totals.occupation_rate >= 0.8 ? 'text-emerald-500' :
              data.totals.occupation_rate >= 0.5 ? 'text-amber-500' : 'text-red-400'
            }">Taxa</p>
            <p class="mt-1 text-2xl font-bold {rateColor(data.totals.occupation_rate)}">
              {fmtPct(data.totals.occupation_rate)}
            </p>
            <div class="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-white/60">
              <div
                class="h-full rounded-full transition-all {rateBarColor(data.totals.occupation_rate)}"
                style="width: {data.totals.occupation_rate !== null ? Math.round(data.totals.occupation_rate * 100) : 0}%"
              ></div>
            </div>
          </div>
          <!-- Receita Potencial — em mobile ocupa linha inteira (col-span-2)
               para não ficar órfã na 3ª linha do grid 2×2. Em desktop volta a
               1 coluna no grid de 5. -->
          <div
            class="col-span-2 rounded-xl bg-green-50 p-4 lg:col-span-1"
            title="Estimativa baseada no ticket médio mensal ({BRL.format(data.totals.ticket_average_monthly)}) dos alunos ativos. Considera 4 aulas/mês na frequência semanal média."
          >
            <p class="text-xs font-semibold uppercase tracking-wider text-green-500">Receita Potencial</p>
            {#if data.totals.ticket_average_monthly > 0}
              <p class="mt-1 text-2xl font-bold text-green-700">{BRL.format(data.totals.revenue_potential)}</p>
              <p class="mt-0.5 text-xs text-green-500">
                {BRL.format(data.totals.revenue_per_hour)} por hora livre
              </p>
            {:else}
              <p class="mt-1 text-2xl font-bold text-gray-400">—</p>
              <p class="mt-0.5 text-xs text-gray-400">
                Cadastre alunos com mensalidade para estimar.
              </p>
            {/if}
          </div>
        </div>

        <!-- Por professor (OWNER/ADMIN com múltiplos) — cards em mobile, tabela em desktop -->
        {#if multiTeacher}
          <!-- Mobile: cards empilhados (< sm) -->
          <div class="mt-4 space-y-2 sm:hidden">
            {#each data.teachers as t (t.teacher_id)}
              <div class="rounded-xl bg-gray-50 p-3 ring-1 ring-gray-100">
                <div class="mb-2 flex items-center justify-between gap-3">
                  <span class="truncate text-sm font-semibold text-gray-700">{t.teacher_name}</span>
                  <span class="shrink-0 text-xs font-bold {rateColor(t.occupation_rate)}">
                    {fmtPct(t.occupation_rate)}
                  </span>
                </div>
                <div class="mb-2 h-1.5 w-full overflow-hidden rounded-full bg-white">
                  <div
                    class="h-full rounded-full {rateBarColor(t.occupation_rate)}"
                    style="width: {t.occupation_rate !== null ? Math.round(t.occupation_rate * 100) : 0}%"
                  ></div>
                </div>
                <div class="grid grid-cols-3 gap-2 text-center text-xs">
                  <div>
                    <p class="text-[10px] font-semibold uppercase text-gray-400">Cap</p>
                    <p class="font-bold text-gray-700">{t.capacity_total}</p>
                  </div>
                  <div>
                    <p class="text-[10px] font-semibold uppercase text-indigo-400">Ocup</p>
                    <p class="font-bold text-indigo-600">{t.occupied}</p>
                  </div>
                  <div>
                    <p class="text-[10px] font-semibold uppercase text-emerald-500">Livre</p>
                    <p class="font-bold text-emerald-600">{t.available}</p>
                  </div>
                </div>
              </div>
            {/each}
            <!-- Total mobile -->
            <div class="rounded-xl bg-indigo-50 p-3 ring-1 ring-indigo-100">
              <div class="mb-1 flex items-center justify-between gap-3">
                <span class="text-xs font-bold uppercase tracking-wider text-indigo-600">Total</span>
                <span class="shrink-0 text-xs font-bold {rateColor(data.totals.occupation_rate)}">
                  {fmtPct(data.totals.occupation_rate)}
                </span>
              </div>
              <div class="grid grid-cols-3 gap-2 text-center text-xs">
                <div>
                  <p class="text-[10px] font-semibold uppercase text-gray-500">Cap</p>
                  <p class="font-bold text-gray-700">{data.totals.capacity_total}</p>
                </div>
                <div>
                  <p class="text-[10px] font-semibold uppercase text-indigo-500">Ocup</p>
                  <p class="font-bold text-indigo-700">{data.totals.occupied}</p>
                </div>
                <div>
                  <p class="text-[10px] font-semibold uppercase text-emerald-600">Livre</p>
                  <p class="font-bold text-emerald-700">{data.totals.available}</p>
                </div>
              </div>
            </div>
          </div>

          <!-- Desktop: tabela (sm+) -->
          <div class="mt-4 hidden overflow-x-auto rounded-xl ring-1 ring-gray-100 sm:block">
            <table class="w-full text-sm">
              <thead>
                <tr class="border-b border-gray-100 bg-gray-50 text-xs font-semibold uppercase tracking-wider text-gray-400">
                  <th class="px-4 py-2 text-left">Professor</th>
                  <th class="px-4 py-2 text-right">Capacidade</th>
                  <th class="px-4 py-2 text-right">Ocupados</th>
                  <th class="px-4 py-2 text-right">Livres</th>
                  <th class="px-4 py-2 text-left">Taxa</th>
                </tr>
              </thead>
              <tbody>
                {#each data.teachers as t (t.teacher_id)}
                  <tr class="border-b border-gray-50 last:border-0 hover:bg-gray-50/50">
                    <td class="px-4 py-2.5 font-medium text-gray-700">{t.teacher_name}</td>
                    <td class="px-4 py-2.5 text-right text-gray-600">{t.capacity_total}</td>
                    <td class="px-4 py-2.5 text-right font-medium text-indigo-600">{t.occupied}</td>
                    <td class="px-4 py-2.5 text-right text-emerald-600">{t.available}</td>
                    <td class="px-4 py-2.5">
                      <div class="flex items-center gap-2">
                        <div class="h-1.5 w-16 overflow-hidden rounded-full bg-gray-100">
                          <div
                            class="h-full rounded-full {rateBarColor(t.occupation_rate)}"
                            style="width: {t.occupation_rate !== null ? Math.round(t.occupation_rate * 100) : 0}%"
                          ></div>
                        </div>
                        <span class="w-8 text-right text-xs font-semibold {rateColor(t.occupation_rate)}">
                          {fmtPct(t.occupation_rate)}
                        </span>
                      </div>
                    </td>
                  </tr>
                {/each}
              </tbody>
              <!-- Linha de totais -->
              <tfoot>
                <tr class="bg-gray-50 text-xs font-bold text-gray-600">
                  <td class="px-4 py-2">Total</td>
                  <td class="px-4 py-2 text-right">{data.totals.capacity_total}</td>
                  <td class="px-4 py-2 text-right text-indigo-700">{data.totals.occupied}</td>
                  <td class="px-4 py-2 text-right text-emerald-700">{data.totals.available}</td>
                  <td class="px-4 py-2">
                    <span class="font-bold {rateColor(data.totals.occupation_rate)}">
                      {fmtPct(data.totals.occupation_rate)}
                    </span>
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        {/if}

        <!-- Info de bloqueados (se houver) -->
        {#if data.totals.blocked > 0}
          <p class="mt-3 text-xs text-gray-400">
            {data.totals.blocked} horário{data.totals.blocked !== 1 ? 's' : ''} bloqueado{data.totals.blocked !== 1 ? 's' : ''} (não contabilizado{data.totals.blocked !== 1 ? 's' : ''} na taxa)
          </p>
        {/if}
      {/if}

    </div>
  {/if}
</div>
