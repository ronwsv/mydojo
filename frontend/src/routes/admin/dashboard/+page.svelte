<script lang="ts">
  import { onMount } from 'svelte';
  import { getDashboard, getMfaStatus, type AdminDashboard } from '$lib/api/admin';

  let dashboard: AdminDashboard | null = null;
  let error = '';
  let mfaEnabled: boolean | null = null;  // null = ainda carregando

  onMount(async () => {
    try {
      dashboard = await getDashboard();
    } catch (err: any) {
      error = err.message ?? 'Erro ao carregar dashboard.';
    }
    // Banner MFA roda em paralelo — falha silenciosa, não bloqueia dashboard.
    try {
      const s = await getMfaStatus();
      mfaEnabled = s.enabled;
    } catch { mfaEnabled = true; /* fail-safe: não mostra banner se /mfa falhar */ }
  });

  function fmt(n: number) {
    return n.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function fmtDate(d: string | null | undefined) {
    if (!d) return '—';
    return new Date(d).toLocaleDateString('pt-BR');
  }

  const STATUS_LABELS: Record<string, string> = {
    trial: 'Trial',
    active: 'Ativo',
    inactive: 'Inativo',
    cancelled: 'Cancelado',
  };

  const PLAN_LABELS: Record<string, string> = {
    basic: 'Bazarof Complete',
    standard: 'Profissional (legado)',
    pro: 'Escola (legado)',
  };

  const STATUS_COLORS: Record<string, string> = {
    trial: 'text-amber-400 bg-amber-900/30',
    active: 'text-green-400 bg-green-900/30',
    inactive: 'text-gray-400 bg-gray-800',
    cancelled: 'text-red-400 bg-red-900/30',
  };
</script>

<div class="p-8">
  {#if mfaEnabled === false}
    <a
      href="/admin/profile"
      class="mb-4 flex items-center justify-between rounded-lg border border-amber-700/40 bg-amber-900/20 px-4 py-3 text-sm text-amber-200 hover:bg-amber-900/30"
    >
      <span>🔒 Sua conta está mais segura com 2FA. Configure agora →</span>
      <span class="text-xs text-amber-300">Ativar MFA</span>
    </a>
  {/if}
  <h1 class="mb-6 text-2xl font-bold text-white">Dashboard</h1>

  {#if error}
    <p class="rounded-lg bg-red-900/40 px-4 py-3 text-sm text-red-300">{error}</p>
  {:else if !dashboard}
    <div class="flex items-center gap-2 text-gray-400">
      <div class="h-5 w-5 animate-spin rounded-full border-2 border-indigo-500 border-t-transparent"></div>
      Carregando…
    </div>
  {:else}
    <!-- KPIs financeiros -->
    <div class="mb-6 grid grid-cols-2 gap-4 xl:grid-cols-4">
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
        <p class="text-xs text-gray-500">MRR</p>
        <p class="mt-1 text-2xl font-bold text-white">R$ {fmt(dashboard.mrr)}</p>
      </div>
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
        <p class="text-xs text-gray-500">ARR</p>
        <p class="mt-1 text-2xl font-bold text-white">R$ {fmt(dashboard.arr)}</p>
      </div>
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
        <p class="text-xs text-gray-500">Escolas ativas</p>
        <p class="mt-1 text-2xl font-bold text-green-400">{dashboard.active_tenants}</p>
      </div>
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
        <p class="text-xs text-gray-500">Novas este mês</p>
        <p class="mt-1 text-2xl font-bold text-indigo-400">{dashboard.new_tenants_this_month}</p>
      </div>
    </div>

    <!-- Split entre donos -->
    <div class="mb-6">
      <h2 class="mb-3 text-sm font-semibold uppercase tracking-wider text-gray-500">Split de receita</h2>
      <div class="grid gap-4 sm:grid-cols-2">
        {#each dashboard.owner_shares as owner}
          <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
            <p class="font-semibold text-white">{owner.name}</p>
            <p class="text-xs text-gray-500">{owner.email} · {owner.split_percent}%</p>
            <div class="mt-3 flex gap-6">
              <div>
                <p class="text-xs text-gray-500">MRR</p>
                <p class="text-lg font-bold text-indigo-400">R$ {fmt(owner.mrr_share)}</p>
              </div>
              <div>
                <p class="text-xs text-gray-500">ARR</p>
                <p class="text-lg font-bold text-indigo-300">R$ {fmt(owner.arr_share)}</p>
              </div>
            </div>
          </div>
        {/each}
      </div>
    </div>

    <!-- Distribuição -->
    <div class="mb-6 grid gap-4 sm:grid-cols-2">
      <!-- Por status -->
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
        <p class="mb-3 text-sm font-semibold text-gray-300">Por status</p>
        <div class="space-y-2">
          {#each Object.entries(dashboard.tenants_by_status) as [status, count]}
            <div class="flex items-center justify-between">
              <span class="rounded px-2 py-0.5 text-xs {STATUS_COLORS[status] ?? 'text-gray-400'}">{STATUS_LABELS[status] ?? status}</span>
              <span class="text-sm font-medium text-white">{count}</span>
            </div>
          {/each}
        </div>
      </div>

      <!-- Por plano -->
      <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
        <p class="mb-3 text-sm font-semibold text-gray-300">Por plano</p>
        <div class="space-y-2">
          {#each Object.entries(dashboard.tenants_by_plan) as [plan, count]}
            <div class="flex items-center justify-between">
              <span class="text-sm text-gray-300">{PLAN_LABELS[plan] ?? plan}</span>
              <span class="text-sm font-medium text-white">{count}</span>
            </div>
          {/each}
        </div>
        <div class="mt-3 border-t border-gray-800 pt-3">
          <div class="flex justify-between text-xs text-gray-500">
            <span>Total de alunos</span>
            <span class="text-white">{dashboard.total_students}</span>
          </div>
          <div class="mt-1 flex justify-between text-xs text-gray-500">
            <span>Total de usuários</span>
            <span class="text-white">{dashboard.total_users}</span>
          </div>
          {#if dashboard.trial_expiring_soon > 0}
            <div class="mt-2 rounded bg-amber-900/30 px-2 py-1 text-xs text-amber-400">
              ⚠ {dashboard.trial_expiring_soon} trial(s) expira(m) em até 7 dias
            </div>
          {/if}
        </div>
      </div>
    </div>

    <!-- Últimas escolas -->
    <div>
      <h2 class="mb-3 text-sm font-semibold uppercase tracking-wider text-gray-500">Últimas escolas cadastradas</h2>
      <!-- overflow-x-auto pra scroll horizontal em viewports estreitos. -->
      <div class="overflow-x-auto rounded-xl border border-gray-800 bg-gray-900">
        <table class="w-full min-w-[640px] text-sm">
          <thead class="border-b border-gray-800">
            <tr class="text-left text-xs text-gray-500">
              <th class="px-4 py-3">Escola</th>
              <th class="px-4 py-3">Plano</th>
              <th class="px-4 py-3">Status</th>
              <th class="px-4 py-3">Alunos</th>
              <th class="px-4 py-3">MRR</th>
              <th class="px-4 py-3">Cadastro</th>
            </tr>
          </thead>
          <tbody>
            {#each dashboard.recent_tenants as t}
              <tr class="border-b border-gray-800/60 hover:bg-gray-800/40">
                <td class="px-4 py-3">
                  <a href="/admin/tenants/{t.id}" class="font-medium text-white hover:text-indigo-400">{t.name}</a>
                  <p class="text-xs text-gray-500">{t.subdomain}</p>
                </td>
                <td class="px-4 py-3 capitalize text-gray-300">
                  {t.plan}
                  {#if t.billing_exempt}
                    <span class="ml-1 rounded bg-amber-900/30 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">isenta</span>
                  {/if}
                </td>
                <td class="px-4 py-3">
                  <span class="rounded px-2 py-0.5 text-xs {STATUS_COLORS[t.subscription_status] ?? 'text-gray-400 bg-gray-800'}">
                    {STATUS_LABELS[t.subscription_status] ?? t.subscription_status}
                  </span>
                </td>
                <td class="px-4 py-3 text-gray-300">{t.student_count}</td>
                <td class="px-4 py-3 text-gray-300">R$ {fmt(t.mrr_contribution)}</td>
                <td class="px-4 py-3 text-gray-500">{fmtDate(t.created_at)}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    </div>
  {/if}
</div>
