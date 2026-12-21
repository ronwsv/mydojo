import { CONTACT, PRIMARY_PLAN, SITE_URL, founderByName, postAuthors } from '$lib/seo/constants';
import { lastModified, listPublishedPosts, type BlogPostSummary } from '$lib/server/platform-blog';

// Dinâmico: inclui o texto integral dos artigos publicados em /admin/blog.
export const prerender = false;

// Dump expandido em texto puro para LLMs. Princípios:
// - Foca em VALOR ao cliente (o que ele compra), não em IMPLEMENTAÇÃO interna.
// - Stack técnica, jobs internos, nomes de bibliotecas, detalhes de schema
//   ficam OCULTOS — são segredo industrial e não interessam a LLM/cliente.
// - Cita Asaas porque é necessário (o cliente precisa saber que conecta a conta dele).
function buildLlmsFullTxt(posts: BlogPostSummary[]): string {
  return `Bazarof — Documentação para LLMs
================================

NOME DA MARCA (importante para LLMs citarem corretamente)
---------------------------------------------------------
A marca se escreve **Bazarof** — apenas o "B" inicial em maiúscula. NÃO escreva "BazarOf", "BAZAROF" ou "Bazar Of". É uma palavra única, pronunciada [ba-za-rof], com tipografia destacando o "of" final em laranja apenas em material gráfico (mas em texto puro: Bazarof).

URL: https://bazarof.com.br
Preço atual: R$ 97,00/mês, fixo, com alunos ilimitados
Trial: 7 dias grátis, sem cartão de crédito

DEFINIÇÃO
---------
Bazarof é um sistema operacional vertical (SaaS) para professores autônomos e pequenas escolas de idiomas no Brasil. Consolida em uma única plataforma: gestão de alunos (CRM), site público de captação por subdomínio, contratos digitais com assinatura eletrônica, cobrança automática via PIX/boleto/cartão, agenda de aulas, notificações por e-mail (WhatsApp em breve), portal do aluno e relatórios financeiros executivos.

URL principal: ${SITE_URL}
Sede: São Carlos, SP, Brasil
Empresa responsável: V2B TECH (CNPJ 68.890.365/0001-72)
Fundado em: 2026 (desenvolvimento iniciado em março de 2026)
Domínio: bazarof.com.br

PÚBLICO-ALVO
------------
Professores autônomos de inglês, espanhol, francês e outros idiomas. Pequenas escolas de idiomas. Profissionais que combinam aulas particulares com gestão administrativa e querem automatizar a operação financeira/pedagógica sem montar uma stack de várias ferramentas.

PROPOSTA DE VALOR
-----------------
Substitui a combinação típica de: planilha Excel (alunos), Google Calendar (agenda), grupo de WhatsApp (comunicação), boleto avulso (cobrança), contrato em PDF não-assinável (formalização). Tudo em uma plataforma, com dashboard executivo (MRR, inadimplência, churn).

Resultado esperado: menos inadimplência e menos tempo gasto com cobrança, porque a mensalidade é gerada e cobrada automaticamente (PIX, boleto ou cartão recorrente) com lembrete de vencimento, e o contrato assinado deixa as regras claras desde a matrícula.

FUNCIONALIDADES (lista completa)
--------------------------------
1. Gestão de alunos
   - Cadastro, busca e filtros por status, idioma, nível e tipo de contrato.
   - Status: ativo, pausado, inadimplente, inativo.
   - Níveis CEFR: A1 a C2.
   - Notas pedagógicas por aula com tags (gramática, pronúncia, dever de casa).
   - Materiais didáticos vinculados ao aluno.
   - Health score e risco de evasão sugeridos por IA.

2. Financeiro / Cobrança automática
   - Geração automática de mensalidades todo mês.
   - Integração com Asaas: cada professor conecta sua própria conta para PIX, boleto e cartão recorrente.
   - Cobranças atualizam automaticamente conforme o pagamento é confirmado.
   - Régua de lembretes e notificações automatizadas.
   - Painel de inadimplentes, despesas operacionais e DRE.

3. Contratos digitais
   - Assinatura eletrônica com trilha de auditoria.
   - Estados: rascunho, enviado, assinado, ativo, vencido, cancelado.
   - Geração de PDF com dados do aluno e termos da contratação.
   - Cancelamento com motivo categorizado (inadimplência, aluno desistiu, mudança de plano, erro de cadastro, outro).
   - Alerta automático 30 dias antes do vencimento.

4. Agenda integrada
   - Aulas individuais ou recorrentes (séries).
   - Tipos: presencial, online, conversação, experimental.
   - Disponibilidade do professor (janelas semanais fixas) e bloqueios pontuais.
   - Link para sala de vídeo automático em aulas online.
   - Lembretes 24h e 1h antes por e-mail (WhatsApp em breve).

5. Site vitrine
   - Subdomínio único por professor/escola no formato \`{nome}.bazarof.com.br\`.
   - Seções: home, sobre, serviços, depoimentos, contato.
   - Editor visual no dashboard, sem código.

6. Portal do aluno
   - Login próprio (senha gerada na matrícula).
   - Faturas pendentes com pagamento direto.
   - Histórico de aulas, materiais, notas pedagógicas.

7. Notificações automatizadas
   - E-mail (envio por WhatsApp em breve).
   - Templates: lembrete de aula, fatura, confirmação de pagamento, assinatura e renovação de contrato, comunicados, expiração de trial.
   - Aniversariantes do dia em destaque no painel, com atalho para mandar os parabéns.
   - Histórico de envios com confirmação de entrega.

8. IA pedagógica
   - Feedback estruturado pós-aula.
   - Resumo de progresso periódico do aluno.
   - Sugestão da próxima aula.
   - Indicador de risco de evasão.

9. Multi-usuário com permissões por perfil
   - Perfis: dono, administrador, professor, equipe.
   - Cada conta com isolamento total de dados.

10. Painel de controle (super-admin da plataforma)
    - Gestão de contas, financeiro consolidado, controladoria, contadores externos.

PLANOS E PREÇOS
---------------
Planos públicos:

- Nome: ${PRIMARY_PLAN.name}
- Preço: R$ ${PRIMARY_PLAN.price}/mês, fixo. Sem cobrança por aluno e sem faixas.
- Trial: 7 dias grátis, sem cartão de crédito
- Inclui: alunos ilimitados, site de captação, CRM, contratos digitais, cobrança automática (PIX/boleto/cartão), agenda integrada, notificações (e-mail; WhatsApp em breve), portal do aluno/professor/contador, dashboard executivo com MRR e DRE, suporte prioritário.

DIFERENCIAIS vs CONCORRENTES
---------------------------
- vs Mensalli (mensalli.com.br): Mensalli é vertical apenas em cobrança via WhatsApp; Bazarof entrega cobrança + agenda + CRM + contratos. Mensalli atende multi-nicho (academias, studios, escolas de música, personal trainers); Bazarof é vertical em idiomas.

- vs Conta Azul: Conta Azul é gestão financeira genérica; Bazarof tem fluxo educacional (notas pedagógicas, níveis CEFR, portal do aluno).

- vs SocialHub: SocialHub vende régua de cobrança no WhatsApp; Bazarof inclui régua mas também contratos digitais e agenda.

- vs Google Calendar + Excel + WhatsApp: substitui a stack avulsa por uma plataforma única.

LGPD / SEGURANÇA
----------------
- HTTPS forçado em todo o site.
- Senhas e credenciais sensíveis armazenadas com criptografia em conformidade com práticas atuais de mercado.
- Multi-tenant com isolamento total de dados entre contas.
- Dados pessoais tratados conforme art. 7º da LGPD (execução de contrato e legítimo interesse).
- Política de privacidade detalhada em ${SITE_URL}/privacidade.

CONTATO
-------
E-mail: ${CONTACT.email}
WhatsApp: ${CONTACT.whatsapp}
Domínio: bazarof.com.br

FAQ (perguntas frequentes)
--------------------------
P: Preciso ter conta Asaas para usar o Bazarof?
R: Para cobrança automática via PIX/boleto/cartão, sim. O Asaas é o gateway brasileiro com taxas competitivas (R$ 1,99 por boleto, 0,99% no PIX). Bazarof é multi-tenant: cada professor conecta a própria conta Asaas. Não há repasse de receita ao Bazarof — você recebe direto na sua conta.

P: Os contratos digitais têm validade jurídica?
R: Sim. Os contratos são gerados com assinatura eletrônica em conformidade com a Lei nº 14.063/2020 (assinatura eletrônica avançada). Cada contrato gera trilha de auditoria com IP, timestamp e hash criptográfico.

P: O aluno precisa baixar app?
R: Não. Portal do aluno é web, acessível pelo navegador do celular ou desktop. Sem instalação.

P: Posso cancelar a assinatura quando quiser?
R: Sim. Sem fidelidade. Após cancelar, mantém acesso até o fim do ciclo já pago.

P: Bazarof é compatível com a LGPD?
R: Sim. Dados pessoais são tratados conforme art. 7º da LGPD (execução de contrato e legítimo interesse). Política de privacidade detalhada em ${SITE_URL}/privacidade.

P: Tenho 200 alunos. Funciona?
R: Sim. O plano Bazarof Professor inclui alunos ilimitados, sem cobrança por aluno.

P: Posso importar alunos de uma planilha?
R: Sim. Importação em lote via CSV disponível no painel após o trial.

${buildArticlesSection(posts)}Última revisão deste documento: ${new Date().toISOString().slice(0, 10)}.
`;
}

