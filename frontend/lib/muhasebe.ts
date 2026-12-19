import { apiCall, getErrorMessage } from '@/lib/api';
import { parseOnbinlik } from '@/lib/fatura';
import { olcekliDecimal, paraMetin } from '@/lib/bicim';

export const KOD_REGEX = /^([0-9]{2}|[0-9]{3}|[0-9]{3}\.[0-9]{2})$/;

export const HESAP_TIP_ETIKET: Record<string, string> = {
  varlik: 'Varlık',
  borc: 'Borç',
  ozkaynak: 'Özkaynak',
  gelir: 'Gelir',
  gider: 'Gider',
  maliyet: 'Maliyet',
  nazim: 'Nazım',
};

export const KAYNAK_ETIKET: Record<string, string> = {
  fatura: 'Fatura',
  tahsilat: 'Tahsilat',
  odeme: 'Ödeme',
  manuel: 'Manuel',
  acilis: 'Açılış',
  iptal: 'Ters Kayıt',
};

export const NEDEN_ETIKET: Record<string, string> = {
  tevkifat: 'Manuel muhasebeleştirme gerekli (tevkifat)',
  fis_yok: 'Fiş yok',
};

export const FIS_DURUM_ETIKET: Record<string, string> = {
  kesin: 'Kesin',
};

export const HESAP_TIPLERI = Object.keys(HESAP_TIP_ETIKET);
export const KAYNAK_TIPLERI = Object.keys(KAYNAK_ETIKET);

export interface Hesap {
  id: string;
  kod: string;
  ad: string;
  tip: string;
  ust_kod: string | null;
  aktif: boolean;
  sistem: boolean;
}

export interface Ayar {
  satis_hesabi: string;
  alis_hesabi: string;
  alici_hesabi: string;
  satici_hesabi: string;
  hesaplanan_kdv: string;
  indirilecek_kdv: string;
  kasa_banka_hesap_esleme: Record<string, string>;
  kilit_tarihi: string | null;
}

export interface FisKalem {
  sira: number;
  hesap_kod: string;
  hesap_ad: string;
  borc: string;
  alacak: string;
  aciklama: string | null;
}

export interface Fis {
  id: string;
  yil: number;
  fis_no: number;
  tarih: string;
  aciklama: string | null;
  kaynak_tip: string;
  kaynak_id: string | null;
  ters_fis_id: string | null;
  durum: string;
  created_at: string;
  kalemler: FisKalem[];
}

export interface MuhasebelesmemisFatura {
  fatura_id: string;
  no: string | null;
  tarih: string;
  tip: string;
  cari_id: string;
  cari_unvan: string;
  genel_toplam: string;
  neden: string;
}

export function hesapSirala(liste: Hesap[]): Hesap[] {
  return [...liste].sort((a, b) => a.kod.localeCompare(b.kod, 'tr', { numeric: true }));
}

export async function hesaplariGetir(aktif?: boolean): Promise<Hesap[]> {
  const sorgu = aktif === undefined ? '' : `?aktif=${aktif}`;
  const response = await apiCall(`/api/muhasebe/hesaplar${sorgu}`);
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Hesap planı yüklenemedi'));
  }
  return hesapSirala((await response.json()) as Hesap[]);
}

export async function ayarGetir(): Promise<Ayar | null> {
  const response = await apiCall('/api/muhasebe/ayarlar');
  if (response.status === 404) return null;
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Muhasebe ayarları yüklenemedi'));
  }
  return (await response.json()) as Ayar;
}

export async function bekleyenleriGetir(): Promise<MuhasebelesmemisFatura[]> {
  const response = await apiCall('/api/muhasebe/muhasebelestirilmemis');
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Faturalar yüklenemedi'));
  }
  return (await response.json()) as MuhasebelesmemisFatura[];
}

export async function fisGetir(id: string): Promise<Fis> {
  const response = await apiCall(`/api/muhasebe/fisler/${id}`);
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Fiş yüklenemedi'));
  }
  return (await response.json()) as Fis;
}

export function bugunIso(): string {
  const d = new Date();
  const ay = String(d.getMonth() + 1).padStart(2, '0');
  const gun = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${ay}-${gun}`;
}

export { tarihMetin } from '@/lib/bicim';

export function tutarGecerli(s: string): boolean {
  return /^\d+([.,]\d{0,4})?$/.test(s.trim());
}

export function tutarOnbinlik(s: string): bigint {
  return parseOnbinlik(s.trim());
}

export function tutarGonder(s: string): string {
  const t = s.trim().replace(',', '.');
  return t === '' ? '0' : t;
}

export function tutarMetin(b: bigint): string {
  const metin = paraMetin(olcekliDecimal(b, 4), { ondalik: 4 });
  const virgul = metin.lastIndexOf(',');
  const kesir = metin.slice(virgul + 1).replace(/0+$/, '').padEnd(2, '0');
  return `${metin.slice(0, virgul + 1)}${kesir}`;
}

export function kalemTutarMetin(s: string): string {
  const b = parseOnbinlik(s);
  return b === BigInt(0) ? '' : tutarMetin(b);
}

export function kalemleriTopla(kalemler: FisKalem[]): { borc: bigint; alacak: bigint } {
  return kalemler.reduce(
    (t, k) => ({
      borc: t.borc + parseOnbinlik(k.borc),
      alacak: t.alacak + parseOnbinlik(k.alacak),
    }),
    { borc: BigInt(0), alacak: BigInt(0) }
  );
}
