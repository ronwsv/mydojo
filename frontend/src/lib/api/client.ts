import { browser } from '$app/environment';
import { goto } from '$app/navigation';

// ---------------------------------------------------------------------------
// Gerenciamento de tokens
// Access token: memória (limpo ao fechar a aba — mais seguro contra XSS)
// Refresh token: localStorage (persiste entre sessões)
// ---------------------------------------------------------------------------

let _accessToken: string | null = null;
let _tenantSubdomain: string | null = null;

export function setAccessToken(token: string | null): void {
  _accessToken = token;
}

export function getAccessToken(): string | null {
  return _accessToken;
}

export function setTenantSubdomain(subdomain: string | null): void {
  _tenantSubdomain = subdomain;
}

export function getTenantSubdomain(): string | null {
  return _tenantSubdomain;
}

export function getRefreshToken(): string | null {
  if (!browser) return null;
  return localStorage.getItem('refresh_token');
}

export function setRefreshToken(token: string | null): void {
  if (!browser) return;
  if (token) {
    localStorage.setItem('refresh_token', token);
  } else {
    localStorage.removeItem('refresh_token');
  }
}

export function clearTokens(): void {
  _accessToken = null;
  setRefreshToken(null);
}

/**
 * Notifica o backend sobre logout — adiciona access e refresh à blacklist
 * Redis (PR feat/security-logout-blacklist). Best-effort: fire-and-forget
 * com `keepalive: true` pra sobreviver à navegação que vem logo em seguida.
 * Erros (rede, 5xx) são engolidos — o storage será limpo do cliente de
 * qualquer jeito.
 */
export function notifyLogout(): void {
  if (!browser) return;
  const access = _accessToken;
  const refresh = getRefreshToken();
  if (!access && !refresh) return;
  try {
    fetch(`${API_BASE_URL}/api/v1/auth/logout`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(access ? { Authorization: `Bearer ${access}` } : {}),
      },
      body: JSON.stringify({ refresh_token: refresh ?? null }),
      keepalive: true,
    }).catch(() => {});
  } catch {
    // ignore — best-effort
  }
}

// ---------------------------------------------------------------------------
// Erro tipado de API
// ---------------------------------------------------------------------------

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    // `detail` cru do FastAPI (no 422 é a lista { loc, msg, type }) — permite
    // mostrar o erro ao lado do campo. Ver fieldErrors().
    public readonly detail?: unknown,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

/**
 * Erros de validação por campo de um 422 do FastAPI: { nome_do_campo: mensagem }.
 * Usa o último item de `loc` (ex.: ["body", "owner_email"] → "owner_email").
 */
export function fieldErrors(detail: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (!Array.isArray(detail)) return out;
  for (const item of detail) {
    const loc = item?.loc;
    const field = Array.isArray(loc) ? loc[loc.length - 1] : undefined;
    if (typeof field === 'string' && typeof item?.msg === 'string' && !(field in out)) {
      out[field] = item.msg;
    }
  }
  return out;
}

// ---------------------------------------------------------------------------
// Assinatura bloqueada (trial vencido / escola INACTIVE)
// ---------------------------------------------------------------------------

// Telas que a escola bloqueada ainda pode abrir (espelha _BLOCKED_ALLOWED no
// backend: core/middleware.py). Fora delas, qualquer 402 manda p/ /app/upgrade.
export const BLOCKED_ALLOWED_ROUTES = ['/app/upgrade', '/app/settings', '/app/support'];

function redirectToUpgrade(): void {
  if (!browser) return;
  const path = window.location.pathname;
  if (!path.startsWith('/app')) return;
  if (BLOCKED_ALLOWED_ROUTES.some((r) => path.startsWith(r))) return;
  goto('/app/upgrade');
}

// ---------------------------------------------------------------------------
// URL base
// ---------------------------------------------------------------------------

const runtimeDefaultApiBase = browser
  ? `${window.location.protocol}//${window.location.hostname}:8020`
  : 'http://localhost:8020';

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? runtimeDefaultApiBase;

// ---------------------------------------------------------------------------
// Renovação silenciosa de access token
// ---------------------------------------------------------------------------

