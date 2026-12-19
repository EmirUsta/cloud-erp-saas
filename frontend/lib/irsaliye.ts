import { YETKI_YOK_MESAJI, isTenantView } from '@/lib/api';

export type IrsaliyeTip = 'satis' | 'alis';
export type IrsaliyeDurum = 'taslak' | 'onayli' | 'iptal' | 'faturalandi';

export interface IrsaliyeSatir {
  id: string;
  sira: number;
  urun_id: string;
  miktar: string;
  birim: string;
  birim_fiyat: string | null;
  aciklama: string | null;
}

export interface Irsaliye {
  id: string;
  tenant_id: string;
  tip: IrsaliyeTip;
  durum: IrsaliyeDurum;
  no: string | null;
  cari_id: string;
  depo_id: string;
  tarih: string;
  sevk_tarihi: string | null;
  teslim_alan: string | null;
  arac_plaka: string | null;
  sofor_adi: string | null;
  sofor_tckn: string | null;
  teslimat_adres: string | null;
  teslimat_il: string | null;
  teslimat_ilce: string | null;
  teslimat_posta_kodu: string | null;
  aciklama: string | null;
  fatura_id: string | null;
  created_at: string;
  satirlar: IrsaliyeSatir[];
}

export interface IrsaliyeSatirGirdi {
  urun_id: string;
  miktar: string;
  birim: string;
  birim_fiyat: string | null;
}

export interface IrsaliyeGirdi {
  tip: IrsaliyeTip;
  cari_id: string;
  no: string | null;
  tarih: string | null;
  sevk_tarihi: string | null;
  depo_id: string | null;
  teslim_alan: string | null;
  arac_plaka: string | null;
  sofor_adi: string | null;
  sofor_tckn: string | null;
  teslimat_adres: string | null;
  teslimat_il: string | null;
  teslimat_ilce: string | null;
  teslimat_posta_kodu: string | null;
  aciklama: string | null;
  satirlar: IrsaliyeSatirGirdi[];
}

export const ISTANBUL_SAAT_DILIMI = 'Europe/Istanbul';

export const TIP_ETIKET: Record<IrsaliyeTip, string> = {
  satis: 'Satış',
  alis: 'Alış',
};

export const DURUM_ETIKET: Record<IrsaliyeDurum, string> = {
  taslak: 'Taslak',
  onayli: 'Onaylı',
  iptal: 'İptal',
  faturalandi: 'Faturalandı',
};

export const DURUM_RENK: Record<IrsaliyeDurum, string> = {
  taslak: 'bg-gray-200 text-gray-900',
  onayli: 'bg-green-700 text-white',
  iptal: 'bg-red-700 text-white',
  faturalandi: 'bg-blue-700 text-white',
};

export function bugunIstanbul(): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: ISTANBUL_SAAT_DILIMI,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
}

export function tarihSaatMetin(iso: string): string {
  return new Intl.DateTimeFormat('tr-TR', {
    timeZone: ISTANBUL_SAAT_DILIMI,
    dateStyle: 'short',
    timeStyle: 'short',
  }).format(new Date(iso));
}

const ONDALIK = /^\d+(\.\d{1,4})?$/;

export function ondalikNormalize(deger: string): string {
  return deger.trim().replace(',', '.');
}

export function miktarGecerli(deger: string): boolean {
  const t = ondalikNormalize(deger);
  return ONDALIK.test(t) && Number(t) > 0;
}

export function birimFiyatGecerli(deger: string): boolean {
  const t = ondalikNormalize(deger);
  return t === '' || (ONDALIK.test(t) && Number(t) >= 0);
}

const SUNUCU_MESAJLARI: Record<string, string> = {
  'Only taslak can be modified': 'Yalnız taslak irsaliye değiştirilebilir',
  'Only taslak can be approved': 'Yalnız taslak irsaliye onaylanabilir',
  'Cari not found': 'Cari bulunamadı',
  'Urun not found': 'Ürün bulunamadı',
  'Irsaliye not found': 'İrsaliye bulunamadı',
};

const DOGRULAMA_MESAJLARI: Record<string, string> = {
  'Field required': 'Zorunlu alan eksik',
  'Input should be greater than 0': "Miktar 0'dan büyük olmalı",
  'Input should be greater than or equal to 0': "Fiyat 0'dan küçük olamaz",
  'Input should be a valid decimal': 'Geçerli bir sayı giriniz',
  'Input should be a valid UUID': 'Geçersiz kayıt kimliği',
  'Input should be a valid date': 'Geçerli bir tarih giriniz',
  'String should have at least 1 character': 'Alan boş bırakılamaz',
  'String should have at most 32 characters': 'Belge no en fazla 32 karakter olabilir',
  'String should have at most 255 characters': 'Metin en fazla 255 karakter olabilir',
  'List should have at least 1 item after validation, not 0': 'En az bir satır eklenmelidir',
};

function dogrulamaMetni(d: unknown): string {
  if (typeof d !== 'object' || d === null) return '';
  const msg = (d as { msg?: unknown }).msg;
  if (typeof msg !== 'string') return '';
  const temiz = msg.replace(/^Value error, /, '');
  return DOGRULAMA_MESAJLARI[temiz] ?? temiz;
}

export async function irsaliyeHataMesaji(response: Response, varsayilan: string): Promise<string> {
  if (response.status === 403) {
    return isTenantView() ? 'Müşavir erişimi salt okunurdur' : YETKI_YOK_MESAJI;
  }
  let detail: unknown = null;
  try {
    detail = ((await response.json()) as { detail?: unknown } | null)?.detail ?? null;
  } catch {
    detail = null;
  }
  if (typeof detail === 'string' && detail.trim() !== '') {
    return SUNUCU_MESAJLARI[detail] ?? detail;
  }
  if (Array.isArray(detail)) {
    const mesajlar = detail.map(dogrulamaMetni).filter((m) => m !== '');
    if (mesajlar.length > 0) return mesajlar.join('; ');
  }
  if (response.status === 404) return 'Kayıt bulunamadı';
  if (response.status === 409) return `${varsayilan}: kayıt bu durumda bu işleme uygun değil`;
  if (response.status === 422) return `${varsayilan}: girilen bilgiler geçersiz`;
  return `${varsayilan} (${response.status})`;
}
