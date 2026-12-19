'use client';

import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import type { LucideIcon } from 'lucide-react';
import { sinif } from './yardimci';

export interface TabOgesi {
  anahtar: string;
  etiket: string;
  ikon?: LucideIcon;
  icerik: ReactNode;
}

export interface TabsProps {
  sekmeler: TabOgesi[];
  etiket: string;
  aktif?: string;
  varsayilan?: string;
  onDegistir?: (anahtar: string) => void;
  className?: string;
}

export function Tabs({ sekmeler, etiket, aktif, varsayilan, onDegistir, className }: TabsProps) {
  const kimlik = useId();
  const [icAktif, setIcAktif] = useState(varsayilan ?? sekmeler[0]?.anahtar);
  const secili = aktif ?? icAktif;
  const dugmeler = useRef<(HTMLButtonElement | null)[]>([]);

  const aktifIndex = Math.max(
    0,
    sekmeler.findIndex((sekme) => sekme.anahtar === secili),
  );
  const aktifSekme = sekmeler[aktifIndex];

  function sec(index: number) {
    const sekme = sekmeler[index];
    if (!sekme) return;
    if (aktif === undefined) setIcAktif(sekme.anahtar);
    onDegistir?.(sekme.anahtar);
    dugmeler.current[index]?.focus();
  }

  function klavye(e: KeyboardEvent<HTMLButtonElement>, index: number) {
    const son = sekmeler.length - 1;
    let hedef: number | null = null;
    if (e.key === 'ArrowRight') hedef = index >= son ? 0 : index + 1;
    else if (e.key === 'ArrowLeft') hedef = index <= 0 ? son : index - 1;
    else if (e.key === 'Home') hedef = 0;
    else if (e.key === 'End') hedef = son;
    if (hedef !== null) {
      e.preventDefault();
      sec(hedef);
    }
  }

  return (
    <div className={className}>
      <div role="tablist" aria-label={etiket} className="flex gap-1 overflow-x-auto border-b border-kenar">
        {sekmeler.map((sekme, index) => {
          const on = index === aktifIndex;
          const Ikon = sekme.ikon;
          return (
            <button
              key={sekme.anahtar}
              ref={(el) => {
                dugmeler.current[index] = el;
              }}
              type="button"
              role="tab"
              id={`${kimlik}-sekme-${sekme.anahtar}`}
              aria-selected={on}
              aria-controls={`${kimlik}-panel`}
              tabIndex={on ? 0 : -1}
              onClick={() => sec(index)}
              onKeyDown={(e) => klavye(e, index)}
              className={sinif(
                '-mb-px inline-flex min-h-12 shrink-0 items-center gap-2 border-b-2 px-4 text-base font-semibold transition-colors',
                on ? 'border-brand-600 text-brand-700' : 'border-transparent text-ink-600 hover:text-ink-900',
              )}
            >
              {Ikon && <Ikon aria-hidden="true" className="size-5" />}
              {sekme.etiket}
            </button>
          );
        })}
      </div>
      {aktifSekme && (
        <div
          role="tabpanel"
          id={`${kimlik}-panel`}
          aria-labelledby={`${kimlik}-sekme-${aktifSekme.anahtar}`}
          tabIndex={0}
          className="pt-5"
        >
          {aktifSekme.icerik}
        </div>
      )}
    </div>
  );
}
