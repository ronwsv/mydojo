<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import {
    createExpense, updateExpense,
    type ExpenseRead, type ExpenseCategory, type ExpenseStatus,
  } from '$lib/api/financial';

  export let expense: ExpenseRead | null = null; // null = criação, preenchido = edição

  const dispatch = createEventDispatcher<{
    saved: ExpenseRead;
    close: void;
  }>();

  const today = new Date().toISOString().slice(0, 10);

  const CATEGORY_OPTIONS: { value: ExpenseCategory; label: string }[] = [
    { value: 'rent',      label: 'Aluguel' },
    { value: 'utilities', label: 'Água · Luz · Internet' },
    { value: 'salary',    label: 'Salários / Honorários' },
    { value: 'pro_labore', label: 'Pró-labore' },
    { value: 'teacher_payment', label: 'Pagamento de professores' },
    { value: 'material',  label: 'Material Didático' },
    { value: 'marketing', label: 'Marketing / Publicidade' },
    { value: 'tax',       label: 'Impostos / Taxas' },
    { value: 'other',     label: 'Outros' },
  ];

  let form = {
    description:  expense?.description  ?? '',
    amount:       expense ? String(expense.amount) : '',
    category:     (expense?.category ?? 'other') as ExpenseCategory,
    expense_date: expense?.expense_date ?? today,
    notes:        expense?.notes ?? '',
    status:       (expense?.status ?? 'paid') as ExpenseStatus,
  };

  let saving = false;
  let error = '';

  async function handleSave() {
    if (!form.description.trim() || !form.amount || !form.expense_date) {
      error = 'Preencha descrição, valor e data.';
      return;
    }
    saving = true;
    error = '';
    try {
      const payload = {
        description:  form.description.trim(),
        amount:       Number(form.amount),
        category:     form.category,
        expense_date: form.expense_date,
        notes:        form.notes.trim() || undefined,
        status:       form.status,
      };
      const saved = expense
        ? await updateExpense(expense.id, payload)
        : await createExpense(payload);
      dispatch('saved', saved);
    } catch (e: any) {
      error = e?.message ?? 'Erro ao salvar despesa.';
    } finally {
      saving = false;
    }
  }
</script>

<!-- Mobile (<sm): full-screen. Desktop (sm+): flutuante. -->
<div class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4">
  <form on:submit|preventDefault={handleSave}
    class="flex h-[100dvh] w-full flex-col overflow-hidden bg-white shadow-2xl
           sm:h-auto sm:max-h-[90dvh] sm:max-w-md sm:rounded-2xl">
    <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 px-6 py-4">
      <h2 class="font-semibold text-gray-900">{expense ? 'Editar despesa' : 'Nova despesa'}</h2>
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
          placeholder="Ex: Aluguel da sala de aulas"
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-red-400 focus:outline-none focus:ring-1 focus:ring-red-400"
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
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-red-400 focus:outline-none focus:ring-1 focus:ring-red-400"
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Data *</label>
          <input
            type="date"
            bind:value={form.expense_date}
            required
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-red-400 focus:outline-none focus:ring-1 focus:ring-red-400"
          />
        </div>
      </div>

      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">Categoria</label>
        <select
          bind:value={form.category}
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-red-400 focus:outline-none"
        >
          {#each CATEGORY_OPTIONS as opt}
            <option value={opt.value}>{opt.label}</option>
          {/each}
        </select>
      </div>

      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">Situação</label>
        <select
          bind:value={form.status}
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-red-400 focus:outline-none"
        >
          <option value="paid">Paga</option>
          <option value="pending">A pagar (entra na previsão do fluxo de caixa)</option>
        </select>
      </div>

      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">Observações</label>
        <textarea
          bind:value={form.notes}
          rows="2"
          placeholder="Opcional"
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-red-400 focus:outline-none focus:ring-1 focus:ring-red-400"
        ></textarea>
      </div>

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
        class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-red-500 px-4 py-2 text-sm font-semibold text-white transition hover:bg-red-600 disabled:opacity-60"
      >
        {#if saving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
        {expense ? 'Salvar alterações' : 'Registrar despesa'}
      </button>
    </div>
  </form>
</div>
