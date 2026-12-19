import { olcekliDecimal, paraMetin as bicimParaMetin } from '@/lib/bicim';

export interface FaturaSatir {
  id: string;
  sira: number;
  urun_id: string | null;
  aciklama: string | null;
  miktar: string;
  birim: string;
  birim_fiyat: string;
  iskonto_yuzde: string | null;
  iskonto_tutar: string | null;
  kdv_orani: number;
  tevkifat_pay: number | null;
  tevkifat_payda: number | null;
  tevkifat_kodu: string | null;
  istisna_kodu: string | null;
  istisna_sebebi: string | null;
  brut_tutar: string;
  iskonto_hesap: string;
  matrah: string;
  kdv_tutar: string;
  tevkifat_tutar: string;
  toplam: string;
  stopaj_turu: string | null;
  stopaj_orani: string | null;
  stopaj_tutar: string;
  stopaj_tl: string | null;
  matrah_tl: string | null;
  kdv_tl: string | null;
  tevkifat_tl: string | null;
}

export type KurKaynak = 'firma' | 'tcmb' | 'sabit' | 'elle';

export interface Fatura {
  id: string;
  tip: 'satis' | 'alis';
  durum: 'taslak' | 'onayli' | 'iptal';
  no: string | null;
  cari_id: string;
  alici_bilgi: TarafBilgi | null;
  satici_bilgi: TarafBilgi | null;
  tarih: string;
  vade_tarihi: string | null;
  para_birimi: string;
  kur: string | null;
  kur_kaynak: KurKaynak | null;
  kur_tarihi: string | null;
  matrah: string;
  kdv_toplam: string;
  tevkifat_toplam: string;
  stopaj_toplam: string;
  genel_toplam: string;
  matrah_tl: string | null;
  kdv_toplam_tl: string | null;
  tevkifat_toplam_tl: string | null;
  stopaj_toplam_tl: string | null;
  genel_toplam_tl: string | null;
  aciklama: string | null;
  created_at: string;
  satirlar: FaturaSatir[];
}

export interface CariLite {
  id: string;
  unvan: string;
  tip: string;
}

export interface TarafBilgi {
  unvan: string;
  vergi_no: string | null;
  vergi_dairesi: string | null;
  adres: string | null;
  il: string | null;
  ilce: string | null;
  posta_kodu: string | null;
  ulke: string;
  email: string | null;
  telefon: string | null;
  ad: string | null;
  soyad: string | null;
}

export function karsiTaraf(belge: {
  tip: string;
  alici_bilgi: TarafBilgi | null;
  satici_bilgi: TarafBilgi | null;
}): TarafBilgi | null {
  return belge.tip === 'alis' ? belge.satici_bilgi : belge.alici_bilgi;
}

export const PARA_BIRIMLERI = ['TRY', 'USD', 'EUR', 'GBP', 'CHF'] as const;

export const KUR_KAYNAK_ETIKET: Record<KurKaynak, string> = {
  firma: 'Firma kuru',
  tcmb: 'TCMB',
  elle: 'Elle',
  sabit: 'Sabit',
};

export const DURUM_ETIKET: Record<string, string> = {
  taslak: 'Taslak',
  onayli: 'Onaylı',
  iptal: 'İptal',
};

export const DURUM_RENK: Record<string, string> = {
  taslak: 'bg-gray-200 text-gray-900',
  onayli: 'bg-green-700 text-white',
  iptal: 'bg-red-700 text-white',
};

export const TIP_ETIKET: Record<string, string> = {
  satis: 'Satış',
  alis: 'Alış',
};

export const ONAYDA_HESAPLANACAK = 'Onayda hesaplanacak';

export async function hataMesaji(response: Response, varsayilan: string): Promise<string> {
  try {
    const body = await response.json();
    const detail = body?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((d: { msg?: string }) => d?.msg)
        .filter(Boolean)
        .join('; ') || varsayilan;
    }
  } catch {
    return `${varsayilan} (${response.status})`;
  }
  return `${varsayilan} (${response.status})`;
}

const OLCEK = BigInt(10000);
const KUR_OLCEK = BigInt(1000000);

export function parseOnbinlik(s: string): bigint {
  const t = s.trim().replace(',', '.');
  if (!/^\d*\.?\d*$/.test(t) || t === '' || t === '.') return BigInt(0);
  const [i, f = ''] = t.split('.');
  return BigInt(i || '0') * OLCEK + BigInt((f + '0000').slice(0, 4));
}

