export type OneriKaynak = 'hafiza' | 'kod' | 'ad';

export interface UrunOneri {
  urun_id: string;
  kod: string;
  ad: string;
  kaynak: OneriKaynak;
}

export interface OnizlemeSatir {
  sira: number;
  ad: string;
  satici_kodu: string | null;
  miktar: string;
  birim_kodu: string;
  birim_fiyat: string;
  iskonto_tutar: string | null;
  kdv_orani: number;
  tevkifat_kodu: string | null;
  tevkifat_pay: number | null;
  tevkifat_payda: number | null;
  istisna_kodu: string | null;
  istisna_sebebi: string | null;
  oneri: UrunOneri | null;
}

export interface SaticiOzet {
  vkn: string;
  unvan: string;
  vergi_dairesi: string | null;
  adres: string | null;
  ilce: string | null;
  il: string | null;
}

export interface TedarikciOzet {
  id: string | null;
  unvan: string;
  vergi_no: string;
  yeni: boolean;
}

export interface ToplamOzet {
  matrah: string;
  kdv: string;
  tevkifat: string;
  odenecek: string;
}

export interface Mutabakat {
  odenecek_tutar: string;
  taslak_genel_toplam: string;
  fark: string;
  uyari: boolean;
  mesaj: string | null;
}

export interface OnizlemeIcerik {
  gelen_fatura_id: string;
  durum: string;
  fatura_id: string | null;
  ettn: string;
  fatura_no: string;
  tarih: string;
  profil: string;
  tip: string;
  para_birimi: string;
  kur: string | null;
  satici: SaticiOzet;
  tedarikci: TedarikciOzet;
  satirlar: OnizlemeSatir[];
  toplam: ToplamOzet;
  mutabakat: Mutabakat;
  uyarilar: string[];
}

export interface OnizlemeSonuc {
  dosya: string;
  durum: 'onizleme' | 'mukerrer' | 'hata';
  gelen_fatura_id: string | null;
  hata: string | null;
  onizleme: OnizlemeIcerik | null;
}

export interface OnizlemeYanit {
  sonuclar: OnizlemeSonuc[];
}

export interface SatirEslesme {
  sira: number;
  urun_id: string | null;
}

export interface AktarIstek {
  yeni_tedarikci_onay: boolean;
  satirlar: SatirEslesme[];
}

export interface AktarYanit {
  gelen_fatura_id: string;
  fatura_id: string;
  cari_id: string;
  yeni_tedarikci: boolean;
  taslak_genel_toplam: string;
  mutabakat: Mutabakat;
  uyarilar: string[];
}

export interface GelenFaturaOzet {
  id: string;
  ettn: string;
  dosya_adi: string;
  fatura_no: string;
  tarih: string;
  satici_vkn: string;
  satici_unvan: string;
  para_birimi: string;
  odenecek_tutar: string;
  durum: 'onizleme' | 'aktarildi' | 'reddedildi';
  cari_id: string | null;
  fatura_id: string | null;
  created_at: string;
}

export interface StokUrun {
  id: string;
  kod: string;
  ad: string;
  aktif: boolean;
}

export const ONERI_ETIKET: Record<OneriKaynak, string> = {
  hafiza: 'Hatırlanan eşleme',
  kod: 'Ürün kodu eşleşti',
  ad: 'Ürün adı eşleşti',
};

export const GELEN_DURUM_ETIKET: Record<string, string> = {
  onizleme: 'Önizleme',
  aktarildi: 'Taslağa aktarıldı',
  reddedildi: 'Reddedildi',
};

export const GELEN_DURUM_RENK: Record<string, string> = {
  onizleme: 'bg-yellow-100 text-yellow-800',
  aktarildi: 'bg-green-100 text-green-800',
  reddedildi: 'bg-gray-200 text-gray-700',
};

export const YUKLEME_UZANTILARI = '.xml,.zip,application/xml,text/xml,application/zip';

export function dosyaUygunMu(ad: string): boolean {
  const kucuk = ad.toLowerCase();
  return kucuk.endsWith('.xml') || kucuk.endsWith('.zip');
}

export interface HataBilgisi {
  mesaj: string;
  gelenFaturaId: string | null;
}

export async function gelenHataBilgisi(response: Response, varsayilan: string): Promise<HataBilgisi> {
  try {
    const body = await response.json();
    const detail = body?.detail;
    if (typeof detail === 'string') return { mesaj: detail, gelenFaturaId: null };
    if (detail && typeof detail === 'object' && typeof detail.mesaj === 'string') {
      return {
        mesaj: detail.mesaj,
        gelenFaturaId: typeof detail.gelen_fatura_id === 'string' ? detail.gelen_fatura_id : null,
      };
    }
    if (Array.isArray(detail)) {
      const metin = detail
        .map((d: { msg?: string }) => d?.msg)
        .filter(Boolean)
        .join('; ');
      return { mesaj: metin || varsayilan, gelenFaturaId: null };
    }
  } catch {
    return { mesaj: `${varsayilan} (${response.status})`, gelenFaturaId: null };
  }
  return { mesaj: `${varsayilan} (${response.status})`, gelenFaturaId: null };
}

export function oneriEtiketi(oneri: UrunOneri | null): string {
  return oneri ? ONERI_ETIKET[oneri.kaynak] : 'Eşleme yok (hizmet/masraf)';
}

export function kdvEtiketi(satir: OnizlemeSatir): string {
  if (satir.tevkifat_kodu && satir.tevkifat_pay !== null && satir.tevkifat_payda !== null) {
    return `%${satir.kdv_orani} KDV, tevkifat ${satir.tevkifat_pay}/${satir.tevkifat_payda} (${satir.tevkifat_kodu})`;
  }
  if (satir.istisna_kodu) {
    return `%0 KDV, istisna ${satir.istisna_kodu}`;
  }
  return `%${satir.kdv_orani} KDV`;
}

export function ilkSecimler(satirlar: OnizlemeSatir[]): Record<number, string> {
  const secimler: Record<number, string> = {};
  for (const satir of satirlar) {
    secimler[satir.sira] = satir.oneri?.urun_id ?? '';
  }
  return secimler;
}

export function miktarMetin(s: string): string {
  const t = s.trim();
  if (!t.includes('.')) return t.replace('.', ',');
  return t.replace(/0+$/, '').replace(/\.$/, '').replace('.', ',');
}
