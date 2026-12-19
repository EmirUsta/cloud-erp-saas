'use client';

import { useCallback, useSyncExternalStore } from 'react';

export function useMedya(sorgu: string, sunucudaEslesir = false): boolean {
  const abone = useCallback(
    (degis: () => void) => {
      const liste = window.matchMedia(sorgu);
      liste.addEventListener('change', degis);
      return () => liste.removeEventListener('change', degis);
    },
    [sorgu],
  );

  return useSyncExternalStore(
    abone,
    () => window.matchMedia(sorgu).matches,
    () => sunucudaEslesir,
  );
}
