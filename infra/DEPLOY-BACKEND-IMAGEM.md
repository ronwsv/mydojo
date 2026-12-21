# Deploy: RBAC + dependências + fastapi/starlette + troca de senha (backend + frontend)

> Planejado em 05/11/2026 a partir do estado real do servidor (lido em modo leitura).
> Este deploy junta o que já está na `master` mas **não está no servidor**.

## O que entra

| Item | Onde | Efeito para o usuário |
|---|---|---|
| RBAC: contador/professor bloqueados em alunos, agenda, CRM, relatórios, dashboard | código (backend) | **Praticamente nenhum**: o único contador de escola em produção (`e2l`) nunca fez login. Não há contador da plataforma ativo. |
| Bibliotecas de segurança (python-multipart 0.0.31, pypdf 6.21.4, fpdf2, python-dotenv, Markdown) e, quando o PR `chore/pyjwt-no-lugar-do-jose` estiver mergeado, **PyJWT no lugar do python-jose** | **imagem** | nenhum; sessões abertas continuam válidas (tokens compatíveis nos dois sentidos) |
| `fastapi 0.162` + `starlette 1.10` (zera 7 CVEs) *(depende do PR `chore/fastapi-starlette` estar mergeado)* | **imagem** | nenhum (57 rotas e 19 cenários idênticos em teste) |
| Troca de senha no primeiro acesso | backend + frontend + **coluna nova `users.must_change_password`** | só vale para membros **criados** ou com senha **redefinida** pelo dono daqui em diante. Ninguém existente é forçado. |
| Alerta de erro 500, CI, docs | código | nenhum |

## Como o deploy funciona aqui (por isso o roteiro tem duas metades)

- `backend`, `worker` e `beat` montam `./backend:/app`: o **código vem do `git pull`**. As **bibliotecas vêm da imagem** (`mybusiness-backend`, `mybusiness-worker`; o `beat` usa a imagem do `worker`). As duas imagens atuais têm 3 semanas.
- Consequência: `git pull` sozinho **não** atualiza as bibliotecas, e é preciso `docker compose build`.
- Consequência no rollback: voltar só a imagem **não basta**; o código também (bind mount). O roteiro cobre as duas coisas.
- O `frontend` só roda `npm run build` se a pasta `frontend/build` **não existir**. Depois do `git pull`, é preciso apagá-la.
- O backend **não tem healthcheck** do Docker: a verificação é manual (abaixo).
- O startup do backend roda `create_db_and_tables()` como `bizcore` (dono): é ele que cria a coluna nova. **O backend tem que subir antes do worker/beat.**

## Quando

- **Sugestão: 22:30 a 23:30 (Brasília), em dia sem virada de mês** (evitar 30/11 → 01/12: no dia 1 às 06:00 o beat gera as mensalidades).
- Evitar o minuto 0 de cada hora (lembretes de aula) e 15/30/45 (reenvio de cancelamento a cada 15 min e sync do Asaas a cada 30) **no momento exato dos reinícios**. Os reinícios duram segundos; escolha o início do passo 5 num minuto como `:07` ou `:37`.
- O backup automático roda às 03:15 (Brasília): não conflita.
- **Duração total: ~25 min.** Indisponibilidade da **API: ~20 s**. Do **site (frontend): ~3 min**.
- Gate de uso (executar antes e de novo logo antes do passo 5): `docker logs bizcore_backend --since 10m | grep -E '"(GET|POST|PATCH|PUT|DELETE) /api' | grep -v /health | wc -l` — se houver tráfego real, **espere ou adie**.

## Antes da janela (qualquer dia)

- [ ] PR `chore/fastapi-starlette` mergeado e o job `backend-tests` **verde** na `master`. Anote `git rev-parse --short origin/master`.
- [ ] Comparar o escopo: `git log --oneline 9b2a6d4..origin/master` (`9b2a6d4` = commit atual do servidor).
- [ ] Escolher e avisar a janela (se quiser avisar os donos de escola).

## Roteiro (no servidor: `ssh BZ-ubuntu`, pasta `/var/www/mybusiness`, comandos com `sudo` porque o `.env` é 600)

```bash
cd /var/www/mybusiness
G="sudo git -c safe.directory=/var/www/mybusiness"
```

### 1. Registrar o ponto de volta

```bash
$G rev-parse --short HEAD                          # anote: deve ser 9b2a6d4
STAMP=$(date +%Y%m%d-%H%M)
docker tag mybusiness-backend:latest mybusiness-backend:rollback-$STAMP
docker tag mybusiness-worker:latest  mybusiness-worker:rollback-$STAMP
docker images | grep -E "rollback-$STAMP"          # as duas tags devem aparecer
```

### 2. Backup do banco antes de mexer

