import { api, type Page } from './client';

// ---------------------------------------------------------------------------
// Enums
// ---------------------------------------------------------------------------

export type InvoiceStatus = 'pending' | 'paid' | 'overdue' | 'pending_cancel' | 'cancelled';
export type InvoiceType   = 'monthly' | 'package' | 'single' | 'manual';
export type BillingType   = 'PIX' | 'BOLETO' | 'CREDIT_CARD' | 'MANUAL' | 'PRO_BONO';

// ---------------------------------------------------------------------------
// Interfaces
// ---------------------------------------------------------------------------

export interface InvoiceList {
  id: number;
  student_id: number | null;
  /**
   * Resolvido server-side via JOIN com students. Null pra entradas avulsas
   * (sem student_id). UI renderiza "Entrada avulsa" nesse caso e cai em
   * `#${student_id}` só como defesa em profundidade.
   */
  student_name: string | null;
  amount: number;
  paid_amount: number | null;
  due_date: string;
  paid_at: string | null;
  status: InvoiceStatus;
  billing_type: BillingType;
  invoice_type: InvoiceType;
  reference_month: string | null;
  asaas_invoice_url: string | null;
  /** % desconto antecipado. Null = sem desconto configurado. */
  discount_rate: number | null;
  /** Dias antes do vencimento que valem o desconto. 0 = só no próprio dia. */
  discount_days: number | null;
  /** % multa por atraso. */
  fine_rate: number | null;
  /** % juros ao mês por atraso. */
  interest_rate: number | null;
}

