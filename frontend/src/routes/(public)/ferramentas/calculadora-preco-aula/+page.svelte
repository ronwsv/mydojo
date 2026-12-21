<script lang="ts">
  import SeoHead from '$lib/components/seo/SeoHead.svelte';
  import { SITE_NAME, SITE_URL } from '$lib/seo/constants';
  import { breadcrumbListSchema, faqPageSchema } from '$lib/seo/schemas';
  import CalculadoraPrecoAula from '$lib/components/tools/CalculadoraPrecoAula.svelte';

  const PATH = '/ferramentas/calculadora-preco-aula';
  const ARTIGO_PRECO = '/blog/quanto-cobrar-aula-particular-de-ingles';
  const TITULO = 'Calculadora de hora-aula do professor particular';
  const DESCRICAO =
    'Descubra quanto cobrar por hora-aula particular, com custos, férias, faltas e impostos. Para professores de idiomas e de reforço. Grátis e sem cadastro.';

  const proximos = [
    { href: '/blog/planilha-controle-aulas-particulares', label: 'Planilha grátis de controle de aulas particulares' },
    { href: '/ferramentas/gerador-politica-cancelamento', label: 'Gerador de política de cancelamento' },
    { href: '/blog/politica-de-cancelamento-de-aula-particular', label: 'Como montar a política de cancelamento de aula particular' },
    { href: '/blog/contrato-de-aula-particular-o-que-nao-pode-faltar', label: 'O que não pode faltar no contrato de aula particular' },
    { href: '/blog/cobrar-aluno-atrasado-sem-estragar-a-relacao', label: 'Como cobrar aluno atrasado sem estragar a relação' },
  ];

  // Código para outros sites incorporarem. O link que conta para o Google é o
  // do parágrafo, fora do iframe. Altura medida no embed (modo "cobrar").
  const EMBED_CODE =
    `<iframe src="${SITE_URL}/embed/calculadora-preco-aula" title="${TITULO}" width="100%" height="1150" style="border:0;max-width:680px" loading="lazy"></iframe>\n` +
    `<p style="font-size:14px">Calculadora de hora-aula por <a href="${SITE_URL}${PATH}">Bazarof</a></p>`;

  let copiado = false;
  async function copiarEmbed() {
    try {
      await navigator.clipboard.writeText(EMBED_CODE);
      copiado = true;
      setTimeout(() => (copiado = false), 2500);
    } catch {
      copiado = false;
    }
  }

  const faqs = [
    {
      q: 'Quanto custa, em média, uma hora-aula particular de inglês?',
      a: 'Em novembro de 2026, a média dos anúncios de aulas particulares de inglês na Superprof era de R$ 63 por hora. Use a média só como referência: o seu preço mínimo depende dos seus custos e das horas que você vende.',
    },
    {
      q: 'Como calcular o preço da hora-aula?',
      a: 'Some a renda que você quer tirar por mês com os custos mensais e divida pelas horas de aula que realmente viram dinheiro no mês. A calculadora já desconta férias e faltas não pagas e acrescenta o imposto sobre o faturamento.',
    },
    {
      q: 'Quanto vou ganhar cobrando o valor que já cobro?',
      a: 'Use o modo "Quanto vou ganhar": informe o valor da sua hora-aula ou da mensalidade, as horas de aula por semana e os custos. A calculadora mostra o faturamento bruto e a renda líquida por mês, já descontando férias, faltas e impostos.',
    },
    {
      q: 'Por que considerar férias e faltas no preço?',
      a: 'Porque o mês não tem 4 semanas cheias de aula o ano todo. Semanas de férias e aulas canceladas sem pagamento reduzem as horas vendidas, e o preço de cada hora precisa cobrir essa diferença.',
    },
    {
      q: 'Como entra o imposto no cálculo?',
      a: 'Se você paga imposto sobre o faturamento (Simples Nacional, por exemplo), o preço precisa cobrir também esse percentual. Se você é MEI, deixe o imposto em 0% e some o valor mensal do DAS aos custos. Se não souber, deixe o padrão de 6%.',
    },
    {
      q: 'E se o preço calculado ficar acima do mercado?',
      a: 'Você pode vender mais horas (turmas pequenas ajudam), reduzir custos ou se posicionar para justificar um preço maior. Professores com gestão estruturada conseguem cobrar até 40% acima da média com segurança.',
    },
    {
      q: 'Como controlar as aulas e os pagamentos depois de definir o preço?',
      a: 'Use a planilha grátis de controle de aulas particulares: ela registra alunos, faltas, reposições e mensalidades e mostra quanto você recebe por hora.',
    },
  ];

  const schemas = [
    {
      '@context': 'https://schema.org',
      '@type': 'WebApplication',
      name: TITULO,
      url: `${SITE_URL}${PATH}`,
      description: DESCRICAO,
      applicationCategory: 'BusinessApplication',
      operatingSystem: 'Web',
      inLanguage: 'pt-BR',
      isAccessibleForFree: true,
      offers: { '@type': 'Offer', price: '0', priceCurrency: 'BRL' },
      publisher: { '@type': 'Organization', name: SITE_NAME, url: SITE_URL },
    },
    breadcrumbListSchema([
      { name: 'Início', path: '/' },
      { name: 'Ferramentas grátis', path: '/ferramentas' },
      { name: 'Calculadora de hora-aula', path: PATH },
    ]),
    faqPageSchema(faqs.map((f) => ({ question: f.q, answer: f.a }))),
  ];
