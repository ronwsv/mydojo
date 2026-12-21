<script lang="ts">
  /**
   * Calculadora de hora-aula (formulário + resultado). Usada na página
   * /ferramentas/calculadora-preco-aula e na versão para outros sites
   * incorporarem (/embed/calculadora-preco-aula), que passa `embed` para
   * esconder o "Receber por e-mail".
   */
  import { FAIXA_MERCADO, calcularGanhoAula, calcularPrecoAula, mensalidadeParaHora } from '$lib/util/preco-aula';
  import EmailSuggestion from '$lib/components/shared/EmailSuggestion.svelte';
  import { emailCalculo, mensagemErroEnvio } from '$lib/api/tool-leads';
  import { trackEvent } from '$lib/util/analytics';

  export let embed = false;

  type Modo = 'cobrar' | 'ganhar';
  type Cobranca = 'hora' | 'mensalidade';

  let modo: Modo = 'cobrar';
  let cobranca: Cobranca = 'hora';

  // Valores iniciais = exemplo do artigo (R$ 5.000 + R$ 900, 20 h/semana),
  // com férias, faltas e imposto realistas.
  let rendaDesejada = 5000;
  let custosMensais = 900;
  let horasSemana = 20;
  let semanasFerias = 4;

  // Modo "quanto vou ganhar": o professor informa o que já cobra.
  let precoHoraInformado = 70;
  let mensalidadeInformada = 280;
  let aulasSemanaPlano = 1;

  // Opcionais: ficam recolhidos com um padrão realista. Quem não sabe, deixa como está.
  let faltasPct = 5;
  let impostoPct = 6;
  let avancadoAberto = false;

  $: precoHoraBase = cobranca === 'hora' ? precoHoraInformado : mensalidadeParaHora(mensalidadeInformada, aulasSemanaPlano);

  $: r = modo === 'cobrar'
    ? calcularPrecoAula({ rendaDesejada, custosMensais, horasSemana, semanasFerias, faltasPct, impostoPct })
    : null;
  $: g = modo === 'ganhar'
    ? calcularGanhoAula({ precoHora: precoHoraBase, custosMensais, horasSemana, semanasFerias, faltasPct, impostoPct })
    : null;

  const brl = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 });
  const brl2 = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const num1 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 });

  function posicaoDe(preco: number | undefined): 'abaixo' | 'dentro' | 'acima' | null {
    if (preco === undefined) return null;
    if (preco < FAIXA_MERCADO.min) return 'abaixo';
    if (preco > FAIXA_MERCADO.max) return 'acima';
    return 'dentro';
  }
  $: posicao = modo === 'cobrar' ? posicaoDe(r?.precoSugerido) : posicaoDe(g ? precoHoraBase : undefined);

  // "Receber por e-mail": opcional, depois do resultado (a calculadora continua
  // livre). O servidor refaz a conta a partir dos números.
  let email = '';
  let optIn = false;
  let website = ''; // honeypot
  let enviando = false;
  let enviadoPara = '';
  let erroEmail = '';

  $: temResultado = modo === 'cobrar' ? !!r : !!g;

  async function enviarEmail() {
    erroEmail = '';
    enviando = true;
    try {
      await emailCalculo({
        email: email.trim(),
        marketing_opt_in: optIn,
        website,
        calculo: {
          modo, cobranca, rendaDesejada, custosMensais, horasSemana, semanasFerias, faltasPct, impostoPct,
          precoHoraInformado, mensalidadeInformada, aulasSemanaPlano,
        },
      });
      enviadoPara = email.trim();
      trackEvent('calculadora-email', { opt_in: optIn, modo });
    } catch (e) {
      erroEmail = mensagemErroEnvio(e);
    } finally {
      enviando = false;
    }
  }

  const inputCls = 'w-full bg-transparent px-3 py-2.5 text-white outline-none';
  const boxCls = 'mt-2 flex items-center rounded-xl border border-white/10 bg-[#0b1829] focus-within:border-accent-500/60';
  const labelCls = 'text-sm font-medium text-white/85';
  const hintCls = 'mt-1.5 text-xs leading-relaxed text-white/40';
  const segCls = 'flex-1 rounded-lg px-3 py-2 text-sm font-medium transition';
  const segOn = 'bg-accent-500 text-white';
  const segOff = 'text-white/60 hover:text-white';
</script>

