# Plano RLS (pilar 5) — Bazarof

> Objetivo: se um endpoint esquecer o `.where(tenant_id == ...)`, o **banco** impede o vazamento entre escolas.
> Hoje são ~251 filtros manuais; RLS é a rede de segurança.
> Pré-requisito: C1 aplicado no servidor ([infra/C1-BANCO-REDIS-LOCKDOWN.md](../infra/C1-BANCO-REDIS-LOCKDOWN.md)).

## Por que ainda não tem efeito
O app conecta como `bizcore`: superuser, `bypassrls` e dono das tabelas. Superuser e dono ignoram policies. Criar policy sem trocar o usuário não protege nada.

## O que o código faz hoje (levantado em 04/11)
- Uma única `engine` (`database.py`), sessão por request via `get_session()`. **Nada define o tenant na sessão.**
- A sessão abre antes de saber quem é o usuário (`get_current_user` faz `session.get(User, id)`), e o `TenantMiddleware` abre outra sessão só para achar o tenant pelo subdomínio.
- `create_db_and_tables()` roda no startup **com o mesmo usuário do app** (cria tabelas, `ALTER`, enums, índices). Um usuário sem DDL quebra o startup.
- Worker Celery: 13 `Session(engine)` em `worker/tasks.py`, varrendo **todos** os tenants por natureza.
- `token_blacklist.py` usa `engine.begin()` direto (tabela sem tenant).
- ~30 tabelas; ~26 com `tenant_id`. Particularidades: `users.tenant_id` e `webhook_logs.tenant_id` anuláveis (SUPERADMIN, webhook sem tenant identificado); `tenant_notification_configs.tenant_id` NULL = template global; `support_tickets.tenant_id` anulável; `tenants`, `platform_*`, `superadmin_backup_codes` sem tenant.
- Caminhos que **precisam** enxergar vários tenants: login (busca por e-mail antes de saber o tenant), webhooks Asaas/DocuSeal (acham a escola pelo pagamento), SUPERADMIN/admin, contador da plataforma, `public_signup`, site público/sitemap, cobrança da plataforma, todo o worker.
- Testes de integração rodam em SQLite: **RLS não é testável neles**. Precisa de teste em Postgres real.

## Desenho
**Dois papéis no Postgres**
1. `bizcore` (dono): só migrações/startup. Mantém superuser por enquanto.
2. `bazarof_app` (novo): `NOSUPERUSER NOBYPASSRLS`, só `SELECT/INSERT/UPDATE/DELETE` + `USAGE` nas sequences. Usado por API e worker.

**Contexto por transação**: variável `app.tenant_id` (e `app.bypass`) definida com `SET LOCAL` / `set_config(..., true)` no início da transação. Pooling seguro porque `LOCAL` morre no commit/rollback.

**Policy padrão por tabela** (com `FORCE ROW LEVEL SECURITY`):
```sql
USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::int
       OR current_setting('app.bypass', true) = 'on')
```
Sem contexto definido = **zero linhas** (falha fechada). Tabelas com `tenant_id` NULL: policy extra permitindo ler NULL só onde faz sentido (templates globais).

**Quem liga o quê**
- Request autenticado de escola: dependência que, depois do usuário, faz `set_config('app.tenant_id', user.tenant_id)`.
- Login, webhooks, signup público, SUPERADMIN, contador, startup: `app.bypass = on` **explícito**, em helper nomeado (`bypass_rls(session)`), para dar para auditar com grep.
- Worker: bypass para varrer, depois `set tenant` por escola dentro do loop.
- Aviso honesto: `bypass` é uma variável que o app seta; uma SQL injection poderia setá-la também. RLS protege contra **filtro esquecido**, não contra injeção. (Variante forte, mais cara: papel separado para os caminhos cross-tenant.)

## Fases (cada uma deployável e reversível)
| Fase | O que | Risco |
|---|---|---|
| 0 | Subir o C1 no servidor. Medir em produção quais queries rodam sem filtro de tenant (log). | nenhum |
| 1 | Criar `bazarof_app` + GRANTs; separar `DATABASE_URL` (app) de `MIGRATION_DATABASE_URL` (startup). Sem policies ainda — só prova que app roda sem superuser. | médio: permissões faltando |
| 2 | Dependência/evento que seta `app.tenant_id`; helper `bypass_rls`; marcar login, webhooks, signup, admin, worker. **Policies ainda desligadas.** | baixo |
| 3 | Teste em Postgres real (container): cada tabela, tenant A não lê/escreve B; sem contexto = vazio; bypass funciona. | nenhum (só teste) |
| 4 | Ligar policies tabela a tabela, começando por `invoices`/`expenses`/`students`; cada passo com rollback `DISABLE ROW LEVEL SECURITY`. | alto: tela vazia se faltou marcar um caminho |
| 5 | Restantes + `tenant_id NOT NULL` onde der + revisar `tenants`, `users`. | médio |

## Decisões que preciso de você
1. **Fase 0/1 só depois do C1 no servidor?** (recomendado) Ou posso preparar tudo no dev antes.
2. Aceita a limitação "bypass é setável pelo app" nesta primeira versão?
3. Janela de deploy: a fase 1 troca o usuário do banco; exige ajustar `.env` do servidor e reiniciar.

## Fora do escopo
Criptografia em repouso, TLS interno, auditoria de acesso ao banco.