```bash
sudo sh -c "umask 077; docker exec bizcore_db pg_dump -U bizcore bizcore_db | gzip > /var/www/backups/pre-deploy-$STAMP.sql.gz"
sudo ls -lh /var/www/backups/pre-deploy-$STAMP.sql.gz     # tamanho coerente (não zero)
```

### 3. Trazer o código e construir as imagens (ainda **sem** reiniciar nada)

```bash
$G pull --ff-only origin master
$G log --oneline -1                                # deve ser o hash anotado no "Antes da janela"
sudo docker compose build backend worker           # ~3–5 min; os containers atuais seguem atendendo
```

Teste de fumaça da imagem nova: **três checagens**. (A primeira versão deste roteiro fazia só a 1ª, e por isso o problema do `kombu` de 05/11/2026 só apareceu depois de reiniciar worker e beat.)

**3.1 O app importa** (sem rede nem banco):

```bash
sudo docker compose run --rm --no-deps backend sh -c  "pip check && pip list 2>/dev/null | grep -iE '^(fastapi|starlette|email.validator|jinja2|pyjwt|cryptography|python-multipart|pypdf|kombu) ' && python -c 'import app.main; print(\"import ok\")'"
# esperado: "No broken requirements found", as versões do PR e "import ok"
```

**3.2 Nenhuma biblioteca mudou sem aviso** (compara com o que roda em produção agora):

```bash
docker exec bizcore_backend pip freeze 2>/dev/null | tr 'A-Z' 'a-z' | sort > /tmp/pip-prod.txt
sudo docker compose run --rm --no-deps -T backend pip freeze 2>/dev/null | tr 'A-Z' 'a-z' | sort > /tmp/pip-novo.txt
diff /tmp/pip-prod.txt /tmp/pip-novo.txt
```

Cada linha do `diff` tem que ser uma mudança que o PR **prometeu** (ex.: sai `python-jose`/`ecdsa`/`pyasn1`/`rsa`/`six`, entra `pyjwt`). Qualquer outra, sobretudo em `kombu`, `celery`, `redis`, `sqlalchemy`, `pydantic`: **pare e investigue**. Dependência indireta sem versão fixa pode mudar sozinha a cada build.

**3.3 O worker sobe e fala com a fila.** O teste usa o **banco 15 do Redis** (a produção usa o 0), então nunca enxerga tarefas reais:

```bash
sudo docker compose run --rm --no-deps -T -e C_FORCE_ROOT=1   -v "$PWD/infra/scripts/fila-smoke.sh:/fila.sh:ro" worker bash /fila.sh
# esperado: "FILA: worker respondeu ao ping". Se aparecer "SEM RESPOSTA — não prossiga", pare (desiste em ~2 min).
```

**Se qualquer uma das três falhar, pare aqui.** Nada foi reiniciado; o site segue no ar. (Para desfazer o `git pull`: `$G checkout --detach <hash anotado no passo 1>`.)

### 4. Gate de uso (repetir)

Rode o comando de tráfego da seção "Quando". Se há usuário ativo, espere.

### 5. Backend primeiro (cria a coluna nova)

```bash
sudo docker compose up -d backend
docker logs -f bizcore_backend --tail 30          # esperar "Application startup complete."; Ctrl+C
```

Verificar:

```bash
# coluna nova criada pelo startup (dono):
docker exec bizcore_db psql -U bizcore -d bizcore_db -Atc \
  "select column_name, data_type, is_nullable, column_default from information_schema.columns where table_name='users' and column_name='must_change_password'"
# esperado: must_change_password|boolean|NO|false

# API responde e o app segue como bazarof_app:
curl -s -o /dev/null -w "health=%{http_code}\n" http://127.0.0.1:8020/health
curl -s -o /dev/null -w "plans=%{http_code}\n"  http://127.0.0.1:8020/api/v1/subscription/plans
docker exec bizcore_db psql -U bizcore -d bizcore_db -Atc \
  "select usename, count(*) from pg_stat_activity where datname='bizcore_db' group by 1"
docker logs bizcore_backend --since 2m 2>&1 | grep -iE "error|traceback|permission denied|email_validator|ModuleNotFound" | head
```

Esperado: 200, 200, `bazarof_app` presente e **nenhuma** linha de erro. **Qualquer erro → rollback.**

### 6. Worker e beat (só depois do backend de pé)

```bash
sudo docker compose up -d worker beat
docker logs bizcore_worker --tail 15 | grep -iE "ready|error|traceback"
docker logs bizcore_beat   --tail 10 | grep -iE "Starting|error|traceback"
```

### 7. Frontend (site fora do ar por ~3 min)

