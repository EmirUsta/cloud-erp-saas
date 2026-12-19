import { apiCall, getErrorMessage } from '@/lib/api';

export interface EfaturaGonderim {
  id: string;
  fatura_id: string;
  ettn: string;
  durum: string;
  saglayici: string;
  saglayici_ref: string | null;
  mesaj: string | null;
  saklama_bitis: string;
  created_at: string;
}

export const EFATURA_DURUM_ETIKET: Record<string, string> = {
  kuyrukta: 'Kuyrukta',
  gonderiliyor: 'Gönderiliyor',
  gonderildi: 'Gönderildi',
  kabul: 'Kabul Edildi',
  hata: 'Hata',
};

export const EFATURA_KUYRUK_METNI = 'e-Fatura gönderimi kuyruğa alındı';

export function efaturaDurumEtiket(durum: string): string {
  return EFATURA_DURUM_ETIKET[durum] ?? durum;
}

export function efaturaSonucMetni(kayit: EfaturaGonderim): string {
  switch (kayit.durum) {
    case 'kuyrukta':
      return EFATURA_KUYRUK_METNI;
    case 'gonderiliyor':
      return 'e-Fatura gönderiliyor';
    case 'gonderildi':
      return `e-Fatura gönderildi. Durum: ${efaturaDurumEtiket(kayit.durum)}`;
    case 'kabul':
      return 'e-Fatura alıcı tarafından kabul edildi';
    case 'reddedildi':
      return kayit.mesaj ? `e-Fatura reddedildi: ${kayit.mesaj}` : 'e-Fatura reddedildi';
    case 'hata':
      return kayit.mesaj ? `e-Fatura gönderilemedi: ${kayit.mesaj}` : 'e-Fatura gönderilemedi';
    default:
      return `e-Fatura gönderildi. Durum: ${efaturaDurumEtiket(kayit.durum)}`;
  }
}

export function sonEfaturaGonderimi(liste: EfaturaGonderim[]): EfaturaGonderim | null {
  return liste.length > 0 ? liste[liste.length - 1] : null;
}

export async function efaturaGonderimleri(faturaId: string): Promise<EfaturaGonderim[]> {
  const response = await apiCall(`/api/efatura/fatura/${faturaId}/gonderimler`);
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'e-Fatura gönderimleri yüklenemedi'));
  }
  return (await response.json()) as EfaturaGonderim[];
}

export async function efaturaGonder(faturaId: string): Promise<EfaturaGonderim> {
  const response = await apiCall(`/api/efatura/fatura/${faturaId}/gonder`, { method: 'POST' });
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'e-Fatura gönderilemedi'));
  }
  return (await response.json()) as EfaturaGonderim;
}
