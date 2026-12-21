import { api, type Page } from './client';
import type { Language, LanguageLevel, ContractType, BillingType, EnrollResponse } from './students';

// ---------------------------------------------------------------------------
// Enums (espelham app/models/lead.py)
// ---------------------------------------------------------------------------

export type LeadSource = 'site' | 'instagram' | 'indicacao' | 'whatsapp' | 'google' | 'outro';
export type LeadStage  = 'novo' | 'contato' | 'proposta' | 'fechado' | 'perdido';

// ---------------------------------------------------------------------------
// Tipos
// ---------------------------------------------------------------------------

export interface LeadList {
  id: number;
  full_name: string;
  email: string | null;
  phone: string | null;
  stage: LeadStage;
  source: LeadSource;
  language: Language;
  converted_student_id: number | null;
  created_at: string;
}

export interface LeadRead extends LeadList {
  tenant_id: number;
  notes: string | null;
  contact_message_id: number | null;
  created_by: number | null;
  is_active: boolean;
  updated_at: string;
}

export interface LeadCreate {
  full_name: string;
  email?: string;
  phone?: string;
  stage?: LeadStage;
  source?: LeadSource;
  language?: Language;
  notes?: string;
}

export type LeadUpdate = Partial<LeadCreate>;

export interface LeadConvertRequest {
  start_date: string;
  contract_type?: ContractType;
  monthly_value?: number;
  lesson_value?: number;
  package_lessons?: number;
  billing_day?: number;
  first_due_date: string;
  billing_type?: BillingType;
  num_invoices?: number;
  level?: LanguageLevel;
  weekly_frequency?: number;
}

// ---------------------------------------------------------------------------
// Funções de API
// ---------------------------------------------------------------------------

export interface ListLeadsParams {
  search?: string;
  stage?: LeadStage;
  source?: LeadSource;
  language?: Language;
  skip?: number;
  limit?: number;
}

export function listLeads(params: ListLeadsParams = {}): Promise<Page<LeadList>> {
  const qs = new URLSearchParams();
  if (params.search)   qs.set('search', params.search);
  if (params.stage)    qs.set('stage', params.stage);
  if (params.source)   qs.set('source', params.source);
  if (params.language) qs.set('language', params.language);
  if (params.skip !== undefined) qs.set('skip', String(params.skip));
  if (params.limit !== undefined) qs.set('limit', String(params.limit));
  return api.get<Page<LeadList>>(`/api/v1/crm/?${qs}`);
}

export const getLead = (id: number) =>
  api.get<LeadRead>(`/api/v1/crm/${id}`);

export const createLead = (body: LeadCreate) =>
  api.post<LeadRead>('/api/v1/crm/', body);

export const updateLead = (id: number, body: LeadUpdate) =>
  api.patch<LeadRead>(`/api/v1/crm/${id}`, body);

export const archiveLead = (id: number) =>
  api.del<void>(`/api/v1/crm/${id}`);

export const convertLead = (id: number, body: LeadConvertRequest) =>
  api.post<EnrollResponse>(`/api/v1/crm/${id}/convert`, body);

// ---------------------------------------------------------------------------
// Labels de exibição
// ---------------------------------------------------------------------------

export const STAGE_LABELS: Record<LeadStage, string> = {
  novo:     'Novo',
  contato:  'Em contato',
  proposta: 'Proposta',
  fechado:  'Fechado',
  perdido:  'Perdido',
};

export const STAGE_COLORS: Record<LeadStage, string> = {
  novo:     'bg-blue-100 text-blue-700',
  contato:  'bg-yellow-100 text-yellow-700',
  proposta: 'bg-orange-100 text-orange-700',
  fechado:  'bg-green-100 text-green-700',
  perdido:  'bg-gray-100 text-gray-500',
};

export const SOURCE_LABELS: Record<LeadSource, string> = {
  site:      'Site',
  instagram: 'Instagram',
  indicacao: 'Indicação',
  whatsapp:  'WhatsApp',
  google:    'Google',
  outro:     'Outro',
};
