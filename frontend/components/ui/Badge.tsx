import type { ReactNode } from 'react';
import { CircleCheck, CircleX, Clock, FileText, type LucideIcon } from 'lucide-react';
import { sinif } from './yardimci';

export type BadgeDurum = 'taslak' | 'onayli' | 'iptal' | 'beklemede';
export type BadgeTon = 'notr' | 'bilgi' | 'basari' | 'uyari' | 'hata' | 'marka';

interface BadgeDurumOzellikleri {
  durum: BadgeDurum;
  ton?: undefined;
  children?: ReactNode;
  className?: string;
}

interface BadgeTonOzellikleri {
  durum?: undefined;
  ton: BadgeTon;
  children: ReactNode;
  className?: string;
}

export type BadgeProps = BadgeDurumOzellikleri | BadgeTonOzellikleri;

const DURUM: Record<BadgeDurum, { etiket: string; Ikon: LucideIcon; sinif: string }> = {
  taslak: {
    etiket: 'Taslak',
    Ikon: FileText,
    sinif: 'bg-ink-100 text-ink-800 ring-ink-300',
  },
  onayli: {
    etiket: 'Onaylı',
    Ikon: CircleCheck,
    sinif: 'bg-success-50 text-success-800 ring-success-600/40',
  },
  iptal: {
    etiket: 'İptal',
    Ikon: CircleX,
    sinif: 'bg-danger-50 text-danger-800 ring-danger-600/40',
  },
  beklemede: {
    etiket: 'Beklemede',
    Ikon: Clock,
    sinif: 'bg-warning-50 text-warning-800 ring-warning-300',
  },
};

const TON: Record<BadgeTon, string> = {
  notr: 'bg-ink-100 text-ink-800 ring-ink-300',
  bilgi: 'bg-info-50 text-info-800 ring-info-600/40',
  basari: 'bg-success-50 text-success-800 ring-success-600/40',
  uyari: 'bg-warning-50 text-warning-800 ring-warning-300',
  hata: 'bg-danger-50 text-danger-800 ring-danger-600/40',
  marka: 'bg-brand-50 text-brand-800 ring-brand-600/40',
};

const TEMEL = 'inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-semibold ring-1 ring-inset';

export function Badge(props: BadgeProps) {
  const { className } = props;

  if (props.ton !== undefined) {
    return <span className={sinif(TEMEL, TON[props.ton], className)}>{props.children}</span>;
  }

  const { etiket, Ikon, sinif: renk } = DURUM[props.durum];

  return (
    <span className={sinif(TEMEL, renk, className)}>
      <Ikon aria-hidden="true" className="size-4 shrink-0" />
      {props.children ?? etiket}
    </span>
  );
}
