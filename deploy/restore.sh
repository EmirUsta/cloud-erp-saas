#!/usr/bin/env bash
# Kullanim: restore.sh <yedek.dump|yedek.dump.age> [--yes]
# Mevcut veritabanini yedekle degistirir (--clean --if-exists). Uygulamayi gecici olarak durdurur.
set -euo pipefail

if [[ $# -lt 1 ]]; then
    echo "Kullanim: $0 <yedek.dump|yedek.dump.age> [--yes]" >&2
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-$SCRIPT_DIR/docker-compose.prod.yml}"
dump="$1"
assume_yes="${2:-}"

if [[ ! -f "$dump" ]]; then
    echo "Dosya bulunamadi: $dump" >&2
    exit 1
fi

if [[ "$dump" == *.age && ( -z "${YEDEK_AGE_ANAHTAR:-}" || ! -f "${YEDEK_AGE_ANAHTAR:-}" ) ]]; then
    echo "Sifreli yedek icin YEDEK_AGE_ANAHTAR (age ozel anahtar dosyasi) tanimli ve mevcut olmali" >&2
    exit 1
fi

compose() {
    docker compose -f "$COMPOSE_FILE" "$@"
}

dump_akisi() {
    if [[ "$dump" == *.age ]]; then
        age -d -i "$YEDEK_AGE_ANAHTAR" < "$dump"
    else
        cat "$dump"
    fi
}

if [[ "$assume_yes" != "--yes" ]]; then
    read -r -p "Veritabani '$dump' ile degistirilecek. Devam icin 'EVET' yazin: " answer
    if [[ "$answer" != "EVET" ]]; then
        echo "Iptal edildi."
        exit 1
    fi
fi

dump_akisi | compose exec -T postgres pg_restore --list > /dev/null

compose stop worker backend frontend caddy

dump_akisi | compose exec -T postgres sh -c \
    'pg_restore --clean --if-exists --exit-on-error --no-password --dbname "$POSTGRES_DB" --username "$POSTGRES_USER"'

compose up -d backend worker frontend caddy

echo "Geri yukleme tamamlandi: $dump"
