'use client';

import { Suspense, useCallback } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { ArrowLeft } from 'lucide-react';
import { Alert, Button, PageHeader, Skeleton } from '@/components/ui';
import { useTenantView } from '@/lib/tenantView';
import { useAnahtarliVeri } from '@/lib/useVeri';
import { teklifIstegi, type Teklif } from '@/lib/teklif';
import { TeklifFormu } from '../../TeklifFormu';

function TeklifDuzenle() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const id = params.id;
  const tenantView = useTenantView();
  const getir = useCallback(() => teklifIstegi<Teklif>(`/api/teklif/${id}`, 'Teklif yüklenemedi'), [id]);
  const { veri, hata, yukleniyor } = useAnahtarliVeri(id, getir, 'Teklif yüklenemedi');

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        baslik="Teklifi düzenle"
        aciklama={veri ? `${veri.no} numaralı teklif` : undefined}
        geri={
          <Button variant="hayalet" boyut="sm" ikon={ArrowLeft} onClick={() => router.push(`/teklif/${id}`)}>
            Teklife dön
          </Button>
        }
      />
      {yukleniyor && <Skeleton varyant="kart" adet={2} etiket="Teklif yükleniyor" />}
      {!yukleniyor && hata && <Alert tonu="hata">{hata}</Alert>}
      {!yukleniyor && veri && tenantView && (
        <Alert tonu="bilgi">Salt okunur görünümde teklif düzenlenemez.</Alert>
      )}
      {!yukleniyor && veri && !tenantView && veri.durum !== 'taslak' && (
        <Alert tonu="uyari">Yalnız taslak teklif düzenlenebilir.</Alert>
      )}
      {!yukleniyor && veri && !tenantView && veri.durum === 'taslak' && (
        <TeklifFormu key={veri.id} baslangic={veri} />
      )}
    </div>
  );
}

export default function TeklifDuzenlePage() {
  return (
    <Suspense fallback={<Skeleton varyant="kart" adet={2} etiket="Teklif yükleniyor" />}>
      <TeklifDuzenle />
    </Suspense>
  );
}
