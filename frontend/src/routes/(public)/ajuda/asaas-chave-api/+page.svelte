<script lang="ts">
  import SeoHead from '$lib/components/seo/SeoHead.svelte';
  import { breadcrumbListSchema } from '$lib/seo/schemas';

  $: schemas = [
    breadcrumbListSchema([
      { name: 'Início', path: '/' },
      { name: 'Ajuda', path: '/ajuda/asaas-chave-api' },
      { name: 'Chave de API do Asaas', path: '/ajuda/asaas-chave-api' },
    ]),
  ];

  const problemas = [
    ['Chave inválida ou falha ao conectar', 'Confira se o ambiente bate com a chave: chave de produção em Produção, chave de teste em Sandbox. Copie de novo, sem espaços antes ou depois.'],
    ['Perdi a chave', 'Gere uma nova no Asaas e cole de novo no Bazarof. Se quiser, desabilite ou apague a antiga no painel do Asaas.'],
    ['Webhook amarelo (não configurado)', 'Clique em "Verificar webhook" no cartão. Se continuar, o Bazarof mostra o passo a passo manual na própria tela.'],
    ['Conta Asaas ainda em análise', 'Aguarde a aprovação do Asaas. Sem ela a chave de produção não funciona.'],
    ['Quero trocar de conta Asaas', 'Antes de reconectar, remova o webhook antigo no painel da conta anterior (Integrações → Webhooks). Depois conecte a nova.'],
    ['A cobrança parou de funcionar depois de meses', 'O Asaas desabilita chaves sem uso por 3 meses e as expira de vez após 6. Gere uma chave nova e conecte de novo.'],
  ];
</script>

<SeoHead
  title="Como criar a chave de API do Asaas e conectar ao Bazarof"
  description="Passo a passo para gerar a chave de API na sua conta Asaas e conectá-la ao Bazarof, para cobrar alunos por Pix, boleto e cartão com baixa automática."
  path="/ajuda/asaas-chave-api"
  {schemas}
/>

