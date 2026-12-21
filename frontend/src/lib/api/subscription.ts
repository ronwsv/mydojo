import { api } from './client';

export interface PlanInfo {
  key: string;
  name: string;
  price: number;
  max_students: number | null;
  max_users: number | null;
}

export interface UpgradeResponse {
  platform_payment_id: number;
  asaas_invoice_url: string | null;
  plan: string;
  amount: number;
}

export const listPlans = () =>
  api.get<PlanInfo[]>('/api/v1/subscription/plans');

export const upgradePlan = (
  plan: string,
  billing_type: 'PIX' | 'BOLETO' | 'CREDIT_CARD' = 'PIX',
  billing_day: number = 10,
) =>
  api.post<UpgradeResponse>('/api/v1/subscription/upgrade', { plan, billing_type, billing_day });
