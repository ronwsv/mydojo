<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import { getStudent, updateStudent, CONTRACT_LABELS, type StudentRead, type ContractType } from '$lib/api/students';
  import { STATUS_LABELS, STATUS_COLORS, updateInvoice, type InvoiceList, type InvoiceRead } from '$lib/api/financial';
  import { isValidCPF, isValidEmail } from '$lib/util/validators';

  export let invoice: InvoiceList;
  export let invoices: InvoiceList[] = [];
  export let isOwnerOrAdmin: boolean = false;
  export let studentName: (inv: InvoiceList) => string;
  export let brl: Intl.NumberFormat;
  export let formatDate: (iso: string) => string;

  const dispatch = createEventDispatcher<{
    close: void;
    saved: StudentRead;
    invoiceUpdated: InvoiceRead;
  }>();

  let student: StudentRead | null = null;
  let loading = true;
  let saving = false;
  let error = '';
  let showPendingInvoices = false;

  let form = {
    weekly_frequency: '',
    contract_type: 'monthly' as ContractType,
    monthly_value: '',
    lesson_value: '',
    package_lessons: '',
    pedagogical_notes: '',
    // Atalho pra completar dados de cobrança sem trocar de tela.
    // Caso real Bazarof: alunos legados sem CPF/email travavam o envio ao Asaas.
    cpf: '',
    email: '',
    phone: '',
  };

  // Escape hatch: aluno já tem CPF/email mas o operador quer editar.
  // Por padrão a seção fica oculta pra reduzir ruído.
  let showBillingFields = false;

  $: pendingInvoices = invoices.filter(
    i => i.student_id === invoice.student_id && (i.status === 'pending' || i.status === 'overdue')
  );

  // Edição inline de vencimento. Só permitida enquanto a fatura nunca foi
  // enviada ao Asaas (asaas_invoice_url == null). Cobrança já emitida no
  // gateway precisa de cancelar+recriar — backend recusa essa operação.
  let editingInvoiceId: number | null = null;
  let editingDueDate = '';
  let savingDueDate = false;

  function startEditDueDate(pi: InvoiceList) {
    editingInvoiceId = pi.id;
    editingDueDate = pi.due_date;  // backend já retorna YYYY-MM-DD
  }

  function cancelEditDueDate() {
    editingInvoiceId = null;
    editingDueDate = '';
  }

  async function saveDueDate(pi: InvoiceList) {
    if (!editingDueDate || editingDueDate === pi.due_date) {
      cancelEditDueDate();
      return;
    }
    const oldFmt = formatDate(pi.due_date);
    const newFmt = formatDate(editingDueDate);
    if (!confirm(
      `Mudar o vencimento dessa cobrança de ${oldFmt} para ${newFmt}?\n\n` +
      `O aluno deve ser avisado da nova data manualmente.`
    )) return;
    savingDueDate = true;
    try {
      const updated = await updateInvoice(pi.id, { due_date: editingDueDate });
      // Reflete in-place no array que vem do pai (pendingInvoices é derivado).
      // Reassign força reatividade Svelte mesmo em mutação interna.
      const idx = invoices.findIndex(i => i.id === pi.id);
      if (idx >= 0) invoices[idx] = { ...invoices[idx], due_date: updated.due_date };
      invoices = invoices;
      cancelEditDueDate();
      dispatch('invoiceUpdated', updated);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao salvar nova data.');
    } finally {
      savingDueDate = false;
    }
  }

  // Inclui arquivados — o modal abre a partir de uma fatura, que pode ser
  // histórica (aluno encerrado). Quando is_active=false renderiza read-only.
  async function load() {
    loading = true;
    error = '';
    try {
      student = await getStudent(invoice.student_id, { includeArchived: true });
      form = {
        weekly_frequency: String(student.weekly_frequency ?? ''),
        contract_type: student.contract_type,
        monthly_value: String(student.monthly_value ?? ''),
        lesson_value: String(student.lesson_value ?? ''),
        package_lessons: String(student.package_lessons ?? ''),
        pedagogical_notes: student.pedagogical_notes ?? '',
        cpf: student.cpf ?? '',
        email: student.email ?? '',
        phone: student.phone ?? '',
      };
    } catch {
      error = 'Erro ao carregar dados do aluno.';
    } finally {
      loading = false;
    }
  }

  $: isArchived = student?.is_active === false;

  // Faltam dados pra Asaas emitir cobrança? Dispara banner + abre seção.
  $: billingIncomplete = !!student && (!student.cpf || !student.email || !student.phone);

  // Mesma regra do backend (_validate_phone em schemas/students.py): só conta
  // dígitos, exige no mínimo 8. Não força máscara/DDD pra não atrapalhar números
  // internacionais (Bazarof tem alunos no exterior).
  function isValidPhone(v: string): boolean {
    return v.replace(/\D/g, '').length >= 8;
  }

  // Mudar CPF de aluno já com customer no Asaas pode duplicar lá — warning.
  // Compara strings cruas (após trim); _normalize_cpf no backend remove formatação.
  $: cpfWillChangeWithAsaas = !!student?.asaas_customer_id
    && form.cpf.trim() !== (student.cpf ?? '').trim()
    && form.cpf.trim() !== '';

  // Bloqueia "Salvar" apenas quando o que foi DIGITADO é inválido. Campos vazios
  // continuam permitidos (não obriga a completar — só ajuda quem quer completar).
  $: billingValid = (!form.cpf.trim() || isValidCPF(form.cpf))
                 && (!form.email.trim() || isValidEmail(form.email))
                 && (!form.phone.trim() || isValidPhone(form.phone));

  async function handleSave() {
    if (!student) return;
    saving = true;
    error = '';
    try {
      const updated = await updateStudent(student.id, {
        weekly_frequency: form.weekly_frequency ? Number(form.weekly_frequency) : undefined,
        contract_type: form.contract_type,
        monthly_value: form.monthly_value ? Number(form.monthly_value) : undefined,
        lesson_value: form.lesson_value ? Number(form.lesson_value) : undefined,
        package_lessons: form.package_lessons ? Number(form.package_lessons) : undefined,
        pedagogical_notes: form.pedagogical_notes || undefined,
        cpf: form.cpf.trim() || undefined,
        email: form.email.trim() || undefined,
        phone: form.phone.trim() || undefined,
      });
      dispatch('saved', updated);
    } catch (e: any) {
      error = e?.message ?? 'Erro ao salvar.';
    } finally {
      saving = false;
    }
  }

  load();
