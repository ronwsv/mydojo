<script lang="ts">
  import { onMount, onDestroy } from 'svelte';
  import { page } from '$app/stores';
  import { goto } from '$app/navigation';
  import { currentUser } from '$lib/stores/auth';
  import {
    getContract, updateContractStatus, updateContract, deleteContract, downloadContractPdf,
    downloadOriginalContract, downloadSignedContract,
    sendContractForSigning, resendContractNotification, listContractNotifications,
    STATUS_LABELS, STATUS_COLORS, CONTRACT_TYPE_LABELS,
    type ContractRead, type ContractStatus, type ContractNotificationLog,
  } from '$lib/api/contracts';
  import { ApiError, apiFetchBlob } from '$lib/api/client';
  import { getWhatsAppAvailability, WHATSAPP_UNAVAILABLE_HINT } from '$lib/api/notifications';

  // ---------------------------------------------------------------------------
  // Estado
  // ---------------------------------------------------------------------------

  let contract: ContractRead | null = null;
  let loading = true;
  let error = '';
  let actionLoading = false;
  let confirmCancel = false;
  let confirmDelete = false;
  let urlCopied = false;
  let pdfBlobUrl: string | null = null;
  let loadingPdf = false;
  // Chrome Android não renderiza PDF em iframe — detectamos pra trocar por CTA.
  const isMobile = typeof navigator !== 'undefined'
    && /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent);
  let editMode = false;
  let editNotes = '';
  let editValidUntil = '';
  let editTeacherName = '';
  let editClassPlatform = '';
  let editClassWeekday = '';
  let editClassTime = '';

  // Modal de envio para assinatura — operador escolhe quais canais notificar.
  let showSendModal = false;
  let notifyEmail = true;
  let notifyWhatsapp = true;
  $: hasPhone = !!contract?.student_phone;
  let whatsappAvailable = true;
  $: canWhatsapp = hasPhone && whatsappAvailable;

  // Histórico de notificações de assinatura (e-mail/WhatsApp).
  let notifications: ContractNotificationLog[] = [];
  let notificationsLoading = false;
  let showResendModal = false;
  let resendNotifyEmail = true;
  let resendNotifyWhatsapp = true;
  $: hasEmailSuccess = notifications.some((n) => n.channel === 'EMAIL' && n.status === 'SENT');
  $: hasWhatsappSuccess = notifications.some((n) => n.channel === 'WHATSAPP' && n.status === 'SENT');
  $: lastEmail = notifications.find((n) => n.channel === 'EMAIL') ?? null;
  $: lastWhatsapp = notifications.find((n) => n.channel === 'WHATSAPP') ?? null;
  // Importados não passam por DocuSeal — esconde a caixa de notificações de assinatura
  // (que se aplica só a contratos enviados pelo nosso fluxo interno).
  $: isImported = !!contract && contract.source === 'imported';
  $: showNotificationBox = !!contract && !!contract.docuseal_sign_url && !isImported;

  async function loadNotifications() {
    if (!contract) return;
    notificationsLoading = true;
    try {
      notifications = await listContractNotifications(contract.id);
    } catch (err) {
      // silent — não bloqueia a página se o histórico falhar
      console.warn('Falha ao carregar histórico de notificações', err);
    } finally {
      notificationsLoading = false;
    }
  }

  function openResendModal() {
    resendNotifyEmail = !hasEmailSuccess; // padrão: só liga canal que ainda não foi entregue
    resendNotifyWhatsapp = canWhatsapp && !hasWhatsappSuccess;
    if (!resendNotifyEmail && !resendNotifyWhatsapp) {
      // Tudo já foi entregue — abre com email marcado pra permitir reenvio manual.
      resendNotifyEmail = true;
    }
    showResendModal = true;
  }

  async function confirmResend() {
    if (!contract) return;
    actionLoading = true;
    error = '';
    try {
      contract = await resendContractNotification(contract.id, {
        notifyEmail: resendNotifyEmail,
        notifyWhatsapp: resendNotifyWhatsapp,
      });
      showResendModal = false;
      await loadNotifications();
    } catch (err) {
      error = err instanceof ApiError ? err.message : 'Erro ao reenviar link.';
    } finally {
      actionLoading = false;
    }
  }

  function formatDateTime(iso: string | null): string {
    if (!iso) return '';
    const d = new Date(iso);
    return d.toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: '2-digit', hour: '2-digit', minute: '2-digit' });
  }

  let pollTimer: ReturnType<typeof setInterval> | null = null;

  function startPolling() {
    pollTimer = setInterval(async () => {
      try {
        const prevStatus = contract?.status;
        const updated = await getContract(contractId);
        contract = updated;
        if (updated.status !== prevStatus) {
          // Aluno assinou (ou contrato mudou): histórico de notificações desatualizado.
          loadNotifications();
        }
        if (updated.status !== 'sent') stopPolling();
      } catch { /* ignora */ }
    }, 5000);
  }

  function stopPolling() {
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
  }

  $: contractId = Number($page.params.id);
  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  // ---------------------------------------------------------------------------
  // Carregamento
  // ---------------------------------------------------------------------------

  onMount(async () => {
    getWhatsAppAvailability().then((ok) => (whatsappAvailable = ok));
    try {
      contract = await getContract(contractId);
      if (contract.pdf_path) loadPdfPreview();
      if (contract.status === 'sent') startPolling();
      if (contract.docuseal_sign_url) loadNotifications();
    } catch (err) {
      error = err instanceof ApiError ? err.message : 'Contrato não encontrado.';
    } finally {
      loading = false;
    }
  });

  onDestroy(() => {
    if (pdfBlobUrl) URL.revokeObjectURL(pdfBlobUrl);
    stopPolling();
  });

  // Downloads passam por fetch autenticado (ver baixarPdf em lib/api/contracts.ts):
  // os endpoints exigem Bearer token e uma âncora comum não manda header.
  let baixando = false;

  type TipoDownload = 'pdf' | 'original' | 'assinado' | 'auditoria';

  async function baixar(tipo: TipoDownload) {
    // Copia local: dentro do handler o TS não consegue estreitar `contract`,
    // porque a função só roda depois. Checar uma vez aqui evita repetir a
    // guarda em cada botão.
    const c = contract;
    if (!c || baixando) return;

    baixando = true;
    error = '';
    try {
      if (tipo === 'pdf') await downloadContractPdf(c.id);
      else if (tipo === 'original') await downloadOriginalContract(c.id);
      else await downloadSignedContract(c.id, tipo === 'auditoria');
    } catch (err) {
      error = err instanceof ApiError ? err.message : 'Não foi possível baixar o arquivo.';
    } finally {
      baixando = false;
    }
  }

  async function loadPdfPreview() {
    if (!contract?.pdf_path) return;
    loadingPdf = true;
    try {
      const { blob } = await apiFetchBlob(`/api/v1/contracts/${contract.id}/download`);
      if (pdfBlobUrl) URL.revokeObjectURL(pdfBlobUrl);
      pdfBlobUrl = URL.createObjectURL(blob);
    } catch {
      // preview indisponível — link "Baixar PDF" ainda funciona
    } finally {
      loadingPdf = false;
    }
  }

  async function handleUpdateContract() {
    if (!contract) return;
    actionLoading = true;
    error = '';
    try {
      contract = await updateContract(contract.id, {
        valid_until: editValidUntil || undefined,
        clear_valid_until: !editValidUntil,
        notes: editNotes,
        teacher_name: editTeacherName,
        class_platform: editClassPlatform,
        class_weekday: editClassWeekday,
        class_time: editClassTime,
      });
      editMode = false;
      if (pdfBlobUrl) { URL.revokeObjectURL(pdfBlobUrl); pdfBlobUrl = null; }
      if (contract.pdf_path) await loadPdfPreview();
    } catch (err) {
      error = err instanceof ApiError ? err.message : 'Erro ao atualizar contrato.';
    } finally {
      actionLoading = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Ações
  // ---------------------------------------------------------------------------

  async function handleStatusChange(status: ContractStatus, notes?: string) {
    if (!contract) return;
    actionLoading = true;
    try {
      contract = await updateContractStatus(contract.id, { status, notes });
      confirmCancel = false;
    } catch (err) {
      error = err instanceof ApiError ? err.message : 'Erro ao atualizar status.';
    } finally {
      actionLoading = false;
    }
  }

  function copySignUrl() {
    if (contract?.docuseal_sign_url) {
      navigator.clipboard.writeText(contract.docuseal_sign_url);
      urlCopied = true;
      setTimeout(() => { urlCopied = false; }, 2000);
    }
  }

  function openSendModal() {
    if (!contract) return;
    // Default: ambos marcados se o aluno tem phone e o WhatsApp da plataforma está ativo.
    notifyEmail = true;
    notifyWhatsapp = canWhatsapp;
    showSendModal = true;
  }

  async function confirmSendForSigning() {
    if (!contract) return;
    actionLoading = true;
    error = '';
    try {
      contract = await sendContractForSigning(contract.id, { notifyEmail, notifyWhatsapp });
      if (contract.status === 'sent') { stopPolling(); startPolling(); }
      showSendModal = false;
      await loadNotifications();
    } catch (err) {
      error = err instanceof ApiError ? err.message : 'Erro ao enviar para assinatura.';
      // A requisição pode ter caído depois do envio ao DocuSeal (ex.: restart do
      // backend) — recarrega pra tela não ficar em "Rascunho" e gerar 409 em loop.
      try {
        const fresh = await getContract(contract.id);
        if (fresh.status !== contract.status) {
          contract = fresh;
          showSendModal = false;
          error = '';
          if (contract.status === 'sent') { stopPolling(); startPolling(); }
          await loadNotifications();
        }
      } catch { /* mantém o erro original */ }
    } finally {
      actionLoading = false;
    }
  }

  async function handleDelete() {
    if (!contract) return;
    actionLoading = true;
    try {
      await deleteContract(contract.id);
      goto('/app/contracts');
    } catch (err) {
      error = err instanceof ApiError ? err.message : 'Erro ao excluir contrato.';
      actionLoading = false;
      confirmDelete = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Formatação
  // ---------------------------------------------------------------------------

  function fmtDate(d: string | null | undefined): string {
    if (!d || d === 'undefined' || d === 'null') return '—';
    const dt = new Date(d.includes('T') ? d : d + 'T00:00:00');
    if (isNaN(dt.getTime())) return '—';
    return dt.toLocaleDateString('pt-BR');
  }

  function fmtCurrency(v: number | null): string {
    if (v === null) return '—';
    return v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  }

  function daysUntil(d: string | null): number | null {
    if (!d) return null;
    const diff = new Date(d + 'T00:00:00').getTime() - Date.now();
    return Math.ceil(diff / 86_400_000);
  }

  // Timeline de status
  const STATUS_ORDER: ContractStatus[] = ['draft', 'sent', 'signed', 'active'];

  function stepDone(step: ContractStatus): boolean {
    if (!contract) return false;
    return STATUS_ORDER.indexOf(contract.status) >= STATUS_ORDER.indexOf(step);
  }
</script>

<svelte:head>
  <title>Contrato — Bazarof</title>
</svelte:head>

<div class="mx-auto max-w-2xl space-y-6">

  <!-- Cabeçalho -->
  <div class="flex items-center justify-between">
    <div class="flex items-center gap-3">
      <a href="/app/contracts" class="text-gray-400 hover:text-gray-600 transition">
        <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/>
        </svg>
      </a>
      <div class="flex items-center gap-2">
        <h1 class="text-2xl font-bold text-gray-900">Detalhe do Contrato</h1>
        {#if isImported}
          <span class="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-amber-700">Importado</span>
        {/if}
      </div>
    </div>

    {#if contract && isImported && contract.imported_file_original_name}
      <button
        type="button"
        on:click={() => baixar('original')}
        disabled={baixando}
        class="inline-flex items-center gap-2 rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 transition disabled:opacity-60"
        title={contract.imported_file_original_name}
      >
        <svg class="h-4 w-4 text-amber-600" fill="currentColor" viewBox="0 0 24 24">
          <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6zm-1 1.5L18.5 9H13V3.5zM12 18h-1v-5h1v5zm3-2h-1v-3h1v3zm-6 2H8v-3h1v3z"/>
        </svg>
        Baixar original
      </button>
    {:else if contract?.signed_pdf_path}
      <!-- Assinado: a via assinada é a que interessa. A em branco continua
           acessível na seção de detalhes mais abaixo. -->
      <div class="flex items-center gap-2">
        <button
          type="button"
          on:click={() => baixar('assinado')}
          disabled={baixando}
          class="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 transition disabled:opacity-60"
        >
          <svg class="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
            <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6zm-1 1.5L18.5 9H13V3.5zm-2.3 15.2l-2.8-2.8 1.1-1.1 1.7 1.7 4-4 1.1 1.1-5.1 5.1z"/>
          </svg>
          Baixar contrato assinado
        </button>
        <button
          type="button"
          on:click={() => baixar('auditoria')}
          disabled={baixando}
          class="inline-flex items-center gap-2 rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 transition disabled:opacity-60"
          title="Log de auditoria do DocuSeal: IP, data/hora e dispositivo do signatário"
        >
          <svg class="h-4 w-4 text-gray-500" fill="currentColor" viewBox="0 0 24 24">
            <path d="M12 2a10 10 0 100 20 10 10 0 000-20zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z"/>
          </svg>
          Auditoria
        </button>
      </div>
    {:else if contract?.pdf_path}
      <button
        type="button"
        on:click={() => baixar('pdf')}
        disabled={baixando}
        class="inline-flex items-center gap-2 rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 transition disabled:opacity-60"
      >
        <svg class="h-4 w-4 text-red-500" fill="currentColor" viewBox="0 0 24 24">
          <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6zm-1 1.5L18.5 9H13V3.5zM12 18h-1v-5h1v5zm3-2h-1v-3h1v3zm-6 2H8v-3h1v3z"/>
        </svg>
        Baixar PDF
      </button>
    {/if}
  </div>

  {#if error}
    <div class="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">{error}</div>
  {/if}

  {#if loading}
    <div class="flex items-center justify-center py-20">
      <span class="h-6 w-6 animate-spin rounded-full border-2 border-gray-300 border-t-blue-600"></span>
      <span class="ml-3 text-sm text-gray-500">Carregando contrato...</span>
    </div>

  {:else if contract}
    <!-- Timeline de status -->
    {#if !['cancelled', 'expired'].includes(contract.status)}
      <div class="rounded-2xl bg-white p-6 shadow-sm ring-1 ring-gray-200/80">
        <div class="flex items-center justify-between">
          {#each STATUS_ORDER as step, i}
            <div class="flex flex-col items-center gap-1.5" style="flex: 1">
              <div class="flex items-center w-full">
                {#if i > 0}
                  <div class="flex-1 h-0.5 {stepDone(step) ? 'bg-emerald-400' : 'bg-gray-200'}"></div>
                {:else}
                  <div class="flex-1"></div>
                {/if}
                <div class="h-7 w-7 rounded-full flex items-center justify-center flex-shrink-0
                  {stepDone(step) ? 'bg-emerald-500' : 'bg-gray-200'}">
                  {#if stepDone(step)}
                    <svg class="h-4 w-4 text-white" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
                    </svg>
                  {/if}
                </div>
                {#if i < STATUS_ORDER.length - 1}
                  <div class="flex-1 h-0.5 {stepDone(STATUS_ORDER[i+1]) ? 'bg-emerald-400' : 'bg-gray-200'}"></div>
                {:else}
                  <div class="flex-1"></div>
                {/if}
              </div>
              <span class="text-xs text-gray-500 font-medium">{STATUS_LABELS[step]}</span>
            </div>
          {/each}
        </div>
      </div>
    {/if}

    <!-- Status atual -->
    <div class="rounded-2xl bg-white p-6 shadow-sm ring-1 ring-gray-200/80">
      <div class="flex items-start justify-between">
        <div>
          <p class="text-xs font-semibold uppercase tracking-wider text-gray-400">Status atual</p>
          <span class="mt-1 inline-flex items-center rounded-full px-3 py-1 text-sm font-semibold {STATUS_COLORS[contract.status]}">
            {STATUS_LABELS[contract.status]}
          </span>
        </div>

        {#if isOwnerOrAdmin}
          <div class="flex flex-wrap gap-2">
            {#if contract.status === 'draft'}
              {#if !contract.pdf_path}
                <div class="rounded-lg bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-700 ring-1 ring-amber-200">
                  PDF não gerado — use "Editar" abaixo para gerar.
                </div>
              {:else}
                <button
                  on:click={openSendModal}
                  disabled={actionLoading}
                  class="rounded-lg px-3 py-1.5 text-xs font-semibold text-white bg-blue-600 hover:bg-blue-700 transition disabled:opacity-60"
                >
                  {#if actionLoading}
                    <span class="inline-flex items-center gap-1.5">
                      <span class="h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
                      Enviando...
                    </span>
                  {:else}
                    Enviar para Assinatura
                  {/if}
                </button>
              {/if}
              <button
                on:click={() => handleStatusChange('active')}
                disabled={actionLoading}
                class="rounded-lg px-3 py-1.5 text-xs font-semibold text-white bg-emerald-500 hover:bg-emerald-600 transition disabled:opacity-60"
              >
                Marcar como Ativo
              </button>
            {/if}

            {#if contract.status === 'signed'}
              <button
                on:click={() => handleStatusChange('active')}
                disabled={actionLoading}
                class="rounded-lg px-3 py-1.5 text-xs font-semibold text-white bg-emerald-500 hover:bg-emerald-600 transition disabled:opacity-60"
              >
                Ativar Contrato
              </button>
            {/if}

            {#if !['cancelled', 'expired'].includes(contract.status)}
              {#if confirmCancel}
                <div class="flex items-center gap-2">
                  <span class="text-xs text-gray-500">Confirmar cancelamento?</span>
                  <button
                    on:click={() => handleStatusChange('cancelled', 'Cancelado pelo gestor.')}
                    disabled={actionLoading}
                    class="rounded-lg px-3 py-1.5 text-xs font-semibold text-white bg-red-500 hover:bg-red-600 transition"
                  >Sim</button>
                  <button
                    on:click={() => confirmCancel = false}
                    class="rounded-lg px-3 py-1.5 text-xs font-semibold text-gray-600 bg-gray-100 hover:bg-gray-200 transition"
                  >Não</button>
                </div>
              {:else}
                <button
                  on:click={() => confirmCancel = true}
                  class="rounded-lg px-3 py-1.5 text-xs font-semibold text-red-600 border border-red-200 hover:bg-red-50 transition"
                >
                  Cancelar Contrato
                </button>
              {/if}
            {/if}
          </div>
        {/if}
      </div>

      <!-- Alerta de vencimento -->
      {#if contract.valid_until}
        {@const days = daysUntil(contract.valid_until)}
        {#if days !== null && days <= 30}
          <div class="mt-4 rounded-lg px-4 py-3 text-sm
            {days < 0 ? 'bg-red-50 text-red-700 ring-1 ring-red-200' : days <= 7 ? 'bg-red-50 text-red-700 ring-1 ring-red-200' : 'bg-orange-50 text-orange-700 ring-1 ring-orange-200'}">
            {#if days < 0}
              Contrato vencido há {Math.abs(days)} dia{Math.abs(days) !== 1 ? 's' : ''}.
            {:else if days === 0}
              Contrato vence hoje.
            {:else}
              Contrato vence em <strong>{days} dia{days !== 1 ? 's' : ''}</strong> ({new Date(contract.valid_until + 'T00:00:00').toLocaleDateString('pt-BR')}).
            {/if}
          </div>
        {/if}
      {/if}
    </div>

    <!-- Link de assinatura DocuSeal. Não aparece em contratos importados
         (já vêm assinados de fora) NEM em contratos já assinados: o campo
         docuseal_sign_url continua preenchido depois da assinatura, então
         só testá-lo fazia a tela dizer "aguardando assinatura" embaixo de um
         contrato Ativo com data de assinatura — foi o que apareceu no
         contrato 17 do Ary. -->
    {#if contract.docuseal_sign_url && !isImported && !contract.signed_at}
      <div class="rounded-2xl bg-blue-50 p-5 ring-1 ring-blue-200">
        <div class="flex items-start gap-3">
          <svg class="mt-0.5 h-5 w-5 shrink-0 text-blue-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z"/>
          </svg>
          <div class="min-w-0 flex-1">
            <p class="text-sm font-semibold text-blue-800">Aguardando assinatura do aluno</p>
            <p class="mt-0.5 text-xs text-blue-600">Compartilhe o link abaixo com o aluno para que ele assine digitalmente.</p>
            <div class="mt-3 flex items-center gap-2">
              <input
                type="text"
                readonly
                value={contract.docuseal_sign_url}
                class="min-w-0 flex-1 rounded-lg border border-blue-200 bg-white px-3 py-1.5 text-xs text-gray-700 focus:outline-none"
              />
              <button
                on:click={copySignUrl}
                class="shrink-0 rounded-lg px-3 py-1.5 text-xs font-semibold text-white transition {urlCopied ? 'bg-emerald-500' : 'bg-blue-600 hover:bg-blue-700'}"
              >
                {urlCopied ? 'Copiado!' : 'Copiar'}
              </button>
              <a
                href={contract.docuseal_sign_url}
                target="_blank"
                rel="noopener noreferrer"
                class="shrink-0 rounded-lg border border-blue-300 px-3 py-1.5 text-xs font-semibold text-blue-700 hover:bg-blue-100 transition"
              >
                Abrir
              </a>
            </div>

            <!-- Status dos envios — o operador precisa ver se o aluno realmente recebeu. -->
            <div class="mt-4 space-y-2 border-t border-blue-200 pt-3">
              <p class="text-xs font-semibold text-blue-800">Notificações enviadas ao aluno</p>
              {#if notificationsLoading}
                <p class="text-xs text-blue-600">Carregando histórico…</p>
              {:else if notifications.length === 0}
                <p class="rounded-lg bg-red-50 px-2.5 py-1.5 text-xs text-red-700">
                  Nenhuma notificação registrada. O aluno provavelmente não recebeu o link — use "Reenviar" abaixo.
                </p>
              {:else}
                <div class="flex flex-wrap gap-2">
                  {#if lastEmail}
                    <span class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium {lastEmail.status === 'SENT' ? 'bg-emerald-100 text-emerald-800' : 'bg-red-100 text-red-700'}"
                          title={lastEmail.error_detail ?? ''}>
                      {lastEmail.status === 'SENT' ? '✓' : '✗'} E-mail
                      <span class="opacity-70">{formatDateTime(lastEmail.sent_at)}</span>
                    </span>
                  {/if}
                  {#if lastWhatsapp}
                    <span class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium {lastWhatsapp.status === 'SENT' ? 'bg-emerald-100 text-emerald-800' : 'bg-red-100 text-red-700'}"
                          title={lastWhatsapp.error_detail ?? ''}>
                      {lastWhatsapp.status === 'SENT' ? '✓' : '✗'} WhatsApp
                      <span class="opacity-70">{formatDateTime(lastWhatsapp.sent_at)}</span>
                    </span>
                  {/if}
                </div>
                {#if (lastEmail && lastEmail.status !== 'SENT') || (lastWhatsapp && lastWhatsapp.status !== 'SENT')}
                  {@const failureMessages = [
                    lastEmail && lastEmail.status !== 'SENT' ? lastEmail.error_detail : null,
                    lastWhatsapp && lastWhatsapp.status !== 'SENT' ? lastWhatsapp.error_detail : null,
                  ].filter(Boolean).join(' · ')}
                  <p class="line-clamp-2 break-words text-xs text-red-700" title={failureMessages}>
                    Última tentativa falhou: {failureMessages}
                  </p>
                {/if}
              {/if}

              {#if contract.status === 'sent'}
                <button
                  type="button"
                  on:click={openResendModal}
                  class="mt-1 inline-flex items-center gap-1.5 rounded-lg border border-blue-300 bg-white px-3 py-1.5 text-xs font-semibold text-blue-700 hover:bg-blue-50 transition"
                >
                  <svg class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
                  </svg>
                  Reenviar link
                </button>
              {/if}
            </div>
          </div>
        </div>
      </div>
    {/if}

    <!-- Bloco de importação externa — só aparece para contratos importados. -->
    {#if isImported}
      <div class="rounded-2xl bg-amber-50 p-5 ring-1 ring-amber-200 space-y-3">
        <div class="flex items-start gap-3">
          <svg class="mt-0.5 h-5 w-5 shrink-0 text-amber-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M4 16v2a2 2 0 002 2h12a2 2 0 002-2v-2M7 10l5-5m0 0l5 5m-5-5v12"/>
          </svg>
          <div class="min-w-0 flex-1">
            <p class="text-sm font-semibold text-amber-900">Importado externamente</p>
            <p class="mt-0.5 text-xs text-amber-700">
              Este contrato foi assinado fora da plataforma e importado para acompanhamento.
              Vencimento, renovação e alertas seguem o pipeline normal.
            </p>
          </div>
        </div>
        <dl class="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
          {#if contract.external_contractor_name}
            <div>
              <dt class="text-xs text-amber-700">Contratante</dt>
              <dd class="font-medium text-amber-900">{contract.external_contractor_name}</dd>
            </div>
          {/if}
          {#if contract.external_contractee_name}
            <div>
              <dt class="text-xs text-amber-700">Contratado</dt>
              <dd class="font-medium text-amber-900">{contract.external_contractee_name}</dd>
            </div>
          {/if}
          {#if contract.external_total_value != null}
            <div>
              <dt class="text-xs text-amber-700">Valor declarado</dt>
              <dd class="font-medium text-amber-900">{contract.external_total_value.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })}</dd>
            </div>
          {/if}
          {#if contract.imported_file_original_name}
            <div>
              <dt class="text-xs text-amber-700">Arquivo original</dt>
              <dd class="font-medium text-amber-900 truncate" title={contract.imported_file_original_name}>{contract.imported_file_original_name}</dd>
            </div>
          {/if}
        </dl>
      </div>
    {/if}

    <!-- Dados do contrato -->
    <div class="rounded-2xl bg-white p-6 shadow-sm ring-1 ring-gray-200/80 space-y-4">
      <h2 class="text-base font-semibold text-gray-900">Dados do Contrato</h2>

      <dl class="grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
        <div>
          <dt class="text-gray-400">Aluno</dt>
          <dd class="font-medium text-gray-800">{contract.student_name ?? '—'}</dd>
        </div>
        <div>
          <dt class="text-gray-400">Modalidade</dt>
          <dd class="font-medium text-gray-800">{CONTRACT_TYPE_LABELS[contract.contract_type] ?? contract.contract_type}</dd>
        </div>

        {#if contract.monthly_value}
          <div>
            <dt class="text-gray-400">Mensalidade</dt>
            <dd class="font-medium text-gray-800">{fmtCurrency(contract.monthly_value)}</dd>
          </div>
        {/if}
        {#if contract.lesson_value}
          <div>
            <dt class="text-gray-400">Valor por aula</dt>
            <dd class="font-medium text-gray-800">{fmtCurrency(contract.lesson_value)}</dd>
          </div>
        {/if}
        {#if contract.package_lessons}
          <div>
            <dt class="text-gray-400">Aulas no pacote</dt>
            <dd class="font-medium text-gray-800">{contract.package_lessons}</dd>
          </div>
        {/if}
        {#if contract.billing_day}
          <div>
            <dt class="text-gray-400">Dia de vencimento</dt>
            <dd class="font-medium text-gray-800">Todo dia {contract.billing_day}</dd>
          </div>
        {/if}

        <div>
          <dt class="text-gray-400">Vigência</dt>
          <dd class="font-medium text-gray-800">
            {fmtDate(contract.valid_from)}
            {#if contract.valid_until}
              → {fmtDate(contract.valid_until)}
            {:else}
              → indeterminado
            {/if}
          </dd>
        </div>
        {#if contract.signed_at}
          <div>
            <dt class="text-gray-400">Assinado em</dt>
            <dd class="font-medium text-emerald-700">{fmtDate(contract.signed_at)}</dd>
          </div>
        {/if}

        <div>
          <dt class="text-gray-400">Multa por rescisão</dt>
          <dd class="font-medium text-gray-800">{contract.cancellation_fee_percent}% dos meses restantes</dd>
        </div>
        <div>
          <dt class="text-gray-400">Aviso prévio</dt>
          <dd class="font-medium text-gray-800">{contract.notice_days} dias</dd>
        </div>

        <div>
          <dt class="text-gray-400">Criado em</dt>
          <dd class="text-gray-600">{fmtDate(contract.created_at)}</dd>
        </div>
      </dl>

      {#if contract.notes}
        <div class="rounded-lg bg-gray-50 px-4 py-3 text-sm text-gray-700">
          <p class="text-xs font-semibold uppercase tracking-wider text-gray-400 mb-1">Observações</p>
          <p class="whitespace-pre-wrap">{contract.notes}</p>
        </div>
      {/if}
    </div>

    <!-- Pré-visualização do PDF -->
    {#if contract.pdf_path}
      <div class="rounded-2xl bg-white shadow-sm ring-1 ring-gray-200/80 overflow-hidden">
        <div class="flex items-center justify-between border-b border-gray-100 px-6 py-4">
          <h2 class="text-base font-semibold text-gray-900">Contrato</h2>
          <button
            type="button"
            on:click={() => baixar('pdf')}
            disabled={baixando}
            class="flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 transition disabled:opacity-60"
          >
            <svg class="h-4 w-4 text-red-400" fill="currentColor" viewBox="0 0 24 24">
              <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6zm-1 1.5L18.5 9H13V3.5z"/>
            </svg>
            Baixar PDF
          </button>
        </div>
        {#if loadingPdf}
          <div class="flex items-center justify-center py-12">
            <span class="h-5 w-5 animate-spin rounded-full border-2 border-gray-300 border-t-blue-600"></span>
            <span class="ml-3 text-sm text-gray-400">Carregando contrato...</span>
          </div>
        {:else if pdfBlobUrl && !isMobile}
          <iframe src={pdfBlobUrl} class="w-full border-0" style="height:700px;" title="Contrato"></iframe>
        {:else if pdfBlobUrl && isMobile}
          <div class="flex flex-col items-center gap-4 px-6 py-10 text-center">
            <svg class="h-14 w-14 text-red-400" fill="currentColor" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6zm-1 1.5L18.5 9H13V3.5z"/>
            </svg>
            <p class="text-sm text-gray-600">Visualização inline de PDF não é suportada no navegador móvel.</p>
            <div class="flex w-full max-w-xs flex-col gap-2">
              <a
                href={pdfBlobUrl}
                target="_blank"
                rel="noopener noreferrer"
                class="flex items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold text-white"
                style="background-color: #1e3a5f;"
              >
                Abrir contrato em nova aba
              </a>
              <button
                type="button"
                on:click={() => baixar('pdf')}
                disabled={baixando}
                class="flex items-center justify-center gap-2 rounded-lg border border-gray-300 px-4 py-2.5 text-sm font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-60"
              >
                Baixar PDF
              </button>
            </div>
          </div>
        {:else}
          <div class="px-6 py-10 text-center text-sm text-gray-400">
            Pré-visualização indisponível.
            <button
              type="button"
              on:click={() => baixar('pdf')}
              disabled={baixando}
              class="text-blue-600 hover:underline ml-1 disabled:opacity-60"
            >Abrir PDF</button>
          </div>
        {/if}
      </div>
    {/if}

    <!-- Editar contrato (somente rascunho) -->
    {#if contract.status === 'draft' && isOwnerOrAdmin}
      <div class="rounded-2xl bg-white p-6 shadow-sm ring-1 ring-gray-200/80 space-y-4">
        <div class="flex items-center justify-between">
          <h2 class="text-base font-semibold text-gray-900">Editar Contrato</h2>
          {#if !editMode}
            <button
              on:click={() => {
                editMode = true;
                editNotes = contract?.notes ?? '';
                editValidUntil = contract?.valid_until ?? '';
                editTeacherName = contract?.teacher_name ?? '';
                editClassPlatform = contract?.class_platform ?? '';
                editClassWeekday = contract?.class_weekday ?? '';
                editClassTime = contract?.class_time ?? '';
              }}
              class="text-sm font-medium text-blue-600 hover:text-blue-800 transition"
            >Editar</button>
          {/if}
        </div>

        {#if editMode}
          <div class="space-y-4">
            <div>
              <label for="edit-valid-until" class="block text-sm font-medium text-gray-700 mb-1">
                Data de término <span class="font-normal text-gray-400">(deixe vazio para indeterminado)</span>
              </label>
              <input
                id="edit-valid-until"
                type="date"
                bind:value={editValidUntil}
                class="block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label for="edit-teacher" class="block text-sm font-medium text-gray-700 mb-1">Professor(a)</label>
                <input id="edit-teacher" type="text" bind:value={editTeacherName} placeholder="ex: Dennis"
                  class="block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
              </div>
              <div>
                <label for="edit-platform" class="block text-sm font-medium text-gray-700 mb-1">Plataforma</label>
                <input id="edit-platform" type="text" bind:value={editClassPlatform} maxlength="80" placeholder="ex: Google Meet"
                  class="block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
              </div>
              <div>
                <label for="edit-weekday" class="block text-sm font-medium text-gray-700 mb-1">Dia da semana</label>
                <input id="edit-weekday" type="text" bind:value={editClassWeekday} maxlength="80" placeholder="ex: Terça-feira"
                  class="block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
              </div>
              <div>
                <label for="edit-classtime" class="block text-sm font-medium text-gray-700 mb-1">Horário</label>
                <input id="edit-classtime" type="text" bind:value={editClassTime} maxlength="80" placeholder="ex: 19:00"
                  class="block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
              </div>
            </div>
            <div>
              <label for="edit-notes" class="block text-sm font-medium text-gray-700 mb-1">Observações</label>
              <textarea
                id="edit-notes"
                bind:value={editNotes}
                rows="4"
                class="block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none"
                placeholder="Observações adicionais sobre o contrato..."
              ></textarea>
            </div>
            <div class="flex items-center gap-3">
              <button
                on:click={handleUpdateContract}
                disabled={actionLoading}
                class="rounded-lg px-4 py-2 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 transition disabled:opacity-60"
              >
                {actionLoading ? 'Salvando...' : 'Salvar e Regenerar PDF'}
              </button>
              <button
                on:click={() => editMode = false}
                class="rounded-lg px-4 py-2 text-sm font-semibold text-gray-600 bg-gray-100 hover:bg-gray-200 transition"
              >Cancelar</button>
            </div>
          </div>
        {:else}
          <p class="text-sm text-gray-500">Edite os dados e regenere o PDF antes de enviar para assinatura digital.</p>
        {/if}
      </div>
    {/if}

    <!-- Excluir -->
    {#if isOwnerOrAdmin && !['active', 'signed'].includes(contract.status)}
      <div class="flex justify-end">
        {#if confirmDelete}
          <div class="flex items-center gap-3">
            <span class="text-sm text-gray-500">Excluir permanentemente?</span>
            <button
              on:click={handleDelete}
              disabled={actionLoading}
              class="rounded-lg px-4 py-2 text-sm font-semibold text-white bg-red-500 hover:bg-red-600 transition"
            >Excluir</button>
            <button
              on:click={() => confirmDelete = false}
              class="rounded-lg px-4 py-2 text-sm font-semibold text-gray-600 bg-gray-100"
            >Cancelar</button>
          </div>
        {:else}
          <button
            on:click={() => confirmDelete = true}
            class="text-sm text-red-400 hover:text-red-600 transition"
          >Excluir contrato</button>
        {/if}
      </div>
    {/if}

  {/if}
</div>

<!-- Modal: escolher canais de notificação ao enviar para assinatura -->
{#if showSendModal && contract}
  <div
    class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    on:click|self={() => { if (!actionLoading) showSendModal = false; }}
    role="dialog"
    aria-modal="true"
  >
    <div class="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl">
      <h2 class="text-base font-semibold text-gray-900">Enviar para assinatura</h2>
      <p class="mt-1 text-sm text-gray-500">
        Como notificar <strong>{contract.student_name ?? 'o aluno'}</strong> sobre o link de assinatura?
      </p>

      <div class="mt-5 space-y-3">
        <label class="flex items-start gap-3 rounded-xl border border-gray-200 p-3 hover:border-gray-300 cursor-pointer">
          <input
            type="checkbox"
            bind:checked={notifyEmail}
            class="mt-0.5 h-5 w-5 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
          />
          <span class="flex-1">
            <span class="block text-sm font-medium text-gray-900">📧 Enviar por e-mail</span>
            <span class="block text-xs text-gray-500">Mensagem com botão para assinar e link de fallback.</span>
          </span>
        </label>

        <label class="flex items-start gap-3 rounded-xl border border-gray-200 p-3 {canWhatsapp ? 'hover:border-gray-300 cursor-pointer' : 'opacity-60 cursor-not-allowed'}">
          <input
            type="checkbox"
            bind:checked={notifyWhatsapp}
            disabled={!canWhatsapp}
            class="mt-0.5 h-5 w-5 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
          />
          <span class="flex-1">
            <span class="block text-sm font-medium text-gray-900">💬 Enviar por WhatsApp</span>
            {#if !whatsappAvailable}
              <span class="block text-xs text-amber-700">{WHATSAPP_UNAVAILABLE_HINT}.</span>
            {:else if hasPhone}
              <span class="block text-xs text-gray-500">Para {contract.student_phone}.</span>
            {:else}
              <span class="block text-xs text-amber-700">Aluno sem WhatsApp cadastrado.</span>
            {/if}
          </span>
        </label>
      </div>

      {#if !notifyEmail && !notifyWhatsapp}
        <p class="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">
          Selecione pelo menos um canal — sem isso o aluno não recebe o link e o contrato
          fica esperando uma assinatura que nunca vem.
        </p>
      {/if}

      {#if error}
        <p class="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>
      {/if}

      <div class="mt-5 flex gap-2">
        <button
          type="button"
          on:click={() => { if (!actionLoading) showSendModal = false; }}
          disabled={actionLoading}
          class="flex-1 rounded-lg border border-gray-200 px-4 py-2.5 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50"
        >
          Cancelar
        </button>
        <button
          type="button"
          on:click={confirmSendForSigning}
          disabled={actionLoading || (!notifyEmail && !notifyWhatsapp)}
          class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
        >
          {#if actionLoading}
            <span class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
          {/if}
          Enviar
        </button>
      </div>
    </div>
  </div>
{/if}

<!-- Modal de Reenviar link de assinatura -->
{#if showResendModal && contract}
  <div
    class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4"
    on:click|self={() => { if (!actionLoading) showResendModal = false; }}
    role="presentation"
  >
    <div class="flex h-[100dvh] w-full flex-col overflow-hidden bg-white shadow-2xl sm:h-auto sm:max-h-[90dvh] sm:max-w-md sm:rounded-2xl">
      <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 px-6 py-4">
        <h2 class="text-base font-semibold text-gray-900">Reenviar link de assinatura</h2>
        <button type="button"
          on:click={() => { if (!actionLoading) showResendModal = false; }}
          class="text-gray-400 hover:text-gray-600">
          <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
          </svg>
        </button>
      </div>

      <div class="flex-1 space-y-3 overflow-y-auto p-5">
        <p class="text-sm text-gray-600">
          O link continua o mesmo — nenhum contrato novo é criado. Escolha por quais
          canais reenviar:
        </p>

        <label class="flex items-start gap-3 rounded-xl border border-gray-200 p-3 hover:border-gray-300 cursor-pointer">
          <input type="checkbox" bind:checked={resendNotifyEmail}
                 class="mt-0.5 h-5 w-5 rounded border-gray-300 text-blue-600 focus:ring-blue-500"/>
          <span class="flex-1">
            <span class="block text-sm font-medium text-gray-900">E-mail</span>
            <span class="block text-xs text-gray-500">{lastEmail?.recipient_email ?? 'cadastrado no aluno'}</span>
          </span>
        </label>

        <label class="flex items-start gap-3 rounded-xl border border-gray-200 p-3 {canWhatsapp ? 'hover:border-gray-300 cursor-pointer' : 'opacity-60 cursor-not-allowed'}">
          <input type="checkbox" bind:checked={resendNotifyWhatsapp} disabled={!canWhatsapp}
                 class="mt-0.5 h-5 w-5 rounded border-gray-300 text-blue-600 focus:ring-blue-500"/>
          <span class="flex-1">
            <span class="block text-sm font-medium text-gray-900">WhatsApp</span>
            {#if !whatsappAvailable}
              <span class="block text-xs text-amber-700">{WHATSAPP_UNAVAILABLE_HINT}.</span>
            {:else}
              <span class="block text-xs text-gray-500">{contract.student_phone ?? 'Sem telefone cadastrado'}</span>
            {/if}
          </span>
        </label>

        {#if !resendNotifyEmail && !resendNotifyWhatsapp}
          <p class="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">
            Selecione pelo menos um canal.
          </p>
        {/if}
        {#if error}
          <p class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>
        {/if}
      </div>

      <div class="flex flex-shrink-0 gap-2 border-t border-gray-100 px-5 py-4">
        <button type="button"
          on:click={() => { if (!actionLoading) showResendModal = false; }}
          disabled={actionLoading}
          class="flex-1 rounded-lg border border-gray-200 px-4 py-2.5 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50">
          Cancelar
        </button>
        <button type="button"
          on:click={confirmResend}
          disabled={actionLoading || (!resendNotifyEmail && !resendNotifyWhatsapp)}
          class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60">
          {#if actionLoading}
            <span class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
          {/if}
          Reenviar
        </button>
      </div>
    </div>
  </div>
{/if}
