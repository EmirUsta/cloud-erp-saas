import { binlikGrupla } from '@/lib/bicim';

export interface Depo {
  id: string;
  tenant_id: string;
  kod: string;
  ad: string;
  adres: string | null;
  varsayilan: boolean;
  aktif: boolean;
  created_at: string;
}

export type UrunTip = 'stoklu' | 'hizmet';

export interface Urun {
  id: string;
  kod: string;
  ad: string;
  birim: string;
  kdv_orani: number;
  alis_fiyati: string;
  satis_fiyati: string;
  aktif: boolean;
  tip: UrunTip;
  barkod: string | null;
  created_at: string;
}

export interface UrunBakiye {
  urun_id: string;
  bakiye: string;
}

export interface DepoBakiye {
  depo_id: string;
  kod: string;
  ad: string;
  aktif: boolean;
  bakiye: string;
}

export interface BakiyeYanit {
  urun_id: string;
  bakiye: string;
  depo_id: string | null;
  depolar: DepoBakiye[] | null;
}

export interface TransferYanit {
  transfer_id: string;
  urun_id: string;
  kaynak_depo_id: string;
  hedef_depo_id: string;
  miktar: string;
  kaynak_bakiye: string;
  hedef_bakiye: string;
}

export interface DepoSilYanit {
  depo_id: string;
  islem: 'silindi' | 'pasiflestirildi';
}

export const TIP_SECENEKLERI: { deger: UrunTip; ad: string; aciklama: string }[] = [
  { deger: 'stoklu', ad: 'Stoklu ürün', aciklama: 'Alış, satış ve stok miktarı takip edilir.' },
  { deger: 'hizmet', ad: 'Hizmet', aciklama: 'İşçilik, servis ücreti gibi stok tutulmayan kalemler.' },
];

export function tipEtiket(tip: UrunTip): string {
  return tip === 'hizmet' ? 'Hizmet' : 'Stoklu';
}

export function stokluMu(urun: Pick<Urun, 'tip'>): boolean {
  return urun.tip === 'stoklu';
}

export const BARKOD_HATASI = 'Barkod geçersiz';
const BARKOD_UZUNLUKLARI = [8, 12, 13, 14];

function ean13KontrolHanesiOk(kod: string): boolean {
  const toplam = Array.from(kod.slice(0, 12)).reduce(
    (acc, rakam, indeks) => acc + Number(rakam) * (indeks % 2 === 0 ? 1 : 3),
    0,
  );
  return (10 - (toplam % 10)) % 10 === Number(kod[12]);
}

export function barkodHatasi(deger: string): string | undefined {
  const temiz = deger.trim();
  if (temiz === '') return undefined;
  if (!/^\d+$/.test(temiz) || !BARKOD_UZUNLUKLARI.includes(temiz.length)) return BARKOD_HATASI;
  if (temiz.length === 13 && !ean13KontrolHanesiOk(temiz)) return BARKOD_HATASI;
  return undefined;
}

export function depoEtiket(depo: Pick<Depo, 'kod' | 'ad'>): string {
  return `${depo.kod} - ${depo.ad}`;
}

export function negatifMi(deger: string): boolean {
  return Number(deger) < 0;
}

export function pozitifMi(deger: string): boolean {
  return deger.trim() !== '' && Number(deger) > 0;
}

interface AyrismisDecimal {
  negatif: boolean;
  tam: string;
  ondalik: string;
}

function ayristirDecimal(deger: string): AyrismisDecimal | null {
  const eslesme = /^([+-]?)(\d+)(?:\.(\d+))?$/.exec(deger.trim());
  if (!eslesme) return null;
  return {
    negatif: eslesme[1] === '-',
    tam: eslesme[2].replace(/^0+(?=\d)/, ''),
    ondalik: (eslesme[3] ?? '').replace(/0+$/, ''),
  };
}

export function miktarBicimle(deger: string, birim?: string | null): string {
  const p = ayristirDecimal(deger);
  if (!p) return deger;
  const tam = binlikGrupla(p.tam);
  const sayi = p.ondalik ? `${tam},${p.ondalik}` : tam;
  const sifirMi = p.tam === '0' && p.ondalik === '';
  const isaretli = p.negatif && !sifirMi ? `-${sayi}` : sayi;
  const temizBirim = birim?.trim();
  return temizBirim ? `${isaretli} ${temizBirim}` : isaretli;
}

export function miktarToplam(degerler: string[]): string {
  const ayrisanlar = degerler
    .map(ayristirDecimal)
    .filter((p): p is AyrismisDecimal => p !== null);
  const olcek = Math.max(0, ...ayrisanlar.map((p) => p.ondalik.length));
  const toplam = ayrisanlar.reduce((acc, p) => {
    const olcekli = BigInt(p.tam + p.ondalik.padEnd(olcek, '0'));
    return acc + (p.negatif ? -olcekli : olcekli);
  }, BigInt(0));
  const mutlak = (toplam < BigInt(0) ? -toplam : toplam).toString().padStart(olcek + 1, '0');
  const tamKisim = mutlak.slice(0, mutlak.length - olcek);
  const ondalikKisim = mutlak.slice(mutlak.length - olcek);
  const ham = `${toplam < BigInt(0) ? '-' : ''}${tamKisim}${olcek > 0 ? `.${ondalikKisim}` : ''}`;
  return miktarBicimle(ham);
}
