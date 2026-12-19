import type { ReactNode } from 'react';
import { sinif } from './yardimci';

export interface PageHeaderProps {
  baslik: string;
  aciklama?: ReactNode;
  eylemler?: ReactNode;
  geri?: ReactNode;
  className?: string;
}

export function PageHeader({ baslik, aciklama, eylemler, geri, className }: PageHeaderProps) {
  return (
    <header className={sinif('flex flex-col gap-4 pb-6 sm:flex-row sm:items-start sm:justify-between', className)}>
      <div className="min-w-0">
        {geri && <div className="mb-2">{geri}</div>}
        <h1 className="text-2xl font-bold tracking-tight text-ink-900 sm:text-3xl">{baslik}</h1>
        {aciklama && <p className="mt-1 text-base text-ink-600">{aciklama}</p>}
      </div>
      {eylemler && (
        <div className="flex flex-col gap-2 [&>*]:w-full sm:shrink-0 sm:flex-row sm:flex-wrap sm:justify-end sm:[&>*]:w-auto">
          {eylemler}
        </div>
      )}
    </header>
  );
}
