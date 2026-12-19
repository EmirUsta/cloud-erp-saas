import { apiCall, getErrorMessage } from '@/lib/api';
import { paraMetin, zamanTarihMetin } from '@/lib/bicim';
import type { Depo } from '@/lib/stok';

export const SATIS_YASAL_NOT = 'Mali fiş yazarkasadan kesilir. Bu ekran stok ve kasa takibi içindir.';

export type OdemeTipi = 'nakit' | 'kart' | 'karma';

export interface PerakendeUrun {
  id: string;
  kod: string;
  ad: string;
  birim: string;
  kdv_orani: number;
  satis_fiyati: string;
  aktif: boolean;
  tip: string;
  barkod: string | null;
}

export interface SepetSatiri {
  urun: PerakendeUrun;
  miktarMili: number;
}

export const BIRIM_MILI = 1000;

const OLCU_BIRIMLERI = new Map<string, string>([
  ['kg', 'kg'],
  ['kilo', 'kg'],
  ['kilogram', 'kg'],
  ['g', 'g'],
  ['gr', 'g'],
  ['gram', 'g'],
  ['mg', 'mg'],
  ['miligram', 'mg'],
  ['lt', 'lt'],
  ['l', 'lt'],
  ['litre', 'lt'],
  ['ml', 'ml'],
  ['mililitre', 'ml'],
  ['m', 'm'],
  ['mt', 'm'],
  ['metre', 'm'],
  ['cm', 'cm'],
  ['santimetre', 'cm'],
]);
const MAKS_MILI = 1_000_000_000;

export function birimNormalize(birim: string): string {
  return birim
    .replace(/[İIı]/g, 'i')
    .toLocaleLowerCase('tr-TR')
    .replace(/[.\s]/g, '');
}

export function olcuBirimi(birim: string): boolean {
  return OLCU_BIRIMLERI.has(birimNormalize(birim));
}

export function miktarBasamak(birim: string): number {
  return olcuBirimi(birim) ? 3 : 0;
}

export function miktarAdimi(birim: string): number {
  return olcuBirimi(birim) ? 100 : BIRIM_MILI;
}

export function miktarEnAz(birim: string): number {
  return olcuBirimi(birim) ? 1 : BIRIM_MILI;
}

export function miktarGirdiGecerli(metin: string, birim: string): boolean {
  const basamak = miktarBasamak(birim);
  const kesir = basamak === 0 ? '' : `(?:[.,]\\d{0,${basamak}})?`;
  return new RegExp(`^\\d*${kesir}$`).test(metin.trim());
}

export function miktarAyristir(metin: string, birim: string): number | null {
  const basamak = miktarBasamak(birim);
  const kesir = basamak === 0 ? '' : `(?:[.,](\\d{1,${basamak}}))?`;
  const eslesme = new RegExp(`^(\\d+)${kesir}$`).exec(metin.trim());
  if (!eslesme) return null;
  const mili = Number(eslesme[1]) * BIRIM_MILI + Number((eslesme[2] ?? '').padEnd(3, '0'));
  return mili > 0 && mili <= MAKS_MILI ? mili : null;
}

export function miktarYazi(mili: number, birim: string): string {
  const tam = Math.floor(mili / BIRIM_MILI);
  const basamak = miktarBasamak(birim);
  if (basamak === 0) return String(tam);
  const kesir = String(mili % BIRIM_MILI).padStart(3, '0').replace(/0+$/, '');
  return kesir ? `${tam},${kesir}` : String(tam);
}

export function miktarGonderim(mili: number): string {
  const tam = Math.floor(mili / BIRIM_MILI);
  const kesir = String(mili % BIRIM_MILI).padStart(3, '0').replace(/0+$/, '');
  return kesir ? `${tam}.${kesir}` : String(tam);
}

function dortBasamakli(metin: string): bigint {
  const [tam = '0', kesir = ''] = metin.trim().replace(',', '.').split('.');
  return BigInt(tam || '0') * BigInt(10000) + BigInt(kesir.padEnd(4, '0').slice(0, 4));
}

export interface FisSatiri {
  id: string;
  sira: number;
  urun_id: string;
  ad: string;
  barkod: string | null;
  miktar: string;
  birim_fiyat_kdv_dahil: string;
  kdv_orani: number;
  matrah: string;
  kdv: string;
  tutar_kdv_dahil: string;
}

