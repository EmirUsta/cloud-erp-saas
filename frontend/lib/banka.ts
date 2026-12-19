import { apiCall } from '@/lib/api';
import { hataMesaji } from '@/lib/fatura';

export interface BankaHesap {
  id: string;
  ad: string;
  tip: 'kasa' | 'banka';
  para_birimi: string;
}

export interface Ekstre {
  id: string;
  hesap_id: string;
  dosya_adi: string;
  dosya_hash: string;
  satir_sayisi: number;
  created_at: string;
}

export interface EkstreSatir {
  id: string;
  icerik_id: string;
  hesap_id: string;
  tarih: string;
  aciklama: string;
  tutar: string;
  bakiye: string | null;
  referans: string | null;
  durum: 'bekliyor' | 'eslesti' | 'yok_sayildi';
  onerilen_cari_id: string | null;
  onerilen_fatura_id: string | null;
  guven: string;
  kasa_hareket_id: string | null;
}

export interface EkstreSonuc {
  icerik: Ekstre;
  toplam_satir: number;
  eklenen: number;
  mukerrer_atlanan: number;
  onerili: number;
}

export interface TopluSonucSatir {
  satir_id: string;
  basarili: boolean;
  hata: string | null;
  kasa_hareket_id: string | null;
}

export interface TopluSonuc {
  esik: string;
  onaylanan: number;
  basarisiz: number;
  sonuclar: TopluSonucSatir[];
}

export const SATIR_DURUM_ETIKET: Record<string, string> = {
  bekliyor: 'Bekliyor',
  eslesti: 'Eşleşti',
  yok_sayildi: 'Yok sayıldı',
};

export function guvenSeviye(guven: string): { etiket: string; renk: string } {
  const g = parseFloat(guven);
  if (g >= 90) return { etiket: 'Yüksek', renk: 'bg-green-100 text-green-900' };
  if (g >= 60) return { etiket: 'Orta', renk: 'bg-yellow-100 text-yellow-900' };
  return { etiket: 'Düşük', renk: 'bg-red-100 text-red-900' };
}

export async function ekstreYukle(hesapId: string, dosya: File): Promise<EkstreSonuc> {
  const form = new FormData();
  form.append('dosya', dosya);
  const res = await apiCall(`/api/banka/ekstre/${hesapId}`, {
    method: 'POST',
    body: form,
  });
  if (res.status === 409) {
    throw new Error('Bu dosya daha önce yüklendi. Aynı ekstre tekrar yüklenemez.');
  }
  if (res.status === 413) {
    throw new Error('Dosya çok büyük (en fazla 5 MB).');
  }
  if (res.status === 422) {
    throw new Error(`Dosya okunamadı: ${await hataMesaji(res, 'Geçersiz ekstre dosyası')}`);
  }
  if (!res.ok) {
    throw new Error(await hataMesaji(res, 'Ekstre yüklenemedi'));
  }
  return res.json() as Promise<EkstreSonuc>;
}
