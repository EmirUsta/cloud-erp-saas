# Üretim dağıtımı

Bu belge `deploy/docker-compose.prod.yml` ile tek sunucuda (Docker Compose) üretim kurulumunu anlatır.

## Mimari

| Servis | İmaj | Açıklama |
|---|---|---|
| `caddy` | caddy:2.8-alpine | 80/443 dinler, otomatik HTTPS (Let's Encrypt). `/api/*` ve `/health` → backend, geri kalanı → frontend |
| `frontend` | `frontend/Dockerfile` | `output: "standalone"` çıktısı, `node server.js` (Node 22), port 3000, dahili ağ |
| `backend` | `backend/Dockerfile` | uvicorn, `WEB_CONCURRENCY` worker, port 8000, root olmayan kullanıcı (uid 10001), read-only FS |
| `migrate` | backend imajı | Tek seferlik `alembic upgrade heads`. Backend ve worker bu servis başarıyla bittikten sonra başlar |
| `worker` | backend imajı | `python -m app.worker`: iş kuyruğunu (`isler` tablosu) işler. `isci_rw` rolüyle (`DATABASE_URL_WORKER`) bağlanır. Port yayını yok, read-only FS |
| `postgres` | postgres:16.6-alpine | Volume `postgres_data`. Yalnızca dahili ağda, port yayını yok |
| `redis` | redis:7.4-alpine | Şifreli, AOF açık. Yalnızca dahili ağda |

Migration uygulama başlangıcında otomatik çalışmaz. Şema değişikliği her zaman `migrate` servisi üzerinden yapılır.

Sertleştirme: tüm servislerde `no-new-privileges:true` ve `cap_drop: ALL` vardır. Eklenen capability'ler yalnızca imajın çalışması için gerekenlerdir: postgres `CHOWN, DAC_OVERRIDE, FOWNER, SETGID, SETUID`; redis `SETGID, SETUID`; caddy `NET_BIND_SERVICE` (80/443 için).

### Veritabanı rolleri

- `erp` (POSTGRES_USER, superuser/owner): migration'ları çalıştırır (`DATABASE_URL`). Yalnızca `migrate` servisinde bulunur.
- `app_rw` (NOBYPASSRLS, NOSUPERUSER): uygulamanın bağlandığı rol (`DATABASE_URL_APP`). RLS politikaları bu rol için geçerlidir.
- `app_rw` rolü `0001_initial` migration'ı içinde `APP_DB_PASSWORD` değeriyle oluşturulur. Rol bir kez oluşturulduktan sonra migration parolayı güncellemez. Parolayı değiştirmek için:

  ```sql
  ALTER ROLE app_rw PASSWORD 'yeni-parola';
  ```

  ve `deploy/.env` içindeki `APP_DB_PASSWORD` değerini aynı yapın, ardından `docker compose ... up -d backend`.

- `isci_rw` (NOBYPASSRLS, NOSUPERUSER): worker'ın bağlandığı rol (`DATABASE_URL_WORKER`). İş kuyruğunun `is_al` ve `is_bitir` fonksiyonlarına yalnızca bu rol yetkilidir; `app_rw` bu yetkiye sahip değildir. Rolü `0062_isci_rolu` migration'ı `ISCI_DB_PASSWORD` değeriyle oluşturur ve parolası da aynı şekilde kilitlidir. Parolayı değiştirmek için `ALTER ROLE isci_rw PASSWORD '...'` çalıştırın, `deploy/.env` içindeki `ISCI_DB_PASSWORD` değerini eşitleyin ve `docker compose ... up -d worker` komutunu verin.

## İlk kurulum

Gereksinimler: Docker Engine 24+, Compose v2, 80/443 portları açık, alan adının A kaydı sunucuya yönlendirilmiş.

```bash
cd /opt/turkiye-erp
cp deploy/.env.example deploy/.env
# deploy/.env içindeki tüm REPLACE_WITH_* değerlerini doldurun
#   JWT_SECRET: python3 -c "import secrets;print(secrets.token_urlsafe(48))"
#   Parolalar URL içinde kullanıldığı için yalnızca URL-safe karakter içermeli.

docker compose -f deploy/docker-compose.prod.yml config --quiet   # değişken eksikliğini doğrular
docker compose -f deploy/docker-compose.prod.yml build
docker compose -f deploy/docker-compose.prod.yml up -d postgres redis
docker compose -f deploy/docker-compose.prod.yml run --rm migrate  # opsiyonel, up da çalıştırır
docker compose -f deploy/docker-compose.prod.yml up -d
docker compose -f deploy/docker-compose.prod.yml ps
docker compose -f deploy/docker-compose.prod.yml logs -f migrate
```

Sağlık kontrolü: backend'in `/health` ucu (kök yol, `/api` altında değil) Caddy üzerinden `https://${DOMAIN}/health` adresinden de erişilebilir (Caddyfile bu yolu backend'e yönlendirir). Konteyner içinden kontrol için:

```bash
docker compose -f deploy/docker-compose.prod.yml exec backend python -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8000/health').read())"
```

## Güncelleme (yeni sürüm)

Sıra önemlidir: önce yedek, sonra imaj, sonra migration, en son servisler.

```bash
cd /opt/turkiye-erp
deploy/backup.sh                                              # güncellemeden önce yedek
git pull
docker compose -f deploy/docker-compose.prod.yml build
docker compose -f deploy/docker-compose.prod.yml run --rm migrate
docker compose -f deploy/docker-compose.prod.yml up -d backend worker
docker compose -f deploy/docker-compose.prod.yml up -d frontend caddy
docker compose -f deploy/docker-compose.prod.yml ps
```

`migrate` çalışır çalışmaz eski `backend` ve `worker` hâlâ çalışıyor olabilir; bu nedenle yeni migration eski kodla birlikte bir süre çalışabilmelidir (kolon/tablo ekleme gibi geriye uyumlu değişiklikler). Kolon veya tablo silme, yeniden adlandırma gibi geriye uyumsuz değişiklikler için bakım penceresi açın: `worker`, `backend`, `frontend` ve `caddy` servislerini durdurun (`stop worker backend frontend caddy`), migration'ı çalıştırın, ardından yeni sürümü başlatın.

## Yapılandırma notları

- `NEXT_PUBLIC_API_URL` Next.js'te derleme zamanında gömülür. Frontend imajı `https://${DOMAIN}` değeriyle derlenir. Alan adı değişirse frontend imajını yeniden derleyin (`build`).
- `CORS_ORIGINS` ve `FRONTEND_BASE_URL` `DOMAIN` değerinden türetilir.
- `TRUSTED_PROXY_COUNT=1` sabittir (Caddy tek ön proxy). Caddy istemci IP'sini `X-Forwarded-For` sonuna ekler; uygulama bu değeri oran sınırlama için kullanır. Caddy dışında bir proxy eklenirse bu değer güncellenmelidir.
- `TRUSTED_PROXIES` (varsayılan `["10.250.10.0/24"]`): `X-Forwarded-For` başlığına yalnızca bu CIDR listesinden bağlanan istekler için güvenilir. Değer Caddy'nin bulunduğu konteyner ağının CIDR'idir. Compose dosyası `erp` ağını `10.250.10.0/24` olarak sabitler (`networks.erp.ipam`), böylece Caddy'nin IP'si her zaman bu aralıktadır. Değer JSON dizisi olarak yazılır (`TRUSTED_PROXIES=["10.250.10.0/24"]`). Ağ aralığı değişirse `ipam` ve `TRUSTED_PROXIES` birlikte güncellenmelidir; aksi halde Caddy'den gelen istekler güvenilmez sayılır ve oran sınırlama tüm istekleri Caddy'nin IP'si üzerinden sayar. Boş bırakılırsa uygulama 127.0.0.0/8, ::1, 10.0.0.0/8, 172.16.0.0/12 ve 192.168.0.0/16 aralıklarını güvenilir kabul eder (daha gevşek).
- `TOTP_ENC_KEY` zorunludur ve en az 32 karakter olmalıdır. İki faktörlü doğrulama (TOTP) gizlerini bu anahtarla şifreler. `JWT_SECRET`'tan ayrı tutulur: JWT_SECRET değiştirilip tüm oturumlar geçersiz kılındığında 2FA kayıtları bozulmaz. Uygulama anahtar tanımlı değilse `JWT_SECRET` değerine geri döner; compose dosyası bu anahtarı zorunlu kıldığı için prod'da bu geri dönüş kullanılmaz. Dikkat: `TOTP_ENC_KEY` kayıt sonrasında değiştirilirse mevcut 2FA gizleri çözülemez hale gelir ve ilgili kullanıcıların 2FA'sı sıfırlanmalıdır. Veritabanı yedeklerindeki 2FA gizleri bu anahtarla açıldığı için anahtarın bir kopyasını veritabanı yedeğinden ayrı, güvenli bir yerde saklayın.
- `SUPPORT_EMAIL` (opsiyonel): Firmaların destek talebi açtığında bildirim gönderilecek adres. Boş bırakılırsa bildirim gönderilmez. `EMAIL_BACKEND=smtp` ile birlikte anlamlıdır.
- `ABONELIK_UCRETSIZ_FIYAT`, `ABONELIK_BASLANGIC_FIYAT`, `ABONELIK_PROFESYONEL_FIYAT`, `ABONELIK_MUSAVIR_PAKETI_FIYAT`, `ABONELIK_PARA_BIRIMI`: plan fiyatları (`backend/app/modules/abonelik/planlar.py`). Varsayılanlar sırasıyla `0.00`, `500.00`, `1500.00`, `1000.00` ve `TRY`. Değerler backend başladığında okunup önbelleğe alınır; fiyat değiştiğinde yalnızca `docker compose ... up -d backend` yeterlidir, imajın yeniden derlenmesi gerekmez.
- `EMAIL_BACKEND=console` üretimde reddedilir. `smtp` seçildiğinde `SMTP_HOST` ve `SMTP_FROM` zorunludur.
- Secret'lar `deploy/.env` dosyasında tutulur ve git'e eklenmez (`.gitignore` içinde `.env` vardır; `deploy/.env` için de kontrol edin). Compose `environment` alanına yazıldıkları için `docker inspect` ile okunabilirler. Daha sıkı bir ortam için Docker secrets veya bir secret manager kullanın; uygulama `*_FILE` desteklemez.

