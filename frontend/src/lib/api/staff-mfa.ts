/**
 * API client para MFA staff (OWNER/ADMIN/TEACHER/ACCOUNTANT).
 *
 * Endpoints batem com o que o backend já expõe:
 *   GET    /api/v1/auth/me/mfa
 *   POST   /api/v1/auth/me/mfa/setup
 *   POST   /api/v1/auth/me/mfa/activate
 *   POST   /api/v1/auth/me/mfa/disable
 *   POST   /api/v1/auth/me/mfa/backup-codes/regenerate
 *
 * Mesma forma do admin (super-admin) — só muda o prefixo. Tipos
 * espelhados em vez de importados de admin.ts pra manter os módulos
 * independentes.
 */
import { api, API_BASE_URL, ApiError } from './client';

/**
 * Erro especial: o login está aguardando o segundo fator (TOTP).
 * O frontend trata como "trocar pra step 2", não como erro real.
 *
 * O backend retorna 401 com `detail: { code: "mfa_required", ... }`.
 * `api.post()` normalmente serializa isso como `ApiError(401, "...")`,
 * perdendo o code. Por isso o login de MFA precisa usar fetch direto.
 */
export class MfaRequiredError extends Error {
  constructor(public email: string, public password: string) {
    super('MFA requerido.');
    this.name = 'MfaRequiredError';
  }
}

interface StaffLoginTokens {
  access_token: string;
  refresh_token: string;
  upgrade_required?: boolean;
}

/**
 * Login staff com suporte a MFA. Detecta o `code: 'mfa_required'` que
 * o backend devolve quando user tem TOTP ativo e o `totp_code` veio vazio,
 * e lança `MfaRequiredError` em vez de `ApiError` genérica.
 */
export async function staffLogin(
  email: string,
  password: string,
  totpCode?: string,
): Promise<StaffLoginTokens> {
  const body: Record<string, string> = { email, password };
  if (totpCode) body.totp_code = totpCode;

  const response = await fetch(`${API_BASE_URL}/api/v1/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    let payload: any = {};
    try { payload = await response.json(); } catch { /* ignora */ }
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

  return await response.json();
}

export interface MfaStatus {
  enabled: boolean;
  backup_codes_remaining: number;
}

export interface MfaSetup {
  secret: string;
  otpauth_uri: string;
  qr_png_base64: string;
}

export interface MfaActivateResponse {
  backup_codes: string[];
}

export const getStaffMfaStatus = (): Promise<MfaStatus> =>
  api.get('/api/v1/auth/me/mfa');

export const setupStaffMfa = (): Promise<MfaSetup> =>
  api.post('/api/v1/auth/me/mfa/setup');

export const activateStaffMfa = (code: string): Promise<MfaActivateResponse> =>
  api.post('/api/v1/auth/me/mfa/activate', { code });

export const disableStaffMfa = (password: string, code: string): Promise<void> =>
  api.post('/api/v1/auth/me/mfa/disable', { password, code });

export const regenerateStaffBackupCodes = (
  password: string,
  code: string,
): Promise<MfaActivateResponse> =>
  api.post('/api/v1/auth/me/mfa/backup-codes/regenerate', { password, code });
