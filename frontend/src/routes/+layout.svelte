<script lang="ts">
  import '../app.css';
  import { onMount } from 'svelte';
  import { browser } from '$app/environment';
  import { page } from '$app/stores';
  import { authStore } from '$lib/stores/auth';

  // Analytics (Umami, self-hosted) — só nas páginas PÚBLICAS.
  //
  // Estava no app.html, que é global, e por isso media também o uso do
  // sistema por dentro (/app e /admin). Isso misturava tráfego de marketing
  // com uso interno dos clientes e não servia pra nada em SEO.
  //
  // O script é servido pelo próprio domínio (/stats/script.js, via
  // handle_path no Caddy) de propósito: assim ele é 'self' e a CSP
  // (`script-src 'self'`) continua fechada, sem exceção pra terceiro.
  const PRIVADO = ['/app', '/admin'];
  $: rota = $page.url.pathname;
  $: medir = !PRIVADO.some((p) => rota === p || rota.startsWith(p + '/'));

  // POR QUE `data-auto-track="false"` + medição manual
  //
  // Só tirar a tag do <head> quando a rota é privada NÃO basta, e isso deu
  // errado de verdade: em 01/09 uma sessão entrou em `/`, o script carregou,
  // e o auto-track do Umami registrou `/app/dashboard` e `/app/contracts` na
  // sequência. Remover o elemento do DOM não descarrega o script que já
  // executou — ele fica com os listeners de `pushState` presos e continua
  // medindo cada navegação SPA, inclusive as privadas.
  //
  // Com o auto-track desligado, nada é enviado sem passarmos por
  // `medirPageview`, que só é chamado quando `medir` é true. A tag continua
  // condicional como defesa em profundidade: quem abre /app direto nem baixa
  // o script.
  let ultimaMedida = '';

  function medirPageview(url: string, tentativa = 0) {
    const umami = (window as { umami?: { track?: (fn: unknown) => void } }).umami;

    if (umami?.track) {
      // Forma documentada de sobrescrever a URL: uma função que recebe as
      // props padrão (website id, hostname, idioma, tela) e devolve o ajuste.
      umami.track((props: Record<string, unknown>) => ({ ...props, url }));
      return;
    }

    // A tag é `defer`, então na primeira pageview ela pode ainda não ter
    // executado. Tenta por ~5s antes de desistir em silêncio.
    if (tentativa < 25) {
      setTimeout(() => medirPageview(url, tentativa + 1), 200);
    }
  }

  $: if (browser && medir) {
    const url = rota + $page.url.search;
    if (url !== ultimaMedida) {
      ultimaMedida = url;
      medirPageview(url);
    }
  }

  onMount(async () => {
    // Tenta restaurar sessão do refresh token salvo.
    // Se não houver token, authStore marca initialized=true sem user.
    await authStore.initFromRefreshToken();
  });
</script>

<svelte:head>
  {#if medir}
    <script
      defer
      src="/stats/script.js"
      data-website-id="f944ac59-8ae0-45f3-86f1-61248b74544b"
      data-domains="bazarof.com.br"
      data-auto-track="false"
    ></script>
  {/if}
</svelte:head>

<slot />
