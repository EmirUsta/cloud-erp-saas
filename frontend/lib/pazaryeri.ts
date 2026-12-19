import { apiCall, getErrorMessage } from '@/lib/api';
import { paraMetin } from '@/lib/bicim';

export type PazaryeriAdi = 'trendyol' | 'hepsiburada' | 'n11' | 'amazon_tr' | 'mock';

export const PAZARYERI_ETIKET: Record<PazaryeriAdi, string> = {
  trendyol: 'Trendyol',
  hepsiburada: 'Hepsiburada',
  n11: 'N11',
  amazon_tr: 'Amazon TR',
  mock: 'Test (mock)',
};

export const PAZARYERI_SECENEKLERI: PazaryeriAdi[] = ['mock', 'trendyol', 'hepsiburada', 'n11', 'amazon_tr'];

export const DURUM_ETIKET: Record<string, string> = {
  yeni: 'Yeni',
  faturalandi: 'Faturalandı',
  iptal: 'İptal / İade',
  hata: 'Hatalı',
};

export const DURUM_SINIF: Record<string, string> = {
  yeni: 'bg-blue-50 text-blue-700 border-blue-200',
  faturalandi: 'bg-green-50 text-green-700 border-green-200',
  iptal: 'bg-gray-100 text-gray-700 border-gray-300',
  hata: 'bg-red-50 text-red-700 border-red-200',
};

export interface Baglanti {
  id: string;
  pazaryeri: PazaryeriAdi;
  ad: string;
  aktif: boolean;
  son_senkron: string | null;
  api_anahtar_maske: string | null;
  created_at: string;
}

export interface SiparisSatir {
  sira: number;
  barkod: string | null;
  stok_kodu: string | null;
  ad: string;
  miktar: string;
  birim_fiyat: string;
  kdv_orani: number;
  komisyon: string;
  kargo: string;
}

export interface Siparis {
  id: string;
  baglanti_id: string | null;
  pazaryeri: PazaryeriAdi;
  siparis_no: string;
  siparis_tarihi: string;
  pazaryeri_durumu: string | null;
  durum: 'yeni' | 'faturalandi' | 'iptal' | 'hata';
  hata_mesaji: string | null;
  musteri_ad: string;
  musteri_tckn_vkn: string | null;
  musteri_adres: string | null;
  toplam_kdv_dahil: string;
  komisyon_tutari: string;
  kargo_tutari: string;
  satirlar: SiparisSatir[];
  cari_id: string | null;
  fatura_id: string | null;
  iptal_uyari: boolean;
}

export interface Esleme {
  id: string;
  pazaryeri: PazaryeriAdi;
  barkod: string | null;
  stok_kodu: string | null;
  urun_id: string;
}

export interface Saglayici {
  ad: PazaryeriAdi;
  adapter_hazir: boolean;
}

export interface SenkronSonuc {
  toplam: number;
  yeni: number;
  guncellenen: number;
  iptal_uyari: number;
}

export interface FaturalaSonuc {
  siparis_id: string;
  fatura_id: string;
  cari_id: string;
  matrah: string;
  kdv: string;
  genel_toplam: string;
  komisyon_tutari: string;
  kargo_tutari: string;
  gider_bilgisi: string;
  yuvarlama_farki: string;
}

export interface EslemesizSatir {
  sira: number;
  barkod: string | null;
  stok_kodu: string | null;
  ad: string;
}

export interface TopluSonuc {
  siparis_id: string;
  basarili: boolean;
  fatura_id: string | null;
  hata: string | null;
}

export interface BaglantiEkleIstek {
  pazaryeri: PazaryeriAdi;
  ad: string;
  api_anahtar?: string;
  api_gizli?: string;
}

export interface EslemeEkleIstek {
  pazaryeri: PazaryeriAdi;
  barkod: string | null;
  stok_kodu: string | null;
  urun_id: string;
}

export class PazaryeriHatasi extends Error {
  readonly eslemesiz: EslemesizSatir[];

