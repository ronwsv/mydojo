/**
 * Cliente HTTP isolado para o Painel Super-Admin.
 * Mantém tokens separados dos tokens de staff/aluno para evitar colisão.
 *
 * Access token: memória; Refresh token: sessionStorage (isolado por aba —
 * impede cruzamento de sessão com o portal do contador entre abas).
 */
import { browser } from '$app/environment';
import { goto } from '$app/navigation';
import { API_BASE_URL, ApiError } from './client';

const REFRESH_KEY = 'admin_refresh_token';

let _adminAccessToken: string | null = null;

export function setAdminAccessToken(token: string | null): void {
  _adminAccessToken = token;
}

export function getAdminAccessToken(): string | null {
  return _adminAccessToken;
}

export function getAdminRefreshToken(): string | null {
  if (!browser) return null;
  return sessionStorage.getItem(REFRESH_KEY);
}

export function setAdminRefreshToken(token: string | null): void {
  if (!browser) return;
  if (token) {
    sessionStorage.setItem(REFRESH_KEY, token);
  } else {
    sessionStorage.removeItem(REFRESH_KEY);
  }
}

export function clearAdminTokens(): void {
  _adminAccessToken = null;
  setAdminRefreshToken(null);
}

/**
 * Notifica o backend sobre logout do super-admin — adiciona access/refresh
 * à blacklist Redis. Best-effort com `keepalive: true`. Ver
 * notifyLogout() em client.ts para racional completo.
 */
export function notifyAdminLogout(): void {
  if (!browser) return;
  const access = _adminAccessToken;
  const refresh = getAdminRefreshToken();
  if (!access && !refresh) return;
  try {
    fetch(`${API_BASE_URL}/api/v1/admin/auth/logout`, {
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
// Refresh silencioso
// ---------------------------------------------------------------------------

// Resultado do refresh:
//   'ok'          — novo access_token obtido.
//   'rejected'    — servidor rejeitou o refresh_token (vencido/revogado) ou
//                   não há token; tokens limpos, usuário deve re-logar.
//   'unavailable' — erro de rede ou 5xx. Tokens PRESERVADOS pra não deslogar
//                   o admin num glitch transitório; chamador exibe erro.
export type RefreshResult = 'ok' | 'rejected' | 'unavailable';

let _adminRefreshPromise: Promise<RefreshResult> | null = null;

async function _doAdminRefresh(): Promise<RefreshResult> {
  const refreshToken = getAdminRefreshToken();
  if (!refreshToken) return 'rejected';  // não há sessão pra restaurar

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/admin/auth/refresh`, {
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
    clearAdminTokens();
    return 'rejected';
  }

  // 5xx = problema do servidor; preserva tokens pra retry futuro
  if (response.status >= 500) {
    return 'unavailable';
  }

  if (!response.ok) {
    // Outros 4xx: request inválido por algum motivo → trata como rejeitado
    clearAdminTokens();
    return 'rejected';
  }

  try {
    const data: { access_token: string; refresh_token: string } = await response.json();
    setAdminAccessToken(data.access_token);
    setAdminRefreshToken(data.refresh_token);
    return 'ok';
  } catch {
    return 'unavailable';  // body corrompido — não desloga
  }
}

function refreshAdminToken(): Promise<RefreshResult> {
  if (!_adminRefreshPromise) {
    _adminRefreshPromise = _doAdminRefresh().finally(() => {
      _adminRefreshPromise = null;
    });
  }
  return _adminRefreshPromise;
}

// ---------------------------------------------------------------------------
// Fetch principal
// ---------------------------------------------------------------------------

export async function adminFetch<T>(
  path: string,
  options: RequestInit = {},
  _retry = true,
): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  };

  if (_adminAccessToken) {
    headers['Authorization'] = `Bearer ${_adminAccessToken}`;
  }

  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });

  if (response.status === 401 && _retry) {
    const hadToken = _adminAccessToken !== null;

    if (!hadToken) {
      let message = 'Credenciais inválidas.';
      try {
        const body = await response.json();
        if (typeof body.detail === 'string') message = body.detail;
        else if (Array.isArray(body.detail)) message = body.detail.map((e: any) => e.msg ?? String(e)).join('; ');
        else if (body.detail) message = String(body.detail);
      } catch { /* ignora */ }
      throw new ApiError(401, message);
    }

    const result = await refreshAdminToken();
    if (result === 'ok') {
      return adminFetch<T>(path, options, false);
    }
    if (result === 'unavailable') {
      // Rede instável ou 5xx — preserva sessão e deixa o chamador tratar
      throw new ApiError(0, 'Servidor indisponível. Tente novamente em instantes.');
    }
    // 'rejected' — refresh token inválido; desloga
    clearAdminTokens();
    if (browser) {
      goto('/admin/login');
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

export const adminApi = {
  get: <T>(path: string) => adminFetch<T>(path, { method: 'GET' }),
  post: <T>(path: string, body?: unknown) =>
    adminFetch<T>(path, { method: 'POST', body: body !== undefined ? JSON.stringify(body) : undefined }),
  patch: <T>(path: string, body?: unknown) =>
    adminFetch<T>(path, { method: 'PATCH', body: body !== undefined ? JSON.stringify(body) : undefined }),
  delete: <T>(path: string) => adminFetch<T>(path, { method: 'DELETE' }),
};
