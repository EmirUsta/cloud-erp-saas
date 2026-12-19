import { apiCall, apiJson, getErrorMessage } from '@/lib/api';

export interface HesapDurum {
  iptal: boolean;
  iptal_tarihi: string | null;
  silinme_planlanan: string | null;
}

export const VERI_ZIP_YOL = '/api/disa-aktar/tam';

export function hesapDurumGetir(): Promise<HesapDurum> {
  return apiJson<HesapDurum>('/api/hesap/durum', { method: 'GET' });
}

export async function hesapIptalEt(parola: string, gerekce: string): Promise<HesapDurum> {
  const response = await apiCall('/api/hesap/iptal', {
    method: 'POST',
    body: JSON.stringify({ parola, gerekce: gerekce.trim() || null }),
  });
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Hesap iptal edilemedi'));
  }
  return response.json() as Promise<HesapDurum>;
}

export async function hesapIptalGeriAl(): Promise<HesapDurum> {
  const response = await apiCall('/api/hesap/iptal-geri-al', { method: 'POST' });
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'İptal geri alınamadı'));
  }
  return response.json() as Promise<HesapDurum>;
}

export function tarihMetni(iso: string | null): string {
  if (!iso) return '';
  return new Date(iso).toLocaleDateString('tr-TR', { day: '2-digit', month: 'long', year: 'numeric' });
}
