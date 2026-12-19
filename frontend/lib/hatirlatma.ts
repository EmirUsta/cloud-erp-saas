import { apiJson } from '@/lib/api';

export type HatirlatmaOnem = 'yuksek' | 'orta' | 'bilgi';

export interface HatirlatmaOge {
  anahtar: string;
  tur: string;
  onem: HatirlatmaOnem;
  baslik: string;
  aciklama: string;
  tutar: string | null;
  tarih: string;
  baglanti: string;
}

export interface HatirlatmaListe {
  bugun: string;
  gun: number;
  toplam: number;
  ogeler: HatirlatmaOge[];
}

export interface TercihSonuc {
  anahtar: string;
  gizle: boolean;
  ertele_bitis: string | null;
}

export const ERTELE_VARSAYILAN_GUN = 7;

export const ONEM_ETIKET: Record<HatirlatmaOnem, string> = {
  yuksek: 'Yüksek',
  orta: 'Orta',
  bilgi: 'Bilgi',
};

export const ONEM_SINIF: Record<HatirlatmaOnem, string> = {
  yuksek: 'bg-red-50 text-red-700 border-red-200',
  orta: 'bg-yellow-50 text-yellow-800 border-yellow-200',
  bilgi: 'bg-blue-50 text-blue-700 border-blue-200',
};

export function hatirlatmalariGetir(gun: number = ERTELE_VARSAYILAN_GUN): Promise<HatirlatmaListe> {
  return apiJson<HatirlatmaListe>(`/api/hatirlatmalar?gun=${gun}`);
}

export function erteleHatirlatma(anahtar: string, gun: number): Promise<TercihSonuc> {
  return apiJson<TercihSonuc>('/api/hatirlatmalar/ertele', {
    method: 'POST',
    body: JSON.stringify({ anahtar, gun }),
  });
}

export function gizleHatirlatma(anahtar: string): Promise<TercihSonuc> {
  return apiJson<TercihSonuc>('/api/hatirlatmalar/gizle', {
    method: 'POST',
    body: JSON.stringify({ anahtar }),
  });
}
