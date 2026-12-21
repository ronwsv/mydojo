<script lang="ts">
  import { onMount } from 'svelte';
  import { page as pageStore } from '$app/stores';
  import { goto } from '$app/navigation';
  import { currentUser } from '$lib/stores/auth';
  import { toast } from '$lib/stores/toast';
  import {
    listInvoices, getFinancialStats, getDefaulters,
    markPaid, cancelInvoice, retryAsaasCancel, syncOverdue, sendToAsaas, syncInvoiceWithAsaas,
    sendPendingToAsaas,
    listExpenses, deleteExpense, payExpense,
    STATUS_LABELS, STATUS_COLORS,
    type InvoiceList, type FinancialStats, type DefaulterItem, type InvoiceStatus,
    type ExpenseRead, type SendPendingResult,
  } from '$lib/api/financial';
  import { listStudents, TERMINATION_REASON_LABELS, type StudentList, type TerminationReason } from '$lib/api/students';
  import { sendInvoiceWhatsApp, sendInvoiceReminderWhatsApp, getWhatsAppAvailability } from '$lib/api/notifications';
  import InvoiceModal from '$lib/components/financial/InvoiceModal.svelte';
  import EnrollModal from '$lib/components/financial/EnrollModal.svelte';
  import GenerateMonthlyModal from '$lib/components/financial/GenerateMonthlyModal.svelte';
  import ExpenseModal from '$lib/components/financial/ExpenseModal.svelte';
  import CashFlowTab from '$lib/components/financial/CashFlowTab.svelte';
  import IncomeModal from '$lib/components/financial/IncomeModal.svelte';
  import RowActionsMenu from '$lib/components/shared/RowActionsMenu.svelte';
  import Paginator from '$lib/components/shared/Paginator.svelte';

  // ---------------------------------------------------------------------------
  // Estado principal
  // ---------------------------------------------------------------------------

  type Tab = 'invoices' | 'defaulters' | 'expenses' | 'cashflow';
  let activeTab: Tab = 'invoices';

  let invoices: InvoiceList[] = [];
  let totalInvoices = 0;
  let invoicesSkip = 0;
  let invoicesLimit = 50;
  let stats: FinancialStats | null = null;
  let defaulters: DefaulterItem[] = [];
  let totalDefaulters = 0;
  let defaultersSkip = 0;
  let defaultersLimit = 50;
  let students: StudentList[] = [];

  let loading = true;
  let loadingDefaulters = false;
  let defaultersError = '';
  let error = '';

  const today = new Date();
  const todayISO = () => today.toISOString().slice(0, 10);
  let selectedMonth = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}`;

  let statusFilter: InvoiceStatus | '' = '';

  // Filtro por aluno vindo da URL (?student_id=N) — usado pelo "Ver
  // mensalidades" da tela de Alunos. Com ele ativo a lista mostra as cobranças
  // do aluno em TODOS os meses (o seletor de mês não se aplica à lista).
  let studentFilterId: number | null = null;
  let mounted = false;
  $: syncStudentFilter($pageStore.url.searchParams.get('student_id'));

  function syncStudentFilter(raw: string | null) {
    const n = Number(raw);
    const id = raw && Number.isInteger(n) && n > 0 ? n : null;
    if (id === studentFilterId) return;
    studentFilterId = id;
    invoicesSkip = 0;
    if (id !== null) activeTab = 'invoices';
    if (mounted) loadInvoices();
  }

  // Busca por nome do aluno (backend ignora acentos/maiúsculas). Com termo,
  // a lista cobre todos os meses, igual ao filtro por aluno.
  let invoiceSearch = '';
  let invoiceOrder: 'due_date' | 'student' = 'due_date';
  let searchTimer: ReturnType<typeof setTimeout> | undefined;
  function onInvoiceSearch() {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => { invoicesSkip = 0; loadInvoices(); }, 300);
  }
  function toggleInvoiceOrder() {
    invoiceOrder = invoiceOrder === 'student' ? 'due_date' : 'student';
    invoicesSkip = 0;
    loadInvoices();
  }
  $: searching = invoiceSearch.trim() !== '';

  $: studentFilterName = studentFilterId === null
    ? ''
    : (students.find(s => s.id === studentFilterId)?.full_name
        ?? invoices.find(i => i.student_id === studentFilterId)?.student_name
        ?? 'aluno selecionado');

  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  // Paginação server-side: filtro de status agora dispara reload no servidor.
  // Mantém os dois aliases (filteredInvoices, paginatedInvoices) pra preservar
  // a árvore de templates abaixo sem refactor — ambos apontam para `invoices`.
  $: filteredInvoices = invoices;
  $: paginatedInvoices = invoices;

  function setStatusFilter(val: string) {
    statusFilter = val as (InvoiceStatus | '');
    invoicesSkip = 0;
    loadInvoices();
  }

  // ---------------------------------------------------------------------------
  // Modais
  // ---------------------------------------------------------------------------

  let showInvoiceModal = false;
  let showGenModal = false;
  let showExpenseModal = false;
  let showIncomeModal = false;
  let editingExpense: ExpenseRead | null = null;

  // Despesas
  let expenses: ExpenseRead[] = [];
  let loadingExpenses = false;

  const CATEGORY_LABELS: Record<string, string> = {
    rent:      'Aluguel',
    utilities: 'Água · Luz · Internet',
    salary:    'Salários / Honorários',
    pro_labore: 'Pró-labore',
    teacher_payment: 'Pagamento de professores',
    material:  'Material Didático',
    marketing: 'Marketing / Publicidade',
    tax:       'Impostos / Taxas',
    other:     'Outros',
  };
  let enrollInvoice: InvoiceList | null = null;
  let payTarget: InvoiceList | null = null;
  let payAmount = '';
  let paying = false;
  let cancelTarget: InvoiceList | null = null;
  let cancelling = false;
  let notifying: Set<number> = new Set();
  let sendingToAsaas: Set<number> = new Set();

  // "Enviar pendentes ao Asaas" — botão de lote no header. Usa o mês visível
  // (selectedMonth) pra escopar. Bloqueia clique repetido.
  let sendingPending = false;
  // Modal só aparece quando há detalhes a mostrar (falhas ou sucesso > 0).
  let sendPendingResult: SendPendingResult | null = null;

  // FAB mobile — bottom sheet com as 5 ações do cabeçalho. Em desktop os
  // botões inline cobrem essas mesmas funções (esta variável fica inerte).
  let fabOpen = false;

  // ---------------------------------------------------------------------------
  // Carga de dados
  // ---------------------------------------------------------------------------

  // WhatsApp da plataforma desligado → esconde os botões de envio por WhatsApp.
  let whatsappAvailable = true;

  onMount(async () => {
    mounted = true;
    getWhatsAppAvailability().then((ok) => (whatsappAvailable = ok));
    await Promise.all([loadInvoices(), loadStats(), loadStudentList()]);
  });

  async function loadInvoices() {
    loading = true; error = '';
    try {
      // statusFilter === '' significa "aba Mensalidades" (default): backend
      // exclui canceladas pra paginação/contagem refletirem só o que tem
      // ação ou registro contábil legítimo. Cancelado fica reservado pra
      // pílula "Cancelado" (statusFilter === 'cancelled').
      const page = await listInvoices({
        student_id: studentFilterId ?? undefined,
        reference_month: studentFilterId === null && !invoiceSearch.trim() ? selectedMonth : undefined,
        search: invoiceSearch,
        order: invoiceOrder,
        status: statusFilter || undefined,
        exclude_status: statusFilter === '' ? 'cancelled' : undefined,
        skip: invoicesSkip,
        limit: invoicesLimit,
      });
      invoices = page.items;
      totalInvoices = page.total;
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar cobranças.';
    } finally { loading = false; }
  }

  async function loadStats() {
    try { stats = await getFinancialStats(selectedMonth); } catch { /* não crítico */ }
  }

  async function loadStudentList() {
    try { students = (await listStudents({ limit: 200 })).items; } catch { /* ignora */ }
  }

  async function loadDefaulters() {
    loadingDefaulters = true; defaultersError = '';
    try {
      const page = await getDefaulters({ skip: defaultersSkip, limit: defaultersLimit });
      defaulters = page.items;
      totalDefaulters = page.total;
    } catch (e: any) { defaultersError = e?.message ?? 'Erro ao carregar inadimplentes.'; }
    finally { loadingDefaulters = false; }
  }

  async function loadExpenses() {
    loadingExpenses = true;
    try {
      const [y, m] = selectedMonth.split('-');
      const start = `${y}-${m}-01`;
      const lastDay = new Date(Number(y), Number(m), 0).getDate();
      const end = `${y}-${m}-${String(lastDay).padStart(2, '0')}`;
      expenses = await listExpenses({ start_date: start, end_date: end });
    } catch { expenses = []; }
    finally { loadingExpenses = false; }
  }

  async function onMonthChange() {
    invoicesSkip = 0;
    await Promise.all([loadInvoices(), loadStats()]);
    if (activeTab === 'expenses') await loadExpenses();
  }

  function onTabChange(tab: string) {
    activeTab = tab as Tab;
    if (tab === 'defaulters') loadDefaulters();
    if (tab === 'expenses') loadExpenses();
  }

  async function handlePayExpense(exp: ExpenseRead) {
    try {
      const saved = await payExpense(exp.id);
      expenses = expenses.map(x => x.id === saved.id ? saved : x);
      toast.success('Despesa marcada como paga.');
    } catch (e: any) { toast.error(e?.message ?? 'Erro ao marcar como paga.'); }
  }

  async function handleDeleteExpense(exp: ExpenseRead) {
    if (!confirm(`Excluir despesa "${exp.description}"?`)) return;
    try {
      await deleteExpense(exp.id);
      expenses = expenses.filter(e => e.id !== exp.id);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao excluir despesa.');
    }
  }

  function handleExpenseSaved(e: CustomEvent<ExpenseRead>) {
    const saved = e.detail;
    const idx = expenses.findIndex(x => x.id === saved.id);
    if (idx >= 0) expenses = expenses.map(x => x.id === saved.id ? saved : x);
    else expenses = [saved, ...expenses];
    showExpenseModal = false;
    editingExpense = null;
  }

  // ---------------------------------------------------------------------------
  // Ações em faturas
  // ---------------------------------------------------------------------------

  function openPay(inv: InvoiceList) { payTarget = inv; payAmount = String(inv.amount); paying = false; }

  async function handlePay() {
    if (!payTarget) return;
    paying = true;
    try {
      const updated = await markPaid(payTarget.id, Number(payAmount) || undefined);
      invoices = invoices.map(i => i.id === updated.id ? updated : i);
      await loadStats();
      payTarget = null;
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao marcar como pago.');
    } finally { paying = false; }
  }

  let cancelReason: TerminationReason = 'aluno_desistiu';
  let cancelText = '';

  async function handleCancel() {
    if (!cancelTarget) return;
    if (cancelReason === 'outro' && !cancelText.trim()) return;
    cancelling = true;
    try {
      const updated = await cancelInvoice(cancelTarget.id, {
        reason_category: cancelReason,
        reason_text: cancelText.trim() || null,
      });
      invoices = invoices.map(i => i.id === updated.id ? updated : i);
      await loadStats();
      cancelTarget = null;
      cancelText = '';
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao cancelar fatura.');
    } finally { cancelling = false; }
  }

  async function handleSendToAsaas(inv: InvoiceList) {
    sendingToAsaas = new Set([...sendingToAsaas, inv.id]);
    try {
      const updated = await sendToAsaas(inv.id);
      invoices = invoices.map(i => i.id === updated.id ? { ...i, asaas_invoice_url: updated.asaas_invoice_url } : i);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao enviar cobrança ao Asaas.');
    } finally {
      sendingToAsaas = new Set([...sendingToAsaas].filter(id => id !== inv.id));
    }
  }

  // Forçar sync com Asaas — pega o status real e atualiza se houver mudança.
  // Útil quando o webhook não chegou e o aluno já pagou. Usa a mesma state
  // machine do webhook, então não dá pra "fraudar" um PAID arbitrário.
  let syncingAsaas = new Set<number>();
  async function handleSyncWithAsaas(inv: InvoiceList) {
    syncingAsaas = new Set([...syncingAsaas, inv.id]);
    try {
      const updated = await syncInvoiceWithAsaas(inv.id);
      invoices = invoices.map(i => i.id === updated.id ? updated : i);
      if (updated.status !== inv.status) {
        // Stats em paralelo com o toast — usuário não fica esperando.
        loadStats();
        toast.success(`Status atualizado: ${STATUS_LABELS[inv.status]} → ${STATUS_LABELS[updated.status]}`);
      } else {
        toast.info('Sem mudança — Asaas reportou o mesmo status.');
      }
    } catch (e: any) {
      toast.error(e?.message ?? 'Erro ao consultar Asaas.');
    } finally {
      syncingAsaas = new Set([...syncingAsaas].filter(id => id !== inv.id));
    }
  }

  // Retry de cancelamento no Asaas para faturas presas em PENDING_CANCEL.
  let retrying = new Set<number>();
  async function handleRetryAsaasCancel(inv: InvoiceList) {
    retrying = new Set([...retrying, inv.id]);
    try {
      const updated = await retryAsaasCancel(inv.id);
      invoices = invoices.map(i => i.id === updated.id ? updated : i);
      if (updated.status === 'cancelled') {
        await loadStats();
      }
    } catch (e: any) {
      alert(e?.message ?? 'Falha ao tentar cancelar no Asaas. Tente de novo em alguns minutos.');
    } finally {
      retrying = new Set([...retrying].filter(id => id !== inv.id));
    }
  }

  async function handleSyncOverdue() {
    try {
      const r = await syncOverdue();
      alert(`Atualizado: ${r.updated_invoices} fatura(s), ${r.updated_students} aluno(s).`);
      await Promise.all([loadInvoices(), loadStats()]);
      defaulters = [];
      if (activeTab === 'defaulters') await loadDefaulters();
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao sincronizar.');
    }
  }

  /** Envia em lote todas faturas pendentes do mês visível sem asaas_payment_id.
   *  Resgata batches anteriores onde "Enviar ao Asaas" ficou desmarcado, ou
   *  faturas avulsas. Mostra modal de resultado quando há falhas ou sucessos
   *  (toast pra "nada a enviar" pra não interromper). */
  async function handleSendPending() {
    if (sendingPending) return;
    sendingPending = true;
    try {
      const r = await sendPendingToAsaas(selectedMonth);
      if (r.skipped_no_pending) {
        toast.info('Nenhuma fatura pendente sem cobrança no mês.');
      } else if (r.asaas_sent === 0 && r.asaas_errors === 0) {
        toast.info('Nada a enviar.');
      } else {
        // Sempre mostra modal quando há resultado — operador precisa ver
        // quem falhou (alunos sem CPF) pra corrigir o cadastro.
        sendPendingResult = r;
        if (r.asaas_sent > 0) {
          await Promise.all([loadInvoices(), loadStats()]);
        }
      }
    } catch (e: any) {
      toast.error(e?.message ?? 'Erro ao enviar pendentes ao Asaas.');
    } finally {
      sendingPending = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Handlers de eventos dos modais
  // ---------------------------------------------------------------------------

  function handleInvoiceCreated(e: CustomEvent<InvoiceList>) {
    const invoice = e.detail;
    if (!invoice.reference_month || invoice.reference_month === selectedMonth) {
      invoices = [invoice, ...invoices];
    }
    loadStats();
    showInvoiceModal = false;
  }

  function handleBulkInvoicesCreated(e: CustomEvent<{ created: InvoiceList[]; skipped: string[]; errors: string[] }>) {
    const { created, skipped, errors } = e.detail;
    // Recarrega a lista do mês corrente — algumas das N cobranças podem ser
    // de meses futuros e não cabem na visão atual, mas as do mês selecionado
    // entram. Mais simples que filtrar manualmente em memória.
    loadInvoices();
    loadStats();
    showInvoiceModal = false;
    // Toast simples por enquanto (sem helper genérico no projeto ainda).
    const parts = [`${created.length} cobrança${created.length === 1 ? '' : 's'} criada${created.length === 1 ? '' : 's'}`];
    if (skipped.length) parts.push(`${skipped.length} mês${skipped.length === 1 ? '' : 'es'} já existia${skipped.length === 1 ? '' : 'm'}: ${skipped.join(', ')}`);
    if (errors.length)  parts.push(`Erros: ${errors.join('; ')}`);
    alert(parts.join('. '));
  }

  function handleGenerated() {
    Promise.all([loadInvoices(), loadStats()]);
  }

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------

  const brl = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', minimumFractionDigits: 2 });
  const formatDate = (iso: string) => new Date(iso + (iso.length === 10 ? 'T00:00:00' : '')).toLocaleDateString('pt-BR');
  // Nome vem do backend (JOIN students). Cai em "Entrada avulsa" pra
  // student_id NULL e em `#${id}` só como defesa em profundidade — não
  // deve disparar, mas se um dia o JOIN falhar pelo menos não quebra.
  // Phone segue dependendo de students[] porque o backend não devolve phone
  // na fatura (e é usado só em ações de WhatsApp, opcionais).
  const studentName = (inv: { student_id: number | null; student_name?: string | null }) =>
    inv.student_id == null
      ? 'Entrada avulsa'
      : (inv.student_name ?? `#${inv.student_id}`);
  const studentPhone = (id: number | null) => id == null ? undefined : students.find(s => s.id === id)?.phone;
  const isOverdue = (inv: InvoiceList) => inv.status === 'overdue' || (inv.status === 'pending' && inv.due_date < todayISO());

  // Pró bono é um billing_type, não um status — sobrescreve o label/cor pra
  // ficar claro na coluna STATUS que aquela linha é isenção (não cobrança paga).
  const statusLabel = (inv: InvoiceList) =>
    inv.billing_type === 'PRO_BONO' ? 'Pró bono' : STATUS_LABELS[inv.status];
  const statusColor = (inv: InvoiceList) =>
    inv.billing_type === 'PRO_BONO' ? 'bg-indigo-100 text-indigo-700' : STATUS_COLORS[inv.status];

  // Indicador "Com desconto: R$ X" embaixo do valor quando há desconto configurado.
  // Some quando a fatura já foi paga (não faz sentido mostrar oferta).
  // Texto explícito ("com desconto") evita ler como valor pago.
  const discountHint = (inv: InvoiceList): string | null => {
    if (inv.status === 'paid' || inv.status === 'cancelled') return null;
    if (!inv.discount_rate || inv.discount_rate <= 0) return null;
    const discounted = Math.round(inv.amount * (1 - inv.discount_rate / 100) * 100) / 100;
    return `Com desconto à vista: ${brl.format(discounted)}`;
  };

  // Envia mensagem pelo WhatsApp da plataforma (WAHA), não pelo wa.me do usuário.
  // - Faturas em "overdue" → lembrete de pagamento atrasado
  // - Faturas em "pending" → cobrança inicial (mais formal, com PIX/link)
  async function handleNotifyWhatsApp(inv: InvoiceList) {
    const phone = studentPhone(inv.student_id);
    if (!phone) {
      alert('Este aluno não tem telefone cadastrado. Atualize o cadastro antes de enviar a mensagem.');
      return;
    }
    const sName = studentName(inv);
    const amount = brl.format(inv.amount);
    const due = formatDate(inv.due_date);
    const label = inv.status === 'overdue' ? 'lembrete de pagamento' : 'cobrança';
    const ok = window.confirm(
      `Enviar ${label} pelo WhatsApp da Bazarof para ${sName} (${phone})?\n\n` +
      `Valor: ${amount}\nVencimento: ${due}\n\n` +
      `A mensagem será enviada agora.`,
    );
    if (!ok) return;

    notifying = new Set([...notifying, inv.id]);
    try {
      const result = inv.status === 'overdue'
        ? await sendInvoiceReminderWhatsApp(inv.id)
        : await sendInvoiceWhatsApp(inv.id);
      if (result.sent) {
        alert(`✅ Mensagem enviada para ${sName} (${result.recipient}).`);
      } else {
        alert(`Falha ao enviar: ${result.error ?? 'erro desconhecido'}`);
      }
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao enviar mensagem pelo WhatsApp.');
    } finally {
      notifying = new Set([...notifying].filter(id => id !== inv.id));
    }
  }
