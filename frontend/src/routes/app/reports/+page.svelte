<script lang="ts">
  import { currentUser } from '$lib/stores/auth';
  import {
    downloadFinancialReport,
    downloadStudentsReport,
    downloadAttendanceReport,
  } from '$lib/api/reports';
  import {
    createExpense, deleteExpense, getFinancialReport,
    EXPENSE_CATEGORY_LABELS,
    type ExpenseCreate, type FinancialReport, type ExpenseCategory,
  } from '$lib/api/financial';

  // ---------------------------------------------------------------------------
  // Estado — Relatório financeiro
  // ---------------------------------------------------------------------------

  const now = new Date();
  let finYear  = now.getFullYear();
  let finMonth = now.getMonth() + 1;
  let finFormat: 'pdf' | 'csv' = 'pdf';
  let finLoading = false;
  let finError = '';

  // ---------------------------------------------------------------------------
  // Estado — Lista de alunos
  // ---------------------------------------------------------------------------

  let studLoading = false;
  let studError = '';

  // ---------------------------------------------------------------------------
  // Estado — Frequência
  // ---------------------------------------------------------------------------

  function toISO(d: Date) {
    return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
  }
  const firstOfMonth = new Date(now.getFullYear(), now.getMonth(), 1);
  let attStart  = toISO(firstOfMonth);
  let attEnd    = toISO(now);
  let attFormat: 'pdf' | 'csv' = 'pdf';
  let attLoading = false;
  let attError = '';

  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  // ---------------------------------------------------------------------------
  // Handlers
  // ---------------------------------------------------------------------------

  async function handleFinancial() {
    finLoading = true;
    finError = '';
    try {
      await downloadFinancialReport(finYear, finMonth, finFormat);
    } catch (e: any) {
      finError = e?.message ?? 'Erro ao gerar relatório.';
    } finally {
      finLoading = false;
    }
  }

  async function handleStudents() {
    studLoading = true;
    studError = '';
    try {
      await downloadStudentsReport();
    } catch (e: any) {
      studError = e?.message ?? 'Erro ao exportar alunos.';
    } finally {
      studLoading = false;
    }
  }

  async function handleAttendance() {
    attLoading = true;
    attError = '';
    try {
      await downloadAttendanceReport(attStart, attEnd, attFormat);
    } catch (e: any) {
      attError = e?.message ?? 'Erro ao gerar relatório.';
    } finally {
      attLoading = false;
    }
  }

  const PT_MONTHS = ['Janeiro','Fevereiro','Março','Abril','Maio','Junho',
                     'Julho','Agosto','Setembro','Outubro','Novembro','Dezembro'];

  // ---------------------------------------------------------------------------
  // Estado — Entradas e Saídas
  // ---------------------------------------------------------------------------

  let ioStart = toISO(new Date(now.getFullYear(), now.getMonth(), 1));
  let ioEnd   = toISO(now);
  let ioStatus = '';
  let ioLoading = false;
  let ioError = '';
  let ioReport: FinancialReport | null = null;
  let ioIncomeOpen = true;
  let ioExpenseOpen = true;

  // Despesas
  let showExpenseModal = false;
  let expenseError = '';
  let expenseSaving = false;
  const EMPTY_EXPENSE = (): ExpenseCreate => ({
    description: '',
    amount: 0,
    category: 'other' as ExpenseCategory,
    expense_date: ioEnd,
  });
  let expenseForm = EMPTY_EXPENSE();

  const brlFmt = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', minimumFractionDigits: 2 });
  function fmtBrl(v: number) { return brlFmt.format(v); }

  async function loadReport() {
    if (ioStart > ioEnd) {
      ioError = 'A data inicial não pode ser maior que a data final.';
      return;
    }
    ioLoading = true;
    ioError = '';
    ioReport = null;
    try {
      ioReport = await getFinancialReport(ioStart, ioEnd, ioStatus || undefined);
    } catch (e: any) {
      ioError = e?.message ?? 'Erro ao carregar relatório.';
    } finally {
      ioLoading = false;
    }
  }

  async function handleCreateExpense() {
    if (!expenseForm.description.trim() || !expenseForm.amount) {
      expenseError = 'Preencha descrição e valor.'; return;
    }
    expenseSaving = true;
    expenseError = '';
    try {
      await createExpense({ ...expenseForm, amount: Number(expenseForm.amount) });
      showExpenseModal = false;
      expenseForm = EMPTY_EXPENSE();
      if (ioReport) await loadReport();
    } catch (e: any) {
      expenseError = e?.message ?? 'Erro ao salvar despesa.';
    } finally {
      expenseSaving = false;
    }
  }

  async function handleDeleteExpense(id: number) {
    if (!confirm('Excluir esta despesa?')) return;
    try {
      await deleteExpense(id);
      if (ioReport) await loadReport();
    } catch (e: any) {
      ioError = e?.message ?? 'Erro ao excluir despesa.';
    }
  }
