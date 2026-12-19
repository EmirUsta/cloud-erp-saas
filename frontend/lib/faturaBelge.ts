export interface FaturaGonderim {
  id: string;
  fatura_id: string;
  alici: string;
  konu: string;
  durum: 'kuyrukta' | 'gonderildi' | 'hata';
  hata: string | null;
  ek_adi: string;
  ek_boyutu: number;
  zaman: string;
}

export interface GonderimGirdi {
  alici_email: string;
  konu: string;
  mesaj: string;
}

export const GONDERIM_DURUM_ETIKET: Record<FaturaGonderim['durum'], string> = {
  kuyrukta: 'Kuyrukta',
  gonderildi: 'Gönderildi',
  hata: 'Hata',
};

export const EPOSTA_KUYRUK_METNI = 'Gönderim kuyruğa alındı';

const EPOSTA_DESENI = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function eEpostaGecerli(deger: string): boolean {
  const temiz = deger.trim();
  return temiz.length > 0 && temiz.length <= 255 && EPOSTA_DESENI.test(temiz);
}

export function varsayilanKonu(tip: string, no: string | null): string {
  const tipEtiket = tip === 'alis' ? 'Alış Faturası' : 'Satış Faturası';
  return no ? `${tipEtiket} ${no}` : tipEtiket;
}

export function varsayilanMesaj(): string {
  return 'Fatura belgesi ekte yer almaktadır.';
}

export function dosyaAdiCikar(contentDisposition: string | null, varsayilan: string): string {
  if (!contentDisposition) return varsayilan;
  const eslesme = /filename="([^"]+)"/.exec(contentDisposition);
  return eslesme ? eslesme[1] : varsayilan;
}

export function boyutMetin(bayt: number): string {
  if (bayt < 1024) return `${bayt} B`;
  return `${(bayt / 1024).toFixed(1).replace('.', ',')} KB`;
}

export function zamanMetin(iso: string): string {
  const tarih = new Date(iso);
  if (Number.isNaN(tarih.getTime())) return iso;
  return tarih.toLocaleString('tr-TR', { dateStyle: 'short', timeStyle: 'short' });
}
