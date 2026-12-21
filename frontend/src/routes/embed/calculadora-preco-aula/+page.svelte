<script lang="ts">
  /**
   * Calculadora de hora-aula para outros sites incorporarem num iframe.
   * Sem cabeçalho, rodapé nem "Receber por e-mail"; o canonical aponta para a
   * página da ferramenta e o Caddy manda X-Robots-Tag: noindex, para o Google
   * não indexar uma cópia. O código para colar fica na página da calculadora.
   */
  import CalculadoraPrecoAula from '$lib/components/tools/CalculadoraPrecoAula.svelte';
  import { SITE_URL } from '$lib/seo/constants';

  const PAGINA = `${SITE_URL}/ferramentas/calculadora-preco-aula`;
</script>

<svelte:head>
  <title>Calculadora de hora-aula do professor particular</title>
  <meta name="robots" content="noindex" />
  <link rel="canonical" href={PAGINA} />
</svelte:head>

<div class="min-h-screen bg-[#0b1829] p-3 sm:p-4">
  <CalculadoraPrecoAula embed />
  <p class="mt-4 text-center text-xs text-white/45">
    Calculadora de hora-aula por
    <a href={PAGINA} target="_blank" rel="noopener" class="font-semibold text-accent-400 underline underline-offset-2 hover:text-accent-300">Bazarof</a>
  </p>
</div>
