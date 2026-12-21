<script lang="ts">
  import { onMount } from 'svelte';
  import {
    getStudentProfile, getStudentLessons, getStudentInvoices, getStudentContracts,
    type StudentPortalProfileRead, type StudentPortalLesson, type StudentPortalInvoice,
    type StudentPortalContract,
  } from '$lib/api/student-portal';
  import { formatTimeSP, formatPlainDateBR } from '$lib/util/datetime';

  export let data: { subdomain: string; siteData: any };

  let profile: StudentPortalProfileRead | null = null;
  let upcomingLessons: StudentPortalLesson[] = [];
  let pendingInvoices: StudentPortalInvoice[] = [];
  let pendingContracts: StudentPortalContract[] = [];
  let loading = true;

  const BELT_LABELS: Record<string, string> = {
  branca:   'Branca',
  cinza:    'Cinza',
  amarela:  'Amarela',
  laranja:  'Laranja',
  verde:    'Verde',
  azul:     'Azul',
  roxa:     'Roxa',
  vermelha: 'Vermelha',
  marrom:   'Marrom',
  preta:    'Preta',
};
  const CONTRACT_LABELS: Record<string, string> = {
    monthly: 'Mensalidade', package: 'Pacote', single: 'Avulso',
  };
  const MODALITY_LABELS: Record<string, string> = {
  jiu_jitsu: 'Jiu-Jitsu',
  judo:      'Judô',
  karate:    'Karatê',
  muay_thai: 'Muay Thai',
  taekwondo: 'Taekwondo',
  boxe:      'Boxe',
  mma:       'MMA',
  kung_fu:   'Kung Fu',
  capoeira:  'Capoeira',
  other:     'Outra',
};

  onMount(async () => {
    try {
      [profile, upcomingLessons] = await Promise.all([
        getStudentProfile(data.subdomain),
        getStudentLessons(data.subdomain),
      ]);
      const invoices = await getStudentInvoices(data.subdomain);
      pendingInvoices = invoices.filter(i => i.status === 'pending' || i.status === 'overdue');
      // Contratos aguardando assinatura — vira alerta no topo
      const contracts = await getStudentContracts(data.subdomain);
      pendingContracts = contracts.filter(c => c.status === 'sent' && c.sign_url);
      const cutoff = new Date(Date.now() - 7 * 86400000);
      upcomingLessons = upcomingLessons
        .filter(l => new Date(l.scheduled_at) >= cutoff && l.status === 'scheduled')
        .slice(0, 5);
    } catch { /* silencioso — layout já fez auth */ }
    finally { loading = false; }
  });

  // Importante: timeZone forçado em SP — aluno acessando do exterior veria
  // horário deslocado se confiássemos no fuso do navegador.
  function formatDate(iso: string) {
    return new Date(iso).toLocaleDateString('pt-BR', {
      timeZone: 'America/Sao_Paulo',
      weekday: 'long', day: '2-digit', month: 'long',
    });
  }
  const formatTime = formatTimeSP;
  function formatCurrency(v: number) {
    return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(v);
  }

  $: site = data.siteData?.content;
  $: primary = site?.primary_color ?? '#4F46E5';
</script>

<svelte:head><title>Início — Área do Aluno</title></svelte:head>

