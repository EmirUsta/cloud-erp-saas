import { parseOnbinlik, type SatirGirdi } from '@/lib/fatura';

export interface Urun {
  id: string;
  kod: string;
  ad: string;
  birim: string;
  kdv_orani: number;
  alis_fiyati: string;
  satis_fiyati: string;
  aktif: boolean;
}

export interface Satir {
  key: number;
  urun_id: string;
  birim: string;
  miktar: string;
  birim_fiyat: string;
  iskonto_yuzde: string;
  kdv_orani: number;
  tevkifat_ac: boolean;
  tevkifat_pay: string | number;
  tevkifat_payda: string | number;
  tevkifat_kodu: string;
  istisna_kodu: string;
  istisna_sebebi: string;
  stopaj_turu: string;
}

let sayac = 0;

export function bosSatir(): Satir {
  sayac += 1;
  return {
    key: sayac,
    urun_id: '',
    birim: 'adet',
    miktar: '1',
    birim_fiyat: '0',
    iskonto_yuzde: '',
    kdv_orani: 20,
    tevkifat_ac: false,
    tevkifat_pay: '5',
    tevkifat_payda: '10',
    tevkifat_kodu: '',
    istisna_kodu: '',
    istisna_sebebi: '',
    stopaj_turu: '',
  };
}

export function satirGirdisi(s: Satir): SatirGirdi {
  return {
    miktar: s.miktar,
    birim_fiyat: s.birim_fiyat,
    iskonto_yuzde: s.iskonto_yuzde,
    kdv_orani: s.kdv_orani,
    tevkifat_pay: s.tevkifat_ac && s.kdv_orani > 0 ? parseInt(String(s.tevkifat_pay), 10) || 0 : null,
    tevkifat_payda: s.tevkifat_ac && s.kdv_orani > 0 ? parseInt(String(s.tevkifat_payda), 10) || 1 : null,
  };
}

export interface SatirKurus {
  brut: bigint;
  iskonto: bigint;
  matrah: bigint;
  kdv: bigint;
  tevkifat: bigint;
  toplam: bigint;
}

export interface BelgeKurus {
  matrah: bigint;
  kdv: bigint;
  tevkifat: bigint;
  genel: bigint;
}

function yuvarlaBol(a: bigint, b: bigint): bigint {
  return (a * BigInt(2) + b) / (b * BigInt(2));
}

export function brutKurus(s: Satir): bigint {
  const brut8 = parseOnbinlik(s.miktar) * parseOnbinlik(s.birim_fiyat);
  return yuvarlaBol(brut8, BigInt(1000000));
}

export function satirKurusHesapla(s: Satir): SatirKurus {
  const brut = brutKurus(s);
  const iskonto = yuvarlaBol(brut * parseOnbinlik(s.iskonto_yuzde), BigInt(1000000));
  const matrah = brut - iskonto;
  const kdv = yuvarlaBol(matrah * BigInt(s.kdv_orani), BigInt(100));

  let tevkifat = BigInt(0);
  if (s.tevkifat_ac && s.kdv_orani > 0) {
    const pay = parseInt(String(s.tevkifat_pay), 10) || 0;
    const payda = parseInt(String(s.tevkifat_payda), 10) || 1;
    tevkifat = yuvarlaBol(kdv * BigInt(pay), BigInt(payda));
  }

  return { brut, iskonto, matrah, kdv, tevkifat, toplam: matrah + kdv - tevkifat };
}

export function satirTutari(s: Satir): bigint {
  return satirKurusHesapla(s).toplam;
}

export function belgeKurusHesapla(satirlar: Satir[]): BelgeKurus {
  let matrah = BigInt(0);
  let kdv = BigInt(0);
  let tevkifat = BigInt(0);
  for (const s of satirlar) {
    const r = satirKurusHesapla(s);
    matrah += r.matrah;
    kdv += r.kdv;
    tevkifat += r.tevkifat;
  }
  return { matrah, kdv, tevkifat, genel: matrah + kdv - tevkifat };
}

export function birimFiyatDegeri(s: string): string {
  const [tam = '0', kesir = ''] = s.trim().replace(',', '.').split('.');
  return `${tam || '0'}.${kesir.padEnd(4, '0').slice(0, 4)}`;
}
