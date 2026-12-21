<!--
  "Encontre o Bazarof no LinkedIn, YouTube, …" — usado nos dois rodapés.
  A lista vem de BRAND_PROFILES (lib/seo/constants.ts), a mesma do `sameAs`.
  rel="me" reforça no HTML que os perfis são da mesma entidade do site.
-->
<script lang="ts">
  import { BRAND_PROFILES } from '$lib/seo/constants';
</script>

<p class="text-xs leading-relaxed text-white/30">
  Encontre o Bazarof no
  {#each BRAND_PROFILES as p, i}<a
      href={p.url}
      target="_blank"
      rel="me noopener noreferrer"
      class="text-white/45 underline-offset-4 transition hover:text-white hover:underline">{p.name}</a
    >{i < BRAND_PROFILES.length - 2 ? ', ' : i === BRAND_PROFILES.length - 2 ? ' e ' : '.'}{/each}
</p>
