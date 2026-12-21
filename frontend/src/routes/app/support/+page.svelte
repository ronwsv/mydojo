<script lang="ts">
  import { onMount } from 'svelte';
  import {
    createSupportTicket, listMyTickets, uploadSupportImage,
    CATEGORY_LABELS, STATUS_LABELS,
    MAX_TICKET_IMAGES, MAX_TICKET_IMAGE_BYTES, ACCEPTED_TICKET_IMAGE_TYPES,
    type SupportTicketRead, type TicketCategory,
  } from '$lib/api/support';

  let category: TicketCategory = 'duvida';
  let subject = '';
  let message = '';
  let saving = false;
  let error = '';
  let success = '';

  // Imagens anexadas — cada item começa como File local, vira { url } após upload.
  type Attachment = { id: string; file: File; preview: string; url?: string; uploading: boolean; error?: string };
  let attachments: Attachment[] = [];
  let fileInput: HTMLInputElement | null = null;

  $: canAddMore = attachments.length < MAX_TICKET_IMAGES;

  let myTickets: SupportTicketRead[] = [];
  let loadingList = true;

  async function loadMine() {
    loadingList = true;
    try {
      myTickets = await listMyTickets();
    } catch (e: any) {
      // não bloqueia o form
      console.warn('Falha ao carregar meus tickets:', e);
    } finally {
      loadingList = false;
    }
  }

  onMount(loadMine);

  async function handleFilesPicked(e: Event) {
    const input = e.target as HTMLInputElement;
    if (!input.files) return;
    const picked = Array.from(input.files);
    input.value = ''; // permite re-selecionar o mesmo arquivo após remover
    for (const file of picked) {
      if (attachments.length >= MAX_TICKET_IMAGES) {
        error = `Máximo ${MAX_TICKET_IMAGES} imagens por ticket.`;
        break;
      }
      if (!(ACCEPTED_TICKET_IMAGE_TYPES as readonly string[]).includes(file.type)) {
        error = `"${file.name}": formato não aceito (use PNG, JPG ou WebP).`;
        continue;
      }
      if (file.size > MAX_TICKET_IMAGE_BYTES) {
        error = `"${file.name}": maior que 5 MB.`;
        continue;
      }
      const att: Attachment = {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        file,
        preview: URL.createObjectURL(file),
        uploading: true,
      };
      attachments = [...attachments, att];
      // Upload imediato para não atrasar o envio do ticket depois.
      uploadSupportImage(file)
        .then(({ url }) => {
          attachments = attachments.map((a) => (a.id === att.id ? { ...a, url, uploading: false } : a));
        })
        .catch((err) => {
          attachments = attachments.map((a) =>
            a.id === att.id ? { ...a, uploading: false, error: err?.message ?? 'Falha no upload.' } : a,
          );
        });
    }
  }

  function removeAttachment(id: string) {
    const target = attachments.find((a) => a.id === id);
    if (target) URL.revokeObjectURL(target.preview);
    attachments = attachments.filter((a) => a.id !== id);
  }

  async function handleSubmit() {
    error = '';
    success = '';
    if (!subject.trim()) { error = 'Informe um assunto.'; return; }
    if (!message.trim()) { error = 'Descreva sua mensagem.'; return; }
    if (attachments.some((a) => a.uploading)) {
      error = 'Aguarde o upload das imagens terminar.';
      return;
    }
    const failed = attachments.filter((a) => a.error || !a.url);
    if (failed.length > 0) {
      error = `Alguma imagem falhou no upload — remova-a ou tente novamente antes de enviar.`;
      return;
    }
    saving = true;
    try {
      await createSupportTicket({
        category,
        subject: subject.trim(),
        message: message.trim(),
        image_urls: attachments.map((a) => a.url!).filter(Boolean),
      });
      success = 'Recebemos seu pedido! Vamos responder no seu email cadastrado em até 1 dia útil.';
      subject = '';
      message = '';
      category = 'duvida';
      // Libera blob URLs locais e zera lista.
      attachments.forEach((a) => URL.revokeObjectURL(a.preview));
      attachments = [];
      await loadMine();
    } catch (e: any) {
      error = e?.message ?? 'Erro ao enviar ticket.';
    } finally {
      saving = false;
    }
  }

  function fmtDate(iso: string) {
    return new Date(iso).toLocaleString('pt-BR', {
      day: '2-digit', month: '2-digit', year: 'numeric',
      hour: '2-digit', minute: '2-digit',
    });
  }

  const STATUS_COLORS: Record<string, string> = {
    open: 'bg-amber-50 text-amber-700 ring-amber-200',
    resolved: 'bg-green-50 text-green-700 ring-green-200',
  };
</script>

<svelte:head><title>Suporte — Bazarof</title></svelte:head>

