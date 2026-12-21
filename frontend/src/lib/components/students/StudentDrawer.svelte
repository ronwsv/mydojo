<script lang="ts">
  import { createEventDispatcher, onMount, onDestroy } from 'svelte';
  import { currentUser } from '$lib/stores/auth';
  import { currentTenant } from '$lib/stores/tenant';
  import {
    listNotes, createNote, deleteNote,
    listMaterials, createMaterial, deleteMaterial,
    setPortalAccess, revokePortalAccess,
    MODALITY_LABELS, CONTRACT_LABELS, STATUS_LABELS,
    type StudentRead, type StudentNote, type StudentMaterial, type StudentStatus, type StudentList,
  } from '$lib/api/students';
  import {
    generateProgressSummary, generateNextLessonSuggestion,
    getEvasionRisk, getHealthScore,
    type ProgressSummaryResponse, type NextLessonSuggestionResponse,
    type EvasionRiskResponse, type HealthScoreResponse,
  } from '$lib/api/ai-feedback';
  import {
    listContracts,
    STATUS_LABELS as CONTRACT_STATUS_LABELS,
    STATUS_COLORS as CONTRACT_STATUS_COLORS,
    type ContractList,
  } from '$lib/api/contracts';
  import TerminateStudentModal from './TerminateStudentModal.svelte';
  import type { TerminationResult } from '$lib/api/students';

  export let student: StudentRead;
  export let isOwnerOrAdmin: boolean = false;

  const dispatch = createEventDispatcher<{
    close: void;
    edit: StudentRead;
    updated: StudentRead;
    terminated: TerminationResult;
  }>();

  // Em mobile o drawer é `fixed inset-0` (cobre a tela toda). Trava o scroll
  // do body enquanto está aberto — sem isso o iOS Safari permite "puxar" o
  // body atrás e o conteúdo do drawer rola junto.
  onMount(() => {
    if (typeof document !== 'undefined') {
      document.body.style.overflow = 'hidden';
    }
  });
  onDestroy(() => {
    if (typeof document !== 'undefined') {
      document.body.style.overflow = '';
    }
  });

  let terminateOpen = false;
  function handleTerminated(e: CustomEvent<TerminationResult>) {
    terminateOpen = false;
    dispatch('terminated', e.detail);
    dispatch('close');
  }

  // ---------------------------------------------------------------------------
  // Abas
  // ---------------------------------------------------------------------------

  let drawerTab: 'profile' | 'notes' | 'materials' | 'ai' | 'portal' | 'contracts' = 'profile';

  // ---------------------------------------------------------------------------
  // Notas
  // ---------------------------------------------------------------------------

  let notes: StudentNote[] = [];
  let loadingNotes = false;
  let newNoteContent = '';
  let newNoteTags = '';
  let newNoteDate = '';
  let savingNote = false;

  async function loadNotes() {
    loadingNotes = true;
    try {
      notes = await listNotes(student.id);
    } catch { notes = []; }
    finally { loadingNotes = false; }
  }

  async function handleAddNote() {
    if (!newNoteContent.trim()) return;
    savingNote = true;
    try {
      const tags = newNoteTags.trim()
        ? newNoteTags.split(',').map(t => t.trim()).filter(Boolean)
        : undefined;
      const note = await createNote(student.id, {
        content: newNoteContent.trim(),
        tags,
        lesson_date: newNoteDate || undefined,
      });
      notes = [note, ...notes];
      newNoteContent = '';
      newNoteTags = '';
      newNoteDate = '';
    } catch { /* ignora */ }
    finally { savingNote = false; }
  }

  async function handleDeleteNote(note: StudentNote) {
    try {
      await deleteNote(student.id, note.id);
      notes = notes.filter(n => n.id !== note.id);
    } catch { /* ignora */ }
  }

  // ---------------------------------------------------------------------------
  // Materiais
  // ---------------------------------------------------------------------------

  let materials: StudentMaterial[] = [];
  let loadingMaterials = false;
  let newMaterialTitle = '';
  let newMaterialUrl = '';
  let newMaterialDesc = '';
  let savingMaterial = false;

  async function loadMaterials() {
    loadingMaterials = true;
    try {
      materials = await listMaterials(student.id);
    } catch { materials = []; }
    finally { loadingMaterials = false; }
  }

  async function handleAddMaterial() {
    if (!newMaterialTitle.trim() || !newMaterialUrl.trim()) return;
    savingMaterial = true;
    try {
      const m = await createMaterial(student.id, {
        title: newMaterialTitle.trim(),
        url: newMaterialUrl.trim(),
        description: newMaterialDesc.trim() || undefined,
      });
      materials = [m, ...materials];
      newMaterialTitle = '';
      newMaterialUrl = '';
      newMaterialDesc = '';
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao salvar material.');
    } finally { savingMaterial = false; }
  }

  async function handleDeleteMaterial(m: StudentMaterial) {
    try {
      await deleteMaterial(student.id, m.id);
      materials = materials.filter(x => x.id !== m.id);
    } catch { /* ignora */ }
  }

  // ---------------------------------------------------------------------------
  // IA
  // ---------------------------------------------------------------------------

  let aiProgress: ProgressSummaryResponse | null = null;
  let aiNextLesson: NextLessonSuggestionResponse | null = null;
  let aiLoadingProgress = false;
  let aiLoadingNext = false;
  let aiProgressError = '';
  let aiNextError = '';
  let aiLastNNotes = 10;

  let aiEvasionRisk: EvasionRiskResponse | null = null;
  let aiHealthScore: HealthScoreResponse | null = null;
  let aiLoadingEvasion = false;
  let aiLoadingHealth = false;
  let aiEvasionError = '';
  let aiHealthError = '';

  async function handleAIProgress() {
    aiLoadingProgress = true;
    aiProgressError = '';
    aiProgress = null;
    try {
      aiProgress = await generateProgressSummary(student.id, aiLastNNotes, false);
    } catch (e: any) {
      aiProgressError = e?.message ?? 'Erro ao gerar resumo.';
    } finally {
      aiLoadingProgress = false;
    }
  }

  async function handleAINextLesson() {
    aiLoadingNext = true;
    aiNextError = '';
    aiNextLesson = null;
    try {
      aiNextLesson = await generateNextLessonSuggestion(student.id);
    } catch (e: any) {
      aiNextError = e?.message ?? 'Erro ao gerar sugestão.';
    } finally {
      aiLoadingNext = false;
    }
  }

  async function handleAIEvasionRisk() {
    aiLoadingEvasion = true;
    aiEvasionError = '';
    aiEvasionRisk = null;
    try {
      aiEvasionRisk = await getEvasionRisk(student.id);
    } catch (e: any) {
      aiEvasionError = e?.message ?? 'Erro ao analisar risco.';
    } finally {
      aiLoadingEvasion = false;
    }
  }

  async function handleAIHealthScore() {
    aiLoadingHealth = true;
    aiHealthError = '';
    aiHealthScore = null;
    try {
      aiHealthScore = await getHealthScore(student.id);
    } catch (e: any) {
      aiHealthError = e?.message ?? 'Erro ao calcular health score.';
    } finally {
      aiLoadingHealth = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Portal
  // ---------------------------------------------------------------------------

  let portalLoading = false;
  let portalError = '';
  let portalTempPassword: string | null = null;

  function hasPortalAccess(s: StudentRead): boolean {
    return !!(s as any).hashed_password;
  }

  async function handleSetPortalAccess() {
    portalLoading = true;
    portalError = '';
    portalTempPassword = null;
    try {
      const res = await setPortalAccess(student.id);
      portalTempPassword = res.temp_password;
    } catch (e: any) {
      portalError = e?.message ?? 'Erro ao ativar acesso.';
    } finally {
      portalLoading = false;
    }
  }

  async function handleRevokePortalAccess() {
    if (!confirm('Revogar o acesso do aluno ao portal?')) return;
    portalLoading = true;
    portalError = '';
    try {
      await revokePortalAccess(student.id);
      portalTempPassword = null;
      student = { ...student, hashed_password: null } as StudentRead;
      dispatch('updated', student);
    } catch (e: any) {
      portalError = e?.message ?? 'Erro ao revogar acesso.';
    } finally {
      portalLoading = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Contratos
  // ---------------------------------------------------------------------------

  let studentContracts: ContractList[] = [];
  let loadingContracts = false;

  async function loadContracts() {
    loadingContracts = true;
    try {
      studentContracts = (await listContracts({ student_id: student.id })).items;
    } catch {
      studentContracts = [];
    } finally {
      loadingContracts = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Handlers de abas
  // ---------------------------------------------------------------------------

  function switchTab(tab: string) {
    drawerTab = tab as 'profile' | 'notes' | 'materials' | 'ai' | 'portal' | 'contracts';
    if (tab === 'notes' && notes.length === 0) loadNotes();
    if (tab === 'materials') loadMaterials();
    if (tab === 'contracts' && studentContracts.length === 0) loadContracts();
    if (tab === 'ai') {
      aiProgress = null; aiNextLesson = null; aiEvasionRisk = null; aiHealthScore = null;
      aiProgressError = ''; aiNextError = ''; aiEvasionError = ''; aiHealthError = '';
    }
    if (tab === 'portal') { portalTempPassword = null; portalError = ''; }

    // Em mobile a barra de abas é horizontal com scroll; quando a aba ativa
    // não cabe (ex: "Contratos"), rola para o centro automaticamente.
    if (typeof document !== 'undefined') {
      requestAnimationFrame(() => {
        document.querySelector(`[data-tab="${tab}"]`)
          ?.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
      });
    }
  }

  // Abre diretamente na aba Contratos se o aluno não tem contrato ativo
  $: if (isOwnerOrAdmin && student?.start_date && !student?.has_active_contract && drawerTab === 'profile') {
    switchTab('contracts');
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

  const brl = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', minimumFractionDigits: 0 });

  function formatDate(iso: string | null | undefined) {
    if (!iso) return '—';
    return new Date(iso + 'T00:00:00').toLocaleDateString('pt-BR');
  }

  function formatDateTime(iso: string) {
    return new Date(iso).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: '2-digit', hour: '2-digit', minute: '2-digit' });
  }

  function formatValue(s: StudentRead) {
    if (s.contract_type === 'monthly' && s.monthly_value) return brl.format(s.monthly_value) + '/mês';
    if (s.contract_type === 'single' && s.lesson_value)   return brl.format(s.lesson_value) + '/aula';
    if (s.contract_type === 'package' && s.lesson_value)  return brl.format(s.lesson_value) + '/aula';
    return '—';
  }

  // Formata CPF como 000.000.000-00 quando vier limpo do banco (apenas dígitos).
  function formatCpf(raw: string | null | undefined): string {
    if (!raw) return '—';
    const d = raw.replace(/\D/g, '');
    if (d.length === 11) return `${d.slice(0,3)}.${d.slice(3,6)}.${d.slice(6,9)}-${d.slice(9)}`;
    return raw;
  }

  // Endereço inline curto pra coluna lateral (rua, nº · cidade/UF).
  function formatAddressShort(s: typeof student): string {
    if (!s) return '—';
    const street = [s.address_street, s.address_number].filter(Boolean).join(', ');
    const city   = [s.address_city, s.address_state].filter(Boolean).join('/');
    const parts  = [street, city].filter(Boolean);
    return parts.length ? parts.join(' · ') : '—';
  }

  $: profileRows = [
    { label: 'E-mail',       value: student.email ?? '—' },
    { label: 'Telefone',     value: student.phone ?? '—' },
    { label: 'CPF',          value: formatCpf(student.cpf) },
    { label: 'Endereço',     value: formatAddressShort(student) },
    { label: 'Nascimento',   value: formatDate(student.birth_date) },
    { label: 'Modalidade',       value: MODALITY_LABELS[student.modality] },
    { label: 'Faixa',        value: student.belt },
    { label: 'Contrato',     value: CONTRACT_LABELS[student.contract_type] },
    { label: 'Valor',        value: formatValue(student) },
    { label: 'Dia cobrança', value: student.contract_type === 'monthly' ? `Dia ${student.billing_day}` : '—' },
    { label: 'Início',       value: formatDate(student.start_date) },
    // Responsável só aparece quando há nome cadastrado (evita poluir UI)
    ...(student.responsible_name ? [
      { label: 'Responsável', value: student.responsible_name },
      { label: 'CPF resp.',   value: formatCpf(student.responsible_cpf) },
    ] : []),
  ];
</script>

<!--
  Mobile: drawer ocupa a tela toda (fixed inset-0) — em 360px o painel lateral
  de 320px esmagava a lista de alunos atrás. Desktop (≥md): volta a ser painel
  lateral w-80 como antes.
-->
<div class="
  fixed inset-0 z-50 flex flex-col overflow-hidden bg-white
  md:relative md:inset-auto md:z-auto md:ml-4 md:w-80 md:flex-shrink-0 md:rounded-xl md:ring-1 md:ring-gray-100
">

  <!-- Cabeçalho -->
  <div class="flex items-start justify-between border-b border-gray-100 p-4">
    <div class="min-w-0 flex-1 pr-2">
      <div class="flex items-center gap-2">
        <div class="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-full bg-blue-600 text-sm font-bold text-white">
          {student.full_name.split(' ').map(n => n[0]).slice(0,2).join('').toUpperCase()}
        </div>
        <div class="min-w-0">
          <p class="truncate font-semibold text-gray-900">{student.full_name}</p>
          <span class="rounded-full px-2 py-0.5 text-xs font-medium {STATUS_COLORS[student.status]}">
            {STATUS_LABELS[student.status]}
          </span>
        </div>
      </div>
    </div>
    <div class="flex gap-1">
      <a
        href="/app/schedule?student_id={student.id}"
        class="rounded p-1.5 text-gray-400 transition hover:bg-gray-100 hover:text-indigo-600"
        title="Agendar aula"
      >
        <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"/>
        </svg>
      </a>
      {#if isOwnerOrAdmin}
        <button
          on:click={() => dispatch('edit', student)}
          class="rounded p-1.5 text-gray-400 transition hover:bg-gray-100 hover:text-blue-600"
          title="Editar aluno"
        >
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931zm0 0L19.5 7.125M18 14v4.75A2.25 2.25 0 0115.75 21H5.25A2.25 2.25 0 013 18.75V8.25A2.25 2.25 0 015.25 6H10" />
          </svg>
        </button>
        {#if student.status !== 'inactive'}
          <button
            on:click={() => (terminateOpen = true)}
            class="rounded p-1.5 text-gray-400 transition hover:bg-red-50 hover:text-red-600"
            title="Encerrar vínculo"
          >
            <!-- power-off icon -->
            <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 3v9m6.36-5.36a9 9 0 11-12.73 0" />
            </svg>
          </button>
        {/if}
      {/if}
      <button
        on:click={() => dispatch('close')}
        class="rounded p-1.5 text-gray-400 transition hover:bg-gray-100"
        title="Fechar"
      >
        <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
        </svg>
      </button>
    </div>
  </div>

  <!-- Abas: scroll horizontal em mobile (6 abas não cabem em 360px). data-tab
       é usado pelo switchTab para fazer scrollIntoView na aba ativa. -->
  <div class="flex border-b border-gray-100 overflow-x-auto">
    {#each [
      { id: 'profile',    label: 'Perfil',      color: 'blue' },
      { id: 'notes',      label: 'Notas',       color: 'blue' },
      { id: 'materials',  label: 'Materiais',   color: 'teal' },
      { id: 'ai',         label: 'IA',          color: 'purple' },
    ] as tab}
      <button
        data-tab={tab.id}
        on:click={() => switchTab(tab.id)}
        class="shrink-0 whitespace-nowrap px-3 py-2.5 text-xs font-semibold transition md:flex-1
               {drawerTab === tab.id
                 ? `border-b-2 border-${tab.color}-600 text-${tab.color}-600`
                 : 'text-gray-400 hover:text-gray-700'}"
      >{tab.label}</button>
    {/each}
    {#if isOwnerOrAdmin}
      <button
        data-tab="portal"
        on:click={() => switchTab('portal')}
        class="shrink-0 whitespace-nowrap px-3 py-2.5 text-xs font-semibold transition md:flex-1
               {drawerTab === 'portal' ? 'border-b-2 border-green-600 text-green-600' : 'text-gray-400 hover:text-gray-700'}"
      >Portal</button>
      <button
        data-tab="contracts"
        on:click={() => switchTab('contracts')}
        class="shrink-0 whitespace-nowrap px-3 py-2.5 text-xs font-semibold transition md:flex-1
               {drawerTab === 'contracts' ? 'border-b-2 border-orange-500 text-orange-600' : 'text-gray-400 hover:text-gray-700'}"
      >Contratos</button>
    {/if}
  </div>

  <div class="flex-1 overflow-y-auto">

    <!-- ===== Perfil ===== -->
    {#if drawerTab === 'profile'}
      <div class="space-y-0">
        {#each profileRows as row}
          <div class="flex justify-between border-b border-gray-50 px-4 py-2.5">
            <span class="text-xs text-gray-400">{row.label}</span>
            <span class="text-xs font-medium text-gray-800 text-right max-w-[60%] truncate" title={row.value}>{row.value}</span>
          </div>
        {/each}
      </div>
      {#if student.pedagogical_notes}
        <div class="border-t border-gray-100 px-4 py-3">
          <p class="mb-1 text-xs font-semibold text-gray-400 uppercase tracking-wide">Notas pedagógicas</p>
          <p class="text-xs text-gray-700 leading-relaxed">{student.pedagogical_notes}</p>
        </div>
      {/if}
      {#if student.preferred_schedule}
        <div class="border-t border-gray-100 px-4 py-3">
          <p class="mb-1 text-xs font-semibold text-gray-400 uppercase tracking-wide">Horário preferido</p>
          <p class="text-xs text-gray-700">{student.preferred_schedule}</p>
        </div>
      {/if}

    <!-- ===== Notas ===== -->
    {:else if drawerTab === 'notes'}
      <div class="border-b border-gray-100 p-4">
        <textarea
          bind:value={newNoteContent}
          placeholder="Adicionar nota pós-aula..."
          rows="3"
          class="w-full resize-none rounded-lg border border-gray-200 p-2.5 text-xs
                 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
        ></textarea>
        <div class="mt-2 flex gap-2">
          <input
            bind:value={newNoteDate}
            type="date"
            class="flex-1 rounded border border-gray-200 px-2 py-1 text-xs focus:border-blue-500 focus:outline-none"
          />
          <button
            on:click={handleAddNote}
            disabled={savingNote || !newNoteContent.trim()}
            class="rounded-lg bg-blue-600 px-3 py-1 text-xs font-semibold text-white
                   transition hover:bg-blue-700 disabled:opacity-50"
          >{savingNote ? '...' : 'Salvar'}</button>
        </div>
        <input
          bind:value={newNoteTags}
          placeholder="Tags separadas por vírgula (ex: gramática, listening)"
          class="mt-2 w-full rounded border border-gray-200 px-2 py-1 text-xs focus:border-blue-500 focus:outline-none"
        />
      </div>
      {#if loadingNotes}
        <div class="flex justify-center py-8">
          <div class="h-5 w-5 animate-spin rounded-full border-2 border-blue-600 border-t-transparent"></div>
        </div>
      {:else if notes.length === 0}
        <p class="p-4 text-center text-xs text-gray-400">Nenhuma nota cadastrada.</p>
      {:else}
        <ul class="divide-y divide-gray-50">
          {#each notes as note}
            <li class="group px-4 py-3">
              <div class="flex items-start justify-between gap-2">
                <p class="text-xs text-gray-700 leading-relaxed">{note.content}</p>
                {#if note.created_by === $currentUser?.id || isOwnerOrAdmin}
                  <button
                    on:click={() => handleDeleteNote(note)}
                    class="invisible flex-shrink-0 text-gray-300 transition hover:text-red-500 group-hover:visible"
                    title="Remover nota"
                  >
                    <svg class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
                    </svg>
                  </button>
                {/if}
              </div>
              <div class="mt-1.5 flex flex-wrap items-center gap-1.5">
                {#if note.lesson_date}
                  <span class="text-xs text-gray-400">{formatDate(note.lesson_date)}</span>
                {/if}
                {#if note.tags}
                  {#each note.tags as tag}
                    <span class="rounded-full bg-gray-100 px-1.5 py-0.5 text-xs text-gray-500">#{tag}</span>
                  {/each}
                {/if}
                <span class="ml-auto text-xs text-gray-300">{formatDateTime(note.created_at)}</span>
              </div>
            </li>
          {/each}
        </ul>
      {/if}

    <!-- ===== Materiais ===== -->
    {:else if drawerTab === 'materials'}
      <div class="border-b border-gray-100 p-4 space-y-2">
        <div class="flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800 ring-1 ring-amber-200">
          <svg class="mt-0.5 h-4 w-4 flex-shrink-0" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
          </svg>
          <span>
            Compartilhe <strong>links</strong> de vídeos do YouTube, arquivos do
            Google Drive, PDFs hospedados, etc. Upload direto de arquivos não é
            aceito — cole aqui o link de compartilhamento.
          </span>
        </div>
        <input
          bind:value={newMaterialTitle}
          placeholder="Título (ex: Lição de casa — Unit 5)"
          class="w-full rounded border border-gray-200 px-2 py-1.5 text-xs focus:border-teal-500 focus:outline-none"
        />
        <input
          bind:value={newMaterialUrl}
          placeholder="URL (Google Drive, YouTube, PDF...)"
          type="url"
          class="w-full rounded border border-gray-200 px-2 py-1.5 text-xs focus:border-teal-500 focus:outline-none"
        />
        <div class="flex gap-2">
          <input
            bind:value={newMaterialDesc}
            placeholder="Descrição opcional"
            class="flex-1 rounded border border-gray-200 px-2 py-1.5 text-xs focus:border-teal-500 focus:outline-none"
          />
          <button
            on:click={handleAddMaterial}
            disabled={savingMaterial || !newMaterialTitle.trim() || !newMaterialUrl.trim()}
            class="rounded-lg bg-teal-600 px-3 py-1 text-xs font-semibold text-white
                   transition hover:bg-teal-700 disabled:opacity-50"
          >{savingMaterial ? '...' : 'Salvar'}</button>
        </div>
      </div>
      {#if loadingMaterials}
        <div class="flex justify-center py-8">
          <div class="h-5 w-5 animate-spin rounded-full border-2 border-teal-600 border-t-transparent"></div>
        </div>
      {:else if materials.length === 0}
        <p class="p-4 text-center text-xs text-gray-400">Nenhum material compartilhado.</p>
      {:else}
        <ul class="divide-y divide-gray-50">
          {#each materials as m}
            <li class="group px-4 py-3">
              <div class="flex items-start justify-between gap-2">
                <a
                  href={m.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  class="min-w-0 flex-1 text-xs font-medium text-teal-700 hover:text-teal-900 truncate"
                  title={m.url}
                >{m.title}</a>
                <button
                  on:click={() => handleDeleteMaterial(m)}
                  class="invisible flex-shrink-0 text-gray-300 transition hover:text-red-500 group-hover:visible"
                  title="Remover material"
                >
                  <svg class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
              {#if m.description}
                <p class="mt-0.5 text-xs text-gray-400 truncate">{m.description}</p>
              {/if}
              <p class="mt-1 text-xs text-gray-300">{formatDateTime(m.created_at)}</p>
            </li>
          {/each}
        </ul>
      {/if}

    <!-- ===== IA ===== -->
    {:else if drawerTab === 'ai'}
      <div class="space-y-4 p-4">
        <!-- Resumo de progresso -->
        <div class="rounded-xl border border-gray-100 p-4">
          <div class="mb-3 flex items-center gap-2">
            <svg class="h-4 w-4 text-purple-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"/>
            </svg>
            <p class="text-xs font-semibold text-gray-700">Resumo de progresso</p>
          </div>
          <div class="mb-3 flex items-center gap-2">
            <label class="text-xs text-gray-500">Últimas</label>
            <select bind:value={aiLastNNotes} class="rounded border border-gray-200 px-2 py-1 text-xs focus:outline-none">
              {#each [5, 10, 20, 50] as n}<option value={n}>{n} notas</option>{/each}
            </select>
          </div>
          {#if aiProgressError}
            <p class="mb-2 text-xs text-red-500">{aiProgressError}</p>
          {/if}
          {#if aiProgress}
            <div class="mb-3 max-h-60 overflow-y-auto rounded-lg bg-purple-50 p-3 text-xs leading-relaxed text-gray-700 whitespace-pre-wrap">
              {aiProgress.summary}
              {#if aiProgress.simulated}
                <p class="mt-2 text-purple-400 italic">(modo simulado — sem API key)</p>
              {/if}
            </div>
          {/if}
          <button
            on:click={handleAIProgress}
            disabled={aiLoadingProgress}
            class="flex items-center gap-1.5 rounded-lg bg-purple-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-purple-700 disabled:opacity-60 transition"
          >
            {#if aiLoadingProgress}
              <span class="h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
            {/if}
            Gerar resumo
          </button>
        </div>

        <!-- Sugestão de próxima aula -->
        <div class="rounded-xl border border-gray-100 p-4">
          <div class="mb-3 flex items-center gap-2">
            <svg class="h-4 w-4 text-blue-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z"/>
            </svg>
            <p class="text-xs font-semibold text-gray-700">Sugestão para próxima aula</p>
          </div>
          {#if aiNextError}
            <p class="mb-2 text-xs text-red-500">{aiNextError}</p>
          {/if}
          {#if aiNextLesson}
            <div class="mb-3 max-h-60 overflow-y-auto rounded-lg bg-blue-50 p-3 text-xs leading-relaxed text-gray-700 whitespace-pre-wrap">
              {aiNextLesson.suggestion}
              {#if aiNextLesson.simulated}
                <p class="mt-2 text-blue-400 italic">(modo simulado — sem API key)</p>
              {/if}
            </div>
          {/if}
          <button
            on:click={handleAINextLesson}
            disabled={aiLoadingNext}
            class="flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition"
          >
            {#if aiLoadingNext}
              <span class="h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
            {/if}
            Gerar sugestão
          </button>
        </div>

        <!-- Risco de Evasão -->
        <div class="rounded-xl border border-gray-100 p-4">
          <div class="mb-3 flex items-center gap-2">
            <svg class="h-4 w-4 text-red-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/>
            </svg>
            <p class="text-xs font-semibold text-gray-700">Risco de Evasão</p>
          </div>
          {#if aiEvasionError}
            <p class="mb-2 text-xs text-red-500">{aiEvasionError}</p>
          {/if}
          {#if aiEvasionRisk}
            {@const riskColor = aiEvasionRisk.level === 'alto' ? 'bg-red-500' : aiEvasionRisk.level === 'médio' ? 'bg-orange-400' : aiEvasionRisk.level === 'simulado' ? 'bg-gray-400' : 'bg-green-500'}
            {@const riskBg = aiEvasionRisk.level === 'alto' ? 'bg-red-50 ring-red-200' : aiEvasionRisk.level === 'médio' ? 'bg-orange-50 ring-orange-200' : aiEvasionRisk.level === 'simulado' ? 'bg-gray-50 ring-gray-200' : 'bg-green-50 ring-green-200'}
            {@const riskText = aiEvasionRisk.level === 'alto' ? 'text-red-700' : aiEvasionRisk.level === 'médio' ? 'text-orange-700' : aiEvasionRisk.level === 'simulado' ? 'text-gray-500' : 'text-green-700'}
            <div class="mb-3 rounded-lg {riskBg} ring-1 p-3">
              <div class="mb-2 flex items-center justify-between">
                <span class="text-xs font-semibold {riskText} capitalize">{aiEvasionRisk.level}</span>
                <span class="text-lg font-bold {riskText}">{aiEvasionRisk.score}/100</span>
              </div>
              <div class="mb-2 h-2 w-full overflow-hidden rounded-full bg-white/60">
                <div class="h-2 rounded-full {riskColor} transition-all" style="width: {aiEvasionRisk.score}%"></div>
              </div>
              {#if aiEvasionRisk.factors.length > 0}
                <ul class="mb-2 space-y-0.5">
                  {#each aiEvasionRisk.factors as f}
                    <li class="flex items-start gap-1 text-xs {riskText}">
                      <span class="mt-0.5 shrink-0">•</span>{f}
                    </li>
                  {/each}
                </ul>
              {/if}
              {#if aiEvasionRisk.recommendation}
                <p class="text-xs font-medium {riskText} border-t border-current/20 pt-2">{aiEvasionRisk.recommendation}</p>
              {/if}
              {#if aiEvasionRisk.simulated}
                <p class="mt-1 text-xs text-gray-400 italic">(modo simulado — sem API key)</p>
              {/if}
            </div>
          {/if}
          <button
            on:click={handleAIEvasionRisk}
            disabled={aiLoadingEvasion}
            class="flex items-center gap-1.5 rounded-lg bg-red-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-600 disabled:opacity-60 transition"
          >
            {#if aiLoadingEvasion}
              <span class="h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
            {/if}
            Analisar risco
          </button>
        </div>

        <!-- Health Score -->
        <div class="rounded-xl border border-gray-100 p-4">
          <div class="mb-3 flex items-center gap-2">
            <svg class="h-4 w-4 text-emerald-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z"/>
            </svg>
            <p class="text-xs font-semibold text-gray-700">Health Score</p>
          </div>
          {#if aiHealthError}
            <p class="mb-2 text-xs text-red-500">{aiHealthError}</p>
          {/if}
          {#if aiHealthScore}
            {@const hColor = aiHealthScore.level === 'alto' ? 'bg-emerald-500' : aiHealthScore.level === 'médio' ? 'bg-yellow-400' : aiHealthScore.level === 'simulado' ? 'bg-gray-400' : 'bg-red-400'}
            {@const hBg = aiHealthScore.level === 'alto' ? 'bg-emerald-50 ring-emerald-200' : aiHealthScore.level === 'médio' ? 'bg-yellow-50 ring-yellow-200' : aiHealthScore.level === 'simulado' ? 'bg-gray-50 ring-gray-200' : 'bg-red-50 ring-red-200'}
            {@const hText = aiHealthScore.level === 'alto' ? 'text-emerald-700' : aiHealthScore.level === 'médio' ? 'text-yellow-700' : aiHealthScore.level === 'simulado' ? 'text-gray-500' : 'text-red-700'}
            <div class="mb-3 rounded-lg {hBg} ring-1 p-3">
              <div class="mb-2 flex items-center justify-between">
                <span class="text-xs font-semibold {hText} capitalize">{aiHealthScore.level}</span>
                <span class="text-lg font-bold {hText}">{aiHealthScore.score}/100</span>
              </div>
              <div class="mb-2 h-2 w-full overflow-hidden rounded-full bg-white/60">
                <div class="h-2 rounded-full {hColor} transition-all" style="width: {aiHealthScore.score}%"></div>
              </div>
              {#if aiHealthScore.highlights.length > 0}
                <div class="mb-1.5">
                  <p class="mb-1 text-xs font-semibold {hText}">Pontos positivos</p>
                  <ul class="space-y-0.5">
                    {#each aiHealthScore.highlights as h}
                      <li class="flex items-start gap-1 text-xs {hText}"><span class="mt-0.5 shrink-0">✓</span>{h}</li>
                    {/each}
                  </ul>
                </div>
              {/if}
              {#if aiHealthScore.alerts.length > 0}
                <div class="border-t border-current/20 pt-1.5">
                  <p class="mb-1 text-xs font-semibold text-orange-600">Alertas</p>
                  <ul class="space-y-0.5">
                    {#each aiHealthScore.alerts as a}
                      <li class="flex items-start gap-1 text-xs text-orange-600"><span class="mt-0.5 shrink-0">!</span>{a}</li>
                    {/each}
                  </ul>
                </div>
              {/if}
              {#if aiHealthScore.simulated}
                <p class="mt-1 text-xs text-gray-400 italic">(modo simulado — sem API key)</p>
              {/if}
            </div>
          {/if}
          <button
            on:click={handleAIHealthScore}
            disabled={aiLoadingHealth}
            class="flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60 transition"
          >
            {#if aiLoadingHealth}
              <span class="h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
            {/if}
            Calcular health score
          </button>
        </div>
      </div>

    <!-- ===== Portal ===== -->
    {:else if drawerTab === 'portal'}
      <div class="p-4 space-y-4">
        <p class="text-xs text-gray-500">
          Controle o acesso do aluno à <strong>Área do Aluno</strong> — o portal onde ele visualiza aulas, faturas e progresso.
        </p>
        {#if portalError}
          <div class="rounded-lg bg-red-50 px-3 py-2.5 text-xs text-red-600 ring-1 ring-red-200">{portalError}</div>
        {/if}
        {#if portalTempPassword}
          <div class="rounded-xl bg-amber-50 p-4 ring-1 ring-amber-200">
            <p class="mb-1 text-xs font-semibold text-amber-800">Senha temporária gerada</p>
            <p class="text-xs text-amber-700">Compartilhe com o aluno. Exibida apenas uma vez.</p>
            <div class="mt-2 flex items-center gap-2 rounded-lg bg-white px-3 py-2 ring-1 ring-amber-200">
              <code class="flex-1 text-sm font-bold tracking-widest text-amber-900">{portalTempPassword}</code>
              <button
                on:click={() => { if (portalTempPassword) navigator.clipboard.writeText(portalTempPassword); }}
                class="text-amber-500 hover:text-amber-700 transition"
                title="Copiar"
              >
                <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"/>
                </svg>
              </button>
            </div>
            <p class="mt-2 text-xs text-amber-600">
              Login: <span class="font-medium">{student.email ?? '(sem e-mail)'}</span>
            </p>
            {#if $currentTenant}
              <p class="mt-1 text-xs text-amber-600">
                URL:
                <a
                  href="/{$currentTenant.subdomain}/portal/login"
                  target="_blank"
                  class="font-medium underline hover:text-amber-800 transition"
                >{window.location.origin}/{$currentTenant.subdomain}/portal/login</a>
              </p>
            {/if}
          </div>
        {/if}
        {#if !student.email}
          <div class="rounded-lg bg-amber-50 px-3 py-2.5 text-xs text-amber-700 ring-1 ring-amber-200">
            O aluno precisa ter um e-mail cadastrado para acessar o portal.
          </div>
        {/if}
        <div class="flex flex-col gap-2">
          <button
            on:click={handleSetPortalAccess}
            disabled={portalLoading || !student.email}
            class="flex items-center justify-center gap-2 rounded-lg bg-green-600 px-4 py-2 text-xs font-semibold text-white hover:bg-green-700 disabled:opacity-60 transition"
          >
            {#if portalLoading}
              <span class="h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
            {/if}
            {hasPortalAccess(student) ? 'Resetar senha do portal' : 'Ativar acesso ao portal'}
          </button>
          {#if hasPortalAccess(student)}
            <button
              on:click={handleRevokePortalAccess}
              disabled={portalLoading}
              class="flex items-center justify-center gap-2 rounded-lg border border-red-200 px-4 py-2 text-xs font-semibold text-red-600 hover:bg-red-50 disabled:opacity-60 transition"
            >Revogar acesso</button>
          {/if}
        </div>
      </div>

    <!-- ===== Contratos ===== -->
    {:else if drawerTab === 'contracts'}
      <div class="p-4 space-y-3">
        <div class="flex items-center justify-between">
          <p class="text-xs font-semibold uppercase tracking-wider text-gray-400">Contratos do aluno</p>
          <a
            href="/app/contracts/new?student_id={student.id}"
            class="rounded-lg bg-orange-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-orange-600 transition"
          >+ Novo</a>
        </div>
        {#if loadingContracts}
          <div class="flex justify-center py-8">
            <div class="h-5 w-5 animate-spin rounded-full border-2 border-orange-500 border-t-transparent"></div>
          </div>
        {:else if studentContracts.length === 0}
          <div class="py-6 text-center space-y-3">
            <p class="text-xs text-gray-400">Nenhum contrato encontrado para este aluno.</p>
            <a
              href="/app/contracts/new?student_id={student.id}"
              class="inline-flex items-center gap-1.5 rounded-lg bg-orange-500 px-4 py-2 text-xs font-semibold text-white hover:bg-orange-600 transition"
            >
              <svg class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
              </svg>
              Criar primeiro contrato
            </a>
          </div>
        {:else}
          <ul class="divide-y divide-gray-50">
            {#each studentContracts as c}
              <li class="py-2.5">
                <div class="flex items-start justify-between gap-2">
                  <div class="min-w-0">
                    <a
                      href="/app/contracts/{c.id}"
                      class="text-xs font-medium text-gray-800 hover:text-blue-600 truncate block"
                      title={c.title}
                    >{c.title}</a>
                    <p class="mt-0.5 text-xs text-gray-400">
                      {new Date(c.valid_from + 'T00:00:00').toLocaleDateString('pt-BR')}
                      {c.valid_until ? ' → ' + new Date(c.valid_until + 'T00:00:00').toLocaleDateString('pt-BR') : ' → indeterminado'}
                    </p>
                  </div>
                  <span class="shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold {CONTRACT_STATUS_COLORS[c.status]}">
                    {CONTRACT_STATUS_LABELS[c.status]}
                  </span>
                </div>
              </li>
            {/each}
          </ul>
        {/if}
      </div>
    {/if}

  </div>
</div>

{#if terminateOpen}
  <TerminateStudentModal
    studentId={student.id}
    studentName={student.full_name}
    on:close={() => (terminateOpen = false)}
    on:done={handleTerminated}
  />
{/if}
