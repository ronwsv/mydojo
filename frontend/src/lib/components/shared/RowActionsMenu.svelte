<!--
  RowActionsMenu — botão "⋯" que abre menu de ações.

  Mobile (<md): bottom sheet (full-width na base da tela).
  Desktop (>=md): popover ancorado ao botão.

  Uso:
    <RowActionsMenu>
      <button slot="trigger" class="...">⋯</button>
      <button on:click={...}>Editar</button>
      <button on:click={...} class="text-red-600">Excluir</button>
    </RowActionsMenu>

  Filhos do slot default são renderizados verticalmente; cada um deve ser
  um <button> ou <a>. Clicar em qualquer um fecha o menu (capturado no wrapper).
-->
<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  export let label: string = 'Ações';

  let open = false;
  const dispatch = createEventDispatcher();

  function toggle() {
    open = !open;
  }

  function close() {
    open = false;
  }

  function handleItemClick() {
    // Fecha o menu após qualquer click interno (capture na fase de bubbling).
    close();
  }
</script>

<!--
  Defesa em profundidade: se o consumidor passou um slot default vazio
  (ex: usuário sem permissão pra nenhuma ação), nem renderiza o trigger —
  evita botão "⋯" abrindo menu vazio.
-->
{#if $$slots.default}
<div class="relative inline-block">
  <button
    type="button"
    on:click|stopPropagation={toggle}
    aria-haspopup="menu"
    aria-expanded={open}
    aria-label={label}
    class="inline-flex h-9 w-9 items-center justify-center rounded-lg text-gray-500 hover:bg-gray-100 hover:text-gray-700"
  >
    <slot name="trigger">
      <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <circle cx="5"  cy="12" r="1.5" fill="currentColor" stroke="none" />
        <circle cx="12" cy="12" r="1.5" fill="currentColor" stroke="none" />
        <circle cx="19" cy="12" r="1.5" fill="currentColor" stroke="none" />
      </svg>
    </slot>
  </button>

  {#if open}
    <!-- Backdrop -->
    <button
      type="button"
      aria-label="Fechar menu"
      on:click={close}
      class="fixed inset-0 z-40 bg-black/20 md:bg-transparent"
    ></button>

    <!-- Menu: bottom sheet em mobile, popover em desktop -->
    <div
      role="menu"
      on:click={handleItemClick}
      class="
        fixed inset-x-0 bottom-0 z-50 rounded-t-2xl border-t border-gray-200 bg-white shadow-2xl
        md:absolute md:inset-auto md:right-0 md:top-full md:mt-1 md:w-48 md:rounded-lg md:border md:shadow-lg
      "
    >
      <!-- Handle visual do bottom sheet (só mobile) -->
      <div class="mx-auto my-2 h-1 w-10 rounded-full bg-gray-300 md:hidden"></div>
      <div class="flex flex-col py-1">
        <slot />
      </div>
    </div>
  {/if}
</div>
{/if}

<style>
  /* Garante que items dentro do slot tenham um padrão decente sem virar dependentes do consumidor. */
  div[role="menu"] :global(> div > button),
  div[role="menu"] :global(> div > a) {
    display: flex;
    align-items: center;
    gap: 0.625rem;
    padding: 0.75rem 1rem;
    font-size: 0.875rem;
    text-align: left;
    color: rgb(55 65 81);
    transition: background-color 0.15s;
    background: transparent;
    border: none;
    width: 100%;
    cursor: pointer;
  }
  div[role="menu"] :global(> div > button:hover),
  div[role="menu"] :global(> div > a:hover) {
    background-color: rgb(243 244 246);
  }
  div[role="menu"] :global(> div > button:disabled) {
    opacity: 0.5;
    cursor: not-allowed;
  }
</style>
