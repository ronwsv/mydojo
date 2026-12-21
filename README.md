# MyDojo

Gestão para academias e dojôs de artes marciais: alunos com modalidade e faixa, turmas e agenda,
contratos digitais com assinatura, cobrança automática (Pix, boleto, cartão via Asaas), portal do aluno,
portal do contador e site público com blog.

Nasceu de uma cópia limpa do Bazarof (plataforma para escolas de idiomas), commit `d3ad4d7`.
O histórico de git começa do zero aqui. O plano do que falta está em [PLANO-MYDOJO.md](PLANO-MYDOJO.md).

## Stack

| Camada | Tecnologia |
|---|---|
| API | FastAPI + SQLModel + Pydantic 2, Python 3.11 (versões travadas em `backend/constraints.txt`) |
| Banco | PostgreSQL 16 com RLS (isolamento por escola no próprio banco) |
| Filas | Celery (worker + beat) + Redis |
| Frontend | SvelteKit + Tailwind, adapter-node |
| Proxy | Caddy (TLS e cabeçalhos de segurança) |
| Deploy | Docker Compose |
| CI | GitHub Actions com Postgres e Redis reais (`.github/workflows/backend-tests.yml`) |
| Integrações | Asaas, Resend (e-mail), DocuSeal (assinatura), WAHA (WhatsApp), IA (NVIDIA NIM / Anthropic) |

## Rodar local

Passo a passo em [DESENVOLVIMENTO.md](DESENVOLVIMENTO.md). Resumo: copie os `.env*.example`, gere segredos
novos e `docker compose -f docker-compose.dev.yml up`.

Superadmin (senha pedida no terminal, nunca no código):

```bash
docker compose exec backend python scripts/create_superadmin.py voce@dominio.com "Seu Nome"
```

## Segurança que já vem pronta

Em `backend/app/core/`: JWT com revogação (`token_blacklist.py`), MFA do superadmin (`totp.py`), rate limit
(`rate_limit.py`), segredos criptografados no banco com rotação (`crypto.py`), validação de upload por conteúdo
(`upload.py`), limpeza de HTML (`sanitize.py`), honeypot para scanners (`honeypot.py`), log de eventos de segurança
(`security_log.py`), alerta de erro 500 por e-mail (`error_alert.py`), RLS por transação (`rls.py`).
Regras gerais para código novo: [vulnerabilidades.md](vulnerabilidades.md).
Papéis e permissões: [docs/matriz-de-permissoes.md](docs/matriz-de-permissoes.md).

## RLS desde o primeiro dia

No Bazarof o RLS entrou em fases com produção rodando. Aqui, ligue antes do primeiro cliente:

1. Crie o papel de aplicação sem superusuário: [infra/RLS-FASE1-SERVIDOR.md](infra/RLS-FASE1-SERVIDOR.md)
   e [infra/sql/rls-fase1-papel-app.sql](infra/sql/rls-fase1-papel-app.sql).
2. Trave banco e Redis: [infra/C1-BANCO-REDIS-LOCKDOWN.md](infra/C1-BANCO-REDIS-LOCKDOWN.md).
3. Ligue em todas as tabelas com `tenant_id`:
   ```bash
   docker compose exec backend python -m app.scripts.rls_toggle on all
   docker compose exec backend python -m app.scripts.rls_toggle status
   ```

Como funciona e por quê: [docs/plano-rls.md](docs/plano-rls.md).

## Testes

```bash
cd backend && python -m unittest discover -s tests -t .
```

A suíte tem 44 falhas antigas herdadas do Bazarof, listadas em `backend/tests/known_failures.txt`. O CI só
reprova falha **nova**. Meta: zerar essa lista (ver PLANO-MYDOJO.md).

## Deploy

[infra/README.md](infra/README.md) (Caddy e HTTPS) e [infra/DEPLOY-BACKEND-IMAGEM.md](infra/DEPLOY-BACKEND-IMAGEM.md)
(atualizar imagem com rollback). Backup: [infra/backup.sh](infra/backup.sh).
