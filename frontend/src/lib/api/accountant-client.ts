/**
 * Cliente HTTP isolado para o Portal do Contador da Plataforma.
 *
 * Espelha admin-client.ts. Diferenças:
 *  - Tokens vivem em sessionStorage (isolado por aba) — impede cruzamento de
 *    sessão com o painel super-admin quando ambos abertos no mesmo navegador.
 *  - access E refresh em sessionStorage: o contador não tem store que reidrate
 *    o access token, então ele precisa sobreviver a reload da própria aba.
 */
import { browser } from '$app/environment';
import { goto } from '$app/navigation';
import { API_BASE_URL, ApiError } from './client';

const ACCESS_KEY = 'accountant_platform_access_token';
const REFRESH_KEY = 'accountant_platform_refresh_token';
const TENANTS_KEY = 'accountant_tenants';

// ---------------------------------------------------------------------------
// Tokens (sessionStorage)
// ---------------------------------------------------------------------------

export function getAccountantAccessToken(): string | null {
  if (!browser) return null;
  return sessionStorage.getItem(ACCESS_KEY);
}

export function setAccountantAccessToken(token: string | null): void {
  if (!browser) return;
  if (token) sessionStorage.setItem(ACCESS_KEY, token);
  else sessionStorage.removeItem(ACCESS_KEY);
}

export function getAccountantRefreshToken(): string | null {
  if (!browser) return null;
  return sessionStorage.getItem(REFRESH_KEY);
}

export function setAccountantRefreshToken(token: string | null): void {
  if (!browser) return;
  if (token) sessionStorage.setItem(REFRESH_KEY, token);
  else sessionStorage.removeItem(REFRESH_KEY);
}

export interface AccountantTenant {
  tenant_id: number;
  tenant_name: string;
  is_active: boolean;
}

export function getAccountantTenants(): AccountantTenant[] {
  if (!browser) return [];
  try {
    return JSON.parse(sessionStorage.getItem(TENANTS_KEY) ?? '[]');
  } catch {
    return [];
  }
}

export function setAccountantTenants(tenants: AccountantTenant[] | null): void {
  if (!browser) return;
  if (tenants) sessionStorage.setItem(TENANTS_KEY, JSON.stringify(tenants));
  else sessionStorage.removeItem(TENANTS_KEY);
}

export function clearAccountantTokens(): void {
  setAccountantAccessToken(null);
  setAccountantRefreshToken(null);
  setAccountantTenants(null);
}

/**
 * Notifica o backend sobre logout do contador — adiciona access/refresh
 * à blacklist Redis. Best-effort com `keepalive: true`. Ver
 * notifyLogout() em client.ts para racional completo.
 */
export function notifyAccountantLogout(): void {
  if (!browser) return;
  const access = getAccountantAccessToken();
  const refresh = getAccountantRefreshToken();
  if (!access && !refresh) return;
  try {
    fetch(`${API_BASE_URL}/api/v1/admin/auth/accountant/logout`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(access ? { Authorization: `Bearer ${access}` } : {}),
      },
      body: JSON.stringify({ refresh_token: refresh ?? null }),
      keepalive: true,
    }).catch(() => {});
  } catch {
    // ignore
  }
}

// ---------------------------------------------------------------------------
// Refresh silencioso (dedup de promise concorrente)
// ---------------------------------------------------------------------------

// Resultado do refresh:
//   'ok'          — novo access_token obtido.
//   'rejected'    — servidor rejeitou o refresh_token (vencido/revogado) ou
//                   não há token; tokens limpos, usuário deve re-logar.
//   'unavailable' — erro de rede ou 5xx. Tokens PRESERVADOS pra não deslogar
//                   o contador num glitch transitório; chamador exibe erro.
export type RefreshResult = 'ok' | 'rejected' | 'unavailable';

let _accountantRefreshPromise: Promise<RefreshResult> | null = null;

async function _doAccountantRefresh(): Promise<RefreshResult> {
  const refreshToken = getAccountantRefreshToken();
  if (!refreshToken) return 'rejected';  // não há sessão pra restaurar

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/admin/auth/accountant/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
  } catch {
    // TypeError do fetch = rede caiu / DNS / timeout antes da resposta
    return 'unavailable';
  }

  // 401/403 = refresh token efetivamente inválido → desloga
  if (response.status === 401 || response.status === 403) {
    clearAccountantTokens();
    return 'rejected';
  }

  // 5xx = problema do servidor; preserva tokens pra retry futuro
  if (response.status >= 500) {
    return 'unavailable';
  }

  if (!response.ok) {
    // Outros 4xx: request inválido por algum motivo → trata como rejeitado
    clearAccountantTokens();
    return 'rejected';
  }

  try {
    const data: { access_token: string; refresh_token: string } = await response.json();
    setAccountantAccessToken(data.access_token);
    setAccountantRefreshToken(data.refresh_token);
    return 'ok';
  } catch {
    return 'unavailable';  // body corrompido — não desloga
  }
}

function refreshAccountantToken(): Promise<RefreshResult> {
  if (!_accountantRefreshPromise) {
    _accountantRefreshPromise = _doAccountantRefresh().finally(() => {
      _accountantRefreshPromise = null;
    });
  }
  return _accountantRefreshPromise;
}

// ---------------------------------------------------------------------------
// Fetch principal
// ---------------------------------------------------------------------------

export async function accountantFetch<T>(
  path: string,
  options: RequestInit = {},
  _retry = true,
): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  };

  const token = getAccountantAccessToken();
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });

  if (response.status === 401 && _retry) {
    const hadToken = token !== null;

    if (!hadToken) {
      // Chamada não-autenticada (ex: login) — lê o body e lança normalmente.
      let message = 'Credenciais inválidas.';
      try {
        const body = await response.json();
        if (typeof body.detail === 'string') message = body.detail;
        else if (Array.isArray(body.detail)) message = body.detail.map((e: any) => e.msg ?? String(e)).join('; ');
        else if (body.detail) message = String(body.detail);
      } catch { /* ignora */ }
      throw new ApiError(401, message);
    }

    const result = await refreshAccountantToken();
    if (result === 'ok') {
      return accountantFetch<T>(path, options, false);
    }
    if (result === 'unavailable') {
      // Rede instável ou 5xx — preserva sessão e deixa o chamador tratar
      throw new ApiError(0, 'Servidor indisponível. Tente novamente em instantes.');
    }
    // 'rejected' — refresh token inválido; desloga
    clearAccountantTokens();
    if (browser) {
      goto('/admin/contador/login');
      return new Promise<T>(() => {});
    }
    throw new ApiError(401, 'Sessão expirada. Faça login novamente.');
  }

  if (!response.ok) {
    let message = 'Erro na requisição';
    try {
      const body = await response.json();
      if (typeof body.detail === 'string') message = body.detail;
      else if (Array.isArray(body.detail))
        message = body.detail.map((e: any) => e.msg ?? String(e)).join('; ');
      else if (body.detail) message = String(body.detail);
    } catch { /* ignora */ }
    throw new ApiError(response.status, message);
  }

  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const accountantApi = {
  get: <T>(path: string) => accountantFetch<T>(path, { method: 'GET' }),
  post: <T>(path: string, body?: unknown) =>
    accountantFetch<T>(path, { method: 'POST', body: body !== undefined ? JSON.stringify(body) : undefined }),
  patch: <T>(path: string, body?: unknown) =>
    accountantFetch<T>(path, { method: 'PATCH', body: body !== undefined ? JSON.stringify(body) : undefined }),
  delete: <T>(path: string) => accountantFetch<T>(path, { method: 'DELETE' }),
};
