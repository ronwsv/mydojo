<script lang="ts">
  import { onMount } from 'svelte';
  import {
    getNotificationConfigs,
    updateNotificationConfig,
    testNotificationEmail,
    testNotificationWhatsApp,
    TEMPLATE_LABELS,
    TEMPLATE_VARS,
    type NotificationConfig,
    type NotificationTemplate,
  } from '$lib/api/notifications';
  import { currentUser } from '$lib/stores/auth';

  // ---------------------------------------------------------------------------
  // State
  // ---------------------------------------------------------------------------

  let configs: NotificationConfig[] = [];
  let error = '';
  let loading = true;

  // Track which card has its custom template section expanded
  let expanded: Partial<Record<NotificationTemplate, { email: boolean; whatsapp: boolean }>> = {};

  // Saving state per event_type
  let saving: Partial<Record<NotificationTemplate, boolean>> = {};
  let saveMsg: Partial<Record<NotificationTemplate, string>> = {};

  // Test send
  let testEmail = '';
  let testPhone = '';
  let testing: Partial<Record<string, boolean>> = {};
  let testResult: Partial<Record<string, string>> = {};

  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  onMount(async () => {
    try {
      configs = await getNotificationConfigs();
    } catch (err: any) {
      error = err.message ?? 'Erro ao carregar configurações.';
    } finally {
      loading = false;
    }
  });

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------

  function getConfig(et: NotificationTemplate): NotificationConfig | undefined {
    return configs.find(c => c.event_type === et);
  }

  function isExpanded(et: NotificationTemplate, channel: 'email' | 'whatsapp'): boolean {
    return expanded[et]?.[channel] ?? false;
  }

  function toggleExpanded(et: NotificationTemplate, channel: 'email' | 'whatsapp') {
    if (!expanded[et]) expanded[et] = { email: false, whatsapp: false };
    expanded[et]![channel] = !expanded[et]![channel];
    expanded = { ...expanded };
  }

  // ---------------------------------------------------------------------------
  // Toggle channel
  // ---------------------------------------------------------------------------

  async function toggleChannel(et: NotificationTemplate, channel: 'email_enabled' | 'whatsapp_enabled') {
    const cfg = getConfig(et);
    if (!cfg) return;
    const newVal = !cfg[channel];
    try {
      const updated = await updateNotificationConfig(et, { [channel]: newVal });
      configs = configs.map(c => c.event_type === et ? updated : c);
    } catch (err: any) {
      error = err?.message ?? 'Erro ao salvar.';
    }
  }

  // ---------------------------------------------------------------------------
  // Update local field (workaround: {@const} não aceita bind:value)
  // ---------------------------------------------------------------------------

  function updateField(et: NotificationTemplate, field: keyof NotificationConfig, value: string) {
    configs = configs.map(c => c.event_type === et ? { ...c, [field]: value } : c);
  }

  // ---------------------------------------------------------------------------
  // Save custom template
  // ---------------------------------------------------------------------------

  async function saveTemplate(et: NotificationTemplate) {
    const cfg = getConfig(et);
    if (!cfg) return;
    saving[et] = true;
    saveMsg[et] = '';
    try {
      const updated = await updateNotificationConfig(et, {
        custom_email_subject: cfg.custom_email_subject || null,
        custom_email_html: cfg.custom_email_html || null,
        custom_whatsapp_text: cfg.custom_whatsapp_text || null,
      });
      configs = configs.map(c => c.event_type === et ? updated : c);
      saveMsg[et] = 'Salvo!';
    } catch (err: any) {
      saveMsg[et] = err?.message ?? 'Erro ao salvar.';
    } finally {
      saving[et] = false;
      saveMsg = { ...saveMsg };
    }
    setTimeout(() => { saveMsg[et] = ''; saveMsg = { ...saveMsg }; }, 3000);
  }

  // ---------------------------------------------------------------------------
  // Test send
  // ---------------------------------------------------------------------------

  async function sendTestEmail(et: NotificationTemplate) {
    if (!testEmail) return;
    const key = `${et}_email`;
    testing[key] = true;
    testResult[key] = '';
    try {
      const r = await testNotificationEmail(et, testEmail);
      testResult[key] = r.sent ? 'Enviado!' : `Falhou: ${r.error}`;
    } catch (err: any) {
      testResult[key] = err?.message ?? 'Erro ao enviar.';
    } finally {
      testing[key] = false;
      testing = { ...testing };
      testResult = { ...testResult };
    }
  }

  async function sendTestWhatsApp(et: NotificationTemplate) {
    if (!testPhone) return;
    const key = `${et}_wa`;
    testing[key] = true;
    testResult[key] = '';
    try {
      const r = await testNotificationWhatsApp(et, testPhone);
      testResult[key] = r.sent ? 'Enviado!' : `Falhou: ${r.error}`;
    } catch (err: any) {
      testResult[key] = err?.message ?? 'Erro ao enviar.';
    } finally {
      testing[key] = false;
      testing = { ...testing };
      testResult = { ...testResult };
    }
  }

  // List of all event types in display order
  const EVENT_TYPES: NotificationTemplate[] = [
    'welcome',
    'lesson_reminder',
    'invoice',
    'invoice_reminder',
    'payment_confirmation',
    'contract_renewal',
  ];