export function parseKur(s: string | null | undefined): bigint | null {
  if (s === null || s === undefined) return null;
  const t = s.trim().replace(',', '.');
  if (!/^\d+(\.\d{1,6})?$/.test(t)) return null;
  const [i, f = ''] = t.split('.');
  const deger = BigInt(i) * KUR_OLCEK + BigInt((f + '000000').slice(0, 6));
  return deger > BigInt(0) ? deger : null;
}

export function kurGirdiGecerli(s: string): boolean {
  const t = s.trim();
  return t === '' || parseKur(t) !== null;
}

function bolYuvarla(a: bigint, b: bigint): bigint {
  return (a * BigInt(2) + b) / (b * BigInt(2));
}

export interface SatirGirdi {
  miktar: string;
  birim_fiyat: string;
  iskonto_yuzde: string;
  kdv_orani: number;
  tevkifat_pay?: number | null;
  tevkifat_payda?: number | null;
}

export interface Toplam {
  matrah: bigint;
  kdv: bigint;
  tevkifat: bigint;
  genel: bigint;
}

export function satirKurus(s: SatirGirdi): { matrah: bigint; kdv: bigint; tevkifat: bigint; toplam: bigint } {
  const brut = bolYuvarla(parseOnbinlik(s.miktar) * parseOnbinlik(s.birim_fiyat), BigInt(1000000));
  const iskonto = bolYuvarla(brut * parseOnbinlik(s.iskonto_yuzde), BigInt(1000000));
  const matrah = brut - iskonto;
  const kdv = bolYuvarla(matrah * BigInt(s.kdv_orani), BigInt(100));

  let tevkifat = BigInt(0);
  if (s.tevkifat_pay !== null && s.tevkifat_pay !== undefined &&
      s.tevkifat_payda !== null && s.tevkifat_payda !== undefined) {
    tevkifat = bolYuvarla(kdv * BigInt(s.tevkifat_pay), BigInt(s.tevkifat_payda));
  }

  const payable_kdv = kdv - tevkifat;
  const toplam = matrah + payable_kdv;

  return { matrah, kdv, tevkifat, toplam };
}

export function toplamHesapla(satirlar: SatirGirdi[]): Toplam {
  let matrah = BigInt(0);
  let kdv = BigInt(0);
  let tevkifat = BigInt(0);
  for (const s of satirlar) {
    const r = satirKurus(s);
    matrah += r.matrah;
    kdv += r.kdv;
    tevkifat += r.tevkifat;
  }
  const payable_kdv = kdv - tevkifat;
  return { matrah, kdv, tevkifat, genel: matrah + payable_kdv };
}

export function tlToplamHesapla(satirlar: SatirGirdi[], kurMikro: bigint): Toplam {
  let matrah = BigInt(0);
  let kdv = BigInt(0);
  let tevkifat = BigInt(0);
  for (const s of satirlar) {
    const r = satirKurus(s);
    const matrahTl = bolYuvarla(r.matrah * kurMikro, KUR_OLCEK);
    const kdvTl = bolYuvarla(matrahTl * BigInt(s.kdv_orani), BigInt(100));
    let tevkifatTl = BigInt(0);
    if (s.tevkifat_pay !== null && s.tevkifat_pay !== undefined &&
        s.tevkifat_payda !== null && s.tevkifat_payda !== undefined) {
      tevkifatTl = bolYuvarla(kdvTl * BigInt(s.tevkifat_pay), BigInt(s.tevkifat_payda));
    }
    matrah += matrahTl;
    kdv += kdvTl;
    tevkifat += tevkifatTl;
  }
  return { matrah, kdv, tevkifat, genel: matrah + kdv - tevkifat };
}

export function kurusMetin(k: bigint): string {
  return bicimParaMetin(olcekliDecimal(k, 2));
}

export function kurMetin(s: string): string {
  const [tam, ondalik = ''] = s.trim().replace(',', '.').split('.');
  return `${tam},${ondalik.replace(/0+$/, '').padEnd(4, '0')}`;
}

export function paraMetin(s: string): string {
  return bicimParaMetin(s.trim() === '' ? '0' : s);
}
