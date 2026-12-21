<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import {
    markContactRead, deleteContactMessage,
    type ContactMessageRead,
  } from '$lib/api/site';

  export let messages: ContactMessageRead[];

  const dispatch = createEventDispatcher<{
    updated: ContactMessageRead[];
  }>();

  let expandedMessage: number | null = null;

  function toggleExpand(id: number) {
    if (expandedMessage === id) {
      expandedMessage = null;
    } else {
      expandedMessage = id;
      const msg = messages.find(m => m.id === id);
      if (msg && !msg.is_read) handleMarkRead(id);
    }
  }

  async function handleMarkRead(id: number) {
    try {
      const updated = await markContactRead(id);
      dispatch('updated', messages.map(m => m.id === updated.id ? updated : m));
    } catch { /* silencioso */ }
  }

  async function handleDelete(id: number) {
    if (!confirm('Excluir esta mensagem permanentemente?')) return;
    try {
      await deleteContactMessage(id);
      if (expandedMessage === id) expandedMessage = null;
      dispatch('updated', messages.filter(m => m.id !== id));
    } catch (e: any) {
      alert(e?.message ?? 'Erro ao excluir.');
    }
  }
</script>

<div class="space-y-3">
  {#each messages as msg (msg.id)}
    <div class="rounded-2xl bg-white shadow-sm overflow-hidden {!msg.is_read ? 'ring-1 ring-blue-200' : ''}">
      <button
        type="button"
        class="w-full flex items-center justify-between px-5 py-4 text-left hover:bg-gray-50 transition"
        on:click={() => toggleExpand(msg.id)}
      >
        <div class="flex items-center gap-3 min-w-0">
          {#if !msg.is_read}
            <span class="h-2 w-2 flex-shrink-0 rounded-full bg-blue-500"></span>
          {:else}
            <span class="h-2 w-2 flex-shrink-0 rounded-full bg-transparent"></span>
          {/if}
          <div class="min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <p class="text-sm font-semibold text-gray-800">{msg.name}</p>
              <span class="text-xs text-gray-400">{msg.email}</span>
              {#if msg.phone}
                <span class="text-xs text-gray-400">· {msg.phone}</span>
              {/if}
            </div>
            <p class="mt-0.5 text-xs text-gray-500 truncate max-w-xs">{msg.message}</p>
          </div>
        </div>
        <div class="ml-4 flex flex-shrink-0 items-center gap-3">
          <span class="text-xs text-gray-400 whitespace-nowrap">
            {new Date(msg.created_at).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: '2-digit', hour: '2-digit', minute: '2-digit' })}
          </span>
          <svg class="h-4 w-4 text-gray-400 transition-transform {expandedMessage === msg.id ? 'rotate-180' : ''}"
            fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
          </svg>
        </div>
      </button>

      {#if expandedMessage === msg.id}
        <div class="border-t border-gray-100 px-5 py-4">
          <p class="text-sm leading-relaxed text-gray-700 whitespace-pre-wrap">{msg.message}</p>
          <div class="mt-4 flex items-center justify-between">
            <div class="flex gap-3">
              {#if msg.email}
                <a href="mailto:{msg.email}"
                  class="flex items-center gap-1.5 rounded-lg border border-gray-200 px-3 py-1.5 text-xs font-medium text-gray-600 hover:bg-gray-50 transition">
                  <svg class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"/>
                  </svg>
                  Responder por e-mail
                </a>
              {/if}
              {#if msg.phone}
                <a href="https://wa.me/{msg.phone.replace(/\D/g, '')}" target="_blank" rel="noopener noreferrer"
                  class="flex items-center gap-1.5 rounded-lg border border-gray-200 px-3 py-1.5 text-xs font-medium text-gray-600 hover:bg-gray-50 transition">
                  <svg class="h-3.5 w-3.5" fill="currentColor" viewBox="0 0 24 24">
                    <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"/>
                  </svg>
                  WhatsApp
                </a>
              {/if}
            </div>
            <button
              type="button"
              on:click={() => handleDelete(msg.id)}
              class="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium text-red-500 hover:bg-red-50 transition"
            >
              <svg class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/>
              </svg>
              Excluir
            </button>
          </div>
        </div>
      {/if}
    </div>
  {/each}
</div>
