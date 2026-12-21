<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { page } from '$app/stores';
  import { currentUser } from '$lib/stores/auth';
  import { createContract } from '$lib/api/contracts';
  import { listStudents, CONTRACT_LABELS, type StudentList } from '$lib/api/students';
  import { listModalities, type ContractModalityRead } from '$lib/api/contract-modalities';
  import { ApiError } from '$lib/api/client';

  // ---------------------------------------------------------------------------
  // Estado
  // ---------------------------------------------------------------------------

  let students: StudentList[] = [];
  let loadingStudents = true;
  let modalities: ContractModalityRead[] = [];

  // ── Aluno ──
  let studentId = '';

  // ── Template do contrato ──
  let serviceDescription = 'Inglês';
  let modality = '';
  let sessionDuration = 60;
  let formatOnline = true;

  // ── Detalhes da aula (Horário Reservado / Anexo I) ──
  let teacherName = '';
  let classPlatform = '';
  let classWeekday = '';
  let classTime = '';

  // ── Vigência ──
  let validFrom = new Date().toISOString().slice(0, 10);
  let validUntil = '';
  let renewalAlertDays = 30;

  // ── Financeiro ──
  let punctualityDiscount: string = '';   // '' = não aplicável
  let interestRate: string = '';
  let fineRate: string = '';

  // ── Rescisão ──
  let cancellationFee = 30;
  let noticeDays = 30;

  // ── Foro e extras ──
  let jurisdictionCity = '';
  let notes = '';

  let submitting = false;
  let error = '';

  $: selectedStudent = students.find(s => s.id === Number(studentId)) ?? null;

  // ---------------------------------------------------------------------------
  // Carregamento
  // ---------------------------------------------------------------------------

  onMount(async () => {
    if ($currentUser?.role !== 'OWNER' && $currentUser?.role !== 'ADMIN') {
      goto('/app/contracts');
      return;
    }
    try {
      const [stRes, modRes] = await Promise.all([
        listStudents({ status: 'active', limit: 200 }),
        listModalities(),
      ]);
      students = stRes.items;
      modalities = modRes;
      const active = modalities.filter(m => m.is_active);
      if (active.length > 0) modality = active[0].label;
      const preselect = $page.url.searchParams.get('student_id');
      if (preselect && /^\d+$/.test(preselect)) studentId = preselect;
    } catch {
      error = 'Erro ao carregar dados.';
    } finally {
      loadingStudents = false;
    }
  });

  // ---------------------------------------------------------------------------
  // Submit
  // ---------------------------------------------------------------------------

  async function handleSubmit(e: SubmitEvent) {
    e.preventDefault();
    if (!studentId) { error = 'Selecione um aluno.'; return; }
    if (!modality)  { error = 'Selecione a modalidade.'; return; }
    error = '';
    submitting = true;
    try {
      const contract = await createContract({
        student_id: Number(studentId),
        service_description: serviceDescription.trim() || 'Inglês',
        modality: modality || undefined,
        session_duration_minutes: sessionDuration,
        format_online: formatOnline,
        teacher_name: teacherName.trim() || null,
        class_platform: classPlatform.trim() || null,
        class_weekday: classWeekday.trim() || null,
        class_time: classTime.trim() || null,
        valid_from: validFrom,
        valid_until: validUntil || null,
        punctuality_discount_percent: punctualityDiscount ? Number(punctualityDiscount) : null,
        interest_rate: interestRate ? Number(interestRate) : null,
        fine_rate: fineRate ? Number(fineRate) : null,
        cancellation_fee_percent: cancellationFee,
        notice_days: noticeDays,
        renewal_alert_days: renewalAlertDays,
        jurisdiction_city: jurisdictionCity.trim() || null,
        notes: notes.trim() || null,
      });
      goto(`/app/contracts/${contract.id}`);
    } catch (err) {
      error = err instanceof ApiError ? err.message : 'Erro ao criar contrato.';
    } finally {
      submitting = false;
    }
  }

  function fmtCurrency(v: number | null): string {
    if (v === null) return '—';
    return v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  }
