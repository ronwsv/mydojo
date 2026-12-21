<script lang="ts">
  import { onMount } from 'svelte';
  import { currentTenant } from '$lib/stores/tenant';
  import { getOnboardingSteps, saveOnboardingSteps, ONBOARDING_STEPS, type OnboardingStep } from '$lib/api/onboarding';
  import { getAsaasStatus } from '$lib/api/asaas';
  import { listContracts } from '$lib/api/contracts';

  export let totalStudents: number = 0;
  export let totalInvoices: number = 0;

  const STEP_META: Record<OnboardingStep, { label: string; description: string; href: string; icon: string }> = {
    school_data: {
      label: 'Complete os dados da escola',
      description: 'Adicione logo, CNPJ e endereço para deixar tudo profissional.',
      href: '/app/settings?tab=tenant',
      icon: 'M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-2 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4',
    },
    asaas: {
      label: 'Conecte sua conta Asaas',
      description: 'Integre o Asaas para cobrar seus alunos automaticamente.',
      href: '/app/settings/financeiro',
      icon: 'M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 003-3V8a3 3 0 00-3-3H6a3 3 0 00-3 3v8a3 3 0 003 3z',
    },
    first_student: {
      label: 'Cadastre seu primeiro aluno',
      description: 'Adicione um aluno e comece a usar o CRM e a agenda.',
      href: '/app/students',
      icon: 'M18 9v3m0 0v3m0-3h3m-3 0h-3m-2-5a4 4 0 11-8 0 4 4 0 018 0zM3 20a6 6 0 0112 0v1H3v-1z',
    },
    first_contract: {
      label: 'Crie o primeiro contrato',
      description: 'Formalize a relação com o aluno com contrato digital.',
      href: '/app/contracts',
      icon: 'M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z',
    },
    first_invoice: {
      label: 'Emita a primeira cobrança',
      description: 'Lance a primeira mensalidade e feche o ciclo financeiro.',
      href: '/app/financial',
      icon: 'M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z',
    },
  };

  let completedSteps: Set<OnboardingStep> = new Set();
  let loading = true;
  let minimized = false;
  let dismissed = false;

  $: tenant = $currentTenant;
  $: allDone = ONBOARDING_STEPS.every(s => completedSteps.has(s));

  // Detecta passos derivados de props externas apenas após o carregamento inicial
  // e apenas quando o dado muda de false→true (nunca remove um step já concluído)
  $: if (!loading && totalStudents > 0 && !completedSteps.has('first_student')) {
    addStep('first_student');
  }
  $: if (!loading && totalInvoices > 0 && !completedSteps.has('first_invoice')) {
    addStep('first_invoice');
  }
  $: if (!loading && (tenant?.logo_url || tenant?.cnpj) && !completedSteps.has('school_data')) {
    addStep('school_data');
  }

  async function addStep(step: OnboardingStep) {
    completedSteps = new Set([...completedSteps, step]);
    await persist();
  }

  async function persist() {
    try {
      await saveOnboardingSteps([...completedSteps]);
    } catch {
      // silencia — não é crítico
    }
  }

  async function markStepDone(step: OnboardingStep) {
    completedSteps = new Set([...completedSteps, step]);
    await persist();
  }

  onMount(async () => {
    try {
      const [stepsRes, asaasRes, contractsRes] = await Promise.allSettled([
        getOnboardingSteps(),
        getAsaasStatus(),
        listContracts({ status_filter: undefined }),
      ]);

      const initial = stepsRes.status === 'fulfilled'
        ? new Set((stepsRes.value.completed_steps ?? []) as OnboardingStep[])
        : new Set<OnboardingStep>();

      if (asaasRes.status === 'fulfilled' && asaasRes.value?.connected) {
        initial.add('asaas');
      }
      if (contractsRes.status === 'fulfilled' && contractsRes.value.total > 0) {
        initial.add('first_contract');
      }

      completedSteps = initial;
    } finally {
      loading = false;
    }
  });
</script>

