'use client';

import Link from 'next/link';
import { useEffect } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { hasSession } from '@/lib/api';
import type { RaporFormat } from '@/lib/muhasebe-rapor';

export const GIRIS_ALANI =
  'border border-gray-300 rounded px-3 py-2 bg-white text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500';

export const BUTON_BIRINCIL =
  'px-4 py-2 rounded bg-blue-700 text-white font-medium hover:bg-blue-800 disabled:bg-gray-400 disabled:cursor-not-allowed';

export const BUTON_IKINCIL =
  'px-4 py-2 rounded border border-gray-300 bg-white text-gray-800 font-medium hover:bg-gray-100 disabled:text-gray-400 disabled:cursor-not-allowed';

const SEKMELER = [
  { href: '/muhasebe/rapor/mizan', etiket: 'Mizan' },
  { href: '/muhasebe/rapor/defter-kebir', etiket: 'Defter-i Kebir' },
  { href: '/muhasebe/rapor/yevmiye', etiket: 'Yevmiye Defteri' },
];

export function useOturumKontrol() {
  const router = useRouter();
  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
    }
  }, [router]);
}

export function RaporSekmeleri() {
  const pathname = usePathname();
  return (
    <nav aria-label="Rapor türleri" className="mb-6 flex flex-wrap gap-2">
      {SEKMELER.map((s) => {
        const aktif = pathname === s.href;
        return (
          <Link
            key={s.href}
            href={s.href}
            aria-current={aktif ? 'page' : undefined}
            className={`px-4 py-2 rounded text-sm font-medium border ${
              aktif
                ? 'bg-blue-700 text-white border-blue-700'
                : 'bg-white text-gray-800 border-gray-300 hover:bg-gray-100'
            }`}
          >
            {s.etiket}
          </Link>
        );
      })}
    </nav>
  );
}

export function TarihAraligi({
  baslangic,
  bitis,
  onBaslangic,
  onBitis,
}: {
  baslangic: string;
  bitis: string;
  onBaslangic: (v: string) => void;
  onBitis: (v: string) => void;
}) {
  return (
    <>
      <label className="flex flex-col gap-1 text-sm text-gray-700">
        Başlangıç
        <input
          type="date"
          value={baslangic}
          onChange={(e) => onBaslangic(e.target.value)}
          className={GIRIS_ALANI}
        />
      </label>
      <label className="flex flex-col gap-1 text-sm text-gray-700">
        Bitiş
        <input
          type="date"
          value={bitis}
          onChange={(e) => onBitis(e.target.value)}
          className={GIRIS_ALANI}
        />
      </label>
    </>
  );
}

export function IndirButonlari({
  onIndir,
  disabled,
  pdf = true,
}: {
  onIndir: (format: RaporFormat) => void;
  disabled?: boolean;
  pdf?: boolean;
}) {
  return (
    <div className="flex gap-2">
      <button type="button" className={BUTON_IKINCIL} disabled={disabled} onClick={() => onIndir('xlsx')}>
        Excel indir
      </button>
      {pdf && (
        <button type="button" className={BUTON_IKINCIL} disabled={disabled} onClick={() => onIndir('pdf')}>
          PDF indir
        </button>
      )}
    </div>
  );
}

export function HataKutusu({ mesaj }: { mesaj: string }) {
  return (
    <div role="alert" className="mb-4 rounded border border-red-300 bg-red-50 px-4 py-3 text-red-800">
      {mesaj}
    </div>
  );
}

export function DengeGostergesi({ dengeli, metinDengeli, metinDengesiz }: {
  dengeli: boolean;
  metinDengeli: string;
  metinDengesiz: string;
}) {
  return dengeli ? (
    <div role="status" className="mb-4 rounded border border-green-300 bg-green-50 px-4 py-3 font-medium text-green-800">
      {metinDengeli}
    </div>
  ) : (
    <div role="alert" className="mb-4 rounded border border-red-300 bg-red-50 px-4 py-3 font-medium text-red-800">
      {metinDengesiz}
    </div>
  );
}
