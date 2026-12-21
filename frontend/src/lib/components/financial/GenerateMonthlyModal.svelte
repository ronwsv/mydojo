<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import { generateMonthly, BILLING_LABELS, type BillingType, type GenerateMonthlyResult } from '$lib/api/financial';

  export let initialMonth: string;

  const dispatch = createEventDispatcher<{
    generated: GenerateMonthlyResult;
    close: void;
  }>();

  let form = { reference_month: initialMonth, billing_type: 'PIX' as BillingType, send_to_asaas: false };
  let generating = false;
  let result: GenerateMonthlyResult | null = null;

  async function handleGenerate() {
    generating = true;
    result = null;
    try {
      result = await generateMonthly({
        reference_month: form.reference_month,
        billing_type: form.billing_type,
        send_to_asaas: form.send_to_asaas,
      });
      dispatch('generated', result);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao gerar mensalidades.');
    } finally {
      generating = false;
    }
  }
</script>

<!-- Mobile (<sm): full-screen. Desktop (sm+): flutuante. -->
<div class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4">
  <div class="flex h-[100dvh] w-full flex-col overflow-hidden bg-white shadow-2xl
              sm:h-auto sm:max-h-[90dvh] sm:max-w-md sm:rounded-2xl">
    <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 px-6 py-4">
      <h2 class="font-semibold text-gray-900">Gerar mensalidades</h2>
      <button on:click={() => dispatch('close')} class="text-gray-400 hover:text-gray-600 transition">
        <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
        </svg>
      </button>
    </div>
    <div class="flex-1 space-y-4 overflow-y-auto p-6">
      {#if result}
        <div class="rounded-xl bg-green-50 p-4">
          <p class="text-sm font-semibold text-green-800">Concluído!</p>
          <ul class="mt-2 space-y-1 text-sm text-green-700">
            <li>Criadas: <strong>{result.created}</strong></li>
            <li>Ignoradas (já existiam): <strong>{result.skipped}</strong></li>
            <li>Erros (sem valor configurado): <strong>{result.errors}</strong></li>
          </ul>
          {#if result.asaas_sent != null || result.asaas_errors != null}
            <div class="mt-3 border-t border-green-200 pt-3">
              <p class="text-xs font-semibold text-green-800">Asaas</p>
              <ul class="mt-1 space-y-0.5 text-xs text-green-700">
                <li>Enviadas: <strong>{result.asaas_sent ?? 0}</strong></li>
                {#if (result.asaas_errors ?? 0) > 0}
                  <li class="text-amber-700">Falhas: <strong>{result.asaas_errors}</strong></li>
                {/if}
              </ul>
            </div>
          {/if}
        </div>
        {#if result.asaas_failures && result.asaas_failures.length > 0}
          <div class="mt-3 rounded-xl bg-amber-50 p-4 ring-1 ring-amber-200">
            <p class="text-sm font-semibold text-amber-900">Faturas não enviadas ao Asaas</p>
            <p class="mt-0.5 text-xs text-amber-800">
              Estas faturas ficaram criadas localmente (status Pendente), mas não viraram cobrança no Asaas.
              Corrija o cadastro do aluno e use "Gerar cobrança no Asaas" no menu da fatura.
            </p>
            <ul class="mt-2 space-y-1 text-xs text-amber-900">
              {#each result.asaas_failures as f}
                <li class="flex items-start gap-2 rounded-md bg-white/50 px-2 py-1.5 ring-1 ring-amber-100">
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
        <button on:click={() => dispatch('close')}
          class="w-full rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 transition">Fechar</button>
      {:else}
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Mês de referência</label>
          <input type="month" bind:value={form.reference_month}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Forma de cobrança padrão</label>
          <select bind:value={form.billing_type}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
            {#each Object.entries(BILLING_LABELS) as [val, lbl]}<option value={val}>{lbl}</option>{/each}
          </select>
        </div>
        <label class="flex cursor-pointer items-center gap-3 rounded-lg border border-gray-200 px-4 py-3 hover:bg-gray-50 transition">
          <input type="checkbox" bind:checked={form.send_to_asaas}
            class="h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500"/>
          <div>
            <p class="text-sm font-medium text-gray-700">Enviar ao Asaas automaticamente</p>
            <p class="text-xs text-gray-400">Cria a cobrança PIX no Asaas para cada mensalidade gerada</p>
          </div>
        </label>
        <div class="rounded-lg bg-blue-50 px-3 py-2.5 text-xs text-blue-900 ring-1 ring-blue-100">
          <p class="font-semibold">Como o vencimento é calculado</p>
          <p class="mt-1 text-blue-800">
            Vencimento = dia de cobrança do aluno (do contrato) <strong>dentro do próprio mês de referência</strong>.
            Ex: ref. <strong>julho/2026</strong> + dia <strong>5</strong> → vence <strong>05/07/2026</strong>.
            Cada aluno usa o dia configurado no cadastro/contrato dele.
          </p>
        </div>
        <div class="flex gap-2 pt-1">
          <button type="button" on:click={() => dispatch('close')}
            class="flex-1 rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Cancelar</button>
          <button on:click={handleGenerate} disabled={generating}
            class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
            {#if generating}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
            Gerar
          </button>
        </div>
      {/if}
    </div>
  </div>
</div>
