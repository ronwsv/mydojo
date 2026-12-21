<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { currentUser } from '$lib/stores/auth';
  import {
    getDashboardOverview,
    getFinancialTrend,
    getStudentBreakdown,
    getScheduleBreakdown,
    getDashboardAlerts,
    getDashboardKPIs,
    type DashboardOverview,
    type FinancialTrend,
    type StudentBreakdown,
    type ScheduleBreakdown,
    type OperationalAlerts,
    type DashboardKPIs,
  } from '$lib/api/dashboard';
  import { getBirthdays, getStudentHealth, type BirthdayStudent, type StudentHealthStats } from '$lib/api/students';
  import { listContracts, STATUS_LABELS as CONTRACT_STATUS_LABELS, STATUS_COLORS as CONTRACT_STATUS_COLORS, type ContractList } from '$lib/api/contracts';
  import { listContactMessages, type ContactMessageRead } from '$lib/api/site';
  import OnboardingChecklist from '$lib/components/OnboardingChecklist.svelte';
  import { formatTimeSP } from '$lib/util/datetime';

  // ---------------------------------------------------------------------------
  // Estado
  // ---------------------------------------------------------------------------

  let overview: DashboardOverview | null = null;
  let trend: FinancialTrend | null = null;
  let studentBreakdown: StudentBreakdown | null = null;
  let scheduleBreakdown: ScheduleBreakdown | null = null;
  let loadingOverview = true;
  let loadingCharts = true;
  let errorOverview = '';

  // Toggle "ocultar valores financeiros" — caso de uso: professor abre o
  // dashboard com alguém olhando junto e não quer expor receita. Persiste
  // por navegador (localStorage). Não esconde por padrão.
  //
  // try/catch defensivo: Safari Private Browsing e algumas extensões podem
  // bloquear localStorage. Sem o catch, qualquer throw aqui quebra a página
  // inteira em vez de só perder a persistência.
  const FINANCIAL_HIDDEN_KEY = 'dashboard_financial_hidden';
  function readHidden(): boolean {
    if (!browser) return false;
    try { return localStorage.getItem(FINANCIAL_HIDDEN_KEY) === '1'; } catch { return false; }
  }
  let financialHidden = readHidden();

  function toggleFinancialPrivacy() {
    financialHidden = !financialHidden;
    if (browser) {
      try { localStorage.setItem(FINANCIAL_HIDDEN_KEY, financialHidden ? '1' : '0'); } catch { /* persistência best-effort */ }
    }
  }

  // Guard combinado pros 3 blocos financeiros — efeito do toggle SÓ vale
  // pra quem teria acesso a esses dados de qualquer jeito. Se o
  // localStorage vier de uma sessão anterior em que o usuário era OWNER e
  // agora ele é TEACHER, evita esconder card vazio sem razão aparente.
  $: showFinancials = isOwnerOrAdmin && !financialHidden;

  // Quando o card Faturamento é escondido, o grid de métricas vira 2 colunas
  // (Alunos | Mensalidades) em vez de 3 — evita espaço vazio no desktop.
  $: metricGridCols = financialHidden && isOwnerOrAdmin ? 'md:grid-cols-2' : 'md:grid-cols-3';

  // ---------------------------------------------------------------------------
  // Saúde operacional
  // ---------------------------------------------------------------------------

  let enrollmentHealth: StudentHealthStats | null = null;

  // ---------------------------------------------------------------------------
  // Contratos próximos do vencimento
  // ---------------------------------------------------------------------------

  let expiringContracts: ContractList[] = [];
  let loadingExpiring = true;

  // ---------------------------------------------------------------------------
  // Mensagens não lidas do Site Vitrine
  // ---------------------------------------------------------------------------

  let unreadMessages: ContactMessageRead[] = [];

  // ---------------------------------------------------------------------------
  // KPIs e Alertas operacionais
  // ---------------------------------------------------------------------------

  let kpis: DashboardKPIs | null = null;
  let alerts: OperationalAlerts | null = null;
  let loadingKpis = true;

  $: enrollPct  = enrollmentHealth && enrollmentHealth.total > 0
    ? Math.round((enrollmentHealth.without_enrollment / enrollmentHealth.total) * 100) : 0;
  $: schedulePct = enrollmentHealth && enrollmentHealth.active > 0
    ? Math.round((enrollmentHealth.without_schedule / enrollmentHealth.active) * 100) : 0;
  $: contractPct = enrollmentHealth && enrollmentHealth.active > 0
    ? Math.round(((enrollmentHealth.without_contract ?? 0) / enrollmentHealth.active) * 100) : 0;

  // ---------------------------------------------------------------------------
  // Aniversariantes
  // ---------------------------------------------------------------------------

  let birthdayMonth = new Date().getMonth() + 1;   // 1–12
  let birthdays: BirthdayStudent[] = [];
  let loadingBirthdays = false;

  async function loadBirthdays(month: number) {
    loadingBirthdays = true;
    try { birthdays = await getBirthdays(month); }
    catch { birthdays = []; }
    finally { loadingBirthdays = false; }
  }

  // Recarrega quando o mês muda
  $: loadBirthdays(birthdayMonth);

  function birthdayWhatsApp(s: BirthdayStudent): string {
    const raw = (s.phone ?? s.responsible_phone ?? '').replace(/\D/g, '');
    const phone = raw.length >= 10 ? `55${raw}` : '';
    const firstName = s.full_name.split(' ')[0];
    const msg = `Feliz aniversário, ${firstName}! 🎂 Desejo que seu dia seja incrível e cheio de alegria! 🎉`;
    return phone
      ? `https://wa.me/${phone}?text=${encodeURIComponent(msg)}`
      : `https://wa.me/?text=${encodeURIComponent(msg)}`;
  }

  function birthdayDay(isoDate: string): string {
    return isoDate.slice(8, 10);   // dd
  }

  function birthdayAge(isoDate: string): number | null {
    const birth = new Date(isoDate + 'T00:00:00');
    if (isNaN(birth.getTime())) return null;
    const now = new Date();
    const age = now.getFullYear() - birth.getFullYear();
    const hasBirthdayPassed =
      now.getMonth() > birth.getMonth() ||
      (now.getMonth() === birth.getMonth() && now.getDate() >= birth.getDate());
    return hasBirthdayPassed ? age : age - 1;
  }

  function isToday(isoDate: string): boolean {
    const now = new Date();
    return (
      Number(isoDate.slice(5, 7)) === now.getMonth() + 1 &&
      Number(isoDate.slice(8, 10)) === now.getDate()
    );
  }

  $: isOwnerOrAdmin =
    $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  // ---------------------------------------------------------------------------
  // Carga de dados
  // ---------------------------------------------------------------------------

  onMount(async () => {
    if ($currentUser?.role === 'ACCOUNTANT') {
      goto('/app/financial');
      return;
    }

    try {
      overview = await getDashboardOverview();
    } catch (e: any) {
      errorOverview = e?.message ?? 'Erro ao carregar dados.';
    } finally {
      loadingOverview = false;
    }

    try {
      expiringContracts = (await listContracts({ expiring_in_days: 30 })).items;
    } catch {
      expiringContracts = [];
    } finally {
      loadingExpiring = false;
    }

    if ($currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN') {
      // Cada gráfico é independente — antes um Promise.all derrubava todos
      // se qualquer endpoint falhasse. Agora cada um cai com fallback vazio
      // (componente mostra "ainda sem dados") e só os que funcionam aparecem.
      const settled = await Promise.allSettled([
        getFinancialTrend(6),
        getStudentBreakdown(),
        getScheduleBreakdown(8),
        getStudentHealth(),
      ]);
      if (settled[0].status === 'fulfilled') trend = settled[0].value;
      if (settled[1].status === 'fulfilled') studentBreakdown = settled[1].value;
      if (settled[2].status === 'fulfilled') scheduleBreakdown = settled[2].value;
      if (settled[3].status === 'fulfilled') enrollmentHealth = settled[3].value;
      loadingCharts = false;

      try {
        [kpis, alerts] = await Promise.all([
          getDashboardKPIs(),
          getDashboardAlerts(30, 7),
        ]);
      } catch {
        // silencia — alertas/KPIs são complementares, não bloqueantes
      } finally {
        loadingKpis = false;
      }

      listContactMessages()
        .then(msgs => { unreadMessages = msgs.filter(m => !m.is_read); })
        .catch(() => {});
    } else {
      loadingCharts = false;
      loadingKpis = false;
    }
  });

  // ---------------------------------------------------------------------------
  // Formatadores
  // ---------------------------------------------------------------------------

  const brl = new Intl.NumberFormat('pt-BR', {
    style: 'currency',
    currency: 'BRL',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

  function fmtBrl(v: number) { return brl.format(v); }

  function fmtPct(v: number | null) {
    if (v === null || v === undefined) return '—';
    return `${Math.round(v * 100)}%`;
  }

  const PT_MONTHS = ['Janeiro','Fevereiro','Março','Abril','Maio','Junho','Julho','Agosto','Setembro','Outubro','Novembro','Dezembro'];
  const PT_MONTHS_SHORT = ['Jan','Fev','Mar','Abr','Mai','Jun','Jul','Ago','Set','Out','Nov','Dez'];

  const _now = new Date();
  const currentMonthLabel = `${PT_MONTHS[_now.getMonth()]}/${_now.getFullYear()}`;
  const todayIso = _now.toISOString().slice(0, 10);

  const fmtTime = formatTimeSP;

  function fmtMonth(ym: string) {
    const [y, m] = ym.split('-');
    return `${PT_MONTHS_SHORT[parseInt(m) - 1]} ${y.slice(2)}`;
  }

  const LESSON_TYPE_LABELS: Record<string, string> = {
    individual: 'Individual',
    group: 'Em grupo',
    trial: 'Experimental',
    conversation_class: 'Conversação',
    online: 'Online',
    online_individual: 'Online Individual',
    online_group: 'Online Grupo',
  };
  function lessonTypeLabel(t: string) { return LESSON_TYPE_LABELS[t] ?? t; }

  const CONTRACT_TYPE_LABELS: Record<string, string> = {
    monthly: 'Mensalidade',
    package: 'Pacote',
    per_lesson: 'Por aula',
  };

  // ---------------------------------------------------------------------------
  // Métricas de saúde
  // ---------------------------------------------------------------------------

  interface HealthMetric {
    label: string;
    score: number | null;
  }

  interface HealthSummary {
    metrics: HealthMetric[];
    overall: number | null;
  }

  $: health = overview ? computeHealth(overview) : null;

  function computeHealth(ov: DashboardOverview): HealthSummary {
    const round1 = (v: number) => Math.round(v * 10) / 10;

    // 1. Taxa de presença
    const attendance: number | null = ov.schedule.attendance_rate !== null
      ? round1(ov.schedule.attendance_rate * 10)
      : null;

    // 2. Saúde financeira — quanto do total é recebido (vs. em atraso)
    const totalFlow = ov.financial.revenue_this_month + ov.financial.pending_this_month + ov.financial.overdue_total;
    const financial: number = totalFlow > 0
      ? round1((1 - ov.financial.overdue_total / totalFlow) * 10)
      : 10;

    // 3. Retenção — alunos ativos / total cadastrado
    const retention: number = ov.students.total > 0
      ? round1((ov.students.active / ov.students.total) * 10)
      : 10;

    // 4. Pontualidade — 1 - (faltas / total aulas)
    const totalLessons = ov.schedule.completed + ov.schedule.no_show;
    const punctuality: number | null = totalLessons > 0
      ? round1((1 - ov.schedule.no_show / totalLessons) * 10)
      : null;

    // 5. Inadimplência — 1 - (devedores / ativos)
    const defaulterScore: number = ov.students.active > 0
      ? round1((1 - Math.min(ov.financial.defaulters_count / ov.students.active, 1)) * 10)
      : 10;

    const metrics: HealthMetric[] = [
      { label: 'Taxa de Presença',   score: attendance },
      { label: 'Saúde Financeira',   score: financial },
      { label: 'Retenção de Alunos', score: retention },
      { label: 'Pontualidade',       score: punctuality },
      { label: 'Inadimplência',      score: defaulterScore },
    ];

    const validScores = metrics.map(m => m.score).filter((s): s is number => s !== null);
    const overall = validScores.length > 0
      ? round1(validScores.reduce((a, b) => a + b, 0) / validScores.length)
      : null;

    return { metrics, overall };
  }

  function scoreLabel(s: number | null) {
    if (s === null) return 'Sem dados';
    if (s >= 8) return 'Excelente';
    if (s >= 6) return 'Bom';
    if (s >= 4) return 'Regular';
    return 'Ruim';
  }

  function scoreBadge(s: number | null) {
    if (s === null) return 'bg-gray-100 text-gray-500';
    if (s >= 8) return 'bg-emerald-100 text-emerald-700';
    if (s >= 6) return 'bg-blue-100 text-blue-700';
    if (s >= 4) return 'bg-amber-100 text-amber-700';
    return 'bg-red-100 text-red-700';
  }

  function overallLabel(s: number | null) {
    if (s === null) return 'SEM DADOS';
    if (s >= 8) return 'SAUDÁVEL';
    if (s >= 6) return 'BOM';
    if (s >= 4) return 'REGULAR';
    return 'ATENÇÃO';
  }

  function overallColor(s: number | null) {
    if (s === null) return 'text-gray-500';
    if (s >= 8) return 'text-emerald-600';
    if (s >= 6) return 'text-blue-600';
    if (s >= 4) return 'text-amber-600';
    return 'text-red-600';
  }

  function overallRingColor(s: number | null) {
    if (s === null) return 'stroke-gray-200';
    if (s >= 8) return 'stroke-emerald-500';
    if (s >= 6) return 'stroke-blue-500';
    if (s >= 4) return 'stroke-amber-500';
    return 'stroke-red-500';
  }

  // ---------------------------------------------------------------------------
  // Bar chart helpers (CSS-based)
  // ---------------------------------------------------------------------------

  $: trendMax = trend
    ? Math.max(...trend.months.map((m) => m.paid + m.pending + m.overdue), 1)
    : 1;

  function barPct(v: number, max: number) {
    return `${Math.round((v / max) * 100)}%`;
  }
</script>

<svelte:head>
  <title>Dashboard — MyDojo</title>
</svelte:head>

<div class="space-y-6">

  <!-- ====================================================================== -->
  <!-- Cabeçalho                                                               -->
  <!-- ====================================================================== -->
  <div class="flex items-start justify-between">
    <div>
      <h1 class="text-2xl font-bold text-gray-900">Dashboard</h1>
      <p class="mt-0.5 text-sm text-gray-500">Resumo das mensalidades em {currentMonthLabel}</p>
    </div>
    <p class="text-sm text-gray-400">
      {_now.toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' })}
    </p>
  </div>

  <!-- ====================================================================== -->
  <!-- Atalhos rápidos — destinos mais acessados no dia-a-dia                  -->
  <!-- ====================================================================== -->
  {#if isOwnerOrAdmin}
    <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <a
        href="/app/students"
        class="rounded-xl bg-white p-4 ring-1 ring-gray-100 transition hover:ring-blue-200 hover:shadow-md"
      >
        <div class="flex items-center gap-3">
          <div class="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg bg-blue-50">
            <svg class="h-5 w-5 text-blue-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z"/>
            </svg>
          </div>
          <div class="min-w-0">
            <p class="text-sm font-semibold text-gray-900">Alunos</p>
            <p class="text-xs text-gray-500">Gerenciar e visualizar</p>
          </div>
        </div>
      </a>

      <a
        href="/app/schedule"
        class="rounded-xl bg-white p-4 ring-1 ring-gray-100 transition hover:ring-amber-200 hover:shadow-md"
      >
        <div class="flex items-center gap-3">
          <div class="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg bg-amber-50">
            <svg class="h-5 w-5 text-amber-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"/>
            </svg>
          </div>
          <div class="min-w-0">
            <p class="text-sm font-semibold text-gray-900">Agenda</p>
            <p class="text-xs text-gray-500">Aulas e horários</p>
          </div>
        </div>
      </a>

      <a
        href="/app/financial"
        class="rounded-xl bg-white p-4 ring-1 ring-gray-100 transition hover:ring-emerald-200 hover:shadow-md"
      >
        <div class="flex items-center gap-3">
          <div class="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg bg-emerald-50">
            <svg class="h-5 w-5 text-emerald-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
          </div>
          <div class="min-w-0">
            <p class="text-sm font-semibold text-gray-900">Mensalidades</p>
            <p class="text-xs text-gray-500">Cobranças e pagamentos</p>
          </div>
        </div>
      </a>

      <a
        href="/app/contracts"
        class="rounded-xl bg-white p-4 ring-1 ring-gray-100 transition hover:ring-indigo-200 hover:shadow-md"
      >
        <div class="flex items-center gap-3">
          <div class="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg bg-indigo-50">
            <svg class="h-5 w-5 text-indigo-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
            </svg>
          </div>
          <div class="min-w-0">
            <p class="text-sm font-semibold text-gray-900">Contratos</p>
            <p class="text-xs text-gray-500">Geração e assinatura</p>
          </div>
        </div>
      </a>
    </div>
  {/if}

  <!-- ====================================================================== -->
  <!-- Onboarding Checklist (OWNER/ADMIN — some quando todos os passos feitos) -->
  <!-- ====================================================================== -->
  {#if isOwnerOrAdmin}
    <OnboardingChecklist
      totalStudents={overview?.students.total ?? 0}
      totalInvoices={(overview?.financial.paid_count ?? 0) + (overview?.financial.pending_count ?? 0) + (overview?.financial.overdue_count ?? 0)}
    />
  {/if}

  <!-- Alerta de mensagens não lidas do Site Vitrine -->
  {#if isOwnerOrAdmin && unreadMessages.length > 0}
    <a
      href="/app/site?tab=messages"
      class="mb-6 flex items-center gap-3 rounded-xl border border-blue-200 bg-blue-50 px-5 py-4 transition hover:bg-blue-100"
    >
      <div class="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-full bg-blue-100">
        <svg class="h-5 w-5 text-blue-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"/>
        </svg>
      </div>
      <div class="flex-1">
        <p class="text-sm font-semibold text-blue-900">
          {unreadMessages.length} {unreadMessages.length === 1 ? 'mensagem nova' : 'mensagens novas'} do Site Vitrine
        </p>
        <p class="text-xs text-blue-600">Clique para ver e responder</p>
      </div>
      <svg class="h-4 w-4 flex-shrink-0 text-blue-400" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
      </svg>
    </a>
  {/if}

  <!-- ====================================================================== -->
  <!-- KPIs financeiros chave (OWNER/ADMIN)                                  -->
  <!-- ====================================================================== -->
  {#if isOwnerOrAdmin}
    <!-- Barra com toggle "ocultar valores". Mantém o botão sempre visível
         pra que o professor possa desfazer mesmo quando os blocos estão
         escondidos. -->
    <div class="flex items-center justify-between">
      <h2 class="text-xs font-semibold uppercase tracking-wider text-gray-500">
        Indicadores financeiros
      </h2>
      <button type="button" on:click={toggleFinancialPrivacy}
        class="flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-600 hover:bg-gray-50 transition"
        aria-pressed={financialHidden}>
        {#if financialHidden}
          <!-- eye-off (Heroicons) -->
          <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.878 9.878L3 3m6.878 6.878L21 21"/>
          </svg>
          Mostrar valores
        {:else}
          <!-- eye (Heroicons) -->
          <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/>
            <path stroke-linecap="round" stroke-linejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/>
          </svg>
          Ocultar valores
        {/if}
      </button>
    </div>
  {/if}

  {#if showFinancials}
    {#if loadingKpis}
      <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {#each Array(4) as _}
          <div class="h-20 animate-pulse rounded-xl bg-gray-100"></div>
        {/each}
      </div>
    {:else if kpis}
      <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">

        <!-- MRR -->
        <div class="rounded-xl bg-white p-4 ring-1 ring-gray-100">
          <p class="text-xs font-semibold uppercase tracking-wider text-gray-400">MRR</p>
          <p class="mt-1.5 text-xl font-bold text-gray-900">{fmtBrl(kpis.mrr)}</p>
          <p class="mt-0.5 text-xs text-gray-400">{kpis.active_students} aluno{kpis.active_students !== 1 ? 's' : ''} mensalistas</p>
        </div>

        <!-- Recebido no mês -->
        <div class="rounded-xl bg-white p-4 ring-1 ring-gray-100">
          <p class="text-xs font-semibold uppercase tracking-wider text-gray-400">Recebido</p>
          <p class="mt-1.5 text-xl font-bold text-emerald-600">{fmtBrl(kpis.revenue_received)}</p>
          <p class="mt-0.5 text-xs text-gray-400">no mês corrente</p>
        </div>

        <!-- Previsto no mês -->
        <div class="rounded-xl bg-white p-4 ring-1 ring-gray-100">
          <p class="text-xs font-semibold uppercase tracking-wider text-gray-400">Previsto</p>
          <p class="mt-1.5 text-xl font-bold text-amber-600">{fmtBrl(kpis.revenue_expected)}</p>
          <p class="mt-0.5 text-xs text-gray-400">faturas pendentes do mês</p>
        </div>

        <!-- Taxa de inadimplência -->
        <div class="rounded-xl p-4 ring-1 {kpis.defaulter_rate > 0.1 ? 'bg-red-50 ring-red-200' : kpis.defaulter_rate > 0 ? 'bg-amber-50 ring-amber-200' : 'bg-emerald-50 ring-emerald-200'}">
          <p class="text-xs font-semibold uppercase tracking-wider {kpis.defaulter_rate > 0.1 ? 'text-red-500' : kpis.defaulter_rate > 0 ? 'text-amber-600' : 'text-emerald-600'}">Inadimplência</p>
          <p class="mt-1.5 text-xl font-bold {kpis.defaulter_rate > 0.1 ? 'text-red-700' : kpis.defaulter_rate > 0 ? 'text-amber-700' : 'text-emerald-700'}">
            {Math.round(kpis.defaulter_rate * 100)}%
          </p>
          <p class="mt-0.5 text-xs {kpis.defaulter_rate > 0.1 ? 'text-red-500' : kpis.defaulter_rate > 0 ? 'text-amber-600' : 'text-emerald-600'}">
            {kpis.defaulter_students} inadimplente{kpis.defaulter_students !== 1 ? 's' : ''}
            {#if kpis.overdue_amount > 0} · {fmtBrl(kpis.overdue_amount)} em aberto{/if}
          </p>
        </div>

      </div>
    {/if}
  {/if}

  <!-- ====================================================================== -->
  <!-- Bloco de métricas: ALUNOS | MENSALIDADES | FATURAMENTO                 -->
  <!-- ====================================================================== -->
  {#if loadingOverview}
    <div class="grid grid-cols-1 gap-4 {metricGridCols}">
      {#each Array(financialHidden && isOwnerOrAdmin ? 2 : 3) as _}
        <div class="h-48 animate-pulse rounded-xl bg-gray-100"></div>
      {/each}
    </div>
  {:else if errorOverview}
    <div class="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">
      {errorOverview}
    </div>
  {:else if overview}
    <div class="grid grid-cols-1 gap-4 {metricGridCols}">

      <!-- ALUNOS ---------------------------------------------------------- -->
      <div class="rounded-xl bg-white p-5 ring-1 ring-gray-100">
        <div class="mb-4 flex items-center gap-2">
          <span class="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50">
            <svg class="h-4 w-4 text-blue-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z" />
            </svg>
          </span>
          <h2 class="text-xs font-semibold uppercase tracking-wider text-gray-500">Alunos</h2>
        </div>

        <div class="space-y-3">
          <div class="flex items-center justify-between">
            <span class="text-sm text-gray-600">Total matrículas ativas</span>
            <span class="text-lg font-bold text-gray-900">{overview.students.active}</span>
          </div>
          <div class="flex items-center justify-between border-t border-gray-50 pt-3">
            <span class="text-sm text-gray-500">Para renovar</span>
            <span class="font-semibold text-amber-600">{overview.students.paused}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-sm text-gray-500">Inativos</span>
            <span class="font-semibold text-gray-400">{overview.students.inactive}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-sm text-gray-500">Novas matrículas</span>
            <span class="font-semibold text-emerald-600">+{overview.students.new_this_month}</span>
          </div>
          {#if overview.financial.defaulters_count > 0}
            <div class="flex items-center justify-between">
              <span class="text-sm text-gray-500">Inadimplentes</span>
              <span class="font-semibold text-red-600">{overview.financial.defaulters_count}</span>
            </div>
          {/if}
        </div>
      </div>

      <!-- MENSALIDADES ----------------------------------------------------- -->
      <div class="rounded-xl bg-white p-5 ring-1 ring-gray-100">
        <div class="mb-4 flex items-center gap-2">
          <span class="flex h-8 w-8 items-center justify-center rounded-lg bg-purple-50">
            <svg class="h-4 w-4 text-purple-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" />
            </svg>
          </span>
          <h2 class="text-xs font-semibold uppercase tracking-wider text-gray-500">Mensalidades</h2>
        </div>

        {#if isOwnerOrAdmin}
          <div class="space-y-3">
            <div class="flex items-center justify-between">
              <span class="text-sm text-gray-600">Recebidas</span>
              <div class="flex items-center gap-2">
                <span class="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-700">{overview.financial.paid_count}</span>
              </div>
            </div>
            <div class="flex items-center justify-between border-t border-gray-50 pt-3">
              <span class="text-sm text-gray-500">Previstas</span>
              <span class="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-700">{overview.financial.pending_count}</span>
            </div>
            <div class="flex items-center justify-between">
              <span class="text-sm text-gray-500">Vencidas</span>
              <span class="rounded-full {overview.financial.overdue_count > 0 ? 'bg-red-100 text-red-700' : 'bg-gray-100 text-gray-500'} px-2 py-0.5 text-xs font-semibold">{overview.financial.overdue_count}</span>
            </div>
            <div class="flex items-center justify-between border-t border-gray-50 pt-3">
              <span class="text-sm text-gray-500">Aulas realizadas</span>
              <span class="font-semibold text-gray-700">{overview.schedule.completed}</span>
            </div>
            <div class="flex items-center justify-between">
              <span class="text-sm text-gray-500">Frequência</span>
              <span class="font-semibold text-gray-700">{fmtPct(overview.schedule.attendance_rate)}</span>
            </div>
          </div>
        {:else}
          <p class="mt-4 text-sm text-gray-400">Disponível para administradores.</p>
        {/if}
      </div>

      <!-- FATURAMENTO ------------------------------------------------------ -->
      {#if showFinancials || !isOwnerOrAdmin}
        <div class="rounded-xl bg-white p-5 ring-1 ring-gray-100">
          <div class="mb-4 flex items-center gap-2">
            <span class="flex h-8 w-8 items-center justify-center rounded-lg bg-green-50">
              <svg class="h-4 w-4 text-green-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </span>
            <h2 class="text-xs font-semibold uppercase tracking-wider text-gray-500">Faturamento</h2>
          </div>

          {#if isOwnerOrAdmin}
            <div class="space-y-3">
              <div class="flex items-center justify-between">
                <span class="text-sm text-gray-600">Recebidas</span>
                <span class="font-semibold text-emerald-600">{fmtBrl(overview.financial.revenue_this_month)}</span>
              </div>
              <div class="flex items-center justify-between border-t border-gray-50 pt-3">
                <span class="text-sm text-gray-500">Previstas em dia</span>
                <span class="font-semibold text-amber-600">{fmtBrl(overview.financial.pending_this_month)}</span>
              </div>
              <div class="flex items-center justify-between">
                <span class="text-sm text-gray-500">Previstas atrasadas</span>
                <span class="font-semibold {overview.financial.overdue_total > 0 ? 'text-red-600' : 'text-gray-400'}">{fmtBrl(overview.financial.overdue_total)}</span>
              </div>
            </div>
          {:else}
            <p class="mt-4 text-sm text-gray-400">Disponível para administradores.</p>
          {/if}
        </div>
      {/if}

    </div>
  {/if}

  <!-- ====================================================================== -->
  <!-- Estatísticas de saúde                                                   -->
  <!-- ====================================================================== -->
  {#if !loadingOverview && overview && health}
    <div class="rounded-xl bg-white p-5 ring-1 ring-gray-100">
      <h2 class="mb-4 text-sm font-semibold text-gray-800">Estatísticas</h2>

      <div class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">

        <!-- Métricas individuais -->
        {#each health.metrics as metric}
          <div class="rounded-lg bg-gray-50 p-3 ring-1 ring-gray-100">
            <p class="text-xs text-gray-500 leading-tight">{metric.label}</p>
            <div class="mt-2 flex items-end justify-between gap-1">
              <span class="text-lg font-bold {metric.score !== null ? 'text-gray-900' : 'text-gray-400'}">
                {metric.score !== null ? metric.score : '—'}
              </span>
              <span class="text-xs text-gray-400">/10</span>
            </div>
            <span class="mt-1.5 inline-block rounded-full px-2 py-0.5 text-xs font-semibold {scoreBadge(metric.score)}">
              {scoreLabel(metric.score)}
            </span>
          </div>
        {/each}

        <!-- Card de score geral -->
        <div class="rounded-lg p-3 ring-1 {health.overall !== null && health.overall >= 8 ? 'bg-emerald-50 ring-emerald-200' : health.overall !== null && health.overall >= 6 ? 'bg-blue-50 ring-blue-200' : health.overall !== null && health.overall >= 4 ? 'bg-amber-50 ring-amber-200' : 'bg-red-50 ring-red-200'}">
          <p class="text-xs font-semibold uppercase tracking-wider {overallColor(health.overall)}">{overallLabel(health.overall)}</p>
          <div class="mt-2 flex items-end gap-1">
            <span class="text-2xl font-bold {overallColor(health.overall)}">
              {health.overall ?? '—'}
            </span>
            <span class="mb-0.5 text-xs {overallColor(health.overall)}">/10</span>
          </div>
          <!-- Mini progress bar -->
          <div class="mt-2 h-1.5 w-full rounded-full bg-white/60">
            <div
              class="h-1.5 rounded-full transition-all {health.overall !== null && health.overall >= 8 ? 'bg-emerald-500' : health.overall !== null && health.overall >= 6 ? 'bg-blue-500' : health.overall !== null && health.overall >= 4 ? 'bg-amber-500' : 'bg-red-500'}"
              style="width: {health.overall !== null ? (health.overall / 10 * 100) : 0}%"
            ></div>
          </div>
        </div>

      </div>
    </div>
  {/if}

  <!-- ====================================================================== -->
  <!-- Aulas de hoje + Top alunos                                              -->
  <!-- ====================================================================== -->
  {#if !loadingOverview && overview}
    <div class="grid grid-cols-1 gap-4 lg:grid-cols-3">

      <!-- Aulas de hoje (2/3) -->
      <div class="lg:col-span-2 rounded-xl bg-white p-5 ring-1 ring-gray-100">
        <div class="flex items-center justify-between">
          <h2 class="text-sm font-semibold text-gray-800">Aulas de hoje</h2>
          {#if overview.schedule.scheduled_remaining > 0}
            <span class="rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-600">
              {overview.schedule.scheduled_remaining} restante{overview.schedule.scheduled_remaining !== 1 ? 's' : ''}
            </span>
          {/if}
        </div>

        {#if overview.upcoming_today.length === 0}
          <div class="mt-6 flex flex-col items-center gap-2 py-8 text-center">
            <svg class="h-10 w-10 text-gray-200" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M6.75 3v2.25M17.25 3v2.25M3 18.75V7.5a2.25 2.25 0 012.25-2.25h13.5A2.25 2.25 0 0121 7.5v11.25m-18 0A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75m-18 0v-7.5A2.25 2.25 0 015.25 9h13.5A2.25 2.25 0 0121 11.25v7.5" />
            </svg>
            <p class="text-sm text-gray-400">Nenhuma aula agendada para hoje</p>
          </div>
        {:else}
          <ul class="mt-4 divide-y divide-gray-50">
            {#each overview.upcoming_today as lesson}
              <li class="flex items-center gap-4 py-3">
                <div class="w-12 flex-shrink-0 text-center">
                  <span class="text-sm font-semibold text-blue-600">{fmtTime(lesson.scheduled_at)}</span>
                </div>
                <div class="h-8 w-0.5 flex-shrink-0 rounded-full bg-blue-100"></div>
                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-2">
                    <p class="truncate text-sm font-medium text-gray-900">{lesson.student_name}</p>
                    {#if !lesson.recurrence_group_id}
                      <!-- Badge "Avulsa": destaca aulas fora da agenda fixa.
                           Padrão (série recorrente) fica sem badge pra não
                           poluir — o destaque é na exceção, não na rotina. -->
                      <span class="flex-shrink-0 rounded-full bg-blue-100 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-blue-700">
                        Avulsa
                      </span>
                    {/if}
                  </div>
                  <p class="text-xs text-gray-400">
                    {lessonTypeLabel(lesson.lesson_type)} · {lesson.duration_minutes} min
                  </p>
                </div>
              </li>
            {/each}
          </ul>
        {/if}
      </div>

      <!-- Top alunos (1/3) -->
      <div class="rounded-xl bg-white p-5 ring-1 ring-gray-100">
        <h2 class="text-sm font-semibold text-gray-800">Top alunos — 30 dias</h2>

        {#if !isOwnerOrAdmin}
          <p class="mt-4 text-sm text-gray-400">Disponível para administradores.</p>
        {:else if loadingCharts}
          <div class="mt-4 space-y-3">
            {#each Array(5) as _}
              <div class="h-4 animate-pulse rounded bg-gray-100"></div>
            {/each}
          </div>
        {:else if scheduleBreakdown}
          {#if scheduleBreakdown.top_students.length === 0}
            <p class="mt-4 text-sm text-gray-400">Sem dados neste período.</p>
          {:else}
            {@const maxLessons = scheduleBreakdown.top_students[0].lessons_count}
            <ol class="mt-4 space-y-3">
              {#each scheduleBreakdown.top_students as student, i}
                <li class="flex items-center gap-3">
                  <span class="w-5 flex-shrink-0 text-center text-xs font-semibold text-gray-400">{i + 1}</span>
                  <div class="min-w-0 flex-1">
                    <div class="flex items-center justify-between mb-1">
                      <span class="truncate text-sm font-medium text-gray-800">{student.student_name}</span>
                      <span class="ml-2 flex-shrink-0 text-xs text-gray-400">{student.lessons_count}</span>
                    </div>
                    <div class="h-1.5 rounded-full bg-gray-100">
                      <div
                        class="h-1.5 rounded-full bg-blue-500 transition-all"
                        style="width: {barPct(student.lessons_count, maxLessons)}"
                      ></div>
                    </div>
                  </div>
                </li>
              {/each}
            </ol>
          {/if}
        {/if}
      </div>

    </div>
  {/if}

  <!-- ====================================================================== -->
  <!-- Tendência financeira (OWNER/ADMIN)                                      -->
  <!-- ====================================================================== -->
  {#if showFinancials}
    <div class="rounded-xl bg-white p-5 ring-1 ring-gray-100">
      <div class="flex items-center justify-between">
        <h2 class="text-sm font-semibold text-gray-800">Tendência financeira — 6 meses</h2>
        <div class="flex items-center gap-3 text-xs text-gray-400">
          <span class="flex items-center gap-1"><span class="inline-block h-2 w-2 rounded-full bg-emerald-500"></span>Recebido</span>
          <span class="flex items-center gap-1"><span class="inline-block h-2 w-2 rounded-full bg-amber-400"></span>Pendente</span>
          <span class="flex items-center gap-1"><span class="inline-block h-2 w-2 rounded-full bg-red-400"></span>Vencido</span>
        </div>
      </div>

      {#if loadingCharts}
        <div class="mt-4 h-40 animate-pulse rounded-lg bg-gray-50"></div>
      {:else if !trend || trend.months.every(m => m.paid === 0 && m.pending === 0 && m.overdue === 0)}
        <div class="mt-6 flex h-40 flex-col items-center justify-center rounded-lg bg-gray-50 text-center px-4">
          <p class="text-sm font-medium text-gray-500">Ainda não há dados suficientes</p>
          <p class="mt-1 text-xs text-gray-400">
            Quando houver mensalidades pagas, pendentes ou vencidas nos últimos 6 meses, o gráfico aparece aqui.
          </p>
        </div>
      {:else}
        <div class="mt-6 flex items-end gap-2" style="height: 160px">
          {#each trend.months as month}
            {@const total = month.paid + month.pending + month.overdue}
            <div class="flex flex-1 flex-col items-center gap-1">
              <div class="flex w-full flex-col-reverse gap-px" style="height: 130px">
                {#if month.paid > 0}
                  <div class="w-full rounded-sm bg-emerald-500" style="height: {barPct(month.paid, trendMax)}" title="Recebido: {fmtBrl(month.paid)}"></div>
                {/if}
                {#if month.pending > 0}
                  <div class="w-full bg-amber-400" style="height: {barPct(month.pending, trendMax)}" title="Pendente: {fmtBrl(month.pending)}"></div>
                {/if}
                {#if month.overdue > 0}
                  <div class="w-full rounded-t-sm bg-red-400" style="height: {barPct(month.overdue, trendMax)}" title="Vencido: {fmtBrl(month.overdue)}"></div>
                {/if}
                {#if total === 0}
                  <div class="w-full rounded-sm bg-gray-100" style="height: 4px"></div>
                {/if}
              </div>
              <span class="text-xs text-gray-400">{fmtMonth(month.month)}</span>
            </div>
          {/each}
        </div>
      {/if}
    </div>

    <!-- Distribuição de alunos -------------------------------------------- -->
    {#if !loadingCharts && studentBreakdown}
      <div class="grid grid-cols-1 gap-4 md:grid-cols-3">

        <!-- Por faixa -->
        <div class="rounded-xl bg-white p-5 ring-1 ring-gray-100">
          <h2 class="text-sm font-semibold text-gray-800">Por faixa</h2>
          {#if studentBreakdown.by_belt.length === 0}
            <p class="mt-4 text-sm text-gray-400">Sem dados.</p>
          {:else}
            {@const maxCount = Math.max(...studentBreakdown.by_belt.map(d => d.count), 1)}
            <ul class="mt-4 space-y-2">
              {#each studentBreakdown.by_belt as item}
                <li class="flex items-center gap-2">
                  <span class="w-20 flex-shrink-0 truncate text-xs font-medium text-gray-600 capitalize">{item.belt}</span>
                  <div class="h-2 flex-1 rounded-full bg-gray-100">
                    <div class="h-2 rounded-full bg-blue-500" style="width: {barPct(item.count, maxCount)}"></div>
                  </div>
                  <span class="w-4 flex-shrink-0 text-right text-xs text-gray-400">{item.count}</span>
                </li>
              {/each}
            </ul>
          {/if}
        </div>

        <!-- Por modalidade -->
        <div class="rounded-xl bg-white p-5 ring-1 ring-gray-100">
          <h2 class="text-sm font-semibold text-gray-800">Por modalidade</h2>
          {#if studentBreakdown.by_modality.length === 0}
            <p class="mt-4 text-sm text-gray-400">Sem dados.</p>
          {:else}
            {@const maxCount = Math.max(...studentBreakdown.by_modality.map(d => d.count), 1)}
            <ul class="mt-4 space-y-2">
              {#each studentBreakdown.by_modality as item}
                <li class="flex items-center gap-2">
                  <span class="flex-1 min-w-0 truncate text-xs font-medium text-gray-600 capitalize">{item.modality}</span>
                  <div class="h-2 w-24 flex-shrink-0 rounded-full bg-gray-100">
                    <div class="h-2 rounded-full bg-purple-500" style="width: {barPct(item.count, maxCount)}"></div>
                  </div>
                  <span class="w-4 flex-shrink-0 text-right text-xs text-gray-400">{item.count}</span>
                </li>
              {/each}
            </ul>
          {/if}
        </div>

        <!-- Por contrato -->
        <div class="rounded-xl bg-white p-5 ring-1 ring-gray-100">
          <h2 class="text-sm font-semibold text-gray-800">Por contrato</h2>
          {#if studentBreakdown.by_contract_type.length === 0}
            <p class="mt-4 text-sm text-gray-400">Sem dados.</p>
          {:else}
            {@const maxCount = Math.max(...studentBreakdown.by_contract_type.map(d => d.count), 1)}
            <ul class="mt-4 space-y-2">
              {#each studentBreakdown.by_contract_type as item}
                <li class="flex items-center gap-2">
                  <span class="flex-1 min-w-0 truncate text-xs font-medium text-gray-600">
                    {CONTRACT_TYPE_LABELS[item.contract_type] ?? item.contract_type}
                  </span>
                  <div class="h-2 w-24 flex-shrink-0 rounded-full bg-gray-100">
                    <div class="h-2 rounded-full bg-emerald-500" style="width: {barPct(item.count, maxCount)}"></div>
                  </div>
                  <span class="w-4 flex-shrink-0 text-right text-xs text-gray-400">{item.count}</span>
                </li>
              {/each}
            </ul>
          {/if}
        </div>

      </div>
    {/if}
  {/if}

  <!-- ======================================================================
       Saúde operacional (só OWNER/ADMIN)
       ====================================================================== -->
  <!-- ======================================================================
       Contratos próximos do vencimento (só OWNER/ADMIN)
       ====================================================================== -->
  {#if isOwnerOrAdmin && (loadingExpiring || expiringContracts.length > 0)}
    <div>
      <h2 class="mb-3 text-xs font-semibold uppercase tracking-wider text-gray-400">Contratos próximos do vencimento</h2>
      {#if loadingExpiring}
        <div class="flex items-center gap-2 py-4 text-sm text-gray-400">
          <span class="h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-orange-500"></span>
          Carregando...
        </div>
      {:else}
        <div class="rounded-xl bg-white ring-1 ring-gray-100 divide-y divide-gray-50">
          {#each expiringContracts as c}
            {@const days = c.days_until_expiry ?? 0}
            <div class="flex items-center justify-between px-4 py-3">
              <div class="min-w-0">
                <a href="/app/contracts/{c.id}" class="text-sm font-medium text-gray-800 hover:text-blue-600 truncate block">
                  {c.student_name ?? '—'} — {c.title}
                </a>
                <p class="mt-0.5 text-xs {days <= 7 ? 'text-red-500 font-semibold' : 'text-orange-500'}">
                  Vence em {days} dia{days !== 1 ? 's' : ''}
                  ({c.valid_until ? new Date(c.valid_until + 'T00:00:00').toLocaleDateString('pt-BR') : ''})
                </p>
              </div>
              <span class="ml-3 shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold {CONTRACT_STATUS_COLORS[c.status]}">
                {CONTRACT_STATUS_LABELS[c.status]}
              </span>
            </div>
          {/each}
        </div>
        <div class="mt-2 text-right">
          <a href="/app/contracts" class="text-xs text-blue-600 hover:underline">Ver todos os contratos →</a>
        </div>
      {/if}
    </div>
  {/if}

  {#if isOwnerOrAdmin && enrollmentHealth}
    <div>
      <h2 class="mb-3 text-xs font-semibold uppercase tracking-wider text-gray-400">Saúde da base de alunos</h2>
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">

        <!-- Card: Sem matrícula -->
        <div class="rounded-xl bg-white p-5 ring-1 ring-gray-100">
          <div class="flex items-start justify-between">
            <div>
              <p class="text-xs font-semibold uppercase tracking-wide text-gray-400">Sem matrícula</p>
              <p class="mt-1 text-3xl font-bold {enrollmentHealth.without_enrollment > 0 ? 'text-red-600' : 'text-emerald-600'}">
                {enrollmentHealth.without_enrollment}
              </p>
              <p class="mt-0.5 text-xs text-gray-500">de {enrollmentHealth.total} aluno{enrollmentHealth.total !== 1 ? 's' : ''} cadastrado{enrollmentHealth.total !== 1 ? 's' : ''}</p>
            </div>
            <span class="flex h-10 w-10 items-center justify-center rounded-xl
                         {enrollmentHealth.without_enrollment > 0 ? 'bg-red-50' : 'bg-emerald-50'}">
              <svg class="h-5 w-5 {enrollmentHealth.without_enrollment > 0 ? 'text-red-500' : 'text-emerald-500'}"
                   fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round"
                      d="M18 9v3m0 0v3m0-3h3m-3 0h-3m-2-5a4 4 0 11-8 0 4 4 0 018 0zM3 20a6 6 0 0112 0v1H3v-1z" />
              </svg>
            </span>
          </div>
          <div class="mt-4 h-1.5 w-full overflow-hidden rounded-full bg-gray-100">
            <div class="h-full rounded-full transition-all
                        {enrollmentHealth.without_enrollment > 0 ? 'bg-red-400' : 'bg-emerald-400'}"
                 style="width: {enrollPct}%"></div>
          </div>
          <div class="mt-1.5 flex items-center justify-between text-xs text-gray-400">
            <span>{enrollPct}% sem matrícula</span>
            {#if enrollmentHealth.without_enrollment > 0}
              <a href="/app/students" class="font-medium text-blue-600 hover:underline">Ver alunos →</a>
            {/if}
          </div>
        </div>

        <!-- Card: Ativos sem aula agendada -->
        <div class="rounded-xl bg-white p-5 ring-1 ring-gray-100">
          <div class="flex items-start justify-between">
            <div>
              <p class="text-xs font-semibold uppercase tracking-wide text-gray-400">Sem aula agendada</p>
              <p class="mt-1 text-3xl font-bold {enrollmentHealth.without_schedule > 0 ? 'text-amber-600' : 'text-emerald-600'}">
                {enrollmentHealth.without_schedule}
              </p>
              <p class="mt-0.5 text-xs text-gray-500">de {enrollmentHealth.active} aluno{enrollmentHealth.active !== 1 ? 's' : ''} ativo{enrollmentHealth.active !== 1 ? 's' : ''} (próximos 30 dias)</p>
            </div>
            <span class="flex h-10 w-10 items-center justify-center rounded-xl
                         {enrollmentHealth.without_schedule > 0 ? 'bg-amber-50' : 'bg-emerald-50'}">
              <svg class="h-5 w-5 {enrollmentHealth.without_schedule > 0 ? 'text-amber-500' : 'text-emerald-500'}"
                   fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round"
                      d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
            </span>
          </div>
          <div class="mt-4 h-1.5 w-full overflow-hidden rounded-full bg-gray-100">
            <div class="h-full rounded-full transition-all
                        {enrollmentHealth.without_schedule > 0 ? 'bg-amber-400' : 'bg-emerald-400'}"
                 style="width: {schedulePct}%"></div>
          </div>
          <div class="mt-1.5 flex items-center justify-between text-xs text-gray-400">
            <span>{schedulePct}% sem agenda</span>
            {#if enrollmentHealth.without_schedule > 0}
              <a href="/app/schedule" class="font-medium text-blue-600 hover:underline">Ir para agenda →</a>
            {/if}
          </div>
        </div>

        <!-- Card: Sem contrato -->
        <div class="rounded-xl bg-white p-5 ring-1 ring-gray-100">
          <div class="flex items-start justify-between">
            <div>
              <p class="text-xs font-semibold uppercase tracking-wide text-gray-400">Sem contrato ativo</p>
              <p class="mt-1 text-3xl font-bold {(enrollmentHealth.without_contract ?? 0) > 0 ? 'text-orange-600' : 'text-emerald-600'}">
                {enrollmentHealth.without_contract ?? 0}
              </p>
              <p class="mt-0.5 text-xs text-gray-500">de {enrollmentHealth.active} aluno{enrollmentHealth.active !== 1 ? 's' : ''} ativo{enrollmentHealth.active !== 1 ? 's' : ''}</p>
            </div>
            <span class="flex h-10 w-10 items-center justify-center rounded-xl
                         {(enrollmentHealth.without_contract ?? 0) > 0 ? 'bg-orange-50' : 'bg-emerald-50'}">
              <svg class="h-5 w-5 {(enrollmentHealth.without_contract ?? 0) > 0 ? 'text-orange-500' : 'text-emerald-500'}"
                   fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round"
                      d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
              </svg>
            </span>
          </div>
          <div class="mt-4 h-1.5 w-full overflow-hidden rounded-full bg-gray-100">
            <div class="h-full rounded-full transition-all
                        {(enrollmentHealth.without_contract ?? 0) > 0 ? 'bg-orange-400' : 'bg-emerald-400'}"
                 style="width: {contractPct}%"></div>
          </div>
          <div class="mt-1.5 flex items-center justify-between text-xs text-gray-400">
            <span>{contractPct}% sem contrato</span>
            {#if (enrollmentHealth.without_contract ?? 0) > 0}
              <a href="/app/contracts" class="font-medium text-orange-600 hover:underline">Ver contratos →</a>
            {/if}
          </div>
        </div>

      </div>
    </div>
  {/if}

  <!-- ======================================================================
       Alertas operacionais (OWNER/ADMIN)
       ====================================================================== -->
  {#if isOwnerOrAdmin && alerts}
    {@const hasAlerts = alerts.defaulters.length > 0 || alerts.invoices_due_soon.length > 0 || alerts.students_without_lesson.length > 0 || alerts.contracts_expiring.length > 0}
    {#if hasAlerts}
      <div>
        <h2 class="mb-3 text-xs font-semibold uppercase tracking-wider text-gray-400">Alertas operacionais</h2>
        <div class="grid grid-cols-1 gap-4 md:grid-cols-3">

          <!-- Inadimplentes -->
          {#if alerts.defaulters.length > 0}
            <div class="rounded-xl bg-white ring-1 ring-red-200">
              <div class="flex items-center justify-between border-b border-red-100 px-4 py-3">
                <div class="flex items-center gap-2">
                  <span class="flex h-6 w-6 items-center justify-center rounded-md bg-red-100">
                    <svg class="h-3.5 w-3.5 text-red-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" />
                    </svg>
                  </span>
                  <h3 class="text-xs font-semibold text-red-700">Inadimplentes</h3>
                </div>
                <span class="rounded-full bg-red-100 px-2 py-0.5 text-xs font-bold text-red-700">{alerts.defaulters.length}</span>
              </div>
              <ul class="divide-y divide-gray-50 max-h-48 overflow-y-auto">
                {#each alerts.defaulters as s}
                  <li class="flex items-center justify-between px-4 py-2.5">
                    <div class="min-w-0">
                      <a href="/app/students/{s.student_id}" class="block truncate text-sm font-medium text-gray-800 hover:text-blue-600">{s.student_name}</a>
                      {#if s.email}
                        <p class="truncate text-xs text-gray-400">{s.email}</p>
                      {/if}
                    </div>
                    <a href="/app/financial?student={s.student_id}" class="ml-3 shrink-0 text-xs font-medium text-red-600 hover:underline">Ver faturas</a>
                  </li>
                {/each}
              </ul>
            </div>
          {/if}

          <!-- Faturas vencendo hoje/amanhã -->
          {#if alerts.invoices_due_soon.length > 0}
            <div class="rounded-xl bg-white ring-1 ring-amber-200">
              <div class="flex items-center justify-between border-b border-amber-100 px-4 py-3">
                <div class="flex items-center gap-2">
                  <span class="flex h-6 w-6 items-center justify-center rounded-md bg-amber-100">
                    <svg class="h-3.5 w-3.5 text-amber-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M12 6v6h4.5m4.5 0a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                  </span>
                  <h3 class="text-xs font-semibold text-amber-700">Vencem hoje/amanhã</h3>
                </div>
                <span class="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-bold text-amber-700">{alerts.invoices_due_soon.length}</span>
              </div>
              <ul class="divide-y divide-gray-50 max-h-48 overflow-y-auto">
                {#each alerts.invoices_due_soon as inv}
                  <li class="flex items-center justify-between px-4 py-2.5">
                    <div class="min-w-0">
                      <a href="/app/students/{inv.student_id}" class="block truncate text-sm font-medium text-gray-800 hover:text-blue-600">{inv.student_name}</a>
                      <p class="text-xs {inv.due_date === todayIso ? 'text-red-500 font-semibold' : 'text-amber-600'}">
                        {#if showFinancials}{fmtBrl(inv.amount)} · {/if}{inv.due_date === todayIso ? 'vence hoje' : 'vence amanhã'}
                      </p>
                    </div>
                    <a href="/app/financial" class="ml-3 shrink-0 text-xs font-medium text-amber-600 hover:underline">Mensalidades</a>
                  </li>
                {/each}
              </ul>
            </div>
          {/if}

          <!-- Alunos sem aula recente -->
          {#if alerts.students_without_lesson.length > 0}
            <div class="rounded-xl bg-white ring-1 ring-gray-200">
              <div class="flex items-center justify-between border-b border-gray-100 px-4 py-3">
                <div class="flex items-center gap-2">
                  <span class="flex h-6 w-6 items-center justify-center rounded-md bg-gray-100">
                    <svg class="h-3.5 w-3.5 text-gray-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M6.75 3v2.25M17.25 3v2.25M3 18.75V7.5a2.25 2.25 0 012.25-2.25h13.5A2.25 2.25 0 0121 7.5v11.25m-18 0A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75m-18 0v-7.5A2.25 2.25 0 015.25 9h13.5A2.25 2.25 0 0121 11.25v7.5" />
                    </svg>
                  </span>
                  <h3 class="text-xs font-semibold text-gray-600">Sem aula há 7+ dias</h3>
                </div>
                <span class="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-bold text-gray-600">{alerts.students_without_lesson.length}</span>
              </div>
              <ul class="divide-y divide-gray-50 max-h-48 overflow-y-auto">
                {#each alerts.students_without_lesson as s}
                  <li class="flex items-center justify-between px-4 py-2.5">
                    <a href="/app/students/{s.student_id}" class="block truncate text-sm font-medium text-gray-800 hover:text-blue-600">{s.student_name}</a>
                    <span class="ml-3 shrink-0 text-xs text-gray-400">
                      {#if s.days_since_last_lesson === null}nunca teve aula{:else}{s.days_since_last_lesson}d atrás{/if}
                    </span>
                  </li>
                {/each}
              </ul>
              {#if alerts.students_without_lesson.length > 0}
                <div class="border-t border-gray-50 px-4 py-2 text-right">
                  <a href="/app/schedule" class="text-xs text-blue-600 hover:underline">Ir para agenda →</a>
                </div>
              {/if}
            </div>
          {/if}

        </div>
      </div>
    {/if}
  {/if}

  <!-- ======================================================================
       Aniversariantes do mês
       ====================================================================== -->
  <div class="mt-6 rounded-xl bg-white p-5 ring-1 ring-gray-100">

    <!-- Cabeçalho -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2">
        <span class="text-lg">🎂</span>
        <h2 class="text-sm font-semibold text-gray-800">Aniversariantes</h2>
        {#if !loadingBirthdays}
          <span class="rounded-full bg-blue-50 px-2 py-0.5 text-xs font-medium text-blue-600">
            {birthdays.length}
          </span>
        {/if}
      </div>

      <!-- Navegador de mês -->
      <div class="flex items-center gap-1">
        <button
          on:click={() => { birthdayMonth = birthdayMonth === 1 ? 12 : birthdayMonth - 1; }}
          class="flex h-7 w-7 items-center justify-center rounded-lg border border-gray-200 text-gray-500 hover:bg-gray-50 transition text-xs"
        >&lsaquo;</button>
        <span class="min-w-[80px] text-center text-xs font-medium text-gray-700">
          {PT_MONTHS[birthdayMonth - 1]}
        </span>
        <button
          on:click={() => { birthdayMonth = birthdayMonth === 12 ? 1 : birthdayMonth + 1; }}
          class="flex h-7 w-7 items-center justify-center rounded-lg border border-gray-200 text-gray-500 hover:bg-gray-50 transition text-xs"
        >&rsaquo;</button>
      </div>
    </div>

    <!-- Lista -->
    {#if loadingBirthdays}
      <div class="mt-4 space-y-2">
        {#each [0,1,2] as _}
          <div class="h-12 animate-pulse rounded-lg bg-gray-100"></div>
        {/each}
      </div>

    {:else if birthdays.length === 0}
      <div class="mt-6 flex flex-col items-center gap-2 pb-2 text-center">
        <span class="text-3xl">🎈</span>
        <p class="text-sm text-gray-400">Nenhum aniversariante em {PT_MONTHS[birthdayMonth - 1]}.</p>
      </div>

    {:else}
      <ul class="mt-4 divide-y divide-gray-50">
        {#each birthdays as s (s.id)}
          {@const today = isToday(s.birth_date)}
          {@const age = birthdayAge(s.birth_date)}
          {@const day = birthdayDay(s.birth_date)}
          <li class="flex items-center gap-3 py-2.5 {today ? 'rounded-lg bg-amber-50 px-2 -mx-2' : ''}">

            <!-- Dia -->
            <div class="flex h-10 w-10 flex-shrink-0 flex-col items-center justify-center rounded-lg
                        {today ? 'bg-amber-400 text-white' : 'bg-gray-100 text-gray-600'}">
              <span class="text-sm font-bold leading-none">{day}</span>
              <span class="text-[10px] leading-none opacity-75">{PT_MONTHS_SHORT[birthdayMonth - 1]}</span>
            </div>

            <!-- Nome + info -->
            <div class="min-w-0 flex-1">
              <p class="truncate text-sm font-medium text-gray-800">
                {s.full_name}
                {#if today}<span class="ml-1 text-amber-500">🎉</span>{/if}
              </p>
              <p class="text-xs text-gray-400">
                {#if age !== null}{age} anos{/if}
                {#if age !== null && (s.phone || s.responsible_phone)} · {/if}
                {#if s.phone}{s.phone}{:else if s.responsible_phone}Resp: {s.responsible_phone}{:else}Sem telefone{/if}
              </p>
            </div>

            <!-- Botão WhatsApp -->
            <a
              href={birthdayWhatsApp(s)}
              target="_blank" rel="noopener noreferrer"
              title="Enviar parabéns via WhatsApp"
              class="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg transition
                     {s.phone || s.responsible_phone
                       ? 'bg-green-500 text-white hover:bg-green-600'
                       : 'bg-gray-100 text-gray-400 cursor-not-allowed pointer-events-none'}"
            >
              <svg class="h-4 w-4" viewBox="0 0 24 24" fill="currentColor">
                <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347z"/>
                <path d="M11.99 2C6.47 2 2 6.477 2 12c0 1.99.524 3.859 1.442 5.475L2 22l4.644-1.42A9.952 9.952 0 0011.99 22C17.522 22 22 17.523 22 12S17.522 2 11.99 2zm.01 18c-1.66 0-3.218-.45-4.554-1.232l-.327-.194-3.384 1.035 1.001-3.362-.213-.346A7.94 7.94 0 014 12c0-4.418 3.582-8 8-8s8 3.582 8 8-3.582 8-8 8z"/>
              </svg>
            </a>

          </li>
        {/each}
      </ul>
    {/if}

  </div>

</div>
