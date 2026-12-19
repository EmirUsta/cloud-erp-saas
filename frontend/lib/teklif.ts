import type { BadgeDurum } from '@/components/ui/Badge';
import { apiCall, getErrorMessage } from '@/lib/api';
import { paraMetin } from '@/lib/bicim';
import type { TarafBilgi } from '@/lib/fatura';

export type TeklifDurum = 'taslak' | 'gonderildi' | 'kabul' | 'ret' | 'faturalandi' | 'iptal';
export type KdvOrani = 0 | 1 | 10 | 20;
export type TeklifEylemi = 'gonder' | 'kabul' | 'ret' | 'faturala';

export const KDV_ORANLARI: KdvOrani[] = [0, 1, 10, 20];
export const GECERLILIK_GUN = 15;
export const LISTE_SAYFA_BOYUTU = 50;
export const VARSAYILAN_BIRIM = 'adet';

export const DURUM_ETIKET: Record<TeklifDurum, string> = {
  taslak: 'Taslak',
  gonderildi: 'Gönderildi',
  kabul: 'Kabul edildi',
  ret: 'Reddedildi',
  faturalandi: 'Faturalandı',
  iptal: 'İptal',
};

export const DURUM_ROZET: Record<TeklifDurum, BadgeDurum> = {
  taslak: 'taslak',
  gonderildi: 'beklemede',
  kabul: 'onayli',
  ret: 'iptal',
  faturalandi: 'onayli',
  iptal: 'iptal',
};

export const LISTE_DURUMLARI: TeklifDurum[] = ['taslak', 'gonderildi', 'kabul', 'ret', 'faturalandi', 'iptal'];

export const EYLEM_BASARI: Record<TeklifEylemi, string> = {
  gonder: 'Teklif gönderildi',
  kabul: 'Teklif kabul edildi',
  ret: 'Teklif reddedildi',
  faturala: 'Fatura taslağı oluşturuldu',
};

export const EYLEM_HATA: Record<TeklifEylemi, string> = {
  gonder: 'Teklif gönderilemedi',
  kabul: 'Teklif kabul edilemedi',
  ret: 'Teklif reddedilemedi',
  faturala: 'Fatura taslağı oluşturulamadı',
};

export interface TeklifSatir {
  id: string;
  sira: number;
  urun_id: string | null;
  aciklama: string | null;
  miktar: string;
  birim: string;
  birim_fiyat: string;
  iskonto_orani: string | null;
  kdv_orani: number;
  brut_tutar: string;
  iskonto_tutar: string;
  matrah: string;
  kdv_tutar: string;
  toplam: string;
}

export interface Teklif {
  id: string;
  no: string;
  cari_id: string;
  tarih: string;
  gecerlilik_tarihi: string | null;
  durum: TeklifDurum;
  para_birimi: string;
  notlar: string | null;
  ara_toplam: string;
  iskonto_toplam: string;
  kdv_toplam: string;
  genel_toplam: string;
  fatura_id: string | null;
  created_at: string;
  updated_at: string;
  alici_bilgi: TarafBilgi | null;
  satici_bilgi: TarafBilgi | null;
  satirlar: TeklifSatir[];
}

export interface StokUrunOzeti {
  id: string;
  kod: string;
  ad: string;
  birim: string;
  kdv_orani: number;
  satis_fiyati: string;
}

export interface SatirTaslak {
  anahtar: string;
  urunId: string | null;
  aciklama: string;
  miktar: string;
  birim: string;
  birimFiyat: string;
  iskonto: string;
  kdvOrani: KdvOrani;
}

export type SatirGirdisi = Pick<SatirTaslak, 'miktar' | 'birimFiyat' | 'iskonto' | 'kdvOrani'>;

export interface SatirHatasi {
  aciklama?: string;
  birim?: string;
  miktar?: string;
  birimFiyat?: string;
  iskonto?: string;
}

export interface TeklifFormVerisi {
  cariId: string;
  tarih: string;
  gecerlilik: string;
  notlar: string;
  satirlar: SatirTaslak[];
}

