<script lang="ts">
  import { onMount } from 'svelte';
  import { adminApi } from '$lib/api/admin-client';

  // ---------------------------------------------------------------------------
  // Tipos
  // ---------------------------------------------------------------------------

  interface TemplateVar { key: string; desc: string; }

  interface GlobalTemplate {
    event_type: string;
    label: string;
    description: string;
    icon: string;
    color: string;
    variables: TemplateVar[];
    email_enabled: boolean;
    whatsapp_enabled: boolean;
    custom_email_subject: string;
    custom_email_html: string | null;
    custom_whatsapp_text: string;
    updated_at: string;
  }

  interface NotificationLog {
    id: number;
    tenant_id: number;
    tenant_name: string;
    channel: string;
    template: string;
    recipient_email: string | null;
    recipient_phone: string | null;
    status: string;
    error_detail: string | null;
    sent_at: string;
  }

  // ---------------------------------------------------------------------------
  // Estado
  // ---------------------------------------------------------------------------

  let templates: GlobalTemplate[] = [];
  let logs: NotificationLog[] = [];
  let loading = true;
  let error = '';

  // Qual card está expandido
  let expanded: Record<string, boolean> = {};
  // Aba ativa por card: 'email' | 'whatsapp'
  let activeTab: Record<string, string> = {};
  // Aba do editor de email: 'html' | 'preview'
  let editorTab: Record<string, string> = {};

  // Rascunhos de edição por event_type
  let drafts: Record<string, Partial<GlobalTemplate>> = {};

  // Estado de salvamento/teste por card
  let saving: Record<string, boolean> = {};
  let testingEmail: Record<string, boolean> = {};
  let testingWa: Record<string, boolean> = {};
  let testEmail = '';
  let testPhone = '';
  let feedback: Record<string, { ok: boolean; msg: string }> = {};

  // Logs
  let logsLoading = false;
  let logsHasMore = false;
  let logFilter: { template: string; channel: string; only_failed: boolean } = {
    template: '', channel: '', only_failed: false,
  };
  let logsPage = 0;
  const LOGS_LIMIT = 50;

  // ---------------------------------------------------------------------------
  // Comunicado / broadcast a todas as escolas
  // ---------------------------------------------------------------------------
  let showBroadcast = false;
  let bcSubject = '';
  let bcBody = '';
  let bcEmail = true;
  let bcWhatsApp = false;
  let bcSending = false;
  let bcFeedback: { ok: boolean; msg: string } | null = null;

  function openBroadcast() {
    bcSubject = ''; bcBody = ''; bcEmail = true; bcWhatsApp = false;
    bcFeedback = null; showBroadcast = true;
  }

  async function sendBroadcast() {
    bcFeedback = null;
    if (!bcSubject.trim() || !bcBody.trim()) {
      bcFeedback = { ok: false, msg: 'Preencha o assunto e a mensagem.' };
      return;
    }
    if (!bcEmail && !bcWhatsApp) {
      bcFeedback = { ok: false, msg: 'Escolha ao menos um canal.' };
      return;
    }
    const channels: string[] = [];
    if (bcEmail) channels.push('email');
    if (bcWhatsApp) channels.push('whatsapp');
    bcSending = true;
    try {
      const res: any = await adminApi.post('/api/v1/admin/notification-broadcast', {
        subject: bcSubject.trim(), body: bcBody.trim(), channels,
      });
      bcFeedback = { ok: true, msg: `Comunicado enfileirado para ${res?.estimated_recipients ?? '—'} escola(s). O envio ocorre em segundo plano.` };
      bcSubject = ''; bcBody = '';
    } catch (e: any) {
      bcFeedback = { ok: false, msg: e?.message ?? 'Falha ao enviar o comunicado.' };
    } finally {
      bcSending = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Cores por template
  // ---------------------------------------------------------------------------

  const colorMap: Record<string, string> = {
    indigo: 'bg-indigo-500/10 text-indigo-400 border-indigo-500/20',
    blue:   'bg-blue-500/10   text-blue-400   border-blue-500/20',
    amber:  'bg-amber-500/10  text-amber-400  border-amber-500/20',
    red:    'bg-red-500/10    text-red-400    border-red-500/20',
    green:  'bg-green-500/10  text-green-400  border-green-500/20',
    purple: 'bg-purple-500/10 text-purple-400 border-purple-500/20',
    orange: 'bg-orange-500/10 text-orange-400 border-orange-500/20',
  };

  const statusColor: Record<string, string> = {
    sent:   'text-green-400',
    failed: 'text-red-400',
  };

  const channelLabel: Record<string, string> = {
    email: '✉️ E-mail',
    whatsapp: '💬 WhatsApp',
  };

  const templateLabel: Record<string, string> = {
    welcome: 'Boas-vindas',
    lesson_reminder: 'Lembrete de aula',
    invoice: 'Cobrança',
    invoice_reminder: 'Atraso',
    payment_confirmation: 'Pagamento',
    contract_renewal: 'Contrato',
    trial_expiring: 'Trial expirando',
    announcement: 'Comunicado (escola)',
    platform_payment_failed: 'Pagamento Bazarof',
    platform_welcome: 'Boas-vindas Bazarof',
    platform_broadcast: 'Comunicado Bazarof',
  };

  // ---------------------------------------------------------------------------
  // Carregamento
  // ---------------------------------------------------------------------------

  onMount(async () => {
    await Promise.all([loadTemplates(), loadLogs()]);
  });

  async function loadTemplates() {
    loading = true;
    error = '';
    try {
      templates = await adminApi.get<GlobalTemplate[]>('/api/v1/admin/notification-templates');
      for (const t of templates) {
        expanded[t.event_type] = false;
        activeTab[t.event_type] = 'email';
        editorTab[t.event_type] = 'html';
        drafts[t.event_type] = {
          email_enabled: t.email_enabled,
          whatsapp_enabled: t.whatsapp_enabled,
          custom_email_subject: t.custom_email_subject,
          custom_email_html: t.custom_email_html ?? '',
          custom_whatsapp_text: t.custom_whatsapp_text,
        };
      }
    } catch (e: any) {
      error = e.message ?? 'Erro ao carregar templates.';
    } finally {
      loading = false;
    }
  }

  async function loadLogs() {
    logsLoading = true;
    try {
      const params = new URLSearchParams();
      if (logFilter.template) params.set('template', logFilter.template);
      if (logFilter.channel)  params.set('channel',  logFilter.channel);
      if (logFilter.only_failed) params.set('only_failed', 'true');
      params.set('skip', String(logsPage * LOGS_LIMIT));
      params.set('limit', String(LOGS_LIMIT));
      const resp = await adminApi.get<{ items: NotificationLog[]; has_more: boolean }>(`/api/v1/admin/notification-logs?${params}`);
      logs = resp.items;
      logsHasMore = resp.has_more;
    } catch { /* silencia */ } finally {
      logsLoading = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Ações
  // ---------------------------------------------------------------------------

  async function saveTemplate(event_type: string) {
    saving[event_type] = true;
    feedback[event_type] = { ok: false, msg: '' };
    try {
      const d = drafts[event_type];
      await adminApi.patch(`/api/v1/admin/notification-templates/${event_type}`, {
        email_enabled: d.email_enabled,
        whatsapp_enabled: d.whatsapp_enabled,
        custom_email_subject: d.custom_email_subject,
        custom_email_html: d.custom_email_html || null,
        custom_whatsapp_text: d.custom_whatsapp_text,
      });
      // Atualiza template local
      const idx = templates.findIndex(t => t.event_type === event_type);
      if (idx >= 0) templates[idx] = { ...templates[idx], ...d } as GlobalTemplate;
      templates = [...templates];
      feedback[event_type] = { ok: true, msg: 'Salvo com sucesso!' };
    } catch (e: any) {
      feedback[event_type] = { ok: false, msg: e.message ?? 'Erro ao salvar.' };
    } finally {
      saving[event_type] = false;
      setTimeout(() => { feedback[event_type] = { ok: false, msg: '' }; }, 3000);
    }
  }

  async function sendTestEmail(event_type: string) {
    if (!testEmail) return;
    testingEmail[event_type] = true;
    feedback[event_type] = { ok: false, msg: '' };
    try {
      await adminApi.post(`/api/v1/admin/notification-templates/${event_type}/test-email`, { email: testEmail });
      feedback[event_type] = { ok: true, msg: `E-mail de teste enviado para ${testEmail}` };
    } catch (e: any) {
      feedback[event_type] = { ok: false, msg: e.message ?? 'Falha ao enviar.' };
    } finally {
      testingEmail[event_type] = false;
      setTimeout(() => { feedback[event_type] = { ok: false, msg: '' }; }, 4000);
    }
  }

  async function sendTestWa(event_type: string) {
    if (!testPhone) return;
    testingWa[event_type] = true;
    feedback[event_type] = { ok: false, msg: '' };
    try {
      await adminApi.post(`/api/v1/admin/notification-templates/${event_type}/test-whatsapp`, { phone: testPhone });
      feedback[event_type] = { ok: true, msg: `WhatsApp de teste enviado para ${testPhone}` };
    } catch (e: any) {
      feedback[event_type] = { ok: false, msg: e.message ?? 'Falha ao enviar.' };
    } finally {
      testingWa[event_type] = false;
      setTimeout(() => { feedback[event_type] = { ok: false, msg: '' }; }, 4000);
    }
  }

  function insertVar(event_type: string, field: 'subject' | 'html' | 'whatsapp', key: string) {
    const token = `{${key}}`;
    const d = drafts[event_type];
    if (field === 'subject') {
      drafts[event_type] = { ...d, custom_email_subject: (d.custom_email_subject ?? '') + token };
    } else if (field === 'html') {
      drafts[event_type] = { ...d, custom_email_html: (d.custom_email_html ?? '') + token };
    } else {
      drafts[event_type] = { ...d, custom_whatsapp_text: (d.custom_whatsapp_text ?? '') + token };
    }
  }

  function formatDate(iso: string) {
    return new Date(iso).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  }
</script>

<svelte:head>
  <title>Notificações — Painel Admin</title>
</svelte:head>

<div class="min-h-screen bg-gray-950 p-6 text-gray-100">

  <!-- Cabeçalho -->
  <div class="mb-6 flex items-start justify-between gap-4">
    <div>
      <h1 class="text-2xl font-bold text-white">Notificações</h1>
      <p class="mt-1 text-sm text-gray-400">Gerencie os templates de e-mail e WhatsApp enviados para os alunos de todas as escolas.</p>
    </div>
    <button
      on:click={openBroadcast}
      class="flex flex-shrink-0 items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700"
    >
      <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4" />
      </svg>
      Novo comunicado
    </button>
  </div>

  <!-- Modal: comunicado a todas as escolas -->
  {#if showBroadcast}
    <!-- svelte-ignore a11y-click-events-have-key-events a11y-no-static-element-interactions -->
    <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" on:click={() => (showBroadcast = false)}>
      <div class="w-full max-w-lg rounded-2xl border border-gray-800 bg-gray-900 p-6" on:click|stopPropagation>
        <div class="mb-4 flex items-center justify-between">
          <h2 class="text-lg font-bold text-white">Comunicado para todas as escolas</h2>
          <button on:click={() => (showBroadcast = false)} class="text-gray-400 hover:text-white">✕</button>
        </div>

        <div class="mb-3 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-300">
          Isto será enviado a <strong>todas as escolas ativas</strong> da plataforma.
        </div>

        <label class="mb-1 block text-xs font-medium text-gray-400">Assunto *</label>
        <input
          bind:value={bcSubject} maxlength="200" placeholder="Ex.: Nova funcionalidade disponível"
          class="mb-3 w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white placeholder-gray-500 focus:border-indigo-500 focus:outline-none"
        />

        <label class="mb-1 block text-xs font-medium text-gray-400">Mensagem *</label>
        <textarea
          bind:value={bcBody} rows="6" maxlength="5000" placeholder="Escreva o comunicado..."
          class="mb-3 w-full resize-y rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm leading-relaxed text-white placeholder-gray-500 focus:border-indigo-500 focus:outline-none"
        ></textarea>

        <div class="mb-4 flex gap-3">
          <label class="flex cursor-pointer items-center gap-2 text-sm text-gray-300">
            <input type="checkbox" bind:checked={bcEmail} class="accent-indigo-500" /> E-mail
          </label>
          <label class="flex cursor-pointer items-center gap-2 text-sm text-gray-300">
            <input type="checkbox" bind:checked={bcWhatsApp} class="accent-indigo-500" /> WhatsApp
          </label>
        </div>

        {#if bcFeedback}
          <div class="mb-3 rounded-lg px-3 py-2 text-sm {bcFeedback.ok ? 'bg-green-900/30 text-green-300' : 'bg-red-900/30 text-red-300'}">
            {bcFeedback.msg}
          </div>
        {/if}

        <div class="flex justify-end gap-2">
          <button on:click={() => (showBroadcast = false)} class="rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-300 hover:bg-gray-800">Fechar</button>
          <button
            on:click={sendBroadcast}
            disabled={bcSending}
            class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-40"
          >
            {bcSending ? 'Enviando…' : 'Enviar a todas'}
          </button>
        </div>
      </div>
    </div>
  {/if}

  {#if loading}
    <div class="flex justify-center py-20">
      <div class="h-8 w-8 animate-spin rounded-full border-4 border-indigo-500 border-t-transparent"></div>
    </div>

  {:else if error}
    <div class="rounded-lg bg-red-900/30 border border-red-700 p-4 text-red-300">{error}</div>

  {:else}

    <!-- Campos de teste globais -->
    <div class="mb-6 flex flex-wrap gap-3 rounded-xl border border-gray-800 bg-gray-900 p-4">
      <div class="flex-1 min-w-48">
        <label class="block text-xs font-medium text-gray-400 mb-1">E-mail para teste</label>
        <input
          bind:value={testEmail}
          type="email"
          placeholder="seu@email.com"
          class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white placeholder-gray-500 focus:border-indigo-500 focus:outline-none"
        />
      </div>
      <div class="flex-1 min-w-48">
        <label class="block text-xs font-medium text-gray-400 mb-1">Telefone para teste (WhatsApp)</label>
        <input
          bind:value={testPhone}
          type="tel"
          placeholder="5511999990000"
          class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white placeholder-gray-500 focus:border-indigo-500 focus:outline-none"
        />
      </div>
      <div class="flex items-end">
        <p class="text-xs text-gray-500">Use os botões "Enviar teste" em cada template abaixo.</p>
      </div>
    </div>

    <!-- Cards de templates -->
    <div class="space-y-3">
      {#each templates as tpl (tpl.event_type)}
        {@const d = drafts[tpl.event_type]}
        {@const isOpen = expanded[tpl.event_type]}
        {@const fb = feedback[tpl.event_type]}
        {@const badgeClass = colorMap[tpl.color] ?? colorMap.indigo}

        <div class="rounded-xl border border-gray-800 bg-gray-900 overflow-hidden">

          <!-- Header do card -->
          <button
            class="w-full flex items-center gap-4 px-5 py-4 text-left hover:bg-gray-800/50 transition-colors"
            on:click={() => expanded[tpl.event_type] = !isOpen}
          >
            <span class="text-2xl">{tpl.icon}</span>
            <div class="flex-1">
              <div class="flex items-center gap-2 flex-wrap">
                <span class="font-semibold text-white">{tpl.label}</span>
                <span class="rounded-full border px-2 py-0.5 text-xs {badgeClass}">{tpl.event_type}</span>
                {#if d?.email_enabled}
                  <span class="text-xs text-green-400">✉️ E-mail ativo</span>
                {/if}
                {#if d?.whatsapp_enabled}
                  <span class="text-xs text-green-400">💬 WhatsApp ativo</span>
                {/if}
              </div>
              <p class="mt-0.5 text-sm text-gray-400">{tpl.description}</p>
            </div>
            <svg
              class="h-5 w-5 text-gray-500 transition-transform {isOpen ? 'rotate-180' : ''}"
              fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"
            >
              <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
            </svg>
          </button>

          {#if isOpen}
            <div class="border-t border-gray-800 p-5 space-y-5">

              <!-- Toggles de canal -->
              <div class="flex flex-wrap gap-6">
                <label class="flex items-center gap-2 cursor-pointer select-none">
                  <input type="checkbox" bind:checked={drafts[tpl.event_type].email_enabled} class="sr-only" />
                  <div
                    class="relative h-5 w-9 rounded-full transition-colors {d?.email_enabled ? 'bg-indigo-600' : 'bg-gray-700'}"
                    role="switch" aria-checked={d?.email_enabled}
                    on:click={() => drafts[tpl.event_type] = { ...d, email_enabled: !d?.email_enabled }}
                    on:keydown={(e) => e.key === 'Enter' && (drafts[tpl.event_type] = { ...d, email_enabled: !d?.email_enabled })}
                    tabindex="0"
                  >
                    <span class="absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-transform {d?.email_enabled ? 'left-4' : 'left-0.5'}"></span>
                  </div>
                  <span class="text-sm text-gray-300">E-mail ativo</span>
                </label>

                <label class="flex items-center gap-2 cursor-pointer select-none">
                  <div
                    class="relative h-5 w-9 rounded-full transition-colors {d?.whatsapp_enabled ? 'bg-green-600' : 'bg-gray-700'}"
                    role="switch" aria-checked={d?.whatsapp_enabled}
                    on:click={() => drafts[tpl.event_type] = { ...d, whatsapp_enabled: !d?.whatsapp_enabled }}
                    on:keydown={(e) => e.key === 'Enter' && (drafts[tpl.event_type] = { ...d, whatsapp_enabled: !d?.whatsapp_enabled })}
                    tabindex="0"
                  >
                    <span class="absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-transform {d?.whatsapp_enabled ? 'left-4' : 'left-0.5'}"></span>
                  </div>
                  <span class="text-sm text-gray-300">WhatsApp ativo</span>
                </label>
              </div>

              <!-- Variáveis disponíveis -->
              <div>
                <p class="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">Variáveis disponíveis</p>
                <div class="flex flex-wrap gap-2">
                  {#each tpl.variables as v}
                    <div class="group relative">
                      <button
                        class="rounded border border-gray-700 bg-gray-800 px-2 py-1 text-xs text-indigo-300 hover:border-indigo-500 hover:bg-indigo-900/30 transition-colors font-mono"
                        title="{v.desc} — clique para inserir no campo ativo"
                        on:click={() => insertVar(tpl.event_type, activeTab[tpl.event_type] === 'whatsapp' ? 'whatsapp' : editorTab[tpl.event_type] === 'html' ? 'html' : 'subject', v.key)}
                      >
                        {'{' + v.key + '}'}
                      </button>
                      <div class="absolute bottom-full left-0 mb-1 hidden w-max max-w-48 rounded bg-gray-700 px-2 py-1 text-xs text-gray-200 shadow group-hover:block z-10">
                        {v.desc}
                      </div>
                    </div>
                  {/each}
                </div>
              </div>

              <!-- Abas E-mail / WhatsApp -->
              <div class="border-b border-gray-800 flex gap-1">
                {#each ['email', 'whatsapp'] as tab}
                  <button
                    class="px-4 py-2 text-sm font-medium transition-colors border-b-2 -mb-px
                      {activeTab[tpl.event_type] === tab
                        ? 'border-indigo-500 text-indigo-400'
                        : 'border-transparent text-gray-500 hover:text-gray-300'}"
                    on:click={() => activeTab[tpl.event_type] = tab}
                  >
                    {tab === 'email' ? '✉️ E-mail' : '💬 WhatsApp'}
                  </button>
                {/each}
              </div>

              <!-- Conteúdo da aba E-mail -->
              {#if activeTab[tpl.event_type] === 'email'}
                <div class="space-y-4">
                  <!-- Assunto -->
                  <div>
                    <label class="block text-xs font-medium text-gray-400 mb-1">Assunto</label>
                    <input
                      type="text"
                      bind:value={drafts[tpl.event_type].custom_email_subject}
                      class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white placeholder-gray-500 focus:border-indigo-500 focus:outline-none"
                      placeholder="Assunto do e-mail..."
                    />
                  </div>

                  <!-- Editor HTML / Preview -->
                  <div>
                    <div class="flex items-center justify-between mb-2">
                      <label class="text-xs font-medium text-gray-400">Corpo do e-mail (HTML)</label>
                      <div class="flex rounded-lg border border-gray-700 overflow-hidden">
                        {#each ['html', 'preview'] as tab}
                          <button
                            class="px-3 py-1 text-xs font-medium transition-colors
                              {editorTab[tpl.event_type] === tab
                                ? 'bg-gray-700 text-white'
                                : 'text-gray-400 hover:text-gray-200'}"
                            on:click={() => editorTab[tpl.event_type] = tab}
                          >
                            {tab === 'html' ? 'Código' : 'Preview'}
                          </button>
                        {/each}
                      </div>
                    </div>

                    {#if editorTab[tpl.event_type] === 'html'}
                      <textarea
                        bind:value={drafts[tpl.event_type].custom_email_html}
                        rows="12"
                        placeholder="Deixe vazio para usar o template padrão do sistema..."
                        class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2.5 font-mono text-sm text-green-300 placeholder-gray-600 focus:border-indigo-500 focus:outline-none resize-y"
                      ></textarea>
                      <p class="mt-1 text-xs text-gray-600">Deixe em branco para usar o HTML padrão. Use variáveis como <code class="text-indigo-400">{'{'+'nome_aluno'+'}'}</code>.</p>
                    {:else}
                      <div class="rounded-lg border border-gray-700 bg-white overflow-auto" style="height: 300px;">
                        {#if drafts[tpl.event_type].custom_email_html}
                          <iframe
                            srcdoc={drafts[tpl.event_type].custom_email_html ?? ''}
                            class="w-full h-full border-0"
                            title="Preview do e-mail"
                            sandbox=""
                          ></iframe>
                        {:else}
                          <div class="flex items-center justify-center h-full text-gray-400 text-sm">
                            Sem HTML customizado — o sistema usa o template padrão.
                          </div>
                        {/if}
                      </div>
                    {/if}
                  </div>

                  <!-- Teste de e-mail -->
                  <div class="flex items-center gap-3">
                    <button
                      disabled={testingEmail[tpl.event_type] || !testEmail}
                      on:click={() => sendTestEmail(tpl.event_type)}
                      class="flex items-center gap-2 rounded-lg bg-gray-700 px-4 py-2 text-sm font-medium text-white transition hover:bg-gray-600 disabled:opacity-40"
                    >
                      {#if testingEmail[tpl.event_type]}
                        <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
                      {:else}
                        ✉️
                      {/if}
                      Enviar e-mail de teste
                    </button>
                    {#if !testEmail}
                      <span class="text-xs text-gray-500">Preencha o e-mail para teste acima.</span>
                    {:else}
                      <span class="text-xs text-gray-500">Usa o template salvo, não o rascunho atual.</span>
                    {/if}
                  </div>
                </div>
              {/if}

              <!-- Conteúdo da aba WhatsApp -->
              {#if activeTab[tpl.event_type] === 'whatsapp'}
                <div class="space-y-4">
                  <div class="grid grid-cols-1 gap-4 lg:grid-cols-2">
                    <!-- Editor de texto -->
                    <div>
                      <label class="block text-xs font-medium text-gray-400 mb-1">Mensagem</label>
                      <textarea
                        bind:value={drafts[tpl.event_type].custom_whatsapp_text}
                        rows="10"
                        placeholder="Texto da mensagem WhatsApp..."
                        class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2.5 text-sm text-white placeholder-gray-600 focus:border-indigo-500 focus:outline-none resize-none"
                      ></textarea>
                      <p class="mt-1 text-xs text-gray-600">Use *negrito*, _itálico_. Suporta emojis.</p>
                    </div>

                    <!-- Preview estilo WhatsApp -->
                    <div>
                      <p class="text-xs font-medium text-gray-400 mb-1">Preview</p>
                      <div class="rounded-xl bg-[#0b1e2d] p-4 min-h-48">
                        <div class="inline-block max-w-xs rounded-lg bg-[#1a2e3b] p-3 text-sm text-gray-100 shadow leading-relaxed whitespace-pre-wrap">
                          {drafts[tpl.event_type].custom_whatsapp_text || ''}
                        </div>
                        <div class="mt-1 text-right text-xs text-gray-600">
                          {new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}
                        </div>
                      </div>
                    </div>
                  </div>

                  <!-- Teste de WhatsApp -->
                  <div class="flex items-center gap-3">
                    <button
                      disabled={testingWa[tpl.event_type] || !testPhone}
                      on:click={() => sendTestWa(tpl.event_type)}
                      class="flex items-center gap-2 rounded-lg bg-green-800 px-4 py-2 text-sm font-medium text-white transition hover:bg-green-700 disabled:opacity-40"
                    >
                      {#if testingWa[tpl.event_type]}
                        <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
                      {:else}
                        💬
                      {/if}
                      Enviar WhatsApp de teste
                    </button>
                    {#if !testPhone}
                      <span class="text-xs text-gray-500">Preencha o telefone para teste acima.</span>
                    {:else}
                      <span class="text-xs text-gray-500">Usa o template salvo, não o rascunho atual.</span>
                    {/if}
                  </div>
                </div>
              {/if}

              <!-- Feedback + Salvar -->
              <div class="flex items-center justify-between border-t border-gray-800 pt-4">
                <div>
                  {#if fb?.msg}
                    <p class="text-sm {fb.ok ? 'text-green-400' : 'text-red-400'}">{fb.msg}</p>
                  {:else}
                    <p class="text-xs text-gray-600">Última atualização: {formatDate(tpl.updated_at)}</p>
                  {/if}
                </div>
                <button
                  disabled={saving[tpl.event_type]}
                  on:click={() => saveTemplate(tpl.event_type)}
                  class="flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
                >
                  {#if saving[tpl.event_type]}
                    <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
                    Salvando...
                  {:else}
                    Salvar
                  {/if}
                </button>
              </div>

            </div>
          {/if}
        </div>
      {/each}
    </div>

    <!-- Logs de envio -->
    <div class="mt-10">
      <h2 class="mb-4 text-lg font-bold text-white">Logs de envio</h2>

      <!-- Filtros -->
      <div class="mb-4 flex flex-wrap gap-3 rounded-xl border border-gray-800 bg-gray-900 p-4">
        <select
          bind:value={logFilter.template}
          on:change={() => { logsPage = 0; loadLogs(); }}
          class="rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-gray-200 focus:outline-none"
        >
          <option value="">Todos os templates</option>
          {#each Object.entries(templateLabel) as [k, v]}
            <option value={k}>{v}</option>
          {/each}
        </select>

        <select
          bind:value={logFilter.channel}
          on:change={() => { logsPage = 0; loadLogs(); }}
          class="rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-gray-200 focus:outline-none"
        >
          <option value="">Todos os canais</option>
          <option value="email">E-mail</option>
          <option value="whatsapp">WhatsApp</option>
        </select>

        <label class="flex items-center gap-2 cursor-pointer select-none">
          <input
            type="checkbox"
            bind:checked={logFilter.only_failed}
            on:change={() => { logsPage = 0; loadLogs(); }}
            class="rounded border-gray-600 bg-gray-800 text-red-500"
          />
          <span class="text-sm text-gray-300">Apenas falhas</span>
        </label>

        <button
          on:click={() => { logsPage = 0; loadLogs(); }}
          class="rounded-lg bg-gray-700 px-3 py-2 text-sm text-gray-200 hover:bg-gray-600 transition"
        >
          🔄 Atualizar
        </button>
      </div>

      <!-- Tabela de logs -->
      <div class="overflow-hidden rounded-xl border border-gray-800">
        {#if logsLoading}
          <div class="flex justify-center py-10">
            <div class="h-6 w-6 animate-spin rounded-full border-4 border-indigo-500 border-t-transparent"></div>
          </div>
        {:else if logs.length === 0}
          <div class="py-10 text-center text-sm text-gray-500">Nenhum log encontrado.</div>
        {:else}
          <table class="w-full text-sm">
            <thead>
              <tr class="border-b border-gray-800 bg-gray-900">
                <th class="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">Data</th>
                <th class="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">Escola</th>
                <th class="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">Template</th>
                <th class="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">Canal</th>
                <th class="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">Destinatário</th>
                <th class="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">Status</th>
              </tr>
            </thead>
            <tbody>
              {#each logs as log, i}
                <tr class="border-b border-gray-800/50 {i % 2 === 0 ? 'bg-gray-900' : 'bg-gray-950'} hover:bg-gray-800/40">
                  <td class="px-4 py-2.5 text-gray-400 whitespace-nowrap">{formatDate(log.sent_at)}</td>
                  <td class="px-4 py-2.5 text-gray-300">{log.tenant_name}</td>
                  <td class="px-4 py-2.5 text-gray-300">{templateLabel[log.template] ?? log.template}</td>
                  <td class="px-4 py-2.5 text-gray-300">{channelLabel[log.channel] ?? log.channel}</td>
                  <td class="px-4 py-2.5 text-gray-400 font-mono text-xs">
                    {log.recipient_email ?? log.recipient_phone ?? '—'}
                  </td>
                  <td class="px-4 py-2.5">
                    <span class="font-medium {statusColor[log.status] ?? 'text-gray-400'}">
                      {log.status === 'sent' ? '✓ Enviado' : '✗ Falha'}
                    </span>
                    {#if log.error_detail}
                      <p class="text-xs text-red-500 mt-0.5 max-w-48 truncate" title={log.error_detail}>{log.error_detail}</p>
                    {/if}
                  </td>
                </tr>
              {/each}
            </tbody>
          </table>

          <!-- Paginação -->
          <div class="flex items-center justify-between border-t border-gray-800 bg-gray-900 px-4 py-3">
            <button
              disabled={logsPage === 0}
              on:click={() => { logsPage--; loadLogs(); }}
              class="rounded px-3 py-1.5 text-sm text-gray-400 hover:bg-gray-700 disabled:opacity-30"
            >← Anterior</button>
            <span class="text-xs text-gray-500">Página {logsPage + 1}</span>
            <button
              disabled={!logsHasMore}
              on:click={() => { logsPage++; loadLogs(); }}
              class="rounded px-3 py-1.5 text-sm text-gray-400 hover:bg-gray-700 disabled:opacity-30"
            >Próxima →</button>
          </div>
        {/if}
      </div>
    </div>

  {/if}
</div>
