<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import { goto } from '$app/navigation';
  import { saveOnboardingSteps, ONBOARDING_STEPS, type OnboardingStep } from '$lib/api/onboarding';

  const dispatch = createEventDispatcher<{ dismiss: void }>();

  const STEPS: {
    key: OnboardingStep;
    emoji: string;
    label: string;
    pain: string;
    href: string;
  }[] = [
    {
      key: 'school_data',
      emoji: '🏫',
      label: 'Dados da escola',
      pain: 'Seus alunos verão o nome e logo da sua escola no portal e nos contratos.',
      href: '/app/settings?tab=tenant',
    },
    {
      key: 'asaas',
      emoji: '💳',
      label: 'Cobranças automáticas',
      pain: 'Pare de cobrar pelo WhatsApp. Conecte o Asaas e receba PIX e boleto direto pelo sistema.',
      href: '/app/settings/financeiro',
    },
    {
      key: 'first_student',
      emoji: '🎓',
      label: 'Primeiro aluno',
      pain: 'Saia da planilha. Cadastre seu primeiro aluno e tenha agenda, histórico e saúde num só lugar.',
      href: '/app/students',
    },
    {
      key: 'first_contract',
      emoji: '📄',
      label: 'Primeiro contrato',
      pain: 'Formalize a relação com assinatura digital — sem imprimir, sem PDF no e-mail.',
      href: '/app/contracts',
    },
    {
      key: 'first_invoice',
      emoji: '💰',
      label: 'Primeira cobrança',
      pain: 'Lance a mensalidade e feche o ciclo: aluno recebe o link de pagamento automaticamente.',
      href: '/app/financial',
    },
  ];

  let currentStep = 0;
  let dismissing = false;

  $: step = STEPS[currentStep];
  $: isLast = currentStep === STEPS.length - 1;

  async function doNow() {
    const href = step.href;
    await dismiss();
    goto(href);
  }

  function next() {
    if (!isLast) currentStep += 1;
  }

  async function dismiss() {
    if (dismissing) return;
    dismissing = true;
    try {
      // Salva array vazio para sinalizar que o modal já foi visto
      // (distinto de null/undefined que significa nunca aberto)
      await saveOnboardingSteps([]);
    } catch {
      // silencia — não bloqueia a navegação
    }
    dispatch('dismiss');
  }
</script>

<!-- Backdrop -->
<div
  class="fixed inset-0 z-50 flex items-end justify-center sm:items-center p-4"
  role="dialog"
  aria-modal="true"
  aria-label="Bem-vindo à Bazarof"
>
  <div
    class="absolute inset-0 bg-black/50 backdrop-blur-sm"
    on:click={dismiss}
    role="presentation"
    aria-hidden="true"
  ></div>

  <!-- Card -->
  <div class="relative z-10 w-full max-w-md rounded-2xl bg-white shadow-2xl overflow-hidden">

    <!-- Barra de progresso -->
    <div class="h-1 w-full bg-gray-100">
      <div
        class="h-1 bg-indigo-600 transition-all duration-300"
        style="width: {((currentStep + 1) / STEPS.length) * 100}%"
      ></div>
    </div>

    <!-- Header -->
    <div class="px-6 pt-6 pb-4 flex items-start justify-between">
      <div>
        <p class="text-xs font-semibold uppercase tracking-widest text-indigo-500">
          Passo {currentStep + 1} de {STEPS.length}
        </p>
        <h2 class="mt-1 text-xl font-bold text-gray-900">
          {#if currentStep === 0}Bem-vindo à Bazarof 👋{:else}{step.emoji} {step.label}{/if}
        </h2>
      </div>
      <button
        on:click={dismiss}
        class="ml-4 flex-shrink-0 rounded-full p-1.5 text-gray-400 hover:bg-gray-100 hover:text-gray-600 transition"
        title="Configurar depois"
      >
        <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
        </svg>
      </button>
    </div>

    <!-- Conteúdo do passo -->
    <div class="px-6 pb-6">
      {#if currentStep === 0}
        <!-- Tela de boas-vindas -->
        <p class="text-sm text-gray-600 leading-relaxed">
          Vamos configurar sua escola em <strong>5 passos rápidos</strong>. Você pode pular qualquer etapa e voltar depois.
        </p>
        <ul class="mt-4 space-y-2">
          {#each STEPS as s, i}
            <li>
              <button
                on:click={() => { currentStep = Math.min(i + 1, STEPS.length - 1); }}
                class="flex w-full items-center gap-3 rounded-lg px-2 py-1.5 text-sm text-gray-700 hover:bg-indigo-50 hover:text-indigo-800 transition text-left"
              >
                <span class="flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-full bg-indigo-50 text-xs font-bold text-indigo-600">
                  {i + 1}
                </span>
                <span>{s.emoji} {s.label}</span>
              </button>
            </li>
          {/each}
        </ul>
      {:else}
        <!-- Passo individual -->
        <div class="rounded-xl bg-indigo-50 px-4 py-4 text-sm text-indigo-800 leading-relaxed">
          {step.pain}
        </div>
      {/if}

      <!-- Ações -->
      <div class="mt-6 flex flex-col gap-2">
        {#if currentStep === 0}
          <button
            on:click={next}
            class="w-full rounded-xl py-3 text-sm font-semibold text-white transition hover:opacity-90"
            style="background-color: #4338ca;"
          >
            Começar configuração →
          </button>
        {:else}
          <button
            on:click={doNow}
            class="w-full rounded-xl py-3 text-sm font-semibold text-white transition hover:opacity-90"
            style="background-color: #4338ca;"
          >
            Fazer agora
          </button>
          <div class="flex gap-2">
            {#if !isLast}
              <button
                on:click={next}
                class="flex-1 rounded-xl border border-gray-200 py-2.5 text-sm font-medium text-gray-600 hover:bg-gray-50 transition"
              >
                Pular por agora
              </button>
            {/if}
            <button
              on:click={dismiss}
              class="{isLast ? 'flex-1' : ''} rounded-xl border border-gray-200 py-2.5 text-sm font-medium text-gray-500 hover:bg-gray-50 transition px-4"
            >
              Configurar depois
            </button>
          </div>
        {/if}
      </div>
    </div>

  </div>
</div>
