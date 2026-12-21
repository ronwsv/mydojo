import { api } from './client';

// ---------------------------------------------------------------------------
// Tipos (espelham app/schemas/dashboard.py)
// ---------------------------------------------------------------------------

export interface StudentStats {
  total: number;
  active: number;
  paused: number;
  defaulter: number;
  inactive: number;
  new_this_month: number;
}

export interface FinancialStats {
  revenue_this_month: number;
  pending_this_month: number;
  overdue_total: number;
  defaulters_count: number;
  paid_count: number;
  pending_count: number;
  overdue_count: number;
}

export interface ScheduleStats {
  completed: number;
  no_show: number;
  scheduled_remaining: number;
  attendance_rate: number | null;
}

export interface UpcomingLesson {
  id: number;
  student_id: number;
  student_name: string;
  scheduled_at: string; // ISO datetime
  duration_minutes: number;
  lesson_type: string;
  /** Null = aula avulsa (sem série). Preenchido = parte de série recorrente. */
  recurrence_group_id: number | null;
}

export interface DashboardOverview {
  students: StudentStats;
  financial: FinancialStats;
  schedule: ScheduleStats;
  upcoming_today: UpcomingLesson[];
}

export interface MonthlyRevenue {
  month: string; // "YYYY-MM"
  paid: number;
  pending: number;
  overdue: number;
}

export interface FinancialTrend {
  months: MonthlyRevenue[];
}

export interface LevelDistribution  { level: string; count: number }
export interface LanguageDistribution { language: string; count: number }
export interface ContractTypeDistribution { contract_type: string; count: number }

export interface StudentBreakdown {
  by_level: LevelDistribution[];
  by_language: LanguageDistribution[];
  by_contract_type: ContractTypeDistribution[];
}

export interface WeeklyLessons {
  week_start: string; // "YYYY-MM-DD"
  completed: number;
  no_show: number;
  cancelled: number;
}

export interface TopStudent {
  student_id: number;
  student_name: string;
  lessons_count: number;
}

export interface ScheduleBreakdown {
  attendance_rate_30d: number | null;
  weekly_trend: WeeklyLessons[];
  top_students: TopStudent[];
}

// ---------------------------------------------------------------------------
// Alertas operacionais + KPIs
// ---------------------------------------------------------------------------

export interface AlertStudent {
  student_id: number;
  student_name: string;
  email: string | null;
}

export interface AlertInvoice {
  invoice_id: number;
  student_id: number;
  student_name: string;
  amount: number;
  due_date: string; // "YYYY-MM-DD"
}

export interface AlertContract {
  contract_id: number;
  student_id: number;
  student_name: string;
  contract_title: string;
  valid_until: string; // "YYYY-MM-DD"
  days_until: number;
}

export interface StudentWithoutLesson {
  student_id: number;
  student_name: string;
  days_since_last_lesson: number | null;
}

export interface OperationalAlerts {
  defaulters: AlertStudent[];
  invoices_due_soon: AlertInvoice[];
  contracts_expiring: AlertContract[];
  students_without_lesson: StudentWithoutLesson[];
}

export interface DashboardKPIs {
  mrr: number;
  revenue_received: number;
  revenue_expected: number;
  overdue_amount: number;
  defaulter_rate: number; // 0..1
  active_students: number;
  defaulter_students: number;
}

// ---------------------------------------------------------------------------
// Funções de API
// ---------------------------------------------------------------------------

export const getDashboardOverview = () =>
  api.get<DashboardOverview>('/api/v1/dashboard/overview');

export const getFinancialTrend = (months = 6) =>
  api.get<FinancialTrend>(`/api/v1/dashboard/financial?months=${months}`);

export const getStudentBreakdown = () =>
  api.get<StudentBreakdown>('/api/v1/dashboard/students');

export const getScheduleBreakdown = (weeks = 8) =>
  api.get<ScheduleBreakdown>(`/api/v1/dashboard/schedule?weeks=${weeks}`);

export const getDashboardAlerts = (daysAhead = 30, inactiveDays = 7) =>
  api.get<OperationalAlerts>(`/api/v1/dashboard/alerts?days_ahead=${daysAhead}&inactive_days=${inactiveDays}`);

export const getDashboardKPIs = () =>
  api.get<DashboardKPIs>('/api/v1/dashboard/kpis');
