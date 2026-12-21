# Checklist de Maturidade Técnica — Bazarof (avaliação 26/10/2026)

> Preenchimento do [questionário](checklist-maturidade-sistema.md) com evidências do código, do servidor
> e do grafo do graphify. Mapa de arquitetura, fluxos, ER e integrações: [mapa-do-sistema.md](mapa-do-sistema.md).
> Regra do questionário: sem evidência = `NÃO`.

**Sistema avaliado:** Bazarof (backend FastAPI + worker Celery + frontend SvelteKit, repo `ronwsv/mybusiness`)
**Responsável técnico:** Ron
**Data da avaliação:** 26 / 10 / 2026
**Ambiente:** (x) Produção — não existe homologação

---

## Placar Geral

| # | Pilar | Status | Evidência principal | Lacuna principal |
|---|-------|--------|---------------------|------------------|
| 1 | PRD | ❌ | só `plano_escala_backend.md` (técnico) e comentários "Módulo 1…24" em `api/v1/router.py` | nenhum documento com problema, persona, critério de sucesso e fora de escopo |
| 2 | UML | 🟡 | [mapa-do-sistema.md](mapa-do-sistema.md) (criado nesta avaliação) + `graphify-out/` | sem processo de atualização |
| 3 | RBAC | 🟡 | `api/deps.py` (`require_role`, `OwnerOrAdmin`, `FinancialReader`). **Pronto, mas NÃO mergeado** (branch `fix/rbac-contador-professor`): `StaffUser`, bloqueio de contador/professor em alunos, agenda, CRM e relatórios, matriz de permissões e testes de papel | professor ainda lê todos os contratos; contador alcança rotas só-login (site, tenants, users); sem auditoria de mudança de papel; MFA opcional |
| 4 | Multi-tenancy | 🟡 | `tenant_id` em todas as tabelas de cliente; ~14 testes de isolamento | filtro manual (~251 pontos); **certificados públicos por URL previsível** |
| 5 | RLS | ❌ | em produção desde 04/11 (fase 1): API, worker e beat conectam como `bazarof_app` (sem superuser nem bypassrls; não cria tabela); startup segue como `bizcore`. Pronto e testado: contexto por transação, policies, `rls_toggle`, roteiro da fase 4 | **0 policies ligadas**: o isolamento ainda depende dos filtros manuais. Falta ligar as 4 ondas da fase 4 |
| 6 | Secrets | 🟡 | `.env` fora do git; `.env.example` existe; gitleaks no pre-commit *(26/10)* | senha do Postgres saiu do compose e foi rotacionada no servidor *(29/10)*; `.env` e dumps em 600 *(04/11)*; falta `DOCUSEAL_WEBHOOK_SECRET` do `.env.example` e o token do Asaas no log do Caddy |
| 7 | Catálogo + flags | 🟡 | planos/limites em `Tenant` (`max_students`, `max_users`, `signup_enabled`) | sem sistema de flags; `site_enabled` não é lido por nenhum código; sem telemetria de uso |
| 8 | Error reporting | 🟡 | módulo Suporte com print; handler 500 loga stack *(26/10)*; código do erro (`error_id`) na resposta, no log e na tela; `+error.svelte`/`hooks`; alerta por e-mail em 500, só produção, 1 por rota/hora *(04/11, branch `feat/error-boundary`)* | sem Sentry/APM; erros do worker Celery não geram alerta; alerta ainda não testado em produção |
| 9 | Testes | 🟡 | 482 testes backend, incl. fluxo de caixa, permissões e alerta de erro; baseline de 53 falhas antigas conhecidas | 0 testes de frontend/E2E; sem CI; suíte não é isolada da produção; 53 falhas pré-existentes |
| 10 | Security audit | 🟡 | `pip-audit` rodado em 04/11; `/docs` fechado (C4). Atualização de python-jose, python-multipart, pypdf, fpdf2, python-dotenv e Markdown **pronta, mas NÃO mergeada** (branch `chore/deps-seguranca`): produção segue com as versões vulneráveis | `starlette 0.37.2` (7 CVEs) exige subir o `fastapi`; `ecdsa` sem correção; sem gate/CI |
| 11 | WAF / rate limit | 🟡 | slowapi por IP com limites em login/MFA/reset/contact/signup (`core/rate_limit.py`, `auth.py`) | sem WAF/CDN, sem fail2ban; Postgres/Redis fechados à internet *(C1 aplicado 29/10; falta o nmap de fora)* |
| 12 | TLS / HSTS | 🟡 | HSTS 1 ano + includeSubDomains, 308 HTTP→HTTPS, Let's Encrypt automático | docuseal sem HSTS/CSP; tráfego interno sem TLS; sem CAA |