export interface Fis {
  id: string;
  istemci_id: string;
  no: string;
  depo_id: string;
  tarih: string;
  durum: string;
  toplam_kdv_dahil: string;
  kdv_toplam: string;
  matrah_toplam: string;
  nakit: string;
  kart: string;
  para_ustu: string;
  nakit_hesap_id: string | null;
  kart_hesap_id: string | null;
  iade_edilen_fis_id: string | null;
  olusturan_user_id: string | null;
  satirlar: FisSatiri[];
}

export interface FisDetay extends Fis {
  iade_fis_id: string | null;
}

export interface FisGorunum {
  saat: string;
  tarihMetni: string;
}

export type FisOzet = Fis & FisGorunum;

export type FisDetayGorunum = FisDetay & FisGorunum;

export interface KdvKirilim {
  kdv_orani: number;
  matrah: string;
  kdv: string;
  tutar_kdv_dahil: string;
}

export interface GunOzeti {
  tarih: string;
  fis_sayisi: number;
  iade_sayisi: number;
  satis_toplam: string;
  iade_toplam: string;
  net_toplam: string;
  nakit: string;
  kart: string;
  para_ustu: string;
  kdv_kirilim: KdvKirilim[];
}

export interface GunSonu {
  id: string;
  tarih: string;
  z_no: string;
  z_toplam: string;
  z_kdv: string | null;
  sistem_toplam: string;
  fark: string;
  nakit_sayim: string | null;
  aciklama: string | null;
  olusturan_user_id: string | null;
  created_at: string;
}

export interface FisIstek {
  istemci_id: string;
  depo_id: string;
  satirlar: { urun_id: string; miktar: string }[];
  odeme: { nakit: string; kart: string };
}

export interface GunSonuIstek {
  tarih: string;
  z_no: string;
  z_toplam: string;
  z_kdv?: string;
  nakit_sayim?: string;
  aciklama?: string;
}

export class PerakendeHatasi extends Error {
  durum: number;

  constructor(mesaj: string, durum: number) {
    super(mesaj);
    this.name = 'PerakendeHatasi';
    this.durum = durum;
  }
}

const DUZ_ONDALIK_SAYI = /^\s*[+-]?(\d+\.?\d*|\.\d+)\s*$/;

export function kurusCevir(deger: string | number): number {
  const girdi = typeof deger === 'string' && DUZ_ONDALIK_SAYI.test(deger) ? deger : Number(deger);
  if (typeof girdi === 'number' && !Number.isFinite(girdi)) return 0;
  return Number(paraMetin(girdi, { ondalik: 2 }).replace(/\./g, '').replace(',', ''));
}

export function ondalikMetin(kurus: number): string {
  const mutlak = Math.abs(kurus);
  const isaret = kurus < 0 ? '-' : '';
  return `${isaret}${Math.floor(mutlak / 100)}.${String(mutlak % 100).padStart(2, '0')}`;
}

export function tlMetin(kurus: number): string {
  return paraMetin(ondalikMetin(kurus), { birim: 'TL' });
}

export function sepetTutarKurus(satir: SepetSatiri): number {
  const tutar = (BigInt(2) * BigInt(satir.miktarMili) * dortBasamakli(satir.urun.satis_fiyati) + BigInt(100000)) / BigInt(200000);
  return Number(tutar);
}

export function sepetToplamKurus(sepet: SepetSatiri[]): number {
  return sepet.reduce((toplam, satir) => toplam + sepetTutarKurus(satir), 0);
}

export function odemeHesapla(tip: OdemeTipi, toplam: number, nakitMetin: string | null) {
  if (tip === 'kart') {
    return { nakit: 0, kart: toplam, paraUstu: 0, hata: null as string | null, gecerli: toplam > 0 };
  }
  if (tip === 'nakit') {
    const alinan = nakitMetin === null ? toplam : kurusCevir(nakitMetin);
    const eksik = alinan < toplam;
    return {
      nakit: alinan,
      kart: 0,
      paraUstu: eksik ? 0 : alinan - toplam,
      hata: eksik ? 'Alınan tutar toplamdan az' : null,
      gecerli: toplam > 0 && !eksik,
    };
  }
  const nakit = nakitMetin === null ? 0 : kurusCevir(nakitMetin);
  const fazla = nakit > toplam;
  return {
    nakit,
    kart: fazla ? 0 : toplam - nakit,
    paraUstu: 0,
    hata: fazla ? 'Nakit tutar toplamı aşamaz' : null,
    gecerli: toplam > 0 && !fazla,
  };
}

export type OdemeOzeti = ReturnType<typeof odemeHesapla>;

