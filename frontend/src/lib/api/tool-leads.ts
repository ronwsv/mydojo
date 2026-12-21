/**
 * Ferramentas grátis do site: "Receber por e-mail" (público) e a lista de
 * leads do super-admin. Espelha backend/app/api/v1/endpoints/tool_leads.py.
 */
import { adminApi } from './admin-client';
import { api, ApiError, fieldErrors } from './client';
import type { PoliticaInput } from '$lib/util/politica-cancelamento';

export const emailPolitica = (body: {
  email: string;
  marketing_opt_in: boolean;
  website: string;
  politica: PoliticaInput;
}) => api.post<{ ok: boolean }>('/api/v1/public/tools/politica-cancelamento/email', body);

/** Estado da calculadora de faturamento enviado ao servidor (só números e opções). */
export interface CalculoEnvio {
  modo: 'cobrar' | 'ganhar';
  cobranca: 'hora' | 'mensalidade';
  rendaDesejada: number | null;
  custosMensais: number | null;
  horasSemana: number | null;
  semanasFerias: number | null;
  faltasPct: number | null;
  impostoPct: number | null;
  precoHoraInformado: number | null;
  mensalidadeInformada: number | null;
  aulasSemanaPlano: number | null;
}

export const emailCalculo = (body: { email: string; marketing_opt_in: boolean; website: string; calculo: CalculoEnvio }) =>
  api.post<{ ok: boolean }>('/api/v1/public/tools/calculadora/email', body);

/**
 * Mensagem de erro do "Receber por e-mail". `rotulos` traduz o nome de um campo
 * da ferramenta (ex.: "professor") para o rótulo que a pessoa vê na tela.
 */
export function mensagemErroEnvio(e: unknown, rotulos: Record<string, string> = {}): string {
  if (e instanceof ApiError) {
    if (e.status === 422) {
      const f = fieldErrors(e.detail);
      const campo = Object.keys(f).find((k) => k in rotulos);
      return f.email ?? (campo ? `${rotulos[campo]}: ${f[campo]}` : e.message);
    }
    // 429 do limite por IP (mensagem genérica do servidor) ou do limite do endereço.
    if (e.status === 429 && !e.message.startsWith('Este endereço')) {
      return 'Muitos pedidos seguidos. Tente de novo mais tarde.';
    }
    return e.message;
  }
  return 'Não foi possível enviar agora. Verifique a conexão e tente de novo.';
}

export interface ToolLead {
  id: number;
  email: string;
  tool: string;
  marketing_opt_in: boolean;
  opt_in_at: string | null;
  unsubscribed_at: string | null;
  request_count: number;
  last_sent_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export const listToolLeads = () => adminApi.get<ToolLead[]>('/api/v1/admin/tool-leads/');

export const TOOL_LABELS: Record<string, string> = {
  'gerador-politica-cancelamento': 'Gerador de política de cancelamento',
  'calculadora-preco-aula': 'Calculadora de hora-aula',
};
