'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { Alert, Button, Card, EmptyState, Skeleton } from '@/components/ui';
import {
  ERTELE_VARSAYILAN_GUN,
  ONEM_ETIKET,
  ONEM_SINIF,
  erteleHatirlatma,
  gizleHatirlatma,
  hatirlatmalariGetir,
  type HatirlatmaListe,
  type HatirlatmaOge,
} from '@/lib/hatirlatma';
import { paraGoster, trTarih } from '@/lib/panel';

const GOSTERILEN_ADET = 5;

export default function HatirlatmaKarti() {
  const [liste, setListe] = useState<HatirlatmaListe | null>(null);
  const [hata, setHata] = useState('');
  const [islemde, setIslemde] = useState<string | null>(null);

  const yukle = useCallback(() => {
    return hatirlatmalariGetir()
      .then((veri) => {
        setListe(veri);
        setHata('');
      })
      .catch(() => setHata('Hatırlatmalar yüklenemedi'));
  }, []);

  useEffect(() => {
    void yukle();
  }, [yukle]);

  async function islem(oge: HatirlatmaOge, yap: () => Promise<unknown>) {
    setIslemde(oge.anahtar);
    try {
      await yap();
      await yukle();
    } catch {
      setHata('Hatırlatma güncellenemedi');
    } finally {
      setIslemde(null);
    }
  }

  const ogeler = liste?.ogeler.slice(0, GOSTERILEN_ADET) ?? [];

  return (
    <Card baslik="Hatırlatmalar" aciklama={liste && liste.toplam > 0 ? `${liste.toplam} öğe` : undefined}>
      {hata && (
        <Alert
          tonu="hata"
          className="mb-4"
          eylem={
            <Button variant="ikincil" boyut="sm" onClick={() => void yukle()}>
              Yeniden dene
            </Button>
          }
        >
          {hata}
        </Alert>
      )}

      {!liste && !hata && <Skeleton adet={3} etiket="Hatırlatmalar yükleniyor" />}

      {liste && liste.toplam === 0 && (
        <EmptyState
          baslik={`Önümüzdeki ${liste.gun} gün için hatırlatma yok.`}
          aciklama="Vadesi geçen ya da yaklaşan alacak ve borçlar, onay bekleyen işler burada görünür."
        />
      )}

      {ogeler.length > 0 && (
        <ul className="divide-y divide-kenar">
          {ogeler.map((oge) => (
            <li key={oge.anahtar} className="flex flex-col gap-3 py-4 sm:flex-row sm:items-start sm:justify-between">
              <div className="min-w-0 flex-1">
                <span className={`inline-flex rounded border px-2 py-0.5 text-sm font-medium ${ONEM_SINIF[oge.onem]}`}>
                  {ONEM_ETIKET[oge.onem]}
                </span>
                <div>
                  <Link
                    href={oge.baglanti}
                    className="inline-flex min-h-11 items-center break-words text-base font-semibold text-ink-900 hover:underline"
                  >
                    {oge.baslik}
                  </Link>
                </div>
                <p className="text-sm text-ink-600">
                  {trTarih(oge.tarih)}
                  {oge.tutar !== null && <span className="tutar"> · {paraGoster(oge.tutar)} TL</span>}
                </p>
              </div>
              <div className="flex shrink-0 gap-2">
                <Button
                  variant="ikincil"
                  boyut="sm"
                  disabled={islemde === oge.anahtar}
                  onClick={() => islem(oge, () => erteleHatirlatma(oge.anahtar, ERTELE_VARSAYILAN_GUN))}
                >
                  {ERTELE_VARSAYILAN_GUN} gün ertele
                </Button>
                <Button
                  variant="hayalet"
                  boyut="sm"
                  disabled={islemde === oge.anahtar}
                  onClick={() => islem(oge, () => gizleHatirlatma(oge.anahtar))}
                >
                  Gizle
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {liste && liste.toplam > GOSTERILEN_ADET && (
        <p className="mt-3 text-sm text-ink-600">İlk {GOSTERILEN_ADET} öğe gösteriliyor.</p>
      )}

      <div className="mt-4 border-t border-kenar pt-4">
        <Link
          href="/panel/hatirlatmalar"
          className="inline-flex min-h-11 items-center font-semibold text-brand-700 hover:underline"
        >
          Tümünü gör
        </Link>
      </div>
    </Card>
  );
}
