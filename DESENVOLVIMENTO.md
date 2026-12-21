# Desenvolvimento local — Bazarof

Ambiente completo na sua máquina (banco, Redis, API, worker e front) com
`docker-compose.dev.yml`. Banco vazio, **nenhuma chave de produção**: e-mail e
WhatsApp só aparecem no log, nada é enviado a aluno.

## 1. Pré-requisitos
- **Docker Desktop** (no Windows, com WSL 2 habilitado)
- **Git**

> 💡 **Desempenho no Windows:** pasta em `C:\...` funciona, mas o hot reload fica
> mais lento (o Docker precisa ficar varrendo os arquivos). Para o melhor resultado,
> clone dentro do WSL (`\\wsl$\Ubuntu\home\<você>\...`) e abra no VS Code com a
> extensão *WSL*.

## 2. Primeira vez

```powershell
git clone git@github.com:ronwsv/mybusiness.git
cd mybusiness

# variáveis de dev (arquivo fica fora do git)
Copy-Item backend\.env.dev.example backend\.env.dev

# gitleaks no pre-commit: bloqueia commit que carregue segredo (senha, chave de API)
pip install pre-commit
pre-commit install

# sobe tudo (o 1º build leva alguns minutos; o front roda npm install)
docker compose -f docker-compose.dev.yml up -d --build

# gere uma chave Fernet e cole em ASAAS_ENCRYPTION_KEY no backend\.env.dev
docker compose -f docker-compose.dev.yml exec backend python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
docker compose -f docker-compose.dev.yml restart backend worker

# dados de demonstração: escola "demo" com 2 alunos, faturas e despesas
docker compose -f docker-compose.dev.yml exec backend python scripts/seed_demo.py
```

As tabelas são criadas sozinhas quando o backend sobe.

## 3. Endereços

| O quê | Onde |
|---|---|
| Sistema (front) | http://localhost:5173 — login `admin@demo.com` / `Demo@2025#` |
| API + Swagger | http://localhost:8000/docs |
| Banco (DBeaver etc.) | `localhost:5433`, banco `bazarof_dev`, usuário `bazarof`, senha `bazarof_dev` |

Super-admin (painel `/admin`): `docker compose -f docker-compose.dev.yml exec backend python scripts/create_superadmin.py`

## 4. Dia a dia

```powershell
docker compose -f docker-compose.dev.yml up -d          # liga
docker compose -f docker-compose.dev.yml logs -f backend # acompanha a API (e-mails simulados aparecem aqui)
docker compose -f docker-compose.dev.yml logs -f frontend
docker compose -f docker-compose.dev.yml stop            # desliga, mantém o banco
docker compose -f docker-compose.dev.yml down -v         # apaga TUDO, inclusive o banco (recomeçar do zero)
```

- Backend e front recarregam sozinhos ao salvar.
- Mudou `requirements.txt`? `docker compose -f docker-compose.dev.yml up -d --build backend worker`
- Mudou `package.json`? `docker compose -f docker-compose.dev.yml restart frontend`
- Dica: crie um alias no PowerShell — `function dc { docker compose -f docker-compose.dev.yml @args }` — e use `dc up -d`, `dc logs -f backend`…

## 5. O que fica desligado em dev

| Recurso | Em dev | Para testar de verdade |
|---|---|---|
| E-mail (Resend/SMTP) | só no log do backend/worker | preencher `RESEND_API_KEY` **de teste** |
| WhatsApp (WAHA) | só no log | — (desligado também em produção) |
| Asaas (cobrança) | escola sem conta conectada | chave **sandbox** em Configurações → Financeiro |
| Assinatura de plano | sem link de pagamento | `ASAAS_API_KEY` sandbox no `.env.dev` |
| DocuSeal (assinar contrato) | "enviar para assinatura" falha | — (criar/editar/PDF do contrato funcionam) |
| Tarefas agendadas (beat) | não roda | disparar manualmente pelo `/admin` → Tarefas |
| IA | texto simulado / "indisponível" | chave própria |

## 6. Testes

```powershell
docker compose -f docker-compose.dev.yml exec backend python -m unittest discover -s tests -t .
```

Aqui é seguro rodar (banco e Redis locais, e-mail simulado). **Nunca rode a suíte no servidor de
produção.** Situação em 26/10/2026: 419 testes, ~53 falhando por testes desatualizados
(import de `_fernet` removido, formato paginado das respostas, rate limit acumulando entre
testes) — não é problema do ambiente.

## 7. Levando para produção

1. Trabalhe numa branch e dê push para o GitHub.
2. Merge no `master`.
3. No servidor: `git pull` e depois
   - backend/worker/beat: `docker restart bizcore_backend bizcore_worker bizcore_beat`
   - front: `docker exec bizcore_frontend npm run build` **e só depois que terminar** `docker restart bizcore_frontend`

**Não edite código direto no servidor** — foi assim que o GitHub ficou 3 meses atrás da produção.
