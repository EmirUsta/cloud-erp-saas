#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/var/backups/turkiye-erp}"
RCLONE_SAKLAMA_GUN="${RCLONE_SAKLAMA_GUN:-30}"

if [[ -z "${RCLONE_HEDEF:-}" ]]; then
    echo "RCLONE_HEDEF tanimli degil; yedek sunucu disina kopyalanamaz" >&2
    exit 1
fi

command -v rclone > /dev/null || { echo "'rclone' kurulu degil" >&2; exit 1; }

shopt -s nullglob
yedekler=("$BACKUP_DIR"/erp-*.dump "$BACKUP_DIR"/erp-*.dump.age)
shopt -u nullglob

if (( ${#yedekler[@]} == 0 )); then
    echo "Yedek bulunamadi: $BACKUP_DIR/erp-*.dump[.age]" >&2
    exit 1
fi

en_son="$(printf '%s\n' "${yedekler[@]}" | sort | tail -n 1)"
echo "$(date -u +%FT%TZ) off-site kopya: $en_son -> $RCLONE_HEDEF"

rclone copy "$en_son" "$RCLONE_HEDEF" --checksum

rclone delete "$RCLONE_HEDEF" \
    --include 'erp-*.dump' --include 'erp-*.dump.age' \
    --min-age "${RCLONE_SAKLAMA_GUN}d" -v

echo "$(date -u +%FT%TZ) off-site kopya tamamlandi"