// Resultado do refresh:
//   'ok'          — novo access_token obtido
//   'rejected'    — servidor rejeitou o refresh_token (token vencido/revogado).
//                   Tokens são limpos; usuário deve re-logar.
//   'unavailable' — erro de rede ou 5xx. Tokens PRESERVADOS pra não deslogar
//                   o usuário em glitches transitórios; chamador exibe erro.
export type RefreshResult = 'ok' | 'rejected' | 'unavailable';

// Envelope genérico para respostas paginadas (backend: app/schemas/pagination.py).
export type Page<T> = {
  items: T[];
  total: number;
  skip: number;
  limit: number;
};

let _refreshPromise: Promise<RefreshResult> | null = null;

async function _doRefresh(): Promise<RefreshResult> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) return 'rejected';  // não há sessão pra restaurar

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
  } catch {
    // TypeError do fetch = rede caiu / DNS / timeout antes da resposta
    return 'unavailable';
  }

  // 401/403 do servidor = token efetivamente inválido → desloga
  if (response.status === 401 || response.status === 403) {
    clearTokens();
    return 'rejected';
  }

  // 5xx = problema do servidor; preserva tokens pra retry futuro
  if (response.status >= 500) {
    return 'unavailable';
  }

  if (!response.ok) {
    // Outros 4xx: trata como rejeitado (request inválido por algum motivo)
    clearTokens();
    return 'rejected';
  }

  try {
    const data: { access_token: string; refresh_token: string } = await response.json();
    setAccessToken(data.access_token);
    setRefreshToken(data.refresh_token);
    return 'ok';
  } catch {
    return 'unavailable';  // body corrompido — não desloga
  }
}

/** Evita múltiplas chamadas simultâneas de refresh (race condition). */
function refreshAccessToken(): Promise<RefreshResult> {
  if (!_refreshPromise) {
    _refreshPromise = _doRefresh().finally(() => {
      _refreshPromise = null;
    });
  }
  return _refreshPromise;
}

