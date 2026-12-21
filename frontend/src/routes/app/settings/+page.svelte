<script lang="ts">
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { currentUser, authStore } from '$lib/stores/auth';
  import { currentTenant } from '$lib/stores/tenant';
  import { api } from '$lib/api/client';
  import { updateMyProfile, changePassword } from '$lib/api/users';
  import type { Tenant, BusinessHour } from '$lib/stores/tenant';
  import StaffMfaCard from '$lib/components/shared/StaffMfaCard.svelte';

  // ---------------------------------------------------------------------------
  // Estado
  // ---------------------------------------------------------------------------

  type Tab = 'profile' | 'tenant' | 'password' | 'security';
  let activeTab: Tab = 'profile';

  $: isOwnerOrAdmin = $currentUser?.role === 'OWNER' || $currentUser?.role === 'ADMIN';

  // Lê ?tab= da URL para navegação direta (ex: do dropdown do layout).
  // Sempre atualiza activeTab — sem default 'profile' quando ?tab= está ausente ou inválido.
  // 'tenant' só é aceito para OWNER/ADMIN.
  $: {
    const t = $page.url.searchParams.get('tab');
    if (t === 'password') {
      activeTab = 'password';
    } else if (t === 'security') {
      activeTab = 'security';
    } else if (t === 'tenant' && isOwnerOrAdmin) {
      activeTab = 'tenant';
    } else {
      activeTab = 'profile';
    }
  }

  // ---------------------------------------------------------------------------
  // Perfil pessoal
  // ---------------------------------------------------------------------------

  let profileForm = { full_name: '', phone: '' };
  let profileSaving = false;
  let profileSuccess = false;
  let profileError = '';

  // ---------------------------------------------------------------------------
  // Troca de senha
  // ---------------------------------------------------------------------------

  let pwForm = { current_password: '', new_password: '', confirm_password: '' };
  let pwSaving = false;
  let pwSuccess = false;
  let pwError = '';

  // ---------------------------------------------------------------------------
  // Configurações do tenant
  // ---------------------------------------------------------------------------

  let tenantForm = {
    name: '', phone: '', logo_url: '',
    razao_social: '', cnpj: '',
    address_zip: '', address_street: '', address_number: '',
    address_neighborhood: '', address_complement: '',
    address_city: '', address_state: '',
  };
  let tenantSaving = false;
  let tenantSuccess = false;
  let tenantError = '';
  let cepLoading = false;

  const WEEKDAY_NAMES = ['Segunda-feira', 'Terça-feira', 'Quarta-feira', 'Quinta-feira', 'Sexta-feira', 'Sábado', 'Domingo'];
  let bhForm: { enabled: boolean; open: string; close: string }[] =
    Array.from({ length: 7 }, () => ({ enabled: false, open: '07:00', close: '22:00' }));

  // ---------------------------------------------------------------------------
  // Inicialização
  // ---------------------------------------------------------------------------

  function syncTenantForm(t: Tenant) {
    tenantForm = {
      name:                 t.name,
      phone:                t.phone                ?? '',
      logo_url:             t.logo_url             ?? '',
      razao_social:         t.razao_social         ?? '',
      cnpj:                 t.cnpj                 ?? '',
      address_zip:          t.address_zip          ?? '',
      address_street:       t.address_street       ?? '',
      address_number:       t.address_number       ?? '',
      address_neighborhood: t.address_neighborhood ?? '',
      address_complement:   t.address_complement   ?? '',
      address_city:         t.address_city         ?? '',
      address_state:        t.address_state        ?? '',
    };
    const parsed: BusinessHour[] = t.business_hours ? JSON.parse(t.business_hours) : [];
    bhForm = bhForm.map((_, i) => {
      const found = parsed.find(h => h.weekday === i);
      return found ? { enabled: true, open: found.open, close: found.close }
                   : { enabled: false, open: '07:00', close: '22:00' };
    });
  }

  onMount(() => {
    if ($currentUser) {
      profileForm = {
        full_name: $currentUser.full_name,
        phone: $currentUser.phone ?? '',
      };
    }
    if ($currentTenant) syncTenantForm($currentTenant);
  });

  // Sincroniza form do tenant quando o store carrega
  $: if ($currentTenant && !tenantForm.name) syncTenantForm($currentTenant);

  // ---------------------------------------------------------------------------
  // Salvar perfil
  // ---------------------------------------------------------------------------

  async function handleSaveProfile() {
    if (!profileForm.full_name.trim()) { profileError = 'Nome é obrigatório.'; return; }
    profileSaving = true;
    profileError = '';
    profileSuccess = false;
    try {
      await updateMyProfile({
        full_name: profileForm.full_name.trim(),
        phone: profileForm.phone || undefined,
      });
      profileSuccess = true;
      setTimeout(() => { profileSuccess = false; }, 3000);
    } catch (e: any) {
      profileError = e?.message ?? 'Erro ao salvar.';
    } finally {
      profileSaving = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Trocar senha
  // ---------------------------------------------------------------------------

  async function handleChangePassword() {
    pwError = '';
    if (!pwForm.current_password || !pwForm.new_password) {
      pwError = 'Preencha todos os campos.';
      return;
    }
    if (pwForm.new_password.length < 8) {
      pwError = 'Nova senha deve ter pelo menos 8 caracteres.';
      return;
    }
    if (pwForm.new_password !== pwForm.confirm_password) {
      pwError = 'As senhas não coincidem.';
      return;
    }
    pwSaving = true;
    pwSuccess = false;
    try {
      await changePassword({
        current_password: pwForm.current_password,
        new_password: pwForm.new_password,
      });
      pwSuccess = true;
      authStore.markPasswordChanged();
      pwForm = { current_password: '', new_password: '', confirm_password: '' };
      setTimeout(() => { pwSuccess = false; }, 4000);
    } catch (e: any) {
      pwError = e?.message ?? 'Erro ao trocar senha.';
    } finally {
      pwSaving = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Upload de logo
  // ---------------------------------------------------------------------------

  let logoUploading = false;
  let logoError = '';

  async function handleLogoUpload(e: Event) {
    const input = e.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    logoUploading = true;
    logoError = '';
    try {
      const fd = new FormData();
      fd.append('file', file);
      const updated = await api.upload<Tenant>('/api/v1/tenants/me/logo', fd);
      currentTenant.set(updated);
      tenantForm.logo_url = updated.logo_url ?? '';
    } catch (e: any) {
      logoError = e?.message ?? 'Erro ao enviar imagem.';
    } finally {
      logoUploading = false;
      input.value = '';
    }
  }

  // ---------------------------------------------------------------------------
  // Salvar tenant
  // ---------------------------------------------------------------------------

  async function handleSaveTenant() {
    if (!tenantForm.name.trim()) { tenantError = 'Nome é obrigatório.'; return; }
    tenantSaving = true;
    tenantError = '';
    tenantSuccess = false;
    try {
      // null = limpar campo; undefined = omitir (não alterar)
      const o = (v: string) => v.trim() || null;
      const business_hours = bhForm
        .map((h, i) => h.enabled ? { weekday: i, open: h.open, close: h.close } : null)
        .filter((h): h is BusinessHour => h !== null);
      const updated = await api.patch<Tenant>('/api/v1/tenants/me', {
        name:                 tenantForm.name.trim(),
        phone:                o(tenantForm.phone),
        razao_social:         o(tenantForm.razao_social),
        cnpj:                 o(tenantForm.cnpj),
        address_zip:          o(tenantForm.address_zip),
        address_street:       o(tenantForm.address_street),
        address_number:       o(tenantForm.address_number),
        address_neighborhood: o(tenantForm.address_neighborhood),
        address_complement:   o(tenantForm.address_complement),
        address_city:         o(tenantForm.address_city),
        address_state:        o(tenantForm.address_state)?.toUpperCase() ?? null,
        business_hours:       business_hours.length ? business_hours : null,
      });
      // Atualiza o store local
      currentTenant.set(updated);
      tenantSuccess = true;
      setTimeout(() => { tenantSuccess = false; }, 3000);
    } catch (e: any) {
      tenantError = e?.message ?? 'Erro ao salvar.';
    } finally {
      tenantSaving = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------

  const PLAN_LABELS: Record<string, string> = {
    basic: 'Bazarof Complete', standard: 'Profissional (legado)', pro: 'Escola (legado)',
  };
  const STATUS_LABELS: Record<string, string> = {
    trial: 'Trial', active: 'Ativo', suspended: 'Suspenso', cancelled: 'Cancelado',
  };

  async function fetchCep() {
    const cep = tenantForm.address_zip.replace(/\D/g, '');
    if (cep.length !== 8) return;
    cepLoading = true;
    try {
      const res = await fetch(`https://viacep.com.br/ws/${cep}/json/`);
      const data = await res.json();
      if (!data.erro) {
        tenantForm.address_street       = data.logradouro ?? tenantForm.address_street;
        tenantForm.address_neighborhood = data.bairro     ?? tenantForm.address_neighborhood;
        tenantForm.address_city         = data.localidade ?? tenantForm.address_city;
        tenantForm.address_state        = data.uf         ?? tenantForm.address_state;
      }
    } catch { /* ignora falha de rede */ }
    finally { cepLoading = false; }
  }

  function switchTab(tab: string) { activeTab = tab as Tab; }
</script>

<svelte:head><title>Configurações — Bazarof</title></svelte:head>

<div class="mx-auto max-w-2xl">

  <div class="mb-6">
    <h1 class="text-lg font-bold text-gray-900">Configurações</h1>
    <p class="text-sm text-gray-500">Gerencie seu perfil e as configurações da conta</p>
  </div>

  <!-- Tabs — overflow-x-auto + shrink-0 garante que em viewports estreitos
       o conteúdo rola dentro da barra ao invés de ser cortado. -->
  <div class="mb-6 flex overflow-x-auto border-b border-gray-200">
    <button
      on:click={() => switchTab('profile')}
      class="mr-1 shrink-0 whitespace-nowrap px-4 py-2.5 text-sm font-medium transition border-b-2
             {activeTab === 'profile' ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-800'}"
    >Meu perfil</button>

    <button
      on:click={() => switchTab('password')}
      class="mr-1 shrink-0 whitespace-nowrap px-4 py-2.5 text-sm font-medium transition border-b-2
             {activeTab === 'password' ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-800'}"
    >Senha</button>

    <button
      on:click={() => switchTab('security')}
      class="mr-1 shrink-0 whitespace-nowrap px-4 py-2.5 text-sm font-medium transition border-b-2
             {activeTab === 'security' ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-800'}"
    >Segurança</button>

    {#if isOwnerOrAdmin}
      <button
        on:click={() => switchTab('tenant')}
        class="shrink-0 whitespace-nowrap px-4 py-2.5 text-sm font-medium transition border-b-2
               {activeTab === 'tenant' ? 'border-blue-600 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-800'}"
      >Escola</button>
    {/if}
  </div>

  <!-- ========== Perfil pessoal ========== -->
  {#if activeTab === 'profile'}
    <div class="rounded-2xl bg-white p-6 shadow-sm">
      <h2 class="mb-4 text-sm font-semibold text-gray-700">Dados pessoais</h2>

      <form on:submit|preventDefault={handleSaveProfile} class="space-y-4">
        {#if profileError}
          <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{profileError}</div>
        {/if}
        {#if profileSuccess}
          <div class="rounded-lg bg-green-50 px-3 py-2.5 text-sm text-green-700 ring-1 ring-green-200">Perfil atualizado com sucesso.</div>
        {/if}

        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">E-mail</label>
          <input type="email" value={$currentUser?.email ?? ''} disabled
            class="w-full rounded-lg border border-gray-100 bg-gray-50 px-3 py-2 text-sm text-gray-500 cursor-not-allowed"/>
          <p class="mt-1 text-xs text-gray-400">O e-mail não pode ser alterado por aqui.</p>
        </div>

        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Nome completo *</label>
          <input type="text" bind:value={profileForm.full_name} required
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>

        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Telefone</label>
          <input type="tel" bind:value={profileForm.phone} placeholder="(11) 99999-9999"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>

        <div class="flex justify-end pt-2">
          <button type="submit" disabled={profileSaving}
            class="flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
            {#if profileSaving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
            Salvar perfil
          </button>
        </div>
      </form>
    </div>

  <!-- ========== Senha ========== -->
  {:else if activeTab === 'password'}
    <div class="rounded-2xl bg-white p-6 shadow-sm">
      <h2 class="mb-4 text-sm font-semibold text-gray-700">Trocar senha</h2>

      {#if $currentUser?.must_change_password}
        <div class="mb-4 rounded-lg bg-amber-50 px-3 py-2.5 text-sm text-amber-800 ring-1 ring-amber-200">
          Sua senha foi definida por outra pessoa. Escolha uma senha só sua para continuar usando o sistema.
          Em "Senha atual", digite a senha temporária que você recebeu.
        </div>
      {/if}

      <form on:submit|preventDefault={handleChangePassword} class="space-y-4">
        {#if pwError}
          <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{pwError}</div>
        {/if}
        {#if pwSuccess}
          <div class="rounded-lg bg-green-50 px-3 py-2.5 text-sm text-green-700 ring-1 ring-green-200">Senha alterada com sucesso!</div>
        {/if}

        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Senha atual *</label>
          <input type="password" bind:value={pwForm.current_password} required autocomplete="current-password"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>

        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Nova senha * <span class="font-normal text-gray-400">(mín. 8 caracteres)</span></label>
          <input type="password" bind:value={pwForm.new_password} required autocomplete="new-password"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>

        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Confirmar nova senha *</label>
          <input type="password" bind:value={pwForm.confirm_password} required autocomplete="new-password"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
        </div>

        <div class="flex justify-end pt-2">
          <button type="submit" disabled={pwSaving}
            class="flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
            {#if pwSaving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
            Alterar senha
          </button>
        </div>
      </form>
    </div>

  <!-- ========== Segurança (MFA) ========== -->
  {:else if activeTab === 'security'}
    <StaffMfaCard />

  <!-- ========== Tenant (OWNER/ADMIN) ========== -->
  {:else if activeTab === 'tenant'}
    <div class="space-y-4">

      <!-- Info do plano (readonly) -->
      {#if $currentTenant}
        <div class="rounded-2xl bg-white p-6 shadow-sm">
          <h2 class="mb-4 text-sm font-semibold text-gray-700">Plano e assinatura</h2>
          <div class="grid grid-cols-2 gap-4 sm:grid-cols-3">
            {#each [
              ['Plano', PLAN_LABELS[$currentTenant.plan] ?? $currentTenant.plan],
              ['Status', STATUS_LABELS[$currentTenant.subscription_status] ?? $currentTenant.subscription_status],
              ['Alunos', `${$currentTenant.max_students} máx.`],
            ] as [label, value]}
              <div>
                <p class="text-xs text-gray-400">{label}</p>
                <p class="text-sm font-semibold text-gray-800">{value}</p>
              </div>
            {/each}
          </div>
          {#if $currentTenant.trial_ends_at}
            <p class="mt-3 text-xs text-amber-600">
              Trial expira em {new Date($currentTenant.trial_ends_at).toLocaleDateString('pt-BR')}
            </p>
          {/if}
        </div>
      {/if}

      <!-- Atalhos de configurações avançadas -->
      <div class="rounded-2xl bg-white p-5 shadow-sm">
        <h2 class="mb-3 text-sm font-semibold text-gray-700">Configurações avançadas</h2>
        <div class="grid gap-2 sm:grid-cols-2">
          <a href="/app/settings/modalities"
            class="flex items-center gap-3 rounded-lg border border-gray-100 px-4 py-3 text-sm text-gray-700 hover:border-blue-300 hover:text-blue-700 transition">
            <span class="text-base">📋</span>
            <div>
              <p class="font-medium">Modalidades de contrato</p>
              <p class="text-xs text-gray-400">Tipos de aula e pacotes</p>
            </div>
          </a>
          <a href="/app/settings/notificacoes"
            class="flex items-center gap-3 rounded-lg border border-gray-100 px-4 py-3 text-sm text-gray-700 hover:border-blue-300 hover:text-blue-700 transition">
            <span class="text-base">🔔</span>
            <div>
              <p class="font-medium">Notificações</p>
              <p class="text-xs text-gray-400">E-mail e WhatsApp</p>
            </div>
          </a>
          <a href="/app/settings/financeiro"
            class="flex items-center gap-3 rounded-lg border border-gray-100 px-4 py-3 text-sm text-gray-700 hover:border-blue-300 hover:text-blue-700 transition">
            <span class="text-base">💳</span>
            <div>
              <p class="font-medium">Financeiro — Asaas</p>
              <p class="text-xs text-gray-400">Conectar conta para receber pagamentos</p>
            </div>
          </a>
        </div>
      </div>

      <!-- Dados editáveis -->
      <div class="rounded-2xl bg-white p-6 shadow-sm">
        <h2 class="mb-4 text-sm font-semibold text-gray-700">Dados da escola</h2>

        <form on:submit|preventDefault={handleSaveTenant} class="space-y-4">
          {#if tenantError}
            <div class="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{tenantError}</div>
          {/if}
          {#if tenantSuccess}
            <div class="rounded-lg bg-green-50 px-3 py-2.5 text-sm text-green-700 ring-1 ring-green-200">Dados salvos com sucesso.</div>
          {/if}

          <!-- Informações básicas -->
          <div>
            <h3 class="mb-3 text-xs font-semibold uppercase tracking-wide text-gray-400">Informações empresariais</h3>
            <div class="space-y-3">
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label class="mb-1 block text-xs font-semibold text-gray-600">Razão Social</label>
                  <input type="text" bind:value={tenantForm.razao_social} placeholder="Nome jurídico"
                    class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
                </div>
                <div>
                  <label class="mb-1 block text-xs font-semibold text-gray-600">Nome Fantasia *</label>
                  <input type="text" bind:value={tenantForm.name} required
                    class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
                </div>
              </div>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label class="mb-1 block text-xs font-semibold text-gray-600">E-mail de contato</label>
                  <input type="email" value={$currentTenant?.contact_email ?? ''} disabled
                    class="w-full rounded-lg border border-gray-100 bg-gray-50 px-3 py-2 text-sm text-gray-500 cursor-not-allowed"/>
                </div>
                <div>
                  <label class="mb-1 block text-xs font-semibold text-gray-600">Telefone</label>
                  <input type="tel" bind:value={tenantForm.phone} placeholder="(11) 99999-9999"
                    class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
                </div>
              </div>
              <div>
                <label class="mb-1 block text-xs font-semibold text-gray-600">CPF ou CNPJ</label>
                <input type="text" bind:value={tenantForm.cnpj} placeholder="CPF (autônomo) ou CNPJ"
                  class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
              </div>
            </div>
          </div>

          <!-- Endereço -->
          <div>
            <h3 class="mb-3 text-xs font-semibold uppercase tracking-wide text-gray-400">Endereço</h3>
            <div class="space-y-3">
              <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label class="mb-1 block text-xs font-semibold text-gray-600">CEP</label>
                  <div class="flex gap-1.5">
                    <input type="text" bind:value={tenantForm.address_zip} placeholder="00000-000" maxlength="9"
                      class="min-w-0 flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
                    <button type="button" on:click={fetchCep} disabled={cepLoading}
                      class="shrink-0 rounded-lg border border-gray-200 bg-gray-50 px-2.5 py-2 text-xs font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-60 transition">
                      {#if cepLoading}
                        <span class="inline-block h-3 w-3 animate-spin rounded-full border-2 border-gray-400 border-t-transparent"></span>
                      {:else}
                        Buscar
                      {/if}
                    </button>
                  </div>
                </div>
                <div class="sm:col-span-2">
                  <label class="mb-1 block text-xs font-semibold text-gray-600">Rua</label>
                  <input type="text" bind:value={tenantForm.address_street}
                    class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
                </div>
              </div>
              <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label class="mb-1 block text-xs font-semibold text-gray-600">Número</label>
                  <input type="text" bind:value={tenantForm.address_number}
                    class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
                </div>
                <div>
                  <label class="mb-1 block text-xs font-semibold text-gray-600">Bairro</label>
                  <input type="text" bind:value={tenantForm.address_neighborhood}
                    class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
                </div>
                <div>
                  <label class="mb-1 block text-xs font-semibold text-gray-600">Complemento</label>
                  <input type="text" bind:value={tenantForm.address_complement} placeholder="Sala, apto…"
                    class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
                </div>
              </div>
              <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div class="sm:col-span-2">
                  <label class="mb-1 block text-xs font-semibold text-gray-600">Cidade</label>
                  <input type="text" bind:value={tenantForm.address_city}
                    class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
                </div>
                <div>
                  <label class="mb-1 block text-xs font-semibold text-gray-600">UF</label>
                  <input type="text" bind:value={tenantForm.address_state} maxlength="2" placeholder="SP"
                    class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm uppercase focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"/>
                </div>
              </div>
            </div>
          </div>

          <!-- Horário de funcionamento -->
          <div>
            <h3 class="mb-3 text-xs font-semibold uppercase tracking-wide text-gray-400">Horário de funcionamento</h3>
            <div class="space-y-2">
              {#each bhForm as day, i}
                <div class="flex items-center gap-3">
                  <button
                    type="button"
                    on:click={() => { bhForm[i].enabled = !bhForm[i].enabled; bhForm = [...bhForm]; }}
                    class="relative inline-flex h-5 w-9 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors {day.enabled ? 'bg-blue-600' : 'bg-gray-200'}"
                    role="switch"
                    aria-checked={day.enabled}
                  >
                    <span class="pointer-events-none inline-block h-4 w-4 rounded-full bg-white shadow transition-transform {day.enabled ? 'translate-x-4' : 'translate-x-0'}"></span>
                  </button>
                  <span class="w-32 text-sm text-gray-700">{WEEKDAY_NAMES[i]}</span>
                  <input
                    type="time"
                    bind:value={bhForm[i].open}
                    disabled={!day.enabled}
                    class="rounded-lg border border-gray-200 px-2 py-1 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-400"
                  />
                  <span class="text-xs text-gray-400">às</span>
                  <input
                    type="time"
                    bind:value={bhForm[i].close}
                    disabled={!day.enabled}
                    class="rounded-lg border border-gray-200 px-2 py-1 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-400"
                  />
                </div>
              {/each}
            </div>
          </div>

          <!-- Logo e subdomínio -->
          <div>
            <h3 class="mb-3 text-xs font-semibold uppercase tracking-wide text-gray-400">Outros</h3>
            <div class="space-y-3">
              <div>
                <label class="mb-1 block text-xs font-semibold text-gray-600">Logotipo</label>
                <div class="flex items-start gap-4">
                  {#if tenantForm.logo_url}
                    <img src={tenantForm.logo_url} alt="Logo" class="h-16 w-16 rounded-lg border border-gray-100 object-contain p-1" />
                  {:else}
                    <div class="flex h-16 w-16 items-center justify-center rounded-lg border border-dashed border-gray-200 bg-gray-50 text-gray-300">
                      <svg class="h-7 w-7" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.5">
                        <path stroke-linecap="round" stroke-linejoin="round" d="M2.25 15.75l5.159-5.159a2.25 2.25 0 013.182 0l5.159 5.159m-1.5-1.5l1.409-1.409a2.25 2.25 0 013.182 0l2.909 2.909M3 9.75A6.75 6.75 0 009.75 3h4.5A6.75 6.75 0 0120.25 9.75v4.5A6.75 6.75 0 0113.5 21H10.5A6.75 6.75 0 013.75 14.25V9.75z"/>
                      </svg>
                    </div>
                  {/if}
                  <div class="flex-1">
                    <label class="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm font-medium text-gray-600 transition hover:bg-gray-50 {logoUploading ? 'opacity-60 pointer-events-none' : ''}">
                      {#if logoUploading}
                        <span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-gray-400 border-t-transparent"></span>
                        Enviando…
                      {:else}
                        <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                          <path stroke-linecap="round" stroke-linejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5"/>
                        </svg>
                        Enviar imagem
                      {/if}
                      <input type="file" accept="image/jpeg,image/png,image/webp,image/svg+xml" class="sr-only" on:change={handleLogoUpload} disabled={logoUploading} />
                    </label>
                    <p class="mt-1.5 text-xs text-gray-400">JPEG, PNG, WebP ou SVG · máx. 2 MB · recomendado 200×200 px ou maior</p>
                    {#if logoError}
                      <p class="mt-1 text-xs text-red-500">{logoError}</p>
                    {/if}
                  </div>
                </div>
              </div>
              <div>
                <label class="mb-1 block text-xs font-semibold text-gray-600">Subdomínio</label>
                <input type="text" value={$currentTenant?.subdomain ?? ''} disabled
                  class="w-full rounded-lg border border-gray-100 bg-gray-50 px-3 py-2 text-sm text-gray-500 cursor-not-allowed"/>
                <p class="mt-1 text-xs text-gray-400">O subdomínio não pode ser alterado após a criação.</p>
              </div>
            </div>
          </div>

          <div class="flex justify-end pt-2">
            <button type="submit" disabled={tenantSaving}
              class="flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 transition">
              {#if tenantSaving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
              Salvar dados
            </button>
          </div>
        </form>
      </div>
    </div>
  {/if}

</div>
