import { paraMetin } from '@/lib/bicim';

export type CariTipi = 'musteri' | 'tedarikci';

export interface CariKaydi {
  id: string;
  unvan: string;
  tip: CariTipi;
  vergi_no: string | null;
  ad: string | null;
  soyad: string | null;
  telefon: string | null;
  email: string | null;
  adres: string | null;
  il: string | null;
  ilce: string | null;
  posta_kodu: string | null;
  vergi_dairesi: string | null;
  ulke: string | null;
}

export interface CariListeSatiri extends CariKaydi {
  bakiye: string;
}

export interface CariFormDegeri {
  tip: CariTipi;
  unvan: string;
  vergi_no: string;
  ad: string;
  soyad: string;
  telefon: string;
  email: string;
  adres: string;
  il: string;
  ilce: string;
  posta_kodu: string;
  vergi_dairesi: string;
  ulke: string;
}

const ISTEGE_BAGLI_ALANLAR = [
  'telefon',
  'email',
  'adres',
  'il',
  'ilce',
  'posta_kodu',
  'vergi_dairesi',
  'ulke',
] as const;

export const BOS_CARI_FORMU: CariFormDegeri = {
  tip: 'musteri',
  unvan: '',
  vergi_no: '',
  ad: '',
  soyad: '',
  telefon: '',
  email: '',
  adres: '',
  il: '',
  ilce: '',
  posta_kodu: '',
  vergi_dairesi: '',
  ulke: 'Türkiye',
};

export function cariFormDegeri(kayit: CariKaydi): CariFormDegeri {
  return {
    tip: kayit.tip,
    unvan: kayit.unvan,
    vergi_no: kayit.vergi_no ?? '',
    ad: kayit.ad ?? '',
    soyad: kayit.soyad ?? '',
    telefon: kayit.telefon ?? '',
    email: kayit.email ?? '',
    adres: kayit.adres ?? '',
    il: kayit.il ?? '',
    ilce: kayit.ilce ?? '',
    posta_kodu: kayit.posta_kodu ?? '',
    vergi_dairesi: kayit.vergi_dairesi ?? '',
    ulke: kayit.ulke ?? 'Türkiye',
  };
}

export function tipEtiketi(tip: CariTipi): string {
  return tip === 'musteri' ? 'Müşteri' : 'Tedarikçi';
}

export function bakiyeTutari(deger: string): string {
  return paraMetin(deger, { birim: 'TL' });
}

export function yeniCariGovdesi(d: CariFormDegeri): Record<string, string> {
  const vergi = d.vergi_no.trim();
  const govde: Record<string, string> = { unvan: d.unvan.trim(), tip: d.tip };

  if (vergi) govde.vergi_no = vergi;
  if (vergi.length === 11) {
    govde.ad = d.ad.trim();
    govde.soyad = d.soyad.trim();
  }
  for (const anahtar of ISTEGE_BAGLI_ALANLAR) {
    const deger = d[anahtar].trim();
    if (deger) govde[anahtar] = deger;
  }
  return govde;
}

export function cariGuncellemeGovdesi(d: CariFormDegeri): Record<string, string | null> {
  const vergi = d.vergi_no.trim();
  const tckn = vergi.length === 11;
  const metin = (deger: string): string | null => {
    const temiz = deger.trim();
    return temiz === '' ? null : temiz;
  };

  return {
    tip: d.tip,
    unvan: d.unvan.trim(),
    vergi_no: metin(vergi),
    ad: tckn ? metin(d.ad) : null,
    soyad: tckn ? metin(d.soyad) : null,
    telefon: metin(d.telefon),
    email: metin(d.email),
    adres: metin(d.adres),
    il: metin(d.il),
    ilce: metin(d.ilce),
    posta_kodu: metin(d.posta_kodu),
    vergi_dairesi: metin(d.vergi_dairesi),
    ulke: metin(d.ulke),
  };
}
