'use client';

import Link from 'next/link';
import { FormEvent, Suspense, useEffect, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { Button, Card, EmptyState, Field, Select, Stat } from '@/components/ui';
import { useOturumKontrol } from '@/app/muhasebe/rapor/RaporOrtak';
import {
  FiltreFormu,
  HataKutusu,
  IndirButonlari,
  RaporHucre,
  RaporSayfasi,
  RaporSekmeleri,
  RaporTablo,
  TarihAraligiAlanlari,
  YukleniyorKutusu,
} from '@/app/muhasebe/rapor/RaporKabugu';
import {
  DefterKebir,
  HesapSecenek,
  RaporFormat,
  normalBakiyeEtiketi,
  mutlakTutar,
  raporGetir,
  raporIndir,
  sorguMetni,
  tarihAraligiHatasi,
  tarihGoster,
  tarihParam,
  tutarGoster,
  yonEtiketi,
} from '@/lib/muhasebe-rapor';
import { useAnahtarliVeri } from '@/lib/useVeri';

const FORMUL_ETIKETI: Record<string, string> = {
  'borc-alacak': 'Borç − Alacak',
  'alacak-borc': 'Alacak − Borç',
};

function defterGetir(a: string): Promise<DefterKebir | null> {
  const p = new URLSearchParams(a);
  const kod = p.get('kod');
  if (!kod) return Promise.resolve(null);
  return raporGetir<DefterKebir>(`/api/muhasebe/defter-kebir/${encodeURIComponent(kod)}`, {
    baslangic: p.get('baslangic') ?? '',
    bitis: p.get('bitis') ?? '',
  });
}

function DefterKebirIcerik() {
  useOturumKontrol();
  const router = useRouter();
  const params = useSearchParams();

  const uygulananKod = params.get('kod') ?? '';
  const uygulananBaslangic = tarihParam(params.get('baslangic'));
  const uygulananBitis = tarihParam(params.get('bitis'));

  const [kod, setKod] = useState(uygulananKod);
  const [baslangic, setBaslangic] = useState(uygulananBaslangic);
  const [bitis, setBitis] = useState(uygulananBitis);

  const [hesaplar, setHesaplar] = useState<HesapSecenek[]>([]);
  const [hesapHata, setHesapHata] = useState('');

  const [formHata, setFormHata] = useState('');
  const [indirmeHata, setIndirmeHata] = useState('');
  const [indiriliyor, setIndiriliyor] = useState(false);

  const sorguAnahtari = sorguMetni({
    kod: uygulananKod,
    baslangic: uygulananBaslangic,
    bitis: uygulananBitis,
  });

  useEffect(() => {
    let iptal = false;
    raporGetir<HesapSecenek[]>('/api/muhasebe/hesaplar')
      .then((veri) => {
        if (!iptal) setHesaplar(veri);
      })
      .catch((err: unknown) => {
        if (!iptal) setHesapHata(err instanceof Error ? err.message : 'Hesap listesi alınamadı');
      });
    return () => {
      iptal = true;
    };
  }, []);

  const sonuc = useAnahtarliVeri<DefterKebir | null>(sorguAnahtari, defterGetir, 'Defter-i kebir alınamadı');
  const rapor = sonuc.veri;
  const hata = sonuc.hata;
  const yukleniyor = uygulananKod !== '' && sonuc.yukleniyor;

  const gonder = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!kod) {
      setFormHata('Lütfen bir hesap seçiniz');
      return;
    }
    const aralikHatasi = tarihAraligiHatasi(baslangic, bitis);
    if (aralikHatasi) {
      setFormHata(aralikHatasi);
      return;
    }
    setFormHata('');
    const q = sorguMetni({ kod, baslangic, bitis });
    router.push(`/muhasebe/rapor/defter-kebir?${q}`);
  };

  const indir = async (format: RaporFormat) => {
    if (!rapor) return;
    setIndirmeHata('');
    setIndiriliyor(true);
    try {
      await raporIndir(
        `/api/muhasebe/defter-kebir/${encodeURIComponent(rapor.hesap_kod)}`,
        { baslangic: uygulananBaslangic, bitis: uygulananBitis, format },
        `defter-kebir-${rapor.hesap_kod}.${format}`
      );
    } catch (err) {
      setIndirmeHata(err instanceof Error ? err.message : 'Dosya indirilemedi');
    } finally {
      setIndiriliyor(false);
    }
  };

  const secenekler = hesaplar.some((h) => h.kod === kod) || !kod
    ? hesaplar
    : [...hesaplar, { id: kod, kod, ad: '', tip: '', ust_kod: null, aktif: true, sistem: false }];

  return (
    <RaporSayfasi baslik="Defter-i Kebir" aciklama="Seçilen hesabın dönem hareketleri ve yürüyen bakiyesi.">
      <RaporSekmeleri aktif="defter-kebir" />

      <FiltreFormu
        onSubmit={gonder}
        eylem={
          <Button type="submit" boyut="sm">
            Raporu getir
          </Button>
        }
      >
        <Field etiket="Hesap" className="sm:w-80">
          <Select value={kod} onChange={(e) => setKod(e.target.value)}>
            <option value="">Hesap seçiniz</option>
            {secenekler.map((h) => (
              <option key={h.id} value={h.kod}>
                {h.ad ? `${h.kod} - ${h.ad}` : h.kod}
              </option>
            ))}
          </Select>
        </Field>
        <TarihAraligiAlanlari baslangic={baslangic} bitis={bitis} onBaslangic={setBaslangic} onBitis={setBitis} />
      </FiltreFormu>

      {hesapHata && <HataKutusu mesaj={hesapHata} />}
      {formHata && <HataKutusu mesaj={formHata} />}
      {hata && <HataKutusu mesaj={hata} />}
      {indirmeHata && <HataKutusu mesaj={indirmeHata} />}

      {!uygulananKod && !yukleniyor && (
        <EmptyState
          baslik="Bir hesap seçin"
          aciklama="Defter-i kebirini görmek için yukarıdan bir hesap seçip Raporu getir düğmesine basın."
        />
      )}

      {yukleniyor && !rapor && <YukleniyorKutusu etiket="Defter-i kebir yükleniyor" />}

      {rapor && (
        <>
          <Card
            baslik={
              <>
                <span className="font-mono">{rapor.hesap_kod}</span> {rapor.hesap_ad}
              </>
            }
            aciklama={
              <>
                Normal bakiye: {normalBakiyeEtiketi(rapor.normal_bakiye)} · Bakiye formülü:{' '}
                {FORMUL_ETIKETI[rapor.bakiye_formulu] ?? rapor.bakiye_formulu} · Dönem:{' '}
                {rapor.baslangic ? tarihGoster(rapor.baslangic) : 'Başlangıç yok'} –{' '}
                {rapor.bitis ? tarihGoster(rapor.bitis) : 'Bitiş yok'}
              </>
            }
            eylem={<IndirButonlari onIndir={indir} disabled={indiriliyor} pdf={false} />}
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Stat etiket="Açılış bakiyesi" deger={tutarGoster(mutlakTutar(rapor.acilis_bakiyesi))} altMetin={yonEtiketi(rapor.acilis_yonu)} tutar />
              <Stat etiket="Dönem borç" deger={tutarGoster(rapor.toplam_borc)} tutar />
              <Stat etiket="Dönem alacak" deger={tutarGoster(rapor.toplam_alacak)} tutar />
              <Stat etiket="Kapanış bakiyesi" deger={tutarGoster(mutlakTutar(rapor.kapanis_bakiyesi))} altMetin={yonEtiketi(rapor.kapanis_yonu)} tutar />
            </div>
          </Card>

          <RaporTablo
            etiket={`${rapor.hesap_kod} hesabı defter-i kebir hareketleri`}
            kolonlar={[
              { etiket: 'Tarih', sabit: true },
              { etiket: 'Fiş No' },
              { etiket: 'Açıklama' },
              { etiket: 'Kaynak' },
              { etiket: 'Borç', sag: true },
              { etiket: 'Alacak', sag: true },
              { etiket: 'Bakiye', sag: true },
              { etiket: 'Yön', sag: true },
            ]}
            altBilgi={
              <tr>
                <RaporHucre colSpan={4} vurgu sabit>Dönem toplamı / Kapanış</RaporHucre>
                <RaporHucre sag tutar vurgu>{tutarGoster(rapor.toplam_borc)}</RaporHucre>
                <RaporHucre sag tutar vurgu>{tutarGoster(rapor.toplam_alacak)}</RaporHucre>
                <RaporHucre sag tutar vurgu>{tutarGoster(mutlakTutar(rapor.kapanis_bakiyesi))}</RaporHucre>
                <RaporHucre sag vurgu>{yonEtiketi(rapor.kapanis_yonu)}</RaporHucre>
              </tr>
            }
          >
            <tr className="bg-ink-50 font-semibold">
              <RaporHucre colSpan={6} sabit>Açılış bakiyesi</RaporHucre>
              <RaporHucre sag tutar>{tutarGoster(mutlakTutar(rapor.acilis_bakiyesi))}</RaporHucre>
              <RaporHucre sag>{yonEtiketi(rapor.acilis_yonu)}</RaporHucre>
            </tr>
            {rapor.satirlar.length === 0 && (
              <tr>
                <RaporHucre colSpan={8}>
                  <span className="block text-center text-ink-600">Seçilen dönemde hareket bulunamadı.</span>
                </RaporHucre>
              </tr>
            )}
            {rapor.satirlar.map((s, i) => (
              <tr key={`${s.fis_id}-${i}`} className="hover:bg-ink-50">
                <RaporHucre sabit className="whitespace-nowrap">{tarihGoster(s.tarih)}</RaporHucre>
                <RaporHucre className="whitespace-nowrap">
                  <Link
                    href={`/muhasebe/fis/${s.fis_id}`}
                    className="inline-flex min-h-11 items-center font-mono text-brand-700 underline-offset-4 hover:underline"
                  >
                    {s.yil}/{s.fis_no}
                  </Link>
                </RaporHucre>
                <RaporHucre>{s.aciklama || '-'}</RaporHucre>
                <RaporHucre>{s.kaynak_tip}</RaporHucre>
                <RaporHucre sag tutar>{tutarGoster(s.borc)}</RaporHucre>
                <RaporHucre sag tutar>{tutarGoster(s.alacak)}</RaporHucre>
                <RaporHucre sag tutar>{tutarGoster(mutlakTutar(s.bakiye))}</RaporHucre>
                <RaporHucre sag>{yonEtiketi(s.bakiye_yonu)}</RaporHucre>
              </tr>
            ))}
          </RaporTablo>
        </>
      )}
    </RaporSayfasi>
  );
}

export default function DefterKebirPage() {
  return (
    <Suspense fallback={<YukleniyorKutusu etiket="Defter-i kebir yükleniyor" />}>
      <DefterKebirIcerik />
    </Suspense>
  );
}
