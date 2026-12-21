<script lang="ts">
  import { goto } from '$app/navigation';
  import { isAuthenticated, authStore } from '$lib/stores/auth';
  import { API_BASE_URL, fieldErrors } from '$lib/api/client';
  import { onMount } from 'svelte';
  import EmailSuggestion from '$lib/components/shared/EmailSuggestion.svelte';

  onMount(() => {
    if ($isAuthenticated) goto('/app/dashboard');
  });

  // ---------------------------------------------------------------------------
  // Estado do formulário
  // ---------------------------------------------------------------------------

  let step = 1; // 1 = dados da escola | 2 = dados do responsável

  let tenantName   = '';
  let subdomain    = '';
  let contactEmail = '';
  let phone        = '';

  let ownerName     = '';
  let ownerEmail    = '';
  let ownerPassword = '';
  let confirmPwd    = '';
  let showPassword  = false;

  let loading = false;
  let error   = '';
  // Erros do backend por campo (e-mail descartável / domínio inexistente).
  let contactEmailError = '';
  let ownerEmailError   = '';
  let registered = false;
  let registeredEmail = '';

  // Auto-gera subdomínio a partir do nome da escola
  function slugify(v: string): string {
    return v
      .toLowerCase()
      .normalize('NFD').replace(/[\u0300-\u036f]/g, '') // remove acentos
      .replace(/[^a-z0-9\s-]/g, '')
      .trim()
      .replace(/\s+/g, '-')
      .replace(/-+/g, '-')
      .replace(/^-+|-+$/g, '')   // Bug 1: remove hífens no início/fim
      .slice(0, 50);
  }

  $: if (tenantName && !subdomainTouched) {
    subdomain = slugify(tenantName);
  }

  let subdomainTouched = false;

  function handleSubdomainInput(e: Event) {
    subdomainTouched = true;
    subdomain = (e.target as HTMLInputElement).value.toLowerCase().replace(/[^a-z0-9-]/g, '');
  }

  // ---------------------------------------------------------------------------
  // Passo 1 → 2
  // ---------------------------------------------------------------------------

  function goToStep2(e: SubmitEvent) {
    e.preventDefault();
    error = '';
    if (!tenantName.trim()) { error = 'Informe o nome da escola.'; return; }
    if (!subdomain.trim())  { error = 'Informe o subdomínio.'; return; }
    step = 2;
  }

  // ---------------------------------------------------------------------------
  // Submissão final
  // ---------------------------------------------------------------------------

  async function handleRegister(e: SubmitEvent) {
    e.preventDefault();
    error = '';

    if (ownerPassword !== confirmPwd) {
      error = 'As senhas não coincidem.';
      return;
    }
    if (ownerPassword.length < 8) {
      error = 'A senha deve ter pelo menos 8 caracteres.';
      return;
    }

    loading = true;
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/auth/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          tenant_name:    tenantName.trim(),
          subdomain:      subdomain.trim(),
          contact_email:  contactEmail.trim(),
          phone:          phone.trim() || null,
          owner_name:     ownerName.trim(),
          owner_email:    ownerEmail.trim(),
          owner_password: ownerPassword,
        }),
      });

      const body = await res.json();

      if (!res.ok) {
        const byField = fieldErrors(body.detail);
        contactEmailError = byField.contact_email ?? '';
        ownerEmailError   = byField.owner_email ?? '';
        if (typeof body.detail === 'string') {
          error = body.detail;
        } else if (Array.isArray(body.detail)) {
          // Erros de e-mail aparecem ao lado do campo; o resto, no topo.
          error = body.detail
            .filter((e: any) => !['contact_email', 'owner_email'].includes(e?.loc?.[e.loc.length - 1]))
            .map((e: any) => e.msg ?? String(e)).join('; ');
          // E-mail de contato fica no passo 1: volta pra lá mostrar o erro no campo.
          if (contactEmailError && !ownerEmailError) step = 1;
          else if (contactEmailError) {
            error = [error, `E-mail de contato: ${contactEmailError}`].filter(Boolean).join('; ');
          }
        } else {
          error = 'Erro ao criar conta. Tente novamente.';
        }
        return;
      }

      // Registro OK — backend envia e-mail de verificação
      registeredEmail = ownerEmail.trim();
      registered = true;
    } catch (err: any) {
      error = err?.message ?? 'Erro inesperado. Tente novamente.';
    } finally {
      loading = false;
    }
  }
</script>

<svelte:head>
  <title>Criar conta grátis — Bazarof</title>