  constructor(mesaj: string, eslemesiz: EslemesizSatir[] = []) {
    super(mesaj);
    this.name = 'PazaryeriHatasi';
    this.eslemesiz = eslemesiz;
  }
}

interface EslemesizDetay {
  mesaj?: string;
  eslemesiz_satirlar?: EslemesizSatir[];
}

async function hataOku(response: Response, fallback: string): Promise<PazaryeriHatasi> {
  try {
    const body = (await response.clone().json()) as { detail?: unknown };
    const detail = body.detail;
    if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
      const d = detail as EslemesizDetay;
      return new PazaryeriHatasi(d.mesaj ?? fallback, d.eslemesiz_satirlar ?? []);
    }
  } catch {
    return new PazaryeriHatasi(`${fallback} (${response.status})`);
  }
  return new PazaryeriHatasi(await getErrorMessage(response, fallback));
}

async function istek<T>(yol: string, fallback: string, init?: RequestInit): Promise<T> {
  const response = await apiCall(yol, init);
  if (!response.ok) {
    throw await hataOku(response, fallback);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

function gonder(metot: 'POST' | 'DELETE', govde?: unknown): RequestInit {
  return {
    method: metot,
    body: govde === undefined ? undefined : JSON.stringify(govde),
  };
}

export function saglayicilariGetir(): Promise<Saglayici[]> {
  return istek<Saglayici[]>('/api/pazaryeri/saglayicilar', 'Sağlayıcılar yüklenemedi');
}

export function baglantilariGetir(): Promise<Baglanti[]> {
  return istek<Baglanti[]>('/api/pazaryeri/baglantilar', 'Bağlantılar yüklenemedi');
}

export function baglantiEkle(body: BaglantiEkleIstek): Promise<Baglanti> {
  return istek<Baglanti>('/api/pazaryeri/baglantilar', 'Bağlantı eklenemedi', gonder('POST', body));
}

export function baglantiSil(id: string): Promise<void> {
  return istek<void>(`/api/pazaryeri/baglantilar/${id}`, 'Bağlantı silinemedi', gonder('DELETE'));
}

export function senkronEt(baglantiId: string): Promise<SenkronSonuc> {
  return istek<SenkronSonuc>(
    `/api/pazaryeri/${baglantiId}/senkron`,
    'Senkronizasyon başarısız',
    gonder('POST', {})
  );
}

export function siparisleriGetir(durum: string): Promise<Siparis[]> {
  const q = new URLSearchParams({ limit: '500' });
  if (durum) q.set('durum', durum);
  return istek<Siparis[]>(`/api/pazaryeri/siparisler?${q.toString()}`, 'Siparişler yüklenemedi');
}

export function faturala(siparisId: string): Promise<FaturalaSonuc> {
  return istek<FaturalaSonuc>(
    `/api/pazaryeri/siparis/${siparisId}/faturala`,
    'Fatura taslağı oluşturulamadı',
    gonder('POST')
  );
}

export function topluFaturala(siparisIds: string[]): Promise<TopluSonuc[]> {
  return istek<TopluSonuc[]>(
    '/api/pazaryeri/siparis/toplu-faturala',
    'Toplu faturalama başarısız',
    gonder('POST', { siparis_ids: siparisIds })
  );
}

export function eslemeleriGetir(): Promise<Esleme[]> {
  return istek<Esleme[]>('/api/pazaryeri/eslemeler', 'Eşlemeler yüklenemedi');
}

export function eslemeEkle(body: EslemeEkleIstek): Promise<Esleme> {
  return istek<Esleme>('/api/pazaryeri/eslemeler', 'Eşleme kaydedilemedi', gonder('POST', body));
}

export function eslemeSil(id: string): Promise<void> {
  return istek<void>(`/api/pazaryeri/eslemeler/${id}`, 'Eşleme silinemedi', gonder('DELETE'));
}

export function tutarGoster(deger: string | number | null | undefined): string {
  return paraMetin(deger, { birim: 'TL' });
}
