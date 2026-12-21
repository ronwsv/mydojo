# C1 — Fechar Postgres/Redis pra internet e trocar as senhas

> Achado C1 do [checklist-maturidade-bazarof.md](../checklist-maturidade-bazarof.md):
> Docker publica as portas 5435 (Postgres) e 6382 (Redis) por DNAT/forward e
> **ignora o ufw** — `DOCKER-USER` vazia. Redis sem senha; Postgres com a senha
> que estava no `docker-compose.yml` versionado no GitHub.
>
> O compose já foi corrigido no repo (26/10): binds em `127.0.0.1`, senhas via
> `${POSTGRES_PASSWORD}` / `${REDIS_PASSWORD}` do `.env` da raiz, `requirepass`
> no Redis. Falta APLICAR no servidor — é isso que este runbook faz.
>
> Confirmado em 26/10 que nada usa essas portas de fora (site da E2L fala só
> com a API pública), então fechar não quebra ninguém.

## Antes de começar

- [ ] Janela fora de horário de aula (o banco reinicia — segundos de indisponibilidade).
- [ ] Acesso SSH ao servidor e ao Postgres como `bizcore` (o compose tem tudo).
- [ ] Saber qual é o IP público do servidor (pra testar de fora no passo 6).

## 1. Pull do compose corrigido

```bash
cd /caminho/do/repo
git pull
```

## 2. Gerar as duas senhas novas

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(24))"
python3 -c "import secrets; print(secrets.token_urlsafe(24))"
```

Só letras/números (token_urlsafe pode trazer `-` e `_`, que são seguros na
URL — evite `@ : / #` se gerar à mão: a senha entra na `DATABASE_URL` sem escape).

## 3. Adicionar ao `.env` da RAIZ (ao lado do docker-compose.yml)

```bash
# .env
POSTGRES_PASSWORD=<primeira-senha>
REDIS_PASSWORD=<segunda-senha>
```

O compose recusa subir sem elas (`:?` no `docker-compose.yml`).

Aproveite e feche as permissões que o checklist apontou (pilar 6):

```bash
chmod 600 .env backend/.env
chmod 600 backups/*.sql.gz 2>/dev/null; chmod 600 backups/*.sql 2>/dev/null
```

## 4. Trocar a senha no Postgres ANTES de recriar os containers

`POSTGRES_PASSWORD` do compose **só vale no primeiro initdb** — num volume já
criado a troca é com ALTER USER:

```bash
docker compose exec db psql -U bizcore -d bizcore_db -c "ALTER USER bizcore WITH PASSWORD '<primeira-senha>';"
```

⚠️ A partir daqui o backend/worker/beat que estão rodando (senha velha no env)
perdem acesso ao banco. Rode o passo 5 em seguida, na mesma sessão.

## 5. Recriar os containers

```bash
docker compose up -d
```

Recria: `db` (bind localhost), `redis` (requirepass + bind localhost),
`backend`/`worker`/`beat` (novos `DATABASE_URL`/`REDIS_URL`). O resto
(umami, waha, docuseal, frontend) não muda de config e não é recriado.

## 6. Verificação

```bash
# Redis recusa sem senha:
docker compose exec redis redis-cli ping            # → NOAUTH Authentication required.
# Redis aceita com a senha (a env existe dentro do container):
docker compose exec redis sh -c 'redis-cli --no-auth-warning -a "$REDIS_PASSWORD" ping'   # → PONG

# Só localhost escuta:
ss -tlnp | grep -E '5435|6382'                      # → 127.0.0.1:5435 / 127.0.0.1:6382

# Backend saudável com a senha nova:
docker compose logs backend --tail 20
docker compose logs worker --tail 20
```

De FORA do servidor (celular em 4G, outra máquina):

```bash
nmap -p 5435,6382 <IP_DO_SERVIDOR>    # → closed/filtered nas duas
# sem nmap: nc -zv <IP_DO_SERVIDOR> 5435
```

E o teste de usuário: login no site + dashboard carregam (prova que o backend
autentica no Postgres e no Redis com as senhas novas).

## 7. Procurar a senha velha em outros lugares

```bash
crontab -l
grep -rn "bizcore_password\|bizcore:<senha-velha>" /root /opt 2>/dev/null
```

Se algum script de backup/cron usa a senha antiga ou fala com `127.0.0.1:5435`,
atualizar pra senha nova. (No repo não há referência — confirmado em 26/10.)

## 8. Fechar o chamado

- [ ] Marcar C1 como ✅ no checklist-maturidade-bazarof.md com a data.
- [ ] Reavaliar os pilares 5, 6 e 11 do placar (evidências mudaram).

## Rollback

Se o backend não subir com a senha nova (`.env` errado):

```bash
# Corrigir o .env e recriar:
docker compose up -d
# Ou, se precisar voltar a senha do banco:
docker compose exec db psql -U bizcore -d bizcore_db -c "ALTER USER bizcore WITH PASSWORD '<senha-antiga>';"
```

A senha antiga está no histórico do git (compose versionado) — o rollback é
só pra recuperar o serviço; **manter a rotação é o objetivo**. Resolvido o
incidente, rodar o passo 4 de novo.