</script>

<svelte:head>
  <title>Novo Contrato — Bazarof</title>
</svelte:head>

<div class="mx-auto max-w-2xl space-y-6">

  <!-- Cabeçalho -->
  <div class="flex items-center gap-3">
    <a href="/app/contracts" class="text-gray-400 hover:text-gray-600 transition">
      <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/>
      </svg>
    </a>
    <div>
      <h1 class="text-2xl font-bold text-gray-900">Novo Contrato</h1>
      <p class="mt-0.5 text-sm text-gray-500">O PDF seguirá o modelo completo de prestação de serviços educacionais (27 cláusulas + Anexo I)</p>
    </div>
  </div>

  {#if error}
    <div class="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">{error}</div>
  {/if}

  <form on:submit={handleSubmit} class="space-y-5">

    <!-- ── 1. Aluno ── -->
    <div class="card">
      <h2 class="card-title">1. Contratante (Aluno)</h2>

      <div>
        <label for="student" class="field-label">Selecionar aluno *</label>
        {#if loadingStudents}
          <div class="mt-1.5 h-10 animate-pulse rounded-lg bg-gray-100"></div>
        {:else}
          <select id="student" bind:value={studentId} required class="field-input">
            <option value="">— escolha um aluno ativo —</option>
            {#each students as s (s.id)}
              <option value={String(s.id)}>{s.full_name}</option>
            {/each}
          </select>
        {/if}
      </div>

      {#if selectedStudent}
        <div class="mt-3 rounded-xl bg-gray-50 px-4 py-3 text-sm grid grid-cols-2 gap-y-1.5">
          <div>
            <span class="text-gray-400">Modalidade contratual</span><br/>
            <span class="font-medium">{CONTRACT_LABELS[selectedStudent.contract_type]}</span>
          </div>
          {#if selectedStudent.monthly_value}
            <div>
              <span class="text-gray-400">Mensalidade</span><br/>
              <span class="font-medium">{fmtCurrency(selectedStudent.monthly_value)}</span>
            </div>
          {/if}
          {#if selectedStudent.email}
            <div class="col-span-2">
              <span class="text-gray-400">E-mail</span><br/>
              <span class="font-medium">{selectedStudent.email}</span>
            </div>
          {/if}
        </div>
      {/if}
    </div>

    <!-- ── 2. Serviço e modalidade ── -->
    <div class="card">
      <h2 class="card-title">2. Objeto e Modalidade</h2>

      <div>
        <label for="service" class="field-label">Descrição do serviço *</label>
        <input
          id="service"
          type="text"
          bind:value={serviceDescription}
          required
          placeholder="ex: Inglês e Espanhol Corporativo"
          class="field-input"
        />
        <p class="mt-1 text-xs text-gray-400">Aparecerá no título e na Cláusula 1 do contrato</p>
      </div>

      <div class="mt-4">
        <p class="field-label">Modalidade da aula *</p>
        <div class="mt-1.5 space-y-2">
          {#each modalities.filter(m => m.is_active) as m (m.id)}
            <label class="flex items-center gap-3 cursor-pointer">
              <input
                type="radio"
                bind:group={modality}
                value={m.label}
                class="h-4 w-4 border-gray-300"
              />
              <span class="text-sm text-gray-700">{m.label}</span>
            </label>
          {:else}
            <p class="text-sm text-gray-400">Nenhuma modalidade ativa. <a href="/app/settings/modalities" class="underline">Configurar</a></p>
          {/each}
        </div>
      </div>

      <div class="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div>
          <label for="duration" class="field-label">Duração da aula</label>
          <div class="mt-1.5 flex items-center gap-2">
            <input
              id="duration"
              type="number"
              bind:value={sessionDuration}
              min="30" max="120" step="15"
              class="w-20 field-input text-center"
            />
            <span class="text-sm text-gray-500">minutos</span>
          </div>
        </div>

        <div>
          <p class="field-label">Formato</p>
          <div class="mt-1.5 flex gap-4">
            <label class="flex items-center gap-2 cursor-pointer text-sm text-gray-700">
              <input type="radio" bind:group={formatOnline} value={true} class="h-4 w-4"/>
              Online
            </label>
            <label class="flex items-center gap-2 cursor-pointer text-sm text-gray-700">
              <input type="radio" bind:group={formatOnline} value={false} class="h-4 w-4"/>
              Presencial
            </label>
          </div>
        </div>
      </div>
    </div>

    <!-- ── Detalhes da aula (Horário Reservado / Anexo I) ── -->
    <div class="card">
      <h2 class="card-title">3. Detalhes da Aula (Anexo I)</h2>
      <p class="text-xs text-gray-400 -mt-2 mb-2">Preenche o "Horário Reservado" (Cláusula 3ª) e a Ficha de Contratação (Anexo I). Campos opcionais.</p>

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div>
          <label for="teacher" class="field-label">Professor(a)</label>
          <input id="teacher" type="text" bind:value={teacherName} placeholder="ex: Dennis" class="field-input"/>
        </div>
        <div>
          <label for="platform" class="field-label">Plataforma</label>
          <input id="platform" type="text" bind:value={classPlatform} maxlength="80" placeholder="ex: Google Meet" class="field-input"/>
        </div>
        <div>
          <label for="weekday" class="field-label">Dia da semana</label>
          <input id="weekday" type="text" bind:value={classWeekday} maxlength="80" placeholder="ex: Terça-feira" class="field-input"/>
        </div>
        <div>
          <label for="classtime" class="field-label">Horário</label>
          <input id="classtime" type="text" bind:value={classTime} maxlength="80" placeholder="ex: 19:00" class="field-input"/>
        </div>
      </div>
    </div>

    <!-- ── 4. Vigência ── -->
    <div class="card">
      <h2 class="card-title">4. Vigência</h2>

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div>
          <label for="valid-from" class="field-label">Data de início *</label>
          <input id="valid-from" type="date" bind:value={validFrom} required class="field-input"/>
        </div>
        <div>
          <label for="valid-until" class="field-label">
            Data de término
            <span class="font-normal text-gray-400 ml-1">(vazio = indeterminado)</span>
          </label>
          <input id="valid-until" type="date" bind:value={validUntil} min={validFrom} class="field-input"/>
        </div>
      </div>

      <div class="mt-4">
        <label for="renewal-alert" class="field-label">Alertar vencimento com antecedência</label>
        <div class="mt-1.5 flex items-center gap-2">
          <input
            id="renewal-alert"
            type="number"
            bind:value={renewalAlertDays}
            min="1" max="90"
            class="w-20 field-input text-center"
          />
          <span class="text-sm text-gray-500">dias</span>
        </div>
      </div>
    </div>

    <!-- ── 4. Financeiro ── -->
    <div class="card">
      <h2 class="card-title">5. Condições Financeiras</h2>
      <p class="text-xs text-gray-400 -mt-2 mb-4">Valor e vencimento vêm do cadastro do aluno. Preencha apenas os campos adicionais.</p>

      <div class="grid grid-cols-3 gap-4">
        <div>
          <label for="discount" class="field-label">Desconto pontualidade</label>
          <div class="mt-1.5 flex items-center gap-1.5">
            <input
              id="discount"
              type="number"
              bind:value={punctualityDiscount}
              min="0" max="20" step="0.5"
              placeholder="ex: 2"
              class="field-input w-20 text-center"
            />
            <span class="text-sm text-gray-500">%</span>
          </div>
        </div>
        <div>
          <label for="interest" class="field-label">Juros por atraso</label>
          <div class="mt-1.5 flex items-center gap-1.5">
            <input
              id="interest"
              type="number"
              bind:value={interestRate}
              min="0" max="10" step="0.5"
              placeholder="1"
              class="field-input w-20 text-center"
            />
            <span class="text-sm text-gray-500">% / mês</span>
          </div>
        </div>
        <div>
          <label for="fine" class="field-label">Multa por atraso</label>
          <div class="mt-1.5 flex items-center gap-1.5">
            <input
              id="fine"
              type="number"
              bind:value={fineRate}
              min="0" max="10" step="0.5"
              placeholder="2"
              class="field-input w-20 text-center"
            />
            <span class="text-sm text-gray-500">%</span>
          </div>
        </div>
      </div>
    </div>

    <!-- ── 5. Rescisão ── -->
    <div class="card">
      <h2 class="card-title">6. Cláusula de Rescisão</h2>

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div>
          <label for="fee" class="field-label">Multa por rescisão antecipada</label>
          <div class="mt-1.5 flex items-center gap-2">
            <input
              id="fee"
              type="number"
              bind:value={cancellationFee}
              min="0" max="100" step="5"
              class="w-20 field-input text-center"
            />
            <span class="text-sm text-gray-500">% dos valores vincendos</span>
          </div>
        </div>
        <div>
          <label for="notice" class="field-label">Aviso prévio mínimo</label>
          <div class="mt-1.5 flex items-center gap-2">
            <input
              id="notice"
              type="number"
              bind:value={noticeDays}
              min="0" max="90"
              class="w-20 field-input text-center"
            />
            <span class="text-sm text-gray-500">dias</span>
          </div>
        </div>
      </div>

      <!-- Prévia da cláusula -->
      <div class="mt-4 rounded-xl border border-orange-200 bg-orange-50 px-4 py-3 text-sm text-gray-700 leading-relaxed">
        <strong>Cláusula 12ª gerada:</strong> Rescisão mediante aviso prévio de
        <strong>{noticeDays} dias</strong>. Multa de <strong>{cancellationFee}%</strong>
        sobre os valores vincendos até o fim da vigência.
      </div>
    </div>

    <!-- ── 6. Foro e obs ── -->
    <div class="card">
      <h2 class="card-title">7. Foro e Observações</h2>

      <div>
        <label for="foro" class="field-label">
          Comarca do Foro
          <span class="font-normal text-gray-400 ml-1">(deixe em branco para usar a cidade da escola)</span>
        </label>
        <input
          id="foro"
          type="text"
          bind:value={jurisdictionCity}
          placeholder="ex: São Carlos"
          class="field-input"
        />
      </div>

      <div class="mt-4">
        <label for="notes" class="field-label">Observações adicionais (Anexo I)</label>
        <textarea
          id="notes"
          bind:value={notes}
          rows="3"
          placeholder="Cláusulas especiais ou condições particulares..."
          class="field-input resize-none"
        ></textarea>
      </div>
    </div>

    <!-- Ações -->
    <div class="flex items-center justify-end gap-3">
      <a href="/app/contracts" class="rounded-lg px-4 py-2.5 text-sm font-medium text-gray-700 hover:bg-gray-100 transition">
        Cancelar
      </a>
      <button
        type="submit"
        disabled={submitting || !studentId || !modality}
        class="inline-flex items-center gap-2 rounded-lg px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition
               disabled:opacity-60 disabled:cursor-not-allowed"
        style="background-color: #1e3a5f;"
      >
        {#if submitting}
          <span class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
          Gerando PDF...
        {:else}
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
          </svg>
          Gerar Contrato
        {/if}
      </button>
    </div>

  </form>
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
  .field-label {
    display: block;
    font-size: 0.875rem;
    font-weight: 500;
    color: #374151;
  }
  .field-input {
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
  .field-input:focus {
    outline: none;
    border-color: #1e3a5f;
    box-shadow: 0 0 0 2px rgba(30, 58, 95, 0.2);
  }
  select.field-input, textarea.field-input {
    appearance: auto;
  }
</style>
