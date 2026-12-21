<script lang="ts">
  import { onMount } from 'svelte';
  import { currentTenant } from '$lib/stores/tenant';
  import { currentUser } from '$lib/stores/auth';
  import { listPlans, upgradePlan, type PlanInfo } from '$lib/api/subscription';

  let plans: PlanInfo[] = [];
  // Estratégia comercial atual: só o plano Bazarof Complete é contratável. Os outros
  // dois aparecem nos cards mas como "em breve" — espelha AVAILABLE_PLAN_KEYS
  // no backend (endpoints/subscription.py).
  const AVAILABLE_PLANS = new Set(['basic']);
  function isAvailable(key: string) { return AVAILABLE_PLANS.has(key); }
  let selectedPlan = 'basic';

  // Tenant legado (já está em standard/pro) não pode "contratar basic" sem perder
  // limites — seria um downgrade silencioso. Detectamos e mostramos banner +
  // bloqueamos a CTA. A troca deve passar pelo suporte (admin via /admin/tenants).
  $: legacyPlan = $currentTenant?.plan && $currentTenant.plan !== 'basic'
    ? $currentTenant.plan
    : null;
  const LEGACY_PLAN_LABELS: Record<string, string> = {
    standard: 'Profissional',
    pro: 'Escola',
  };
  // Só o dono contrata (backend devolve 403 para os demais) — avisa antes do clique.
  $: notOwner = !!$currentUser && $currentUser.role !== 'OWNER';
  let billingType: 'PIX' | 'BOLETO' | 'CREDIT_CARD' = 'PIX';
  let billingDay = 10;
  const BILLING_DAYS = Array.from({ length: 28 }, (_, i) => i + 1);
  let loading = false;
  let error = '';
  let redirecting = false;

  const PLAN_FEATURES: Record<string, string[]> = {
    basic: [
      'Alunos ilimitados',
      'Site de captação + portal do aluno',
      'Contratos digitais com assinatura',
      'Cobrança automática (PIX, boleto, cartão)',
      'Agenda integrada',
      'Notificações por e-mail e WhatsApp',
      'Relatórios financeiros e operacionais',
      'Suporte prioritário',
    ],
    standard: [
      'Alunos ilimitados',
      'Site de captação de alunos',
      'Portal do aluno',
      'Notificações automáticas (e-mail + WhatsApp)',
      'Relatórios financeiros',
      'Múltiplos professores',
      'Suporte prioritário',
    ],
    pro: [
      'Tudo do Profissional',
      'Múltiplas turmas e salas',
      'Relatórios avançados',
      'Onboarding personalizado',
      'Gerente de conta dedicado',
    ],
  };

  // Badge "Mais popular". Standard fica como true para quando voltar a estar
  // available (hoje não é renderizado porque o card desativado usa "Em breve").
  const PLAN_HIGHLIGHTS: Record<string, boolean> = {
    basic: false,
    standard: true,
    pro: false,
  };

  onMount(async () => {
    try {
      plans = await listPlans();
      // selectedPlan fica fixo em 'basic' — único contratável agora. Tenants
      // legados com pro/standard continuam ativos pelo webhook anterior; a
      // ferramenta de "trocar plano" não é exposta nesta UI restrita.
    } catch {
      error = 'Não foi possível carregar os planos. Tente novamente.';
    }
  });

  async function handleUpgrade() {
    if (!selectedPlan) return;
    loading = true;
    error = '';
    try {
      const result = await upgradePlan(selectedPlan, billingType, billingDay);
      if (result.asaas_invoice_url) {
        redirecting = true;
        window.location.href = result.asaas_invoice_url;
      } else {
        error = 'Pagamento criado, mas não foi possível obter o link. Entre em contato com o suporte.';
      }
    } catch (e: any) {
      error = e?.message ?? 'Erro ao iniciar pagamento. Tente novamente.';
    } finally {
      loading = false;
    }
  }

  function fmt(price: number) {
    return price.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  }
</script>

