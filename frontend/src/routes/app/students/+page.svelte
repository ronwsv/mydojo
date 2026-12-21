<script lang="ts">
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { currentUser } from '$lib/stores/auth';
  import {
    listStudents, getStudentStats, getStudent, archiveStudent, reactivateStudent, getBirthdays,
    LANGUAGE_LABELS, STATUS_LABELS,
    type StudentList, type StudentRead, type StudentStats,
    type StudentStatus, type Language, type LanguageLevel,
    type BirthdayStudent,
  } from '$lib/api/students';
  import { api } from '$lib/api/client';
  import StudentDrawer from '$lib/components/students/StudentDrawer.svelte';
  import StudentForm from '$lib/components/students/StudentForm.svelte';
  import RowActionsMenu from '$lib/components/shared/RowActionsMenu.svelte';
  import Paginator from '$lib/components/shared/Paginator.svelte';

  // ---------------------------------------------------------------------------
  // Estado principal
  // ---------------------------------------------------------------------------

  let students: StudentList[] = [];
  let totalStudents = 0;
  let skip = 0;
  let limit = 50;
  let stats: StudentStats | null = null;
  let loading = true;
  let error = '';

  let todayBirthdays: BirthdayStudent[] = [];
  let birthdayBannerDismissed = false;

  // Balão explicativo sobre como ativar alunos do auto-cadastro.
  // - signupHintOpen: aberto/colapsado (estado UI, não persistido — abre/fecha
  //   com clique na sessão atual)
  // - signupHintHidden: "Já entendi" — esconde permanentemente via localStorage.
  const SIGNUP_HINT_KEY = 'bizcore_signup_hint_dismissed';
  let signupHintOpen = false;
  let signupHintHidden = false;

  let search = '';
  // 'archived' é um pseudo-status: muda o filtro do backend de
  // is_active=True pra is_active=False. Mantido no mesmo <select> de status
  // pra reusar UI e estado existente (loadStudentsFromFirst, paginação, etc).
  let statusFilter: StudentStatus | 'archived' | '' = '';
  let languageFilter: Language | '' = '';
  let levelFilter: LanguageLevel | '' = '';
  let searchTimer: ReturnType<typeof setTimeout>;

  $: viewingArchived = statusFilter === 'archived';

  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  // ---------------------------------------------------------------------------
  // Drawer
  // ---------------------------------------------------------------------------

  let selectedStudent: StudentRead | null = null;

  async function openDrawer(s: StudentList) {
    selectedStudent = null;
    try {
      selectedStudent = await getStudent(s.id);
    } catch { selectedStudent = s as unknown as StudentRead; }
  }

  function closeDrawer() { selectedStudent = null; }

  function handleDrawerEdit(e: CustomEvent<StudentRead>) { openStudentForm(e.detail); }
  function handleDrawerUpdated(e: CustomEvent<StudentRead>) {
    if (selectedStudent?.id === e.detail.id) selectedStudent = e.detail;
  }

  // ---------------------------------------------------------------------------
  // Modal de criação/edição
  // ---------------------------------------------------------------------------

  let showForm = false;
  let editingStudent: StudentRead | null = null;

  function openCreate() { editingStudent = null; showForm = true; }
  function openStudentForm(s: StudentRead) { editingStudent = s; showForm = true; }

  async function openEditFromList(s: StudentList) {
    try {
      const full = await getStudent(s.id);
      openStudentForm(full);
    } catch { /* ignora */ }
  }

  function handleFormSaved(e: CustomEvent<StudentRead>) {
    const saved = e.detail;
    if (editingStudent) {
      students = students.map(s => s.id === saved.id ? saved : s);
      if (selectedStudent?.id === saved.id) selectedStudent = saved;
    } else {
      students = [saved, ...students];
      loadStats();
    }
    showForm = false;
  }

  // ---------------------------------------------------------------------------
  // Arquivamento
  // ---------------------------------------------------------------------------

  let archiveTarget: StudentList | null = null;
  let archiving = false;

  async function handleArchive() {
    if (!archiveTarget) return;
    archiving = true;
    try {
      await archiveStudent(archiveTarget.id);
      students = students.filter(s => s.id !== archiveTarget!.id);
      if (selectedStudent?.id === archiveTarget.id) closeDrawer();
      await loadStats();
      archiveTarget = null;
    } catch { /* ignora */ }
    finally { archiving = false; }
  }

  // ---------------------------------------------------------------------------
  // Desarquivamento
  // ---------------------------------------------------------------------------

  let reactivateTarget: StudentList | null = null;
  let reactivating = false;

  async function handleReactivate() {
    if (!reactivateTarget) return;
    reactivating = true;
    try {
      await reactivateStudent(reactivateTarget.id);
      // Sai da lista atual (filtrada por arquivados). Se o usuário trocar
      // o filtro depois, vai ver o aluno reaparecer com status=INACTIVE
      // e o atalho "Ativar →" pro wizard de matrícula.
      students = students.filter(s => s.id !== reactivateTarget!.id);
      await loadStats();
      reactivateTarget = null;
    } catch { /* ignora */ }
    finally { reactivating = false; }
  }

  // Atualiza listagem após encerramento de vínculo via drawer.
  function handleDrawerTerminated() {
    loadStudents();
    loadStats();
  }

  // ---------------------------------------------------------------------------
  // Link de Auto Cadastro
  // ---------------------------------------------------------------------------

  interface SignupTokenInfo { token: string; signup_url: string; enabled: boolean; }
  let signupInfo: SignupTokenInfo | null = null;
  let signupLinkCopied = false;
  let signupLoading = false;

  async function loadSignupToken() {
    if ($currentUser?.role !== 'OWNER' && $currentUser?.role !== 'ADMIN') return;
    try {
      signupInfo = await api.get<SignupTokenInfo>('/api/v1/public/tenants/signup-token');
    } catch { /* não crítico */ }
  }

  async function copySignupLink() {
    if (!signupInfo) return;
    await navigator.clipboard.writeText(signupInfo.signup_url);
    signupLinkCopied = true;
    setTimeout(() => signupLinkCopied = false, 2500);
  }

  async function toggleSignup() {
    signupLoading = true;
    try {
      signupInfo = await api.patch<SignupTokenInfo>('/api/v1/public/tenants/signup-token/toggle', {});
    } catch { /* ignora */ } finally { signupLoading = false; }
  }

  async function regenerateToken() {
    if (!confirm('Gerar novo link invalida o link atual. Continuar?')) return;
    signupLoading = true;
    try {
      signupInfo = await api.post<SignupTokenInfo>('/api/v1/public/tenants/signup-token/regenerate', {});
    } catch { /* ignora */ } finally { signupLoading = false; }
  }

  // ---------------------------------------------------------------------------
  // Carga de dados
  // ---------------------------------------------------------------------------

  onMount(async () => {
    // Lê estado persistido do hint de auto-cadastro (se "Já entendi" foi clicado).
    if (typeof localStorage !== 'undefined') {
      signupHintHidden = localStorage.getItem(SIGNUP_HINT_KEY) === '1';
    }
    await Promise.all([loadStudents(), loadStats(), loadTodayBirthdays(), loadSignupToken()]);
  });

  function dismissSignupHint() {
    signupHintHidden = true;
    signupHintOpen = false;
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(SIGNUP_HINT_KEY, '1');
    }
  }

  async function loadStudents() {
    loading = true;
    error = '';
    try {
      const isArchived = statusFilter === 'archived';
      const page = await listStudents({
        search:   search || undefined,
        // statusFilter='archived' vira archived=true no client; status real
        // só é enviado pros outros valores. Mutuamente exclusivo no backend.
        status:   isArchived ? undefined : (statusFilter || undefined),
        archived: isArchived || undefined,
        language: languageFilter || undefined,
        level:    levelFilter || undefined,
        skip,
        limit,
      });
      students = page.items;
      totalStudents = page.total;
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar alunos.';
    } finally {
      loading = false;
    }
  }

  // Mudar filtro/search reseta paginação para a primeira página.
  function loadStudentsFromFirst() {
    skip = 0;
    loadStudents();
  }

  async function loadStats() {
    try { stats = await getStudentStats(); } catch { /* não crítico */ }
  }

  async function loadTodayBirthdays() {
    try {
      const today = new Date();
      const all = await getBirthdays(today.getMonth() + 1);
      const day = today.getDate();
      todayBirthdays = all.filter(b => parseInt(b.birth_date.split('-')[2]) === day);
    } catch { /* não crítico */ }
  }

  function onSearchInput() {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadStudentsFromFirst, 350);
  }

  // ---------------------------------------------------------------------------
  // Helpers visuais
  // ---------------------------------------------------------------------------

  const STATUS_COLORS: Record<StudentStatus, string> = {
    active:    'bg-green-100 text-green-700',
    paused:    'bg-amber-100 text-amber-700',
    defaulter: 'bg-red-100 text-red-700',
    inactive:  'bg-gray-100 text-gray-500',
  };

  function birthdayWA(b: BirthdayStudent): string {
    const raw  = (b.responsible_phone ?? b.phone ?? '').replace(/\D/g, '');
    const name = b.full_name.split(' ')[0];
    const msg  = `Olá! Hoje é aniversário de ${name}! Desejamos um feliz aniversário! 🎂🎉`;
    return raw.length >= 10 ? `https://wa.me/55${raw}?text=${encodeURIComponent(msg)}` : '#';
  }