</script>

<!-- Mobile (<sm): full-screen. Desktop (sm+): flutuante. -->
<div class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4">
  <div class="flex h-[100dvh] w-full flex-col overflow-hidden bg-white shadow-2xl
              sm:h-auto sm:max-h-[90dvh] sm:max-w-md sm:rounded-2xl">
    <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 px-6 py-4">
      <h2 class="font-semibold text-gray-900">
        {isArchived ? 'Matrícula arquivada' : 'Visualizar / Editar Matrícula'}
      </h2>
      <button on:click={() => dispatch('close')} class="text-gray-400 hover:text-gray-600 transition">
        <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
        </svg>
      </button>
    </div>

    {#if loading}
      <div class="flex-1 space-y-3 overflow-y-auto p-6">
        {#each [0,1,2] as _}
          <div class="h-10 animate-pulse rounded-lg bg-gray-100"></div>
        {/each}
      </div>
    {:else}
      <div class="flex-1 space-y-4 overflow-y-auto p-6">
        {#if error}
          <p class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>
        {/if}

        {#if isArchived && student}
          <div class="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-sm text-amber-800">
            <p class="font-semibold">Aluno arquivado{student.archived_at ? ` em ${formatDate(student.archived_at)}` : ''}</p>
            {#if student.archive_reason_category || student.archive_reason}
              <p class="mt-0.5 text-xs">
                Motivo:
                {#if student.archive_reason_category}
                  <span class="font-medium">{student.archive_reason_category}</span>
                {/if}
                {#if student.archive_reason}
                  <span> — {student.archive_reason}</span>
                {/if}
              </p>
            {/if}
            <p class="mt-1 text-xs">Dados em modo somente leitura. Reative o aluno para editar.</p>
          </div>
        {/if}

        {#if !isArchived && billingIncomplete}
          <!-- Banner imediato pra que o operador entenda o motivo da seção amarela
               aparecer expandida abaixo. Some assim que os 3 campos forem salvos. -->
          <div class="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
            Dados de cobrança incompletos. Preencha CPF, e-mail e celular abaixo pra liberar o envio ao Asaas.
          </div>
        {/if}

        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-500">Aluno</label>
          <p class="rounded-lg bg-gray-50 px-3 py-2 text-sm font-medium text-gray-800">
            {student?.full_name ?? studentName(invoice)}
          </p>
        </div>

        {#if student && (showBillingFields || billingIncomplete)}
          <!-- Seção "Dados para cobrança". Visível quando algum dos 2 está vazio
               (caso da Bazarof) ou quando o operador expande manualmente via
               botão "Editar dados de cobrança" mais abaixo. -->
          <div class="space-y-3 rounded-lg border border-amber-100 bg-amber-50/50 p-3">
            <p class="text-xs font-semibold text-amber-900">
              Dados para cobrança
              {#if billingIncomplete}
                <span class="font-normal text-amber-700">— necessários pro Asaas emitir a cobrança</span>
              {/if}
            </p>

            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-600">
                CPF {!student.cpf ? '*' : ''}
              </label>
              <input bind:value={form.cpf} disabled={isArchived} maxlength="14"
                placeholder="000.000.000-00"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-500"/>
              {#if form.cpf.trim() && !isValidCPF(form.cpf)}
                <p class="mt-1 text-xs text-red-600">CPF inválido (dígitos verificadores não conferem).</p>
              {/if}
              {#if cpfWillChangeWithAsaas}
                <p class="mt-1 rounded-md bg-amber-100 px-2 py-1.5 text-xs text-amber-900">
                  ⚠ Esse aluno já tem cliente no Asaas. Mudar o CPF pode duplicar o cliente lá. Prossiga apenas se o CPF anterior estava errado.
                </p>
              {/if}
            </div>

            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-600">
                E-mail {!student.email ? '*' : ''}
              </label>
              <input type="email" bind:value={form.email} disabled={isArchived}
                placeholder="aluno@email.com"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-500"/>
              {#if form.email.trim() && !isValidEmail(form.email)}
                <p class="mt-1 text-xs text-red-600">E-mail inválido.</p>
              {/if}
            </div>

            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-600">
                Celular {!student.phone ? '*' : ''}
              </label>
              <input type="tel" bind:value={form.phone} disabled={isArchived}
                placeholder="(11) 99999-9999"
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-500"/>
              {#if form.phone.trim() && !isValidPhone(form.phone)}
                <p class="mt-1 text-xs text-red-600">Celular precisa ter pelo menos 8 dígitos.</p>
              {/if}
            </div>
          </div>
        {:else if student && !isArchived}
          <button type="button" on:click={() => showBillingFields = true}
            class="text-xs text-blue-600 hover:text-blue-700 hover:underline">
            Editar dados de cobrança (CPF, e-mail, celular)
          </button>
        {/if}

        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Frequência Semanal</label>
          <select bind:value={form.weekly_frequency} disabled={isArchived}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-500">
            <option value="">Não definida</option>
            {#each [1,2,3,4,5] as n}
              <option value={String(n)}>{n}x por semana</option>
            {/each}
          </select>
        </div>

        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Modelo de Contrato</label>
          <select bind:value={form.contract_type} disabled={isArchived}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-500">
            {#each Object.entries(CONTRACT_LABELS) as [val, lbl]}
              <option value={val}>{lbl}</option>
            {/each}
          </select>
        </div>

        {#if form.contract_type === 'monthly'}
          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-600">Valor Mensal (R$)</label>
            <input type="number" min="0.01" step="0.01" bind:value={form.monthly_value} placeholder="0,00" disabled={isArchived}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-500"/>
          </div>
        {:else if form.contract_type === 'package'}
          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-600">Valor/Aula (R$)</label>
              <input type="number" min="0.01" step="0.01" bind:value={form.lesson_value} placeholder="0,00" disabled={isArchived}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-500"/>
            </div>
            <div>
              <label class="mb-1 block text-xs font-semibold text-gray-600">Nº de aulas</label>
              <input type="number" min="1" bind:value={form.package_lessons} placeholder="0" disabled={isArchived}
                class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-500"/>
            </div>
          </div>
        {:else}
          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-600">Valor/Aula (R$)</label>
            <input type="number" min="0.01" step="0.01" bind:value={form.lesson_value} placeholder="0,00" disabled={isArchived}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-500"/>
          </div>
        {/if}

        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Observações</label>
          <textarea bind:value={form.pedagogical_notes} rows="3" placeholder="Notas pedagógicas..." disabled={isArchived}
            class="w-full resize-none rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-500"></textarea>
        </div>

        {#if pendingInvoices.length > 0}
          <button type="button" on:click={() => showPendingInvoices = !showPendingInvoices}
            class="flex w-full items-center justify-between rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm font-medium text-amber-800 hover:bg-amber-100 transition">
            <span>{pendingInvoices.length} Mensalidade{pendingInvoices.length !== 1 ? 's' : ''} Pendente{pendingInvoices.length !== 1 ? 's' : ''}</span>
            <svg class="h-4 w-4 transition-transform {showPendingInvoices ? 'rotate-180' : ''}" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
            </svg>
          </button>
          {#if showPendingInvoices}
            <div class="rounded-lg border border-gray-100 divide-y divide-gray-50 text-sm overflow-hidden">
              {#each pendingInvoices as pi}
                {@const sentToAsaas = !!pi.asaas_invoice_url}
                {@const isEditing = editingInvoiceId === pi.id}
                <div class="px-4 py-2">
                  {#if isEditing}
                    <!-- Modo edição: input de data + Salvar/Cancelar.
                         O resto (valor, status) some por questão de espaço. -->
                    <div class="flex items-center gap-2">
                      <input type="date" bind:value={editingDueDate}
                        class="flex-1 rounded-lg border border-blue-300 px-2 py-1 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
                      <button type="button" on:click={() => saveDueDate(pi)} disabled={savingDueDate}
                        class="rounded-lg bg-blue-600 px-3 py-1 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
                        {savingDueDate ? 'Salvando…' : 'Salvar'}
                      </button>
                      <button type="button" on:click={cancelEditDueDate} disabled={savingDueDate}
                        class="rounded-lg border border-gray-200 px-3 py-1 text-xs text-gray-600 hover:bg-gray-50 transition">
                        Cancelar
                      </button>
                    </div>
                  {:else}
                    <div class="flex items-center justify-between gap-2">
                      <span class="flex items-center gap-1.5 text-gray-600">
                        {formatDate(pi.due_date)}
                        {#if isOwnerOrAdmin && !isArchived}
                          {#if sentToAsaas}
                            <span class="text-gray-300" title="Já enviada ao Asaas — cancele e crie uma nova com a data correta.">🔒</span>
                          {:else}
                            <button type="button" on:click={() => startEditDueDate(pi)}
                              class="text-blue-500 hover:text-blue-700 transition"
                              title="Editar data de vencimento">
                              ✏️
                            </button>
                          {/if}
                        {/if}
                      </span>
                      <span class="font-semibold {pi.status === 'overdue' ? 'text-red-600' : 'text-amber-700'}">{brl.format(pi.amount)}</span>
                      <span class="rounded-full px-2 py-0.5 text-xs {STATUS_COLORS[pi.status]}">{STATUS_LABELS[pi.status]}</span>
                    </div>
                  {/if}
                </div>
              {/each}
            </div>
          {/if}
        {/if}

      </div>
      <!-- Footer (fixo) -->
      <div class="flex flex-shrink-0 gap-2 border-t border-gray-100 px-6 py-4">
        <button type="button" on:click={() => dispatch('close')}
          class="flex-1 rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Fechar</button>
        {#if isOwnerOrAdmin && !isArchived}
          <button type="button" on:click={handleSave} disabled={saving || !billingValid}
            title={!billingValid ? 'Corrija CPF/e-mail antes de salvar' : ''}
            class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
            {#if saving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
            Salvar
          </button>
        {/if}
      </div>
    {/if}
  </div>
</div>
