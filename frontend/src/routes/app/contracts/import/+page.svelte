<script lang="ts">
  import { goto } from '$app/navigation';
  import { onMount } from 'svelte';
  import { ApiError } from '$lib/api/client';
  import {
    extractContractMetadata, importContract,
    type ImportContractExtraction,
  } from '$lib/api/contracts';
  import { listStudents, type StudentList } from '$lib/api/students';

  // Wizard de 3 passos:
  // 1) Upload do PDF.
  // 2) IA analisa + usuário revisa metadados.
  // 3) Submit final → cria o contrato → redirect.
  type Step = 'upload' | 'review' | 'submitting';
  let step: Step = 'upload';

  let file: File | null = null;
  let analyzing = false;
  let extracted: ImportContractExtraction = {};
  // Marca quais campos vieram da IA pra destacar em amarelo no formulário.
  let aiFields = new Set<keyof ImportContractExtraction>();
  let aiSkipped = false;     // true se /extract retornou {} (sem IA disponível)
  let error = '';

  // Form do passo 2 — pré-preenchido pela IA quando disponível.
  let form = {
    student_id: '',
    title: '',
    contract_type: 'monthly',
    valid_from: '',
    valid_until: '',
    signed_at: '',
    external_contractor_name: '',
    external_contractee_name: '',
    external_total_value: '',
    notes: '',
  };

  let students: StudentList[] = [];
  let loadingStudents = true;

  onMount(async () => {
    try {
      const page = await listStudents({ status: 'active', limit: 200 });
      students = page.items;
    } catch { /* não bloqueia, usuário verá lista vazia */ }
    finally { loadingStudents = false; }
  });

  const MAX_BYTES = 10 * 1024 * 1024;

  function onFilePicked(e: Event) {
    const input = e.target as HTMLInputElement;
    const picked = input.files?.[0] ?? null;
    error = '';
    if (!picked) return;
    if (picked.type !== 'application/pdf') {
      error = 'Apenas PDF é aceito.';
      input.value = '';
      return;
    }
    if (picked.size > MAX_BYTES) {
      error = 'Arquivo maior que 10 MB.';
      input.value = '';
      return;
    }
    file = picked;
  }

  async function advanceToReview() {
    if (!file) return;
    error = '';
    analyzing = true;
    try {
      extracted = await extractContractMetadata(file);
      aiFields = new Set(Object.keys(extracted) as (keyof ImportContractExtraction)[]);
      aiSkipped = aiFields.size === 0;
      // Pre-preenche o formulário só onde a IA achou algo (não pisa em
      // campos que o usuário possa já ter editado em um retry).
      if (extracted.title) form.title = extracted.title;
      if (extracted.external_contractor_name) form.external_contractor_name = extracted.external_contractor_name;
      if (extracted.external_contractee_name) form.external_contractee_name = extracted.external_contractee_name;
      if (extracted.valid_from) form.valid_from = extracted.valid_from;
      if (extracted.valid_until) form.valid_until = extracted.valid_until;
      if (extracted.signed_at) form.signed_at = extracted.signed_at;
      if (extracted.external_total_value != null) form.external_total_value = String(extracted.external_total_value);
      step = 'review';
    } catch (err) {
      // Falha na extração não impede o usuário — vai direto pro modo manual.
      aiFields = new Set();
      aiSkipped = true;
      step = 'review';
    } finally {
      analyzing = false;
    }
  }

  function backToUpload() {
    step = 'upload';
    extracted = {};
    aiFields.clear();
    aiSkipped = false;
  }

  function aiClass(field: keyof ImportContractExtraction): string {
    return aiFields.has(field) ? 'border-amber-300 bg-amber-50' : 'border-gray-300 bg-white';
  }

  async function handleSubmit() {
    if (!file) { error = 'Arquivo não encontrado. Volte e selecione novamente.'; return; }
    if (!form.student_id) { error = 'Selecione o aluno vinculado a este contrato.'; return; }
    if (!form.title.trim()) { error = 'Informe um título.'; return; }
    if (!form.valid_from) { error = 'Informe a data de início da vigência.'; return; }
    error = '';
    step = 'submitting';
    try {
      const created = await importContract(file, {
        student_id: Number(form.student_id),
        title: form.title.trim(),
        contract_type: form.contract_type,
        valid_from: form.valid_from,
        valid_until: form.valid_until || null,
        signed_at: form.signed_at || null,
        external_contractor_name: form.external_contractor_name || null,
        external_contractee_name: form.external_contractee_name || null,
        external_total_value: form.external_total_value ? Number(form.external_total_value) : null,
        notes: form.notes || null,
      });
      goto(`/app/contracts/${created.id}`);
    } catch (err) {
      step = 'review';
      error = err instanceof ApiError ? err.message : 'Erro ao importar contrato.';
    }
  }
</script>

<svelte:head><title>Importar contrato — Bazarof</title></svelte:head>

