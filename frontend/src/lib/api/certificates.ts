import { api, API_BASE_URL, apiFetchBlob, type Page } from './client';

// ---------------------------------------------------------------------------
// Tipos
// ---------------------------------------------------------------------------

export interface CertificateRead {
  id: number;
  tenant_id: number;
  student_id: number;
  student_name: string;
  course_name: string;
  belt: string;
  issued_by: string;
  course_start: string;  // ISO date "YYYY-MM-DD"
  course_end: string;
  issued_at: string;
  created_at: string;
  share_token: string | null;
  student_email: string | null;
  student_phone: string | null;
}

export interface CertificateSendPayload {
  channel: 'email' | 'whatsapp' | 'both';
  email_override?: string;
}

export interface CertificateSendResult {
  email_sent: boolean;
  whatsapp_sent: boolean;
  email_error: string | null;
  whatsapp_error: string | null;
}

export interface CertificateCreate {
  student_id: number;
  student_name: string;
  course_name: string;
  belt: string;
  issued_by: string;
  course_start: string;
  course_end: string;
  issued_at: string;
}

// ---------------------------------------------------------------------------
// Funções de API
// ---------------------------------------------------------------------------

export const listCertificates = (params: { student_id?: number; skip?: number; limit?: number } = {}): Promise<Page<CertificateRead>> => {
  const qs = new URLSearchParams();
  if (params.student_id) qs.set('student_id', String(params.student_id));
  if (params.skip !== undefined) qs.set('skip', String(params.skip));
  if (params.limit !== undefined) qs.set('limit', String(params.limit));
  return api.get<Page<CertificateRead>>(`/api/v1/certificates/?${qs}`);
};

export const createCertificate = (body: CertificateCreate): Promise<CertificateRead> =>
  api.post<CertificateRead>('/api/v1/certificates/', body);

export const getCertificate = (id: number): Promise<CertificateRead> =>
  api.get<CertificateRead>(`/api/v1/certificates/${id}`);

export const deleteCertificate = (id: number): Promise<void> =>
  api.del<void>(`/api/v1/certificates/${id}`);

export const downloadCertificate = (id: number) =>
  apiFetchBlob(`/api/v1/certificates/${id}/download`);

export function downloadCertificateUrl(id: number): string {
  return `${API_BASE_URL}/api/v1/certificates/${id}/download`;
}

export const sendCertificate = (id: number, payload: CertificateSendPayload): Promise<CertificateSendResult> =>
  api.post<CertificateSendResult>(`/api/v1/certificates/${id}/send`, payload);

// ---------------------------------------------------------------------------
// Labels
// ---------------------------------------------------------------------------

export const BELT_LABELS: Record<string, string> = {
  branca:   'Branca',
  cinza:    'Cinza',
  amarela:  'Amarela',
  laranja:  'Laranja',
  verde:    'Verde',
  azul:     'Azul',
  roxa:     'Roxa',
  vermelha: 'Vermelha',
  marrom:   'Marrom',
  preta:    'Preta',
};

export const MODALITY_LABELS: Record<string, string> = {
  jiu_jitsu: 'Jiu-Jitsu',
  judo:      'Judô',
  karate:    'Karatê',
  muay_thai: 'Muay Thai',
  taekwondo: 'Taekwondo',
  boxe:      'Boxe',
  mma:       'MMA',
  kung_fu:   'Kung Fu',
  capoeira:  'Capoeira',
  other:     'Outra',
};
