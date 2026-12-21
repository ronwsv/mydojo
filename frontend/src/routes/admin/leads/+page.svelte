<script lang="ts">
  import { onMount } from 'svelte';
  import { listToolLeads, TOOL_LABELS, type ToolLead } from '$lib/api/tool-leads';
  import { formatDateTimeSP } from '$lib/util/datetime';

  let leads: ToolLead[] = [];
  let loading = true;
  let error = '';
  let filtro: 'todos' | 'dicas' = 'todos';
  let busca = '';

  const aceitaDicas = (l: ToolLead) => l.marketing_opt_in && !l.unsubscribed_at;

  $: visiveis = leads.filter(
    (l) => (filtro === 'todos' || aceitaDicas(l)) && l.email.includes(busca.trim().toLowerCase()),
  );
  $: totalDicas = leads.filter(aceitaDicas).length;

  onMount(async () => {
    try {
      leads = await listToolLeads();
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar os leads.';
    } finally {
      loading = false;
    }
  });

  function csvCell(v: string | number | boolean | null): string {
    let t = v === null ? '' : String(v);
    // Planilha executa célula que começa com = + - @ como fórmula.
    if (/^[=+\-@]/.test(t)) t = `'${t}`;
    return `"${t.replace(/"/g, '""')}"`;
  }

  function exportar() {
    const header = ['email', 'ferramenta', 'aceita_dicas', 'consentimento_em', 'descadastrado_em', 'pedidos', 'ultimo_envio', 'criado_em'];
    const rows = visiveis.map((l) => [
      l.email,
      TOOL_LABELS[l.tool] ?? l.tool,
      aceitaDicas(l) ? 'sim' : 'não',
      l.opt_in_at ? formatDateTimeSP(l.opt_in_at) : '',
      l.unsubscribed_at ? formatDateTimeSP(l.unsubscribed_at) : '',
      l.request_count,
      l.last_sent_at ? formatDateTimeSP(l.last_sent_at) : '',
      formatDateTimeSP(l.created_at),
    ]);
    const csv = [header, ...rows].map((r) => r.map(csvCell).join(';')).join('\r\n');
    const blob = new Blob(['﻿', csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `leads-ferramentas-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  }
</script>

<svelte:head><title>Leads das ferramentas — Painel Admin</title></svelte:head>

<div class="min-h-screen bg-gray-950 p-6 text-gray-100">
  <div class="mx-auto max-w-5xl">
    <div class="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div class="min-w-0 flex-1">
        <h1 class="text-2xl font-bold text-white">Leads das ferramentas</h1>
        <p class="mt-1 text-sm text-gray-400">
          E-mails deixados nas ferramentas grátis do site. Só quem marcou a caixa aceita receber dicas; os demais
          pediram apenas o material e não podem entrar em lista de envio.
        </p>
      </div>
      <button on:click={exportar} disabled={!visiveis.length}
        class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-50">
        Exportar CSV
      </button>
    </div>

    {#if loading}
      <div class="flex justify-center py-20">
        <div class="h-8 w-8 animate-spin rounded-full border-4 border-indigo-500 border-t-transparent"></div>
      </div>
    {:else if error}
      <div class="rounded-lg border border-red-700 bg-red-900/30 p-4 text-red-300">{error}</div>
    {:else if leads.length === 0}
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-10 text-center">
        <p class="font-medium text-white">Nenhum lead ainda</p>
        <p class="mt-1 text-sm text-gray-400">Aparecem aqui quando alguém pede por e-mail o resultado do gerador de política ou da calculadora.</p>
      </div>
    {:else}
      <div class="mb-3 flex flex-wrap items-center gap-3">
        <div class="flex rounded-lg border border-gray-800 bg-gray-900 p-1 text-sm">
          <button class="rounded-md px-3 py-1.5 {filtro === 'todos' ? 'bg-gray-700 text-white' : 'text-gray-400'}" on:click={() => (filtro = 'todos')}>
            Todos ({leads.length})
          </button>
          <button class="rounded-md px-3 py-1.5 {filtro === 'dicas' ? 'bg-gray-700 text-white' : 'text-gray-400'}" on:click={() => (filtro = 'dicas')}>
            Aceitam dicas ({totalDicas})
          </button>
        </div>
        <input type="search" bind:value={busca} placeholder="Buscar e-mail"
          class="rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white placeholder-gray-500 focus:border-indigo-500 focus:outline-none" />
      </div>

      <div class="overflow-x-auto rounded-xl border border-gray-800 bg-gray-900">
        <table class="w-full text-left text-sm">
          <thead class="border-b border-gray-800 text-xs uppercase tracking-wide text-gray-500">
            <tr>
              <th class="px-4 py-3 font-medium">E-mail</th>
              <th class="px-4 py-3 font-medium">Ferramenta</th>
              <th class="px-4 py-3 font-medium">Dicas</th>
              <th class="px-4 py-3 font-medium">Pedidos</th>
              <th class="px-4 py-3 font-medium">Último envio</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-800">
            {#each visiveis as l (l.id)}
              <tr>
                <td class="px-4 py-3 text-white">{l.email}</td>
                <td class="px-4 py-3 text-gray-400">{TOOL_LABELS[l.tool] ?? l.tool}</td>
                <td class="px-4 py-3">
                  {#if aceitaDicas(l)}
                    <span class="rounded-full bg-green-900/40 px-2.5 py-0.5 text-xs font-medium text-green-300">Sim</span>
                  {:else if l.unsubscribed_at}
                    <span class="rounded-full bg-gray-800 px-2.5 py-0.5 text-xs text-gray-400" title={formatDateTimeSP(l.unsubscribed_at)}>Saiu</span>
                  {:else}
                    <span class="text-xs text-gray-500">Não</span>
                  {/if}
                </td>
                <td class="px-4 py-3 text-gray-400">{l.request_count}</td>
                <td class="px-4 py-3 text-gray-400">
                  {#if l.last_error}
                    <span class="text-red-400" title={l.last_error}>Falhou</span>
                  {:else if l.last_sent_at}
                    {formatDateTimeSP(l.last_sent_at)}
                  {:else}
                    —
                  {/if}
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {/if}
  </div>
</div>