</script>

<svelte:head><title>Mensalidades — Bazarof</title></svelte:head>

<!-- Modelo Relatórios: cresce natural em todos os breakpoints, scroll é page-level
     (slot do layout). Evita travamento em landscape mobile (914×412 → md: ativa). -->
<div class="flex flex-col">

  <!-- Cabeçalho -->
  <div class="flex flex-shrink-0 flex-wrap items-center justify-between gap-2 border-b border-gray-100 bg-white px-4 py-3 md:px-6">
    <div class="flex items-center gap-4">
      <div>
        <h1 class="text-lg font-bold text-gray-900">Mensalidades</h1>
        <p class="text-sm text-gray-500">Cobranças e pagamentos</p>
      </div>
      <!-- Indicadores compactos ao lado do título: visíveis em <lg (mobile/tablet)
           onde o bloco "Resumo total" abaixo (lg+) está escondido. Em lg+ desaparecem
           para evitar duplicação. Em <sm continuam aparecendo (sem borda esquerda
           pra não criar separador estranho quando o título quebra de linha). -->
      {#if stats}
        <div class="flex items-center gap-3 text-xs sm:border-l sm:border-gray-200 sm:pl-4 lg:hidden">
          <span class="flex items-center gap-1.5" title="Pagas">
            <span class="inline-block h-2 w-2 rounded-full bg-green-500"></span>
            <strong class="text-green-700">{stats.paid_count}</strong>
          </span>
          <span class="flex items-center gap-1.5" title="Pendentes">
            <span class="inline-block h-2 w-2 rounded-full bg-amber-500"></span>
            <strong class="text-amber-700">{stats.pending_count}</strong>
          </span>
          <span class="flex items-center gap-1.5" title="Atrasadas">
            <span class="inline-block h-2 w-2 rounded-full bg-red-500"></span>
            <strong class="text-red-700">{stats.overdue_count}</strong>
          </span>
        </div>
      {/if}
    </div>
    <div class="flex flex-wrap items-center gap-2">
      <input type="month" bind:value={selectedMonth} on:change={onMonthChange}
        class="rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
      <!-- Botão-ícone "Imprimir PDF": visível em telas md..<lg onde o resumo grande
           (que carrega o botão completo) está escondido. Em lg+ o botão maior aparece
           no bloco azul; em <md o FAB cobre tudo. -->
      <button on:click={() => window.print()}
        title="Imprimir PDF"
        class="hidden h-10 w-10 items-center justify-center rounded-lg border border-gray-200 bg-white text-gray-600 hover:bg-gray-50 transition print:hidden md:flex lg:hidden">
        <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z"/>
        </svg>
      </button>
      {#if isOwnerOrAdmin}
        <!-- Botões inline só em desktop; em mobile o FAB no canto inferior cobre tudo. -->
        <div class="hidden flex-wrap items-center gap-2 md:flex">
          <button on:click={handleSyncOverdue}
            class="rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-600 hover:bg-gray-50 transition"
            title="Marcar faturas vencidas como atrasadas">Sincronizar vencidos</button>
          <button on:click={handleSendPending} disabled={sendingPending}
            class="flex items-center gap-1.5 rounded-lg border border-orange-200 bg-orange-50 px-3 py-2 text-sm font-medium text-orange-700 hover:bg-orange-100 transition disabled:opacity-60"
            title="Cria cobrança no Asaas para faturas pendentes do mês que ainda não foram enviadas">
            {#if sendingPending}
              <span class="h-3 w-3 animate-spin rounded-full border-2 border-orange-700 border-t-transparent"></span>
              Enviando…
            {:else}
              <span>↑</span> Enviar pendentes ao Asaas
            {/if}
          </button>
          <button on:click={() => showGenModal = true}
            class="rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Gerar mensalidades</button>
          <button on:click={() => { editingExpense = null; showExpenseModal = true; }}
            class="flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm font-semibold text-red-700 hover:bg-red-100 transition">
            <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
            </svg>
            Nova despesa
          </button>
          <button on:click={() => showIncomeModal = true}
            class="flex items-center gap-1.5 rounded-lg border border-green-200 bg-green-50 px-4 py-2 text-sm font-semibold text-green-700 hover:bg-green-100 transition">
            <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
            </svg>
            Nova entrada
          </button>
          <button on:click={() => showInvoiceModal = true}
            class="flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 transition">
            <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
            </svg>
            Nova cobrança
          </button>
        </div>
      {/if}
    </div>
  </div>

  <!-- Resumo grande: SÓ em telas largas (lg+, ≥1024px).
       Em telas <lg, os indicadores compactos ao lado do <h1> Mensalidades cobrem a
       informação sem consumir altura vertical extra, e o "Imprimir PDF" vai pro FAB. -->
  {#if stats}
    <div class="hidden flex-shrink-0 border-b border-gray-100 bg-blue-50 px-6 py-2 lg:block">
      <div class="flex flex-wrap items-center justify-between gap-4 text-sm">
        <div class="flex flex-wrap items-center gap-6">
          <span class="font-medium text-gray-700">Resumo total de mensalidades</span>
          <span class="flex items-center gap-1.5">
            <span class="inline-block h-2 w-2 rounded-full bg-green-500"></span>
            <span class="text-gray-600">Pagas: <strong class="text-green-700">{stats.paid_count}</strong></span>
          </span>
          <span class="flex items-center gap-1.5">
            <span class="inline-block h-2 w-2 rounded-full bg-amber-500"></span>
            <span class="text-gray-600">Pendentes: <strong class="text-amber-700">{stats.pending_count}</strong></span>
          </span>
          <span class="flex items-center gap-1.5">
            <span class="inline-block h-2 w-2 rounded-full bg-red-500"></span>
            <span class="text-gray-600">Atrasadas: <strong class="text-red-700">{stats.overdue_count}</strong></span>
          </span>
        </div>
        <button on:click={() => window.print()}
          class="flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-600 hover:bg-gray-50 transition print:hidden">
          <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z"/>
          </svg>
          Imprimir PDF
        </button>
      </div>
    </div>
  {/if}

  <!-- Tabs + filtros de status (Cobranças) na mesma linha.
       Em telas estreitas o flex-wrap quebra naturalmente. -->
  <div class="flex flex-shrink-0 flex-wrap items-center justify-between gap-y-2 border-b border-gray-100 bg-white px-4 md:px-6">
    <div class="flex overflow-x-auto">
      {#each [['invoices','Cobranças'],['defaulters','Inadimplentes'],['expenses','Despesas'],['cashflow','Fluxo de caixa']] as [tab, label]}
        <button on:click={() => onTabChange(tab)}
          class="flex-shrink-0 whitespace-nowrap px-4 py-2.5 text-sm font-medium transition border-b-2
                 {activeTab === tab ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-800'}"
        >{label}</button>
      {/each}
    </div>
    {#if activeTab === 'invoices'}
      <div class="flex flex-wrap items-center gap-1.5 py-2">
        <!-- A primeira pílula tem valor vazio como sentinela "default da aba".
             Renomeada de "Todos" pra "Mensalidades" porque ela já não mostra
             tudo: cancelladas ficam reservadas pra última pílula. Ver branch
             em loadInvoices() que envia exclude_status=cancelled quando ''. -->
        {#each [['','Mensalidades'],['pending','Pendente'],['paid','Pago'],['overdue','Atrasado'],['pending_cancel','Aguardando Asaas'],['cancelled','Cancelado']] as [val, lbl]}
          <button on:click={() => setStatusFilter(val)}
            class="rounded-full px-2.5 py-1 text-xs font-medium transition
                   {statusFilter === val ? 'bg-blue-600 text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'}"
          >{lbl}</button>
        {/each}
      </div>
    {/if}
  </div>

  <!-- Conteúdo: cresce natural; scroll é page-level (slot do layout). -->
  <div>

    {#if activeTab === 'invoices'}

      {#if studentFilterId === null}
        <div class="flex flex-wrap items-center gap-2 border-b border-gray-100 bg-white px-4 py-2 md:px-6 print:hidden">
          <div class="relative w-full sm:w-72">
            <svg class="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-4.35-4.35M17 11A6 6 0 115 11a6 6 0 0112 0z"/>
            </svg>
            <input type="search" bind:value={invoiceSearch} on:input={onInvoiceSearch}
              placeholder="Buscar aluno…" aria-label="Buscar mensalidades pelo nome do aluno"
              class="w-full rounded-lg border border-gray-200 bg-white py-1.5 pl-8 pr-3 text-sm text-gray-800 placeholder:text-gray-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
          </div>
          <button type="button" on:click={toggleInvoiceOrder}
            class="rounded-lg border px-2.5 py-1.5 text-xs font-medium md:hidden {invoiceOrder === 'student' ? 'border-blue-200 bg-blue-50 text-blue-700' : 'border-gray-200 bg-white text-gray-600'}">
            {invoiceOrder === 'student' ? 'Ordem: A→Z' : 'Ordem: vencimento'}
          </button>
          {#if searching}
            <span class="text-xs text-gray-500">Resultados de todos os meses</span>
          {/if}
        </div>
      {/if}

      {#if studentFilterId !== null}
        <div class="flex flex-wrap items-center justify-between gap-2 border-b border-blue-100 bg-blue-50 px-4 py-2 text-sm md:px-6 print:hidden">
          <span class="text-blue-900">
            Mostrando as cobranças de <strong>{studentFilterName}</strong> (todos os meses)
          </span>
          <button on:click={() => goto('/app/financial')}
            class="rounded-lg border border-blue-200 bg-white px-3 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100 transition">
            Ver todas as mensalidades
          </button>
        </div>
      {/if}

      {#if loading}
        <div class="space-y-2 px-6 pt-4">
          {#each [0,1,2,3,4] as _}<div class="h-12 animate-pulse rounded-lg bg-gray-100"></div>{/each}
        </div>
      {:else if error}
        <div class="px-6 pt-8 text-center text-sm text-red-500">{error}</div>
      {:else if filteredInvoices.length === 0}
        <div class="flex flex-col items-center gap-3 py-20 text-center">
          <svg class="h-10 w-10 text-gray-300" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
          </svg>
          <p class="text-sm text-gray-400">
            {studentFilterId !== null ? `Nenhuma cobrança encontrada para ${studentFilterName}` : searching ? `Nenhuma cobrança encontrada para "${invoiceSearch.trim()}"` : `Nenhuma cobrança para ${selectedMonth}`}
          </p>
        </div>
      {:else}
        <!-- Cards mobile (md:hidden) — mesma lógica de ações da tabela, agrupadas em RowActionsMenu -->
        <div class="space-y-2 px-4 py-3 md:hidden">
          {#each paginatedInvoices as inv (inv.id)}
            {@const sName = studentName(inv)}
            {@const sPhone = studentPhone(inv.student_id)}
            <div class="rounded-xl bg-white p-4 shadow-sm ring-1 ring-gray-200">
              <div class="mb-2 flex items-start justify-between gap-3">
                <div class="min-w-0 flex-1">
                  <p class="truncate text-sm font-semibold text-gray-900">{sName}</p>
                  {#if sPhone}<p class="truncate text-xs text-gray-400">{sPhone}</p>{/if}
                  <p class="mt-0.5 text-xs {isOverdue(inv) ? 'font-semibold text-red-600' : 'text-gray-500'}">
                    Vence {formatDate(inv.due_date)}
                  </p>
                </div>
                <span class="shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold {statusColor(inv)}">
                  {statusLabel(inv)}
                </span>
              </div>
              <div class="mb-3 flex items-baseline justify-between">
                <div>
                  <p class="text-lg font-bold text-gray-900">{brl.format(inv.amount)}</p>
                  {#if discountHint(inv)}
                    <p class="text-xs text-gray-500">{discountHint(inv)}</p>
                  {/if}
                </div>
                {#if inv.paid_amount != null}
                  <p class="text-xs text-green-600">Pago {inv.paid_at ? formatDate(inv.paid_at) : ''}</p>
                {/if}
              </div>
              <div class="flex items-center justify-end gap-2">
                {#if isOwnerOrAdmin && inv.student_id != null && (inv.status === 'pending' || inv.status === 'overdue')}
                  <button on:click={() => openPay(inv)}
                    aria-label="Marcar fatura como paga"
                    class="rounded-lg bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700 hover:bg-emerald-100 transition">
                    Marcar como pago
                  </button>
                {/if}
                <RowActionsMenu label="Ações da cobrança">
                  {#if whatsappAvailable && inv.student_id != null && (inv.status === 'pending' || inv.status === 'overdue')}
                    <button on:click={() => handleNotifyWhatsApp(inv)} disabled={notifying.has(inv.id)}
                      class="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50">
                      <span class="text-green-600">💬</span> Enviar WhatsApp
                    </button>
                  {/if}
                  {#if isOwnerOrAdmin && inv.status === 'pending_cancel'}
                    <button on:click={() => handleRetryAsaasCancel(inv)} disabled={retrying.has(inv.id)}
                      class="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm text-yellow-800 hover:bg-yellow-50 disabled:opacity-50">
                      <span>↻</span> Tentar cancelar no Asaas
                    </button>
                  {/if}
                  {#if isOwnerOrAdmin && inv.student_id != null}
                    <button on:click={() => enrollInvoice = inv}
                      class="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm text-blue-700 hover:bg-blue-50">
                      <span>✎</span> Editar matrícula
                    </button>
                    {#if inv.status === 'pending' || inv.status === 'overdue'}
                      <button on:click={() => cancelTarget = inv}
                        class="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm text-red-600 hover:bg-red-50">
                        <span>✕</span> Cancelar fatura
                      </button>
                      {#if inv.billing_type !== 'MANUAL'}
                        {#if !inv.asaas_invoice_url}
                          <button on:click={() => handleSendToAsaas(inv)} disabled={sendingToAsaas.has(inv.id)}
                            class="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm text-orange-600 hover:bg-orange-50 disabled:opacity-50">
                            <span>↑</span> Gerar cobrança no Asaas
                          </button>
                        {:else}
                          <a href={inv.asaas_invoice_url} target="_blank" rel="noopener noreferrer"
                            class="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm text-orange-600 hover:bg-orange-50">
                            <span>↗</span> Ver no Asaas
                          </a>
                          <!-- Recovery quando o webhook não chegou (aluno pagou
                               mas continua PENDING). Backend consulta Asaas e
                               aplica a state machine — sem brecha pra marcar
                               PAID arbitrário. -->
                          <button on:click={() => handleSyncWithAsaas(inv)} disabled={syncingAsaas.has(inv.id)}
                            class="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm text-blue-600 hover:bg-blue-50 disabled:opacity-50">
                            <span>{syncingAsaas.has(inv.id) ? '⏳' : '🔄'}</span>
                            {syncingAsaas.has(inv.id) ? 'Sincronizando…' : 'Forçar sync com Asaas'}
                          </button>
                        {/if}
                      {/if}
                    {/if}
                  {/if}
                </RowActionsMenu>
              </div>
            </div>
          {/each}
        </div>

        <!-- Tabela desktop (hidden < md) -->
        <div class="hidden overflow-x-auto md:block">
          <table class="w-full min-w-[560px]">
            <thead>
              <tr class="border-b border-gray-100 bg-gray-50 text-left">
                <th class="px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400">Ação</th>
                <th class="px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400">Data Venc.</th>
                <th class="px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400" aria-sort={invoiceOrder === 'student' ? 'ascending' : 'none'}>
                  <button type="button" on:click={toggleInvoiceOrder} title="Ordenar por nome do aluno"
                    class="inline-flex items-center gap-1 uppercase tracking-wide hover:text-gray-700 {invoiceOrder === 'student' ? 'text-blue-600' : ''}">
                    Aluno <span aria-hidden="true">{invoiceOrder === 'student' ? 'A→Z' : '↕'}</span>
                  </button>
                </th>
                <th class="px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400">Valor</th>
                <th class="hidden px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400 lg:table-cell">Pago</th>
                <th class="hidden px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400 lg:table-cell">Data Pgto</th>
                <th class="px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400">Status</th>
              </tr>
            </thead>
            <tbody>
              {#each paginatedInvoices as inv (inv.id)}
                {@const sName = studentName(inv)}
                {@const sPhone = studentPhone(inv.student_id)}
                <tr class="border-b border-gray-50 transition hover:bg-gray-50">
                  <td class="px-4 py-3">
                    <div class="flex items-center gap-1.5">
                      {#if whatsappAvailable && inv.student_id != null && (inv.status === 'pending' || inv.status === 'overdue')}
                        <button on:click={() => handleNotifyWhatsApp(inv)} disabled={notifying.has(inv.id)}
                          title="Enviar pelo WhatsApp da Bazarof"
                          class="flex h-7 w-7 items-center justify-center rounded-lg bg-green-50 text-green-600 hover:bg-green-100 transition disabled:opacity-50">
                          {#if notifying.has(inv.id)}
                            <span class="h-3 w-3 animate-spin rounded-full border-2 border-green-600 border-t-transparent"></span>
                          {:else}
                            <svg class="h-3.5 w-3.5" viewBox="0 0 24 24" fill="currentColor">
                              <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347z"/>
                              <path d="M11.99 2C6.47 2 2 6.477 2 12c0 1.99.524 3.859 1.442 5.475L2 22l4.644-1.42A9.952 9.952 0 0011.99 22C17.522 22 22 17.523 22 12S17.522 2 11.99 2zm.01 18c-1.66 0-3.218-.45-4.554-1.232l-.327-.194-3.384 1.035 1.001-3.362-.213-.346A7.94 7.94 0 014 12c0-4.418 3.582-8 8-8s8 3.582 8 8-3.582 8-8 8z"/>
                            </svg>
                          {/if}
                        </button>
                      {/if}
                      {#if isOwnerOrAdmin && inv.status === 'pending_cancel'}
                        <button on:click={() => handleRetryAsaasCancel(inv)} disabled={retrying.has(inv.id)}
                          title="Tentar cancelar no Asaas de novo"
                          class="flex h-7 items-center gap-1 rounded-lg bg-yellow-50 px-2 text-xs font-medium text-yellow-800 hover:bg-yellow-100 transition disabled:opacity-50">
                          {#if retrying.has(inv.id)}
                            <span class="h-3 w-3 animate-spin rounded-full border-2 border-yellow-700 border-t-transparent"></span>
                          {:else}
                            <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                              <path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
                            </svg>
                          {/if}
                          Tentar agora
                        </button>
                      {/if}
                      {#if isOwnerOrAdmin && inv.student_id != null}
                        <button on:click={() => enrollInvoice = inv}
                          title="Visualizar / Editar Matrícula"
                          class="flex h-7 w-7 items-center justify-center rounded-lg bg-blue-50 text-blue-600 hover:bg-blue-100 transition">
                          <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                            <path stroke-linecap="round" stroke-linejoin="round" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"/>
                          </svg>
                        </button>
                        {#if inv.status === 'pending' || inv.status === 'overdue'}
                          <button on:click={() => openPay(inv)} title="Marcar como pago"
                            class="flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600 hover:bg-emerald-100 transition">
                            <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                              <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
                            </svg>
                          </button>
                          <button on:click={() => cancelTarget = inv} title="Cancelar fatura"
                            class="flex h-7 w-7 items-center justify-center rounded-lg bg-red-50 text-red-500 hover:bg-red-100 transition">
                            <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                              <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
                            </svg>
                          </button>
                          {#if inv.billing_type !== 'MANUAL'}
                            {#if !inv.asaas_invoice_url}
                              <button on:click={() => handleSendToAsaas(inv)} disabled={sendingToAsaas.has(inv.id)}
                                title="Gerar cobrança no Asaas"
                                class="flex h-7 w-7 items-center justify-center rounded-lg bg-orange-50 text-orange-500 hover:bg-orange-100 transition disabled:opacity-50">
                                {#if sendingToAsaas.has(inv.id)}
                                  <span class="h-3 w-3 animate-spin rounded-full border-2 border-orange-400 border-t-transparent"></span>
                                {:else}
                                  <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                                    <path stroke-linecap="round" stroke-linejoin="round" d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"/>
                                  </svg>
                                {/if}
                              </button>
                            {:else}
                              <a href={inv.asaas_invoice_url} target="_blank" rel="noopener noreferrer"
                                title="Ver cobrança no Asaas"
                                class="flex h-7 w-7 items-center justify-center rounded-lg bg-orange-50 text-orange-500 hover:bg-orange-100 transition">
                                <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                                  <path stroke-linecap="round" stroke-linejoin="round" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"/>
                                </svg>
                              </a>
                              <button on:click={() => handleSyncWithAsaas(inv)} disabled={syncingAsaas.has(inv.id)}
                                title="Forçar sync com Asaas — usa quando aluno pagou mas a fatura continua pendente"
                                class="flex h-7 w-7 items-center justify-center rounded-lg bg-blue-50 text-blue-600 hover:bg-blue-100 transition disabled:opacity-50">
                                {#if syncingAsaas.has(inv.id)}
                                  <span class="h-3 w-3 animate-spin rounded-full border-2 border-blue-400 border-t-transparent"></span>
                                {:else}
                                  <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                                    <path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
                                  </svg>
                                {/if}
                              </button>
                            {/if}
                          {/if}
                        {/if}
                      {/if}
                    </div>
                  </td>
                  <td class="px-4 py-3 text-sm {isOverdue(inv) ? 'font-semibold text-red-600' : 'text-gray-600'}">{formatDate(inv.due_date)}</td>
                  <td class="px-4 py-3">
                    <div class="text-sm font-medium text-gray-800">{sName}</div>
                    {#if sPhone}<div class="text-xs text-gray-400">{sPhone}</div>{/if}
                  </td>
                  <td class="px-4 py-3 text-sm font-semibold text-gray-800">
                    {brl.format(inv.amount)}
                    {#if discountHint(inv)}
                      <div class="mt-0.5 text-xs font-normal text-gray-500">{discountHint(inv)}</div>
                    {/if}
                  </td>
                  <td class="hidden px-4 py-3 text-sm lg:table-cell {inv.paid_amount != null ? 'font-semibold text-green-700' : 'text-gray-300'}">
                    {inv.paid_amount != null ? brl.format(inv.paid_amount) : '—'}
                  </td>
                  <td class="hidden px-4 py-3 text-sm text-gray-600 lg:table-cell">{inv.paid_at ? formatDate(inv.paid_at) : '—'}</td>
                  <td class="px-4 py-3">
                    <span class="rounded-full px-2 py-0.5 text-xs font-semibold {statusColor(inv)}">
                      {statusLabel(inv)}
                    </span>
                  </td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>

        <Paginator total={totalInvoices} skip={invoicesSkip} limit={invoicesLimit}
          on:change={(e) => { invoicesSkip = e.detail.skip; invoicesLimit = e.detail.limit; loadInvoices(); }} />
      {/if}

    {:else if activeTab === 'expenses'}
      <!-- Aba despesas -->
      {#if loadingExpenses}
        <div class="space-y-2 px-6 pt-4">
          {#each [0,1,2] as _}<div class="h-12 animate-pulse rounded-lg bg-gray-100"></div>{/each}
        </div>
      {:else if expenses.length === 0}
        <div class="flex flex-col items-center gap-3 py-20 text-center">
          <svg class="h-10 w-10 text-gray-300" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
          </svg>
          <p class="text-sm text-gray-400">Nenhuma despesa neste mês</p>
          {#if isOwnerOrAdmin}
            <button on:click={() => { editingExpense = null; showExpenseModal = true; }}
              class="rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm font-semibold text-red-700 hover:bg-red-100 transition">
              + Registrar despesa
            </button>
          {/if}
        </div>
      {:else}
        <!-- Cards mobile (md:hidden) -->
        <div class="space-y-2 px-4 py-3 md:hidden">
          {#each expenses as exp (exp.id)}
            <div class="rounded-xl bg-white p-4 shadow-sm ring-1 ring-gray-200">
              <div class="mb-2 flex items-start justify-between gap-3">
                <div class="min-w-0 flex-1">
                  <p class="truncate text-sm font-semibold text-gray-900">{exp.description}</p>
                  <p class="text-xs text-gray-500">{formatDate(exp.expense_date)}</p>
                  {#if exp.notes}<p class="mt-1 line-clamp-2 text-xs text-gray-400">{exp.notes}</p>{/if}
                </div>
                <span class="shrink-0 rounded-full bg-gray-100 px-2.5 py-0.5 text-xs font-medium text-gray-600">
                  {CATEGORY_LABELS[exp.category] ?? exp.category}
                </span>
              </div>
              <div class="flex items-center justify-between">
                <p class="text-base font-bold text-red-600">
                  {brl.format(exp.amount)}
                  {#if exp.status === 'pending'}<span class="ml-1 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-700">A pagar</span>{/if}
                </p>
                {#if isOwnerOrAdmin}
                  <RowActionsMenu label="Ações da despesa">
                    {#if exp.status === 'pending'}
                      <button on:click={() => handlePayExpense(exp)}
                        class="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm text-green-700 hover:bg-green-50">
                        <span>✓</span> Marcar como paga
                      </button>
                    {/if}
                    <button on:click={() => { editingExpense = exp; showExpenseModal = true; }}
                      class="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm text-gray-700 hover:bg-gray-50">
                      <span>✎</span> Editar
                    </button>
                    <button on:click={() => handleDeleteExpense(exp)}
                      class="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm text-red-600 hover:bg-red-50">
                      <span>🗑</span> Excluir
                    </button>
                  </RowActionsMenu>
                {/if}
              </div>
            </div>
          {/each}
          <div class="flex items-center justify-between rounded-lg bg-gray-50 px-4 py-3 text-sm">
            <span class="font-semibold uppercase text-gray-500">Total</span>
            <span class="font-bold text-red-700">{brl.format(expenses.reduce((s, e) => s + e.amount, 0))}</span>
          </div>
        </div>

        <!-- Tabela desktop -->
        <div class="hidden overflow-x-auto md:block">
          <table class="w-full min-w-[440px]">
            <thead>
              <tr class="border-b border-gray-100 bg-gray-50 text-left">
                <th class="px-6 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400">Data</th>
                <th class="px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400">Descrição</th>
                <th class="hidden px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400 lg:table-cell">Categoria</th>
                <th class="px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400 text-right">Valor</th>
                {#if isOwnerOrAdmin}
                  <th class="px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400">Ações</th>
                {/if}
              </tr>
            </thead>
            <tbody>
              {#each expenses as exp (exp.id)}
                <tr class="border-b border-gray-50 transition hover:bg-gray-50">
                  <td class="px-6 py-3 text-sm text-gray-600">{formatDate(exp.expense_date)}</td>
                  <td class="px-4 py-3">
                    <p class="text-sm font-medium text-gray-800">{exp.description}</p>
                    {#if exp.notes}<p class="text-xs text-gray-400">{exp.notes}</p>{/if}
                  </td>
                  <td class="hidden px-4 py-3 lg:table-cell">
                    <span class="rounded-full bg-gray-100 px-2.5 py-0.5 text-xs font-medium text-gray-600">
                      {CATEGORY_LABELS[exp.category] ?? exp.category}
                    </span>
                  </td>
                  <td class="px-4 py-3 text-right text-sm font-semibold text-red-600">
                    {brl.format(exp.amount)}
                    {#if exp.status === 'pending'}<span class="ml-1 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-700">A pagar</span>{/if}
                  </td>
                  {#if isOwnerOrAdmin}
                    <td class="px-4 py-3">
                      <div class="flex items-center gap-1">
                        {#if exp.status === 'pending'}
                          <button on:click={() => handlePayExpense(exp)}
                            class="rounded px-2 py-1 text-xs font-semibold text-green-700 hover:bg-green-50 transition" title="Marcar como paga">Pagar</button>
                        {/if}
                        <button on:click={() => { editingExpense = exp; showExpenseModal = true; }}
                          class="rounded p-1.5 text-gray-400 hover:bg-gray-100 hover:text-gray-700 transition" title="Editar">
                          <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                            <path stroke-linecap="round" stroke-linejoin="round" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"/>
                          </svg>
                        </button>
                        <button on:click={() => handleDeleteExpense(exp)}
                          class="rounded p-1.5 text-gray-400 hover:bg-red-50 hover:text-red-600 transition" title="Excluir">
                          <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                            <path stroke-linecap="round" stroke-linejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/>
                          </svg>
                        </button>
                      </div>
                    </td>
                  {/if}
                </tr>
              {/each}
            </tbody>
            <tfoot>
              <tr class="border-t border-gray-200 bg-gray-50">
                <td colspan={isOwnerOrAdmin ? 3 : 3} class="px-6 py-3 text-xs font-semibold uppercase text-gray-500">Total</td>
                <td class="px-4 py-3 text-right text-sm font-bold text-red-700">
                  {brl.format(expenses.reduce((s, e) => s + e.amount, 0))}
                </td>
                {#if isOwnerOrAdmin}<td></td>{/if}
              </tr>
            </tfoot>
          </table>
        </div>
      {/if}

    {:else if activeTab === 'cashflow'}
      <CashFlowTab canEdit={isOwnerOrAdmin} />

    {:else}
      <!-- Aba inadimplentes -->
      {#if loadingDefaulters}
        <div class="space-y-2 px-6 pt-4">
          {#each [0,1,2] as _}<div class="h-12 animate-pulse rounded-lg bg-gray-100"></div>{/each}
        </div>
      {:else if defaultersError}
        <div class="px-6 pt-8 text-center text-sm text-red-500">{defaultersError}</div>
      {:else if defaulters.length === 0}
        <div class="flex flex-col items-center gap-3 py-20 text-center">
          <svg class="h-10 w-10 text-gray-300" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
          </svg>
          <p class="text-sm text-gray-400">Nenhum inadimplente</p>
        </div>
      {:else}
        <!-- Cards mobile -->
        <div class="space-y-2 px-4 py-3 md:hidden">
          {#each defaulters as d (d.invoice_id)}
            <div class="rounded-xl bg-white p-4 shadow-sm ring-1 ring-gray-200">
              <div class="mb-2 flex items-start justify-between gap-3">
                <p class="min-w-0 flex-1 truncate text-sm font-semibold text-gray-900">{d.student_name}</p>
                <span class="shrink-0 rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-700">
                  {d.days_overdue} dia{d.days_overdue !== 1 ? 's' : ''}
                </span>
              </div>
              <div class="flex items-baseline justify-between">
                <p class="text-xs text-gray-500">Venceu em {formatDate(d.due_date)}</p>
                <p class="text-base font-bold text-red-600">{brl.format(d.amount)}</p>
              </div>
            </div>
          {/each}
        </div>

        <!-- Tabela desktop -->
        <div class="hidden overflow-x-auto md:block">
          <table class="w-full min-w-[440px]">
            <thead>
              <tr class="border-b border-gray-100 bg-gray-50 text-left">
                <th class="px-6 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400">Aluno</th>
                <th class="px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400">Vencimento</th>
                <th class="px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400">Valor</th>
                <th class="px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-gray-400">Atraso</th>
              </tr>
            </thead>
            <tbody>
              {#each defaulters as d (d.invoice_id)}
                <tr class="border-b border-gray-50 transition hover:bg-gray-50">
                  <td class="px-6 py-3 text-sm font-medium text-gray-800">{d.student_name}</td>
                  <td class="px-4 py-3 text-sm text-gray-600">{formatDate(d.due_date)}</td>
                  <td class="px-4 py-3 text-sm font-semibold text-red-600">{brl.format(d.amount)}</td>
                  <td class="px-4 py-3">
                    <span class="rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-700">
                      {d.days_overdue} dia{d.days_overdue !== 1 ? 's' : ''}
                    </span>
                  </td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {/if}
      <Paginator total={totalDefaulters} skip={defaultersSkip} limit={defaultersLimit}
        on:change={(e) => { defaultersSkip = e.detail.skip; defaultersLimit = e.detail.limit; loadDefaulters(); }} />
    {/if}

  </div>
</div>

<!-- FAB: ações administrativas em bottom sheet.
     Visível em <md (sem botões inline no header) — em md..<lg ainda há os botões
     inline do header, mas o FAB segue oferecendo "Imprimir PDF" que foi movido
     pra cá (o botão Imprimir grande só aparece em lg+). -->
{#if isOwnerOrAdmin}
  <button
    on:click={() => fabOpen = true}
    class="fixed bottom-6 right-6 z-30 flex h-14 w-14 items-center justify-center rounded-full bg-blue-600 text-white shadow-lg transition hover:bg-blue-700 md:hidden"
    aria-label="Novas ações financeiras"
  >
    <svg class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.5">
      <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
    </svg>
  </button>

  {#if fabOpen}
    <div class="fixed inset-0 z-40 flex items-end bg-black/40 md:hidden"
      on:click|self={() => fabOpen = false}
      role="dialog" aria-modal="true">
      <div class="w-full rounded-t-2xl bg-white p-4 shadow-2xl">
        <p class="mb-3 px-2 text-xs font-semibold uppercase tracking-wide text-gray-500">Ações</p>
        <button on:click={() => { showInvoiceModal = true; fabOpen = false; }}
          class="flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left text-sm font-semibold text-blue-700 hover:bg-blue-50">
          <span class="text-lg">+</span> Nova cobrança
        </button>
        <button on:click={() => { showIncomeModal = true; fabOpen = false; }}
          class="flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left text-sm font-semibold text-green-700 hover:bg-green-50">
          <span class="text-lg">+</span> Nova entrada
        </button>
        <button on:click={() => { editingExpense = null; showExpenseModal = true; fabOpen = false; }}
          class="flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left text-sm font-semibold text-red-700 hover:bg-red-50">
          <span class="text-lg">+</span> Nova despesa
        </button>
        <div class="my-1 border-t border-gray-100"></div>
        <button on:click={() => { showGenModal = true; fabOpen = false; }}
          class="flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left text-sm text-gray-700 hover:bg-gray-50">
          <span>📅</span> Gerar mensalidades
        </button>
        <button on:click={() => { handleSyncOverdue(); fabOpen = false; }}
          class="flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left text-sm text-gray-700 hover:bg-gray-50">
          <span>↻</span> Sincronizar vencidos
        </button>
        <button on:click={() => { handleSendPending(); fabOpen = false; }} disabled={sendingPending}
          class="flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left text-sm font-medium text-orange-700 hover:bg-orange-50 disabled:opacity-60">
          <span>↑</span> {sendingPending ? 'Enviando…' : 'Enviar pendentes ao Asaas'}
        </button>
        <button on:click={() => { window.print(); fabOpen = false; }}
          class="flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left text-sm text-gray-700 hover:bg-gray-50">
          <span>🖨</span> Imprimir PDF
        </button>
        <div class="my-1 border-t border-gray-100"></div>
        <button on:click={() => fabOpen = false}
          class="w-full rounded-lg px-3 py-3 text-sm font-medium text-gray-500 hover:bg-gray-50">
          Cancelar
        </button>
      </div>
    </div>
  {/if}
{/if}

<!-- Modais dos componentes -->
{#if showInvoiceModal}
  <InvoiceModal {students} {selectedMonth}
    on:created={handleInvoiceCreated}
    on:bulkCreated={handleBulkInvoicesCreated}
    on:close={() => showInvoiceModal = false}
  />
{/if}

{#if showGenModal}
  <GenerateMonthlyModal initialMonth={selectedMonth}
    on:generated={handleGenerated}
    on:close={() => showGenModal = false}
  />
{/if}

{#if sendPendingResult}
  <!-- Resultado do "Enviar pendentes ao Asaas" — mostra contadores e lista
       detalhada de falhas (nome do aluno + motivo) pra operador saber qual
       cadastro corrigir. -->
  <div class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4">
    <div class="flex h-[100dvh] w-full flex-col overflow-hidden bg-white shadow-2xl
                sm:h-auto sm:max-h-[90dvh] sm:max-w-md sm:rounded-2xl">
      <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 px-6 py-4">
        <h2 class="font-semibold text-gray-900">Envio ao Asaas</h2>
        <button on:click={() => sendPendingResult = null} class="text-gray-400 hover:text-gray-600 transition" aria-label="Fechar">
          <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
          </svg>
        </button>
      </div>
      <div class="flex-1 space-y-3 overflow-y-auto p-6">
        <div class="rounded-xl bg-emerald-50 p-4 ring-1 ring-emerald-100">
          <p class="text-sm font-semibold text-emerald-800">Resultado</p>
          <ul class="mt-2 space-y-1 text-sm text-emerald-700">
            <li>Enviadas com sucesso: <strong>{sendPendingResult.asaas_sent}</strong></li>
            {#if sendPendingResult.asaas_errors > 0}
              <li class="text-amber-700">Falhas: <strong>{sendPendingResult.asaas_errors}</strong></li>
            {/if}
          </ul>
        </div>
        {#if sendPendingResult.asaas_failures && sendPendingResult.asaas_failures.length > 0}
          <div class="rounded-xl bg-amber-50 p-4 ring-1 ring-amber-200">
            <p class="text-sm font-semibold text-amber-900">Faturas não enviadas</p>
            <p class="mt-0.5 text-xs text-amber-800">
              Corrija o cadastro do aluno (ex: adicionar CPF) e clique "Enviar pendentes" de novo.
            </p>
            <ul class="mt-2 space-y-1 text-xs text-amber-900">
              {#each sendPendingResult.asaas_failures as f}
                <li class="flex items-start gap-2 rounded-md bg-white/60 px-2 py-1.5 ring-1 ring-amber-100">
                  <span class="mt-0.5 text-amber-600">!</span>
                  <span class="flex-1">
                    <span class="font-medium">{f.student_name}</span>
                    <span class="text-amber-700"> — {f.reason}</span>
                  </span>
                </li>
              {/each}
            </ul>
          </div>
        {/if}
        <button on:click={() => sendPendingResult = null}
          class="w-full rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 transition">Fechar</button>
      </div>
    </div>
  </div>
{/if}

{#if showExpenseModal}
  <ExpenseModal
    expense={editingExpense}
    on:saved={handleExpenseSaved}
    on:close={() => { showExpenseModal = false; editingExpense = null; }}
  />
{/if}

{#if showIncomeModal}
  <IncomeModal
    on:created={(e) => { handleInvoiceCreated(e); showIncomeModal = false; }}
    on:close={() => showIncomeModal = false}
  />
{/if}

{#if enrollInvoice}
  <EnrollModal
    invoice={enrollInvoice}
    {invoices}
    {isOwnerOrAdmin}
    {studentName}
    {brl}
    {formatDate}
    on:saved={() => { loadStats(); enrollInvoice = null; }}
    on:invoiceUpdated={(e) => {
      // Sincroniza a tabela da página com a fatura editada no modal.
      const updated = e.detail;
      invoices = invoices.map(i => i.id === updated.id ? { ...i, due_date: updated.due_date } : i);
    }}
    on:close={() => enrollInvoice = null}
  />
{/if}

<!-- Modal: marcar como pago -->
{#if payTarget}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
    <div class="w-full max-w-sm rounded-2xl bg-white shadow-2xl">
      <div class="border-b border-gray-100 px-6 py-4">
        <h2 class="font-semibold text-gray-900">Marcar como pago</h2>
        <p class="text-sm text-gray-500">{studentName(payTarget)} · {brl.format(payTarget.amount)}</p>
      </div>
      <div class="space-y-4 p-6">
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Valor recebido (R$)</label>
          <input type="number" min="0.01" step="0.01" bind:value={payAmount}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>
        <div class="flex gap-2">
          <button on:click={() => payTarget = null}
            class="flex-1 rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Cancelar</button>
          <button on:click={handlePay} disabled={paying}
            class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-green-600 px-4 py-2 text-sm font-semibold text-white hover:bg-green-700 disabled:opacity-60 transition">
            {#if paying}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
            Confirmar
          </button>
        </div>
      </div>
    </div>
  </div>
{/if}

<!-- Confirm: cancelar fatura (com motivo) -->
{#if cancelTarget}
  <div class="fixed inset-0 z-50 flex items-stretch justify-center bg-black/40 md:items-center md:p-4"
       on:click|self={() => !cancelling && (cancelTarget = null)}
       role="dialog" aria-modal="true" aria-labelledby="cf-title">
    <div class="flex w-full flex-col bg-white shadow-2xl md:max-w-md md:rounded-2xl">
      <header class="border-b border-gray-100 px-5 py-4">
        <h2 id="cf-title" class="font-semibold text-gray-900">Cancelar fatura?</h2>
        <p class="mt-1 text-sm text-gray-500">
          {studentName(cancelTarget)} · {brl.format(cancelTarget.amount)} · vence {formatDate(cancelTarget.due_date)}
        </p>
      </header>
      <div class="flex-1 overflow-y-auto px-5 py-4">
        <label class="block text-sm font-medium text-gray-700" for="cf-reason">Motivo</label>
        <select id="cf-reason" bind:value={cancelReason}
          class="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm focus:border-red-500 focus:ring-red-500">
          {#each Object.entries(TERMINATION_REASON_LABELS) as [val, lbl]}
            <option value={val}>{lbl}</option>
          {/each}
        </select>
        <label class="mt-3 block text-sm font-medium text-gray-700" for="cf-text">
          {cancelReason === 'outro' ? 'Detalhe' : 'Observação'}
          {#if cancelReason === 'outro'}<span class="text-red-600">*</span>{/if}
        </label>
        <textarea id="cf-text" bind:value={cancelText} rows="2" maxlength="500"
          class="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-red-500 focus:ring-red-500"></textarea>
        <p class="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
          ⚠️ Se a revogação no Asaas falhar, a fatura fica em "Aguardando Asaas" e tenta de novo automaticamente.
        </p>
      </div>
      <footer class="flex gap-2 border-t border-gray-100 px-5 py-3">
        <button on:click={() => cancelTarget = null} disabled={cancelling}
          class="flex-1 rounded-lg border border-gray-200 px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-50 transition disabled:opacity-50">Voltar</button>
        <button on:click={handleCancel} disabled={cancelling || (cancelReason === 'outro' && !cancelText.trim())}
          class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-red-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-50 transition">
          {#if cancelling}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
          Cancelar fatura
        </button>
      </footer>
    </div>
  </div>
{/if}

