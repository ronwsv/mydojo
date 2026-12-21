import { api, apiFetch, apiFetchBlob, type Page } from './client';

// ---------------------------------------------------------------------------
// Tipos
// ---------------------------------------------------------------------------

export type ContractStatus = 'draft' | 'sent' | 'signed' | 'active' | 'cancelled' | 'expired';

export const STATUS_LABELS: Record<ContractStatus, string> = {
  draft: 'Rascunho',
  sent: 'Enviado',
  signed: 'Assinado',
  active: 'Ativo',
  cancelled: 'Cancelado',
  expired: 'Vencido',
};

export const STATUS_COLORS: Record<ContractStatus, string> = {
  draft: 'bg-gray-100 text-gray-700',
  sent: 'bg-blue-100 text-blue-700',
  signed: 'bg-green-100 text-green-700',
  active: 'bg-emerald-100 text-emerald-700',
  cancelled: 'bg-red-100 text-red-700',
  expired: 'bg-orange-100 text-orange-700',
};

export const CONTRACT_TYPE_LABELS: Record<string, string> = {
  monthly: 'Mensalidade',
  package: 'Pacote',
  single: 'Avulso',
};

export type ContractSource = 'internal' | 'imported';

export const SOURCE_LABELS: Record<ContractSource, string> = {
  internal: 'Criado na plataforma',
  imported: 'Importado',
};

export interface ContractList {
  id: number;
  student_id: number;
  student_name: string | null;
  title: string;
  status: ContractStatus;
  contract_type: string;
  source: ContractSource;
  valid_from: string;
  valid_until: string | null;
  signed_at: string | null;
  created_at: string;
  days_until_expiry: number | null;
}

export interface ContractRead {
  id: number;
  tenant_id: number;
  student_id: number;
  created_by: number;
  student_name: string | null;
  student_phone: string | null;
  title: string;
  status: ContractStatus;
  contract_type: string;
  monthly_value: number | null;
  lesson_value: number | null;
  package_lessons: number | null;
  billing_day: number | null;
  teacher_name: string | null;
  class_platform: string | null;
  class_weekday: string | null;
  class_time: string | null;
  cancellation_fee_percent: number;
  notice_days: number;
  valid_from: string;
  valid_until: string | null;
  renewal_alert_days: number;
  pdf_path: string | null;
  /** Via assinada baixada do DocuSeal. Null enquanto o aluno não assinou. */
  signed_pdf_path: string | null;
  download_url: string | null;
  docuseal_sign_url: string | null;
  signed_at: string | null;
  notes: string | null;
  // Cancelamento / lifecycle
  cancelled_at: string | null;
  cancel_reason_category: string | null;
  cancel_reason: string | null;
  // Origem (importacao externa)
  source: ContractSource;
  imported_at: string | null;
  imported_file_original_name: string | null;
  external_contractor_name: string | null;
  external_contractee_name: string | null;
  external_total_value: number | null;
  created_at: string;
  updated_at: string;
}

/** Sugestoes vindas da IA via POST /contracts/import/extract. Todas opcionais. */
export interface ImportContractExtraction {
  title?: string;
  external_contractor_name?: string;
  external_contractee_name?: string;
  valid_from?: string;
  valid_until?: string | null;
  signed_at?: string | null;
  external_total_value?: number | null;
}

/** Campos do form-data do POST /contracts/import. file vai a parte. */
export interface ImportContractPayload {
  student_id: number;
  title: string;
  contract_type: string;
  valid_from: string;
  valid_until?: string | null;
  signed_at?: string | null;
  external_contractor_name?: string | null;
  external_contractee_name?: string | null;
  external_total_value?: number | null;
  notes?: string | null;
}

export interface ContractCreate {
  student_id: number;
  title?: string;

  // Template do PDF
  service_description?: string;
  modality?: string;
  session_duration_minutes?: number;
  format_online?: boolean;

  // Termos operacionais (Anexo I)
  teacher_name?: string | null;
  class_platform?: string | null;
  class_weekday?: string | null;
  class_time?: string | null;

  // Financeiro
  punctuality_discount_percent?: number | null;
  interest_rate?: number | null;
  fine_rate?: number | null;

  // Foro
  jurisdiction_city?: string | null;

  // Vigência
  valid_from: string;
  valid_until?: string | null;

