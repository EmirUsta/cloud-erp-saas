import { parseOnbinlik, kurusMetin } from '@/lib/fatura';

export type CekTur = 'alinan_cek' | 'verilen_cek' | 'alacak_senedi' | 'borc_senedi';

export type CekDurum =
  | 'portfoy'
  | 'tahsilde'
  | 'tahsil_edildi'
  | 'ciro_edildi'
  | 'karsiliksiz'
  | 'odendi'
  | 'iptal';

export interface Cek {
  id: string;
  tenant_id: string;
  tur: CekTur;
  no: string;
  banka_adi: string | null;
  sube: string | null;
  hesap_no: string | null;
  kesideci: string | null;
  duzenleyen: string | null;
  vade: string;
  tutar: string;
  para_birimi: string;
  cari_id: string;
  durum: CekDurum;
  created_at: string;
}

export interface CekHareket {
  id: string;
  cek_id: string;
  eski_durum: CekDurum | null;
  yeni_durum: CekDurum;
  tarih: string;
  aciklama: string;
  ilgili_cari_id: string | null;
  kasa_hareket_id: string | null;
}

export interface CekDetay extends Cek {
  hareketler: CekHareket[];
}

export interface VadeKalem {
  id: string;
  tur: CekTur;
  no: string;
  vade: string;
  tutar: string;
  durum: CekDurum;
  cari_id: string;
  gecikmis: boolean;
}

export interface VadeToplam {
  tur: CekTur;
  adet: number;
  toplam: string;
}

export interface VadeRaporu {
  gun: number;
  bas: string;
  bit: string;
  kalemler: VadeKalem[];
  toplamlar: VadeToplam[];
}

export interface Hesap {
  id: string;
  ad: string;
  tip: 'kasa' | 'banka';
  para_birimi: string;
}

export const TURLER: CekTur[] = ['alinan_cek', 'verilen_cek', 'alacak_senedi', 'borc_senedi'];

export const TUR_ETIKET: Record<CekTur, string> = {
  alinan_cek: 'Alınan Çek',
  verilen_cek: 'Verilen Çek',
  alacak_senedi: 'Alacak Senedi',
  borc_senedi: 'Borç Senedi',
};

export const DURUMLAR: CekDurum[] = [
  'portfoy',
  'tahsilde',
  'tahsil_edildi',
  'ciro_edildi',
  'karsiliksiz',
  'odendi',
  'iptal',
];

export const DURUM_ETIKET: Record<CekDurum, string> = {
  portfoy: 'Portföy',
  tahsilde: 'Tahsilde',
  tahsil_edildi: 'Tahsil edildi',
  ciro_edildi: 'Ciro edildi',
  karsiliksiz: 'Karşılıksız',
  odendi: 'Ödendi',
  iptal: 'İptal',
};

export const DURUM_RENK: Record<CekDurum, string> = {
  portfoy: 'bg-blue-100 text-blue-800',
  tahsilde: 'bg-indigo-100 text-indigo-800',
  tahsil_edildi: 'bg-green-700 text-white',
  ciro_edildi: 'bg-teal-100 text-teal-800',
  karsiliksiz: 'bg-red-700 text-white',
  odendi: 'bg-green-700 text-white',
  iptal: 'bg-gray-300 text-gray-800',
};

export const ACIK_DURUMLAR: CekDurum[] = ['portfoy', 'tahsilde'];

export function isAlinan(tur: CekTur): boolean {
  return tur === 'alinan_cek' || tur === 'alacak_senedi';
}

export function isCek(tur: CekTur): boolean {
  return tur === 'alinan_cek' || tur === 'verilen_cek';
}

export function isAcik(durum: CekDurum): boolean {
  return ACIK_DURUMLAR.includes(durum);
}

export function bugunIso(): string {
  const d = new Date();
  const ay = String(d.getMonth() + 1).padStart(2, '0');
  const gun = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${ay}-${gun}`;
}

export function tutarGecerli(s: string): boolean {
  const t = s.trim().replace(',', '.');
  if (!/^\d+(\.\d{1,4})?$/.test(t)) return false;
  return parseOnbinlik(t) > BigInt(0);
}

export function tutarNormalize(s: string): string {
  return s.trim().replace(',', '.');
}

export function toplamParaMetin(tutarlar: string[]): string {
  let toplam4 = BigInt(0);
  for (const t of tutarlar) {
    toplam4 += parseOnbinlik(t);
  }
  const kurus = (toplam4 + BigInt(50)) / BigInt(100);
  return kurusMetin(kurus);
}
