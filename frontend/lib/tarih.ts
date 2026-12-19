import { useCallback, useState, useSyncExternalStore, type Dispatch, type SetStateAction } from 'react';

const sessizAbonelik = () => () => {};

export function useBugun(hesapla: () => string): string {
  return useSyncExternalStore(sessizAbonelik, hesapla, () => '');
}

export function useVarsayilanTarih(hesapla: () => string): [string, Dispatch<SetStateAction<string>>] {
  const bugunDegeri = useBugun(hesapla);
  const [secim, setSecim] = useState<string | null>(null);
  const set = useCallback<Dispatch<SetStateAction<string>>>(
    (yeni) => {
      setSecim((onceki) => {
        const taban = onceki ?? bugunDegeri;
        return typeof yeni === 'function' ? yeni(taban) : yeni;
      });
    },
    [bugunDegeri]
  );
  return [secim ?? bugunDegeri, set];
}
