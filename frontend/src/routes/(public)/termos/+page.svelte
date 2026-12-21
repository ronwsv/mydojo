<script lang="ts">
  import SeoHead from '$lib/components/seo/SeoHead.svelte';
  import { CONTACT, SITE_NAME } from '$lib/seo/constants';
  import { breadcrumbListSchema } from '$lib/seo/schemas';

  const LAST_UPDATED = '2026-11-26'; // ISO; renderizado em PT-BR abaixo
  const FORMATTED = new Date(`${LAST_UPDATED}T12:00:00`).toLocaleDateString('pt-BR');

  $: schemas = [
    breadcrumbListSchema([
      { name: 'Início', path: '/' },
      { name: 'Termos de Uso', path: '/termos' },
    ]),
  ];
</script>

<SeoHead
  title="Termos de Uso — Bazarof | Planos e cancelamento"
  description="Termos de uso do Bazarof: condições contratuais, planos e preços, período de teste, cancelamento, responsabilidades das partes e suporte."
  path="/termos"
  noindex={false}
  {schemas}
/>

<main class="mx-auto max-w-3xl px-6 py-16 md:py-24">

  <!-- Aviso de template -->
  <aside class="mb-10 rounded-2xl border border-amber-500/40 bg-amber-500/10 p-5">
    <p class="text-sm font-semibold text-amber-200">
      ⚠️ Documento de referência inicial
    </p>
    <p class="mt-2 text-sm text-amber-100/80">
      Este texto é um <strong>template genérico</strong> baseado em práticas comuns de LGPD e
      e-commerce SaaS no Brasil. <strong>Deve ser revisado por consultoria jurídica</strong> antes
      do uso oficial. Não substitui aconselhamento legal qualificado.
    </p>
  </aside>

  <header class="mb-10">
    <h1 class="text-3xl font-bold text-white md:text-4xl">Termos de Uso</h1>
    <p class="mt-2 text-sm text-white/50">
      Última atualização: {FORMATTED}
    </p>
  </header>

  <article class="prose-legal space-y-8 text-sm leading-relaxed text-white/70">

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">1. Objeto</h2>
      <p>
        Estes Termos de Uso (“Termos”) regulam o acesso e uso da plataforma {SITE_NAME}
        (“Plataforma”), de propriedade da {CONTACT.legalName}, inscrita no CNPJ sob o nº
        {CONTACT.cnpj}, com sede em {CONTACT.addressLocality}/{CONTACT.addressRegion}. Ao se cadastrar e utilizar a Plataforma, você (“Usuário”) declara
        ter lido, compreendido e aceitado integralmente estes Termos.
      </p>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">2. Cadastro e conta</h2>
      <p>
        O cadastro é gratuito e requer informações verdadeiras, completas e atualizadas. O Usuário
        é responsável pela guarda das credenciais de acesso e por todas as atividades realizadas
        em sua conta. Em caso de uso indevido ou comprometimento da conta, o Usuário deve
        comunicar imediatamente a Plataforma pelo e-mail {CONTACT.email}.
      </p>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">3. Planos e cobrança</h2>
      <p>
        A Plataforma é oferecida em modelo de assinatura recorrente mensal. Os preços vigentes
        estão publicados em <a href="/precos" class="text-accent-400 hover:underline">/precos</a>.
        O período de teste gratuito (trial) é de 7 dias, sem necessidade de cartão de crédito.
        Após o trial, o Usuário deve cadastrar forma de pagamento para continuar usando a
        Plataforma. Pagamentos são processados via gateway Asaas, com opções de cartão de crédito
        recorrente, PIX e boleto bancário.
      </p>
      <p>
        A cobrança das mensalidades dos alunos do Usuário é feita pela conta Asaas que o próprio
        Usuário conecta à Plataforma. {SITE_NAME} não recebe valores dos alunos — atua apenas
        como software de gestão.
      </p>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">4. Cancelamento</h2>
      <p>
        O Usuário pode cancelar a assinatura a qualquer momento pelo painel da Plataforma, sem
        multa ou fidelidade. O cancelamento é efetivado ao fim do ciclo já pago — o acesso é
        mantido até essa data. Após o cancelamento, os dados ficam disponíveis para exportação
        por 30 dias e são definitivamente removidos após esse prazo.
      </p>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">5. Propriedade intelectual</h2>
      <p>
        Todo o conteúdo da Plataforma — incluindo design, código-fonte, marca, layout e
        documentação — é de propriedade exclusiva da {CONTACT.legalName} e protegido por
        legislação de direitos autorais. É vedada qualquer cópia, distribuição, engenharia
        reversa, modificação ou uso comercial sem autorização expressa.
      </p>
      <p>
        Os dados que o Usuário insere na Plataforma (alunos, contratos, materiais didáticos,
        notas pedagógicas) permanecem de sua propriedade. {SITE_NAME} apenas armazena e processa
        esses dados para prestar o serviço, sem qualquer pretensão de propriedade.
      </p>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">6. Responsabilidades do Usuário</h2>
      <ul class="ml-5 list-disc space-y-1.5">
        <li>Manter informações cadastrais atualizadas;</li>
        <li>Não utilizar a Plataforma para fins ilícitos ou em violação a estes Termos;</li>
        <li>Obter consentimento dos alunos para tratamento de dados pessoais quando aplicável;</li>
        <li>Pagar as mensalidades nas datas devidas;</li>
        <li>Respeitar direitos autorais ao subir materiais didáticos.</li>
      </ul>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">7. Limitações de responsabilidade</h2>
      <p>
        A {SITE_NAME} envida esforços razoáveis para manter a Plataforma disponível e operante,
        mas não garante 100% de disponibilidade. Não nos responsabilizamos por:
      </p>
      <ul class="ml-5 mt-2 list-disc space-y-1.5">
        <li>Falhas de serviços de terceiros (Asaas, DocuSeal, provedores de e-mail, WhatsApp);</li>
        <li>Interrupções decorrentes de manutenção programada (avisadas com antecedência);</li>
        <li>Perda de dados decorrente de uso indevido ou de ações do próprio Usuário;</li>
        <li>Consequências legais ou financeiras decorrentes do uso da Plataforma pelo Usuário em
          sua atividade comercial.</li>
      </ul>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">8. Modificações destes Termos</h2>
      <p>
        Estes Termos podem ser atualizados periodicamente. Mudanças significativas serão
        comunicadas por e-mail com antecedência mínima de 30 dias. O uso contínuo da Plataforma
        após a vigência da nova versão configura aceitação.
      </p>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">9. Foro</h2>
      <p>
        Fica eleito o foro da Comarca de São Paulo/SP para dirimir quaisquer controvérsias
        decorrentes destes Termos, com renúncia expressa a qualquer outro, por mais privilegiado
        que seja.
      </p>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">10. Contato</h2>
      <p>
        Dúvidas ou solicitações relativas a estes Termos: <a href={`mailto:${CONTACT.email}`} class="text-accent-400 hover:underline">{CONTACT.email}</a>.
      </p>
    </section>

  </article>

</main>