<div class="mx-auto max-w-5xl">

  <!-- Cabeçalho -->
  <div class="mb-8 text-center">
    <h1 class="text-2xl font-bold text-gray-900">Escolha seu plano</h1>
    <p class="mt-1 text-sm text-gray-500">
      Seus dados estão preservados. Escolha um plano para continuar sem interrupção.
    </p>
  </div>

  {#if notOwner}
    <div class="mb-6 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
      <p class="font-semibold">Apenas o dono da escola pode contratar o plano.</p>
      <p class="mt-0.5 text-xs text-amber-700">Peça ao responsável pela conta para entrar com o login dele e assinar.</p>
    </div>
  {/if}

  {#if error}
    <div class="mb-6 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
      {error}
    </div>
  {/if}

  <!-- Tenant legado em plano standard/pro: contratar basic seria downgrade
       silencioso (perde limites). Mostra aviso e bloqueia CTA. -->
  {#if legacyPlan}
    <div class="mb-6 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
      <p class="font-semibold">Você já está no plano {LEGACY_PLAN_LABELS[legacyPlan] ?? legacyPlan}.</p>
      <p class="mt-0.5 text-xs text-amber-700">
        Para trocar de plano ou cancelar, fale com o suporte —
        contratar o Bazarof Complete por aqui faria um downgrade e poderia
        afetar os limites da sua conta.
      </p>
    </div>
  {/if}

  {#if redirecting}
    <div class="flex items-center justify-center py-20">
      <div class="text-center">
        <div class="mx-auto mb-4 h-8 w-8 animate-spin rounded-full border-4 border-orange-500 border-t-transparent"></div>
        <p class="text-sm text-gray-600">Redirecionando para o pagamento…</p>
      </div>
    </div>
  {:else}

    <!-- Grid de planos. Cards "em breve" são <div aria-disabled> (não clicáveis,
         sem hover, com nome/preço riscados, features esmaecidas). Mantemos os 3
         cards na tela pra preservar o roadmap visível pro usuário. -->
    <div class="grid gap-6 md:grid-cols-3">
      {#each plans as plan}
        {@const highlight = PLAN_HIGHLIGHTS[plan.key] ?? false}
        {@const available = isAvailable(plan.key)}

        {#if available}
          <button
            type="button"
            on:click={() => selectedPlan = plan.key}
            class="relative flex flex-col rounded-2xl border-2 p-6 text-left transition
                   {selectedPlan === plan.key
                     ? 'border-orange-500 shadow-lg shadow-orange-100'
                     : 'border-gray-200 hover:border-gray-300'}"
          >
            {#if highlight}
              <span class="absolute -top-3 left-1/2 -translate-x-1/2 rounded-full bg-orange-500 px-3 py-0.5 text-xs font-bold text-white">
                Mais popular
              </span>
            {/if}

            <div class="mb-4 flex items-center justify-between">
              <span class="text-base font-bold text-gray-900">{plan.name}</span>
              <span class="flex h-5 w-5 items-center justify-center rounded-full border-2
                           {selectedPlan === plan.key ? 'border-orange-500 bg-orange-500' : 'border-gray-300'}">
                {#if selectedPlan === plan.key}
                  <svg class="h-3 w-3 text-white" fill="currentColor" viewBox="0 0 12 12">
                    <path d="M4.5 9L1.5 6l1-1 2 2 4-4 1 1z"/>
                  </svg>
                {/if}
              </span>
            </div>

            <p class="mb-1 text-3xl font-extrabold text-gray-900">{fmt(plan.price)}</p>
            <p class="mb-5 text-xs text-gray-400">/mês · cobrado mensalmente</p>

            <ul class="space-y-2">
              {#each PLAN_FEATURES[plan.key] ?? [] as feat}
                <li class="flex items-start gap-2 text-sm text-gray-600">
                  <svg class="mt-0.5 h-4 w-4 flex-shrink-0 text-orange-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
                  </svg>
                  {feat}
                </li>
              {/each}
            </ul>
          </button>
        {:else}
          <div aria-disabled="true"
            class="relative flex cursor-not-allowed flex-col rounded-2xl border-2 border-gray-200 bg-gray-50 p-6 text-left opacity-60">
            <!-- Badge "Em breve" no lugar do "Mais popular" -->
            <span class="absolute -top-3 left-1/2 -translate-x-1/2 rounded-full bg-gray-400 px-3 py-0.5 text-xs font-bold text-white">
              Em breve
            </span>

            <div class="mb-4 flex items-center justify-between">
              <span class="text-base font-bold text-gray-500 line-through">{plan.name}</span>
              <span class="flex h-5 w-5 items-center justify-center rounded-full border-2 border-gray-300"></span>
            </div>

            <p class="mb-1 text-3xl font-extrabold text-gray-400 line-through">{fmt(plan.price)}</p>
            <p class="mb-5 text-xs text-gray-300">/mês · cobrado mensalmente</p>

            <ul class="space-y-2">
              {#each PLAN_FEATURES[plan.key] ?? [] as feat}
                <li class="flex items-start gap-2 text-sm text-gray-400">
                  <svg class="mt-0.5 h-4 w-4 flex-shrink-0 text-gray-300" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
                  </svg>
                  {feat}
                </li>
              {/each}
            </ul>
          </div>
        {/if}
      {/each}
    </div>

    <!-- Dia de vencimento -->
    <div class="mt-8 rounded-2xl border border-gray-200 bg-gray-50 p-6">
      <h2 class="mb-1 text-sm font-semibold text-gray-700">Dia de vencimento</h2>
      <p class="mb-3 text-xs text-gray-500">
        A primeira cobrança vence em 3 dias. As próximas, todo mês no dia escolhido abaixo.
      </p>
      <select
        bind:value={billingDay}
        class="rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700 focus:border-orange-500 focus:outline-none focus:ring-1 focus:ring-orange-500"
      >
        {#each BILLING_DAYS as d}
          <option value={d}>Dia {d}</option>
        {/each}
      </select>
    </div>

    <!-- Forma de pagamento -->
    <div class="mt-6 rounded-2xl border border-gray-200 bg-gray-50 p-6">
      <h2 class="mb-4 text-sm font-semibold text-gray-700">Forma de pagamento</h2>
      <div class="flex gap-3">
        <button
          type="button"
          on:click={() => billingType = 'PIX'}
          class="flex items-center gap-2 rounded-lg border-2 px-4 py-2.5 text-sm font-medium transition
                 {billingType === 'PIX' ? 'border-orange-500 bg-white text-orange-700' : 'border-gray-200 bg-white text-gray-600 hover:border-gray-300'}"
        >
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z"/>
          </svg>
          PIX
        </button>
        <button
          type="button"
          on:click={() => billingType = 'BOLETO'}
          class="flex items-center gap-2 rounded-lg border-2 px-4 py-2.5 text-sm font-medium transition
                 {billingType === 'BOLETO' ? 'border-orange-500 bg-white text-orange-700' : 'border-gray-200 bg-white text-gray-600 hover:border-gray-300'}"
        >
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
          </svg>
          Boleto
        </button>
        <button
          type="button"
          on:click={() => billingType = 'CREDIT_CARD'}
          class="flex items-center gap-2 rounded-lg border-2 px-4 py-2.5 text-sm font-medium transition
                 {billingType === 'CREDIT_CARD' ? 'border-orange-500 bg-white text-orange-700' : 'border-gray-200 bg-white text-gray-600 hover:border-gray-300'}"
        >
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <rect x="2" y="6" width="20" height="13" rx="2" ry="2" stroke-linecap="round" stroke-linejoin="round"/>
            <path d="M2 10h20" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
          Cartão de crédito
        </button>
      </div>
    </div>

    <!-- CTA -->
    <div class="mt-6 flex items-center justify-between">
      <p class="text-xs text-gray-400">
        Ao continuar, você concorda com os termos de uso da Bazarof.
        Cancele quando quiser.
      </p>
      <button
        type="button"
        on:click={handleUpgrade}
        disabled={loading || !selectedPlan || plans.length === 0 || !!legacyPlan || notOwner}
        class="rounded-xl bg-orange-500 px-8 py-3 text-sm font-bold text-white shadow-md shadow-orange-200 transition hover:bg-orange-600 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {loading ? 'Aguarde…' : `Contratar plano — ${fmt(plans.find(p => p.key === selectedPlan)?.price ?? 0)}/mês`}
      </button>
    </div>

  {/if}

</div>
