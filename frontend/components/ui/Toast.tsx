'use client';

import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from 'react';
import { CircleAlert, CircleCheck, Info, TriangleAlert, type LucideIcon } from 'lucide-react';
import { sinif } from './yardimci';

export type ToastTonu = 'bilgi' | 'basari' | 'uyari' | 'hata';

export interface ToastOgesi {
  mesaj: string;
  tonu?: ToastTonu;
}

export type ToastGoster = (oge: ToastOgesi) => void;

interface ToastKaydi {
  id: number;
  mesaj: string;
  tonu: ToastTonu;
}

const SURE_MS = 4000;

const TON: Record<ToastTonu, { sinif: string; Ikon: LucideIcon }> = {
  bilgi: { sinif: 'text-info-800', Ikon: Info },
  basari: { sinif: 'text-success-800', Ikon: CircleCheck },
  uyari: { sinif: 'text-warning-800', Ikon: TriangleAlert },
  hata: { sinif: 'text-danger-800', Ikon: CircleAlert },
};

const ToastBaglam = createContext<ToastGoster | null>(null);

export function ToastSaglayici({ children }: { children: ReactNode }) {
  const ustGoster = useContext(ToastBaglam);
  const [kayitlar, setKayitlar] = useState<ToastKaydi[]>([]);
  const sayac = useRef(0);

  const goster = useCallback<ToastGoster>(({ mesaj, tonu = 'bilgi' }) => {
    sayac.current += 1;
    const id = sayac.current;
    setKayitlar((onceki) => [...onceki, { id, mesaj, tonu }]);
    window.setTimeout(() => {
      setKayitlar((onceki) => onceki.filter((kayit) => kayit.id !== id));
    }, SURE_MS);
  }, []);

  if (ustGoster) {
    return <>{children}</>;
  }

  return (
    <ToastBaglam value={goster}>
      {children}
      <div className="pointer-events-none fixed inset-x-4 bottom-4 z-50 flex flex-col items-stretch gap-2 sm:inset-x-auto sm:end-6 sm:bottom-6 sm:w-96">
        {kayitlar.map((kayit) => {
          const { sinif: renk, Ikon } = TON[kayit.tonu];
          return (
            <div
              key={kayit.id}
              role="status"
              className={sinif(
                'pointer-events-auto flex items-start gap-3 rounded-lg border border-kenar bg-yuzey px-4 py-3 text-base text-ink-900 shadow-lg motion-safe:animate-toast-giris',
              )}
            >
              <Ikon aria-hidden="true" className={sinif('mt-0.5 size-5 shrink-0', renk)} />
              <p className="min-w-0 flex-1">{kayit.mesaj}</p>
            </div>
          );
        })}
      </div>
    </ToastBaglam>
  );
}

export function useToast(): { goster: ToastGoster } {
  const goster = useContext(ToastBaglam);
  if (!goster) {
    throw new Error('useToast, ToastSaglayici içinde kullanılmalı');
  }
  return { goster };
}
