<script lang="ts">
  import LevelEquivalenceInfo from '$lib/components/shared/LevelEquivalenceInfo.svelte';
  import { createEventDispatcher } from 'svelte';
  import {
    createStudent, updateStudent,
    type StudentRead, type Language, type LanguageLevel, type ContractType,
  } from '$lib/api/students';
  import { LEGAL_DEFAULT_POLICY } from '$lib/util/billing-policy';
  import { isBillingValid } from '$lib/util/student-billing';
  import { isValidCPF, isValidEmail } from '$lib/util/validators';

  export let editingStudent: StudentRead | null = null;

  const dispatch = createEventDispatcher<{
    saved: StudentRead;
    close: void;
  }>();

  const EMPTY_FORM = () => ({
    full_name: '',
    email: '',
    phone: '',
    birth_date: '',
    language: 'english' as Language,
    level: 'A1' as LanguageLevel,
    contract_type: 'monthly' as ContractType,
    monthly_value: '',
    lesson_value: '',
    package_lessons: '',
    billing_day: '5',
    pedagogical_notes: '',
    preferred_schedule: '',
    // Dados para cobrança / contrato — exigidos pelo Asaas (CPF) e DocuSeal.
    cpf: '',
    address_zip: '',
    address_street: '',
    address_number: '',
    address_neighborhood: '',
    address_complement: '',
    address_city: '',
    address_state: '',
    responsible_name: '',
    responsible_cpf: '',
    responsible_phone: '',
    responsible_email: '',
    // Política de cobrança (defaults aplicados em todas as faturas do aluno).
    // Pré-preenchidos com o padrão legal (CDC art. 52 §1º). Aluno editado
    // mantém o que estiver salvo (ver bloco abaixo com `editingStudent`).
    default_discount_rate: String(LEGAL_DEFAULT_POLICY.discount_rate),
    default_discount_days: String(LEGAL_DEFAULT_POLICY.discount_days),
    default_fine_rate:     String(LEGAL_DEFAULT_POLICY.fine_rate),
    default_interest_rate: String(LEGAL_DEFAULT_POLICY.interest_rate),
  });

  let form = editingStudent ? {
    full_name:         editingStudent.full_name,
    email:             editingStudent.email ?? '',
    phone:             editingStudent.phone ?? '',
    birth_date:        editingStudent.birth_date ?? '',
    language:          editingStudent.language,
    level:             editingStudent.level,
    contract_type:     editingStudent.contract_type,
    monthly_value:     editingStudent.monthly_value ? String(editingStudent.monthly_value) : '',
    lesson_value:      editingStudent.lesson_value ? String(editingStudent.lesson_value) : '',
    package_lessons:   editingStudent.package_lessons ? String(editingStudent.package_lessons) : '',
    billing_day:       String(editingStudent.billing_day),
    pedagogical_notes: editingStudent.pedagogical_notes ?? '',
    preferred_schedule: editingStudent.preferred_schedule ?? '',
    cpf:               editingStudent.cpf ?? '',
    address_zip:       editingStudent.address_zip ?? '',
    address_street:    editingStudent.address_street ?? '',
    address_number:    editingStudent.address_number ?? '',
    address_neighborhood: editingStudent.address_neighborhood ?? '',
    address_complement: editingStudent.address_complement ?? '',
    address_city:      editingStudent.address_city ?? '',
    address_state:     editingStudent.address_state ?? '',
    responsible_name:  editingStudent.responsible_name ?? '',
    responsible_cpf:   editingStudent.responsible_cpf ?? '',
    responsible_phone: editingStudent.responsible_phone ?? '',
    responsible_email: editingStudent.responsible_email ?? '',
    default_discount_rate: editingStudent.default_discount_rate != null ? String(editingStudent.default_discount_rate) : '',
    default_discount_days: editingStudent.default_discount_days != null ? String(editingStudent.default_discount_days) : '',
    default_fine_rate:     editingStudent.default_fine_rate != null ? String(editingStudent.default_fine_rate) : '',
    default_interest_rate: editingStudent.default_interest_rate != null ? String(editingStudent.default_interest_rate) : '',
  } : EMPTY_FORM();

  // Seção "Dados para cobrança" começa SEMPRE aberta — os campos dentro
  // dela agora são obrigatórios pra Asaas (CPF, endereço completo). Colapsar
  // ao abrir o form esconderia campos críticos do usuário.
  let billingExpanded = true;

  // Reativo: indica se todos os campos exigidos pra cobrança Asaas estão
  // preenchidos e válidos. Usado pra desabilitar o botão "Salvar/Cadastrar"
  // e mostrar mensagens de erro inline em CPF/e-mail.
  $: billingValid = isBillingValid({
    email: form.email,
    cpf: form.cpf,
    address_zip: form.address_zip,
    address_street: form.address_street,
    address_number: form.address_number,
    address_neighborhood: form.address_neighborhood,
    address_city: form.address_city,
    address_state: form.address_state,
  });
  // Mínimo absoluto sem o qual o backend rejeita o save: nome + telefone (8+ dígitos).
  // Tudo mais (CPF, e-mail, endereço) é Optional no StudentUpdate — só trava cobrança
  // no Asaas se faltar.
  $: minimumValid = form.full_name.trim().length >= 2
                 && (form.phone || '').replace(/\D/g, '').length >= 8;

  // Em CRIAÇÃO continua exigindo tudo — alunos novos têm que entrar completos
  // (vide commit 19aa3c6 que tornou CPF/email/endereço obrigatórios). Em EDIÇÃO
  // libera a regra: aluno legado (cadastrado antes do fix) precisa poder ter
  // qualquer campo ajustado sem ter que reidratar tudo de uma vez. A confirmação
  // antes do save explica o impacto (cobrança Asaas).
  $: canSave = editingStudent ? minimumValid : (minimumValid && billingValid);

  let cepLoading = false;

  /**
   * Auto-completa endereço via ViaCEP quando o CEP atinge 8 dígitos.
   * Falha silenciosa — usuário pode preencher manualmente.
   */
  async function lookupCep() {
    const digits = form.address_zip.replace(/\D/g, '');
    if (digits.length !== 8) return;
    cepLoading = true;
    try {
      const r = await fetch(`https://viacep.com.br/ws/${digits}/json/`);
      if (!r.ok) return;
      const data = await r.json();
      if (data.erro) return;
      // Só preenche o que está vazio — não sobrescreve edição manual.
      if (!form.address_street && data.logradouro) form.address_street = data.logradouro;
      if (!form.address_neighborhood && data.bairro) form.address_neighborhood = data.bairro;
      if (!form.address_city && data.localidade) form.address_city = data.localidade;
      if (!form.address_state && data.uf) form.address_state = data.uf;
    } catch {
      /* offline / fora do ar — segue sem auto-fill */
    } finally {
      cepLoading = false;
    }
  }

  let saving = false;
  let error = '';
  // Confirmação ao salvar edição com dados de cobrança incompletos. Lista os
  // campos que faltam pra dar contexto ao operador.
  let showIncompleteWarning = false;
  let missingFieldLabels: string[] = [];

  // Tira máscaras de CPF (apenas dígitos) — o backend valida formato.
  const onlyDigits = (s: string) => s.replace(/\D/g, '');

  function listMissingBillingFields(): string[] {
    const missing: string[] = [];
    if (!form.cpf.trim() || !isValidCPF(form.cpf)) missing.push('CPF');
    if (!form.email.trim() || !isValidEmail(form.email)) missing.push('E-mail');
    if (!form.address_zip.trim()) missing.push('CEP');
    if (!form.address_street.trim()) missing.push('Endereço');
    if (!form.address_number.trim()) missing.push('Número');
    if (!form.address_neighborhood.trim()) missing.push('Bairro');
    if (!form.address_city.trim()) missing.push('Cidade');
    if (!form.address_state.trim()) missing.push('UF');
    return missing;
  }

  function attemptSave() {
    if (!form.full_name.trim()) { error = 'Nome é obrigatório.'; return; }
    if (editingStudent && !billingValid) {
      // Edição incompleta — pede confirmação explicando o impacto.
      missingFieldLabels = listMissingBillingFields();
      showIncompleteWarning = true;
      return;
    }
    void handleSave();  // fluxo normal — sucesso/falha já tratados via `error` + dispatch
  }

  async function confirmSaveIncomplete() {
    // Fecha o modal otimisticamente; reabre se o save falhar pra que o operador
    // veja o erro com a lista de campos faltantes visível (caso contrário só
    // veria "Erro ao salvar" no form sem contexto). handleSave() retorna true
    // em sucesso (com dispatch saved) ou false em erro (com `error` setado).
    showIncompleteWarning = false;
    const ok = await handleSave();
    if (!ok) showIncompleteWarning = true;
  }

  async function handleSave(): Promise<boolean> {
    if (!form.full_name.trim()) { error = 'Nome é obrigatório.'; return false; }
    saving = true;
    error = '';
    try {
      const payload = {
        full_name:        form.full_name.trim(),
        email:            form.email || undefined,
        phone:            form.phone || undefined,
        birth_date:       form.birth_date || undefined,
        language:         form.language,
        level:            form.level,
        contract_type:    form.contract_type,
        monthly_value:    form.monthly_value ? Number(form.monthly_value) : undefined,
        lesson_value:     form.lesson_value ? Number(form.lesson_value) : undefined,
        package_lessons:  form.package_lessons ? Number(form.package_lessons) : undefined,
        billing_day:      Number(form.billing_day) || 5,
        pedagogical_notes: form.pedagogical_notes || undefined,
        preferred_schedule: form.preferred_schedule || undefined,
        // Dados para cobrança — CPF sempre sem máscara, endereço como digitado.
        cpf:                  form.cpf ? onlyDigits(form.cpf) : undefined,
        address_zip:          form.address_zip ? onlyDigits(form.address_zip) : undefined,
        address_street:       form.address_street || undefined,
        address_number:       form.address_number || undefined,
        address_neighborhood: form.address_neighborhood || undefined,
        address_complement:   form.address_complement || undefined,
        address_city:         form.address_city || undefined,
        address_state:        form.address_state || undefined,
        responsible_name:     form.responsible_name || undefined,
        responsible_cpf:      form.responsible_cpf ? onlyDigits(form.responsible_cpf) : undefined,
        responsible_phone:    form.responsible_phone || undefined,
        responsible_email:    form.responsible_email || undefined,
        // Política de cobrança padrão (faturas herdam quando criadas).
        default_discount_rate: form.default_discount_rate ? Number(form.default_discount_rate) : undefined,
        default_discount_days: form.default_discount_days ? Number(form.default_discount_days) : undefined,
        default_fine_rate:     form.default_fine_rate     ? Number(form.default_fine_rate)     : undefined,
        default_interest_rate: form.default_interest_rate ? Number(form.default_interest_rate) : undefined,
      };
      const result = editingStudent
        ? await updateStudent(editingStudent.id, payload)
        : await createStudent(payload);
      dispatch('saved', result);
      return true;
    } catch (e: any) {
      error = e?.message ?? 'Erro ao salvar.';
      return false;
    } finally {
      saving = false;
    }
  }
