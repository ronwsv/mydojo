import { api } from './client';

// ---------------------------------------------------------------------------
// Tipos
// ---------------------------------------------------------------------------

export type NotificationChannel = 'email' | 'whatsapp';
export type NotificationStatus  = 'sent' | 'failed';
export type NotificationTemplate =
  | 'welcome'
  | 'lesson_reminder'
  | 'invoice'
  | 'invoice_reminder'
  | 'payment_confirmation'
  | 'contract_signature_request'
  | 'contract_renewal'
  | 'trial_expiring'
  | 'announcement'
  | 'platform_payment_failed'
  | 'platform_welcome'
  | 'platform_broadcast';

export interface NotificationConfig {
  id: number;
  tenant_id: number;
  event_type: NotificationTemplate;
  email_enabled: boolean;
  whatsapp_enabled: boolean;
  custom_email_subject: string | null;
  custom_email_html: string | null;
  custom_whatsapp_text: string | null;
  updated_at: string;
}

export interface NotificationConfigUpdate {
  email_enabled?: boolean;
  whatsapp_enabled?: boolean;
  custom_email_subject?: string | null;
  custom_email_html?: string | null;
  custom_whatsapp_text?: string | null;
}

export interface NotificationResult {
  sent: boolean;
  channel: NotificationChannel;
  recipient: string;
  error: string | null;
}

export interface BulkReminderResult {
  total_eligible: number;
  sent: number;
  failed: number;
  skipped: number;
}

export interface AnnouncementResult {
  total_recipients: number;
  sent_email: number;
  sent_whatsapp: number;
  failed: number;
  skipped: number;
}

export interface AnnouncementRequest {
  subject: string;
  body: string;
  channels: NotificationChannel[];
}

export interface NotificationLogRead {
  id: number;
  tenant_id: number;
  channel: NotificationChannel;
  template: NotificationTemplate;
  recipient_email: string | null;
  recipient_phone: string | null;
  ref_type: string | null;
  ref_id: number | null;
  status: NotificationStatus;
  error_detail: string | null;
  sent_at: string;
  created_by: number | null;
}

// ---------------------------------------------------------------------------
// Funções de API — Email
// ---------------------------------------------------------------------------

export const sendLessonReminder = (lessonId: number) =>
  api.post<NotificationResult>(`/api/v1/notifications/lessons/${lessonId}/remind`);

/**
 * Envia o lembrete da aula pro email do PRÓPRIO usuário logado (não pro aluno).
 * Usado pra validar end-to-end que o horário sai correto antes de mandar pro
 * aluno. Não conta em NotificationLog. Vê POST /lessons/{id}/remind-self.
 */
export const sendLessonReminderSelf = (lessonId: number) =>
  api.post<NotificationResult>(`/api/v1/notifications/lessons/${lessonId}/remind-self`);

export const sendBulkLessonReminder = () =>
  api.post<BulkReminderResult>('/api/v1/notifications/lessons/remind-bulk');

export const sendInvoice = (invoiceId: number) =>
  api.post<NotificationResult>(`/api/v1/notifications/invoices/${invoiceId}/send`);

export const sendInvoiceReminder = (invoiceId: number) =>
  api.post<NotificationResult>(`/api/v1/notifications/invoices/${invoiceId}/remind`);

export const sendWelcome = (studentId: number) =>
  api.post<NotificationResult>(`/api/v1/notifications/students/${studentId}/welcome`);

// ---------------------------------------------------------------------------
// Funções de API — WhatsApp
// ---------------------------------------------------------------------------

export const WHATSAPP_UNAVAILABLE_HINT = 'WhatsApp indisponível no momento';

// Sessão WAHA da plataforma fora de WORKING → telas desabilitam opções de WhatsApp.
// Em erro na consulta assume disponível: o backend recusa o envio de qualquer forma.
export const getWhatsAppAvailability = (): Promise<boolean> =>
  api
    .get<{ available: boolean }>('/api/v1/notifications/whatsapp-availability')
    .then((r) => r.available)
    .catch(() => true);

export const sendLessonReminderWhatsApp = (lessonId: number) =>
  api.post<NotificationResult>(`/api/v1/notifications/lessons/${lessonId}/remind-whatsapp`);

export const sendBulkLessonReminderWhatsApp = () =>
  api.post<BulkReminderResult>('/api/v1/notifications/lessons/remind-bulk-whatsapp');

export const sendInvoiceWhatsApp = (invoiceId: number) =>
  api.post<NotificationResult>(`/api/v1/notifications/invoices/${invoiceId}/send-whatsapp`);

