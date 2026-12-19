import { apiJson } from '@/lib/api';
import { olcekliDecimal, paraMetin } from '@/lib/bicim';

export interface CariOzetSatir {
  cari_id: string;
  unvan: string;
  bakiye: string;
}

export interface CariOzetGrup {
  toplam: string;
  adet: number;
  en_buyuk: CariOzetSatir[];
}

export interface KasaHesapBakiye {
  hesap_id: string;
  ad: string;
  tip: 'kasa' | 'banka';
  para_birimi: string;
  bakiye: string;
}

export interface ParaBirimiToplam {
  para_birimi: string;
  toplam: string;
}

export interface DonemFatura {
  baslangic: string;
  bitis: string;
  satis_adet: number;
  satis_toplam_tl: string;
  alis_adet: number;
  alis_toplam_tl: string;
}

export interface CekTurOzet {
  tur: string;
  adet: number;
  toplam: string;
}

export interface NegatifStokSatir {
  urun_id: string;
  kod: string;
  ad: string;
  bakiye: string;
}

export interface HareketSatir {
  tarih: string;
  tur: string;
  cari_unvan: string;
  aciklama: string | null;
  tutar: string;
  para_birimi: string;
}

export interface PanelOzet {
  cari: { alacaklar: CariOzetGrup; borclar: CariOzetGrup };
  kasa: { hesaplar: KasaHesapBakiye[]; toplamlar: ParaBirimiToplam[] };
  faturalar: { bu_ay: DonemFatura; gecen_ay: DonemFatura };
  taslak_fatura_adet: number;
  cekler: { bitis: string; adet: number; toplam: string; turler: CekTurOzet[] };
  stok: { negatif_adet: number; negatifler: NegatifStokSatir[] };
  muhasebe: { aktif: boolean; bekleyen_fatura_adet: number };
  son_hareketler: HareketSatir[];
}

export function panelOzetGetir(): Promise<PanelOzet> {
  return apiJson<PanelOzet>('/api/panel/ozet');
}

const OLCEK = BigInt(10000);
const YUZDE_OLCEK = BigInt(10000);

export function ondalikOlcekle(s: string): bigint {
  const t = s.trim();
  const eksi = t.startsWith('-');
  const govde = eksi || t.startsWith('+') ? t.slice(1) : t;
  const [i = '', f = ''] = govde.split('.');
  const deger = BigInt(i || '0') * OLCEK + BigInt((f + '0000').slice(0, 4));
  return eksi ? -deger : deger;
}

function yuvarlaBol(pay: bigint, payda: bigint): bigint {
  const isaret = (pay < BigInt(0)) !== (payda < BigInt(0)) ? BigInt(-1) : BigInt(1);
  const mutlakPay = pay < BigInt(0) ? -pay : pay;
  const mutlakPayda = payda < BigInt(0) ? -payda : payda;
  return isaret * ((mutlakPay * BigInt(2) + mutlakPayda) / (mutlakPayda * BigInt(2)));
}

function ikiHaneli(olcek: bigint): string {
  return paraMetin(olcekliDecimal(olcek, 2));
}

export function paraGoster(s: string | null | undefined): string {
  if (s === null || s === undefined) return '-';
  return paraMetin(s.trim() === '' ? '0' : s);
}

export function yuzdeDegisim(bu: string, gecen: string): string | null {
  const gecenOlcek = ondalikOlcekle(gecen);
  if (gecenOlcek <= BigInt(0)) return null;
  const fark = ondalikOlcekle(bu) - gecenOlcek;
  const yuzde100 = yuvarlaBol(fark * YUZDE_OLCEK, gecenOlcek);
  return `${ikiHaneli(yuzde100)}%`;
}

const AY_ADLARI = [
  'Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran',
  'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık',
];

export function ayEtiketi(isoTarih: string): string {
  const ay = Number(isoTarih.slice(5, 7));
  return `${AY_ADLARI[ay - 1] ?? ''} ${isoTarih.slice(0, 4)}`;
}

export function trTarih(isoTarih: string): string {
  return `${isoTarih.slice(8, 10)}.${isoTarih.slice(5, 7)}.${isoTarih.slice(0, 4)}`;
}

const BUGUN_BICIMI = new Intl.DateTimeFormat('tr-TR', {
  timeZone: 'Europe/Istanbul',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
  weekday: 'long',
});

export function bugunUzun(): string {
  return BUGUN_BICIMI.format(new Date());
}

export function yuzdeEgilim(bu: string, gecen: string): { yon: 'yukari' | 'asagi' | 'yatay'; metin: string; iyi?: boolean } | null {
  const deger = yuzdeDegisim(bu, gecen);
  if (deger === null) return null;
  if (deger === '0,00%') return { yon: 'yatay', metin: deger };
  const artis = !deger.startsWith('-');
  return { yon: artis ? 'yukari' : 'asagi', metin: `${artis ? '+' : ''}${deger}`, iyi: artis };
}

const ZAMAN_BICIMI = new Intl.DateTimeFormat('tr-TR', {
  timeZone: 'Europe/Istanbul',
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
});

export function hareketZamani(isoZaman: string): string {
  const ms = Date.parse(isoZaman);
  if (Number.isNaN(ms)) return isoZaman;
  return ZAMAN_BICIMI.format(ms);
}

export const HAREKET_TUR_ETIKET: Record<string, string> = {
  fatura_satis: 'Satış faturası onayı',
  fatura_alis: 'Alış faturası onayı',
  tahsilat: 'Tahsilat',
  odeme: 'Ödeme',
  cek_giris: 'Çek girişi',
};
