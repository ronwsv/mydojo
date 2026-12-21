import { derived, writable } from 'svelte/store';
import {
  API_BASE_URL,
  api,
  clearTokens,
  getRefreshToken,
  notifyLogout,
  setAccessToken,
  setRefreshToken,
} from '$lib/api/client';
import { clearTenant } from './tenant';

// ---------------------------------------------------------------------------
// Tipos
// ---------------------------------------------------------------------------

export type UserRole = 'OWNER' | 'ADMIN' | 'TEACHER' | 'STUDENT';

export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  phone: string | null;
  role: UserRole;
  tenant_id: number;
  is_active: boolean;
  is_verified: boolean;
  must_change_password?: boolean;
  last_login: string | null;
  created_at: string;
}

interface TokenResponse {
  access_token: string;
  refresh_token: string;
  upgrade_required?: boolean;
}

interface AuthState {
  user: AuthUser | null;
  loading: boolean;
  initialized: boolean;
}

// ---------------------------------------------------------------------------
// Store
// ---------------------------------------------------------------------------

function createAuthStore() {
  const { subscribe, set, update } = writable<AuthState>({
    user: null,
    loading: false,
    initialized: false,
  });

  /**
   * Login com e-mail, senha e (opcional) código MFA.
   * Retorna `{ upgradeRequired: true }` quando o trial expirou — o chamador
   * deve redirecionar para /app/upgrade sem lançar erro.
   *
   * Lança:
   *   - `MfaRequiredError` quando o user tem TOTP ativo e `totpCode` veio vazio.
   *     A página de login deve abrir o passo 2 e reenviar com o code.
   *   - `ApiError` em outros casos (credenciais inválidas, servidor down).
   */
  async function login(
    email: string,
    password: string,
    totpCode?: string,
  ): Promise<{ upgradeRequired: boolean }> {
    // Import dinâmico evita ciclo (staff-mfa importa client; client importa auth).
    const { staffLogin } = await import('$lib/api/staff-mfa');
    update((s) => ({ ...s, loading: true }));
    try {
      const tokens = await staffLogin(email, password, totpCode);
      setAccessToken(tokens.access_token);
      setRefreshToken(tokens.refresh_token);

      const raw = await api.get<AuthUser>('/api/v1/auth/me');
      const user: AuthUser = { ...raw, role: raw.role.toUpperCase() as UserRole };
      update((s) => ({ ...s, user, loading: false, initialized: true }));

      return { upgradeRequired: tokens.upgrade_required === true };
    } catch (err) {
      update((s) => ({ ...s, loading: false }));
      throw err;
    }
  }

  /**
   * Tenta restaurar a sessão a partir do refresh token salvo no localStorage.
   * Chamado na inicialização da aplicação.
   * Retorna true se a sessão foi restaurada com sucesso.
   */
  async function initFromRefreshToken(): Promise<boolean> {
    const refreshToken = getRefreshToken();
    if (!refreshToken) {
      update((s) => ({ ...s, initialized: true }));
      return false;
    }

    update((s) => ({ ...s, loading: true }));
    try {
      // Usa fetch direto (sem apiFetch) para evitar o auto-retry:
      // se o refresh token for inválido, apiFetch tentaria chamar /auth/refresh
      // de novo, causando dupla navegação para /login.
      const response = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });

      if (!response.ok) throw new Error('refresh inválido');

      const tokens: TokenResponse = await response.json();
      setAccessToken(tokens.access_token);
      setRefreshToken(tokens.refresh_token);

      const raw = await api.get<AuthUser>('/api/v1/auth/me');
      const user: AuthUser = { ...raw, role: raw.role.toUpperCase() as UserRole };
      update((s) => ({ ...s, user, loading: false, initialized: true }));
      return true;
    } catch {
      clearTokens();
      update((s) => ({ ...s, user: null, loading: false, initialized: true }));
      return false;
    }
  }

  /** Logout: notifica o backend pra blacklistar os tokens em Redis (sem
   *  isso, token roubado segue valendo até a expiração natural — 30min
   *  access / 7d refresh), limpa tokens e estado de auth/tenant.
   *
   *  Sem o clearTenant(), o currentTenant antigo persistiria — se outro
   *  usuário logasse na mesma aba, sidebar e links como "Ver site"
   *  continuariam apontando para a escola anterior. */
  /** Chamado após trocar a senha: apaga o aviso de "troque a senha" sem refazer o /auth/me. */
  function markPasswordChanged(): void {
    update((s) => (s.user ? { ...s, user: { ...s.user, must_change_password: false } } : s));
  }

  function logout(): void {
    notifyLogout();  // best-effort, fire-and-forget; lê tokens ANTES do clear
    clearTokens();
    clearTenant();
    set({ user: null, loading: false, initialized: true });
  }

  /**
   * Armazena tokens já obtidos (ex: pós-registro) e carrega os dados do usuário.
   * Evita re-enviar a senha apenas para popular o store.
   */
  async function loginWithTokens(accessToken: string, refreshToken: string): Promise<void> {
    setAccessToken(accessToken);
    setRefreshToken(refreshToken);
    const raw = await api.get<AuthUser>('/api/v1/auth/me');
    const user: AuthUser = { ...raw, role: raw.role.toUpperCase() as UserRole };
    update((s) => ({ ...s, user, loading: false, initialized: true }));
  }

  return { subscribe, login, loginWithTokens, initFromRefreshToken, logout, markPasswordChanged };
}

export const authStore = createAuthStore();

// ---------------------------------------------------------------------------
// Derived stores de conveniência
// ---------------------------------------------------------------------------

export const currentUser = derived(authStore, ($auth) => $auth.user);
export const isAuthenticated = derived(authStore, ($auth) => $auth.user !== null);
export const authLoading = derived(authStore, ($auth) => $auth.loading);
export const authInitialized = derived(authStore, ($auth) => $auth.initialized);
