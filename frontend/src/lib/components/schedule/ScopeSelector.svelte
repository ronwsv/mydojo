<!--
  ScopeSelector — seletor de escopo para ações destrutivas (cancelar / excluir).

  Mostra apenas as opções aplicáveis com base nos flags da aula:
    - hasGroup:      aula tem group_id (dupla/turma)
    - hasSeries:     aula tem recurrence_group_id (série recorrente)

  Emite 'change' com o valor do scope selecionado.
-->
<script lang="ts">
  import { createEventDispatcher } from 'svelte';

  export let hasGroup = false;
  export let hasSeries = false;
  export let value: string = 'occurrence';

  const dispatch = createEventDispatcher<{ change: string }>();

  type Option = { value: string; label: string; description: string };

  $: options = buildOptions(hasGroup, hasSeries);

  function buildOptions(group: boolean, series: boolean): Option[] {
    const opts: Option[] = [
      { value: 'occurrence', label: 'Somente esta aula', description: 'Afeta apenas esta ocorrência' },
    ];
    if (group) {
      opts.push({
        value: 'occurrence_group',
        label: 'Toda a turma nesta data',
        description: 'Todos os alunos do mesmo horário',
      });
    }
    if (series) {
      opts.push({
        value: 'student_forward',
        label: 'Este aluno, daqui pra frente',
        description: 'Cancela as próximas aulas da série',
      });
    }
    if (group && series) {
      opts.push({
        value: 'group_forward',
        label: 'Toda a turma, daqui pra frente',
        description: 'Encerra a turma a partir desta data',
      });
    }
    if (series) {
      opts.push({
        value: 'series',
        label: 'Toda a série deste aluno',
        description: 'Cancela todas as aulas da série (passado e futuro)',
      });
    }
    return opts;
  }

  function select(v: string) {
    value = v;
    dispatch('change', v);
  }
</script>

<div class="space-y-1">
  {#each options as opt}
    <button
      type="button"
      on:click={() => select(opt.value)}
      class="flex w-full items-start gap-2.5 rounded-lg border px-3 py-2 text-left transition {value === opt.value
        ? 'border-red-300 bg-red-50'
        : 'border-gray-200 hover:border-gray-300 hover:bg-gray-50'}"
    >
      <span class="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border-2 {value === opt.value ? 'border-red-500' : 'border-gray-300'}">
        {#if value === opt.value}
          <span class="h-2 w-2 rounded-full bg-red-500"></span>
        {/if}
      </span>
      <span>
        <span class="block text-xs font-semibold {value === opt.value ? 'text-red-700' : 'text-gray-700'}">{opt.label}</span>
        <span class="block text-[11px] {value === opt.value ? 'text-red-500' : 'text-gray-400'}">{opt.description}</span>
      </span>
    </button>
  {/each}
</div>