export async function teklifHataMesaji(response: Response, varsayilan: string): Promise<string> {
  if (response.status === 404) return 'Teklif bulunamadı';
  return getErrorMessage(response, varsayilan);
}

export async function teklifIstegi<T>(endpoint: string, varsayilan: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await apiCall(endpoint, init);
  } catch {
    throw new Error('Sunucuya ulaşılamadı');
  }
  if (!response.ok) {
    throw new Error(await teklifHataMesaji(response, varsayilan));
  }
  return (await response.json()) as T;
}

function dosyaAdi(disposition: string | null): string | null {
  const eslesme = /filename="?([^";]+)"?/.exec(disposition ?? '');
  return eslesme ? eslesme[1] : null;
}

export async function teklifPdfIndir(id: string): Promise<void> {
  let response: Response;
  try {
    response = await apiCall(`/api/teklif/${id}/pdf`);
  } catch {
    throw new Error('Sunucuya ulaşılamadı');
  }
  if (!response.ok) {
    throw new Error(await teklifHataMesaji(response, 'PDF oluşturulamadı'));
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const baglanti = document.createElement('a');
  baglanti.href = url;
  baglanti.download = dosyaAdi(response.headers.get('Content-Disposition')) ?? `teklif-${id}.pdf`;
  document.body.appendChild(baglanti);
  baglanti.click();
  baglanti.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const OLCEK = BigInt(100000000);

function pow10(n: number): bigint {
  return BigInt(`1${'0'.repeat(n)}`);
}

export function ondalikOlcekli(metin: string): bigint | null {
  const temiz = metin.trim().replace(',', '.');
  const eslesme = /^(\d+)(?:\.(\d{1,4}))?$/.exec(temiz);
  if (!eslesme) return null;
  return BigInt(eslesme[1]) * OLCEK + BigInt((eslesme[2] ?? '').padEnd(8, '0'));
}

function yuvarla(a: bigint, b: bigint): bigint {
  return (a * BigInt(2) + b) / (b * BigInt(2));
}

export function dortHaneMetin(metin: string): string {
  const [tam = '0', kesir = ''] = metin.trim().replace(',', '.').split('.');
  return `${tam || '0'}.${kesir.padEnd(4, '0').slice(0, 4)}`;
}

export interface SatirKurus {
  brut: bigint;
  iskonto: bigint;
  matrah: bigint;
  kdv: bigint;
  toplam: bigint;
}

export function satirKurus(s: SatirGirdisi): SatirKurus | null {
  const miktar = ondalikOlcekli(s.miktar);
  const fiyat = ondalikOlcekli(s.birimFiyat);
  const iskontoOlcekli = s.iskonto.trim() === '' ? BigInt(0) : ondalikOlcekli(s.iskonto);
  if (miktar === null || miktar === BigInt(0) || fiyat === null || iskontoOlcekli === null) return null;
  if (iskontoOlcekli > BigInt(100) * OLCEK) return null;

  const brut = yuvarla(miktar * fiyat, pow10(14));
  const iskonto = yuvarla(brut * iskontoOlcekli, pow10(10));
  const matrah = brut - iskonto;
  const kdv = yuvarla(matrah * BigInt(s.kdvOrani), BigInt(100));
  return { brut, iskonto, matrah, kdv, toplam: matrah + kdv };
}

export interface TeklifToplamKurus {
  ara: bigint;
  iskonto: bigint;
  kdv: bigint;
  genel: bigint;
}

export function teklifToplamKurus(satirlar: SatirGirdisi[]): TeklifToplamKurus {
  const toplam: TeklifToplamKurus = { ara: BigInt(0), iskonto: BigInt(0), kdv: BigInt(0), genel: BigInt(0) };
  for (const satir of satirlar) {
    const kurus = satirKurus(satir);
    if (!kurus) continue;
    toplam.ara += kurus.brut;
    toplam.iskonto += kurus.iskonto;
    toplam.kdv += kurus.kdv;
    toplam.genel += kurus.toplam;
  }
  return toplam;
}

export function kurusMetin(kurus: bigint): string {
  const negatif = kurus < BigInt(0);
  const yazi = (negatif ? -kurus : kurus).toString().padStart(3, '0');
  return paraMetin(`${negatif ? '-' : ''}${yazi.slice(0, -2)}.${yazi.slice(-2)}`);
}

export function miktarMetin(deger: string): string {
  const [tam, ondalik = ''] = deger.split('.');
  const kesir = ondalik.replace(/0+$/, '');
  const tamBicim = tam.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  return kesir ? `${tamBicim},${kesir}` : tamBicim;
}

const istanbulGunu = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Europe/Istanbul',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

export function istanbulIso(an: Date): string {
  return istanbulGunu.format(an);
}

export function gunEkle(iso: string, gun: number): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(iso)) return '';
  const [yil, ay, gunDegeri] = iso.split('-').map(Number);
  return new Date(Date.UTC(yil, ay - 1, gunDegeri + gun)).toISOString().slice(0, 10);
}