export function istekImzasi(depoId: string, sepet: SepetSatiri[], odeme: OdemeOzeti): string {
  return JSON.stringify({
    d: depoId,
    s: sepet.map((satir) => [satir.urun.id, satir.miktarMili]),
    n: odeme.nakit,
    k: odeme.kart,
  });
}

export function yeniIstemciId(): string {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  const bayt = crypto.getRandomValues(new Uint8Array(16));
  bayt[6] = (bayt[6] & 0x0f) | 0x40;
  bayt[8] = (bayt[8] & 0x3f) | 0x80;
  const hex = Array.from(bayt, (b) => b.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

const istanbulGunBicimi = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Istanbul' });
const istanbulSaatBicimi = new Intl.DateTimeFormat('tr-TR', {
  timeZone: 'Europe/Istanbul',
  hour: '2-digit',
  minute: '2-digit',
});

export function istanbulBugunIso(): string {
  return istanbulGunBicimi.format(new Date());
}

function fisGorunumu<T extends Fis>(fis: T): T & FisGorunum {
  const an = new Date(fis.tarih);
  const gecerli = !Number.isNaN(an.getTime());
  return {
    ...fis,
    saat: gecerli ? istanbulSaatBicimi.format(an) : '',
    tarihMetni: zamanTarihMetin(fis.tarih),
  };
}

async function yanitiCoz<T>(yanit: Response, varsayilan: string): Promise<T> {
  if (!yanit.ok) {
    throw new PerakendeHatasi(await getErrorMessage(yanit, varsayilan), yanit.status);
  }
  return (await yanit.json()) as T;
}

export async function barkodIle(kod: string): Promise<PerakendeUrun | null> {
  const yanit = await apiCall(`/api/stok/barkod/${encodeURIComponent(kod)}`);
  if (yanit.status === 404) return null;
  return yanitiCoz<PerakendeUrun>(yanit, 'Ürün aranamadı');
}

export function urunAra(metin: string): Promise<PerakendeUrun[]> {
  return apiCall(`/api/stok?aktif=true&limit=20&q=${encodeURIComponent(metin)}`).then((yanit) =>
    yanitiCoz<PerakendeUrun[]>(yanit, 'Ürünler aranamadı')
  );
}

export function depolariGetir(): Promise<Depo[]> {
  return apiCall('/api/stok/depolar?aktif=true').then((yanit) => yanitiCoz<Depo[]>(yanit, 'Depolar yüklenemedi'));
}

export async function fisGonder(istek: FisIstek): Promise<{ fis: Fis; yeni: boolean }> {
  const yanit = await apiCall('/api/perakende/fis', { method: 'POST', body: JSON.stringify(istek) });
  const fis = await yanitiCoz<Fis>(yanit, 'Satış kaydedilemedi');
  return { fis, yeni: yanit.status === 201 };
}

export async function fisleriGetir(tarih: string): Promise<FisOzet[]> {
  const fisler = await apiCall(
    `/api/perakende/fis?tarih_bas=${tarih}&tarih_bit=${tarih}&limit=500`
  ).then((yanit) => yanitiCoz<Fis[]>(yanit, 'Fişler yüklenemedi'));
  return fisler.map(fisGorunumu);
}

export async function fisGetir(fisId: string): Promise<FisDetayGorunum> {
  const fis = await apiCall(`/api/perakende/fis/${fisId}`).then((yanit) =>
    yanitiCoz<FisDetay>(yanit, 'Fiş yüklenemedi')
  );
  return fisGorunumu(fis);
}

export async function iadeEt(fisId: string): Promise<Fis> {
  const yanit = await apiCall(`/api/perakende/fis/${fisId}/iade`, { method: 'POST' });
  return yanitiCoz<Fis>(yanit, 'İade işlemi yapılamadı');
}

export function gunOzetiGetir(tarih: string): Promise<GunOzeti> {
  return apiCall(`/api/perakende/gun-ozeti?tarih=${tarih}`).then((yanit) =>
    yanitiCoz<GunOzeti>(yanit, 'Gün özeti yüklenemedi')
  );
}

export function gunSonlariniGetir(): Promise<GunSonu[]> {
  return apiCall('/api/perakende/gun-sonu?limit=100').then((yanit) =>
    yanitiCoz<GunSonu[]>(yanit, 'Gün sonu kayıtları yüklenemedi')
  );
}

export function gunSonuKaydet(istek: GunSonuIstek): Promise<GunSonu> {
  return apiCall('/api/perakende/gun-sonu', { method: 'POST', body: JSON.stringify(istek) }).then((yanit) =>
    yanitiCoz<GunSonu>(yanit, 'Gün sonu kaydedilemedi')
  );
}
