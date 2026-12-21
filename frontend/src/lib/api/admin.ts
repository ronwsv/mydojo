import { adminApi, adminFetch, setAdminAccessToken, setAdminRefreshToken, getAdminRefreshToken, getAdminAccessToken, clearAdminTokens, notifyAdminLogout } from './admin-client';
import { getSessionKind, setSessionKind } from './session-kind';
import { clearAccountantTokens } from './accountant-client';
import { API_BASE_URL, ApiError } from './client';

// Marca o tipo de sessão admin ativa (sessionStorage, isolado por aba).
// Lido pelo /admin/+layout.svelte para escolher entre painel super-admin e
// portal contador. Limpamos no logout/init falho para evitar estado stale.
function setAdminKind(kind: 'superadmin' | null): void {
  setSessionKind(kind);
}

// ---------------------------------------------------------------------------
// Tipos
// ---------------------------------------------------------------------------

export interface AdminMe {
  id: number;
  email: string;
  full_name: string;
  role: string;
  split_percent: number;
}

export interface TenantAdminSummary {
  id: number;
  name: string;
  subdomain: string;
  contact_email: string;
  phone: string | null;
  plan: string;
  subscription_status: string;
  trial_ends_at: string | null;
  is_active: boolean;
  created_at: string;
  student_count: number;
  user_count: number;
  mrr_contribution: number;
  last_payment_status: string | null;
  next_billing_date: string | null;
  billing_exempt: boolean;
}

export interface UserAdminSummary {
  id: number;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  last_login: string | null;
  created_at: string;
  tenant_id: number | null;
  tenant_name: string | null;
}

export interface PlatformPaymentRead {
  id: number;
  tenant_id: number;
  tenant_name: string | null;
  amount: number;
  plan: string;
  reference_month: string;
  status: string;
  paid_at: string | null;
  created_at: string;
  asaas_invoice_url: string | null;
}

export interface TenantAdminDetail extends TenantAdminSummary {
  logo_url: string | null;
  razao_social: string | null;
  cnpj: string | null;
  address_city: string | null;
  address_state: string | null;
  asaas_customer_id: string | null;
  asaas_subscription_id: string | null;
  last_payment_at: string | null;
  contract_count: number;
  invoice_count: number;
  users: UserAdminSummary[];
  recent_payments: PlatformPaymentRead[];
}

export interface OwnerShare {
  name: string;
  email: string;
  split_percent: number;
  mrr_share: number;
  arr_share: number;
}

export interface AdminDashboard {
  total_tenants: number;
  active_tenants: number;
  tenants_by_status: { trial: number; active: number; inactive: number; cancelled: number };
  tenants_by_plan: { basic: number; standard: number; pro: number };
  new_tenants_this_month: number;
  trial_expiring_soon: number;
  mrr: number;
  arr: number;
  owner_shares: OwnerShare[];
  total_students: number;
  total_users: number;
  recent_tenants: TenantAdminSummary[];
}

export interface AdminFinancial {
  mrr: number;
  arr: number;
  owner_shares: OwnerShare[];
  tenants_by_plan: { basic: number; standard: number; pro: number };
  tenants_by_status: { trial: number; active: number; inactive: number; cancelled: number };
  total_platform_payments: number;
  total_confirmed_revenue: number;
  recent_payments: PlatformPaymentRead[];
}

// ---------------------------------------------------------------------------
// Auth
// ---------------------------------------------------------------------------

// Sinaliza ao chamador que o backend pediu o segundo fator. Frontend
// alterna pra step 2 (input do TOTP) sem limpar a sessão / sem mostrar
// "credenciais inválidas". Carrega email/senha pra reenviar com o code.
export class MfaRequiredError extends Error {
  constructor(public email: string, public password: string) {
    super('MFA requerido.');
    this.name = 'MfaRequiredError';
  }
}

