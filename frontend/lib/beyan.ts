import {
  raporGetir,
  raporIndir,
  type RaporFormat,
  type RaporParams,
} from '@/lib/muhasebe-rapor';

export const KDV_YOL = '/api/beyan/kdv';
export const MUHTASAR_YOL = '/api/beyan/muhtasar';

export const AYLAR = [
  'Ocak',
  'Şubat',
  'Mart',
  'Nisan',
  'Mayıs',
  'Haziran',
  'Temmuz',
  'Ağustos',
  'Eylül',
  'Ekim',
  'Kasım',
  'Aralık',
];

export interface OranSatiri {
  kdv_orani: number;
  matrah: string;
  kdv: string;
}

export interface TevkifatSatiri {
  tevkifat_kodu: string | null;
  pay: number;
  payda: number;
  satir_adedi: number;
  matrah: string;
  hesaplanan_kdv: string;
  tevkif_edilen_kdv: string;
  beyan_edilecek_kdv: string;
}

export interface IstisnaSatiri {
  istisna_kodu: string | null;
  satir_adedi: number;
  matrah: string;
}

export interface AlisTevkifatSatiri {
  tevkifat_kodu: string | null;
  pay: number;
  payda: number;
  satir_adedi: number;
  matrah: string;
  kdv: string;
  tevkif_edilen_kdv: string;
  indirilecek_kdv: string;
}

export interface SatisBolumu {
  oranlar: OranSatiri[];
  tevkifatlar: TevkifatSatiri[];
  istisnalar: IstisnaSatiri[];
}

export interface AlisBolumu {
  oranlar: OranSatiri[];
  tevkifatlar: AlisTevkifatSatiri[];
}

export interface KdvOzet {
  satis_kdv_toplam: string;
  satis_tevkif_toplam: string;
  perakende_satis_kdv: string;
  hesaplanan_kdv: string;
  indirilecek_kdv: string;
  fark: string;
  onceki_devreden_kdv: string;
  odenecek_kdv: string;
  sonraki_doneme_devreden_kdv: string;
  sorumlu_tevkif_kdv2_bilgi: string;
}

export interface Uyari {
  kod: string;
  mesaj: string;
  adet: number;
}

export interface KdvBeyanOzeti {
  yil: number;
  ay: number;
  donem_baslangic: string;
  donem_bitis: string;
  satis: SatisBolumu;
  alis: AlisBolumu;
  ozet: KdvOzet;
  uyarilar: Uyari[];
  bilgi: string;
}

export interface DonemSorgu {
  yil: string;
  ay: string;
}

export interface KdvSorgu extends DonemSorgu {
  onceki: string;
}

export function tamSayiMi(deger: string, min: number, max: number): boolean {
  if (!/^\d+$/.test(deger)) return false;
  const n = Number(deger);
  return n >= min && n <= max;
}

export function decimalNormalize(deger: string): string | null {
  const t = deger.trim();
  if (t === '') return '';
  const nokta = t.replace(',', '.');
  return /^\d+(\.\d+)?$/.test(nokta) ? nokta : null;
}

export function oncekiAy(bugun: Date): { yil: number; ay: number } {
  const yil = bugun.getFullYear();
  const ayIndeksi = bugun.getMonth();
  if (ayIndeksi === 0) return { yil: yil - 1, ay: 12 };
  return { yil, ay: ayIndeksi };
}

export function pozitifMi(deger: string): boolean {
  return !deger.startsWith('-') && /[1-9]/.test(deger);
}

export function sorguOku(anahtar: string): KdvSorgu | null {
  const p = new URLSearchParams(anahtar);
  const yil = p.get('yil') ?? '';
  const ay = p.get('ay') ?? '';
  const onceki = decimalNormalize(p.get('onceki') ?? '');
  if (!tamSayiMi(yil, 2000, 2100) || !tamSayiMi(ay, 1, 12) || onceki === null) {
    return null;
  }
  return { yil: String(Number(yil)), ay: String(Number(ay)), onceki };
}

