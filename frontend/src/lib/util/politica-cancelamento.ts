/**
 * Texto do gerador público de política de cancelamento
 * (/ferramentas/gerador-politica-cancelamento). Puro: recebe as escolhas e
 * devolve a lista de regras [título, texto] na ordem do modelo do artigo
 * /blog/politica-de-cancelamento-de-aula-particular.
 */

export type Modalidade = 'pacote' | 'avulsa';
export type Canal = 'whatsapp' | 'email' | 'portal' | 'telefone';
export type ForaPrazo = 'aula_dada' | 'reposicao' | 'parcial';
export type Limite = '1' | '2' | '3' | '1a4';
export type Feriados = 'incluidas' | 'repostas' | 'nao_cobradas';
export type FeriasRegra = 'sem_cobranca' | 'mantida';

export interface PoliticaInput {
  professor: string;
  aluno: string;
  horario: string;
  modalidade: Modalidade;
  antecedencia: string; // horas
  limite: Limite;
  canais: Canal[];
  foraPrazo: ForaPrazo;
  parcialPct: number;
  prazo: string; // dias
  acumula: boolean;
  tolerancia: boolean;
  toleranciaMin: number;
  feriados: Feriados;
  ferias: string;
  feriasRegra: FeriasRegra;
  excecoes: boolean;
  vigencia: string; // yyyy-mm-dd
}

export const POLITICA_TITULO = 'Política de faltas, cancelamento e remarcação';

const CANAIS: Record<Canal, string> = {
  whatsapp: 'pelo WhatsApp',
  email: 'por e-mail',
  portal: 'pelo portal do aluno',
  telefone: 'por telefone',
};

function joinOu(list: string[]): string {
  if (list.length <= 1) return list[0] ?? '';
  return `${list.slice(0, -1).join(', ')} ou ${list[list.length - 1]}`;
}

function formatDate(iso: string): string {
  const p = iso.split('-');
  return p.length === 3 ? `${p[2]}/${p[1]}/${p[0]}` : iso;
}

const clamp = (v: number, min: number, max: number, def: number) =>
  Number.isFinite(v) ? Math.min(max, Math.max(min, Math.round(v))) : def;

