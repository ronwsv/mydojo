import { API_BASE_URL, ApiError } from './client';
import { browser } from '$app/environment';

// ---------------------------------------------------------------------------
// Token do aluno — armazenado separado do token de staff
// ---------------------------------------------------------------------------

const STUDENT_ACCESS_KEY  = 'student_access_token';
const STUDENT_REFRESH_KEY = 'student_refresh_token';
const STUDENT_SUBDOMAIN_KEY = 'student_subdomain';

export function getStudentAccessToken(): string | null {
  if (!browser) return null;
  return sessionStorage.getItem(STUDENT_ACCESS_KEY);
}
export function setStudentAccessToken(t: string | null) {
  if (!browser) return;
  if (t) sessionStorage.setItem(STUDENT_ACCESS_KEY, t);
  else sessionStorage.removeItem(STUDENT_ACCESS_KEY);
}
export function getStudentRefreshToken(): string | null {
  if (!browser) return null;
  return localStorage.getItem(STUDENT_REFRESH_KEY);
}
export function setStudentRefreshToken(t: string | null) {
  if (!browser) return;
  if (t) localStorage.setItem(STUDENT_REFRESH_KEY, t);
  else localStorage.removeItem(STUDENT_REFRESH_KEY);
}
export function clearStudentTokens() {
  setStudentAccessToken(null);
  setStudentRefreshToken(null);
  if (browser) localStorage.removeItem(STUDENT_SUBDOMAIN_KEY);
}

/**
 * Notifica o backend sobre logout do aluno — adiciona access/refresh à
 * blacklist Redis. Best-effort com `keepalive: true`. Ver notifyLogout()
 * em client.ts para racional completo.
 *
 * IMPORTANTE: chamar ANTES de clearStudentTokens(), porque depende dos
 * tokens estarem ainda em storage pra extrair access/refresh.
 */
export function notifyStudentLogout(): void {
  if (!browser) return;
  const access = getStudentAccessToken();
  const refresh = getStudentRefreshToken();
  if (!access && !refresh) return;
  try {
    fetch(`${API_BASE_URL}/api/v1/student-portal/auth/logout`, {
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
export function saveStudentSubdomain(s: string) {
  if (browser) localStorage.setItem(STUDENT_SUBDOMAIN_KEY, s);
}
export function getSavedStudentSubdomain(): string | null {
  if (!browser) return null;
  return localStorage.getItem(STUDENT_SUBDOMAIN_KEY);
}

// ---------------------------------------------------------------------------
// Tipos
// ---------------------------------------------------------------------------

export interface StudentTokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface StudentPortalProfileRead {
  id: number;
  full_name: string;
  email: string | null;
  phone: string | null;
  avatar_url: string | null;
  language: string;
  level: string;
  contract_type: string;
  status: string;
  start_date: string | null;
  tenant_id: number;
  last_login: string | null;
}

export interface StudentPortalLesson {
  id: number;
  scheduled_at: string;
  duration_minutes: number;
  lesson_type: string;
  status: string;
  online_link: string | null;
  notes: string | null;
}

export interface StudentPortalInvoice {
  id: number;
  amount: number;
  due_date: string;
  status: string;
  reference_month: string | null;
  paid_at: string | null;
  paid_amount: number | null;
  asaas_invoice_url: string | null;
  asaas_pix_copy_paste: string | null;
  asaas_pix_qrcode: string | null;
  created_at: string;
}

export interface StudentPortalNote {
  id: number;
  content: string;
  tags: string | null;
  lesson_date: string | null;
  created_at: string;
}

// ---------------------------------------------------------------------------
// Fetch autenticado para o aluno
// ---------------------------------------------------------------------------

let _studentRefreshPromise: Promise<boolean> | null = null;

async function _doStudentRefresh(subdomain: string): Promise<boolean> {
  const refreshToken = getStudentRefreshToken();
  if (!refreshToken) return false;
  try {
    const response = await fetch(`${API_BASE_URL}/api/v1/student-portal/auth/refresh`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Tenant-Subdomain': subdomain,
      },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!response.ok) { clearStudentTokens(); return false; }
    const data: StudentTokenResponse = await response.json();
    setStudentAccessToken(data.access_token);
    setStudentRefreshToken(data.refresh_token);
    return true;
  } catch {
    clearStudentTokens();
    return false;
  }
}

function studentRefresh(subdomain: string): Promise<boolean> {
  if (!_studentRefreshPromise) {
    _studentRefreshPromise = _doStudentRefresh(subdomain).finally(() => {
      _studentRefreshPromise = null;
    });
  }
  return _studentRefreshPromise;
}

export async function studentFetch<T>(
  subdomain: string,
  path: string,
  options: RequestInit = {},
  _retry = true,
): Promise<T> {
  const accessToken = getStudentAccessToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    'X-Tenant-Subdomain': subdomain,
    ...(options.headers as Record<string, string>),
  };
  if (accessToken) headers['Authorization'] = `Bearer ${accessToken}`;

  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });

  if (response.status === 401 && _retry) {
    const refreshed = await studentRefresh(subdomain);
    if (refreshed) return studentFetch<T>(subdomain, path, options, false);
    clearStudentTokens();
    throw new ApiError(401, 'Sessão expirada. Faça login novamente.');
  }

  if (!response.ok) {
    let message = 'Erro na requisição';
    try { const body = await response.json(); message = body.detail ?? message; } catch { /* */ }
    throw new ApiError(response.status, message);
  }

  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

// ---------------------------------------------------------------------------
// API pública (sem auth) — com X-Tenant-Subdomain
// ---------------------------------------------------------------------------

export async function fetchPublicSite(subdomain: string, authToken?: string | null) {
  const headers: Record<string, string> = { 'X-Tenant-Subdomain': subdomain };
  if (authToken) headers['Authorization'] = `Bearer ${authToken}`;
  const response = await fetch(`${API_BASE_URL}/api/v1/site/public`, { headers });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(response.status, body.detail ?? 'Escola não encontrada.');
  }
  return response.json();
}

