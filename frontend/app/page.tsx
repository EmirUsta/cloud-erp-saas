'use client';

import { useEffect, useSyncExternalStore } from 'react';
import { useRouter } from 'next/navigation';
import { hasSession } from '@/lib/api';
import { MARKA } from '@/lib/marka';
import { Button, Card, Spinner } from '@/components/ui';
import { YasalBaglantilar } from '@/components/KimlikDuzeni';

const OZELLIKLER = [
  {
    baslik: 'Telefondan fatura',
    aciklama: 'Müşterinize birkaç dokunuşla fatura kesin ve belgeyi hemen paylaşın.',
  },
  {
    baslik: 'Tahsilat takibi',
    aciklama: 'Ödemelerinizi, açık hesaplarınızı ve vadeli çeklerinizi tek ekrandan izleyin.',
  },
  {
    baslik: 'Müşavirle paylaşım',
    aciklama: 'Mali müşavirinizi davet edin; belgeler ve kayıtlar aynı yerde olsun.',
  },
];

function sessizAbone() {
  return () => {};
}

export default function Home() {
  const router = useRouter();
  const oturumVar = useSyncExternalStore(sessizAbone, hasSession, () => null);

  useEffect(() => {
    if (oturumVar) router.replace('/panel');
  }, [oturumVar, router]);

  if (oturumVar !== false) {
    return (
      <div className="flex min-h-dvh items-center justify-center bg-zemin">
        <Spinner etiket="Yükleniyor" />
      </div>
    );
  }

  return (
    <div className="-mb-20 flex min-h-dvh flex-col bg-zemin">
      <header className="mx-auto flex w-full max-w-5xl items-center px-4 py-5 sm:px-6">
        <p className="text-lg font-bold text-brand-700">{MARKA.ad}</p>
      </header>

      <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-12 px-4 pb-10 pt-6 sm:px-6 sm:pt-14">
        <section className="flex max-w-2xl flex-col gap-6">
          <h1 className="text-3xl font-bold leading-tight text-ink-900 sm:text-5xl">
            Faturanı telefondan kes, tahsilatını takip et, müşavirinle anında paylaş
          </h1>
          <p className="text-lg text-ink-600">
            {MARKA.ad}, küçük işletmeler ve mali müşavirler için fatura ve cari takibi programıdır.
          </p>
          <div className="flex flex-col gap-3 sm:flex-row">
            <Button boyut="lg" className="sm:min-w-56" onClick={() => router.push('/kayit')}>
              Ücretsiz dene
            </Button>
            <Button variant="ikincil" boyut="lg" className="sm:min-w-56" onClick={() => router.push('/login')}>
              Giriş yap
            </Button>
          </div>
        </section>

        <section aria-label="Öne çıkan özellikler" className="grid gap-4 sm:grid-cols-3">
          {OZELLIKLER.map((ozellik) => (
            <Card key={ozellik.baslik} baslik={ozellik.baslik} baslikDuzeyi={2}>
              <p className="text-base text-ink-700">{ozellik.aciklama}</p>
            </Card>
          ))}
        </section>

        <footer className="mt-auto">
          <YasalBaglantilar />
        </footer>
      </main>
    </div>
  );
}
