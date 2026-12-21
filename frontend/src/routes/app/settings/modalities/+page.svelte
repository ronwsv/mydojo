<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { currentUser } from '$lib/stores/auth';
  import {
    listModalities,
    createModality,
    updateModality,
    deleteModality,
    type ContractModalityRead,
  } from '$lib/api/contract-modalities';
  import { ApiError } from '$lib/api/client';

  let modalities: ContractModalityRead[] = [];
  let loading = true;
  let error = '';

  // New modality form
  let newLabel = '';
  let adding = false;
  let addError = '';

  // Inline edit state: id → draft label
  let editingId: number | null = null;
  let editLabel = '';
  let savingId: number | null = null;

  onMount(async () => {
    if ($currentUser?.role !== 'OWNER' && $currentUser?.role !== 'ADMIN') {
      goto('/app/settings');
      return;
    }
    await load();
  });

  async function load() {
    loading = true;
    error = '';
    try {
      modalities = await listModalities();
    } catch (e) {
      error = 'Erro ao carregar modalidades.';
    } finally {
      loading = false;
    }
  }

  async function handleAdd() {
    if (!newLabel.trim()) return;
    adding = true;
    addError = '';
    try {
      const maxOrder = modalities.length > 0 ? Math.max(...modalities.map(m => m.sort_order)) + 1 : 0;
      const created = await createModality({ label: newLabel.trim(), sort_order: maxOrder });
      modalities = [...modalities, created];
      newLabel = '';
    } catch (e) {
      addError = e instanceof ApiError ? e.message : 'Erro ao adicionar modalidade.';
    } finally {
      adding = false;
    }
  }

  function startEdit(m: ContractModalityRead) {
    editingId = m.id;
    editLabel = m.label;
  }

  function cancelEdit() {
    editingId = null;
    editLabel = '';
  }

  async function saveEdit(m: ContractModalityRead) {
    if (!editLabel.trim() || editLabel.trim() === m.label) {
      cancelEdit();
      return;
    }
    savingId = m.id;
    try {
      const updated = await updateModality(m.id, { label: editLabel.trim() });
      modalities = modalities.map(x => x.id === m.id ? updated : x);
      cancelEdit();
    } catch (e) {
      error = e instanceof ApiError ? e.message : 'Erro ao salvar.';
    } finally {
      savingId = null;
    }
  }

  async function toggleActive(m: ContractModalityRead) {
    try {
      const updated = await updateModality(m.id, { is_active: !m.is_active });
      modalities = modalities.map(x => x.id === m.id ? updated : x);
    } catch (e) {
      error = 'Erro ao atualizar modalidade.';
    }
  }

  async function moveUp(index: number) {
    if (index === 0) return;
    const a = modalities[index];
    const b = modalities[index - 1];
    try {
      const [ua, ub] = await Promise.all([
        updateModality(a.id, { sort_order: b.sort_order }),
        updateModality(b.id, { sort_order: a.sort_order }),
      ]);
      const next = [...modalities];
      next[index] = ua;
      next[index - 1] = ub;
      modalities = next.sort((x, y) => x.sort_order - y.sort_order || x.id - y.id);
    } catch {
      error = 'Erro ao reordenar.';
    }
  }

  async function moveDown(index: number) {
    if (index >= modalities.length - 1) return;
    await moveUp(index + 1);
  }

  async function handleDelete(m: ContractModalityRead) {
    if (!confirm(`Excluir modalidade "${m.label}"?`)) return;
    try {
      await deleteModality(m.id);
      modalities = modalities.filter(x => x.id !== m.id);
    } catch (e) {
      error = e instanceof ApiError ? e.message : 'Erro ao excluir.';
    }
  }

  function handleAddKeydown(e: KeyboardEvent) {
    if (e.key === 'Enter') handleAdd();
  }

  function handleEditKeydown(e: KeyboardEvent, m: ContractModalityRead) {
    if (e.key === 'Enter') saveEdit(m);
    if (e.key === 'Escape') cancelEdit();
  }
</script>

<svelte:head>
  <title>Modalidades de Contrato — Bazarof</title>
</svelte:head>