<main class="mx-auto max-w-3xl px-6 py-16 md:py-24">
  <header class="mb-10">
    <p class="mb-3 text-sm font-semibold uppercase tracking-widest text-accent-500">Ajuda</p>
    <h1 class="text-3xl font-bold text-white md:text-5xl">Como conectar o Asaas ao Bazarof</h1>
    <p class="mt-4 text-base leading-relaxed text-white/70">
      Para gerar cobranças (Pix, boleto, cartão) e dar baixa automática nos pagamentos, o Bazarof
      precisa de uma <strong class="text-white">chave de API</strong> da sua conta Asaas. É uma senha
      de acesso que você cria no Asaas e cola uma vez no Bazarof. Leva uns 5 minutos.
    </p>
    <p class="mt-4 rounded-xl border border-white/10 bg-white/5 p-4 text-sm text-white/70">
      <strong class="text-white">Antes de começar:</strong> você precisa de uma conta Asaas
      <strong class="text-white">aprovada</strong> (cadastro e documentos concluídos). Ainda não tem?
      Crie em <a href="https://www.asaas.com" rel="noopener" class="text-accent-500 underline">asaas.com</a>
      e conclua a verificação primeiro.
    </p>
  </header>

  <section class="mb-12">
    <h2 class="mb-4 text-2xl font-bold text-white">Parte 1 — Criar a chave no Asaas</h2>
    <ol class="list-decimal space-y-3 pl-6 text-base leading-relaxed text-white/70">
      <li>Entre na sua conta em <strong class="text-white">asaas.com</strong>.</li>
      <li>Abra <strong class="text-white">Integrações</strong> (no menu do seu perfil, no canto superior direito).</li>
      <li>Abra a aba <strong class="text-white">Chaves de API</strong> e clique em <strong class="text-white">Gerar chave de API</strong>.</li>
      <li>Dê um nome, por exemplo <code class="rounded bg-white/10 px-1.5 py-0.5">Bazarof</code>.</li>
      <li>O Asaas pede uma confirmação de segurança (código por e-mail, SMS ou aplicativo). Informe o código.</li>
      <li>
        A chave aparece na tela, começando com <code class="rounded bg-white/10 px-1.5 py-0.5">$aact_</code>.
        <strong class="text-white">Copie agora, inteira</strong>, com o <code class="rounded bg-white/10 px-1.5 py-0.5">$</code>
        do começo e sem espaços.
      </li>
    </ol>

    <figure class="mt-6">
      <img
        src="/ajuda/asaas-chaves-api.png"
        alt="Tela Integrações, aba Chaves de API, do painel do Asaas, com o botão Gerar chave de API e a lista de chaves criadas"
        width="1248"
        height="846"
        loading="lazy"
        class="rounded-xl border border-white/10"
      />
      <figcaption class="mt-2 text-sm text-white/50">Integrações → Chaves de API, no painel do Asaas.</figcaption>
    </figure>

    <div class="mt-6 space-y-3 rounded-xl border border-yellow-700/60 bg-yellow-950/30 p-4 text-sm text-yellow-100/90">
      <p><strong>Ela só é mostrada uma vez.</strong> Se fechar a tela sem copiar, é preciso gerar outra.</p>
      <p>
        A chave dá acesso total à sua conta Asaas. Não envie por e-mail, WhatsApp nem print.
        Cole só dentro do Bazarof.
      </p>
    </div>
  </section>

  <section class="mb-12">
    <h2 class="mb-4 text-2xl font-bold text-white">Parte 2 — Colar a chave no Bazarof</h2>
    <ol class="list-decimal space-y-3 pl-6 text-base leading-relaxed text-white/70">
      <li>No Bazarof, abra <strong class="text-white">Configurações → Financeiro</strong>.</li>
      <li>
        Em <strong class="text-white">Conectar conta Asaas</strong>, escolha o <strong class="text-white">Ambiente</strong>:
        <ul class="mt-2 list-disc space-y-1 pl-6">
          <li><strong class="text-white">Sandbox (testes):</strong> conta de teste do Asaas (sandbox.asaas.com, separada da real), sem dinheiro de verdade. Use para experimentar.</li>
          <li><strong class="text-white">Produção:</strong> sua conta real, com a chave criada na Parte 1. Use para cobrar alunos de verdade.</li>
        </ul>
      </li>
      <li>Cole a chave no campo <strong class="text-white">Chave de API</strong>.</li>
      <li>Clique em <strong class="text-white">Conectar e testar</strong>.</li>
      <li>Se der certo, aparece "Conta Asaas conectada e webhook configurado automaticamente!".</li>
    </ol>
  </section>

  <section class="mb-12">
    <h2 class="mb-4 text-2xl font-bold text-white">Parte 3 — Conferir</h2>
    <ul class="list-disc space-y-2 pl-6 text-base leading-relaxed text-white/70">
      <li>Na mesma tela, o cartão <strong class="text-white">Webhook do Asaas</strong> deve estar verde. É ele que avisa o Bazarof quando um aluno paga.</li>
      <li>Gere uma cobrança pequena para você mesmo (ou um aluno de teste) e confira se ela aparece no Financeiro.</li>
    </ul>
  </section>

  <section class="mb-12">
    <h2 class="mb-4 text-2xl font-bold text-white">Problemas comuns</h2>
    <div class="space-y-3">
      {#each problemas as [titulo, texto]}
        <details class="group rounded-xl border border-white/10 bg-white/5 p-5">
          <summary class="cursor-pointer font-semibold text-white">{titulo}</summary>
          <p class="mt-3 text-sm leading-relaxed text-white/70">{texto}</p>
        </details>
      {/each}
    </div>
  </section>

  <p class="text-sm text-white/50">Dúvidas? Fale com o suporte pelo próprio Bazarof.</p>
</main>
