import { writable } from 'svelte/store';
import { api, setTenantSubdomain } from '$lib/api/client';

// ---------------------------------------------------------------------------
// Tipos
// ---------------------------------------------------------------------------

export type PlanType = 'basic' | 'standard' | 'pro';
export type SubscriptionStatus = 'trial' | 'active' | 'inactive' | 'suspended' | 'cancelled';

export interface Tenant {
  id: number;
  name: string;
  subdomain: string;
  contact_email: string;
  phone: string | null;
  logo_url: string | null;
  plan: PlanType;
  subscription_status: SubscriptionStatus;
  trial_ends_at: string | null;
  billing_exempt?: boolean;
  max_students: number;
  max_users: number | null;
  site_enabled: boolean;
  is_active: boolean;
  created_at: string;

  // Dados empresariais
  razao_social: string | null;
  cnpj: string | null;

  // Endereço
  address_zip: string | null;
  address_street: string | null;
  address_number: string | null;
  address_neighborhood: string | null;
  address_complement: string | null;
  address_city: string | null;
  address_state: string | null;

  // Horário de funcionamento — JSON array serializado de BusinessHour[]
  business_hours: string | null;

  // URL pública do site próprio da escola; preenchida = artigos (/app/artigos) ligados
  public_site_url: string | null;
}

export interface BusinessHour {
  weekday: number;  // 0=Seg…6=Dom
  open: string;     // "HH:MM"
  close: string;    // "HH:MM"
}

// ---------------------------------------------------------------------------
// Store
// ---------------------------------------------------------------------------

export const currentTenant = writable<Tenant | null>(null);

export async function loadTenant(_tenantId?: number): Promise<void> {
  try {
    const tenant = await api.get<Tenant>('/api/v1/tenants/me');
    currentTenant.set(tenant);
    setTenantSubdomain(tenant.subdomain);
  } catch {
    currentTenant.set(null);
    setTenantSubdomain(null);
  }
}

export function clearTenant(): void {
  currentTenant.set(null);
  setTenantSubdomain(null);
}