export interface InvoiceRead extends InvoiceList {
  tenant_id: number;
  description: string | null;
  paid_amount: number | null;
  asaas_payment_id: string | null;
  asaas_pix_qrcode: string | null;
  asaas_pix_copy_paste: string | null;
  // Cancelamento / lifecycle
  cancelled_at: string | null;
  cancel_reason_category: string | null;
  cancel_reason: string | null;
  asaas_cancel_attempts: number;
  asaas_last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface FinancialStats {
  month: string;
  total_invoiced: number;
  total_received: number;
  total_pending: number;
  total_overdue: number;
  invoices_count: number;
  paid_count: number;
  pending_count: number;
  overdue_count: number;
}

export interface DefaulterItem {
  student_id: number;
  student_name: string;
  invoice_id: number;
  amount: number;
  due_date: string;
  days_overdue: number;
}

export interface InvoiceCreate {
  student_id?: number;
  amount: number;
  description?: string;
  invoice_type?: InvoiceType;
  billing_type?: BillingType;
  due_date: string;
  reference_month?: string;
  /** Política de cobrança. Quando undefined, backend copia de Student.default_*. */
  discount_rate?: number;
  discount_days?: number;
  fine_rate?: number;
  interest_rate?: number;
}

export interface BulkInvoiceCreate extends InvoiceCreate {
  /** 1 a 24 mensalidades consecutivas. 1 = mesma semântica do POST /invoices/. */
  repeat_months: number;
}

export interface BulkInvoiceResult {
  created: InvoiceRead[];
  /** reference_months pulados por dedup (formato "YYYY-MM"). */
  skipped: string[];
  /** Erros inesperado por mês ("YYYY-MM: motivo"). */
  errors: string[];
}

export interface GenerateMonthlyRequest {
  reference_month: string;
  billing_type?: BillingType;
  due_day?: number;
  send_to_asaas?: boolean;
}

export interface AsaasFailure {
  invoice_id: number;
  student_id: number | null;
  student_name: string;
  reason: string;
}

export interface GenerateMonthlyResult {
  reference_month: string;
  created: number;
  skipped: number;
  errors: number;
  invoice_ids: number[];
  asaas_sent?: number;
  asaas_errors?: number;
  asaas_failures?: AsaasFailure[];
}

export interface SendPendingResult {
  asaas_sent: number;
  asaas_errors: number;
  asaas_failures: AsaasFailure[];
  skipped_no_pending: boolean;
}

export interface SyncOverdueResult {
  updated_invoices: number;
  updated_students: number;
}

// ---------------------------------------------------------------------------
// Parâmetros de listagem
// ---------------------------------------------------------------------------

export interface ListInvoicesParams {
  student_id?: number;
  status?: InvoiceStatus;
  /** Excluir cobranças com este status. Ignorado se `status` for setado. */
  exclude_status?: InvoiceStatus;
  reference_month?: string;
  /** Nome do aluno; o backend ignora acentos e maiúsculas. */
  search?: string;
  order?: 'due_date' | 'student';
  skip?: number;
  limit?: number;
}

// ---------------------------------------------------------------------------
// Funções de API
// ---------------------------------------------------------------------------

export function listInvoices(params: ListInvoicesParams = {}): Promise<Page<InvoiceList>> {
  const qs = new URLSearchParams();
  if (params.student_id)      qs.set('student_id', String(params.student_id));
  // `status` ganha de `exclude_status` no backend; cliente já evita mandar
  // os dois pra não passar combinação ambígua.
  if (params.status) {
    qs.set('status', params.status);
  } else if (params.exclude_status) {
    qs.set('exclude_status', params.exclude_status);
  }
  if (params.reference_month) qs.set('reference_month', params.reference_month);
  if (params.search?.trim()) qs.set('search', params.search.trim());
  if (params.order && params.order !== 'due_date') qs.set('order', params.order);
  if (params.skip !== undefined) qs.set('skip', String(params.skip));
  if (params.limit !== undefined) qs.set('limit', String(params.limit));
  return api.get<Page<InvoiceList>>(`/api/v1/financial/invoices/?${qs}`);
}

export const getFinancialStats = (referenceMonth?: string) => {
  const qs = referenceMonth ? `?reference_month=${referenceMonth}` : '';
  return api.get<FinancialStats>(`/api/v1/financial/stats${qs}`);
};

export function getDefaulters(params: { skip?: number; limit?: number } = {}): Promise<Page<DefaulterItem>> {
  const qs = new URLSearchParams();
  if (params.skip !== undefined) qs.set('skip', String(params.skip));
  if (params.limit !== undefined) qs.set('limit', String(params.limit));
  const tail = qs.toString();
  return api.get<Page<DefaulterItem>>(`/api/v1/financial/defaulters${tail ? '?' + tail : ''}`);
}

export const createInvoice = (body: InvoiceCreate) =>
  api.post<InvoiceRead>('/api/v1/financial/invoices/', body);

export const createBulkMonthlyInvoices = (body: BulkInvoiceCreate) =>
  api.post<BulkInvoiceResult>('/api/v1/financial/invoices/bulk-monthly', body);

export const markPaid = (invoiceId: number, paidAmount?: number) =>
  api.post<InvoiceRead>(`/api/v1/financial/invoices/${invoiceId}/mark-paid`,
    { paid_amount: paidAmount ?? null, paid_at: null });

export interface InvoiceUpdate {
  /** YYYY-MM-DD. Backend recusa datas mais de 90 dias no passado, fatura
   *  já paga/cancelada, ou que já foi enviada ao Asaas. */
  due_date: string;
}

export const updateInvoice = (invoiceId: number, body: InvoiceUpdate) =>
  api.patch<InvoiceRead>(`/api/v1/financial/invoices/${invoiceId}`, body);

import type { TerminationReason } from './students';

export interface CancelInvoicePayload {
  reason_category?: TerminationReason | null;
  reason_text?: string | null;
}

export const cancelInvoice = (invoiceId: number, body: CancelInvoicePayload = {}) =>
  api.post<InvoiceRead>(`/api/v1/financial/invoices/${invoiceId}/cancel`, body);

export const retryAsaasCancel = (invoiceId: number, opts: { force?: boolean } = {}) => {
  const qs = opts.force ? '?force=true' : '';
  return api.post<InvoiceRead>(`/api/v1/financial/invoices/${invoiceId}/retry-asaas-cancel${qs}`, {});
};

export const generateMonthly = (body: GenerateMonthlyRequest) =>
  api.post<GenerateMonthlyResult>('/api/v1/financial/invoices/generate-monthly', body);

export const syncOverdue = () =>
  api.post<SyncOverdueResult>('/api/v1/financial/sync-overdue', {});

/** Envia em lote todas faturas PENDING sem asaas_payment_id pro Asaas.
 *  Idempotente. Use `reference_month` pra restringir a um mês (ex: "2026-07"). */
export const sendPendingToAsaas = (referenceMonth?: string) => {
  const qs = referenceMonth ? `?reference_month=${encodeURIComponent(referenceMonth)}` : '';
  return api.post<SendPendingResult>(`/api/v1/financial/invoices/send-pending-to-asaas${qs}`, {});
};

export const sendToAsaas = (invoiceId: number) =>
  api.post<InvoiceRead>(`/api/v1/financial/invoices/${invoiceId}/send-to-asaas`, {});

/** Consulta o status atual no Asaas e atualiza a fatura local (recovery
 *  quando o webhook não chegou). Reusa a state machine do webhook. */
export const syncInvoiceWithAsaas = (invoiceId: number) =>
  api.post<InvoiceRead>(`/api/v1/financial/invoices/${invoiceId}/sync-with-asaas`, {});

// ---------------------------------------------------------------------------
// Labels
// ---------------------------------------------------------------------------

export const STATUS_LABELS: Record<InvoiceStatus, string> = {
  pending:        'Pendente',
  paid:           'Pago',
  overdue:        'Vencido',
  pending_cancel: 'Aguardando Asaas (retry automático)',
  cancelled:      'Cancelado',
};

export const STATUS_COLORS: Record<InvoiceStatus, string> = {
  pending:        'bg-amber-100 text-amber-700',
  paid:           'bg-green-100 text-green-700',
  overdue:        'bg-red-100 text-red-700',
  pending_cancel: 'bg-yellow-100 text-yellow-800',
  cancelled:      'bg-gray-100 text-gray-500',
};

// Sufixo "(Asaas)" deixa explícito quais formas geram cobrança no gateway —
// professor reconhece de cara o que vira fatura externa vs registro local.
// Manual = lançamento sem gateway. Pró bono = isenção (paid_amount=0).
export const BILLING_LABELS: Record<BillingType, string> = {
  PIX:         'PIX (Asaas)',
  BOLETO:      'Boleto (Asaas)',
  CREDIT_CARD: 'Cartão (Asaas)',
  MANUAL:      'Manual',
  PRO_BONO:    'Pró bono',
};

export const TYPE_LABELS: Record<InvoiceType, string> = {
  monthly: 'Mensalidade',
  package: 'Pacote',
  single:  'Avulso',
  manual:  'Manual',
};

// ---------------------------------------------------------------------------
// Expenses
// ---------------------------------------------------------------------------

export type ExpenseCategory = 'rent' | 'utilities' | 'salary' | 'pro_labore' | 'teacher_payment' | 'material' | 'marketing' | 'tax' | 'other';
export type ExpenseStatus = 'pending' | 'paid';

export const EXPENSE_CATEGORY_LABELS: Record<ExpenseCategory, string> = {
  rent:       'Aluguel',
  utilities:  'Água / Luz / Internet',
  salary:     'Salários / Honorários',
  pro_labore: 'Pró-labore',
  teacher_payment: 'Pagamento de professores',
  material:   'Material didático',
  marketing:  'Marketing',
  tax:        'Impostos / Taxas',
  other:      'Outros',
};

export interface ExpenseRead {
  id: number;
  tenant_id: number;
  description: string;
  amount: number;
  category: ExpenseCategory;
  expense_date: string;
  notes: string | null;
  status: ExpenseStatus;
  paid_at: string | null;
  recurring_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface ExpenseCreate {
  description: string;
  amount: number;
  category: ExpenseCategory;
  expense_date: string;
  notes?: string;
  status?: ExpenseStatus;
}

export type ExpenseUpdate = Partial<ExpenseCreate>;

// ---------------------------------------------------------------------------
// Financial Report
// ---------------------------------------------------------------------------

export interface IncomeItem {
  id: number;
  student_name: string;
  description: string | null;
  amount: number;
  paid_amount: number | null;
  paid_at: string | null;
  reference_month: string | null;
  billing_type: string;
  status: InvoiceStatus;
}

export interface FinancialReportSummary {
  total_income: number;
  total_expenses: number;
  balance: number;
}

export interface FinancialReport {
  period_start: string;
  period_end: string;
  income: IncomeItem[];
  expenses: ExpenseRead[];
  summary: FinancialReportSummary;
}

export const listExpenses = (params: { start_date?: string; end_date?: string; category?: string } = {}) => {
  const qs = new URLSearchParams();
  if (params.start_date) qs.set('start_date', params.start_date);
  if (params.end_date)   qs.set('end_date',   params.end_date);
  if (params.category)   qs.set('category',   params.category);
  return api.get<ExpenseRead[]>(`/api/v1/financial/expenses/?${qs}`);
};

export const createExpense = (body: ExpenseCreate) =>
  api.post<ExpenseRead>('/api/v1/financial/expenses/', body);

export const updateExpense = (id: number, body: ExpenseUpdate) =>
  api.patch<ExpenseRead>(`/api/v1/financial/expenses/${id}`, body);

export const deleteExpense = (id: number) =>
  api.del<void>(`/api/v1/financial/expenses/${id}`);

export const payExpense = (id: number) =>
  api.post<ExpenseRead>(`/api/v1/financial/expenses/${id}/pay`, {});

// ---------------------------------------------------------------------------
// Despesas recorrentes + fluxo de caixa projetado
// ---------------------------------------------------------------------------

export interface RecurringExpense {
  id: number;
  description: string;
  amount: number;
  category: ExpenseCategory;
  day_of_month: number;
  start_date: string;
  end_date: string | null;
  is_active: boolean;
}

export interface RecurringExpenseCreate {
  description: string;
  amount: number;
  category: ExpenseCategory;
  day_of_month: number;
  start_date: string;
  end_date?: string | null;
}

export const listRecurringExpenses = () =>
  api.get<RecurringExpense[]>('/api/v1/financial/recurring-expenses/');

export const createRecurringExpense = (body: RecurringExpenseCreate) =>
  api.post<RecurringExpense>('/api/v1/financial/recurring-expenses/', body);

export const updateRecurringExpense = (id: number, body: Partial<RecurringExpenseCreate> & { is_active?: boolean }) =>
  api.patch<RecurringExpense>(`/api/v1/financial/recurring-expenses/${id}`, body);

export const deleteRecurringExpense = (id: number) =>
  api.del<void>(`/api/v1/financial/recurring-expenses/${id}`);

export const launchRecurringExpense = (id: number, month?: string) =>
  api.post<ExpenseRead>(`/api/v1/financial/recurring-expenses/${id}/launch${month ? `?month=${month}` : ''}`, {});

export interface CashFlowMonth {
  month: string;
  is_future: boolean;
  income_realized: number;
  income_expected: number;
  income_overdue: number;
  expense_realized: number;
  expense_expected: number;
  balance: number;
  cumulative_balance: number;
}

export const getCashFlow = (past = 3, future = 6) =>
  api.get<{ months: CashFlowMonth[] }>(`/api/v1/financial/cash-flow?past=${past}&future=${future}`);

export const getFinancialReport = (startDate: string, endDate: string, invoiceStatus?: string) => {
  const qs = new URLSearchParams({ start_date: startDate, end_date: endDate });
  if (invoiceStatus) qs.set('status', invoiceStatus);
  return api.get<FinancialReport>(`/api/v1/financial/report?${qs}`);
};
