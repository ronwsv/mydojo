<script lang="ts">
  import { onMount } from 'svelte';
  import {
    getStudentProfile, updateStudentProfile, changeStudentPassword,
    type StudentPortalProfileRead,
  } from '$lib/api/student-portal';

  export let data: { subdomain: string; siteData: any };

  let profile: StudentPortalProfileRead | null = null;
  let loading = true;

  // Formulário de perfil
  let profileForm = { phone: '', email: '' };
  let profileSaving = false;
  let profileSuccess = false;
  let profileError = '';

  // Formulário de senha
  let pwForm = { current_password: '', new_password: '', confirm_password: '' };
  let pwSaving = false;
  let pwSuccess = false;
  let pwError = '';

  onMount(async () => {
    try {
      profile = await getStudentProfile(data.subdomain);
      profileForm = { phone: profile.phone ?? '', email: profile.email ?? '' };
    } catch { /* layout já tratou */ }
    finally { loading = false; }
  });

  async function handleSaveProfile() {
    profileSaving = true;
    profileError = '';
    profileSuccess = false;
    try {
      profile = await updateStudentProfile(data.subdomain, {
        phone: profileForm.phone || undefined,
        email: profileForm.email || undefined,
      });
      profileSuccess = true;
      setTimeout(() => { profileSuccess = false; }, 3000);
    } catch (e: any) {
      profileError = e?.message ?? 'Erro ao salvar.';
    } finally {
      profileSaving = false;
    }
  }

  async function handleChangePassword() {
    pwError = '';
    if (!pwForm.current_password || !pwForm.new_password) {
      pwError = 'Preencha todos os campos.'; return;
    }
    if (pwForm.new_password.length < 8) {
      pwError = 'Nova senha deve ter pelo menos 8 caracteres.'; return;
    }
    if (pwForm.new_password !== pwForm.confirm_password) {
      pwError = 'As senhas não coincidem.'; return;
    }
    pwSaving = true;
    pwSuccess = false;
    try {
      await changeStudentPassword(data.subdomain, {
        current_password: pwForm.current_password,
        new_password:     pwForm.new_password,
      });
      pwSuccess = true;
      pwForm = { current_password: '', new_password: '', confirm_password: '' };
      setTimeout(() => { pwSuccess = false; }, 4000);
    } catch (e: any) {
      pwError = e?.message ?? 'Erro ao trocar senha.';
    } finally {
      pwSaving = false;
    }
  }

  const BELT_LABELS: Record<string, string> = {
  branca:   'Branca',
  cinza:    'Cinza',
  amarela:  'Amarela',
  laranja:  'Laranja',
  verde:    'Verde',
  azul:     'Azul',
  roxa:     'Roxa',
  vermelha: 'Vermelha',
  marrom:   'Marrom',
  preta:    'Preta',
};
  const MODALITY_LABELS: Record<string, string> = {
  jiu_jitsu: 'Jiu-Jitsu',
  judo:      'Judô',
  karate:    'Karatê',
  muay_thai: 'Muay Thai',
  taekwondo: 'Taekwondo',
  boxe:      'Boxe',
  mma:       'MMA',
  kung_fu:   'Kung Fu',
  capoeira:  'Capoeira',
  other:     'Outra',
};

  $: site = data.siteData?.content;
  $: primary = site?.primary_color ?? '#4F46E5';

  function focusBorder(e: Event) {
    (e.currentTarget as HTMLInputElement).style.borderColor = primary;
  }
  function blurBorder(e: Event) {
    (e.currentTarget as HTMLInputElement).style.borderColor = '';
  }
</script>

<svelte:head><title>Perfil — Área do Aluno</title></svelte:head>