  // Rescisão
  cancellation_fee_percent?: number;
  notice_days?: number;
  renewal_alert_days?: number;

  notes?: string | null;
}

export interface ContractStatusUpdate {
  status: ContractStatus;
  notes?: string | null;
}

// ---------------------------------------------------------------------------
// Chamadas de API
// ---------------------------------------------------------------------------

export function listContracts(params?: {
  status_filter?: ContractStatus;
  student_id?: number;
  expiring_in_days?: number;
  source?: ContractSource;
  search?: string;
  order?: 'created' | 'student';
  skip?: number;
  limit?: number;
}): Promise<Page<ContractList>> {
  const qs = new URLSearchParams();
  if (params?.status_filter) qs.set('status_filter', params.status_filter);
  if (params?.student_id) qs.set('student_id', String(params.student_id));
  if (params?.expiring_in_days != null) qs.set('expiring_in_days', String(params.expiring_in_days));
  if (params?.source) qs.set('source', params.source);
  if (params?.search?.trim()) qs.set('search', params.search.trim());
  if (params?.order && params.order !== 'created') qs.set('order', params.order);
  if (params?.skip !== undefined) qs.set('skip', String(params.skip));
  if (params?.limit !== undefined) qs.set('limit', String(params.limit));
  const q = qs.toString();
  return api.get(`/api/v1/contracts/${q ? '?' + q : ''}`);
}

export function getContract(id: number): Promise<ContractRead> {
  return api.get(`/api/v1/contracts/${id}`);
}

export function createContract(payload: ContractCreate): Promise<ContractRead> {
  return api.post('/api/v1/contracts/', payload);
}

export function updateContractStatus(id: number, payload: ContractStatusUpdate): Promise<ContractRead> {
  return api.patch(`/api/v1/contracts/${id}/status`, payload);
}

export function updateContract(
  id: number,
  payload: {
    valid_until?: string | null;
    clear_valid_until?: boolean;
    notes?: string | null;
    teacher_name?: string | null;
    class_platform?: string | null;
    class_weekday?: string | null;
    class_time?: string | null;
  },
): Promise<ContractRead> {
  return api.patch(`/api/v1/contracts/${id}`, payload);
}

export function deleteContract(id: number): Promise<void> {
  return api.del(`/api/v1/contracts/${id}`);
}

import type { TerminationReason } from './students';

export interface CancelContractPayload {
  reason_category: TerminationReason;
  reason_text?: string | null;
}

export function cancelContract(id: number, body: CancelContractPayload): Promise<ContractRead> {
  return api.post(`/api/v1/contracts/${id}/cancel`, body);
}

/**
 * `notifyEmail`/`notifyWhatsapp` default = true no backend. Só envia query
 * param quando o operador desligar um canal (mantém URL limpa no caso comum).
 */
export function sendContractForSigning(
  id: number,
  opts: { notifyEmail?: boolean; notifyWhatsapp?: boolean } = {},
): Promise<ContractRead> {
  const qs = new URLSearchParams();
  if (opts.notifyEmail === false) qs.set('notify_email', 'false');
  if (opts.notifyWhatsapp === false) qs.set('notify_whatsapp', 'false');
  const tail = qs.toString();
  return api.post(`/api/v1/contracts/${id}/send${tail ? '?' + tail : ''}`);
}

export function resendContractNotification(
  id: number,
  opts: { notifyEmail?: boolean; notifyWhatsapp?: boolean } = {},
): Promise<ContractRead> {
  const qs = new URLSearchParams();
  if (opts.notifyEmail === false) qs.set('notify_email', 'false');
  if (opts.notifyWhatsapp === false) qs.set('notify_whatsapp', 'false');
  const tail = qs.toString();
  return api.post(`/api/v1/contracts/${id}/resend${tail ? '?' + tail : ''}`);
}

export type ContractNotificationLog = {
  id: number;
  channel: 'EMAIL' | 'WHATSAPP';
  status: 'SENT' | 'FAILED' | 'PENDING';
  recipient_email: string | null;
  recipient_phone: string | null;
  error_detail: string | null;
  sent_at: string | null;
};

export function listContractNotifications(id: number): Promise<ContractNotificationLog[]> {
  return api.get(`/api/v1/contracts/${id}/notifications`);
}

