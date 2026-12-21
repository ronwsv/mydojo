<script lang="ts">
  import SeoHead from '$lib/components/seo/SeoHead.svelte';
  import { PRIMARY_PLAN } from '$lib/seo/constants';
  import { breadcrumbListSchema, softwareApplicationSchema } from '$lib/seo/schemas';

  // `included: false` + `note` marcam recurso ainda não liberado — o
  // template rende relógio e selo em vez do check verde.
  const features: { label: string; included: boolean; note?: string }[] = [
    { label: 'Alunos ilimitados', included: true },
    { label: 'Site de captação com subdomínio próprio', included: true },
    { label: 'CRM educacional (alunos, níveis, status)', included: true },
    { label: 'Contratos digitais com assinatura eletrônica (DocuSeal)', included: true },
    { label: 'Cobrança automática via Asaas (PIX, boleto, cartão)', included: true },
    { label: 'Régua de cobrança e lembretes automáticos', included: true },
    { label: 'Agenda integrada com Google Meet', included: true },
    { label: 'Notificações por e-mail (WhatsApp em breve)', included: true },
    { label: 'Portal do aluno (faturas, aulas, materiais)', included: true },
    { label: 'Portal do contador com DRE', included: true },
    { label: 'Dashboard executivo (MRR, inadimplência, churn)', included: true },
    { label: 'IA pedagógica (feedback, próxima aula, risco de evasão)', included: true },
    { label: 'Multi-usuário com roles (OWNER/ADMIN/TEACHER/STAFF)', included: true },
    { label: 'Suporte prioritário', included: true },
  ];

  const billingFaqs = [
    {
      q: 'Posso cancelar quando quiser?',
      a: 'Sim. Sem fidelidade ou multa. Após cancelar, você mantém acesso até o fim do ciclo já pago.',
    },
    {
      q: 'O que precisa para começar o trial?',
      a: 'Apenas seu e-mail. Não pedimos cartão de crédito para os 7 dias grátis. Se decidir continuar, você cadastra o pagamento depois.',
    },
    {
      q: 'Qual a forma de pagamento?',
      a: 'Cartão de crédito recorrente, PIX ou boleto bancário via Asaas. O Asaas é o gateway brasileiro mais usado por SaaS — taxas competitivas e suporte direto.',
    },
    {
      q: 'Preciso de uma conta Asaas para receber dos meus alunos?',
      a: 'Sim. O Bazarof é multi-tenant: você conecta sua própria conta Asaas e recebe direto. Não há repasse pela plataforma — taxas Asaas vão direto para você.',
    },
    {
      q: 'O preço vai mudar?',
      a: 'O valor de R$ 97,00 é fixo e não sobe conforme sua operação cresce — não cobramos por aluno nem por faixa. Se algum dia o preço de tabela mudar, quem já é assinante mantém o valor de quando entrou.',
    },
  ];

  $: schemas = [
    softwareApplicationSchema(),
    breadcrumbListSchema([
      { name: 'Início', path: '/' },
      { name: 'Preços', path: '/precos' },
    ]),
  ];
</script>

<SeoHead
  title="Preços do Bazarof — R$ 97/mês, alunos ilimitados"
  description="Plano Bazarof Professor por R$ 97/mês, sem cobrança por aluno. Site, contratos, cobrança, agenda e portal do aluno inclusos. 7 dias grátis, sem cartão."
  path="/precos"
  {schemas}
/>

