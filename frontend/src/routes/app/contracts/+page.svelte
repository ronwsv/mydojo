<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { get } from 'svelte/store';
  import { currentUser } from '$lib/stores/auth';
  import {
    listContracts, updateContractStatus, deleteContract, cancelContract,
    STATUS_LABELS, STATUS_COLORS, CONTRACT_TYPE_LABELS,
    type ContractList, type ContractStatus,
  } from '$lib/api/contracts';
  import {
    listStudents, LANGUAGE_LABELS, TERMINATION_REASON_LABELS,
    type StudentList, type TerminationReason,
  } from '$lib/api/students';
  import { ApiError } from '$lib/api/client';
  import RowActionsMenu from '$lib/components/shared/RowActionsMenu.svelte';
  import Paginator from '$lib/components/shared/Paginator.svelte';

  // ---------------------------------------------------------------------------
  // Estado
  // ---------------------------------------------------------------------------

  let contracts: ContractList[] = [];
  let totalContracts = 0;
  let skip = 0;
  let limit = 50;
  let loading = true;
  let error = '';

  let statusFilter: ContractStatus | '' = '';
  let sourceFilter: '' | 'internal' | 'imported' = '';
  let expiringOnly = false;
  // Busca por nome do aluno ou título (backend ignora acentos/maiúsculas).
  let search = '';
  let order: 'created' | 'student' = 'created';
  let searchTimer: ReturnType<typeof setTimeout> | undefined;
  function onSearch() {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadFromFirst, 300);
  }
  function setOrder(o: 'created' | 'student') {
    order = o;
    loadFromFirst();
  }
  let confirmDelete: number | null = null;
  let actionLoading = false;

  let allActiveStudents: StudentList[] = [];
  $: studentsWithoutContract = allActiveStudents.filter(s => s.start_date && !s.has_active_contract);
  let noContractCollapsed = false;

  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  // ---------------------------------------------------------------------------
  // Carregamento
  // ---------------------------------------------------------------------------

  async function load() {
    loading = true;
    error = '';
    try {
      const page = await listContracts({
        status_filter: statusFilter || undefined,
        source: sourceFilter || undefined,
        expiring_in_days: expiringOnly ? 30 : undefined,
        search,
        order,
        skip,
        limit,
      });
      contracts = page.items;
      totalContracts = page.total;
    } catch (err) {
      error = err instanceof ApiError ? err.message : 'Erro ao carregar contratos.';
    } finally {
      loading = false;
    }
  }

  function loadFromFirst() {
    skip = 0;
    load();
  }

  onMount(async () => {
    await load();
    const user = get(currentUser);
    if (user?.role === 'OWNER' || user?.role === 'ADMIN') {
      try {
        allActiveStudents = (await listStudents({ status: 'active', limit: 200 })).items;
      } catch { /* não crítico */ }
    }
  });

  // ---------------------------------------------------------------------------
  // Ações
  // ---------------------------------------------------------------------------

  async function handleStatusChange(id: number, status: ContractStatus) {
    actionLoading = true;
    try {
      const updated = await updateContractStatus(id, { status });
      contracts = contracts.map(c => c.id === id ? { ...c, status: updated.status } : c);
    } catch (err) {
      alert(err instanceof ApiError ? err.message : 'Erro ao atualizar status.');
    } finally {
      actionLoading = false;
    }
  }

  async function handleDelete(id: number) {
    actionLoading = true;
    try {
      await deleteContract(id);
      contracts = contracts.filter(c => c.id !== id);
    } catch (err) {
      alert(err instanceof ApiError ? err.message : 'Erro ao excluir contrato.');
    } finally {
      actionLoading = false;
      confirmDelete = null;
    }
  }

  // ----- Cancelar contrato (status ativos: SIGNED/ACTIVE) com motivo -----
  let cancelTarget: ContractList | null = null;
  let cancelReason: TerminationReason = 'aluno_desistiu';
  let cancelText = '';
  let cancelling = false;

  async function confirmCancelContract() {
    if (!cancelTarget) return;
    if (cancelReason === 'outro' && !cancelText.trim()) return;
    cancelling = true;
    try {
      const updated = await cancelContract(cancelTarget.id, {
        reason_category: cancelReason,
        reason_text: cancelText.trim() || null,
      });
      // Usa a resposta do servidor como fonte de verdade (status, datas).
      contracts = contracts.map(c =>
        c.id === cancelTarget!.id ? { ...c, status: updated.status } : c,
      );
      cancelTarget = null;
      cancelText = '';
    } catch (err) {
      alert(err instanceof ApiError ? err.message : 'Erro ao cancelar contrato.');
    } finally {
      cancelling = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Formatação
  // ---------------------------------------------------------------------------

  function fmtDate(d: string | null): string {
    if (!d) return '—';
    return new Date(d.includes('T') ? d : d + 'T00:00:00').toLocaleDateString('pt-BR');
  }

  function expiryBadge(days: number | null): string {
    if (days === null) return '';
    if (days < 0) return 'Vencido';
    if (days === 0) return 'Vence hoje';
    return `${days}d`;
  }

  function expiryColor(days: number | null): string {
    if (days === null) return '';
    if (days < 0) return 'text-red-600 font-semibold';
    if (days <= 7) return 'text-red-500 font-semibold';
    if (days <= 30) return 'text-orange-500 font-semibold';
    return 'text-gray-500';
  }
</script>

<svelte:head>
  <title>Contratos — Bazarof</title>
</svelte:head>

<div class="space-y-6">

  <!-- Cabeçalho -->
  <div class="flex items-center justify-between">
    <div>
      <h1 class="text-2xl font-bold text-gray-900">Contratos</h1>
      <p class="mt-1 text-sm text-gray-500">Geração, controle e acompanhamento de contratos dos alunos</p>
    </div>
    {#if isOwnerOrAdmin}
      <div class="flex flex-wrap gap-2">
        <a
          href="/app/contracts/import"
          class="inline-flex items-center gap-2 rounded-lg border border-gray-300 bg-white px-4 py-2.5 text-sm font-semibold text-gray-700 transition hover:bg-gray-50"
        >
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M4 16v2a2 2 0 002 2h12a2 2 0 002-2v-2M7 10l5-5m0 0l5 5m-5-5v12"/>
          </svg>
          Importar contrato
        </a>
        <a
          href="/app/contracts/new"
          class="inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition"
          style="background-color: #1e3a5f;"
        >
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
          </svg>
          Novo Contrato
        </a>
      </div>
    {/if}
  </div>

  <!-- Alunos sem contrato -->
  {#if isOwnerOrAdmin && studentsWithoutContract.length > 0}
    <div class="rounded-xl border border-orange-200 bg-orange-50">
      <button
        class="flex w-full items-center justify-between px-4 py-3 text-left"
        on:click={() => noContractCollapsed = !noContractCollapsed}
      >
        <div class="flex items-center gap-2">
          <svg class="h-4 w-4 text-orange-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/>
          </svg>
          <span class="text-sm font-semibold text-orange-800">
            {studentsWithoutContract.length} aluno{studentsWithoutContract.length !== 1 ? 's' : ''} sem contrato ativo
          </span>
        </div>
        <svg class="h-4 w-4 text-orange-400 transition-transform {noContractCollapsed ? '' : 'rotate-180'}"
             fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
        </svg>
      </button>
      {#if !noContractCollapsed}
        <div class="border-t border-orange-200">
          <table class="w-full text-sm">
            <tbody class="divide-y divide-orange-100">
              {#each studentsWithoutContract as s}
                <tr class="bg-white/60">
                  <td class="px-4 py-2.5 font-medium text-gray-800">{s.full_name}</td>
                  <td class="px-4 py-2.5 text-gray-500 hidden sm:table-cell">
                    {LANGUAGE_LABELS[s.language]} · {s.level}
                  </td>
                  <td class="px-4 py-2.5 text-right">
                    <a
                      href="/app/contracts/new?student_id={s.id}"
                      class="rounded-lg bg-orange-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-orange-600 transition"
                    >
                      Criar contrato →
                    </a>
                  </td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {/if}
    </div>
  {/if}

  <!-- Filtros -->
  <div class="flex flex-wrap items-center gap-3">
    <div class="relative w-full sm:w-64">
      <svg class="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-4.35-4.35M17 11A6 6 0 115 11a6 6 0 0112 0z"/>
      </svg>
      <input type="search" bind:value={search} on:input={onSearch}
        placeholder="Buscar aluno ou título…" aria-label="Buscar contratos pelo nome do aluno ou título"
        class="w-full rounded-lg border border-gray-300 bg-white py-2 pl-8 pr-3 text-sm text-gray-800 placeholder:text-gray-400 focus:outline-none focus:ring-2"
        style="--tw-ring-color: #1e3a5f;" />
    </div>

    <select
      value={order}
      on:change={(e) => setOrder(e.currentTarget.value === 'student' ? 'student' : 'created')}
      aria-label="Ordenar contratos"
      class="rounded-lg border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2"
      style="--tw-ring-color: #1e3a5f;"
    >
      <option value="created">Mais recentes</option>
      <option value="student">Aluno (A→Z)</option>
    </select>

    <select
      bind:value={statusFilter}
      on:change={loadFromFirst}
      class="rounded-lg border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2"
      style="--tw-ring-color: #1e3a5f;"
    >
      <option value="">Todos os status</option>
      <option value="draft">Rascunho</option>
      <option value="sent">Enviado</option>
      <option value="signed">Assinado</option>
      <option value="active">Ativo</option>
      <option value="cancelled">Cancelado</option>
      <option value="expired">Vencido</option>
    </select>

    <select
      bind:value={sourceFilter}
      on:change={loadFromFirst}
      class="rounded-lg border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2"
      style="--tw-ring-color: #1e3a5f;"
    >
      <option value="">Todas as origens</option>
      <option value="internal">Criados na plataforma</option>
      <option value="imported">Importados</option>
    </select>

    <label class="flex items-center gap-2 text-sm text-gray-700 cursor-pointer">
      <input
        type="checkbox"
        bind:checked={expiringOnly}
        on:change={loadFromFirst}
        class="h-4 w-4 rounded border-gray-300"
      />
      Vencendo em 30 dias
    </label>

    <span class="ml-auto text-sm text-gray-400">{contracts.length} contrato{contracts.length !== 1 ? 's' : ''}</span>
  </div>

  <!-- Erro -->
  {#if error}
    <div class="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">{error}</div>
  {/if}

  <!-- Tabela (desktop) / Cards (mobile).
       Sem `overflow-hidden` que escondia as colunas em mobile. A tabela
       fica visível só em md+ via `hidden md:table`; mobile usa cards. -->
  <div class="overflow-x-auto rounded-2xl bg-white shadow-sm ring-1 ring-gray-200/80 md:overflow-hidden">
    {#if loading}
      <div class="flex items-center justify-center py-16">
        <span class="h-6 w-6 animate-spin rounded-full border-2 border-gray-300 border-t-blue-600"></span>
        <span class="ml-3 text-sm text-gray-500">Carregando contratos...</span>
      </div>

    {:else if contracts.length === 0}
      <div class="flex flex-col items-center justify-center py-16 text-center">
        <svg class="h-12 w-12 text-gray-300" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5"
            d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
        </svg>
        <p class="mt-3 text-sm font-medium text-gray-500">Nenhum contrato encontrado</p>
        {#if isOwnerOrAdmin}
          <a href="/app/contracts/new" class="mt-3 text-sm font-semibold hover:underline" style="color: #1e3a5f;">
            Criar primeiro contrato →
          </a>
        {/if}
      </div>

    {:else}
      <!-- MOBILE: cards (cada contrato em um cartão empilhado). Em ≥md vira `hidden`. -->
      <div class="space-y-2 p-2 md:hidden">
        {#each contracts as c (c.id)}
          {@const canActivate = c.status === 'signed' || c.status === 'draft'}
          {@const canCancel = isOwnerOrAdmin && c.status !== 'cancelled' && c.status !== 'expired'}
          <div class="rounded-xl bg-white p-4 ring-1 ring-gray-200">
            <div class="mb-2 flex items-start justify-between gap-3">
              <div class="min-w-0 flex-1">
                <p class="truncate text-sm font-semibold text-gray-900">{c.student_name ?? '—'}</p>
                <div class="flex items-center gap-1.5">
                  <p class="truncate text-xs text-gray-500">{c.title}</p>
                  {#if c.source === 'imported'}
                    <span class="shrink-0 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-700">Importado</span>
                  {/if}
                </div>
              </div>
              <span class="shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium {STATUS_COLORS[c.status]}">
                {STATUS_LABELS[c.status]}
              </span>
            </div>
            <div class="mb-3 flex items-center justify-between gap-2 text-xs text-gray-500">
              <span class="truncate">
                {fmtDate(c.valid_from)}{c.valid_until ? ` → ${fmtDate(c.valid_until)}` : ''}
              </span>
              {#if expiryBadge(c.days_until_expiry)}
                <span class="shrink-0 {expiryColor(c.days_until_expiry)}">{expiryBadge(c.days_until_expiry)}</span>
              {/if}
            </div>
            <div class="flex items-center justify-end gap-2">
              <a
                href="/app/contracts/{c.id}"
                class="rounded-lg bg-gray-50 px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-100"
              >👁 Ver detalhe</a>
              <!-- Esconde o menu inteiro quando contrato é terminal (cancelado/vencido)
                   e usuário não pode reativar — evita botão "⋯" abrindo menu vazio. -->
              {#if canActivate || canCancel}
                <RowActionsMenu label="Ações do contrato">
                  {#if canActivate}
                    <button on:click={() => handleStatusChange(c.id, 'active')} disabled={actionLoading}>
                      ✅ Marcar como ativo
                    </button>
                  {/if}
                  {#if canCancel}
                    <button on:click={() => { cancelTarget = c; cancelReason = 'aluno_desistiu'; cancelText = ''; }}
                      class="text-red-600">🚫 Cancelar contrato</button>
                  {/if}
                </RowActionsMenu>
              {/if}
            </div>
          </div>
        {/each}
      </div>

      <!-- DESKTOP: tabela completa (escondida em <md). -->
      <table class="hidden min-w-full divide-y divide-gray-200 md:table">
        <thead class="bg-gray-50">
          <tr>
            <th class="px-6 py-3 text-left text-xs font-semibold uppercase tracking-wider text-gray-500" aria-sort={order === 'student' ? 'ascending' : 'none'}>
              <button type="button" on:click={() => setOrder(order === 'student' ? 'created' : 'student')} title="Ordenar por nome do aluno"
                class="inline-flex items-center gap-1 uppercase tracking-wider hover:text-gray-700 {order === 'student' ? 'text-blue-700' : ''}">
                Aluno / Título <span aria-hidden="true">{order === 'student' ? 'A→Z' : '↕'}</span>
              </button>
            </th>
            <th class="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider text-gray-500">Tipo</th>
            <th class="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider text-gray-500">Status</th>
            <th class="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider text-gray-500">Vigência</th>
            <th class="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wider text-gray-500">Vencimento</th>
            <th class="px-4 py-3"></th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-100 bg-white">
          {#each contracts as c (c.id)}
            {@const canActivate = c.status === 'signed' || c.status === 'draft'}
            {@const canCancel = isOwnerOrAdmin && c.status !== 'cancelled' && c.status !== 'expired'}
            <tr class="group hover:bg-gray-50 transition">
              <!-- Aluno / título -->
              <td class="px-6 py-4">
                <p class="text-sm font-semibold text-gray-900">{c.student_name ?? '—'}</p>
                <div class="mt-0.5 flex items-center gap-1.5">
                  <p class="truncate max-w-xs text-xs text-gray-400">{c.title}</p>
                  {#if c.source === 'imported'}
                    <span class="shrink-0 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-700">Importado</span>
                  {/if}
                </div>
              </td>

              <!-- Tipo -->
              <td class="px-4 py-4 text-sm text-gray-600">
                {CONTRACT_TYPE_LABELS[c.contract_type] ?? c.contract_type}
              </td>

              <!-- Status -->
              <td class="px-4 py-4">
                <span class="inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium {STATUS_COLORS[c.status]}">
                  {STATUS_LABELS[c.status]}
                </span>
              </td>

              <!-- Vigência -->
              <td class="px-4 py-4 text-sm text-gray-600">
                {fmtDate(c.valid_from)}
                {#if c.valid_until}
                  <span class="text-gray-400"> → </span>{fmtDate(c.valid_until)}
                {:else}
                  <span class="text-gray-400"> → indeterminado</span>
                {/if}
              </td>

              <!-- Vencimento / alerta -->
              <td class="px-4 py-4 text-sm {expiryColor(c.days_until_expiry)}">
                {expiryBadge(c.days_until_expiry) || '—'}
              </td>

              <!-- Ações: sempre visíveis (sem hover) + RowActionsMenu mobile-first -->
              <td class="px-4 py-4 text-right">
                <div class="flex items-center justify-end gap-2">
                  <a
                    href="/app/contracts/{c.id}"
                    class="rounded-lg p-1.5 text-gray-400 hover:bg-gray-100 hover:text-gray-700"
                    title="Ver detalhe"
                  >
                    <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/>
                      <path stroke-linecap="round" stroke-linejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/>
                    </svg>
                  </a>

                  {#if canActivate || canCancel}
                    <RowActionsMenu label="Ações do contrato">
                      {#if canActivate}
                        <button on:click={() => handleStatusChange(c.id, 'active')} disabled={actionLoading}>
                          ✅ Marcar como ativo
                        </button>
                      {/if}
                      {#if canCancel}
                        <button on:click={() => { cancelTarget = c; cancelReason = 'aluno_desistiu'; cancelText = ''; }}
                          class="text-red-600">🚫 Cancelar contrato</button>
                      {/if}
                    </RowActionsMenu>
                  {/if}
                </div>
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    {/if}
    <Paginator total={totalContracts} {skip} {limit}
      on:change={(e) => { skip = e.detail.skip; limit = e.detail.limit; load(); }} />
  </div>
</div>

<!-- Modal: cancelar contrato com motivo -->
{#if cancelTarget}
  <div class="fixed inset-0 z-50 flex items-stretch justify-center bg-black/50 md:items-center md:p-4"
       on:click|self={() => !cancelling && (cancelTarget = null)}
       role="dialog" aria-modal="true" aria-labelledby="cc-title">
    <div class="flex w-full flex-col bg-white shadow-2xl md:max-w-md md:rounded-2xl">
      <header class="border-b border-gray-100 px-5 py-4">
        <h2 id="cc-title" class="text-base font-semibold text-gray-900">Cancelar contrato</h2>
        <p class="mt-0.5 text-sm text-gray-500">{cancelTarget.title}</p>
      </header>
      <div class="flex-1 overflow-y-auto px-5 py-4">
        <label class="block text-sm font-medium text-gray-700" for="cc-reason">Motivo</label>
        <select id="cc-reason" bind:value={cancelReason}
          class="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2.5 text-sm focus:border-red-500 focus:ring-red-500">
          {#each Object.entries(TERMINATION_REASON_LABELS) as [value, label]}
            <option value={value}>{label}</option>
          {/each}
        </select>
        <label class="mt-3 block text-sm font-medium text-gray-700" for="cc-text">
          {cancelReason === 'outro' ? 'Detalhe' : 'Observação'}
          {#if cancelReason === 'outro'}<span class="text-red-600">*</span>{/if}
        </label>
        <textarea id="cc-text" bind:value={cancelText} rows="3" maxlength="500"
          class="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-red-500 focus:ring-red-500"></textarea>
        <p class="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
          ⚠️ Cancelar não afeta cobranças associadas. Para encerrar tudo de uma vez, use "Encerrar vínculo" na ficha do aluno.
        </p>
      </div>
      <footer class="flex gap-2 border-t border-gray-100 px-5 py-3">
        <button on:click={() => (cancelTarget = null)} disabled={cancelling}
          class="flex-1 rounded-lg border border-gray-200 px-4 py-2.5 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50">
          Voltar
        </button>
        <button on:click={confirmCancelContract}
          disabled={cancelling || (cancelReason === 'outro' && !cancelText.trim())}
          class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-red-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-50">
          {#if cancelling}<span class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
          Cancelar contrato
        </button>
      </footer>
    </div>
  </div>
{/if}
