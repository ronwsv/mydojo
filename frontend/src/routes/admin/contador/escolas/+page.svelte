<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { getAccountantTenants, type AccountantTenant } from '$lib/api/accountant-client';

  let tenants: AccountantTenant[] = [];

  // Escolas vinculadas vêm do login do contador (sessionStorage, isolado por aba).
  onMount(() => {
    tenants = getAccountantTenants();
  });
</script>

<svelte:head><title>Escolas — Portal Contador</title></svelte:head>

<div class="p-6 space-y-6">
  <div>
    <h1 class="text-2xl font-bold" style="color: #fbbf24;">Escolas vinculadas</h1>
    <p class="mt-1 text-sm" style="color: rgba(255,255,255,0.45);">Selecione uma escola para ver a DRE financeira.</p>
  </div>

  {#if tenants.length === 0}
    <div class="flex flex-col items-center justify-center py-20 text-center rounded-xl border"
         style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;">
      <svg class="h-10 w-10 mb-3 text-gray-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.5">
        <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z"/>
      </svg>
      <p class="text-sm font-medium text-gray-400">Nenhuma escola vinculada</p>
      <p class="mt-1 text-xs text-gray-600">Peça ao administrador para liberar acesso às escolas.</p>
    </div>
  {:else}
    <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {#each tenants as t (t.tenant_id)}
        <button
          on:click={() => goto(`/admin/contador/escola/${t.tenant_id}`)}
          class="flex items-center gap-4 rounded-xl border p-4 text-left transition hover:border-amber-600/50 hover:bg-amber-900/10"
          style="border-color: rgba(255,255,255,0.08); background-color: #1f2937;"
        >
          <div class="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-full text-sm font-bold text-white"
               style="background-color: #d97706;">
            {t.tenant_name.slice(0, 2).toUpperCase()}
          </div>
          <div class="min-w-0">
            <p class="truncate text-sm font-semibold text-white">{t.tenant_name}</p>
            <p class="text-xs" style="color: rgba(255,255,255,0.35);">Ver DRE e Financeiro</p>
          </div>
          <svg class="ml-auto h-4 w-4 flex-shrink-0 text-gray-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
          </svg>
        </button>
      {/each}
    </div>
  {/if}
</div>