**Legenda:** ✅ Completo · 🟡 Parcial · ❌ Ausente

**Pontuação (atualizada em 04/11/2026):** `0 / 12` completos · 10 parciais · 2 ausentes (PRD, RLS)
*(Em produção desde o deploy de 04/11 (master `0cfaa2a`): só o pilar 8 (código do erro, página de erro, alerta por e-mail). **Os avanços dos pilares 3 e 10 estão em branches ainda não mergeadas** (`fix/rbac-contador-professor` e `chore/deps-seguranca`) e não valem em produção. O pilar 5 segue ❌ até a primeira onda de policies: a fase 1 (app sem superuser) foi aplicada em produção em 04/11 às 19:48 UTC, mas ainda não há policy ligada.)*

---

## 🚨 Achados críticos (corrigir antes de qualquer outra coisa)

| # | Achado | Evidência | Correção proposta |
|---|--------|-----------|-------------------|
| C1 ✅ | *(04/11: aplicado no servidor desde 29/10 — senhas de 48 caracteres no `.env`, Redis exige senha, portas só em `127.0.0.1`, containers alinhados; `.env`, `backend/.env` e 2 dumps antigos em `backups/` passaram a 600. Falta só o `nmap` de fora para a prova final.)* **Postgres (5435) e Redis (6382) acessíveis pela internet.** *(26/10: correção pronta no repo — binds em `127.0.0.1`, senhas via `.env` da raiz, `requirepass` no Redis; commit b2017c0 no origin/master. Falta aplicar no servidor: `git pull` + runbook [infra/C1-BANCO-REDIS-LOCKDOWN.md](infra/C1-BANCO-REDIS-LOCKDOWN.md). De manhã: confirmado que nada usa essas portas — site da E2L fala só com a API pública)* O ufw mostra DENY, mas o Docker publica via DNAT/FORWARD e `DOCKER-USER` está vazia. Redis sem senha; Postgres com a senha que estava no compose versionado. | `docker-compose.yml:29-30,44-45`; `ss -tlnp` → `0.0.0.0:5435/6382`; `iptables -t nat -S DOCKER` | publicar como `127.0.0.1:5435:5432` / `127.0.0.1:6382:6379` (ou remover `ports`), trocar a senha do Postgres, `requirepass` no Redis. Confirmar com nmap de fora. |
| C2 ✅ | **PDFs de certificado baixáveis sem login**, IDs sequenciais por escola *(corrigido 26/10 — agora 404; link com share_token segue funcionando)* | `GET https://api.bazarof.com.br/uploads/certificates/2/1.pdf` → 200; `main.py:183` só bloqueia `/contracts/` | bloquear `/certificates/` no `_ProtectedUploads` (o link público oficial usa `share_token` e continua funcionando) |
| C3 ✅ | *(26/10: serviço `beat` no ar com trava `SCHEDULED_TASKS_START=2026-11-01` — nada roda antes; a partir de 01/11 cada task no seu horário)* **Celery beat nunca rodou** — 10 jobs agendados (mensalidade do dia 1, marcar vencidas, sync Asaas, retry de cancelamento, renovação, limpeza de logs) não executam | compose só sobe `celery worker`; 0 faturas `OVERDUE` e 38 `PENDING` vencidas | criar serviço `beat` — **cuidado**: ao ligar, dispara de uma vez cobranças/lembretes a alunos reais; rodar antes um levantamento do que cada job faria |
| C4 ✅ | *(26/10: `ENVIRONMENT=production`; /docs, /redoc, /openapi.json → 404)* **API em modo desenvolvimento**: `/docs`, `/redoc`, `/openapi.json` públicos | `ENVIRONMENT` não definido → default `"development"` (`core/config.py:12`, `main.py:36-45`) | definir `ENVIRONMENT=production` em `backend/.env` depois de revisar o que mais depende de `_is_prod` |