```bash
sudo docker compose stop frontend
sudo rm -rf frontend/build
sudo docker compose up -d frontend                 # roda npm install + npm run build + node build/
docker logs -f bizcore_frontend --tail 20          # esperar "Listening on"; Ctrl+C
curl -s -o /dev/null -w "front=%{http_code}\n" http://127.0.0.1:5174/
```

Se o build do frontend falhar, o **backend segue servindo a API**; use o rollback do frontend (abaixo).

## Verificação final (≈10 min)

Automática (eu faço):
- [ ] Fila: `docker exec bizcore_worker celery -A app.worker.celery_app inspect ping` → `pong`.
- [ ] Rotas sem token respondem 401; tenant inexistente 404; `/uploads/contracts/...` 404; CORS preflight com a origem do site libera e uma origem estranha dá 400.
- [ ] `pg_stat_activity`: API, worker e beat como `bazarof_app`.
- [ ] Logs do backend, worker e beat sem `Traceback`/`permission denied`.

Manual (você):
- [ ] **Sessão aberta continua valendo**: com uma aba do site **já logada antes do deploy** (sem fazer logout), recarregue e navegue; não deve pedir login. Prova que os tokens emitidos antes seguem válidos com a biblioteca de JWT nova.
- [ ] Login do dono da escola de demonstração → dashboard, Alunos, Financeiro (lista de faturas, fluxo de caixa).
- [ ] Criar um **professor de teste**, entrar com a senha temporária → deve cair em **Configurações → Senha** com o aviso âmbar; trocar a senha; depois **desativar** o usuário de teste.
- [ ] (Opcional) Contador: se houver um e-mail de teste, conferir que Alunos/Agenda dão 403 e o Financeiro abre.

## Observação (48 h)

- [ ] E-mail de alerta de erro 500 (bazaroftech@gmail.com): nenhum esperado.
- [ ] `docker logs bizcore_backend --since 24h 2>&1 | grep -iE "Erro não tratado|Traceback" | head`
- [ ] Depois da primeira execução de cada tarefa do beat (03:00 `mark_overdue_invoices`, 04:00 `generate_platform_invoices`), conferir nos logs do worker que concluíram.
- [ ] Marcar no [checklist](../checklist-maturidade-bazarof.md) os pilares 3 e 10 como em produção.

## Rollback (≈5 min) — **código E imagem**, porque o código vem de bind mount

```bash
cd /var/www/mybusiness
G="sudo git -c safe.directory=/var/www/mybusiness"
PREV=9b2a6d4          # o hash anotado no passo 1
STAMP=<o carimbo do passo 1>

$G checkout --detach $PREV                                   # código anterior
docker tag mybusiness-backend:rollback-$STAMP mybusiness-backend:latest
docker tag mybusiness-worker:rollback-$STAMP  mybusiness-worker:latest
sudo docker compose up -d --no-build backend                 # API volta em segundos
sudo docker compose up -d --no-build worker beat

# só se o frontend foi trocado:
sudo docker compose stop frontend && sudo rm -rf frontend/build && sudo docker compose up -d frontend
```

- A coluna `users.must_change_password` **pode ficar**: tem `DEFAULT false` e o código antigo a ignora.
- Depois do rollback o repositório fica em *detached HEAD*; para voltar ao normal: `$G checkout master` quando for refazer o deploy.
- Banco: só restaure o dump (`pre-deploy-*.sql.gz`) se houver corrupção de dados, o que **não é esperado** (este deploy só adiciona uma coluna).

## Critérios para abortar

| Momento | Sinal | Ação |
|---|---|---|
| passo 3 | `import ok` não aparece, `pip check` acusa conflito, o `diff` do `pip freeze` traz mudança inesperada ou a fila responde "SEM RESPOSTA" | parar; nada foi reiniciado |
| gate (passos 4/5) | usuários ativos | esperar ou adiar |
| passo 5 | qualquer erro no log do backend, coluna não criada | rollback |
| passo 6 | worker sem "ready" ou com `Traceback` | rollback do worker/beat |
| passo 7 | build do frontend falha | rollback do frontend (a API segue no ar) |
| depois | 500 em rota que antes funcionava | rollback e me passar a rota |

## Histórico de incidentes de deploy

- **05/11/2026 — `kombu`.** A reconstrução da imagem puxou `kombu` 5.7 (dependência indireta do Celery, sem versão fixa), que exige `redis-py >= 6.1` (o projeto usa 5.0.4). Worker e beat caíram na subida; foi feito rollback pela tag da imagem anterior e corrigido com `kombu==5.6.2` (PR #181). O teste de fumaça de então só importava o app e não pegou. **Mudanças deste roteiro:** passos 3.2 (diff de versões contra a produção) e 3.3 (worker real com broker isolado).

