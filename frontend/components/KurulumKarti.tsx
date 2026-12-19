'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui';
import { hasSession } from '@/lib/api';
import { kurulumDurumuGetir, type KurulumDurumu } from '@/lib/kurulum';

export default function KurulumKarti() {
  const [durum, setDurum] = useState<KurulumDurumu | null>(null);

  useEffect(() => {
    if (!hasSession()) return;
    let iptal = false;
    kurulumDurumuGetir()
      .then((veri) => {
        if (!iptal) setDurum(veri);
      })
      .catch(() => {
        if (!iptal) setDurum(null);
      });
    return () => {
      iptal = true;
    };
  }, []);

  if (!durum || durum.toplam === 0 || durum.tamamlanan >= durum.toplam) return null;

  const oran = Math.round((durum.tamamlanan / durum.toplam) * 100);

  return (
    <Card
      baslik="Kurulum"
      aciklama={`${durum.tamamlanan} / ${durum.toplam} adım tamamlandı`}
      eylem={
        <Link
          href="/kurulum"
          className="inline-flex min-h-11 items-center justify-center rounded-md bg-brand-600 px-5 text-base font-semibold text-white shadow-sm transition-colors hover:bg-brand-700 active:bg-brand-800"
        >
          Kurulumu tamamla
        </Link>
      }
    >
      <div
        role="progressbar"
        aria-label="Kurulum ilerlemesi"
        aria-valuemin={0}
        aria-valuemax={durum.toplam}
        aria-valuenow={durum.tamamlanan}
        className="h-3 w-full overflow-hidden rounded-full bg-ink-200"
      >
        <div className="h-full rounded-full bg-brand-600 transition-[width]" style={{ width: `${oran}%` }} />
      </div>
    </Card>
  );
}