<div class="mx-auto max-w-3xl space-y-6">

  <div>
    <a href="/app/contracts" class="text-sm text-gray-500 hover:underline">‹ Voltar para Contratos</a>
    <h1 class="mt-2 text-2xl font-bold text-gray-900">Importar contrato</h1>
    <p class="mt-1 text-sm text-gray-500">
      Envie um PDF de contrato já assinado fora da plataforma para acompanhar
      vigência, alertas de vencimento e renovação aqui dentro.
    </p>
  </div>

  <!-- Passos -->
  <ol class="flex items-center gap-3 text-xs font-medium uppercase tracking-wide text-gray-400">
    <li class={step === 'upload' ? 'text-blue-700' : ''}>1. Arquivo</li>
    <li class="text-gray-300">›</li>
    <li class={step === 'review' || step === 'submitting' ? 'text-blue-700' : ''}>2. Revisar dados</li>
    <li class="text-gray-300">›</li>
    <li class={step === 'submitting' ? 'text-blue-700' : ''}>3. Salvar</li>
  </ol>

  {#if error}
    <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-700 ring-1 ring-red-200">{error}</div>
  {/if}

  {#if step === 'upload'}
    <div class="rounded-2xl border border-dashed border-gray-300 bg-white p-8 text-center">
      <input id="file-pdf" type="file" accept="application/pdf" class="hidden" on:change={onFilePicked} />
      <label for="file-pdf" class="cursor-pointer">
        <svg class="mx-auto h-10 w-10 text-gray-300" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M9 13l3 3m0 0l3-3m-3 3V8m0 13a9 9 0 110-18 9 9 0 010 18z"/>
        </svg>
        <p class="mt-3 text-sm font-medium text-gray-700">
          {file ? file.name : 'Clique para selecionar o PDF do contrato'}
        </p>
        <p class="mt-1 text-xs text-gray-400">PDF · máx 10 MB</p>
      </label>
    </div>

    <div class="flex justify-end gap-2">
      <a href="/app/contracts" class="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 transition">Cancelar</a>
      <button type="button" on:click={advanceToReview} disabled={!file || analyzing}
        class="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-blue-700 disabled:opacity-60">
        {analyzing ? 'Analisando documento…' : 'Próximo'}
      </button>
    </div>
  {/if}

  {#if step === 'review' || step === 'submitting'}
    <div class="rounded-2xl bg-white p-6 ring-1 ring-gray-200 space-y-4">

      {#if aiSkipped}
        <p class="rounded-lg bg-gray-50 px-3 py-2 text-xs text-gray-500">
          Análise automática indisponível — preencha os campos manualmente.
        </p>
      {:else}
        <p class="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800 ring-1 ring-amber-200">
          Os campos destacados foram preenchidos pela IA — revise antes de salvar.
        </p>
      {/if}

      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">Aluno vinculado *</label>
        <select bind:value={form.student_id} disabled={loadingStudents}
          class="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
          <option value="">Selecione um aluno…</option>
          {#each students as s}
            <option value={s.id}>{s.full_name}</option>
          {/each}
        </select>
      </div>

      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">Título do contrato *</label>
        <input type="text" bind:value={form.title} required maxlength="200"
          class="w-full rounded-lg border px-3 py-2 text-sm focus:border-blue-500 focus:outline-none {aiClass('title')}" />
      </div>

      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Contratante</label>
          <input type="text" bind:value={form.external_contractor_name}
            class="w-full rounded-lg border px-3 py-2 text-sm focus:border-blue-500 focus:outline-none {aiClass('external_contractor_name')}" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Contratado</label>
          <input type="text" bind:value={form.external_contractee_name}
            class="w-full rounded-lg border px-3 py-2 text-sm focus:border-blue-500 focus:outline-none {aiClass('external_contractee_name')}" />
        </div>
      </div>

      <div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Início da vigência *</label>
          <input type="date" bind:value={form.valid_from} required
            class="w-full rounded-lg border px-3 py-2 text-sm focus:border-blue-500 focus:outline-none {aiClass('valid_from')}" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Fim da vigência</label>
          <input type="date" bind:value={form.valid_until}
            class="w-full rounded-lg border px-3 py-2 text-sm focus:border-blue-500 focus:outline-none {aiClass('valid_until')}" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Data de assinatura</label>
          <input type="date" bind:value={form.signed_at}
            class="w-full rounded-lg border px-3 py-2 text-sm focus:border-blue-500 focus:outline-none {aiClass('signed_at')}" />
        </div>
      </div>

      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Tipo</label>
          <select bind:value={form.contract_type}
            class="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
            <option value="monthly">Mensalidade</option>
            <option value="package">Pacote</option>
            <option value="single">Avulso</option>
          </select>
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Valor (R$)</label>
          <input type="number" step="0.01" min="0" bind:value={form.external_total_value} placeholder="0,00"
            class="w-full rounded-lg border px-3 py-2 text-sm focus:border-blue-500 focus:outline-none {aiClass('external_total_value')}" />
        </div>
      </div>

      <div>
        <label class="mb-1 block text-xs font-semibold text-gray-600">Observações</label>
        <textarea bind:value={form.notes} rows="3" maxlength="1000"
          class="w-full resize-none rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"></textarea>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2 pt-2">
        <button type="button" on:click={backToUpload}
          class="rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 transition">
          ‹ Trocar arquivo
        </button>
        <button type="button" on:click={handleSubmit} disabled={step === 'submitting'}
          class="rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white transition hover:bg-blue-700 disabled:opacity-60">
          {step === 'submitting' ? 'Salvando…' : 'Importar contrato'}
        </button>
      </div>
    </div>
  {/if}

</div>
