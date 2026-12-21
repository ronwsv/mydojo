/**
 * Store de autenticação do Portal do Contador da Plataforma.
 * Espelha adminAuth.ts. Sessão isolada por aba via sessionStorage.
 */
import { derived, writable } from 'svelte/store';
import {
  accountantApi,
  clearAccountantTokens,
  getAccountantAccessToken,
  notifyAccountantLogout,
  setAccountantAccessToken,
  setAccountantRefreshToken,
  setAccountantTenants,
  type AccountantTenant,
} from '$lib/api/accountant-client';
import { setSessionKind } from '$lib/api/session-kind';

export interface AccountantMe {
  full_name: string;
  email: string;
  tenants: AccountantTenant[];
}

interface AccountantAuthState {
  user: AccountantMe | null;
  loading: boolean;
  initialized: boolean;
}

interface TokenResponse {
  access_token: string;
  refresh_token: string;
}

function createAccountantAuthStore() {
  const { subscribe, set, update } = writable<AccountantAuthState>({
    user: null,
    loading: false,
    initialized: false,
  });

  /** Login com e-mail e senha. Lança em caso de falha. */
  async function login(email: string, password: string): Promise<void> {
    update((s) => ({ ...s, loading: true }));
    try {
      const tokens = await accountantApi.post<TokenResponse>(
        '/api/v1/admin/auth/accountant/login',
        { email, password },
      );
      setAccountantAccessToken(tokens.access_token);
      setAccountantRefreshToken(tokens.refresh_token);
      setSessionKind('accountant');

      const me = await accountantApi.get<AccountantMe>('/api/v1/admin/auth/accountant/me');
      setAccountantTenants(me.tenants ?? []);
      update((s) => ({ ...s, user: me, loading: false, initialized: true }));
    } catch (err) {
      update((s) => ({ ...s, loading: false }));
      throw err;
    }
  }

  /**
   * Restaura a sessão a partir dos tokens em sessionStorage.
   * Retorna true se restaurou com sucesso. Em falha, limpa tudo.
   */
  async function init(): Promise<boolean> {
    if (!getAccountantAccessToken()) {
      // Sem token — garante que kind stale não fique pendurado
      clearAccountantTokens();
      setSessionKind(null);
      update((s) => ({ ...s, user: null, loading: false, initialized: true }));
      return false;
    }
    update((s) => ({ ...s, loading: true }));
    try {
      // accountantApi já faz refresh automático em 401
      const me = await accountantApi.get<AccountantMe>('/api/v1/admin/auth/accountant/me');
      setAccountantTenants(me.tenants ?? []);
      setSessionKind('accountant');
      update((s) => ({ ...s, user: me, loading: false, initialized: true }));
      return true;
    } catch {
      clearAccountantTokens();
      setSessionKind(null);
      update((s) => ({ ...s, user: null, loading: false, initialized: true }));
      return false;
    }
  }

  /** Logout: notifica backend pra blacklistar tokens (sem isso, token roubado
   *  vale até a expiração natural), limpa tokens e kind da aba atual. */
  function logout(): void {
    notifyAccountantLogout();  // best-effort, lê tokens ANTES do clear
    clearAccountantTokens();
    setSessionKind(null);
    set({ user: null, loading: false, initialized: true });
  }

  return { subscribe, login, init, logout };
}

export const accountantAuthStore = createAccountantAuthStore();

export const accountantUser = derived(accountantAuthStore, ($s) => $s.user);
export const accountantInitialized = derived(accountantAuthStore, ($s) => $s.initialized);
