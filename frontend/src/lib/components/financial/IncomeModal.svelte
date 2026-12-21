<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import { createInvoice, type InvoiceList } from '$lib/api/financial';

  const dispatch = createEventDispatcher<{
    created: InvoiceList;
    close: void;
  }>();

  const today = new Date().toISOString().slice(0, 10);

  let form = {
    description: '',
    amount: '',
    due_date: today,
    notes: '',
  };

  let saving = false;
  let error = '';

  async function handleCreate() {
    if (!form.description.trim() || !form.amount || !form.due_date) {
      error = 'Preencha descrição, valor e data.';
      return;
    }
    saving = true;
    error = '';
    try {
      const descricao = form.notes.trim()
        ? `${form.description.trim()} — ${form.notes.trim()}`
        : form.description.trim();

      const invoice = await createInvoice({
        amount:       Number(form.amount),
        description:  descricao,
        invoice_type: 'manual',
        billing_type: 'MANUAL',
        due_date:     form.due_date,
      });
      dispatch('created', invoice);
    } catch (e: any) {
      error = e?.message ?? 'Erro ao registrar entrada.';
    } finally {
      saving = false;
    }
  }
</script>

<!-- Mobile (<sm): full-screen. Desktop (sm+): flutuante. -->
<div class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4">
  <form on:submit|preventDefault={handleCreate}
    class="flex h-[100dvh] w-full flex-col overflow-hidden bg-white shadow-2xl
           sm:h-auto sm:max-h-[90dvh] sm:max-w-md sm:rounded-2xl">
    <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 px-6 py-4">
      <div>
        <h2 class="font-semibold text-gray-900">Nova entrada avulsa</h2>
        <p class="text-xs text-gray-400">Receita fora das mensalidades de alunos</p>
      </div>
      <button type="button" on:click={() => dispatch('close')} class="text-gray-400 transition hover:text-gray-600">
        <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
        </svg>
      </button>
    </div>

    <div class="flex-1 space-y-4 overflow-y-auto p-6">
      {#if error}
        <p class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>
      {/if}

      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">Descrição *</label>
        <input
          type="text"
          bind:value={form.description}
          required
          placeholder="Ex: Workshop de conversação, Venda de material..."
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-green-500 focus:outline-none focus:ring-1 focus:ring-green-500"
        />
      </div>

      <div class="grid grid-cols-2 gap-3">
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Valor (R$) *</label>
          <input
            type="number"
            min="0.01"
            step="0.01"
            bind:value={form.amount}
            required
            placeholder="0,00"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-green-500 focus:outline-none focus:ring-1 focus:ring-green-500"
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Data *</label>
          <input
            type="date"
            bind:value={form.due_date}
            required
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-green-500 focus:outline-none focus:ring-1 focus:ring-green-500"
          />
        </div>
      </div>

      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">Observações</label>
        <textarea
          bind:value={form.notes}
          rows="2"
          placeholder="Opcional"
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-green-500 focus:outline-none focus:ring-1 focus:ring-green-500"
        ></textarea>
      </div>

      <p class="text-xs text-gray-400">
        A entrada será registrada como cobrança manual na aba Cobranças e incluída no relatório financeiro do mês.
      </p>

    </div>
    <!-- Footer (fixo) -->
    <div class="flex flex-shrink-0 gap-2 border-t border-gray-100 px-6 py-4">
      <button
        type="button"
        on:click={() => dispatch('close')}
        class="flex-1 rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 transition hover:bg-gray-50"
      >Cancelar</button>
      <button
        type="submit"
        disabled={saving}
        class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-green-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-green-700 disabled:opacity-60"
      >
        {#if saving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
        Registrar entrada
      </button>
    </div>
  </form>
</div>
