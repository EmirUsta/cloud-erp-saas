#!/usr/bin/env bash
# Gunluk pg_dump (ozel format, sikistirilmis). Sunucuda cron ile calistirilir, ornek:
#   15 2 * * * /opt/turkiye-erp/deploy/backup.sh >> /var/log/erp-backup.log 2>&1
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-$SCRIPT_DIR/docker-compose.prod.yml}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/turkiye-erp}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"

compose() {
    docker compose -f "$COMPOSE_FILE" "$@"
}

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"

timestamp="$(date -u +%Y%m%d-%H%M%S)"
dump="$BACKUP_DIR/erp-$timestamp.dump"
tmp="$dump.partial"
final="$dump"

if [[ -n "${YEDEK_SIFRELEME_ALICI:-}" ]]; then
    command -v age > /dev/null || { echo "YEDEK_SIFRELEME_ALICI tanimli ama 'age' kurulu degil" >&2; exit 1; }
    final="$dump.age"
else
    echo "uyari: YEDEK_SIFRELEME_ALICI tanimli degil, yedek sifresiz alinacak" >&2
fi
enc_tmp="$final.partial"

trap 'rm -f "$tmp" "$enc_tmp"' EXIT

compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --compress=9 --no-password' > "$tmp"

compose exec -T postgres pg_restore --list < "$tmp" > /dev/null

chmod 600 "$tmp"

if [[ -n "${YEDEK_SIFRELEME_ALICI:-}" ]]; then
    age -r "$YEDEK_SIFRELEME_ALICI" -o "$enc_tmp" "$tmp"
    rm -f "$tmp"
    mv "$enc_tmp" "$final"
else
    mv "$tmp" "$final"
fi
trap - EXIT

echo "$(date -u +%FT%TZ) yedek alindi: $final ($(du -h "$final" | cut -f1))"

find "$BACKUP_DIR" -maxdepth 1 -type f \( -name 'erp-*.dump' -o -name 'erp-*.dump.age' \) -mtime "+$RETENTION_DAYS" -print -delete \
    | sed 's/^/silindi: /' || true