</svelte:head>

<div class="flex min-h-screen">

  <!-- ── Painel esquerdo — identidade ── -->
  <div class="hidden lg:flex lg:w-5/12 flex-col justify-between p-12 text-white"
       style="background-color: #1e3a5f;">

    <a href="/" class="flex items-center gap-3">
      <div class="flex h-9 w-9 items-center justify-center rounded-xl p-1"
           style="background-color: #f07b30;">
        <img src="/logo.svg" alt="Bazarof" class="h-full w-full object-contain"/>
      </div>
      <span class="text-lg tracking-tight">
        <span class="font-bold">Bazarof</span>
      </span>
    </a>

    <div>
      <h2 class="text-3xl font-bold leading-snug">
        7 dias grátis.<br/>
        Sem cartão de crédito.
      </h2>
      <p class="mt-4 text-base leading-relaxed" style="color: rgba(255,255,255,0.65);">
        Configure sua conta em menos de 5 minutos e comece a organizar seus alunos, agenda e cobranças hoje mesmo.
      </p>

      <div class="mt-8 space-y-3">
        {#each [
          { label: 'Setup em menos de 5 minutos',    icon: 'M13 10V3L4 14h7v7l9-11h-7z' },
          { label: 'Cancele quando quiser',           icon: 'M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z' },
          { label: 'Suporte incluso no trial',        icon: 'M18.364 5.636l-3.536 3.536m0 5.656l3.536 3.536M9.172 9.172L5.636 5.636m3.536 9.192l-3.536 3.536M21 12a9 9 0 11-18 0 9 9 0 0118 0zm-5 0a4 4 0 11-8 0 4 4 0 018 0z' },
        ] as item}
          <div class="flex items-center gap-3">
            <div class="flex h-8 w-8 items-center justify-center rounded-lg"
                 style="background-color: rgba(255,255,255,0.1);">
              <svg class="h-4 w-4" style="color: #f07b30;" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d={item.icon}/>
              </svg>
            </div>
            <span class="text-sm font-medium" style="color: rgba(255,255,255,0.85);">{item.label}</span>
          </div>
        {/each}
      </div>
    </div>

    <p class="text-xs" style="color: rgba(255,255,255,0.3);">
      © {new Date().getFullYear()} Bazarof — Plataforma para professores de idiomas
    </p>
  </div>

  <!-- ── Painel direito — formulário ── -->
  <div class="flex flex-1 flex-col items-center justify-center bg-gray-50 px-6 py-12">

    {#if registered}
      <!-- ── Tela: verifique seu e-mail ── -->
      <div class="w-full max-w-sm text-center">
        <a href="/" class="mb-8 flex items-center justify-center gap-2.5 lg:hidden">
          <div class="flex h-9 w-9 items-center justify-center rounded-xl p-1"
               style="background-color: #f07b30;">
            <img src="/logo.svg" alt="Bazarof" class="h-full w-full object-contain"/>
          </div>
          <span class="text-xl font-bold tracking-tight text-gray-900">Bazarof</span>
        </a>

        <div class="rounded-2xl bg-white p-8 shadow-sm ring-1 ring-gray-200/80">
          <div class="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-blue-50">
            <svg class="h-7 w-7 text-[#1e3a5f]" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"/>
            </svg>
          </div>
          <h1 class="text-xl font-bold text-gray-900">Verifique seu e-mail</h1>
          <p class="mt-2 text-sm text-gray-500">
            Enviamos um link de confirmação para
          </p>
          <p class="mt-1 text-sm font-semibold text-gray-800">{registeredEmail}</p>
          <p class="mt-3 text-sm text-gray-500">
            Clique no link para ativar sua conta e acessar o painel.
          </p>

          <div class="mt-6 rounded-lg bg-amber-50 px-4 py-3 text-xs text-amber-700 ring-1 ring-amber-200">
            Não recebeu? Verifique a caixa de spam ou
            <button
              class="font-semibold underline hover:text-amber-900 transition"
              on:click={async () => {
                await fetch(`${API_BASE_URL}/api/v1/auth/resend-verification`, {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ email: registeredEmail }),
                });
              }}
            >reenvie o e-mail</button>.
          </div>

          <p class="mt-6 text-sm text-gray-400">
            Já verificou? <a href="/login" class="font-semibold text-[#f07b30] hover:underline">Fazer login</a>
          </p>
        </div>
      </div>

    {:else}

    <!-- Marca mobile -->
    <a href="/" class="mb-8 flex items-center gap-2.5 lg:hidden">
      <div class="flex h-9 w-9 items-center justify-center rounded-xl p-1"
           style="background-color: #f07b30;">
        <img src="/logo.svg" alt="Bazarof" class="h-full w-full object-contain"/>
      </div>
      <span class="text-xl tracking-tight text-gray-900">
        <span class="font-bold">Bazarof</span>
      </span>
    </a>

    <div class="w-full max-w-sm">

      <!-- Progress steps -->
      <div class="mb-6 flex items-center gap-2">
        <div class="flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold
                    {step >= 1 ? 'text-white' : 'bg-gray-200 text-gray-400'}"
             style={step >= 1 ? 'background-color: #1e3a5f;' : ''}>
          {#if step > 1}
            <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="3" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
            </svg>
          {:else}
            1
          {/if}
        </div>
        <div class="h-px flex-1 {step > 1 ? '' : 'bg-gray-200'}"
             style={step > 1 ? 'background-color: #1e3a5f;' : ''}></div>
        <div class="flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold
                    {step >= 2 ? 'text-white' : 'bg-gray-200 text-gray-400'}"
             style={step >= 2 ? 'background-color: #1e3a5f;' : ''}>2</div>
      </div>

      <div class="mb-8">
        <h1 class="text-2xl font-bold text-gray-900">
          {step === 1 ? 'Sua escola' : 'Seu acesso'}
        </h1>
        <p class="mt-1 text-sm text-gray-500">
          {step === 1
            ? 'Informe os dados da sua escola ou perfil profissional'
            : 'Crie seu login de administrador'}
        </p>
      </div>

      <div class="rounded-2xl bg-white p-8 shadow-sm ring-1 ring-gray-200/80">

        {#if error}
          <div class="mb-5 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 ring-1 ring-red-200">
            {error}
          </div>
        {/if}

        <!-- ── Passo 1: Dados da escola ── -->
        {#if step === 1}
          <form on:submit={goToStep2} class="space-y-4">

            <div>
              <label for="tenant-name" class="block text-xs font-semibold text-gray-600">Nome da escola / perfil *</label>
              <input id="tenant-name" type="text" bind:value={tenantName} required
                placeholder="Ex: Instituto JP English"
                class="reg-input mt-1.5"/>
            </div>

            <div>
              <label for="subdomain" class="block text-xs font-semibold text-gray-600">
                Endereço do site
                <span class="ml-1 font-normal text-gray-400">(subdomínio)</span>
              </label>
              <div class="mt-1.5 flex items-center rounded-lg border border-gray-300 bg-white shadow-sm overflow-hidden focus-within:border-brand focus-within:ring-2 focus-within:ring-brand/20">
                <span class="flex-shrink-0 bg-gray-50 px-3 py-2.5 text-sm text-gray-400 border-r border-gray-200">seusite/</span>
                <input id="subdomain" type="text"
                  value={subdomain}
                  on:input={handleSubdomainInput}
                  required
                  placeholder="jpinglish"
                  class="min-w-0 flex-1 px-3 py-2.5 text-sm outline-none"/>
              </div>
              <p class="mt-1 text-xs text-gray-400">Somente letras minúsculas, números e hífens.</p>
            </div>

            <div>
              <label for="contact-email" class="block text-xs font-semibold text-gray-600">E-mail de contato *</label>
              <input id="contact-email" type="email" bind:value={contactEmail} required
                placeholder="contato@jpinglish.com.br"
                on:input={() => { contactEmailError = ''; }}
                class="reg-input mt-1.5 {contactEmailError ? 'border-red-400' : ''}"/>
              {#if contactEmailError}
                <p class="mt-1 text-xs text-red-500">{contactEmailError}</p>
              {/if}
              <EmailSuggestion value={contactEmail}
                on:apply={(e) => { contactEmail = e.detail; contactEmailError = ''; }}/>
            </div>

            <div>
              <label for="phone" class="block text-xs font-semibold text-gray-600">
                Telefone
                <span class="ml-1 font-normal text-gray-400">(opcional)</span>
              </label>
              <input id="phone" type="tel" bind:value={phone}
                placeholder="(11) 99999-9999"
                class="reg-input mt-1.5"/>
            </div>

            <button type="submit"
              class="reg-btn mt-2 w-full">
              Continuar →
            </button>

          </form>

        <!-- ── Passo 2: Dados do responsável ── -->
        {:else}
          <form on:submit={handleRegister} class="space-y-4">

            <div>
              <label for="owner-name" class="block text-xs font-semibold text-gray-600">Seu nome completo *</label>
              <input id="owner-name" type="text" bind:value={ownerName} required
                placeholder="João Paulo Silva"
                class="reg-input mt-1.5"/>
            </div>

            <div>
              <label for="owner-email" class="block text-xs font-semibold text-gray-600">Seu e-mail (login) *</label>
              <input id="owner-email" type="email" bind:value={ownerEmail} required
                placeholder="joao@jpinglish.com.br"
                on:input={() => { ownerEmailError = ''; }}
                class="reg-input mt-1.5 {ownerEmailError ? 'border-red-400' : ''}"/>
              {#if ownerEmailError}
                <p class="mt-1 text-xs text-red-500">{ownerEmailError}</p>
              {/if}
              <EmailSuggestion value={ownerEmail}
                on:apply={(e) => { ownerEmail = e.detail; ownerEmailError = ''; }}/>
            </div>

            <div>
              <label for="owner-pwd" class="block text-xs font-semibold text-gray-600">Senha *</label>
              <div class="relative mt-1.5">
                <!-- Svelte não permite type dinâmico com bind:value — usa dois inputs -->
                {#if showPassword}
                  <input id="owner-pwd" type="text" bind:value={ownerPassword}
                    required minlength="8" placeholder="Mínimo 8 caracteres"
                    autocomplete="new-password" class="reg-input pr-10"/>
                {:else}
                  <input id="owner-pwd" type="password" bind:value={ownerPassword}
                    required minlength="8" placeholder="Mínimo 8 caracteres"
                    autocomplete="new-password" class="reg-input pr-10"/>
                {/if}
                <button type="button"
                  on:click={() => { showPassword = !showPassword; }}
                  class="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 transition">
                  {#if showPassword}
                    <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21"/>
                    </svg>
                  {:else}
                    <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0zM2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/>
                    </svg>
                  {/if}
                </button>
              </div>
            </div>

            <div>
              <label for="confirm-pwd" class="block text-xs font-semibold text-gray-600">Confirmar senha *</label>
              {#if showPassword}
                <input id="confirm-pwd" type="text" bind:value={confirmPwd} required
                  placeholder="Repita a senha" autocomplete="new-password"
                  class="reg-input mt-1.5 {confirmPwd && confirmPwd !== ownerPassword ? 'border-red-400' : ''}"/>
              {:else}
                <input id="confirm-pwd" type="password" bind:value={confirmPwd} required
                  placeholder="Repita a senha" autocomplete="new-password"
                  class="reg-input mt-1.5 {confirmPwd && confirmPwd !== ownerPassword ? 'border-red-400' : ''}"/>
              {/if}
              {#if confirmPwd && confirmPwd !== ownerPassword}
                <p class="mt-1 text-xs text-red-500">As senhas não coincidem.</p>
              {/if}
            </div>

            <div class="flex gap-2 pt-1">
              <button type="button"
                on:click={() => { step = 1; error = ''; }}
                class="flex-1 rounded-lg border border-gray-200 px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-50 transition">
                ← Voltar
              </button>
              <button type="submit" disabled={loading}
                class="reg-btn flex-1 flex items-center justify-center gap-2">
                {#if loading}
                  <span class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></span>
                  Criando...
                {:else}
                  Criar conta
                {/if}
              </button>
            </div>

          </form>
        {/if}

        <p class="mt-6 text-center text-sm text-gray-500">
          Já tem conta?
          <a href="/login" class="font-semibold hover:underline" style="color: #f07b30;">Fazer login</a>
        </p>
      </div>

    </div>

    {/if}

  </div>

</div>

<style>
  .reg-input {
    display: block;
    width: 100%;
    border-radius: 0.5rem;
    border: 1px solid #d1d5db;
    padding: 0.625rem 0.75rem;
    font-size: 0.875rem;
    transition: border-color 0.15s, box-shadow 0.15s;
    outline: none;
    background: white;
  }
  .reg-input:focus {
    border-color: #1e3a5f;
    box-shadow: 0 0 0 2px rgba(30, 58, 95, 0.18);
  }

  .reg-btn {
    border-radius: 0.5rem;
    padding: 0.625rem 1rem;
    font-size: 0.875rem;
    font-weight: 600;
    color: white;
    background-color: #1e3a5f;
    transition: background-color 0.15s;
    cursor: pointer;
  }
  .reg-btn:hover:not(:disabled) {
    background-color: #25497a;
  }
  .reg-btn:disabled {
    opacity: 0.6;
    cursor: not-allowed;
  }
</style>
