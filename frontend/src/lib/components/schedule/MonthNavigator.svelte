<script lang="ts">
  import { addMonths } from '$lib/util/datetime';

  /** Qualquer dia do mês atualmente em vista. Binding bidirecional para o pai. */
  export let monthDate: Date;

  function prev() { monthDate = addMonths(monthDate, -1); }
  function next() { monthDate = addMonths(monthDate, 1); }
  function today() { monthDate = new Date(); }

  $: label = monthDate.toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' });
  $: labelCapitalized = label.charAt(0).toUpperCase() + label.slice(1);
</script>

<div class="flex items-center justify-between gap-2">
  <button type="button" on:click={today}
    class="rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 transition hover:bg-gray-50">
    Hoje
  </button>

  <div class="flex items-center gap-1">
    <button type="button" on:click={prev}
      class="flex h-8 w-8 items-center justify-center rounded-lg border border-gray-200 bg-white text-gray-600 transition hover:bg-gray-50"
      aria-label="Mês anterior">‹</button>

    <span class="min-w-[140px] text-center text-sm font-semibold text-gray-800">{labelCapitalized}</span>

    <button type="button" on:click={next}
      class="flex h-8 w-8 items-center justify-center rounded-lg border border-gray-200 bg-white text-gray-600 transition hover:bg-gray-50"
      aria-label="Próximo mês">›</button>
  </div>
</div>
