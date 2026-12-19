'use client';

import Link from 'next/link';
import type { FormEvent, ReactNode } from 'react';
import { FileSpreadsheet, FileText } from 'lucide-react';
import { Alert, Button, Card, EmptyState, Field, Input, PageHeader, Skeleton } from '@/components/ui';
import { sinif } from '@/components/ui/yardimci';
import type { RaporFormat } from '@/lib/muhasebe-rapor';

export type RaporAnahtari = 'mizan' | 'defter-kebir' | 'yevmiye';

const RAPOR_SEKMELERI: { anahtar: RaporAnahtari; href: string; etiket: string }[] = [
  { anahtar: 'mizan', href: '/muhasebe/rapor/mizan', etiket: 'Mizan' },
  { anahtar: 'defter-kebir', href: '/muhasebe/rapor/defter-kebir', etiket: 'Defter-i Kebir' },
  { anahtar: 'yevmiye', href: '/muhasebe/rapor/yevmiye', etiket: 'Yevmiye Defteri' },
];

export function RaporSayfasi({
  baslik,
  aciklama,
  children,
}: {
  baslik: string;
  aciklama?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <PageHeader
        baslik={baslik}
        aciklama={aciklama}
        geri={
          <Link
            href="/muhasebe"
            className="inline-flex min-h-11 items-center text-base font-semibold text-brand-700 underline-offset-4 hover:underline"
          >
            Muhasebeye dön
          </Link>
        }
      />
      {children}
    </div>
  );
}

export function RaporSekmeleri({ aktif }: { aktif: RaporAnahtari }) {
  return (
    <nav aria-label="Rapor türleri" className="flex flex-wrap gap-2">
      {RAPOR_SEKMELERI.map((sekme) => {
        const on = sekme.anahtar === aktif;
        return (
          <Link
            key={sekme.anahtar}
            href={sekme.href}
            aria-current={on ? 'page' : undefined}
            className={sinif(
              'inline-flex min-h-11 items-center rounded-md border px-4 text-base font-semibold transition-colors',
              on
                ? 'border-brand-600 bg-brand-600 text-white'
                : 'border-ink-300 bg-yuzey text-ink-800 hover:bg-ink-50',
            )}
          >
            {sekme.etiket}
          </Link>
        );
      })}
    </nav>
  );
}

export function FiltreSatiri({ children, eylem }: { children?: ReactNode; eylem: ReactNode }) {
  return (
    <Card>
      <div className="flex flex-col gap-4 sm:flex-row sm:flex-wrap sm:items-end">
        {children}
        <div className="sm:ms-auto [&>*]:w-full sm:[&>*]:w-auto">{eylem}</div>
      </div>
    </Card>
  );
}

export function FiltreFormu({
  onSubmit,
  children,
  eylem,
}: {
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  children: ReactNode;
  eylem: ReactNode;
}) {
  return (
    <form onSubmit={onSubmit}>
      <FiltreSatiri eylem={eylem}>{children}</FiltreSatiri>
    </form>
  );
}

export function TarihAraligiAlanlari({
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
      <Field etiket="Başlangıç" className="sm:w-52">
        <Input type="date" value={baslangic} onChange={(e) => onBaslangic(e.target.value)} />
      </Field>
      <Field etiket="Bitiş" className="sm:w-52">
        <Input type="date" value={bitis} onChange={(e) => onBitis(e.target.value)} />
      </Field>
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
    <div className="flex flex-wrap gap-2">
      <Button variant="ikincil" boyut="sm" ikon={FileSpreadsheet} disabled={disabled} onClick={() => onIndir('xlsx')}>
        Excel indir
      </Button>
      {pdf && (
        <Button variant="ikincil" boyut="sm" ikon={FileText} disabled={disabled} onClick={() => onIndir('pdf')}>
          PDF indir
        </Button>
      )}
    </div>
  );
}

export function HataKutusu({ mesaj }: { mesaj: string }) {
  return <Alert tonu="hata">{mesaj}</Alert>;
}

export function DengeGostergesi({
  dengeli,
  metinDengeli,
  metinDengesiz,
}: {
  dengeli: boolean;
  metinDengeli: string;
  metinDengesiz: string;
}) {
  return <Alert tonu={dengeli ? 'basari' : 'hata'}>{dengeli ? metinDengeli : metinDengesiz}</Alert>;
}

