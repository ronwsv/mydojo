<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import {
    updateSiteContent, uploadImage,
    type SiteContentRead, type CtaType,
  } from '$lib/api/site';

  export let content: SiteContentRead;
  export let isOwnerOrAdmin: boolean;

  const dispatch = createEventDispatcher<{
    saved: SiteContentRead;
  }>();

  let form = {
    display_name: content.display_name ?? '',
    title: content.title ?? '',
    bio: content.bio ?? '',
    photo_url: content.photo_url ?? '',
    video_url: content.video_url ?? '',
    gallery_image_1: content.gallery_image_1 ?? '',
    gallery_image_2: content.gallery_image_2 ?? '',
    gallery_image_3: content.gallery_image_3 ?? '',
    whatsapp: content.whatsapp ?? '',
    contact_email: content.contact_email ?? '',
    instagram_url: content.instagram_url ?? '',
    linkedin_url: content.linkedin_url ?? '',
    facebook_url: content.facebook_url ?? '',
    primary_cta: content.primary_cta as CtaType,
    primary_color: content.primary_color,
    meta_title: content.meta_title ?? '',
    meta_description: content.meta_description ?? '',
    google_place_id: content.google_place_id ?? '',
    google_maps_embed_url: content.google_maps_embed_url ?? '',
  };

  let saving = false;
  let error = '';
  let success = false;

  let photoUploading = false;
  let gallery1Uploading = false;
  let gallery2Uploading = false;
  let gallery3Uploading = false;

  async function handleSave() {
    saving = true;
    error = '';
    success = false;
    try {
      const updated = await updateSiteContent({
        display_name:          form.display_name          || undefined,
        title:                 form.title                 || undefined,
        bio:                   form.bio                   || undefined,
        photo_url:             form.photo_url             || undefined,
        video_url:             form.video_url             || undefined,
        gallery_image_1:       form.gallery_image_1       || null,
        gallery_image_2:       form.gallery_image_2       || null,
        gallery_image_3:       form.gallery_image_3       || null,
        whatsapp:              form.whatsapp              || undefined,
        contact_email:         form.contact_email         || undefined,
        instagram_url:         form.instagram_url         || undefined,
        linkedin_url:          form.linkedin_url          || undefined,
        facebook_url:          form.facebook_url          || undefined,
        primary_cta:           form.primary_cta,
        primary_color:         form.primary_color,
        meta_title:            form.meta_title            || undefined,
        meta_description:      form.meta_description      || undefined,
        google_place_id:       form.google_place_id       || null,
        google_maps_embed_url: form.google_maps_embed_url || null,
      });
      success = true;
      setTimeout(() => { success = false; }, 3000);
      dispatch('saved', updated);
    } catch (e: any) {
      error = e?.message ?? 'Erro ao salvar.';
    } finally {
      saving = false;
    }
  }

  async function handlePhotoUpload(e: Event) {
    const file = (e.target as HTMLInputElement).files?.[0];
    if (!file) return;
    photoUploading = true;
    error = '';
    try {
      const { url } = await uploadImage(file);
      form.photo_url = url;
    } catch (err: any) {
      error = err?.message ?? 'Erro ao fazer upload.';
    } finally {
      photoUploading = false;
      (e.target as HTMLInputElement).value = '';
    }
  }

  async function handleGalleryUpload(e: Event, slot: 1 | 2 | 3) {
    const file = (e.target as HTMLInputElement).files?.[0];
    if (!file) return;
    if (slot === 1) gallery1Uploading = true;
    else if (slot === 2) gallery2Uploading = true;
    else gallery3Uploading = true;
    error = '';
    try {
      const { url } = await uploadImage(file);
      if (slot === 1) form.gallery_image_1 = url;
      else if (slot === 2) form.gallery_image_2 = url;
      else form.gallery_image_3 = url;
    } catch (err: any) {
      error = err?.message ?? 'Erro ao fazer upload.';
    } finally {
      if (slot === 1) gallery1Uploading = false;
      else if (slot === 2) gallery2Uploading = false;
      else gallery3Uploading = false;
      (e.target as HTMLInputElement).value = '';
    }
  }
</script>