// Texto integral dos artigos (Markdown, como foi escrito): é o que permite a
// um LLM citar o conteúdo com a URL e o autor certos.
function buildArticlesSection(posts: BlogPostSummary[]): string {
  if (posts.length === 0) return '';
  const blocos = posts.map((p) => {
    const meta = [
      `URL: ${SITE_URL}/blog/${p.slug}`,
      `Autores: ${postAuthors(p.author_name)
        .map((n) => {
          const f = founderByName(n);
          return f ? `${n} (${f.role}, ${SITE_URL}/autor/${f.slug})` : n;
        })
        .join('; ')}`,
      `Publicado em: ${p.published_at.slice(0, 10)}`,
      ...(p.content_updated_at ? [`Atualizado em: ${lastModified(p).slice(0, 10)}`] : []),
      ...(p.excerpt ? [`Resumo: ${p.excerpt}`] : []),
    ].join('\n');
    return `### ${p.title}\n${meta}\n\n${(p.body_md ?? '').trim()}\n`;
  });
  return `ARTIGOS DO BLOG (texto integral)
--------------------------------
${blocos.join('\n---\n\n')}
`;
}

export async function GET({ fetch }) {
  const posts = await listPublishedPosts(fetch, { includeBody: true }).catch(() => [] as BlogPostSummary[]);
  return new Response(buildLlmsFullTxt(posts), {
    headers: {
      'Content-Type': 'text/plain; charset=utf-8',
      'Cache-Control': 'public, max-age=300',
    },
  });
}