export function YukleniyorKutusu({ etiket }: { etiket: string }) {
  return <Skeleton adet={4} etiket={etiket} />;
}

export interface RaporKolon {
  etiket: string;
  sag?: boolean;
  sabit?: boolean;
}

export function RaporTablo({
  etiket,
  kolonlar,
  thead,
  altBilgi,
  children,
}: {
  etiket: string;
  kolonlar?: RaporKolon[];
  thead?: ReactNode;
  altBilgi?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div
      role="region"
      aria-label={etiket}
      tabIndex={0}
      className="overflow-x-auto rounded-lg border border-kenar bg-yuzey shadow-sm"
    >
      <table className="w-full min-w-[44rem] border-collapse text-base text-ink-900">
        <caption className="sr-only">{etiket}</caption>
        <thead className="bg-ink-50 text-ink-700">
          {thead ?? (
            <tr>
              {kolonlar?.map((kolon) => (
                <RaporBasHucre key={kolon.etiket} sag={kolon.sag} sabit={kolon.sabit}>
                  {kolon.etiket}
                </RaporBasHucre>
              ))}
            </tr>
          )}
        </thead>
        <tbody>{children}</tbody>
        {altBilgi && <tfoot>{altBilgi}</tfoot>}
      </table>
    </div>
  );
}

export function KayitTablosu({
  etiket,
  satirSayisi,
  kolonlar,
  altBilgi,
  children,
}: {
  etiket: string;
  satirSayisi: number;
  kolonlar: RaporKolon[];
  altBilgi?: ReactNode;
  children: ReactNode;
}) {
  if (satirSayisi === 0) {
    return <EmptyState baslik="Kayıt yok." className="py-6" />;
  }
  return (
    <RaporTablo etiket={etiket} kolonlar={kolonlar} altBilgi={altBilgi}>
      {children}
    </RaporTablo>
  );
}

export function AltBaslik({ children }: { children: ReactNode }) {
  return <h3 className="text-base font-semibold text-ink-800">{children}</h3>;
}

export function UyariListesi({ uyarilar }: { uyarilar: { kod: string; mesaj: string; adet: number }[] }) {
  if (uyarilar.length === 0) {
    return <p className="text-base text-ink-600">Uyarı bulunmuyor.</p>;
  }
  return (
    <ul className="flex flex-col gap-3">
      {uyarilar.map((u) => (
        <li key={u.kod}>
          <Alert tonu="uyari">
            {u.mesaj}
            {u.adet > 0 && <span className="ms-2 font-semibold">({u.adet})</span>}
          </Alert>
        </li>
      ))}
    </ul>
  );
}

export function RaporBasHucre({
  children,
  sag,
  sabit,
  colSpan,
  rowSpan,
}: {
  children: ReactNode;
  sag?: boolean;
  sabit?: boolean;
  colSpan?: number;
  rowSpan?: number;
}) {
  return (
    <th
      scope="col"
      colSpan={colSpan}
      rowSpan={rowSpan}
      className={sinif(
        'whitespace-nowrap px-4 py-3 text-sm font-semibold',
        sag ? 'text-end' : 'text-start',
        sabit && 'sticky start-0 z-10 bg-ink-50',
      )}
    >
      {children}
    </th>
  );
}

export function RaporHucre({
  children,
  sag,
  sabit,
  tutar,
  mono,
  vurgu,
  colSpan,
  className,
}: {
  children?: ReactNode;
  sag?: boolean;
  sabit?: boolean;
  tutar?: boolean;
  mono?: boolean;
  vurgu?: boolean;
  colSpan?: number;
  className?: string;
}) {
  return (
    <td
      colSpan={colSpan}
      className={sinif(
        'border-t border-kenar px-4 py-3 align-middle',
        sag && 'text-end',
        tutar && 'tutar whitespace-nowrap',
        mono && 'font-mono',
        vurgu && 'bg-brand-50 font-bold text-ink-900',
        sabit && 'sticky start-0 z-10 bg-yuzey',
        sabit && vurgu && 'bg-brand-50',
        className,
      )}
    >
      {children}
    </td>
  );
}