{#if !dismissed && !allDone && !loading}
  <div class="mb-6 rounded-xl border border-indigo-200 bg-white shadow-sm">
    <!-- Header -->
    <div class="flex items-center justify-between rounded-t-xl bg-indigo-50 px-5 py-3">
      <div class="flex items-center gap-2.5">
        <div class="flex h-7 w-7 items-center justify-center rounded-full bg-indigo-600">
          <svg class="h-4 w-4 text-white" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 12l2 2 4-4M7.835 4.697a3.42 3.42 0 001.946-.806 3.42 3.42 0 014.438 0 3.42 3.42 0 001.946.806 3.42 3.42 0 013.138 3.138 3.42 3.42 0 00.806 1.946 3.42 3.42 0 010 4.438 3.42 3.42 0 00-.806 1.946 3.42 3.42 0 01-3.138 3.138 3.42 3.42 0 00-1.946.806 3.42 3.42 0 01-4.438 0 3.42 3.42 0 00-1.946-.806 3.42 3.42 0 01-3.138-3.138 3.42 3.42 0 00-.806-1.946 3.42 3.42 0 010-4.438 3.42 3.42 0 00.806-1.946 3.42 3.42 0 013.138-3.138z"/>
          </svg>
        </div>
        <div>
          <p class="text-sm font-semibold text-indigo-900">Configure sua escola</p>
          <p class="text-xs text-indigo-500">
            {completedSteps.size} de {ONBOARDING_STEPS.length} passos concluídos
          </p>
        </div>
      </div>

      <!-- Barra de progresso + botões -->
      <div class="flex items-center gap-3">
        <div class="hidden w-32 sm:block">
          <div class="h-1.5 w-full rounded-full bg-indigo-200">
            <div
              class="h-1.5 rounded-full bg-indigo-600 transition-all"
              style="width: {Math.round((completedSteps.size / ONBOARDING_STEPS.length) * 100)}%"
            ></div>
          </div>
        </div>
        <button
          type="button"
          on:click={() => minimized = !minimized}
          class="rounded p-1 text-indigo-400 hover:bg-indigo-100 hover:text-indigo-700"
          title={minimized ? 'Expandir' : 'Minimizar'}
        >
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d={minimized ? 'M19 9l-7 7-7-7' : 'M5 15l7-7 7 7'}/>
          </svg>
        </button>
        <button
          type="button"
          on:click={() => dismissed = true}
          class="rounded p-1 text-indigo-300 hover:bg-indigo-100 hover:text-indigo-600"
          title="Fechar temporariamente (reaparece ao recarregar)"
        >
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
          </svg>
        </button>
      </div>
    </div>

    <!-- Steps -->
    {#if !minimized}
      <ul class="divide-y divide-gray-100">
        {#each ONBOARDING_STEPS as step, i}
          {@const meta = STEP_META[step]}
          {@const done = completedSteps.has(step)}
          <li class="flex items-start gap-4 px-5 py-4 {done ? 'opacity-60' : ''}">
            <!-- Ícone do step -->
            <div class="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-full
                        {done ? 'bg-green-100' : 'bg-gray-100'}">
              {#if done}
                <svg class="h-5 w-5 text-green-600" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
                </svg>
              {:else}
                <span class="text-sm font-bold text-gray-400">{i + 1}</span>
              {/if}
            </div>

            <!-- Texto -->
            <div class="flex-1 min-w-0">
              <p class="text-sm font-medium {done ? 'text-gray-400 line-through' : 'text-gray-800'}">{meta.label}</p>
              {#if !done}
                <p class="mt-0.5 text-xs text-gray-500">{meta.description}</p>
              {/if}
            </div>

            <!-- Ação -->
            {#if !done}
              <div class="flex flex-shrink-0 items-center gap-2">
                <a
                  href={meta.href}
                  class="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
                >
                  Fazer agora
                </a>
                <button
                  type="button"
                  on:click={() => markStepDone(step)}
                  class="text-xs text-gray-400 hover:text-gray-600 hover:underline"
                  title="Marcar como feito manualmente"
                >
                  Já fiz
                </button>
              </div>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}
  </div>
{/if}
