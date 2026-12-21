#!/usr/bin/env bash
# Backup diário de produção — rodado pelo cron /etc/cron.d/bazarof-backup (root).
#
# O que entra (por ordem de dor se perder):
#   - Postgres: bizcore_db (tudo da aplicação), umami e os roles (senhas SCRAM)
#   - DocuSeal: SQLite (cópia consistente via backup API, com ele rodando) +
#     anexos dos contratos assinados + docuseal.env
#   - backend/uploads (fotos/avatares/imagens de suporte)
# Fica de fora: sessão do WAHA (recupera escaneando o QR de novo) e Redis
# (só cache, blacklist de JWT e fila).
#
# ATENÇÃO: fica no MESMO disco do servidor. Protege contra erro humano/bug
# (down -v, DELETE errado, migração ruim), não contra perder o servidor.
# Cópia off-site: baixar periodicamente (ver comando rsync em infra/README.md).
#
# Usa `docker compose exec` pelo nome do SERVIÇO (db), não do container —
# sobrevive ao rebrand dos container_name.
#
# Restauração (exemplo, num banco novo pra conferir antes de sobrescrever):
#   docker compose exec -T db createdb -U bizcore restore_teste
#   docker compose exec -T db pg_restore -U bizcore -d restore_teste < bizcore_db.dump

set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
DEST="${BACKUP_DIR:-/var/www/backups/auto}"
KEEP_DAYS="${KEEP_DAYS:-14}"
OUT="$DEST/$(date -u +%F-%H%MZ)"

# Grupo ubuntu lê (pra baixar via scp/rsync sem sudo); outros, nada. O setgid
# do diretório faz os arquivos herdarem o grupo.
umask 027
mkdir -p "$DEST"
chgrp ubuntu "$DEST" && chmod 2750 "$DEST"
mkdir -p "$OUT"
cd "$APP_DIR"

compose() { docker compose --project-directory "$APP_DIR" "$@"; }

compose exec -T db pg_dump -U bizcore -Fc bizcore_db > "$OUT/bizcore_db.dump"
compose exec -T db pg_dump -U bizcore -Fc umami > "$OUT/umami.dump"
compose exec -T db pg_dumpall -U bizcore --roles-only > "$OUT/roles.sql"

# Dump truncado (disco cheio, container caiu no meio) não pode passar como bom.
for db in bizcore_db umami; do
    compose exec -T db pg_restore -l < "$OUT/$db.dump" > /dev/null
done

python3 - "$APP_DIR/docuseal_data/docuseal/db.sqlite3" "$OUT/docuseal.sqlite3" <<'EOF'
import sqlite3, sys
src = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
assert dst.execute("pragma integrity_check").fetchone()[0] == "ok"
EOF

tar -C "$APP_DIR" -czf "$OUT/files.tar.gz" \
    --exclude='docuseal_data/docuseal/db.sqlite3*' \
    docuseal_data backend/uploads

find "$DEST" -mindepth 1 -maxdepth 1 -type d -mtime +"$KEEP_DAYS" -exec rm -rf {} +

echo "$(date -u +%FT%TZ) ok $OUT $(du -sh "$OUT" | cut -f1)"
