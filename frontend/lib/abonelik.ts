import { apiCall } from '@/lib/api';

export type PlanKodu = 'ucretsiz' | 'baslangic' | 'profesyonel' | 'musavir_paketi';
export type UcretliPlanKodu = 'baslangic' | 'profesyonel';
export type AbonelikDurumu = 'deneme' | 'aktif' | 'odeme_bekliyor' | 'iptal';
export type OdemeDonemi = 'aylik' | 'yillik';
export type OdemeBildirimDurumu = 'bekliyor' | 'onaylandi' | 'reddedildi';

export interface Plan {
  kod: PlanKodu;
  ad: string;
  aciklama: string;
  fiyat_aylik: string;
  para_birimi: string;
  aylik_fatura: number | null;
  kullanici: number | null;
  depo: number | null;
  doviz: boolean;
  e_belge_sinirsiz: boolean;
  secilebilir: boolean;
}

export interface KullanimKalemi {
  kullanilan: number;
  limit: number | null;
}

export interface Kullanim {
  aylik_fatura: KullanimKalemi;
  kullanici: KullanimKalemi;
  depo: KullanimKalemi;
}

export interface Abonelik {
  plan: Plan;
  durum: AbonelikDurumu;
  deneme_bitis: string | null;
  deneme_kalan_gun: number | null;
  donem_bitis: string | null;
  bekleyen_plan: PlanKodu | null;
  odeme_gecikme_baslangic: string | null;
  odeme_tolerans_bitis: string | null;
  kayit_kilitli: boolean;
  kullanim: Kullanim;
  uyarilar: string[];
}

export interface DegistirSonucu {
  abonelik: Abonelik;
  uyarilar: string[];
  odeme_gerekli: boolean;
  tutar: string | null;
}

export interface PlanListesi {
  planlar: Plan[];
  deneme_plani: PlanKodu;
}

export interface OdemeBilgisi {
  iban: string;
  alici_unvan: string;
  banka: string;
  aciklama_kodu: string;
}

export interface OdemeBildirimi {
  id: string;
  plan_kodu: string;
  donem: OdemeDonemi;
  tutar: string;
  odeme_tarihi: string;
  gonderen_ad: string;
  dekont_no: string | null;
  aciklama: string | null;
  durum: OdemeBildirimDurumu;
  karar_notu: string | null;
  karar_zamani: string | null;
  olusturma: string;
}

export interface OdemeBildirimiIstek {
  plan_kodu: UcretliPlanKodu;
  donem: OdemeDonemi;
  tutar: string;
  odeme_tarihi: string;
  gonderen_ad: string;
  dekont_no: string | null;
  aciklama: string | null;
}

export const DURUM_ETIKETI: Record<AbonelikDurumu, string> = {
  deneme: 'Deneme',
  aktif: 'Aktif',
  odeme_bekliyor: 'Ödeme bekleniyor',
  iptal: 'Ücretsiz pakette',
};

export const ALAN_ETIKETI: Record<keyof Kullanim, string> = {
  aylik_fatura: 'Bu ayki onaylı fatura',
  kullanici: 'Kullanıcı',
  depo: 'Depo',
};

export const DONEM_ETIKETI: Record<OdemeDonemi, string> = {
  aylik: 'Aylık',
  yillik: 'Yıllık',
};

export const BILDIRIM_ETIKETI: Record<OdemeBildirimDurumu, string> = {
  bekliyor: 'Bekliyor',
  onaylandi: 'Onaylandı',
  reddedildi: 'Reddedildi',
};

const SUNUCU_HATASI = 'Sunucuya ulaşılamadı, lütfen tekrar deneyin';

export class AbonelikHatasi extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}

export async function hataCevir(res: Response, fallback: string): Promise<AbonelikHatasi> {
  const body = await res.json().catch(() => ({}));
  const detail = typeof body?.detail === 'string' ? body.detail : '';
  if (res.status === 403 && !detail) return new AbonelikHatasi('Bu işlem için yetkiniz yok', 403);
  return new AbonelikHatasi(detail || fallback, res.status);
}

async function istek<T>(yol: string, fallback: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await apiCall(yol, init);
  } catch {
    throw new AbonelikHatasi(SUNUCU_HATASI, 0);
  }
  if (!res.ok) throw await hataCevir(res, fallback);
  return (await res.json()) as T;
}

export function abonelikGetir(): Promise<Abonelik> {
  return istek<Abonelik>('/api/abonelik', 'Abonelik bilgisi yüklenemedi');
}

export async function planlariGetir(): Promise<Plan[]> {
  const liste = await istek<PlanListesi>('/api/abonelik/planlar', 'Paketler yüklenemedi');
  return liste.planlar;
}

export function planDegistir(plan: PlanKodu): Promise<DegistirSonucu> {
  return istek<DegistirSonucu>('/api/abonelik/degistir', 'Plan değiştirilemedi', {
    method: 'POST',
    body: JSON.stringify({ plan }),
  });
}

export function odemeBilgisiGetir(plan: UcretliPlanKodu): Promise<OdemeBilgisi> {
  const sorgu = new URLSearchParams({ plan });
  return istek<OdemeBilgisi>(`/api/abonelik/odeme-bilgisi?${sorgu.toString()}`, 'Havale bilgileri alınamadı');
}

export function odemeBildirimiGonder(veri: OdemeBildirimiIstek): Promise<OdemeBildirimi> {
  return istek<OdemeBildirimi>('/api/abonelik/odeme-bildirimi', 'Ödeme bildirimi gönderilemedi', {
    method: 'POST',
    body: JSON.stringify(veri),
  });
}

export function odemeBildirimleriGetir(): Promise<OdemeBildirimi[]> {
  return istek<OdemeBildirimi[]>('/api/abonelik/odeme-bildirimleri', 'Ödeme bildirimleri yüklenemedi');
}

export function ucretliPlanMi(plan: Plan): plan is Plan & { kod: UcretliPlanKodu } {
  return (plan.kod === 'baslangic' || plan.kod === 'profesyonel') && Number(plan.fiyat_aylik) > 0;
}

export function kullanimOrani(kalem: KullanimKalemi): number | null {
  if (kalem.limit === null || kalem.limit <= 0) return null;
  return Math.min(100, Math.round((kalem.kullanilan / kalem.limit) * 100));
}

export function limitMetni(kalem: KullanimKalemi): string {
  return kalem.limit === null ? `${kalem.kullanilan} / Sınırsız` : `${kalem.kullanilan} / ${kalem.limit}`;
}

export function fiyatSayisi(plan: Plan): number {
  return Number(plan.fiyat_aylik);
}

export function hataMesaji(error: unknown): string {
  return error instanceof Error && error.message ? error.message : SUNUCU_HATASI;
}