<div class="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-8">

  <!-- Entradas -->
  <form class="rounded-2xl border border-white/5 bg-white/3 p-5 sm:p-6 lg:p-8" on:submit|preventDefault aria-label="Dados para o cálculo">

    <div class="flex rounded-xl border border-white/10 bg-[#0b1829] p-1" role="tablist" aria-label="O que você quer calcular">
      <button type="button" role="tab" aria-selected={modo === 'cobrar'} class="{segCls} {modo === 'cobrar' ? segOn : segOff}" on:click={() => (modo = 'cobrar')}>
        Quanto cobrar?
      </button>
      <button type="button" role="tab" aria-selected={modo === 'ganhar'} class="{segCls} {modo === 'ganhar' ? segOn : segOff}" on:click={() => (modo = 'ganhar')}>
        Quanto vou ganhar?
      </button>
    </div>

    <div class="mt-6 grid gap-5 sm:grid-cols-2">
      {#if modo === 'cobrar'}
        <div>
          <label for="calc-renda" class={labelCls}>Quanto você quer ganhar por mês</label>
          <div class={boxCls}>
            <span class="pl-3 text-sm text-white/40">R$</span>
            <input id="calc-renda" type="number" inputmode="decimal" min="0" max="1000000" step="100" bind:value={rendaDesejada} class={inputCls} />
          </div>
          <p class={hintCls}>Líquido, já descontados custos e impostos.</p>
        </div>
      {:else}
        <div class="sm:col-span-2">
          <span class={labelCls}>Como você cobra hoje</span>
          <div class="mt-2 flex rounded-xl border border-white/10 bg-[#0b1829] p-1" role="tablist" aria-label="Forma de cobrança">
            <button type="button" role="tab" aria-selected={cobranca === 'hora'} class="{segCls} {cobranca === 'hora' ? segOn : segOff}" on:click={() => (cobranca = 'hora')}>
              Por hora-aula
            </button>
            <button type="button" role="tab" aria-selected={cobranca === 'mensalidade'} class="{segCls} {cobranca === 'mensalidade' ? segOn : segOff}" on:click={() => (cobranca = 'mensalidade')}>
              Por mensalidade
            </button>
          </div>
        </div>
        {#if cobranca === 'hora'}
          <div>
            <label for="calc-preco-hora" class={labelCls}>Valor da hora-aula</label>
            <div class={boxCls}>
              <span class="pl-3 text-sm text-white/40">R$</span>
              <input id="calc-preco-hora" type="number" inputmode="decimal" min="0" max="100000" step="5" bind:value={precoHoraInformado} class={inputCls} />
            </div>
            <p class={hintCls}>O que você cobra por 1 hora de aula.</p>
          </div>
        {:else}
          <div>
            <label for="calc-mensalidade" class={labelCls}>Valor da mensalidade</label>
            <div class={boxCls}>
              <span class="pl-3 text-sm text-white/40">R$</span>
              <input id="calc-mensalidade" type="number" inputmode="decimal" min="0" max="1000000" step="10" bind:value={mensalidadeInformada} class={inputCls} />
            </div>
            <p class={hintCls}>O que o aluno paga por mês no plano.</p>
          </div>
          <div>
            <label for="calc-aulas-plano" class={labelCls}>Aulas de 1 h por semana no plano</label>
            <div class={boxCls}>
              <input id="calc-aulas-plano" type="number" inputmode="numeric" min="1" max="7" step="1" bind:value={aulasSemanaPlano} class={inputCls} />
              <span class="pr-3 text-sm text-white/40">aulas</span>
            </div>
            <p class={hintCls}>Equivale a {brl2.format(precoHoraBase)} por hora (4 semanas no mês).</p>
          </div>
        {/if}
      {/if}

      <div>
        <label for="calc-custos" class={labelCls}>Custos mensais</label>
        <div class={boxCls}>
          <span class="pl-3 text-sm text-white/40">R$</span>
          <input id="calc-custos" type="number" inputmode="decimal" min="0" max="1000000" step="50" bind:value={custosMensais} class={inputCls} />
        </div>
        <p class={hintCls}>Internet, plataformas, material, sistema, contador. MEI: inclua o DAS aqui.</p>
      </div>
      <div>
        <label for="calc-horas" class={labelCls}>Horas de aula por semana</label>
        <div class={boxCls}>
          <input id="calc-horas" type="number" inputmode="decimal" min="0" max="80" step="1" bind:value={horasSemana} class={inputCls} />
          <span class="pr-3 text-sm text-white/40">h</span>
        </div>
        <p class={hintCls}>Só as horas dando aula, não as de preparo.</p>
      </div>
      <div>
        <label for="calc-ferias" class={labelCls}>Semanas de férias por ano</label>
        <div class={boxCls}>
          <input id="calc-ferias" type="number" inputmode="numeric" min="0" max="26" step="1" bind:value={semanasFerias} class={inputCls} />
          <span class="pr-3 text-sm text-white/40">semanas</span>
        </div>
        <p class={hintCls}>Recesso de fim de ano, férias de julho etc.</p>
      </div>
    </div>

    <!-- Opcionais: faltas e imposto -->
    <div class="mt-6 rounded-xl border border-white/10 bg-[#0b1829]">
      <button
        type="button"
        class="flex w-full items-center justify-between gap-3 px-4 py-3 text-left"
        aria-expanded={avancadoAberto}
        aria-controls="calc-avancado"
        on:click={() => (avancadoAberto = !avancadoAberto)}
      >
        <span>
          <span class="text-sm font-medium text-white/85">Faltas e impostos</span>
          <span class="ml-2 rounded-md bg-white/10 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-white/50">opcional</span>
          <span class="mt-0.5 block text-xs text-white/40">
            Usando {num1.format(faltasPct)}% de faltas não pagas e {num1.format(impostoPct)}% de imposto. Não sabe? Deixe assim.
          </span>
        </span>
        <svg class="h-4 w-4 flex-shrink-0 text-white/50 transition {avancadoAberto ? 'rotate-180' : ''}" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true">
          <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7" />
        </svg>
      </button>
      {#if avancadoAberto}
        <div id="calc-avancado" class="grid gap-5 border-t border-white/10 px-4 pb-4 pt-4 sm:grid-cols-2">
          <div>
            <label for="calc-faltas" class={labelCls}>Faltas e cancelamentos não pagos</label>
            <div class={boxCls}>
              <input id="calc-faltas" type="number" inputmode="decimal" min="0" max="90" step="1" bind:value={faltasPct} class={inputCls} />
              <span class="pr-3 text-sm text-white/40">%</span>
            </div>
            <p class={hintCls}>Parte das aulas agendadas que não vira dinheiro.</p>
          </div>
          <div>
            <label for="calc-imposto" class={labelCls}>Imposto sobre o faturamento</label>
            <div class={boxCls}>
              <input id="calc-imposto" type="number" inputmode="decimal" min="0" max="50" step="0.5" bind:value={impostoPct} class={inputCls} />
              <span class="pr-3 text-sm text-white/40">%</span>
            </div>
            <p class={hintCls}>MEI: 0% (o DAS vai nos custos). Simples Nacional: confira a alíquota com seu contador.</p>
          </div>
        </div>
      {/if}
    </div>
  </form>

  <!-- Resultado -->
  <section class="rounded-2xl border border-accent-500/30 bg-accent-500/5 p-5 sm:p-6 lg:p-8" aria-live="polite" aria-labelledby="resultado-titulo">
    {#if modo === 'cobrar'}
      <h2 id="resultado-titulo" class="text-xs font-semibold uppercase tracking-[0.2em] text-white/50">Seu preço mínimo</h2>
      {#if r}
        <p class="mt-3 font-display text-5xl font-semibold text-white md:text-6xl">
          {brl.format(r.precoSugerido)}<span class="ml-1 text-xl text-white/50 md:text-2xl">/hora</span>
        </p>
        <p class="mt-2 text-sm text-white/50">
          Cálculo exato: {brl2.format(r.precoHora)} por hora, arredondado para cima.
        </p>

        <dl class="mt-6 grid gap-3 sm:grid-cols-2">
          <div class="rounded-xl bg-white/5 p-4">
            <dt class="text-xs text-white/45">Mensalidade, 1 aula por semana</dt>
            <dd class="mt-1 text-lg font-semibold text-white">{brl.format(r.mensal1x)}</dd>
          </div>
          <div class="rounded-xl bg-white/5 p-4">
            <dt class="text-xs text-white/45">Mensalidade, 2 aulas por semana</dt>
            <dd class="mt-1 text-lg font-semibold text-white">{brl.format(r.mensal2x)}</dd>
          </div>
          <div class="rounded-xl bg-white/5 p-4">
            <dt class="text-xs text-white/45">Horas que viram receita por mês</dt>
            <dd class="mt-1 text-lg font-semibold text-white">{num1.format(r.horasVendidasMes)} h</dd>
          </div>
          <div class="rounded-xl bg-white/5 p-4">
            <dt class="text-xs text-white/45">Faturamento necessário por mês</dt>
            <dd class="mt-1 text-lg font-semibold text-white">{brl.format(r.faturamentoMes)}</dd>
          </div>
        </dl>

        <div class="mt-6 border-t border-white/10 pt-5 text-sm leading-relaxed text-white/65">
          {#if posicao === 'abaixo'}
            <p>
              Seu preço mínimo está <strong class="text-white">abaixo da média do mercado</strong>
              ({brl.format(FAIXA_MERCADO.min)} a {brl.format(FAIXA_MERCADO.max)} por hora). Você provavelmente pode cobrar mais.
            </p>
          {:else if posicao === 'acima'}
            <p>
              Seu preço mínimo está <strong class="text-white">acima da média do mercado</strong>
              ({brl.format(FAIXA_MERCADO.min)} a {brl.format(FAIXA_MERCADO.max)} por hora). Para sustentar esse valor,
              venda mais horas (turmas pequenas ajudam), reduza custos ou se posicione em um nicho.
            </p>
          {:else}
            <p>
              Seu preço mínimo está <strong class="text-white">dentro da média do mercado</strong>
              ({brl.format(FAIXA_MERCADO.min)} a {brl.format(FAIXA_MERCADO.max)} por hora).
            </p>
          {/if}
          <p class="mt-3">
            Com a gestão bem estruturada (contrato, agenda com regras e cobrança automática), dá para se posicionar
            até 40% acima: cerca de <strong class="text-white">{brl.format(r.precoPosicionado)} por hora</strong>.
          </p>
        </div>
      {:else}
        <p class="mt-3 text-sm leading-relaxed text-white/60">
          Preencha a renda desejada e as horas de aula por semana para ver o resultado.
        </p>
      {/if}

    {:else}
      <h2 id="resultado-titulo" class="text-xs font-semibold uppercase tracking-[0.2em] text-white/50">Sua renda líquida</h2>
      {#if g}
        <p class="mt-3 font-display text-5xl font-semibold md:text-6xl {g.rendaLiquida < 0 ? 'text-red-300' : 'text-white'}">
          {brl.format(g.rendaLiquida)}<span class="ml-1 text-xl text-white/50 md:text-2xl">/mês</span>
        </p>
        <p class="mt-2 text-sm text-white/50">
          O que sobra depois de pagar {brl.format(g.impostoMes)} de imposto e {brl.format(custosMensais)} de custos.
        </p>

        <dl class="mt-6 grid gap-3 sm:grid-cols-2">
          <div class="rounded-xl bg-white/5 p-4">
            <dt class="text-xs text-white/45">Faturamento bruto por mês</dt>
            <dd class="mt-1 text-lg font-semibold text-white">{brl.format(g.faturamentoMes)}</dd>
          </div>
          <div class="rounded-xl bg-white/5 p-4">
            <dt class="text-xs text-white/45">Horas que viram receita por mês</dt>
            <dd class="mt-1 text-lg font-semibold text-white">{num1.format(g.horasVendidasMes)} h</dd>
          </div>
          {#if cobranca === 'mensalidade'}
            <div class="rounded-xl bg-white/5 p-4">
              <dt class="text-xs text-white/45">Sua hora-aula equivale a</dt>
              <dd class="mt-1 text-lg font-semibold text-white">{brl2.format(precoHoraBase)}</dd>
            </div>
            <div class="rounded-xl bg-white/5 p-4">
              <dt class="text-xs text-white/45">Alunos nesse plano para fechar as horas</dt>
              <dd class="mt-1 text-lg font-semibold text-white">{num1.format(horasSemana / Math.max(aulasSemanaPlano, 1))}</dd>
            </div>
          {:else}
            <div class="rounded-xl bg-white/5 p-4">
              <dt class="text-xs text-white/45">Mensalidade, 1 aula por semana</dt>
              <dd class="mt-1 text-lg font-semibold text-white">{brl.format(g.mensal1x)}</dd>
            </div>
            <div class="rounded-xl bg-white/5 p-4">
              <dt class="text-xs text-white/45">Mensalidade, 2 aulas por semana</dt>
              <dd class="mt-1 text-lg font-semibold text-white">{brl.format(g.mensal2x)}</dd>
            </div>
          {/if}
        </dl>

        <div class="mt-6 border-t border-white/10 pt-5 text-sm leading-relaxed text-white/65">
          {#if posicao === 'abaixo'}
            <p>
              Sua hora-aula está <strong class="text-white">abaixo da média do mercado</strong>
              ({brl.format(FAIXA_MERCADO.min)} a {brl.format(FAIXA_MERCADO.max)} por hora). Você provavelmente pode cobrar mais.
            </p>
          {:else if posicao === 'acima'}
            <p>
              Sua hora-aula está <strong class="text-white">acima da média do mercado</strong>
              ({brl.format(FAIXA_MERCADO.min)} a {brl.format(FAIXA_MERCADO.max)} por hora). Bom sinal: posicionamento
              e gestão estruturada sustentam esse valor.
            </p>
          {:else}
            <p>
              Sua hora-aula está <strong class="text-white">dentro da média do mercado</strong>
              ({brl.format(FAIXA_MERCADO.min)} a {brl.format(FAIXA_MERCADO.max)} por hora).
            </p>
          {/if}
          <p class="mt-3">
            Cobrando 40% a mais, cerca de <strong class="text-white">{brl.format(g.precoPosicionado)} por hora</strong>, sua renda
            líquida iria para <strong class="text-white">{brl.format(g.rendaPosicionada)} por mês</strong> com as mesmas horas.
          </p>
        </div>
      {:else}
        <p class="mt-3 text-sm leading-relaxed text-white/60">
          Informe o valor que você cobra e as horas de aula por semana para ver o resultado.
        </p>
      {/if}
    {/if}

    {#if temResultado && !embed}
      <div class="mt-6 border-t border-white/10 pt-5">
        {#if enviadoPara}
          <div role="status">
            <p class="font-semibold text-white">Enviamos o cálculo para {enviadoPara}.</p>
            <p class="mt-1 text-sm text-white/55">Deve chegar em alguns minutos. Se não aparecer, confira a pasta de spam ou promoções.</p>
            <button type="button" on:click={() => { enviadoPara = ''; email = ''; }}
              class="mt-2 text-sm font-medium text-accent-400 underline underline-offset-4 hover:text-accent-300">Enviar para outro e-mail</button>
          </div>
        {:else}
          <form on:submit|preventDefault={enviarEmail} aria-labelledby="calc-email-titulo">
            <p id="calc-email-titulo" class="font-semibold text-white">Receber este cálculo por e-mail</p>
            <p class="mt-1 text-sm text-white/55">Com o resultado e os números que você usou, para consultar depois.</p>
            <div class="mt-3 flex flex-col gap-2 sm:flex-row">
              <label for="calc-email" class="sr-only">Seu e-mail</label>
              <input id="calc-email" type="email" required maxlength="254" autocomplete="email" placeholder="seu@email.com"
                bind:value={email}
                class="min-w-0 flex-1 rounded-xl border border-white/10 bg-[#0b1829] px-3 py-2.5 text-white outline-none placeholder:text-white/30 focus:border-accent-500/60" />
              <button type="submit" disabled={enviando}
                class="rounded-xl bg-accent-500 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-accent-600 disabled:opacity-60">
                {enviando ? 'Enviando…' : 'Enviar'}
              </button>
            </div>
            <div class="[&_p]:text-amber-300 [&_button:hover]:text-amber-200">
              <EmailSuggestion value={email} on:apply={(e) => (email = e.detail)} />
            </div>
            <!-- Honeypot: escondido de pessoas e leitores de tela; robôs preenchem. -->
            <div aria-hidden="true" class="absolute -left-[9999px] h-px w-px overflow-hidden">
              <label>Seu site <input type="text" tabindex="-1" autocomplete="off" bind:value={website} /></label>
            </div>
            <label class="mt-3 flex cursor-pointer items-start gap-2 text-sm text-white/65">
              <input type="checkbox" bind:checked={optIn} class="mt-0.5 h-4 w-4 shrink-0 accent-[#f07b30]" />
              Quero receber também dicas do Bazarof para professores particulares. Dá para sair quando quiser.
            </label>
            {#if erroEmail}
              <p class="mt-2 text-sm text-red-300" role="alert">{erroEmail}</p>
            {/if}
            <p class="mt-3 text-xs leading-relaxed text-white/40">
              Usamos o seu e-mail para enviar o cálculo{optIn ? ' e as dicas que você pediu' : ' e nada mais'}.
              Veja a <a href="/privacidade" class="underline underline-offset-2 hover:text-white/70">política de privacidade</a>.
            </p>
          </form>
        {/if}
      </div>
    {/if}
  </section>
</div>
