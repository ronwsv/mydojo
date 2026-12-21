<script lang="ts">
  /**
   * "Você quis dizer fulano@gmail.com?" abaixo de um campo de e-mail.
   * Não bloqueia o envio — clicar aplica a correção (evento `apply`).
   */
  import { createEventDispatcher } from 'svelte';
  import { suggestEmail } from '$lib/util/email-suggest';

  export let value = '';

  const dispatch = createEventDispatcher<{ apply: string }>();

  $: suggestion = suggestEmail(value);
</script>

{#if suggestion}
  <p class="mt-1 text-xs text-amber-700">
    Você quis dizer
    <button type="button" class="font-semibold underline hover:text-amber-900"
      on:click={() => suggestion && dispatch('apply', suggestion)}>{suggestion}</button>?
  </p>
{/if}
