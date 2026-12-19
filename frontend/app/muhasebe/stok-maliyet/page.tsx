'use client';

import { useEffect, useState } from 'react';
import { Card } from '@/components/ui';
import { apiJson } from '@/lib/api';
import { useOturumKontrol } from '@/app/muhasebe/rapor/RaporOrtak';
import {
  HataKutusu,
  KayitTablosu,
  RaporHucre,
  RaporSayfasi,
  YukleniyorKutusu,
} from '@/app/muhasebe/rapor/RaporKabugu';
import { tarihGoster, tutarGoster } from '@/lib/muhasebe-rapor';
import { paraMetin } from '@/lib/bicim';

interface StokMaliyetSatir {
  urun_id: string;
  kod: string;
  ad: string;
  birim: string;
  miktar: string;
  ortalama_maliyet: string | null;
  stok_degeri: string;
}

interface MaliyetsizCikis {
  fatura_id: string;
  no: string | null;
  tarih: string;
  urun_id: string;
  urun_kod: string;
  urun_ad: string;
  miktar: string;
  maliyetsiz_miktar: string;
  neden: string;
}

function StokMaliyetIcerik() {
  useOturumKontrol();
  const [stok, setStok] = useState<StokMaliyetSatir[] | null>(null);
  const [cikislar, setCikislar] = useState<MaliyetsizCikis[] | null>(null);
  const [hata, setHata] = useState('');

  useEffect(() => {
    let iptal = false;
    Promise.all([
      apiJson<StokMaliyetSatir[]>('/api/muhasebe/stok-maliyet'),
      apiJson<MaliyetsizCikis[]>('/api/muhasebe/maliyetsiz-cikis'),
    ])
      .then(([stokVeri, cikisVeri]) => {
        if (!iptal) {
          setStok(stokVeri);
          setCikislar(cikisVeri);
        }
      })
      .catch((err: unknown) => {
        if (!iptal) setHata(err instanceof Error ? err.message : 'Stok maliyet verisi alınamadı');
      });
    return () => {
      iptal = true;
    };
  }, []);

  const yukleniyor = stok === null && hata === '';

  return (
    <RaporSayfasi
      baslik="Stok Maliyeti"
      aciklama="Ürün bazında ortalama maliyet ve maliyetsiz çıkışlar."
    >
      {hata && <HataKutusu mesaj={hata} />}
      {yukleniyor && <YukleniyorKutusu etiket="Stok maliyeti yükleniyor" />}

      {stok !== null && (
        <>
          <Card baslik="1. Ürün bazında ortalama maliyet">
            <KayitTablosu
              etiket="Ürün bazında ortalama maliyet"
              satirSayisi={stok.length}
              kolonlar={[
                { etiket: 'Kod', sabit: true },
                { etiket: 'Ürün' },
                { etiket: 'Birim' },
                { etiket: 'Miktar', sag: true },
                { etiket: 'Ortalama maliyet', sag: true },
                { etiket: 'Stok değeri', sag: true },
              ]}
            >
              {stok.map((s) => (
                <tr key={s.urun_id}>
                  <RaporHucre sabit mono>{s.kod}</RaporHucre>
                  <RaporHucre>{s.ad}</RaporHucre>
                  <RaporHucre>{s.birim}</RaporHucre>
                  <RaporHucre sag tutar>{paraMetin(s.miktar, { ondalik: 4 })}</RaporHucre>
                  <RaporHucre sag tutar>{s.ortalama_maliyet === null ? '-' : tutarGoster(s.ortalama_maliyet)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.stok_degeri)}</RaporHucre>
                </tr>
              ))}
            </KayitTablosu>
          </Card>
        </>
      )}

      {cikislar !== null && (
        <Card
          baslik="2. Maliyetsiz çıkışlar"
          aciklama="Alış maliyeti kaydı bulunmayan veya açılış stoğundan yapılan satış çıkışları. Bu miktarlar maliyet hesabında 0 kabul edilmiştir."
        >
          <KayitTablosu
            etiket="Maliyetsiz çıkışlar"
            satirSayisi={cikislar.length}
            kolonlar={[
              { etiket: 'Tarih', sabit: true },
              { etiket: 'Fatura no' },
              { etiket: 'Kod' },
              { etiket: 'Ürün' },
              { etiket: 'Çıkan miktar', sag: true },
              { etiket: 'Maliyetsiz miktar', sag: true },
              { etiket: 'Açıklama' },
            ]}
          >
            {cikislar.map((c, i) => (
              <tr key={`${c.fatura_id}-${c.urun_id}-${i}`}>
                <RaporHucre sabit className="whitespace-nowrap">{tarihGoster(c.tarih)}</RaporHucre>
                <RaporHucre mono>{c.no ?? '-'}</RaporHucre>
                <RaporHucre mono>{c.urun_kod}</RaporHucre>
                <RaporHucre>{c.urun_ad}</RaporHucre>
                <RaporHucre sag tutar>{paraMetin(c.miktar, { ondalik: 4 })}</RaporHucre>
                <RaporHucre sag tutar>{paraMetin(c.maliyetsiz_miktar, { ondalik: 4 })}</RaporHucre>
                <RaporHucre className="text-ink-600">{c.neden}</RaporHucre>
              </tr>
            ))}
          </KayitTablosu>
        </Card>
      )}
    </RaporSayfasi>
  );
}

export default function StokMaliyetPage() {
  return <StokMaliyetIcerik />;
}
