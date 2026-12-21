<script lang="ts">
  import SeoHead from '$lib/components/seo/SeoHead.svelte';
  import { SITE_NAME, SITE_URL } from '$lib/seo/constants';
  import { breadcrumbListSchema } from '$lib/seo/schemas';
  import { FREE_TOOLS } from '$lib/seo/tools';

  const PATH = '/ferramentas';

  const schemas = [
    {
      '@context': 'https://schema.org',
      '@type': 'CollectionPage',
      name: 'Ferramentas grátis para professores particulares',
      url: `${SITE_URL}${PATH}`,
      inLanguage: 'pt-BR',
      publisher: { '@type': 'Organization', name: SITE_NAME, url: SITE_URL },
      mainEntity: {
        '@type': 'ItemList',
        itemListElement: FREE_TOOLS.map((t, i) => ({
          '@type': 'ListItem',
          position: i + 1,
          name: t.name,
          url: `${SITE_URL}${t.path}`,
        })),
      },
    },
    breadcrumbListSchema([
      { name: 'Início', path: '/' },
      { name: 'Ferramentas grátis', path: PATH },
    ]),
  ];

  const ICONS: Record<string, string> = {
    Calculadora:
      'M9 7h6m0 10v-3m-3 3h.01M9 17h.01M9 14h.01M12 14h.01M15 11h.01M12 11h.01M9 11h.01M7 21h10a2 2 0 002-2V5a2 2 0 00-2-2H7a2 2 0 00-2 2v14a2 2 0 002 2z',
    Gerador:
      'M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z',
    Planilha: 'M3 10h18M3 14h18M10 3v18M5 21h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v14a2 2 0 002 2z',
  };
</script>

<SeoHead
  title="Ferramentas grátis para professores particulares | Bazarof"
  description="Calculadora de hora-aula, gerador de política de cancelamento e planilha de controle de aulas particulares. Grátis e sem cadastro."
  path={PATH}
  {schemas}
/>

<div class="bg-[#0b1829] pb-20 pt-10 md:pt-14">
  <div class="mx-auto max-w-7xl px-4 sm:px-6">
    <header class="max-w-3xl">
      <p class="text-xs font-semibold uppercase tracking-[0.2em] text-accent-500">Grátis e sem cadastro</p>
      <h1 class="mt-3 font-display text-[2rem] font-semibold leading-[1.1] tracking-[-0.015em] text-white md:text-[2.75rem]">
        Ferramentas grátis para professores particulares
      </h1>
      <p class="mt-4 text-base leading-relaxed text-white/55">
        Defina o preço da sua aula, escreva as regras de faltas e reposições e acompanhe alunos e mensalidades.
        Tudo pronto para usar hoje, sem criar conta.
      </p>
    </header>

    <ul class="mt-10 grid gap-5 md:grid-cols-3">
      {#each FREE_TOOLS as t}
        <li>
          <a href={t.path}
            class="group flex h-full flex-col rounded-2xl border border-white/5 bg-white/3 p-6 transition hover:border-accent-500/40 hover:bg-white/5">
            <span class="flex h-11 w-11 items-center justify-center rounded-xl border border-accent-500/30 bg-accent-500/10 text-accent-400" aria-hidden="true">
              <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d={ICONS[t.kind]} />
              </svg>
            </span>
            <p class="mt-4 text-[10px] font-semibold uppercase tracking-wider text-accent-400">{t.kind}</p>
            <h2 class="mt-1 font-display text-xl font-semibold leading-snug text-white transition group-hover:text-accent-300">{t.name}</h2>
            <p class="mt-2 flex-1 text-sm leading-relaxed text-white/55">{t.description}</p>
            <span class="mt-5 text-sm font-semibold text-accent-400 transition group-hover:text-accent-300">{t.cta} →</span>
          </a>
        </li>
      {/each}
    </ul>

    <div class="mt-16 rounded-2xl border border-accent-500/30 bg-accent-500/5 p-6 text-center sm:p-8">
      <p class="font-display text-xl font-semibold text-white">Quando a planilha não der mais conta</p>
      <p class="mx-auto mt-3 max-w-xl text-sm leading-relaxed text-white/55">
        No Bazarof, a agenda registra faltas e reposições, a mensalidade é cobrada no automático por Pix, boleto ou cartão
        e o contrato é assinado digitalmente. R$ 97 por mês, com quantos alunos você tiver.
      </p>
      <a href="/register" class="mt-6 inline-block rounded-xl bg-accent-500 px-8 py-3.5 text-sm font-semibold text-white transition hover:bg-accent-600">
        Testar grátis por 7 dias
      </a>
    </div>
  </div>
</div>