</script>

<div
  class="fixed inset-0 z-40 flex items-center justify-center bg-black/40 px-4"
  on:click|self={() => dispatch('close')}
  role="dialog"
  aria-modal="true"
>
  <div class="w-full max-w-xl overflow-y-auto rounded-2xl bg-white shadow-xl" style="max-height: 90vh">
    <div class="flex items-center justify-between border-b border-gray-100 px-6 py-4">
      <h2 class="text-base font-semibold text-gray-900">
        {editingStudent ? 'Editar aluno' : 'Novo aluno'}
      </h2>
      <button on:click={() => dispatch('close')} class="rounded p-1 text-gray-400 hover:bg-gray-100">
        <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
        </svg>
      </button>
    </div>

    <form on:submit|preventDefault={attemptSave} class="space-y-4 px-6 py-5">

      {#if error}
        <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{error}</div>
      {/if}

      <div>
        <label class="block text-sm font-medium text-gray-700">Nome completo <span class="text-red-500">*</span></label>
        <input bind:value={form.full_name} type="text" required
          class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label class="block text-sm font-medium text-gray-700">E-mail <span class="text-red-500">*</span></label>
          <input bind:value={form.email} type="email" required={!editingStudent}
            class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
          {#if form.email && !isValidEmail(form.email)}
            <p class="mt-1 text-xs text-red-600">E-mail inválido.</p>
          {/if}
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700">Telefone / WhatsApp <span class="text-red-500">*</span></label>
          <input bind:value={form.phone} type="tel" required
            class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
        </div>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label class="block text-sm font-medium text-gray-700">Idioma</label>
          <select bind:value={form.language}
            class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
            <option value="english">Inglês</option>
            <option value="spanish">Espanhol</option>
            <option value="french">Francês</option>
            <option value="german">Alemão</option>
            <option value="italian">Italiano</option>
            <option value="portuguese">Português</option>
            <option value="other">Outro</option>
          </select>
        </div>
        <div>
          <div class="flex items-center justify-between gap-2">
            <label class="block text-sm font-medium text-gray-700">Nível (CEFR)</label>
            <LevelEquivalenceInfo />
          </div>
          <select bind:value={form.level}
            class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
            {#each ['A1','A2','B1','B2','C1','C2'] as lvl}
              <option value={lvl}>{lvl}</option>
            {/each}
          </select>
        </div>
      </div>

      <div>
        <label class="block text-sm font-medium text-gray-700">Tipo de contrato</label>
        <div class="mt-1 flex gap-2">
          {#each [['monthly','Mensalidade'],['package','Pacote'],['single','Avulso']] as [val, lbl]}
            <label class="flex flex-1 cursor-pointer items-center justify-center rounded-lg border py-2 text-sm font-medium transition
                          {form.contract_type === val ? 'border-blue-600 bg-blue-50 text-blue-700' : 'border-gray-200 text-gray-600 hover:border-gray-300'}">
              <input type="radio" bind:group={form.contract_type} value={val} class="sr-only" />
              {lbl}
            </label>
          {/each}
        </div>
      </div>

      {#if form.contract_type === 'monthly'}
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-sm font-medium text-gray-700">Valor mensal (R$)</label>
            <input bind:value={form.monthly_value} type="number" min="0" step="0.01" placeholder="0,00"
              class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700">Dia de cobrança</label>
            <input bind:value={form.billing_day} type="number" min="1" max="28"
              class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
          </div>
        </div>
      {:else if form.contract_type === 'package'}
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-sm font-medium text-gray-700">Valor por aula (R$)</label>
            <input bind:value={form.lesson_value} type="number" min="0" step="0.01" placeholder="0,00"
              class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700">Aulas no pacote</label>
            <input bind:value={form.package_lessons} type="number" min="1"
              class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
          </div>
        </div>
      {:else}
        <div>
          <label class="block text-sm font-medium text-gray-700">Valor por aula (R$)</label>
          <input bind:value={form.lesson_value} type="number" min="0" step="0.01" placeholder="0,00"
            class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
        </div>
      {/if}

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label class="block text-sm font-medium text-gray-700">Data de nascimento</label>
          <input bind:value={form.birth_date} type="date"
            class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700">Horário preferido</label>
          <input bind:value={form.preferred_schedule} type="text" placeholder="ex: Ter/Qui 18h"
            class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
        </div>
      </div>

      <div>
        <label class="block text-sm font-medium text-gray-700">Notas pedagógicas</label>
        <textarea bind:value={form.pedagogical_notes} rows="2" placeholder="Dificuldades, objetivos, observações..."
          class="mt-1 w-full resize-none rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
        ></textarea>
      </div>

      <!-- Política de cobrança padrão.
           Valores aqui são herdados por TODAS as cobranças do aluno
           (a menos que sobrescritos no modal Nova cobrança). Vazio = sem
           desconto/multa. Vai pro Asaas como regra: desconto se pagar antes,
           multa+juros se atrasar. -->
      <div class="rounded-xl border border-gray-200 bg-emerald-50/30 p-4">
        <div class="mb-2 flex items-center gap-2">
          <span class="text-base">💸</span>
          <h3 class="text-sm font-semibold text-gray-800">Política de cobrança padrão</h3>
        </div>
        <p class="mb-3 text-xs text-gray-500">
          Vale pra toda cobrança deste aluno. Pré-preenchido com sugestão
          baseada no <strong>CDC art. 52 §1º</strong> (multa máx. 2%, juros 1%/mês,
          desconto-pontualidade 2%). Alterar é responsabilidade sua.
        </p>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-medium text-gray-600">Desconto antecipado (%)</label>
            <input bind:value={form.default_discount_rate} type="number" min="0" max="100" step="0.5" placeholder="ex: 2"
              class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
          </div>
          <div>
            <label class="block text-xs font-medium text-gray-600">Dias antes do venc.</label>
            <input bind:value={form.default_discount_days} type="number" min="0" max="60" placeholder="0 = no próprio dia"
              class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
          </div>
          <div>
            <label class="block text-xs font-medium text-gray-600">Multa de atraso (%)</label>
            <input bind:value={form.default_fine_rate} type="number" min="0" max="100" step="0.5" placeholder="ex: 5"
              class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
          </div>
          <div>
            <label class="block text-xs font-medium text-gray-600">Juros ao mês (%)</label>
            <input bind:value={form.default_interest_rate} type="number" min="0" max="100" step="0.5" placeholder="ex: 1"
              class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
          </div>
        </div>
      </div>

      <!-- Dados para cobrança / contrato (colapsável) -->
      <div class="rounded-xl border border-gray-200">
        <button type="button"
          on:click={() => billingExpanded = !billingExpanded}
          class="flex w-full items-center justify-between px-4 py-3 text-left">
          <div class="flex items-center gap-2">
            <svg class="h-4 w-4 text-gray-400" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 003-3V8a3 3 0 00-3-3H6a3 3 0 00-3 3v8a3 3 0 003 3z"/>
            </svg>
            <span class="text-sm font-semibold text-gray-700">Dados para cobrança</span>
            <span class="text-xs text-gray-400">(CPF, endereço, responsável)</span>
          </div>
          <svg class="h-4 w-4 text-gray-400 transition-transform {billingExpanded ? 'rotate-180' : ''}"
            fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
          </svg>
        </button>
        {#if billingExpanded}
          <div class="space-y-3 border-t border-gray-100 px-4 py-4">

            <p class="rounded-lg bg-blue-50 px-3 py-2 text-xs text-blue-700">
              Necessário para emitir cobrança PIX/boleto pelo Asaas e para imprimir no contrato.
            </p>

            <div>
              <label class="block text-sm font-medium text-gray-700">CPF do aluno <span class="text-red-500">*</span></label>
              <input bind:value={form.cpf} type="text" inputmode="numeric" maxlength="14" placeholder="000.000.000-00" required={!editingStudent}
                class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
              {#if form.cpf && !isValidCPF(form.cpf)}
                <p class="mt-1 text-xs text-red-600">CPF inválido — confira os dígitos.</p>
              {/if}
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div class="sm:col-span-1">
                <label class="block text-sm font-medium text-gray-700">CEP <span class="text-red-500">*</span></label>
                <div class="relative mt-1">
                  <input bind:value={form.address_zip} on:blur={lookupCep}
                    type="text" inputmode="numeric" maxlength="9" placeholder="00000-000" required={!editingStudent}
                    class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
                  {#if cepLoading}
                    <span class="absolute right-2 top-2 h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-blue-500"></span>
                  {/if}
                </div>
              </div>
              <div class="sm:col-span-2">
                <label class="block text-sm font-medium text-gray-700">Rua <span class="text-red-500">*</span></label>
                <input bind:value={form.address_street} type="text" required={!editingStudent}
                  class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
              </div>
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label class="block text-sm font-medium text-gray-700">Número <span class="text-red-500">*</span></label>
                <input bind:value={form.address_number} type="text" required={!editingStudent}
                  class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
              </div>
              <div class="sm:col-span-2">
                <label class="block text-sm font-medium text-gray-700">Complemento</label>
                <input bind:value={form.address_complement} type="text" placeholder="Apto, bloco..."
                  class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
              </div>
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label class="block text-sm font-medium text-gray-700">Bairro <span class="text-red-500">*</span></label>
                <input bind:value={form.address_neighborhood} type="text" required={!editingStudent}
                  class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
              </div>
              <div>
                <label class="block text-sm font-medium text-gray-700">Cidade <span class="text-red-500">*</span></label>
                <input bind:value={form.address_city} type="text" required={!editingStudent}
                  class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
              </div>
              <div>
                <label class="block text-sm font-medium text-gray-700">UF <span class="text-red-500">*</span></label>
                <!-- on:input força uppercase em tempo real — sem isso, o
                     "uppercase" no class é só visual e o backend recebe "sp".
                     Backend normaliza também (defesa em profundidade). -->
                <input bind:value={form.address_state}
                  on:input={(e) => form.address_state = (e.currentTarget.value || '').toUpperCase().slice(0, 2)}
                  type="text" maxlength="2" placeholder="SP"
                  class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm uppercase focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
              </div>
            </div>

            <!-- Responsável financeiro (menor de idade ou 3o pagante) -->
            <div class="rounded-lg bg-gray-50 p-3">
              <p class="mb-2 text-xs font-semibold uppercase tracking-wider text-gray-500">
                Responsável financeiro (opcional)
              </p>
              <p class="mb-3 text-xs text-gray-400">
                Use quando outra pessoa paga pelo aluno (menor de idade, pais, etc.).
              </p>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label class="block text-xs font-medium text-gray-600">Nome do responsável</label>
                  <input bind:value={form.responsible_name} type="text"
                    class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-600">CPF/CNPJ do responsável</label>
                  <input bind:value={form.responsible_cpf} type="text" inputmode="numeric" maxlength="18" placeholder="000.000.000-00"
                    class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-600">Telefone do responsável</label>
                  <input bind:value={form.responsible_phone} type="tel"
                    class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-600">E-mail do responsável</label>
                  <input bind:value={form.responsible_email} type="email"
                    class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
                </div>
              </div>
            </div>

          </div>
        {/if}
      </div>

      <div class="flex justify-end gap-3 pt-2">
        <button type="button" on:click={() => dispatch('close')}
          class="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-600 transition hover:bg-gray-50">
          Cancelar
        </button>
        <button type="submit" disabled={saving || !canSave}
          title={!canSave
            ? (editingStudent
                ? 'Preencha nome e telefone'
                : 'Preencha nome, telefone, CPF, e-mail e endereço completo')
            : ''}
          class="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white
                 transition hover:bg-blue-700 disabled:opacity-60 disabled:cursor-not-allowed">
          {#if saving}
            <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
          {/if}
          {editingStudent ? 'Salvar alterações' : 'Cadastrar aluno'}
        </button>
      </div>

    </form>
  </div>
</div>

{#if showIncompleteWarning}
  <!-- Confirmação ao salvar edição com dados de cobrança incompletos.
       Evita travar o owner em fricção (caso real Bazarof: alunos legados sem
       CPF/endereço completos quebravam o save porque canSave bloqueava o botão). -->
  <div class="fixed inset-0 z-[60] flex items-end justify-center bg-black/40 sm:items-center sm:p-4">
    <div class="flex w-full flex-col overflow-hidden bg-white shadow-2xl
                sm:max-w-md sm:rounded-2xl">
      <div class="flex items-start gap-3 border-b border-gray-100 px-6 py-4">
        <div class="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-full bg-amber-100">
          <svg class="h-5 w-5 text-amber-700" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v2m0 4h.01M10.29 3.86l-8.18 14.18A2 2 0 003.84 21h16.32a2 2 0 001.73-2.96L13.71 3.86a2 2 0 00-3.42 0z"/>
          </svg>
        </div>
        <div class="flex-1">
          <h3 class="text-base font-semibold text-gray-900">Salvar com dados incompletos?</h3>
          <p class="mt-0.5 text-sm text-gray-500">As alterações serão salvas, mas a cobrança no Asaas pode falhar até esses campos serem preenchidos.</p>
        </div>
      </div>
      <div class="space-y-3 px-6 py-4">
        <div class="rounded-lg bg-amber-50 px-3 py-2.5 ring-1 ring-amber-100">
          <p class="text-xs font-semibold text-amber-900">Campos faltando ou inválidos:</p>
          <ul class="mt-1 space-y-0.5 text-xs text-amber-800">
            {#each missingFieldLabels as label}
              <li>• {label}</li>
            {/each}
          </ul>
        </div>
      </div>
      <div class="flex flex-shrink-0 justify-end gap-2 border-t border-gray-100 px-6 py-4">
        <button type="button" on:click={() => showIncompleteWarning = false}
          class="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-600 transition hover:bg-gray-50">
          Voltar e completar
        </button>
        <button type="button" on:click={confirmSaveIncomplete} disabled={saving}
          class="flex items-center gap-2 rounded-lg bg-amber-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-amber-700 disabled:opacity-60">
          Salvar mesmo assim
        </button>
      </div>
    </div>
  </div>
{/if}
