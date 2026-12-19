import type { ReactNode } from 'react';
import { Inbox, type LucideIcon } from 'lucide-react';
import { sinif } from './yardimci';

export interface EmptyStateProps {
  ikon?: LucideIcon;
  baslik: string;
  aciklama?: ReactNode;
  eylem?: ReactNode;
  className?: string;
}

export function EmptyState({ ikon: Ikon = Inbox, baslik, aciklama, eylem, className }: EmptyStateProps) {
  return (
    <div className={sinif('flex flex-col items-center gap-3 px-6 py-10 text-center', className)}>
      <span className="flex size-14 items-center justify-center rounded-full bg-brand-50 text-brand-700">
        <Ikon aria-hidden="true" className="size-7" />
      </span>
      <p className="text-lg font-semibold text-ink-900">{baslik}</p>
      {aciklama && <p className="max-w-md text-base text-ink-600">{aciklama}</p>}
      {eylem && <div className="mt-2 flex flex-wrap justify-center gap-2">{eylem}</div>}
    </div>
  );
}