---

## 1. PRD — ❌
- Não há PRD. Existem: `plano_escala_backend.md` (escala técnica), `infra/PRODUCTION_CUTOVER.md` (checklist de virada, com "Out of scope"), `SEO-PROXIMOS-PASSOS.md`, e fora do repo `/var/www/Atualizações planejadas.md` (roadmap comercial, sem data/status).
- Público-alvo aparece só em `backend/app/main.py:40` ("professores de idiomas"). Não há `CLAUDE.md`.
- **Próximo passo:** PRD curto por módulo (problema, persona, critério de sucesso, fora de escopo) e roadmap dentro do repo.

## 2. UML — 🟡
- Criado nesta avaliação: [mapa-do-sistema.md](mapa-do-sistema.md) com componentes, sequência dos 3 fluxos críticos (cobrança, contrato, acesso), ER e tabela de integrações com timeout/retry/webhook.
- Grafo navegável em `graphify-out/graph.html`; consultas: `graphify query/path/explain`.
- **Falta:** atualizar como parte de cada mudança (ex.: rodar `scripts/graphify-svelte update .` e revisar o mapa no PR).

## 3. RBAC — 🟡
Papéis: `OWNER`, `ADMIN`, `TEACHER`, `ACCOUNTANT` (escola), `SUPERADMIN` (plataforma), Aluno (portal, entidade `Student`), Contador da plataforma (`PlatformAccountant`). Autorização no **backend** via `api/deps.py`; o front só esconde menu.

| Módulo | OWNER | ADMIN | TEACHER | ACCOUNTANT | Aluno | SUPERADMIN |
|---|---|---|---|---|---|---|
| Alunos | CRUD | CRUD | ler todos, criar ⚠ | ler/criar ⚠ | só o próprio | — |
| Agenda | CRUD | CRUD | só as próprias aulas | **age como admin** ⚠ | só as próprias | — |
| Financeiro | CRUD | CRUD | **lê tudo** ⚠ | lê faturas + DRE | só as próprias faturas | leitura global |
| Contratos | CRUD + enviar | CRUD + enviar | **lê/baixa todos** ⚠ | **lê/baixa todos** ⚠ | — | — |
| CRM | CRUD | CRUD | ler | — | — | — |
| Comunicados/notificações | tudo | tudo | lembrete das próprias aulas | lembrete de qualquer aula ⚠ | — | templates globais |
| Usuários | gerencia ADMIN/TEACHER/ACCOUNTANT, muda papel | gerencia TEACHER | só si mesmo | só si mesmo | — | leitura global |
| Configurações / Asaas | sim | sim | ler | ler | — | edita tenant |
| Assinatura (upgrade) | sim | sim ⚠ | sim ⚠ | sim ⚠ | — | — |
| Site / artigos | CRUD + publicar | CRUD | ler | ler | — | — |
| Admin da plataforma | — | — | — | — | — | tudo |

