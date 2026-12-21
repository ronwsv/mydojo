# Infra — Caddy + HTTPS para `mydojo.com.br`

Esta pasta tem tudo pra colocar o MyDojo atrás de um reverse proxy com
HTTPS automático via Caddy.

## Arquivos

| Arquivo | Função |
|---|---|
| [Caddyfile](Caddyfile) | Config do reverse proxy (3 subdomínios + bloco wildcard comentado) |
| [install_caddy.sh](install_caddy.sh) | Instala Caddy via repo oficial e ativa o Caddyfile do projeto |
| [env.patch.md](env.patch.md) | Linhas a adicionar em `backend/.env` |
| [`../docker-compose.override.yml`](../docker-compose.override.yml) | Restringe portas a `127.0.0.1` (Caddy atende externamente) |

## Sequência de ativação (MVP — sem wildcard)

### 1. DNS no Registro.br

Adicionar 4 A records → `187.127.251.125`:

```
@           IN A    187.127.251.125
www         IN A    187.127.251.125
api         IN A    187.127.251.125
docuseal    IN A    187.127.251.125
```

**Validar propagação** (de qualquer máquina):
```bash
dig +short mydojo.com.br
dig +short api.mydojo.com.br
dig +short docuseal.mydojo.com.br
```

Cada uma tem que retornar `187.127.251.125`. Se não voltar, espere mais (até 2h).

### 2. Instalar Caddy

```bash
sudo bash /var/www/mydojo/infra/install_caddy.sh
```

O script:
- Adiciona o repo oficial do Caddy
- Instala
- Copia o Caddyfile do projeto para `/etc/caddy/Caddyfile`
- Habilita + inicia o systemd unit

### 3. Validar HTTPS

```bash
curl -I https://mydojo.com.br
curl -I https://api.mydojo.com.br
curl -I https://docuseal.mydojo.com.br
```

Primeira request demora ~30s (Caddy negocia cert Let's Encrypt). Depois é rápido.

### 4. Atualizar configs do app

Veja [env.patch.md](env.patch.md). Resumo:

```bash
# Edite backend/.env adicionando:
#   APP_BASE_URL, PUBLIC_API_URL, BASE_DOMAIN, DOCUSEAL_PUBLIC_URL, RESEND_FROM_ADDRESS

# Recreate (env_file só carrega na criação, não em restart):
cd /var/www/mydojo
docker compose up -d --force-recreate
```

O `docker-compose.override.yml` é carregado automaticamente — passa as portas pra
`127.0.0.1`, atualiza `ALLOWED_ORIGINS` e seta `VITE_API_BASE_URL`.

### 5. Testes ponta-a-ponta

- [ ] `https://mydojo.com.br` abre a landing
- [ ] `https://mydojo.com.br/login` faz login do owner (admin@demo.com)
- [ ] `https://mydojo.com.br/admin/login` faz login do super-admin
- [ ] `https://mydojo.com.br/demo` mostra site vitrine (path-based)
- [ ] `https://mydojo.com.br/demo/portal/login` portal aluno
- [ ] `https://api.mydojo.com.br/openapi.json` retorna JSON
- [ ] `https://docuseal.mydojo.com.br` abre admin do DocuSeal

### 6. Atualizar webhook do Asaas (cada escola)

Após HTTPS funcionar, em cada escola conectada ao Asaas:
- Painel da escola → Configurações → Financeiro → copiar **nova URL de webhook**
  (vai aparecer como `https://api.mydojo.com.br/...` automaticamente porque
  `PUBLIC_API_URL` mudou)
- Colar no painel Asaas da escola, substituindo a URL antiga (ngrok)

## Migração futura: wildcard `*.mydojo.com.br`

Pra que cada escola tenha `escola1.mydojo.com.br`:

1. **DNS no Registro.br:** adicionar `* IN A 187.127.251.125`
2. **Caddyfile:** descomentar o bloco no final do arquivo. Sem DNS-01 challenge,
   Caddy emite cert sob demanda no 1º acesso a cada subdomínio (lento na 1ª vez).
3. Pra wildcard cert real (rápido), usar Cloudflare como DNS e habilitar DNS-01:
   ```caddy
   *.mydojo.com.br {
       tls {
           dns cloudflare {env.CLOUDFLARE_API_TOKEN}
       }
       reverse_proxy localhost:5174
   }
   ```
   Instalar plugin: `caddy add-package github.com/caddy-dns/cloudflare`

4. Nada muda no backend — o middleware já resolve tenant pelo `Host` header.

## Operação

```bash
# Recarregar config sem downtime:
sudo systemctl reload caddy

# Validar Caddyfile antes de aplicar:
caddy validate --config /etc/caddy/Caddyfile

# Logs em tempo real:
sudo journalctl -u caddy -f
sudo tail -f /var/log/caddy/mydojo-front.log

# Cert files:
ls /var/lib/caddy/.local/share/caddy/certificates/
```

## Backup

`infra/backup.sh` roda todo dia às 03:15 (São Paulo) via `/etc/cron.d/mydojo-backup`
e guarda 14 dias em `/var/www/backups/auto/<data>/`:

| Arquivo | Conteúdo |
|---|---|
| `mydojo_db.dump` | banco da aplicação (`pg_restore`) |
| `umami.dump` | analytics |
| `roles.sql` | usuários/senhas do Postgres |
| `docuseal.sqlite3` | banco do DocuSeal (contratos) |
| `files.tar.gz` | anexos dos contratos + `backend/uploads` |

O backup fica no **mesmo disco** do servidor. Para ter cópia fora, baixe no seu
computador (só traz o que é novo):

```bash
rsync -av ubuntu@187.127.251.125:/var/www/backups/auto/ ./mydojo-backups/
```

Log: `sudo tail /var/log/mydojo-backup.log`. Rodar na hora: `sudo infra/backup.sh`.
