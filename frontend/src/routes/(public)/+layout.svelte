<!--
  Layout do group route (public).

  Wrapper para as páginas públicas: /blog, /precos, /sobre, /faq, /termos,
  /privacidade. Aplica o cabeçalho único do site (SiteHeader, o mesmo da
  landing), o footer comum e o fundo da marca. A landing (/) fica fora do
  group: usa o SiteHeader fixo e o footer inline dela.
-->
<script lang="ts">
  import PublicFooter from '$lib/components/site/PublicFooter.svelte';
  import SiteHeader from '$lib/components/site/SiteHeader.svelte';
</script>

<div class="min-h-screen bg-[#0b1829] text-white">
  <SiteHeader />
  <slot />
  <PublicFooter />
</div>

<style>
  :global(body) {
    background-color: #0b1829;
  }
</style>
