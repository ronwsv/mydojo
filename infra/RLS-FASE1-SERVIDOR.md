# RLS fase 1 no servidor — app sem superuser

> Plano completo: [docs/plano-rls.md](../docs/plano-rls.md). Esta etapa **não liga policy nenhuma**:
> só troca o usuário com que a API/worker/beat falam com o Postgres (de `bizcore`, superuser,
> para `bazarof_app`, sem superuser nem bypassrls). Nada muda para o usuário final.
>
> O compose já foi preparado (opt-in): sem `APP_DATABASE_URL` no `.env` da raiz, tudo segue como
> hoje. O startup (criar tabelas/colunas) continua como `bizcore` via `MIGRATION_DATABASE_URL`.

**Janela:** fora do horário de aula (domingo/madrugada). Indisponibilidade: segundos, só no restart
do backend/worker/beat. **Tempo total:** ~15 min. **Rollback:** 1 minuto (último bloco).

## 0. Antes de começar

- [ ] PRs #166 (fases 1–3) e o do compose (`infra/rls-fase1-servidor`) mergeados na `master`.
- [ ] Backup recente do banco (o diário em `/var/www/backups/auto` serve; confira a data de hoje).
- [ ] O backend tem a imagem com as mudanças do #166 em uso (`docker compose build backend` +
      `up -d backend` num deploy anterior). Sem isso, `MIGRATION_DATABASE_URL` é ignorada e o
      startup tentaria fazer DDL como `bazarof_app` (falha). Confira:
      `docker compose exec backend grep -c migration_engine app/database.py` → deve dar `>= 2`.

## 1. Atualizar o código

```bash
cd /caminho/do/repo
git pull
```

## 2. Criar o papel no banco (como dono, `bizcore`)

Gere uma senha (só letras/números/`-`/`_`; entra na URL sem escape):

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(24))"
```

```bash
docker compose exec -T db psql -U bizcore -d bizcore_db -v app_password='<SENHA_APP>' \
  -f - < infra/sql/rls-fase1-papel-app.sql
```

Saída esperada: `CREATE ROLE`, `ALTER ROLE`, `GRANT` ×3, `ALTER DEFAULT PRIVILEGES` ×2. Pode rodar de novo
(idempotente). **Isso ainda não afeta nada em produção** — só existe o papel.

Confira os atributos:

```bash
docker compose exec db psql -U bizcore -d bizcore_db -Atc \
  "select rolname, rolsuper, rolbypassrls from pg_roles where rolname in ('bizcore','bazarof_app')"
# bizcore|t|t
# bazarof_app|f|f
```

Teste o login do papel (ainda sem trocar o app):

```bash
docker compose exec -T -e PGPASSWORD='<SENHA_APP>' db psql -U bazarof_app -d bizcore_db -Atc "select count(*) from tenants"
```

> **Aplicado em produção em 04/11/2026** (sem incidentes). Duas diferenças do banco de produção em relação ao dev,
> já incorporadas ao SQL: `CONNECT` revogado de PUBLIC (o papel não conectava até receber o GRANT) e `CREATE`
> aberto a PUBLIC no schema `public` (o teste `create table` funcionava; agora dá `permission denied`).

> A tabela do Umami fica em outro banco (`umami`) e não é tocada.

## 3. Ligar o app no papel novo

Adicione ao `.env` da **raiz** (ao lado do `docker-compose.yml`):

```bash
APP_DATABASE_URL=postgresql://bazarof_app:<SENHA_APP>@db:5432/bizcore_db
```

Confira o que o compose vai usar **antes** de recriar:

```bash
docker compose config 2>/dev/null | grep -E "^\s+(DATABASE_URL|MIGRATION_DATABASE_URL):"
# backend: DATABASE_URL = bazarof_app...  e MIGRATION_DATABASE_URL = bizcore...
# worker/beat: DATABASE_URL = bazarof_app...
```

Recrie só o que usa o banco:

```bash
docker compose up -d backend worker beat
```

## 4. Verificação

```bash
docker compose logs backend --tail 30      # sem "permission denied" nem "password authentication failed"
docker compose logs worker --tail 20
docker compose logs beat --tail 20

# Quem está conectado e como:
docker compose exec db psql -U bizcore -d bizcore_db -Atc \
  "select usename, count(*) from pg_stat_activity where datname='bizcore_db' group by 1"
# deve aparecer bazarof_app (API/worker/beat); bizcore só no startup
```

Teste de usuário (você, no site): login, dashboard, Financeiro (incluir/editar uma despesa de teste e
apagar), Alunos, Agenda. Com o beat ligado, confira também depois de alguns minutos que as tasks seguem
rodando (`docker compose logs beat | tail`).

Teste de segurança rápido: o papel do app não pode alterar o schema:

```bash
docker compose exec -T -e PGPASSWORD='<SENHA_APP>' db psql -U bazarof_app -d bizcore_db -c "create table x_teste(id int)"
# ERROR:  permission denied for schema public   ← esperado
```

## Se algo der errado — rollback (1 minuto)

```bash
# 1) tire (ou comente) a linha APP_DATABASE_URL do .env da raiz
# 2) volte os containers para o bizcore:
docker compose up -d backend worker beat
```

O papel `bazarof_app` pode ficar no banco sem problema. Os erros mais prováveis:

| Sintoma no log | Causa | Correção |
|---|---|---|
| `password authentication failed for user "bazarof_app"` | senha diferente entre o SQL e o `.env` | rode o passo 2 de novo com a senha certa |
| `permission denied for table X` / `for sequence X` | tabela/sequence criada fora do `bizcore` ou depois do GRANT | rode o passo 2 de novo (regrava os GRANTs) |
| `permission denied for schema public` no **startup** | imagem sem `MIGRATION_DATABASE_URL` (ver item 0) | `docker compose build backend && up -d backend` |

## Depois

- [ ] Marcar a fase 1 do plano como feita e anotar a data em [docs/plano-rls.md](../docs/plano-rls.md).
- [ ] Observar 2–3 dias antes da fase 4 (ligar as policies, tabela por tabela, com o app já como `bazarof_app`).
