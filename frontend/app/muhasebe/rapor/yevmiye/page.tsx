'use client';

import Link from 'next/link';
import { FormEvent, Suspense, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { Button, Card, EmptyState, Stat } from '@/components/ui';
import { useOturumKontrol } from '@/app/muhasebe/rapor/RaporOrtak';
import {
  DengeGostergesi,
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
  RaporFormat,
  YevmiyeRapor,
  raporGetir,
  raporIndir,
  sorguMetni,
  tarihAraligiHatasi,
  tarihGoster,
  tarihParam,
  tutarGoster,
} from '@/lib/muhasebe-rapor';
import { useAnahtarliVeri } from '@/lib/useVeri';

const YOL = '/api/muhasebe/yevmiye';

function yevmiyeGetir(a: string): Promise<YevmiyeRapor> {
  return raporGetir<YevmiyeRapor>(YOL, Object.fromEntries(new URLSearchParams(a)));
}

function YevmiyeIcerik() {
  useOturumKontrol();
  const router = useRouter();
  const params = useSearchParams();

  const uygulananBaslangic = tarihParam(params.get('baslangic'));
  const uygulananBitis = tarihParam(params.get('bitis'));

  const [baslangic, setBaslangic] = useState(uygulananBaslangic);
  const [bitis, setBitis] = useState(uygulananBitis);

  const [formHata, setFormHata] = useState('');
  const [indirmeHata, setIndirmeHata] = useState('');
  const [indiriliyor, setIndiriliyor] = useState(false);

  const sorguAnahtari = sorguMetni({
    baslangic: uygulananBaslangic,
    bitis: uygulananBitis,
  });

  const { veri: rapor, hata, yukleniyor } = useAnahtarliVeri<YevmiyeRapor | null>(sorguAnahtari, yevmiyeGetir, 'Yevmiye defteri alınamadı');

  const gonder = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const aralikHatasi = tarihAraligiHatasi(baslangic, bitis);
    if (aralikHatasi) {
      setFormHata(aralikHatasi);
      return;
    }
    setFormHata('');
    const q = sorguMetni({ baslangic, bitis });
    router.push(q ? `/muhasebe/rapor/yevmiye?${q}` : '/muhasebe/rapor/yevmiye');
  };

  const indir = async (format: RaporFormat) => {
    setIndirmeHata('');
    setIndiriliyor(true);
    try {
      await raporIndir(YOL, { baslangic: uygulananBaslangic, bitis: uygulananBitis, format }, `yevmiye.${format}`);
    } catch (err) {
      setIndirmeHata(err instanceof Error ? err.message : 'Dosya indirilemedi');
    } finally {
      setIndiriliyor(false);
    }
  };

  return (
    <RaporSayfasi baslik="Yevmiye Defteri" aciklama="Fiş fiş kayıtlar ve dönem toplamları.">
      <RaporSekmeleri aktif="yevmiye" />

      <FiltreFormu
        onSubmit={gonder}
        eylem={
          <Button type="submit" boyut="sm">
            Raporu getir
          </Button>
        }
      >
        <TarihAraligiAlanlari baslangic={baslangic} bitis={bitis} onBaslangic={setBaslangic} onBitis={setBitis} />
      </FiltreFormu>

      {formHata && <HataKutusu mesaj={formHata} />}
      {hata && <HataKutusu mesaj={hata} />}
      {indirmeHata && <HataKutusu mesaj={indirmeHata} />}

      {yukleniyor && !rapor && <YukleniyorKutusu etiket="Yevmiye defteri yükleniyor" />}

      {rapor && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-4">
            <p className="text-base text-ink-700">
              Dönem: {rapor.baslangic ? tarihGoster(rapor.baslangic) : 'Başlangıç yok'} –{' '}
              {rapor.bitis ? tarihGoster(rapor.bitis) : 'Bitiş yok'} · Fiş sayısı: {rapor.fisler.length}
            </p>
            <IndirButonlari onIndir={indir} disabled={indiriliyor} />
          </div>

          <DengeGostergesi
            dengeli={rapor.dengeli}
            metinDengeli="Dönem dengeli: borç toplamı alacak toplamına eşit"
            metinDengesiz="Dönem dengesiz: borç ve alacak toplamları eşit değil"
          />

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Stat etiket="Dönem toplamı · Borç" deger={tutarGoster(rapor.toplam_borc)} tutar />
            <Stat etiket="Dönem toplamı · Alacak" deger={tutarGoster(rapor.toplam_alacak)} tutar />
          </div>

          {rapor.fisler.length === 0 ? (
            <EmptyState
              baslik="Fiş bulunamadı"
              aciklama="Seçilen dönemde yevmiye fişi yok. Tarih aralığını değiştirip yeniden deneyin."
            />
          ) : (
            <div className="flex flex-col gap-4">
              {rapor.fisler.map((fis) => (
                <Card
                  key={fis.id}
                  baslik={
                    <Link
                      href={`/muhasebe/fis/${fis.id}`}
                      className="inline-flex min-h-11 items-center font-mono text-brand-700 underline-offset-4 hover:underline"
                    >
                      {fis.yil}/{fis.fis_no}
                    </Link>
                  }
                  aciklama={`${tarihGoster(fis.tarih)} · ${fis.aciklama || '-'} · ${fis.kaynak_tip}${fis.ters_fis_id ? ' · Ters kayıt' : ''}`}
                >
                  <RaporTablo
                    etiket={`${fis.yil}/${fis.fis_no} numaralı fişin kalemleri`}
                    kolonlar={[
                      { etiket: 'Hesap Kodu', sabit: true },
                      { etiket: 'Hesap Adı' },
                      { etiket: 'Açıklama' },
                      { etiket: 'Borç', sag: true },
                      { etiket: 'Alacak', sag: true },
                    ]}
                    altBilgi={
                      <tr>
                        <RaporHucre colSpan={3} vurgu sabit>Fiş toplamı</RaporHucre>
                        <RaporHucre sag tutar vurgu>{tutarGoster(fis.toplam_borc)}</RaporHucre>
                        <RaporHucre sag tutar vurgu>{tutarGoster(fis.toplam_alacak)}</RaporHucre>
                      </tr>
                    }
                  >
                    {fis.kalemler.map((k) => (
                      <tr key={k.sira}>
                        <RaporHucre mono sabit>{k.hesap_kod}</RaporHucre>
                        <RaporHucre>{k.hesap_ad}</RaporHucre>
                        <RaporHucre>{k.aciklama || ''}</RaporHucre>
                        <RaporHucre sag tutar>{tutarGoster(k.borc)}</RaporHucre>
                        <RaporHucre sag tutar>{tutarGoster(k.alacak)}</RaporHucre>
                      </tr>
                    ))}
                  </RaporTablo>
                </Card>
              ))}
            </div>
          )}
        </>
      )}
    </RaporSayfasi>
  );
}

export default function YevmiyePage() {
  return (
    <Suspense fallback={<YukleniyorKutusu etiket="Yevmiye defteri yükleniyor" />}>
      <YevmiyeIcerik />
    </Suspense>
  );
}