export const sendInvoiceReminderWhatsApp = (invoiceId: number) =>
  api.post<NotificationResult>(`/api/v1/notifications/invoices/${invoiceId}/remind-whatsapp`);

export const sendWelcomeWhatsApp = (studentId: number) =>
  api.post<NotificationResult>(`/api/v1/notifications/students/${studentId}/welcome-whatsapp`);

// ---------------------------------------------------------------------------
// Log
// ---------------------------------------------------------------------------

export const getNotificationLogs = (limit = 50, skip = 0) =>
  api.get<NotificationLogRead[]>(`/api/v1/notifications/logs?limit=${limit}&skip=${skip}`);

/** Comunicado livre (owner/admin) para todos os alunos ativos. */
export const sendAnnouncement = (data: AnnouncementRequest) =>
  api.post<AnnouncementResult>('/api/v1/notifications/announcements', data);

export const sendPaymentConfirmation = (invoiceId: number) =>
  api.post<NotificationResult>(`/api/v1/notifications/invoices/${invoiceId}/payment-confirmation`);

export const sendPaymentConfirmationWhatsApp = (invoiceId: number) =>
  api.post<NotificationResult>(`/api/v1/notifications/invoices/${invoiceId}/payment-confirmation-whatsapp`);

export const sendContractRenewalAlert = (contractId: number) =>
  api.post<NotificationResult>(`/api/v1/notifications/contracts/${contractId}/renewal-alert`);

export const sendContractRenewalAlertWhatsApp = (contractId: number) =>
  api.post<NotificationResult>(`/api/v1/notifications/contracts/${contractId}/renewal-alert-whatsapp`);

// ---------------------------------------------------------------------------
// Config de notificações
// ---------------------------------------------------------------------------

export const getNotificationConfigs = () =>
  api.get<NotificationConfig[]>('/api/v1/notifications/configs');

export const updateNotificationConfig = (eventType: NotificationTemplate, data: NotificationConfigUpdate) =>
  api.patch<NotificationConfig>(`/api/v1/notifications/configs/${eventType}`, data);

export const testNotificationEmail = (eventType: NotificationTemplate, email: string) =>
  api.post<NotificationResult>(`/api/v1/notifications/configs/${eventType}/test-email`, { email });

export const testNotificationWhatsApp = (eventType: NotificationTemplate, phone: string) =>
  api.post<NotificationResult>(`/api/v1/notifications/configs/${eventType}/test-whatsapp`, { phone });

// ---------------------------------------------------------------------------
// Labels
// ---------------------------------------------------------------------------

export const TEMPLATE_LABELS: Record<NotificationTemplate, string> = {
  welcome:                    'Boas-vindas',
  lesson_reminder:            'Lembrete de aula',
  invoice:                    'Cobrança',
  invoice_reminder:           'Lembrete de pagamento',
  payment_confirmation:       'Confirmação de pagamento',
  contract_signature_request: 'Pedido de assinatura de contrato',
  contract_renewal:           'Renovação de contrato',
  trial_expiring:             'Trial expirando',
  announcement:               'Comunicado',
  platform_payment_failed:    'Pagamento Bazarof em atraso',
  platform_welcome:           'Boas-vindas Bazarof',
  platform_broadcast:         'Comunicado Bazarof',
};

export const TEMPLATE_VARS: Record<NotificationTemplate, string[]> = {
  welcome:                    ['{nome_aluno}', '{escola}'],
  lesson_reminder:            ['{nome_aluno}', '{escola}', '{data_hora_aula}', '{duracao}', '{tipo_aula}', '{link_aula}'],
  invoice:                    ['{nome_aluno}', '{escola}', '{valor}', '{vencimento}', '{mes_referencia}', '{link_fatura}'],
  invoice_reminder:           ['{nome_aluno}', '{escola}', '{valor}', '{vencimento}', '{dias_atraso}'],
  payment_confirmation:       ['{nome_aluno}', '{escola}', '{valor}', '{data_pagamento}', '{mes_referencia}'],
  contract_signature_request: ['{nome_aluno}', '{escola}', '{titulo_contrato}', '{link_assinatura}'],
  contract_renewal:           ['{nome_aluno}', '{escola}', '{titulo_contrato}', '{vencimento}', '{dias_restantes}'],
  trial_expiring:             [],
  announcement:               [],
  platform_payment_failed:    [],
  platform_welcome:           [],
  platform_broadcast:         [],
};

export const CHANNEL_LABELS: Record<NotificationChannel, string> = {
  email:     'E-mail',
  whatsapp:  'WhatsApp',
};

export const STATUS_COLORS: Record<NotificationStatus, string> = {
  sent:   'bg-green-100 text-green-700',
  failed: 'bg-red-100 text-red-600',
};
