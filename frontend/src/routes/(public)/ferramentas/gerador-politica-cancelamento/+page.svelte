<script lang="ts">
  import SeoHead from '$lib/components/seo/SeoHead.svelte';
  import { SITE_NAME, SITE_URL } from '$lib/seo/constants';
  import { breadcrumbListSchema, faqPageSchema } from '$lib/seo/schemas';
  import {
    POLITICA_TITULO,
    gerarPolitica,
    partesPolitica,
    politicaComoTexto,
    politicaComoWordHtml,
    type Canal,
    type PoliticaInput,
  } from '$lib/util/politica-cancelamento';
  import EmailSuggestion from '$lib/components/shared/EmailSuggestion.svelte';
  import { emailPolitica, mensagemErroEnvio } from '$lib/api/tool-leads';
  import { trackEvent } from '$lib/util/analytics';

  const PATH = '/ferramentas/gerador-politica-cancelamento';
  const ARTIGO = '/blog/politica-de-cancelamento-de-aula-particular';
  const ARTIGO_CONTRATO = '/blog/contrato-de-aula-particular-o-que-nao-pode-faltar';
  const MODELO_DOCX = '/modelos/modelo-politica-de-cancelamento-bazarof.docx';

  let s: PoliticaInput = {
    professor: '',
    aluno: '',
    horario: '',
    modalidade: 'pacote',
    antecedencia: '24',
    limite: '2',
    canais: ['whatsapp'],
    foraPrazo: 'aula_dada',
    parcialPct: 50,
    prazo: '30',
    acumula: false,
    tolerancia: true,
    toleranciaMin: 20,
    feriados: 'incluidas',
    ferias: '',
    feriasRegra: 'sem_cobranca',
    excecoes: true,
    vigencia: '',
  };

  // Quem cobra por aula não tem "mensalidade": as opções que falam dela somem.
  $: if (s.modalidade === 'avulsa' && s.feriados === 'incluidas') s.feriados = 'nao_cobradas';
  $: if (s.modalidade === 'avulsa' && s.feriasRegra === 'mantida') s.feriasRegra = 'sem_cobranca';

  $: items = gerarPolitica(s);
  $: partes = partesPolitica(s);

  const canais: { v: Canal; label: string }[] = [
    { v: 'whatsapp', label: 'WhatsApp' },
    { v: 'email', label: 'E-mail' },
    { v: 'portal', label: 'Portal do aluno' },
    { v: 'telefone', label: 'Telefone' },
  ];

  let toast = '';
  let toastTimer: ReturnType<typeof setTimeout>;
  function avisar(msg: string) {
    toast = msg;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (toast = ''), 2600);
  }

  async function copiar() {
    const text = politicaComoTexto(s, items);
    try {
      await navigator.clipboard.writeText(text);
      avisar('Texto copiado.');
    } catch {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      let ok = false;
      try { ok = document.execCommand('copy'); } catch { ok = false; }
      document.body.removeChild(ta);
      avisar(ok ? 'Texto copiado.' : 'Não foi possível copiar. Selecione o texto e copie manualmente.');
    }
  }

  function baixarWord() {
    const blob = new Blob(['﻿', politicaComoWordHtml(s, items)], { type: 'application/msword' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'politica-de-cancelamento-aula-particular.doc';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
    avisar('Arquivo baixado.');
  }

  // "Receber por e-mail": opcional, depois do resultado (a ferramenta continua
  // livre, sem cadastro). O servidor remonta a política a partir das escolhas.
  let email = '';
  let optIn = false;
  let website = ''; // honeypot
  let enviando = false;
  let enviadoPara = '';
  let erroEmail = '';

  const ROTULOS: Record<string, string> = {
    professor: 'Nome do professor',
    aluno: 'Nome do aluno',
    horario: 'Dia e horário reservado',
    ferias: 'Férias',
    vigencia: 'Vale a partir de',
  };

  async function enviarEmail() {
    erroEmail = '';
    enviando = true;
    try {
      await emailPolitica({ email: email.trim(), marketing_opt_in: optIn, website, politica: s });
      enviadoPara = email.trim();
      trackEvent('politica-email', { opt_in: optIn });
    } catch (e) {
      erroEmail = mensagemErroEnvio(e, ROTULOS);
    } finally {
      enviando = false;
    }
  }

  function outroEmail() {
    enviadoPara = '';
    email = '';
  }

  const faqs = [
    {
      q: 'Com quanto tempo de aviso o aluno pode remarcar a aula particular?',
      a: 'O prazo mais comum é de 24 horas. Um prazo maior, como 48 horas, dá mais tempo para o professor reorganizar a agenda; um prazo menor é mais flexível para o aluno.',
    },
    {
      q: 'Posso cobrar a aula quando o aluno falta sem avisar?',
      a: 'Sim, desde que a regra esteja escrita e tenha sido aceita antes da primeira aula, de preferência no contrato. A falta sem aviso costuma contar como aula dada.',
    },
    {
      q: 'Quantas reposições por mês o aluno deve ter?',
      a: 'Uma ou duas por mês é o mais comum. Reposições que não se acumulam e têm prazo para acontecer evitam que a agenda fique cheia de aulas atrasadas.',
    },
    {
      q: 'A política de cancelamento precisa estar no contrato?',
      a: 'O ideal é incluir o texto como cláusula ou anexo do contrato e pedir a assinatura do aluno ou do responsável. Assim a regra fica clara antes de qualquer falta.',
    },
    {
      q: 'O gerador de política de cancelamento é gratuito?',
      a: 'Sim. É possível gerar, copiar e baixar quantas políticas quiser, sem cadastro. Se preferir, informe seu e-mail para receber o texto pronto.',
    },
  ];

  const schemas = [
    {
      '@context': 'https://schema.org',
      '@type': 'WebApplication',
      name: 'Gerador de política de cancelamento de aula particular',
      url: `${SITE_URL}${PATH}`,
      description:
        'Ferramenta gratuita que gera uma política de faltas, cancelamento e remarcação para aulas particulares a partir de prazos e limites escolhidos pelo professor.',
      applicationCategory: 'BusinessApplication',
      operatingSystem: 'Web',
      inLanguage: 'pt-BR',
      isAccessibleForFree: true,
      offers: { '@type': 'Offer', price: '0', priceCurrency: 'BRL' },
      publisher: { '@type': 'Organization', name: SITE_NAME, url: SITE_URL },
    },
    breadcrumbListSchema([
      { name: 'Início', path: '/' },
      { name: 'Gerador de política de cancelamento', path: PATH },
    ]),
    faqPageSchema(faqs.map((f) => ({ question: f.q, answer: f.a }))),
  ];

  const fieldCls =
    'mt-2 w-full rounded-xl border border-white/10 bg-[#0b1829] px-3 py-2.5 text-white outline-none focus:border-accent-500/60 [color-scheme:dark]';
  const labelCls = 'text-sm font-medium text-white/85';
  const hintCls = 'mt-1.5 text-xs leading-relaxed text-white/40';
  const checkCls = 'inline-flex cursor-pointer items-center gap-2 text-sm text-white/75';
  const boxCls = 'h-4 w-4 accent-[#f07b30]';
  const segCls = 'flex-1 rounded-lg px-3 py-2 text-sm font-medium transition';
  const segOn = 'bg-accent-500 text-white';
  const segOff = 'text-white/60 hover:text-white';
</script>

<SeoHead
  title="Gerador de política de cancelamento de aula particular | Bazarof"
  description="Gere grátis uma política de faltas, cancelamento e remarcação para aulas particulares. Escolha prazos e limites e copie o texto pronto para o contrato."
  path={PATH}
  {schemas}
/>

<div class="gerador bg-[#0b1829] pb-20 pt-10 md:pt-14">
  <div class="mx-auto max-w-7xl px-4 sm:px-6">

    <header class="no-print grid gap-4 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] lg:items-end lg:gap-12">
      <div>
        <p class="text-xs font-semibold uppercase tracking-[0.2em] text-accent-500">Ferramenta grátis</p>
        <h1 class="mt-3 font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
          Gerador de política de cancelamento de aula particular
        </h1>
      </div>
      <p class="text-base leading-relaxed text-white/55">
        Escolha os prazos e os limites que fazem sentido para você e receba, na hora, uma política de faltas,
        cancelamento e remarcação pronta para colar no contrato ou enviar ao aluno. Grátis e sem cadastro.
      </p>
    </header>

    <div class="mt-10 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] lg:gap-8">

      <!-- Escolhas -->
      <form class="no-print rounded-2xl border border-white/5 bg-white/3 p-5 sm:p-6 lg:p-8" on:submit|preventDefault aria-label="Suas regras" autocomplete="off">
        <h2 class="font-semibold text-white">Suas regras</h2>
        <p class="mt-1 text-sm text-white/45">
          O texto da política muda enquanto você preenche.
          <a href="#politica" class="text-accent-400 underline underline-offset-4 lg:hidden">Ver a política gerada</a>
        </p>

        <div class="mt-6 grid gap-5 sm:grid-cols-2">
          <div>
            <label for="g-professor" class={labelCls}>Nome do professor <span class="text-white/40">(opcional)</span></label>
            <input id="g-professor" type="text" maxlength="80" placeholder="Ex.: Ana Souza" bind:value={s.professor} class={fieldCls} />
          </div>
          <div>
            <label for="g-aluno" class={labelCls}>Nome do aluno <span class="text-white/40">(opcional)</span></label>
            <input id="g-aluno" type="text" maxlength="80" placeholder="Ex.: Carlos Lima" bind:value={s.aluno} class={fieldCls} />
          </div>
          <div class="sm:col-span-2">
            <label for="g-horario" class={labelCls}>Dia e horário reservado <span class="text-white/40">(opcional)</span></label>
            <input id="g-horario" type="text" maxlength="120" placeholder="Ex.: terças e quintas, das 19h às 20h" bind:value={s.horario} class={fieldCls} />
          </div>

          <div class="sm:col-span-2">
            <span class={labelCls}>Como você cobra</span>
            <div class="mt-2 flex rounded-xl border border-white/10 bg-[#0b1829] p-1" role="radiogroup" aria-label="Como você cobra">
              <button type="button" role="radio" aria-checked={s.modalidade === 'pacote'} class="{segCls} {s.modalidade === 'pacote' ? segOn : segOff}" on:click={() => (s.modalidade = 'pacote')}>
                Mensalidade ou pacote
              </button>
              <button type="button" role="radio" aria-checked={s.modalidade === 'avulsa'} class="{segCls} {s.modalidade === 'avulsa' ? segOn : segOff}" on:click={() => (s.modalidade = 'avulsa')}>
                Por aula
              </button>
            </div>
          </div>

          <div>
            <label for="g-antecedencia" class={labelCls}>Aviso mínimo para remarcar</label>
            <select id="g-antecedencia" bind:value={s.antecedencia} class={fieldCls}>
              <option value="6">6 horas</option>
              <option value="12">12 horas</option>
              <option value="24">24 horas</option>
              <option value="48">48 horas</option>
            </select>
          </div>
          <div>
            <label for="g-limite" class={labelCls}>Limite de reposições</label>
            <select id="g-limite" bind:value={s.limite} class={fieldCls}>
              <option value="1">1 por mês</option>
              <option value="2">2 por mês</option>
              <option value="3">3 por mês</option>
              <option value="1a4">1 a cada 4 aulas</option>
            </select>
          </div>

          <fieldset class="sm:col-span-2">
            <legend class={labelCls}>Por onde o aluno avisa</legend>
            <div class="mt-2 flex flex-wrap gap-x-5 gap-y-2">
              {#each canais as c}
                <label class={checkCls}><input type="checkbox" class={boxCls} value={c.v} bind:group={s.canais} /> {c.label}</label>
              {/each}
            </div>
          </fieldset>

          <div class="sm:col-span-2">
            <label for="g-fora" class={labelCls}>Cancelamento fora do prazo</label>
            <select id="g-fora" bind:value={s.foraPrazo} class={fieldCls}>
              <option value="aula_dada">Conta como aula dada</option>
              <option value="reposicao">Pode ser reposto, se ainda houver reposição no mês</option>
              <option value="parcial">Cobra uma parte do valor da aula</option>
            </select>
            {#if s.foraPrazo === 'parcial'}
              <div class="mt-2 flex items-center gap-2 text-sm text-white/60">
                <label for="g-pct">Percentual cobrado:</label>
                <input id="g-pct" type="number" min="10" max="100" step="5" bind:value={s.parcialPct} class="w-24 rounded-lg border border-white/10 bg-[#0b1829] px-2 py-1.5 text-white outline-none focus:border-accent-500/60" /> %
              </div>
            {/if}
          </div>

          <div>
            <label for="g-prazo" class={labelCls}>Prazo para usar a reposição</label>
            <select id="g-prazo" bind:value={s.prazo} class={fieldCls}>
              <option value="7">7 dias</option>
              <option value="15">15 dias</option>
              <option value="30">30 dias</option>
              <option value="60">60 dias</option>
            </select>
          </div>
          <div>
            <span class={labelCls}>Reposições não usadas</span>
            <label class="{checkCls} mt-3 flex"><input type="checkbox" class={boxCls} bind:checked={s.acumula} /> Passam para o mês seguinte</label>
            <p class={hintCls}>Desmarcado: elas não se acumulam.</p>
          </div>

          <div class="sm:col-span-2">
            <span class={labelCls}>Atrasos do aluno</span>
            <label class="{checkCls} mt-2 flex"><input type="checkbox" class={boxCls} bind:checked={s.tolerancia} /> Depois de um tempo sem aviso, conta como falta</label>
            {#if s.tolerancia}
              <div class="mt-2 flex items-center gap-2 text-sm text-white/60">
                <label for="g-tol">Tempo:</label>
                <input id="g-tol" type="number" min="5" max="60" step="5" bind:value={s.toleranciaMin} class="w-24 rounded-lg border border-white/10 bg-[#0b1829] px-2 py-1.5 text-white outline-none focus:border-accent-500/60" /> minutos
              </div>
            {/if}
          </div>

          <div>
            <label for="g-feriados" class={labelCls}>Aulas em feriados</label>
            <select id="g-feriados" bind:value={s.feriados} class={fieldCls}>
              {#if s.modalidade === 'pacote'}<option value="incluidas">Já estão no valor da mensalidade</option>{/if}
              <option value="repostas">Serão repostas</option>
              <option value="nao_cobradas">Não serão cobradas</option>
            </select>
          </div>
          <div>
            <label for="g-ferias" class={labelCls}>Férias <span class="text-white/40">(opcional)</span></label>
            <input id="g-ferias" type="text" maxlength="60" placeholder="Ex.: de 20/12 a 10/01" bind:value={s.ferias} class={fieldCls} />
          </div>
          {#if s.ferias.trim() && s.modalidade === 'pacote'}
            <div class="sm:col-span-2">
              <label for="g-ferias-regra" class={labelCls}>Durante as férias</label>
              <select id="g-ferias-regra" bind:value={s.feriasRegra} class={fieldCls}>
                <option value="sem_cobranca">Não há aulas nem cobrança</option>
                <option value="mantida">Não há aulas e a mensalidade é mantida</option>
              </select>
            </div>
          {/if}

          <div>
            <span class={labelCls}>Exceções</span>
            <label class="{checkCls} mt-3 flex"><input type="checkbox" class={boxCls} bind:checked={s.excecoes} /> Analisar casos excepcionais</label>
          </div>
          <div>
            <label for="g-vigencia" class={labelCls}>Vale a partir de <span class="text-white/40">(opcional)</span></label>
            <input id="g-vigencia" type="date" bind:value={s.vigencia} class={fieldCls} />
          </div>
        </div>
      </form>

      <!-- Política gerada -->
      <section id="politica" class="politica scroll-mt-24 overflow-hidden rounded-2xl bg-white text-gray-900 shadow-xl lg:sticky lg:top-24" aria-live="polite" aria-label="Política gerada">
        <div class="no-print flex items-center justify-between gap-3 border-b border-gray-200 px-5 py-4 sm:px-7">
          <h2 class="font-semibold">Sua política</h2>
          <span class="text-xs text-gray-500">{items.length} regras</span>
        </div>
        <div class="doc px-5 pb-2 pt-5 sm:px-7">
          <h3 class="font-display text-xl font-semibold text-[#1e3a5f]">{POLITICA_TITULO}</h3>
          {#if partes.length}
            <p class="mt-1 text-sm text-gray-500">{partes.join(' · ')}</p>
          {/if}
          <ol class="mt-4 list-decimal space-y-2.5 pl-5 text-[0.9375rem] leading-relaxed text-gray-700 marker:text-gray-400">
            {#each items as [titulo, texto]}
              <li><strong class="text-gray-900">{titulo}.</strong> {texto}</li>
            {/each}
          </ol>
        </div>
        <div class="no-print flex flex-wrap items-center gap-2.5 px-5 pb-5 pt-4 sm:px-7">
          <button type="button" on:click={copiar} class="rounded-xl bg-accent-500 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-accent-600">Copiar texto</button>
          <button type="button" on:click={baixarWord} class="rounded-xl border border-gray-300 bg-white px-4 py-2.5 text-sm font-semibold text-[#1e3a5f] transition hover:border-[#2b6db0]">Baixar para Word</button>
          <button type="button" on:click={() => window.print()} class="rounded-xl border border-gray-300 bg-white px-4 py-2.5 text-sm font-semibold text-[#1e3a5f] transition hover:border-[#2b6db0]">Imprimir ou salvar PDF</button>
          <span class="text-sm text-green-700" role="status">{toast}</span>
        </div>
        <p class="no-print px-5 pb-5 text-xs text-gray-500 sm:px-7">Modelo de referência. Ele não substitui a orientação de um advogado para o seu caso.</p>

        <div class="no-print border-t border-gray-200 bg-gray-50 px-5 py-5 sm:px-7">
          {#if enviadoPara}
            <div role="status">
              <p class="font-semibold text-gray-900">Enviamos a política para {enviadoPara}.</p>
              <p class="mt-1 text-sm text-gray-600">Deve chegar em alguns minutos. Se não aparecer, confira a pasta de spam ou promoções.</p>
              <button type="button" on:click={outroEmail} class="mt-2 text-sm font-medium text-[#2b6db0] underline underline-offset-4">Enviar para outro e-mail</button>
            </div>
          {:else}
            <form on:submit|preventDefault={enviarEmail} aria-labelledby="email-titulo">
              <p id="email-titulo" class="font-semibold text-gray-900">Receber esta política por e-mail</p>
              <p class="mt-1 text-sm text-gray-600">Com o texto pronto e o link do modelo em Word.</p>
              <div class="mt-3 flex flex-col gap-2 sm:flex-row">
                <label for="g-email" class="sr-only">Seu e-mail</label>
                <input id="g-email" type="email" required maxlength="254" autocomplete="email" placeholder="seu@email.com"
                  bind:value={email}
                  class="min-w-0 flex-1 rounded-xl border border-gray-300 bg-white px-3 py-2.5 text-gray-900 outline-none focus:border-[#2b6db0]" />
                <button type="submit" disabled={enviando}
                  class="rounded-xl bg-[#1e3a5f] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-[#2b6db0] disabled:opacity-60">
                  {enviando ? 'Enviando…' : 'Enviar'}
                </button>
              </div>
              <EmailSuggestion value={email} on:apply={(e) => (email = e.detail)} />
              <!-- Honeypot: escondido de pessoas e leitores de tela; robôs preenchem. -->
              <div aria-hidden="true" class="absolute -left-[9999px] h-px w-px overflow-hidden">
                <label>Seu site <input type="text" tabindex="-1" autocomplete="off" bind:value={website} /></label>
              </div>
              <label class="mt-3 flex cursor-pointer items-start gap-2 text-sm text-gray-600">
                <input type="checkbox" bind:checked={optIn} class="mt-0.5 h-4 w-4 shrink-0 accent-[#f07b30]" />
                Quero receber também dicas do Bazarof para professores particulares. Dá para sair quando quiser.
              </label>
              {#if erroEmail}
                <p class="mt-2 text-sm text-red-700" role="alert">{erroEmail}</p>
              {/if}
              <p class="mt-3 text-xs leading-relaxed text-gray-500">
                Usamos o seu e-mail para enviar a política{optIn ? ' e as dicas que você pediu' : ' e nada mais'}.
                Veja a <a href="/privacidade" class="underline underline-offset-2 hover:text-gray-700">política de privacidade</a>.
              </p>
            </form>
          {/if}
        </div>
      </section>
    </div>

    <!-- Como usar + FAQ -->
    <div class="no-print mt-16 grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-16">
      <section aria-labelledby="como-titulo">
        <h2 id="como-titulo" class="font-display text-2xl font-semibold text-white">Como usar o gerador</h2>
        <div class="mt-4 space-y-4 text-base leading-relaxed text-white/65">
          <ol class="list-decimal space-y-2 pl-5 marker:text-accent-500/70">
            <li>Escolha como você cobra, o aviso mínimo e o limite de reposições.</li>
            <li>Ajuste as regras de atraso, feriados e férias. O texto se atualiza sozinho.</li>
            <li>
              Copie o texto ou baixe para o Word e inclua como cláusula ou anexo do
              <a href={ARTIGO_CONTRATO} class="text-accent-400 underline underline-offset-4 hover:text-accent-300">contrato de aula particular</a>.
            </li>
          </ol>
          <p>
            Prefere preencher à mão? Baixe o
            <a href={MODELO_DOCX} download class="text-accent-400 underline underline-offset-4 hover:text-accent-300">modelo em Word com campos em branco</a>,
            já com espaço para as assinaturas.
          </p>

          <h3 class="pt-4 font-display text-xl font-semibold text-white">Regras mais usadas por professores particulares</h3>
          <div class="overflow-x-auto rounded-xl border border-white/10">
            <table class="w-full text-left text-sm">
              <thead class="bg-white/5 text-white/85">
                <tr><th class="px-4 py-2.5 font-semibold">Situação</th><th class="px-4 py-2.5 font-semibold">Regra mais comum</th></tr>
              </thead>
              <tbody class="divide-y divide-white/10 text-white/65">
                <tr><td class="px-4 py-2.5">Aviso para remarcar</td><td class="px-4 py-2.5">24 horas de antecedência</td></tr>
                <tr><td class="px-4 py-2.5">Falta sem aviso</td><td class="px-4 py-2.5">Conta como aula dada</td></tr>
                <tr><td class="px-4 py-2.5">Limite de reposições</td><td class="px-4 py-2.5">1 ou 2 por mês, sem acumular</td></tr>
                <tr><td class="px-4 py-2.5">Falta do professor</td><td class="px-4 py-2.5">Reposição sem custo e fora do limite do aluno</td></tr>
              </tbody>
            </table>
          </div>
          <p>
            Quer entender o porquê de cada regra? Leia o guia completo sobre
            <a href={ARTIGO} class="text-accent-400 underline underline-offset-4 hover:text-accent-300">política de cancelamento de aula particular</a>.
            Para ver quanto as faltas pesam na sua renda, use a
            <a href="/ferramentas/calculadora-preco-aula" class="text-accent-400 underline underline-offset-4 hover:text-accent-300">calculadora de hora-aula</a>.
          </p>
        </div>
      </section>

      <section aria-labelledby="faq-titulo">
        <h2 id="faq-titulo" class="font-display text-2xl font-semibold text-white">Perguntas frequentes</h2>
        <div class="mt-4 flex flex-col gap-3">
          {#each faqs as item}
            <div class="rounded-2xl border border-white/5 bg-white/3 p-5">
              <h3 class="font-semibold text-white/90">{item.q}</h3>
              <p class="mt-2 text-sm leading-relaxed text-white/60">{item.a}</p>
            </div>
          {/each}
        </div>
      </section>
    </div>

    <div class="no-print mt-16 rounded-2xl border border-accent-500/30 bg-accent-500/5 p-6 text-center sm:p-8">
      <p class="font-display text-xl font-semibold text-white">Registre faltas e reposições sem planilha</p>
      <p class="mx-auto mt-3 max-w-xl text-sm leading-relaxed text-white/55">
        No Bazarof, cada aula fica marcada como realizada, cancelada, falta sem aviso ou falta com remarcação, e o
        contrato com a sua política é assinado digitalmente. R$ 97 por mês, com quantos alunos você tiver.
      </p>
      <a href="/register" class="mt-6 inline-block rounded-xl bg-accent-500 px-8 py-3.5 text-sm font-semibold text-white transition hover:bg-accent-600">
        Testar grátis por 7 dias
      </a>
    </div>

  </div>
</div>

<style>
  /* Impressão: só a política, em papel branco. O header/footer do site ficam
     fora do componente, por isso a regra é por visibilidade no body inteiro. */
  @media print {
    :global(body *) { visibility: hidden; }
    .politica, .politica :global(*) { visibility: visible; }
    .no-print { display: none !important; }
    .gerador { background: #fff !important; padding: 0 !important; }
    .politica {
      position: absolute;
      inset: 0 auto auto 0;
      width: 100%;
      box-shadow: none !important;
      border-radius: 0 !important;
    }
    .doc { padding: 0 !important; font-size: 12pt; }
  }
</style>
