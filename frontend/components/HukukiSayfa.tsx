import type { ReactNode } from 'react';
import Link from 'next/link';
import { MARKA } from '@/lib/marka';

export interface HukukiSayfaProps {
  baslik: string;
  children: ReactNode;
}

const DIGER_SAYFALAR = [
  { etiket: 'Gizlilik Politikası', yol: '/gizlilik' },
  { etiket: 'Kullanım Koşulları', yol: '/kullanim-kosullari' },
  { etiket: 'Aydınlatma Metni', yol: '/aydinlatma' },
  { etiket: 'Mesafeli Satış Sözleşmesi', yol: '/mesafeli-satis' },
  { etiket: 'Ön Bilgilendirme Formu', yol: '/on-bilgilendirme' },
];

const GUNCELLEME_TARIHI = process.env.NEXT_PUBLIC_GUNCELLEME_TARIHI ?? '[GÜNCELLEME TARİHİ]';

export default function HukukiSayfa({ baslik, children }: HukukiSayfaProps) {
  return (
    <div className="min-h-dvh bg-zemin text-ink-900">
      <header className="border-b border-kenar bg-yuzey">
        <div className="mx-auto flex max-w-3xl items-center justify-between px-4 py-2">
          <Link
            href="/login"
            className="inline-flex min-h-11 items-center rounded-md font-semibold text-brand-700 underline-offset-4 hover:underline"
          >
            {MARKA.ad}
          </Link>
          <Link
            href="/login"
            className="inline-flex min-h-11 items-center rounded-md px-2 text-sm font-medium text-ink-700 underline-offset-4 hover:underline"
          >
            Giriş yap
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-3xl px-4 py-8">
        <div
          role="note"
          className="mb-6 rounded-lg border border-warning-300 bg-warning-50 p-4 text-sm font-medium text-warning-800"
        >
          Taslak metin — yayın öncesi hukukçu teyidi gerekir.
        </div>

        <h1 className="mb-2 text-2xl font-bold">{baslik}</h1>
        <p className="mb-6 text-sm text-ink-600">Son güncelleme: {GUNCELLEME_TARIHI}</p>

        <div className="rounded-lg border border-kenar bg-yuzey p-5 text-sm leading-relaxed text-ink-800 shadow-sm sm:p-8 [&_h2]:mb-3 [&_h2]:mt-8 [&_h2]:text-lg [&_h2]:font-semibold [&_h2]:text-ink-900 [&_p]:mb-3 [&_ul]:mb-3 [&_ul]:list-disc [&_ul]:pl-6 [&_li]:mb-1">
          {children}
        </div>
      </main>

      <footer className="border-t border-kenar bg-yuzey">
        <nav aria-label="Hukuki sayfalar" className="mx-auto flex max-w-3xl flex-wrap gap-x-2 gap-y-1 px-4 py-4 text-sm">
          {DIGER_SAYFALAR.map((s) => (
            <Link
              key={s.yol}
              href={s.yol}
              className="inline-flex min-h-11 items-center rounded-md px-2 font-medium text-brand-700 underline-offset-4 hover:underline"
            >
              {s.etiket}
            </Link>
          ))}
          <Link
            href="/login"
            className="inline-flex min-h-11 items-center rounded-md px-2 font-medium text-brand-700 underline-offset-4 hover:underline"
          >
            Giriş sayfası
          </Link>
        </nav>
      </footer>
    </div>
  );
}
