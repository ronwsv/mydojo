<script lang="ts">
  import LevelEquivalenceInfo from '$lib/components/shared/LevelEquivalenceInfo.svelte';
  import { onMount } from 'svelte';
  import { currentUser } from '$lib/stores/auth';
  import {
    listLeads, getLead, createLead, updateLead, archiveLead, convertLead,
    STAGE_LABELS, STAGE_COLORS, SOURCE_LABELS,
    type LeadList, type LeadRead, type LeadCreate, type LeadUpdate, type LeadConvertRequest,
    type LeadStage, type LeadSource,
  } from '$lib/api/crm';
  import { LANGUAGE_LABELS, type Language, type LanguageLevel, type ContractType, type BillingType } from '$lib/api/students';
  import Paginator from '$lib/components/shared/Paginator.svelte';

  // ---------------------------------------------------------------------------
  // Estado principal
  // ---------------------------------------------------------------------------

  let leads: LeadList[] = [];
  let totalLeads = 0;
  let skip = 0;
  let limit = 50;
  let loading = true;
  let error = '';

  let search = '';
  let stageFilter: LeadStage | '' = '';
  let sourceFilter: LeadSource | '' = '';
  let searchTimer: ReturnType<typeof setTimeout>;

  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  // ---------------------------------------------------------------------------
  // Drawer de edição
  // ---------------------------------------------------------------------------

  let selectedLead: LeadRead | null = null;
  let drawerOpen = false;

  let editStage: LeadStage = 'novo';
  let editNotes = '';
  let editPhone = '';
  let editEmail = '';
  let savingEdit = false;
  let saveError = '';

  async function openDrawer(l: LeadList) {
    drawerOpen = true;
    selectedLead = null;
    try {
      selectedLead = await getLead(l.id);
      editStage = selectedLead.stage;
      editNotes = selectedLead.notes ?? '';
      editPhone = selectedLead.phone ?? '';
      editEmail = selectedLead.email ?? '';
    } catch { selectedLead = l as unknown as LeadRead; }
  }

  function closeDrawer() {
    drawerOpen = false;
    selectedLead = null;
    saveError = '';
  }

  async function saveDrawer() {
    if (!selectedLead) return;
    savingEdit = true;
    saveError = '';
    try {
      const body: LeadUpdate = {
        stage: editStage,
        notes: editNotes,          // sempre envia — permite limpar notas existentes
        phone: editPhone || undefined,
        email: editEmail || undefined,
      };
      const updated = await updateLead(selectedLead.id, body);
      leads = leads.map(l => l.id === updated.id
        ? { ...l, stage: updated.stage, phone: updated.phone, email: updated.email }
        : l);
      closeDrawer();
    } catch (e: any) {
      saveError = e?.message ?? 'Erro ao salvar.';
    } finally {
      savingEdit = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Modal de criação
  // ---------------------------------------------------------------------------

  let showCreate = false;
  let newName = '';
  let newEmail = '';
  let newPhone = '';
  let newSource: LeadSource = 'outro';
  let newLanguage: Language = 'english';
  let newNotes = '';
  let creating = false;
  let createError = '';

  function openCreate() {
    newName = ''; newEmail = ''; newPhone = '';
    newSource = 'outro'; newLanguage = 'english'; newNotes = '';
    createError = '';
    showCreate = true;
  }

  async function submitCreate() {
    if (!newName.trim()) { createError = 'Nome é obrigatório.'; return; }
    creating = true;
    createError = '';
    try {
      const body: LeadCreate = {
        full_name: newName.trim(),
        email: newEmail || undefined,
        phone: newPhone || undefined,
        source: newSource,
        language: newLanguage,
        notes: newNotes || undefined,
      };
      const lead = await createLead(body);
      leads = [lead, ...leads];
      showCreate = false;
    } catch (e: any) {
      createError = e?.message ?? 'Erro ao criar lead.';
    } finally {
      creating = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Arquivamento
  // ---------------------------------------------------------------------------

  let archiveTarget: LeadList | null = null;
  let archiving = false;

  async function confirmArchive() {
    if (!archiveTarget) return;
    archiving = true;
    try {
      await archiveLead(archiveTarget.id);
      leads = leads.filter(l => l.id !== archiveTarget!.id);
      if (selectedLead?.id === archiveTarget.id) closeDrawer();
      archiveTarget = null;
    } catch { /* ignora */ }
    finally { archiving = false; }
  }

  // ---------------------------------------------------------------------------
  // Modal de conversão
  // ---------------------------------------------------------------------------

  let convertTarget: LeadList | null = null;
  let convertStartDate = '';
  let convertFirstDue = '';
  let convertContractType: ContractType = 'monthly';
  let convertMonthly = '';
  let convertBillingDay = '5';
  let convertNumInvoices = '1';
  let convertBillingType: BillingType = 'PIX';
  let convertLevel: LanguageLevel = 'A1';
  let convertFreq = '2';
  let converting = false;
  let convertError = '';
  let convertedStudentId: number | null = null;

  function openConvert(l: LeadList) {
    convertTarget = l;
    convertStartDate = ''; convertFirstDue = '';
    convertContractType = 'monthly'; convertMonthly = '';
    convertBillingDay = '5'; convertNumInvoices = '1';
    convertBillingType = 'PIX'; convertLevel = 'A1'; convertFreq = '2';
    convertError = ''; convertedStudentId = null;
  }

  async function submitConvert() {
    if (!convertTarget) return;
    if (!convertStartDate || !convertFirstDue) { convertError = 'Preencha as datas.'; return; }
    converting = true;
    convertError = '';
    try {
      const body: LeadConvertRequest = {
        start_date: convertStartDate,
        first_due_date: convertFirstDue,
        contract_type: convertContractType,
        monthly_value: convertMonthly ? parseFloat(convertMonthly) : undefined,
        billing_day: parseInt(convertBillingDay),
        num_invoices: parseInt(convertNumInvoices),
        billing_type: convertBillingType,
        level: convertLevel,
        weekly_frequency: parseInt(convertFreq),
      };
      const result = await convertLead(convertTarget.id, body);
      leads = leads.map(l => l.id === convertTarget!.id ? { ...l, stage: 'fechado' as LeadStage, converted_student_id: result.student.id } : l);
      convertedStudentId = result.student.id;
    } catch (e: any) {
      convertError = e?.message ?? 'Erro ao converter.';
    } finally {
      converting = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Carga de dados
  // ---------------------------------------------------------------------------

  onMount(() => loadLeads());

  async function loadLeads() {
    loading = true;
    error = '';
    try {
      const page = await listLeads({
        search:   search || undefined,
        stage:    stageFilter || undefined,
        source:   sourceFilter || undefined,
        skip,
        limit,
      });
      leads = page.items;
      totalLeads = page.total;
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar leads.';
    } finally {
      loading = false;
    }
  }

  function loadLeadsFromFirst() {
    skip = 0;
    loadLeads();
  }

  function onSearchInput() {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadLeadsFromFirst, 350);
  }

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------

  function fmtDate(iso: string) {
    return new Date(iso).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: '2-digit' });
  }
</script>

<svelte:head>
  <title>CRM — Bazarof</title>
</svelte:head>

<!-- Modelo Relatórios: cresce natural; scroll page-level. -->
<div class="md:flex md:gap-0">

  <!-- Coluna principal: em mobile block, em md+ flex item da row acima. -->
  <div class="md:flex md:min-w-0 md:flex-1 md:flex-col">

    <!-- Header da página -->
    <div class="mb-5 flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-xl font-bold text-gray-900">CRM — Funil de Vendas</h1>
        <p class="mt-0.5 text-sm text-gray-500">Leads e potenciais alunos</p>
      </div>
      {#if isOwnerOrAdmin}
        <button
          on:click={openCreate}
          class="flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white transition hover:opacity-90"
          style="background-color: #1e3a5f;"
        >
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
          </svg>
          Novo Lead
        </button>
      {/if}
    </div>

    <!-- Filtros -->
    <div class="mb-4 flex flex-wrap gap-2">
      <!-- Search: ocupa linha inteira em <sm, divide em sm+ -->
      <div class="relative w-full sm:w-auto sm:flex-1 sm:min-w-[200px]">
        <svg class="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/>
        </svg>
        <input
          bind:value={search}
          on:input={onSearchInput}
          type="text"
          placeholder="Buscar por nome, email ou telefone..."
          class="w-full rounded-lg border border-gray-200 bg-white py-2 pl-9 pr-3 text-sm text-gray-900 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
        />
      </div>

      <select
        bind:value={stageFilter}
        on:change={loadLeadsFromFirst}
        class="min-w-0 flex-1 rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-700 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 sm:flex-none"
      >
        <option value="">Todos os estágios</option>
        <option value="novo">Novo</option>
        <option value="contato">Em contato</option>
        <option value="proposta">Proposta</option>
        <option value="fechado">Fechado</option>
        <option value="perdido">Perdido</option>
      </select>

      <select
        bind:value={sourceFilter}
        on:change={loadLeadsFromFirst}
        class="min-w-0 flex-1 rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-gray-700 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 sm:flex-none"
      >
        <option value="">Todas as origens</option>
        <option value="site">Site</option>
        <option value="instagram">Instagram</option>
        <option value="indicacao">Indicação</option>
        <option value="whatsapp">WhatsApp</option>
        <option value="google">Google</option>
        <option value="outro">Outro</option>
      </select>
    </div>

    <!-- Tabela: cresce natural; scroll vertical é page-level, horizontal interno. -->
    <div class="overflow-x-auto rounded-xl border border-gray-200 bg-white">

      {#if loading}
        <div class="flex items-center justify-center py-20 text-sm text-gray-400">Carregando...</div>

      {:else if error}
        <div class="flex items-center justify-center py-20 text-sm text-red-500">{error}</div>

      {:else if leads.length === 0}
        <div class="flex flex-col items-center justify-center py-20 text-sm text-gray-400">
          <svg class="mb-3 h-10 w-10 text-gray-300" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M3 4a1 1 0 011-1h4a1 1 0 011 1v4a1 1 0 01-1 1H4a1 1 0 01-1-1V4zm0 8a1 1 0 011-1h4a1 1 0 011 1v4a1 1 0 01-1 1H4a1 1 0 01-1-1v-4zm8-8a1 1 0 011-1h4a1 1 0 011 1v4a1 1 0 01-1 1h-4a1 1 0 01-1-1V4zm0 8a1 1 0 011-1h4a1 1 0 011 1v4a1 1 0 01-1 1h-4a1 1 0 01-1-1v-4z"/>
          </svg>
          Nenhum lead encontrado.
        </div>

      {:else}
        <table class="w-full text-left text-sm">
          <thead>
            <tr class="border-b border-gray-100 text-xs font-semibold uppercase tracking-wider text-gray-400">
              <th class="px-4 py-3">Nome</th>
              <th class="px-4 py-3 hidden sm:table-cell">Contato</th>
              <th class="px-4 py-3">Estágio</th>
              <th class="px-4 py-3 hidden md:table-cell">Origem</th>
              <th class="px-4 py-3 hidden lg:table-cell">Idioma</th>
              <th class="px-4 py-3 hidden lg:table-cell">Data</th>
              <th class="px-4 py-3 text-right">Ações</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-50">
            {#each leads as lead (lead.id)}
              <tr class="group hover:bg-gray-50 transition-colors">
                <td class="px-4 py-3">
                  <button
                    class="font-medium text-gray-900 hover:text-blue-700 text-left"
                    on:click={() => openDrawer(lead)}
                  >
                    {lead.full_name}
                  </button>
                  {#if lead.converted_student_id}
                    <span class="ml-2 text-xs text-green-600">(convertido)</span>
                  {/if}
                </td>
                <td class="px-4 py-3 text-gray-500 hidden sm:table-cell">
                  {#if lead.email}
                    <div class="truncate max-w-[160px]">{lead.email}</div>
                  {/if}
                  {#if lead.phone}
                    <div class="text-xs text-gray-400">{lead.phone}</div>
                  {/if}
                </td>
                <td class="px-4 py-3">
                  <span class="inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium {STAGE_COLORS[lead.stage]}">
                    {STAGE_LABELS[lead.stage]}
                  </span>
                </td>
                <td class="px-4 py-3 text-gray-500 hidden md:table-cell">{SOURCE_LABELS[lead.source]}</td>
                <td class="px-4 py-3 text-gray-500 hidden lg:table-cell">{LANGUAGE_LABELS[lead.language]}</td>
                <td class="px-4 py-3 text-gray-400 hidden lg:table-cell">{fmtDate(lead.created_at)}</td>
                <td class="px-4 py-3 text-right">
                  <div class="flex items-center justify-end gap-1">
                    <!-- Ver / Editar -->
                    <button
                      on:click={() => openDrawer(lead)}
                      class="rounded p-1.5 text-gray-400 hover:bg-gray-100 hover:text-gray-700 transition"
                      title={isOwnerOrAdmin ? 'Editar' : 'Ver detalhes'}
                    >
                      <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" d={isOwnerOrAdmin
                          ? 'M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z'
                          : 'M15 12a3 3 0 11-6 0 3 3 0 016 0zm6 0c0 5.523-4.477 10-10 10S2 17.523 2 12 6.477 2 12 2s10 4.477 10 10z'}
                        />
                      </svg>
                    </button>
                    {#if isOwnerOrAdmin}
                      <!-- Converter -->
                      {#if lead.stage !== 'fechado' && lead.stage !== 'perdido'}
                        <button
                          on:click={() => openConvert(lead)}
                          class="rounded p-1.5 text-gray-400 hover:bg-green-50 hover:text-green-600 transition"
                          title="Converter em aluno"
                        >
                          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
                          </svg>
                        </button>
                      {/if}
                      <!-- Arquivar -->
                      <button
                        on:click={() => { archiveTarget = lead; }}
                        class="rounded p-1.5 text-gray-400 hover:bg-red-50 hover:text-red-500 transition"
                        title="Arquivar"
                      >
                        <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/>
                        </svg>
                      </button>
                    {/if}
                  </div>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      {/if}
      <Paginator total={totalLeads} {skip} {limit}
        on:change={(e) => { skip = e.detail.skip; limit = e.detail.limit; loadLeads(); }} />

    </div>
  </div>

  <!-- ======================================================================
       Drawer de edição
       ====================================================================== -->
  {#if drawerOpen}
    <div class="fixed inset-0 z-40 flex justify-end" role="dialog" aria-modal="true">
      <div
        class="absolute inset-0 bg-black/30"
        on:click={closeDrawer}
        role="presentation"
        aria-hidden="true"
      ></div>
      <div class="relative z-10 flex w-full max-w-md flex-col overflow-y-auto bg-white shadow-xl">

        <!-- Cabeçalho -->
        <div class="flex items-center justify-between border-b border-gray-200 px-5 py-4">
          <h2 class="text-base font-semibold text-gray-900">
            {selectedLead?.full_name ?? 'Lead'}
          </h2>
          <button on:click={closeDrawer} class="rounded p-1 text-gray-400 hover:text-gray-600 transition">
            <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
            </svg>
          </button>
        </div>

        <!-- Conteúdo -->
        <div class="flex-1 space-y-5 px-5 py-5">

          {#if !selectedLead}
            <div class="text-sm text-gray-400">Carregando...</div>
          {:else}

            <div class="space-y-1 text-sm text-gray-600">
              <div><span class="font-medium text-gray-700">Origem:</span> {SOURCE_LABELS[selectedLead.source]}</div>
              <div><span class="font-medium text-gray-700">Idioma:</span> {LANGUAGE_LABELS[selectedLead.language]}</div>
              {#if selectedLead.converted_student_id}
                <div class="text-green-600 font-medium">Convertido em aluno (ID {selectedLead.converted_student_id})</div>
              {/if}
            </div>

            <!-- Estágio -->
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Estágio</label>
              <select
                bind:value={editStage}
                disabled={!isOwnerOrAdmin}
                class="w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-500"
              >
                <option value="novo">Novo</option>
                <option value="contato">Em contato</option>
                <option value="proposta">Proposta</option>
                <option value="fechado">Fechado</option>
                <option value="perdido">Perdido</option>
              </select>
            </div>

            <!-- Email -->
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">E-mail</label>
              <input
                bind:value={editEmail}
                type="email"
                disabled={!isOwnerOrAdmin}
                class="w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-500"
              />
            </div>

            <!-- Telefone -->
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Telefone</label>
              <input
                bind:value={editPhone}
                type="tel"
                disabled={!isOwnerOrAdmin}
                class="w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-500"
              />
            </div>

            <!-- Notas -->
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Notas</label>
              <textarea
                bind:value={editNotes}
                rows="4"
                disabled={!isOwnerOrAdmin}
                class="w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none disabled:bg-gray-50 disabled:text-gray-500"
              ></textarea>
            </div>

            {#if saveError}
              <p class="text-sm text-red-600">{saveError}</p>
            {/if}

          {/if}
        </div>

        <!-- Rodapé -->
        <div class="border-t border-gray-200 px-5 py-4">
          {#if isOwnerOrAdmin}
            <button
              on:click={saveDrawer}
              disabled={savingEdit || !selectedLead}
              class="w-full rounded-lg py-2 text-sm font-semibold text-white transition disabled:opacity-50"
              style="background-color: #1e3a5f;"
            >
              {savingEdit ? 'Salvando...' : 'Salvar alterações'}
            </button>
          {:else}
            <p class="text-center text-xs text-gray-400">Visualização somente leitura</p>
          {/if}
        </div>

      </div>
    </div>
  {/if}

  <!-- ======================================================================
       Modal de criação
       ====================================================================== -->
  {#if showCreate}
    <div class="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <div
        class="absolute inset-0 bg-black/40"
        on:click={() => showCreate = false}
        role="presentation"
        aria-hidden="true"
      ></div>
      <div class="relative z-10 w-full max-w-md rounded-2xl bg-white shadow-2xl">
        <div class="border-b border-gray-100 px-5 py-4">
          <h2 class="text-base font-semibold text-gray-900">Novo Lead</h2>
        </div>
        <div class="space-y-4 px-5 py-5">

          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Nome *</label>
            <input bind:value={newName} type="text" placeholder="Nome completo"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>

          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">E-mail</label>
              <input bind:value={newEmail} type="email"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Telefone</label>
              <input bind:value={newPhone} type="tel"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
            </div>
          </div>

          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Origem</label>
              <select bind:value={newSource}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
                <option value="outro">Outro</option>
                <option value="site">Site</option>
                <option value="instagram">Instagram</option>
                <option value="indicacao">Indicação</option>
                <option value="whatsapp">WhatsApp</option>
                <option value="google">Google</option>
              </select>
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Idioma</label>
              <select bind:value={newLanguage}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
                <option value="english">Inglês</option>
                <option value="spanish">Espanhol</option>
                <option value="french">Francês</option>
                <option value="german">Alemão</option>
                <option value="italian">Italiano</option>
                <option value="portuguese">Português</option>
                <option value="other">Outro</option>
              </select>
            </div>
          </div>

          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Notas</label>
            <textarea bind:value={newNotes} rows="3" placeholder="Observações iniciais..."
              class="w-full resize-none rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"></textarea>
          </div>

          {#if createError}
            <p class="text-sm text-red-600">{createError}</p>
          {/if}
        </div>
        <div class="flex gap-3 border-t border-gray-100 px-5 py-4">
          <button on:click={() => showCreate = false}
            class="flex-1 rounded-lg border border-gray-200 py-2 text-sm font-medium text-gray-600 hover:bg-gray-50 transition">
            Cancelar
          </button>
          <button on:click={submitCreate} disabled={creating}
            class="flex-1 rounded-lg py-2 text-sm font-semibold text-white transition disabled:opacity-50"
            style="background-color: #1e3a5f;">
            {creating ? 'Criando...' : 'Criar Lead'}
          </button>
        </div>
      </div>
    </div>
  {/if}

  <!-- ======================================================================
       Modal de conversão
       ====================================================================== -->
  {#if convertTarget}
    <div class="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <div
        class="absolute inset-0 bg-black/40"
        on:click={() => convertTarget = null}
        role="presentation"
        aria-hidden="true"
      ></div>
      <div class="relative z-10 w-full max-w-lg rounded-2xl bg-white shadow-2xl">
        <div class="border-b border-gray-100 px-5 py-4">
          <h2 class="text-base font-semibold text-gray-900">Converter em aluno — {convertTarget.full_name}</h2>
        </div>
        {#if convertedStudentId}
          <div class="px-5 py-8 text-center space-y-4">
            <div class="flex justify-center">
              <div class="flex h-14 w-14 items-center justify-center rounded-full bg-emerald-100">
                <svg class="h-7 w-7 text-emerald-600" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
                </svg>
              </div>
            </div>
            <div>
              <p class="text-base font-semibold text-gray-900">Lead convertido em aluno!</p>
              <p class="mt-1 text-sm text-gray-500">Aluno e mensalidades criados com sucesso.</p>
            </div>
            <div class="flex flex-col gap-2 pt-2">
              <a
                href="/app/contracts/new?student_id={convertedStudentId}"
                class="flex items-center justify-between rounded-lg border border-gray-200 px-4 py-3 text-sm font-semibold text-gray-800 transition hover:bg-gray-50"
              >
                <span>Criar contrato para este aluno</span>
                <span class="text-gray-400">→</span>
              </a>
              <button
                on:click={() => convertTarget = null}
                class="px-4 py-2 text-sm text-gray-400 hover:text-gray-600 transition"
              >Fechar</button>
            </div>
          </div>
        {:else}
        <div class="space-y-4 px-5 py-5 max-h-[70vh] overflow-y-auto">

          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Início das aulas *</label>
              <input bind:value={convertStartDate} type="date"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">1ª data de vencimento *</label>
              <input bind:value={convertFirstDue} type="date"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
            </div>
          </div>

          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Tipo de contrato</label>
              <select bind:value={convertContractType}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
                <option value="monthly">Mensalidade</option>
                <option value="package">Pacote</option>
                <option value="single">Avulso</option>
              </select>
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Valor mensal (R$)</label>
              <input bind:value={convertMonthly} type="number" min="0" step="0.01" placeholder="Ex: 350.00"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
            </div>
          </div>

          <div class="grid grid-cols-3 gap-3">
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Dia cobrança</label>
              <input bind:value={convertBillingDay} type="number" min="1" max="28"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Nº faturas</label>
              <input bind:value={convertNumInvoices} type="number" min="1" max="24"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Freq. semanal</label>
              <input bind:value={convertFreq} type="number" min="1" max="7"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
            </div>
          </div>

          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-500 uppercase tracking-wider">Forma de pagamento</label>
              <select bind:value={convertBillingType}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
                <option value="PIX">PIX</option>
                <option value="BOLETO">Boleto</option>
                <option value="CREDIT_CARD">Cartão</option>
                <option value="MANUAL">Manual</option>
              </select>
            </div>
            <div>
              <div class="mb-1 flex items-center justify-between gap-2">
                <label class="block text-xs font-semibold text-gray-500 uppercase tracking-wider">Nível</label>
                <LevelEquivalenceInfo />
              </div>
              <select bind:value={convertLevel}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
                <option value="A1">A1 — Iniciante</option>
                <option value="A2">A2 — Básico</option>
                <option value="B1">B1 — Intermediário</option>
                <option value="B2">B2 — Intermediário avançado</option>
                <option value="C1">C1 — Avançado</option>
                <option value="C2">C2 — Proficiente</option>
              </select>
            </div>
          </div>

          {#if convertError}
            <p class="text-sm text-red-600">{convertError}</p>
          {/if}
        </div>
        <div class="flex gap-3 border-t border-gray-100 px-5 py-4">
          <button on:click={() => convertTarget = null}
            class="flex-1 rounded-lg border border-gray-200 py-2 text-sm font-medium text-gray-600 hover:bg-gray-50 transition">
            Cancelar
          </button>
          <button on:click={submitConvert} disabled={converting}
            class="flex-1 rounded-lg py-2 text-sm font-semibold text-white transition disabled:opacity-50"
            style="background-color: #1e3a5f;">
            {converting ? 'Convertendo...' : 'Converter em Aluno'}
          </button>
        </div>
        {/if}
      </div>
    </div>
  {/if}

  <!-- ======================================================================
       Modal de confirmação de arquivamento
       ====================================================================== -->
  {#if archiveTarget}
    <div class="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <div
        class="absolute inset-0 bg-black/40"
        on:click={() => archiveTarget = null}
        role="presentation"
        aria-hidden="true"
      ></div>
      <div class="relative z-10 w-full max-w-sm rounded-2xl bg-white shadow-2xl p-6">
        <h2 class="text-base font-semibold text-gray-900 mb-2">Arquivar lead?</h2>
        <p class="text-sm text-gray-500 mb-5">
          <span class="font-medium text-gray-700">{archiveTarget.full_name}</span> será removido da lista.
          Esta ação pode ser revertida pelo suporte.
        </p>
        <div class="flex gap-3">
          <button on:click={() => archiveTarget = null}
            class="flex-1 rounded-lg border border-gray-200 py-2 text-sm font-medium text-gray-600 hover:bg-gray-50 transition">
            Cancelar
          </button>
          <button on:click={confirmArchive} disabled={archiving}
            class="flex-1 rounded-lg bg-red-600 py-2 text-sm font-semibold text-white hover:bg-red-700 transition disabled:opacity-50">
            {archiving ? 'Arquivando...' : 'Arquivar'}
          </button>
        </div>
      </div>
    </div>
  {/if}

</div>
