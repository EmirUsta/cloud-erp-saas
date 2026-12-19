import { apiCall, getErrorMessage } from '@/lib/api';
import { dosyaAdiCikar } from '@/lib/faturaBelge';
import { FIRMA_BILGILERI_YOLU, firmaProfiliEksikMi } from '@/lib/firmaProfili';

export const FIRMA_PROFILI_UYARISI = 'PDF oluşturmak için önce firma bilgilerinizi girin.';

export const WHATSAPP_EK_METNI = 'PDF dosyasını ayrıca iletiyorum.';

export class BelgePdfHatasi extends Error {
  readonly firmaProfiliEksik: boolean;

  constructor(mesaj: string, firmaProfiliEksik: boolean) {
    super(mesaj);
    this.name = 'BelgePdfHatasi';
    this.firmaProfiliEksik = firmaProfiliEksik;
  }
}

export type PaylasSonucu = 'paylasildi' | 'iptal' | 'desteklenmiyor';

export function firmaBilgileriBaglantisi(donusYolu: string): string {
  return `${FIRMA_BILGILERI_YOLU}?donus=${donusYolu}`;
}

export async function belgePdfAl(url: string, varsayilanAd: string): Promise<File> {
  let response: Response;
  try {
    response = await apiCall(url);
  } catch {
    throw new BelgePdfHatasi('Sunucuya ulaşılamadı', false);
  }
  if (!response.ok) {
    const firmaProfiliEksik = firmaProfiliEksikMi(response);
    const mesaj = firmaProfiliEksik ? FIRMA_PROFILI_UYARISI : await getErrorMessage(response, 'PDF oluşturulamadı');
    throw new BelgePdfHatasi(mesaj, firmaProfiliEksik);
  }
  const blob = await response.blob();
  const ad = dosyaAdiCikar(response.headers.get('Content-Disposition'), varsayilanAd);
  return new File([blob], ad, { type: 'application/pdf' });
}

export function dosyaIndir(blob: Blob, ad: string): void {
  const url = URL.createObjectURL(blob);
  const baglanti = document.createElement('a');
  baglanti.href = url;
  baglanti.download = ad;
  document.body.appendChild(baglanti);
  baglanti.click();
  baglanti.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10000);
}

export async function belgeyiPaylas(girdi: {
  dosya: File;
  baslik: string;
  metin: string;
}): Promise<PaylasSonucu> {
  const { dosya, baslik, metin } = girdi;
  const paylasilabilir =
    typeof navigator !== 'undefined' &&
    typeof navigator.share === 'function' &&
    typeof navigator.canShare === 'function' &&
    navigator.canShare({ files: [dosya] });
  if (!paylasilabilir) return 'desteklenmiyor';
  try {
    await navigator.share({ files: [dosya], title: baslik, text: metin });
    return 'paylasildi';
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') return 'iptal';
    return 'desteklenmiyor';
  }
}

function trCepNumarasi(ham: string | null): string | null {
  if (!ham) return null;
  let rakamlar = ham.replace(/\D/g, '');
  if (rakamlar.startsWith('00')) rakamlar = rakamlar.slice(2);
  if (rakamlar.length === 11 && rakamlar.startsWith('0')) rakamlar = rakamlar.slice(1);
  if (rakamlar.length === 10 && rakamlar.startsWith('5')) rakamlar = `90${rakamlar}`;
  return rakamlar.length === 12 && rakamlar.startsWith('90') ? rakamlar : null;
}

export function whatsappBaglantisi(telefon: string | null, metin: string): string {
  const numara = trCepNumarasi(telefon);
  const taban = numara ? `https://wa.me/${numara}` : 'https://wa.me/';
  return `${taban}?text=${encodeURIComponent(metin)}`;
}
