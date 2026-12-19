import { binlikGrupla, olcekliDecimal, paraMetin, tarihMetin } from '@/lib/bicim';

export interface DovizKuru {
  id: string;
  tarih: string;
  para_birimi: string;
  birim: number;
  doviz_alis: string | null;
  doviz_satis: string | null;
  efektif_alis: string | null;
  efektif_satis: string | null;
  kaynak: string;
}

export interface KurListesi {
  istenen_tarih: string;
  gercek_tarih: string;
  kurlar: DovizKuru[];
}

export interface TcmbGuncelleme {
  istenen_tarih: string;
  bulten_tarihi: string;
  kur_sayisi: number;
}

export interface FirmaKuru {
  id: string;
  tarih: string;
  para_birimi: string;
  kur: string;
  aciklama: string | null;
}

export const PARA_BIRIMLERI = ['USD', 'EUR', 'GBP', 'CHF', 'JPY'] as const;

export const DIGER = '__diger';

export function bugunIso(): string {
  const n = new Date();
  const ay = String(n.getMonth() + 1).padStart(2, '0');
  const gun = String(n.getDate()).padStart(2, '0');
  return `${n.getFullYear()}-${ay}-${gun}`;
}

export function gecerliTarih(deger: string | null): string | null {
  if (!deger) return null;
  const eslesme = /^(\d{4})-(\d{2})-(\d{2})$/.exec(deger);
  if (!eslesme) return null;
  const yil = Number(eslesme[1]);
  const ay = Number(eslesme[2]);
  const gun = Number(eslesme[3]);
  const t = new Date(Date.UTC(yil, ay - 1, gun));
  if (t.getUTCFullYear() !== yil || t.getUTCMonth() !== ay - 1 || t.getUTCDate() !== gun) {
    return null;
  }
  return deger;
}

export function tarihGoster(iso: string): string {
  return tarihMetin(iso);
}

export function sayiGoster(deger: string | null | undefined): string {
  if (deger === null || deger === undefined || deger === '') return '—';
  const eslesme = /^(-?)(\d+)(?:\.(\d+))?$/.exec(deger.trim());
  if (!eslesme) return deger;
  const isaret = eslesme[1];
  const tam = binlikGrupla(eslesme[2]);
  const ondalik = (eslesme[3] ?? '').padEnd(6, '0');
  return `${isaret}${tam},${ondalik}`;
}

export function paraBirimiGoster(paraBirimi: string, birim: number): string {
  return birim === 1 ? paraBirimi : `${birim} ${paraBirimi}`;
}

export function kurGirdiGecerli(deger: string): boolean {
  const temiz = deger.trim();
  return /^\d{1,13}(?:[.,]\d{1,6})?$/.test(temiz) && /[1-9]/.test(temiz);
}

export function kurGirdiNormalize(deger: string): string {
  return deger.trim().replace(',', '.');
}

export interface KurYaniti {
  para_birimi: string;
  tur: string;
  kur: string;
  kaynak: 'firma' | 'tcmb' | 'sabit';
  istenen_tarih: string;
  gercek_tarih: string;
}

export interface DovizBakiyeSatir {
  para_birimi: string;
  doviz_bakiye: string;
  kayitli_tl: string;
  kur: string | null;
  kur_kaynak: string | null;
  kur_tarihi: string | null;
  guncel_tl: string | null;
  kur_farki: string | null;
}

export interface DovizBakiye {
  cari_id: string;
  tarih: string;
  tl_bakiye: string;
  toplam_kur_farki: string;
  eksik_kurlar: string[];
  bakiyeler: DovizBakiyeSatir[];
}

export function tlOnizleme(tutar: string, kur: string): string | null {
  if (!kurGirdiGecerli(kur)) return null;
  const t = kurGirdiNormalize(tutar);
  if (!/^\d+(?:\.\d+)?$/.test(t)) return null;
  const k = kurGirdiNormalize(kur);
  const [tamT, ondT = ''] = t.split('.');
  const [tamK, ondK = ''] = k.split('.');
  const carpim = BigInt(`${tamT}${ondT}`) * BigInt(`${tamK}${ondK}`);
  if (carpim === BigInt(0)) return null;
  return paraMetin(olcekliDecimal(carpim, ondT.length + ondK.length));
}