## E-posta (SMTP zorunluluğu)

Üretimde `EMAIL_BACKEND=smtp` olmalıdır. E-posta doğrulama bağlantıları ve worker kuyruğundaki e-posta işleri SMTP üzerinden gönderilir.

- `EMAIL_BACKEND=console` üretimde reddedilir (`APP_ENV=production`). `disabled` seçilirse e-posta akışları çalışmaz.
- `EMAIL_BACKEND=smtp` iken `SMTP_HOST` ve `SMTP_FROM` boş olamaz; değer yoksa backend ve worker başlamaz.
- `SMTP_FROM` alan adı için DNS kayıtları tanımlanmalıdır:
  - SPF: TXT kaydı; SMTP sağlayıcının gönderici sunucularını listeler (ör. `v=spf1 include:<saglayici> -all`).
  - DKIM: sağlayıcının panelinde üretilen anahtarın TXT veya CNAME kaydı.
  - DMARC (önerilen): `_dmarc` TXT kaydı. Önce `p=none` ile raporla, sonra `quarantine`'a geç.
- Kurulum sonrası bir test e-postası gönderin ve gelen kutusunda "orijinali göster" ile SPF ve DKIM sonuçlarının `PASS` olduğunu doğrulayın.

## İmaj boyutları

Yerel ölçümler (sıkıştırılmamış `docker images` boyutu):

| İmaj | Önce | Sonra |
|---|---|---|
| `turkiye-erp-frontend` | 714 MB | 299 MB |
| `turkiye-erp-backend` | 303 MB | 291 MB |

Backend farkı (yaklaşık 12 MB) yalnızca pytest ve pytest-asyncio paketlerinin imajdan çıkmasından gelir. Boyutun büyük kısmı Python tabanı ve `lxml`, `reportlab`, `openpyxl` gibi çalışma zamanı bağımlılıklarıdır.

## Yedekleme

`deploy/backup.sh` çalışan `postgres` konteynerinden `pg_dump --format=custom --compress=9` alır, `pg_restore --list` ile bütünlüğünü doğrular ve `BACKUP_DIR` (varsayılan `/var/backups/turkiye-erp`) içine yazar. `RETENTION_DAYS` (varsayılan 30) gününden eski `erp-*.dump` ve `erp-*.dump.age` dosyalarını siler.

### Şifreleme (age)

`YEDEK_SIFRELEME_ALICI` bir age public key'i (`age1...`) olarak tanımlanırsa yedek `erp-YYYYMMDD-HHMMSS.dump.age` olarak yazılır. Tanımlı değilse script uyarı basar ve yedeği şifresiz alır.

- Anahtar çifti sunucuda üretilmez. Yerel makinede: `age-keygen -o erp-yedek.key`. Public key sunucudaki yapılandırmaya girer; özel anahtar dosyası sunucu dışında (parola yöneticisi gibi) saklanır.
- Özel anahtar olmadan şifreli yedek açılamaz. Anahtarı kaybetmek yedekleri kaybetmek demektir.
- Geri yükleme ve test için özel anahtar dosyasının yolu `YEDEK_AGE_ANAHTAR` ile verilir.
- Host'ta `age` ve `rclone` kurulu olmalıdır.

`backup.sh` ve `yedek_disari.sh` `deploy/.env` dosyasını okumaz; değişkenleri cron ortamından alır. Değişkenler root'a ait, 600 izinli ayrı bir dosyada tutulur:

```bash
# /etc/turkiye-erp-yedek.env (chmod 600, root)
YEDEK_SIFRELEME_ALICI=age1...
RCLONE_HEDEF=<rclone-uzak-adi>:erp-yedek
```

### Off-site kopya (yedek_disari.sh)

Sunucu kaybında sunucudaki yedekler de kaybolur. `yedek_disari.sh` en son yedeği `RCLONE_HEDEF` ile tanımlanan uzak hedefe `rclone copy` ile kopyalar, sonra hedefte `RCLONE_SAKLAMA_GUN` (varsayılan 30) günden eski `erp-*.dump` ve `erp-*.dump.age` dosyalarını siler. `RCLONE_HEDEF` tanımlı değilse script hata verir. Uzak hedef önce `rclone config` ile tanımlanmalıdır.

### Cron

Günlük yedek ve off-site kopya (kök kullanıcı):

```cron
15 2 * * * bash -c 'set -a; . /etc/turkiye-erp-yedek.env; set +a; /opt/turkiye-erp/deploy/backup.sh && /opt/turkiye-erp/deploy/yedek_disari.sh' >> /var/log/erp-backup.log 2>&1
```

### Geri yükleme

```bash
YEDEK_AGE_ANAHTAR=/root/erp-yedek.key deploy/restore.sh /var/backups/turkiye-erp/erp-YYYYMMDD-HHMMSS.dump.age
```

`restore.sh` onay ister (`EVET`), `worker`, `backend`, `frontend` ve `caddy` servislerini durdurur (worker durdurulmazsa geri yükleme sırasında kuyruk işi veritabanına yazabilir), `pg_restore --clean --if-exists` çalıştırır ve servisleri yeniden başlatır. `.dump` dosyalarında `YEDEK_AGE_ANAHTAR` gerekmez. Şifreli dump'ı açmak için dosya `age -d` ile stream olarak çözülür; düz metin kopyası diske yazılmaz.

Geri yükleme testi (`deploy/restore_test.sh`) en son yedeği ağ-izole geçici bir postgres konteynerine yükler ve tablo satır sayılarını yazar; üretim veritabanına dokunmaz. Şifreli yedekler için `YEDEK_AGE_ANAHTAR` gerekir. Yedeklerin açılabildiğini düzenli olarak (ör. haftada bir) bu testle doğrulayın.

### PITR (nokta-zaman geri dönüşü) önerisi

Günlük dump'ın RPO'su 24 saattir. Müşteri verisi (mali kayıt, fatura, muhasebe) için bu genellikle yetersizdir. Öneri: PostgreSQL'i yönetilen bir hizmette çalıştırın (AWS RDS / Aurora PostgreSQL, Google Cloud SQL, Azure Database for PostgreSQL veya Türkiye'deki bir yerel bulut sağlayıcısı) ve PITR (WAL arşivleme) özelliğini etkinleştirin. Bu durumda:

- `postgres` servisini compose'tan çıkarın, `DATABASE_URL` ve `DATABASE_URL_APP` değerlerini yönetilen örneğe yönlendirin.
- Yönetilen hizmette `app_rw` rolünü migration ile aynı şekilde oluşturulmuş tutun. Migration'ı owner rolüyle çalıştırmaya devam edin.
- `backup.sh` yine de ek bir mantıksal yedek olarak tutulabilir; PITR'ın yerini tutmaz.

## Bilinen eksikler ve uygulama tarafında yapılacaklar

- `frontend`: `next.config.ts` içinde `output: "standalone"` açıktır. Runtime imajı yalnızca `.next/standalone`, `.next/static` ve `public` içerir; `next start` ve tam `node_modules` kullanılmaz.
- `backend` runtime imajı yalnızca `requirements.txt` (prod) bağımlılıklarını içerir. Test bağımlılıkları (pytest, pytest-asyncio) `backend/requirements-dev.txt` dosyasındadır ve imaja girmez (`.dockerignore` ayrıca `tests/` ve `pytest.ini` dosyalarını dışlar). `saxonche` testte `importorskip` ile isteğe bağlıdır ve hiçbir requirements dosyasında yoktur; UBL Schematron testi CI'da atlanır.
- Playwright: `frontend/playwright.config.ts` `PLAYWRIGHT_CHROMIUM_EXECUTABLE` ortam değişkenini okur; tanımlı değilse Playwright'ın kendi Chromium'unu kullanır. Taban adres `E2E_BASE_URL` ile belirlenir.
- Redis imajı, komutu `sh -c` ile başlatıldığı için imajın kullanıcı geçişini (`docker-entrypoint`) kullanmaz ve `redis-server` root olarak çalışır. Kullanıcı değişikliği mevcut `redis_data` volume'ünün sahipliğini de değiştirir; ayrı bir bakım işi olarak planlanmalıdır.
- `worker` konteyneri `JWT_SECRET` ister. Nedeni: `Settings.jwt_secret` zorunlu bir alandır ve iş kuyruğu bağlantısı `get_settings()` çağırır. Worker için ayrı bir secret tanımlanmaz; backend ile aynı değer kullanılır.
- `SENTRY_DSN` `deploy/.env.example` içinde yer alır, ancak compose dosyası bunu backend'e aktarmaz; hata izleme henüz bağlı değildir.
- Dış erişim: Caddy `/api/*` ve `/health` isteklerini backend'e, geri kalan her isteği frontend'e yönlendirir. `/health` dışarıdan erişilebilirdir; dış izleme için bu uç kullanılabilir.
- Frontend sağlık kontrolü `/` ucuna yapılır (5xx dönmediği sürece sağlıklı sayılır).