<div class="mx-auto max-w-2xl space-y-6">

  <div>
    <h1 class="text-lg font-bold text-gray-900">Suporte</h1>
    <p class="text-sm text-gray-500">
      Reporte bugs, peça melhorias ou tire dúvidas — recebemos seu pedido por email e respondemos por aí.
    </p>
  </div>

  <!-- Formulário -->
  <form on:submit|preventDefault={handleSubmit} class="space-y-4 rounded-2xl bg-white p-6 shadow-sm">

    {#if error}
      <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{error}</div>
    {/if}
    {#if success}
      <div class="rounded-lg bg-green-50 px-3 py-2.5 text-sm text-green-700 ring-1 ring-green-200">{success}</div>
    {/if}

    <div>
      <label class="block text-sm font-medium text-gray-700">Categoria</label>
      <select bind:value={category}
        class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
        <option value="duvida">Dúvida</option>
        <option value="bug">Bug — algo deu errado</option>
        <option value="sugestao">Sugestão / Melhoria</option>
        <option value="outro">Outro</option>
      </select>
    </div>

    <div>
      <label class="block text-sm font-medium text-gray-700">
        Assunto <span class="text-red-500">*</span>
      </label>
      <input bind:value={subject} type="text" maxlength="200" required
        placeholder="Resuma em poucas palavras"
        class="mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
    </div>

    <div>
      <label class="block text-sm font-medium text-gray-700">
        Mensagem <span class="text-red-500">*</span>
      </label>
      <textarea bind:value={message} rows="6" maxlength="5000" required
        placeholder="Descreva com o máximo de detalhe possível. Se for um bug, conte o que você fez antes do problema."
        class="mt-1 w-full resize-none rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
      ></textarea>
      <p class="mt-1 text-xs text-gray-400">{message.length}/5000</p>
    </div>

    <!-- Anexos de imagem (prints) -->
    <div>
      <label class="block text-sm font-medium text-gray-700">Imagens (opcional)</label>
      <p class="mt-0.5 text-xs text-gray-500">
        Anexe até {MAX_TICKET_IMAGES} prints (PNG, JPG ou WebP — máx 5 MB cada) para
        mostrar o problema.
      </p>

      <input
        bind:this={fileInput}
        type="file"
        accept={ACCEPTED_TICKET_IMAGE_TYPES.join(',')}
        multiple
        on:change={handleFilesPicked}
        class="hidden"
      />

      <div class="mt-2 flex flex-wrap gap-2">
        {#each attachments as a (a.id)}
          <div class="relative h-20 w-20 overflow-hidden rounded-lg border border-gray-200 bg-gray-50">
            <img src={a.preview} alt="Anexo" class="h-full w-full object-cover" />
            {#if a.uploading}
              <div class="absolute inset-0 flex items-center justify-center bg-black/40">
                <span class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
              </div>
            {:else if a.error}
              <div class="absolute inset-0 flex items-center justify-center bg-red-600/70 text-center text-xs font-semibold text-white"
                   title={a.error}>Erro</div>
            {/if}
            <button type="button" on:click={() => removeAttachment(a.id)}
              class="absolute right-0.5 top-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-black/60 text-xs leading-none text-white hover:bg-black/80"
              aria-label="Remover anexo"
            >×</button>
          </div>
        {/each}

        {#if canAddMore}
          <button type="button" on:click={() => fileInput?.click()}
            class="flex h-20 w-20 flex-col items-center justify-center gap-1 rounded-lg border-2 border-dashed border-gray-300 text-gray-500 transition hover:border-blue-400 hover:text-blue-600"
          >
            <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
            </svg>
            <span class="text-[10px] font-medium leading-none">Adicionar</span>
          </button>
        {/if}
      </div>
    </div>

    <div class="flex justify-end">
      <button type="submit" disabled={saving}
        class="flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white transition hover:bg-blue-700 disabled:opacity-60">
        {#if saving}
          <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
        {/if}
        Enviar pedido
      </button>
    </div>
  </form>

  <!-- Lista -->
  <div class="rounded-2xl bg-white p-6 shadow-sm">
    <h2 class="mb-4 text-sm font-semibold text-gray-800">Meus pedidos</h2>

    {#if loadingList}
      <p class="text-sm text-gray-400">Carregando…</p>
    {:else if myTickets.length === 0}
      <p class="text-sm text-gray-400">Você ainda não abriu nenhum ticket.</p>
    {:else}
      <ul class="divide-y divide-gray-100">
        {#each myTickets as t (t.id)}
          <li class="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-3">
            <div class="min-w-0 flex-1">
              <p class="truncate text-sm font-medium text-gray-900">{t.subject}</p>
              <p class="text-xs text-gray-500">
                {CATEGORY_LABELS[t.category]} • {fmtDate(t.created_at)}
              </p>
              {#if t.image_urls && t.image_urls.length > 0}
                <div class="mt-2 flex flex-wrap gap-1.5">
                  {#each t.image_urls as url}
                    <a href={url} target="_blank" rel="noopener noreferrer"
                      class="block h-12 w-12 overflow-hidden rounded-md border border-gray-200 transition hover:border-blue-400">
                      <img src={url} alt="Anexo" class="h-full w-full object-cover" />
                    </a>
                  {/each}
                </div>
              {/if}
            </div>
            <span class="self-start rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 {STATUS_COLORS[t.status]} sm:self-auto">
              {STATUS_LABELS[t.status]}
            </span>
          </li>
        {/each}
      </ul>
    {/if}
  </div>

</div>
