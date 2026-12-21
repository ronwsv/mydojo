<script lang="ts">
  import SeoHead from '$lib/components/seo/SeoHead.svelte';
  import { breadcrumbListSchema, faqPageSchema, type FaqItem } from '$lib/seo/schemas';

  // Fonte da verdade: array usado tanto no rendering quanto no FAQPage schema.
  const faqs: FaqItem[] = [
    {
      question: 'O que é o Bazarof?',
      answer:
        'Bazarof é um sistema operacional para professores autônomos e pequenas escolas de idiomas. Substitui a combinação de planilhas, Google Calendar, WhatsApp e boletos avulsos por uma plataforma única com CRM educacional, cobrança automática, contratos digitais com assinatura, agenda integrada e portal do aluno.',
    },
    {
      question: 'Para quem é o Bazarof?',
      answer:
        'Professores autônomos de inglês, espanhol, francês e outros idiomas; pequenas escolas de idiomas com até 200 alunos ativos; coordenadores que combinam aulas particulares com gestão administrativa.',
    },
    {
      question: 'Preciso instalar algo?',
      answer:
        'Não. Bazarof é 100% web. Você acessa pelo navegador (computador, tablet ou celular). Seus alunos também — o portal do aluno é web, sem app para baixar.',
    },
    {
      question: 'Como funciona a cobrança dos meus alunos?',
      answer:
        'Bazarof gera automaticamente as mensalidades no 1º dia de cada mês para cada aluno ativo com contrato mensal. As cobranças são enviadas via Asaas (PIX, boleto ou cartão recorrente). O aluno recebe um link de pagamento. Quando paga, o sistema marca como PAGO automaticamente via webhook.',
    },
    {
      question: 'Preciso ter conta no Asaas?',
      answer:
        'Sim. Bazarof é multi-tenant: cada professor conecta sua própria conta Asaas. As taxas (0,99% no PIX, R$ 1,99 no boleto) vão direto para você, sem repasse pelo Bazarof. Isso significa total transparência financeira.',
    },
    {
      question: 'Os contratos digitais têm validade jurídica?',
      answer:
        'Sim. Bazarof usa DocuSeal para assinatura eletrônica em conformidade com a Lei 14.063/2020 (assinatura eletrônica avançada). Cada contrato gera uma trilha de auditoria com IP, timestamp e hash criptográfico — aceito como prova em juízo.',
    },
    {
      question: 'O que acontece se eu cancelar um aluno?',
      answer:
        'Bazarof permite encerrar o vínculo do aluno em uma única ação: cancela faturas pendentes (com retry automático no Asaas), cancela contratos vigentes (preservando histórico para auditoria) e arquiva o aluno. Você pode reativar depois — nada é deletado, apenas marcado.',
    },
    {
      question: 'E se a cobrança falhar no Asaas?',
      answer:
        'Quando uma cobrança falha no Asaas, ela vai para o status "Aguardando Asaas" e o sistema tenta de novo automaticamente a cada 15 minutos (até 5 tentativas). Você vê o status em tempo real e pode forçar uma nova tentativa com um clique.',
    },
    {
      question: 'O aluno consegue ver as faturas dele?',
      answer:
        'Sim. Cada aluno tem login próprio no portal do aluno (gerado na matrícula). Ele vê faturas pendentes com link de pagamento direto, histórico de aulas com feedback do professor e materiais didáticos compartilhados.',
    },
    {
      question: 'Como funciona a integração com WhatsApp?',
      answer:
        'O envio automático por WhatsApp está em preparação e volta em breve. Enquanto isso, as notificações automáticas (lembrete de aula, fatura, confirmação de pagamento, assinatura e renovação de contrato) saem por e-mail. O painel também mostra os aniversariantes do dia, com um botão para mandar os parabéns pelo WhatsApp.',
    },
    {
      question: 'O Bazarof é compatível com a LGPD?',
      answer:
        'Sim. Dados pessoais são tratados conforme art. 7º da LGPD (execução de contrato e legítimo interesse). Senhas armazenadas com bcrypt, chaves Asaas criptografadas com Fernet, todos os endpoints sob HTTPS com HSTS. Política de privacidade detalhada em /privacidade.',
    },
    {
      question: 'Posso cancelar quando quiser?',
      answer:
        'Sim. Sem fidelidade, sem multa. Após cancelar, você mantém acesso até o fim do ciclo já pago. Seus dados ficam disponíveis para exportação por mais 30 dias.',
    },
    {
      question: 'Tem trial gratuito?',
      answer:
        'Sim. 7 dias grátis com todas as funcionalidades do plano. Não pedimos cartão de crédito para começar.',
    },
    {
      question: 'Posso importar alunos de uma planilha?',
      answer:
        'Sim. Importação em lote via CSV disponível no painel após o trial. Mapeamento de colunas guiado.',
    },
    {
      question: 'Como funciona o suporte?',
      answer:
        'Suporte por WhatsApp e e-mail, dias úteis. Tickets abertos pelo painel ficam visíveis para nossa equipe de suporte. Tempo médio de primeira resposta: menos de 4 horas em dias úteis.',
    },
  ];

  $: schemas = [
    faqPageSchema(faqs),
    breadcrumbListSchema([
      { name: 'Início', path: '/' },
      { name: 'FAQ', path: '/faq' },
    ]),
  ];
</script>

<SeoHead
  title="FAQ Bazarof — cobrança, contratos e portal do aluno"
  description="Respostas sobre cobrança automática, contratos com assinatura digital, portal do aluno, WhatsApp, LGPD e migração dos seus alunos para o Bazarof."
  path="/faq"
  {schemas}
/>

<main class="mx-auto max-w-3xl px-6 py-16 md:py-24">

  <header class="mb-12">
    <p class="mb-3 text-sm font-semibold uppercase tracking-widest text-accent-500">FAQ</p>
    <h1 class="text-3xl font-bold text-white md:text-5xl">
      Perguntas frequentes
    </h1>
    <p class="mt-4 text-base text-white/60">
      Não achou sua dúvida? <a href="/" class="text-accent-400 hover:underline">Volte para a página inicial</a>
      e use o formulário de contato para falar com a gente.
    </p>
  </header>

  <div class="space-y-3">
    {#each faqs as faq}
      <details class="group rounded-xl border border-white/10 bg-white/5 p-5">
        <summary class="flex cursor-pointer items-center justify-between gap-4 text-sm font-semibold text-white">
          <span>{faq.question}</span>
          <svg class="h-4 w-4 flex-shrink-0 text-white/40 transition-transform group-open:rotate-180" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
          </svg>
        </summary>
        <p class="mt-3 text-sm leading-relaxed text-white/70">{faq.answer}</p>
      </details>
    {/each}
  </div>

  <!-- CTA -->
  <section class="mt-12 rounded-2xl bg-gradient-to-br from-accent-500/10 to-accent-500/5 p-8 text-center">
    <h2 class="text-xl font-bold text-white">Convencido?</h2>
    <p class="mt-2 text-sm text-white/60">
      7 dias grátis. Sem cartão de crédito. Cancele quando quiser.
    </p>
    <a
      href="/register"
      class="mt-5 inline-block rounded-xl bg-accent-500 px-6 py-3 text-sm font-bold text-white transition hover:bg-accent-600"
    >
      Começar grátis
    </a>
  </section>

</main>
