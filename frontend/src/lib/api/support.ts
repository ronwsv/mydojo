import { api, apiFetch } from './client';
import { adminApi } from './admin-client';

export type TicketCategory = 'bug' | 'sugestao' | 'duvida' | 'outro';
export type TicketStatus = 'open' | 'in_progress' | 'resolved';

export interface SupportTicketRead {
  id: number;
  tenant_id: number | null;
  tenant_name: string | null;
  created_by: number;
  created_by_name: string | null;
  created_by_email: string | null;
  category: TicketCategory;
  subject: string;
  message: string;
  status: TicketStatus;
  image_urls: string[];
  created_at: string;
  resolved_at: string | null;
}

export interface SupportTicketCreatePayload {
  subject: string;
  message: string;
  category: TicketCategory;
  image_urls?: string[];
}

/** Limite UI espelhando o backend (_MAX_IMAGES_PER_TICKET / _MAX_IMAGE_SIZE). */
export const MAX_TICKET_IMAGES = 3;
export const MAX_TICKET_IMAGE_BYTES = 5 * 1024 * 1024;
export const ACCEPTED_TICKET_IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp'] as const;

export interface ListAllFilters {
  status?: TicketStatus;
  category?: TicketCategory;
  tenant_id?: number;
  skip?: number;
  limit?: number;
}

export const createSupportTicket = (payload: SupportTicketCreatePayload) =>
  api.post<SupportTicketRead>('/api/v1/support/tickets', payload);

// Via apiFetch para renovar o token vencido (o fetch próprio devolvia 401).
export function uploadSupportImage(file: File): Promise<{ url: string }> {
  const form = new FormData();
  form.append('file', file);
  return apiFetch<{ url: string }>('/api/v1/support/tickets/upload-image', { method: 'POST', body: form });
}

export const listMyTickets = () =>
  api.get<SupportTicketRead[]>('/api/v1/support/tickets/mine');

export const listAllTickets = (filters: ListAllFilters = {}) => {
  const params = new URLSearchParams();
  if (filters.status) params.set('status', filters.status);
  if (filters.category) params.set('category', filters.category);
  if (filters.tenant_id !== undefined) params.set('tenant_id', String(filters.tenant_id));
  if (filters.skip !== undefined) params.set('skip', String(filters.skip));
  if (filters.limit !== undefined) params.set('limit', String(filters.limit));
  const qs = params.toString();
  // Endpoints /support/admin/* exigem token de super-admin, não de tenant.
  // Usar o `api` (tenant client) aqui causa 401 + redirect pra /login do
  // professor — vazamento de sessão visto no bug.
  return adminApi.get<SupportTicketRead[]>(`/api/v1/support/admin/tickets${qs ? `?${qs}` : ''}`);
};

export const updateTicketStatus = (id: number, status: TicketStatus, reply?: string) =>
  adminApi.patch<SupportTicketRead>(`/api/v1/support/admin/tickets/${id}/status`, { status, reply });

export const CATEGORY_LABELS: Record<TicketCategory, string> = {
  bug: 'Bug',
  sugestao: 'Sugestão',
  duvida: 'Dúvida',
  outro: 'Outro',
};

export const STATUS_LABELS: Record<TicketStatus, string> = {
  open: 'Aberto',
  in_progress: 'Em andamento',
  resolved: 'Resolvido',
};
