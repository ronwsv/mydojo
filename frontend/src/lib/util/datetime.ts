// Helpers de timezone usados no agendamento.
// Centralizados aqui porque a tela de Agenda e o wizard de Matrícula compartilham
// o mesmo form de criação de aulas.
//
// REGRA: a Bazarof opera SEMPRE em America/Sao_Paulo (UTC-3 fixo desde 2019
// — Brasil aboliu o horário de verão). NÃO usamos o fuso do navegador porque:
//   1. Professor pode estar viajando e ver hora de outro país.
//   2. SO do user pode estar com fuso configurado errado.
//   3. Bot / API integration não tem navegador (timezone "indefinido").
//
// Por isso forçamos offset `-03:00` em vez de usar `Date#getTimezoneOffset()`.

/** Offset fixo de São Paulo em formato ISO ("-03:00"). */
export const SAO_PAULO_OFFSET = '-03:00';

/** IANA name — usado em formatadores Intl que aceitam timeZone. */
export const SAO_PAULO_TZ = 'America/Sao_Paulo';

/**
 * Constrói ISO 8601 com offset fixo de São Paulo a partir de uma data civil
 * e um horário em SP. Ex:
 *   toLocalISO("2026-05-14", "09:00") → "2026-05-14T09:00:00-03:00"
 *
 * O backend converte automaticamente para UTC antes de salvar (datetime
 * aware → astimezone(UTC)).
 */
export function toLocalISO(dateStr: string, timeStr: string): string {
  return `${dateStr}T${timeStr}:00${SAO_PAULO_OFFSET}`;
}

/**
 * Hora "HH:MM" em SP → mesma string com sufixo ":00" para o backend.
 *
 * Antes convertíamos para UTC aqui (causava bug de overflow do dia em
 * horários >= 21h SP — recorrência de segunda 23h SP virava domingo 02h UTC,
 * aparecendo no dia errado). Agora o backend recebe a hora em SP e usa
 * `combine_sp_to_utc(start_date, start_time)` para produzir o instante
 * correto sem mudar a data civil.
 *
 * Nome mantido por compatibilidade com call-sites; a função não converte
 * mais para UTC.
 */
export function localTimeToUTC(timeStr: string): string {
  return `${timeStr}:00`;
}

/** Extrai "YYYY-MM-DD" em horário de São Paulo a partir de uma string ISO. */
export function localDateKey(iso: string): string {
  // Intl.DateTimeFormat em pt-BR + timeZone fixo SP é independente do SO/navegador.
  const d = new Date(iso);
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: SAO_PAULO_TZ,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(d);
  const y = parts.find((p) => p.type === 'year')?.value ?? '0000';
  const m = parts.find((p) => p.type === 'month')?.value ?? '01';
  const day = parts.find((p) => p.type === 'day')?.value ?? '01';
  return `${y}-${m}-${day}`;
}

/**
 * "YYYY-MM-DD" a partir de um `Date` interpretado como **data civil** (lê
 * year/month/day diretamente).
 *
 * Importante: NÃO use `d.toISOString()` aqui — `Date`s construídos via
 * `new Date(year, month, day)` (calendário mensal, `startOfGridWeek`) são
 * meia-noite no fuso do NAVEGADOR. Para um browser em UTC, o instante UTC
 * que `toISOString()` produz cai no dia anterior em SP, deslocando o
 * calendário inteiro. Ler `getFullYear/Month/Date` ignora o fuso e devolve
 * a data civil que o caller pretendia.
 */
