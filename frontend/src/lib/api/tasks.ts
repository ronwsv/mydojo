import { api } from './client';

// ---------------------------------------------------------------------------
// Tipos
// ---------------------------------------------------------------------------

export interface TaskQueued {
  task_id: string;
  status: string;
  message: string;
}

export interface TaskStatus {
  task_id: string;
  state: 'PENDING' | 'STARTED' | 'SUCCESS' | 'FAILURE' | 'RETRY';
  result: Record<string, unknown> | null;
  error: string | null;
}

// ---------------------------------------------------------------------------
// Funções de API
// ---------------------------------------------------------------------------

export const triggerGenerateInvoices = (referenceMonth?: string) =>
  api.post<TaskQueued>('/api/v1/tasks/generate-invoices',
    referenceMonth ? { reference_month: referenceMonth } : {});

export const triggerMarkOverdue = () =>
  api.post<TaskQueued>('/api/v1/tasks/mark-overdue', {});

export const triggerLessonReminders = () =>
  api.post<TaskQueued>('/api/v1/tasks/lesson-reminders', {});

export const triggerPaymentReminders = () =>
  api.post<TaskQueued>('/api/v1/tasks/payment-reminders', {});

export const getTaskStatus = (taskId: string) =>
  api.get<TaskStatus>(`/api/v1/tasks/${taskId}`);
