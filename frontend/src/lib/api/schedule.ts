import { api, type Page } from './client';

// ---------------------------------------------------------------------------
// Enums
// ---------------------------------------------------------------------------

export type LessonType   = 'presential' | 'online' | 'conversation' | 'trial';
export type LessonStatus = 'scheduled' | 'completed' | 'cancelled' | 'no_show' | 'rescheduled';

// ---------------------------------------------------------------------------
// Interfaces
// ---------------------------------------------------------------------------

export interface LessonList {
  id: number;
  student_id: number;
  teacher_id: number;
  lesson_type: LessonType;
  status: LessonStatus;
  scheduled_at: string;
  duration_minutes: number;
  online_link: string | null;
  recurrence_group_id: number | null;
  /** Aula em grupo: N lessons no mesmo slot compartilham este id. Null = individual. */
  group_id: number | null;
}

export interface LessonRead extends LessonList {
  tenant_id: number;
  notes: string | null;
  cancelled_at: string | null;
  cancelled_by: number | null;
  cancellation_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface TimeBlockRead {
  id: number;
  tenant_id: number;
  teacher_id: number;
  starts_at: string;
  ends_at: string;
  reason: string | null;
  created_at: string;
}

export interface WeeklySchedule {
  week_start: string;
  week_end: string;
  lessons: LessonList[];
  blocks: TimeBlockRead[];
}

export interface BulkLessonCreateResponse {
  group_id: number;
  created_count: number;
  lessons: LessonRead[];
}

export interface LessonCreate {
  /** Aluno único. Alternativa a student_ids. */
  student_id?: number;
  /** Lista de alunos para criar dupla/turma em uma transação. Alternativa a student_id. */
  student_ids?: number[];
  teacher_id: number;
  lesson_type?: LessonType;
  scheduled_at: string;   // ISO datetime
  duration_minutes?: number;
  online_link?: string;
  notes?: string;
  /** ID do grupo pra criar dupla/turma. Omita pra aula individual. */
  group_id?: number;
}

export interface LessonGroupMember {
  lesson_id: number;
  student_id: number;
  student_name: string;
  status: LessonStatus;
}

export type RecurrenceApplyTo = 'this_lesson' | 'this_and_future';

export interface WeekdayTime {
  weekday: number;   // 0=seg..6=dom
  start_time: string; // "HH:MM"
}

export interface RecurringLessonCreate {
  /** Aluno único. Alternativa a student_ids. */
  student_id?: number;
  /** Lista de alunos para criar turma recorrente. Alternativa a student_id. */
  student_ids?: number[];
  teacher_id: number;
  lesson_type?: LessonType;
  duration_minutes?: number;
  online_link?: string;

  // Novo formato (agenda fixa)
  weekdays?: number[];
  start_date?: string;
  end_date?: string;
  start_time?: string;
  /** Horário específico por dia. Alternativa a start_time para múltiplos dias com horas diferentes. */
  weekday_times?: WeekdayTime[];
  max_occurrences?: number;

