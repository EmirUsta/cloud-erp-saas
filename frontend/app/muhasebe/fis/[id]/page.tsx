'use client';

import { Suspense, useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { apiCall, hasSession, getErrorMessage } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { Alert, Badge, Button, Card, OnayPaneli, PageHeader, Skeleton, Stat } from '@/components/ui';
import { HataKutusu, RaporHucre, RaporTablo } from '@/app/muhasebe/rapor/RaporKabugu';
import {
  Fis,
  FIS_DURUM_ETIKET,
  KAYNAK_ETIKET,
  fisGetir,
  kalemTutarMetin,
  kalemleriTopla,
  tarihMetin,
  tutarMetin,
} from '@/lib/muhasebe';

function FisDetay() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [fis, setFis] = useState<Fis | null>(null);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [hata, setHata] = useState('');
  const [tersOnay, setTersOnay] = useState(false);
  const [isBusy, setIsBusy] = useState(false);
  const tenantView = useTenantView();

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    let iptal = false;
    fisGetir(id)
      .then((f) => {
        if (!iptal) setFis(f);
      })
      .catch((err) => {
        if (!iptal) setHata(err instanceof Error ? err.message : 'Fiş yüklenemedi');
      })
      .finally(() => {
        if (!iptal) setYukleniyor(false);
      });
    return () => {
      iptal = true;
    };
  }, [id, router]);

  async function tersCevir() {
    if (!fis) return;
    setIsBusy(true);
    setHata('');
    try {
      const response = await apiCall(`/api/muhasebe/fisler/${fis.id}/ters`, {
        method: 'POST',
        body: JSON.stringify({}),
      });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'Ters fiş oluşturulamadı'));
      }
      const yeni = (await response.json()) as Fis;
      router.push(`/muhasebe/fis/${yeni.id}`);
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Ters fiş oluşturulamadı');
      setTersOnay(false);
      setIsBusy(false);
    }
  }

  const toplam = fis ? kalemleriTopla(fis.kalemler) : null;

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <div>
        <Link
          href="/muhasebe/fis"
          className="inline-flex min-h-11 items-center text-base font-semibold text-brand-700 underline-offset-4 hover:underline"
        >
          Fişlere dön
        </Link>
      </div>

      {hata && <HataKutusu mesaj={hata} />}

      {yukleniyor ? (
        <Skeleton varyant="kart" adet={2} etiket="Fiş yükleniyor" />
      ) : !fis || !toplam ? null : (
        <>
          <PageHeader
            baslik={`${fis.fis_no}/${fis.yil}`}
            aciklama={
              <span className="inline-flex flex-wrap items-center gap-2">
                <Badge durum="onayli">{FIS_DURUM_ETIKET[fis.durum] ?? fis.durum}</Badge>
              </span>
            }
            eylemler={
              tenantView ? (
                <Alert tonu="uyari">Salt okunur görünüm</Alert>
              ) : (
                fis.kaynak_tip !== 'iptal' && (
                  <Button variant="ikincil" onClick={() => setTersOnay(true)} disabled={isBusy || tersOnay}>
                    Ters Fiş
                  </Button>
                )
              )
            }
          />

          {tersOnay && !tenantView && (
            <OnayPaneli
              baslik="Ters fiş oluşturulsun mu?"
              mesaj="Bu fişin ters kaydı bugünün tarihiyle oluşturulur. Mevcut fiş değiştirilmez; ters kayıt silinemez."
              onayMetni="Ters Fişi Oluştur"
              tehlikeli
              onOnay={tersCevir}
              onVazgec={() => setTersOnay(false)}
            />
          )}

          <Card>
            <dl className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <dt className="text-base text-ink-600">Tarih</dt>
                <dd className="text-base font-medium text-ink-900">{tarihMetin(fis.tarih)}</dd>
              </div>
              <div>
                <dt className="text-base text-ink-600">Kaynak</dt>
                <dd className="text-base font-medium text-ink-900">{KAYNAK_ETIKET[fis.kaynak_tip] ?? fis.kaynak_tip}</dd>
              </div>
              <div className="md:col-span-2">
                <dt className="text-base text-ink-600">Açıklama</dt>
                <dd className="text-base font-medium text-ink-900">{fis.aciklama ?? '-'}</dd>
              </div>
              {fis.ters_fis_id && (
                <div className="md:col-span-2">
                  <dt className="text-base text-ink-600">Ters kayıt ilişkisi</dt>
                  <dd>
                    <Link
                      href={`/muhasebe/fis/${fis.ters_fis_id}`}
                      className="inline-flex min-h-11 items-center font-semibold text-brand-700 underline-offset-4 hover:underline"
                    >
                      Ters çevrilen fişi göster
                    </Link>
                  </dd>
                </div>
              )}
            </dl>
          </Card>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <Stat etiket="Toplam borç" deger={tutarMetin(toplam.borc)} tutar />
            <Stat etiket="Toplam alacak" deger={tutarMetin(toplam.alacak)} tutar />
          </div>

          <Card baslik="Kalemler">
            <RaporTablo
              etiket="Fiş kalemleri"
              kolonlar={[
                { etiket: 'Sıra', sabit: true },
                { etiket: 'Hesap' },
                { etiket: 'Açıklama' },
                { etiket: 'Borç', sag: true },
                { etiket: 'Alacak', sag: true },
              ]}
              altBilgi={
                <tr>
                  <RaporHucre colSpan={3} vurgu>Toplam</RaporHucre>
                  <RaporHucre sag tutar vurgu>{tutarMetin(toplam.borc)}</RaporHucre>
                  <RaporHucre sag tutar vurgu>{tutarMetin(toplam.alacak)}</RaporHucre>
                </tr>
              }
            >
              {fis.kalemler.map((k) => (
                <tr key={k.sira}>
                  <RaporHucre sabit>{k.sira + 1}</RaporHucre>
                  <RaporHucre>
                    <span className="font-mono">{k.hesap_kod}</span> {k.hesap_ad}
                  </RaporHucre>
                  <RaporHucre>{k.aciklama ?? ''}</RaporHucre>
                  <RaporHucre sag tutar>{kalemTutarMetin(k.borc)}</RaporHucre>
                  <RaporHucre sag tutar>{kalemTutarMetin(k.alacak)}</RaporHucre>
                </tr>
              ))}
            </RaporTablo>
          </Card>
        </>
      )}
    </div>
  );
}

export default function FisDetayPage() {
  return (
    <Suspense fallback={<Skeleton varyant="kart" adet={2} etiket="Fiş yükleniyor" />}>
      <FisDetay />
    </Suspense>
  );
}
