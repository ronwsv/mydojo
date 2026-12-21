<!--
  PublicFooter — usado por todas as páginas públicas (landing + grupo (public)/).

  Garante ≥3 links internos em cada página pública (critério SEO: nada de
  páginas órfãs). Inclui produto, empresa e legal.
-->
<script lang="ts">
  import { SITE_NAME } from '$lib/seo/constants';
  import BrandProfiles from './BrandProfiles.svelte';
  import { FREE_TOOLS } from '$lib/seo/tools';
</script>

<footer class="bg-[#080f1a] py-12">
  <div class="mx-auto max-w-7xl px-6">

    <div class="grid grid-cols-2 gap-8 md:grid-cols-5">

      <!-- Marca + tagline -->
      <div class="col-span-2 md:col-span-1">
        <a href="/" class="inline-flex items-center gap-2">
          <img src="/logo.svg" alt={SITE_NAME} class="h-7 w-7 object-contain" />
          <span class="text-sm font-bold text-white">Bazar<span class="text-accent-500">of</span></span>
        </a>
        <p class="mt-3 max-w-xs text-xs leading-relaxed text-white/40">
          O sistema operacional para professores de idiomas.
        </p>
      </div>

      <!-- Produto -->
      <div>
        <h3 class="mb-3 text-xs font-semibold uppercase tracking-wider text-white/60">Produto</h3>
        <ul class="space-y-2 text-xs text-white/40">
          <li><a href="/" class="transition hover:text-white">Início</a></li>
          <li><a href="/precos" class="transition hover:text-white">Preços</a></li>
          <li><a href="/faq" class="transition hover:text-white">FAQ</a></li>
          <li><a href="/blog" class="transition hover:text-white">Blog</a></li>
        </ul>
      </div>

      <!-- Ferramentas grátis -->
      <div>
        <h3 class="mb-3 text-xs font-semibold uppercase tracking-wider text-white/60">
          <a href="/ferramentas" class="transition hover:text-white">Ferramentas grátis</a>
        </h3>
        <ul class="space-y-2 text-xs text-white/40">
          {#each FREE_TOOLS as t}
            <li><a href={t.path} class="transition hover:text-white">{t.short}</a></li>
          {/each}
        </ul>
      </div>

      <!-- Empresa -->
      <div>
        <h3 class="mb-3 text-xs font-semibold uppercase tracking-wider text-white/60">Empresa</h3>
        <ul class="space-y-2 text-xs text-white/40">
          <li><a href="/sobre" class="transition hover:text-white">Sobre</a></li>
          <li><a href="/login" class="transition hover:text-white">Entrar</a></li>
          <li><a href="/register" class="transition hover:text-white">Criar conta</a></li>
        </ul>
      </div>

      <!-- Legal -->
      <div>
        <h3 class="mb-3 text-xs font-semibold uppercase tracking-wider text-white/60">Legal</h3>
        <ul class="space-y-2 text-xs text-white/40">
          <li><a href="/termos" class="transition hover:text-white">Termos de uso</a></li>
          <li><a href="/privacidade" class="transition hover:text-white">Privacidade</a></li>
          <li><a href="/admin/contador/login" class="transition hover:text-white">Portal do Contador</a></li>
        </ul>
      </div>

    </div>

    <div class="mt-10 text-center md:text-left">
      <BrandProfiles />
    </div>

    <div class="mt-6 flex flex-col items-center justify-between gap-3 border-t border-white/5 pt-6 text-xs text-white/30 md:flex-row">
      <p>© {new Date().getFullYear()} {SITE_NAME} · Todos os direitos reservados</p>
      <p>Feito no Brasil 🇧🇷</p>
    </div>

  </div>
</footer>
