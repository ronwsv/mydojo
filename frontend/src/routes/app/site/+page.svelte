<script lang="ts">
  import { onMount } from 'svelte';
  import { currentUser } from '$lib/stores/auth';
  import { currentTenant } from '$lib/stores/tenant';
  import {
    getSiteContent, togglePublish,
    listServices, updateService, deleteService,
    listTestimonials, updateTestimonial, deleteTestimonial,
    listContactMessages,
    type SiteContentRead, type ServiceRead, type TestimonialRead, type ContactMessageRead,
  } from '$lib/api/site';
  import SiteContentForm from '$lib/components/site/SiteContentForm.svelte';
  import ServiceModal from '$lib/components/site/ServiceModal.svelte';
  import TestimonialModal from '$lib/components/site/TestimonialModal.svelte';
  import ContactMessages from '$lib/components/site/ContactMessages.svelte';

  type Tab = 'content' | 'services' | 'testimonials' | 'messages';
  let activeTab: Tab = 'content';

  $: isOwner = $currentUser?.role === 'OWNER';
  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  $: publicUrl = $currentTenant?.subdomain && typeof window !== 'undefined'
    ? `${window.location.origin}/${$currentTenant.subdomain}`
    : null;

  // ---------------------------------------------------------------------------
  // State
  // ---------------------------------------------------------------------------

  let content: SiteContentRead | null = null;
  let contentLoading = true;
  let contentError = '';
  let publishLoading = false;
  let publishError = '';

  let services: ServiceRead[] = [];
  let servicesLoading = false;

  let testimonials: TestimonialRead[] = [];
  let testimonialsLoading = false;

  let messages: ContactMessageRead[] = [];
  let messagesLoading = false;
  let messagesError = '';

  $: unreadCount = messages.filter(m => !m.is_read).length;

  // Modals
  let showServiceModal = false;
  let editingService: ServiceRead | null = null;
  let showTestimonialModal = false;
  let editingTestimonial: TestimonialRead | null = null;

  // ---------------------------------------------------------------------------
  // Load
  // ---------------------------------------------------------------------------

  onMount(async () => {
    // Abre a tab correta quando vier de um link externo (ex: dashboard)
    const t = new URLSearchParams(window.location.search).get('tab');
    const role = $currentUser?.role;
    const canSeeMessages = role === 'OWNER' || role === 'ADMIN';
    if (t === 'services' || t === 'testimonials' || t === 'content') activeTab = t;
    if (t === 'messages' && canSeeMessages) activeTab = 'messages';

    await Promise.all([loadContent(), loadServices(), loadTestimonials(), loadMessages()]);
  });

  async function loadContent() {
    contentLoading = true;
    contentError = '';
    try {
      content = await getSiteContent();
    } catch (e: any) {
      contentError = e?.message ?? 'Erro ao carregar conteúdo.';
    } finally {
      contentLoading = false;
    }
  }

  async function loadServices() {
    servicesLoading = true;
    try { services = await listServices(); } catch { /* não crítico */ }
    finally { servicesLoading = false; }
  }

  async function loadTestimonials() {
    testimonialsLoading = true;
    try { testimonials = await listTestimonials(); } catch { /* não crítico */ }
    finally { testimonialsLoading = false; }
  }

  async function loadMessages() {
    messagesLoading = true;
    messagesError = '';
    try {
      messages = await listContactMessages();
    } catch (e: any) {
      messagesError = e?.message ?? 'Erro ao carregar mensagens.';
    } finally {
      messagesLoading = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Publish
  // ---------------------------------------------------------------------------

  async function handleTogglePublish() {
    publishLoading = true;
    publishError = '';
    try {
      content = await togglePublish();
    } catch (e: any) {
      publishError = e?.message ?? 'Erro ao alterar publicação.';
    } finally {
      publishLoading = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Service handlers
  // ---------------------------------------------------------------------------

  function openCreateService() { editingService = null; showServiceModal = true; }
  function openEditService(s: ServiceRead) { editingService = s; showServiceModal = true; }

  function handleServiceSaved(e: CustomEvent<ServiceRead>) {
    const saved = e.detail;
    if (editingService) {
      services = services.map(s => s.id === saved.id ? saved : s);
    } else {
      services = [...services, saved];
    }
    showServiceModal = false;
  }

  async function handleDeleteService(id: number) {
    if (!confirm('Remover este serviço?')) return;
    try {
      await deleteService(id);
      services = services.filter(s => s.id !== id);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao remover.');
    }
  }

  async function toggleServiceActive(s: ServiceRead) {
    try {
      const updated = await updateService(s.id, { is_active: !s.is_active });
      services = services.map(x => x.id === updated.id ? updated : x);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao alterar.');
    }
  }

  // ---------------------------------------------------------------------------
  // Testimonial handlers
  // ---------------------------------------------------------------------------

  function openCreateTestimonial() { editingTestimonial = null; showTestimonialModal = true; }
  function openEditTestimonial(t: TestimonialRead) { editingTestimonial = t; showTestimonialModal = true; }

  function handleTestimonialSaved(e: CustomEvent<TestimonialRead>) {
    const saved = e.detail;
    if (editingTestimonial) {
      testimonials = testimonials.map(t => t.id === saved.id ? saved : t);
    } else {
      testimonials = [...testimonials, saved];
    }
    showTestimonialModal = false;
  }

  function handleTestimonialsImported(e: CustomEvent<TestimonialRead[]>) {
    testimonials = [...testimonials, ...e.detail];
    showTestimonialModal = false;
  }

  async function handleDeleteTestimonial(id: number) {
    if (!confirm('Remover este depoimento?')) return;
    try {
      await deleteTestimonial(id);
      testimonials = testimonials.filter(t => t.id !== id);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao remover.');
    }
  }

  function handleContentSaved(e: CustomEvent<SiteContentRead>) {
    content = e.detail;
  }

  async function toggleTestimonialActive(t: TestimonialRead) {
    try {
      const updated = await updateTestimonial(t.id, { is_active: !t.is_active });
      testimonials = testimonials.map(x => x.id === updated.id ? updated : x);
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao alterar.');
    }
  }
</script>

<svelte:head><title>Site Vitrine — Bazarof</title></svelte:head>

<div class="mx-auto max-w-3xl">

  <!-- Cabeçalho — flex-wrap + min-w-0 no bloco de título permite que em
       viewports estreitos o cluster de botões caia pra linha de baixo e o
       título trunque ao invés de empurrar conteúdo pra fora da tela. -->
  <div class="mb-6 flex flex-wrap items-center justify-between gap-3">
    <div class="min-w-0 flex-1">
      <h1 class="truncate text-lg font-bold text-gray-900">Site Vitrine</h1>
      <p class="truncate text-sm text-gray-500">Personalize sua página pública de captação</p>
    </div>

    {#if content}
      <div class="flex items-center gap-2">
        {#if publicUrl}
          <a href={publicUrl} target="_blank" rel="noopener noreferrer"
            class="flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition
                   {content.is_published
                     ? 'border-gray-200 text-gray-600 hover:bg-gray-50'
                     : 'border-amber-200 bg-amber-50 text-amber-700 hover:bg-amber-100'}">
            <svg class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"/>
            </svg>
            {content.is_published ? 'Ver site' : 'Pré-visualizar'}
          </a>
        {/if}

        {#if isOwner}
          <button
            on:click={handleTogglePublish}
            disabled={publishLoading}
            class="flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition disabled:opacity-60
                   {content.is_published
                     ? 'bg-amber-100 text-amber-700 hover:bg-amber-200'
                     : 'bg-green-600 text-white hover:bg-green-700'}"
          >
            {#if publishLoading}
              <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"></span>
            {/if}
            {content.is_published ? 'Despublicar' : 'Publicar site'}
          </button>
        {/if}
      </div>
    {/if}
  </div>

  {#if publishError}
    <div class="mb-4 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{publishError}</div>
  {/if}

  {#if content && !contentLoading}
    <div class="mb-5 flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm
                {content.is_published ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-500'}">
      <span class="inline-block h-2 w-2 rounded-full {content.is_published ? 'bg-green-500' : 'bg-gray-400'}"></span>
      {content.is_published ? 'Site publicado e visível ao público' : 'Site em rascunho — não visível ao público'}
    </div>
  {/if}

  <!-- Tabs — overflow-x-auto + shrink-0 nas tabs garante que em viewports
       estreitos o conteúdo rola dentro da barra ao invés de ser cortado. -->
  <div class="mb-6 flex overflow-x-auto border-b border-gray-200">
    <button on:click={() => activeTab = 'content'}
      class="mr-1 shrink-0 whitespace-nowrap px-4 py-2.5 text-sm font-medium transition border-b-2
             {activeTab === 'content' ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-800'}"
    >Conteúdo</button>

    <button on:click={() => activeTab = 'services'}
      class="mr-1 shrink-0 whitespace-nowrap px-4 py-2.5 text-sm font-medium transition border-b-2
             {activeTab === 'services' ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-800'}"
    >Serviços <span class="ml-1 rounded-full bg-gray-100 px-1.5 text-xs">{services.length}</span></button>

    <button on:click={() => activeTab = 'testimonials'}
      class="mr-1 shrink-0 whitespace-nowrap px-4 py-2.5 text-sm font-medium transition border-b-2
             {activeTab === 'testimonials' ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-800'}"
    >Depoimentos <span class="ml-1 rounded-full bg-gray-100 px-1.5 text-xs">{testimonials.length}</span></button>

    {#if isOwnerOrAdmin}
      <button on:click={() => activeTab = 'messages'}
        class="shrink-0 whitespace-nowrap px-4 py-2.5 text-sm font-medium transition border-b-2
               {activeTab === 'messages' ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-800'}"
      >
        Mensagens
        {#if unreadCount > 0}
          <span class="ml-1 rounded-full bg-red-500 px-1.5 text-xs text-white">{unreadCount}</span>
        {:else}
          <span class="ml-1 rounded-full bg-gray-100 px-1.5 text-xs">{messages.length}</span>
        {/if}
      </button>
    {/if}
  </div>

  <!-- ========== Conteúdo ========== -->
  {#if activeTab === 'content'}
    {#if contentLoading}
      <div class="flex items-center justify-center py-16">
        <div class="h-7 w-7 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div>
      </div>
    {:else if contentError}
      <div class="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-600">{contentError}</div>
    {:else if content}
      <SiteContentForm
        {content}
        {isOwnerOrAdmin}
        on:saved={handleContentSaved}
      />
    {/if}

  <!-- ========== Serviços ========== -->
  {:else if activeTab === 'services'}
    <div class="space-y-3">
      {#if isOwnerOrAdmin}
        <div class="flex justify-end">
          <button on:click={openCreateService}
            class="flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 transition"
          >
            <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
            </svg>
            Novo serviço
          </button>
        </div>
      {/if}

      {#if servicesLoading}
        <div class="flex justify-center py-10">
          <div class="h-6 w-6 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div>
        </div>
      {:else if services.length === 0}
        <div class="rounded-2xl bg-white px-6 py-10 text-center shadow-sm">
          <p class="text-sm text-gray-400">Nenhum serviço cadastrado. Adicione os pacotes e modalidades que você oferece.</p>
        </div>
      {:else}
        {#each services as service (service.id)}
          <div class="flex items-start justify-between rounded-2xl bg-white px-5 py-4 shadow-sm">
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-2">
                <p class="text-sm font-semibold text-gray-800">{service.title}</p>
                {#if !service.is_active}
                  <span class="rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-400">Inativo</span>
                {/if}
              </div>
              {#if service.description}
                <p class="mt-0.5 text-xs text-gray-500">{service.description}</p>
              {/if}
              {#if service.price_display}
                <p class="mt-1 text-xs font-semibold text-blue-600">{service.price_display}</p>
              {/if}
            </div>
            {#if isOwnerOrAdmin}
              <div class="ml-4 flex flex-shrink-0 items-center gap-2">
                <button on:click={() => toggleServiceActive(service)}
                  class="rounded p-1 text-xs text-gray-400 hover:text-gray-700 transition"
                  title={service.is_active ? 'Desativar' : 'Ativar'}>
                  {#if service.is_active}
                    <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/>
                    </svg>
                  {:else}
                    <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21"/>
                    </svg>
                  {/if}
                </button>
                <button on:click={() => openEditService(service)}
                  class="rounded p-1 text-gray-400 hover:text-gray-700 transition">
                  <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"/>
                  </svg>
                </button>
                <button on:click={() => handleDeleteService(service.id)}
                  class="rounded p-1 text-gray-400 hover:text-red-600 transition">
                  <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/>
                  </svg>
                </button>
              </div>
            {/if}
          </div>
        {/each}
      {/if}
    </div>

  <!-- ========== Depoimentos ========== -->
  {:else if activeTab === 'testimonials'}
    <div class="space-y-3">
      {#if isOwnerOrAdmin}
        <div class="flex items-center justify-end gap-2">
          <button on:click={openCreateTestimonial}
            class="flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 transition"
          >
            <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
            </svg>
            Novo depoimento
          </button>
        </div>
<!-- Mensagem sobre configurar Google Place ID na aba Conteúdo foi removida
             junto com o input do Place ID em SiteContentForm. O TestimonialModal
             continua exibindo o botão "Importar do Google" para tenants que
             têm google_place_id salvo no banco; quem não tem, simplesmente não
             vê o botão (graceful). -->
      {/if}

      {#if testimonialsLoading}
        <div class="flex justify-center py-10">
          <div class="h-6 w-6 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div>
        </div>
      {:else if testimonials.length === 0}
        <div class="rounded-2xl bg-white px-6 py-10 text-center shadow-sm">
          <p class="text-sm text-gray-400">Nenhum depoimento cadastrado. Adicione testemunhos de alunos para sua página.</p>
        </div>
      {:else}
        {#each testimonials as t (t.id)}
          <div class="flex items-start justify-between rounded-2xl bg-white px-5 py-4 shadow-sm">
            <div class="flex min-w-0 flex-1 gap-3">
              {#if t.photo_url}
                <img src={t.photo_url} alt={t.student_name} class="h-10 w-10 flex-shrink-0 rounded-full object-cover"/>
              {:else}
                <div class="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-full bg-blue-100 text-sm font-semibold text-blue-700">
                  {t.student_name[0].toUpperCase()}
                </div>
              {/if}
              <div class="min-w-0">
                <div class="flex items-center gap-2">
                  <p class="text-sm font-semibold text-gray-800">{t.student_name}</p>
                  {#if t.level_before && t.level_after}
                    <span class="rounded-full bg-blue-50 px-2 py-0.5 text-xs font-medium text-blue-600">
                      {t.level_before.toUpperCase()} → {t.level_after.toUpperCase()}
                    </span>
                  {/if}
                  {#if !t.is_active}
                    <span class="rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-400">Inativo</span>
                  {/if}
                </div>
                <p class="mt-0.5 text-xs text-gray-500 line-clamp-2">{t.text}</p>
              </div>
            </div>
            {#if isOwnerOrAdmin}
              <div class="ml-4 flex flex-shrink-0 items-center gap-2">
                <button on:click={() => toggleTestimonialActive(t)}
                  class="rounded p-1 text-xs text-gray-400 hover:text-gray-700 transition"
                  title={t.is_active ? 'Desativar' : 'Ativar'}>
                  {#if t.is_active}
                    <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/>
                    </svg>
                  {:else}
                    <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21"/>
                    </svg>
                  {/if}
                </button>
                <button on:click={() => openEditTestimonial(t)}
                  class="rounded p-1 text-gray-400 hover:text-gray-700 transition">
                  <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"/>
                  </svg>
                </button>
                <button on:click={() => handleDeleteTestimonial(t.id)}
                  class="rounded p-1 text-gray-400 hover:text-red-600 transition">
                  <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/>
                  </svg>
                </button>
              </div>
            {/if}
          </div>
        {/each}
      {/if}
    </div>

  <!-- ========== Mensagens ========== -->
  {:else if activeTab === 'messages'}
    {#if messagesLoading}
      <div class="flex justify-center py-10">
        <div class="h-6 w-6 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div>
      </div>
    {:else if messagesError}
      <div class="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-600">{messagesError}</div>
    {:else if messages.length === 0}
      <div class="rounded-2xl bg-white px-6 py-10 text-center shadow-sm">
        <svg class="mx-auto mb-3 h-10 w-10 text-gray-300" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M21.75 6.75v10.5a2.25 2.25 0 01-2.25 2.25h-15a2.25 2.25 0 01-2.25-2.25V6.75m19.5 0A2.25 2.25 0 0019.5 4.5h-15a2.25 2.25 0 00-2.25 2.25m19.5 0v.243a2.25 2.25 0 01-1.07 1.916l-7.5 4.615a2.25 2.25 0 01-2.36 0L3.32 8.91a2.25 2.25 0 01-1.07-1.916V6.75"/>
        </svg>
        <p class="text-sm text-gray-400">Nenhuma mensagem recebida ainda.</p>
        <p class="mt-1 text-xs text-gray-400">As mensagens do formulário de contato do seu site aparecerão aqui.</p>
      </div>
    {:else}
      <ContactMessages {messages} on:updated={(e) => { messages = e.detail; }} />
    {/if}
  {/if}

</div>

{#if showServiceModal}
  <ServiceModal
    editingService={editingService}
    on:saved={handleServiceSaved}
    on:close={() => showServiceModal = false}
  />
{/if}

{#if showTestimonialModal}
  <TestimonialModal
    editingTestimonial={editingTestimonial}
    googlePlaceId={content?.google_place_id ?? null}
    on:saved={handleTestimonialSaved}
    on:imported={handleTestimonialsImported}
    on:close={() => showTestimonialModal = false}
  />
{/if}
