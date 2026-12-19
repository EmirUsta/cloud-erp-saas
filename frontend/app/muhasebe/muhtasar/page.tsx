'use client';

import { FormEvent, Suspense, useEffect, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { Alert, Button, Card, Field, Input, Select, Stat } from '@/components/ui';
import { useOturumKontrol } from '@/app/muhasebe/rapor/RaporOrtak';
import {
  FiltreFormu,
  HataKutusu,
  IndirButonlari,
  KayitTablosu,
  RaporHucre,
  RaporSayfasi,
  UyariListesi,
  YukleniyorKutusu,
} from '@/app/muhasebe/rapor/RaporKabugu';
import {
  AYLAR,
  MuhtasarOzeti,
  donemOku,
  muhtasarGetir,
  muhtasarIndir,
  tamSayiMi,
} from '@/lib/beyan';
import type { RaporFormat } from '@/lib/muhasebe-rapor';
import { sorguMetni, tarihGoster, tutarGoster } from '@/lib/muhasebe-rapor';

const SAYFA_YOLU = '/muhasebe/muhtasar';
const YIL_MIN = 2000;
const YIL_MAX = 2100;

function MuhtasarIcerik() {
  useOturumKontrol();
  const router = useRouter();
  const params = useSearchParams();

  const yilGirdi = params.get('yil') ?? '';
  const ayGirdi = params.get('ay') ?? '';
  const sorgu = donemOku(sorguMetni({ yil: yilGirdi, ay: ayGirdi }));
  const sorguAnahtari = sorguMetni({ yil: yilGirdi, ay: ayGirdi });

  const [formHata, setFormHata] = useState('');
  const [indirmeHata, setIndirmeHata] = useState('');
  const [indiriliyor, setIndiriliyor] = useState(false);
  const [yenile, setYenile] = useState(0);
  const [sonuc, setSonuc] = useState<{
    anahtar: string;
    rapor?: MuhtasarOzeti;
    hata?: string;
  } | null>(null);

  const aktifAnahtar = `${sorguAnahtari}#${yenile}`;
  const sonucGuncel = sonuc?.anahtar === aktifAnahtar ? sonuc : null;
  const yukleniyor = !sonucGuncel;
  const hata = sonucGuncel?.hata ?? '';

  useEffect(() => {
    const aktif = donemOku(sorguAnahtari);
    if (!aktif) return;
    let iptal = false;
    muhtasarGetir(aktif)
      .then((veri) => {
        if (!iptal) setSonuc({ anahtar: aktifAnahtar, rapor: veri });
      })
      .catch((err: unknown) => {
        if (!iptal) {
          setSonuc({
            anahtar: aktifAnahtar,
            hata: err instanceof Error ? err.message : 'Muhtasar özeti alınamadı',
          });
        }
      });
    return () => {
      iptal = true;
    };
  }, [sorguAnahtari, aktifAnahtar]);

  const gonder = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const yil = String(fd.get('yil') ?? '').trim();
    const ay = String(fd.get('ay') ?? '').trim();

    if (!tamSayiMi(yil, YIL_MIN, YIL_MAX)) {
      setFormHata(`Yıl ${YIL_MIN}–${YIL_MAX} arasında olmalı`);
      return;
    }
    if (!tamSayiMi(ay, 1, 12)) {
      setFormHata('Geçerli bir ay seçin');
      return;
    }
    setFormHata('');
    const q = sorguMetni({ yil: String(Number(yil)), ay: String(Number(ay)) });
    if (q === sorguAnahtari) setYenile((n) => n + 1);
    router.push(`${SAYFA_YOLU}?${q}`);
  };

  const indir = async (format: RaporFormat) => {
    if (!sorgu) return;
    setIndirmeHata('');
    setIndiriliyor(true);
    try {
      await muhtasarIndir(sorgu, format);
    } catch (err) {
      setIndirmeHata(err instanceof Error ? err.message : 'Dosya indirilemedi');
    } finally {
      setIndiriliyor(false);
    }
  };

  const rapor = sorgu ? (sonucGuncel?.rapor ?? null) : null;

  return (
    <RaporSayfasi
      baslik="Muhtasar ve Prim Hizmet Hazırlık"
      aciklama="Seçilen döneme ait faturalı stopaj özeti. Bordro kayıtları bu rapora dahil değildir."
    >
      <FiltreFormu
        key={sorguAnahtari}
        onSubmit={gonder}
        eylem={
          <Button type="submit" boyut="sm">
            Raporu getir
          </Button>
        }
      >
        <Field etiket="Yıl" className="sm:w-32">
          <Input
            name="yil"
            type="number"
            inputMode="numeric"
            min={YIL_MIN}
            max={YIL_MAX}
            defaultValue={yilGirdi}
            required
          />
        </Field>
        <Field etiket="Ay" className="sm:w-44">
          <Select name="ay" defaultValue={ayGirdi} required>
            <option value="">Seçin</option>
            {AYLAR.map((ad, i) => (
              <option key={ad} value={String(i + 1)}>
                {ad}
              </option>
            ))}
          </Select>
        </Field>
      </FiltreFormu>

      {formHata && <HataKutusu mesaj={formHata} />}
      {hata && <HataKutusu mesaj={hata} />}
      {indirmeHata && <HataKutusu mesaj={indirmeHata} />}

      {sorgu && yukleniyor && !hata && <YukleniyorKutusu etiket="Muhtasar özeti yükleniyor" />}

      {rapor && (
        <>
          <Alert tonu="uyari" baslik="Bilgi">
            {rapor.bilgi}
          </Alert>

          <div className="flex flex-wrap items-center justify-between gap-4">
            <p className="text-base text-ink-700">
              Dönem: {AYLAR[rapor.ay - 1]} {rapor.yil} ({tarihGoster(rapor.donem_baslangic)} –{' '}
              {tarihGoster(rapor.donem_bitis)})
            </p>
            <IndirButonlari onIndir={indir} disabled={indiriliyor} />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Stat etiket="Toplam stopaj matrahı" deger={`${tutarGoster(rapor.toplam_matrah)} TL`} tutar />
            <Stat
              etiket="Toplam kesilen vergi"
              deger={`${tutarGoster(rapor.toplam_kesilen_vergi)} TL`}
              className="ring-2 ring-danger-600"
              tutar
            />
          </div>

          <Card baslik="1. Stopaj türüne göre özet">
            <KayitTablosu
              etiket="Stopaj türüne göre özet"
              satirSayisi={rapor.ozet.length}
              kolonlar={[
                { etiket: 'Stopaj türü', sabit: true },
                { etiket: 'Dayanak' },
                { etiket: 'Oran', sag: true },
                { etiket: 'Satır', sag: true },
                { etiket: 'Matrah', sag: true },
                { etiket: 'Kesilen vergi', sag: true },
              ]}
            >
              {rapor.ozet.map((o) => (
                <tr key={`${o.stopaj_turu}-${o.oran}`}>
                  <RaporHucre sabit>{o.etiket}</RaporHucre>
                  <RaporHucre mono>{o.dayanak}</RaporHucre>
                  <RaporHucre sag>%{Number(o.oran)}</RaporHucre>
                  <RaporHucre sag>{o.satir_adedi}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(o.matrah)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(o.kesilen_vergi)}</RaporHucre>
                </tr>
              ))}
            </KayitTablosu>
          </Card>

          <Card baslik="2. Belgeler">
            <KayitTablosu
              etiket="Stopaja tabi belgeler"
              satirSayisi={rapor.belgeler.length}
              kolonlar={[
                { etiket: 'Tarih', sabit: true },
                { etiket: 'Fatura no' },
                { etiket: 'Cari' },
                { etiket: 'VKN / TCKN' },
                { etiket: 'Oran', sag: true },
                { etiket: 'Matrah', sag: true },
                { etiket: 'Kesilen vergi', sag: true },
              ]}
            >
              {rapor.belgeler.map((b, i) => (
                <tr key={`${b.fatura_id}-${i}`}>
                  <RaporHucre sabit className="whitespace-nowrap">{tarihGoster(b.tarih)}</RaporHucre>
                  <RaporHucre mono>{b.fatura_no ?? '-'}</RaporHucre>
                  <RaporHucre>{b.cari_unvan}</RaporHucre>
                  <RaporHucre mono>{b.vergi_no ?? 'EKSİK'}</RaporHucre>
                  <RaporHucre sag>%{Number(b.oran)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(b.matrah)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(b.kesilen_vergi)}</RaporHucre>
                </tr>
              ))}
            </KayitTablosu>
          </Card>

          <Card baslik="3. Uyarılar">
            <UyariListesi uyarilar={rapor.uyarilar} />
          </Card>
        </>
      )}
    </RaporSayfasi>
  );
}

export default function MuhtasarPage() {
  return (
    <Suspense fallback={<YukleniyorKutusu etiket="Muhtasar özeti yükleniyor" />}>
      <MuhtasarIcerik />
    </Suspense>
  );
}