## Günlük işletim

Havale/EFT onayı, destek talebi yanıtlama ve günlük kontrol listesi için [operasyon.md](operasyon.md) dosyasına bakın.

## Yerel prova (Caddyfile.local)

Aşağıdaki `!override` etiketi Docker Compose v2.24 veya üzeri gerektirir.

`deploy/Caddyfile.local` yalnızca yerel HTTP testi içindir (`:80`, TLS yok, her host adını kabul eder). Production'da kullanılmaz. Compose dosyasının tamamını kopyalamadan tam yığını farklı bir proje adı ve porta kaldırmak için şu dosyaları test dizininde (repo dışında) hazırlayın:

```yaml
# override.yml
services:
  caddy:
    ports: !override
      - "127.0.0.1:18080:80"
    volumes: !override
      - /opt/turkiye-erp/deploy/Caddyfile.local:/etc/caddy/Caddyfile:ro
      - caddy_data:/data
      - caddy_config:/config
```

```bash
docker compose --env-file test.env -p erp-prodtest \
  -f deploy/docker-compose.prod.yml -f override.yml up -d postgres redis
docker compose --env-file test.env -p erp-prodtest \
  -f deploy/docker-compose.prod.yml -f override.yml run --rm migrate
docker compose --env-file test.env -p erp-prodtest \
  -f deploy/docker-compose.prod.yml -f override.yml up -d --build
curl -i http://127.0.0.1:18080/login
docker compose --env-file test.env -p erp-prodtest \
  -f deploy/docker-compose.prod.yml -f override.yml down -v
```

`test.env` için `DOMAIN=127.0.0.1:18080` ve diğer zorunlu değişkenleri verin. `down -v` test verisini ve volume'leri siler; gerçek sunucuda çalıştırmayın. Proje adı (`-p`) ve portlar, çalışan diğer konteynerlerle çakışmasın diye ayrı seçilmelidir.

## CI

- `backend` job'ı bağımlılık denetimi çalıştırır: `pip-audit -r requirements.txt`. Bilinen bir zafiyet bulunursa job başarısız olur.
- `frontend` job'ı `npm audit --audit-level=high --omit=dev` çalıştırır: yalnız üretim bağımlılıkları, high ve üzeri seviye.

`.github/workflows/ci.yml`:

- `backend`: Postgres 16 servisi, `pip install -r requirements-dev.txt`, `alembic upgrade heads`, `pytest`.
- `frontend`: `npm ci`, `npx tsc --noEmit`, `npx next build`.
- `docker-images`: iki imajı derler, `docker compose config` ile prod compose dosyasını doğrular (yayın yapmaz). `TOTP_ENC_KEY` dahil zorunlu değişkenler CI'da sahte değerlerle verilir.
- `e2e`: `E2E_ENABLED=true` repo değişkeni ayarlıysa veya `workflow_dispatch` ile çalışır. Backend'i `EMAIL_BACKEND=console`, `APP_ENV=development`, `RATE_LIMIT_ENABLED=false` ile başlatır; stdout/stderr `$RUNNER_TEMP/backend.log` dosyasına yazılır. Müşavir e-posta doğrulama testi doğrulama bağlantısını bu dosyadan okur (`E2E_EMAIL_LOG`). Frontend `output: "standalone"` çıktısından `node .next/standalone/server.js` ile başlatılır. Playwright `E2E_BASE_URL=http://localhost:3100` ve `E2E_API_URL=http://localhost:8002` ile çalışır. Başarısız olursa test sonuçları ve iki log dosyası artifact olarak yüklenir.
