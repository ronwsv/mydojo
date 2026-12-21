<script lang="ts">
  import SeoHead from '$lib/components/seo/SeoHead.svelte';
  import { breadcrumbListSchema, organizationSchema } from '$lib/seo/schemas';

  $: schemas = [
    organizationSchema(),
    breadcrumbListSchema([
      { name: 'Início', path: '/' },
      { name: 'Sobre', path: '/sobre' },
    ]),
  ];
</script>

<SeoHead
  title="Sobre o MyDojo — gestão para academias de artes marciais"
  description="MyDojo: gestão de alunos, turmas, graduações, mensalidades e contratos para academias de artes marciais."
  path="/sobre"
  {schemas}
/>

<main class="mx-auto max-w-3xl px-6 py-16 md:py-24">

  <header class="mb-12">
    <p class="mb-3 text-sm font-semibold uppercase tracking-widest text-accent-500">Sobre</p>
    <h1 class="text-3xl font-bold text-white md:text-5xl">
      Construído para academias de artes marciais.
    </h1>
  </header>

  <!-- TODO(conteúdo): história e dados definitivos do MyDojo -->
  <section class="space-y-6 text-base leading-relaxed text-white/70">
    <p>
      O <strong class="text-white">MyDojo</strong> reúne a gestão de academias e dojôs de artes marciais
      em uma só ferramenta: alunos com modalidade e faixa, turmas, mensalidades com cobrança automática,
      contratos digitais com assinatura eletrônica e portal do aluno.
    </p>
  </section>

  <!-- Missão / valores -->
  <section class="mt-16">
    <h2 class="mb-6 text-2xl font-bold text-white">Princípios</h2>

    <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
      <div class="rounded-2xl bg-white/5 p-6">
        <h3 class="mb-2 text-base font-semibold text-white">Verticalização &gt; horizontalização</h3>
        <p class="text-sm text-white/60">
          Fazemos uma coisa só, mas fazemos bem: gestão de academias e dojôs de artes marciais.
        </p>
      </div>
      <div class="rounded-2xl bg-white/5 p-6">
        <h3 class="mb-2 text-base font-semibold text-white">Cobrança não pode falhar</h3>
        <p class="text-sm text-white/60">
          Régua de cobrança automática com retry no Asaas a cada 15 minutos. Falha no gateway externo
          não fica em silêncio — você é avisado e pode tentar de novo num clique.
        </p>
      </div>
      <div class="rounded-2xl bg-white/5 p-6">
        <h3 class="mb-2 text-base font-semibold text-white">Mobile-first de verdade</h3>
        <p class="text-sm text-white/60">
          Todas as telas funcionam no celular. Bottom-sheets em vez de menus suspensos, cards em vez
          de tabelas com scroll horizontal.
        </p>
      </div>
      <div class="rounded-2xl bg-white/5 p-6">
        <h3 class="mb-2 text-base font-semibold text-white">Auditoria em tudo</h3>
        <p class="text-sm text-white/60">
          Cancelamento de aluno, contrato e cobrança sempre exige motivo. Dados para você entender
          seu churn — não só sentir.
        </p>
      </div>
    </div>
  </section>

  <!-- Integrações e infra -->
  <section class="mt-16">
    <h2 class="mb-6 text-2xl font-bold text-white">Infraestrutura e integrações</h2>
    <p class="mb-4 text-sm text-white/60">
      Construído sobre tecnologias de ponta e parceiros consolidados no mercado brasileiro:
    </p>
    <ul class="space-y-2 text-sm text-white/70">
      <li>• <strong class="text-white">Gateway de pagamentos</strong>: integração com <strong>Asaas</strong> — PIX, boleto e cartão recorrente. Cada academia conecta a própria conta.</li>
      <li>• <strong class="text-white">Assinatura eletrônica</strong>: contratos com validade jurídica conforme Lei 14.063/2020.</li>
      <li>• <strong class="text-white">Comunicação</strong>: e-mail transacional (WhatsApp automatizado em breve).</li>
      <li>• <strong class="text-white">IA</strong>: feedback estruturado, resumo de progresso e indicadores de retenção do aluno.</li>
      <li>• <strong class="text-white">Segurança</strong>: HTTPS forçado, criptografia em repouso, isolamento total de dados por conta.</li>
    </ul>
  </section>

  <!-- CTA -->
  <section class="mt-16 rounded-2xl bg-gradient-to-br from-accent-500/15 to-accent-500/5 p-8 text-center">
    <h2 class="text-2xl font-bold text-white">Quer testar?</h2>
    <p class="mt-2 text-sm text-white/60">
      7 dias grátis. Sem cartão de crédito. Cancele quando quiser.
    </p>
    <a
      href="/register"
      class="mt-5 inline-block rounded-xl bg-accent-500 px-6 py-3 text-sm font-bold text-white transition hover:bg-accent-600"
    >
      Começar grátis
    </a>
    <p class="mt-3 text-xs text-white/40">
      Quer falar com a gente? <a href="/" class="text-accent-400 hover:underline">Volte para a página inicial</a> e use o formulário de contato.
    </p>
  </section>

</main>
