#!/usr/bin/env bash
# =========================================================================
# install_caddy.sh — instala Caddy via repo oficial + aplica config do projeto
# =========================================================================
# Uso (rodar como root):
#   sudo bash infra/install_caddy.sh
#
# Pré-requisitos:
#   - Ubuntu/Debian
#   - DNS A records já apontando pro IP deste servidor
#   - Portas 80 e 443 livres (sem nginx/apache rodando)
# =========================================================================

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CADDYFILE_SRC="$REPO_ROOT/infra/Caddyfile"
CADDYFILE_DST="/etc/caddy/Caddyfile"

if [[ $EUID -ne 0 ]]; then
    echo "Rode como root: sudo bash $0"
    exit 1
fi

if [[ ! -f "$CADDYFILE_SRC" ]]; then
    echo "Caddyfile não encontrado em $CADDYFILE_SRC"
    exit 1
fi

echo "→ Adicionando repo oficial do Caddy..."
apt-get install -y debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
    | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
    > /etc/apt/sources.list.d/caddy-stable.list

echo "→ Instalando Caddy..."
apt-get update -qq
apt-get install -y caddy

echo "→ Copiando Caddyfile do projeto..."
mkdir -p /var/log/caddy
chown -R caddy:caddy /var/log/caddy
cp "$CADDYFILE_SRC" "$CADDYFILE_DST"
chown root:root "$CADDYFILE_DST"
chmod 644 "$CADDYFILE_DST"

echo "→ Validando syntax..."
caddy validate --config "$CADDYFILE_DST"

echo "→ (Re)iniciando Caddy..."
systemctl enable caddy
systemctl restart caddy
sleep 2
systemctl --no-pager status caddy | head -10

echo
echo "✅ Pronto. Caddy escutando em :80 e :443."
echo "   Certs Let's Encrypt aparecem nos primeiros segundos após o 1º hit."
echo "   Logs:  /var/log/caddy/"
echo "   Config: $CADDYFILE_DST  (editar e rodar: systemctl reload caddy)"
