# Patch do `backend/.env` para HTTPS via Caddy

> ⚠️ **Aplique somente depois do DNS propagar e do Caddy estar de pé.**

> 🌐 **Domínio de produção: `bazarof.com.br`.** O projeto já foi rebrandado de
> BizCore → Bazarof. O domínio antigo `*.bizcore.com.br` está **morto** (não tem
> certificado válido — responde `tlsv1 alert internal error`). Nunca reintroduza
> `bizcore.com.br` em config: foi assim que os webhooks do DocuSeal ficaram
> 3 meses falhando em silêncio.
>
> Cuidado para não confundir com os **nomes internos de container/banco na rede
> Docker** — `bizcore_backend`, `bizcore_db`, `bizcore_docuseal`, o usuário
> `bizcore` do Postgres e `DOCUSEAL_BASE_URL=http://bizcore_docuseal:3000/api`.
> Esses não são domínios públicos e **devem permanecer como estão**.

## Adicionar/atualizar estas linhas

```bash
# URL pública do frontend — usada em links de e-mails transacionais
APP_BASE_URL=https://bazarof.com.br

# URL pública da API — usada no webhook do Asaas mostrado no painel da escola
PUBLIC_API_URL=https://api.bazarof.com.br

# Domínio base — pode aparecer em links e cookies no futuro
BASE_DOMAIN=bazarof.com.br

# URL pública do DocuSeal (browser do usuário usa essa)
DOCUSEAL_PUBLIC_URL=https://docuseal.bazarof.com.br

# E-mail "From" — usar domínio próprio (verificar DKIM/SPF no provedor SMTP)
RESEND_FROM_ADDRESS=noreply@bazarof.com.br
```

## Aplicar

```bash
# Edite backend/.env mantendo o resto intacto
nano /var/www/mybusiness/backend/.env

# Força recriação do container (env_file só lê na criação, não em restart)
cd /var/www/mybusiness
docker compose up -d --force-recreate backend worker
```

## Validar

```bash
# Vars carregadas corretamente?
docker exec bizcore_backend python -c "from app.core.config import settings; \
  print('APP_BASE_URL=', settings.APP_BASE_URL); \
  print('PUBLIC_API_URL=', settings.PUBLIC_API_URL); \
  print('DOCUSEAL_PUBLIC_URL=', settings.DOCUSEAL_PUBLIC_URL)"
```

## ⚠️ Config de domínio DENTRO do DocuSeal (não vive no `.env`)

O DocuSeal guarda o próprio domínio e a URL de webhook **criptografados no
SQLite dele**, não em variável de ambiente. Trocar o `.env` do backend **não**
atualiza esses valores, e nenhum `grep` no repositório os encontra — por isso
o rebrand passou batido por eles e todo webhook de assinatura falhou com
`SSLError` de 19/05 a 27/08/2026 (8 contratos assinados nunca foram
registrados no sistema).

**Sempre que o domínio mudar, atualize também:**

```bash
docker exec bizcore_docuseal sh -c 'cd /app && RAILS_ENV=production bin/rails runner "
  WebhookUrl.first.update!(url: %(https://api.bazarof.com.br/api/v1/contracts/webhook/docuseal))
  EncryptedConfig.find_by(key: EncryptedConfig::APP_URL_KEY).update!(value: %(https://docuseal.bazarof.com.br))
"'
```

**Conferir os valores atuais:**

```bash
docker exec bizcore_docuseal sh -c 'cd /app && RAILS_ENV=production bin/rails runner "
  puts %(webhook_url: #{WebhookUrl.first.url})
  puts %(app_url:     #{EncryptedConfig.find_by(key: EncryptedConfig::APP_URL_KEY)&.value})
"'
```

**Conferir se as entregas estão passando** (`status` tem que ser `success`;
`error` = webhook quebrado e assinaturas sendo perdidas em silêncio):

```bash
docker exec bizcore_docuseal sh -c 'cd /app && RAILS_ENV=production bin/rails runner "
  WebhookUrl.first && WebhookEvent.order(id: :desc).limit(5).each { |e|
    puts %(#{e.created_at} #{e.event_type} → #{e.status}) }
"'
```