<div class="rounded-2xl bg-white p-6 shadow-sm">
  {#if error}
    <div class="mb-4 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{error}</div>
  {/if}
  {#if success}
    <div class="mb-4 rounded-lg bg-green-50 px-3 py-2.5 text-sm text-green-700 ring-1 ring-green-200">Conteúdo salvo com sucesso.</div>
  {/if}

  <form on:submit|preventDefault={handleSave} class="space-y-5">

    <!-- Identidade -->
    <div>
      <h3 class="mb-3 text-xs font-semibold uppercase tracking-wide text-gray-400">Identidade</h3>
      <div class="space-y-3">
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Nome exibido no site</label>
          <input type="text" bind:value={form.display_name} placeholder="Ex: Prof. João Silva"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Título / Slogan</label>
          <input type="text" bind:value={form.title} placeholder="Ex: Inglês fluente em 12 meses"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Bio / Apresentação</label>
          <textarea bind:value={form.bio} rows="4" placeholder="Fale sobre você e sua metodologia..."
            class="w-full resize-none rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"></textarea>
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label for="content-photo" class="mb-1 block text-xs font-semibold text-gray-600">Foto de perfil (logo/avatar)</label>
            <div class="flex items-center gap-2">
              {#if form.photo_url}
                <img src={form.photo_url} alt="Preview" class="h-9 w-9 shrink-0 rounded-full object-cover border border-gray-200"/>
              {:else}
                <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gray-100 border border-gray-200">
                  <svg class="h-4 w-4 text-gray-400" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/>
                  </svg>
                </span>
              {/if}
              <input id="content-photo" type="text" bind:value={form.photo_url} placeholder="https://..."
                class="min-w-0 flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
              <label class="shrink-0 cursor-pointer rounded-lg border border-gray-200 bg-gray-50 px-2.5 py-2 text-xs font-medium text-gray-600 hover:bg-gray-100 transition {photoUploading ? 'pointer-events-none opacity-60' : ''}">
                {#if photoUploading}
                  <span class="inline-block h-3 w-3 animate-spin rounded-full border-2 border-gray-400 border-t-transparent"></span>
                {:else}
                  Upload
                {/if}
                <input type="file" accept="image/png,image/jpeg,image/webp" class="hidden" on:change={handlePhotoUpload}/>
              </label>
            </div>
            <p class="mt-1 text-xs text-gray-400">PNG, JPG ou WebP · máx. 5 MB · quadrada, mín. 400×400 px</p>
          </div>
          <div>
            <label for="content-video" class="mb-1 block text-xs font-semibold text-gray-600">Vídeo (URL)</label>
            <input id="content-video" type="url" bind:value={form.video_url} placeholder="https://youtube.com/..."
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
        </div>

        <!-- Galeria de imagens -->
        <div>
          <label class="mb-0.5 block text-xs font-semibold text-gray-600">
            Galeria de imagens
            <span class="ml-1 font-normal text-gray-400">— cada seção do site pode ter uma imagem diferente</span>
          </label>
          <p class="mb-2 text-xs text-gray-400">PNG, JPG ou WebP · máx. 5 MB · paisagem, mín. 800×600 px</p>
          <div class="space-y-2">

            {#each ([
              { key: 'gallery_image_1', label: 'Hero (seção principal)', uploading: gallery1Uploading, slot: 1 },
              { key: 'gallery_image_2', label: 'Sobre Nós', uploading: gallery2Uploading, slot: 2 },
              { key: 'gallery_image_3', label: 'Banner CTA', uploading: gallery3Uploading, slot: 3 },
            ]) as g}
              <!-- Mobile: thumbnail + label numa linha; input + ações na linha de baixo.
                   Desktop (sm+): tudo inline como antes (com w-44 fixo no label). -->
              <div class="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-2">
                <div class="flex items-center gap-2">
                  {#if form[g.key]}
                    <img src={form[g.key]} alt="" class="h-9 w-14 shrink-0 rounded-lg object-cover border border-gray-200"/>
                  {:else}
                    <span class="flex h-9 w-14 shrink-0 items-center justify-center rounded-lg bg-gray-100 border border-gray-200">
                      <svg class="h-4 w-4 text-gray-400" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z"/>
                      </svg>
                    </span>
                  {/if}
                  <span class="text-xs font-medium text-gray-700 sm:w-44 sm:font-normal sm:text-gray-500">{g.label}</span>
                </div>
                <div class="flex min-w-0 flex-1 items-center gap-2">
                  <input type="text" bind:value={form[g.key]} placeholder="https://... ou use Upload"
                    class="min-w-0 flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
                  <label class="shrink-0 cursor-pointer rounded-lg border border-gray-200 bg-gray-50 px-2.5 py-2 text-xs font-medium text-gray-600 hover:bg-gray-100 transition {g.uploading ? 'pointer-events-none opacity-60' : ''}">
                    {#if g.uploading}<span class="inline-block h-3 w-3 animate-spin rounded-full border-2 border-gray-400 border-t-transparent"></span>{:else}Upload{/if}
                    <input type="file" accept="image/png,image/jpeg,image/webp" class="hidden" on:change={(e) => handleGalleryUpload(e, g.slot)}/>
                  </label>
                  {#if form[g.key]}
                    <button type="button" on:click={() => { form[g.key] = ''; }} class="shrink-0 text-gray-400 hover:text-red-500 transition" title="Remover">
                      <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/></svg>
                    </button>
                  {/if}
                </div>
              </div>
            {/each}

          </div>
        </div>
      </div>
    </div>

    <!-- Contato e CTA -->
    <div>
      <h3 class="mb-3 text-xs font-semibold uppercase tracking-wide text-gray-400">Contato e CTA</h3>
      <div class="space-y-3">
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-600">WhatsApp</label>
            <input type="text" bind:value={form.whatsapp} placeholder="5511999999999"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-600">E-mail de contato</label>
            <input type="email" bind:value={form.contact_email}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-600">Instagram (URL)</label>
            <input type="url" bind:value={form.instagram_url} placeholder="https://instagram.com/..."
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-600">LinkedIn (URL)</label>
            <input type="url" bind:value={form.linkedin_url} placeholder="https://linkedin.com/in/..."
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-600">Facebook (URL)</label>
            <input type="url" bind:value={form.facebook_url} placeholder="https://facebook.com/..."
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-600">Botão principal (CTA)</label>
            <select bind:value={form.primary_cta}
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none">
              <option value="whatsapp">WhatsApp</option>
              <option value="email">E-mail</option>
              <option value="form">Formulário</option>
            </select>
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-600">Cor primária</label>
            <div class="flex items-center gap-2">
              <input type="color" bind:value={form.primary_color}
                class="h-9 w-12 cursor-pointer rounded-lg border border-gray-200 bg-white p-0.5"/>
              <input type="text" bind:value={form.primary_color} placeholder="#4F46E5" maxlength="7"
                class="flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- SEO -->
    <div>
      <h3 class="mb-3 text-xs font-semibold uppercase tracking-wide text-gray-400">SEO</h3>
      <div class="space-y-3">
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Meta título</label>
          <input type="text" bind:value={form.meta_title} placeholder="Ex: Aulas de Inglês — Prof. João Silva"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Meta descrição</label>
          <textarea bind:value={form.meta_description} rows="2" maxlength="160"
            placeholder="Descrição curta para buscadores (máx. 160 caracteres)"
            class="w-full resize-none rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"></textarea>
        </div>
      </div>
    </div>

    <!-- Mapa do negócio (Google Maps embed).
         NOTA: o campo "Google Place ID" (importação de avaliações) foi
         temporariamente removido da UI. O dado continua no banco para tenants
         que já configuraram. Reativar editando aqui + a mensagem em
         /app/site/+page.svelte na aba Depoimentos. -->
    <div>
      <h3 class="mb-3 text-xs font-semibold uppercase tracking-wide text-gray-400">Localização no site</h3>
      <div>
        <label for="google-maps-embed" class="mb-1 block text-xs font-semibold text-gray-600">
          URL embed do Google Maps
          <span class="ml-1 font-normal text-gray-400">(opcional — Google Maps → Compartilhar → Incorporar)</span>
        </label>
        <input id="google-maps-embed" type="url" bind:value={form.google_maps_embed_url}
          placeholder="https://www.google.com/maps/embed?pb=..."
          class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        <p class="mt-1 text-xs text-gray-400">
          Se não preenchido, o mapa será gerado automaticamente pelo endereço cadastrado em Dados Empresa.
        </p>
      </div>
    </div>

    <div class="flex justify-end pt-2">
      <button type="submit" disabled={saving || !isOwnerOrAdmin}
        class="flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
        {#if saving}
          <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
        {/if}
        Salvar conteúdo
      </button>
    </div>
  </form>
</div>
