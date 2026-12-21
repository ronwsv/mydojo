<script lang="ts">
  import { onMount, onDestroy } from 'svelte';
  import {
    listCertificates,
    createCertificate,
    deleteCertificate,
    downloadCertificate,
    sendCertificate,
    LEVEL_LABELS,
    LANGUAGE_LABELS,
    type CertificateRead,
    type CertificateSendPayload,
  } from '$lib/api/certificates';
  import { listStudents } from '$lib/api/students';
  import { getWhatsAppAvailability } from '$lib/api/notifications';
  import { currentUser } from '$lib/stores/auth';
  import { currentTenant } from '$lib/stores/tenant';
  import type { StudentList } from '$lib/api/students';

  // ---------------------------------------------------------------------------
  // Estado
  // ---------------------------------------------------------------------------

  let students: StudentList[] = [];
  let certificates: CertificateRead[] = [];
  let loading = false;
  let saving = false;
  let error = '';
  let successMsg = '';

  // Formulário
  let selectedStudentId = 0;
  let studentName = '';
  let courseName = '';
  let level = 'B1';
  let issuedBy = '';
  let courseStart = '';
  let courseEnd = '';
  let issuedAt = todayStr();

  // Preview do PDF gerado
  let previewBlobUrl: string | null = null;
  let loadingPreview = false;
  let lastGeneratedId: number | null = null;

  // Confirmação de exclusão
  let deleteTarget: CertificateRead | null = null;

  // Envio por WhatsApp / Email
  type SendChannel = 'email' | 'whatsapp';
  let sendTarget: CertificateRead | null = null;
  let sendChannel: SendChannel = 'email';
  let sendEmailOverride = '';
  let sending = false;
  let sendResult: { ok: boolean; msg: string } | null = null;

  function todayStr() {
    return new Date().toISOString().slice(0, 10);
  }

  // ---------------------------------------------------------------------------
  // Inicialização
  // ---------------------------------------------------------------------------

  // WhatsApp da plataforma desligado → esconde o botão de envio por WhatsApp.
  let whatsappAvailable = true;

  onMount(async () => {
    getWhatsAppAvailability().then((ok) => (whatsappAvailable = ok));
    loading = true;
    try {
      const [studRes, certRes] = await Promise.all([
        listStudents({ limit: 200 }),
        listCertificates({ limit: 200 }),
      ]);
      students = studRes.items;
      certificates = certRes.items;
    } catch (e: any) {
      error = e.message ?? 'Erro ao carregar dados.';
    } finally {
      loading = false;
    }

    // Pré-preenche "emitido por" com a escola do tenant
    if ($currentTenant?.name) {
      issuedBy = $currentTenant.razao_social ?? $currentTenant.name;
    }
  });

  onDestroy(() => {
    if (previewBlobUrl) URL.revokeObjectURL(previewBlobUrl);
  });

  // ---------------------------------------------------------------------------
  // Reactividade: ao selecionar aluno, preenche campos
  // ---------------------------------------------------------------------------

  function onStudentChange() {
    const s = students.find(s => s.id === Number(selectedStudentId));
    if (!s) return;
    studentName = s.full_name;
    courseName = s.language ? (LANGUAGE_LABELS[s.language] ?? s.language) : '';
    level = s.level ?? 'B1';
  }

  // ---------------------------------------------------------------------------
  // Geração
  // ---------------------------------------------------------------------------

  async function handleGenerate() {
    error = '';
    successMsg = '';

    if (!studentName.trim()) { error = 'Informe o nome do aluno.'; return; }
    if (!courseName.trim())  { error = 'Informe o nome do curso.'; return; }
    if (!issuedBy.trim())    { error = 'Informe quem está emitindo.'; return; }
    if (!courseStart)        { error = 'Informe a data de início.'; return; }
    if (!courseEnd)          { error = 'Informe a data de término.'; return; }

    saving = true;
    try {
      const cert = await createCertificate({
        student_id: Number(selectedStudentId) || 0,
        student_name: studentName.trim(),
        course_name: courseName.trim(),
        level,
        issued_by: issuedBy.trim(),
        course_start: courseStart,
        course_end: courseEnd,
        issued_at: issuedAt || todayStr(),
      });

      certificates = [cert, ...certificates];
      lastGeneratedId = cert.id;
      successMsg = 'Certificado gerado com sucesso!';

      // Carrega preview
      await loadPreview(cert.id);
    } catch (e: any) {
      error = e.message ?? 'Erro ao gerar certificado.';
    } finally {
      saving = false;
    }
  }

  async function handleDownload(id: number, name: string) {
    try {
      const { blob } = await downloadCertificate(id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `certificado_${name.replace(/\s+/g, '_')}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e: any) {
      error = e.message ?? 'Erro ao baixar certificado.';
    }
  }

  async function loadPreview(id: number) {
    loadingPreview = true;
    if (previewBlobUrl) URL.revokeObjectURL(previewBlobUrl);
    previewBlobUrl = null;
    try {
      const { blob } = await downloadCertificate(id);
      previewBlobUrl = URL.createObjectURL(blob);
      lastGeneratedId = id;
    } catch {
      // preview silently fails — user can still download via link
    } finally {
      loadingPreview = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Exclusão
  // ---------------------------------------------------------------------------

  async function handleDelete() {
    if (!deleteTarget) return;
    try {
      await deleteCertificate(deleteTarget.id);
      certificates = certificates.filter(c => c.id !== deleteTarget!.id);
      if (lastGeneratedId === deleteTarget.id) {
        if (previewBlobUrl) URL.revokeObjectURL(previewBlobUrl);
        previewBlobUrl = null;
        lastGeneratedId = null;
      }
    } catch (e: any) {
      error = e.message ?? 'Erro ao excluir.';
    } finally {
      deleteTarget = null;
    }
  }

  // ---------------------------------------------------------------------------
  // Envio
  // ---------------------------------------------------------------------------

  function openSend(cert: CertificateRead, channel: SendChannel) {
    sendTarget = cert;
    sendChannel = channel;
    sendEmailOverride = cert.student_email ?? '';
    sendResult = null;
  }

  async function handleSend() {
    if (!sendTarget) return;
    sending = true;
    sendResult = null;
    try {
      const payload: CertificateSendPayload = { channel: sendChannel };
      if (sendChannel === 'email' && sendEmailOverride.trim()) {
        payload.email_override = sendEmailOverride.trim();
      }
      const res = await sendCertificate(sendTarget.id, payload);
      const sent = sendChannel === 'email' ? res.email_sent : res.whatsapp_sent;
      const err  = sendChannel === 'email' ? res.email_error : res.whatsapp_error;
      if (sent) {
        successMsg = sendChannel === 'email' ? 'Email enviado com sucesso!' : 'Mensagem enviada no WhatsApp!';
        sendTarget = null;
      } else {
        sendResult = { ok: false, msg: err ?? 'Erro ao enviar.' };
      }
    } catch (e: any) {
      sendResult = { ok: false, msg: e?.message ?? 'Erro ao enviar.' };
    } finally {
      sending = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Helpers de formatação
  // ---------------------------------------------------------------------------

  function fmtDate(iso: string) {
    if (!iso) return '—';
    const [y, m, d] = iso.split('-');
    return `${d}/${m}/${y}`;
  }
</script>

<svelte:head><title>Certificados — Bazarof</title></svelte:head>

<!-- Cabeçalho -->
<div class="mb-6 flex items-center justify-between">
  <div>
    <h1 class="text-2xl font-bold text-gray-900">Certificados</h1>
    <p class="mt-1 text-sm text-gray-500">Emissão de certificados de conclusão para alunos</p>
  </div>
</div>

{#if error}
  <div class="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>
{/if}
{#if successMsg}
  <div class="mb-4 rounded-lg border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-700">{successMsg}</div>
{/if}

<div class="grid gap-6 lg:grid-cols-2">

  <!-- ── Formulário de emissão ── -->
  <div class="rounded-2xl bg-white p-6 shadow-sm ring-1 ring-gray-200">
    <h2 class="mb-5 text-base font-semibold text-gray-800">Emitir novo certificado</h2>

    <div class="space-y-4">

      <!-- Aluno -->
      <div>
        <label class="block text-xs font-medium text-gray-600 mb-1" for="student-select">Aluno</label>
        <select
          id="student-select"
          bind:value={selectedStudentId}
          on:change={onStudentChange}
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none"
        >
          <option value={0}>— Selecionar aluno —</option>
          {#each students as s (s.id)}
            <option value={s.id}>{s.full_name}</option>
          {/each}
        </select>
      </div>

      <!-- Nome no certificado -->
      <div>
        <label class="block text-xs font-medium text-gray-600 mb-1" for="cert-name">
          Nome no certificado <span class="text-gray-400">(editável)</span>
        </label>
        <input
          id="cert-name"
          type="text"
          bind:value={studentName}
          placeholder="Nome completo do aluno"
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none"
        />
      </div>

      <!-- Curso e Nível lado a lado -->
      <div class="grid grid-cols-2 gap-3">
        <div>
          <label class="block text-xs font-medium text-gray-600 mb-1" for="cert-course">Curso / Idioma</label>
          <input
            id="cert-course"
            type="text"
            bind:value={courseName}
            placeholder="ex: Inglês"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none"
          />
        </div>
        <div>
          <label class="block text-xs font-medium text-gray-600 mb-1" for="cert-level">Nível concluído</label>
          <select
            id="cert-level"
            bind:value={level}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none"
          >
            {#each Object.entries(LEVEL_LABELS) as [val, label]}
              <option value={val}>{label}</option>
            {/each}
          </select>
        </div>
      </div>

      <!-- Emitido por -->
      <div>
        <label class="block text-xs font-medium text-gray-600 mb-1" for="cert-issuedby">Emitido por (professor / escola)</label>
        <input
          id="cert-issuedby"
          type="text"
          bind:value={issuedBy}
          placeholder="Nome da escola ou professor"
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none"
        />
      </div>

      <!-- Datas -->
      <div class="grid grid-cols-3 gap-3">
        <div>
          <label class="block text-xs font-medium text-gray-600 mb-1" for="cert-start">Início do curso</label>
          <input
            id="cert-start"
            type="date"
            bind:value={courseStart}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none"
          />
        </div>
        <div>
          <label class="block text-xs font-medium text-gray-600 mb-1" for="cert-end">Término do curso</label>
          <input
            id="cert-end"
            type="date"
            bind:value={courseEnd}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none"
          />
        </div>
        <div>
          <label class="block text-xs font-medium text-gray-600 mb-1" for="cert-issued">Data de emissão</label>
          <input
            id="cert-issued"
            type="date"
            bind:value={issuedAt}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none"
          />
        </div>
      </div>

      <!-- Botão -->
      <button
        type="button"
        on:click={handleGenerate}
        disabled={saving}
        class="w-full rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-blue-700 disabled:opacity-60"
      >
        {saving ? 'Gerando...' : 'Gerar Certificado'}
      </button>
    </div>

    <!-- Preview do PDF -->
    {#if loadingPreview}
      <div class="mt-6 flex h-48 items-center justify-center rounded-lg bg-gray-50 text-sm text-gray-400">
        Carregando preview...
      </div>
    {:else if previewBlobUrl}
      <div class="mt-6">
        <div class="mb-2 flex items-center justify-between">
          <span class="text-xs font-medium text-gray-500">Preview do certificado gerado</span>
          <button
            type="button"
            on:click={() => lastGeneratedId && handleDownload(lastGeneratedId, studentName)}
            class="flex items-center gap-1 rounded-md bg-gray-100 px-3 py-1 text-xs font-medium text-gray-700 hover:bg-gray-200 transition"
          >
            <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
            Baixar PDF
          </button>
        </div>
        <!-- Desktop: iframe -->
        <div class="hidden md:block">
          <iframe
            src={previewBlobUrl}
            title="Certificado"
            class="w-full rounded-lg border border-gray-200"
            style="height: 380px;"
          ></iframe>
        </div>
        <!-- Mobile: só botão de download -->
        <div class="md:hidden rounded-lg bg-gray-50 p-4 text-center text-sm text-gray-500">
          PDF gerado. Toque no botão acima para baixar.
        </div>
      </div>
    {/if}
  </div>

  <!-- ── Lista de certificados emitidos ── -->
  <div class="rounded-2xl bg-white shadow-sm ring-1 ring-gray-200 overflow-hidden">
    <div class="border-b border-gray-100 px-6 py-4">
      <h2 class="text-base font-semibold text-gray-800">Certificados emitidos</h2>
      <p class="mt-0.5 text-xs text-gray-400">{certificates.length} certificado{certificates.length !== 1 ? 's' : ''}</p>
    </div>

    {#if loading}
      <div class="flex items-center justify-center py-16 text-sm text-gray-400">Carregando...</div>
    {:else if certificates.length === 0}
      <div class="flex flex-col items-center justify-center py-16 text-center">
        <svg class="mb-3 h-10 w-10 text-gray-200" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9 12l2 2 4-4M7.835 4.697a3.42 3.42 0 001.946-.806 3.42 3.42 0 014.438 0 3.42 3.42 0 001.946.806 3.42 3.42 0 013.138 3.138 3.42 3.42 0 00.806 1.946 3.42 3.42 0 010 4.438 3.42 3.42 0 00-.806 1.946 3.42 3.42 0 01-3.138 3.138 3.42 3.42 0 00-1.946.806 3.42 3.42 0 01-4.438 0 3.42 3.42 0 00-1.946-.806 3.42 3.42 0 01-3.138-3.138 3.42 3.42 0 00-.806-1.946 3.42 3.42 0 010-4.438 3.42 3.42 0 00.806-1.946 3.42 3.42 0 013.138-3.138z" />
        </svg>
        <p class="text-sm text-gray-400">Nenhum certificado emitido ainda.</p>
      </div>
    {:else}
      <div class="divide-y divide-gray-100">
        {#each certificates as cert (cert.id)}
          <div class="flex items-center gap-3 px-6 py-3 hover:bg-gray-50 transition">
            <!-- Ícone diploma -->
            <div class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-blue-50 text-blue-500">
              <svg class="h-4.5 w-4.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" d="M9 12l2 2 4-4M7.835 4.697a3.42 3.42 0 001.946-.806 3.42 3.42 0 014.438 0 3.42 3.42 0 001.946.806 3.42 3.42 0 013.138 3.138 3.42 3.42 0 00.806 1.946 3.42 3.42 0 010 4.438 3.42 3.42 0 00-.806 1.946 3.42 3.42 0 01-3.138 3.138 3.42 3.42 0 00-1.946.806 3.42 3.42 0 01-4.438 0 3.42 3.42 0 00-1.946-.806 3.42 3.42 0 01-3.138-3.138 3.42 3.42 0 00-.806-1.946 3.42 3.42 0 010-4.438 3.42 3.42 0 00.806-1.946 3.42 3.42 0 013.138-3.138z" />
              </svg>
            </div>

            <!-- Dados -->
            <div class="min-w-0 flex-1">
              <p class="truncate text-sm font-medium text-gray-800">{cert.student_name}</p>
              <p class="text-xs text-gray-400">
                {cert.course_name} · {cert.level} · Emitido em {fmtDate(cert.issued_at)}
              </p>
            </div>

            <!-- Ações -->
            <div class="flex shrink-0 items-center gap-1">
              <button
                type="button"
                on:click={() => loadPreview(cert.id)}
                title="Visualizar"
                class="rounded p-1.5 text-gray-400 hover:bg-blue-50 hover:text-blue-500 transition"
              >
                <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
                </svg>
              </button>
              <!-- Enviar por WhatsApp -->
              {#if whatsappAvailable}
              <button
                type="button"
                on:click={() => openSend(cert, 'whatsapp')}
                title="Enviar por WhatsApp"
                class="rounded p-1.5 text-gray-400 hover:bg-green-50 hover:text-green-600 transition"
              >
                <svg class="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347z"/>
                  <path d="M12 0C5.373 0 0 5.373 0 12c0 2.126.553 4.122 1.524 5.855L.057 23.882l6.198-1.424A11.95 11.95 0 0012 24c6.627 0 12-5.373 12-12S18.627 0 12 0zm0 22c-1.885 0-3.66-.491-5.2-1.354l-.373-.22-3.882.891.932-3.783-.242-.386A9.94 9.94 0 012 12C2 6.477 6.477 2 12 2s10 4.477 10 10-4.477 10-10 10z"/>
                </svg>
              </button>
              {/if}
              <!-- Enviar por Email -->
              <button
                type="button"
                on:click={() => openSend(cert, 'email')}
                title="Enviar por Email"
                class="rounded p-1.5 text-gray-400 hover:bg-blue-50 hover:text-blue-500 transition"
              >
                <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                </svg>
              </button>
              <button
                type="button"
                on:click={() => handleDownload(cert.id, cert.student_name)}
                title="Baixar PDF"
                class="rounded p-1.5 text-gray-400 hover:bg-gray-100 hover:text-gray-600 transition"
              >
                <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
                </svg>
              </button>
              <button
                type="button"
                on:click={() => deleteTarget = cert}
                title="Excluir"
                class="rounded p-1.5 text-gray-400 hover:bg-red-50 hover:text-red-500 transition"
              >
                <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                </svg>
              </button>
            </div>
          </div>
        {/each}
      </div>
    {/if}
  </div>
</div>

<!-- Modal de envio por WhatsApp / Email -->
{#if sendTarget}
  {@const cert = sendTarget}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-modal="true">
    <div class="w-full max-w-sm rounded-2xl bg-white p-6 shadow-xl">

      <div class="mb-4 flex items-center justify-between">
        <h3 class="text-base font-semibold text-gray-900">
          {sendChannel === 'whatsapp' ? 'Enviar por WhatsApp' : 'Enviar por Email'}
        </h3>
        <button type="button" on:click={() => { sendTarget = null; sendResult = null; }}
          class="rounded p-1 text-gray-400 hover:bg-gray-100">
          <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <!-- Destinatário -->
      {#if sendChannel === 'whatsapp'}
        <div class="mb-4">
          <p class="text-xs font-medium text-gray-500 mb-1">Telefone do aluno</p>
          <p class="text-sm text-gray-800 rounded-lg bg-gray-50 px-3 py-2">
            {cert.student_phone ?? 'Não cadastrado'}
          </p>
          {#if !cert.student_phone}
            <p class="mt-1.5 text-xs text-amber-600">O aluno não possui telefone cadastrado. Cadastre-o no perfil do aluno primeiro.</p>
          {/if}
        </div>
      {:else}
        <div class="mb-4">
          <label class="text-xs font-medium text-gray-500 mb-1 block" for="send-email">Email do destinatário</label>
          <input
            id="send-email"
            type="email"
            bind:value={sendEmailOverride}
            placeholder="email@exemplo.com"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-400 focus:outline-none"
          />
        </div>
      {/if}

      <!-- Preview da mensagem -->
      <div class="mb-4">
        <p class="text-xs font-medium text-gray-500 mb-1">Mensagem que será enviada</p>
        <div class="rounded-lg bg-gray-50 px-3 py-2.5 text-xs text-gray-600 whitespace-pre-wrap leading-relaxed">
          {#if sendChannel === 'whatsapp'}
🎉 Parabéns, {cert.student_name}!

Você concluiu com êxito o curso de {cert.course_name}, nível {cert.level}.
Seu certificado está disponível para download no link enviado.

— {cert.issued_by}
          {:else}
Assunto: Seu certificado de conclusão — {cert.course_name} {cert.level}

Parabéns, {cert.student_name}! Você concluiu com êxito o curso de {cert.course_name}, nível {cert.level}. Seu certificado está pronto para download.
          {/if}
        </div>
      </div>

      <!-- Resultado -->
      {#if sendResult}
        <div class="mb-4 rounded-lg px-3 py-2 text-sm {sendResult.ok ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-600'}">
          {sendResult.msg}
        </div>
      {/if}

      <div class="flex justify-end gap-3">
        <button type="button" on:click={() => { sendTarget = null; sendResult = null; }}
          class="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-50 transition">
          Cancelar
        </button>
        <button
          type="button"
          on:click={handleSend}
          disabled={sending || (sendChannel === 'whatsapp' && !cert.student_phone) || (sendChannel === 'email' && !sendEmailOverride.trim())}
          class="flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold text-white transition disabled:opacity-60
            {sendChannel === 'whatsapp' ? 'bg-green-600 hover:bg-green-700' : 'bg-blue-600 hover:bg-blue-700'}"
        >
          {#if sending}
            <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
          {/if}
          Enviar
        </button>
      </div>
    </div>
  </div>
{/if}

<!-- Modal de confirmação de exclusão -->
{#if deleteTarget}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-modal="true">
    <div class="w-full max-w-sm rounded-2xl bg-white p-6 shadow-xl">
      <h3 class="text-base font-semibold text-gray-900">Excluir certificado</h3>
      <p class="mt-2 text-sm text-gray-500">
        Tem certeza que deseja excluir o certificado de
        <strong>{deleteTarget.student_name}</strong>? Esta ação não pode ser desfeita.
      </p>
      <div class="mt-5 flex justify-end gap-3">
        <button
          type="button"
          on:click={() => deleteTarget = null}
          class="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-50 transition"
        >
          Cancelar
        </button>
        <button
          type="button"
          on:click={handleDelete}
          class="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700 transition"
        >
          Excluir
        </button>
      </div>
    </div>
  </div>
{/if}
