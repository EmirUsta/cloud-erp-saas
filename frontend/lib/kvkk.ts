import { apiCall, apiJson, getErrorMessage } from '@/lib/api';

export interface KisiCari {
  id: string;
  unvan: string;
  tip: string;
  vergi_no: string | null;
  telefon: string | null;
  email: string | null;
  adres: string | null;
  il: string | null;
  ilce: string | null;
  posta_kodu: string | null;
  vergi_dairesi: string | null;
  created_at: string;
}

export interface KisiFatura {
  id: string;
  no: string | null;
  tip: string;
  durum: string;
  tarih: string;
  cari_id: string;
  para_birimi: string;
  genel_toplam: string;
}

export interface KisiIrsaliye {
  id: string;
  no: string | null;
  tip: string;
  durum: string;
  tarih: string;
  cari_id: string;
  teslimat_adres: string | null;
  teslimat_il: string | null;
  teslimat_ilce: string | null;
}

export interface KisiPazaryeri {
  id: string;
  pazaryeri: string;
  siparis_no: string;
  siparis_tarihi: string;
  durum: string;
  cari_id: string | null;
  musteri_ad: string;
  musteri_tckn_vkn: string | null;
  musteri_adres: string | null;
  toplam_kdv_dahil: string;
  ham: Record<string, unknown>;
}

export interface KisiOzet {
  cari: number;
  fatura: number;
  irsaliye: number;
  pazaryeri_siparisi: number;
}

export interface KisiSorguSonuc {
  sorgu_turu: 'tckn' | 'email';
  sorgu_degeri_maske: string;
  uretilme: string;
  ozet: KisiOzet;
  cariler: KisiCari[];
  faturalar: KisiFatura[];
  irsaliyeler: KisiIrsaliye[];
  pazaryeri_siparisleri: KisiPazaryeri[];
}

export interface KorunanAlan {
  alan: string;
  neden: string;
}

export interface AnonimlestirSonuc {
  cari_id: string;
  etiket: string;
  degisen_alanlar: string[];
  korunan_alanlar: KorunanAlan[];
  etkilenen_siparis_sayisi: number;
  uyari: string;
}

export interface KvkkIslem {
  id: string;
  created_at: string;
  kullanici_id: string;
  islem: string;
  cari_id: string;
  etiket: string;
  degisen_alanlar: string[];
  korunan_alanlar: KorunanAlan[];
  siparis_idleri: string[];
}

export interface AydinlatmaMetni {
  metin: string;
  varsayilan: boolean;
  guncelleme_zamani: string | null;
}

export interface EnvanterSatir {
  kategori: string;
  veri: string[];
  modul: string;
  anonimlestirme: string;
}

export type SorguTuru = 'tckn' | 'email';

export const AYDINLATMA_MIN_UZUNLUK = 10;

export type SorguGovdesi = { tckn: string } | { email: string };

export function sorguGovdesi(tur: SorguTuru, deger: string): SorguGovdesi {
  const temiz = deger.trim();
  return tur === 'tckn' ? { tckn: temiz } : { email: temiz };
}

export async function kisiSorgula(tur: SorguTuru, deger: string): Promise<KisiSorguSonuc> {
  const response = await apiCall('/api/kvkk/kisi/sorgu', {
    method: 'POST',
    body: JSON.stringify(sorguGovdesi(tur, deger)),
  });
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Sorgu yapılamadı'));
  }
  return (await response.json()) as KisiSorguSonuc;
}

export async function kisiIndir(
  tur: SorguTuru,
  deger: string,
  bicim: 'json' | 'xlsx',
): Promise<void> {
  const response = await apiCall('/api/kvkk/kisi/indir', {
    method: 'POST',
    body: JSON.stringify({ ...sorguGovdesi(tur, deger), bicim }),
  });
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Dosya indirilemedi'));
  }
  const blob = await response.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `kvkk-sorgu-${Date.now().toString(36)}.${bicim}`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => window.URL.revokeObjectURL(url), 0);
}

export async function cariAnonimlestir(cariId: string, parola: string): Promise<AnonimlestirSonuc> {
  const response = await apiCall(`/api/kvkk/cari/${cariId}/anonimlestir`, {
    method: 'POST',
    body: JSON.stringify({ parola }),
  });
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Anonimleştirme yapılamadı'));
  }
  return (await response.json()) as AnonimlestirSonuc;
}

export function islemleriGetir(): Promise<KvkkIslem[]> {
  return apiJson<KvkkIslem[]>('/api/kvkk/islemler');
}

export function aydinlatmaGetir(): Promise<AydinlatmaMetni> {
  return apiJson<AydinlatmaMetni>('/api/kvkk/aydinlatma');
}

export async function aydinlatmaKaydet(metin: string): Promise<AydinlatmaMetni> {
  const response = await apiCall('/api/kvkk/aydinlatma', {
    method: 'PUT',
    body: JSON.stringify({ metin }),
  });
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Aydınlatma metni kaydedilemedi'));
  }
  return (await response.json()) as AydinlatmaMetni;
}

export function envanterGetir(): Promise<EnvanterSatir[]> {
  return apiJson<EnvanterSatir[]>('/api/kvkk/envanter');
}

export const ALAN_ETIKETLERI: Record<string, string> = {
  'cari.unvan': 'Cari ünvanı',
  'cari.vergi_no': 'TCKN / vergi no',
  'cari.telefon': 'Telefon',
  'cari.email': 'E-posta',
  'cari.adres': 'Adres',
  'cari.il': 'İl',
  'cari.ilce': 'İlçe',
  'cari.posta_kodu': 'Posta kodu',
  'cari.vergi_dairesi': 'Vergi dairesi',
  'pazaryeri_siparisi.musteri_ad': 'Pazaryeri müşteri adı',
  'pazaryeri_siparisi.musteri_tckn_vkn': 'Pazaryeri TCKN / VKN',
  'pazaryeri_siparisi.musteri_adres': 'Pazaryeri adres',
};

export function alanEtiketi(alan: string): string {
  if (ALAN_ETIKETLERI[alan]) return ALAN_ETIKETLERI[alan];
  if (alan.startsWith('pazaryeri_siparisi.ham.')) {
    return `Pazaryeri ham veri: ${alan.slice('pazaryeri_siparisi.ham.'.length)}`;
  }
  return alan;
}