  // Formato legado
  first_lesson_at?: string;
  weeks?: number;
}

export interface RecurringLessonCreateResponse {
  recurrence_group_id: number;
  created_count: number;
  skipped_count: number;
  skipped_conflicts: string[];
  lessons: LessonRead[];
}

export interface RecurringLessonUpdate {
  apply_to?: RecurrenceApplyTo;
  scheduled_at?: string;
  duration_minutes?: number;
  lesson_type?: LessonType;
  online_link?: string | null;
}

export interface LessonUpdate {
  scheduled_at?: string;
  duration_minutes?: number;
  lesson_type?: LessonType;
  online_link?: string;
  notes?: string;
}

export interface GroupAddStudentBody {
  student_id: number;
}

// ---------------------------------------------------------------------------
// Parâmetros de listagem
// ---------------------------------------------------------------------------

export interface ListLessonsParams {
  student_id?: number;
  teacher_id?: number;
  status?: LessonStatus;
  from_date?: string;
  to_date?: string;
  skip?: number;
  limit?: number;
}

// ---------------------------------------------------------------------------
// Funções de API
// ---------------------------------------------------------------------------

export function listLessons(params: ListLessonsParams = {}): Promise<Page<LessonList>> {
  const qs = new URLSearchParams();
  if (params.student_id) qs.set('student_id', String(params.student_id));
  if (params.teacher_id) qs.set('teacher_id', String(params.teacher_id));
  if (params.status)     qs.set('status', params.status);
  if (params.from_date)  qs.set('from_date', params.from_date);
  if (params.to_date)    qs.set('to_date', params.to_date);
  if (params.skip !== undefined) qs.set('skip', String(params.skip));
  if (params.limit !== undefined) qs.set('limit', String(params.limit));
  return api.get<Page<LessonList>>(`/api/v1/schedule/lessons/?${qs}`);
}

export const getWeeklySchedule = (weekStart?: string, teacherId?: number, includeCancelled = false) => {
  const qs = new URLSearchParams();
  if (weekStart)  qs.set('week_start', weekStart);
  if (teacherId)  qs.set('teacher_id', String(teacherId));
  if (includeCancelled) qs.set('include_cancelled', 'true');
  return api.get<WeeklySchedule>(`/api/v1/schedule/week?${qs}`);
};

export const getLesson = (id: number) =>
  api.get<LessonRead>(`/api/v1/schedule/lessons/${id}`);

/** Lista os alunos da mesma aula em grupo (mesmo group_id). Vazia se individual. */
export const listGroupMembers = (id: number) =>
  api.get<LessonGroupMember[]>(`/api/v1/schedule/lessons/${id}/group`);

/** Adiciona aluno ao grupo da aula (atômico — sem janela de inconsistência). */
export const addStudentToGroup = (lessonId: number, body: GroupAddStudentBody) =>
  api.post<LessonRead>(`/api/v1/schedule/lessons/${lessonId}/group/add-student`, body);

export interface SeriesAddStudentResponse {
  added_count: number;
  skipped_duplicate_count: number;
  skipped_conflict_count: number;
  series_total: number;
}

/** Adiciona aluno em TODAS as aulas futuras da série recorrente. */
export const addStudentToSeries = (lessonId: number, body: { student_id: number }) =>
  api.post<SeriesAddStudentResponse>(`/api/v1/schedule/lessons/${lessonId}/series/add-student`, body);

export const createLesson = (body: LessonCreate) =>
  api.post<BulkLessonCreateResponse>('/api/v1/schedule/lessons/', body);

export const createRecurringLessons = (body: RecurringLessonCreate) =>
  api.post<RecurringLessonCreateResponse>('/api/v1/schedule/lessons/recurring', body);

export interface GroupLessonCreate {
  student_ids: number[];
  teacher_id: number;
  lesson_type?: LessonType;
  scheduled_at: string;
  duration_minutes?: number;
  online_link?: string;
  notes?: string;
}

/** Cria N lessons no mesmo slot/professor compartilhando group_id (atômico). */
export const createGroupLessons = (body: GroupLessonCreate) =>
  api.post<LessonRead[]>('/api/v1/schedule/lessons/group', body);

export interface GroupRecurringCreate {
  student_ids: number[];
  teacher_id: number;
  lesson_type?: LessonType;
  duration_minutes?: number;
  online_link?: string;
  weekdays: number[];
  start_date: string;
  end_date?: string;
  start_time?: string;
  max_occurrences?: number;
}

/** Série recorrente em grupo. (semanas × alunos) lessons. */
export const createRecurringGroupLessons = (body: GroupRecurringCreate) =>
  api.post<RecurringLessonCreateResponse>('/api/v1/schedule/lessons/group/recurring', body);

export const updateLesson = (id: number, body: LessonUpdate) =>
  api.patch<LessonRead>(`/api/v1/schedule/lessons/${id}`, body);

export const updateLessonSeries = (id: number, body: RecurringLessonUpdate) =>
  api.patch<LessonRead[]>(`/api/v1/schedule/lessons/${id}/series`, body);

export const completeLesson = (id: number, status: 'completed' | 'no_show', notes?: string) =>
  api.post<LessonRead>(`/api/v1/schedule/lessons/${id}/complete`, { status, notes });

export type LessonScope = 'occurrence' | 'occurrence_group' | 'student_forward' | 'group_forward' | 'series';

export const cancelLesson = (id: number, reason?: string, cancelSeries = false, scope: LessonScope = 'occurrence') =>
  api.post<LessonRead>(`/api/v1/schedule/lessons/${id}/cancel`,
    { reason: reason ?? null, cancel_series: cancelSeries, scope });

/** Restaura aula CANCELLED como SCHEDULED em novo horário. Preserva Lesson.id. */
export const restoreLessonRescheduled = (id: number, body: { scheduled_at: string; duration_minutes: number }) =>
  api.post<LessonRead>(`/api/v1/schedule/lessons/${id}/restore-rescheduled`, body);

export interface RescheduleResponse {
  original: LessonRead;
  new_lesson: LessonRead;
}

/** Marca aula como RESCHEDULED (laranja) e cria nova aula agendada no novo horário. */
export const rescheduleLesson = (
  id: number,
  body: { new_scheduled_at: string; duration_minutes?: number; reason?: string }
): Promise<RescheduleResponse> =>
  api.post<RescheduleResponse>(`/api/v1/schedule/lessons/${id}/reschedule`, body);

export const deleteLesson = (id: number, scope: LessonScope = 'occurrence'): Promise<void> =>
  api.del<void>(`/api/v1/schedule/lessons/${id}?scope=${scope}`);

// ---------------------------------------------------------------------------
// Labels
// ---------------------------------------------------------------------------

export const LESSON_TYPE_LABELS: Record<LessonType, string> = {
  presential:   'Presencial',
  online:       'Online',
  conversation: 'Conversação',
  trial:        'Experimental',
};

export const LESSON_STATUS_LABELS: Record<LessonStatus, string> = {
  scheduled:    'Agendada',
  completed:    'Realizada',
  cancelled:    'Cancelada',
  no_show:      'Falta',
  rescheduled:  'Remarcada',
};

export const LESSON_STATUS_COLORS: Record<LessonStatus, string> = {
  scheduled:    'bg-blue-100 text-blue-700',
  completed:    'bg-green-100 text-green-700',
  cancelled:    'bg-gray-100 text-gray-500',
  no_show:      'bg-red-100 text-red-700',
  rescheduled:  'bg-orange-100 text-orange-700',
};

export const WEEKDAY_SHORT = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom'];
export const WEEKDAY_FULL  = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo'];

// ---------------------------------------------------------------------------
// Capacidade produtiva
// ---------------------------------------------------------------------------

export interface TeacherCapacity {
  teacher_id: number;
  teacher_name: string;
  capacity_total: number;
  occupied: number;
  blocked: number;
  available: number;
  occupation_rate: number | null;
}

export interface CapacityTotals {
  capacity_total: number;
  occupied: number;
  blocked: number;
  available: number;
  occupation_rate: number | null;
  // Receita potencial: slots livres × ticket médio.
  revenue_potential: number;
  ticket_average_monthly: number;
  revenue_per_hour: number;
}

export interface ScheduleCapacityResponse {
  from_date: string;
  to_date: string;
  slot_minutes: number;
  teachers: TeacherCapacity[];
  totals: CapacityTotals;
}

export const getScheduleCapacity = (params: {
  from_date: string;
  to_date: string;
  teacher_id?: number;
  slot_minutes?: number;
}): Promise<ScheduleCapacityResponse> => {
  const qs = new URLSearchParams({ from_date: params.from_date, to_date: params.to_date });
  if (params.teacher_id) qs.set('teacher_id', String(params.teacher_id));
  if (params.slot_minutes) qs.set('slot_minutes', String(params.slot_minutes));
  return api.get<ScheduleCapacityResponse>(`/api/v1/schedule/capacity?${qs}`);
};

// ---------------------------------------------------------------------------
// Disponibilidade semanal do professor
// ---------------------------------------------------------------------------

export interface AvailabilitySlotRead {
  id: number;
  tenant_id: number;
  teacher_id: number;
  weekday: number;
  start_time: string;  // "HH:MM:SS"
  end_time: string;
  is_active: boolean;
  created_at: string;
}

export interface AvailabilitySlotCreate {
  teacher_id: number;
  weekday: number;
  start_time: string;
  end_time: string;
}

export const listAvailability = (teacher_id?: number): Promise<AvailabilitySlotRead[]> => {
  const qs = new URLSearchParams();
  if (teacher_id) qs.set('teacher_id', String(teacher_id));
  return api.get<AvailabilitySlotRead[]>(`/api/v1/schedule/availability/?${qs}`);
};

export const createAvailability = (body: AvailabilitySlotCreate): Promise<AvailabilitySlotRead> =>
  api.post<AvailabilitySlotRead>('/api/v1/schedule/availability/', body);

export const deleteAvailability = (slot_id: number): Promise<void> =>
  api.del<void>(`/api/v1/schedule/availability/${slot_id}`);

// ---------------------------------------------------------------------------
// Bloqueios de horário
// ---------------------------------------------------------------------------

export interface TimeBlockCreate {
  teacher_id: number;
  starts_at: string;  // ISO datetime
  ends_at: string;
  reason?: string;
}

export interface TimeBlockCreateResponse extends TimeBlockRead {
  affected_lessons_count: number;
}

export const listBlocks = (params: { teacher_id?: number; from_date?: string; to_date?: string } = {}): Promise<TimeBlockRead[]> => {
  const qs = new URLSearchParams();
  if (params.teacher_id) qs.set('teacher_id', String(params.teacher_id));
  if (params.from_date) qs.set('from_date', params.from_date);
  if (params.to_date) qs.set('to_date', params.to_date);
  return api.get<TimeBlockRead[]>(`/api/v1/schedule/blocks/?${qs}`);
};

export const createBlock = (body: TimeBlockCreate): Promise<TimeBlockCreateResponse> =>
  api.post<TimeBlockCreateResponse>('/api/v1/schedule/blocks/', body);

export const deleteBlock = (block_id: number): Promise<void> =>
  api.del<void>(`/api/v1/schedule/blocks/${block_id}`);
