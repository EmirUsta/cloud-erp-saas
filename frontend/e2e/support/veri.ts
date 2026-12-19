import { kimlikNoHatasi, tcknGecerli, vknGecerli } from '../../lib/kimlikNo';

export { vknGecerli, tcknGecerli };

export type Rng = () => number;

export function tohumluRng(tohum: number): Rng {
  let durum = tohum >>> 0;
  return () => {
    durum = (durum + 0x6d2b79f5) >>> 0;
    let t = durum;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const VARSAYILAN_TOHUM = Number(process.env.E2E_VERI_TOHUM ?? '20260101');

export function seciliEleman<T>(rng: Rng, liste: readonly T[]): T {
  return liste[Math.floor(rng() * liste.length)];
}

export function tamSayi(rng: Rng, min: number, max: number): number {
  return min + Math.floor(rng() * (max - min + 1));
}

function rakamlar(rng: Rng, adet: number, ilkSifirDegil = false): number[] {
  const dizi: number[] = [];
  for (let i = 0; i < adet; i++) {
    dizi.push(ilkSifirDegil && i === 0 ? tamSayi(rng, 1, 9) : tamSayi(rng, 0, 9));
  }
  return dizi;
}

export function vknUret(rng: Rng): string {
  const d = rakamlar(rng, 9);
  let toplam = 0;
  for (let i = 0; i < 9; i++) {
    const tmp = (d[i] + 9 - i) % 10;
    let agirlikli = (tmp * 2 ** (9 - i)) % 9;
    if (tmp !== 0 && agirlikli === 0) agirlikli = 9;
    toplam += agirlikli;
  }
  const kontrol = (10 - (toplam % 10)) % 10;
  return [...d, kontrol].join('');
}

export function tcknUret(rng: Rng): string {
  const d = rakamlar(rng, 9, true);
  const tekToplam = d[0] + d[2] + d[4] + d[6] + d[8];
  const ciftToplam = d[1] + d[3] + d[5] + d[7];
  const onuncu = (((tekToplam * 7 - ciftToplam) % 10) + 10) % 10;
  const ilkOn = [...d, onuncu];
  const onbirinci = ilkOn.reduce((a, b) => a + b, 0) % 10;
  return [...ilkOn, onbirinci].join('');
}

export function ean13Uret(rng: Rng, ulkeOnEki = '869'): string {
  const ilk12 = [...ulkeOnEki.split('').map(Number), ...rakamlar(rng, 12 - ulkeOnEki.length)];
  const toplam = ilk12.reduce((acc, rakam, i) => acc + rakam * (i % 2 === 0 ? 1 : 3), 0);
  const kontrol = (10 - (toplam % 10)) % 10;
  return [...ilk12, kontrol].join('');
}

export function ean13Gecerli(kod: string): boolean {
  if (!/^\d{13}$/.test(kod)) return false;
  const d = kod.split('').map(Number);
  const toplam = d.slice(0, 12).reduce((acc, rakam, i) => acc + rakam * (i % 2 === 0 ? 1 : 3), 0);
  return (10 - (toplam % 10)) % 10 === d[12];
}

export const UNVAN_ONEKLERI = [
  'Öztürk Elektrik Tesisat',
  'Gül Market',
  'Çınar Yapı Malzemeleri',
  'Işıklar Aydınlatma',
  'Güneş Enerji Sistemleri',
  'Şahin Ticaret',
  'Yıldız Kablo ve Elektronik',
  'Ünal Gıda Pazarlama',
  'Doğan Ödül Otomotiv',
  'Çelik Elektrik Dağıtım',
] as const;

export const UNVAN_SONEKLERI = ['Ltd. Şti.', 'A.Ş.', 'San. ve Tic. Ltd. Şti.', 'Limited Şirketi', 'Ltd. Şti.'] as const;

export const SABIT_UNVANLAR = ['Öztürk Elektrik Tesisat Ltd. Şti.', 'Gül Market'] as const;

export function firmaUnvaniUret(rng: Rng): string {
  if (rng() < 0.2) return seciliEleman(rng, SABIT_UNVANLAR);
  return `${seciliEleman(rng, UNVAN_ONEKLERI)} ${seciliEleman(rng, UNVAN_SONEKLERI)}`;
}

export function sahisAdiUret(rng: Rng): { ad: string; soyad: string } {
  const adlar = ['Ayşe', 'Mehmet', 'Fatma', 'Ahmet', 'Zeynep', 'Mustafa', 'Elif', 'Ömer', 'Gülşen', 'Şükrü'] as const;
  const soyadlar = ['Yılmaz', 'Kaya', 'Demir', 'Şahin', 'Çelik', 'Öztürk', 'Doğan', 'Kılıç', 'Aydın', 'Güneş'] as const;
  return { ad: seciliEleman(rng, adlar), soyad: seciliEleman(rng, soyadlar) };
}

export function telefonUret(rng: Rng): string {
  const operator = seciliEleman(rng, ['501', '505', '532', '539', '542', '555'] as const);
  const govde = rakamlar(rng, 7).join('');
  return `0${operator}${govde.slice(0, 3)}${govde.slice(3, 5)}${govde.slice(5, 7)}`;
}

const ASCII_DONUSUM: Record<string, string> = {
  ç: 'c', Ç: 'c', ğ: 'g', Ğ: 'g', ı: 'i', İ: 'i', ö: 'o', Ö: 'o', ş: 's', Ş: 's', ü: 'u', Ü: 'u',
};

export function asciiKucuk(metin: string): string {
  return metin
    .split('')
    .map((k) => ASCII_DONUSUM[k] ?? k)
    .join('')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
}

export function epostaUret(rng: Rng, kullaniciAdi: string): string {
  const ek = tamSayi(rng, 10, 999);
  return `${asciiKucuk(kullaniciAdi).replace(/-/g, '.')}${ek}@ornek-firma.com.tr`;
}

const MAHALLELER = ['Cumhuriyet', 'Atatürk', 'Yenimahalle', 'İnönü', 'Gül', 'Çamlıca', 'Örnekköy', 'Şehit Pilot'] as const;
const CADDELER = ['Sanayi Caddesi', 'Organize Sanayi Bölgesi 2. Cadde', 'İstiklal Caddesi', 'Gül Sokak', 'Fatih Bulvarı'] as const;
const ILCELER = ['Kadıköy/İstanbul', 'Çankaya/Ankara', 'Karşıyaka/İzmir', 'Osmangazi/Bursa', 'Seyhan/Adana'] as const;

export interface Adres {
  mahalle: string;
  cadde: string;
  no: string;
  ilceIl: string;
  metin: string;
}

export function adresUret(rng: Rng): Adres {
  const mahalle = `${seciliEleman(rng, MAHALLELER)} Mah.`;
  const cadde = seciliEleman(rng, CADDELER);
  const no = `No: ${tamSayi(rng, 1, 180)}`;
  const ilceIl = seciliEleman(rng, ILCELER);
  return { mahalle, cadde, no, ilceIl, metin: `${mahalle} ${cadde} ${no} ${ilceIl}` };
}

export interface Urun {
  ad: string;
  birim: 'Adet' | 'Metre' | 'Kg' | 'Kutu' | 'Paket' | 'Litre';
  kdvOrani: 1 | 8 | 10 | 20;
  fiyatKurus: number;
  barkod: string;
}

export const ELEKTRIK_KATALOGU: ReadonlyArray<Omit<Urun, 'barkod'>> = [
  { ad: 'NYM 3x2,5 mm² Kablo', birim: 'Metre', kdvOrani: 20, fiyatKurus: 2_450 },
  { ad: 'NYY 5x6 mm² Kablo', birim: 'Metre', kdvOrani: 20, fiyatKurus: 11_890 },
  { ad: 'Sıva Altı Anahtar (Tekli)', birim: 'Adet', kdvOrani: 20, fiyatKurus: 3_675 },
  { ad: 'Priz Topraklı Beyaz', birim: 'Adet', kdvOrani: 20, fiyatKurus: 4_280 },
  { ad: 'LED Tavan Armatürü 18 W', birim: 'Adet', kdvOrani: 20, fiyatKurus: 12_950 },
  { ad: 'Sigorta Otomatiği 16 A', birim: 'Adet', kdvOrani: 20, fiyatKurus: 9_340 },
  { ad: 'Kaçak Akım Rölesi 25 A 30 mA', birim: 'Adet', kdvOrani: 20, fiyatKurus: 58_500 },
  { ad: 'Klemens 5’li Paket', birim: 'Paket', kdvOrani: 20, fiyatKurus: 1_785 },
  { ad: 'Spiral Kablo Kanalı 25x16', birim: 'Metre', kdvOrani: 20, fiyatKurus: 3_150 },
  { ad: 'Bantlama Bandı Siyah 19 mm', birim: 'Adet', kdvOrani: 20, fiyatKurus: 2_090 },
];

export const MARKET_KATALOGU: ReadonlyArray<Omit<Urun, 'barkod'>> = [
  { ad: 'Süt Tam Yağlı 1 L', birim: 'Adet', kdvOrani: 1, fiyatKurus: 3_490 },
  { ad: 'Beyaz Peynir 500 g', birim: 'Adet', kdvOrani: 1, fiyatKurus: 12_750 },
  { ad: 'Ekmek Tost 450 g', birim: 'Adet', kdvOrani: 1, fiyatKurus: 3_950 },
  { ad: 'Çaykur Rize Çayı 1 kg', birim: 'Kg', kdvOrani: 1, fiyatKurus: 17_480 },
  { ad: 'Zeytinyağı Sızma 1 L', birim: 'Adet', kdvOrani: 1, fiyatKurus: 24_900 },
  { ad: 'Makarna Spagetti 500 g', birim: 'Paket', kdvOrani: 1, fiyatKurus: 3_150 },
  { ad: 'Deterjan Toz 3 kg', birim: 'Adet', kdvOrani: 20, fiyatKurus: 28_990 },
  { ad: 'Kağıt Havlu 12’li', birim: 'Paket', kdvOrani: 20, fiyatKurus: 19_650 },
  { ad: 'Gazlı İçecek 2,5 L', birim: 'Adet', kdvOrani: 10, fiyatKurus: 4_750 },
  { ad: 'Çikolata Sütlü 80 g', birim: 'Adet', kdvOrani: 20, fiyatKurus: 4_120 },
];

function urunlerUret(rng: Rng, katalog: ReadonlyArray<Omit<Urun, 'barkod'>>): Urun[] {
  return katalog.map((u) => ({ ...u, barkod: ean13Uret(rng) }));
}

export function elektrikUrunleriUret(rng: Rng = tohumluRng(VARSAYILAN_TOHUM)): Urun[] {
  return urunlerUret(rng, ELEKTRIK_KATALOGU);
}

export function marketUrunleriUret(rng: Rng = tohumluRng(VARSAYILAN_TOHUM + 1)): Urun[] {
  return urunlerUret(rng, MARKET_KATALOGU);
}

export function tutarMetni(kurus: number): string {
  const negatif = kurus < 0;
  const mutlak = Math.abs(kurus);
  const tl = Math.floor(mutlak / 100).toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  const kr = (mutlak % 100).toString().padStart(2, '0');
  return `${negatif ? '-' : ''}${tl},${kr}`;
}

export interface TohumluFirma {
  unvan: string;
  vkn: string;
  tckn: string;
  telefon: string;
  eposta: string;
  adres: Adres;
  yetkili: { ad: string; soyad: string };
}

export function tohumluFirmaUret(tohum: number = VARSAYILAN_TOHUM): TohumluFirma {
  const rng = tohumluRng(tohum);
  const unvan = firmaUnvaniUret(rng);
  const yetkili = sahisAdiUret(rng);
  return {
    unvan,
    vkn: vknUret(rng),
    tckn: tcknUret(rng),
    telefon: telefonUret(rng),
    eposta: epostaUret(rng, unvan),
    adres: adresUret(rng),
    yetkili,
  };
}

export function veriDogrulamaRaporu(adet = 1000, tohum: number = VARSAYILAN_TOHUM): {
  vknSayi: number;
  vknHatali: string[];
  tcknSayi: number;
  tcknHatali: string[];
  ean13Hatali: string[];
  kimlikHatasiYok: boolean;
} {
  const rng = tohumluRng(tohum);
  const vknHatali: string[] = [];
  const tcknHatali: string[] = [];
  const ean13Hatali: string[] = [];
  let kimlikHatasiYok = true;
  for (let i = 0; i < adet; i++) {
    const vkn = vknUret(rng);
    if (!vknGecerli(vkn)) vknHatali.push(vkn);
    if (kimlikNoHatasi(vkn, '', '') !== null) kimlikHatasiYok = false;
    const tckn = tcknUret(rng);
    if (!tcknGecerli(tckn)) tcknHatali.push(tckn);
    if (kimlikNoHatasi(tckn, 'Ayşe', 'Yılmaz') !== null) kimlikHatasiYok = false;
    const ean = ean13Uret(rng);
    if (!ean13Gecerli(ean)) ean13Hatali.push(ean);
  }
  return { vknSayi: adet, vknHatali, tcknSayi: adet, tcknHatali, ean13Hatali, kimlikHatasiYok };
}