⚠ = provável excesso de permissão (checar regra de negócio).
- *(04/11, **branch `fix/rbac-contador-professor`, não mergeada**)* Matriz escrita em docs/matriz-de-permissoes.md (só existe nessa branch). Contador lê despesas, recorrências e fluxo de caixa mas não escreve, e deixou de acessar alunos, agenda, CRM, relatórios e dashboard pela API. Professor não lê mais o financeiro. `/subscription/upgrade` é só do dono. Testes novos: `test_rbac_contador_integration.py`, `test_financial_permissions_integration.py`. Pendências de decisão de negócio estão no fim da matriz.
- Testes de papel (antes de 04/11): ~8 (`tests/security/test_access_control.py:132`, `test_auth_integration.py`…); nenhum para ACCOUNTANT.
- Auditoria: `core/security_log.py` cobre login/MFA/honeypot; **mudança de papel e concessão a contador não são registradas** (só `granted_at`/`revoked_at`, sem autor).
- MFA TOTP existe para staff e super-admin, mas é **opcional para todos**.

## 4. Multi-tenancy — 🟡
- Estratégia: banco único, `tenant_id` por linha em todas as tabelas de cliente. `tenant_id` vem do usuário no banco (staff) ou do token conferido (aluno), não do corpo da requisição. O header `X-Tenant-Subdomain` é aceito, mas `deps.py:59-65` exige que bata com o usuário.
- Filtro **manual** (~251 `.tenant_id ==`), sem filtro automático de ORM.
- Testes de isolamento: ~14 (alunos, agenda, financeiro, portal), em SQLite; nenhum para contratos, CRM, certificados, site.
- Arquivos: contratos em `contracts/{tenant_id}/` e protegidos; **certificados públicos (C2)**; imagens do site/suporte sem pasta por tenant (nome UUID). Redis guarda só blacklist/rate limit. Celery filtra por tenant à mão.

## 5. RLS — ❌
- `pg_policies` = 0; nenhuma tabela com `relrowsecurity`.
- App e worker conectam como `bizcore` (**superuser, bypassrls**, dono de todas as tabelas) → mesmo criando policies, elas não teriam efeito.
- *(04/11, mergeado e no servidor, ainda inativo)* Plano em [docs/plano-rls.md](docs/plano-rls.md). Fase 1: papel `bazarof_app` (`infra/sql/rls-fase1-papel-app.sql`) e `MIGRATION_DATABASE_URL` para o startup. Fase 2: `core/rls.py` define `app.tenant_id`/`app.bypass` por transação; `get_current_user`/`get_current_student` restringem à escola; worker, middleware e scripts usam `system_session()` (bypass). Fase 3: `test_rls_isolation.py` prova em Postgres real, como papel sem superuser, que a escola A não lê nem escreve na B e que sem contexto o resultado é vazio. Ensaio em dev com policies ligadas nas 25 tabelas: 55 rotas de staff, superadmin, contador da plataforma, portal do aluno e 11 tarefas do worker sem diferença.
- *(04/11, 19:48 UTC — em produção)* **Fase 1 aplicada** ([infra/RLS-FASE1-SERVIDOR.md](infra/RLS-FASE1-SERVIDOR.md)): papel `bazarof_app` criado, `APP_DATABASE_URL` no `.env`, backend/worker/beat recriados sem erro. Verificado: conexões como `bazarof_app`, `INSERT/UPDATE/DELETE` de despesa (desfeito), `create table` negado. Dois ajustes que o banco de produção exigiu, já no SQL: `GRANT CONNECT` (revogado de PUBLIC) e `REVOKE CREATE ON SCHEMA public FROM PUBLIC` (estava aberto a todos).
- **Próximos passos:** observar 2–3 dias e então a fase 4 ([infra/RLS-FASE4-SERVIDOR.md](infra/RLS-FASE4-SERVIDOR.md)), policies em 4 ondas com `rls_toggle` ([infra/RLS-FASE4-SERVIDOR.md](infra/RLS-FASE4-SERVIDOR.md)). Limite conhecido: rotas públicas, login e webhooks seguem em bypass por padrão.

