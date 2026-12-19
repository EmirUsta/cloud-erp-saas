'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { RefreshCw } from 'lucide-react';
import {
  Alert,
  Button,
  Card,
  EmptyState,
  Field,
  PageHeader,
  ResponsiveTable,
  Select,
  Skeleton,
  type TabloKolonu,
} from '@/components/ui';
import { hasSession } from '@/lib/api';
import { paraGoster, trTarih } from '@/lib/panel';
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

const GUN_SECENEKLERI = [7, 30, 90] as const;

export default function HatirlatmalarPage() {
  const router = useRouter();
  const [gun, setGun] = useState<number>(7);
  const [liste, setListe] = useState<HatirlatmaListe | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [hata, setHata] = useState('');
  const [islemde, setIslemde] = useState<string | null>(null);

  const yukle = useCallback((secilenGun: number) => {
    return hatirlatmalariGetir(secilenGun)
      .then((veri) => {
        setListe(veri);
        setHata('');
      })
      .catch(() => setHata('Hatırlatmalar yüklenemedi'));
  }, []);

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    let iptal = false;
    yukle(gun).finally(() => {
      if (!iptal) setIsLoading(false);
    });
    return () => {
      iptal = true;
    };
  }, [router, gun, yukle]);

  async function islem(oge: HatirlatmaOge, yap: () => Promise<unknown>) {
    setIslemde(oge.anahtar);
    try {
      await yap();
      await yukle(gun);
    } catch {
      setHata('Hatırlatma güncellenemedi');
    } finally {
      setIslemde(null);
    }
  }

  const kolonlar: TabloKolonu<HatirlatmaOge>[] = [
    {
      anahtar: 'onem',
      baslik: 'Önem',
      hucre: (oge) => (
        <span className={`inline-flex rounded border px-2 py-0.5 text-sm font-medium ${ONEM_SINIF[oge.onem]}`}>
          {ONEM_ETIKET[oge.onem]}
        </span>
      ),
    },
    {
      anahtar: 'baslik',
      baslik: 'Hatırlatma',
      mobilde: 'baslik',
      hucre: (oge) => (
        <span className="block">
          <Link
            href={oge.baglanti}
            className="inline-flex min-h-11 items-center break-words font-semibold text-ink-900 hover:underline"
          >
            {oge.baslik}
          </Link>
          <span className="block text-sm text-ink-600">{oge.aciklama}</span>
        </span>
      ),
    },
    {
      anahtar: 'tarih',
      baslik: 'Tarih',
      hucre: (oge) => <span className="whitespace-nowrap">{trTarih(oge.tarih)}</span>,
    },
    {
      anahtar: 'tutar',
      baslik: 'Tutar',
      hizala: 'sag',
      hucre: (oge) =>
        oge.tutar !== null ? <span className="tutar whitespace-nowrap">{paraGoster(oge.tutar)} TL</span> : '-',
    },
    {
      anahtar: 'islem',
      baslik: 'İşlem',
      hizala: 'sag',
      hucre: (oge) => (
        <span className="inline-flex flex-wrap justify-end gap-2">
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
        </span>
      ),
    },
  ];

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="Hatırlatmalar"
        aciklama="Vadesi yaklaşan ve bekleyen işler, öncelik sırasına göre."
        geri={
          <Link href="/panel" className="inline-flex min-h-11 items-center font-semibold text-brand-700 hover:underline">
            Panele dön
          </Link>
        }
        eylemler={
          <div className="sm:w-64">
            <Field etiket="Pencere">
              <Select
                value={gun}
                onChange={(e) => {
                  setIsLoading(true);
                  setGun(Number(e.target.value));
                }}
              >
                {GUN_SECENEKLERI.map((g) => (
                  <option key={g} value={g}>
                    Önümüzdeki {g} gün
                  </option>
                ))}
              </Select>
            </Field>
          </div>
        }
      />

      {hata && (
        <Alert
          tonu="hata"
          eylem={
            <Button variant="ikincil" boyut="sm" ikon={RefreshCw} onClick={() => void yukle(gun)}>
              Yeniden dene
            </Button>
          }
        >
          {hata}
        </Alert>
      )}

      {isLoading && !liste && <Skeleton varyant="kart" adet={2} etiket="Hatırlatmalar yükleniyor" />}

      {liste && (
        <Card
          baslik={`Önümüzdeki ${gun} gün`}
          aciklama={liste.toplam > 0 ? `${liste.toplam} hatırlatma, öncelik sırasına göre.` : undefined}
        >
          <ResponsiveTable
            etiket={`Önümüzdeki ${gun} gün hatırlatmaları`}
            columns={kolonlar}
            satirlar={liste.ogeler}
            satirAnahtari={(oge) => oge.anahtar}
            bos={
              <EmptyState
                baslik="Bu pencerede hatırlatma yok."
                aciklama="Pencereyi genişletmeyi deneyin ya da panele dönün."
                eylem={
                  <Link
                    href="/panel"
                    className="inline-flex min-h-11 items-center font-semibold text-brand-700 hover:underline"
                  >
                    Panele dön
                  </Link>
                }
              />
            }
          />
        </Card>
      )}
    </div>
  );
}
