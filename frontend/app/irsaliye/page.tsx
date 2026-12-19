'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  Alert,
  Badge,
  Button,
  Card,
  Checkbox,
  EmptyState,
  Field,
  PageHeader,
  Pagination,
  ResponsiveTable,
  Select,
  Skeleton,
  type BadgeDurum,
  type TabloKolonu,
} from '@/components/ui';
import { apiCall, hasSession } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { sayfaKesimi, sayfaSorgusu } from '@/components/Sayfalama';
import { tarihMetin } from '@/lib/bicim';
import { Fatura, TarafBilgi, karsiTaraf } from '@/lib/fatura';
import {
  DURUM_ETIKET,
  Irsaliye,
  IrsaliyeDurum,
  TIP_ETIKET,
  irsaliyeHataMesaji,
} from '@/lib/irsaliye';

type IrsaliyeGorunum = Irsaliye & {
  alici_bilgi: TarafBilgi | null;
  satici_bilgi: TarafBilgi | null;
};

const DURUM_ROZETI: Record<IrsaliyeDurum, BadgeDurum> = {
  taslak: 'taslak',
  onayli: 'onayli',
  iptal: 'iptal',
  faturalandi: 'onayli',
};

export default function IrsaliyeListePage() {
  const router = useRouter();
  const [irsaliyeler, setIrsaliyeler] = useState<IrsaliyeGorunum[]>([]);
  const [tip, setTip] = useState('');
  const [durum, setDurum] = useState('');
  const [faturalanmamis, setFaturalanmamis] = useState(false);
  const [sayfa, setSayfa] = useState(1);
  const [secili, setSecili] = useState<Set<string>>(new Set());
  const [birlestirOnay, setBirlestirOnay] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState('');
  const tenantView = useTenantView();

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
    }
  }, [router]);

  useEffect(() => {
    if (!hasSession()) return;
    async function yukle() {
      try {
        setIsLoading(true);
        setError('');
        const q = new URLSearchParams(sayfaSorgusu(sayfa));
        if (tip) q.set('tip', tip);
        if (durum) q.set('durum', durum);
        if (faturalanmamis) q.set('faturalanmamis', 'true');
        const response = await apiCall(`/api/irsaliye?${q.toString()}`);
        if (!response.ok) {
          throw new Error(await irsaliyeHataMesaji(response, 'İrsaliyeler yüklenemedi'));
        }
        setIrsaliyeler((await response.json()) as IrsaliyeGorunum[]);
        setSecili(new Set());
        setBirlestirOnay(false);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'İrsaliyeler yüklenemedi');
      } finally {
        setIsLoading(false);
      }
    }
    yukle();
  }, [tip, durum, faturalanmamis, sayfa]);

  const { kayitlar: irsaliyeListesi, sonrakiVar } = sayfaKesimi(irsaliyeler);
  const secilenler = irsaliyeListesi.filter((i) => secili.has(i.id));
  const secimHatasi =
    new Set(secilenler.map((i) => i.tip)).size > 1 || new Set(secilenler.map((i) => i.cari_id)).size > 1
      ? 'Yalnız aynı cari ve aynı tipteki irsaliyeler tek faturada birleştirilebilir'
      : '';
  const birlestirilebilir = secilenler.length > 0 && secimHatasi === '';

  function secimDegistir(id: string) {
    setBirlestirOnay(false);
    setSecili((prev) => {
      const yeni = new Set(prev);
      if (yeni.has(id)) yeni.delete(id);
      else yeni.add(id);
      return yeni;
    });
  }

  async function birlestirVeFaturala() {
    setIsBusy(true);
    setError('');
    try {
      const response = await apiCall('/api/irsaliye/fatura', {
        method: 'POST',
        body: JSON.stringify({ irsaliye_ids: secilenler.map((i) => i.id) }),
      });
      if (!response.ok) {
        throw new Error(await irsaliyeHataMesaji(response, 'Fatura oluşturulamadı'));
      }
      const fatura = (await response.json()) as Fatura;
      router.push(`/fatura/${fatura.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Fatura oluşturulamadı');
      setBirlestirOnay(false);
      setIsBusy(false);
    }
  }

  const kolonlar: TabloKolonu<IrsaliyeGorunum>[] = [
    ...(tenantView
      ? []
      : [
          {
            anahtar: 'secim',
            baslik: 'Seç',
            hucre: (i: IrsaliyeGorunum) => (
              <input
                type="checkbox"
                aria-label={`${i.no ?? 'Taslak'} seç`}
                checked={secili.has(i.id)}
                disabled={i.durum !== 'onayli'}
                onChange={() => secimDegistir(i.id)}
                className="size-5 accent-brand-600 disabled:opacity-40"
              />
            ),
          },
        ]),
    {
      anahtar: 'no',
      baslik: 'No',
      mobilde: 'baslik',
      hucre: (i) => (
        <Link href={`/irsaliye/${i.id}`} className="font-semibold text-brand-700 underline-offset-2 hover:underline">
          {i.no || 'Taslak'}
        </Link>
      ),
    },
    {
      anahtar: 'durum',
      baslik: 'Durum',
      mobilde: 'ust-sag',
      hucre: (i) => <Badge durum={DURUM_ROZETI[i.durum] ?? 'taslak'}>{DURUM_ETIKET[i.durum] ?? i.durum}</Badge>,
    },
    {
      anahtar: 'tip',
      baslik: 'Tip',
      hucre: (i) => TIP_ETIKET[i.tip] ?? i.tip,
    },
    {
      anahtar: 'cari',
      baslik: 'Cari',
      hucre: (i) => karsiTaraf(i)?.unvan ?? '-',
    },
    {
      anahtar: 'tarih',
      baslik: 'Tarih',
      hucre: (i) => <span className="whitespace-nowrap">{tarihMetin(i.tarih)}</span>,
    },
    {
      anahtar: 'kalem',
      baslik: 'Kalem',
      hizala: 'sag',
      hucre: (i) => <span className="tutar">{i.satirlar.length}</span>,
    },
  ];

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="İrsaliyeler"
        aciklama="Satış ve alış irsaliyelerini takip edin; onaylı irsaliyeleri tek faturada toplayın."
        eylemler={
          tenantView ? (
            <Alert tonu="uyari">Salt okunur görünüm</Alert>
          ) : (
            <>
              <Button onClick={() => router.push('/irsaliye/yeni?tip=satis')}>Yeni Satış İrsaliyesi</Button>
              <Button variant="ikincil" onClick={() => router.push('/irsaliye/yeni?tip=alis')}>
                Yeni Alış İrsaliyesi
              </Button>
            </>
          )
        }
      />

      {error && <Alert tonu="hata">{error}</Alert>}

      {!tenantView && secilenler.length > 0 && (
        <Card>
          <div className="flex flex-col gap-4 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
            <div className="flex flex-col gap-1 text-base text-ink-900">
              <span className="font-semibold">{secilenler.length} irsaliye seçili</span>
              {secimHatasi && <span className="text-danger-800">{secimHatasi}</span>}
            </div>
            {birlestirOnay ? (
              <div role="group" aria-label="Onay" className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
                <span className="text-base text-ink-800">Seçili irsaliyeler tek faturaya dönüştürülsün mü?</span>
                <Button onClick={birlestirVeFaturala} yukleniyor={isBusy}>
                  Evet, faturaya dönüştür
                </Button>
                <Button variant="ikincil" onClick={() => setBirlestirOnay(false)} disabled={isBusy}>
                  Vazgeç
                </Button>
              </div>
            ) : (
              <Button onClick={() => setBirlestirOnay(true)} disabled={!birlestirilebilir || isBusy}>
                Faturaya dönüştür
              </Button>
            )}
          </div>
        </Card>
      )}

      <Card>
        <div className="flex flex-col gap-5">
          <div className="grid gap-4 sm:grid-cols-3 sm:items-end">
            <Field etiket="Tip">
              <Select
                value={tip}
                onChange={(e) => {
                  setTip(e.target.value);
                  setSayfa(1);
                }}
              >
                <option value="">Tümü</option>
                <option value="satis">Satış</option>
                <option value="alis">Alış</option>
              </Select>
            </Field>
            <Field etiket="Durum">
              <Select
                value={durum}
                onChange={(e) => {
                  setDurum(e.target.value);
                  setSayfa(1);
                }}
                disabled={faturalanmamis}
              >
                <option value="">Tümü</option>
                <option value="taslak">Taslak</option>
                <option value="onayli">Onaylı</option>
                <option value="iptal">İptal</option>
                <option value="faturalandi">Faturalandı</option>
              </Select>
            </Field>
            <Checkbox
              etiket="Faturalanmamış (onaylı)"
              checked={faturalanmamis}
              onChange={(e) => {
                setFaturalanmamis(e.target.checked);
                setSayfa(1);
              }}
            />
          </div>

          {isLoading ? (
            <Skeleton varyant="satir" adet={4} etiket="İrsaliyeler yükleniyor" />
          ) : (
            <ResponsiveTable
              etiket="İrsaliye listesi"
              columns={kolonlar}
              satirlar={irsaliyeListesi}
              satirAnahtari={(i) => i.id}
              bos={<EmptyState baslik="İrsaliye bulunamadı" aciklama="Filtreleri değiştirin ya da yeni bir irsaliye oluşturun." />}
            />
          )}

          <Pagination sayfa={sayfa} sonrakiVar={sonrakiVar} yukleniyor={isLoading} onDegistir={setSayfa} />
        </div>
      </Card>
    </div>
  );
}
