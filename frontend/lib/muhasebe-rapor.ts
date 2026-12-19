import { apiCall, getErrorMessage } from '@/lib/api';
import { paraMetin, tarihMetin } from '@/lib/bicim';

export type RaporFormat = 'xlsx' | 'pdf';
export type BakiyeYonu = 'borc' | 'alacak' | 'sifir';

export interface HesapSecenek {
  id: string;
  kod: string;
  ad: string;
  tip: string;
  ust_kod: string | null;
  aktif: boolean;
  sistem: boolean;
}

export interface MizanSatir {
  hesap_kod: string;
  hesap_ad: string;
  hesap_tip: string;
  acilis_borc: string;
  acilis_alacak: string;
  donem_borc: string;
  donem_alacak: string;
  kapanis_borc: string;
  kapanis_alacak: string;
}

export interface MizanToplam {
  acilis_borc: string;
  acilis_alacak: string;
  donem_borc: string;
  donem_alacak: string;
  kapanis_borc: string;
  kapanis_alacak: string;
}

export interface MizanRapor {
  baslangic: string | null;
  bitis: string | null;
  tum: boolean;
  satirlar: MizanSatir[];
  toplam: MizanToplam;
  dengeli: boolean;
}

export interface DefterSatir {
  tarih: string;
  yil: number;
  fis_no: number;
  fis_id: string;
  aciklama: string | null;
  kaynak_tip: string;
  borc: string;
  alacak: string;
  bakiye: string;
  bakiye_yonu: BakiyeYonu;
}

export interface DefterKebir {
  hesap_kod: string;
  hesap_ad: string;
  hesap_tip: string;
  normal_bakiye: 'borc' | 'alacak';
  bakiye_formulu: string;
  baslangic: string | null;
  bitis: string | null;
  acilis_bakiyesi: string;
  acilis_yonu: BakiyeYonu;
  toplam_borc: string;
  toplam_alacak: string;
  kapanis_bakiyesi: string;
  kapanis_yonu: BakiyeYonu;
  satirlar: DefterSatir[];
}

export interface YevmiyeKalem {
  sira: number;
  hesap_kod: string;
  hesap_ad: string;
  borc: string;
  alacak: string;
  aciklama: string | null;
}

export interface YevmiyeFis {
  id: string;
  yil: number;
  fis_no: number;
  tarih: string;
  aciklama: string | null;
  kaynak_tip: string;
  ters_fis_id: string | null;
  kalemler: YevmiyeKalem[];
  toplam_borc: string;
  toplam_alacak: string;
}

export interface YevmiyeRapor {
  baslangic: string | null;
  bitis: string | null;
  fisler: YevmiyeFis[];
  toplam_borc: string;
  toplam_alacak: string;
  dengeli: boolean;
}

export type RaporParams = Record<string, string | undefined | null>;

export function sorguMetni(params: RaporParams): string {
  const sp = new URLSearchParams();
  for (const [anahtar, deger] of Object.entries(params)) {
    if (deger !== undefined && deger !== null && deger !== '') {
      sp.set(anahtar, deger);
    }
  }
  return sp.toString();
}

function yolSorgu(yol: string, params: RaporParams): string {
  const q = sorguMetni(params);
  return q ? `${yol}?${q}` : yol;
}

export function tarihParam(deger: string | null | undefined): string {
  return deger && /^\d{4}-\d{2}-\d{2}$/.test(deger) ? deger : '';
}

export function tarihAraligiHatasi(baslangic: string, bitis: string): string | null {
  if (baslangic && bitis && bitis < baslangic) {
    return 'Bitiş tarihi başlangıç tarihinden önce olamaz';
  }
  return null;
}

export function tarihGoster(iso: string | null | undefined): string {
  return tarihMetin(iso);
}

export function tutarGoster(deger: string | null | undefined): string {
  if (!deger) return '0,00';
  return paraMetin(deger);
}

export function mutlakTutar(deger: string): string {
  return deger.startsWith('-') ? deger.slice(1) : deger;
}

export function yonEtiketi(yon: BakiyeYonu): string {
  if (yon === 'borc') return 'B';
  if (yon === 'alacak') return 'A';
  return '-';
}

export function normalBakiyeEtiketi(normal: 'borc' | 'alacak'): string {
  return normal === 'borc' ? 'Borç' : 'Alacak';
}

export async function raporGetir<T>(yol: string, params: RaporParams = {}): Promise<T> {
  const response = await apiCall(yolSorgu(yol, params), { method: 'GET' });
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Rapor alınamadı'));
  }
  return response.json() as Promise<T>;
}

export async function raporIndir(
  yol: string,
  params: RaporParams,
  dosyaAdi: string
): Promise<void> {
  const response = await apiCall(yolSorgu(yol, params), { method: 'GET' });
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Dosya indirilemedi'));
  }
  const blob = await response.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = dosyaAdi;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => window.URL.revokeObjectURL(url), 0);
}