</script>

<svelte:head>
  <title>Alunos — Bazarof</title>
</svelte:head>

<!-- Modelo Relatórios: nada de altura/overflow travado. Página cresce natural e
     quem rola é o slot wrapper do layout (overflow-y-auto p-6). Resolve landscape
     mobile (914×412 → md: ativa) sem perder layout desktop. -->
<div class="md:flex md:gap-0">

  <!-- Coluna principal: em mobile block, em md+ flex item da row acima. -->
  <div class="md:flex md:min-w-0 md:flex-1 md:flex-col">

    <!-- Banner de aniversariantes -->
    {#if todayBirthdays.length > 0 && !birthdayBannerDismissed}
      <div class="mb-3 flex flex-wrap items-start gap-3 rounded-xl bg-amber-50 px-4 py-3 ring-1 ring-amber-200">
        <div class="flex flex-1 flex-wrap items-center gap-2">
          <span class="text-lg leading-none">🎂</span>
          <span class="text-sm font-semibold text-amber-800">
            Aniversariante{todayBirthdays.length > 1 ? 's' : ''} hoje:
          </span>
          {#each todayBirthdays as b}
            <span class="flex items-center gap-1.5 rounded-full bg-white px-2.5 py-1 text-xs font-medium text-amber-800 ring-1 ring-amber-200">
              {b.full_name.split(' ')[0]}
              {#if (b.responsible_phone ?? b.phone)}
                <a href={birthdayWA(b)} target="_blank" rel="noreferrer"
                   class="text-green-600 hover:text-green-700" title="Enviar parabéns no WhatsApp"
                   on:click|stopPropagation>
                  <svg class="h-3.5 w-3.5" fill="currentColor" viewBox="0 0 24 24">
                    <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"/>
                  </svg>
                </a>
              {/if}
            </span>
          {/each}
        </div>
        <button on:click={() => birthdayBannerDismissed = true}
          class="ml-auto text-amber-400 transition hover:text-amber-600" title="Dispensar">
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>
    {/if}

    <!-- Cabeçalho -->
    <div class="flex flex-shrink-0 items-center justify-between">
      <div>
        <div class="flex items-center gap-3">
          <h1 class="text-2xl font-bold text-gray-900">
            {viewingArchived ? 'Alunos arquivados' : 'Alunos'}
          </h1>
          {#if students.length > 0}
            <span class="rounded-full bg-blue-50 px-2.5 py-0.5 text-sm font-semibold text-blue-700">
              {students.length} aluno{students.length !== 1 ? 's' : ''}
            </span>
          {/if}
        </div>
        {#if stats}
          <p class="mt-0.5 text-sm text-gray-500">
            <span class="font-medium text-green-600">{stats.active} ativos</span>
            {#if stats.paused > 0}· <span class="text-amber-600">{stats.paused} pausados</span>{/if}
            {#if stats.defaulters > 0}· <span class="text-red-600">{stats.defaulters} inadimplentes</span>{/if}
          </p>
        {/if}
      </div>
      <div class="flex items-center gap-2">
        <button on:click={() => window.print()}
          class="hidden items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm font-medium text-gray-600 shadow-sm transition hover:bg-gray-50 sm:flex"
          title="Imprimir lista">
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z" />
          </svg>
          Imprimir
        </button>
        <a href="/app/students/enroll"
          class="flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-700">
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4" />
          </svg>
          <span class="hidden sm:inline">Nova Matrícula</span>
          <span class="sm:hidden">Matricular</span>
        </a>
        <button on:click={openCreate}
          class="hidden items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm font-medium text-gray-600 shadow-sm transition hover:bg-gray-50 sm:flex"
          title="Cadastro rápido de aluno (sem gerar mensalidades)">
          Cadastro rápido
        </button>
      </div>
    </div>

    <!-- Link de Auto Cadastro -->
    {#if isOwnerOrAdmin && signupInfo}
      <div class="mt-4 flex flex-shrink-0 items-center gap-3 rounded-xl border border-blue-100 bg-blue-50 px-4 py-3">
        <svg class="h-5 w-5 flex-shrink-0 text-blue-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1"/>
        </svg>
        <div class="flex-1 min-w-0">
          <p class="text-xs font-semibold text-blue-800 mb-1">Link de Auto Cadastro</p>
          <div class="flex items-center gap-2">
            <input type="text" readonly
              value={signupInfo.enabled ? signupInfo.signup_url : '(cadastro desativado)'}
              class="flex-1 min-w-0 rounded-lg border border-blue-200 bg-white px-3 py-1.5 text-xs text-gray-700 truncate focus:outline-none" />
            <button on:click={copySignupLink} disabled={!signupInfo.enabled} title="Copiar link"
              class="flex-shrink-0 rounded-lg border border-blue-200 bg-white p-1.5 text-blue-600 hover:bg-blue-100 transition disabled:opacity-40">
              {#if signupLinkCopied}
                <svg class="h-4 w-4 text-emerald-500" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
                </svg>
              {:else}
                <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"/>
                </svg>
              {/if}
            </button>
          </div>
        </div>
        <div class="flex flex-shrink-0 items-center gap-2">
          <button on:click={toggleSignup} disabled={signupLoading}
            title={signupInfo.enabled ? 'Desativar cadastro público' : 'Ativar cadastro público'}
            class="rounded-lg border px-2.5 py-1.5 text-xs font-medium transition disabled:opacity-50
              {signupInfo.enabled ? 'border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100' : 'border-gray-200 bg-white text-gray-500 hover:bg-gray-50'}">
            {signupInfo.enabled ? 'Ativo' : 'Inativo'}
          </button>
          <button on:click={regenerateToken} disabled={signupLoading}
            title="Gerar novo link (invalida o atual)"
            class="rounded-lg border border-gray-200 bg-white p-1.5 text-gray-400 hover:text-red-500 hover:border-red-200 transition disabled:opacity-50">
            <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
            </svg>
          </button>
        </div>
      </div>
    {/if}

    <!-- Balão retrátil: explica fluxo de ativação dos alunos do auto-cadastro -->
    {#if isOwnerOrAdmin && !signupHintHidden}
      <div class="mt-3 flex-shrink-0 rounded-xl border border-amber-200 bg-amber-50">
        <button type="button" on:click={() => signupHintOpen = !signupHintOpen}
          class="flex w-full items-center gap-2 px-4 py-2.5 text-left transition hover:bg-amber-100/60">
          <svg class="h-4 w-4 flex-shrink-0 text-amber-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
          </svg>
          <span class="flex-1 text-sm font-semibold text-amber-800">Como ativar alunos do auto-cadastro?</span>
          <svg class="h-4 w-4 flex-shrink-0 text-amber-600 transition-transform {signupHintOpen ? 'rotate-180' : ''}"
            fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
          </svg>
        </button>
        {#if signupHintOpen}
          <div class="border-t border-amber-200 px-4 py-3 text-sm leading-relaxed text-amber-900">
            <p>
              Quando alguém se cadastra pelo seu link de auto-cadastro, o aluno aparece nesta lista
              como <strong>Inativo</strong> — você ainda precisa revisar e confirmar a entrada.
            </p>
            <p class="mt-2">
              Para ativar e começar a cobrar, clique em
              <strong class="whitespace-nowrap">+ Matricular</strong>
              no topo da página e selecione o aluno em "Aluno já cadastrado". O wizard define plano,
              valores e gera as mensalidades — o aluno passa para <strong>Ativo</strong> automaticamente.
            </p>
            <div class="mt-3 flex justify-end">
              <button type="button" on:click={dismissSignupHint}
                class="rounded-lg border border-amber-300 bg-white px-3 py-1.5 text-xs font-medium text-amber-800 hover:bg-amber-100 transition">
                Já entendi, não mostrar mais
              </button>
            </div>
          </div>
        {/if}
      </div>
    {/if}

    <!-- Barra de filtros -->
    <div class="mt-4 flex flex-shrink-0 flex-wrap gap-2">
      <div class="relative flex-1" style="min-width: 200px; max-width: 320px">
        <svg class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400"
             fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
        </svg>
        <input type="text" bind:value={search} on:input={onSearchInput}
          placeholder="Buscar por nome, e-mail ou telefone..."
          class="w-full rounded-lg border border-gray-200 bg-white py-2 pl-9 pr-3 text-sm
                 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
      </div>
      <select bind:value={statusFilter} on:change={loadStudentsFromFirst}
        class="rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-700 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
        <option value="">Todos os status</option>
        <option value="active">Ativos</option>
        <option value="paused">Pausados</option>
        <option value="defaulter">Inadimplentes</option>
        <option value="inactive">Inativos</option>
        <option value="archived">🗄️ Arquivados</option>
      </select>
      <select bind:value={languageFilter} on:change={loadStudentsFromFirst}
        class="rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-700 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
        <option value="">Todos os idiomas</option>
        <option value="english">Inglês</option>
        <option value="spanish">Espanhol</option>
        <option value="french">Francês</option>
        <option value="german">Alemão</option>
        <option value="italian">Italiano</option>
        <option value="portuguese">Português</option>
        <option value="other">Outro</option>
      </select>
      <select bind:value={levelFilter} on:change={loadStudentsFromFirst}
        class="rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-700 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
        <option value="">Todos os níveis</option>
        {#each ['A1','A2','B1','B2','C1','C2'] as lvl}
          <option value={lvl}>{lvl}</option>
        {/each}
      </select>
    </div>

    <!-- Tabela cresce natural em todos os breakpoints. Scroll vertical é page-level
         (slot do layout). Scroll horizontal segue interno (colunas largas). -->
    <div class="mt-4 overflow-x-auto rounded-xl bg-white ring-1 ring-gray-100">
      {#if loading}
        <div class="flex items-center justify-center py-20">
          <div class="h-6 w-6 animate-spin rounded-full border-3 border-blue-600 border-t-transparent"></div>
        </div>
      {:else if error}
        <div class="p-6 text-sm text-red-600">{error}</div>
      {:else if students.length === 0}
        <div class="flex flex-col items-center gap-2 py-20 text-center">
          <svg class="h-12 w-12 text-gray-200" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M15 19.128a9.38 9.38 0 002.625.372 9.337 9.337 0 004.121-.952 4.125 4.125 0 00-7.533-2.493M15 19.128v-.003c0-1.113-.285-2.16-.786-3.07M15 19.128v.106A12.318 12.318 0 018.624 21c-2.331 0-4.512-.645-6.374-1.766l-.001-.109a6.375 6.375 0 0111.964-3.07M12 6.375a3.375 3.375 0 11-6.75 0 3.375 3.375 0 016.75 0zm8.25 2.25a2.625 2.625 0 11-5.25 0 2.625 2.625 0 015.25 0z" />
          </svg>
          <p class="text-sm font-medium text-gray-400">Nenhum aluno encontrado</p>
          {#if search || statusFilter || languageFilter || levelFilter}
            <button
              on:click={() => { search = ''; statusFilter = ''; languageFilter = ''; levelFilter = ''; loadStudents(); }}
              class="text-xs text-blue-600 hover:underline">Limpar filtros</button>
          {/if}
        </div>
      {:else}
        <table class="w-full min-w-[440px] text-sm">
          <thead>
            <tr class="border-b border-gray-100 bg-gray-50 text-left">
              <th class="px-4 py-3 text-xs font-semibold uppercase tracking-wide text-gray-400">Nome</th>
              <th class="hidden px-4 py-3 text-xs font-semibold uppercase tracking-wide text-gray-400 md:table-cell">Responsável</th>
              <th class="hidden px-4 py-3 text-xs font-semibold uppercase tracking-wide text-gray-400 sm:table-cell">Telefone</th>
              <th class="px-4 py-3 text-xs font-semibold uppercase tracking-wide text-gray-400">Idioma / Nível</th>
              <th class="px-4 py-3 text-xs font-semibold uppercase tracking-wide text-gray-400">Status</th>
              <th class="px-4 py-3 text-xs font-semibold uppercase tracking-wide text-gray-400 text-right">Ações</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-50">
            {#each students as student}
              {@const phone = student.phone?.replace(/\D/g, '') ?? ''}
              {@const hasEnrollment = !!student.start_date}
              <tr class="group transition-colors hover:bg-gray-50 {selectedStudent?.id === student.id ? 'bg-blue-50' : ''}">

                <td class="px-4 py-3">
                  <div class="flex items-center gap-3">
                    <div class="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full bg-blue-100 text-xs font-semibold text-blue-700">
                      {student.full_name.split(' ').map(n => n[0]).slice(0,2).join('').toUpperCase()}
                    </div>
                    <div class="min-w-0">
                      <p class="font-medium text-gray-900 truncate">{student.full_name}</p>
                      <p class="text-xs text-gray-400 truncate">{student.email ?? '—'}</p>
                    </div>
                  </div>
                </td>

                <td class="hidden px-4 py-3 text-sm text-gray-600 md:table-cell">{student.responsible_name ?? '—'}</td>

                <td class="hidden px-4 py-3 sm:table-cell">
                  {#if student.phone}
                    <div class="flex items-center gap-1.5">
                      <span class="text-sm text-gray-700">{student.phone}</span>
                      {#if phone.length >= 10}
                        <a href="https://wa.me/55{phone}" target="_blank" rel="noreferrer"
                           class="text-green-500 transition hover:text-green-700" title="Abrir no WhatsApp"
                           on:click|stopPropagation>
                          <svg class="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                            <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"/>
                          </svg>
                        </a>
                      {/if}
                    </div>
                  {:else}
                    <span class="text-sm text-gray-400">—</span>
                  {/if}
                </td>

                <td class="px-4 py-3">
                  <span class="text-sm text-gray-700">{LANGUAGE_LABELS[student.language]}</span>
                  <span class="ml-1.5 rounded bg-blue-50 px-1.5 py-0.5 text-xs font-medium text-blue-600">{student.level}</span>
                </td>

                <td class="px-4 py-3">
                  <div class="flex flex-col gap-1 items-start">
                    {#if student.is_active === false}
                      <!-- Aluno arquivado: badge cinza identificável. Mostra
                           categoria do motivo se preenchida (terminação cascata
                           grava archive_reason_category); cadastros fantasma
                           arquivados pelo botão simples ficam sem categoria. -->
                      <span
                        class="rounded-full bg-gray-100 px-2.5 py-1 text-xs font-medium text-gray-600"
                        title={student.archive_reason ?? 'Arquivado'}
                      >
                        🗄️ Arquivado{student.archive_reason_category ? ` · ${student.archive_reason_category.replace(/_/g, ' ')}` : ''}
                      </span>
                    {:else if student.status === 'inactive' && isOwnerOrAdmin}
                      <!-- Aluno inativo NÃO-arquivado (típico: vindo do auto-cadastro).
                           A badge dispara o wizard com pré-seleção em vez de ser só label. -->
                      <a href="/app/students/enroll?student_id={student.id}"
                        on:click|stopPropagation
                        title="Ativar matrícula deste aluno"
                        class="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-semibold text-emerald-700 hover:bg-emerald-200 transition">
                        Ativar →
                      </a>
                    {:else if student.status === 'inactive'}
                      <!-- TEACHER (sem permissão de ativação) ou aluno arquivado:
                           badge âmbar não-clicável, sem ser o vermelho alarmista
                           "Sem matrícula ativa". -->
                      <span class="rounded-full px-2.5 py-1 text-xs font-medium {STATUS_COLORS[student.status]}">
                        {STATUS_LABELS[student.status]}
                      </span>
                    {:else if hasEnrollment}
                      <span class="rounded-full px-2.5 py-1 text-xs font-medium {STATUS_COLORS[student.status]}">
                        {STATUS_LABELS[student.status]}
                      </span>
                    {:else}
                      <span class="rounded-full bg-red-100 px-2.5 py-1 text-xs font-medium text-red-600">Sem matrícula ativa</span>
                    {/if}
                    {#if hasEnrollment && !student.has_active_contract}
                      <span class="rounded-full bg-orange-100 px-2.5 py-0.5 text-xs font-medium text-orange-700">
                        Sem contrato
                      </span>
                    {/if}
                  </div>
                </td>

                <td class="px-4 py-3">
                  <div class="flex items-center justify-end gap-1" on:click|stopPropagation>
                    <!-- Ver perfil: sempre visível -->
                    <button on:click|stopPropagation={() => openDrawer(student)}
                      class="rounded p-1.5 text-cyan-500 transition hover:bg-cyan-50 hover:text-cyan-700" title="Ver perfil">
                      <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" d="M2.036 12.322a1.012 1.012 0 010-.639C3.423 7.51 7.36 4.5 12 4.5c4.638 0 8.573 3.007 9.963 7.178.07.207.07.431 0 .639C20.577 16.49 16.64 19.5 12 19.5c-4.638 0-8.573-3.007-9.963-7.178z" />
                        <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                      </svg>
                    </button>

                    <!-- Menu de ações (mobile-friendly: bottom sheet em <md, popover em >=md) -->
                    <RowActionsMenu label="Mais ações de {student.full_name}">
                      {#if isOwnerOrAdmin && student.status === 'inactive' && student.is_active !== false}
                        <!-- Para inativos NÃO-arquivados (típico: vindo do auto-cadastro), o
                             wizard com pré-seleção é o caminho de ativação. Arquivados são
                             reativados via StudentDrawer (fluxo de lifecycle separado). -->
                        <a href="/app/students/enroll?student_id={student.id}" class="text-emerald-700">
                          ➕ Ativar matrícula
                        </a>
                      {/if}
                      {#if isOwnerOrAdmin}
                        <!-- Edição é ortogonal ao status — operador pode precisar corrigir
                             telefone/email de aluno inativo antes de ativar. -->
                        <button on:click={() => openEditFromList(student)}>✏️ Editar aluno</button>
                      {/if}
                      {#if hasEnrollment}
                        <a href="/app/financial?student_id={student.id}">💰 Ver mensalidades</a>
                      {:else if student.status !== 'inactive'}
                        <!-- Passa student_id para o wizard pré-selecionar e evitar duplicata. -->
                        <a href="/app/students/enroll?student_id={student.id}">➕ Nova matrícula</a>
                      {/if}
                      {#if student.status !== 'inactive'}
                        <a href="/app/schedule?student_id={student.id}">📅 Agendar aula</a>
                      {/if}
                      {#if isOwnerOrAdmin && student.is_active === false}
                        <!-- Aluno arquivado: o atalho aqui é desarquivar.
                             Volta a aparecer na listagem padrão como INACTIVE,
                             com o badge "Ativar →" pra retomar matrícula. -->
                        <button on:click={() => reactivateTarget = student} class="text-emerald-700">
                          🔄 Desarquivar aluno
                        </button>
                      {:else if isOwnerOrAdmin}
                        <!-- Arquivar é leve: DELETE /students/{id} marca
                             is_active=false sem mexer em faturas/contratos/aulas
                             (lifecycle_service.terminate_student é o caminho
                             pesado, disparado pelo TerminateStudentModal dentro
                             do StudentDrawer). Aqui priorizamos o caso comum:
                             "tirar da visão sem trauma, podendo voltar depois". -->
                        <button on:click={() => archiveTarget = student} class="text-red-600">
                          🗄️ Arquivar aluno
                        </button>
                      {/if}
                    </RowActionsMenu>
                  </div>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      {/if}
      <Paginator total={totalStudents} {skip} {limit}
        on:change={(e) => { skip = e.detail.skip; limit = e.detail.limit; loadStudents(); }} />
    </div>

  </div>

  <!-- Drawer lateral -->
  {#if selectedStudent}
    <StudentDrawer
      student={selectedStudent}
      {isOwnerOrAdmin}
      on:close={closeDrawer}
      on:edit={handleDrawerEdit}
      on:updated={handleDrawerUpdated}
      on:terminated={handleDrawerTerminated}
    />
  {/if}

</div>

<!-- Modal criar/editar -->
{#if showForm}
  <StudentForm
    editingStudent={editingStudent}
    on:saved={handleFormSaved}
    on:close={() => showForm = false}
  />
{/if}

<!-- Modal arquivar -->
{#if archiveTarget}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4" role="dialog" aria-modal="true">
    <div class="w-full max-w-sm rounded-2xl bg-white p-6 shadow-xl">
      <div class="flex h-11 w-11 items-center justify-center rounded-full bg-red-50 mb-4">
        <svg class="h-5 w-5 text-red-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" />
        </svg>
      </div>
      <h3 class="text-base font-semibold text-gray-900">Arquivar aluno?</h3>
      <p class="mt-1.5 text-sm text-gray-500">
        <strong>{archiveTarget.full_name}</strong> será arquivado. O histórico é preservado e o aluno pode ser reativado depois pelo filtro "🗄️ Arquivados".
      </p>
      <div class="mt-5 flex justify-end gap-3">
        <button on:click={() => archiveTarget = null}
          class="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-600 transition hover:bg-gray-50">
          Cancelar
        </button>
        <button on:click={handleArchive} disabled={archiving}
          class="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-red-700 disabled:opacity-60">
          {archiving ? 'Arquivando...' : 'Arquivar'}
        </button>
      </div>
    </div>
  </div>
{/if}

<!-- Modal desarquivar -->
{#if reactivateTarget}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4" role="dialog" aria-modal="true">
    <div class="w-full max-w-sm rounded-2xl bg-white p-6 shadow-xl">
      <div class="flex h-11 w-11 items-center justify-center rounded-full bg-emerald-50 mb-4">
        <svg class="h-5 w-5 text-emerald-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M16.023 9.348h4.992V4.5m0 5.121a8.25 8.25 0 1 0 .523 6.027m-.523-6.027L18.7 6.7" />
        </svg>
      </div>
      <h3 class="text-base font-semibold text-gray-900">Desarquivar aluno?</h3>
      <p class="mt-1.5 text-sm text-gray-500">
        <strong>{reactivateTarget.full_name}</strong> volta a aparecer na listagem com status <strong>inativo</strong>.
        Faturas e contratos cancelados <strong>não</strong> são reabertos — abra uma matrícula nova pelo botão "Ativar →".
      </p>
      <div class="mt-5 flex justify-end gap-3">
        <button on:click={() => reactivateTarget = null}
          class="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-600 transition hover:bg-gray-50">
          Cancelar
        </button>
        <button on:click={handleReactivate} disabled={reactivating}
          class="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-60">
          {reactivating ? 'Desarquivando...' : 'Desarquivar'}
        </button>
      </div>
    </div>
  </div>
{/if}
