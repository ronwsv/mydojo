<script lang="ts">
  import { createEventDispatcher } from 'svelte';

  export let total: number = 0;
  export let skip: number = 0;
  export let limit: number = 50;
  export let pageSizes: number[] = [25, 50, 100, 200];

  const dispatch = createEventDispatcher<{ change: { skip: number; limit: number } }>();

  $: currentPage = Math.floor(skip / limit) + 1;
  $: pageCount = Math.max(1, Math.ceil(total / limit));
  $: from = total === 0 ? 0 : skip + 1;
  $: to = Math.min(skip + limit, total);

  function goTo(page: number) {
    const clamped = Math.min(Math.max(1, page), pageCount);
    const newSkip = (clamped - 1) * limit;
    if (newSkip !== skip) dispatch('change', { skip: newSkip, limit });
  }

  function changeLimit(e: Event) {
    const newLimit = Number((e.target as HTMLSelectElement).value);
    if (newLimit !== limit) dispatch('change', { skip: 0, limit: newLimit });
  }

  // Constrói lista de páginas com ellipsis: [1, …, 4, 5, 6, …, 12]
  // Sempre mostra primeira, última, atual ±1, e usa '…' como gap.
  $: pages = buildPageList(currentPage, pageCount);

  function buildPageList(current: number, count: number): (number | '...')[] {
    if (count <= 7) return Array.from({ length: count }, (_, i) => i + 1);
    const out: (number | '...')[] = [1];
    const start = Math.max(2, current - 1);
    const end = Math.min(count - 1, current + 1);
    if (start > 2) out.push('...');
    for (let p = start; p <= end; p++) out.push(p);
    if (end < count - 1) out.push('...');
    out.push(count);
    return out;
  }
</script>

{#if total > 0}
  <div class="flex flex-col items-center gap-3 border-t border-gray-100 px-4 py-3 text-xs text-gray-600 sm:flex-row sm:justify-between">
    <!-- "X–Y de Z" — em mobile a versão compacta -->
    <span class="hidden sm:inline">Mostrando {from}–{to} de {total}</span>
    <span class="sm:hidden">{from}–{to} / {total}</span>

    <!-- Botões de página -->
    <nav class="flex items-center gap-1" aria-label="Paginação">
      <button
        type="button"
        on:click={() => goTo(currentPage - 1)}
        disabled={currentPage <= 1}
        class="flex h-8 w-8 items-center justify-center rounded-lg border border-gray-200 text-gray-600 transition hover:bg-gray-50 disabled:opacity-40 disabled:hover:bg-transparent"
        aria-label="Página anterior"
      >‹</button>

      {#each pages as p}
        {#if p === '...'}
          <span class="px-1 text-gray-400">…</span>
        {:else}
          <button
            type="button"
            on:click={() => goTo(p)}
            class="flex h-8 min-w-[2rem] items-center justify-center rounded-lg px-2 text-xs font-medium transition
                   {p === currentPage ? 'bg-blue-600 text-white' : 'border border-gray-200 text-gray-600 hover:bg-gray-50'}"
            aria-current={p === currentPage ? 'page' : undefined}
          >{p}</button>
        {/if}
      {/each}

      <button
        type="button"
        on:click={() => goTo(currentPage + 1)}
        disabled={currentPage >= pageCount}
        class="flex h-8 w-8 items-center justify-center rounded-lg border border-gray-200 text-gray-600 transition hover:bg-gray-50 disabled:opacity-40 disabled:hover:bg-transparent"
        aria-label="Próxima página"
      >›</button>
    </nav>

    <!-- Itens por página -->
    <label class="flex items-center gap-2">
      <span class="hidden sm:inline">Por página:</span>
      <select
        value={limit}
        on:change={changeLimit}
        class="rounded-lg border border-gray-200 bg-white px-2 py-1 text-xs text-gray-700 focus:border-blue-500 focus:outline-none"
      >
        {#each pageSizes as size}
          <option value={size}>{size}</option>
        {/each}
      </select>
    </label>
  </div>
{/if}
