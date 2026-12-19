'use client';

import { useId, type ReactNode } from 'react';
import { sinif } from './yardimci';

export interface CardProps {
  baslik?: ReactNode;
  aciklama?: ReactNode;
  eylem?: ReactNode;
  baslikDuzeyi?: 2 | 3;
  children: ReactNode;
  className?: string;
}

export function Card({ baslik, aciklama, eylem, baslikDuzeyi = 2, children, className }: CardProps) {
  const baslikId = useId();
  const Etiket = baslikDuzeyi === 3 ? 'h3' : 'h2';
  const ustBolumVar = Boolean(baslik || aciklama || eylem);

  return (
    <section
      aria-labelledby={baslik ? baslikId : undefined}
      className={sinif('rounded-lg border border-kenar bg-yuzey shadow-sm', className)}
    >
      {ustBolumVar && (
        <header className="flex flex-col gap-3 border-b border-kenar px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          {(baslik || aciklama) && (
            <div className="min-w-0">
              {baslik && (
                <Etiket id={baslikId} className="text-lg font-semibold text-ink-900">
                  {baslik}
                </Etiket>
              )}
              {aciklama && <p className="mt-1 text-sm text-ink-600">{aciklama}</p>}
            </div>
          )}
          {eylem && <div className="flex flex-wrap gap-2">{eylem}</div>}
        </header>
      )}
      <div className="p-5 sm:p-6">{children}</div>
    </section>
  );
}
