import { apiCall } from '@/lib/api';

export type HatirlatmaKanali = 'eposta' | 'whatsapp';
export type GecikmeSeviyesi = 'dusuk' | 'orta' | 'yuksek';

export interface VadeliFatura {
  fatura_id: string;
  no: string | null;
  vade: string;
  gecikme_gun: number;
  kalan: string;
}

export interface VadesiGecenCari {
  cari_id: string;
  unvan: string;
  telefon: string | null;
  email: string | null;
  toplam_gecikmis: string;
  en_uzun_gecikme_gun: number;
  fatura_sayisi: number;
  faturalar: VadeliFatura[];
}

export interface VadesiGecenListe {
  bugun: string;
  toplam: number;
  limit: number;
  offset: number;
  ogeler: VadesiGecenCari[];
}

export interface HatirlatmaOnizleme {
  konu: string;
  metin: string;
  whatsapp_url: string | null;
}

export interface HatirlatmaKaydi {
  id: string;
  cari_id: string;
  kanal: HatirlatmaKanali;
  tutar: string;
  gonderim_zamani: string;
}

export const TEKRAR_GONDERIM_MESAJI = 'Bu cariye son 24 saatte hatırlatma gönderildi';

const SUNUCU_HATASI = 'Sunucuya ulaşılamadı, lütfen tekrar deneyin';
const TABAN = '/api/hatirlatma/tahsilat';

export class TahsilatHatirlatmaHatasi extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}

async function istek<T>(yol: string, fallback: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await apiCall(yol, init);
  } catch {
    throw new TahsilatHatirlatmaHatasi(SUNUCU_HATASI, 0);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = typeof body?.detail === 'string' ? body.detail : '';
    if (res.status === 403 && !detail) {
      throw new TahsilatHatirlatmaHatasi('Bu işlem için yetkiniz yok', 403);
    }
    throw new TahsilatHatirlatmaHatasi(detail || fallback, res.status);
  }
  return (await res.json()) as T;
}

export function vadesiGecenleriGetir(limit: number, offset: number): Promise<VadesiGecenListe> {
  const sorgu = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return istek<VadesiGecenListe>(`${TABAN}/vadesi-gecenler?${sorgu.toString()}`, 'Vadesi geçen alacaklar yüklenemedi');
}

export function hatirlatmaOnizlemesiGetir(cariId: string): Promise<HatirlatmaOnizleme> {
  return istek<HatirlatmaOnizleme>(`${TABAN}/onizleme/${cariId}`, 'Mesaj önizlemesi yüklenemedi');
}

export function hatirlatmaGonder(cariId: string, kanal: HatirlatmaKanali): Promise<HatirlatmaKaydi> {
  return istek<HatirlatmaKaydi>(`${TABAN}/gonder/${cariId}`, 'Hatırlatma gönderilemedi', {
    method: 'POST',
    body: JSON.stringify({ kanal }),
  });
}

export function hataMetni(error: unknown): string {
  return error instanceof Error && error.message ? error.message : SUNUCU_HATASI;
}

export function gecikmeSeviyesi(gun: number): GecikmeSeviyesi {
  if (gun > 60) return 'yuksek';
  if (gun > 30) return 'orta';
  return 'dusuk';
}

export function iletisimMetni(cari: VadesiGecenCari): string {
  if (cari.telefon && cari.email) return 'Telefon ve e-posta';
  if (cari.telefon) return 'Yalnızca telefon';
  if (cari.email) return 'Yalnızca e-posta';
  return 'İletişim bilgisi yok';
}

export function whatsappNedeni(cari: VadesiGecenCari, onizleme: HatirlatmaOnizleme | null): string | null {
  if (!cari.telefon) return 'Carinin telefon numarası kayıtlı değil.';
  if (onizleme && !onizleme.whatsapp_url) return 'Telefon numarası WhatsApp için geçerli değil.';
  return null;
}

export function epostaNedeni(cari: VadesiGecenCari): string | null {
  if (!cari.email) return 'Carinin e-posta adresi kayıtlı değil.';
  return null;
}