<main class="mx-auto max-w-5xl px-6 py-16 md:py-24">

  <!-- Hero -->
  <header class="mb-12 text-center">
    <p class="mb-3 text-sm font-semibold uppercase tracking-widest text-accent-500">Oferta de lançamento</p>
    <h1 class="text-3xl font-bold text-white md:text-5xl">
      Um plano. Tudo incluso.
    </h1>
    <p class="mx-auto mt-4 max-w-xl text-base text-white/60">
      Um único aluno cobrado automaticamente pelo Bazarof já paga o plano do mês inteiro. 7 dias grátis, sem cartão de crédito.
    </p>
  </header>

  <!-- Plano único -->
  <section class="mx-auto mb-16 max-w-md">
    <div class="relative rounded-2xl border border-accent-500/40 bg-gradient-to-b from-accent-500/15 to-accent-500/5 p-8 shadow-xl shadow-accent-500/10">
      <div class="absolute -top-3.5 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full bg-accent-500 px-4 py-1 text-xs font-bold text-white shadow-lg shadow-accent-500/30">
        🔥 Oferta de lançamento
      </div>

      <div class="mt-2 mb-6">
        <h2 class="mb-1 text-lg font-bold text-white">{PRIMARY_PLAN.name}</h2>
        <p class="text-sm text-white/60">{PRIMARY_PLAN.description}</p>
      </div>

      <div class="mb-6">
        <!-- A âncora "De R$ 197 · Por tempo limitado" saiu daqui para bater com
             a home, onde a decisão foi tomada e documentada. O argumento agora
             é preço fixo com alunos ilimitados, não desconto. -->
        <div class="mb-1 flex items-center gap-2 text-sm">
          <span class="rounded-full bg-accent-500/20 px-2 py-0.5 text-xs font-bold uppercase tracking-wide text-accent-300">
            Alunos ilimitados
          </span>
        </div>
        <div class="flex items-end gap-1">
          <span class="text-5xl font-black text-white">R$ {PRIMARY_PLAN.price.replace('.', ',')}</span>
          <span class="mb-1.5 text-white/40">/mês</span>
        </div>
        <p class="mt-2 text-xs text-white/40">
          Menos de R$ 3,30/dia para ter tudo da plataforma.
        </p>
      </div>

      <a
        href="/register"
        class="mb-3 block w-full rounded-xl bg-accent-500 py-3.5 text-center text-sm font-bold text-white transition hover:bg-accent-600"
      >
        Começar grátis por 7 dias
      </a>
      <p class="text-center text-xs text-white/40">Sem cartão de crédito. Cancele quando quiser.</p>
    </div>
  </section>

  <!-- Lista detalhada -->
  <section class="mb-16">
    <h2 class="mb-6 text-center text-xl font-bold text-white md:text-2xl">
      Tudo incluso no plano
    </h2>
    <ul class="mx-auto grid max-w-3xl grid-cols-1 gap-3 sm:grid-cols-2">
      {#each features as feature}
        <!-- `included: false` marca recurso ainda não disponível: relógio no
             lugar do check, texto esmaecido e selo "Em breve". Sem isso, tudo
             ganha check verde e o cliente entende que já está no ar. -->
        <li class="flex items-start gap-2.5 rounded-lg bg-white/5 p-3 text-sm {feature.included === false ? 'text-white/45' : 'text-white/80'}">
          {#if feature.included === false}
            <svg class="mt-0.5 h-4 w-4 flex-shrink-0 text-white/35" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
          {:else}
            <svg class="mt-0.5 h-4 w-4 flex-shrink-0 text-accent-500" fill="none" stroke="currentColor" stroke-width="3" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
            </svg>
          {/if}
          <span>
            {feature.label}
            {#if feature.note}
              <span class="ml-1.5 rounded-full bg-white/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-white/50">{feature.note}</span>
            {/if}
          </span>
        </li>
      {/each}
    </ul>
  </section>

  <!-- FAQ específica de billing -->
  <section class="mb-16">
    <h2 class="mb-6 text-center text-xl font-bold text-white md:text-2xl">
      Dúvidas sobre o plano
    </h2>
    <div class="mx-auto max-w-3xl space-y-3">
      {#each billingFaqs as faq}
        <details class="group rounded-xl border border-white/10 bg-white/5 p-5">
          <summary class="flex cursor-pointer items-center justify-between text-sm font-semibold text-white">
            {faq.q}
            <svg class="h-4 w-4 text-white/40 transition-transform group-open:rotate-180" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
            </svg>
          </summary>
          <p class="mt-3 text-sm leading-relaxed text-white/60">{faq.a}</p>
        </details>
      {/each}
    </div>
  </section>

  <!-- CTA final -->
  <section class="mx-auto max-w-xl rounded-2xl bg-gradient-to-br from-accent-500/10 to-accent-500/5 p-8 text-center">
    <h2 class="text-2xl font-bold text-white">Pronto para começar?</h2>
    <p class="mt-2 text-white/60">
      7 dias grátis. Sem cartão. Cancele quando quiser.
    </p>
    <a
      href="/register"
      class="mt-5 inline-block rounded-xl bg-accent-500 px-6 py-3 text-sm font-bold text-white transition hover:bg-accent-600"
    >
      Começar grátis
    </a>
    <p class="mt-3 text-xs text-white/40">
      Tem dúvidas? <a href="/faq" class="text-accent-400 hover:underline">Veja a FAQ</a> ou
      <a href="/sobre" class="text-accent-400 hover:underline">leia sobre o Bazarof</a>.
    </p>
  </section>

</main>
