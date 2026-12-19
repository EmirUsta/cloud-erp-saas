'use client';

import { useEffect, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  EmptyState,
  ResponsiveTable,
  Skeleton,
  type TabloKolonu,
} from '@/components/ui';
import { apiCall, getErrorMessage } from '@/lib/api';
import { miktarBicimle, type BakiyeYanit, type DepoBakiye, type Urun } from '@/lib/stok';

type KirilimSonucu =
  | { anahtar: string; depolar: DepoBakiye[] }
  | { anahtar: string; hata: string };

interface KirilimKartiProps {
  urun: Urun;
  yenileme: number;
  onKapat: () => void;
}

const KOLONLAR: TabloKolonu<DepoBakiye>[] = [
  { anahtar: 'depo', baslik: 'Depo', mobilde: 'baslik', hucre: (d) => `${d.kod} - ${d.ad}` },
  { anahtar: 'durum', baslik: 'Durum', mobilde: 'alt', hucre: (d) => (d.aktif ? 'Aktif' : 'Pasif') },
];

export function KirilimKarti({ urun, yenileme, onKapat }: KirilimKartiProps) {
  const anahtar = `${urun.id}:${yenileme}`;
  const [sonuc, setSonuc] = useState<KirilimSonucu | null>(null);

  useEffect(() => {
    let iptal = false;
    apiCall(`/api/stok/${urun.id}/bakiye`)
      .then(async (yanit) => {
        if (!yanit.ok) {
          throw new Error(await getErrorMessage(yanit, `Depo kırılımı yüklenemedi: ${yanit.status}`));
        }
        return (await yanit.json()) as BakiyeYanit;
      })
      .then((veri) => {
        if (!iptal) setSonuc({ anahtar, depolar: veri.depolar ?? [] });
      })
      .catch((err) => {
        if (!iptal) {
          setSonuc({
            anahtar,
            hata: err instanceof Error ? err.message : 'Depo kırılımı yüklenemedi',
          });
        }
      });
    return () => {
      iptal = true;
    };
  }, [anahtar, urun.id]);

  const guncel = sonuc?.anahtar === anahtar ? sonuc : null;

  function icerik() {
    if (!guncel) {
      return <Skeleton varyant="satir" adet={2} etiket="Depo kırılımı yükleniyor" />;
    }
    if ('hata' in guncel) {
      return <Alert tonu="hata">{guncel.hata}</Alert>;
    }
    if (guncel.depolar.length === 0) {
      return (
        <EmptyState
          baslik="Depo kaydı yok"
          aciklama="Stok hareketi girildiğinde bakiye depolara göre burada görünür."
        />
      );
    }
    const kolonlar: TabloKolonu<DepoBakiye>[] = [
      ...KOLONLAR,
      {
        anahtar: 'bakiye',
        baslik: 'Bakiye',
        hizala: 'sag',
        hucre: (d) => <span className="tutar">{miktarBicimle(d.bakiye, urun.birim)}</span>,
      },
    ];
    return (
      <ResponsiveTable
        etiket={`${urun.kod} depo kırılımı`}
        columns={kolonlar}
        satirlar={guncel.depolar}
        satirAnahtari={(d) => d.depo_id}
      />
    );
  }

  return (
    <Card
      baslik={`Depo kırılımı: ${urun.kod} - ${urun.ad}`}
      aciklama="Bakiye, depolara göre listelenir."
      eylem={
        <Button variant="ikincil" boyut="sm" onClick={onKapat}>
          Kapat
        </Button>
      }
    >
      {icerik()}
    </Card>
  );
}
