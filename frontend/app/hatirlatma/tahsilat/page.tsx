'use client';

import { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Pagination,
  PageHeader,
  ResponsiveTable,
  Skeleton,
  Stat,
  type TabloKolonu,
} from '@/components/ui';
import { paraMetin } from '@/lib/bicim';
import {
  gecikmeSeviyesi,
  hataMetni,
  iletisimMetni,
  vadesiGecenleriGetir,
  type GecikmeSeviyesi,
  type VadesiGecenCari,
  type VadesiGecenListe,
} from '@/lib/tahsilatHatirlatma';
import TahsilatDetay from './TahsilatDetay';

const SAYFA_BOYUTU = 50;

const SEVIYE_ROZETI: Record<GecikmeSeviyesi, 'beklemede' | 'iptal'> = {
  dusuk: 'beklemede',
  orta: 'iptal',
  yuksek: 'iptal',
};

export default function TahsilatHatirlatmaPage() {
  const [sayfa, setSayfa] = useState(1);
  const [liste, setListe] = useState<VadesiGecenListe | null>(null);
  const [hata, setHata] = useState('');
  const [yenilemeSayaci, setYenilemeSayaci] = useState(0);
  const [secili, setSecili] = useState<VadesiGecenCari | null>(null);

  useEffect(() => {
    let iptal = false;
    vadesiGecenleriGetir(SAYFA_BOYUTU, (sayfa - 1) * SAYFA_BOYUTU)
      .then((veri) => {
        if (iptal) return;
        setListe(veri);
        setHata('');
      })
      .catch((error: unknown) => {
        if (!iptal) setHata(hataMetni(error));
      });
    return () => {
      iptal = true;
    };
  }, [sayfa, yenilemeSayaci]);

  const kolonlar: TabloKolonu<VadesiGecenCari>[] = [
    {
      anahtar: 'unvan',
      baslik: 'Cari',
      mobilde: 'baslik',
      hucre: (cari) => <span className="block break-words font-semibold text-ink-900">{cari.unvan}</span>,
    },
    {
      anahtar: 'toplam',
      baslik: 'Vadesi geçen tutar',
      hizala: 'sag',
      mobilde: 'ust-sag',
      hucre: (cari) => <span className="tutar whitespace-nowrap font-semibold">{paraMetin(cari.toplam_gecikmis)} TL</span>,
    },
    {
      anahtar: 'gecikme',
      baslik: 'En uzun gecikme',
      hucre: (cari) => {
        const gun = cari.en_uzun_gecikme_gun;
        return (
          <Badge durum={SEVIYE_ROZETI[gecikmeSeviyesi(gun)]}>{`${gun} gün gecikmiş`}</Badge>
        );
      },
    },
    {
      anahtar: 'fatura',
      baslik: 'Fatura',
      hizala: 'sag',
      hucre: (cari) => <span className="tutar">{cari.fatura_sayisi}</span>,
    },
    {
      anahtar: 'iletisim',
      baslik: 'İletişim',
      hucre: (cari) => iletisimMetni(cari),
    },
  ];

  const sonrakiVar = liste !== null && liste.offset + liste.ogeler.length < liste.toplam;

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="Tahsilat hatırlatmaları"
        aciklama="Vadesi geçmiş alacağı olan carileri görün ve hatırlatmayı WhatsApp veya e-posta ile gönderin."
      />

      {hata && (
        <Alert
          tonu="hata"
          eylem={
            <Button variant="ikincil" boyut="sm" ikon={RefreshCw} onClick={() => setYenilemeSayaci((n) => n + 1)}>
              Yeniden dene
            </Button>
          }
        >
          {hata}
        </Alert>
      )}

      {!hata && liste === null && <Skeleton varyant="kart" adet={2} etiket="Vadesi geçen alacaklar yükleniyor" />}

      {liste && (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            <Stat etiket="Vadesi geçen cari" deger={liste.toplam} altMetin="Bu listedeki tüm cariler" />
          </div>

          <Card
            baslik="Vadesi geçen cariler"
            aciklama="Satıra dokunarak mesaj önizlemesini görün ve hatırlatmayı gönderin."
          >
            <div className="flex flex-col gap-4">
              <ResponsiveTable
                etiket="Vadesi geçen cariler"
                columns={kolonlar}
                satirlar={liste.ogeler}
                satirAnahtari={(cari) => cari.cari_id}
                onSatirTikla={setSecili}
                bos={
                  <EmptyState
                    baslik="Vadesi geçen alacak yok"
                    aciklama="Vadesi geçmiş ve ödenmemiş satış faturası olan cari bulunmuyor."
                  />
                }
              />
              <Pagination
                sayfa={sayfa}
                sonrakiVar={sonrakiVar}
                onDegistir={setSayfa}
              />
            </div>
          </Card>
        </>
      )}

      {secili && <TahsilatDetay key={secili.cari_id} cari={secili} kapat={() => setSecili(null)} />}
    </div>
  );
}
