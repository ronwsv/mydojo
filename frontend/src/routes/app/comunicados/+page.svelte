<script lang="ts">
  import { onMount } from 'svelte';
  import {
    sendAnnouncement,
    getWhatsAppAvailability,
    WHATSAPP_UNAVAILABLE_HINT,
    type NotificationChannel,
    type AnnouncementResult,
  } from '$lib/api/notifications';

  let whatsappAvailable = true;
  onMount(() => {
    getWhatsAppAvailability().then((ok) => {
      whatsappAvailable = ok;
      if (!ok) sendWhatsApp = false;
    });
  });

  // Modelos prontos editáveis — o professor escolhe um, ajusta e envia.
  // Não são enviados como estão: preenchem os campos, que ficam editáveis.
  const TEMPLATES: { id: string; label: string; subject: string; body: string }[] = [
    { id: 'blank', label: 'Começar do zero', subject: '', body: '' },
    {
      id: 'reajuste',
      label: 'Reajuste de preço',
      subject: 'Atualização de valores',
      body:
        'Olá! Passando para avisar que, a partir do próximo mês, o valor das mensalidades será reajustado.\n\n' +
        'Esse ajuste é necessário para continuar oferecendo aulas com a mesma qualidade. Qualquer dúvida, é só me chamar.\n\n' +
        'Obrigado(a) pela confiança!',
    },
    {
      id: 'recesso',
      label: 'Recesso / feriado',
      subject: 'Aviso de recesso',
      body:
        'Olá! Informo que não haverá aulas no período de recesso.\n\n' +
        'As aulas retornam normalmente na sequência. Bom descanso a todos!',
    },
    {
      id: 'horario',
      label: 'Mudança de horário',
      subject: 'Mudança na agenda',
      body:
        'Olá! Precisei ajustar alguns horários de aula.\n\n' +
        'Por favor, confira sua agenda no portal do aluno e me avise se o novo horário não funcionar para você.',
    },
    {
      id: 'geral',
      label: 'Aviso geral',
      subject: 'Comunicado',
      body: 'Olá! Tenho um comunicado importante para compartilhar com você:\n\n',
    },
  ];

  let selectedTemplate = 'blank';
  let subject = '';
  let body = '';
  let sendEmail = true;
  let sendWhatsApp = false;

  let sending = false;
  let error = '';
  let result: AnnouncementResult | null = null;

  function applyTemplate() {
    const t = TEMPLATES.find((x) => x.id === selectedTemplate);
    if (t) {
      subject = t.subject;
      body = t.body;
    }
    result = null;
    error = '';
  }

  $: canSend =
    subject.trim().length > 0 && body.trim().length > 0 && (sendEmail || sendWhatsApp) && !sending;

  async function handleSubmit() {
    error = '';
    result = null;
    if (!subject.trim() || !body.trim()) {
      error = 'Preencha o assunto e a mensagem.';
      return;
    }
    if (!sendEmail && !sendWhatsApp) {
      error = 'Escolha ao menos um canal (e-mail ou WhatsApp).';
      return;
    }
    const channels: NotificationChannel[] = [];
    if (sendEmail) channels.push('email');
    if (sendWhatsApp) channels.push('whatsapp');

    sending = true;
    try {
      result = await sendAnnouncement({ subject: subject.trim(), body: body.trim(), channels });
    } catch (e: any) {
      error = e?.message ?? 'Erro ao enviar o comunicado. Tente novamente.';
    } finally {
      sending = false;
    }
  }
</script>

<svelte:head><title>Comunicados — Bazarof</title></svelte:head>

