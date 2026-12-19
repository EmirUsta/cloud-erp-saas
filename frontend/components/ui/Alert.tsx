import type { ReactNode } from 'react';
import { CircleAlert, CircleCheck, Info, TriangleAlert, type LucideIcon } from 'lucide-react';
import { sinif } from './yardimci';

export type AlertTonu = 'bilgi' | 'basari' | 'uyari' | 'hata';

export interface AlertProps {
  tonu?: AlertTonu;
  baslik?: string;
  rol?: 'alert' | 'status';
  eylem?: ReactNode;
  children: ReactNode;
  className?: string;
}

const TON: Record<AlertTonu, { sinif: string; Ikon: LucideIcon }> = {
  bilgi: { sinif: 'border-info-100 bg-info-50 text-info-800', Ikon: Info },
  basari: { sinif: 'border-success-100 bg-success-50 text-success-800', Ikon: CircleCheck },
  uyari: { sinif: 'border-warning-300 bg-warning-50 text-warning-800', Ikon: TriangleAlert },
  hata: { sinif: 'border-danger-100 bg-danger-50 text-danger-800', Ikon: CircleAlert },
};

export function Alert({ tonu = 'bilgi', baslik, rol, eylem, children, className }: AlertProps) {
  const { sinif: renk, Ikon } = TON[tonu];
  const erisimRol = rol ?? (tonu === 'hata' ? 'alert' : 'status');

  return (
    <div role={erisimRol} className={sinif('flex gap-3 rounded-lg border p-4', renk, className)}>
      <Ikon aria-hidden="true" className="mt-0.5 size-5 shrink-0" />
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        {baslik && <p className="font-semibold">{baslik}</p>}
        <div className="text-base text-ink-900">{children}</div>
        {eylem && <div className="flex flex-wrap gap-2">{eylem}</div>}
      </div>
    </div>
  );
}
