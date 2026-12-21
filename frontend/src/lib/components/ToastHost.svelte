<script lang="ts">
  /**
   * Renderiza os toasts ativos no canto inferior direito (desktop) ou
   * topo (mobile). Stack vertical, mais novo embaixo. Click no X
   * remove. Auto-dismiss em ~4s configurado pelo store.
   */
  import { toast, dismiss, type ToastItem } from '$lib/stores/toast';

  const KIND_CLASSES: Record<ToastItem['kind'], string> = {
    success: 'bg-emerald-50 border-emerald-200 text-emerald-900',
    error:   'bg-red-50 border-red-200 text-red-900',
    info:    'bg-blue-50 border-blue-200 text-blue-900',
  };

  const KIND_ICONS: Record<ToastItem['kind'], string> = {
    success: '✓',
    error:   '✕',
    info:    'ℹ',
  };
</script>

<div class="pointer-events-none fixed inset-x-0 bottom-0 z-[100] flex flex-col items-center gap-2 p-3 sm:items-end sm:p-4">
  {#each $toast as t (t.id)}
    <div
      role="status"
      class="pointer-events-auto flex w-full max-w-sm items-start gap-2 rounded-lg border px-3 py-2.5 text-sm shadow-md
             {KIND_CLASSES[t.kind]}"
    >
      <span class="flex-shrink-0 font-bold">{KIND_ICONS[t.kind]}</span>
      <span class="flex-1 break-words">{t.message}</span>
      <button
        type="button"
        on:click={() => dismiss(t.id)}
        class="flex-shrink-0 rounded p-0.5 opacity-60 hover:opacity-100 transition"
        aria-label="Fechar notificação"
      >
        <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.5">
          <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>
        </svg>
      </button>
    </div>
  {/each}
</div>
