<script lang="ts">
  import { onMount } from 'svelte';
  import {
    listAllTickets, updateTicketStatus,
    CATEGORY_LABELS, STATUS_LABELS,
    type SupportTicketRead, type TicketCategory, type TicketStatus,
  } from '$lib/api/support';

  let tickets: SupportTicketRead[] = [];
  let loading = true;
  let error = '';

  let statusFilter: '' | TicketStatus = 'open';
  let categoryFilter: '' | TicketCategory = '';
  let search = '';

  let selected: SupportTicketRead | null = null;
  let resolving = false;
  let newStatus: TicketStatus = 'open';
  let reply = '';

  async function load() {
    loading = true;
    error = '';
    try {
      tickets = await listAllTickets({
        status: statusFilter || undefined,
        category: categoryFilter || undefined,
        limit: 100,
      });
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar tickets.';
    } finally {
      loading = false;
    }
  }

  onMount(load);

  $: filtered = (() => {
    const q = search.trim().toLowerCase();
    if (!q) return tickets;
    return tickets.filter(t =>
      (t.tenant_name ?? '').toLowerCase().includes(q) ||
      (t.created_by_name ?? '').toLowerCase().includes(q) ||
      (t.created_by_email ?? '').toLowerCase().includes(q) ||
      t.subject.toLowerCase().includes(q),
    );
  })();

  function openModal(t: SupportTicketRead) {
    selected = t;
    newStatus = t.status;
    reply = '';
  }

  async function handleUpdateStatus() {
    if (!selected) return;
    resolving = true;
    try {
      const updated = await updateTicketStatus(selected.id, newStatus, reply || undefined);
      selected = updated;
      newStatus = updated.status;
      reply = '';
      tickets = tickets.map(t => (t.id === updated.id ? updated : t));
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao atualizar ticket.');
    } finally {
      resolving = false;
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
    in_progress: 'bg-blue-50 text-blue-700 ring-blue-200',
    resolved: 'bg-green-50 text-green-700 ring-green-200',
  };

  function mailtoLink(email: string, ticketId: number, subject: string) {
    const subj = encodeURIComponent(`Re: [Suporte #${ticketId}] ${subject}`);
    return `mailto:${encodeURIComponent(email)}?subject=${subj}`;
  }
</script>

<svelte:head><title>Suporte — Admin</title></svelte:head>

<div class="space-y-4">

  <div class="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
    <div>
      <h1 class="text-lg font-bold text-gray-900">Suporte</h1>
      <p class="text-sm text-gray-500">Tickets abertos pelos usuários da plataforma.</p>
    </div>
  </div>

  <!-- Filtros -->
  <div class="rounded-xl bg-white p-3 shadow-sm">
    <div class="grid grid-cols-1 gap-3 sm:grid-cols-4">
      <div>
        <label class="block text-xs font-medium text-gray-600">Status</label>
        <select bind:value={statusFilter} on:change={load}
          class="mt-1 w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-blue-700 placeholder:text-gray-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
          <option value="open">Abertos</option>
          <option value="in_progress">Em andamento</option>
          <option value="resolved">Resolvidos</option>
          <option value="">Todos</option>
        </select>
      </div>
      <div>
        <label class="block text-xs font-medium text-gray-600">Categoria</label>
        <select bind:value={categoryFilter} on:change={load}
          class="mt-1 w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-blue-700 placeholder:text-gray-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
          <option value="">Todas</option>
          <option value="bug">Bug</option>
          <option value="sugestao">Sugestão</option>
          <option value="duvida">Dúvida</option>
          <option value="outro">Outro</option>
        </select>
      </div>
      <div class="sm:col-span-2">
        <label class="block text-xs font-medium text-gray-600">Buscar</label>
        <input bind:value={search} type="text" placeholder="Escola, usuário ou assunto…"
          class="mt-1 w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-blue-700 placeholder:text-gray-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500" />
      </div>
    </div>
  </div>

  {#if error}
    <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{error}</div>
  {/if}

  {#if loading}
    <p class="text-sm text-gray-400">Carregando…</p>
  {:else if filtered.length === 0}
    <div class="rounded-xl bg-white p-8 text-center text-sm text-gray-400 shadow-sm">
      Nenhum ticket encontrado com os filtros atuais.
    </div>
  {:else}
    <!-- Cards mobile -->
    <div class="space-y-2 md:hidden">
      {#each filtered as t (t.id)}
        <button on:click={() => openModal(t)}
          class="w-full rounded-xl bg-white p-4 text-left shadow-sm ring-1 ring-gray-200 transition hover:bg-gray-50">
          <div class="mb-2 flex items-start justify-between gap-3">
            <div class="min-w-0 flex-1">
              <p class="truncate text-sm font-semibold text-gray-900">{t.subject}</p>
              <p class="truncate text-xs text-gray-500">
                {t.tenant_name ?? 'Plataforma'} • {t.created_by_name ?? '—'}
              </p>
            </div>
            <span class="shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ring-1 {STATUS_COLORS[t.status]}">
              {STATUS_LABELS[t.status]}
            </span>
          </div>
          <div class="flex items-center justify-between text-xs text-gray-400">
            <span>{CATEGORY_LABELS[t.category]}</span>
            <span>{fmtDate(t.created_at)}</span>
          </div>
        </button>
      {/each}
    </div>

    <!-- Tabela desktop -->
    <div class="hidden overflow-hidden rounded-xl bg-white shadow-sm md:block">
      <table class="w-full text-left text-sm">
        <thead class="bg-gray-50 text-xs uppercase tracking-wide text-gray-500">
          <tr>
            <th class="px-4 py-3">Data</th>
            <th class="px-4 py-3">Escola</th>
            <th class="px-4 py-3">Usuário</th>
            <th class="px-4 py-3">Categoria</th>
            <th class="px-4 py-3">Assunto</th>
            <th class="px-4 py-3">Status</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-gray-100">
          {#each filtered as t (t.id)}
            <tr class="cursor-pointer hover:bg-gray-50" on:click={() => openModal(t)}>
              <td class="px-4 py-3 text-xs text-gray-500">{fmtDate(t.created_at)}</td>
              <td class="px-4 py-3 text-gray-900">{t.tenant_name ?? '—'}</td>
              <td class="px-4 py-3 text-gray-700">{t.created_by_name ?? '—'}</td>
              <td class="px-4 py-3 text-gray-600">{CATEGORY_LABELS[t.category]}</td>
              <td class="px-4 py-3 font-medium text-gray-900">{t.subject}</td>
              <td class="px-4 py-3">
                <span class="rounded-full px-2 py-0.5 text-xs font-medium ring-1 {STATUS_COLORS[t.status]}">
                  {STATUS_LABELS[t.status]}
                </span>
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</div>

<!-- Modal de detalhe -->
{#if selected}
  {@const s = selected}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4"
    on:click|self={() => (selected = null)}
    role="dialog" aria-modal="true">
    <div class="w-full max-w-lg overflow-y-auto rounded-2xl bg-white shadow-xl" style="max-height: 90vh">
      <div class="flex items-center justify-between border-b border-gray-100 px-6 py-4">
        <div class="min-w-0">
          <p class="truncate text-xs text-gray-500">Ticket #{s.id} • {CATEGORY_LABELS[s.category]}</p>
          <h2 class="truncate text-base font-semibold text-gray-900">{s.subject}</h2>
        </div>
        <button on:click={() => (selected = null)} class="ml-3 rounded p-1 text-gray-400 hover:bg-gray-100">
          <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <div class="space-y-4 px-6 py-5">
        <div class="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
          <div>
            <p class="text-xs text-gray-500">Escola</p>
            <p class="text-gray-900">{s.tenant_name ?? 'Plataforma'}</p>
          </div>
          <div>
            <p class="text-xs text-gray-500">Status</p>
            <span class="inline-block rounded-full px-2 py-0.5 text-xs font-medium ring-1 {STATUS_COLORS[s.status]}">
              {STATUS_LABELS[s.status]}
            </span>
          </div>
          <div>
            <p class="text-xs text-gray-500">Remetente</p>
            <p class="text-gray-900">{s.created_by_name ?? '—'}</p>
          </div>
          <div>
            <p class="text-xs text-gray-500">Email</p>
            <p class="truncate text-gray-900">
              {#if s.created_by_email}
                <a class="text-blue-600 hover:underline" href={mailtoLink(s.created_by_email, s.id, s.subject)}>
                  {s.created_by_email}
                </a>
              {:else}—{/if}
            </p>
          </div>
          <div>
            <p class="text-xs text-gray-500">Aberto em</p>
            <p class="text-gray-900">{fmtDate(s.created_at)}</p>
          </div>
          {#if s.resolved_at}
            <div>
              <p class="text-xs text-gray-500">Resolvido em</p>
              <p class="text-gray-900">{fmtDate(s.resolved_at)}</p>
            </div>
          {/if}
        </div>

        <div>
          <p class="mb-1 text-xs font-medium text-gray-500">Mensagem</p>
          <div class="whitespace-pre-wrap rounded-lg bg-gray-50 p-3 text-sm text-gray-700">{s.message}</div>
        </div>

        {#if s.image_urls && s.image_urls.length > 0}
          <div>
            <p class="mb-1 text-xs font-medium text-gray-500">Anexos ({s.image_urls.length})</p>
            <div class="flex flex-wrap gap-2">
              {#each s.image_urls as url}
                <a href={url} target="_blank" rel="noopener noreferrer"
                  class="block h-24 w-24 overflow-hidden rounded-lg border border-gray-200 transition hover:border-blue-400">
                  <img src={url} alt="Anexo" class="h-full w-full object-cover" />
                </a>
              {/each}
            </div>
          </div>
        {/if}

        <!-- Atualizar status + resposta -->
        <div class="space-y-3 border-t border-gray-100 pt-4">
          <div class="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div class="flex-1">
              <label class="block text-xs font-medium text-gray-600 mb-1">Status</label>
              <select bind:value={newStatus}
                class="w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-blue-700 placeholder:text-gray-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500">
                <option value="open">Aberto</option>
                <option value="in_progress">Em andamento</option>
                <option value="resolved">Resolvido</option>
              </select>
            </div>
          </div>
          <div>
            <label class="block text-xs font-medium text-gray-600 mb-1">
              Resposta ao usuário <span class="text-gray-400">(opcional — será enviada por email)</span>
            </label>
            <textarea bind:value={reply} rows="3" placeholder="Digite uma resposta..."
              class="w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-blue-700 placeholder:text-gray-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none"></textarea>
          </div>
          <div class="flex flex-wrap justify-end gap-2">
            {#if s.created_by_email}
              <a href={mailtoLink(s.created_by_email, s.id, s.subject)}
                class="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50">
                Responder por email
              </a>
            {/if}
            <button on:click={handleUpdateStatus} disabled={resolving || newStatus === s.status && !reply.trim()}
              class="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60">
              {#if resolving}
                <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
              {/if}
              Salvar
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
{/if}
