import { apiCall, getErrorMessage } from '@/lib/api';

export type SssKategori = 'Başlangıç' | 'Fatura' | 'e-Belge' | 'Vergi' | 'Muhasebe' | 'Hesap' | 'Veri';

export interface IlgiliSayfa {
  etiket: string;
  yol: string;
}

export interface SssMaddesi {
  id: string;
  soru: string;
  kategori: SssKategori;
  cevap: string[];
  ilgili: IlgiliSayfa[];
  muhasebeciNotu?: boolean;
  anahtar?: string[];
}

export type TalepKategori = 'fatura' | 'e_belge' | 'muhasebe' | 'hesap' | 'diger';
export type TalepOncelik = 'normal' | 'acil';
export type TalepDurum = 'acik' | 'yanitlandi' | 'kapali';

export const TALEP_KATEGORI_ETIKET: Record<TalepKategori, string> = {
  fatura: 'Fatura',
  e_belge: 'e-Belge',
  muhasebe: 'Muhasebe',
  hesap: 'Hesap ve yetki',
  diger: 'Diğer',
};

export const TALEP_DURUM_ETIKET: Record<TalepDurum, string> = {
  acik: 'Açık',
  yanitlandi: 'Yanıtlandı',
  kapali: 'Kapalı',
};

export interface TalepOzet {
  id: string;
  konu: string;
  kategori: TalepKategori;
  oncelik: TalepOncelik;
  durum: TalepDurum;
  sayfa_yolu: string;
  created_at: string;
  guncelleme_zamani: string;
}

export interface TalepMesaji {
  id: string;
  gonderen_tur: 'kullanici' | 'destek';
  metin: string;
  zaman: string;
}

export interface TalepDetay extends TalepOzet {
  tarayici: string;
  mesajlar: TalepMesaji[];
}

export interface TalepAcIstek {
  konu: string;
  kategori: TalepKategori;
  oncelik: TalepOncelik;
  metin: string;
  sayfa_yolu: string;
}

export const KONU_MIN = 3;
export const KONU_MAX = 150;
export const METIN_MAX = 4000;

async function istek<T>(yol: string, init: RequestInit, hata: string): Promise<T> {
  const res = await apiCall(yol, init);
  if (!res.ok) {
    throw new Error(await getErrorMessage(res, hata));
  }
  return (await res.json()) as T;
}

export function talepleriGetir(): Promise<TalepOzet[]> {
  return istek<TalepOzet[]>('/api/destek/talepler', { method: 'GET' }, 'Talepler yüklenemedi');
}

export function talepDetayGetir(id: string): Promise<TalepDetay> {
  return istek<TalepDetay>(`/api/destek/talepler/${id}`, { method: 'GET' }, 'Talep yüklenemedi');
}

export function talepAc(govde: TalepAcIstek): Promise<TalepDetay> {
  return istek<TalepDetay>(
    '/api/destek/talepler',
    { method: 'POST', body: JSON.stringify(govde) },
    'Talep oluşturulamadı'
  );
}

export function mesajEkle(id: string, metin: string): Promise<TalepDetay> {
  return istek<TalepDetay>(
    `/api/destek/talepler/${id}/mesajlar`,
    { method: 'POST', body: JSON.stringify({ metin }) },
    'Mesaj gönderilemedi'
  );
}

export function talepKapat(id: string): Promise<TalepDetay> {
  return istek<TalepDetay>(`/api/destek/talepler/${id}/kapat`, { method: 'POST' }, 'Talep kapatılamadı');
}

function normalize(metin: string): string {
  return metin.toLocaleLowerCase('tr-TR');
}

export function sssAra(sorgu: string, liste: SssMaddesi[]): SssMaddesi[] {
  const parcalar = normalize(sorgu).split(/\s+/).filter(Boolean);
  if (parcalar.length === 0) return liste;
  return liste.filter((madde) => {
    const metin = normalize(
      [madde.soru, madde.kategori, ...madde.cevap, ...(madde.anahtar ?? [])].join(' ')
    );
    return parcalar.every((p) => metin.includes(p));
  });
}

export function sessizAbonelik(): () => void {
  return () => {};
}

export function sunucuDegeri(): boolean {
  return false;
}

export function istemciDegeri(): boolean {
  return true;
}
