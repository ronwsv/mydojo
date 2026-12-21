import { derived, writable } from 'svelte/store';
import { adminLogin, adminInitFromRefreshToken, adminLogout, type AdminMe } from '$lib/api/admin';
import { clearAdminTokens } from '$lib/api/admin-client';

interface AdminAuthState {
  user: AdminMe | null;
  loading: boolean;
  initialized: boolean;
}

function createAdminAuthStore() {
  const { subscribe, set, update } = writable<AdminAuthState>({
    user: null,
    loading: false,
    initialized: false,
  });

  async function login(email: string, password: string, totpCode?: string): Promise<void> {
    update((s) => ({ ...s, loading: true }));
    try {
      const user = await adminLogin(email, password, totpCode);
      update((s) => ({ ...s, user, loading: false, initialized: true }));
    } catch (err) {
      update((s) => ({ ...s, loading: false }));
      throw err;
    }
  }

  async function init(): Promise<boolean> {
    update((s) => ({ ...s, loading: true }));
    try {
      const user = await adminInitFromRefreshToken();
      update((s) => ({ ...s, user, loading: false, initialized: true }));
      return user !== null;
    } catch {
      clearAdminTokens();
      update((s) => ({ ...s, user: null, loading: false, initialized: true }));
      return false;
    }
  }

  function logout(): void {
    adminLogout();
    set({ user: null, loading: false, initialized: true });
  }

  return { subscribe, login, init, logout };
}

export const adminAuthStore = createAdminAuthStore();

export const adminUser = derived(adminAuthStore, ($s) => $s.user);
export const isAdminAuthenticated = derived(adminAuthStore, ($s) => $s.user !== null);
export const adminInitialized = derived(adminAuthStore, ($s) => $s.initialized);
