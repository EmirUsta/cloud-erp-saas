import { paraMetin } from '@/lib/bicim';

export type GocTur = 'cari' | 'stok' | 'acilis-bakiye';

export type GocStrateji = 'atla' | 'guncelle' | 'hata';

export type ProfilSecimi = 'otomatik' | string;

export const GOC_TURLERI: Record<GocTur, string> = {
  cari: 'Cariler',
  stok: 'Stoklar',
  'acilis-bakiye': 'Açılış Bakiyeleri',
};

export const STRATEJI_ETIKETLERI: Record<GocStrateji, string> = {
  atla: 'Atla (var olanı koru)',
  guncelle: 'Güncelle (var olanı değiştir)',
  hata: 'Hata (işlemi durdur)',
};

export interface GocProfil {
  id: string;
  ad: string;
  aciklama: string;
  program: boolean;
  ornek_dogrulandi: boolean;
}

export interface HataOut {
  satir: number;
  alan: string;
  mesaj: string;
}

export interface MukerrerOut {
  satir: number;
  anahtar: string;
  kaynak: 'dosya' | 'veritabani';
  ilk_satir?: number | null;
}

export interface ProfilAdayOut {
  id: string;
  ad: string;
  puan: number;
}

export interface SutunOut {
  indeks: number;
  baslik: string;
  alan: string | null;
  onerilen: string | null;
}

export interface OnizlemeOut {
  tur: string;
  toplam_satir: number;
  gecerli_sayisi: number;
  hatali_sayisi: number;
  mukerrer_sayisi: number;
  hatalar: HataOut[];
  mukerrerler: MukerrerOut[];
  sutun_hatalari: string[];
  eslesen_sutunlar: Record<string, string>;
  eslesmeyen_sutunlar: string[];
  uyarilar: string[];
  dogrulanamadi: string;
  profil: string;
  profil_otomatik: boolean;
  profil_adaylari: ProfilAdayOut[];
  baslik_satiri: number | null;
  ustte_atlanan: number;
  sutunlar: SutunOut[];
  alan_secenekleri: Record<string, string>;
  toplam_borc: string | null;
  toplam_alacak: string | null;
  dosya_net: string | null;
  bakiye_toplami: string | null;
}

export interface CariBakiyeOut {
  cari_id: string;
  unvan: string;
  vergi_no?: string | null;
  onceki_bakiye: string;
  yazilan_net: string;
  sonuc_bakiye: string;
}

export interface MutabakatOut {
  beklenen_bakiye?: string | null;
  yazilan_net: string;
  uyusuyor: boolean;
  kaynak: string;
}

export interface UygulaOut {
  tur: string;
  toplam_satir: number;
  olusturulan: number;
  guncellenen: number;
  atlanan_mukerrer: number;
  atlanan_hatali: number;
  hatalar: HataOut[];
  uyarilar: string[];
  toplam_borc?: string | null;
  toplam_alacak?: string | null;
  cariler: CariBakiyeOut[];
  mutabakat?: MutabakatOut | null;
  dogrulanamadi: string;
}

export type MukerrerKarari = 'varsayilan' | GocStrateji;

export interface GocIstek {
  strateji: GocStrateji;
  profil: ProfilSecimi;
  esleme?: Record<number, string | null>;
  kararlar: Record<number, MukerrerKarari>;
  atlaHatalilari: boolean;
  tarih?: string;
  beklenenBakiye?: string;
}

export function gocSorgu(istek: GocIstek): string {
  const p = new URLSearchParams();
  p.set('strateji', istek.strateji);
  p.set('profil', istek.profil || 'otomatik');
  if (istek.esleme) {
    p.set('esleme', JSON.stringify(istek.esleme));
  }
  const kararlar: Record<string, GocStrateji> = {};
  for (const [satir, karar] of Object.entries(istek.kararlar)) {
    if (karar !== 'varsayilan') {
      kararlar[satir] = karar;
    }
  }
  if (Object.keys(kararlar).length > 0) {
    p.set('kararlar', JSON.stringify(kararlar));
  }
  if (istek.atlaHatalilari) {
    p.set('atla_hatalilari', 'true');
  }
  if (istek.tarih) {
    p.set('tarih', istek.tarih);
  }
  if (istek.beklenenBakiye) {
    p.set('beklenen_bakiye', istek.beklenenBakiye);
  }
  return p.toString();
}

export function sayiBicimi(deger: string | null | undefined): string {
  return paraMetin(deger);
}

export function mutabakatFarki(dosyaNet: string | null, bakiyeToplami: string | null): boolean | null {
  if (dosyaNet === null || bakiyeToplami === null) {
    return null;
  }
  return Number(dosyaNet) === Number(bakiyeToplami);
}
