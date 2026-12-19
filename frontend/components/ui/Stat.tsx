import type { ReactNode } from 'react';
import { Minus, TrendingDown, TrendingUp, type LucideIcon } from 'lucide-react';
import { sinif } from './yardimci';

export interface StatEgilim {
  yon: 'yukari' | 'asagi' | 'yatay';
  metin: string;
  iyi?: boolean;
}

export interface StatProps {
  etiket: string;
  deger: ReactNode;
  altMetin?: ReactNode;
  egilim?: StatEgilim;
  tutar?: boolean;
  ikon?: LucideIcon;
  className?: string;
}

const EGILIM_IKON = {
  yukari: TrendingUp,
  asagi: TrendingDown,
  yatay: Minus,
} as const;

export function Stat({ etiket, deger, altMetin, egilim, tutar = false, ikon: Ikon, className }: StatProps) {
  const EgilimIkon = egilim ? EGILIM_IKON[egilim.yon] : null;
  const egilimRenk =
    egilim?.iyi === undefined ? 'text-ink-700' : egilim.iyi ? 'text-success-700' : 'text-danger-700';

  return (
    <div className={sinif('flex flex-col gap-2 rounded-lg border border-kenar bg-yuzey p-5 shadow-sm', className)}>
      <div className="flex items-start justify-between gap-3">
        <p className="text-base font-medium text-ink-700">{etiket}</p>
        {Ikon && (
          <span className="flex size-10 shrink-0 items-center justify-center rounded-md bg-brand-50 text-brand-700">
            <Ikon aria-hidden="true" className="size-5" />
          </span>
        )}
      </div>
      <p className={sinif('break-words text-3xl font-bold text-ink-900', tutar && 'tutar')}>{deger}</p>
      {(egilim || altMetin) && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-600">
          {egilim && EgilimIkon && (
            <span className={sinif('inline-flex items-center gap-1 font-semibold', egilimRenk)}>
              <EgilimIkon aria-hidden="true" className="size-4" />
              {egilim.metin}
            </span>
          )}
          {altMetin && <span>{altMetin}</span>}
        </div>
      )}
    </div>
  );
}
