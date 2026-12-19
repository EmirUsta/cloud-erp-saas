import { apiCall, getErrorMessage } from '@/lib/api';

export const DENETIM_SAYFA_BOYUTU = 50;

export interface DenetimSatir {
  id: string;
  zaman: string;
  zaman_metin: string;
  kullanici_id: string | null;
  musavir_id: string | null;
  kimlik_turu: 'kullanici' | 'musavir' | 'anonim';
  olay: string;
  ip: string;
  user_agent: string;
  yontem: string;
  yol: string;
  durum_kodu: number;
  sure_ms: number;
  istek_id: string;
}

export interface DenetimListe {
  items: DenetimSatir[];
  toplam: number;
  sayfa: number;
  boyut: number;
}

export interface DenetimFiltre {
  baslangic: string;
  bitis: string;
  yol: string;
  olay: string;
  yalnizca_hatalar: boolean;
}

export const BOS_FILTRE: DenetimFiltre = {
  baslangic: '',
  bitis: '',
  yol: '',
  olay: '',
  yalnizca_hatalar: false,
};

export const OLAY_ETIKETLERI: Record<string, string> = {
  yazma: 'Yazma işlemi',
  giris: 'Giriş',
  giris_2fa: 'Giriş (2FA)',
  '2fa': 'İki aşamalı doğrulama',
  parola_degisimi: 'Parola değişimi',
  parola_sifirlama: 'Parola sıfırlama talebi',
  oturum_kapatma: 'Tüm oturumları kapatma',
  kullanici_davet: 'Kullanıcı daveti',
  kullanici_guncelle: 'Kullanıcı güncelleme',
  musavir_davet: 'Müşavir daveti',
  musavir_erisim_iptal: 'Müşavir erişim iptali',
  firma_token: 'Müşavir firma erişimi',
  veri_disa_aktar: 'Tam veri dışa aktarma',
};

export const KIMLIK_ETIKETLERI: Record<DenetimSatir['kimlik_turu'], string> = {
  kullanici: 'Kullanıcı',
  musavir: 'Müşavir',
  anonim: 'Anonim',
};

export function filtreParametreleri(filtre: DenetimFiltre): URLSearchParams {
  const params = new URLSearchParams();
  if (filtre.baslangic) params.set('baslangic', filtre.baslangic);
  if (filtre.bitis) params.set('bitis', filtre.bitis);
  if (filtre.yol.trim()) params.set('yol', filtre.yol.trim());
  if (filtre.olay) params.set('olay', filtre.olay);
  if (filtre.yalnizca_hatalar) params.set('yalnizca_hatalar', 'true');
  return params;
}

export async function denetimListele(filtre: DenetimFiltre, sayfa: number): Promise<DenetimListe> {
  const params = filtreParametreleri(filtre);
  params.set('sayfa', String(sayfa));
  params.set('boyut', String(DENETIM_SAYFA_BOYUTU));
  const response = await apiCall(`/api/denetim?${params.toString()}`, { method: 'GET' });
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Denetim kayıtları yüklenemedi'));
  }
  return (await response.json()) as DenetimListe;
}

export async function denetimXlsxIndir(filtre: DenetimFiltre): Promise<void> {
  const params = filtreParametreleri(filtre);
  const query = params.toString();
  const response = await apiCall(`/api/denetim/xlsx${query ? `?${query}` : ''}`, { method: 'GET' });
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Dosya indirilemedi'));
  }
  const blob = await response.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'denetim-kaydi.xlsx';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => window.URL.revokeObjectURL(url), 0);
}