export async function adminLogin(
  email: string,
  password: string,
  totpCode?: string,
): Promise<AdminMe> {
  // Usa fetch direto (não adminFetch) — o adminFetch achata `body.detail` se
  // for dict, perdendo o `code: "mfa_required"` que o backend devolve.
  const body: Record<string, string> = { email, password };
  if (totpCode) body.totp_code = totpCode;
  const response = await fetch(`${API_BASE_URL}/api/v1/admin/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    let payload: any = {};
    try { payload = await response.json(); } catch { /* ignora */ }
    // O backend usa HTTPException(detail={...}) pra MFA — o FastAPI serializa
    // como { detail: { detail, code } }. Detecção do campo aninhado:
    const inner = payload?.detail;
    if (response.status === 401 && inner && typeof inner === 'object' && inner.code === 'mfa_required') {
      throw new MfaRequiredError(email, password);
    }
    const message =
      typeof inner === 'string' ? inner :
      Array.isArray(inner) ? inner.map((e: any) => e.msg ?? String(e)).join('; ') :
      'Credenciais inválidas.';
    throw new ApiError(response.status, message);
  }

  const tokens: { access_token: string; refresh_token: string } = await response.json();

  // Sessão exclusiva por aba: limpa qualquer token de contador residual
  // DESTA aba (sessionStorage é isolado por aba — não afeta outras abas).
  // Evita kind/token divergentes se a aba foi reaproveitada de uma sessão
  // de contador.
  clearAccountantTokens();
  setAdminAccessToken(tokens.access_token);
  setAdminRefreshToken(tokens.refresh_token);
  // Marca o tipo de sessão antes do /me — layout depende disso pra render
  setAdminKind('superadmin');
  return adminApi.get<AdminMe>('/api/v1/admin/auth/me');
}

export async function adminInitFromRefreshToken(): Promise<AdminMe | null> {
  // Defesa em profundidade: se o admin_kind da aba aponta pra "accountant",
  // não restauramos sessão de super-admin. NÃO é redundante — ao duplicar
  // uma aba o navegador copia o sessionStorage, então um admin_refresh_token
  // herdado pode coexistir com kind=accountant; este guard impede que esse
  // token reviva um super-admin numa aba que é de contador.
  if (getSessionKind() === 'accountant') {
    return null;
  }
  const refreshToken = getAdminRefreshToken();
  if (!refreshToken) {
    setAdminKind(null);  // garante que kind stale de sessão antiga seja limpo
    return null;
  }

  try {
    const response = await fetch(`${API_BASE_URL}/api/v1/admin/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });

    if (!response.ok) {
      clearAdminTokens();
      setAdminKind(null);
      return null;
    }

    const tokens: { access_token: string; refresh_token: string } = await response.json();
    setAdminAccessToken(tokens.access_token);
    setAdminRefreshToken(tokens.refresh_token);
    setAdminKind('superadmin');
    return adminApi.get<AdminMe>('/api/v1/admin/auth/me');
  } catch {
    clearAdminTokens();
    setAdminKind(null);
    return null;
  }
}

// Logout completo: notifica backend pra blacklistar tokens (sem isso, token
// roubado vale até a expiração natural), limpa tokens E o admin_kind (que
// sobrevivia entre logins causando redirects bizarros — auditoria #4).
export function adminLogout(): void {
  notifyAdminLogout();  // best-effort, lê tokens ANTES do clear
  clearAdminTokens();
  setAdminKind(null);
}

// ---------------------------------------------------------------------------
// Dashboard
// ---------------------------------------------------------------------------

export const getDashboard = (): Promise<AdminDashboard> =>
  adminApi.get('/api/v1/admin/dashboard');

// ---------------------------------------------------------------------------
// Tenants
// ---------------------------------------------------------------------------

export interface TenantsQuery {
  status?: string;
  plan?: string;
  search?: string;
  active_only?: boolean;
  skip?: number;
  limit?: number;
}