// ---------------------------------------------------------------------------
// Auth do aluno
// ---------------------------------------------------------------------------

export async function studentLogin(subdomain: string, email: string, password: string): Promise<StudentPortalProfileRead> {
  const response = await fetch(`${API_BASE_URL}/api/v1/student-portal/auth/login`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Tenant-Subdomain': subdomain,
    },
    body: JSON.stringify({ email, password }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(response.status, body.detail ?? 'Erro ao fazer login.');
  }
  const tokens: StudentTokenResponse = await response.json();
  setStudentAccessToken(tokens.access_token);
  setStudentRefreshToken(tokens.refresh_token);
  saveStudentSubdomain(subdomain);
  // Busca perfil
  return studentFetch<StudentPortalProfileRead>(subdomain, '/api/v1/student-portal/me');
}

// ---------------------------------------------------------------------------
// Endpoints autenticados
// ---------------------------------------------------------------------------

export const getStudentProfile = (subdomain: string) =>
  studentFetch<StudentPortalProfileRead>(subdomain, '/api/v1/student-portal/me');

export const updateStudentProfile = (subdomain: string, body: { phone?: string; avatar_url?: string; email?: string }) =>
  studentFetch<StudentPortalProfileRead>(subdomain, '/api/v1/student-portal/me', {
    method: 'PATCH',
    body: JSON.stringify(body),
  });

export const changeStudentPassword = (subdomain: string, body: { current_password: string; new_password: string }) =>
  studentFetch<void>(subdomain, '/api/v1/student-portal/me/change-password', {
    method: 'POST',
    body: JSON.stringify(body),
  });

export const getStudentLessons = (subdomain: string) =>
  studentFetch<StudentPortalLesson[]>(subdomain, '/api/v1/student-portal/lessons');

export const getStudentInvoices = (subdomain: string) =>
  studentFetch<StudentPortalInvoice[]>(subdomain, '/api/v1/student-portal/invoices');

export const getStudentNotes = (subdomain: string) =>
  studentFetch<StudentPortalNote[]>(subdomain, '/api/v1/student-portal/notes');

export interface StudentPortalMaterial {
  id: number;
  title: string;
  url: string;
  description: string | null;
  created_at: string;
  // Nota: created_by e student_id são intencionalmente omitidos — use StudentMaterial de students.ts para o lado staff
}

export const getStudentMaterials = (subdomain: string) =>
  studentFetch<StudentPortalMaterial[]>(subdomain, '/api/v1/student-portal/materials');

// ---------------------------------------------------------------------------
// Contratos do aluno
// ---------------------------------------------------------------------------

export interface StudentPortalContract {
  id: number;
  title: string;
  status: 'sent' | 'signed' | 'active' | 'cancelled' | 'expired';
  contract_type: string;
  monthly_value: number | null;
  lesson_value: number | null;
  valid_from: string;
  valid_until: string | null;
  sign_url: string | null;
  signed_at: string | null;
  created_at: string;
}

export const getStudentContracts = (subdomain: string) =>
  studentFetch<StudentPortalContract[]>(subdomain, '/api/v1/student-portal/contracts');