export function toISODate(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

/** Soma N meses a uma data. */
export function addMonths(d: Date, months: number): Date {
  const r = new Date(d);
  r.setMonth(r.getMonth() + months);
  return r;
}

/** Mapeia getDay() (JS: 0=dom..6=sáb) para o weekday da API (0=seg..6=dom). */
export function jsWeekdayToApi(jsDay: number): number {
  return jsDay === 0 ? 6 : jsDay - 1;
}

/** Soma N dias a uma data (preserva hora local). */
export function addDays(d: Date, days: number): Date {
  const r = new Date(d);
  r.setDate(r.getDate() + days);
  return r;
}

/** Retorna o domingo da semana que contém a data (week start = domingo, para
 *  alinhar com o calendário mensal estilo Samsung). */
export function startOfGridWeek(d: Date): Date {
  const r = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  r.setDate(r.getDate() - r.getDay()); // getDay() = 0 (dom) .. 6 (sáb)
  return r;
}

/** Compara ano/mês/dia ignorando hora. */
export function isSameDay(a: Date, b: Date): boolean {
  return (
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate()
  );
}

/**
 * Retorna o índice do dia da semana de hoje em São Paulo (0=seg … 6=dom),
 * independente do timezone do navegador. Use em componentes que precisam
 * saber "qual dia é hoje em SP" — evita que às 21h SP (= 00h UTC do dia
 * seguinte) o browser em UTC abra o dia errado.
 */
export function todayWeekdayIndexSP(): number {
  const short = new Intl.DateTimeFormat('en-CA', {
    timeZone: SAO_PAULO_TZ,
    weekday: 'short',
  }).format(new Date());
  const map: Record<string, number> = { Mon: 0, Tue: 1, Wed: 2, Thu: 3, Fri: 4, Sat: 5, Sun: 6 };
  return map[short] ?? 0;
}

/**
 * Retorna o range "YYYY-MM-DD" da semana corrente em SP (segunda → domingo).
 *
 * Espelha a lógica de `get_weekly_schedule` no backend (today - weekday()).
 * Hoje sábado 14/06 → range 09/06 a 15/06. Sob domingo 23h59 vira segunda
 * 00h e troca pra próxima semana — combinando com a mentalidade
 * "esta semana" do usuário.
 */
export function currentWeekRangeSP(): { fromDate: string; toDate: string } {
  // hoje em SP — extrai YYYY-MM-DD via localDateKey (já estável em SP).
  const todayStr = localDateKey(new Date().toISOString());
  const [y, m, d] = todayStr.split('-').map(Number);
  // Constrói Date a partir das partes em fuso local do navegador. Como só
  // usamos year/month/day depois (via toISODate), o fuso do construtor não
  // afeta o resultado.
  const today = new Date(y, m - 1, d);
  const weekdayIdx = todayWeekdayIndexSP(); // 0=seg..6=dom
  const monday = new Date(today);
  monday.setDate(today.getDate() - weekdayIdx);
  const sunday = new Date(monday);
  sunday.setDate(monday.getDate() + 6);
  return {
    fromDate: toISODate(monday),
    toDate: toISODate(sunday),
  };
}

/**
 * Formata um ISO UTC do backend como "HH:MM" em São Paulo, independente do
 * fuso do navegador. Use em tabelas/cards onde aparece só o horário.
 */
export function formatTimeSP(iso: string): string {
  return new Intl.DateTimeFormat('pt-BR', {
    timeZone: SAO_PAULO_TZ,
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(iso));
}

/**
 * Formata um ISO UTC do backend como "DD/MM/YYYY HH:MM" em São Paulo.
 */
export function formatDateTimeSP(iso: string): string {
  return new Intl.DateTimeFormat('pt-BR', {
    timeZone: SAO_PAULO_TZ,
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(iso));
}

/**
 * Formata um ISO UTC (com hora) como "DD/MM/YYYY" em SP. Use quando o
 * backend retorna `datetime` mas só queremos a data civil.
 */
export function formatDateSP(iso: string): string {
  return new Intl.DateTimeFormat('pt-BR', {
    timeZone: SAO_PAULO_TZ,
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  }).format(new Date(iso));
}

/**
 * Formata uma string de date pura ("YYYY-MM-DD") como "DD/MM/YYYY".
 * Sem isso, `new Date("2026-06-15").toLocaleDateString()` no fuso SP
 * vira 14/06 (interpreta como meia-noite UTC → 21h do dia anterior em SP).
 * Anchoramos em meio-dia SP pra evitar qualquer ambiguidade.
 */
export function formatPlainDateBR(dateStr: string): string {
  // "2026-06-15" → "2026-06-15T12:00:00-03:00" → DD/MM/YYYY no fuso SP
  return new Intl.DateTimeFormat('pt-BR', {
    timeZone: SAO_PAULO_TZ,
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  }).format(new Date(`${dateStr}T12:00:00${SAO_PAULO_OFFSET}`));
}

/**
 * Formata uma string de date pura ("YYYY-MM-DD") como "15 de junho de 2026".
 */
export function formatPlainDateLongBR(dateStr: string): string {
  return new Intl.DateTimeFormat('pt-BR', {
    timeZone: SAO_PAULO_TZ,
    day: '2-digit',
    month: 'long',
    year: 'numeric',
  }).format(new Date(`${dateStr}T12:00:00${SAO_PAULO_OFFSET}`));
}

/**
 * Formata um ISO UTC como "15 de junho de 2026" em SP. Use em
 * cabeçalhos/títulos que querem o nome do mês por extenso.
 */
export function formatDateLongSP(iso: string): string {
  return new Intl.DateTimeFormat('pt-BR', {
    timeZone: SAO_PAULO_TZ,
    day: '2-digit',
    month: 'long',
    year: 'numeric',
  }).format(new Date(iso));
}
