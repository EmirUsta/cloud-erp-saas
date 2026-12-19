# Operasyon kılavuzu

Bu belge üretim sunucusunda (`/opt/turkiye-erp`) günlük ekip işlerini anlatır: havale/EFT ödeme onayı, destek talebi yanıtlama ve günlük kontrol listesi. Kurulum ve güncelleme için [deploy.md](deploy.md) dosyasına bakın.

Tüm komutlar sunucuda `/opt/turkiye-erp` dizininden çalıştırılır. Aşağıdaki örneklerde kısaltma kullanılır:

```bash
DC="docker compose -f deploy/docker-compose.prod.yml"
```

Yönetim komutları `backend` konteynerinin içinde çalışır ve veritabanına backend'in kendi bağlantısıyla erişir. Komutlar JSON çıktısı verir. Bilinen hatalarda (bulunamadı, geçersiz durum, geçersiz argüman) `Hata: ...` mesajı stderr'e yazılır ve çıkış kodu 1 olur.

## Havale/EFT ödeme onayı

Firma, aboneliği için yaptığı havale/EFT ödemesini uygulamada bildirir. Bildirim `bekliyor` durumunda kalır ve paket ancak ekip onayıyla aktif olur.

### Adımlar

1. Bekleyen bildirimleri listele. Çıktıdaki `id` (bildirim), `tenant_id` (firma), `tutar`, `gonderen_ad`, `dekont_no` ve `donem` alanlarını not al:

   ```bash
   $DC exec backend python -m app.modules.destek.yonetim odeme-listele
   ```

2. Banka hesabında aynı tutarın, gönderen adının ve (varsa) dekont numarasının bulunduğunu kontrol et. Eşleşme yoksa onaylama.

3. Eşleşiyorsa onayla. Karar notu isteğe bağlıdır, ama ödeme referansını (ör. banka dekont no) not olarak yazmak denetim izi için faydalıdır:

   ```bash
   $DC exec backend python -m app.modules.destek.yonetim odeme-onayla <bildirim-id> --tenant-id <firma-id> --not "Dekont 123456, 2026-10-12 tarihli EFT"
   ```

   `--tenant-id` verilmezse komut bildirimi tüm firmalarda arar. Birden fazla firma olduğunda `--tenant-id` vermek hem hızlıdır hem de yanlış firmaya işlem yapma riskini azaltır.

4. Eşleşmiyorsa reddet. Karar notu zorunludur ve en fazla 255 karakter olabilir. Reddetme paketi değiştirmez:

   ```bash
   $DC exec backend python -m app.modules.destek.yonetim odeme-reddet <bildirim-id> --tenant-id <firma-id> --not "Banka hesabında tutar görünmüyor"
   ```

5. Kontrol: işlem sonrası `odeme-listele` çıktısında bildirimin kalmadığını doğrula.

### Komut özeti

| Komut | Argümanlar | Açıklama |
|---|---|---|
| `odeme-listele` | yok | Tüm firmaların `bekliyor` durumundaki bildirimleri |
| `odeme-onayla` | `<id>`, `[--tenant-id]`, `[--not]` | Bildirimi onaylar, firmanın paketini aktif eder |
| `odeme-reddet` | `<id>`, `[--tenant-id]`, `--not` (zorunlu, en fazla 255 karakter) | Bildirimi reddeder, paket değişmez |

## Destek talebi yanıtlama

Destek talepleri firma bazlıdır. Tüm komutlar `--tenant-id` ister. Firma kimliğini (`tenant_id`) ödeme bildirimi listesinden ya da veritabanındaki `tenants` tablosundan alabilirsin.

### Adımlar

1. Firmanın talepleri (isteğe bağlı durum filtresi: `acik`, `yanitlandi`, `kapali`):

   ```bash
   $DC exec backend python -m app.modules.destek.yonetim listele --tenant-id <firma-id> --durum acik --limit 50
   ```

2. Talebi ve mesaj geçmişini oku:

   ```bash
   $DC exec backend python -m app.modules.destek.yonetim goster --tenant-id <firma-id> --talep-id <talep-id>
   ```