</script>

<div class="p-6 md:p-8">
  <div class="mb-2">
    <a href="/app/settings" class="text-sm text-indigo-400 hover:underline">← Configurações</a>
  </div>
  <h1 class="mb-1 text-2xl font-bold text-white">Notificações</h1>
  <p class="mb-6 text-sm text-gray-500">Configure os canais e personalize os textos enviados para seus alunos.</p>

  {#if error}
    <p class="mb-4 rounded-lg bg-red-900/40 px-4 py-3 text-sm text-red-300">{error}</p>
  {/if}

  {#if loading}
    <div class="flex items-center gap-2 text-gray-400">
      <div class="h-5 w-5 animate-spin rounded-full border-2 border-indigo-500 border-t-transparent"></div>
      Carregando…
    </div>
  {:else}
    <!-- Test send addresses -->
    <div class="mb-6 rounded-xl border border-gray-800 bg-gray-900 p-5">
      <p class="mb-3 text-sm font-semibold text-gray-300">Endereços para teste</p>
      <div class="flex flex-wrap gap-4">
        <div class="flex-1 min-w-48">
          <label class="mb-1 block text-xs text-gray-500">E-mail de teste</label>
          <input
            type="email"
            bind:value={testEmail}
            placeholder="seu@email.com"
            class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white placeholder-gray-600 focus:border-indigo-500 focus:outline-none"
          />
        </div>
        <div class="flex-1 min-w-48">
          <label class="mb-1 block text-xs text-gray-500">Telefone para teste (WhatsApp)</label>
          <input
            type="tel"
            bind:value={testPhone}
            placeholder="11999998888"
            class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white placeholder-gray-600 focus:border-indigo-500 focus:outline-none"
          />
        </div>
      </div>
    </div>

    <!-- Cards por evento -->
    <div class="space-y-4">
      {#each EVENT_TYPES as et}
        {@const cfg = getConfig(et)}
        {#if cfg}
          <div class="rounded-xl border border-gray-800 bg-gray-900">
            <!-- Header -->
            <div class="flex items-center gap-4 p-5">
              <div class="flex-1">
                <p class="font-semibold text-white">{TEMPLATE_LABELS[et]}</p>
                <div class="mt-1 flex flex-wrap gap-1">
                  {#each TEMPLATE_VARS[et] as v}
                    <code class="rounded bg-gray-800 px-1.5 py-0.5 text-xs text-indigo-300">{v}</code>
                  {/each}
                </div>
              </div>

              <!-- Channel toggles -->
              <div class="flex items-center gap-4">
                <label class="flex cursor-pointer items-center gap-2 text-sm">
                  <button
                    type="button"
                    on:click={() => toggleChannel(et, 'email_enabled')}
                    class="relative inline-flex h-5 w-9 items-center rounded-full transition-colors {cfg.email_enabled ? 'bg-indigo-600' : 'bg-gray-700'}"
                  >
                    <span class="inline-block h-3.5 w-3.5 transform rounded-full bg-white transition-transform {cfg.email_enabled ? 'translate-x-4' : 'translate-x-1'}"></span>
                  </button>
                  <span class="text-gray-400">E-mail</span>
                </label>

                <label class="flex cursor-pointer items-center gap-2 text-sm">
                  <button
                    type="button"
                    on:click={() => toggleChannel(et, 'whatsapp_enabled')}
                    class="relative inline-flex h-5 w-9 items-center rounded-full transition-colors {cfg.whatsapp_enabled ? 'bg-green-600' : 'bg-gray-700'}"
                  >
                    <span class="inline-block h-3.5 w-3.5 transform rounded-full bg-white transition-transform {cfg.whatsapp_enabled ? 'translate-x-4' : 'translate-x-1'}"></span>
                  </button>
                  <span class="text-gray-400">WhatsApp</span>
                </label>
              </div>
            </div>

            <!-- Email template section -->
            <div class="border-t border-gray-800">
              <button
                type="button"
                on:click={() => toggleExpanded(et, 'email')}
                class="flex w-full items-center justify-between px-5 py-3 text-left text-sm text-gray-400 hover:text-gray-200"
              >
                <span>Template de e-mail {cfg.custom_email_html ? '(personalizado)' : '(padrão)'}</span>
                <span class="text-xs">{isExpanded(et, 'email') ? '▲' : '▼'}</span>
              </button>

              {#if isExpanded(et, 'email')}
                <div class="space-y-3 px-5 pb-5">
                  <div>
                    <label class="mb-1 block text-xs text-gray-500">Assunto</label>
                    <input
                      type="text"
                      value={cfg.custom_email_subject ?? ''}
                      on:input={e => updateField(et, 'custom_email_subject', e.currentTarget.value)}
                      placeholder="Deixe em branco para usar o padrão"
                      class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white placeholder-gray-600 focus:border-indigo-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label class="mb-1 block text-xs text-gray-500">HTML do corpo</label>
                    <textarea
                      value={cfg.custom_email_html ?? ''}
                      on:input={e => updateField(et, 'custom_email_html', e.currentTarget.value)}
                      rows="8"
                      placeholder="HTML completo do email. Deixe em branco para usar o template padrão."
                      class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 font-mono text-xs text-white placeholder-gray-600 focus:border-indigo-500 focus:outline-none"
                    ></textarea>
                  </div>
                  <div class="flex items-center gap-3">
                    <button
                      on:click={() => saveTemplate(et)}
                      disabled={saving[et]}
                      class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
                    >
                      {saving[et] ? 'Salvando…' : 'Salvar template'}
                    </button>
                    <button
                      on:click={() => sendTestEmail(et)}
                      disabled={!testEmail || testing[`${et}_email`]}
                      class="rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-300 hover:border-indigo-500 hover:text-white disabled:opacity-40"
                    >
                      {testing[`${et}_email`] ? 'Enviando…' : 'Enviar teste'}
                    </button>
                    {#if saveMsg[et]}
                      <span class="text-xs {saveMsg[et]?.includes('Salvo') ? 'text-green-400' : 'text-red-400'}">{saveMsg[et]}</span>
                    {/if}
                    {#if testResult[`${et}_email`]}
                      <span class="text-xs {testResult[`${et}_email`]?.startsWith('Enviado') ? 'text-green-400' : 'text-red-400'}">{testResult[`${et}_email`]}</span>
                    {/if}
                  </div>
                </div>
              {/if}
            </div>

            <!-- WhatsApp template section -->
            <div class="border-t border-gray-800">
              <button
                type="button"
                on:click={() => toggleExpanded(et, 'whatsapp')}
                class="flex w-full items-center justify-between px-5 py-3 text-left text-sm text-gray-400 hover:text-gray-200"
              >
                <span>Template WhatsApp {cfg.custom_whatsapp_text ? '(personalizado)' : '(padrão)'}</span>
                <span class="text-xs">{isExpanded(et, 'whatsapp') ? '▲' : '▼'}</span>
              </button>

              {#if isExpanded(et, 'whatsapp')}
                <div class="space-y-3 px-5 pb-5">
                  <div>
                    <label class="mb-1 block text-xs text-gray-500">Texto (suporta *negrito*, _itálico_)</label>
                    <textarea
                      value={cfg.custom_whatsapp_text ?? ''}
                      on:input={e => updateField(et, 'custom_whatsapp_text', e.currentTarget.value)}
                      rows="6"
                      placeholder="Texto da mensagem. Deixe em branco para usar o template padrão."
                      class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 font-mono text-xs text-white placeholder-gray-600 focus:border-indigo-500 focus:outline-none"
                    ></textarea>
                  </div>
                  <div class="flex items-center gap-3">
                    <button
                      on:click={() => saveTemplate(et)}
                      disabled={saving[et]}
                      class="rounded-lg bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-600 disabled:opacity-60"
                    >
                      {saving[et] ? 'Salvando…' : 'Salvar template'}
                    </button>
                    <button
                      on:click={() => sendTestWhatsApp(et)}
                      disabled={!testPhone || testing[`${et}_wa`]}
                      class="rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-300 hover:border-green-600 hover:text-white disabled:opacity-40"
                    >
                      {testing[`${et}_wa`] ? 'Enviando…' : 'Enviar teste'}
                    </button>
                    {#if testResult[`${et}_wa`]}
                      <span class="text-xs {testResult[`${et}_wa`]?.startsWith('Enviado') ? 'text-green-400' : 'text-red-400'}">{testResult[`${et}_wa`]}</span>
                    {/if}
                  </div>
                </div>
              {/if}
            </div>
          </div>
        {/if}
      {/each}
    </div>
  {/if}
</div>
