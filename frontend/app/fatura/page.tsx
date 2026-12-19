'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Plus } from 'lucide-react';
import { apiCall, hasSession, getErrorMessage } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { tarihMetin, paraMetin } from '@/lib/bicim';
import {
  Alert,
  Badge,
  Button,
  EmptyState,
  PageHeader,
  Pagination,
  ResponsiveTable,
  Skeleton,
  type TabloKolonu,
} from '@/components/ui';
import { sayfaKesimi, sayfaSorgusu } from '@/components/Sayfalama';
import { Fatura, karsiTaraf } from '@/lib/fatura';

const TIP_SECENEKLERI = [
  { anahtar: '', etiket: 'Tümü' },
  { anahtar: 'satis', etiket: 'Satış' },
  { anahtar: 'alis', etiket: 'Alış' },
];

const DURUM_SECENEKLERI = [
  { anahtar: '', etiket: 'Tümü' },
  { anahtar: 'taslak', etiket: 'Taslak' },
  { anahtar: 'onayli', etiket: 'Onaylı' },
  { anahtar: 'iptal', etiket: 'İptal' },
];

interface CipSecenek {
  anahtar: string;
  etiket: string;
}

function FiltreCipleri({
  etiket,
  secenekler,
  secili,
  onSec,
}: {
  etiket: string;
  secenekler: CipSecenek[];
  secili: string;
  onSec: (anahtar: string) => void;
}) {
  return (
    <div className="flex flex-col gap-2">
      <span className="text-sm font-medium text-ink-600">{etiket}</span>
      <div role="group" aria-label={etiket} className="flex flex-wrap gap-2">
        {secenekler.map((s) => {
          const on = secili === s.anahtar;
          return (
            <Button
              key={s.anahtar || 'tumu'}
              variant={on ? 'ikincil' : 'hayalet'}
              boyut="sm"
              aria-pressed={on}
              onClick={() => onSec(s.anahtar)}
              className={on ? 'border-brand-600 bg-brand-50 text-brand-800' : undefined}
            >
              {s.etiket}
            </Button>
          );
        })}
      </div>
    </div>
  );
}

function tutarHucresi(f: Fatura) {
  return (
    <span className="tutar">
      {paraMetin(f.genel_toplam)} {f.para_birimi}
      {f.para_birimi !== 'TRY' && f.genel_toplam_tl !== null && (
        <span className="block text-sm font-normal text-ink-600">{paraMetin(f.genel_toplam_tl)} TL</span>
      )}
    </span>
  );
}

const KOLONLAR: TabloKolonu<Fatura>[] = [
  { anahtar: 'no', baslik: 'No', hucre: (f) => f.no ?? 'Numarasız', mobilde: 'alt' },
  { anahtar: 'tarih', baslik: 'Tarih', hucre: (f) => tarihMetin(f.tarih), mobilde: 'alt' },
  { anahtar: 'karsi', baslik: 'Karşı taraf', hucre: (f) => karsiTaraf(f)?.unvan ?? '-', mobilde: 'baslik' },
  { anahtar: 'tutar', baslik: 'Tutar', hizala: 'sag', hucre: tutarHucresi, mobilde: 'ust-sag' },
  { anahtar: 'durum', baslik: 'Durum', hucre: (f) => <Badge durum={f.durum} />, mobilde: 'alt' },
];

export default function FaturaListePage() {
  const router = useRouter();
  const [faturalar, setFaturalar] = useState<Fatura[]>([]);
  const [tip, setTip] = useState('');
  const [durum, setDurum] = useState('');
  const [sayfa, setSayfa] = useState(1);
  const [yenileme, setYenileme] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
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
        const response = await apiCall(`/api/fatura?${q.toString()}`);
        if (!response.ok) {
          throw new Error(await getErrorMessage(response, 'Faturalar yüklenemedi'));
        }
        setFaturalar((await response.json()) as Fatura[]);
      } catch (err) {
        setFaturalar([]);
        setError(err instanceof Error ? err.message : 'Faturalar yüklenemedi');
      } finally {
        setIsLoading(false);
      }
    }
    yukle();
  }, [tip, durum, sayfa, yenileme]);

  const { kayitlar: faturaListesi, sonrakiVar } = sayfaKesimi(faturalar);

  function yeniFatura() {
    router.push(`/fatura/yeni?tip=${tip === 'alis' ? 'alis' : 'satis'}`);
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        baslik="Faturalar"
        eylemler={
          tenantView ? undefined : (
            <Button ikon={Plus} onClick={yeniFatura}>
              Yeni Fatura
            </Button>
          )
        }
      />

      {tenantView && <Alert tonu="uyari">Salt okunur görünüm</Alert>}

      <div className="flex flex-col gap-4">
        <FiltreCipleri
          etiket="Tip"
          secenekler={TIP_SECENEKLERI}
          secili={tip}
          onSec={(anahtar) => {
            setTip(anahtar);
            setSayfa(1);
          }}
        />
        <FiltreCipleri
          etiket="Durum"
          secenekler={DURUM_SECENEKLERI}
          secili={durum}
          onSec={(anahtar) => {
            setDurum(anahtar);
            setSayfa(1);
          }}
        />
      </div>

      {error ? (
        <Alert
          tonu="hata"
          eylem={
            <Button variant="ikincil" boyut="sm" onClick={() => setYenileme((n) => n + 1)}>
              Yeniden dene
            </Button>
          }
        >
          {error}
        </Alert>
      ) : isLoading ? (
        <Skeleton varyant="kart" adet={3} etiket="Faturalar yükleniyor" />
      ) : (
        <ResponsiveTable
          etiket="Faturalar"
          columns={KOLONLAR}
          satirlar={faturaListesi}
          satirAnahtari={(f) => f.id}
          onSatirTikla={(f) => router.push(`/fatura/${f.id}`)}
          bos={
            <EmptyState
              baslik="Fatura bulunamadı"
              aciklama={
                tenantView
                  ? 'Bu görünümde henüz fatura yok.'
                  : 'Filtreleri değiştirin ya da ilk faturanızı oluşturun.'
              }
              eylem={
                tenantView ? undefined : (
                  <Button ikon={Plus} onClick={yeniFatura}>
                    Yeni Fatura
                  </Button>
                )
              }
            />
          }
        />
      )}

      {!error && !isLoading && (
        <Pagination sayfa={sayfa} sonrakiVar={sonrakiVar} onDegistir={setSayfa} />
      )}
    </div>
  );
}
