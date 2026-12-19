#!/usr/bin/env bash
# Kullanim: restore_test.sh
# backup.sh'nin urettigi en son dump'i gecici, ag-izole bir postgres konteynerine geri yukler,
# temel tablolarin satir sayilarini yazdirir. Konteyner her durumda silinir. Uretim verisine dokunmaz.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/turkiye-erp}"
POSTGRES_IMAGE="${POSTGRES_IMAGE:-postgres:16.6-alpine}"
PG_USER="erp"
PG_DB="erp"
TABLES=(tenants faturalar cariler)

shopt -s nullglob
dumps=("$BACKUP_DIR"/erp-*.dump "$BACKUP_DIR"/erp-*.dump.age)
shopt -u nullglob

if (( ${#dumps[@]} == 0 )); then
    echo "Yedek bulunamadi: $BACKUP_DIR/erp-*.dump[.age]" >&2
    exit 1
fi

latest="$(printf '%s\n' "${dumps[@]}" | sort | tail -n 1)"
echo "Test edilen yedek: $latest ($(du -h "$latest" | cut -f1))"

rand_hex="$(head -c 8 /dev/urandom | od -An -tx1 | tr -d ' \n')"
cname="erp-restore-test-$rand_hex"
pg_password="$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')"

env_dosya=""
cleanup() {
    docker rm -f "$cname" > /dev/null 2>&1 || true
    if [[ -n "$env_dosya" ]]; then
        rm -f "$env_dosya"
    fi
}
trap cleanup EXIT

umask 077
env_dosya="$(mktemp)"
chmod 600 "$env_dosya"
printf 'POSTGRES_USER=%s\nPOSTGRES_DB=%s\nPOSTGRES_PASSWORD=%s\n' \
    "$PG_USER" "$PG_DB" "$pg_password" > "$env_dosya"

docker run -d --rm \
    --name "$cname" \
    --network none \
    --env-file "$env_dosya" \
    "$POSTGRES_IMAGE" > /dev/null

ready=0
for _ in $(seq 1 60); do
    if docker exec "$cname" pg_isready -U "$PG_USER" -d "$PG_DB" > /dev/null 2>&1; then
        ready=1
        break
    fi
    sleep 1
done

if (( ready == 0 )); then
    echo "Test konteyneri hazir olmadi." >&2
    exit 1
fi

if [[ "$latest" == *.age ]]; then
    if [[ -z "${YEDEK_AGE_ANAHTAR:-}" || ! -f "${YEDEK_AGE_ANAHTAR:-}" ]]; then
        echo "Sifreli yedek icin YEDEK_AGE_ANAHTAR (age ozel anahtar dosyasi) tanimli ve mevcut olmali" >&2
        exit 1
    fi
    dump_akisi() { age -d -i "$YEDEK_AGE_ANAHTAR" < "$latest"; }
else
    dump_akisi() { cat "$latest"; }
fi

dump_akisi | docker exec -i "$cname" pg_restore \
    --no-owner --no-privileges --exit-on-error --no-password \
    --username "$PG_USER" --dbname "$PG_DB"

echo "Geri yukleme basarili. Satir sayilari:"
for table in "${TABLES[@]}"; do
    count="$(docker exec "$cname" psql -U "$PG_USER" -d "$PG_DB" -At -c "SELECT count(*) FROM $table")"
    echo "  $table: $count"
done

echo "Geri yukleme testi tamamlandi."
