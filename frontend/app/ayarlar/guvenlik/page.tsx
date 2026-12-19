'use client';

import { useCallback, useState } from 'react';
import Link from 'next/link';
import { Alert, Card, PageHeader, Skeleton } from '@/components/ui';
import { apiCall } from '@/lib/api';
import { istekHatasi, SUNUCU_HATASI } from '@/lib/hesap';
import { useYukleme } from '@/lib/useYukleme';
import IkiAsamaliBolumu from '@/components/IkiAsamaliBolumu';

export default function GuvenlikAyarlariPage() {
  const [aktif, setAktif] = useState<boolean | null>(null);
  const [loadError, setLoadError] = useState('');

  const yukle = useCallback(async () => {
    try {
      const res = await apiCall('/api/auth/me');
      setLoadError('');
      if (!res.ok) {
        setLoadError(await istekHatasi(res, 'Hesap bilgileri yüklenemedi'));
        return;
      }
      const data = await res.json();
      setAktif(Boolean(data.iki_asamali_aktif));
    } catch {
      setLoadError(SUNUCU_HATASI);
    }
  }, []);

  useYukleme(yukle);

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="Güvenlik Ayarları"
        aciklama="Hesabınızı iki aşamalı doğrulama ile koruyun."
        geri={
          <Link href="/panel" className="inline-flex min-h-11 items-center font-semibold text-brand-700 hover:underline">
            Panele dön
          </Link>
        }
      />

      {aktif === null && !loadError && <Skeleton varyant="kart" adet={1} etiket="Hesap bilgileri yükleniyor" />}

      {loadError && <Alert tonu="hata">{loadError}</Alert>}

      {aktif !== null && (
        <Card>
          <IkiAsamaliBolumu
            aktif={aktif}
            onDegisti={yukle}
            istek={(yol, govde) =>
              apiCall(`/api/auth${yol}`, { method: 'POST', body: JSON.stringify(govde) })
            }
          />
        </Card>
      )}
    </div>
  );
}
