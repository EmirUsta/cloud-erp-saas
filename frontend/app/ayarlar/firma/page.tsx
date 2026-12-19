'use client';

import { Suspense, useCallback, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { Alert, Button, Card, PageHeader, Skeleton } from '@/components/ui';
import { getErrorMessage, apiCall } from '@/lib/api';
import { benBilgisi } from '@/lib/kullanici';
import { SUNUCU_HATASI } from '@/lib/hesap';
import { useTenantView } from '@/lib/tenantView';
import { useYukleme } from '@/lib/useYukleme';
import { FirmaFormu, type FirmaProfili } from './FirmaFormu';

function geriYoluGuvenli(deger: string | null): string | null {
  if (!deger || !deger.startsWith('/') || deger.startsWith('//') || deger.startsWith('/\\')) return null;
  return deger;
}

function FirmaBilgileriIcerik() {
  const geriYol = geriYoluGuvenli(useSearchParams().get('donus'));
  const tenantView = useTenantView();
  const [profil, setProfil] = useState<FirmaProfili | null>(null);
  const [yuklendi, setYuklendi] = useState(false);
  const [roller, setRoller] = useState<string[] | null>(null);
  const [loadError, setLoadError] = useState('');
  const [kaydedildi, setKaydedildi] = useState(false);

  const yukle = useCallback(async () => {
    setLoadError('');
    try {
      const [yanit, ben] = await Promise.all([
        apiCall('/api/efatura/firma-profili'),
        tenantView ? null : benBilgisi(),
      ]);
      if (yanit.status === 404) {
        setProfil(null);
      } else if (!yanit.ok) {
        setLoadError(await getErrorMessage(yanit, 'Firma bilgileri yüklenemedi'));
        return;
      } else {
        setProfil((await yanit.json()) as FirmaProfili);
      }
      setRoller(ben?.roles ?? []);
      setYuklendi(true);
    } catch {
      setLoadError(SUNUCU_HATASI);
    }
  }, [tenantView]);

  const yenile = useYukleme(yukle);

  const muhasebeYetkili = roller?.some((rol) => rol === 'yonetici' || rol === 'muhasebe') ?? false;
  const yazabilir = !tenantView && muhasebeYetkili;

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="Firma Bilgileri"
        aciklama="Fatura, teklif ve irsaliye PDF'lerinde ve e-Faturada bu bilgiler kullanılır."
        geri={
          <Link href="/panel" className="inline-flex min-h-11 items-center font-semibold text-brand-700 hover:underline">
            Panele dön
          </Link>
        }
      />

      {!yuklendi && !loadError && <Skeleton varyant="kart" adet={1} etiket="Firma bilgileri yükleniyor" />}

      {loadError && (
        <Alert tonu="hata" eylem={<Button type="button" variant="ikincil" onClick={yenile}>Yeniden dene</Button>}>
          {loadError}
        </Alert>
      )}

      {kaydedildi && (
        <Alert
          tonu="basari"
          rol="status"
          eylem={geriYol ? <Button variant="ikincil" href={geriYol}>Belgeye geri dön</Button> : undefined}
        >
          Firma bilgileri kaydedildi.
        </Alert>
      )}

      {yuklendi && !profil && (
        <Alert tonu="bilgi">
          Firma bilgileri henüz girilmemiş. Fatura ve teklif PDF&apos;leri oluşturmak için unvan ve VKN / TCKN bilgilerini kaydedin.
        </Alert>
      )}

      {yuklendi && !yazabilir && (
        <Alert tonu="uyari">
          {tenantView
            ? 'Müşavir görünümündesiniz. Firma bilgileri yalnızca okunur.'
            : 'Firma bilgilerini yalnızca yönetici veya muhasebe kullanıcıları değiştirebilir.'}
        </Alert>
      )}

      {yuklendi && !loadError && (
        <Card>
          <FirmaFormu
            profil={profil}
            kilitli={!yazabilir}
            onKaydedildi={(yeni) => {
              setProfil(yeni);
              setKaydedildi(true);
            }}
          />
        </Card>
      )}
    </div>
  );
}

export default function FirmaBilgileriPage() {
  return (
    <Suspense
      fallback={
        <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
          <Skeleton varyant="kart" adet={1} etiket="Firma bilgileri yükleniyor" />
        </div>
      }
    >
      <FirmaBilgileriIcerik />
    </Suspense>
  );
}
