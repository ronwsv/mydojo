<script lang="ts">
  import { onMount } from 'svelte';
  import { toast } from '$lib/stores/toast';
  import {
    getCashFlow, listRecurringExpenses, createRecurringExpense, updateRecurringExpense,
    deleteRecurringExpense, launchRecurringExpense, EXPENSE_CATEGORY_LABELS,
    type CashFlowMonth, type RecurringExpense, type ExpenseCategory,
  } from '$lib/api/financial';

  export let canEdit = true;

  const brl = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
  const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  const fmtMonth = (m: string) => `${MESES[Number(m.slice(5, 7)) - 1]}/${m.slice(2, 4)}`;
  let months: CashFlowMonth[] = [];
  // Mês atual vem do backend (today_sp): o último mês que ainda não é futuro.
  $: currentMonth = months.filter(m => !m.is_future).at(-1)?.month ?? '';
  let recurrings: RecurringExpense[] = [];
  let loading = true;
  let error = '';

  async function load() {
    loading = true;
    error = '';
    try {
      const [cf, rec] = await Promise.all([getCashFlow(3, 6), listRecurringExpenses()]);
      months = cf.months;
      recurrings = rec;
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar fluxo de caixa.';
    } finally {
      loading = false;
    }
  }
  onMount(load);

  // ---- Gráfico (SVG simples) ------------------------------------------------
  const W = 720, H = 260, PAD = { l: 56, r: 12, t: 12, b: 28 };
  $: incomeTotal = (m: CashFlowMonth) => m.income_realized + m.income_expected + m.income_overdue;
  $: expenseTotal = (m: CashFlowMonth) => m.expense_realized + m.expense_expected;
  $: yMax = Math.max(1, ...months.map(m => Math.max(incomeTotal(m), expenseTotal(m), m.cumulative_balance)));
  $: yMin = Math.min(0, ...months.map(m => m.cumulative_balance));
  $: y = (v: number) => PAD.t + (H - PAD.t - PAD.b) * (1 - (v - yMin) / (yMax - yMin));
  $: slot = months.length ? (W - PAD.l - PAD.r) / months.length : 0;
  $: line = months.map((m, i) => `${PAD.l + slot * i + slot / 2},${y(m.cumulative_balance)}`).join(' ');
  $: ticks = [...new Set([yMin, 0, yMax])]; // sempre inclui o zero (base das barras)
  const short = (v: number) => (Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(1).replace('.0', '')}k` : String(Math.round(v)));

  function bar(i: number, side: 0 | 1) {
    const bw = slot * 0.32;
    return PAD.l + slot * i + slot / 2 + (side === 0 ? -bw - 1 : 1);
  }

  // ---- Recorrentes ----------------------------------------------------------
  const today = new Date().toLocaleDateString('sv-SE'); // YYYY-MM-DD no fuso local
  let showForm = false;
  let saving = false;
  let form = { description: '', amount: '', category: 'teacher_payment' as ExpenseCategory, day_of_month: 5, start_date: today, end_date: '' };

  async function addRecurring() {
    if (!form.description.trim() || !form.amount) { toast.error('Preencha descrição e valor.'); return; }
    saving = true;
    try {
      await createRecurringExpense({
        description: form.description.trim(),
        amount: Number(form.amount),
        category: form.category,
        day_of_month: Number(form.day_of_month),
        start_date: form.start_date,
        end_date: form.end_date || null,
      });
      form = { ...form, description: '', amount: '', end_date: '' };
      showForm = false;
      toast.success('Despesa recorrente cadastrada.');
      await load();
    } catch (e: any) { toast.error(e?.message ?? 'Erro ao salvar.'); }
    finally { saving = false; }
  }

  async function toggleActive(r: RecurringExpense) {
    try { await updateRecurringExpense(r.id, { is_active: !r.is_active }); await load(); }
    catch (e: any) { toast.error(e?.message ?? 'Erro ao atualizar.'); }
  }

  async function removeRecurring(r: RecurringExpense) {
    if (!confirm(`Excluir a recorrente "${r.description}"? Despesas já lançadas são mantidas.`)) return;
    try { await deleteRecurringExpense(r.id); await load(); }
    catch (e: any) { toast.error(e?.message ?? 'Erro ao excluir.'); }
  }

  async function launch(r: RecurringExpense) {
    try {
      await launchRecurringExpense(r.id);
      toast.success('Lançada em Despesas como "A pagar" neste mês.');
      await load();
    } catch (e: any) { toast.error(e?.message ?? 'Erro ao lançar.'); }
  }

  const inputCls = 'w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none focus:ring-1 focus:ring-blue-400';
  const cell = 'whitespace-nowrap px-3 py-2 text-right text-sm tabular-nums';
</script>

<div class="space-y-6 px-4 py-4 md:px-6">
  {#if loading}
    <div class="flex justify-center py-16"><div class="h-8 w-8 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div></div>
  {:else if error}
    <p class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>
  {:else}
    <!-- Gráfico -->
    <section class="rounded-xl bg-white p-4 shadow-sm ring-1 ring-gray-200">
      <h3 class="mb-1 text-sm font-semibold text-gray-800">Entradas × saídas e saldo acumulado</h3>
      <p class="mb-3 text-xs text-gray-500">Barras listradas e meses sombreados são <strong>previsão</strong>; barras cheias são valores realizados.</p>
      <svg viewBox="0 0 {W} {H}" class="w-full" role="img" aria-label="Gráfico de fluxo de caixa mensal">
        <defs>
          <pattern id="hatch-blue" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill="#dbeafe" /><rect width="3" height="6" fill="#3b82f6" />
          </pattern>
          <pattern id="hatch-orange" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill="#ffedd5" /><rect width="3" height="6" fill="#f97316" />
          </pattern>
          <pattern id="hatch-amber" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill="#fef3c7" /><rect width="3" height="6" fill="#d97706" />
          </pattern>
        </defs>
        {#each ticks as t}
          <line x1={PAD.l} x2={W - PAD.r} y1={y(t)} y2={y(t)} stroke={t === 0 ? '#9ca3af' : '#e5e7eb'} stroke-dasharray={t === 0 ? '' : '3 3'} />
          <text x={PAD.l - 6} y={y(t) + 4} text-anchor="end" font-size="10" fill="#6b7280">{short(t)}</text>
        {/each}
        {#each months as m, i}
          {#if m.is_future}<rect x={PAD.l + slot * i} y={PAD.t} width={slot} height={H - PAD.t - PAD.b} fill="#f3f4f6" opacity="0.7" />{/if}
          <!-- Entradas: realizado (cheio) + previsto + atrasado (listrados) -->
          {@const bw = slot * 0.32}
          {@const r0 = y(0) - y(m.income_realized)}
          {@const e0 = y(0) - y(m.income_expected)}
          {@const o0 = y(0) - y(m.income_overdue)}
          <rect x={bar(i, 0)} y={y(m.income_realized)} width={bw} height={r0} fill="#2563eb" />
          <rect x={bar(i, 0)} y={y(m.income_realized) - e0} width={bw} height={e0} fill="url(#hatch-blue)" stroke="#3b82f6" stroke-dasharray="2 2" />
          <rect x={bar(i, 0)} y={y(m.income_realized) - e0 - o0} width={bw} height={o0} fill="url(#hatch-amber)" stroke="#d97706" stroke-dasharray="2 2" />
          <!-- Saídas -->
          {@const sr = y(0) - y(m.expense_realized)}
          {@const se = y(0) - y(m.expense_expected)}
          <rect x={bar(i, 1)} y={y(m.expense_realized)} width={bw} height={sr} fill="#ea580c" />
          <rect x={bar(i, 1)} y={y(m.expense_realized) - se} width={bw} height={se} fill="url(#hatch-orange)" stroke="#f97316" stroke-dasharray="2 2" />
          <text x={PAD.l + slot * i + slot / 2} y={H - 10} text-anchor="middle" font-size="10" fill={m.month === currentMonth ? '#1d4ed8' : '#6b7280'} font-weight={m.month === currentMonth ? '700' : '400'}>{fmtMonth(m.month)}</text>
        {/each}
        <polyline points={line} fill="none" stroke="#111827" stroke-width="2" />
        {#each months as m, i}
          <circle cx={PAD.l + slot * i + slot / 2} cy={y(m.cumulative_balance)} r="3" fill={m.cumulative_balance < 0 ? '#dc2626' : '#111827'}>
            <title>{fmtMonth(m.month)}: saldo acumulado {brl.format(m.cumulative_balance)}</title>
          </circle>
        {/each}
      </svg>
      <div class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-gray-600">
        <span><i class="mr-1 inline-block h-2.5 w-2.5 rounded-sm bg-blue-600"></i>Entradas realizadas</span>
        <span><i class="mr-1 inline-block h-2.5 w-2.5 rounded-sm border border-dashed border-blue-500 bg-blue-100"></i>Entradas previstas</span>
        <span><i class="mr-1 inline-block h-2.5 w-2.5 rounded-sm border border-dashed border-amber-600 bg-amber-100"></i>Em atraso</span>
        <span><i class="mr-1 inline-block h-2.5 w-2.5 rounded-sm bg-orange-600"></i>Saídas realizadas</span>
        <span><i class="mr-1 inline-block h-2.5 w-2.5 rounded-sm border border-dashed border-orange-500 bg-orange-100"></i>Saídas previstas</span>
        <span><i class="mr-1 inline-block h-0.5 w-4 bg-gray-900 align-middle"></i>Saldo acumulado</span>
      </div>
    </section>

    <!-- Tabela -->
    <section class="overflow-x-auto rounded-xl bg-white shadow-sm ring-1 ring-gray-200">
      <table class="w-full min-w-[760px]">
        <thead>
          <tr class="border-b border-gray-100 bg-gray-50 text-xs font-semibold uppercase tracking-wide text-gray-400">
            <th class="px-3 py-2.5 text-left">Mês</th>
            <th class="px-3 py-2.5 text-right">Entradas realizadas</th>
            <th class="px-3 py-2.5 text-right">Entradas previstas</th>
            <th class="px-3 py-2.5 text-right">Em atraso</th>
            <th class="px-3 py-2.5 text-right">Saídas realizadas</th>
            <th class="px-3 py-2.5 text-right">Saídas previstas</th>
            <th class="px-3 py-2.5 text-right">Saldo do mês</th>
            <th class="px-3 py-2.5 text-right">Saldo acumulado</th>
          </tr>
        </thead>
        <tbody>
          {#each months as m (m.month)}
            <tr class="border-b border-gray-50 {m.is_future ? 'bg-gray-50/70 italic' : ''} {m.month === currentMonth ? 'font-semibold' : ''}">
              <td class="whitespace-nowrap px-3 py-2 text-left text-sm text-gray-700">
                {fmtMonth(m.month)}
                {#if m.month === currentMonth}<span class="ml-1 rounded-full bg-blue-100 px-2 py-0.5 text-[10px] font-medium not-italic text-blue-700">atual</span>
                {:else if m.is_future}<span class="ml-1 rounded-full bg-gray-200 px-2 py-0.5 text-[10px] font-medium not-italic text-gray-600">previsão</span>{/if}
              </td>
              <td class="{cell} text-blue-700">{brl.format(m.income_realized)}</td>
              <td class="{cell} text-blue-500">{brl.format(m.income_expected)}</td>
              <td class="{cell} text-amber-700">{brl.format(m.income_overdue)}</td>
              <td class="{cell} text-orange-700">{brl.format(m.expense_realized)}</td>
              <td class="{cell} text-orange-500">{brl.format(m.expense_expected)}</td>
              <td class="{cell} {m.balance < 0 ? 'text-red-600' : 'text-gray-800'}">{brl.format(m.balance)}</td>
              <td class="{cell} font-semibold {m.cumulative_balance < 0 ? 'text-red-600' : 'text-gray-900'}">{brl.format(m.cumulative_balance)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
      <p class="px-3 py-2 text-xs text-gray-500">
        Regime de caixa. Saldo do mês = entradas (realizadas + previstas + em atraso) − saídas (realizadas + previstas).
        Saldo acumulado conta a partir do primeiro mês exibido. A DRE da Controladoria continua por competência.
      </p>
    </section>

    <!-- Despesas recorrentes -->
    <section class="rounded-xl bg-white p-4 shadow-sm ring-1 ring-gray-200">
      <div class="mb-3 flex items-center justify-between">
        <div>
          <h3 class="text-sm font-semibold text-gray-800">Despesas recorrentes</h3>
          <p class="text-xs text-gray-500">Salários, pró-labore, aluguel… entram na previsão todo mês, sem precisar lançar uma a uma.</p>
        </div>
        {#if canEdit}
          <button on:click={() => (showForm = !showForm)}
            class="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700">
            {showForm ? 'Cancelar' : '+ Nova recorrente'}
          </button>
        {/if}
      </div>

      {#if showForm}
        <form on:submit|preventDefault={addRecurring} class="mb-4 grid grid-cols-2 gap-3 rounded-lg bg-gray-50 p-3 md:grid-cols-3">
          <label class="col-span-2 text-xs font-semibold text-gray-600 md:col-span-3">Descrição *
            <input class={inputCls} bind:value={form.description} placeholder="Ex: Salário prof. Ana" required />
          </label>
          <label class="text-xs font-semibold text-gray-600">Valor (R$) *
            <input class={inputCls} type="number" min="0.01" step="0.01" bind:value={form.amount} required />
          </label>
          <label class="text-xs font-semibold text-gray-600">Dia do mês *
            <input class={inputCls} type="number" min="1" max="31" bind:value={form.day_of_month} required />
          </label>
          <label class="col-span-2 text-xs font-semibold text-gray-600 md:col-span-1">Categoria
            <select class={inputCls} bind:value={form.category}>
              {#each Object.entries(EXPENSE_CATEGORY_LABELS) as [v, l]}<option value={v}>{l}</option>{/each}
            </select>
          </label>
          <label class="text-xs font-semibold text-gray-600">Início *
            <input class={inputCls} type="date" bind:value={form.start_date} required />
          </label>
          <label class="text-xs font-semibold text-gray-600">Fim (opcional)
            <input class={inputCls} type="date" bind:value={form.end_date} />
          </label>
          <div class="flex items-end">
            <button type="submit" disabled={saving}
              class="w-full rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60">Salvar</button>
          </div>
        </form>
      {/if}

      {#if recurrings.length === 0}
        <p class="py-4 text-center text-sm text-gray-400">Nenhuma despesa recorrente cadastrada.</p>
      {:else}
        <ul class="divide-y divide-gray-100">
          {#each recurrings as r (r.id)}
            <li class="flex flex-wrap items-center justify-between gap-2 py-2.5 {r.is_active ? '' : 'opacity-50'}">
              <div class="min-w-0">
                <p class="truncate text-sm font-medium text-gray-800">{r.description}</p>
                <p class="text-xs text-gray-500">
                  {EXPENSE_CATEGORY_LABELS[r.category] ?? r.category} · todo dia {r.day_of_month} · desde {r.start_date.split('-').reverse().join('/')}
                  {#if r.end_date} até {r.end_date.split('-').reverse().join('/')}{/if}
                  {#if !r.is_active} · pausada{/if}
                </p>
              </div>
              <div class="flex items-center gap-2">
                <span class="text-sm font-semibold text-orange-700">{brl.format(r.amount)}</span>
                {#if canEdit}
                  <button on:click={() => launch(r)} title="Cria a despesa deste mês em Despesas, como 'A pagar'"
                    class="rounded px-2 py-1 text-xs font-semibold text-blue-700 hover:bg-blue-50">Lançar este mês</button>
                  <button on:click={() => toggleActive(r)} class="rounded px-2 py-1 text-xs text-gray-500 hover:bg-gray-100">
                    {r.is_active ? 'Pausar' : 'Retomar'}
                  </button>
                  <button on:click={() => removeRecurring(r)} class="rounded px-2 py-1 text-xs text-red-600 hover:bg-red-50">Excluir</button>
                {/if}
              </div>
            </li>
          {/each}
        </ul>
      {/if}
    </section>
  {/if}
</div>