{#if loading}
  <div class="flex justify-center py-20">
    <div class="h-7 w-7 animate-spin rounded-full border-4 border-t-transparent"
      style="border-color: {primary}; border-top-color: transparent"></div>
  </div>
{:else if profile}
  <div class="space-y-6">

    <!-- Hero de boas-vindas -->
    <div class="-mx-4 -mt-8 mb-2 px-6 py-7" style="background-color: {primary}">
      <h1 class="text-2xl font-bold text-white">Olá, {profile.full_name.split(' ')[0]}!</h1>
      <p class="mt-1 text-sm text-white/75">
        {MODALITY_LABELS[profile.modality] ?? profile.modality} ·
        {BELT_LABELS[profile.belt] ?? profile.belt} ·
        {CONTRACT_LABELS[profile.contract_type] ?? profile.contract_type}
      </p>
    </div>

    <!-- Alerta: contrato(s) aguardando assinatura -->
    {#each pendingContracts as c}
      <div class="flex flex-col gap-3 rounded-2xl border border-amber-200 bg-amber-50 p-4 sm:flex-row sm:items-center sm:justify-between">
        <div class="flex items-start gap-3">
          <span class="text-xl">✍️</span>
          <div>
            <p class="text-sm font-semibold text-amber-900">Contrato aguardando sua assinatura</p>
            <p class="text-xs text-amber-700">{c.title}</p>
          </div>
        </div>
        <a
          href={c.sign_url}
          target="_blank"
          rel="noopener noreferrer"
          class="shrink-0 rounded-lg px-4 py-2 text-center text-sm font-semibold text-white transition hover:brightness-110"
          style="background-color: {primary}"
        >
          Assinar agora
        </a>
      </div>
    {/each}

    <div class="grid gap-4 sm:grid-cols-2">

      <!-- Próximas aulas -->
      <div class="rounded-2xl bg-white p-5 shadow-md overflow-hidden"
        style="border-top: 4px solid {primary}">
        <div class="mb-4 flex items-center justify-between">
          <h2 class="text-sm font-semibold text-gray-800">Próximas aulas</h2>
          <a href="/{data.subdomain}/portal/lessons"
            class="text-xs font-medium hover:underline"
            style="color: {primary}">Ver todas</a>
        </div>

        {#if upcomingLessons.length === 0}
          <p class="text-sm text-gray-400">Nenhuma aula agendada.</p>
        {:else}
          <ul class="divide-y divide-gray-50">
            {#each upcomingLessons as lesson}
              <li class="py-3">
                <p class="text-sm font-medium capitalize text-gray-800">{formatDate(lesson.scheduled_at)}</p>
                <p class="text-xs text-gray-500">{formatTime(lesson.scheduled_at)} · {lesson.duration_minutes} min</p>
                {#if lesson.online_link}
                  <a href={lesson.online_link} target="_blank" rel="noopener noreferrer"
                    class="mt-1 inline-block text-xs font-medium hover:underline"
                    style="color: {primary}">Abrir link da aula →</a>
                {/if}
              </li>
            {/each}
          </ul>
        {/if}
      </div>

      <!-- Cobranças pendentes -->
      <div class="rounded-2xl bg-white p-5 shadow-md overflow-hidden"
        style="border-top: 4px solid {primary}">
        <div class="mb-4 flex items-center justify-between">
          <h2 class="text-sm font-semibold text-gray-800">Cobranças pendentes</h2>
          <a href="/{data.subdomain}/portal/invoices"
            class="text-xs font-medium hover:underline"
            style="color: {primary}">Ver todas</a>
        </div>

        {#if pendingInvoices.length === 0}
          <div class="flex items-center gap-2 text-sm text-green-600">
            <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
            </svg>
            Tudo em dia!
          </div>
        {:else}
          <ul class="divide-y divide-gray-50">
            {#each pendingInvoices as inv}
              <li class="py-3">
                <div class="flex items-center justify-between">
                  <div>
                    <p class="text-sm font-semibold {inv.status === 'overdue' ? 'text-red-600' : 'text-gray-800'}">
                      {formatCurrency(inv.amount)}
                    </p>
                    <p class="text-xs text-gray-400">
                      Vence {formatPlainDateBR(inv.due_date)}
                      {#if inv.status === 'overdue'}<span class="ml-1 font-medium text-red-500">· Vencido</span>{/if}
                    </p>
                  </div>
                  {#if inv.asaas_invoice_url}
                    <a href={inv.asaas_invoice_url} target="_blank" rel="noopener noreferrer"
                      class="rounded-lg px-3 py-1.5 text-xs font-semibold text-white transition hover:opacity-90"
                      style="background-color: {primary}">
                      Pagar
                    </a>
                  {/if}
                </div>
              </li>
            {/each}
          </ul>
        {/if}
      </div>
    </div>
  </div>
{/if}
