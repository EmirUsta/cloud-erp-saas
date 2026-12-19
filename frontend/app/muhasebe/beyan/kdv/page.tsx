'use client';

import { FormEvent, Suspense, useEffect, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { Alert, Button, Card, Field, Input, Select, Stat } from '@/components/ui';
import { useOturumKontrol } from '@/app/muhasebe/rapor/RaporOrtak';
import {
  AltBaslik,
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
  KdvBeyanOzeti,
  decimalNormalize,
  kdvGetir,
  kdvIndir,
  oncekiAy,
  pozitifMi,
  sorguOku,
  tamSayiMi,
} from '@/lib/beyan';
import type { RaporFormat } from '@/lib/muhasebe-rapor';
import { sorguMetni, tarihGoster, tutarGoster } from '@/lib/muhasebe-rapor';

const SAYFA_YOLU = '/muhasebe/beyan/kdv';
const YIL_MIN = 2000;
const YIL_MAX = 2100;

function KdvBeyanIcerik() {
  useOturumKontrol();
  const router = useRouter();
  const params = useSearchParams();

  const yilGirdi = params.get('yil') ?? '';
  const ayGirdi = params.get('ay') ?? '';
  const oncekiGirdi = params.get('onceki') ?? '';

  const [varsayilanDonem] = useState(() => oncekiAy(new Date()));
  const donemGecerli = tamSayiMi(yilGirdi, YIL_MIN, YIL_MAX) && tamSayiMi(ayGirdi, 1, 12);
  const yilEtkin = donemGecerli ? yilGirdi : String(varsayilanDonem.yil);
  const ayEtkin = donemGecerli ? ayGirdi : String(varsayilanDonem.ay);
  const sorguAnahtari = sorguMetni({ yil: yilEtkin, ay: ayEtkin, onceki: oncekiGirdi });
  const sorgu = sorguOku(sorguAnahtari);
  const oncekiHatali = decimalNormalize(oncekiGirdi) === null;

  const [formHata, setFormHata] = useState('');
  const [indirmeHata, setIndirmeHata] = useState('');
  const [indiriliyor, setIndiriliyor] = useState(false);
  const [yenile, setYenile] = useState(0);
  const [sonuc, setSonuc] = useState<{
    anahtar: string;
    rapor?: KdvBeyanOzeti;
    hata?: string;
  } | null>(null);

  const aktifAnahtar = `${sorguAnahtari}#${yenile}`;
  const sonucGuncel = sonuc?.anahtar === aktifAnahtar ? sonuc : null;
  const yukleniyor = !sonucGuncel;
  const hata = sonucGuncel?.hata ?? '';

  useEffect(() => {
    const aktif = sorguOku(sorguAnahtari);
    if (!aktif) return;
    let iptal = false;
    kdvGetir(aktif)
      .then((veri) => {
        if (!iptal) setSonuc({ anahtar: aktifAnahtar, rapor: veri });
      })
      .catch((err: unknown) => {
        if (!iptal) {
          setSonuc({
            anahtar: aktifAnahtar,
            hata: err instanceof Error ? err.message : 'KDV beyan özeti alınamadı',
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
    const onceki = decimalNormalize(String(fd.get('onceki') ?? ''));

    if (!tamSayiMi(yil, YIL_MIN, YIL_MAX)) {
      setFormHata(`Yıl ${YIL_MIN}–${YIL_MAX} arasında olmalı`);
      return;
    }
    if (!tamSayiMi(ay, 1, 12)) {
      setFormHata('Geçerli bir ay seçin');
      return;
    }
    if (onceki === null) {
      setFormHata('Önceki dönem devri 0 veya pozitif bir tutar olmalı (örn. 1250,75)');
      return;
    }
    setFormHata('');
    const q = sorguMetni({ yil: String(Number(yil)), ay: String(Number(ay)), onceki });
    if (q === sorguAnahtari) setYenile((n) => n + 1);
    router.push(`${SAYFA_YOLU}?${q}`);
  };

  const indir = async (format: RaporFormat) => {
    if (!sorgu) return;
    setIndirmeHata('');
    setIndiriliyor(true);
    try {
      await kdvIndir(sorgu, format);
    } catch (err) {
      setIndirmeHata(err instanceof Error ? err.message : 'Dosya indirilemedi');
    } finally {
      setIndiriliyor(false);
    }
  };

  const gosterilenRapor = sorgu ? (sonucGuncel?.rapor ?? null) : null;
  const odenecekPozitif = gosterilenRapor ? pozitifMi(gosterilenRapor.ozet.odenecek_kdv) : false;

  return (
    <RaporSayfasi
      baslik="KDV Beyan Hazırlık"
      aciklama="Seçilen döneme ait KDV beyanname hazırlık özeti. Tutarlar sunucu hesabıdır."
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
            defaultValue={yilEtkin}
            required
          />
        </Field>
        <Field etiket="Ay" className="sm:w-44">
          <Select name="ay" defaultValue={ayEtkin} required>
            <option value="">Seçin</option>
            {AYLAR.map((ad, i) => (
              <option key={ad} value={String(i + 1)}>
                {ad}
              </option>
            ))}
          </Select>
        </Field>
        <Field etiket="Önceki dönemden devreden KDV (isteğe bağlı)" ipucu="Örn. 1250,75" className="sm:w-64">
          <Input name="onceki" type="text" inputMode="decimal" placeholder="0,00" defaultValue={oncekiGirdi} />
        </Field>
      </FiltreFormu>

      {formHata && <HataKutusu mesaj={formHata} />}
      {oncekiHatali && <HataKutusu mesaj="Önceki dönem devri geçersiz: 0 veya pozitif bir tutar girin" />}
      {hata && <HataKutusu mesaj={hata} />}
      {indirmeHata && <HataKutusu mesaj={indirmeHata} />}

      {sorgu && yukleniyor && !hata && <YukleniyorKutusu etiket="KDV beyan özeti yükleniyor" />}

      {gosterilenRapor && (
        <>
          <Alert tonu="uyari" baslik="Bilgi">
            {gosterilenRapor.bilgi}
          </Alert>

          <div className="flex flex-wrap items-center justify-between gap-4">
            <p className="text-base text-ink-700">
              Dönem: {AYLAR[gosterilenRapor.ay - 1]} {gosterilenRapor.yil} (
              {tarihGoster(gosterilenRapor.donem_baslangic)} – {tarihGoster(gosterilenRapor.donem_bitis)})
            </p>
            <IndirButonlari onIndir={indir} disabled={indiriliyor} />
          </div>

          <Card baslik="1. Satışlar (KDV oranlarına göre)">
            <KayitTablosu
              etiket="Satışlar KDV oranlarına göre"
              satirSayisi={gosterilenRapor.satis.oranlar.length}
              kolonlar={[
                { etiket: 'KDV oranı', sabit: true },
                { etiket: 'Matrah', sag: true },
                { etiket: 'KDV', sag: true },
              ]}
            >
              {gosterilenRapor.satis.oranlar.map((s) => (
                <tr key={s.kdv_orani}>
                  <RaporHucre sabit>%{s.kdv_orani}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.matrah)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.kdv)}</RaporHucre>
                </tr>
              ))}
            </KayitTablosu>
          </Card>

          <Card baslik="2. Tevkifatlı satışlar">
            <KayitTablosu
              etiket="Tevkifatlı satışlar"
              satirSayisi={gosterilenRapor.satis.tevkifatlar.length}
              kolonlar={[
                { etiket: 'Tevkifat kodu', sabit: true },
                { etiket: 'Oran' },
                { etiket: 'Satır', sag: true },
                { etiket: 'Matrah', sag: true },
                { etiket: 'Hesaplanan KDV', sag: true },
                { etiket: 'Tevkif edilen', sag: true },
                { etiket: 'Beyan edilecek', sag: true },
              ]}
            >
              {gosterilenRapor.satis.tevkifatlar.map((t, i) => (
                <tr key={`${t.tevkifat_kodu ?? 'yok'}-${i}`}>
                  <RaporHucre sabit mono>{t.tevkifat_kodu ?? '-'}</RaporHucre>
                  <RaporHucre>{t.pay}/{t.payda}</RaporHucre>
                  <RaporHucre sag>{t.satir_adedi}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(t.matrah)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(t.hesaplanan_kdv)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(t.tevkif_edilen_kdv)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(t.beyan_edilecek_kdv)}</RaporHucre>
                </tr>
              ))}
            </KayitTablosu>
          </Card>

          <Card baslik="3. İstisnalı satışlar">
            <KayitTablosu
              etiket="İstisnalı satışlar"
              satirSayisi={gosterilenRapor.satis.istisnalar.length}
              kolonlar={[
                { etiket: 'İstisna kodu', sabit: true },
                { etiket: 'Satır', sag: true },
                { etiket: 'Matrah', sag: true },
              ]}
            >
              {gosterilenRapor.satis.istisnalar.map((i, idx) => (
                <tr key={`${i.istisna_kodu ?? 'yok'}-${idx}`}>
                  <RaporHucre sabit>
                    {i.istisna_kodu ? (
                      <span className="font-mono">{i.istisna_kodu}</span>
                    ) : (
                      <span className="font-semibold text-danger-700">İstisna kodu eksik</span>
                    )}
                  </RaporHucre>
                  <RaporHucre sag>{i.satir_adedi}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(i.matrah)}</RaporHucre>
                </tr>
              ))}
            </KayitTablosu>
          </Card>

          <Card baslik="4. Alışlar">
            <div className="flex flex-col gap-6">
              <div className="flex flex-col gap-3">
                <AltBaslik>KDV oranlarına göre</AltBaslik>
                <KayitTablosu
                  etiket="Alışlar KDV oranlarına göre"
                  satirSayisi={gosterilenRapor.alis.oranlar.length}
                  kolonlar={[
                    { etiket: 'KDV oranı', sabit: true },
                    { etiket: 'Matrah', sag: true },
                    { etiket: 'KDV', sag: true },
                  ]}
                >
                  {gosterilenRapor.alis.oranlar.map((a) => (
                    <tr key={a.kdv_orani}>
                      <RaporHucre sabit>%{a.kdv_orani}</RaporHucre>
                      <RaporHucre sag tutar>{tutarGoster(a.matrah)}</RaporHucre>
                      <RaporHucre sag tutar>{tutarGoster(a.kdv)}</RaporHucre>
                    </tr>
                  ))}
                </KayitTablosu>
              </div>

              <div className="flex flex-col gap-3">
                <AltBaslik>Tevkifatlı alışlar</AltBaslik>
                <KayitTablosu
                  etiket="Tevkifatlı alışlar"
                  satirSayisi={gosterilenRapor.alis.tevkifatlar.length}
                  kolonlar={[
                    { etiket: 'Tevkifat kodu', sabit: true },
                    { etiket: 'Oran' },
                    { etiket: 'Satır', sag: true },
                    { etiket: 'Matrah', sag: true },
                    { etiket: 'KDV', sag: true },
                    { etiket: 'Tevkif edilen (KDV2)', sag: true },
                    { etiket: 'İndirilecek', sag: true },
                  ]}
                >
                  {gosterilenRapor.alis.tevkifatlar.map((t, i) => (
                    <tr key={`${t.tevkifat_kodu ?? 'yok'}-${i}`}>
                      <RaporHucre sabit mono>{t.tevkifat_kodu ?? '-'}</RaporHucre>
                      <RaporHucre>{t.pay}/{t.payda}</RaporHucre>
                      <RaporHucre sag>{t.satir_adedi}</RaporHucre>
                      <RaporHucre sag tutar>{tutarGoster(t.matrah)}</RaporHucre>
                      <RaporHucre sag tutar>{tutarGoster(t.kdv)}</RaporHucre>
                      <RaporHucre sag tutar>{tutarGoster(t.tevkif_edilen_kdv)}</RaporHucre>
                      <RaporHucre sag tutar>{tutarGoster(t.indirilecek_kdv)}</RaporHucre>
                    </tr>
                  ))}
                </KayitTablosu>
              </div>
            </div>
          </Card>

          <Card baslik="5. KDV özeti">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Stat etiket="Hesaplanan KDV" deger={`${tutarGoster(gosterilenRapor.ozet.hesaplanan_kdv)} TL`} tutar />
              <Stat etiket="İndirilecek KDV" deger={`${tutarGoster(gosterilenRapor.ozet.indirilecek_kdv)} TL`} tutar />
              <Stat
                etiket="Perakende satış KDV'si"
                deger={`${tutarGoster(gosterilenRapor.ozet.perakende_satis_kdv)} TL`}
                tutar
              />
              <Stat etiket="Fark" deger={`${tutarGoster(gosterilenRapor.ozet.fark)} TL`} tutar />
              <Stat
                etiket="Önceki dönemden devreden KDV"
                deger={`${tutarGoster(gosterilenRapor.ozet.onceki_devreden_kdv)} TL`}
                tutar
              />
              {odenecekPozitif ? (
                <Stat
                  etiket="ÖDENECEK KDV"
                  deger={`${tutarGoster(gosterilenRapor.ozet.odenecek_kdv)} TL`}
                  altMetin="Ödeme yapılması gereken tutar"
                  className="ring-2 ring-danger-600"
                  tutar
                />
              ) : (
                <Stat
                  etiket="SONRAKİ DÖNEME DEVREDEN KDV"
                  deger={`${tutarGoster(gosterilenRapor.ozet.sonraki_doneme_devreden_kdv)} TL`}
                  tutar
                />
              )}
              <Stat
                etiket="Sorumlu sıfatıyla beyan edilecek tevkif edilen KDV (KDV2)"
                deger={`${tutarGoster(gosterilenRapor.ozet.sorumlu_tevkif_kdv2_bilgi)} TL`}
                tutar
              />
            </div>
          </Card>

          <Card baslik="6. Uyarılar">
            <UyariListesi uyarilar={gosterilenRapor.uyarilar} />
          </Card>
        </>
      )}
    </RaporSayfasi>
  );
}

export default function KdvBeyanPage() {
  return (
    <Suspense fallback={<YukleniyorKutusu etiket="KDV beyan özeti yükleniyor" />}>
      <KdvBeyanIcerik />
    </Suspense>
  );
}
