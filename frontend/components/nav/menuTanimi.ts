import { MARKA } from '@/lib/marka';

export type Kosul = 'herkes' | 'tenantDegil' | 'muhasebe' | 'yonetici';

export interface MenuOge {
  href: string;
  etiket: string;
  kosul: Kosul;
  eslesme: 'tam' | 'onek';
}

export interface MenuBaglanti {
  tip: 'link';
  oge: MenuOge;
}

export interface MenuGrup {
  tip: 'grup';
  anahtar: string;
  etiket: string;
  ogeler: MenuOge[];
}

export type MenuOgesi = MenuBaglanti | MenuGrup;

export interface GorunurlukBilgisi {
  tenantView: boolean;
  muhasebeYetkili: boolean;
  yonetici: boolean;
}

export const MENU: MenuOgesi[] = [
  { tip: 'link', oge: { href: '/panel', etiket: 'Panel', kosul: 'herkes', eslesme: 'tam' } },
  {
    tip: 'grup',
    anahtar: 'satis',
    etiket: 'Satış & Alış',
    ogeler: [
      { href: '/fatura', etiket: 'Faturalar', kosul: 'herkes', eslesme: 'onek' },
      { href: '/teklif', etiket: 'Teklifler', kosul: 'herkes', eslesme: 'onek' },
      { href: '/satis', etiket: 'Hızlı Satış (Kasa)', kosul: 'herkes', eslesme: 'onek' },
      { href: '/gelen-fatura', etiket: 'Gelen e-Fatura', kosul: 'tenantDegil', eslesme: 'onek' },
      { href: '/pazaryeri', etiket: 'Pazaryeri', kosul: 'tenantDegil', eslesme: 'onek' },
      { href: '/irsaliye', etiket: 'İrsaliyeler', kosul: 'herkes', eslesme: 'onek' },
      { href: '/cariler', etiket: 'Cariler', kosul: 'herkes', eslesme: 'onek' },
    ],
  },
  { tip: 'link', oge: { href: '/stok', etiket: 'Stok', kosul: 'herkes', eslesme: 'tam' } },
  {
    tip: 'grup',
    anahtar: 'finans',
    etiket: 'Finans',
    ogeler: [
      { href: '/kasa', etiket: 'Kasa', kosul: 'herkes', eslesme: 'tam' },
      { href: '/banka', etiket: 'Banka', kosul: 'herkes', eslesme: 'onek' },
      { href: '/cek', etiket: 'Çek/Senet', kosul: 'herkes', eslesme: 'onek' },
      { href: '/doviz', etiket: 'Döviz', kosul: 'herkes', eslesme: 'onek' },
      { href: '/hatirlatma/tahsilat', etiket: 'Tahsilat Hatırlatma', kosul: 'herkes', eslesme: 'onek' },
    ],
  },
  { tip: 'link', oge: { href: '/muhasebe', etiket: 'Muhasebe', kosul: 'herkes', eslesme: 'onek' } },
  {
    tip: 'grup',
    anahtar: 'ayarlar',
    etiket: 'Ayarlar',
    ogeler: [
      { href: '/ayarlar/firma', etiket: 'Firma Bilgileri', kosul: 'muhasebe', eslesme: 'onek' },
      { href: '/ayarlar/kullanicilar', etiket: 'Kullanıcılar', kosul: 'yonetici', eslesme: 'onek' },
      { href: '/ayarlar/musavirler', etiket: 'Müşavirler', kosul: 'muhasebe', eslesme: 'onek' },
      { href: '/ayarlar/guvenlik', etiket: 'Güvenlik', kosul: 'tenantDegil', eslesme: 'onek' },
      { href: '/yardim', etiket: 'Yardım ve Destek', kosul: 'tenantDegil', eslesme: 'onek' },
      { href: '/ayarlar/denetim', etiket: 'Denetim Kaydı', kosul: 'yonetici', eslesme: 'onek' },
      { href: '/kvkk', etiket: 'KVKK', kosul: 'yonetici', eslesme: 'onek' },
      { href: '/abonelik', etiket: 'Abonelik', kosul: 'yonetici', eslesme: 'onek' },
      { href: '/veri', etiket: 'Verilerim', kosul: 'yonetici', eslesme: 'onek' },
      { href: '/goc', etiket: 'Veri Aktarımı', kosul: 'herkes', eslesme: 'onek' },
    ],
  },
];

function kosulSaglandi(kosul: Kosul, b: GorunurlukBilgisi): boolean {
  if (kosul === 'herkes') return true;
  if (kosul === 'tenantDegil') return !b.tenantView;
  if (kosul === 'muhasebe') return !b.tenantView && b.muhasebeYetkili;
  return !b.tenantView && b.yonetici;
}

export function gorunurMenu(b: GorunurlukBilgisi): MenuOgesi[] {
  const sonuc: MenuOgesi[] = [];
  for (const ust of MENU) {
    if (ust.tip === 'link') {
      if (kosulSaglandi(ust.oge.kosul, b)) sonuc.push(ust);
      continue;
    }
    const ogeler = ust.ogeler.filter((o) => kosulSaglandi(o.kosul, b));
    if (ogeler.length > 0) sonuc.push({ ...ust, ogeler });
  }
  return sonuc;
}

export const URUN_ADI = MARKA.ad;

export interface YardimTetik {
  id: string;
  panelId: string;
  acik: boolean;
  onTikla: () => void;
}

export interface YeniIslem {
  href: string;
  etiket: string;
}

export const YENI_ISLEMLER: YeniIslem[] = [
  { href: '/fatura/yeni', etiket: 'Yeni Fatura' },
  { href: '/teklif/yeni', etiket: 'Yeni Teklif' },
  { href: '/kasa', etiket: 'Tahsilat Al' },
  { href: '/satis', etiket: 'Hızlı Satış' },
  { href: '/cariler', etiket: 'Yeni Cari' },
];

export function tumOgeler(): MenuOge[] {
  const sonuc: MenuOge[] = [];
  for (const ust of MENU) {
    if (ust.tip === 'link') sonuc.push(ust.oge);
    else sonuc.push(...ust.ogeler);
  }
  return sonuc;
}

export function sayfaAdi(yol: string): string {
  let secilen: MenuOge | null = null;
  for (const oge of tumOgeler()) {
    if (!ogeAktif(oge, yol)) continue;
    if (secilen === null || oge.href.length > secilen.href.length) secilen = oge;
  }
  return secilen?.etiket ?? URUN_ADI;
}

export function ogeAktif(oge: MenuOge, yol: string): boolean {
  return oge.eslesme === 'tam' ? yol === oge.href : yol.startsWith(oge.href);
}