3. Yanıt yaz. Talebin durumu `yanitlandi` olur:

   ```bash
   $DC exec backend python -m app.modules.destek.yonetim yanitla --tenant-id <firma-id> --talep-id <talep-id> --metin "Merhaba, sorun ... tarihinde giderildi."
   ```

4. Sorun çözüldüyse talebi kapat. Durum `kapali` olur:

   ```bash
   $DC exec backend python -m app.modules.destek.yonetim kapat --tenant-id <firma-id> --talep-id <talep-id>
   ```

### Komut özeti

| Komut | Argümanlar | Açıklama |
|---|---|---|
| `listele` | `--tenant-id` (zorunlu), `[--durum]`, `[--limit]` (varsayılan 50) | Firmanın talepleri |
| `goster` | `--tenant-id`, `--talep-id` | Talep ve mesajları |
| `yanitla` | `--tenant-id`, `--talep-id`, `--metin` | Destek yanıtı ekler, durum `yanitlandi` |
| `kapat` | `--tenant-id`, `--talep-id` | Talebi kapatır, durum `kapali` |

## Günlük kontrol listesi

Her gün sabah şu adımları yap:

1. Yedek alındı mı. Son satırlarda `yedek alindi` ve `off-site kopya tamamlandi` görünmeli:

   ```bash
   tail -n 20 /var/log/erp-backup.log
   ls -lh /var/backups/turkiye-erp | tail -n 5
   ```

   Son yedek bugünün tarihiyle `.dump.age` uzantılı olmalı. Düz `.dump` görünüyorsa şifreleme tanımlı değildir; `/etc/turkiye-erp-yedek.env` dosyasını kontrol et.

2. Worker logu. Son 24 saatte iş turu hatası olup olmadığına bak. `iş turu başarısız` satırı her hatada yazılır:

   ```bash
   $DC logs --since 24h worker | grep -E "iş turu başarısız|Traceback|ERROR" | tail -n 50
   ```

   Worker'ın çalışıyor olduğunu da doğrula: `$DC ps worker` çıktısında `running` ve sağlıklı olmalı. Log tamamen sessizse worker'ın işlem yapmadığını (boş kuyruk) ya da durduğunu ayırt etmek için `$DC logs --tail 20 worker` çıktısına bak.

3. Kuyrukta kalıcı hata. `durum = 'hata'` olan işler, yeniden deneme hakkı tükenmiş ve başarısız kalmış işlerdir:

   ```bash
   $DC exec -T postgres psql -U erp -d erp -c "SELECT id, tenant_id, tip, deneme, son_hata, guncelleme FROM isler WHERE durum = 'hata' ORDER BY guncelleme DESC LIMIT 50;"
   ```

   Sorgu boş dönerse sorun yoktur. Kayıt döndüyse `son_hata` alanını oku ve nedenini anla. Neden giderilmeden kaydı yeniden denemeye alma; aynı hata tekrar edecek ve yan etki (ör. e-posta) yinelenebilir.

4. Konteyner durumu. Tüm servisler çalışıyor ve sağlıklı olmalı:

   ```bash
   $DC ps
   curl -fsS https://<DOMAIN>/health
   ```

5. Bekleyen işler. `odeme-listele` çıktısındaki bildirimleri aynı gün içinde karara bağla. Açık destek talepleri için firma bazında `listele --durum acik` ile yanıt gereken talepleri kontrol et.

6. Disk alanı. Yedekler yerel diskte birikir; disk doluluğunu kontrol et:

   ```bash
   df -h /var/backups
   ```

### Haftalık

- Geri yükleme testi. Son yedeğin açılabildiğini ve tablo satır sayılarının beklendiği gibi olduğunu doğrula. Şifreli yedekler için `YEDEK_AGE_ANAHTAR` tanımlı olmalıdır:

  ```bash
  set -a; . /etc/turkiye-erp-yedek.env; set +a
  YEDEK_AGE_ANAHTAR=/root/erp-yedek.key deploy/restore_test.sh
  ```

  Test konteyneri her durumda silinir ve üretim verisine dokunmaz.