export function gecerliliGecmisMi(gecerlilik: string | null, bugun: string): boolean {
  return Boolean(gecerlilik && bugun && gecerlilik < bugun);
}

let satirSayaci = 0;

export function bosSatir(): SatirTaslak {
  satirSayaci += 1;
  return {
    anahtar: `satir-${satirSayaci}`,
    urunId: null,
    aciklama: '',
    miktar: '1',
    birim: VARSAYILAN_BIRIM,
    birimFiyat: '',
    iskonto: '',
    kdvOrani: 20,
  };
}

export function teklifSatiriTaslagi(satir: TeklifSatir): SatirTaslak {
  satirSayaci += 1;
  const kdv = KDV_ORANLARI.find((oran) => oran === satir.kdv_orani) ?? 20;
  return {
    anahtar: `satir-${satirSayaci}`,
    urunId: satir.urun_id,
    aciklama: satir.aciklama ?? '',
    miktar: satir.miktar.includes('.') ? satir.miktar.replace(/0+$/, '').replace(/\.$/, '') : satir.miktar,
    birim: satir.birim,
    birimFiyat: satir.birim_fiyat,
    iskonto: satir.iskonto_orani ?? '',
    kdvOrani: kdv,
  };
}

export function satirHatalari(s: SatirTaslak): SatirHatasi {
  const hata: SatirHatasi = {};
  if (s.aciklama.trim() === '') hata.aciklama = 'Açıklama girin';
  if (s.birim.trim() === '') hata.birim = 'Birim girin';
  const miktar = ondalikOlcekli(s.miktar);
  if (s.miktar.trim() === '') hata.miktar = 'Miktar girin';
  else if (miktar === null || miktar === BigInt(0)) hata.miktar = 'Miktar sıfırdan büyük ve en fazla 4 ondalıklı olmalı';
  if (s.birimFiyat.trim() === '') hata.birimFiyat = 'Birim fiyat girin';
  else if (ondalikOlcekli(s.birimFiyat) === null) hata.birimFiyat = 'Geçerli bir tutar girin';
  if (s.iskonto.trim() !== '') {
    const iskonto = ondalikOlcekli(s.iskonto);
    if (iskonto === null || iskonto > BigInt(100) * OLCEK) hata.iskonto = 'İskonto 0 ile 100 arasında olmalı';
  }
  return hata;
}

export function satirHatasiVarMi(hata: SatirHatasi): boolean {
  return Object.values(hata).some(Boolean);
}

export function teklifGovdesi(v: TeklifFormVerisi) {
  const notlar = v.notlar.trim();
  return {
    cari_id: v.cariId,
    tarih: v.tarih,
    gecerlilik_tarihi: v.gecerlilik,
    notlar: notlar === '' ? null : notlar,
    satirlar: v.satirlar.map((s) => ({
      urun_id: s.urunId,
      aciklama: s.aciklama.trim(),
      miktar: s.miktar.trim().replace(',', '.'),
      birim: s.birim.trim(),
      birim_fiyat: s.birimFiyat.trim(),
      iskonto_orani: s.iskonto.trim() === '' ? null : s.iskonto.trim().replace(',', '.'),
      kdv_orani: s.kdvOrani,
    })),
  };
}
