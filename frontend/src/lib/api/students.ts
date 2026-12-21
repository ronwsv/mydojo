import { api, type Page } from './client';

// ---------------------------------------------------------------------------
// Enums (espelham app/models/student.py)
// ---------------------------------------------------------------------------

export type Modality = 'jiu_jitsu' | 'judo' | 'karate' | 'muay_thai' | 'taekwondo' | 'boxe' | 'mma' | 'kung_fu' | 'capoeira' | 'other';
// shortcut: lista única de faixas para todas as artes; trocar por tabela configurável por escola
export type Belt = 'branca' | 'cinza' | 'amarela' | 'laranja' | 'verde' | 'azul' | 'roxa' | 'vermelha' | 'marrom' | 'preta';
export type ContractType = 'monthly' | 'package' | 'single';
export type StudentStatus = 'active' | 'paused' | 'defaulter' | 'inactive';
export type BillingType = 'PIX' | 'BOLETO' | 'CREDIT_CARD' | 'MANUAL' | 'PRO_BONO';

// ---------------------------------------------------------------------------
// Tipos
// ---------------------------------------------------------------------------

export interface StudentList {
  id: number;
  full_name: string;
  email: string | null;
  phone: string | null;
  responsible_name: string | null;
  responsible_phone: string | null;
  modality: Modality;
  belt: Belt;
  status: StudentStatus;
  contract_type: ContractType;
  monthly_value: number | null;
  lesson_value: number | null;
  start_date: string | null;
  has_active_contract: boolean;
  is_active: boolean;
}

export interface StudentRead extends StudentList {
  tenant_id: number;
  avatar_url: string | null;
  birth_date: string | null;
  cpf: string | null;
  rg: string | null;

  // Endereço
  address_zip: string | null;
  address_street: string | null;
  address_number: string | null;
  address_neighborhood: string | null;
  address_complement: string | null;
  address_city: string | null;
  address_state: string | null;

  // Responsável financeiro
  responsible_name: string | null;
  responsible_cpf: string | null;
  responsible_phone: string | null;
  responsible_email: string | null;

  belt_updated_at: string | null;
  package_lessons: number | null;
  billing_day: number;
  weekly_frequency: number | null;

  // Configurações de cobrança
  default_interest_rate: number | null;
  default_fine_rate: number | null;
  default_discount_rate: number | null;
  default_discount_days: number | null;

  pedagogical_notes: string | null;
  preferred_schedule: string | null;
  interests: string[] | null;
  is_active: boolean;
  // Arquivamento / lifecycle
  archived_at: string | null;
  archive_reason_category: string | null;
  archive_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface StudentCreate {
  full_name: string;
  email?: string;
  phone?: string;
  birth_date?: string;
  cpf?: string;
  rg?: string;

  // Endereço
  address_zip?: string;
  address_street?: string;
  address_number?: string;
  address_neighborhood?: string;
  address_complement?: string;
  address_city?: string;
  address_state?: string;

  // Responsável financeiro
  responsible_name?: string;
  responsible_cpf?: string;
  responsible_phone?: string;
  responsible_email?: string;

  modality: Modality;
  belt: Belt;
  contract_type: ContractType;
  monthly_value?: number;
  lesson_value?: number;
  package_lessons?: number;
  billing_day: number;
  weekly_frequency?: number;

  // Configurações de cobrança
  default_interest_rate?: number;
  default_fine_rate?: number;
  default_discount_rate?: number;
  default_discount_days?: number;

  pedagogical_notes?: string;
  preferred_schedule?: string;
  interests?: string[];
}

export type StudentUpdate = Partial<StudentCreate & { status: StudentStatus; avatar_url: string }>;

export interface StudentStats {
  total: number;
  active: number;
  paused: number;
  defaulters: number;
  inactive: number;
}

export interface StudentHealthStats {
  total: number;
  without_enrollment: number;
  active: number;
  without_schedule: number;
  without_contract: number;
}

export interface StudentNote {
  id: number;
  student_id: number;
  created_by: number;
  content: string;
  tags: string[] | null;
  lesson_date: string | null;
  created_at: string;
}

export interface StudentNoteCreate {
  content: string;
  tags?: string[];
  lesson_date?: string;
}

// ---------------------------------------------------------------------------
// Wizard de matrícula
// ---------------------------------------------------------------------------

export interface EnrollRequest {
  // Etapa 1 — Aluno
  student_id?: number;          // se preenchido, usa aluno existente

