<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import {
    createService, updateService,
    type ServiceRead,
  } from '$lib/api/site';

  export let editingService: ServiceRead | null = null;

  const dispatch = createEventDispatcher<{
    saved: ServiceRead;
    close: void;
  }>();

  let form = {
    title:         editingService?.title         ?? '',
    description:   editingService?.description   ?? '',
    price_display: editingService?.price_display ?? '',
  };
  let saving = false;
  let error = '';

  async function handleSave() {
    if (!form.title.trim()) { error = 'Título é obrigatório.'; return; }
    saving = true;
    error = '';
    try {
      let result: ServiceRead;
      if (editingService) {
        result = await updateService(editingService.id, {
          title:         form.title.trim(),
          description:   form.description  || undefined,
          price_display: form.price_display || undefined,
        });
      } else {
        result = await createService({
          title:         form.title.trim(),
          description:   form.description  || undefined,
          price_display: form.price_display || undefined,
        });
      }
      dispatch('saved', result);
    } catch (e: any) {
      error = e?.message ?? 'Erro ao salvar.';
    } finally {
      saving = false;
    }
  }
</script>

<!-- Mobile (<sm): full-screen com header/footer flex-shrink-0 + body scrollável.
     Desktop (sm+): flutuante centralizado. Padrão estabelecido em PR #52. -->
<div class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4">
  <form on:submit|preventDefault={handleSave}
    class="flex h-[100dvh] w-full flex-col overflow-hidden bg-white shadow-2xl
           sm:h-auto sm:max-h-[90dvh] sm:max-w-md sm:rounded-2xl">
    <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 px-6 py-4">
      <h2 class="font-semibold text-gray-900">{editingService ? 'Editar serviço' : 'Novo serviço'}</h2>
      <button type="button" on:click={() => dispatch('close')} class="text-gray-400 hover:text-gray-600 transition">
        <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
        </svg>
      </button>
    </div>
    <div class="flex-1 space-y-4 overflow-y-auto p-6">
      {#if error}
        <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{error}</div>
      {/if}
      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">Título *</label>
        <input type="text" bind:value={form.title} required
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
      </div>
      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">Descrição</label>
        <textarea bind:value={form.description} rows="2"
          class="w-full resize-none rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"></textarea>
      </div>
      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">Preço (texto livre)</label>
        <input type="text" bind:value={form.price_display} placeholder="Ex: R$ 150/hora ou A partir de R$ 500/mês"
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
      </div>
    </div>
    <div class="flex flex-shrink-0 gap-2 border-t border-gray-100 px-6 py-4">
      <button type="button" on:click={() => dispatch('close')}
        class="flex-1 rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Cancelar</button>
      <button type="submit" disabled={saving}
        class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
        {#if saving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
        Salvar
      </button>
    </div>
  </form>
</div>