export function getTenants(q: TenantsQuery = {}): Promise<TenantAdminSummary[]> {
  const params = new URLSearchParams();
  if (q.status) params.set('status', q.status);
  if (q.plan) params.set('plan', q.plan);
  if (q.search) params.set('search', q.search);
  if (q.active_only !== undefined) params.set('active_only', String(q.active_only));
  if (q.skip !== undefined) params.set('skip', String(q.skip));
  if (q.limit !== undefined) params.set('limit', String(q.limit));
  const qs = params.toString();
  return adminApi.get(`/api/v1/admin/tenants${qs ? '?' + qs : ''}`);
}

export const getTenant = (id: number): Promise<TenantAdminDetail> =>
  adminApi.get(`/api/v1/admin/tenants/${id}`);

export const updateTenant = (
  id: number,
  payload: { plan?: string; subscription_status?: string; is_active?: boolean; max_students?: number; max_users?: number; billing_exempt?: boolean },
): Promise<TenantAdminDetail> =>
  adminApi.patch(`/api/v1/admin/tenants/${id}`, payload);

export const deleteTenant = (id: number): Promise<void> =>
  adminApi.delete(`/api/v1/admin/tenants/${id}`);

// ---------------------------------------------------------------------------
// Users
// ---------------------------------------------------------------------------

export interface UsersQuery {
  role?: string;
  tenant_id?: number;
  search?: string;
  skip?: number;
  limit?: number;
}

export function getUsers(q: UsersQuery = {}): Promise<UserAdminSummary[]> {
  const params = new URLSearchParams();
  if (q.role) params.set('role', q.role);
  if (q.tenant_id !== undefined) params.set('tenant_id', String(q.tenant_id));
  if (q.search) params.set('search', q.search);
  if (q.skip !== undefined) params.set('skip', String(q.skip));
  if (q.limit !== undefined) params.set('limit', String(q.limit));
  const qs = params.toString();
  return adminApi.get(`/api/v1/admin/users${qs ? '?' + qs : ''}`);
}

// ---------------------------------------------------------------------------
// Financeiro
// ---------------------------------------------------------------------------

export const getFinancial = (): Promise<AdminFinancial> =>
  adminApi.get('/api/v1/admin/financial');

export interface PaymentsQuery {
  tenant_id?: number;
  status?: string;
  skip?: number;
  limit?: number;
}

export function getPlatformPayments(q: PaymentsQuery = {}): Promise<PlatformPaymentRead[]> {
  const params = new URLSearchParams();
  if (q.tenant_id !== undefined) params.set('tenant_id', String(q.tenant_id));
  if (q.status) params.set('status', q.status);
  if (q.skip !== undefined) params.set('skip', String(q.skip));
  if (q.limit !== undefined) params.set('limit', String(q.limit));
  const qs = params.toString();
  return adminApi.get(`/api/v1/admin/platform-payments${qs ? '?' + qs : ''}`);
}

// ---------------------------------------------------------------------------
// Contadores da Plataforma
// ---------------------------------------------------------------------------

export interface PlatformAccountantRead {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  last_login: string | null;
  created_at: string;
}

export interface PlatformAccountantCreate {
  email: string;
  full_name: string;
  password: string;
}

export interface PlatformAccountantUpdate {
  full_name?: string;
  email?: string;
}

export const getPlatformAccountants = (): Promise<PlatformAccountantRead[]> =>
  adminApi.get('/api/v1/admin/platform-accountants');

export const createPlatformAccountant = (payload: PlatformAccountantCreate): Promise<PlatformAccountantRead> =>
  adminApi.post('/api/v1/admin/platform-accountants', payload);

export const updatePlatformAccountant = (id: number, payload: PlatformAccountantUpdate): Promise<PlatformAccountantRead> =>
  adminApi.patch(`/api/v1/admin/platform-accountants/${id}`, payload);

export const deactivatePlatformAccountant = (id: number): Promise<PlatformAccountantRead> =>
  adminApi.post(`/api/v1/admin/platform-accountants/${id}/deactivate`, {});

export const activatePlatformAccountant = (id: number): Promise<PlatformAccountantRead> =>
  adminApi.post(`/api/v1/admin/platform-accountants/${id}/activate`, {});