</script>


<SeoHead
  title="Calculadora de hora-aula: quanto cobrar por aula particular"
  description={DESCRICAO}
  path={PATH}
  {schemas}
/>

<div class="bg-[#0b1829] pb-20 pt-10 md:pt-14">
  <div class="mx-auto max-w-7xl px-4 sm:px-6">

    <header class="grid gap-4 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] lg:items-end lg:gap-12">
      <div>
        <p class="text-xs font-semibold uppercase tracking-[0.2em] text-accent-500">Ferramenta grátis</p>
        <h1 class="mt-3 font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
          {TITULO}
        </h1>
      </div>
      <p class="text-base leading-relaxed text-white/55">
        Para saber quanto cobrar por aula particular, some a renda que você quer com os seus custos do mês e divida
        pelas horas que você realmente vende, já descontando taxas e impostos. A calculadora faz essa conta e ainda
        considera férias e faltas.
      </p>
    </header>

    <div class="mt-10">
      <CalculadoraPrecoAula />
    </div>

    <!-- Como funciona + FAQ -->
    <div class="mt-16 grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-16">
      <section aria-labelledby="como-titulo">
        <h2 id="como-titulo" class="font-display text-2xl font-semibold text-white">Como a calculadora chega no resultado</h2>
        <div class="mt-4 space-y-4 text-base leading-relaxed text-white/65">
          <p>A conta parte do que você precisa ganhar, não do que outros professores cobram:</p>
          <ol class="list-decimal space-y-2 pl-5 marker:text-accent-500/70">
            <li><strong class="text-white/90">Horas vendidas por mês</strong> = horas por semana × semanas trabalhadas no ano ÷ 12, menos as faltas não pagas.</li>
            <li><strong class="text-white/90">Faturamento necessário</strong> = (renda desejada + custos) ÷ (1 − imposto).</li>
            <li><strong class="text-white/90">Preço por hora</strong> = faturamento necessário ÷ horas vendidas, arredondado para cima em múltiplos de R$ 5.</li>
          </ol>
          <p>
            No modo <strong class="text-white/90">"Quanto vou ganhar?"</strong> a conta é a inversa: faturamento = preço por hora × horas
            vendidas, e a renda líquida é o faturamento menos o imposto e os custos. Se você cobra por mensalidade, a hora-aula
            equivalente é a mensalidade dividida pelas aulas do plano no mês (4 semanas).
          </p>
          <p>
            A mensalidade considera 4 aulas de 1 hora no mês para quem faz uma aula por semana. Nos meses com 5 semanas,
            combine no contrato se a aula extra é cobrada ou vira reposição.
          </p>
          <p>
            Quer entender as faixas de preço do mercado e quando dá para cobrar acima da média? Leia
            <a href={ARTIGO_PRECO} class="text-accent-400 underline underline-offset-4 hover:text-accent-300">quanto cobrar por aula particular de inglês</a>.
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

    <!-- Próximos passos + incorporar -->
    <div class="mt-16 grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-16">
      <section aria-labelledby="proximos-titulo">
        <h2 id="proximos-titulo" class="font-display text-2xl font-semibold text-white">Próximos passos</h2>
        <ul class="mt-4 space-y-3">
          {#each proximos as p}
            <li>
              <a href={p.href} class="text-base text-accent-400 underline underline-offset-4 hover:text-accent-300">{p.label}</a>
            </li>
          {/each}
        </ul>
      </section>

      <section aria-labelledby="embed-titulo">
        <h2 id="embed-titulo" class="font-display text-2xl font-semibold text-white">Use esta calculadora no seu site</h2>
        <p class="mt-4 text-base leading-relaxed text-white/65">
          Tem um blog ou o site da sua escola? Copie o código abaixo e cole na sua página. A calculadora aparece
          pronta para os seus leitores usarem.
        </p>
        <pre class="mt-4 overflow-x-auto whitespace-pre-wrap break-all rounded-xl border border-white/10 bg-black/30 p-4 text-xs leading-relaxed text-white/70"><code>{EMBED_CODE}</code></pre>
        <button type="button" on:click={copiarEmbed}
          class="mt-3 rounded-xl border border-white/15 px-4 py-2.5 text-sm font-semibold text-white transition hover:border-accent-500/60">
          {copiado ? 'Código copiado' : 'Copiar código'}
        </button>
      </section>
    </div>

    <div class="mt-16 rounded-2xl border border-accent-500/30 bg-accent-500/5 p-6 text-center sm:p-8">
      <p class="font-display text-xl font-semibold text-white">Preço definido. Agora é cobrar sem esquecer ninguém.</p>
      <p class="mx-auto mt-3 max-w-xl text-sm leading-relaxed text-white/55">
        No Bazarof você cadastra o pacote de cada aluno, assina o contrato digitalmente e deixa a mensalidade
        cobrada no automático por Pix, boleto ou cartão. R$ 97 por mês, com quantos alunos você tiver.
      </p>
      <a href="/register" class="mt-6 inline-block rounded-xl bg-accent-500 px-8 py-3.5 text-sm font-semibold text-white transition hover:bg-accent-600">
        Testar grátis por 7 dias
      </a>
    </div>

  </div>
</div>