  // Novo aluno
  full_name?: string;
  email?: string;
  phone?: string;
  birth_date?: string;
  cpf?: string;
  rg?: string;
  address_zip?: string;
  address_street?: string;
  address_number?: string;
  address_neighborhood?: string;
  address_complement?: string;
  address_city?: string;
  address_state?: string;
  responsible_name?: string;
  responsible_cpf?: string;
  responsible_phone?: string;
  responsible_email?: string;
  modality: Modality;
  belt: Belt;

  // Etapa 2 — Matrícula
  start_date: string;           // ISO date
  weekly_frequency: number;
  contract_type: ContractType;
  monthly_value?: number;
  lesson_value?: number;
  package_lessons?: number;
  billing_day: number;
  pedagogical_notes?: string;

  // Etapa 3 — Mensalidades
  first_due_date: string;       // ISO date
  billing_type: BillingType;
  num_invoices: number;
  default_interest_rate?: number;
  default_fine_rate?: number;
  default_discount_rate?: number;
  default_discount_days?: number;
}

export interface EnrolledInvoice {
  id: number;
  due_date: string;
  amount: number;
  reference_month: string | null;
}

export interface EnrollResponse {
  student: StudentRead;
  invoices_created: EnrolledInvoice[];
  message: string;
}

// ---------------------------------------------------------------------------
// Aniversariantes
// ---------------------------------------------------------------------------

export interface BirthdayStudent {
  id: number;
  full_name: string;
  birth_date: string;       // ISO date
  phone: string | null;
  responsible_name: string | null;
  responsible_phone: string | null;
}

// ---------------------------------------------------------------------------
// Parâmetros de listagem
// ---------------------------------------------------------------------------

export interface ListStudentsParams {
  search?: string;
  status?: StudentStatus;
  modality?: Modality;
  belt?: Belt;
  /** Quando true, lista APENAS alunos arquivados (is_active=false). Ignora `status`. */
  archived?: boolean;
  skip?: number;
  limit?: number;
}

// ---------------------------------------------------------------------------
// Funções de API
// ---------------------------------------------------------------------------

export function listStudents(params: ListStudentsParams = {}): Promise<Page<StudentList>> {
  const qs = new URLSearchParams();
  if (params.search)   qs.set('search', params.search);
  // Arquivados são mutuamente exclusivos com filtro de status — backend usa
  // is_active=False quando archived=true, então mandar `status` junto seria
  // ambíguo. Cliente já decide aqui pra evitar combinação esquisita.
  if (params.archived) {
    qs.set('archived', 'true');
  } else if (params.status) {
    qs.set('status', params.status);
  }
  if (params.modality) qs.set('modality', params.modality);
  if (params.belt)    qs.set('belt', params.belt);
  if (params.skip !== undefined) qs.set('skip', String(params.skip));
  if (params.limit !== undefined) qs.set('limit', String(params.limit));
  return api.get<Page<StudentList>>(`/api/v1/students/?${qs}`);
}

export const getStudentStats = () =>
  api.get<StudentStats>('/api/v1/students/stats');

export const getStudentHealth = () =>
  api.get<StudentHealthStats>('/api/v1/students/health');

export const getStudent = (id: number, opts: { includeArchived?: boolean } = {}) => {
  const qs = opts.includeArchived ? '?include_archived=true' : '';
  return api.get<StudentRead>(`/api/v1/students/${id}${qs}`);
};

export const createStudent = (body: StudentCreate) =>
  api.post<StudentRead>('/api/v1/students/', body);

export const updateStudent = (id: number, body: StudentUpdate) =>
  api.patch<StudentRead>(`/api/v1/students/${id}`, body);

export const archiveStudent = (id: number) =>
  api.del<void>(`/api/v1/students/${id}`);

// ---------------------------------------------------------------------------
// Encerrar vínculo (cascata: cobranças + contratos + arquivar)
// ---------------------------------------------------------------------------

export type TerminationReason =
  | 'inadimplencia'
  | 'aluno_desistiu'
  | 'mudanca_plano'
  | 'erro_cadastro'
  | 'outro';

export const TERMINATION_REASON_LABELS: Record<TerminationReason, string> = {
  inadimplencia:  'Inadimplência',
  aluno_desistiu: 'Aluno desistiu',
  mudanca_plano:  'Mudança de plano',
  erro_cadastro:  'Erro de cadastro',
  outro:          'Outro',
};

export interface FutureLessonItem {
  id: number;
  scheduled_at: string;          // ISO
  duration_minutes: number;
  lesson_type: string;
  recurrence_group_id: number | null;
}

export interface LifecycleSummary {
  student_id: number;
  student_name: string;
  is_active: boolean;
  pending_invoices_count: number;
  pending_invoices_total: number;
  active_contracts_count: number;
  future_lessons: FutureLessonItem[];
}

export interface TerminateStudentPayload {
  reason_category: TerminationReason;
  reason_text?: string | null;
  cancel_invoices?: boolean;
  cancel_contracts?: boolean;
  /** Lista das IDs de aulas a cancelar. null/omitido ou [] = não cancela aulas. */
  cancel_lesson_ids?: number[] | null;
  archive_student?: boolean;
}

export interface TerminationResult {
  invoices_cancelled: number;
  invoices_pending_asaas: number;
  contracts_cancelled: number;
  lessons_cancelled: number;
  student_archived: boolean;
  asaas_errors: string[];
}

export const getStudentLifecycleSummary = (id: number) =>
  api.get<LifecycleSummary>(`/api/v1/students/${id}/lifecycle-summary`);

export const terminateStudent = (id: number, body: TerminateStudentPayload) =>
  api.post<TerminationResult>(`/api/v1/students/${id}/terminate`, body);

export const reactivateStudent = (id: number) =>
  api.post<StudentRead>(`/api/v1/students/${id}/reactivate`, {});

export const enrollStudent = (body: EnrollRequest) =>
  api.post<EnrollResponse>('/api/v1/students/enroll', body);

export const getBirthdays = (month?: number) => {
  const qs = month ? `?month=${month}` : '';
  return api.get<BirthdayStudent[]>(`/api/v1/students/birthdays${qs}`);
};

export const listNotes = (studentId: number) =>
  api.get<StudentNote[]>(`/api/v1/students/${studentId}/notes`);

export const createNote = (studentId: number, body: StudentNoteCreate) =>
  api.post<StudentNote>(`/api/v1/students/${studentId}/notes`, body);

export const deleteNote = (studentId: number, noteId: number) =>
  api.del<void>(`/api/v1/students/${studentId}/notes/${noteId}`);

export interface StudentMaterial {
  id: number;
  student_id: number;
  created_by: number;
  title: string;
  url: string;
  description: string | null;
  created_at: string;
}

export interface StudentMaterialCreate {
  title: string;
  url: string;
  description?: string;
}

export const listMaterials = (studentId: number) =>
  api.get<StudentMaterial[]>(`/api/v1/students/${studentId}/materials`);

export const createMaterial = (studentId: number, body: StudentMaterialCreate) =>
  api.post<StudentMaterial>(`/api/v1/students/${studentId}/materials`, body);

export const deleteMaterial = (studentId: number, materialId: number) =>
  api.del<void>(`/api/v1/students/${studentId}/materials/${materialId}`);

// ---------------------------------------------------------------------------
// Labels de exibição
// ---------------------------------------------------------------------------

export const MODALITY_LABELS: Record<Modality, string> = {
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

export const BELT_LABELS: Record<Belt, string> = {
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

export const CONTRACT_LABELS: Record<ContractType, string> = {
  monthly: 'Mensalidade',
  package: 'Pacote',
  single:  'Avulso',
};

export const BILLING_TYPE_LABELS: Record<BillingType, string> = {
  PIX:         'PIX',
  BOLETO:      'Boleto',
  CREDIT_CARD: 'Cartão de crédito',
  MANUAL:      'Dinheiro / manual',
  PRO_BONO:    'Pró bono (isento)',
};

export const STATUS_LABELS: Record<StudentStatus, string> = {
  active:    'Ativo',
  paused:    'Pausado',
  defaulter: 'Inadimplente',
  inactive:  'Inativo',
};

// ---------------------------------------------------------------------------
// Portal do aluno — gestão de acesso (staff)
// ---------------------------------------------------------------------------

export interface PortalAccessResponse {
  student_id: number;
  temp_password: string;
  portal_enabled: boolean;
}

export const setPortalAccess = (studentId: number, password?: string) =>
  api.post<PortalAccessResponse>(`/api/v1/students/${studentId}/portal-access`, { password });

export const revokePortalAccess = (studentId: number) =>
  api.del<void>(`/api/v1/students/${studentId}/portal-access`);
