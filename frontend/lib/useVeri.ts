import { useEffect, useState } from 'react';

interface Durum<T> {
  anahtar: string;
  veri: T;
  hata: string;
}

export function useAnahtarliVeri<T>(
  anahtar: string,
  getir: (anahtar: string) => Promise<T>,
  varsayilanHata: string
): { veri: T | null; hata: string; yukleniyor: boolean } {
  const [durum, setDurum] = useState<Durum<T | null> | null>(null);

  useEffect(() => {
    let iptal = false;
    getir(anahtar)
      .then((veri) => {
        if (!iptal) setDurum({ anahtar, veri, hata: '' });
      })
      .catch((err: unknown) => {
        if (!iptal) {
          setDurum({ anahtar, veri: null, hata: err instanceof Error ? err.message : varsayilanHata });
        }
      });
    return () => {
      iptal = true;
    };
  }, [anahtar, getir, varsayilanHata]);

  const guncel = durum !== null && durum.anahtar === anahtar ? durum : null;
  return {
    veri: guncel?.veri ?? null,
    hata: guncel?.hata ?? '',
    yukleniyor: guncel === null,
  };
}
