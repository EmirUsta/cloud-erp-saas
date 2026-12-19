'use client';

import { useEffect, useRef, type RefObject } from 'react';

const ODAKLANABILIR =
  'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';

export function useOdakTuzagi(acik: boolean, kapsayici: RefObject<HTMLElement | null>, kapat: () => void) {
  const kapatRef = useRef(kapat);
  useEffect(() => {
    kapatRef.current = kapat;
  });

  useEffect(() => {
    if (!acik) return;
    const kok = kapsayici.current;
    if (!kok) return;
    const onceki = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const oncekiTasma = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    function odaklanabilirler(): HTMLElement[] {
      return Array.from(kok!.querySelectorAll<HTMLElement>(ODAKLANABILIR)).filter((e) => e.tabIndex >= 0);
    }

    odaklanabilirler()[0]?.focus();

    function tusBasildi(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        kapatRef.current();
        return;
      }
      if (e.key !== 'Tab') return;
      const liste = odaklanabilirler();
      if (liste.length === 0) return;
      const ilk = liste[0];
      const son = liste[liste.length - 1];
      const aktif = document.activeElement;
      const kokIcinde = aktif instanceof Node && kok!.contains(aktif);
      if (e.shiftKey && (aktif === ilk || !kokIcinde)) {
        e.preventDefault();
        son.focus();
      } else if (!e.shiftKey && (aktif === son || !kokIcinde)) {
        e.preventDefault();
        ilk.focus();
      }
    }

    document.addEventListener('keydown', tusBasildi);
    return () => {
      document.removeEventListener('keydown', tusBasildi);
      document.body.style.overflow = oncekiTasma;
      if (onceki && onceki.isConnected) onceki.focus();
    };
  }, [acik, kapsayici]);
}
