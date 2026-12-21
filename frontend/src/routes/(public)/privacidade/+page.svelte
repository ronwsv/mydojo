<script lang="ts">
  import SeoHead from '$lib/components/seo/SeoHead.svelte';
  import { CONTACT, SITE_NAME } from '$lib/seo/constants';
  import { breadcrumbListSchema } from '$lib/seo/schemas';

  const LAST_UPDATED = '2026-11-26';
  const FORMATTED = new Date(`${LAST_UPDATED}T12:00:00`).toLocaleDateString('pt-BR');

  $: schemas = [
    breadcrumbListSchema([
      { name: 'Início', path: '/' },
      { name: 'Política de Privacidade', path: '/privacidade' },
    ]),
  ];
</script>

<SeoHead
  title="Política de Privacidade — MyDojo"
  description="Como o MyDojo trata seus dados pessoais conforme a LGPD: dados coletados, base legal, compartilhamento, direitos do titular e contato do DPO."
  path="/privacidade"
  {schemas}
/>

<main class="mx-auto max-w-3xl px-6 py-16 md:py-24">

  <!-- Aviso de template -->
  <aside class="mb-10 rounded-2xl border border-amber-500/40 bg-amber-500/10 p-5">
    <p class="text-sm font-semibold text-amber-200">
      ⚠️ Documento de referência inicial
    </p>
    <p class="mt-2 text-sm text-amber-100/80">
      Este texto é um <strong>template genérico</strong> baseado em práticas comuns de LGPD para
      SaaS no Brasil. <strong>Deve ser revisado por consultoria jurídica</strong> antes do uso
      oficial. Não substitui aconselhamento legal qualificado.
    </p>
  </aside>

  <header class="mb-10">
    <h1 class="text-3xl font-bold text-white md:text-4xl">Política de Privacidade</h1>
    <p class="mt-2 text-sm text-white/50">
      Última atualização: {FORMATTED}
    </p>
  </header>

  <article class="prose-legal space-y-8 text-sm leading-relaxed text-white/70">

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">1. Controlador dos dados</h2>
      <p>
        {CONTACT.legalName}, inscrita no CNPJ sob o nº {CONTACT.cnpj}, com sede em
        {CONTACT.addressLocality}/{CONTACT.addressRegion}, responsável pela plataforma {SITE_NAME}, é o
        Controlador dos dados pessoais tratados em sua relação com você (“Titular”), nos termos
        da Lei nº 13.709/2018 (Lei Geral de Proteção de Dados — LGPD).
      </p>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">2. Dados coletados</h2>
      <p>
        Coletamos os seguintes dados, conforme o tipo de relação:
      </p>
      <ul class="ml-5 mt-2 list-disc space-y-1.5">
        <li><strong class="text-white">De professores/escolas (clientes da Plataforma)</strong>: nome completo, e-mail, telefone, CPF/CNPJ, endereço, dados de pagamento (processados pelo Asaas — não armazenamos número de cartão), credenciais de acesso, histórico de uso da Plataforma.</li>
        <li><strong class="text-white">De alunos cadastrados pelos professores</strong>: nome, e-mail, telefone, data de nascimento, dados do responsável (quando menor), modalidade e faixa, histórico de aulas, notas pedagógicas, materiais didáticos compartilhados. Esses dados são inseridos pelo professor que é o Controlador dos dados do aluno; {SITE_NAME} atua como Operador.</li>
        <li><strong class="text-white">Dados técnicos</strong>: IP, navegador, dispositivo, logs de acesso. Coletados via cookies essenciais e logs do servidor.</li>
      </ul>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">3. Base legal e finalidades</h2>
      <p>
        Tratamos dados pessoais com as seguintes bases legais e finalidades:
      </p>
      <ul class="ml-5 mt-2 list-disc space-y-1.5">
        <li><strong class="text-white">Execução de contrato (art. 7º, V LGPD)</strong>: prestar o serviço da Plataforma, processar pagamentos, emitir contratos.</li>
        <li><strong class="text-white">Cumprimento de obrigação legal (art. 7º, II LGPD)</strong>: emissão de notas fiscais, atendimento a autoridades.</li>
        <li><strong class="text-white">Legítimo interesse (art. 7º, IX LGPD)</strong>: prevenção a fraude, melhoria do produto, comunicações de produto e suporte.</li>
        <li><strong class="text-white">Consentimento (art. 7º, I LGPD)</strong>: comunicações de marketing (opt-in explícito).</li>
      </ul>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">4. Compartilhamento com terceiros</h2>
      <p>
        Compartilhamos dados estritamente com Operadores necessários ao funcionamento do serviço,
        sob contrato com obrigação de proteção, divididos nas seguintes categorias:
      </p>
      <ul class="ml-5 mt-2 list-disc space-y-1.5">
        <li><strong class="text-white">Gateway de pagamentos</strong>: processamento de cobranças via PIX, boleto e cartão. Dados: nome, CPF/CNPJ, e-mail, valor da cobrança.</li>
        <li><strong class="text-white">Plataforma de assinatura eletrônica</strong>: emissão de contratos com validade jurídica. Dados: nome, e-mail, IP, conteúdo do contrato.</li>
        <li><strong class="text-white">Provedor de e-mail transacional</strong>: envio de notificações por e-mail. Dados: nome, e-mail, conteúdo da mensagem.</li>
        <li><strong class="text-white">Provedor de mensageria WhatsApp</strong>: envio de notificações via WhatsApp. Dados: nome, número de telefone, conteúdo da mensagem.</li>
        <li><strong class="text-white">Provedor de IA</strong>: processamento de IA para feedback pedagógico estruturado. Dados: texto das notas inseridas pelo professor (sem nome do aluno).</li>
      </ul>
      <p>
        A lista nominal e atualizada dos Operadores específicos contratados pode ser solicitada
        a qualquer momento pelo e-mail <a href={`mailto:${CONTACT.email}`} class="text-accent-400 hover:underline">{CONTACT.email}</a>.
      </p>
      <p class="mt-3">
        Não vendemos dados pessoais para terceiros sob nenhuma circunstância.
      </p>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">5. Direitos do titular (art. 18 LGPD)</h2>
      <p>
        Você tem direito a:
      </p>
      <ul class="ml-5 mt-2 list-disc space-y-1.5">
        <li>Confirmação da existência de tratamento;</li>
        <li>Acesso aos dados;</li>
        <li>Correção de dados incompletos, inexatos ou desatualizados;</li>
        <li>Anonimização, bloqueio ou eliminação de dados desnecessários, excessivos ou tratados em desconformidade;</li>
        <li>Portabilidade dos dados a outro fornecedor de serviço;</li>
        <li>Eliminação dos dados tratados com seu consentimento;</li>
        <li>Informação sobre entidades com as quais compartilhamos seus dados;</li>
        <li>Revogação do consentimento.</li>
      </ul>
      <p>
        Para exercer qualquer direito, envie solicitação para <a href={`mailto:${CONTACT.email}`} class="text-accent-400 hover:underline">{CONTACT.email}</a>. Respondemos em até 15 dias.
      </p>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">6. Segurança</h2>
      <ul class="ml-5 list-disc space-y-1.5">
        <li>Todo tráfego sob HTTPS com transporte seguro forçado;</li>
        <li>Senhas armazenadas em formato não recuperável (hash criptográfico);</li>
        <li>Credenciais de gateways de pagamento armazenadas com criptografia em repouso;</li>
        <li>Autenticação por tokens com rotação periódica;</li>
        <li>Isolamento multi-tenant: dados de cada conta são completamente segregados;</li>
        <li>Conjunto completo de cabeçalhos de segurança em conformidade com práticas atuais de mercado;</li>
        <li>Logs de acesso e auditoria de operações críticas.</li>
      </ul>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">7. Retenção</h2>
      <p>
        Mantemos os dados enquanto durar a relação contratual. Após o cancelamento da conta, os
        dados ficam disponíveis para exportação por 30 dias e são definitivamente eliminados em
        seguida, exceto quando a retenção for exigida por lei (ex: dados fiscais, retidos
        conforme prazos da Receita Federal).
      </p>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">8. Cookies</h2>
      <p>
        Utilizamos apenas cookies estritamente necessários ao funcionamento da Plataforma —
        autenticação, preferências de idioma, sessão. Não utilizamos cookies de rastreamento de
        terceiros para publicidade.
      </p>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">9. Encarregado pelo Tratamento de Dados (DPO)</h2>
      <p>
        Encarregado: a definir.
        <br />Contato: <a href={`mailto:${CONTACT.email}`} class="text-accent-400 hover:underline">{CONTACT.email}</a>
      </p>
    </section>

    <section>
      <h2 class="mb-3 text-lg font-semibold text-white">10. Alterações desta política</h2>
      <p>
        Esta Política pode ser atualizada periodicamente. Mudanças significativas serão
        comunicadas por e-mail com antecedência razoável. A data da última atualização aparece no
        topo deste documento.
      </p>
    </section>

  </article>

</main>
