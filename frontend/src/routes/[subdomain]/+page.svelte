<script lang="ts">
  import { API_BASE_URL } from '$lib/api/client';

  export let data: { subdomain: string; siteData: any };

  $: site         = data.siteData?.content;
  $: services     = (data.siteData?.services ?? []).filter((s: any) => s.is_active);
  $: testimonials = (data.siteData?.testimonials ?? []).filter((t: any) => t.is_active);
  $: tenantInfo   = data.siteData?.tenant_info;
  $: subdomain    = data.subdomain;

  // ── Cor primária com fallback ──────────────────────────────────────────
  $: primary = site?.primary_color ?? '#1e3a5f';

  // ── Carrossel ─────────────────────────────────────────────────────────
  let currentSlide = 0;
  $: totalSlides = testimonials.length;
  function prevSlide() { currentSlide = (currentSlide - 1 + totalSlides) % totalSlides; }
  function nextSlide() { currentSlide = (currentSlide + 1) % totalSlides; }

  // ── CTA ───────────────────────────────────────────────────────────────
  function ctaHref(cta: string, whatsapp: string | null, email: string | null): string {
    if (cta === 'whatsapp' && whatsapp) return `https://wa.me/${whatsapp.replace(/\D/g, '')}`;
    if (cta === 'email' && email) return `mailto:${email}`;
    return `/${subdomain}/portal/login`;
  }
  $: ctaLabel  = site?.primary_cta === 'whatsapp' ? 'Fale com a gente'
    : site?.primary_cta === 'email' ? 'Enviar e-mail'
    : 'Agendar aula';
  $: ctaTarget = site?.primary_cta !== 'schedule' ? '_blank' : undefined;

  // ── Endereço ──────────────────────────────────────────────────────────
  $: addressLine1 = [
    tenantInfo?.address_street,
    tenantInfo?.address_number,
  ].filter(Boolean).join(', ');
  $: addressLine2 = [
    tenantInfo?.address_neighborhood,
    tenantInfo?.address_city && tenantInfo?.address_state
      ? `${tenantInfo.address_city} - ${tenantInfo.address_state}`
      : tenantInfo?.address_city,
  ].filter(Boolean).join(', ');
  $: fullAddress = [addressLine1, addressLine2].filter(Boolean).join(' — ');
  $: hasAddress  = !!addressLine1 || !!addressLine2;
  $: mapsHref = hasAddress
    ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(fullAddress)}`
    : null;
  $: mapsEmbedUrl = site?.google_maps_embed_url
    ? site.google_maps_embed_url
    : hasAddress
      ? `https://maps.google.com/maps?q=${encodeURIComponent(fullAddress)}&output=embed&hl=pt-BR`
      : null;

  // ── Formulário de contato ─────────────────────────────────────────────
  let contactForm = { name: '', email: '', phone: '', message: '' };
  let contactSending  = false;
  let contactSuccess  = false;
  let contactError    = '';

  async function handleContact(e: SubmitEvent) {
    e.preventDefault();
    contactSending = true;
    contactError   = '';
    contactSuccess = false;
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/site/contact`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Tenant-Subdomain': subdomain,
        },
        body: JSON.stringify({
          name:    contactForm.name.trim(),
          email:   contactForm.email.trim(),
          phone:   contactForm.phone.trim() || undefined,
          message: contactForm.message.trim(),
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        // 422 do FastAPI vem como lista { loc, msg } (ex.: e-mail descartável).
        const detail = Array.isArray(body.detail)
          ? body.detail.map((e: any) => e?.msg ?? String(e)).join('; ')
          : body.detail;
        throw new Error(detail || 'Erro ao enviar mensagem.');
      }
      contactSuccess = true;
      contactForm = { name: '', email: '', phone: '', message: '' };
    } catch (err: any) {
      contactError = err?.message ?? 'Erro inesperado.';
    } finally {
      contactSending = false;
    }
  }

  // ── Dias da semana ────────────────────────────────────────────────────
  const WEEKDAYS = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo'];
</script>

<svelte:head>
  <title>{site?.meta_title ?? site?.display_name ?? 'Escola de Idiomas'}</title>
  {#if site?.meta_description}
    <meta name="description" content={site.meta_description}/>
  {/if}
</svelte:head>

<style>
  :global(:root) { --p: v-bind(primary); }

  .nav-link {
    position: relative;
    font-size: 0.8125rem;
    font-weight: 600;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    color: rgba(255,255,255,0.8);
    transition: color 0.15s;
  }
  .nav-link:hover { color: #fff; }

  .carousel-track {
    display: flex;
    transition: transform 0.4s ease;
  }
  .carousel-slide          { min-width: 100%; }
  @media (min-width: 768px)  { .carousel-slide { min-width: 50%;      } }
  @media (min-width: 1024px) { .carousel-slide { min-width: 33.333%;  } }

  .contact-input {
    width: 100%;
    border: 1px solid #d1d5db;
    border-radius: 0.5rem;
    padding: 0.75rem 1rem;
    font-size: 0.875rem;
    background: white;
    transition: border-color 0.15s, box-shadow 0.15s;
    outline: none;
  }
  .contact-input:focus {
    border-color: var(--p);
    box-shadow: 0 0 0 3px color-mix(in srgb, var(--p) 15%, transparent);
  }
  .contact-input::placeholder { color: #9ca3af; }
</style>

{#if !data.siteData}
  <div class="flex min-h-screen flex-col items-center justify-center bg-gray-50 text-center px-4">
    <p class="text-5xl font-bold text-gray-300">404</p>
    <p class="mt-3 text-lg font-semibold text-gray-600">Site não encontrado</p>
    <p class="mt-1 text-sm text-gray-400">Esta escola ainda não publicou seu site.</p>
  </div>
{:else}
<div class="min-h-screen bg-white font-sans text-gray-900">

  <!-- ================================================================== -->
  <!-- Navbar                                                               -->
  <!-- ================================================================== -->
  <header class="sticky top-0 z-40 shadow-md" style="background-color: {primary};">
    <div class="mx-auto flex max-w-6xl items-center justify-between px-6 py-0" style="height:64px">

      <!-- Logo / nome -->
      <a href="#inicio" class="flex items-center gap-2.5 text-white">
        {#if site?.photo_url}
          <img src={site.photo_url} alt={site?.display_name ?? ''}
            class="h-10 w-10 rounded-full object-cover ring-2 ring-white/30"/>
        {/if}
        <span class="text-base font-bold tracking-tight">{site?.display_name ?? tenantInfo?.name ?? 'Escola'}</span>
      </a>

      <!-- Links âncora (desktop) -->
      <nav class="hidden items-center gap-6 md:flex">
        <a href="#inicio"      class="nav-link">Home</a>
        {#if site?.bio}
          <a href="#sobre"     class="nav-link">Sobre Nós</a>
        {/if}
        {#if services.length > 0}
          <a href="#servicos"  class="nav-link">Serviços</a>
        {/if}
        {#if testimonials.length > 0}
          <a href="#depoimentos" class="nav-link">Depoimentos</a>
        {/if}
        <a href="#contato"     class="nav-link">Contato</a>
      </nav>

      <!-- CTA -->
      {#if site?.primary_cta}
        <a
          href={ctaHref(site.primary_cta, site.whatsapp, site.contact_email)}
          target={ctaTarget}
          rel="noopener noreferrer"
          class="hidden rounded-lg px-5 py-2 text-sm font-bold tracking-wide text-white ring-2 ring-white/40 transition hover:bg-white/15 md:inline-block"
        >
          {ctaLabel.toUpperCase()}
        </a>
      {/if}
    </div>
  </header>

  <!-- ================================================================== -->
  <!-- Hero                                                                 -->
  <!-- ================================================================== -->
  <section id="inicio" class="relative overflow-hidden py-20 lg:py-32" style="background-color: {primary}10;">
    <div class="mx-auto grid max-w-6xl items-center gap-12 px-6 lg:grid-cols-2">

      <!-- Texto -->
      <div>
        {#if site?.title}
          <h1 class="text-4xl font-extrabold leading-tight text-gray-900 sm:text-5xl lg:text-6xl">
            {site.title}
          </h1>
        {/if}
        {#if site?.bio}
          <p class="mt-5 text-lg leading-relaxed text-gray-500 line-clamp-4">{site.bio}</p>
        {/if}

        <div class="mt-8 flex flex-wrap items-center gap-3">
          {#if site?.primary_cta}
            <a
              href={ctaHref(site.primary_cta, site.whatsapp, site.contact_email)}
              target={ctaTarget}
              rel="noopener noreferrer"
              class="inline-flex items-center gap-2 rounded-xl px-7 py-3.5 text-base font-bold text-white shadow-lg transition hover:opacity-90"
              style="background-color: {primary}"
            >
              {#if site.primary_cta === 'whatsapp'}
                <svg class="h-5 w-5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"/>
                </svg>
              {/if}
              {ctaLabel}
            </a>
          {/if}
          <a href="#contato"
            class="rounded-xl border-2 px-7 py-3.5 text-base font-semibold transition hover:bg-gray-50"
            style="border-color: {primary}; color: {primary}">
            Fale conosco
          </a>
        </div>

        <!-- Redes sociais -->
        <div class="mt-6 flex items-center gap-3">
          {#if site?.instagram_url}
            <a href={site.instagram_url} target="_blank" rel="noopener noreferrer"
              class="flex h-9 w-9 items-center justify-center rounded-full border border-gray-200 text-gray-500 hover:text-gray-800 hover:border-gray-400 transition">
              <svg class="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                <path d="M12 2.163c3.204 0 3.584.012 4.85.07 3.252.148 4.771 1.691 4.919 4.919.058 1.265.069 1.645.069 4.849 0 3.205-.012 3.584-.069 4.849-.149 3.225-1.664 4.771-4.919 4.919-1.266.058-1.644.07-4.85.07-3.204 0-3.584-.012-4.849-.07-3.26-.149-4.771-1.699-4.919-4.92-.058-1.265-.07-1.644-.07-4.849 0-3.204.013-3.583.07-4.849.149-3.227 1.664-4.771 4.919-4.919 1.266-.057 1.645-.069 4.849-.069zM12 0C8.741 0 8.333.014 7.053.072 2.695.272.273 2.69.073 7.052.014 8.333 0 8.741 0 12c0 3.259.014 3.668.072 4.948.2 4.358 2.618 6.78 6.98 6.98C8.333 23.986 8.741 24 12 24c3.259 0 3.668-.014 4.948-.072 4.354-.2 6.782-2.618 6.979-6.98.059-1.28.073-1.689.073-4.948 0-3.259-.014-3.667-.072-4.947-.196-4.354-2.617-6.78-6.979-6.98C15.668.014 15.259 0 12 0zm0 5.838a6.162 6.162 0 100 12.324 6.162 6.162 0 000-12.324zM12 16a4 4 0 110-8 4 4 0 010 8zm6.406-11.845a1.44 1.44 0 100 2.881 1.44 1.44 0 000-2.881z"/>
              </svg>
            </a>
          {/if}
          {#if site?.linkedin_url}
            <a href={site.linkedin_url} target="_blank" rel="noopener noreferrer"
              class="flex h-9 w-9 items-center justify-center rounded-full border border-gray-200 text-gray-500 hover:text-gray-800 hover:border-gray-400 transition">
              <svg class="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                <path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433a2.062 2.062 0 01-2.063-2.065 2.064 2.064 0 112.063 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z"/>
              </svg>
            </a>
          {/if}
          {#if site?.facebook_url}
            <a href={site.facebook_url} target="_blank" rel="noopener noreferrer"
              class="flex h-9 w-9 items-center justify-center rounded-full border border-gray-200 text-gray-500 hover:text-gray-800 hover:border-gray-400 transition">
              <svg class="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                <path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z"/>
              </svg>
            </a>
          {/if}
        </div>
      </div>

      <!-- Foto Hero -->
      {#if site?.gallery_image_1 || site?.photo_url}
        <div class="flex justify-center lg:justify-end">
          <img src={site.gallery_image_1 ?? site.photo_url} alt={site.display_name ?? 'Foto'}
            class="h-80 w-80 rounded-3xl object-cover shadow-2xl lg:h-96 lg:w-96"/>
        </div>
      {:else}
        <div class="hidden h-80 w-80 items-center justify-center rounded-3xl lg:flex"
          style="background-color: {primary}15">
          <svg class="h-28 w-28 opacity-20" style="color:{primary}" fill="currentColor" viewBox="0 0 24 24">
            <path d="M12 2a5 5 0 110 10A5 5 0 0112 2zm0 12c5.33 0 8 2.67 8 4v2H4v-2c0-1.33 2.67-4 8-4z"/>
          </svg>
        </div>
      {/if}
    </div>
  </section>

  <!-- ================================================================== -->
  <!-- Sobre Nós                                                            -->
  <!-- ================================================================== -->
  {#if site?.bio}
    <section id="sobre" class="py-20">
      <div class="mx-auto max-w-6xl px-6">
        <div class="grid items-center gap-12 lg:grid-cols-2">

          <!-- Foto Sobre Nós -->
          <div class="flex justify-center">
            {#if site.gallery_image_2 || site.photo_url}
              <div class="relative">
                <img src={site.gallery_image_2 ?? site.photo_url} alt={site.display_name ?? ''}
                  class="h-72 w-72 rounded-2xl object-cover shadow-xl"/>
                <div class="absolute -bottom-3 -right-3 h-72 w-72 rounded-2xl -z-10"
                  style="background-color: {primary}20"></div>
              </div>
            {:else}
              <div class="flex h-64 w-64 items-center justify-center rounded-2xl"
                style="background-color: {primary}10">
                <svg class="h-20 w-20 opacity-20" style="color:{primary}" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M12 2a5 5 0 110 10A5 5 0 0112 2zm0 12c5.33 0 8 2.67 8 4v2H4v-2c0-1.33 2.67-4 8-4z"/>
                </svg>
              </div>
            {/if}
          </div>

          <!-- Texto -->
          <div>
            <p class="mb-2 text-sm font-bold uppercase tracking-widest" style="color:{primary}">Sobre Nós</p>
            <h2 class="text-3xl font-bold text-gray-900 sm:text-4xl">
              {site?.display_name ?? tenantInfo?.name ?? 'Nossa escola'}
            </h2>
            <p class="mt-5 text-base leading-relaxed text-gray-500 whitespace-pre-line">{site.bio}</p>

            {#if site?.primary_cta}
              <a
                href={ctaHref(site.primary_cta, site.whatsapp, site.contact_email)}
                target={ctaTarget}
                rel="noopener noreferrer"
                class="mt-7 inline-flex items-center gap-2 rounded-xl px-6 py-3 text-sm font-bold text-white transition hover:opacity-90"
                style="background-color: {primary}"
              >
                {ctaLabel}
                <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
                </svg>
              </a>
            {/if}
          </div>
        </div>
      </div>
    </section>
  {/if}

  <!-- ================================================================== -->
  <!-- Vídeo                                                                -->
  <!-- ================================================================== -->
  {#if site?.video_url}
    <section class="py-16" style="background-color: {primary}08">
      <div class="mx-auto max-w-4xl px-6">
        <div class="overflow-hidden rounded-2xl shadow-xl">
          <div class="relative aspect-video">
            <iframe
              src={site.video_url.replace('watch?v=', 'embed/')}
              title="Vídeo de apresentação"
              class="absolute inset-0 h-full w-full border-0"
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
              allowfullscreen
            ></iframe>
          </div>
        </div>
      </div>
    </section>
  {/if}

  <!-- ================================================================== -->
  <!-- Serviços                                                             -->
  <!-- ================================================================== -->
  {#if services.length > 0}
    <section id="servicos" class="py-20 bg-white">
      <div class="mx-auto max-w-6xl px-6">
        <p class="mb-2 text-center text-sm font-bold uppercase tracking-widest" style="color:{primary}">O que oferecemos</p>
        <h2 class="mb-3 text-center text-3xl font-bold text-gray-900">Nossos Serviços</h2>
        <p class="mb-12 text-center text-gray-500">Escolha o plano ideal para seus objetivos</p>

        <div class="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {#each services as service}
            <div class="group flex flex-col rounded-2xl border border-gray-100 bg-white p-6 shadow-sm transition hover:-translate-y-1 hover:shadow-lg">
              <div class="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-xl text-white"
                style="background-color: {primary}">
                <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253"/>
                </svg>
              </div>
              <h3 class="text-lg font-semibold text-gray-900">{service.title}</h3>
              {#if service.description}
                <p class="mt-2 flex-1 text-sm leading-relaxed text-gray-500">{service.description}</p>
              {/if}
              {#if service.price_display}
                <p class="mt-5 text-2xl font-extrabold" style="color:{primary}">{service.price_display}</p>
              {/if}
              {#if site?.primary_cta}
                <a
                  href={ctaHref(site.primary_cta, site.whatsapp, site.contact_email)}
                  target={ctaTarget}
                  rel="noopener noreferrer"
                  class="mt-5 block rounded-xl py-2.5 text-center text-sm font-bold transition"
                  style="background-color: {primary}12; color:{primary}">
                  Quero começar →
                </a>
              {/if}
            </div>
          {/each}
        </div>
      </div>
    </section>
  {/if}

  <!-- ================================================================== -->
  <!-- Depoimentos                                                          -->
  <!-- ================================================================== -->
  {#if testimonials.length > 0}
    <section id="depoimentos" class="py-20" style="background-color: {primary}06">
      <div class="mx-auto max-w-6xl px-6">
        <p class="mb-2 text-center text-sm font-bold uppercase tracking-widest" style="color:{primary}">Resultados reais</p>
        <h2 class="mb-2 text-center text-3xl font-bold text-gray-900">Depoimentos</h2>
        <div class="mb-10 flex justify-center gap-0.5">
          {#each Array(5) as _}
            <svg class="h-5 w-5 text-yellow-400" fill="currentColor" viewBox="0 0 20 20">
              <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z"/>
            </svg>
          {/each}
        </div>

        <div class="overflow-hidden">
          <div class="carousel-track"
            style="transform: translateX(calc(-{currentSlide} * (100% / {Math.min(totalSlides, 3)})))">
            {#each testimonials as t}
              <div class="carousel-slide px-3">
                <div class="flex h-full flex-col rounded-2xl bg-white p-6 shadow-sm">
                  <div class="mb-1 flex gap-0.5 text-yellow-400">★★★★★</div>
                  <p class="mt-2 flex-1 text-sm leading-relaxed text-gray-600">"{t.text}"</p>
                  {#if t.level_before && t.level_after}
                    <div class="mt-4 flex items-center gap-2">
                      <span class="rounded bg-gray-100 px-2 py-0.5 text-xs font-semibold text-gray-500">{t.level_before.toUpperCase()}</span>
                      <svg class="h-3 w-3 text-gray-400" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
                      </svg>
                      <span class="rounded px-2 py-0.5 text-xs font-bold text-white" style="background-color:{primary}">{t.level_after.toUpperCase()}</span>
                    </div>
                  {/if}
                  <div class="mt-4 flex items-center gap-3 border-t border-gray-50 pt-4">
                    {#if t.photo_url}
                      <img src={t.photo_url} alt={t.student_name} class="h-10 w-10 rounded-full object-cover ring-2 ring-white shadow"/>
                    {:else}
                      <div class="flex h-10 w-10 items-center justify-center rounded-full text-sm font-bold text-white"
                        style="background-color:{primary}">
                        {t.student_name[0].toUpperCase()}
                      </div>
                    {/if}
                    <div>
                      <p class="text-sm font-semibold text-gray-800">{t.student_name}</p>
                      <p class="text-xs text-gray-400">Aluno verificado</p>
                    </div>
                  </div>
                </div>
              </div>
            {/each}
          </div>
        </div>

        {#if totalSlides > 1}
          <div class="mt-8 flex items-center justify-center gap-4">
            <button on:click={prevSlide}
              class="flex h-10 w-10 items-center justify-center rounded-full border border-gray-200 bg-white shadow-sm hover:shadow transition">
              <svg class="h-4 w-4 text-gray-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7"/>
              </svg>
            </button>
            <div class="flex gap-2">
              {#each testimonials as _, i}
                <button on:click={() => { currentSlide = i; }}
                  class="h-2 rounded-full transition-all duration-300"
                  class:w-6={currentSlide === i} class:w-2={currentSlide !== i}
                  style="background-color: {currentSlide === i ? primary : '#D1D5DB'}">
                </button>
              {/each}
            </div>
            <button on:click={nextSlide}
              class="flex h-10 w-10 items-center justify-center rounded-full border border-gray-200 bg-white shadow-sm hover:shadow transition">
              <svg class="h-4 w-4 text-gray-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
              </svg>
            </button>
          </div>
        {/if}
      </div>
    </section>
  {/if}

  <!-- ================================================================== -->
  <!-- Banner CTA — "Vamos conversar"                                       -->
  <!-- ================================================================== -->
  <section class="py-20" style="background-color: {primary};">
    <div class="mx-auto grid max-w-6xl items-center gap-10 px-6 lg:grid-cols-2">
      <div>
        <h2 class="text-3xl font-extrabold leading-snug text-white sm:text-4xl">
          Vamos conversar sobre o seu projeto de crescimento?
        </h2>
        <p class="mt-4 text-base text-white/70">
          Envie uma mensagem ou agende uma consultoria gratuita.
        </p>
        <a href="#contato"
          class="mt-7 inline-flex items-center gap-2 rounded-xl bg-white px-7 py-3.5 text-sm font-bold transition hover:bg-white/90"
          style="color:{primary}">
          Entre em contato
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
          </svg>
        </a>
      </div>

      <!-- Foto Banner CTA -->
      <div class="flex justify-center lg:justify-end">
        {#if site?.gallery_image_3 || site?.photo_url}
          <img src={site.gallery_image_3 ?? site.photo_url} alt="" class="h-64 w-64 rounded-2xl object-cover opacity-80 shadow-xl"/>
        {:else}
          <div class="flex h-64 w-64 items-center justify-center rounded-2xl bg-white/10">
            <svg class="h-24 w-24 text-white/30" fill="currentColor" viewBox="0 0 24 24">
              <path d="M12 2a5 5 0 110 10A5 5 0 0112 2zm0 12c5.33 0 8 2.67 8 4v2H4v-2c0-1.33 2.67-4 8-4z"/>
            </svg>
          </div>
        {/if}
      </div>
    </div>
  </section>

  <!-- ================================================================== -->
  <!-- Formulário de contato                                               -->
  <!-- ================================================================== -->
  <section id="contato" class="py-20 bg-white">
    <div class="mx-auto max-w-6xl px-6">
      <div class="grid gap-12 lg:grid-cols-2">

        <!-- Form -->
        <div>
          <p class="mb-2 text-sm font-bold uppercase tracking-widest" style="color:{primary}">Fale conosco</p>
          <h2 class="mb-8 text-3xl font-bold text-gray-900">Entre em contato</h2>

          {#if contactSuccess}
            <div class="mb-6 flex items-start gap-3 rounded-xl p-5 text-sm text-green-800"
              style="background-color: #f0fdf4; border: 1px solid #bbf7d0">
              <svg class="mt-0.5 h-5 w-5 flex-shrink-0 text-green-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
              </svg>
              <div>
                <p class="font-semibold">Mensagem enviada com sucesso!</p>
                <p class="mt-0.5 text-green-700">Entraremos em contato em breve. Obrigado pelo interesse.</p>
              </div>
            </div>
          {/if}

          {#if contactError}
            <div class="mb-6 rounded-xl p-4 text-sm text-red-700" style="background-color:#fef2f2; border: 1px solid #fecaca">
              {contactError}
            </div>
          {/if}

          <form on:submit={handleContact} class="space-y-4">
            <input
              type="text"
              bind:value={contactForm.name}
              placeholder="Nome Completo"
              required
              class="contact-input"
            />
            <div class="grid gap-4 sm:grid-cols-2">
              <input
                type="email"
                bind:value={contactForm.email}
                placeholder="E-mail"
                required
                class="contact-input"
              />
              <input
                type="tel"
                bind:value={contactForm.phone}
                placeholder="DDD + Telefone"
                class="contact-input"
              />
            </div>
            <textarea
              bind:value={contactForm.message}
              placeholder="Mensagem"
              required
              rows="5"
              class="contact-input resize-none"
            ></textarea>

            <button
              type="submit"
              disabled={contactSending}
              class="flex items-center gap-2 rounded-xl px-8 py-3.5 text-sm font-bold text-white transition hover:opacity-90 disabled:opacity-60"
              style="background-color: {primary}"
            >
              {#if contactSending}
                <span class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
                Enviando...
              {:else}
                Enviar mensagem
              {/if}
            </button>
          </form>
        </div>

        <!-- Coluna direita: logo + contatos + mapa -->
        <div class="flex flex-col gap-8">

          <!-- Logo/marca da escola -->
          <div class="flex items-center gap-4 rounded-2xl p-6 shadow-sm" style="background-color:{primary}08; border: 1px solid {primary}18">
            {#if site?.photo_url}
              <img src={site.photo_url} alt="" class="h-16 w-16 rounded-xl object-cover shadow"/>
            {:else}
              <div class="flex h-16 w-16 items-center justify-center rounded-xl text-white shadow"
                style="background-color:{primary}">
                <svg class="h-8 w-8" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253"/>
                </svg>
              </div>
            {/if}
            <div>
              <p class="font-bold text-gray-900">{site?.display_name ?? tenantInfo?.name ?? 'Escola'}</p>
              <p class="text-sm text-gray-500">Entre em contato e em breve responderemos!</p>
            </div>
          </div>

          <!-- Contatos -->
          <div>
            <h3 class="mb-4 text-lg font-bold text-gray-900">Contatos</h3>
            <div class="space-y-4">
              {#if hasAddress}
                <div class="flex gap-3">
                  <div class="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-lg text-white"
                    style="background-color:{primary}">
                    <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z"/>
                      <path stroke-linecap="round" stroke-linejoin="round" d="M15 11a3 3 0 11-6 0 3 3 0 016 0z"/>
                    </svg>
                  </div>
                  <div>
                    <p class="text-xs font-semibold uppercase tracking-wide text-gray-400">Endereço</p>
                    <p class="text-sm text-gray-700">
                      {#if addressLine1}{addressLine1}<br/>{/if}
                      {#if addressLine2}{addressLine2}{/if}
                      {#if tenantInfo?.address_complement}<br/><span class="text-gray-500">{tenantInfo.address_complement}</span>{/if}
                      {#if tenantInfo?.address_zip}<br/><span class="text-xs text-gray-400">CEP {tenantInfo.address_zip}</span>{/if}
                    </p>
                    {#if mapsHref}
                      <a href={mapsHref} target="_blank" rel="noopener noreferrer"
                        class="mt-1 inline-flex items-center gap-1 text-xs font-medium hover:underline"
                        style="color:{primary}">
                        Ver no Google Maps ↗
                      </a>
                    {/if}
                  </div>
                </div>
              {/if}

              {#if site?.whatsapp}
                <div class="flex gap-3">
                  <div class="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-lg text-white"
                    style="background-color:{primary}">
                    <svg class="h-5 w-5" fill="currentColor" viewBox="0 0 24 24">
                      <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"/>
                    </svg>
                  </div>
                  <div>
                    <p class="text-xs font-semibold uppercase tracking-wide text-gray-400">WhatsApp</p>
                    <a href="https://wa.me/{site.whatsapp.replace(/\D/g, '')}" target="_blank" rel="noopener noreferrer"
                      class="text-sm text-gray-700 hover:underline">{site.whatsapp}</a>
                  </div>
                </div>
              {/if}

              {#if site?.contact_email}
                <div class="flex gap-3">
                  <div class="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-lg text-white"
                    style="background-color:{primary}">
                    <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"/>
                    </svg>
                  </div>
                  <div>
                    <p class="text-xs font-semibold uppercase tracking-wide text-gray-400">E-mail</p>
                    <a href="mailto:{site.contact_email}" class="text-sm text-gray-700 hover:underline">{site.contact_email}</a>
                  </div>
                </div>
              {/if}
            </div>
          </div>

          <!-- Google Maps -->
          {#if mapsEmbedUrl}
            <div class="overflow-hidden rounded-2xl shadow-md" style="height: 260px">
              <iframe src={mapsEmbedUrl} title="Mapa" class="h-full w-full border-0"
                loading="lazy" referrerpolicy="no-referrer-when-downgrade" allowfullscreen></iframe>
            </div>
          {/if}

        </div>
      </div>
    </div>
  </section>

  <!-- ================================================================== -->
  <!-- Área do aluno                                                        -->
  <!-- ================================================================== -->
  <section class="py-14" style="background-color:{primary}06">
    <div class="mx-auto max-w-2xl px-6 text-center">
      <p class="text-sm text-gray-500">Já é aluno?</p>
      <a href="/{subdomain}/portal/login"
        class="mt-2 inline-flex items-center gap-2 rounded-xl border-2 px-6 py-3 text-sm font-semibold transition hover:bg-gray-50"
        style="border-color:{primary}; color:{primary}">
        Acessar Área do Aluno
        <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
        </svg>
      </a>
    </div>
  </section>

  <!-- ================================================================== -->
  <!-- Footer                                                               -->
  <!-- ================================================================== -->
  <footer style="background-color:{primary};" class="py-10 text-white">
    <div class="mx-auto max-w-6xl px-6">
      <div class="flex flex-col items-center justify-between gap-6 sm:flex-row">
        <div>
          <p class="font-bold">{site?.display_name ?? tenantInfo?.name ?? ''}</p>
          {#if tenantInfo?.address_city}
            <p class="mt-0.5 text-sm text-white/50">
              {tenantInfo.address_city}{tenantInfo?.address_state ? ` — ${tenantInfo.address_state}` : ''}
            </p>
          {/if}
        </div>
        <div class="flex items-center gap-5 text-sm text-white/60">
          <a href="#inicio"     class="hover:text-white transition">Home</a>
          {#if site?.bio}
            <a href="#sobre"    class="hover:text-white transition">Sobre</a>
          {/if}
          {#if services.length > 0}
            <a href="#servicos" class="hover:text-white transition">Serviços</a>
          {/if}
          <a href="#contato"    class="hover:text-white transition">Contato</a>
          <a href="/{subdomain}/portal/login" class="hover:text-white transition">Área do aluno</a>
        </div>
      </div>
      <div class="mt-8 border-t pt-6 text-center text-xs text-white/25" style="border-color:rgba(255,255,255,0.1)">
        Powered by Bazarof
      </div>
    </div>
  </footer>

</div>
{/if}