## 6. Secrets — 🟡
- Código (`backend/app`, `frontend/src`): nenhuma credencial hardcoded.
- **Senha do Postgres inline** em `docker-compose.yml:27,65,89` (versionado no GitHub). *(26/10: corrigido no repo — senha vai por `${POSTGRES_PASSWORD}` do `.env` da raiz e o compose recusa subir sem ela; rotação no servidor pendente, runbook em [infra/C1-BANCO-REDIS-LOCKDOWN.md](infra/C1-BANCO-REDIS-LOCKDOWN.md))*
- `.env` e `backend/.env` fora do git, mas com permissão **664**; `backups/*.sql.gz` (com PII) 644/664.
- `backend/.env.example` tem `DOCUSEAL_WEBHOOK_SECRET` com cara de valor real (diferente do de produção).
- Sem pre-commit/gitleaks. *(26/10: `.pre-commit-config.yaml` com gitleaks v8.30.1 — rodar `pre-commit install` em cada clone)* Logs da aplicação não imprimem segredos; o log do Caddy grava o token de webhook do Asaas no path (arquivo restrito ao usuário caddy).

## 7. Catálogo + feature flags — 🟡
- Catálogo: 24 módulos comentados em `backend/app/api/v1/router.py:7-79` (auth, alunos, financeiro, agenda, site/artigos, dashboard, notificações, usuários, relatórios, portal do aluno, IA, tarefas, contratos, auto cadastro, modalidades, super-admin, Asaas, controladoria escola/plataforma, notificações globais, CRM, assinatura, suporte, certificados).
- Liga/desliga por escola sem deploy: só `signup_enabled`, limites `max_students`/`max_users`, bloqueio por `subscription_status`. **`site_enabled` existe mas nenhum código lê.**
- Telemetria: Umami só nas páginas públicas (desligado em `/app` e `/admin` de propósito) → **sem medição de uso por módulo**.
- IA de feedback (Anthropic) roda com chave vazia em produção → devolve texto simulado.

## 8. Error reporting — 🟡
- Suporte: menu "Suporte" → ticket com categoria e até 3 prints; e-mail para `SUPPORT_EMAIL`. Não captura URL, versão, stack ou request-id automaticamente.
- Sem error boundary (`+error.svelte`, `handleError`), sem Sentry/APM ("Sentry — adiar" em `infra/PRODUCTION_CUTOVER.md:167`).
- `generic_exception_handler` (`main.py:140-146`) devolve 500 **sem `logger.exception`**; sem alerta de 5xx; logs só no stdout do Docker (rotação 10MB×5). *(26/10: `logger.exception` adicionado — 500 agora imprime stack + método/path no log do container)*
- *(em produção desde 04/11)* O 500 devolve `{"detail", "error_id"}` + header `X-Error-Id`; o mesmo código vai ao log e à tela (`+error.svelte`, `hooks.client/server.ts`, `client.ts` acrescenta "(código xxxx)"). `core/error_alert.py` envia e-mail a `ERROR_ALERT_EMAIL` (padrão bazaroftech@gmail.com) só em produção, 1 por método+rota por hora (trava no Redis, com fallback em memória), sem mensagem da exceção nem dados do usuário. Falta: confirmar o envio em produção (`_send('teste000','GET','/teste','Teste')`) e cobrir erros do Celery.
- Mascaramento: só no payload do webhook Asaas; telefone e e-mail aparecem em alguns logs (`waha.py`, `site_content.py:479`).

## 9. Testes — 🟡
- Backend: **482 testes** `unittest` em 04/11 (eram 419 em 26/10), 53 falhas pré-existentes conhecidas (baseline) e nenhuma nova. Webhook Asaas, máquina de estados, fluxo de caixa, permissões por papel e alerta de erro cobertos.
- Sem testes HTTP para: contratos, CRM, assinatura, suporte, certificados, controladoria, IA, worker.
- Frontend: **0 testes**; sem E2E dos fluxos de dinheiro.
- Sem cobertura medida, sem CI, nada bloqueia deploy.
- ⚠️ Rodar a suíte dentro do container de produção **não é seguro**: `token_blacklist` usa o engine do Postgres real, o rate limiter usa o Redis real e `/students/enroll` envia e-mail real. Precisa de ambiente de teste isolado.

