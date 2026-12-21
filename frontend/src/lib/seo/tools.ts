/**
 * Ferramentas e modelos grátis do site. Fonte única para a página
 * /ferramentas, o rodapé e o ItemList do schema. A planilha mora num artigo
 * do blog (o download fica lá), por isso o caminho não é /ferramentas/...
 */
export interface FreeTool {
  path: string;
  name: string;
  /** Nome curto para rodapé e menus. */
  short: string;
  description: string;
  cta: string;
  kind: 'Calculadora' | 'Gerador' | 'Planilha';
}

export const FREE_TOOLS: FreeTool[] = [
  {
    path: '/ferramentas/calculadora-preco-aula',
    name: 'Calculadora de hora-aula do professor particular',
    short: 'Calculadora de hora-aula',
    description:
      'Descubra quanto cobrar por hora de aula a partir da renda que você quer e dos seus custos, já contando férias, faltas e impostos. Ou veja quanto vai ganhar com o valor que já cobra.',
    cta: 'Calcular minha hora-aula',
    kind: 'Calculadora',
  },
  {
    path: '/ferramentas/gerador-politica-cancelamento',
    name: 'Gerador de política de cancelamento de aula particular',
    short: 'Gerador de política de cancelamento',
    description:
      'Escolha o aviso mínimo, o limite de reposições e o que acontece na falta sem aviso, e copie uma política de faltas pronta para o contrato. Também baixa em Word.',
    cta: 'Gerar minha política',
    kind: 'Gerador',
  },
  {
    path: '/blog/planilha-controle-aulas-particulares',
    name: 'Planilha de controle de aulas particulares',
    short: 'Planilha de controle de aulas',
    description:
      'Alunos, aulas, faltas, reposições e mensalidades em um só arquivo, com resumo do mês e o valor da sua hora. Abre no Excel e no Google Planilhas.',
    cta: 'Baixar a planilha',
    kind: 'Planilha',
  },
];
