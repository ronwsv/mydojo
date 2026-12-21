<script lang="ts">
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { goto } from '$app/navigation';
  import { getTenant, updateTenant, deleteTenant, type TenantAdminDetail } from '$lib/api/admin';
  import { ApiError } from '$lib/api/client';

  let tenant: TenantAdminDetail | null = null;
  let error = '';
  let saving = false;
  let saveMsg = '';

  // Edit form state
  let editPlan = '';
  let editStatus = '';
  let editActive = true;
  let editBillingExempt = false;

  onMount(async () => {
    try {
      tenant = await getTenant(Number($page.params.id));
      editPlan = tenant.plan;
      editStatus = tenant.subscription_status;
      editActive = tenant.is_active;
      editBillingExempt = tenant.billing_exempt;
    } catch (err: any) {
      error = err.message ?? 'Erro ao carregar escola.';
    }
  });

  async function handleSave() {
    if (!tenant) return;
    saving = true;
    saveMsg = '';
    try {
      await updateTenant(tenant.id, {
        plan: editPlan as any,
        subscription_status: editStatus as any,
        is_active: editActive,
        billing_exempt: editBillingExempt,
      });
      // Re-fetch full detail so tenant.users / tenant.recent_payments stay intact
      tenant = await getTenant(tenant.id);
      saveMsg = 'Salvo com sucesso.';
    } catch (err: any) {
      saveMsg = err instanceof ApiError ? err.message : 'Erro ao salvar.';
    } finally {
      saving = false;
    }
  }

  function fmt(n: number) {
    return n.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function fmtDate(d: string | null | undefined) {
    if (!d) return '—';
    return new Date(d).toLocaleDateString('pt-BR');
  }

  const STATUS_COLORS: Record<string, string> = {
    trial: 'text-amber-400 bg-amber-900/30',
    active: 'text-green-400 bg-green-900/30',
    inactive: 'text-gray-400 bg-gray-800',
    cancelled: 'text-red-400 bg-red-900/30',
  };

  const STATUS_LABELS: Record<string, string> = {
    trial: 'Trial', active: 'Ativo', inactive: 'Inativo', cancelled: 'Cancelado',
  };

  const PAYMENT_STATUS_COLORS: Record<string, string> = {
    confirmed: 'text-green-400',
    pending: 'text-amber-400',
    failed: 'text-red-400',
    refunded: 'text-gray-400',
  };

  // ---------------------------------------------------------------------------
  // Excluir escola
  // ---------------------------------------------------------------------------
  let showDelete = false;
  let deleteConfirmName = '';
  let deleting = false;
  let deleteError = '';

  async function handleDelete() {
    if (!tenant || deleteConfirmName !== tenant.name) return;
    deleting = true;
    deleteError = '';
    try {
      await deleteTenant(tenant.id);
      await goto('/admin/tenants');
    } catch (err: any) {
      deleteError = err instanceof ApiError ? err.message : 'Erro ao excluir escola.';
      deleting = false;
    }
  }
</script>

<div class="p-8">
  <div class="mb-6">
    <a href="/admin/tenants" class="text-sm text-indigo-400 hover:underline">← Escolas</a>
  </div>

  {#if error}
    <p class="rounded-lg bg-red-900/40 px-4 py-3 text-sm text-red-300">{error}</p>
  {:else if !tenant}
    <div class="flex items-center gap-2 text-gray-400">
      <div class="h-5 w-5 animate-spin rounded-full border-2 border-indigo-500 border-t-transparent"></div>
      Carregando…
    </div>
  {:else}
    <div class="mb-2 flex items-center gap-3">
      <h1 class="text-2xl font-bold text-white">{tenant.name}</h1>
      <span class="rounded px-2 py-0.5 text-xs {STATUS_COLORS[tenant.subscription_status] ?? 'text-gray-400 bg-gray-800'}">
        {STATUS_LABELS[tenant.subscription_status] ?? tenant.subscription_status}
      </span>
      {#if !tenant.is_active}
        <span class="rounded bg-red-900/40 px-2 py-0.5 text-xs text-red-400">Desativada</span>
      {/if}
    </div>
    <p class="mb-8 text-sm text-gray-500">{tenant.subdomain} · {tenant.contact_email}</p>

    <div class="grid gap-6 lg:grid-cols-3">
      <!-- Coluna esquerda: info + edição -->
      <div class="space-y-5 lg:col-span-1">
        <!-- Info -->
        <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
          <p class="mb-3 text-sm font-semibold text-gray-300">Informações</p>
          <dl class="space-y-2 text-sm">
            <div class="flex justify-between"><dt class="text-gray-500">Plano</dt><dd class="capitalize text-white">
              {tenant.plan}
              {#if tenant.billing_exempt}
                <span class="ml-1 rounded bg-amber-900/30 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">isenta</span>
              {/if}
            </dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Alunos</dt><dd class="text-white">{tenant.student_count}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Usuários</dt><dd class="text-white">{tenant.user_count}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Contratos</dt><dd class="text-white">{tenant.contract_count}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Faturas</dt><dd class="text-white">{tenant.invoice_count}</dd></div>
            {#if !tenant.billing_exempt}
              <div class="flex justify-between"><dt class="text-gray-500">MRR</dt><dd class="text-white">R$ {fmt(tenant.mrr_contribution)}</dd></div>
              <div class="flex justify-between"><dt class="text-gray-500">Próx. cobrança</dt><dd class="text-white">{fmtDate(tenant.next_billing_date)}</dd></div>
              <div class="flex justify-between"><dt class="text-gray-500">Último pagto.</dt><dd class="text-white">{fmtDate(tenant.last_payment_at)}</dd></div>
            {/if}
            <div class="flex justify-between"><dt class="text-gray-500">Cadastro</dt><dd class="text-white">{fmtDate(tenant.created_at)}</dd></div>
            {#if tenant.cnpj}
              <div class="flex justify-between"><dt class="text-gray-500">CNPJ</dt><dd class="text-white">{tenant.cnpj}</dd></div>
            {/if}
            {#if tenant.address_city}
              <div class="flex justify-between"><dt class="text-gray-500">Cidade</dt><dd class="text-white">{tenant.address_city}/{tenant.address_state}</dd></div>
            {/if}
          </dl>
        </div>

        <!-- Edição -->
        <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
          <p class="mb-3 text-sm font-semibold text-gray-300">Alterar configurações</p>
          <div class="space-y-3">
            <div>
              <label for="edit-plan" class="mb-1 block text-xs text-gray-500">Plano</label>
              <select
                id="edit-plan"
                bind:value={editPlan}
                class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              >
                <option value="basic">Bazarof Complete — R$ 97,00</option>
                <option value="standard">Profissional — R$ 147,00 (legado)</option>
                <option value="pro">Escola — R$ 197,00 (legado)</option>
              </select>
            </div>

            <div>
              <label for="edit-status" class="mb-1 block text-xs text-gray-500">Status</label>
              <select
                id="edit-status"
                bind:value={editStatus}
                class="w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              >
                <option value="trial">Trial</option>
                <option value="active">Ativo</option>
                <option value="inactive">Inativo</option>
                <option value="cancelled">Cancelado</option>
              </select>
            </div>

            <label class="flex cursor-pointer items-center gap-2 text-sm text-gray-300">
              <input type="checkbox" bind:checked={editActive} class="rounded border-gray-600" />
              Escola ativa
            </label>

            <label class="flex cursor-pointer items-start gap-2 text-sm text-gray-300">
              <input type="checkbox" bind:checked={editBillingExempt} class="mt-0.5 rounded border-gray-600" />
              <span>
                Isenta de cobrança
                <span class="block text-xs text-gray-500">Escola-modelo ou parceria — não gera cobrança recorrente nem entra no MRR/ARR.</span>
              </span>
            </label>

            {#if saveMsg}
              <p class="text-xs {saveMsg.includes('sucesso') ? 'text-green-400' : 'text-red-400'}">{saveMsg}</p>
            {/if}

            <button
              on:click={handleSave}
              disabled={saving}
              class="w-full rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-indigo-700 disabled:opacity-60"
            >
              {saving ? 'Salvando…' : 'Salvar'}
            </button>
          </div>
        </div>
      </div>

      <!-- Coluna direita: usuários + pagamentos -->
      <div class="space-y-5 lg:col-span-2">
        <!-- Usuários -->
        <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
          <p class="mb-3 text-sm font-semibold text-gray-300">Usuários ({tenant.users.length})</p>
          <table class="w-full text-sm">
            <thead class="border-b border-gray-800 text-xs text-gray-500">
              <tr>
                <th class="py-2 text-left">Nome</th>
                <th class="py-2 text-left">Role</th>
                <th class="py-2 text-left">Último login</th>
                <th class="py-2 text-left">Ativo</th>
              </tr>
            </thead>
            <tbody>
              {#each tenant.users as u}
                <tr class="border-b border-gray-800/60">
                  <td class="py-2 text-white">{u.full_name}<br/><span class="text-xs text-gray-500">{u.email}</span></td>
                  <td class="py-2 capitalize text-gray-400">{u.role}</td>
                  <td class="py-2 text-gray-500">{fmtDate(u.last_login)}</td>
                  <td class="py-2">
                    {#if u.is_active}
                      <span class="text-green-400">✓</span>
                    {:else}
                      <span class="text-red-400">✗</span>
                    {/if}
                  </td>
                </tr>
              {:else}
                <tr><td colspan="4" class="py-4 text-center text-gray-500">Sem usuários.</td></tr>
              {/each}
            </tbody>
          </table>
        </div>

        <!-- Pagamentos recentes -->
        <div class="rounded-xl border border-gray-800 bg-gray-900 p-5">
          <p class="mb-3 text-sm font-semibold text-gray-300">Pagamentos recentes de plataforma</p>
          <table class="w-full text-sm">
            <thead class="border-b border-gray-800 text-xs text-gray-500">
              <tr>
                <th class="py-2 text-left">Mês ref.</th>
                <th class="py-2 text-left">Valor</th>
                <th class="py-2 text-left">Status</th>
                <th class="py-2 text-left">Pago em</th>
              </tr>
            </thead>
            <tbody>
              {#each tenant.recent_payments as p}
                <tr class="border-b border-gray-800/60">
                  <td class="py-2 text-gray-300">{p.reference_month}</td>
                  <td class="py-2 text-white">R$ {fmt(p.amount)}</td>
                  <td class="py-2 {PAYMENT_STATUS_COLORS[p.status] ?? 'text-gray-400'} capitalize">{p.status}</td>
                  <td class="py-2 text-gray-500">{fmtDate(p.paid_at)}</td>
                </tr>
              {:else}
                <tr><td colspan="4" class="py-4 text-center text-gray-500">Sem pagamentos registrados.</td></tr>
              {/each}
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Zona de perigo -->
    <div class="mt-8 rounded-xl border border-red-900/50 bg-red-950/20 p-5">
      <p class="mb-1 text-sm font-semibold text-red-400">Zona de perigo</p>
      <p class="mb-4 text-xs text-gray-500">A exclusão remove permanentemente a escola, todos os usuários e o histórico de pagamentos. Esta ação não pode ser desfeita.</p>
      <button
        on:click={() => { showDelete = true; deleteConfirmName = ''; deleteError = ''; }}
        class="rounded-lg border border-red-700 bg-red-900/30 px-4 py-2 text-sm font-semibold text-red-400 transition-colors hover:bg-red-900/60"
      >
        Excluir escola
      </button>
    </div>
  {/if}
</div>

<!-- Modal de confirmação de exclusão -->
{#if showDelete && tenant}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
    <div class="w-full max-w-md rounded-xl border border-red-900 bg-gray-950 p-6">
      <h2 class="mb-1 text-lg font-bold text-red-400">Excluir escola</h2>
      <p class="mb-4 text-sm text-gray-400">
        Esta ação é irreversível. Digite o nome da escola para confirmar:
        <span class="font-semibold text-white"> {tenant.name}</span>
      </p>
      <input
        type="text"
        bind:value={deleteConfirmName}
        placeholder="Nome da escola"
        class="mb-3 w-full rounded-lg border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-white focus:border-red-500 focus:outline-none"
      />
      {#if deleteError}
        <p class="mb-3 text-xs text-red-400">{deleteError}</p>
      {/if}
      <div class="flex gap-3">
        <button
          on:click={() => showDelete = false}
          class="flex-1 rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-300 hover:bg-gray-800"
        >
          Cancelar
        </button>
        <button
          on:click={handleDelete}
          disabled={deleting || deleteConfirmName !== tenant.name}
          class="flex-1 rounded-lg bg-red-700 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-red-800 disabled:opacity-40"
        >
          {deleting ? 'Excluindo…' : 'Excluir permanentemente'}
        </button>
      </div>
    </div>
  </div>
{/if}
