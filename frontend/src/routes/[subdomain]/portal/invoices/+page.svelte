<script lang="ts">
  import { onMount } from 'svelte';
  import { getStudentInvoices, type StudentPortalInvoice } from '$lib/api/student-portal';
  import { formatDateSP, formatPlainDateBR } from '$lib/util/datetime';

  export let data: { subdomain: string; siteData: any };

  let invoices: StudentPortalInvoice[] = [];
  let loading = true;
  let error = '';
  let pixCopied: number | null = null;

  function copyPix(inv: StudentPortalInvoice) {
    if (!inv.asaas_pix_copy_paste) return;
    navigator.clipboard.writeText(inv.asaas_pix_copy_paste);
    pixCopied = inv.id;
    setTimeout(() => { pixCopied = null; }, 2000);
  }

  const STATUS_LABELS: Record<string, string> = {
    pending: 'Pendente', paid: 'Pago', overdue: 'Vencido', cancelled: 'Cancelado',
  };
  const STATUS_COLORS: Record<string, string> = {
    pending:   'bg-amber-100 text-amber-700',
    paid:      'bg-green-100 text-green-700',
    overdue:   'bg-red-100 text-red-600',
    cancelled: 'bg-gray-100 text-gray-500',
  };

  const PT_MONTHS = ['Jan','Fev','Mar','Abr','Mai','Jun','Jul','Ago','Set','Out','Nov','Dez'];
  function formatMonth(ym: string) {
    const [y, m] = ym.split('-');
    return `${PT_MONTHS[parseInt(m) - 1]}/${y.slice(2)}`;
  }

  onMount(async () => {
    try {
      invoices = (await getStudentInvoices(data.subdomain))
        .sort((a, b) => b.due_date.localeCompare(a.due_date));
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar faturas.';
    } finally {
      loading = false;
    }
  });

  function formatCurrency(v: number) {
    return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(v);
  }
  // due_date é "YYYY-MM-DD" puro — usa helper que ancora em SP.
  function formatDate(d: string) {
    return formatPlainDateBR(d);
  }

  $: site = data.siteData?.content;
  $: primary = site?.primary_color ?? '#4F46E5';
  $: pending = invoices.filter(i => i.status === 'pending' || i.status === 'overdue');
  $: paid    = invoices.filter(i => i.status === 'paid');
</script>

<svelte:head><title>Faturas — Área do Aluno</title></svelte:head>

<div class="space-y-6">
  <h1 class="border-l-4 pl-3 text-lg font-bold text-gray-900"
    style="border-color: {primary}">Minhas faturas</h1>

  {#if loading}
    <div class="flex justify-center py-12">
      <div class="h-6 w-6 animate-spin rounded-full border-4 border-t-transparent"
        style="border-color:{primary};border-top-color:transparent"></div>
    </div>
  {:else if error}
    <p class="text-sm text-red-500">{error}</p>
  {:else}

    <!-- Pendentes / Vencidas -->
    {#if pending.length > 0}
      <div class="overflow-hidden rounded-2xl bg-white shadow-md"
        style="border-top: 4px solid {primary}">
        <div class="p-5">
          <h2 class="mb-4 text-sm font-semibold text-gray-700">Em aberto</h2>
          <ul class="divide-y divide-gray-50">
            {#each pending as inv}
              <li class="py-4">
                <div class="flex items-start justify-between gap-4">
                  <div>
                    <p class="text-base font-bold {inv.status === 'overdue' ? 'text-red-600' : 'text-gray-900'}">
                      {formatCurrency(inv.amount)}
                    </p>
                    <p class="text-xs text-gray-500">
                      Vence {formatDate(inv.due_date)}
                      {#if inv.reference_month} · {formatMonth(inv.reference_month)}{/if}
                    </p>
                    {#if inv.status === 'overdue'}
                      <p class="text-xs font-semibold text-red-500">Cobrança vencida</p>
                    {/if}
                    <!-- QR Code PIX -->
                    {#if inv.asaas_pix_qrcode}
                      <div class="mt-3">
                        <p class="mb-1.5 text-xs font-medium text-gray-400">QR Code PIX</p>
                        <img
                          src="data:image/png;base64,{inv.asaas_pix_qrcode}"
                          alt="QR Code PIX"
                          class="h-36 w-36 rounded-xl border border-gray-100"
                        />
                      </div>
                    {/if}
                  </div>
                  <div class="flex flex-col items-end gap-2">
                    <span class="rounded-full px-2.5 py-0.5 text-xs font-semibold {STATUS_COLORS[inv.status]}">
                      {STATUS_LABELS[inv.status]}
                    </span>
                    {#if inv.asaas_invoice_url}
                      <a href={inv.asaas_invoice_url} target="_blank" rel="noopener noreferrer"
                        class="rounded-lg px-3 py-1.5 text-xs font-semibold text-white transition hover:opacity-90"
                        style="background-color:{primary}">
                        Pagar online
                      </a>
                    {/if}
                    {#if inv.asaas_pix_copy_paste}
                      <button
                        on:click={() => copyPix(inv)}
                        class="rounded-lg border px-3 py-1.5 text-xs font-medium transition
                               {pixCopied === inv.id
                                 ? 'border-green-300 bg-green-50 text-green-700'
                                 : 'border-gray-200 text-gray-600 hover:bg-gray-50'}">
                        {pixCopied === inv.id ? '✓ Copiado!' : 'Copiar PIX'}
                      </button>
                    {/if}
                  </div>
                </div>
              </li>
            {/each}
          </ul>
        </div>
      </div>
    {:else}
      <!-- "Tudo em dia" com cor da escola -->
      <div class="flex items-center gap-3 rounded-2xl p-5 text-sm text-white shadow-md"
        style="background-color: {primary}">
        <svg class="h-5 w-5 flex-shrink-0" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
        </svg>
        Tudo em dia! Sem cobranças pendentes.
      </div>
    {/if}

    <!-- Pagas -->
    {#if paid.length > 0}
      <div class="rounded-2xl bg-white p-5 shadow-sm">
        <h2 class="mb-4 text-sm font-semibold text-gray-700">Pagas</h2>
        <ul class="divide-y divide-gray-50">
          {#each paid as inv}
            <li class="flex items-center justify-between py-3">
              <div>
                <p class="text-sm font-medium text-gray-700">{formatCurrency(inv.amount)}</p>
                <p class="text-xs text-gray-400">
                  {#if inv.paid_at}Pago em {formatDateSP(inv.paid_at)}{/if}
                  {#if inv.reference_month} · {formatMonth(inv.reference_month)}{/if}
                </p>
              </div>
              <span class="rounded-full px-2.5 py-0.5 text-xs font-semibold {STATUS_COLORS.paid}">Pago</span>
            </li>
          {/each}
        </ul>
      </div>
    {/if}
  {/if}
</div>
