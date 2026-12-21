<script lang="ts">
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { api, ApiError, fieldErrors } from '$lib/api/client';
  import { isBillingValid } from '$lib/util/student-billing';
  import { isValidCPF, isValidEmail } from '$lib/util/validators';
  import EmailSuggestion from '$lib/components/shared/EmailSuggestion.svelte';

  // ---------------------------------------------------------------------------
  // Tipos
  // ---------------------------------------------------------------------------

  interface SignupInfo {
    school_name: string;
    logo_url: string | null;
    tagline: string | null;
    languages: string[];
  }

  type Step = 'loading' | 'invalid' | 'form' | 'success' | 'disabled';
  type FormStep = 1 | 2;

  const LANGUAGE_OPTIONS = [
    { value: 'english',    label: 'Inglês' },
    { value: 'spanish',   label: 'Espanhol' },
    { value: 'french',    label: 'Francês' },
    { value: 'german',    label: 'Alemão' },
    { value: 'italian',   label: 'Italiano' },
    { value: 'portuguese',label: 'Português' },
    { value: 'other',     label: 'Outro' },
  ];

  const LEVEL_OPTIONS = [
    { value: 'A1', label: 'A1 — Iniciante' },
    { value: 'A2', label: 'A2 — Básico' },
    { value: 'B1', label: 'B1 — Intermediário' },
    { value: 'B2', label: 'B2 — Intermediário avançado' },
    { value: 'C1', label: 'C1 — Avançado' },
    { value: 'C2', label: 'C2 — Fluente' },
  ];

  // ---------------------------------------------------------------------------
  // Estado
  // ---------------------------------------------------------------------------

  let step: Step = 'loading';
  let formStep: FormStep = 1;
  let token = '';
  let info: SignupInfo | null = null;
  let errorMsg = '';
  let submitting = false;
  // Erro do backend no e-mail (descartável / domínio inexistente), mostrado no campo.
  let emailError = '';

  // Campos do formulário
  let fullName = '';
  let email = '';
  let phone = '';
  let birthDate = '';
  let cpf = '';
  // Endereço — necessário pra Asaas emitir boleto/PIX. Tudo obrigatório
  // exceto complemento. ViaCEP auto-completa rua/bairro/cidade/UF.
  let addressZip = '';
  let addressStreet = '';
  let addressNumber = '';
  let addressNeighborhood = '';
  let addressComplement = '';
  let addressCity = '';
  let addressState = '';
  let cepLoading = false;

  let language = 'english';
  let level = 'A1';
  let message = '';

  const today = new Date().toISOString().split('T')[0];

  // ---------------------------------------------------------------------------
  // Carregamento inicial
  // ---------------------------------------------------------------------------

  onMount(async () => {
    token = $page.url.searchParams.get('t') ?? '';
    if (!token) {
      step = 'invalid';
      return;
    }

    try {
      info = await api.get<SignupInfo>(`/api/v1/public/signup/${token}`);
      step = 'form';
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        step = 'disabled';
      } else {
        step = 'invalid';
      }
    }
  });

  // ---------------------------------------------------------------------------
  // Auto-completação de endereço via ViaCEP — quando CEP atinge 8 dígitos.
  // Falha silenciosa: se ViaCEP não responde, aluno preenche manualmente.
  // ---------------------------------------------------------------------------

  async function lookupCep() {
    const digits = addressZip.replace(/\D/g, '');
    if (digits.length !== 8) return;
    cepLoading = true;
    try {
      const res = await fetch(`https://viacep.com.br/ws/${digits}/json/`);
      if (!res.ok) return;
      const data = await res.json();
      if (data.erro) return;
      if (!addressStreet && data.logradouro) addressStreet = data.logradouro;
      if (!addressNeighborhood && data.bairro) addressNeighborhood = data.bairro;
      if (!addressCity && data.localidade) addressCity = data.localidade;
      if (!addressState && data.uf) addressState = data.uf;
    } catch { /* silent */ } finally {
      cepLoading = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Navegação entre etapas do form
  // ---------------------------------------------------------------------------

  let step1Error = '';

  // Validação dos campos exigidos pra cobrança Asaas (mesma regra usada
  // no painel do professor). Aluno não consegue avançar sem isso porque
  // o Asaas rejeita customer sem CPF/email/endereço.
  $: step1Valid = fullName.trim().length >= 2
              && phone.replace(/\D/g, '').length >= 8
              && isBillingValid({
                email,
                cpf,
                address_zip: addressZip,
                address_street: addressStreet,
                address_number: addressNumber,
                address_neighborhood: addressNeighborhood,
                address_city: addressCity,
                address_state: addressState,
              });

  function goToStep2() {
    step1Error = '';
    if (!step1Valid) {
      step1Error = 'Preencha todos os campos obrigatórios (incluindo CPF, e-mail e endereço completo).';
      return;
    }
    formStep = 2;
  }

  // ---------------------------------------------------------------------------
  // Submit
  // ---------------------------------------------------------------------------

  async function handleSubmit(e: SubmitEvent) {
    e.preventDefault();
    errorMsg = '';
    submitting = true;
    try {
      await api.post(`/api/v1/public/signup/${token}`, {
        full_name: fullName.trim(),
        email: email.trim(),
        phone: phone.trim(),
        birth_date: birthDate || null,
        cpf: cpf.replace(/\D/g, ''),
        address_zip: addressZip.replace(/\D/g, ''),
        address_street: addressStreet.trim(),
        address_number: addressNumber.trim(),
        address_neighborhood: addressNeighborhood.trim(),
        address_complement: addressComplement.trim() || null,
        address_city: addressCity.trim(),
        address_state: addressState.trim().toUpperCase(),
        language,
        level,
        message: message.trim() || null,
      });
      step = 'success';
    } catch (err) {
      emailError = err instanceof ApiError ? (fieldErrors(err.detail).email ?? '') : '';
      if (emailError) {
        // O e-mail fica na etapa 1: volta pra lá e mostra o erro no campo.
        formStep = 1;
        step1Error = 'Confira o e-mail informado.';
        return;
      }
      errorMsg = err instanceof ApiError ? err.message : 'Erro inesperado. Tente novamente.';
    } finally {
      submitting = false;
    }
  }
</script>

<svelte:head>
  <title>{info?.school_name ?? 'Cadastro'} — Formulário de Interesse</title>
</svelte:head>

<div class="min-h-screen bg-gradient-to-br from-slate-50 to-blue-50 flex flex-col items-center justify-center px-4 py-12">

  <!-- ── CARREGANDO ─────────────────────────────────────────────────────────── -->
  {#if step === 'loading'}
    <div class="flex items-center gap-3 text-gray-500">
      <span class="h-5 w-5 animate-spin rounded-full border-2 border-gray-300 border-t-blue-600"></span>
      Carregando...
    </div>

  <!-- ── LINK INVÁLIDO ──────────────────────────────────────────────────────── -->
  {:else if step === 'invalid'}
    <div class="max-w-sm text-center">
      <div class="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-red-100">
        <svg class="h-8 w-8 text-red-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
        </svg>
      </div>
      <h1 class="text-xl font-bold text-gray-900">Link inválido</h1>
      <p class="mt-2 text-sm text-gray-500">Este link de cadastro não existe ou foi desativado. Solicite um novo link ao seu professor.</p>
    </div>

  <!-- ── CADASTRO DESATIVADO ────────────────────────────────────────────────── -->
  {:else if step === 'disabled'}
    <div class="max-w-sm text-center">
      <div class="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-orange-100">
        <svg class="h-8 w-8 text-orange-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v2m0 4h.01M12 3a9 9 0 100 18A9 9 0 0012 3z"/>
        </svg>
      </div>
      <h1 class="text-xl font-bold text-gray-900">Cadastro pausado</h1>
      <p class="mt-2 text-sm text-gray-500">O cadastro de novos alunos está temporariamente desativado. Entre em contato com seu professor.</p>
    </div>

  <!-- ── SUCESSO ────────────────────────────────────────────────────────────── -->
  {:else if step === 'success'}
    <div class="max-w-sm text-center">
      <div class="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-emerald-100">
        <svg class="h-8 w-8 text-emerald-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
        </svg>
      </div>
      <h1 class="text-xl font-bold text-gray-900">Cadastro realizado!</h1>
      <p class="mt-2 text-sm text-gray-500">
        Recebemos suas informações. <strong>{info?.school_name}</strong> entrará em contato em breve para dar continuidade à sua matrícula.
      </p>
      <p class="mt-4 text-xs text-gray-400">Você pode fechar esta página.</p>
    </div>

  <!-- ── FORMULÁRIO ─────────────────────────────────────────────────────────── -->
  {:else if step === 'form' && info}
    <div class="w-full max-w-md">

      <!-- Cabeçalho da escola -->
      <div class="mb-8 text-center">
        {#if info.logo_url}
          <img src={info.logo_url} alt={info.school_name} class="mx-auto mb-3 h-14 w-auto object-contain"/>
        {:else}
          <div class="mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-2xl text-white text-xl font-bold"
               style="background-color: #1e3a5f;">
            {info.school_name.charAt(0).toUpperCase()}
          </div>
        {/if}
        <h1 class="text-2xl font-bold text-gray-900">{info.school_name}</h1>
        {#if info.tagline}
          <p class="mt-1 text-sm text-gray-500">{info.tagline}</p>
        {/if}
        <p class="mt-3 text-sm text-gray-600">
          Preencha o formulário abaixo para manifestar seu interesse. Entraremos em contato em breve!
        </p>
      </div>

      <!-- Indicador de etapas -->
      <div class="mb-6 flex items-center gap-2">
        <div class="flex-1 h-1.5 rounded-full {formStep >= 1 ? 'bg-blue-600' : 'bg-gray-200'}"></div>
        <div class="flex-1 h-1.5 rounded-full {formStep >= 2 ? 'bg-blue-600' : 'bg-gray-200'}"></div>
      </div>

      <div class="rounded-2xl bg-white p-8 shadow-sm ring-1 ring-gray-200/80">

        {#if errorMsg}
          <div class="mb-5 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">
            {errorMsg}
          </div>
        {/if}

        <!-- ── Etapa 1: Dados pessoais ── -->
        {#if formStep === 1}
          <div class="space-y-4">
            <h2 class="text-base font-semibold text-gray-900">Seus dados</h2>
            <p class="text-xs text-gray-500">
              Pra emitir suas mensalidades, precisamos do CPF, e-mail e endereço completo. É seguro: usamos só pra
              gerar boletos/PIX em nome da escola.
            </p>

            {#if step1Error}
              <div class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{step1Error}</div>
            {/if}

            <div>
              <label for="name" class="block text-sm font-medium text-gray-700">Nome completo *</label>
              <input id="name" type="text" bind:value={fullName}
                placeholder="Seu nome completo" class="inp" autocomplete="name" required />
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label for="phone" class="block text-sm font-medium text-gray-700">WhatsApp *</label>
                <input id="phone" type="tel" bind:value={phone}
                  placeholder="(11) 99999-9999" class="inp" autocomplete="tel" required />
              </div>
              <div>
                <label for="cpf" class="block text-sm font-medium text-gray-700">CPF *</label>
                <input id="cpf" type="text" inputmode="numeric" maxlength="14"
                  bind:value={cpf} placeholder="000.000.000-00" class="inp" required />
                {#if cpf && !isValidCPF(cpf)}
                  <p class="mt-1 text-xs text-red-600">CPF inválido — confira os dígitos.</p>
                {/if}
              </div>
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label for="email" class="block text-sm font-medium text-gray-700">E-mail *</label>
                <input id="email" type="email" bind:value={email}
                  on:input={() => { emailError = ''; }}
                  placeholder="seu@email.com" class="inp" autocomplete="email" required />
                {#if email && !isValidEmail(email)}
                  <p class="mt-1 text-xs text-red-600">E-mail inválido.</p>
                {:else if emailError}
                  <p class="mt-1 text-xs text-red-600">{emailError}</p>
                {/if}
                <EmailSuggestion value={email} on:apply={(e) => { email = e.detail; emailError = ''; }} />
              </div>
              <div>
                <label for="birth" class="block text-sm font-medium text-gray-700">
                  Data de nascimento
                  <span class="ml-1 font-normal text-gray-400">(opcional)</span>
                </label>
                <input id="birth" type="date" bind:value={birthDate} max={today} class="inp" />
              </div>
            </div>

            <!-- Endereço (CEP + ViaCEP) -->
            <div class="border-t border-gray-100 pt-4">
              <h3 class="text-sm font-semibold text-gray-700 mb-3">Endereço *</h3>
              <div class="grid grid-cols-3 gap-3">
                <div class="col-span-1">
                  <label class="block text-xs font-medium text-gray-600">CEP *</label>
                  <div class="relative mt-1">
                    <input bind:value={addressZip} on:blur={lookupCep}
                      type="text" inputmode="numeric" maxlength="9" placeholder="00000-000" required class="inp" />
                    {#if cepLoading}
                      <span class="absolute right-2 top-3 h-4 w-4 animate-spin rounded-full border-2 border-gray-300 border-t-blue-500"></span>
                    {/if}
                  </div>
                </div>
                <div class="col-span-2">
                  <label class="block text-xs font-medium text-gray-600">Rua *</label>
                  <input bind:value={addressStreet} type="text" required class="inp" />
                </div>
              </div>
              <div class="grid grid-cols-3 gap-3 mt-2">
                <div class="col-span-1">
                  <label class="block text-xs font-medium text-gray-600">Número *</label>
                  <input bind:value={addressNumber} type="text" required class="inp" />
                </div>
                <div class="col-span-2">
                  <label class="block text-xs font-medium text-gray-600">Complemento</label>
                  <input bind:value={addressComplement} type="text" placeholder="Apto, bloco..." class="inp" />
                </div>
              </div>
              <div class="grid grid-cols-3 gap-3 mt-2">
                <div>
                  <label class="block text-xs font-medium text-gray-600">Bairro *</label>
                  <input bind:value={addressNeighborhood} type="text" required class="inp" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-600">Cidade *</label>
                  <input bind:value={addressCity} type="text" required class="inp" />
                </div>
                <div>
                  <label class="block text-xs font-medium text-gray-600">UF *</label>
                  <input bind:value={addressState}
                    on:input={(e) => addressState = (e.currentTarget.value || '').toUpperCase().slice(0, 2)}
                    type="text" maxlength="2" placeholder="SP" required class="inp uppercase" />
                </div>
              </div>
            </div>

            <button
              type="button"
              on:click={goToStep2}
              disabled={!step1Valid}
              class="btn-primary w-full disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Continuar →
            </button>
          </div>

        <!-- ── Etapa 2: Interesse ── -->
        {:else}
          <form on:submit={handleSubmit} class="space-y-4">
            <div class="flex items-center gap-2 mb-2">
              <button type="button" on:click={() => formStep = 1}
                class="text-gray-400 hover:text-gray-600 transition">
                <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/>
                </svg>
              </button>
              <h2 class="text-base font-semibold text-gray-900">Seu interesse</h2>
            </div>

            <div>
              <label for="language" class="block text-sm font-medium text-gray-700">Idioma de interesse *</label>
              <select id="language" bind:value={language} class="inp">
                {#each LANGUAGE_OPTIONS as opt}
                  <option value={opt.value}>{opt.label}</option>
                {/each}
              </select>
            </div>

            <div>
              <label for="level" class="block text-sm font-medium text-gray-700">Nível atual aproximado</label>
              <select id="level" bind:value={level} class="inp">
                {#each LEVEL_OPTIONS as opt}
                  <option value={opt.value}>{opt.label}</option>
                {/each}
              </select>
            </div>

            <div>
              <label for="msg" class="block text-sm font-medium text-gray-700">
                Mensagem
                <span class="ml-1 font-normal text-gray-400">(opcional)</span>
              </label>
              <textarea
                id="msg"
                bind:value={message}
                rows="3"
                placeholder="Conte um pouco sobre seus objetivos com o idioma..."
                class="inp resize-none"
              ></textarea>
            </div>

            <button
              type="submit"
              disabled={submitting}
              class="btn-primary w-full disabled:opacity-60 disabled:cursor-not-allowed"
            >
              {#if submitting}
                <span class="inline-flex items-center gap-2">
                  <span class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
                  Enviando...
                </span>
              {:else}
                Enviar cadastro
              {/if}
            </button>
          </form>
        {/if}

      </div>

      <p class="mt-6 text-center text-xs text-gray-400">
        Seus dados são usados apenas para contato e matrícula. Não compartilhamos com terceiros.
      </p>
    </div>
  {/if}

</div>

<style>
  .inp {
    margin-top: 0.375rem;
    display: block;
    width: 100%;
    border-radius: 0.5rem;
    border: 1px solid #d1d5db;
    padding: 0.625rem 0.75rem;
    font-size: 0.875rem;
    color: #111827;
    background: white;
    transition: border-color 0.15s, box-shadow 0.15s;
  }
  .inp:focus {
    outline: none;
    border-color: #1e3a5f;
    box-shadow: 0 0 0 2px rgba(30, 58, 95, 0.2);
  }
  select.inp {
    appearance: auto;
  }
  .btn-primary {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 0.625rem 1.25rem;
    border-radius: 0.5rem;
    font-size: 0.875rem;
    font-weight: 600;
    color: white;
    background-color: #1e3a5f;
    transition: background-color 0.15s;
  }
  .btn-primary:hover:not(:disabled) {
    background-color: #25497a;
  }
</style>