</script>

<svelte:head><title>Relatórios — Bazarof</title></svelte:head>

<div class="mx-auto max-w-2xl space-y-6">

  <div>
    <h1 class="text-lg font-bold text-gray-900">Relatórios</h1>
    <p class="text-sm text-gray-500">Exporte dados para PDF ou CSV</p>
  </div>

  <!-- ========== Entradas e Saídas ========== -->
  {#if isOwnerOrAdmin}
    <div class="rounded-2xl bg-white p-6 shadow-sm">
      <div class="mb-4 flex items-center justify-between gap-3">
        <div class="flex items-center gap-3">
          <span class="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-50">
            <svg class="h-5 w-5 text-emerald-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"/>
            </svg>
          </span>
          <div>
            <h2 class="text-sm font-semibold text-gray-800">Entradas e Saídas</h2>
            <p class="text-xs text-gray-400">Receitas x Despesas no período</p>
          </div>
        </div>
        <button
          on:click={() => { showExpenseModal = true; expenseError = ''; expenseForm = EMPTY_EXPENSE(); }}
          class="flex items-center gap-1.5 rounded-lg bg-red-50 px-3 py-1.5 text-xs font-semibold text-red-600 hover:bg-red-100 transition"
        >
          + Nova despesa
        </button>
      </div>

      <!-- Filtros -->
      <div class="mb-4 grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div>
          <label for="io-start" class="mb-1 block text-xs font-semibold text-gray-600">Data inicial</label>
          <input id="io-start" type="date" bind:value={ioStart}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"/>
        </div>
        <div>
          <label for="io-end" class="mb-1 block text-xs font-semibold text-gray-600">Data final</label>
          <input id="io-end" type="date" bind:value={ioEnd}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"/>
        </div>
        <div>
          <label for="io-status" class="mb-1 block text-xs font-semibold text-gray-600">Situação das receitas</label>
          <select id="io-status" bind:value={ioStatus}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:outline-none">
            <option value="">Todas</option>
            <option value="paid">Pagas</option>
            <option value="pending">Pendentes</option>
            <option value="overdue">Vencidas</option>
          </select>
        </div>
      </div>

      <button
        on:click={loadReport}
        disabled={ioLoading}
        class="mb-5 flex items-center gap-2 rounded-lg bg-emerald-600 px-5 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60 transition"
      >
        {#if ioLoading}
          <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
        {:else}
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/>
          </svg>
        {/if}
        Pesquisar
      </button>

      {#if ioError}
        <div class="mb-4 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{ioError}</div>
      {/if}

      {#if ioReport}
        <!-- Receitas Detalhadas -->
        <div class="mb-3 rounded-xl border border-gray-100">
          <button
            on:click={() => ioIncomeOpen = !ioIncomeOpen}
            class="flex w-full items-center justify-between px-4 py-3 text-sm font-semibold text-emerald-700 hover:bg-gray-50 transition rounded-xl"
          >
            <span>Receitas Detalhadas ({ioReport.income.length})</span>
            <svg class="h-4 w-4 transition-transform {ioIncomeOpen ? 'rotate-180' : ''}" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
            </svg>
          </button>
          {#if ioIncomeOpen && ioReport.income.length > 0}
            <div class="border-t border-gray-100 overflow-x-auto">
              <table class="w-full min-w-[640px] text-xs">
                <thead>
                  <tr class="border-b border-gray-50 bg-gray-50 text-left text-gray-400">
                    <th class="px-4 py-2 font-semibold">Aluno</th>
                    <th class="px-4 py-2 font-semibold">Referência</th>
                    <th class="px-4 py-2 font-semibold">Status</th>
                    <th class="px-4 py-2 font-semibold text-right">Valor</th>
                    <th class="px-4 py-2 font-semibold text-right">Recebido</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-gray-50">
                  {#each ioReport.income as item}
                    <tr class="hover:bg-gray-50">
                      <td class="px-4 py-2 font-medium text-gray-800">{item.student_name}</td>
                      <td class="px-4 py-2 text-gray-500">{item.reference_month ?? '—'}</td>
                      <td class="px-4 py-2">
                        <span class="rounded-full px-2 py-0.5 text-[10px] font-semibold
                          {item.status === 'paid' ? 'bg-emerald-100 text-emerald-700' :
                           item.status === 'overdue' ? 'bg-red-100 text-red-700' :
                           'bg-amber-100 text-amber-700'}">
                          {item.status === 'paid' ? 'Pago' : item.status === 'overdue' ? 'Vencido' : 'Pendente'}
                        </span>
                      </td>
                      <td class="px-4 py-2 text-right text-gray-600">{fmtBrl(item.amount)}</td>
                      <td class="px-4 py-2 text-right font-medium text-emerald-700">
                        {item.paid_amount != null ? fmtBrl(item.paid_amount) : '—'}
                      </td>
                    </tr>
                  {/each}
                </tbody>
              </table>
            </div>
          {:else if ioIncomeOpen}
            <p class="px-4 py-3 text-xs text-gray-400">Nenhuma receita no período.</p>
          {/if}
        </div>

        <!-- Despesas Detalhadas -->
        <div class="mb-5 rounded-xl border border-gray-100">
          <button
            on:click={() => ioExpenseOpen = !ioExpenseOpen}
            class="flex w-full items-center justify-between px-4 py-3 text-sm font-semibold text-red-600 hover:bg-gray-50 transition rounded-xl"
          >
            <span>Despesas Detalhadas ({ioReport.expenses.length})</span>
            <svg class="h-4 w-4 transition-transform {ioExpenseOpen ? 'rotate-180' : ''}" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
            </svg>
          </button>
          {#if ioExpenseOpen && ioReport.expenses.length > 0}
            <div class="border-t border-gray-100 overflow-x-auto">
              <table class="w-full min-w-[640px] text-xs">
                <thead>
                  <tr class="border-b border-gray-50 bg-gray-50 text-left text-gray-400">
                    <th class="px-4 py-2 font-semibold">Descrição</th>
                    <th class="px-4 py-2 font-semibold">Categoria</th>
                    <th class="px-4 py-2 font-semibold">Data</th>
                    <th class="px-4 py-2 font-semibold text-right">Valor</th>
                    <th class="px-4 py-2"></th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-gray-50">
                  {#each ioReport.expenses as exp}
                    <tr class="hover:bg-gray-50">
                      <td class="px-4 py-2 font-medium text-gray-800">{exp.description}</td>
                      <td class="px-4 py-2 text-gray-500">{EXPENSE_CATEGORY_LABELS[exp.category]}</td>
                      <td class="px-4 py-2 text-gray-500">{new Date(exp.expense_date + 'T00:00:00').toLocaleDateString('pt-BR')}</td>
                      <td class="px-4 py-2 text-right font-medium text-red-600">{fmtBrl(exp.amount)}</td>
                      <td class="px-4 py-2 text-right">
                        <button
                          on:click={() => handleDeleteExpense(exp.id)}
                          class="text-gray-300 hover:text-red-500 transition"
                          title="Excluir"
                        >
                          <svg class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
                          </svg>
                        </button>
                      </td>
                    </tr>
                  {/each}
                </tbody>
              </table>
            </div>
          {:else if ioExpenseOpen}
            <p class="px-4 py-3 text-xs text-gray-400">Nenhuma despesa no período.</p>
          {/if}
        </div>

        <!-- Resumo Financeiro -->
        <div class="rounded-xl border border-gray-100 overflow-hidden">
          <div class="bg-gray-50 px-4 py-2.5">
            <p class="text-xs font-bold uppercase tracking-wider text-gray-500">Resumo Financeiro</p>
          </div>
          <table class="w-full text-sm">
            <tbody>
              <tr class="border-b border-gray-50">
                <td class="px-4 py-3 text-gray-600">Total de Receitas</td>
                <td class="px-4 py-3 text-right font-semibold text-emerald-600">{fmtBrl(ioReport.summary.total_income)}</td>
              </tr>
              <tr class="border-b border-gray-50">
                <td class="px-4 py-3 text-gray-600">Total de Despesas</td>
                <td class="px-4 py-3 text-right font-semibold text-red-600">{fmtBrl(ioReport.summary.total_expenses)}</td>
              </tr>
              <tr class="bg-gray-50">
                <td class="px-4 py-3 font-bold text-gray-800">Saldo / Lucro</td>
                <td class="px-4 py-3 text-right text-lg font-bold
                           {ioReport.summary.balance >= 0 ? 'text-emerald-600' : 'text-red-600'}">
                  {fmtBrl(ioReport.summary.balance)}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      {/if}
    </div>
  {/if}

  <!-- ========== Financeiro (OWNER/ADMIN) ========== -->
  {#if isOwnerOrAdmin}
    <div class="rounded-2xl bg-white p-6 shadow-sm">
      <div class="mb-4 flex items-center gap-3">
        <span class="flex h-9 w-9 items-center justify-center rounded-xl bg-green-50">
          <svg class="h-5 w-5 text-green-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
          </svg>
        </span>
        <div>
          <h2 class="text-sm font-semibold text-gray-800">Relatório financeiro mensal</h2>
          <p class="text-xs text-gray-400">Receitas, pendências e inadimplências do mês</p>
        </div>
      </div>

      {#if finError}
        <div class="mb-4 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{finError}</div>
      {/if}

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div>
          <label for="fin-year" class="mb-1 block text-xs font-semibold text-gray-600">Ano</label>
          <input id="fin-year" type="number" bind:value={finYear} min="2020" max="2100"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>
        <div>
          <label for="fin-month" class="mb-1 block text-xs font-semibold text-gray-600">Mês</label>
          <select id="fin-month" bind:value={finMonth}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
            {#each PT_MONTHS as month, i}
              <option value={i + 1}>{month}</option>
            {/each}
          </select>
        </div>
        <div>
          <label for="fin-format" class="mb-1 block text-xs font-semibold text-gray-600">Formato</label>
          <select id="fin-format" bind:value={finFormat}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
            <option value="pdf">PDF</option>
            <option value="csv">CSV</option>
          </select>
        </div>
      </div>

      <button
        on:click={handleFinancial}
        disabled={finLoading}
        class="mt-4 flex items-center gap-2 rounded-lg bg-green-600 px-5 py-2 text-sm font-semibold text-white hover:bg-green-700 disabled:opacity-60 transition"
      >
        {#if finLoading}
          <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
        {:else}
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"/>
          </svg>
        {/if}
        Baixar relatório
      </button>
    </div>
  {/if}

  <!-- ========== Lista de alunos (OWNER/ADMIN) ========== -->
  {#if isOwnerOrAdmin}
    <div class="rounded-2xl bg-white p-6 shadow-sm">
      <div class="mb-4 flex items-center gap-3">
        <span class="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-50">
          <svg class="h-5 w-5 text-blue-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z"/>
          </svg>
        </span>
        <div>
          <h2 class="text-sm font-semibold text-gray-800">Lista completa de alunos</h2>
          <p class="text-xs text-gray-400">Nome, contato, nível, plano e status · exporta CSV</p>
        </div>
      </div>

      {#if studError}
        <div class="mb-4 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{studError}</div>
      {/if}

      <button
        on:click={handleStudents}
        disabled={studLoading}
        class="flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition"
      >
        {#if studLoading}
          <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
        {:else}
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"/>
          </svg>
        {/if}
        Exportar CSV
      </button>
    </div>
  {/if}

  <!-- ========== Frequência (todos os roles) ========== -->
  <div class="rounded-2xl bg-white p-6 shadow-sm">
    <div class="mb-4 flex items-center gap-3">
      <span class="flex h-9 w-9 items-center justify-center rounded-xl bg-purple-50">
        <svg class="h-5 w-5 text-purple-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"/>
        </svg>
      </span>
      <div>
        <h2 class="text-sm font-semibold text-gray-800">Relatório de frequência</h2>
        <p class="text-xs text-gray-400">
          Aulas realizadas, canceladas e faltas no período
          {#if !isOwnerOrAdmin}· filtrado pelas suas aulas{/if}
        </p>
      </div>
    </div>

    {#if attError}
      <div class="mb-4 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{attError}</div>
    {/if}

    <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
      <div>
        <label for="att-start" class="mb-1 block text-xs font-semibold text-gray-600">Data inicial</label>
        <input id="att-start" type="date" bind:value={attStart}
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
      </div>
      <div>
        <label for="att-end" class="mb-1 block text-xs font-semibold text-gray-600">Data final</label>
        <input id="att-end" type="date" bind:value={attEnd}
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
      </div>
      <div>
        <label for="att-format" class="mb-1 block text-xs font-semibold text-gray-600">Formato</label>
        <select id="att-format" bind:value={attFormat}
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
          <option value="pdf">PDF</option>
          <option value="csv">CSV</option>
        </select>
      </div>
    </div>

    <button
      on:click={handleAttendance}
      disabled={attLoading}
      class="mt-4 flex items-center gap-2 rounded-lg bg-purple-600 px-5 py-2 text-sm font-semibold text-white hover:bg-purple-700 disabled:opacity-60 transition"
    >
      {#if attLoading}
        <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
      {:else}
        <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"/>
        </svg>
      {/if}
      Baixar relatório
    </button>
  </div>

</div>

<!-- Modal: Nova Despesa -->
{#if showExpenseModal}
  <div
    class="fixed inset-0 z-40 flex items-center justify-center bg-black/40 px-4"
    on:click|self={() => showExpenseModal = false}
    role="dialog" aria-modal="true"
  >
    <div class="w-full max-w-md rounded-2xl bg-white shadow-xl">
      <div class="flex items-center justify-between border-b border-gray-100 px-6 py-4">
        <h2 class="text-base font-semibold text-gray-900">Nova despesa</h2>
        <button on:click={() => showExpenseModal = false} class="rounded p-1 text-gray-400 hover:bg-gray-100">
          <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
          </svg>
        </button>
      </div>
      <form on:submit|preventDefault={handleCreateExpense} class="space-y-4 px-6 py-5">
        {#if expenseError}
          <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{expenseError}</div>
        {/if}
        <div>
          <label for="exp-description" class="block text-sm font-medium text-gray-700">Descrição <span class="text-red-500">*</span></label>
          <input id="exp-description" bind:value={expenseForm.description} type="text" required
            class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label for="exp-amount" class="block text-sm font-medium text-gray-700">Valor (R$) <span class="text-red-500">*</span></label>
            <input id="exp-amount" bind:value={expenseForm.amount} type="number" step="0.01" min="0.01" required
              class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
          <div>
            <label for="exp-date" class="block text-sm font-medium text-gray-700">Data <span class="text-red-500">*</span></label>
            <input id="exp-date" bind:value={expenseForm.expense_date} type="date" required
              class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
        </div>
        <div>
          <label for="exp-category" class="block text-sm font-medium text-gray-700">Categoria</label>
          <select id="exp-category" bind:value={expenseForm.category}
            class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
            {#each Object.entries(EXPENSE_CATEGORY_LABELS) as [val, label]}
              <option value={val}>{label}</option>
            {/each}
          </select>
        </div>
        <div>
          <label for="exp-notes" class="block text-sm font-medium text-gray-700">Observações</label>
          <textarea id="exp-notes" bind:value={expenseForm.notes} rows="2"
            class="mt-1 w-full resize-none rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"/>
        </div>
        <div class="flex justify-end gap-2 pt-2">
          <button type="button" on:click={() => showExpenseModal = false}
            class="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-50">
            Cancelar
          </button>
          <button type="submit" disabled={expenseSaving}
            class="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-60">
            {expenseSaving ? 'Salvando...' : 'Salvar despesa'}
          </button>
        </div>
      </form>
    </div>
  </div>
{/if}
