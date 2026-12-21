<script lang="ts">
  import { onMount, onDestroy } from 'svelte';
  import { getStudentContracts, type StudentPortalContract } from '$lib/api/student-portal';
  import { formatPlainDateLongBR, formatDateLongSP } from '$lib/util/datetime';

  export let data: { subdomain: string; siteData: any };

  let contracts: StudentPortalContract[] = [];
  let loading = true;
  let error = '';

  async function load() {
    try {
      contracts = await getStudentContracts(data.subdomain);
      error = '';
    } catch (e: any) {
      error = e?.message ?? 'Erro ao carregar contratos.';
    } finally {
      loading = false;
    }
  }

  // Revalida ao voltar pra aba — pega assinaturas feitas no DocuSeal
  // (que abre em outra aba) sem o aluno precisar recarregar a página.
  function onVisible() {
    if (document.visibilityState === 'visible') load();
  }

  onMount(() => {
    load();
    document.addEventListener('visibilitychange', onVisible);
  });
  onDestroy(() => {
    if (typeof document !== 'undefined') {
      document.removeEventListener('visibilitychange', onVisible);
    }
  });

  // valid_from/valid_until são "YYYY-MM-DD" puro; signed_at é ISO com hora.
  // Anchoramos no fuso SP em ambos — aluno acessando do exterior veria deslocado.
  function formatDate(iso: string | null) {
    if (!iso) return '—';
    // Heurística: comprimento 10 = date pura; mais = datetime.
    if (iso.length === 10) return formatPlainDateLongBR(iso);
    return formatDateLongSP(iso);
  }

  // Rótulo + cor por status
  const STATUS: Record<string, { label: string; cls: string }> = {
    sent:      { label: 'Aguardando sua assinatura', cls: 'bg-amber-100 text-amber-700' },
    signed:    { label: 'Assinado',                  cls: 'bg-green-100 text-green-700' },
    active:    { label: 'Em vigor',                  cls: 'bg-green-100 text-green-700' },
    cancelled: { label: 'Cancelado',                 cls: 'bg-gray-100 text-gray-600' },
    expired:   { label: 'Vencido',                   cls: 'bg-red-100 text-red-700' },
  };

  $: site = data.siteData?.content;
  $: primary = site?.primary_color ?? '#4F46E5';
</script>

<svelte:head><title>Contratos — Área do Aluno</title></svelte:head>

<div class="space-y-6">
  <div>
    <h1 class="border-l-4 pl-3 text-lg font-bold text-gray-900"
      style="border-color: {primary}">Contratos</h1>
    <p class="mt-1 pl-3 text-sm text-gray-500">Seus contratos e assinaturas digitais</p>
  </div>

  {#if loading}
    <div class="flex justify-center py-12">
      <div class="h-6 w-6 animate-spin rounded-full border-4 border-t-transparent"
        style="border-color:{primary};border-top-color:transparent"></div>
    </div>
  {:else if error}
    <p class="text-sm text-red-500">{error}</p>
  {:else if contracts.length === 0}
    <div class="rounded-2xl bg-white p-10 text-center shadow-sm">
      <p class="text-3xl">📄</p>
      <p class="mt-3 text-sm font-medium text-gray-500">Nenhum contrato disponível ainda.</p>
      <p class="text-xs text-gray-400">Quando seu professor enviar um contrato, ele aparece aqui.</p>
    </div>
  {:else}
    <div class="space-y-3">
      {#each contracts as c}
        {@const st = STATUS[c.status] ?? { label: c.status, cls: 'bg-gray-100 text-gray-600' }}
        <div class="rounded-2xl bg-white p-5 shadow-sm">
          <div class="flex items-start justify-between gap-3">
            <div class="min-w-0 flex-1">
              <p class="text-sm font-semibold text-gray-800">{c.title}</p>
              <p class="mt-0.5 text-xs text-gray-400">
                Vigência: {formatDate(c.valid_from)}
                {#if c.valid_until} — {formatDate(c.valid_until)}{/if}
              </p>
              {#if c.signed_at}
                <p class="mt-0.5 text-xs text-green-600">Assinado em {formatDate(c.signed_at)}</p>
              {/if}
            </div>
            <span class="flex-shrink-0 rounded-full px-2.5 py-1 text-xs font-medium {st.cls}">
              {st.label}
            </span>
          </div>

          {#if c.status === 'sent' && c.sign_url}
            <div class="mt-4 rounded-xl bg-amber-50 p-3">
              <p class="text-xs text-amber-800">
                Este contrato está aguardando sua assinatura digital.
              </p>
              <a
                href={c.sign_url}
                target="_blank"
                rel="noopener noreferrer"
                class="mt-2 inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold text-white transition hover:brightness-110"
                style="background-color: {primary}"
              >
                <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round"
                    d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"/>
                </svg>
                Assinar contrato
              </a>
            </div>
          {:else if c.status === 'sent' && !c.sign_url}
            <!-- Status SENT mas sem link: envio ao DocuSeal não concluiu -->
            <div class="mt-4 rounded-xl bg-gray-50 p-3">
              <p class="text-xs text-gray-600">
                Este contrato está sendo preparado para assinatura.
                Se demorar, entre em contato com a escola.
              </p>
            </div>
          {/if}
        </div>
      {/each}
    </div>
  {/if}
</div>
