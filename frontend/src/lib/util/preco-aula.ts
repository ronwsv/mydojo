/**
 * Cálculo da calculadora pública de faturamento do professor (/ferramentas/calculadora-preco-aula).
 *
 * Mesma fórmula do artigo "Quanto cobrar por aula particular de inglês":
 *   preço por hora = (renda desejada + custos) ÷ horas vendidas
 * com três ajustes que mudam bastante o resultado na vida real:
 *   - férias: semanas sem aula no ano não geram receita;
 *   - faltas não pagas: parte das horas agendadas não vira dinheiro;
 *   - impostos sobre o faturamento: o preço precisa cobrir o imposto também.
 */

export interface PrecoAulaInput {
  /** Quanto o professor quer tirar por mês, já líquido (R$). */
  rendaDesejada: number;
  /** Custos mensais: internet, plataformas, material, sistema, contador, DAS do MEI… (R$). */
  custosMensais: number;
  /** Horas de aula agendadas por semana. */
  horasSemana: number;
  /** Semanas sem aula no ano (férias, recesso). */
  semanasFerias: number;
  /** % das horas agendadas que se perdem com faltas/cancelamentos não pagos. */
  faltasPct: number;
  /** % de imposto sobre o faturamento (0 para MEI: o DAS entra nos custos). */
  impostoPct: number;
}

export interface PrecoAulaResultado {
  /** Horas que viram receita por mês, já descontadas férias e faltas. */
  horasVendidasMes: number;
  /** Quanto precisa faturar por mês (renda + custos + impostos). */
  faturamentoMes: number;
  /** Preço mínimo por hora, sem arredondar. */
  precoHora: number;
  /** Preço mínimo arredondado para cima, em múltiplos de R$ 5. */
  precoSugerido: number;
  /** Mensalidade de 1 e 2 aulas de 1 h por semana (4 e 8 aulas no mês). */
  mensal1x: number;
  mensal2x: number;
  /** Preço com o posicionamento de até 40% acima, citado no artigo. */
  precoPosicionado: number;
}

/** Faixa de mercado por hora citada no artigo (média nacional). */
export const FAIXA_MERCADO = { min: 50, max: 80 } as const;

const SEMANAS_ANO = 52;

function clamp(n: number, min: number, max: number): number {
  if (!Number.isFinite(n)) return min;
  return Math.min(Math.max(n, min), max);
}

function ceilTo(n: number, step: number): number {
  return Math.ceil(n / step) * step;
}

/** null quando não há horas vendidas (o cálculo não faz sentido). */
export function calcularPrecoAula(raw: PrecoAulaInput): PrecoAulaResultado | null {
  const renda = clamp(raw.rendaDesejada, 0, 1_000_000);
  const custos = clamp(raw.custosMensais, 0, 1_000_000);
  const horasSemana = clamp(raw.horasSemana, 0, 80);
  const ferias = clamp(raw.semanasFerias, 0, 26);
  const faltas = clamp(raw.faltasPct, 0, 90) / 100;
  const imposto = clamp(raw.impostoPct, 0, 50) / 100;

  const semanasMes = (SEMANAS_ANO - ferias) / 12;
  const horasVendidasMes = horasSemana * semanasMes * (1 - faltas);
  if (horasVendidasMes <= 0 || renda + custos <= 0) return null;

  // O imposto incide sobre o faturamento: fatura F tal que F × (1 − imposto) = renda + custos.
  const faturamentoMes = (renda + custos) / (1 - imposto);
  const precoHora = faturamentoMes / horasVendidasMes;
  const precoSugerido = ceilTo(precoHora, 5);

  return {
    horasVendidasMes,
    faturamentoMes,
    precoHora,
    precoSugerido,
    mensal1x: precoSugerido * 4,
    mensal2x: precoSugerido * 8,
    precoPosicionado: ceilTo(precoSugerido * 1.4, 5),
  };
}

/* ─── Modo inverso: "cobro X, quanto vou ganhar?" ───────────────────────── */

export interface GanhoAulaInput {
  /** Preço cobrado por hora de aula (R$). */
  precoHora: number;
  custosMensais: number;
  horasSemana: number;
  semanasFerias: number;
  faltasPct: number;
  impostoPct: number;
}

export interface GanhoAulaResultado {
  horasVendidasMes: number;
  /** Faturamento bruto por mês (preço × horas vendidas). */
  faturamentoMes: number;
  /** Imposto pago por mês. */
  impostoMes: number;
  /** O que sobra no bolso: faturamento − imposto − custos. Pode ser negativo. */
  rendaLiquida: number;
  /** Mensalidade equivalente a 1 e 2 aulas de 1 h por semana. */
  mensal1x: number;
  mensal2x: number;
  /** Cenário com posicionamento 40% acima: preço e renda líquida. */
  precoPosicionado: number;
  rendaPosicionada: number;
}

/**
 * Converte uma mensalidade em preço por hora: o plano cobre `aulasSemana` aulas
 * de 1 h por semana, 4 semanas no mês (mesma convenção da mensalidade do modo direto).
 */
export function mensalidadeParaHora(mensalidade: number, aulasSemana: number): number {
  const m = clamp(mensalidade, 0, 1_000_000);
  const a = clamp(aulasSemana, 1, 7);
  return m / (a * 4);
}

/** null quando não há horas vendidas. */
export function calcularGanhoAula(raw: GanhoAulaInput): GanhoAulaResultado | null {
  const preco = clamp(raw.precoHora, 0, 100_000);
  const custos = clamp(raw.custosMensais, 0, 1_000_000);
  const horasSemana = clamp(raw.horasSemana, 0, 80);
  const ferias = clamp(raw.semanasFerias, 0, 26);
  const faltas = clamp(raw.faltasPct, 0, 90) / 100;
  const imposto = clamp(raw.impostoPct, 0, 50) / 100;

  const semanasMes = (SEMANAS_ANO - ferias) / 12;
  const horasVendidasMes = horasSemana * semanasMes * (1 - faltas);
  if (horasVendidasMes <= 0 || preco <= 0) return null;

  const faturamentoMes = preco * horasVendidasMes;
  const impostoMes = faturamentoMes * imposto;
  const rendaLiquida = faturamentoMes - impostoMes - custos;

  const precoPosicionado = ceilTo(preco * 1.4, 5);
  const rendaPosicionada = precoPosicionado * horasVendidasMes * (1 - imposto) - custos;

  return {
    horasVendidasMes,
    faturamentoMes,
    impostoMes,
    rendaLiquida,
    mensal1x: preco * 4,
    mensal2x: preco * 8,
    precoPosicionado,
    rendaPosicionada,
  };
}
