'use client';

import Link from 'next/link';
import { FormEvent, Suspense, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { Badge, Button, EmptyState, Stat } from '@/components/ui';
import { useOturumKontrol } from '@/app/muhasebe/rapor/RaporOrtak';
import {
  DengeGostergesi,
  FiltreFormu,
  HataKutusu,
  IndirButonlari,
  RaporBasHucre,
  RaporHucre,
  RaporSayfasi,
  RaporSekmeleri,
  RaporTablo,
  TarihAraligiAlanlari,
  YukleniyorKutusu,
} from '@/app/muhasebe/rapor/RaporKabugu';
import {
  MizanRapor,
  RaporFormat,
  raporGetir,
  raporIndir,
  sorguMetni,
  tarihAraligiHatasi,
  tarihGoster,
  tarihParam,
  tutarGoster,
} from '@/lib/muhasebe-rapor';
import { useAnahtarliVeri } from '@/lib/useVeri';

const YOL = '/api/muhasebe/mizan';

function mizanGetir(a: string): Promise<MizanRapor> {
  return raporGetir<MizanRapor>(YOL, Object.fromEntries(new URLSearchParams(a)));
}

function MizanIcerik() {
  useOturumKontrol();
  const router = useRouter();
  const params = useSearchParams();

  const uygulananBaslangic = tarihParam(params.get('baslangic'));
  const uygulananBitis = tarihParam(params.get('bitis'));
  const uygulananTum = params.get('tum') === 'true';

  const [baslangic, setBaslangic] = useState(uygulananBaslangic);
  const [bitis, setBitis] = useState(uygulananBitis);
  const [tum, setTum] = useState(uygulananTum);

  const [formHata, setFormHata] = useState('');
  const [indirmeHata, setIndirmeHata] = useState('');
  const [indiriliyor, setIndiriliyor] = useState(false);

  const sorguAnahtari = sorguMetni({
    baslangic: uygulananBaslangic,
    bitis: uygulananBitis,
    tum: uygulananTum ? 'true' : '',
  });

  const { veri: rapor, hata, yukleniyor } = useAnahtarliVeri<MizanRapor | null>(sorguAnahtari, mizanGetir, 'Mizan alınamadı');

  const gonder = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const aralikHatasi = tarihAraligiHatasi(baslangic, bitis);
    if (aralikHatasi) {
      setFormHata(aralikHatasi);
      return;
    }
    setFormHata('');
    const q = sorguMetni({ baslangic, bitis, tum: tum ? 'true' : '' });
    router.push(q ? `/muhasebe/rapor/mizan?${q}` : '/muhasebe/rapor/mizan');
  };

  const indir = async (format: RaporFormat) => {
    setIndirmeHata('');
    setIndiriliyor(true);
    try {
      await raporIndir(YOL, { ...Object.fromEntries(new URLSearchParams(sorguAnahtari)), format }, `mizan.${format}`);
    } catch (err) {
      setIndirmeHata(err instanceof Error ? err.message : 'Dosya indirilemedi');
    } finally {
      setIndiriliyor(false);
    }
  };

  const defterLinki = (kod: string) =>
    `/muhasebe/rapor/defter-kebir?${sorguMetni({
      kod,
      baslangic: uygulananBaslangic,
      bitis: uygulananBitis,
    })}`;

  return (
    <RaporSayfasi
      baslik="Mizan"
      aciklama="Hesap bazında açılış, dönem ve kapanış bakiyeleri."
    >
      <RaporSekmeleri aktif="mizan" />

      <FiltreFormu
        onSubmit={gonder}
        eylem={
          <Button type="submit" boyut="sm">
            Raporu getir
          </Button>
        }
      >
        <TarihAraligiAlanlari baslangic={baslangic} bitis={bitis} onBaslangic={setBaslangic} onBitis={setBitis} />
        <label className="inline-flex min-h-11 items-center gap-3 text-base text-ink-800">
          <input
            type="checkbox"
            checked={tum}
            onChange={(e) => setTum(e.target.checked)}
            className="size-5 accent-brand-600"
          />
          Tüm hesaplar (hareketsizler dahil)
        </label>
      </FiltreFormu>

      {formHata && <HataKutusu mesaj={formHata} />}
      {hata && <HataKutusu mesaj={hata} />}
      {indirmeHata && <HataKutusu mesaj={indirmeHata} />}

      {yukleniyor && !rapor && <YukleniyorKutusu etiket="Mizan yükleniyor" />}

      {rapor && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-4">
            <p className="text-base text-ink-700">
              Dönem: {rapor.baslangic ? tarihGoster(rapor.baslangic) : 'Başlangıç yok'} –{' '}
              {rapor.bitis ? tarihGoster(rapor.bitis) : 'Bitiş yok'}
              {rapor.tum ? ' · Tüm hesaplar' : ''}
            </p>
            <IndirButonlari onIndir={indir} disabled={indiriliyor} />
          </div>

          <DengeGostergesi
            dengeli={rapor.dengeli}
            metinDengeli="Mizan dengede"
            metinDengesiz="Mizan dengesiz: borç ve alacak toplamları eşit değil"
          />

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Stat etiket="Dönem borç" deger={tutarGoster(rapor.toplam.donem_borc)} tutar />
            <Stat etiket="Dönem alacak" deger={tutarGoster(rapor.toplam.donem_alacak)} tutar />
            <Stat etiket="Kapanış borç" deger={tutarGoster(rapor.toplam.kapanis_borc)} tutar />
            <Stat etiket="Kapanış alacak" deger={tutarGoster(rapor.toplam.kapanis_alacak)} tutar />
          </div>

          {rapor.satirlar.length === 0 ? (
            <EmptyState
              baslik="Hareket bulunamadı"
              aciklama="Seçilen dönemde hesap hareketi yok. Tarih aralığını değiştirip yeniden deneyin."
            />
          ) : (
            <RaporTablo
              etiket="Mizan tablosu"
              thead={
                <>
                  <tr>
                    <RaporBasHucre rowSpan={2} sabit>Hesap Kodu</RaporBasHucre>
                    <RaporBasHucre rowSpan={2}>Hesap Adı</RaporBasHucre>
                    <RaporBasHucre colSpan={2} sag>Açılış</RaporBasHucre>
                    <RaporBasHucre colSpan={2} sag>Dönem</RaporBasHucre>
                    <RaporBasHucre colSpan={2} sag>Kapanış</RaporBasHucre>
                  </tr>
                  <tr>
                    {['Borç', 'Alacak', 'Borç', 'Alacak', 'Borç', 'Alacak'].map((b, i) => (
                      <RaporBasHucre key={i} sag>{b}</RaporBasHucre>
                    ))}
                  </tr>
                </>
              }
              altBilgi={
                <>
                  <tr>
                    <RaporHucre vurgu colSpan={2} sabit>Toplam</RaporHucre>
                    <RaporHucre vurgu sag tutar>{tutarGoster(rapor.toplam.acilis_borc)}</RaporHucre>
                    <RaporHucre vurgu sag tutar>{tutarGoster(rapor.toplam.acilis_alacak)}</RaporHucre>
                    <RaporHucre vurgu sag tutar>{tutarGoster(rapor.toplam.donem_borc)}</RaporHucre>
                    <RaporHucre vurgu sag tutar>{tutarGoster(rapor.toplam.donem_alacak)}</RaporHucre>
                    <RaporHucre vurgu sag tutar>{tutarGoster(rapor.toplam.kapanis_borc)}</RaporHucre>
                    <RaporHucre vurgu sag tutar>{tutarGoster(rapor.toplam.kapanis_alacak)}</RaporHucre>
                  </tr>
                  <tr>
                    <RaporHucre colSpan={2} sabit>Denklik</RaporHucre>
                    <RaporHucre colSpan={6}>
                      {rapor.dengeli ? (
                        <Badge durum="onayli">Dengeli</Badge>
                      ) : (
                        <Badge durum="iptal">Fark var</Badge>
                      )}
                    </RaporHucre>
                  </tr>
                </>
              }
            >
              {rapor.satirlar.map((s) => (
                <tr key={s.hesap_kod} className="hover:bg-ink-50">
                  <RaporHucre mono sabit>
                    <Link
                      href={defterLinki(s.hesap_kod)}
                      className="inline-flex min-h-11 items-center font-semibold text-brand-700 underline-offset-4 hover:underline"
                    >
                      {s.hesap_kod}
                    </Link>
                  </RaporHucre>
                  <RaporHucre>{s.hesap_ad}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.acilis_borc)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.acilis_alacak)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.donem_borc)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.donem_alacak)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.kapanis_borc)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.kapanis_alacak)}</RaporHucre>
                </tr>
              ))}
            </RaporTablo>
          )}
        </>
      )}
    </RaporSayfasi>
  );
}

export default function MizanPage() {
  return (
    <Suspense fallback={<YukleniyorKutusu etiket="Mizan yükleniyor" />}>
      <MizanIcerik />
    </Suspense>
  );
}