export const resetPlatformAccountantPassword = (id: number): Promise<{ new_password: string }> =>
  adminApi.post(`/api/v1/admin/platform-accountants/${id}/reset-password`, {});

export const deletePlatformAccountant = (id: number): Promise<void> =>
  adminApi.delete(`/api/v1/admin/platform-accountants/${id}`);

// ---------------------------------------------------------------------------
// Vínculos Contador ↔ Escola
// ---------------------------------------------------------------------------

export interface AccountantTenantAccessRead {
  id: number;
  accountant_id: number;
  tenant_id: number;
  tenant_name: string;
  is_active: boolean;
  granted_at: string;
  revoked_at: string | null;
}

export const getAccountantTenants = (accountantId: number): Promise<AccountantTenantAccessRead[]> =>
  adminApi.get(`/api/v1/admin/platform-accountants/${accountantId}/tenants`);

export const grantAccountantTenant = (accountantId: number, tenantId: number): Promise<AccountantTenantAccessRead> =>
  adminApi.post(`/api/v1/admin/platform-accountants/${accountantId}/tenants/${tenantId}`, {});

// ---------------------------------------------------------------------------
// WhatsApp — pareamento da sessão WAHA (única e global da plataforma)
// ---------------------------------------------------------------------------

export interface WhatsAppStatus {
  // NOT_CONFIGURED | STOPPED | STARTING | SCAN_QR_CODE | WORKING | FAILED | ERROR
  status: string;
  me: { id?: string; pushName?: string } | null;
  error?: string | null;
}

export const getWhatsAppStatus = (): Promise<WhatsAppStatus> =>
  adminApi.get('/api/v1/admin/whatsapp/status');

export const startWhatsAppSession = (): Promise<WhatsAppStatus> =>
  adminApi.post('/api/v1/admin/whatsapp/start', {});

export const logoutWhatsAppSession = (): Promise<WhatsAppStatus> =>
  adminApi.post('/api/v1/admin/whatsapp/logout', {});

/**
 * Busca o QR code (PNG) como object URL para usar em <img src>.
 * O endpoint retorna imagem binária e exige Bearer — por isso o fetch manual
 * em vez do adminApi (que faz .json()). Devolve null se o QR não está
 * disponível (ex: sessão já conectada — HTTP 409).
 * IMPORTANTE: o chamador deve revogar a URL antiga (URL.revokeObjectURL).
 */
export async function getWhatsAppQrObjectUrl(): Promise<string | null> {
  const token = getAdminAccessToken();
  const res = await fetch(`${API_BASE_URL}/api/v1/admin/whatsapp/qr`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) return null;
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

export const revokeAccountantTenant = (accountantId: number, tenantId: number): Promise<void> =>
  adminApi.delete(`/api/v1/admin/platform-accountants/${accountantId}/tenants/${tenantId}`);


// ---------------------------------------------------------------------------
// MFA TOTP — super-admin (fase 2 de hardening)
// ---------------------------------------------------------------------------

export interface MfaStatus {
  enabled: boolean;
  backup_codes_remaining: number;
}

export interface MfaSetup {
  secret: string;
  otpauth_uri: string;
  qr_png_base64: string;
}

export const getMfaStatus = (): Promise<MfaStatus> =>
  adminApi.get('/api/v1/admin/auth/me/mfa');

export const setupMfa = (): Promise<MfaSetup> =>
  adminApi.post('/api/v1/admin/auth/me/mfa/setup');

export const activateMfa = (code: string): Promise<{ backup_codes: string[] }> =>
  adminApi.post('/api/v1/admin/auth/me/mfa/activate', { code });

export const disableMfa = (password: string, code: string): Promise<void> =>
  adminApi.post('/api/v1/admin/auth/me/mfa/disable', { password, code });

export const regenerateBackupCodes = (
  password: string,
  code: string,
): Promise<{ backup_codes: string[] }> =>
  adminApi.post('/api/v1/admin/auth/me/mfa/backup-codes/regenerate', { password, code });
