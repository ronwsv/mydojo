<script lang="ts">
  /**
   * Input de senha com botão de "mostrar/ocultar" no canto direito.
   *
   * Usa o mesmo visual do <input> ao redor — basta passar `className` com
   * as classes que você usaria no <input class="...">. O componente adiciona
   * `pr-10` no input pra não sobrepor o texto no botão.
   *
   * Por que botão e não checkbox: a maioria dos teclados/leitores trata
   * type=password como "ocultar caracteres" — alternar type=text<->password
   * é o padrão semântico de fato (LinkedIn, GitHub, Google).
   */
  export let value = '';
  export let id: string | undefined = undefined;
  export let name: string | undefined = undefined;
  export let placeholder: string = '••••••••';
  export let autocomplete: string = 'current-password';
  export let required: boolean = false;
  export let disabled: boolean = false;
  export let minlength: number | undefined = undefined;
  export let className: string = '';

  let visible = false;
  function toggle() { visible = !visible; }
</script>

<div class="relative">
  {#if visible}
    <input
      {id}
      {name}
      type="text"
      bind:value
      {placeholder}
      autocomplete={autocomplete}
      {required}
      {disabled}
      {minlength}
      class="{className} pr-10"
    />
  {:else}
    <input
      {id}
      {name}
      type="password"
      bind:value
      {placeholder}
      autocomplete={autocomplete}
      {required}
      {disabled}
      {minlength}
      class="{className} pr-10"
    />
  {/if}
  <button
    type="button"
    on:click={toggle}
    {disabled}
    tabindex="-1"
    aria-label={visible ? 'Ocultar senha' : 'Mostrar senha'}
    aria-pressed={visible}
    class="absolute inset-y-0 right-0 flex items-center px-3 text-gray-400 transition hover:text-gray-600 disabled:opacity-50"
  >
    {#if visible}
      <!-- eye-off -->
      <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
        <path stroke-linecap="round" stroke-linejoin="round"
          d="M13.875 18.825A10.05 10.05 0 0112 19c-4.477 0-8.268-2.943-9.542-7a10.025 10.025 0 012.116-3.592M6.34 6.34A9.97 9.97 0 0112 5c4.477 0 8.268 2.943 9.542 7a10.05 10.05 0 01-1.563 2.917M9.88 9.88a3 3 0 104.243 4.243M3 3l18 18" />
      </svg>
    {:else}
      <!-- eye -->
      <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
        <path stroke-linecap="round" stroke-linejoin="round"
          d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
        <path stroke-linecap="round" stroke-linejoin="round"
          d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
      </svg>
    {/if}
  </button>
</div>
