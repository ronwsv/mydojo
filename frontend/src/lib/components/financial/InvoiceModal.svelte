<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import {
    createInvoice, createBulkMonthlyInvoices, TYPE_LABELS, BILLING_LABELS,
    type InvoiceList, type InvoiceType, type BillingType, type BulkInvoiceResult,
  } from '$lib/api/financial';
  import { listContracts, type ContractList } from '$lib/api/contracts';
  import { type StudentList } from '$lib/api/students';
  import { LEGAL_DEFAULT_POLICY } from '$lib/util/billing-policy';

  export let students: StudentList[] = [];
  export let selectedMonth: string;

  const dispatch = createEventDispatcher<{
    created: InvoiceList;        // criação singular (compat com handler atual)
    bulkCreated: BulkInvoiceResult;  // novo: lote de N mensalidades
    close: void;
  }>();

  let form = {
    student_id: '',
    amount: '',
    description: '',
    invoice_type: 'manual' as InvoiceType,
    billing_type: 'PIX' as BillingType,
    due_date: '',
    reference_month: '',
    repeat_months: 1,
    // Política de cobrança (override por fatura). Strings vazias = manda undefined
    // pro backend, que copia o padrão do aluno (Student.default_*).
    discount_rate: '',
    discount_days: '',
    fine_rate: '',
    interest_rate: '',
  };
  let saving = false;
  let error = '';

  // Bloco "Política de cobrança":
  // - Default: abre quando qualquer campo tem valor > 0 (vindo do Student
  //   ou digitado pelo professor). Fica colapsado quando tudo zerado.
  // - Override manual: clicar no toggle vira `_policyOpenOverride` true/false,
  //   que blinda contra o reativo (professor disse "quero ver" ou "quero esconder").
  //   Resetar pra null quando o estado natural casa com o override (ex: zerar tudo
  //   após ter aberto manualmente) seria uma melhoria, mas o caso comum é o
  //   professor não querer reverter o que pediu.
  let _policyOpenOverride: boolean | null = null;
  $: showPolicy = _policyOpenOverride ?? (
    (Number(form.discount_rate) || 0) > 0 ||
    (Number(form.discount_days) || 0) > 0 ||
    (Number(form.fine_rate) || 0) > 0 ||
    (Number(form.interest_rate) || 0) > 0
  );
  function togglePolicy() {
    _policyOpenOverride = !showPolicy;
  }

  // Cache de contratos por aluno pra evitar refetch ao alternar campos.
  // null = já buscou e não tem contrato ativo (não tenta de novo).
  const contractCache = new Map<number, ContractList | null>();
  let contractLoading = false;

  $: showRepeat = form.invoice_type === 'monthly';
  $: repeatN = Math.max(1, Math.min(24, Number(form.repeat_months) || 1));

  // Sugestão do contrato pra "Repetir por (meses)" — guardada separada
  // do form pra não sobrescrever digitação do professor. Quando difere do
  // que está em form.repeat_months, banner amarelo aparece pra confirmar.
  let _suggestedRepeatMonths: number | null = null;
  // Marcado true quando professor edita o input manualmente. Bloqueia
  // o auto-preencher do contrato (mas a sugestão segue calculada pro banner).
  // Reset ao trocar de aluno — sugestão do novo contrato volta a entrar.
  let _repeatTouched = false;

  // Quando aluno muda: pré-popula amount (do StudentList.monthly_value)
  // e tenta carregar contrato ativo pra calcular meses restantes.
  // Bloco reativo guardado contra disparos espúrios — só dispara quando o
  // student_id em si muda. Antes a expressão `$: if (form.student_id) ...`
  // re-disparava a cada keystroke em form.amount/discount/etc porque a função
  // chamada lia esses campos, criando dependência reativa. Resultado: cada
  // tecla digitada disparava um listContracts() async; o input "trava" pra
  // o usuário enquanto a rede resolve. Manter o tracker como string evita
  // que typeof null/number cause re-trigger por coerção.
  let _lastStudentId: string | number = '';
  $: if (form.student_id !== _lastStudentId) {
    _lastStudentId = form.student_id;
    // Trocar aluno reseta o estado da sugestão de meses — contrato novo
    // pode ter outra duração e o professor merece a sugestão atualizada.
    _repeatTouched = false;
    _suggestedRepeatMonths = null;
    _lastRepeatTrigger = '';
    if (form.student_id) onStudentChange(Number(form.student_id));
  }

  async function onStudentChange(id: number) {
    const student = students.find(s => s.id === id);
    // Pré-popular amount só quando vazio — não sobrescreve se professor já digitou
    if (student?.monthly_value != null && !form.amount) {
      form.amount = String(student.monthly_value);
    }
    // Pré-popula política em cascata: edição do professor → aluno → padrão legal.
    // Só preenche se o form ainda está vazio (não sobrescreve digitação).
    // Alunos legados sem default caem direto no LEGAL_DEFAULT_POLICY (CDC).
    // showPolicy é derivado dos valores pelo reativo acima → abre sozinho.
    if (!form.discount_rate) {
      form.discount_rate = String(student?.default_discount_rate ?? LEGAL_DEFAULT_POLICY.discount_rate);
    }
    if (!form.discount_days) {
      form.discount_days = String(student?.default_discount_days ?? LEGAL_DEFAULT_POLICY.discount_days);
    }
    if (!form.fine_rate) {
      form.fine_rate = String(student?.default_fine_rate ?? LEGAL_DEFAULT_POLICY.fine_rate);
    }
    if (!form.interest_rate) {
      form.interest_rate = String(student?.default_interest_rate ?? LEGAL_DEFAULT_POLICY.interest_rate);
    }

    if (contractCache.has(id)) {
      maybeFillRepeat(contractCache.get(id) ?? null);
      return;
    }
    contractLoading = true;
    try {
      // status_filter ACTIVE pega contratos vigentes; se não houver, tenta SIGNED.
      // Backend faz match case-insensitive via enum, mas o type é lowercase aqui.
      // Tenta active primeiro (contrato vigente assinado e ativo), depois signed
      // (assinado mas sem ACK), depois sent (enviado, sem assinar — last resort).
      let page = await listContracts({ student_id: id, status_filter: 'active', limit: 1 });
      let contract = page.items[0] ?? null;
      if (!contract) {
        page = await listContracts({ student_id: id, status_filter: 'signed', limit: 1 });
        contract = page.items[0] ?? null;
      }
      if (!contract) {
        page = await listContracts({ student_id: id, status_filter: 'sent', limit: 1 });
        contract = page.items[0] ?? null;
      }
      contractCache.set(id, contract);
      maybeFillRepeat(contract);
    } catch { /* não crítico — professor digita manualmente */ }
    finally { contractLoading = false; }
  }

  // due_date também influencia o cálculo dos meses restantes.
  // Tracker explicito pra disparar SOMENTE quando student_id ou due_date
  // em si mudam — antes, ler form.* dentro de maybeFillRepeat tornava o
  // bloco dependente de TODOS os campos do form via análise estática do
  // compilador, causando re-sobrescrita do repeat_months a cada keystroke.
  let _lastRepeatTrigger = '';
  $: {
    const trigger = `${form.student_id}|${form.due_date}`;
    if (trigger !== _lastRepeatTrigger) {
      _lastRepeatTrigger = trigger;
      if (form.due_date && form.student_id) {
        const cached = contractCache.get(Number(form.student_id));
        if (cached !== undefined) maybeFillRepeat(cached ?? null);
      }
    }
  }

  // Tipo "Mensalidade" + due_date preenchido → deriva reference_month do due_date.
  // Reflete a regra do backend: `reference_month` = mês das aulas, que neste
  // sistema casa com o mês do vencimento. Professor pode sobrescrever depois;
  // só auto-preenche enquanto o campo está vazio pra não pisar em edição manual.
  // _refTouched é resetado no on:change do select de tipo (não num $: reativo,
  // pra não criar ciclo showRepeat → form → _refTouched → form).
  let _refTouched = false;
  $: if (form.invoice_type === 'monthly' && form.due_date && !_refTouched) {
    form.reference_month = form.due_date.slice(0, 7);
  }

  // Computa resumo "valor bruto vs líquido" pra mostrar abaixo do campo Valor.
  // Reativo a amount/due_date/discount_rate/discount_days/fine_rate/interest_rate.
  $: amountNum = Number(form.amount) || 0;
  $: discountRateNum = Number(form.discount_rate) || 0;
  $: discountDaysNum = Number(form.discount_days) || 0;
  $: fineRateNum = Number(form.fine_rate) || 0;
  $: interestRateNum = Number(form.interest_rate) || 0;
  $: discountedAmount = amountNum > 0 && discountRateNum > 0
    ? Math.round(amountNum * (1 - discountRateNum / 100) * 100) / 100
    : null;
  $: discountDeadline = form.due_date && discountRateNum > 0
    ? formatDateBR(addDays(form.due_date, -discountDaysNum))
    : null;

  const brl = (v: number) => new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(v);
  function formatDateBR(iso: string): string {
    const [y, m, d] = iso.split('-');
    return `${d}/${m}/${y}`;
  }
  function addDays(iso: string, days: number): string {
    const [y, m, d] = iso.split('-').map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d));
    dt.setUTCDate(dt.getUTCDate() + days);
    return dt.toISOString().slice(0, 10);
  }

  function resetRepeatToSuggested() {
    if (_suggestedRepeatMonths !== null) {
      form.repeat_months = _suggestedRepeatMonths;
      _repeatTouched = false;
    }
  }

  function maybeFillRepeat(contract: ContractList | null) {
    if (!showRepeat) return;
    if (!contract?.valid_until || !form.due_date) {
      _suggestedRepeatMonths = null;
      return;
    }
    // Calcula meses entre due_date e valid_until (inclusive da 1ª).
    // Ex: due=2026-07-02, valid_until=2026-12-31 → 6 meses (jul,ago,set,out,nov,dez).
    const [vy, vm] = contract.valid_until.split('-').map(Number);
    const [dy, dm] = form.due_date.split('-').map(Number);
    const months = (vy - dy) * 12 + (vm - dm) + 1;
    if (months >= 1 && months <= 24) {
      // Guarda a sugestão pro banner. Só pisa em form.repeat_months se o
      // professor ainda não editou manualmente — respeitar intenção dele.
      _suggestedRepeatMonths = months;
      if (!_repeatTouched) {
        form.repeat_months = months;
      }
    } else {
      _suggestedRepeatMonths = null;
    }
  }

  async function handleCreate() {
    if (!form.student_id || !form.amount || !form.due_date) {
      error = 'Preencha aluno, valor e data de vencimento.';
      return;
    }
    saving = true;
    error = '';
    try {
      // Caminho único pra UI: sempre vai pelo bulk-monthly. Com repeat=1 o
      // backend devolve created=[1 fatura], skipped=[], errors=[].
      const result = await createBulkMonthlyInvoices({
        student_id: Number(form.student_id),
        amount: Number(form.amount),
        description: form.description || undefined,
        invoice_type: form.invoice_type,
        billing_type: form.billing_type,
        due_date: form.due_date,
        reference_month: form.reference_month || undefined,
        repeat_months: repeatN,
        // String vazia → undefined: backend usa Student.default_*.
        // Número (incluindo 0) → manda override explícito (0 = "sem desconto").
        discount_rate: form.discount_rate === '' ? undefined : Number(form.discount_rate),
        discount_days: form.discount_days === '' ? undefined : Number(form.discount_days),
        fine_rate: form.fine_rate === '' ? undefined : Number(form.fine_rate),
        interest_rate: form.interest_rate === '' ? undefined : Number(form.interest_rate),
      });
      // Se foi mesmo só uma e nada pulado, despacha como singular pra
      // preservar o handler atual da página (que adiciona em invoices[]).
      if (repeatN === 1 && result.created.length === 1 && result.skipped.length === 0) {
        dispatch('created', result.created[0] as unknown as InvoiceList);
      } else {
        dispatch('bulkCreated', result);
      }
    } catch (e: any) {
      error = e?.message ?? 'Erro ao criar cobrança.';
    } finally {
      saving = false;
    }
  }

  $: submitLabel = saving
    ? 'Criando...'
    : (showRepeat && repeatN > 1 ? `Criar ${repeatN} cobranças` : 'Criar cobrança');