// ---------------------------------------------------------------------------
// Importacao de contratos externos
// ---------------------------------------------------------------------------

/** Helper interno: POST multipart pra endpoints que recebem arquivo + JSON.
 * Backend nao usa o api.post default porque precisa de FormData (sem
 * Content-Type explicito — o browser monta o boundary). */
// Via apiFetch: com fetch próprio, o token vencido (30 min) não era renovado e o
// "Salvar" da importação falhava com 401 depois de preencher o form à mão.
function postMultipart<T>(path: string, form: FormData): Promise<T> {
  return apiFetch<T>(path, { method: 'POST', body: form });
}

/** Sobe um PDF pra IA e devolve sugestoes (titulo, partes, datas, valor).
 * Pode retornar {} se a IA nao conseguiu extrair (PDF imagem, sem API key, etc).
 * UI deve cair em modo manual nesse caso. */
export function extractContractMetadata(file: File): Promise<ImportContractExtraction> {
  const form = new FormData();
  form.append('file', file);
  return postMultipart<ImportContractExtraction>('/api/v1/contracts/import/extract', form);
}

/** Importa um contrato assinado externamente (PDF + metadados via form). */
export function importContract(file: File, payload: ImportContractPayload): Promise<ContractRead> {
  const form = new FormData();
  form.append('file', file);
  form.append('student_id', String(payload.student_id));
  form.append('title', payload.title);
  form.append('contract_type', payload.contract_type);
  form.append('valid_from', payload.valid_from);
  if (payload.valid_until) form.append('valid_until', payload.valid_until);
  if (payload.signed_at) form.append('signed_at', payload.signed_at);
  if (payload.external_contractor_name) form.append('external_contractor_name', payload.external_contractor_name);
  if (payload.external_contractee_name) form.append('external_contractee_name', payload.external_contractee_name);
  if (payload.external_total_value != null) form.append('external_total_value', String(payload.external_total_value));
  if (payload.notes) form.append('notes', payload.notes);
  return postMultipart<ContractRead>('/api/v1/contracts/import', form);
}

/**
 * Baixa um arquivo protegido do backend.
 *
 * POR QUE NÃO `<a href={url}>`
 *   Estes endpoints exigem `Authorization: Bearer`, e o access token vive
 *   APENAS em memória (client.ts) — é o `apiFetch` que injeta o header a cada
 *   chamada. Uma navegação de âncora não carrega header nenhum, então o
 *   backend devolve 401 e o download falha em silêncio: abre uma aba que
 *   pisca e fecha, ou mostra um JSON de erro. Foi exatamente o que acontecia
 *   com TODOS os botões de PDF desta tela.
 *
 *   Com fetch autenticado + blob, o token vai junto e o arquivo chega. O nome
 *   sai do Content-Disposition que o backend já manda.
 */
async function baixarPdf(path: string, nomeAlternativo: string): Promise<void> {
  const { blob, filename } = await apiFetchBlob(path);
  const url = URL.createObjectURL(blob);
  try {
    const a = document.createElement('a');
    a.href = url;
    a.download = filename && filename !== 'download' ? filename : nomeAlternativo;
    document.body.appendChild(a);
    a.click();
    a.remove();
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** Via EM BRANCO gerada pela plataforma (a que vai para assinatura). */
export function downloadContractPdf(id: number): Promise<void> {
  return baixarPdf(`/api/v1/contracts/${id}/download`, `contrato-${id}.pdf`);
}

/** Arquivo original de um contrato importado de fora da plataforma. */
export function downloadOriginalContract(id: number): Promise<void> {
  return baixarPdf(`/api/v1/contracts/${id}/download-original`, `contrato-${id}-original.pdf`);
}

/**
 * Via assinada devolvida pelo DocuSeal (com a assinatura estampada).
 * Distinta de downloadContractPdf, que serve a via em branco enviada
 * para assinatura. `audit` traz o log de auditoria do DocuSeal — IP,
 * data/hora e dispositivo do signatário.
 */
export function downloadSignedContract(id: number, audit = false): Promise<void> {
  const qs = audit ? '?audit=true' : '';
  return baixarPdf(
    `/api/v1/contracts/${id}/download-signed${qs}`,
    audit ? `contrato-${id}-auditoria.pdf` : `contrato-${id}-assinado.pdf`,
  );
}