function sorguParams(sorgu: KdvSorgu, format?: RaporFormat): RaporParams {
  return {
    yil: sorgu.yil,
    ay: sorgu.ay,
    onceki_devreden: sorgu.onceki || undefined,
    format,
  };
}

export function kdvGetir(sorgu: KdvSorgu): Promise<KdvBeyanOzeti> {
  return raporGetir<KdvBeyanOzeti>(KDV_YOL, sorguParams(sorgu));
}

export function kdvIndir(sorgu: KdvSorgu, format: RaporFormat): Promise<void> {
  const dosyaAdi = `kdv-beyan-${sorgu.yil}-${sorgu.ay.padStart(2, '0')}.${format}`;
  return raporIndir(KDV_YOL, sorguParams(sorgu, format), dosyaAdi);
}

export interface StopajTuruSecenek {
  kod: string;
  etiket: string;
  dayanak: string;
  oran: number;
}

export const STOPAJ_TURLERI: StopajTuruSecenek[] = [
  { kod: 'serbest_meslek', etiket: 'Serbest meslek kazancı', dayanak: 'GVK 94/2-b', oran: 20 },
  { kod: 'kira', etiket: 'Kira ödemesi', dayanak: 'GVK 94/5-a', oran: 20 },
  { kod: 'ciftci_alim_2', etiket: 'Çiftçiden tarımsal ürün alımı (%2)', dayanak: 'GVK 94/11', oran: 2 },
  { kod: 'ciftci_alim_4', etiket: 'Çiftçiden tarımsal ürün alımı (%4)', dayanak: 'GVK 94/11', oran: 4 },
];

export function stopajOran(kod: string | null | undefined): number | null {
  if (!kod) return null;
  return STOPAJ_TURLERI.find((t) => t.kod === kod)?.oran ?? null;
}

export function stopajKurus(matrahKurus: bigint, oran: number): bigint {
  return (matrahKurus * BigInt(oran * 100) + BigInt(5000)) / BigInt(10000);
}

export interface StopajOzetSatiri {
  stopaj_turu: string;
  etiket: string;
  dayanak: string;
  oran: string;
  satir_adedi: number;
  matrah: string;
  kesilen_vergi: string;
}

export interface StopajBelgeSatiri {
  fatura_id: string;
  fatura_no: string | null;
  tarih: string;
  cari_unvan: string;
  vergi_no: string | null;
  stopaj_turu: string;
  oran: string;
  matrah: string;
  kesilen_vergi: string;
}

export interface MuhtasarOzeti {
  yil: number;
  ay: number;
  donem_baslangic: string;
  donem_bitis: string;
  ozet: StopajOzetSatiri[];
  belgeler: StopajBelgeSatiri[];
  toplam_matrah: string;
  toplam_kesilen_vergi: string;
  uyarilar: Uyari[];
  bilgi: string;
}

export function donemOku(anahtar: string): DonemSorgu | null {
  const p = new URLSearchParams(anahtar);
  const yil = p.get('yil') ?? '';
  const ay = p.get('ay') ?? '';
  if (!tamSayiMi(yil, 2000, 2100) || !tamSayiMi(ay, 1, 12)) {
    return null;
  }
  return { yil: String(Number(yil)), ay: String(Number(ay)) };
}

export function muhtasarGetir(sorgu: DonemSorgu): Promise<MuhtasarOzeti> {
  return raporGetir<MuhtasarOzeti>(MUHTASAR_YOL, { yil: sorgu.yil, ay: sorgu.ay });
}

export function muhtasarIndir(sorgu: DonemSorgu, format: RaporFormat): Promise<void> {
  const dosyaAdi = `muhtasar-${sorgu.yil}-${sorgu.ay.padStart(2, '0')}.${format}`;
  return raporIndir(MUHTASAR_YOL, { yil: sorgu.yil, ay: sorgu.ay, format }, dosyaAdi);
}
