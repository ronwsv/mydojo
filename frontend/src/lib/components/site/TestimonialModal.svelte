<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import {
    createTestimonial, updateTestimonial, getGoogleReviews, uploadImage,
    type TestimonialRead, type GoogleReview,
  } from '$lib/api/site';

  export let editingTestimonial: TestimonialRead | null = null;
  export let googlePlaceId: string | null = null;

  const dispatch = createEventDispatcher<{
    saved: TestimonialRead;
    imported: TestimonialRead[];
    close: void;
  }>();

  let form = {
    student_name: editingTestimonial?.student_name ?? '',
    text:         editingTestimonial?.text         ?? '',
    level_before: editingTestimonial?.level_before ?? '',
    level_after:  editingTestimonial?.level_after  ?? '',
    photo_url:    editingTestimonial?.photo_url    ?? '',
  };
  let saving = false;
  let error = '';
  let photoUploading = false;

  let showGoogleImport = false;
  let googleReviews: GoogleReview[] = [];
  let googleImportLoading = false;
  let googleImportError = '';
  let selectedReviews: Set<number> = new Set();
  let importSaving = false;

  async function handleSave() {
    if (!form.student_name.trim() || !form.text.trim()) {
      error = 'Nome e depoimento são obrigatórios.';
      return;
    }
    saving = true;
    error = '';
    try {
      let result: TestimonialRead;
      if (editingTestimonial) {
        result = await updateTestimonial(editingTestimonial.id, {
          student_name: form.student_name.trim(),
          text:         form.text.trim(),
          level_before: form.level_before || undefined,
          level_after:  form.level_after  || undefined,
          photo_url:    form.photo_url    || undefined,
        });
      } else {
        result = await createTestimonial({
          student_name: form.student_name.trim(),
          text:         form.text.trim(),
          level_before: form.level_before || undefined,
          level_after:  form.level_after  || undefined,
          photo_url:    form.photo_url    || undefined,
        });
      }
      dispatch('saved', result);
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

  async function openGoogleImport() {
    showGoogleImport = true;
    googleReviews = [];
    googleImportError = '';
    selectedReviews = new Set();
    googleImportLoading = true;
    try {
      googleReviews = await getGoogleReviews();
      if (googleReviews.length === 0) {
        googleImportError = 'Nenhuma avaliação com texto encontrada no Google.';
      }
    } catch (e: any) {
      googleImportError = e?.message ?? 'Erro ao buscar avaliações.';
    } finally {
      googleImportLoading = false;
    }
  }

  function toggleReview(i: number) {
    const s = new Set(selectedReviews);
    if (s.has(i)) s.delete(i); else s.add(i);
    selectedReviews = s;
  }

  async function handleImport() {
    if (selectedReviews.size === 0) return;
    importSaving = true;
    googleImportError = '';
    try {
      const imported: TestimonialRead[] = [];
      for (const i of selectedReviews) {
        const r = googleReviews[i];
        const created = await createTestimonial({
          student_name: r.author_name,
          text: r.text,
          photo_url: r.profile_photo_url ?? undefined,
        });
        imported.push(created);
      }
      dispatch('imported', imported);
    } catch (e: any) {
      googleImportError = e?.message ?? 'Erro ao importar avaliações.';
    } finally {
      importSaving = false;
    }
  }
</script>

{#if showGoogleImport}
  <!-- Google Import Modal. Mobile (<sm): full-screen.
       Desktop (sm+): flutuante centralizado (max-w-lg). -->
  <div class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4">
    <div class="flex h-[100dvh] w-full flex-col overflow-hidden bg-white shadow-2xl
                sm:h-auto sm:max-h-[90dvh] sm:max-w-lg sm:rounded-2xl">
      <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 px-6 py-4">
        <div class="flex items-center gap-2">
          <svg class="h-5 w-5" viewBox="0 0 24 24" fill="none">
            <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/>
            <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
            <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.84z" fill="#FBBC05"/>
            <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/>
          </svg>
          <h2 class="font-semibold text-gray-900">Importar avaliações do Google</h2>
        </div>
        <button on:click={() => { showGoogleImport = false; }} class="text-gray-400 hover:text-gray-600 transition">
          <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
          </svg>
        </button>
      </div>

      <div class="flex-1 overflow-y-auto p-6">
        {#if googleImportLoading}
          <div class="flex flex-col items-center justify-center py-10 gap-3">
            <div class="h-8 w-8 animate-spin rounded-full border-4 border-blue-600 border-t-transparent"></div>
            <p class="text-sm text-gray-500">Buscando avaliações no Google...</p>
          </div>
        {:else if googleImportError && googleReviews.length === 0}
          <div class="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-600">{googleImportError}</div>
        {:else}
          <p class="mb-4 text-sm text-gray-500">Selecione as avaliações que deseja importar como depoimentos:</p>
          <div class="space-y-3">
            {#each googleReviews as review, i}
              <label class="flex cursor-pointer items-start gap-3 rounded-xl border p-4 transition
                {selectedReviews.has(i) ? 'border-blue-500 bg-blue-50' : 'border-gray-200 hover:border-gray-300'}">
                <input type="checkbox" checked={selectedReviews.has(i)} on:change={() => toggleReview(i)}
                  class="mt-0.5 h-4 w-4 accent-blue-600 flex-shrink-0"/>
                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-2">
                    {#if review.profile_photo_url}
                      <img src={review.profile_photo_url} alt={review.author_name} class="h-7 w-7 rounded-full object-cover flex-shrink-0"/>
                    {:else}
                      <div class="flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-full bg-blue-100 text-xs font-bold text-blue-700">
                        {review.author_name[0]?.toUpperCase() ?? '?'}
                      </div>
                    {/if}
                    <div>
                      <p class="text-sm font-semibold text-gray-800">{review.author_name}</p>
                      <div class="flex items-center gap-1">
                        <span class="text-yellow-400 text-xs">{'★'.repeat(review.rating)}</span>
                        <span class="text-xs text-gray-400">{review.relative_time}</span>
                      </div>
                    </div>
                  </div>
                  <p class="mt-2 text-xs leading-relaxed text-gray-600 line-clamp-3">{review.text}</p>
                </div>
              </label>
            {/each}
          </div>
        {/if}
      </div>

      {#if !googleImportLoading && googleReviews.length > 0}
        <div class="border-t border-gray-100 p-4 flex items-center justify-between flex-shrink-0">
          <p class="text-xs text-gray-500">{selectedReviews.size} selecionada(s)</p>
          {#if googleImportError}
            <p class="text-xs text-red-500 mr-2">{googleImportError}</p>
          {/if}
          <div class="flex gap-2">
            <button type="button" on:click={() => { showGoogleImport = false; }}
              class="rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Cancelar</button>
            <button type="button" disabled={selectedReviews.size === 0 || importSaving} on:click={handleImport}
              class="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
              {#if importSaving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
              Importar selecionadas
            </button>
          </div>
        </div>
      {/if}
    </div>
  </div>
{:else}
  <!-- Testimonial Form Modal. Mobile (<sm): full-screen.
       Desktop (sm+): flutuante centralizado. -->
  <div class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4">
    <form on:submit|preventDefault={handleSave}
      class="flex h-[100dvh] w-full flex-col overflow-hidden bg-white shadow-2xl
             sm:h-auto sm:max-h-[90dvh] sm:max-w-md sm:rounded-2xl">
      <div class="flex flex-shrink-0 items-center justify-between border-b border-gray-100 px-6 py-4">
        <div class="flex items-center gap-3">
          <h2 class="font-semibold text-gray-900">{editingTestimonial ? 'Editar depoimento' : 'Novo depoimento'}</h2>
          {#if !editingTestimonial && googlePlaceId}
            <button type="button" on:click={openGoogleImport}
              class="flex items-center gap-1.5 rounded-lg border border-gray-200 px-3 py-1 text-xs font-medium text-gray-600 hover:bg-gray-50 transition">
              <svg class="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none">
                <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/>
                <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
                <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.84z" fill="#FBBC05"/>
                <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/>
              </svg>
              Importar do Google
            </button>
          {/if}
        </div>
        <button type="button" on:click={() => dispatch('close')} class="text-gray-400 hover:text-gray-600 transition">
          <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
          </svg>
        </button>
      </div>
      <!-- Body (scrollável) -->
      <div class="flex-1 space-y-4 overflow-y-auto p-6">
        {#if error}
          <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{error}</div>
        {/if}
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Nome do aluno *</label>
          <input type="text" bind:value={form.student_name} required
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Depoimento *</label>
          <textarea bind:value={form.text} rows="3" required
            class="w-full resize-none rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"></textarea>
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-600">Nível antes (CEFR)</label>
            <input type="text" bind:value={form.level_before} placeholder="A2"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-gray-600">Nível depois (CEFR)</label>
            <input type="text" bind:value={form.level_after} placeholder="B2"
              class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
          </div>
        </div>
        <div>
          <label for="test-photo" class="mb-1 block text-xs font-semibold text-gray-600">Foto do aluno</label>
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
            <input id="test-photo" type="text" bind:value={form.photo_url} placeholder="https://..."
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
        </div>
      </div>

      <!-- Footer (fixo) -->
      <div class="flex flex-shrink-0 gap-2 border-t border-gray-100 px-6 py-4">
        <button type="button" on:click={() => dispatch('close')}
          class="flex-1 rounded-lg border border-gray-200 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 transition">Cancelar</button>
        <button type="submit" disabled={saving}
          class="flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
          {#if saving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
          Salvar
        </button>
      </div>
    </form>
  </div>
{/if}
