# Plano do MyDojo

Base: cópia limpa do Bazarof (commit `d3ad4d7`), montada em 21/12/2026.
Cerca de 47 dos 291 arquivos do Bazarof eram específicos de idiomas; o resto é gestão genérica de escola e veio junto.

---

## 1. O que já foi feito na cópia

- **Marca:** Bazarof/BizCore/My Business → MyDojo em código, contêineres, banco (`mydojo`, `mydojo_app`) e docs.
- **Domínio do aluno:** idioma e nível CEFR viraram **modalidade** (`Modality`: jiu-jitsu, judô, karatê, muay thai,
  taekwondo, boxe, MMA, kung fu, capoeira, outra) e **faixa** (`Belt`: branca a preta). Campos `modality`, `belt`,
  `belt_updated_at` em aluno, lead, certificado, painel, relatórios, portal, auto-cadastro e testes.
  Rota `PATCH /students/{id}/level` passou a `/students/{id}/belt`.
- **IA:** prompts trocados de "ensino de idiomas" para artes marciais (feedback de aula, progresso, risco de evasão,
  saúde do aluno). A leitura de contrato por IA continua igual (é genérica).
- **Removido:**
  - Ferramentas grátis do site (calculadora de hora-aula, gerador de política, planilha), com captura de leads e tarefas de e-mail.
  - Tudo da E2L (tema do blog).
  - Docs e roteiros do servidor do Bazarof, vídeo de demonstração e materiais de design.
  - Fundador Dennis e o modelo de contrato de idiomas.
  - `.mcp.json` e `.opencode.json`.
- **Site público:** landing, FAQ, sobre, blog, `llms.txt`, rodapé e SEO reescritos para artes marciais (texto provisório).
- **Segurança:** `create_superadmin.py` não tem mais e-mail nem senha no código (pede no terminal).
- **RLS:** `rls_toggle on all` liga em todas as tabelas com `tenant_id` de uma vez.
- **Verificado:** backend com 598 testes e só as 44 falhas antigas do Bazarof (nenhuma nova). Frontend com
  os mesmos 23 erros de tipo que o Bazarof já tinha, e `npm run build` passando.

## 2. Antes do primeiro cliente (obrigatório)

1. **Contrato:** `backend/app/services/contract_pdf.py` ainda é o contrato de idiomas com 3 frases trocadas.
   Reescrever com advogado: termo de responsabilidade, riscos da prática, atestado médico, responsável legal de
   menores, autorização de imagem.
2. **Termos de uso e privacidade** (`frontend/src/routes/(public)/termos`, `privacidade`): revisar com advogado.
   A empresa, o CNPJ, o WhatsApp e o e-mail em `frontend/src/lib/seo/constants.ts` (`CONTACT`) são os do Bazarof.
   Confirmar ou trocar.
3. **Identidade visual:** `frontend/static/` ainda tem logo, favicons, `og-image.png`, `hero-bg*`, `portal-mobile.png`
   e `logo_full.jpeg` do Bazarof. O fundo do certificado também é do Bazarof (`backend/app/static/certificate_template.png`).
4. **Domínio e contas próprias:** `mydojo.com.br` é provisório no código. Criar contas Asaas, Resend e DocuSeal
   próprias e gerar todos os segredos do zero (`SECRET_KEY`, chaves Fernet, senhas de banco e Redis).
5. **RLS ligado** em todas as tabelas (ver README).
6. **Repositório no GitHub** com o CI ativo e `backend-tests` obrigatório para merge na master.

## 3. O que falta construir (específico de artes marciais)

1. **Turmas e presença:** turma com horário fixo, professor e capacidade; check-in (QR no celular do aluno ou
   lista do professor); relatório de frequência; alerta de aluno sumido. Hoje a agenda é de aula individual.
2. **Graduação configurável por escola:** substituir a lista fixa `Belt` por tabela de faixas e graus por
   modalidade (cada arte e federação tem a sua), com tempo e presença mínimos para exame e histórico.
   Os pontos estão marcados com `shortcut:` no código (`models/student.py`, `lib/api/students.ts`).
3. **Exames de graduação:** evento com inscritos, taxa, resultado e certificado em lote.
4. **Planos por frequência:** 2x/semana, 3x, livre; várias modalidades; desconto família.
5. **Menores:** responsável legal obrigatório e assinatura pelo responsável.
6. **Saúde:** atestado médico com validade (decidir se bloqueia check-in ou só alerta).
7. **Loja:** kimono, faixa, protetores, com venda avulsa na fatura.
8. **Federação:** registro do atleta e anuidade.

A tela "Modalidades" em Configurações é de **modalidades de contrato** (planos), herdada do Bazarof.
Não confundir com a modalidade de luta do aluno; renomear quando os planos por frequência forem feitos.

## 4. Dívidas herdadas do Bazarof (corrigir aqui)

- **44 testes quebrados** (`backend/tests/known_failures.txt`) e **23 erros de tipo** no frontend (`npx svelte-check`).
- **Refresh token no `localStorage`** (`frontend/src/lib/stores/auth.ts`): trocar por cookie `httpOnly` + `SameSite`.
- **Migrações:** DDL na subida da aplicação (`_ADD_COLUMNS` em `database.py`). Migrar para Alembic.
- **`datetime.utcnow()`** (obsoleto) espalhado: trocar por `datetime.now(UTC)`.
- **Textos de marketing** provisórios (landing, FAQ, sobre, `llms.txt`): reescrever com o posicionamento real.
- **PRD:** escrever o que o produto faz e para quem antes dos módulos novos.

## 5. Ordem sugerida

1. Seção 2 (contrato, termos, identidade, contas, RLS, CI).
2. Turmas e presença.
3. Graduação configurável e exames.
4. Planos por frequência, família, loja.
5. Marketing, SEO e onboarding.
