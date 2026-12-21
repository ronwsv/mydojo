<script lang="ts">
  import WhatsAppFloat from '$lib/components/WhatsAppFloat.svelte';
  import SiteHeader from '$lib/components/site/SiteHeader.svelte';
  import BrandProfiles from '$lib/components/site/BrandProfiles.svelte';
  import SeoHead from '$lib/components/seo/SeoHead.svelte';
  import {
    organizationSchema,
    softwareApplicationSchema,
    websiteSchema,
  } from '$lib/seo/schemas';

  // Landing page é sempre pública — usuários logados a veem normalmente.
  // O cabeçalho (SiteHeader) é o mesmo do blog e das páginas avulsas.

  let formSubmitted = false;

  // Formulário de contato
  let contactName    = '';
  let contactEmail   = '';
  let contactMessage = '';

  const WHATSAPP_NUMBER = '5511957898152';

  function handleContactSubmit() {
    const text = [
      `Olá! Me chamo *${contactName.trim()}* (${contactEmail.trim()}).`,
      '',
      contactMessage.trim(),
    ].join('\n');

    const url = `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(text)}`;
    window.open(url, '_blank', 'noopener,noreferrer');
    formSubmitted = true;
  }

  // Scroll suave para seções (nome distinto para não sombrear window.scrollTo)
  function scrollToSection(id: string) {
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' });
  }

  // ──────────────────────────────────────────────────────────────
  // Dados das seções
  //
  // Copy desta versão: a página vende ORGANIZAÇÃO DA OPERAÇÃO, não
  // "o sistema cobra por você" nem captação de alunos. O site é vitrine
  // (apresenta o negócio), não ferramenta de aquisição.
  // ──────────────────────────────────────────────────────────────

  // 03 — Desafios. Três frentes onde a informação se espalha.
  const pains = [
    {
      icon: 'M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z',
      title: 'Cadastro de alunos',
      body: 'Informações espalhadas dificultam o acesso e o acompanhamento de cada aluno.',
    },
    {
      icon: 'M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z',
      title: 'Mensalidades e cobranças',
      body: 'Vencimentos, pagamentos e valores em aberto precisam ser acompanhados constantemente.',
    },
    {
      icon: 'M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z',
      title: 'Contratos e documentos',
      body: 'Contratos, assinaturas e documentos precisam estar organizados e disponíveis quando você precisar.',
    },
  ];

  // 05 — Funcionalidades. Ordem: o ciclo da operação (cadastro →
  // matrícula → dinheiro → agenda → contrato) e depois o entorno.
  // Os quatro marcos do mês, na faixa ancorada no rodapé da dobra do hero.
  // Vivem aqui como texto — a arte anterior trazia tudo chapado no PNG.
  const heroBenefits = [
    { icon: 'M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z', label: 'Contrato assinado' },
    { icon: 'M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z', label: 'Fatura na data' },
    { icon: 'M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z', label: 'Aluno em dia' },
    { icon: 'M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.519 4.674a1 1 0 00.95.69h4.915c.969 0 1.371 1.24.588 1.81l-3.976 2.888a1 1 0 00-.363 1.118l1.518 4.674c.3.922-.755 1.688-1.538 1.118l-3.976-2.888a1 1 0 00-1.176 0l-3.976 2.888c-.783.57-1.838-.196-1.538-1.118l1.518-4.674a1 1 0 00-.363-1.118l-3.976-2.888c-.783-.57-.38-1.81.588-1.81h4.914a1 1 0 00.951-.69l1.519-4.674z', label: 'Mês fechado' },
  ];

  const features = [
    {
      icon: 'M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z',
      title: 'Cadastro de alunos',
      body: 'Mantenha os dados dos seus alunos organizados em um único lugar.',
    },
    {
      icon: 'M18 9v3m0 0v3m0-3h3m-3 0h-3m-2-5a4 4 0 11-8 0 4 4 0 018 0zM3 20a6 6 0 0112 0v1H3v-1z',
      title: 'Matrícula',
      body: 'Registre novos alunos e organize as informações da matrícula.',
    },
    {
      icon: 'M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z',
      title: 'Mensalidades',
      body: 'Programe valores, vencimentos e recorrências.',
    },
    {
      icon: 'M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 003-3V8a3 3 0 00-3-3H6a3 3 0 00-3 3v8a3 3 0 003 3z',
      title: 'Cobrança integrada',
      body: 'Envie cobranças por Pix, boleto ou cartão e acompanhe os pagamentos.',
    },
    {
      icon: 'M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z',
      title: 'Inadimplência',
      body: 'Visualize valores em aberto e acompanhe os pagamentos em atraso.',
    },
    {
      icon: 'M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z',
      title: 'Agenda integrada',
      body: 'Organize aulas, horários, faltas e reposições.',
    },
    {
      icon: 'M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z',
      title: 'Contratos com assinatura digital',
      body: 'Gere contratos e envie para assinatura digital.',
    },
    {
      icon: 'M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z',
      title: 'Portal do aluno',
      body: 'Faturas, recibos, contrato, agenda e histórico disponíveis para o aluno.',
    },
    {
      icon: 'M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z',
      title: 'CRM educacional',
      body: 'Mantenha histórico, status e informações dos alunos organizados.',
    },
    {
      icon: 'M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z',
      title: 'Documentos',
      body: 'Centralize documentos e informações importantes da sua operação.',
    },
    {
      icon: 'M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9',
      title: 'Notificações',
      body: 'Envie lembretes relacionados a aulas e mensalidades por e-mail (WhatsApp em breve).',
    },
    {
      icon: 'M13 7h8m0 0v8m0-8l-8 8-4-4-6 6',
      title: 'Controle financeiro',
      body: 'Acompanhe receitas, pagamentos, atrasos, custos e despesas.',
    },
    {
      icon: 'M9 7h6m0 10v-3m-3 3h.01M9 17h.01M9 14h.01M12 14h.01M15 11h.01M12 11h.01M9 11h.01M7 21h10a2 2 0 002-2V5a2 2 0 00-2-2H7a2 2 0 00-2 2v14a2 2 0 002 2z',
      title: 'Portal do contador',
      body: 'Dê ao seu contador acesso às informações financeiras e ao DRE da operação.',
    },
  ];

  // 07 — Comparativo.
  const comparison = [
    { others: 'Cobrança por aluno', bazarof: 'Preço fixo' },
    { others: 'Estruturas complexas', bazarof: 'Feito para professores e escolas em crescimento' },
    { others: 'Gestão separada em diferentes ferramentas', bazarof: 'Tudo em um só lugar' },
    { others: 'Cobranças acompanhadas manualmente', bazarof: 'Cobrança integrada' },
    { others: 'Contador fora da operação', bazarof: 'Portal do contador com DRE' },
  ];

  // 19 — FAQ.
  const faqs = [
    { q: 'Vou ter que cadastrar meus alunos novamente?', a: 'Não. Você pode enviar sua planilha e a equipe do Bazarof realiza a migração.' },
    { q: 'O Bazarof é uma ferramenta de captação de alunos?', a: 'Não. O Bazarof oferece ferramentas para gestão da operação e um site vitrine para apresentação do negócio.' },
    { q: 'O preço muda conforme o número de alunos?', a: 'Não. O valor é fixo e os alunos são ilimitados.' },
    { q: 'O aluno tem acesso ao sistema?', a: 'Sim. O aluno possui um portal próprio.' },
    { q: 'O que o aluno consegue consultar?', a: 'Faturas, recibos, contrato, agenda e histórico, conforme as informações disponibilizadas pela operação.' },
    { q: 'Como funciona a cobrança?', a: 'Você programa as mensalidades e o Bazarof disponibiliza as cobranças por Pix, boleto ou cartão.' },
    { q: 'Meu contador pode acessar?', a: 'Sim. O Bazarof possui um portal específico para o contador.' },
    { q: 'Preciso de cartão para testar?', a: 'Não.' },
    { q: 'Existe fidelidade?', a: 'Não.' },
  ];

  // Controla qual item do FAQ está aberto (acordeão de seleção única).
  let openFaq: number | null = null;
  function toggleFaq(i: number) { openFaq = openFaq === i ? null : i; }

  // 10 — Como funciona. A sequência real de montar um aluno no sistema.
  const operationalFlow = [
    { title: 'Aluno',       body: 'Cadastre os dados do aluno.',                        icon: 'M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z' },
    { title: 'Matrícula',   body: 'Registre a matrícula e as informações necessárias.', icon: 'M18 9v3m0 0v3m0-3h3m-3 0h-3m-2-5a4 4 0 11-8 0 4 4 0 018 0zM3 20a6 6 0 0112 0v1H3v-1z' },
    { title: 'Mensalidade', body: 'Defina o valor, vencimento e recorrência.',          icon: 'M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z' },
    { title: 'Agendamento', body: 'Organize o horário e a recorrência das aulas.',      icon: 'M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z' },
    { title: 'Contrato',    body: 'Gere o contrato e envie para assinatura digital.',   icon: 'M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z' },
  ];

  // 17 — Plano do professor.
  const launchPlan = {
    name: 'Bazarof Professor',
    description: 'Para professores e profissionais que administram sua própria operação.',
    price: 'R$ 97',
    period: '/mês',
    features: [
      'Alunos ilimitados',
      'Cadastro de alunos',
      'Matrícula',
      'Agenda integrada',
      'Mensalidades',
      'Cobrança integrada',
      'Pix, boleto e cartão',
      'Contratos com assinatura digital',
      'Portal do aluno',
      'CRM educacional',
      'Documentos',
      'Notificações por e-mail (WhatsApp em breve)',
      'Controle financeiro',
      'Portal do contador com DRE',
      'Site vitrine',
      'Migração dos alunos',
    ],
    cta: 'Testar grátis por 7 dias',
    href: '/register',
  };