</script>

<!-- Mobile (<sm): full-screen. Desktop (sm+): flutuante. -->
<div class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4">
  <form on:submit|preventDefault={handleCreate}
    class="flex h-[100dvh] w-full flex-col overflow-hidden bg-white shadow-2xl
           sm:h-auto sm:max-h-[90dvh] sm:max-w-md sm:rounded-2xl">
    <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 px-6 py-4">
      <h2 class="font-semibold text-gray-900">Nova cobrança</h2>
      <button type="button" on:click={() => dispatch('close')} class="text-gray-400 hover:text-gray-600 transition">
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
        <label class="mb-1 block text-xs font-semibold text-gray-600">Aluno *</label>
        <select bind:value={form.student_id} required
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
          <option value="">Selecione...</option>
          {#each students as s}<option value={s.id}>{s.full_name}</option>{/each}
        </select>
      </div>

      <div class="grid grid-cols-2 gap-3">
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Valor (R$) *</label>
          <input type="number" min="0.01" step="0.01" bind:value={form.amount} required placeholder="0,00"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Vencimento *</label>
          <input type="date" bind:value={form.due_date} required
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>
      </div>

      <!-- Resumo "valor bruto vs líquido" só quando há desconto + valor preenchido.
           Mostra ao professor exatamente o que o aluno verá no boleto/email. -->
      {#if discountedAmount !== null && discountDeadline}
        <div class="rounded-lg bg-emerald-50 border border-emerald-100 px-3 py-2.5 text-xs text-emerald-900">
          <div class="font-semibold text-emerald-800">
            💸 {brl(discountedAmount)} se pagar até {discountDeadline}
          </div>
          <div class="mt-0.5 text-emerald-700">
            Desconto de {discountRateNum.toFixed(0)}% de pontualidade · Valor cheio: <strong>{brl(amountNum)}</strong>
          </div>
          {#if fineRateNum > 0 || interestRateNum > 0}
            <div class="mt-1 text-gray-500">
              Após vencer:
              {#if fineRateNum > 0}multa de {fineRateNum.toFixed(0)}%{/if}
              {#if fineRateNum > 0 && interestRateNum > 0} + {/if}
              {#if interestRateNum > 0}juros de {interestRateNum.toFixed(0)}% ao mês{/if}
            </div>
          {/if}
        </div>
      {/if}

      <div class="grid grid-cols-2 gap-3">
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Tipo</label>
          <select bind:value={form.invoice_type}
            on:change={() => { _refTouched = false; }}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
            {#each Object.entries(TYPE_LABELS) as [val, lbl]}<option value={val}>{lbl}</option>{/each}
          </select>
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Forma</label>
          <select bind:value={form.billing_type}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
            {#each Object.entries(BILLING_LABELS) as [val, lbl]}<option value={val}>{lbl}</option>{/each}
          </select>
        </div>
      </div>

      <!-- Política de cobrança: 4 campos opcionais. Pré-preenchidos do
           Student.default_* quando aluno selecionado tem padrão configurado;
           caso contrário começa colapsado e o professor abre se precisar. -->
      <div class="rounded-lg border border-gray-200 overflow-hidden">
        <button type="button" on:click={togglePolicy}
          class="flex w-full items-center justify-between px-3 py-2.5 text-left text-sm font-semibold text-gray-700 hover:bg-gray-50 transition">
          <span>
            Política de cobrança
            {#if !showPolicy && (discountRateNum > 0 || fineRateNum > 0 || interestRateNum > 0)}
              <span class="ml-2 text-xs font-normal text-emerald-700">· definida</span>
            {/if}
          </span>
          <svg class="h-4 w-4 text-gray-400 transition-transform {showPolicy ? 'rotate-180' : ''}" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
          </svg>
        </button>
        {#if showPolicy}
          <div class="space-y-3 border-t border-gray-100 bg-gray-50/50 p-3">
            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="mb-1 block text-xs font-medium text-gray-600">Desconto antecipado (%)</label>
                <input type="number" min="0" max="100" step="0.5" bind:value={form.discount_rate} placeholder="ex: 2"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
              </div>
              <div>
                <label class="mb-1 block text-xs font-medium text-gray-600">Dias antes do venc.</label>
                <input type="number" min="0" max="60" step="1" bind:value={form.discount_days} placeholder="0 = no próprio dia"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
              </div>
            </div>
            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="mb-1 block text-xs font-medium text-gray-600">Multa de atraso (%)</label>
                <input type="number" min="0" max="100" step="0.5" bind:value={form.fine_rate} placeholder="ex: 5"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
              </div>
              <div>
                <label class="mb-1 block text-xs font-medium text-gray-600">Juros ao mês (%)</label>
                <input type="number" min="0" max="100" step="0.5" bind:value={form.interest_rate} placeholder="ex: 1"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
              </div>
            </div>
            <p class="text-xs text-gray-500">
              Sugestão baseada no <strong>CDC art. 52 §1º</strong>: multa máxima 2%,
              juros 1% ao mês e desconto-pontualidade 2%. Você pode alterar caso
              queira — fica sob sua responsabilidade.
            </p>
          </div>
        {/if}
      </div>

      {#if showRepeat}
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">
            Repetir por (meses)
            {#if contractLoading}<span class="text-gray-400">· buscando contrato...</span>{/if}
          </label>
          <input type="number" min="1" max="24" bind:value={form.repeat_months}
            on:input={() => { _repeatTouched = true; }}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          <p class="mt-1 text-xs text-gray-500">
            {#if repeatN > 1}
              Vai criar {repeatN} mensalidades consecutivas (jul, ago, set...). Meses já existentes são pulados.
            {:else}
              1 cobrança neste mês. Aumente para repetir por mais meses.
            {/if}
          </p>

          <!-- Banner amarelo de confirmação quando o valor digitado difere
               do que o contrato sugere. Não-bloqueante: professor pode manter
               ou clicar pra voltar. Some quando os valores casam de novo. -->
          {#if _suggestedRepeatMonths !== null && Number(form.repeat_months) !== _suggestedRepeatMonths}
            <div class="mt-2 rounded-lg bg-amber-50 border border-amber-200 px-3 py-2.5 text-xs">
              <p class="font-semibold text-amber-800">
                ⚠️ Contrato deste aluno indica {_suggestedRepeatMonths} {_suggestedRepeatMonths === 1 ? 'mês' : 'meses'}.
              </p>
              <p class="mt-0.5 text-amber-700">
                Você pode manter sua escolha ou voltar ao valor do contrato.
              </p>
              <button type="button"
                on:click={resetRepeatToSuggested}
                class="mt-1.5 inline-flex items-center gap-1 text-amber-800 underline hover:text-amber-900 font-medium">
                ↶ Voltar para {_suggestedRepeatMonths}
              </button>
            </div>
          {/if}
        </div>
      {/if}

      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">Descrição</label>
        <input type="text" bind:value={form.description} placeholder="Opcional"
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
      </div>

      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">
          Mês de referência
          {#if showRepeat && !_refTouched && form.reference_month}
            <span class="text-gray-400">· derivado do vencimento</span>
          {/if}
        </label>
        <input type="month" bind:value={form.reference_month}
          on:input={() => _refTouched = true}
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        {#if showRepeat}
          <p class="mt-1 text-xs text-gray-500">
            Mês em que as aulas acontecem. O vencimento (dia do mês de referência) é a data acima.
          </p>
        {/if}
      </div>

    </div>
    <!-- Footer (fixo) -->
    <div class="flex flex-shrink-0 gap-2 border-t border-gray-100 px-6 py-4">
      <button type="button" on:click={() => dispatch('close')}
        class="flex-1 rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Cancelar</button>
      <button type="submit" disabled={saving}
        class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
        {#if saving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
        {submitLabel}
      </button>
    </div>
  </form>
</div>