<div class="mx-auto max-w-2xl space-y-6">
  <header>
    <h1 class="text-lg font-bold text-gray-900">Comunicados</h1>
    <p class="text-sm text-gray-500">
      Envie um aviso para todos os seus alunos ativos por e-mail e/ou WhatsApp.
    </p>
  </header>

  <form
    on:submit|preventDefault={handleSubmit}
    class="space-y-5 rounded-2xl bg-white p-6 shadow-sm"
  >
    <!-- Modelo pronto -->
    <div>
      <label for="template" class="block text-sm font-medium text-gray-700">Modelo</label>
      <select
        id="template"
        bind:value={selectedTemplate}
        on:change={applyTemplate}
        class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-900 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
      >
        {#each TEMPLATES as t}
          <option value={t.id}>{t.label}</option>
        {/each}
      </select>
      <p class="mt-1 text-xs text-gray-400">Escolha um modelo e edite livremente antes de enviar.</p>
    </div>

    <!-- Assunto -->
    <div>
      <label for="subject" class="block text-sm font-medium text-gray-700">
        Assunto <span class="text-red-500">*</span>
      </label>
      <input
        id="subject"
        type="text"
        bind:value={subject}
        maxlength="200"
        placeholder="Ex.: Atualização de valores"
        class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-900 placeholder-gray-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
      />
    </div>

    <!-- Mensagem -->
    <div>
      <label for="body" class="block text-sm font-medium text-gray-700">
        Mensagem <span class="text-red-500">*</span>
      </label>
      <textarea
        id="body"
        rows="8"
        bind:value={body}
        maxlength="5000"
        placeholder="Escreva o comunicado que será enviado aos alunos..."
        class="mt-1 w-full resize-y rounded-lg border border-gray-200 px-3 py-2 text-sm leading-relaxed text-gray-900 placeholder-gray-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
      ></textarea>
      <p class="mt-1 text-right text-xs text-gray-400">{body.length}/5000</p>
    </div>

    <!-- Canais -->
    <div>
      <span class="block text-sm font-medium text-gray-700">Enviar por</span>
      <div class="mt-2 flex flex-wrap gap-3">
        <label class="flex cursor-pointer items-center gap-2 rounded-lg border border-gray-200 px-4 py-2.5 text-sm text-gray-700 transition hover:border-gray-300">
          <input type="checkbox" bind:checked={sendEmail} class="accent-blue-600" />
          E-mail
        </label>
        <label
          class="flex items-center gap-2 rounded-lg border border-gray-200 px-4 py-2.5 text-sm text-gray-700 transition {whatsappAvailable ? 'cursor-pointer hover:border-gray-300' : 'cursor-not-allowed opacity-60'}"
          title={whatsappAvailable ? undefined : WHATSAPP_UNAVAILABLE_HINT}
        >
          <input type="checkbox" bind:checked={sendWhatsApp} disabled={!whatsappAvailable} class="accent-blue-600" />
          WhatsApp
          {#if !whatsappAvailable}<span class="text-xs text-amber-700">(indisponível)</span>{/if}
        </label>
      </div>
      <p class="mt-1.5 text-xs text-gray-400">
        Alunos sem o contato do canal escolhido são ignorados automaticamente.
      </p>
    </div>

    {#if error}
      <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">
        {error}
      </div>
    {/if}

    {#if result}
      <div class="rounded-lg bg-green-50 px-3 py-2.5 text-sm text-green-700 ring-1 ring-green-200">
        Comunicado enviado para {result.total_recipients} aluno(s):
        <strong>{result.sent_email}</strong> por e-mail,
        <strong>{result.sent_whatsapp}</strong> por WhatsApp.
        {#if result.failed > 0}<span class="text-amber-600"> {result.failed} falha(s).</span>{/if}
        {#if result.skipped > 0}<span class="text-gray-500"> {result.skipped} sem contato do canal.</span>{/if}
      </div>
    {/if}

    <div class="flex items-center justify-between border-t border-gray-100 pt-4">
      <p class="text-xs text-gray-400">Será enviado a todos os alunos ativos.</p>
      <button
        type="submit"
        disabled={!canSend}
        class="rounded-lg bg-blue-600 px-6 py-2.5 text-sm font-semibold text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-40"
      >
        {sending ? 'Enviando…' : 'Enviar comunicado'}
      </button>
    </div>
  </form>
</div>