</script>

<SeoHead
  title="Bazarof — gestão para professores de idiomas | R$ 97/mês"
  description="Alunos, agenda, mensalidades, cobrança automática e contratos com assinatura digital em um só sistema. R$ 97/mês, alunos ilimitados. 7 dias grátis."
  path="/"
  schemas={[organizationSchema(), websiteSchema(), softwareApplicationSchema()]}
/>

<!-- ====================================================================
     NAVBAR
     ==================================================================== -->
<SiteHeader fixed />


<!-- ====================================================================
     HERO
     ==================================================================== -->
<!--
  Foto sangrando na dobra inteira, texto sobreposto na faixa escura da
  esquerda. Todo o copy é HTML: a arte anterior trazia o texto chapado
  no PNG, com erros de digitação e ilegível no celular.

  Convenção visual que se repete na página inteira: fundo escuro = os
  bastidores (o que só ela vê); cartão em papel claro = o que o ALUNO
  recebe. Sempre que aparecer papel claro, é artefato do aluno.
-->
<section class="relative overflow-hidden bg-[#0b1829] pt-16">

  <!-- ── Camada da foto ────────────────────────────────────────────────
       No desktop a foto ocupa a dobra inteira e o texto vive sobre a
       faixa escura da esquerda, estendida pelo degradê. No celular essa
       faixa não cabe: a foto vira um topo de 420px que some num degradê
       vertical, e o texto corre por cima dele. -->
  <div class="pointer-events-none absolute inset-x-0 top-0 h-[420px] overflow-hidden lg:h-full">
    <img
      src="/hero-bg-1920.webp"
      srcset="/hero-bg-800.webp 800w, /hero-bg-1280.webp 1280w, /hero-bg-1920.webp 1920w, /hero-bg-2560.webp 2560w"
      sizes="100vw"
      alt=""
      aria-hidden="true"
      fetchpriority="high"
      decoding="async"
      class="h-full w-full object-cover object-[74%_42%] lg:object-[72%_50%]"
    />
    <!-- Degradê vertical (celular) -->
    <div
      class="absolute inset-0 lg:hidden"
      style="background: linear-gradient(180deg, rgba(11,24,41,0.54) 0%, rgba(11,24,41,0.44) 26%, rgba(11,24,41,0.75) 50%, rgba(11,24,41,0.98) 70%, #0b1829 92%);"
    ></div>
    <!-- Degradê lateral (desktop) -->
    <div
      class="absolute inset-0 hidden lg:block"
      style="background: linear-gradient(100deg, #0b1829 0%, #0b1829 24%, rgba(11,24,41,0.97) 38%, rgba(11,24,41,0.68) 52%, rgba(11,24,41,0.27) 68%, rgba(11,24,41,0) 88%);"
    ></div>
  </div>

  <!-- ── Texto sobreposto ──────────────────────────────────────────── -->
  <div class="relative mx-auto max-w-7xl px-6">
    <div class="max-w-[37rem] pb-16 pt-[13.5rem] lg:pb-[9.5rem] lg:pt-[8.5rem]">

      <p class="mb-5 text-xs font-semibold uppercase tracking-[0.18em] text-accent-500">
        Para professores de idiomas e escolas em crescimento
      </p>

      <h1 class="font-display text-[2.6rem] font-semibold leading-[1.05] tracking-[-0.02em] text-white sm:text-6xl lg:text-[3.9rem]">
        Transforme a gestão
        <span class="block text-accent-400">do seu negócio!</span>
      </h1>

      <p class="mt-7 max-w-[30rem] text-lg leading-relaxed text-white/65">
        Cadastro de alunos, matrícula, controle de agenda, programação de mensalidades, cobrança
        integrada, contratos com assinatura digital, tudo em um só lugar!
      </p>

      <div class="mt-10 flex flex-col gap-3 sm:flex-row">
        <a
          href="/register"
          class="rounded-xl bg-accent-500 px-8 py-4 text-center text-base font-semibold text-white transition hover:bg-accent-600"
        >
          Testar grátis por 7 dias
        </a>
        <button
          on:click={() => scrollToSection('how-it-works')}
          class="rounded-xl border border-white/15 px-8 py-4 text-base font-medium text-white/70 transition hover:border-white/35 hover:text-white"
        >
          Ver como funciona
        </button>
      </div>

      <p class="mt-6 text-sm text-white/40">
        Sem cartão de crédito · Sem fidelidade · Alunos ilimitados
      </p>

    </div>
  </div>

  <!-- ── Os quatro marcos do mês, ancorados no rodapé da dobra ─────── -->
  <div class="relative border-t border-white/10 bg-[#080f1a]/80 backdrop-blur-sm">
    <ul class="mx-auto grid max-w-7xl grid-cols-2 gap-x-6 gap-y-4 px-6 py-6 sm:grid-cols-4">
      {#each heroBenefits as benefit}
        <li class="flex items-center gap-2.5">
          <svg class="h-5 w-5 shrink-0 text-accent-500" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24" aria-hidden="true">
            <path stroke-linecap="round" stroke-linejoin="round" d={benefit.icon}/>
          </svg>
          <span class="text-sm font-medium text-white/65">{benefit.label}</span>
        </li>
      {/each}
    </ul>
  </div>

</section>


<!-- ====================================================================
     SEÇÃO DEMO — Screencast do site vitrine dentro de um mockup de navegador
     ==================================================================== -->
<section class="bg-[#0f1e33] py-24">
  <div class="mx-auto max-w-5xl px-6">
    <div class="mb-10 text-center">
      <p class="text-sm font-semibold uppercase tracking-widest text-accent-500">Site vitrine</p>
      <h2 class="mt-2 font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
        Apresente seu negócio<br/>de forma profissional.
      </h2>
      <p class="mx-auto mt-3 max-w-2xl text-base text-white/55">
        Tenha um site vitrine para apresentar sua empresa, seus serviços e suas informações
        em um único lugar. Uma presença digital profissional para o seu negócio.
      </p>
    </div>

    <!-- Mockup de janela de navegador -->
    <div class="overflow-hidden rounded-xl border border-white/10 bg-[#0b1829] shadow-2xl">
      <!-- Barra do navegador -->
      <div class="flex items-center gap-2 border-b border-white/10 bg-[#1a2942] px-4 py-3">
        <span class="h-3 w-3 rounded-full bg-[#ff5f57]"></span>
        <span class="h-3 w-3 rounded-full bg-[#febc2e]"></span>
        <span class="h-3 w-3 rounded-full bg-[#28c840]"></span>
        <div class="ml-3 flex-1">
          <div class="mx-auto max-w-md rounded-md bg-[#0b1829] px-3 py-1 text-center text-xs text-white/40">
            bazarof.com.br/sua-escola
          </div>
        </div>
      </div>
      <!-- Vídeo do tour (autoplay, mudo, em loop).
           - poster: primeiro frame estático como fallback se o autoplay
             for bloqueado pelo browser (regra de mídia sem interação).
           - preload="metadata": baixa dimensões/duração sem o vídeo todo.
           - controls: usuário consegue dar play manual se autoplay falhar. -->
      <video
        src="/demo-tour.mp4"
        poster="/demo-tour-poster.jpg"
        autoplay
        loop
        muted
        playsinline
        preload="metadata"
        controls
        class="block w-full"
        aria-label="Demonstração do site vitrine de uma escola no Bazarof"
      ></video>
    </div>

    <div class="mt-8 text-center">
      <a
        href="/register"
        class="inline-block rounded-lg bg-accent-500 px-7 py-3 font-semibold text-white transition hover:brightness-110"
      >
        Criar meu site grátis por 7 dias
      </a>
    </div>
  </div>
</section>


<!-- ====================================================================
     SEÇÃO DE DOR — Identifica o problema
     ==================================================================== -->
<section class="bg-[#0f1e33] py-24">
  <div class="mx-auto max-w-7xl px-6">

    <div class="mb-16 text-center">
      <p class="mb-3 text-sm font-semibold uppercase tracking-widest text-accent-500">Se isso soa familiar</p>
      <h2 class="font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
        Sua operação está ficando<br/>difícil de administrar?
      </h2>
      <p class="mx-auto mt-4 max-w-xl text-white/50">
        Cadastro de alunos, matrícula, agenda, mensalidades, cobranças, contratos e documentos
        podem acabar espalhados entre planilhas, WhatsApp e diferentes ferramentas.
      </p>
    </div>

    <div class="grid gap-6 md:grid-cols-3">
      {#each pains as pain}
        <div class="group rounded-2xl border border-white/5 bg-white/3 p-8 transition hover:border-accent-500/30 hover:bg-white/5">
          <div class="mb-5 flex h-12 w-12 items-center justify-center rounded-xl bg-accent-500/10">
            <svg class="h-6 w-6 text-accent-500" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d={pain.icon}/>
            </svg>
          </div>
          <h3 class="mb-3 text-lg font-bold text-white">{pain.title}</h3>
          <p class="text-sm leading-relaxed text-white/50">{pain.body}</p>
        </div>
      {/each}
    </div>

    <!-- Fecho da seção: a promessa, em uma linha. -->
    <p class="mt-12 border-l-2 border-accent-500 py-2 pl-8 font-display text-2xl font-semibold leading-snug text-white md:text-3xl">
      O Bazarof reúne sua operação em um só lugar.
    </p>

  </div>
</section>


<!-- ====================================================================
     O QUE O BAZAROF RESOLVE — faixa de transição entre o problema e o
     catálogo de funcionalidades. Fundo #080f1a para não encostar nos
     vizinhos (#0f1e33 acima, #0b1829 abaixo).
     ==================================================================== -->
<section class="border-y border-white/5 bg-[#080f1a] py-20">
  <div class="mx-auto max-w-3xl px-6 text-center">
    <p class="mb-4 text-xs font-semibold uppercase tracking-[0.18em] text-accent-500">Gestão organizada</p>
    <h2 class="font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
      Menos planilhas.<br/>Menos tarefas manuais.
    </h2>
    <p class="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-white/50">
      Cadastro, matrícula, agenda, mensalidades, cobranças, contratos, documentos e controle
      financeiro em um único sistema.
    </p>
    <p class="mt-8 font-display text-xl font-semibold leading-snug text-white md:text-2xl">
      Você centraliza a operação.<br/>
      <span class="text-accent-400">O Bazarof organiza as informações.</span>
    </p>
  </div>
</section>


<!-- ====================================================================
     FEATURES — O que o sistema faz
     ==================================================================== -->
<section id="features" class="bg-[#0b1829] py-24">
  <div class="mx-auto max-w-7xl px-6">

    <div class="mb-16 max-w-2xl">
      <p class="mb-3 text-xs font-semibold uppercase tracking-[0.18em] text-accent-500">Funcionalidades</p>
      <h2 class="font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
        Tudo o que você precisa<br/>para organizar sua operação.
      </h2>
    </div>

    <div class="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
      {#each features as feat}
        <div class="group rounded-2xl border border-white/5 bg-white/3 p-7 transition hover:border-brand-500/40 hover:bg-brand-800/20">
          <div class="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-brand-800/60 ring-1 ring-white/10">
            <svg class="h-5 w-5 text-accent-400" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d={feat.icon}/>
            </svg>
          </div>
          <h3 class="mb-1 font-bold text-white">{feat.title}</h3>
          <p class="text-sm leading-relaxed text-white/50">{feat.body}</p>
        </div>
      {/each}
    </div>

  </div>
</section>


<!-- ====================================================================
     DIFERENCIAL — O que nenhum concorrente oferece
     ==================================================================== -->
<section class="bg-[#0f1e33] py-24">
  <div class="mx-auto max-w-7xl px-6">

    <div class="mb-16 text-center">
      <p class="mb-3 text-sm font-semibold uppercase tracking-widest text-accent-500">O modelo</p>
      <h2 class="font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
        Cadastro, gestão e financeiro.<br/>Uma operação.
      </h2>
      <p class="mx-auto mt-4 max-w-xl text-white/50">
        A maioria das ferramentas resolve apenas uma parte da operação. O Bazarof reúne as
        principais etapas em um único sistema.
      </p>
    </div>

    <div class="grid gap-6 md:grid-cols-3">

      <div class="rounded-2xl border border-accent-500/20 bg-accent-500/5 p-8">
        <div class="mb-5 flex h-12 w-12 items-center justify-center rounded-xl bg-accent-500/15">
          <svg class="h-6 w-6 text-accent-400" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z"/>
          </svg>
        </div>
        <h3 class="mb-2 text-lg font-bold text-white">01 — Cadastro</h3>
        <p class="text-sm leading-relaxed text-white/60">
          Alunos e suas informações organizados.
        </p>
      </div>

      <div class="rounded-2xl border border-accent-500/20 bg-accent-500/5 p-8">
        <div class="mb-5 flex h-12 w-12 items-center justify-center rounded-xl bg-accent-500/15">
          <svg class="h-6 w-6 text-accent-400" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
          </svg>
        </div>
        <h3 class="mb-2 text-lg font-bold text-white">02 — Gestão</h3>
        <p class="text-sm leading-relaxed text-white/60">
          Matrícula, agenda, contratos, documentos e histórico.
        </p>
      </div>

      <div class="rounded-2xl border border-accent-500/20 bg-accent-500/5 p-8">
        <div class="mb-5 flex h-12 w-12 items-center justify-center rounded-xl bg-accent-500/15">
          <svg class="h-6 w-6 text-accent-400" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
          </svg>
        </div>
        <h3 class="mb-2 text-lg font-bold text-white">03 — Financeiro</h3>
        <p class="text-sm leading-relaxed text-white/60">
          Mensalidades, cobranças, pagamentos, atrasos e controle financeiro.
        </p>
      </div>

    </div>

    <!-- Destaque do diferencial -->
    <div class="mt-10 rounded-2xl border border-accent-500/20 bg-gradient-to-r from-accent-500/10 to-transparent px-8 py-7">
      <div class="flex flex-col items-start gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <p class="font-display text-xl font-semibold leading-snug text-white">
            Uma assinatura.<br/>Uma operação.
          </p>
        </div>
        <a
          href="/register"
          class="flex-shrink-0 rounded-xl bg-accent-500 px-6 py-3 text-sm font-bold text-white shadow-lg shadow-accent-500/20 transition hover:bg-accent-600 whitespace-nowrap"
        >
          Começar grátis →
        </a>
      </div>
    </div>

    <!-- 07 — Comparativo -->
    <p class="mb-4 mt-16 text-center text-sm font-semibold uppercase tracking-widest text-accent-500">Por que Bazarof?</p>
    <div class="overflow-hidden rounded-2xl border border-white/10">
      <div class="grid grid-cols-2 border-b border-white/10 bg-white/5">
        <div class="px-5 py-4 text-sm font-semibold text-white/50">Outros sistemas</div>
        <div class="px-5 py-4 text-sm font-semibold text-accent-400">O Bazarof</div>
      </div>
      {#each comparison as row, i}
        <div class="grid grid-cols-2 {i < comparison.length - 1 ? 'border-b border-white/5' : ''}">
          <div class="flex items-start gap-2 px-5 py-4 text-sm text-white/45">
            <svg class="mt-0.5 h-4 w-4 flex-shrink-0 text-white/25" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
            </svg>
            {row.others}
          </div>
          <div class="flex items-start gap-2 bg-accent-500/5 px-5 py-4 text-sm font-medium text-white/80">
            <svg class="mt-0.5 h-4 w-4 flex-shrink-0 text-accent-500" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
            </svg>
            {row.bazarof}
          </div>
        </div>
      {/each}
    </div>

    <!-- 08 — Preço. Fica aqui, no meio da página: o visitante já viu o
         problema, as funcionalidades, o modelo e o comparativo. Os cards
         dos planos vêm bem depois, perto da decisão. -->
    <div class="mt-16 rounded-2xl border border-accent-500/25 bg-accent-500/5 p-8 text-center md:p-12">
      <p class="text-xs font-semibold uppercase tracking-[0.16em] text-accent-500">Preço</p>
      <h3 class="mt-3 font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.5rem]">
        Preço fixo.<br/>Alunos ilimitados.
      </h3>
      <p class="mx-auto mt-5 max-w-xl text-base leading-relaxed text-white/55">
        Sem cobrança por aluno, sem faixas e sem surpresa quando sua operação cresce.
      </p>
      <p class="tabular mt-8 font-display text-5xl font-semibold text-accent-500 md:text-6xl">
        R$ 97<span class="text-2xl font-medium text-white/40 md:text-3xl">/mês</span>
      </p>
      <p class="mt-4 text-sm text-white/45">
        7 dias grátis para conhecer o sistema.
      </p>
      <p class="mt-1 text-sm text-white/45">
        Sem cartão de crédito.
      </p>
    </div>

  </div>
</section>


<!-- ====================================================================
     PORTAIS — Três portais, uma operação
     ==================================================================== -->
<section class="bg-[#0b1829] py-24">
  <div class="mx-auto max-w-7xl px-6">

    <div class="mb-16 text-center">
      <p class="mb-3 text-sm font-semibold uppercase tracking-widest text-accent-500">Estrutura</p>
      <h2 class="font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
        Três portais.<br/>Uma operação.
      </h2>
      <p class="mx-auto mt-4 max-w-xl text-white/50">
        Cada pessoa acessa exatamente o que precisa.
      </p>
    </div>

    <div class="grid gap-6 md:grid-cols-3">

      <!-- Professor -->
      <div class="rounded-2xl border border-white/5 bg-white/3 p-8 transition hover:border-accent-500/20 hover:bg-white/5">
        <div class="mb-5 flex h-12 w-12 items-center justify-center rounded-xl bg-accent-500/10">
          <svg class="h-6 w-6 text-accent-500" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253"/>
          </svg>
        </div>
        <h3 class="mb-3 text-lg font-bold text-white">Professor</h3>
        <p class="text-sm leading-relaxed text-white/50">
          Agenda, alunos, frequência e CRM.
        </p>
      </div>

      <!-- Aluno -->
      <div class="rounded-2xl border border-white/5 bg-white/3 p-8 transition hover:border-accent-500/20 hover:bg-white/5">
        <div class="mb-5 flex h-12 w-12 items-center justify-center rounded-xl bg-accent-500/10">
          <svg class="h-6 w-6 text-accent-500" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/>
          </svg>
        </div>
        <h3 class="mb-3 text-lg font-bold text-white">Aluno</h3>
        <p class="text-sm leading-relaxed text-white/50">
          Mensalidades, documentos, agenda e histórico.
        </p>
      </div>

      <!-- Contador -->
      <div class="rounded-2xl border border-accent-500/30 bg-accent-500/5 p-8 transition hover:border-accent-500/50">
        <div class="mb-5 flex h-12 w-12 items-center justify-center rounded-xl bg-accent-500/15">
          <svg class="h-6 w-6 text-accent-400" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
          </svg>
        </div>
        <div class="mb-3 flex items-center gap-2">
          <h3 class="text-lg font-bold text-white">Contador</h3>
          <span class="rounded-full bg-accent-500/20 px-2 py-0.5 text-xs font-semibold text-accent-400">Não conta no plano</span>
        </div>
        <p class="text-sm leading-relaxed text-white/60">
          Informações financeiras e DRE.
        </p>
      </div>

    </div>

    <!-- Fecho da seção -->
    <p class="mt-12 text-center font-display text-xl font-semibold text-white md:text-2xl">
      Cada acesso com as informações necessárias.
    </p>

  </div>
</section>


<!-- ====================================================================
     COMO FUNCIONA — Fluxo operacional (5 etapas conectadas)
     ==================================================================== -->
<section id="how-it-works" class="bg-[#0f1e33] py-24">
  <div class="mx-auto max-w-7xl px-6">

    <div class="mb-16 text-center">
      <p class="mb-3 text-sm font-semibold uppercase tracking-widest text-accent-500">Como funciona</p>
      <h2 class="font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
        Do cadastro ao contrato.<br/>Tudo em minutos.
      </h2>
      <p class="mx-auto mt-4 max-w-xl text-white/50">
        Cadastro, matrícula, mensalidade, agendamento e contrato — nesta ordem.
      </p>
    </div>

    <!-- Desktop (md+): 5 etapas em linha, todas com a mesma largura e altura
         (items-stretch), ligadas por um conector centralizado na vertical.
         Mobile: cards empilhados com o conector apontando para baixo. -->
    <div class="flex flex-col items-stretch md:flex-row">
      {#each operationalFlow as step, i}
        <!-- Card da etapa -->
        <div class="relative flex min-w-0 flex-1 basis-0 flex-col items-center rounded-2xl border border-white/5 bg-white/3 p-6 text-center transition hover:border-accent-500/20 hover:bg-white/5">
          <span class="absolute left-4 top-4 text-[11px] font-semibold tabular-nums tracking-wider text-white/25">0{i + 1}</span>
          <div class="mb-4 flex h-12 w-12 items-center justify-center rounded-xl border border-accent-500/30 bg-accent-500/10">
            <svg class="h-5 w-5 text-accent-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d={step.icon}/>
            </svg>
          </div>
          <h3 class="mb-2 text-base font-bold text-white">{step.title}</h3>
          <p class="text-xs leading-relaxed text-white/50">{step.body}</p>
        </div>

        <!-- Conector entre etapas (não renderiza após a última): linha em
             degradê laranja + selo redondo com a seta, sempre no meio. -->
        {#if i < operationalFlow.length - 1}
          <div class="relative flex h-14 shrink-0 items-center justify-center md:h-auto md:w-12" aria-hidden="true">
            <!-- Linha vertical (mobile) / horizontal (desktop) -->
            <span class="absolute inset-y-0 left-1/2 w-px -translate-x-1/2 bg-gradient-to-b from-accent-500/0 via-accent-500/50 to-accent-500/0 md:hidden"></span>
            <span class="absolute inset-x-0 top-1/2 hidden h-px -translate-y-1/2 bg-gradient-to-r from-accent-500/0 via-accent-500/50 to-accent-500/0 md:block"></span>
            <!-- Selo com a seta: aponta para baixo no mobile e para a direita no desktop -->
            <span class="relative flex h-8 w-8 items-center justify-center rounded-full border border-accent-500/40 bg-[#0f1e33] text-accent-400 shadow-lg shadow-accent-500/20">
              <svg class="h-4 w-4 rotate-90 md:rotate-0" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
              </svg>
            </span>
          </div>
        {/if}
      {/each}
    </div>

    <p class="mt-12 text-center font-display text-xl font-semibold text-white md:text-2xl">
      Pronto. <span class="text-accent-400">Sua operação está organizada.</span>
    </p>

  </div>
</section>


<!-- ====================================================================
     O QUE O ALUNO RECEBE — o "figurino"

     Esta seção substituiu três depoimentos fictícios (Mariana A.,
     Renata C., Felipe M.). Eles foram removidos por dois motivos:
     depoimento inventado é publicidade enganosa pelo CDC, e o padrão
     — iniciais, sem foto, sem link, repetindo o mesmo "35%" da barra
     de estatísticas — é reconhecível em segundos por qualquer leitor
     desconfiado. O custo de ser pego é maior que a conversão que geram.

     No lugar entra a prova que a gente REALMENTE tem: os artefatos que
     saem no nome do professor. Eles não são feature de software, são
     figurino — mudam a cara que ele tem na frente do aluno, e é isso
     que sustenta cobrar mais caro. Mesma convenção do hero: papel
     claro = o que o aluno vê.
     ==================================================================== -->
<section class="bg-[#0b1829] py-24">
  <div class="mx-auto max-w-6xl px-6">

    <div class="mb-14 max-w-2xl">
      <p class="mb-3 text-xs font-semibold uppercase tracking-[0.18em] text-accent-500">Do outro lado da tela</p>
      <h2 class="font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
        Seu aluno recebe um contrato,<br/>uma fatura e um portal.
      </h2>
      <p class="mt-5 text-base leading-relaxed text-white/50">
        O aluno também faz parte da operação.
      </p>
    </div>

    <div class="grid gap-5 md:grid-cols-3">

      <!-- Contrato -->
      <div class="rounded-2xl bg-[#faf7f2] p-6 shadow-xl shadow-black/30">
        <p class="text-[0.6rem] font-bold uppercase tracking-[0.16em] text-black/35">Na matrícula</p>
        <p class="mt-2 font-display text-lg font-semibold text-[#1e3a5f]">Contrato de prestação de serviço</p>
        <div class="mt-4 flex flex-col gap-1.5" aria-hidden="true">
          <div class="h-1.5 w-full rounded-full bg-black/8"></div>
          <div class="h-1.5 w-11/12 rounded-full bg-black/8"></div>
          <div class="h-1.5 w-full rounded-full bg-black/8"></div>
          <div class="h-1.5 w-8/12 rounded-full bg-black/8"></div>
        </div>
        <div class="mt-4 border-t border-dashed border-black/15 pt-3">
          <p class="font-display text-base italic text-[#1e3a5f]/70">Bruna Martins</p>
          <p class="mt-1 text-[0.65rem] text-black/40">Assinado digitalmente · 02/03 · IP registrado</p>
        </div>
        <p class="mt-4 text-sm leading-relaxed text-black/50">
          Contrato com as informações acordadas e assinatura digital.
        </p>
      </div>

      <!-- Fatura -->
      <div class="rounded-2xl bg-[#faf7f2] p-6 shadow-xl shadow-black/30">
        <p class="text-[0.6rem] font-bold uppercase tracking-[0.16em] text-black/35">Todo mês</p>
        <p class="mt-2 font-display text-lg font-semibold text-[#1e3a5f]">Fatura com Pix, boleto ou cartão</p>
        <div class="tabular mt-4 flex flex-col gap-2 text-sm">
          <div class="flex justify-between text-black/50"><span>Mensalidade de abril</span><span>R$ 480,00</span></div>
          <div class="flex justify-between text-black/50"><span>Vence em</span><span>05/04</span></div>
          <div class="mt-1 rounded-lg bg-accent-500 py-2 text-center text-sm font-semibold text-white">Pagar com Pix</div>
        </div>
        <p class="mt-4 text-sm leading-relaxed text-black/50">
          A mensalidade é disponibilizada conforme a programação definida.
        </p>
      </div>

      <!-- Portal -->
      <div class="rounded-2xl bg-[#faf7f2] p-6 shadow-xl shadow-black/30">
        <p class="text-[0.6rem] font-bold uppercase tracking-[0.16em] text-black/35">Sempre disponível</p>
        <p class="mt-2 font-display text-lg font-semibold text-[#1e3a5f]">Portal do aluno</p>
        <div class="mt-4 flex flex-col gap-2 text-sm">
          {#each ['Faturas e recibos', 'Aulas e reposições', 'Contrato assinado'] as linha}
            <div class="flex items-center justify-between rounded-lg bg-black/4 px-3 py-2 text-black/55">
              <span>{linha}</span>
              <svg class="h-3.5 w-3.5 text-black/25" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
              </svg>
            </div>
          {/each}
        </div>
        <p class="mt-4 text-sm leading-relaxed text-black/50">
          Faturas, recibos, aulas, reposições, contrato e histórico.
        </p>
      </div>

    </div>

    <!-- Fecho da seção -->
    <p class="mt-12 text-center font-display text-xl font-semibold leading-snug text-white md:text-2xl">
      Mais organização para você.<br/>
      <span class="text-accent-400">Mais autonomia para o aluno.</span>
    </p>

  </div>
</section>


<!-- ====================================================================
     12 — MIGRAÇÃO

     Redução de risco. A objeção real de quem já tem alunos não é preço,
     é o trabalho de recadastrar tudo. Fica aqui, logo depois da prova
     do que o aluno recebe e antes da prova de que o produto é real.
     ==================================================================== -->
<section class="bg-[#080f1a] py-24">
  <div class="mx-auto max-w-3xl px-6 text-center">
    <p class="mb-4 text-xs font-semibold uppercase tracking-[0.18em] text-accent-500">Comece com seus alunos</p>
    <h2 class="font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
      Já possui alunos cadastrados?
    </h2>
    <p class="mx-auto mt-6 max-w-xl text-lg leading-relaxed text-white/60">
      Você não precisa começar do zero.
    </p>
    <p class="mx-auto mt-3 max-w-xl text-base leading-relaxed text-white/50">
      Envie sua planilha e a equipe do Bazarof realiza a migração dos seus alunos.
    </p>
    <p class="mt-8 font-display text-xl font-semibold text-white md:text-2xl">
      Comece com sua operação <span class="text-accent-400">já organizada.</span>
    </p>
  </div>
</section>


<!-- ====================================================================
     13 — OPERAÇÃO REAL

     Prova de estágio inicial, sem depoimento inventado: o produto roda
     na operação que deu origem a ele.
     ==================================================================== -->
<section class="bg-[#0f1e33] py-24">
  <div class="mx-auto max-w-3xl px-6">
    <p class="mb-4 text-xs font-semibold uppercase tracking-[0.18em] text-accent-500">Onde estamos</p>
    <h2 class="font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
      Criado a partir<br/>de uma operação real.
    </h2>
    <p class="mt-6 text-base leading-relaxed text-white/60">
      O Bazarof nasceu a partir da experiência de uma operação de ensino de idiomas.
    </p>
    <p class="mt-4 text-base leading-relaxed text-white/50">
      Cadastro de alunos, agenda, contratos, mensalidades, cobranças e financeiro fazem parte da
      operação real utilizada como base para o desenvolvimento da plataforma.
    </p>
    <p class="mt-8 font-display text-xl font-semibold text-white md:text-2xl">
      O produto nasceu de uma <span class="text-accent-400">necessidade real.</span>
    </p>
  </div>
</section>


<!-- ====================================================================
     14 — QUEM CRIOU
     ==================================================================== -->
<section class="bg-[#080f1a] py-24">
  <div class="mx-auto max-w-5xl px-6">

    <div class="grid items-center gap-12 md:grid-cols-[auto_1fr]">

      <!-- Fotos reais dos dois criadores.
           Imagens 320×320 (1:1) — object-cover puro centra perfeitamente
           sem precisar de object-position custom. Se trocar por retrato
           vertical futuramente, voltar a adicionar object-[50%_30%]. -->
      <div class="flex flex-shrink-0 items-center justify-center gap-3 md:flex-col md:gap-4">
        <div class="relative">
          <img src="/dennis.png" alt="Dennis George Viera, fundador do Bazarof"
            class="h-28 w-28 rounded-full object-cover ring-2 ring-accent-500/30 md:h-32 md:w-32"
            loading="lazy"/>
          <span class="absolute -bottom-1 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full bg-accent-500/20 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-accent-300">
            Language Coach
          </span>
        </div>
        <div class="relative">
          <img src="/ron.jpg" alt="Ron Williams Viera, software engineer do Bazarof"
            class="h-28 w-28 rounded-full object-cover ring-2 ring-white/20 md:h-32 md:w-32"
            loading="lazy"/>
          <span class="absolute -bottom-1 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full bg-white/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-white/60">
            Software Engineer
          </span>
        </div>
      </div>

      <!-- Texto -->
      <div class="text-center md:text-left">
        <p class="mb-3 text-sm font-semibold uppercase tracking-widest text-accent-500">Quem criou</p>
        <h2 class="mb-6 text-3xl font-bold text-white md:text-4xl">
          Criado por quem vive<br class="hidden md:inline"/>
          o mercado educacional.
        </h2>
        <p class="mb-4 text-base leading-relaxed text-white/60">
          O Bazarof nasceu da experiência de quem vive diariamente a operação de negócios
          educacionais. <strong class="text-white">Dennis George Viera</strong>, language coach e
          empreendedor, idealizou a plataforma para resolver problemas reais — desorganização,
          cobrança manual, excesso de ferramentas e falta de estrutura operacional.
          <strong class="text-white">Ron Williams Viera</strong>, software engineer, traduziu essa
          visão em código, design e infraestrutura técnica que sustenta o produto.
        </p>
        <p class="text-sm text-white/40">
          — Dennis George Viera <span class="text-white/30">(language coach)</span>
          &nbsp;·&nbsp;
          Ron Williams Viera <span class="text-white/30">(software engineer)</span>
        </p>
      </div>

    </div>

  </div>
</section>


<!-- ====================================================================
     15 — MOBILE
     ==================================================================== -->
<section class="bg-[#0f1e33] py-24">
  <div class="mx-auto max-w-6xl px-6">

    <div class="grid items-center gap-12 md:grid-cols-2">

      <!-- Texto -->
      <div class="text-center md:text-left">
        <p class="mb-3 text-sm font-semibold uppercase tracking-widest text-accent-500">Em qualquer lugar</p>
        <h2 class="mb-6 text-3xl font-bold text-white md:text-4xl">
          Sua operação<br/>na palma da mão.
        </h2>
        <p class="mb-6 text-base leading-relaxed text-white/60">
          Acesse alunos, agenda, mensalidades e informações da operação pelo celular.
          O Bazarof pode ser fixado na tela inicial como aplicativo.
        </p>
        <ul class="flex flex-col gap-3 text-left md:items-start">
          {#each ['Acesso pelo celular', 'Pode ser instalado como PWA', 'Notificações por WhatsApp (em breve)', 'Portal do aluno adaptado para celular'] as bullet}
            <li class="flex items-start gap-2.5 text-sm text-white/70">
              <svg class="mt-0.5 h-4 w-4 flex-shrink-0 text-accent-500" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
              </svg>
              {bullet}
            </li>
          {/each}
        </ul>
      </div>

      <!-- Mockup de celular com screenshot real do Portal do Aluno.
           Mantém moldura (cantos arredondados + notch) para preservar a metáfora
           visual. O conteúdo interno é a imagem real /portal-mobile.png. -->
      <div class="mx-auto flex justify-center md:justify-end">
        <div class="relative h-[540px] w-[270px] rounded-[2.5rem] border-[10px] border-gray-800 bg-gray-800 shadow-2xl shadow-accent-500/10">
          <!-- Notch -->
          <div class="absolute left-1/2 top-0 z-10 h-5 w-24 -translate-x-1/2 rounded-b-2xl bg-gray-800"></div>
          <!-- Tela interna: screenshot real do Portal do Aluno -->
          <div class="h-full w-full overflow-hidden rounded-[1.75rem] bg-[#0f1e33]">
            <img
              src="/portal-mobile.png"
              alt="Portal do Aluno em mobile — agenda, faturas e notificações"
              class="h-full w-full object-cover object-top"
              loading="lazy"
            />
          </div>
        </div>
      </div>

    </div>

  </div>
</section>


<!-- ====================================================================
     16 — INVESTIMENTO

     Comparação "R$ 480 riscado vs R$ 97" — restaurada a pedido.
     A âncora é uma mensalidade de aula particular: mostra que recuperar
     UM aluno inadimplente já paga vários meses de plataforma. A nota de
     rodapé declara a base do cálculo, para o número não parecer inventado.
     ==================================================================== -->
<section class="border-y border-white/5 bg-[#0b1829] py-14">
  <div class="mx-auto max-w-4xl px-6">

    <div class="flex flex-col items-center gap-6 sm:flex-row sm:items-stretch sm:justify-center sm:gap-10">
      <div class="text-center sm:text-right">
        <p class="tabular font-display text-4xl font-semibold text-white/35 line-through decoration-white/20 sm:text-5xl">R$ 480</p>
        <p class="mt-2 max-w-[15rem] text-sm leading-relaxed text-white/40">uma mensalidade de aula particular de idiomas</p>
      </div>

      <div class="hidden w-px bg-white/10 sm:block"></div>

      <div class="text-center sm:text-left">
        <p class="tabular font-display text-4xl font-semibold text-accent-500 sm:text-5xl">R$ 97</p>
        <p class="mt-2 max-w-[15rem] text-sm leading-relaxed text-white/55">o mês inteiro de Bazarof, com quantos alunos você tiver</p>
      </div>
    </div>

    <p class="mx-auto mt-8 max-w-xl text-center text-sm leading-relaxed text-white/45">
      Um aluno que volta a pagar em dia cobre quase cinco meses de plataforma.
      <strong class="font-semibold text-white/80">Essa é a conta inteira.</strong>
    </p>

    <p class="mx-auto mt-3 max-w-xl text-center text-xs text-white/25">
      Cálculo sobre uma mensalidade de R$ 480 — a faixa usual de aula particular de idiomas fica entre R$ 300 e R$ 500.
    </p>

  </div>
</section>


<!-- ====================================================================
     PLANOS

     Duas mudanças em relação à versão anterior:

     1. Saiu o "De R$ 197 · por tempo limitado". Desconto de lançamento
        sem data de fim não engana ninguém, e ancorava o produto em R$ 97
        para sempre: no dia de cobrar R$ 197 pareceria aumento de 100%.
        O argumento que ficou no lugar é mais forte e é verdadeiro —
        preço fixo com alunos ilimitados, enquanto o mercado cobra por aluno.

     2. O plano Escola ("Entre em contato", onboarding acompanhado) saiu em
        dez/2026: preço sob conversa abria espaço para cada professor pedir
        personalização. A página mostra só o plano Professor, preço fechado.
     ==================================================================== -->
<section id="plans" class="bg-[#0f1e33] py-24">
  <div class="mx-auto max-w-7xl px-6">

    <div class="mb-14 max-w-2xl">
      <p class="mb-3 text-xs font-semibold uppercase tracking-[0.18em] text-accent-500">Planos</p>
      <h2 class="font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
        Um plano, tudo incluído.
      </h2>
    </div>

    <div class="mx-auto max-w-md">

      <!-- Plano solo -->
      <div class="flex h-full flex-col rounded-2xl border border-accent-500/40 bg-accent-500/5 p-8">
        <h3 class="font-display text-xl font-semibold text-white">{launchPlan.name}</h3>
        <p class="mt-1.5 text-sm leading-relaxed text-white/55">{launchPlan.description}</p>

        <div class="mt-7 flex items-end gap-1.5">
          <span class="tabular font-display text-5xl font-semibold text-white">{launchPlan.price}</span>
          <span class="mb-2 text-sm text-white/40">{launchPlan.period}</span>
        </div>
        <p class="mt-1.5 text-sm text-accent-300">Com quantos alunos você tiver.</p>

        <ul class="mb-8 mt-7 flex flex-col gap-3">
          {#each launchPlan.features as item}
            <li class="flex items-start gap-3 text-sm text-white/75">
              <svg class="mt-0.5 h-4 w-4 flex-shrink-0 text-accent-500" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
              </svg>
              {item}
            </li>
          {/each}
        </ul>

        <a
          href={launchPlan.href}
          class="mt-auto block w-full rounded-xl bg-accent-500 py-3.5 text-center text-sm font-semibold text-white transition hover:bg-accent-600"
        >
          {launchPlan.cta}
        </a>
      </div>

    </div>

    <p class="mt-10 text-center text-sm text-white/30">
      Sem fidelidade e sem multa. Inclui SSL, backups diários e atualizações automáticas.
    </p>

  </div>
</section>


<!-- ====================================================================
     FAQ — Quebra de objeção
     ==================================================================== -->
<section id="faq" class="bg-[#0f1e33] py-24">
  <div class="mx-auto max-w-3xl px-6">

    <div class="mb-12 text-center">
      <p class="mb-3 text-sm font-semibold uppercase tracking-widest text-accent-500">Perguntas frequentes</p>
      <h2 class="font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
        Antes de testar,<br/>a gente já responde.
      </h2>
    </div>

    <div class="flex flex-col gap-3">
      {#each faqs as faq, i}
        <div class="overflow-hidden rounded-2xl border border-white/5 bg-white/3 transition hover:border-white/10">
          <button
            on:click={() => toggleFaq(i)}
            class="flex w-full items-center justify-between gap-4 px-6 py-5 text-left"
            aria-expanded={openFaq === i}
          >
            <span class="text-sm font-semibold text-white md:text-base">{faq.q}</span>
            <svg class="h-5 w-5 flex-shrink-0 text-accent-500 transition-transform {openFaq === i ? 'rotate-45' : ''}" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
            </svg>
          </button>
          {#if openFaq === i}
            <div class="px-6 pb-5 text-sm leading-relaxed text-white/55">
              {faq.a}
            </div>
          {/if}
        </div>
      {/each}
    </div>

  </div>
</section>


<!-- ====================================================================
     CTA FINAL
     ==================================================================== -->
<section class="bg-[#0b1829] py-24">
  <div class="mx-auto max-w-3xl px-6 text-center">

    <div class="rounded-3xl border border-accent-500/20 bg-gradient-to-b from-accent-500/10 to-transparent p-12">
      <p class="mb-3 text-xs font-semibold uppercase tracking-[0.18em] text-accent-500">Comece agora</p>
      <h2 class="mb-5 font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
        Transforme a gestão<br/>
        <span class="text-accent-500">do seu negócio!</span>
      </h2>
      <p class="mx-auto mb-10 max-w-xl leading-relaxed text-white/50">
        Cadastro de alunos, matrícula, controle de agenda, programação de mensalidades, cobrança
        integrada, contratos com assinatura digital, tudo em um só lugar!
      </p>

      <div class="flex flex-col items-center gap-4 sm:flex-row sm:justify-center">
        <a
          href="/register"
          class="w-full rounded-xl bg-accent-500 px-8 py-4 text-base font-bold text-white shadow-lg shadow-accent-500/30 transition hover:bg-accent-600 sm:w-auto text-center"
        >
          Começar agora — é grátis
        </a>
        <button
          on:click={() => scrollToSection('contact')}
          class="w-full rounded-xl border border-white/15 px-8 py-4 text-base font-medium text-white/70 transition hover:border-white/30 hover:text-white sm:w-auto"
        >
          Falar com a equipe
        </button>
      </div>

      <p class="mt-6 text-sm text-white/30">7 dias grátis · Sem cartão de crédito · Sem fidelidade · Alunos ilimitados</p>
    </div>

  </div>
</section>


<!-- ====================================================================
     CONTATO
     ==================================================================== -->
<section id="contact" class="bg-[#0f1e33] py-24">
  <div class="mx-auto max-w-7xl px-6">

    <div class="grid gap-16 lg:grid-cols-2 lg:items-center">

      <div>
        <p class="mb-3 text-sm font-semibold uppercase tracking-widest text-accent-500">Fale conosco</p>
        <h2 class="mb-4 text-3xl font-bold text-white md:text-4xl">
          Ainda tem dúvidas?<br/>A gente responde.
        </h2>
        <p class="mb-8 text-white/50">
          Somos dois, e quem responde é o Dennis ou o Ron. Conte quantos alunos você tem e como
          organiza sua operação. A gente explica como o Bazarof pode se encaixar no seu negócio.
        </p>

        <div class="flex flex-col gap-4">
          <!-- Endereço no domínio próprio (mesmo de seo/constants.ts).
               Um @gmail.com numa página que vende profissionalização era a
               contradição mais cara do site. -->
          <a href="mailto:contato@bazarof.com.br" class="flex items-center gap-3 text-sm text-white/60 transition hover:text-white">
            <svg class="h-5 w-5 text-accent-500" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M21.75 6.75v10.5a2.25 2.25 0 01-2.25 2.25h-15a2.25 2.25 0 01-2.25-2.25V6.75m19.5 0A2.25 2.25 0 0019.5 4.5h-15a2.25 2.25 0 00-2.25 2.25m19.5 0v.243a2.25 2.25 0 01-1.07 1.916l-7.5 4.615a2.25 2.25 0 01-2.36 0L3.32 8.91a2.25 2.25 0 01-1.07-1.916V6.75"/>
            </svg>
            contato@bazarof.com.br
          </a>
          <div class="flex items-center gap-3 text-sm text-white/60">
            <svg class="h-5 w-5 text-accent-500" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 6v6h4.5m4.5 0a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            Resposta em até 24h
          </div>
        </div>
      </div>

      <!-- Formulário de contato -->
      <form class="rounded-2xl border border-white/5 bg-white/3 p-8" on:submit|preventDefault={handleContactSubmit}>
        {#if formSubmitted}
          <div class="flex flex-col items-center justify-center py-12 text-center">
            <div class="mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-accent-500/15">
              <svg class="h-7 w-7 text-accent-500" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
              </svg>
            </div>
            <p class="text-base font-semibold text-white">WhatsApp aberto!</p>
            <p class="mt-2 text-sm text-white/50">A conversa foi aberta no WhatsApp. Caso não tenha aberto, <a href="https://wa.me/5511957898152" target="_blank" rel="noopener noreferrer" class="underline text-accent-400">clique aqui</a>.</p>
          </div>
        {:else}
          <div class="mb-5 grid gap-5 sm:grid-cols-2">
            <div>
              <label for="contact-name" class="mb-1.5 block text-xs font-medium text-white/60">Seu nome *</label>
              <input
                id="contact-name" type="text" bind:value={contactName} required placeholder="João Silva"
                class="w-full rounded-xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-white placeholder-white/25 outline-none transition focus:border-accent-500/50 focus:ring-1 focus:ring-accent-500/30"
              />
            </div>
            <div>
              <label for="contact-email" class="mb-1.5 block text-xs font-medium text-white/60">E-mail *</label>
              <input
                id="contact-email" type="email" bind:value={contactEmail} required placeholder="joao@email.com"
                class="w-full rounded-xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-white placeholder-white/25 outline-none transition focus:border-accent-500/50 focus:ring-1 focus:ring-accent-500/30"
              />
            </div>
          </div>
          <div class="mb-5">
            <label for="contact-message" class="mb-1.5 block text-xs font-medium text-white/60">Mensagem *</label>
            <textarea
              id="contact-message" rows="4" bind:value={contactMessage} required
              placeholder="Conte quantos alunos você tem hoje e como faz a cobrança..."
              class="w-full resize-none rounded-xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-white placeholder-white/25 outline-none transition focus:border-accent-500/50 focus:ring-1 focus:ring-accent-500/30"
            ></textarea>
          </div>
          <button
            type="submit"
            class="flex w-full items-center justify-center gap-2 rounded-xl bg-accent-500 py-3.5 text-sm font-bold text-white transition hover:bg-accent-600"
          >
            <svg class="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
              <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"/>
            </svg>
            Enviar pelo WhatsApp
          </button>
        {/if}
      </form>

    </div>

  </div>
</section>


<!-- ====================================================================
     FOOTER
     ==================================================================== -->
<footer class="bg-[#080f1a] py-12">
  <div class="mx-auto max-w-7xl px-6">

    <div class="mb-10 border-b border-white/5 pb-10 text-center">
      <p class="text-base font-semibold text-white/70">
        Gestão para professores de idiomas e escolas em crescimento.
      </p>
      <p class="mx-auto mt-3 max-w-3xl text-sm leading-relaxed text-white/35">
        Cadastro de alunos · Matrícula · Agenda · Mensalidades · Cobranças · Contratos ·
        Portal do aluno · Financeiro
      </p>
      <p class="mt-4 font-display text-lg font-semibold text-accent-400">
        Tudo em um só lugar.
      </p>
    </div>

    <div class="flex flex-col items-center justify-between gap-6 md:flex-row">

      <!-- Logo + social -->
      <div class="flex items-center gap-4">
        <a href="/" class="flex items-center gap-2">
          <img src="/logo.svg" alt="Bazarof" class="h-7 w-7 object-contain" />
          <span class="text-sm font-bold text-white">Bazar<span class="text-accent-500">of</span></span>
        </a>

        <!-- Instagram. O mesmo endereço entra em SOCIAL_PROFILES (lib/seo/
             constants.ts), que vira `sameAs` no schema Organization: é assim
             que buscador e LLM entendem que o site e o perfil são a mesma
             entidade. rel="me" reforça o vínculo do lado do HTML. -->
        <a
          href="https://www.instagram.com/bazarof.tech/"
          target="_blank"
          rel="me noopener noreferrer"
          aria-label="Instagram do Bazarof (abre em nova aba)"
          class="text-white/30 transition hover:text-white"
        >
          <svg class="h-5 w-5" fill="currentColor" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M12 2.163c3.204 0 3.584.012 4.85.07 1.17.053 1.805.249 2.227.415.56.217.96.477 1.38.896.42.42.679.819.896 1.38.164.422.36 1.057.413 2.227.058 1.266.07 1.646.07 4.85s-.012 3.584-.07 4.85c-.053 1.17-.249 1.805-.413 2.227a3.72 3.72 0 01-.896 1.38 3.72 3.72 0 01-1.38.896c-.422.164-1.057.36-2.227.413-1.266.058-1.646.07-4.85.07s-3.584-.012-4.85-.07c-1.17-.053-1.805-.249-2.227-.413a3.72 3.72 0 01-1.38-.896 3.72 3.72 0 01-.896-1.38c-.166-.422-.362-1.057-.415-2.227-.058-1.266-.07-1.646-.07-4.85s.012-3.584.07-4.85c.053-1.17.249-1.805.415-2.227a3.72 3.72 0 01.896-1.38 3.72 3.72 0 011.38-.896c.422-.166 1.057-.362 2.227-.415 1.266-.058 1.646-.07 4.85-.07zM12 0C8.741 0 8.332.014 7.052.072 5.775.13 4.902.333 4.14.63a5.98 5.98 0 00-2.163 1.408A5.98 5.98 0 00.63 4.14C.333 4.902.131 5.775.072 7.052.014 8.332 0 8.741 0 12s.014 3.668.072 4.948c.059 1.277.261 2.15.558 2.913a5.98 5.98 0 001.408 2.163 5.98 5.98 0 002.163 1.407c.762.297 1.635.5 2.912.558C8.332 23.986 8.741 24 12 24s3.668-.014 4.948-.072c1.277-.058 2.15-.261 2.913-.558a5.98 5.98 0 002.163-1.407 5.98 5.98 0 001.407-2.163c.297-.763.5-1.636.558-2.913C23.986 15.668 24 15.259 24 12s-.014-3.668-.072-4.948c-.058-1.277-.261-2.15-.558-2.912a5.98 5.98 0 00-1.407-2.163A5.98 5.98 0 0019.8.63c-.763-.297-1.636-.5-2.913-.558C15.668.014 15.259 0 12 0zm0 5.838a6.162 6.162 0 100 12.324 6.162 6.162 0 000-12.324zM12 16a4 4 0 110-8 4 4 0 010 8zm6.406-11.845a1.44 1.44 0 100 2.881 1.44 1.44 0 000-2.881z" />
          </svg>
        </a>
      </div>

      <!-- Links -->
      <nav class="flex flex-wrap items-center justify-center gap-5 text-xs text-white/30">
        <button on:click={() => scrollToSection('features')} class="transition hover:text-white">Funcionalidades</button>
        <button on:click={() => scrollToSection('plans')} class="transition hover:text-white">Planos</button>
        <button on:click={() => scrollToSection('contact')} class="transition hover:text-white">Contato</button>
        <a href="/blog" class="transition hover:text-white">Blog</a>
        <a href="/ferramentas" class="transition hover:text-white">Ferramentas grátis</a>
        <a href="/login" class="transition hover:text-white">Login</a>
        <!-- O link para /admin/login foi removido do rodapé público:
             não há motivo para anunciar a porta do super admin numa
             landing de captação. Quem precisa dele sabe a URL. -->
      </nav>

      <p class="text-xs text-white/20">
        © {new Date().getFullYear()} Bazarof · Todos os direitos reservados
      </p>

    </div>

    <div class="mt-8 border-t border-white/5 pt-6 text-center">
      <BrandProfiles />
    </div>
  </div>
</footer>

<!-- Botão flutuante de WhatsApp para captação de leads -->
<WhatsAppFloat />


<style>
  /* Garante que a landing page não herde overflow da raiz */
  :global(body) {
    background-color: #0b1829;
    overflow-x: hidden;
  }

  :global(.bg-white\/3) {
    background-color: rgba(255, 255, 255, 0.03);
  }

  :global(.bg-accent-500\/8) {
    background-color: rgba(240, 123, 48, 0.08);
  }

  :global(.hover\:bg-accent-500\/12:hover) {
    background-color: rgba(240, 123, 48, 0.12);
  }
</style>
