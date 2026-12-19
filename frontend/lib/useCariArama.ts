import { useEffect, useState } from 'react';
import { apiJson } from '@/lib/api';

export interface CariOzet {
  id: string;
  unvan: string;
  vergi_no: string | null;
  tip: string;
  adres: string | null;
  il: string | null;
  ilce: string | null;
  posta_kodu: string | null;
}

export const CARI_ARAMA_LIMIT = 20;
const ARAMA_GECIKME_MS = 250;

interface AramaKaydi {
  anahtar: string;
  sonuclar: CariOzet[];
  hata: string;
}

export function useCariArama(
  q: string,
  secenek: { tip?: 'musteri' | 'tedarikci'; etkin?: boolean } = {}
) {
  const { tip, etkin = true } = secenek;
  const [gecikmisQ, setGecikmisQ] = useState(q.trim());
  const [kayit, setKayit] = useState<AramaKaydi | null>(null);
  const anahtar = `${gecikmisQ}\u0000${tip ?? ''}`;

  useEffect(() => {
    const zamanlayici = setTimeout(() => setGecikmisQ(q.trim()), ARAMA_GECIKME_MS);
    return () => clearTimeout(zamanlayici);
  }, [q]);

  useEffect(() => {
    if (!etkin) return;
    const denetleyici = new AbortController();
    const params = new URLSearchParams({ limit: String(CARI_ARAMA_LIMIT) });
    if (gecikmisQ) params.set('q', gecikmisQ);
    if (tip) params.set('tip', tip);
    apiJson<CariOzet[]>(`/api/cari?${params.toString()}`, { signal: denetleyici.signal })
      .then((liste) => {
        if (!denetleyici.signal.aborted) setKayit({ anahtar, sonuclar: liste, hata: '' });
      })
      .catch((err: unknown) => {
        if (denetleyici.signal.aborted) return;
        setKayit({
          anahtar,
          sonuclar: [],
          hata: err instanceof Error ? err.message : 'Cariler aranamadı',
        });
      });
    return () => denetleyici.abort();
  }, [anahtar, gecikmisQ, tip, etkin]);

  const guncel = kayit?.anahtar === anahtar ? kayit : null;
  return {
    sonuclar: kayit?.sonuclar ?? [],
    hata: guncel?.hata ?? '',
    yukleniyor: guncel === null,
  };
}
