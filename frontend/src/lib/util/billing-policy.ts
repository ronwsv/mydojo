/**
 * Política de cobrança padrão sugerida pela plataforma, baseada no CDC
 * (Código de Defesa do Consumidor — art. 52 §1º limita multa de mora a 2%).
 *
 * Aplicada quando o aluno não tem default próprio configurado.
 * Professor pode alterar caso a caso, por sua conta e risco.
 */
export const LEGAL_DEFAULT_POLICY = {
  discount_rate: 2,      // % desconto antecipado (pontualidade)
  discount_days: 0,      // só no dia do vencimento — interpretação conservadora
  fine_rate: 2,          // CDC art. 52 §1º — máximo legal
  interest_rate: 1,      // taxa mensal mais comum em contratos de consumo
} as const;

export const LEGAL_POLICY_EXPLANATION =
  'Sugestão baseada no CDC (art. 52 §1º): multa máxima 2%, juros 1% ao mês e ' +
  'desconto-pontualidade 2%. Alterar é responsabilidade do professor.';
