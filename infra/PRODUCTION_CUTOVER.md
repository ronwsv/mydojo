# Production Cutover — Bazarof

Checklist para a primeira virada do ambiente de sandbox para produção. Cada
passo deve ser executado em ordem e validado antes do próximo.

## 1. Pré-requisitos

- [ ] Acesso à conta Asaas de **produção** (não sandbox).
- [ ] API key de produção gerada no painel Asaas (formato
  `$$aact_prod_…` ou similar). A chave de homologação começa com
  `$$aact_hmlg_…`.
- [ ] DNS dos subdomínios `api.bazarof.com.br`, `bazarof.com.br`,
  `docuseal.bazarof.com.br` apontando para o servidor.
- [ ] Caddy em produção respondendo (HTTP/2 + TLS automático ativos).

## 2. Backend — atualizar `backend/.env` no servidor

> Sempre edite `/var/www/mybusiness/backend/.env` no servidor — **nunca**
> commite valores reais no repo.

### 2.1 Trocar chave ASAAS

```bash
# Antes
ASAAS_API_KEY=$$aact_hmlg_xxx
ASAAS_BASE_URL=https://sandbox.asaas.com/api/v3

# Depois
ASAAS_API_KEY=$$aact_prod_<chave_real>
ASAAS_BASE_URL=https://api.asaas.com/v3
```

### 2.2 Gerar SECRET_KEY aleatória

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(64))"
```

Cole o valor em `SECRET_KEY=…`.

**Impacto:** invalida todas as JWT atualmente ativas. Todos os
usuários terão que logar de novo. Aceitar (é o esperado em cutover).

### 2.3 Setar ENVIRONMENT

```
ENVIRONMENT=production
```

Quando `ENVIRONMENT=production`, o `main.py` desabilita `/docs`,
`/redoc` e `/openapi.json` automaticamente — evita que o schema da
API fique exposto na internet.

### 2.4 Confirmar demais variáveis

- [ ] `APP_BASE_URL=https://bazarof.com.br`
- [ ] `DOCUSEAL_PUBLIC_URL=https://docuseal.bazarof.com.br`
- [ ] `DOCUSEAL_BASE_URL=http://bizcore_docuseal:3000/api` (interno
  do Docker — não precisa mudar)
- [ ] `EMAIL_HOST=smtp.gmail.com` + `EMAIL_USER`/`EMAIL_PASSWORD` reais
- [ ] `SUPPORT_EMAIL` setado (descomentar se necessário)
- [ ] `ASAAS_PLATFORM_WEBHOOK_TOKEN` definido

## 3. Restart dos serviços

```bash
docker compose restart backend worker
```

## 4. Validação pós-cutover

```bash
# 4.1 Health check do backend
curl -s -o /dev/null -w "%{http_code}\n" https://api.bazarof.com.br/health
# Esperado: 200

# 4.2 /docs FECHADO em prod
curl -s -o /dev/null -w "%{http_code}\n" https://api.bazarof.com.br/docs
# Esperado: 404 (ENVIRONMENT=production)

# 4.3 Verificar config carregada
docker compose exec backend python -c "
from app.core.config import settings
print('ENV:', settings.ENVIRONMENT)
print('ASAAS prod:', 'sandbox' not in settings.ASAAS_BASE_URL)
print('SECRET_KEY ok:', not settings.SECRET_KEY.startswith('bizcore-dev'))
"
# Esperado: ENV: production / ASAAS prod: True / SECRET_KEY ok: True
```

## 5. Webhook Asaas

No painel Asaas de **produção**, configurar o webhook apontando para:

```
https://api.bazarof.com.br/api/v1/admin/webhooks/asaas
```

Header customizado:
- Nome: `asaas-access-token`
- Valor: o mesmo `ASAAS_API_KEY` configurada no backend (o backend
  valida com `==`).

Eventos a subscrever:
- `PAYMENT_RECEIVED`
- `PAYMENT_REFUNDED`
- `PAYMENT_OVERDUE`

## 6. Smoke test ponta a ponta

1. Criar um tenant de teste (auto-register em https://bazarof.com.br/register).
2. Confirmar e-mail de verificação — owner deve receber também e-mail
   de boas-vindas Bazarof logo após verificar (PR
   `feat/platform-school-notifications`).
3. Acessar `/app/upgrade` e contratar Iniciante (R$97,90).
4. Confirmar redirect para `asaas.com` (NÃO `sandbox.asaas.com`).
5. Pagar com PIX/boleto sandbox? **Não** — em produção é cobrança real.
   Use um plano de teste a próprio risco ou comprovante isolado.
6. Verificar no painel super-admin (`/admin/financeiro`) que o
   PlatformPayment apareceu.

## 7. Rollback (se algo der errado)

```bash
# Restaurar .env antigo
cp backend/.env.sandbox.bkp backend/.env  # se existir backup
docker compose restart backend worker
```

Faça backup do `.env` **antes** de qualquer mudança:

```bash
cp backend/.env backend/.env.sandbox.bkp
```

## 8. Pós-cutover obrigatório: ativar MFA do super-admin

Cada super-admin (Ron, Dennis) deve ativar MFA TOTP **no primeiro login
em produção**. Fluxo:

1. Login normal em `/admin/login` (e-mail + senha).
2. Acessar `/admin/profile`.
3. Clicar "Ativar MFA" → wizard mostra QR + secret.
4. Scan no Google Authenticator / 1Password / Bitwarden.
5. Digitar o código de 6 dígitos pra confirmar.
6. **Anotar os 10 backup codes** no gerenciador de senhas (mostrados
   uma única vez).
7. Confirmar "Salvei meus códigos em local seguro".

A partir desse ponto, todo login do super-admin pede o código de 6
dígitos. Backup code funciona quando o celular não está disponível.

### Recovery se perder celular E backup codes

No servidor:

```bash
docker exec -it bizcore_backend python scripts/reset_superadmin_mfa.py <email>
```

Confirma com `yes` no prompt. Próximo login volta pra só e-mail + senha
— refazer o setup imediatamente depois.

## 9. Out of scope desta entrega

- Backup automatizado de PostgreSQL (cron). Adiar.
- Sentry / observability. Adiar.
- GitHub Actions / CI. Adiar.
