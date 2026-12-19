'use client';

import { useState, type ComponentProps, type ReactNode } from 'react';
import Link from 'next/link';
import { CircleCheck, Eye, EyeOff } from 'lucide-react';
import { Card, IconButton, Input } from '@/components/ui';
import { sinif } from '@/components/ui/yardimci';
import { MARKA } from '@/lib/marka';

const FAYDALAR = [
  'Faturanı telefondan hızlıca kes',
  'Tahsilatlarını ve çeklerini tek ekrandan takip et',
  'Müşavirinle belgeleri anında paylaş',
];

const YASAL_BAGLANTILAR = [
  { etiket: 'Gizlilik', yol: '/gizlilik' },
  { etiket: 'Kullanım Koşulları', yol: '/kullanim-kosullari' },
  { etiket: 'KVKK Aydınlatma', yol: '/aydinlatma' },
  { etiket: 'Mesafeli Satış Sözleşmesi', yol: '/mesafeli-satis' },
  { etiket: 'Ön Bilgilendirme Formu', yol: '/on-bilgilendirme' },
];

export function KimlikBaglanti({
  href,
  className,
  children,
}: {
  href: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Link
      href={href}
      className={sinif(
        'inline-flex min-h-11 items-center justify-center rounded-md px-2 text-base font-medium text-brand-700 underline-offset-4 hover:underline',
        className,
      )}
    >
      {children}
    </Link>
  );
}

export function YasalBaglantilar() {
  return (
    <nav aria-label="Yasal bağlantılar" className="flex flex-wrap justify-center gap-x-1">
      {YASAL_BAGLANTILAR.map((s) => (
        <Link
          key={s.yol}
          href={s.yol}
          className="inline-flex min-h-11 items-center rounded-md px-2 text-sm text-ink-600 underline-offset-4 hover:text-ink-900 hover:underline"
        >
          {s.etiket}
        </Link>
      ))}
    </nav>
  );
}

export interface KimlikDuzeniProps {
  baslik: string;
  aciklama?: ReactNode;
  altBaglanti?: ReactNode;
  children: ReactNode;
}

export function KimlikDuzeni({ baslik, aciklama, altBaglanti, children }: KimlikDuzeniProps) {
  return (
    <div className="-mb-20 grid min-h-dvh bg-zemin lg:grid-cols-2">
      <aside className="hidden flex-col gap-10 bg-brand-700 px-12 py-14 text-white lg:flex">
        <p className="text-2xl font-bold">{MARKA.ad}</p>
        <ul className="flex flex-col gap-5">
          {FAYDALAR.map((fayda) => (
            <li key={fayda} className="flex items-start gap-3 text-lg leading-snug">
              <CircleCheck aria-hidden="true" className="mt-0.5 size-6 shrink-0 text-brand-200" />
              <span>{fayda}</span>
            </li>
          ))}
        </ul>
      </aside>

      <main className="flex flex-col items-center px-4 pb-10 pt-6 sm:px-6 lg:justify-center lg:py-12">
        <div className="flex w-full max-w-md flex-col gap-6">
          <p className="text-lg font-bold text-brand-700 lg:hidden">{MARKA.ad}</p>

          <header className="flex flex-col gap-2">
            <h1 className="text-2xl font-bold text-ink-900 sm:text-3xl">{baslik}</h1>
            {aciklama && <p className="text-base text-ink-600">{aciklama}</p>}
          </header>

          <Card>{children}</Card>

          {altBaglanti && (
            <div className="flex flex-col items-center gap-1 text-center text-base text-ink-700">{altBaglanti}</div>
          )}

          <YasalBaglantilar />
        </div>
      </main>
    </div>
  );
}

export function SifreGirdisi({ disabled, ...rest }: Omit<ComponentProps<'input'>, 'type'>) {
  const [goster, setGoster] = useState(false);
  const Ikon = goster ? EyeOff : Eye;

  return (
    <div className="relative">
      <Input {...rest} type={goster ? 'text' : 'password'} disabled={disabled} className="pe-12" />
      <IconButton
        ikon={Ikon}
        aria-label={goster ? 'Şifreyi gizle' : 'Şifreyi göster'}
        disabled={disabled}
        onClick={() => setGoster((onceki) => !onceki)}
        className="absolute end-0 top-0"
      />
    </div>
  );
}