// ---------------------------------------------------------------------------
// Função principal de fetch
// ---------------------------------------------------------------------------

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  _retry = true,
): Promise<T> {
  const isFormData = options.body instanceof FormData;
  const headers: Record<string, string> = {
    // FormData: deixa o browser definir Content-Type com boundary automaticamente
    ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
    ...(options.headers as Record<string, string>),
  };

  if (_accessToken) {
    headers['Authorization'] = `Bearer ${_accessToken}`;
  }

  if (_tenantSubdomain) {
    headers['X-Tenant-Subdomain'] = _tenantSubdomain;
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  // Token expirado — tenta renovar e repetir
  if (response.status === 401 && _retry) {
    const hadToken = _accessToken !== null;

    // Sem token: chamada não-autenticada (ex: login). Lê o body e lança normalmente.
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

    const result = await refreshAccessToken();
    if (result === 'ok') {
      return apiFetch<T>(path, options, false);
    }
    if (result === 'unavailable') {
      // Rede instável ou 5xx — preserva sessão e deixa o chamador tratar
      throw new ApiError(0, 'Servidor indisponível. Tente novamente em instantes.');
    }
    // 'rejected'
    clearTokens();
    if (browser) {
      goto('/login');
      return new Promise<T>(() => {});
    }
    throw new ApiError(401, 'Sessão expirada. Faça login novamente.');
  }

  if (!response.ok) {
    let message = 'Erro na requisição';
    let detail: unknown;
    try {
      const body = await response.json();
      detail = body.detail;
      if (response.status === 402) {  // middleware (code=subscription_required) ou deps.get_current_user
        redirectToUpgrade();
      }
      if (typeof body.detail === 'string') {
        message = body.detail;
      } else if (Array.isArray(body.detail)) {
        // FastAPI 422: detail é array de { loc, msg, type }
        message = body.detail.map((e: any) => e.msg ?? String(e)).join('; ');
      } else if (body.detail) {
        message = String(body.detail);
      }
      if (response.status >= 500 && typeof body.error_id === 'string') {
        message += ` (código ${body.error_id})`;  // o usuário informa no suporte
      }
    } catch {
      /* ignora erro de parse */
    }
    throw new ApiError(response.status, message, detail);
  }

  // 204 No Content — sem body
  if (response.status === 204) return undefined as T;

  return response.json() as Promise<T>;
}

// ---------------------------------------------------------------------------
// Fetch que retorna Blob (para downloads de arquivo)
// ---------------------------------------------------------------------------

export async function apiFetchBlob(
  path: string,
  options: RequestInit = {},
  _retry = true,
): Promise<{ blob: Blob; filename: string }> {
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };

  if (_accessToken) {
    headers['Authorization'] = `Bearer ${_accessToken}`;
  }

  if (_tenantSubdomain) {
    headers['X-Tenant-Subdomain'] = _tenantSubdomain;
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401 && _retry) {
    const hadToken = _accessToken !== null;
    const result = await refreshAccessToken();
    if (result === 'ok') {
      return apiFetchBlob(path, options, false);
    }
    if (result === 'unavailable') {
      throw new ApiError(0, 'Servidor indisponível. Tente novamente em instantes.');
    }
    clearTokens();
    if (browser && hadToken) {
      goto('/login');
      return new Promise<{ blob: Blob; filename: string }>(() => {});
    }
    throw new ApiError(401, 'Sessão expirada. Faça login novamente.');
  }

  if (!response.ok) {
    let message = 'Erro na requisição';
    try {
      const body = await response.json();
      if (response.status === 402) {  // middleware (code=subscription_required) ou deps.get_current_user
        redirectToUpgrade();
      }
      if (typeof body.detail === 'string') {
        message = body.detail;
      } else if (Array.isArray(body.detail)) {
        message = body.detail.map((e: any) => e.msg ?? String(e)).join('; ');
      } else if (body.detail) {
        message = String(body.detail);
      }
      if (response.status >= 500 && typeof body.error_id === 'string') {
        message += ` (código ${body.error_id})`;  // o usuário informa no suporte
      }
    } catch { /* ignora */ }
    throw new ApiError(response.status, message);
  }

  // O backend manda a forma estendida da RFC 5987 quando o nome tem acento ou
  // espaço: `filename*=utf-8''Contrato%20Assinado.pdf`. A regex antiga só
  // conhecia `filename="..."`, e num header desses ela casava com o lixo
  // inteiro (`*=utf-8''Contrato%20...`), virando nome de arquivo. Tenta a
  // forma estendida primeiro, decodifica, e só então cai na simples.
  const disposition = response.headers.get('Content-Disposition') ?? '';
  let filename = 'download';

  const estendido = disposition.match(/filename\*=(?:utf-8|UTF-8)''([^;]+)/);
  if (estendido) {
    try {
      filename = decodeURIComponent(estendido[1].trim());
    } catch {
      filename = estendido[1].trim();
    }
  } else {
    const simples = disposition.match(/filename="([^"]+)"|filename=([^;]+)/);
    const bruto = simples?.[1] ?? simples?.[2];
    if (bruto) filename = bruto.trim();
  }

  return { blob: await response.blob(), filename };
}

// ---------------------------------------------------------------------------
// Métodos de conveniência
// ---------------------------------------------------------------------------

export const api = {
  get: <T>(path: string, options?: RequestInit) =>
    apiFetch<T>(path, { ...options, method: 'GET' }),

  post: <T>(path: string, body?: unknown, options?: RequestInit) =>
    apiFetch<T>(path, {
      ...options,
      method: 'POST',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),

  put: <T>(path: string, body?: unknown, options?: RequestInit) =>
    apiFetch<T>(path, {
      ...options,
      method: 'PUT',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),

  patch: <T>(path: string, body?: unknown, options?: RequestInit) =>
    apiFetch<T>(path, {
      ...options,
      method: 'PATCH',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),

  del: <T>(path: string, options?: RequestInit) =>
    apiFetch<T>(path, { ...options, method: 'DELETE' }),

  upload: <T>(path: string, body: FormData, options?: RequestInit) =>
    apiFetch<T>(path, { ...options, method: 'POST', body }),
};
