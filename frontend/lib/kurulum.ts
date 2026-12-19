import { apiJson } from '@/lib/api';
import { tcknGecerli, vknGecerli } from '@/lib/kimlikNo';

export type KurulumAdimKodu =
  | 'firma_profili'
  | 'kasa_hesabi'
  | 'ilk_cari'
  | 'ilk_urun'
  | 'muhasebe_baslatildi'
  | 'musavir_davet'
  | 'ilk_fatura';

export interface KurulumAdim {
  kod: KurulumAdimKodu;
  tamam: boolean;
}

export interface KurulumDurumu {
  adimlar: KurulumAdim[];
  tamamlanan: number;
  toplam: number;
}

export interface SihirbazAdimi {
  no: number;
  baslik: string;
  aciklama: string;
  kodlar: KurulumAdimKodu[];
}

export const SIHIRBAZ_ADIMLARI: SihirbazAdimi[] = [
  {
    no: 1,
    baslik: 'Firma bilgileri',
    aciklama: 'Faturalarda ve e-faturada kullanılacak firma kimliği.',
    kodlar: ['firma_profili'],
  },
  {
    no: 2,
    baslik: 'Kasa / banka hesabı',
    aciklama: 'Tahsilat ve ödemelerin işleneceği en az bir hesap.',
    kodlar: ['kasa_hesabi'],
  },
  {
    no: 3,
    baslik: 'Veri aktarımı',
    aciklama: 'Carileri Excel dosyasından alın ya da ilk cariyi elle ekleyin.',
    kodlar: ['ilk_cari'],
  },
  {
    no: 4,
    baslik: 'İlk ürün ya da hizmet',
    aciklama: 'Faturada kullanılacak en az bir ürün ya da hizmet tanımlayın. Fiyatlar KDV hariç girilir.',
    kodlar: ['ilk_urun'],
  },
  {
    no: 5,
    baslik: 'Muhasebeyi başlat',
    aciklama: 'Müşavirinizle çalışıyorsanız hesap planını ve muhasebe ayarlarını oluşturun. Bu adım isteğe bağlıdır.',
    kodlar: ['muhasebe_baslatildi'],
  },
  {
    no: 6,
    baslik: 'Mali müşavir davet et',
    aciklama: 'Müşavirinize firmaya erişim daveti gönderebilirsiniz. Bu adım isteğe bağlıdır.',
    kodlar: ['musavir_davet'],
  },
  {
    no: 7,
    baslik: 'İlk faturayı kes',
    aciklama: 'İlk satış ya da alış faturanızı oluşturup onaylayın.',
    kodlar: ['ilk_fatura'],
  },
];

export const ATLANAN_ANAHTAR = 'kurulum_atlanan';

export function kurulumDurumuGetir(): Promise<KurulumDurumu> {
  return apiJson<KurulumDurumu>('/api/panel/kurulum');
}

export function adimTamamMi(durum: KurulumDurumu | null, adim: SihirbazAdimi): boolean {
  if (!durum) return false;
  return adim.kodlar.every((kod) => durum.adimlar.some((a) => a.kod === kod && a.tamam));
}

export function ilkEksikAdim(durum: KurulumDurumu | null): number {
  if (!durum) return 1;
  const eksik = SIHIRBAZ_ADIMLARI.find((adim) => !adimTamamMi(durum, adim));
  return eksik ? eksik.no : SIHIRBAZ_ADIMLARI.length;
}

export function atlananlariOku(): number[] {
  if (typeof window === 'undefined') return [];
  try {
    const ham = window.localStorage.getItem(ATLANAN_ANAHTAR);
    if (!ham) return [];
    const veri: unknown = JSON.parse(ham);
    return Array.isArray(veri) ? veri.filter((n): n is number => typeof n === 'number') : [];
  } catch {
    return [];
  }
}

export function atlananEkle(no: number): number[] {
  const liste = Array.from(new Set([...atlananlariOku(), no]));
  try {
    window.localStorage.setItem(ATLANAN_ANAHTAR, JSON.stringify(liste));
  } catch {
    return liste;
  }
  return liste;
}

export function vknTcknHatasi(deger: string): string | null {
  const temiz = deger.trim();
  if (temiz.length === 0) return 'VKN veya TCKN giriniz';
  if (!/^\d+$/.test(temiz)) return 'Yalnızca rakam giriniz';
  if (temiz.length === 10) return vknGecerli(temiz) ? null : 'Geçersiz VKN (vergi kimlik numarası)';
  if (temiz.length === 11) return tcknGecerli(temiz) ? null : 'Geçersiz TCKN';
  return 'VKN 10, TCKN 11 haneli olmalıdır';
}
