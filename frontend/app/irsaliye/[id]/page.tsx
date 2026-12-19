'use client';

import { Suspense, useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import {
  Alert,
  Badge,
  Button,
  Card,
  PageHeader,
  ResponsiveTable,
  Skeleton,
  type BadgeDurum,
  type TabloKolonu,
} from '@/components/ui';
import { apiCall, apiJson, hasSession } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { Fatura, TarafBilgi, karsiTaraf } from '@/lib/fatura';
import { Depo, depoEtiket } from '@/lib/stok';
import { paraMetin, tarihMetin } from '@/lib/bicim';
import {
  DURUM_ETIKET,
  Irsaliye,
  IrsaliyeDurum,
  IrsaliyeSatir,
  TIP_ETIKET,
  irsaliyeHataMesaji,
  tarihSaatMetin,
} from '@/lib/irsaliye';

type Eylem = 'onayla' | 'iptal' | 'faturala';

type IrsaliyeGorunum = Irsaliye & {
  alici_bilgi: TarafBilgi | null;
  satici_bilgi: TarafBilgi | null;
};

interface Urun {
  id: string;
  kod: string;
  ad: string;
}

const ONAY_METIN: Record<Eylem, string> = {
  onayla: 'Onaylandığında ürün stokları düşülür. İrsaliye onaylansın mı?',
  iptal: 'İrsaliye iptal edilsin mi? Onaylıysa stok hareketleri geri alınır.',
  faturala: 'Bu irsaliyeden fatura taslağı oluşturulsun mu?',
};

const ONAY_BUTON: Record<Eylem, string> = {
  onayla: 'Evet, onayla',
  iptal: 'Evet, iptal et',
  faturala: 'Evet, faturaya dönüştür',
};

const DURUM_ROZETI: Record<IrsaliyeDurum, BadgeDurum> = {
  taslak: 'taslak',
  onayli: 'onayli',
  iptal: 'iptal',
  faturalandi: 'onayli',
};

function miktarMetin(deger: string): string {
  const [tam, ondalik] = deger.split('.');
  const tamBicim = tam.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  return ondalik && /[1-9]/.test(ondalik) ? `${tamBicim},${ondalik.replace(/0+$/, '')}` : tamBicim;
}

function birimFiyatMetin(deger: string): string {
  const kesir = deger.split('.')[1] ?? '';
  return `${paraMetin(deger, { ondalik: Math.max(2, kesir.length) })} TL`;
}

function IrsaliyeDetay() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [irsaliye, setIrsaliye] = useState<IrsaliyeGorunum | null>(null);
  const [cariAd, setCariAd] = useState('');
  const [depoAd, setDepoAd] = useState('');
  const [urunAdlari, setUrunAdlari] = useState<Map<string, string>>(new Map());
  const [isLoading, setIsLoading] = useState(true);
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState('');
  const [bekleyen, setBekleyen] = useState<Eylem | null>(null);
  const tenantView = useTenantView();

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    async function yukle() {
      try {
        const response = await apiCall(`/api/irsaliye/${id}`);
        if (!response.ok) {
          throw new Error(await irsaliyeHataMesaji(response, 'İrsaliye yüklenemedi'));
        }
        const i = (await response.json()) as IrsaliyeGorunum;
        setIrsaliye(i);
        const [depolar, urunler] = await Promise.all([
          apiJson<Depo[]>('/api/stok/depolar'),
          apiJson<Urun[]>('/api/stok'),
        ]);
        setCariAd(karsiTaraf(i)?.unvan ?? '');
        const depo = depolar.find((d) => d.id === i.depo_id);
        setDepoAd(depo ? depoEtiket(depo) : '');
        setUrunAdlari(new Map(urunler.map((u) => [u.id, `${u.kod} - ${u.ad}`])));
      } catch (err) {
        setError(err instanceof Error ? err.message : 'İrsaliye yüklenemedi');
      } finally {
        setIsLoading(false);
      }
    }
    yukle();
  }, [id, router]);

  async function uygula(eylem: Eylem) {
    setIsBusy(true);
    setError('');
    try {
      const response = await apiCall(`/api/irsaliye/${id}/${eylem === 'faturala' ? 'fatura' : eylem}`, {
        method: 'POST',
      });
      if (!response.ok) {
        throw new Error(await irsaliyeHataMesaji(response, 'İşlem başarısız'));
      }
      if (eylem === 'faturala') {
        const fatura = (await response.json()) as Fatura;
        router.push(`/fatura/${fatura.id}`);
        return;
      }
      setIrsaliye((await response.json()) as IrsaliyeGorunum);
      setBekleyen(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem başarısız');
      setBekleyen(null);
    } finally {
      setIsBusy(false);
    }
  }

  const durum = irsaliye?.durum;
  const iptalEdilebilir = durum === 'taslak' || durum === 'onayli';

  const satirKolonlari: TabloKolonu<IrsaliyeSatir>[] = [
    {
      anahtar: 'sira',
      baslik: '#',
      hucre: (s) => s.sira + 1,
    },
    {
      anahtar: 'urun',
      baslik: 'Ürün',
      mobilde: 'baslik',
      hucre: (s) => urunAdlari.get(s.urun_id) ?? '-',
    },
    {
      anahtar: 'miktar',
      baslik: 'Miktar',
      hizala: 'sag',
      hucre: (s) => <span className="tutar">{miktarMetin(s.miktar)}</span>,
    },
    {
      anahtar: 'birim',
      baslik: 'Birim',
      hucre: (s) => s.birim,
    },
    {
      anahtar: 'birim-fiyat',
      baslik: 'Birim fiyat',
      hizala: 'sag',
      hucre: (s) =>
        s.birim_fiyat === null ? (
          '-'
        ) : (
          <span className="tutar whitespace-nowrap">{birimFiyatMetin(s.birim_fiyat)}</span>
        ),
    },
  ];

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik={irsaliye ? `${TIP_ETIKET[irsaliye.tip]} İrsaliyesi ${irsaliye.no ?? ''}`.trim() : 'İrsaliye'}
        aciklama={
          irsaliye ? (
            <Badge durum={DURUM_ROZETI[irsaliye.durum] ?? 'taslak'}>{DURUM_ETIKET[irsaliye.durum] ?? irsaliye.durum}</Badge>
          ) : undefined
        }
        geri={
          <Link href="/irsaliye" className="inline-flex min-h-11 items-center font-semibold text-brand-700 hover:underline">
            İrsaliyelere dön
          </Link>
        }
        eylemler={
          irsaliye && tenantView ? (
            <Alert tonu="uyari">Salt okunur görünüm</Alert>
          ) : irsaliye ? (
            <>
              {durum === 'taslak' && (
                <Button onClick={() => setBekleyen('onayla')} disabled={isBusy || bekleyen !== null}>
                  Onayla
                </Button>
              )}
              {durum === 'onayli' && (
                <Button onClick={() => setBekleyen('faturala')} disabled={isBusy || bekleyen !== null}>
                  Faturaya dönüştür
                </Button>
              )}
              {iptalEdilebilir && (
                <Button
                  variant="ikincil"
                  onClick={() => setBekleyen('iptal')}
                  disabled={isBusy || bekleyen !== null}
                >
                  İptal Et
                </Button>
              )}
            </>
          ) : undefined
        }
      />

      {error && <Alert tonu="hata">{error}</Alert>}

      {isLoading && <Skeleton varyant="kart" adet={2} etiket="İrsaliye yükleniyor" />}

      {!isLoading && irsaliye && (
        <>
          {bekleyen && (
            <Card>
              <div role="group" aria-label="Onay" className="flex flex-col gap-4 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
                <span className="text-base text-ink-900">{ONAY_METIN[bekleyen]}</span>
                <div className="flex flex-col gap-3 sm:flex-row">
                  <Button
                    variant={bekleyen === 'iptal' ? 'tehlike' : 'birincil'}
                    onClick={() => uygula(bekleyen)}
                    disabled={isBusy}
                    yukleniyor={isBusy}
                  >
                    {ONAY_BUTON[bekleyen]}
                  </Button>
                  <Button variant="ikincil" onClick={() => setBekleyen(null)} disabled={isBusy}>
                    Vazgeç
                  </Button>
                </div>
              </div>
            </Card>
          )}

          {durum === 'faturalandi' && irsaliye.fatura_id && (
            <Alert
              tonu="bilgi"
              eylem={
                <Link href={`/fatura/${irsaliye.fatura_id}`} className="inline-flex min-h-11 items-center font-semibold text-info-800 underline">
                  Faturayı görüntüle
                </Link>
              }
            >
              Bu irsaliye bir faturaya bağlandı.
            </Alert>
          )}

          <Card>
            <dl className="grid gap-4 text-base sm:grid-cols-2 lg:grid-cols-3">
              <div className="flex flex-col gap-1">
                <dt className="text-sm font-medium text-ink-600">Cari</dt>
                <dd className="font-medium text-ink-900">{cariAd || '-'}</dd>
              </div>
              <div className="flex flex-col gap-1">
                <dt className="text-sm font-medium text-ink-600">Depo</dt>
                <dd className="font-medium text-ink-900">{depoAd || '-'}</dd>
              </div>
              <div className="flex flex-col gap-1">
                <dt className="text-sm font-medium text-ink-600">Oluşturulma</dt>
                <dd className="font-medium text-ink-900">{tarihSaatMetin(irsaliye.created_at)}</dd>
              </div>
              <div className="flex flex-col gap-1">
                <dt className="text-sm font-medium text-ink-600">Tarih</dt>
                <dd className="font-medium text-ink-900">{tarihMetin(irsaliye.tarih)}</dd>
              </div>
              <div className="flex flex-col gap-1">
                <dt className="text-sm font-medium text-ink-600">Sevk Tarihi</dt>
                <dd className="font-medium text-ink-900">{tarihMetin(irsaliye.sevk_tarihi)}</dd>
              </div>
              <div className="flex flex-col gap-1">
                <dt className="text-sm font-medium text-ink-600">Teslim Alan</dt>
                <dd className="font-medium text-ink-900">{irsaliye.teslim_alan ?? '-'}</dd>
              </div>
              <div className="flex flex-col gap-1">
                <dt className="text-sm font-medium text-ink-600">Araç Plakası</dt>
                <dd className="font-medium text-ink-900">{irsaliye.arac_plaka ?? '-'}</dd>
              </div>
              <div className="flex flex-col gap-1">
                <dt className="text-sm font-medium text-ink-600">Şoför Adı</dt>
                <dd className="font-medium text-ink-900">{irsaliye.sofor_adi ?? '-'}</dd>
              </div>
              <div className="flex flex-col gap-1">
                <dt className="text-sm font-medium text-ink-600">Şoför TCKN</dt>
                <dd className="font-medium text-ink-900">{irsaliye.sofor_tckn ?? '-'}</dd>
              </div>
              <div className="flex flex-col gap-1 sm:col-span-2 lg:col-span-2">
                <dt className="text-sm font-medium text-ink-600">Teslimat Adresi</dt>
                <dd className="font-medium text-ink-900">
                  {[irsaliye.teslimat_adres, irsaliye.teslimat_ilce, irsaliye.teslimat_il, irsaliye.teslimat_posta_kodu]
                    .filter((parca) => parca)
                    .join(', ') || '-'}
                </dd>
              </div>
              <div className="flex flex-col gap-1">
                <dt className="text-sm font-medium text-ink-600">Açıklama</dt>
                <dd className="font-medium text-ink-900">{irsaliye.aciklama ?? '-'}</dd>
              </div>
            </dl>
          </Card>

          <Card baslik="Satırlar" baslikDuzeyi={2}>
            <ResponsiveTable
              etiket="İrsaliye satırları"
              columns={satirKolonlari}
              satirlar={irsaliye.satirlar}
              satirAnahtari={(s) => s.id}
            />
          </Card>
        </>
      )}
    </div>
  );
}

export default function IrsaliyeDetayPage() {
  return (
    <Suspense fallback={<Skeleton varyant="kart" adet={2} etiket="İrsaliye yükleniyor" />}>
      <IrsaliyeDetay />
    </Suspense>
  );
}
