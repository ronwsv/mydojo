<!--
  LevelEquivalenceInfo — link "Ver equivalências" ao lado do campo Nível (CEFR).

  Só informativo: o sistema continua usando A1–C2. A tabela mostra a
  correspondência com IELTS, TOEFL, Cambridge, PTE e Duolingo para a escola
  que classifica os alunos por outro exame saber qual nível CEFR escolher.

  Uso: <LevelEquivalenceInfo />  (z-[70]: abre por cima de modais z-50/z-[60])
-->
<script lang="ts">
  let open = false;

  const COLUMNS = [
    'CEFR', 'Descrição', 'IELTS', 'TOEFL iBT novo (1–6)', 'TOEFL iBT antigo (0–120)',
    'Cambridge', 'PTE Academic', 'Duolingo English Test',
  ];

  const ROWS: string[][] = [
    ['A1', 'Iniciante', '1.0–2.5', '1.0–1.5', '12–31', 'Pre A1 Starters / A1 Movers', '10–29', '10–55'],
    ['A2', 'Básico', '3.0–3.5', '2.0–2.5', '32–41', 'A2 Key (KET)', '30–42', '10–55'],
    ['B1', 'Intermediário', '4.0–5.0', '3.0–3.5', '42–71', 'B1 Preliminary (PET)', '43–58', '60–85'],
    ['B2', 'Intermediário superior', '5.5–6.5', '4.0–4.5', '72–94', 'B2 First (FCE)', '59–75', '90–115'],
    ['C1', 'Avançado', '7.0–8.0', '5.0–5.5', '95–113', 'C1 Advanced (CAE)', '76–85', '120–140'],
    ['C2', 'Proficiente', '8.5–9.0', '6.0', '114–120', 'C2 Proficiency (CPE)', '86+', '145–160'],
  ];

  function onKeydown(e: KeyboardEvent) {
    if (open && e.key === 'Escape') open = false;
  }
</script>

<svelte:window on:keydown={onKeydown} />

<button
  type="button"
  on:click={() => (open = true)}
  class="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-800 hover:underline"
>
  <svg class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true">
    <circle cx="12" cy="12" r="10" />
    <path stroke-linecap="round" d="M12 16v-4m0-4h.01" />
  </svg>
  Ver equivalências
</button>

{#if open}
  <div
    class="fixed inset-0 z-[70] flex items-end justify-center bg-black/40 sm:items-center sm:p-4"
    role="dialog"
    aria-modal="true"
    aria-labelledby="level-eq-title"
    on:click|self={() => (open = false)}
    on:keydown={() => {}}
    tabindex="-1"
  >
    <div class="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-t-2xl bg-white p-5 shadow-xl sm:rounded-2xl sm:p-6">
      <div class="mb-1 flex items-start justify-between gap-4">
        <h2 id="level-eq-title" class="text-lg font-bold text-gray-900">Equivalência de níveis</h2>
        <button
          type="button"
          on:click={() => (open = false)}
          class="rounded-lg p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-600"
          aria-label="Fechar"
        >
          <svg class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>
      <p class="mb-4 text-sm text-gray-500">
        O Bazarof usa a escala CEFR (A1 a C2). Se a sua escola classifica os alunos por outro exame,
        use esta tabela para escolher o nível CEFR correspondente.
      </p>

      <div class="overflow-x-auto rounded-lg border border-gray-200">
        <table class="min-w-full text-left text-sm">
          <thead class="bg-gray-50">
            <tr>
              {#each COLUMNS as col}
                <th class="whitespace-nowrap px-3 py-2 text-xs font-semibold uppercase tracking-wide text-gray-500">{col}</th>
              {/each}
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100">
            {#each ROWS as row}
              <tr class="hover:bg-gray-50">
                {#each row as cell, i}
                  <td class="px-3 py-2 {i === 0 ? 'font-bold text-gray-900' : 'text-gray-700'} {i === 5 ? 'min-w-[11rem]' : 'whitespace-nowrap'}">{cell}</td>
                {/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>

      <p class="mt-3 text-xs text-gray-400">
        Equivalências aproximadas, apenas como referência. Cada exame tem sua própria tabela oficial de conversão.
      </p>
    </div>
  </div>
{/if}