<div class="mx-auto max-w-2xl space-y-6">

  <!-- Cabeçalho -->
  <div class="flex items-center gap-3">
    <a href="/app/settings" class="text-gray-400 hover:text-gray-600 transition">
      <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/>
      </svg>
    </a>
    <div>
      <h1 class="text-2xl font-bold text-gray-900">Modalidades de Contrato</h1>
      <p class="mt-0.5 text-sm text-gray-500">Configure as opções de modalidade exibidas no formulário de novo contrato</p>
    </div>
  </div>

  {#if error}
    <div class="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">{error}</div>
  {/if}

  <!-- Lista -->
  <div class="card">
    <h2 class="card-title">Modalidades cadastradas</h2>

    {#if loading}
      <div class="space-y-2">
        {#each [1,2,3,4] as _}
          <div class="h-10 animate-pulse rounded-lg bg-gray-100"></div>
        {/each}
      </div>
    {:else if modalities.length === 0}
      <p class="text-sm text-gray-400">Nenhuma modalidade cadastrada.</p>
    {:else}
      <ul class="divide-y divide-gray-100">
        {#each modalities as m, i (m.id)}
          <li class="flex items-center gap-3 py-3">

            <!-- Reordenar -->
            <div class="flex flex-col gap-0.5">
              <button
                type="button"
                on:click={() => moveUp(i)}
                disabled={i === 0}
                class="p-0.5 rounded text-gray-300 hover:text-gray-500 disabled:opacity-30 disabled:cursor-not-allowed"
                aria-label="Mover para cima"
              >
                <svg class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M5 15l7-7 7 7"/>
                </svg>
              </button>
              <button
                type="button"
                on:click={() => moveDown(i)}
                disabled={i === modalities.length - 1}
                class="p-0.5 rounded text-gray-300 hover:text-gray-500 disabled:opacity-30 disabled:cursor-not-allowed"
                aria-label="Mover para baixo"
              >
                <svg class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
                </svg>
              </button>
            </div>

            <!-- Label (editável inline) -->
            <div class="flex-1 min-w-0">
              {#if editingId === m.id}
                <input
                  type="text"
                  bind:value={editLabel}
                  on:keydown={(e) => handleEditKeydown(e, m)}
                  class="w-full rounded-lg border border-blue-400 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                  autofocus
                />
              {:else}
                <span class="text-sm {m.is_active ? 'text-gray-800' : 'text-gray-400 line-through'}">{m.label}</span>
              {/if}
            </div>

            <!-- Ações -->
            <div class="flex items-center gap-1 shrink-0">
              {#if editingId === m.id}
                <button
                  type="button"
                  on:click={() => saveEdit(m)}
                  disabled={savingId === m.id}
                  class="rounded-md px-2.5 py-1 text-xs font-medium text-white disabled:opacity-60"
                  style="background-color: #1e3a5f;"
                >
                  {savingId === m.id ? '...' : 'Salvar'}
                </button>
                <button
                  type="button"
                  on:click={cancelEdit}
                  class="rounded-md px-2.5 py-1 text-xs font-medium text-gray-600 hover:bg-gray-100"
                >
                  Cancelar
                </button>
              {:else}
                <!-- Toggle ativo/inativo -->
                <button
                  type="button"
                  on:click={() => toggleActive(m)}
                  title={m.is_active ? 'Desativar' : 'Ativar'}
                  class="p-1.5 rounded-md text-gray-400 hover:text-gray-600 hover:bg-gray-100"
                >
                  {#if m.is_active}
                    <svg class="h-4 w-4 text-emerald-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/>
                      <path stroke-linecap="round" stroke-linejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/>
                    </svg>
                  {:else}
                    <svg class="h-4 w-4 text-gray-300" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21"/>
                    </svg>
                  {/if}
                </button>
                <!-- Editar -->
                <button
                  type="button"
                  on:click={() => startEdit(m)}
                  title="Editar"
                  class="p-1.5 rounded-md text-gray-400 hover:text-gray-600 hover:bg-gray-100"
                >
                  <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"/>
                  </svg>
                </button>
                <!-- Excluir -->
                <button
                  type="button"
                  on:click={() => handleDelete(m)}
                  title="Excluir"
                  class="p-1.5 rounded-md text-gray-400 hover:text-red-500 hover:bg-red-50"
                >
                  <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/>
                  </svg>
                </button>
              {/if}
            </div>
          </li>
        {/each}
      </ul>
    {/if}
  </div>

  <!-- Adicionar nova modalidade -->
  <div class="card">
    <h2 class="card-title">Adicionar modalidade</h2>

    {#if addError}
      <div class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 ring-1 ring-red-200">{addError}</div>
    {/if}

    <div class="flex gap-2">
      <input
        type="text"
        bind:value={newLabel}
        on:keydown={handleAddKeydown}
        placeholder="ex: Semi-intensivo – 3 aulas semanais"
        class="flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-500/20"
      />
      <button
        type="button"
        on:click={handleAdd}
        disabled={adding || !newLabel.trim()}
        class="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-semibold text-white shadow-sm disabled:opacity-60 disabled:cursor-not-allowed"
        style="background-color: #1e3a5f;"
      >
        {#if adding}
          <span class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
        {:else}
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
          </svg>
        {/if}
        Adicionar
      </button>
    </div>
    <p class="text-xs text-gray-400">Modalidades inativas não aparecem no formulário de novo contrato.</p>
  </div>

</div>

<style>
  .card {
    background: white;
    border-radius: 1rem;
    padding: 1.5rem;
    box-shadow: 0 1px 3px rgba(0,0,0,0.06);
    border: 1px solid rgba(229,231,235,0.8);
    display: flex;
    flex-direction: column;
    gap: 1rem;
  }
  .card-title {
    font-size: 0.9375rem;
    font-weight: 600;
    color: #1e3a5f;
    margin-bottom: 0;
  }
</style>
