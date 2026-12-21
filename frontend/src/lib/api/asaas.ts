import { api } from './client';

export type AsaasEnvironment = 'sandbox' | 'production';

export interface AsaasStatus {
  connected: boolean;
  environment: AsaasEnvironment | null;
  connected_at: string | null;
  disconnected_at: string | null;
  webhook_url: string | null;
  webhook_url_is_placeholder: boolean;
  /** Token global (env ASAAS_WEBHOOK_SECRET) que vai no campo
   *  "Token de autenticação" do painel Asaas. Pode vir null se o servidor
   *  ainda não estiver configurado. */
  webhook_auth_token: string | null;
  /** Resultado da configuração automática do webhook na conta Asaas da escola.
   *  Só vem em connect / regenerate-token / webhook/sync; null no GET. */
  webhook_sync: AsaasWebhookSync | null;
}

export interface AsaasWebhookSync {
  status: 'created' | 'updated' | 'skipped' | 'failed';
  message: string;
}

export interface AsaasTestResult {
  ok: boolean;
  message: string;
}

export const getAsaasStatus = () => api.get<AsaasStatus>('/api/v1/asaas/status');

export const connectAsaas = (api_key: string, environment: AsaasEnvironment) =>
  api.post<AsaasStatus>('/api/v1/asaas/connect', { api_key, environment });

export const testAsaas = () => api.post<AsaasTestResult>('/api/v1/asaas/test');

export const regenerateAsaasWebhookToken = () =>
  api.post<AsaasStatus>('/api/v1/asaas/regenerate-token');

export const syncAsaasWebhook = () => api.post<AsaasStatus>('/api/v1/asaas/webhook/sync');

export const disconnectAsaas = () => api.del<AsaasStatus>('/api/v1/asaas/disconnect');
