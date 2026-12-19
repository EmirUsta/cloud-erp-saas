'use client';

import { useCallback, useEffect, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { Banknote, FilePlus, FileText, HandCoins, Landmark, Receipt, RefreshCw, ShoppingCart, Wallet, type LucideIcon } from 'lucide-react';
import {
  Alert,
  Button,
  Card,
  EmptyState,
  PageHeader,
  ResponsiveTable,
  Skeleton,
  Stat,
  type TabloKolonu,
} from '@/components/ui';
import { hasSession } from '@/lib/api';
import { useBugun } from '@/lib/tarih';
import {
  HAREKET_TUR_ETIKET,
  ayEtiketi,
  bugunUzun,
  hareketZamani,
  panelOzetGetir,
  paraGoster,
  trTarih,
  yuzdeEgilim,
  type CariOzetGrup,
  type DonemFatura,
  type HareketSatir,
  type PanelOzet,
} from '@/lib/panel';
import { TUR_ETIKET, type CekTur } from '@/lib/cek';
import KurulumKarti from '@/components/KurulumKarti';
import HatirlatmaKarti from '@/components/HatirlatmaKarti';

const FOOTER_LINK = 'inline-flex min-h-11 items-center font-semibold text-brand-700 hover:underline';
const LISTE_SATIRI = 'flex items-center justify-between gap-4 py-3 text-base';

const HIZLI_ISLEMLER: { etiket: string; href: string; ikon: LucideIcon }[] = [
  { etiket: 'Yeni Fatura', href: '/fatura/yeni', ikon: FilePlus },
  { etiket: 'Yeni Teklif', href: '/teklif/yeni', ikon: FileText },
  { etiket: 'Tahsilat Al', href: '/kasa', ikon: Wallet },
  { etiket: 'Hızlı Satış', href: '/satis', ikon: ShoppingCart },
];

interface FaturaSatiri {
  anahtar: string;
  etiket: string;
  buAdet: number;
  buTutar: string;
  gecenAdet: number;
  gecenTutar: string;
}

type HareketSatiri = HareketSatir & { sira: number };

function HizliIslem({ etiket, href, ikon: Ikon }: { etiket: string; href: string; ikon: LucideIcon }) {
  return (
    <Link
      href={href}
      className="flex min-h-24 flex-col items-start justify-between gap-3 rounded-lg border border-kenar bg-yuzey p-4 text-base font-semibold text-ink-900 shadow-sm transition-colors hover:border-brand-400 hover:bg-brand-50 active:bg-brand-100 md:min-h-20 md:flex-row md:items-center md:justify-start md:p-5"
    >
      <span className="flex size-11 shrink-0 items-center justify-center rounded-md bg-brand-50 text-brand-700">
        <Ikon aria-hidden="true" className="size-6" />
      </span>
      <span>{etiket}</span>
    </Link>
  );
}

function Kart({
  baslik,
  aciklama,
  footer,
  children,
}: {
  baslik: string;
  aciklama?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
}) {
  return (
    <Card baslik={baslik} aciklama={aciklama}>
      {children}
      {footer && <div className="mt-4 border-t border-kenar pt-4">{footer}</div>}
    </Card>
  );
}

function CariGrupIcerigi({ grup }: { grup: CariOzetGrup }) {
  return (
    <>
      <div className="mb-2">
        <p className="tutar text-3xl font-bold text-ink-900">{paraGoster(grup.toplam)} TL</p>
        <p className="text-base text-ink-600">{grup.adet} cari</p>
      </div>
      {grup.en_buyuk.length === 0 ? (
        <p className="text-base text-ink-600">Bakiye yok</p>
      ) : (
        <ul className="divide-y divide-kenar">
          {grup.en_buyuk.map((c) => (
            <li key={c.cari_id} className={LISTE_SATIRI}>
              <span className="min-w-0 break-words text-ink-900">{c.unvan}</span>
              <span className="tutar shrink-0 whitespace-nowrap font-semibold text-ink-900">{paraGoster(c.bakiye)}</span>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function TutarHucresi({ tutar, adet }: { tutar: string; adet: number }) {
  return (
    <span className="block">
      <span className="tutar font-semibold text-ink-900">{paraGoster(tutar)} TL</span>
      <span className="block text-sm text-ink-600">{adet} fatura</span>
    </span>
  );
}

function DegisimHucresi({ bu, gecen }: { bu: string; gecen: string }) {
  const egilim = yuzdeEgilim(bu, gecen);
  if (!egilim) return <span className="text-ink-600">-</span>;
  const renk = egilim.yon === 'yatay' ? 'text-ink-700' : egilim.iyi ? 'text-success-700' : 'text-danger-700';
  return <span className={`tutar font-semibold ${renk}`}>{egilim.metin}</span>;
}

function faturaSatirlari(bu: DonemFatura, gecen: DonemFatura): FaturaSatiri[] {
  return [
    {
      anahtar: 'satis',
      etiket: 'Satış',
      buAdet: bu.satis_adet,
      buTutar: bu.satis_toplam_tl,
      gecenAdet: gecen.satis_adet,
      gecenTutar: gecen.satis_toplam_tl,
    },
    {
      anahtar: 'alis',
      etiket: 'Alış',
      buAdet: bu.alis_adet,
      buTutar: bu.alis_toplam_tl,
      gecenAdet: gecen.alis_adet,
      gecenTutar: gecen.alis_toplam_tl,
    },
  ];
}

const FATURA_KOLONLARI: TabloKolonu<FaturaSatiri>[] = [
  { anahtar: 'tur', baslik: 'Tür', hucre: (s) => s.etiket, mobilde: 'baslik' },
  {
    anahtar: 'bu',
    baslik: 'Bu ay',
    hizala: 'sag',
    hucre: (s) => <TutarHucresi tutar={s.buTutar} adet={s.buAdet} />,
  },
  {
    anahtar: 'gecen',
    baslik: 'Geçen ay',
    hizala: 'sag',
    hucre: (s) => <TutarHucresi tutar={s.gecenTutar} adet={s.gecenAdet} />,
  },
  {
    anahtar: 'degisim',
    baslik: 'Değişim',
    hizala: 'sag',
    hucre: (s) => <DegisimHucresi bu={s.buTutar} gecen={s.gecenTutar} />,
  },
];

const HAREKET_KOLONLARI: TabloKolonu<HareketSatiri>[] = [
  { anahtar: 'tarih', baslik: 'Tarih', hucre: (h) => hareketZamani(h.tarih), mobilde: 'alt' },
  { anahtar: 'tur', baslik: 'Tür', hucre: (h) => HAREKET_TUR_ETIKET[h.tur] ?? h.tur, mobilde: 'alt' },
  { anahtar: 'cari', baslik: 'Cari', hucre: (h) => h.cari_unvan, mobilde: 'baslik' },
  { anahtar: 'aciklama', baslik: 'Açıklama', hucre: (h) => h.aciklama ?? '-' },
  {
    anahtar: 'tutar',
    baslik: 'Tutar',
    hizala: 'sag',
    hucre: (h) => <span className="tutar font-semibold text-ink-900">{paraGoster(h.tutar)} {h.para_birimi}</span>,
  },
];

export default function PanelPage() {
  const router = useRouter();
  const bugun = useBugun(bugunUzun);
  const [ozet, setOzet] = useState<PanelOzet | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');

  const ozetiYukle = useCallback(() => {
    return panelOzetGetir()
      .then((veri) => {
        setOzet(veri);
        setError('');
      })
      .catch(() => setError('Panel verileri yüklenemedi'))
      .finally(() => setIsLoading(false));
  }, []);

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    void ozetiYukle();
  }, [router, ozetiYukle]);

  function yenidenDene() {
    setIsLoading(true);
    void ozetiYukle();
  }

  const kasaDegeri = ozet && ozet.kasa.toplamlar.length > 0 ? (
    ozet.kasa.toplamlar.map((t) => (
      <span key={t.para_birimi} className="block">
        {paraGoster(t.toplam)} {t.para_birimi}
      </span>
    ))
  ) : (
    '-'
  );

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader baslik="Panel" aciklama={bugun} />

      <KurulumKarti />

      <div>
        <h2 className="mb-3 text-lg font-semibold text-ink-900">Hızlı işlemler</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {HIZLI_ISLEMLER.map((islem) => (
            <HizliIslem key={islem.href} etiket={islem.etiket} href={islem.href} ikon={islem.ikon} />
          ))}
        </div>
      </div>

      {error && (
        <Alert
          tonu="hata"
          eylem={
            <Button variant="ikincil" boyut="sm" ikon={RefreshCw} onClick={yenidenDene}>
              Yeniden dene
            </Button>
          }
        >
          {error}
        </Alert>
      )}

      {isLoading && !ozet && <Skeleton varyant="kart" adet={3} etiket="Panel verileri yükleniyor" />}

      {ozet && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat
              etiket="Bu ay satış"
              deger={`${paraGoster(ozet.faturalar.bu_ay.satis_toplam_tl)} TL`}
              tutar
              ikon={Receipt}
              egilim={yuzdeEgilim(ozet.faturalar.bu_ay.satis_toplam_tl, ozet.faturalar.gecen_ay.satis_toplam_tl) ?? undefined}
              altMetin={`${ozet.faturalar.bu_ay.satis_adet} fatura`}
            />
            <Stat
              etiket="Tahsil edilecek alacak"
              deger={`${paraGoster(ozet.cari.alacaklar.toplam)} TL`}
              tutar
              ikon={HandCoins}
              altMetin={`${ozet.cari.alacaklar.adet} cari`}
            />
            <Stat
              etiket="Ödenecek borç"
              deger={`${paraGoster(ozet.cari.borclar.toplam)} TL`}
              tutar
              ikon={Banknote}
              altMetin={`${ozet.cari.borclar.adet} cari`}
            />
            <Stat
              etiket="Kasa ve banka"
              deger={kasaDegeri}
              tutar
              ikon={Landmark}
              altMetin={`${ozet.kasa.hesaplar.length} hesap`}
            />
          </div>

          <div className="flex flex-col gap-3">
            {ozet.taslak_fatura_adet > 0 ? (
              <Alert
                tonu="uyari"
                eylem={
                  <Link href="/fatura?durum=taslak" className={FOOTER_LINK}>
                    Taslak faturalara git
                  </Link>
                }
              >
                <p>{ozet.taslak_fatura_adet} taslak fatura onay bekliyor.</p>
              </Alert>
            ) : (
              <Alert tonu="basari">Taslak fatura yok.</Alert>
            )}

            {ozet.cekler.adet > 0 && (
              <Alert
                tonu="uyari"
                baslik="Vadesi yaklaşan çekler"
                eylem={
                  <Link href="/cek" className={FOOTER_LINK}>
                    Çek/Senet listesine git
                  </Link>
                }
              >
                <p>
                  {trTarih(ozet.cekler.bitis)} tarihine kadar vadesi dolan veya geçmiş {ozet.cekler.adet} çek/senet,
                  toplam <span className="tutar font-semibold">{paraGoster(ozet.cekler.toplam)} TL</span>.
                </p>
                {ozet.cekler.turler.length > 0 && (
                  <ul className="mt-1 list-disc ps-5">
                    {ozet.cekler.turler.map((t) => (
                      <li key={t.tur}>
                        {TUR_ETIKET[t.tur as CekTur] ?? t.tur} ({t.adet}):{' '}
                        <span className="tutar">{paraGoster(t.toplam)} TL</span>
                      </li>
                    ))}
                  </ul>
                )}
              </Alert>
            )}
          </div>

          <div className="grid gap-6 lg:grid-cols-2 lg:items-start">
            <HatirlatmaKarti />

            <Kart baslik="Son hareketler">
              <ResponsiveTable<HareketSatiri>
                etiket="Son hareketler"
                columns={HAREKET_KOLONLARI}
                satirlar={ozet.son_hareketler.map((h, sira) => ({ ...h, sira }))}
                satirAnahtari={(h) => String(h.sira)}
                bos={
                  <EmptyState
                    baslik="Henüz hareket yok"
                    aciklama="Onaylanan fatura, tahsilat ya da ödeme kayıtları burada listelenir."
                    eylem={
                      <Link href="/fatura/yeni" className={FOOTER_LINK}>
                        Yeni fatura oluştur
                      </Link>
                    }
                  />
                }
              />
            </Kart>
          </div>

          <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-3">
            <Kart
              baslik="Alacaklar"
              footer={
                <Link href="/cariler" className={FOOTER_LINK}>
                  Cari listesine git
                </Link>
              }
            >
              <CariGrupIcerigi grup={ozet.cari.alacaklar} />
            </Kart>

            <Kart
              baslik="Borçlar"
              footer={
                <Link href="/cariler" className={FOOTER_LINK}>
                  Cari listesine git
                </Link>
              }
            >
              <CariGrupIcerigi grup={ozet.cari.borclar} />
            </Kart>

            <Kart
              baslik="Kasa / Banka"
              footer={
                <Link href="/kasa" className={FOOTER_LINK}>
                  Kasa ve bankaya git
                </Link>
              }
            >
              {ozet.kasa.toplamlar.length > 0 && (
                <div className="mb-3 flex flex-col gap-1">
                  {ozet.kasa.toplamlar.map((t) => (
                    <div key={t.para_birimi} className="flex items-center justify-between gap-4 text-base">
                      <span className="text-ink-700">Toplam ({t.para_birimi})</span>
                      <span className="tutar text-2xl font-bold text-ink-900">
                        {paraGoster(t.toplam)} {t.para_birimi}
                      </span>
                    </div>
                  ))}
                </div>
              )}
              {ozet.kasa.hesaplar.length === 0 ? (
                <p className="text-base text-ink-600">Henüz hesap yok</p>
              ) : (
                <ul className="divide-y divide-kenar">
                  {ozet.kasa.hesaplar.map((h) => (
                    <li key={h.hesap_id} className={LISTE_SATIRI}>
                      <span className="min-w-0 break-words text-ink-900">
                        {h.ad} <span className="text-sm text-ink-600">({h.tip === 'kasa' ? 'Kasa' : 'Banka'})</span>
                      </span>
                      <span className="tutar shrink-0 whitespace-nowrap font-semibold text-ink-900">
                        {paraGoster(h.bakiye)} {h.para_birimi}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Kart>

            <Kart
              baslik="Stok"
              footer={
                <Link href="/stok" className={FOOTER_LINK}>
                  Stok listesine git
                </Link>
              }
            >
              {ozet.stok.negatif_adet > 0 ? (
                <div className="flex flex-col gap-3">
                  <Alert tonu="hata">{ozet.stok.negatif_adet} üründe negatif stok var.</Alert>
                  <ul className="divide-y divide-kenar">
                    {ozet.stok.negatifler.map((u) => (
                      <li key={u.urun_id} className={LISTE_SATIRI}>
                        <span className="min-w-0 break-words text-ink-900">
                          <span className="font-mono text-sm text-ink-600">{u.kod}</span> {u.ad}
                        </span>
                        <span className="tutar shrink-0 whitespace-nowrap font-semibold text-danger-700">
                          {paraGoster(u.bakiye)}
                        </span>
                      </li>
                    ))}
                  </ul>
                  {ozet.stok.negatif_adet > ozet.stok.negatifler.length && (
                    <p className="text-sm text-ink-600">İlk {ozet.stok.negatifler.length} ürün gösteriliyor.</p>
                  )}
                </div>
              ) : (
                <Alert tonu="basari">Negatif bakiyeli ürün yok.</Alert>
              )}
            </Kart>

            <Kart
              baslik="Muhasebe"
              footer={
                <Link href="/muhasebe" className={FOOTER_LINK}>
                  Muhasebeye git
                </Link>
              }
            >
              {!ozet.muhasebe.aktif ? (
                <Alert tonu="bilgi">Muhasebe henüz başlatılmadı.</Alert>
              ) : ozet.muhasebe.bekleyen_fatura_adet > 0 ? (
                <Alert tonu="uyari">{ozet.muhasebe.bekleyen_fatura_adet} onaylı fatura muhasebeleştirilmedi.</Alert>
              ) : (
                <Alert tonu="basari">Tüm onaylı faturalar muhasebeleştirildi.</Alert>
              )}
            </Kart>

            <div className="md:col-span-2 xl:col-span-3">
              <Kart baslik={`Faturalar: ${ayEtiketi(ozet.faturalar.bu_ay.baslangic)}`}>
                <ResponsiveTable<FaturaSatiri>
                  etiket={`Faturalar: ${ayEtiketi(ozet.faturalar.bu_ay.baslangic)} ve geçen ay karşılaştırması`}
                  columns={FATURA_KOLONLARI}
                  satirlar={faturaSatirlari(ozet.faturalar.bu_ay, ozet.faturalar.gecen_ay)}
                  satirAnahtari={(s) => s.anahtar}
                />
                <p className="mt-3 text-sm text-ink-600">
                  Yalnızca onaylı faturalar. Değişim, geçen aya göre yüzde olarak gösterilir.
                </p>
                <div className="mt-4 border-t border-kenar pt-4">
                  <Link href="/fatura" className={FOOTER_LINK}>
                    Faturalara git
                  </Link>
                </div>
              </Kart>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