export function gerarPolitica(raw: PoliticaInput): [string, string][] {
  const s = {
    ...raw,
    horario: raw.horario.trim(),
    ferias: raw.ferias.trim(),
    parcialPct: clamp(raw.parcialPct, 10, 100, 50),
    toleranciaMin: clamp(raw.toleranciaMin, 5, 60, 20),
  };
  // "Já está na mensalidade" / "mensalidade mantida" não existem para quem cobra por aula.
  const feriados = s.modalidade === 'avulsa' && s.feriados === 'incluidas' ? 'nao_cobradas' : s.feriados;
  const feriasRegra = s.modalidade === 'avulsa' ? 'sem_cobranca' : s.feriasRegra;

  const h = `${s.antecedencia} horas`;
  const items: [string, string][] = [];

  items.push([
    'Horário reservado',
    s.horario
      ? `O aluno tem um horário fixo reservado: ${s.horario}. Esse horário não é oferecido a outros alunos enquanto o contrato estiver em vigor.`
      : 'O aluno tem um horário fixo reservado, combinado na matrícula. Esse horário não é oferecido a outros alunos enquanto o contrato estiver em vigor.',
  ]);

  const canal = s.canais.length ? `, ${joinOu(s.canais.map((c) => CANAIS[c]))}` : ', pelo canal combinado na matrícula';
  items.push(['Remarcação com aviso', `O aluno pode remarcar a aula sem custo desde que avise com pelo menos ${h} de antecedência${canal}.`]);

  items.push([
    'Aviso fora do prazo',
    s.foraPrazo === 'reposicao'
      ? `Cancelamentos com menos de ${h} de antecedência só são repostos se ainda houver reposição disponível no mês. Caso contrário, contam como aula dada.`
      : s.foraPrazo === 'parcial'
        ? `Cancelamentos com menos de ${h} de antecedência geram cobrança de ${s.parcialPct}% do valor da aula e não geram reposição.`
        : `Cancelamentos com menos de ${h} de antecedência contam como aula dada e não geram reposição.`,
  ]);

  items.push([
    'Falta sem aviso',
    s.modalidade === 'avulsa'
      ? 'A ausência sem aviso conta como aula dada: é cobrada normalmente e não gera reposição.'
      : 'A ausência sem aviso conta como aula dada e não gera reposição.',
  ]);

  let lim: string;
  if (s.limite === '1a4') lim = 'O aluno tem direito a 1 reposição a cada 4 aulas.';
  else {
    const n = Number(s.limite);
    lim = `O aluno tem direito a até ${n} ${n === 1 ? 'reposição' : 'reposições'} por mês.`;
  }
  lim += s.acumula
    ? ' Reposições não usadas podem ser usadas apenas no mês seguinte.'
    : ' Reposições não usadas no período não se acumulam.';
  items.push(['Limite de reposições', lim]);

  items.push([
    'Prazo da reposição',
    `A reposição deve acontecer em até ${s.prazo} dias a partir da aula remarcada, em horário disponível na agenda do professor.`,
  ]);

  let atraso = 'Em caso de atraso do aluno, a aula termina no horário previsto.';
  if (s.tolerancia) atraso += ` Se o aluno não chegar nem avisar em até ${s.toleranciaMin} minutos, a aula conta como falta sem aviso.`;
  items.push(['Atrasos', atraso]);

  items.push([
    'Faltas do professor',
    'Se o professor precisar cancelar ou se atrasar, a aula será reposta integralmente, sem custo e sem contar no limite de reposições.',
  ]);

  if (s.excecoes) {
    items.push([
      'Situações excepcionais',
      'Casos de doença comprovada, emergências ou outras situações excepcionais serão analisados individualmente.',
    ]);
  }

  let fer =
    feriados === 'repostas'
      ? 'As aulas que caírem em feriados nacionais serão repostas em data combinada.'
      : feriados === 'nao_cobradas'
        ? 'As aulas que caírem em feriados nacionais não serão cobradas.'
        : 'As aulas que caírem em feriados nacionais já estão consideradas no valor da mensalidade e não geram reposição.';
  if (s.ferias) {
    fer +=
      feriasRegra === 'mantida'
        ? ` Durante as férias (${s.ferias}), não há aulas e a mensalidade é mantida.`
        : ` Durante as férias (${s.ferias}), não há aulas nem cobrança.`;
  }
  items.push(['Feriados e férias', fer]);

  items.push([
    'Vigência e mudanças',
    (s.vigencia
      ? `Esta política faz parte do contrato de prestação de serviços e vale a partir de ${formatDate(s.vigencia)}.`
      : 'Esta política faz parte do contrato de prestação de serviços e vale durante toda a sua vigência.') +
      ' Qualquer mudança será combinada por escrito, com antecedência, e só valerá para os meses seguintes.',
  ]);

  return items;
}

export function partesPolitica(s: Pick<PoliticaInput, 'professor' | 'aluno'>): string[] {
  const parts: string[] = [];
  if (s.professor.trim()) parts.push(`Professor(a): ${s.professor.trim()}`);
  if (s.aluno.trim()) parts.push(`Aluno(a): ${s.aluno.trim()}`);
  return parts;
}

export function politicaComoTexto(s: PoliticaInput, items: [string, string][]): string {
  const lines = [POLITICA_TITULO, ''];
  const parts = partesPolitica(s);
  if (parts.length) lines.push(...parts, '');
  items.forEach(([t, txt], i) => lines.push(`${i + 1}. ${t}. ${txt}`));
  return lines.join('\n');
}

function esc(t: string): string {
  return t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/** HTML que o Word abre como documento (.doc). Tudo escapado: nomes vêm do usuário. */
export function politicaComoWordHtml(s: PoliticaInput, items: [string, string][]): string {
  const parts = partesPolitica(s);
  return (
    '<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>' +
    esc(POLITICA_TITULO) +
    '</title><style>body{font-family:Calibri,Arial,sans-serif;font-size:12pt;line-height:1.5}h1{font-size:16pt;color:#1e3a5f}.p{color:#555}li{margin-bottom:8pt}.f{margin-top:24pt;font-size:9pt;color:#777}</style></head><body>' +
    `<h1>${esc(POLITICA_TITULO)}</h1>` +
    (parts.length ? `<p class="p">${esc(parts.join(' · '))}</p>` : '') +
    '<ol>' +
    items.map(([t, txt]) => `<li><strong>${esc(t)}.</strong> ${esc(txt)}</li>`).join('') +
    '</ol>' +
    '<p>Aluno(a) ou responsável: ______________________________</p>' +
    '<p>Professor(a): ______________________________</p>' +
    '<p>Local e data: ______________________________</p>' +
    '<p class="f">Gerado no Bazarof (bazarof.com.br). Modelo de referência: não substitui a orientação de um advogado.</p>' +
    '</body></html>'
  );
}