## 10. Security audit — ❌
- *(04/11)* `pip-audit` rodado (container descartável). Corrigido **na branch `chore/deps-seguranca`, ainda não mergeada**: python-jose 3.4.0, python-multipart 0.0.31, pypdf 6.21.4, fpdf2 2.8.8, python-dotenv 1.2.2, Markdown 3.8.1. Restam `starlette 0.37.2` (7 vulnerabilidades; exige subir o `fastapi`) e `ecdsa` (sem correção).
- Não há auditoria datada nem gate. Houve trabalho de segurança em jun/2026 (PRs #96, #109–#112: blacklist persistente, honeypot, MFA staff, suíte de segurança).
- `/docs`, `/redoc`, `/openapi.json` → 200 em produção (C4; corrigido em 26/10, agora 404).
- Dependências backend com CVEs (confirmados em 04/11, ver acima): `python-jose 3.3.0`, `python-multipart 0.0.9`, `starlette 0.37.2`/`fastapi 0.111.0`, `pypdf 4.3.1`. Frontend: `npm audit --omit=dev` = 0.
- Rotas sem auth revisadas: login/refresh/registro/reset, 4 webhooks (com token/segredo), site público, `/certificates/public/{share_token}`, artigos, sitemap, health.

## 11. WAF + bot + rate limiting — 🟡
- Sem CDN/WAF: DNS aponta direto para o IP do servidor.
- Rate limit (slowapi + Redis, por IP): global 300/min; login 5/min (staff, admin, contador, aluno); registro 3/h; reset 3–5/h; MFA 5–10/h; export/anonimizar 3/h.
- Sem limite específico em `POST /site/contact` e `POST /public/signup/{token}`; sem captcha. *(26/10: corrigido — contact 10/h e signup 5/h por IP via slowapi; captcha segue ausente)*
- Honeypot de paths de scanner (`core/honeypot.py`). fail2ban não instalado.
- Os contadores de rate limit ficam no Redis exposto (C1).

## 12. TLS / HSTS — 🟡
- bazarof.com.br e api: HSTS `max-age=31536000; includeSubDomains` (sem preload), CSP, XFO DENY, nosniff; HTTP → 308 HTTPS.
- Certificados Let's Encrypt renovados pelo Caddy (válidos até 22/12/2026); TLS 1.2/1.3.
- docuseal.bazarof.com.br **sem HSTS/CSP**; enjoy2learn sem CSP; sem registro CAA.
- Interno: Postgres `ssl=off`, Redis sem TLS/senha — aceitável só se as portas não estiverem publicadas (C1).

---

## Fechamento

### Top 3 riscos

| # | Risco | Pilar | Impacto se explorado | Prazo sugerido |
|---|-------|-------|----------------------|----------------|
| 1 | ~~Postgres/Redis na internet~~ *(fechado: C1 aplicado em 29/10)* + ~~app como superuser~~ *(fechado em 04/11: app roda como `bazarof_app`)*; resta a ausência de RLS (filtro de escola só manual) | 5, 6, 11 | leitura/alteração de **todos os dados de todas as escolas**; zerar rate limit; enfileirar tasks | imediato |
| 2 | Certificados públicos por URL previsível | 4 | exposição de nome de aluno/curso (LGPD) | imediato |
| 3 | Beat parado + sem alerta de erro | 7, 8 | inadimplência não marcada, sync Asaas e renovações paradas sem ninguém saber | esta semana (com plano de ativação) |

### Itens não aplicáveis
Nenhum.

**Próxima reavaliação:** após a onda 1 das policies ([docs/plano-rls.md](docs/plano-rls.md), [infra/RLS-FASE4-SERVIDOR.md](infra/RLS-FASE4-SERVIDOR.md)). C1 e a fase 1 do RLS já estão aplicados no servidor; o risco 1 passa a ser só "sem policies" (pilar 5).