<div class="mx-auto max-w-lg space-y-6">

  {#if loading}
    <div class="flex justify-center py-12">
      <div class="h-6 w-6 animate-spin rounded-full border-4 border-t-transparent"
        style="border-color:{primary};border-top-color:transparent"></div>
    </div>
  {:else if profile}

    <!-- Avatar + nome -->
    <div class="flex items-center gap-4">
      <div class="flex h-14 w-14 flex-shrink-0 items-center justify-center rounded-full text-xl font-bold text-white shadow-md"
        style="background-color: {primary}">
        {profile.full_name[0].toUpperCase()}
      </div>
      <div>
        <h1 class="text-lg font-bold text-gray-900">{profile.full_name}</h1>
        <p class="text-xs text-gray-500">Área do aluno</p>
      </div>
    </div>

    <!-- Info readonly -->
    <div class="overflow-hidden rounded-2xl bg-white shadow-sm"
      style="border-top: 4px solid {primary}">
      <div class="p-5">
        <h2 class="mb-3 text-sm font-semibold text-gray-700">Dados do curso</h2>
        <dl class="grid grid-cols-2 gap-y-3">
          {#each [
            ['Nome', profile.full_name],
            ['Modalidade', MODALITY_LABELS[profile.modality] ?? profile.modality],
            ['Faixa', BELT_LABELS[profile.belt] ?? profile.belt],
          ] as [label, value]}
            <div>
              <dt class="text-xs text-gray-400">{label}</dt>
              <dd class="text-sm font-medium text-gray-800">{value}</dd>
            </div>
          {/each}
        </dl>
      </div>
    </div>

    <!-- Editar contato -->
    <div class="rounded-2xl bg-white p-5 shadow-sm">
      <h2 class="mb-4 text-sm font-semibold text-gray-700">Contato</h2>
      {#if profileError}
        <div class="mb-3 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{profileError}</div>
      {/if}
      {#if profileSuccess}
        <div class="mb-3 rounded-lg bg-green-50 px-3 py-2.5 text-sm text-green-700 ring-1 ring-green-200">Salvo com sucesso.</div>
      {/if}
      <form on:submit|preventDefault={handleSaveProfile} class="space-y-3">
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">E-mail</label>
          <input type="email" bind:value={profileForm.email}
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none transition"
            on:focus={focusBorder}
            on:blur={blurBorder}
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Telefone</label>
          <input type="tel" bind:value={profileForm.phone} placeholder="(11) 99999-9999"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none transition"
            on:focus={focusBorder}
            on:blur={blurBorder}
          />
        </div>
        <div class="flex justify-end">
          <button type="submit" disabled={profileSaving}
            class="flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold text-white transition disabled:opacity-60 hover:opacity-90"
            style="background-color:{primary}">
            {#if profileSaving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
            Salvar
          </button>
        </div>
      </form>
    </div>

    <!-- Trocar senha -->
    <div class="rounded-2xl bg-white p-5 shadow-sm">
      <h2 class="mb-4 text-sm font-semibold text-gray-700">Trocar senha</h2>
      {#if pwError}
        <div class="mb-3 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-600 ring-1 ring-red-200">{pwError}</div>
      {/if}
      {#if pwSuccess}
        <div class="mb-3 rounded-lg bg-green-50 px-3 py-2.5 text-sm text-green-700 ring-1 ring-green-200">Senha alterada com sucesso!</div>
      {/if}
      <form on:submit|preventDefault={handleChangePassword} class="space-y-3">
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Senha atual</label>
          <input type="password" bind:value={pwForm.current_password} autocomplete="current-password"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none transition"
            on:focus={focusBorder}
            on:blur={blurBorder}
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Nova senha <span class="font-normal text-gray-400">(mín. 8 caracteres)</span></label>
          <input type="password" bind:value={pwForm.new_password} autocomplete="new-password"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none transition"
            on:focus={focusBorder}
            on:blur={blurBorder}
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-semibold text-gray-600">Confirmar nova senha</label>
          <input type="password" bind:value={pwForm.confirm_password} autocomplete="new-password"
            class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm outline-none transition"
            on:focus={focusBorder}
            on:blur={blurBorder}
          />
        </div>
        <div class="flex justify-end">
          <button type="submit" disabled={pwSaving}
            class="flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold text-white transition disabled:opacity-60 hover:opacity-90"
            style="background-color:{primary}">
            {#if pwSaving}<span class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent"></span>{/if}
            Alterar senha
          </button>
        </div>
      </form>
    </div>
  {/if}
</div>
