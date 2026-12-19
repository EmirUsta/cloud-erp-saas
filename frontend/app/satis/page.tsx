'use client';

import { Suspense, useCallback, useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from 'react';
import { useRouter } from 'next/navigation';
import { Search } from 'lucide-react';
import {
  Alert,
  Button,
  Card,
  EmptyState,
  Field,
  Input,
  Modal,
  OnayPaneli,
  PageHeader,
  Select,
  Skeleton,
  useToast,
} from '@/components/ui';
import { depoEtiket, type Depo } from '@/lib/stok';
import {
  BIRIM_MILI,
  barkodIle,
  depolariGetir,
  fisGonder,
  istekImzasi,
  kurusCevir,
  miktarGonderim,
  odemeHesapla,
  ondalikMetin,
  PerakendeHatasi,
  sepetToplamKurus,
  tlMetin,
  urunAra,
  yeniIstemciId,
  type OdemeTipi,
  type PerakendeUrun,
  type SepetSatiri,
} from '@/lib/perakende';
import { useYukleme } from '@/lib/useYukleme';
import { OdemeAlani } from './_bilesenler/OdemeAlani';
import { SepetListesi } from './_bilesenler/SepetListesi';

const DEPO_ANAHTARI = 'satis.depoId';
const LG_SORGUSU = '(min-width: 1024px)';

function useLgEkran(): boolean {
  return useSyncExternalStore(
    (geriCagir) => {
      const medya = window.matchMedia(LG_SORGUSU);
      medya.addEventListener('change', geriCagir);
      return () => medya.removeEventListener('change', geriCagir);
    },
    () => window.matchMedia(LG_SORGUSU).matches,
    () => false
  );
}

function depoSecimiOku(): string | null {
  try {
    return sessionStorage.getItem(DEPO_ANAHTARI);
  } catch {
    return null;
  }
}

function depoSecimiYaz(depoId: string): void {
  try {
    sessionStorage.setItem(DEPO_ANAHTARI, depoId);
  } catch {
    return;
  }
}

function hataMetni(hata: unknown, varsayilan: string): string {
  return hata instanceof Error ? hata.message : varsayilan;
}

interface KaydetHatasi {
  mesaj: string;
  tekrarDene: boolean;
}

export default function HizliSatisSayfasi() {
  return (
    <Suspense fallback={<Skeleton varyant="kart" adet={2} etiket="Hızlı Satış yükleniyor" />}>
      <HizliSatis />
    </Suspense>
  );
}

function HizliSatis() {
  const router = useRouter();
  const { goster } = useToast();
  const lgEkran = useLgEkran();
  const barkodRef = useRef<HTMLInputElement>(null);
  const nakitRef = useRef<HTMLInputElement>(null);
  const bekleyen = useRef<{ id: string; imza: string } | null>(null);

  const [depolar, setDepolar] = useState<Depo[] | null>(null);
  const [depoHata, setDepoHata] = useState<string | null>(null);
  const [depoSecimi, setDepoSecimi] = useState('');
  const [sepet, setSepet] = useState<SepetSatiri[]>([]);
  const [kod, setKod] = useState('');
  const [aramaSonuclari, setAramaSonuclari] = useState<PerakendeUrun[]>([]);
  const [aramaMesaji, setAramaMesaji] = useState<string | null>(null);
  const [aramaYukleniyor, setAramaYukleniyor] = useState(false);
  const [odemeTipi, setOdemeTipi] = useState<OdemeTipi>('nakit');
  const [nakitMetin, setNakitMetin] = useState<string | null>(null);
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [kaydetHata, setKaydetHata] = useState<KaydetHatasi | null>(null);
  const [odemeAcik, setOdemeAcik] = useState(false);
  const [temizleOnayi, setTemizleOnayi] = useState(false);
  const [odakSayaci, setOdakSayaci] = useState(0);

  const depoYukle = useCallback(async () => {
    try {
      const liste = await depolariGetir();
      setDepoHata(null);
      setDepolar(liste);
      const kayitli = depoSecimiOku();
      if (kayitli && liste.some((depo) => depo.id === kayitli)) setDepoSecimi(kayitli);
    } catch (hata) {
      setDepoHata(hataMetni(hata, 'Depolar yüklenemedi'));
    }
  }, []);
  const depoYenile = useYukleme(depoYukle);

  const aktifDepo = depolar?.find((depo) => depo.id === depoSecimi) ?? depolar?.find((depo) => depo.varsayilan) ?? depolar?.[0];
  const depoId = aktifDepo?.id ?? '';

  const toplam = sepetToplamKurus(sepet);
  const odeme = odemeHesapla(odemeTipi, toplam, nakitMetin);

  const hazir = depolar !== null && depolar.length > 0;

  useEffect(() => {
    barkodRef.current?.focus();
  }, [odakSayaci, hazir]);

  useEffect(() => {
    function tusBasildi(olay: KeyboardEvent) {
      if (olay.defaultPrevented || document.querySelector('dialog[open]')) return;
      if (olay.key === 'F2') {
        olay.preventDefault();
        if (sepet.length === 0) return;
        if (window.matchMedia(LG_SORGUSU).matches) nakitRef.current?.focus();
        else setOdemeAcik(true);
      } else if (olay.key === 'F4') {
        olay.preventDefault();
        if (sepet.length > 0) setTemizleOnayi(true);
      } else if (olay.key === 'Escape') {
        setOdakSayaci((n) => n + 1);
      }
    }
    window.addEventListener('keydown', tusBasildi);
    return () => window.removeEventListener('keydown', tusBasildi);
  });

  function depoSec(depoIdYeni: string) {
    setDepoSecimi(depoIdYeni);
    depoSecimiYaz(depoIdYeni);
  }

  function odemeTipiDegistir(tip: OdemeTipi) {
    setOdemeTipi(tip);
    setNakitMetin(null);
  }

  function sepeteEkle(urun: PerakendeUrun) {
    setSepet((onceki) => {
      if (onceki.some((satir) => satir.urun.id === urun.id)) {
        return onceki.map((satir) =>
          satir.urun.id === urun.id ? { ...satir, miktarMili: satir.miktarMili + BIRIM_MILI } : satir
        );
      }
      return [...onceki, { urun, miktarMili: BIRIM_MILI }];
    });
    setAramaSonuclari([]);
    setAramaMesaji(null);
  }

  function miktarAyarla(urunId: string, yeniMili: number) {
    setSepet((onceki) =>
      onceki.map((satir) => (satir.urun.id === urunId ? { ...satir, miktarMili: yeniMili } : satir))
    );
  }

  function urunSil(urunId: string) {
    setSepet((onceki) => onceki.filter((satir) => satir.urun.id !== urunId));
  }

  function sepetiSifirla() {
    setSepet([]);
    setKod('');
    setAramaSonuclari([]);
    setAramaMesaji(null);
    setNakitMetin(null);
    setKaydetHata(null);
    bekleyen.current = null;
  }

  async function kodGonder(olay: FormEvent<HTMLFormElement>) {
    olay.preventDefault();
    const aranan = kod.trim();
    if (!aranan) return;
    setAramaYukleniyor(true);
    setAramaMesaji(null);
    setAramaSonuclari([]);
    try {
      const urun = await barkodIle(aranan);
      if (urun) {
        if (urun.aktif) {
          sepeteEkle(urun);
          setKod((onceki) => (onceki.trim() === aranan ? '' : onceki));
          setOdakSayaci((n) => n + 1);
        } else {
          setAramaMesaji(`${urun.ad} satışa kapalı (pasif ürün).`);
        }
      } else {
        const liste = await urunAra(aranan);
        setAramaSonuclari(liste);
        if (liste.length === 0) setAramaMesaji(`"${aranan}" için ürün bulunamadı.`);
      }
    } catch (hata) {
      setAramaMesaji(hataMetni(hata, 'Ürün aranamadı'));
    } finally {
      setAramaYukleniyor(false);
    }
  }

  async function satisiTamamla() {
    if (kaydediliyor || !depoId || sepet.length === 0 || !odeme.gecerli) return;
    const imza = istekImzasi(depoId, sepet, odeme);
    const onceki = bekleyen.current;
    const kayit = onceki && onceki.imza === imza ? onceki : { id: yeniIstemciId(), imza };
    bekleyen.current = kayit;

    setKaydediliyor(true);
    setKaydetHata(null);
    try {
      const { fis } = await fisGonder({
        istemci_id: kayit.id,
        depo_id: depoId,
        satirlar: sepet.map((satir) => ({ urun_id: satir.urun.id, miktar: miktarGonderim(satir.miktarMili) })),
        odeme: { nakit: ondalikMetin(odeme.nakit), kart: ondalikMetin(odeme.kart) },
      });
      const paraUstu = kurusCevir(fis.para_ustu);
      sepetiSifirla();
      setOdemeAcik(false);
      goster({
        tonu: 'basari',
        mesaj: `Satış tamamlandı. Fiş no: ${fis.no}${paraUstu > 0 ? `. Para üstü: ${tlMetin(paraUstu)}` : ''}`,
      });
      setOdakSayaci((n) => n + 1);
    } catch (hata) {
      if (hata instanceof PerakendeHatasi && hata.durum < 500) {
        bekleyen.current = null;
        setKaydetHata({ mesaj: hata.message, tekrarDene: false });
      } else if (hata instanceof PerakendeHatasi) {
        setKaydetHata({ mesaj: `${hata.message} Aynı satış "Tekrar dene" ile yeniden gönderilebilir.`, tekrarDene: true });
      } else {
        setKaydetHata({
          mesaj: 'Bağlantı kurulamadı. Satış kaydedilmiş olabilir; "Tekrar dene" aynı satışı güvenle yeniden gönderir.',
          tekrarDene: true,
        });
      }
    } finally {
      setKaydediliyor(false);
    }
  }

  function sepetiTemizle() {
    sepetiSifirla();
    setTemizleOnayi(false);
    setOdakSayaci((n) => n + 1);
  }

  const kaydetUyarisi = kaydetHata && (
    <Alert
      tonu="hata"
      baslik="Satış kaydedilmedi"
      eylem={
        kaydetHata.tekrarDene ? (
          <Button variant="ikincil" boyut="sm" onClick={satisiTamamla}>
            Tekrar dene
          </Button>
        ) : undefined
      }
    >
      {kaydetHata.mesaj}
    </Alert>
  );

  const odemeIcerigi = (
    <OdemeAlani
      tip={odemeTipi}
      onTip={odemeTipiDegistir}
      toplam={toplam}
      nakitMetin={nakitMetin}
      onNakitMetin={setNakitMetin}
      odeme={odeme}
      nakitRef={nakitRef}
    />
  );

  const tamamlaDevredisi = kaydediliyor || !depoId || sepet.length === 0 || !odeme.gecerli;

  function icerik() {
    if (depolar === null) {
      return depoHata ? (
        <Alert
          tonu="hata"
          eylem={
            <Button variant="ikincil" boyut="sm" onClick={depoYenile}>
              Yeniden dene
            </Button>
          }
        >
          {depoHata}
        </Alert>
      ) : (
        <Skeleton varyant="kart" adet={1} etiket="Depolar yükleniyor" />
      );
    }

    if (depolar.length === 0) {
      return (
        <Card>
          <EmptyState
            baslik="Satış için depo gerekli"
            aciklama="Hızlı satış yapmadan önce stok ekranından en az bir depo ekleyin."
            eylem={
              <Button variant="ikincil" onClick={() => router.push('/stok')}>
                Stok ekranına git
              </Button>
            }
          />
        </Card>
      );
    }

    return (
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_24rem] lg:items-start">
        <div className="flex min-w-0 flex-col gap-6">
          {depolar.length > 1 && (
            <Field etiket="Depo" className="sm:max-w-xs">
              <Select value={depoId} onChange={(olay) => depoSec(olay.target.value)}>
                {depolar.map((depo) => (
                  <option key={depo.id} value={depo.id}>
                    {depoEtiket(depo)}
                  </option>
                ))}
              </Select>
            </Field>
          )}

          <Card baslik="Ürün ekle">
            <form onSubmit={kodGonder} className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="min-w-0 flex-1">
                <Field etiket="Barkod veya ürün adı" ipucu="Barkodu okutun ya da ürün adını yazıp Enter'a basın.">
                  <Input
                    ref={barkodRef}
                    value={kod}
                    onChange={(olay) => setKod(olay.target.value)}
                    autoComplete="off"
                    autoCapitalize="off"
                    spellCheck={false}
                    enterKeyHint="search"
                  />
                </Field>
              </div>
              <Button type="submit" variant="ikincil" ikon={Search} yukleniyor={aramaYukleniyor} className="sm:shrink-0">
                Ara
              </Button>
            </form>

            {aramaMesaji && (
              <div className="mt-4">
                <Alert tonu="uyari">{aramaMesaji}</Alert>
              </div>
            )}

            {aramaSonuclari.length > 0 && (
              <ul aria-label="Arama sonuçları" className="mt-4 flex flex-col gap-2">
                {aramaSonuclari.map((urun) => (
                  <li key={urun.id}>
                    <Button variant="ikincil" tamGenislik onClick={() => sepeteEkle(urun)}>
                      <span className="flex w-full items-center justify-between gap-3">
                        <span className="min-w-0 break-words text-start">{urun.ad}</span>
                        <span className="tutar shrink-0">{tlMetin(kurusCevir(urun.satis_fiyati))}</span>
                      </span>
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card
            baslik="Sepet"
            aciklama={sepet.length > 0 ? `${sepet.length} ürün kalemi` : undefined}
            eylem={
              sepet.length > 0 ? (
                <Button variant="hayalet" boyut="sm" onClick={() => setTemizleOnayi(true)}>
                  Sepeti temizle
                </Button>
              ) : undefined
            }
          >
            {sepet.length === 0 ? (
              <EmptyState
                baslik="Sepet boş"
                aciklama="Okutulan ürünler burada listelenir."
                eylem={
                  <Button variant="ikincil" onClick={() => setOdakSayaci((n) => n + 1)}>
                    Ürün ara
                  </Button>
                }
              />
            ) : (
              <SepetListesi sepet={sepet} onMiktar={miktarAyarla} onSil={urunSil} />
            )}
          </Card>
        </div>

        {lgEkran && (
          <aside className="lg:sticky lg:top-6">
            <Card baslik="Ödeme">
              <div className="flex flex-col gap-5">
                <div className="flex flex-col items-end gap-1">
                  <span className="text-base font-medium text-ink-700">Genel toplam (KDV dahil)</span>
                  <span className="tutar text-4xl font-bold text-ink-900">{tlMetin(toplam)}</span>
                </div>
                {odemeIcerigi}
                {kaydetUyarisi}
                <Button tamGenislik boyut="lg" yukleniyor={kaydediliyor} disabled={tamamlaDevredisi} onClick={satisiTamamla}>
                  Satışı tamamla
                </Button>
              </div>
            </Card>
          </aside>
        )}
      </div>
    );
  }

  return (
    <>
      <PageHeader
        baslik="Hızlı Satış"
        aciklama="Barkod okutun ya da ürün adını yazın, ardından ödemeyi alın."
        eylemler={
          <>
            <Button variant="hayalet" onClick={() => router.push('/satis/fisler')}>
              Fişler
            </Button>
            <Button variant="ikincil" onClick={() => router.push('/satis/gun-sonu')}>
              Gün sonu
            </Button>
          </>
        }
      />

      <p className="hidden text-sm text-ink-600 lg:block">
        Kısayollar: <kbd className="rounded border border-ink-300 px-1.5 font-semibold">F2</kbd> ödeme ·{' '}
        <kbd className="rounded border border-ink-300 px-1.5 font-semibold">F4</kbd> sepeti temizle ·{' '}
        <kbd className="rounded border border-ink-300 px-1.5 font-semibold">Esc</kbd> barkod alanı
      </p>

      <div className="pb-44 lg:pb-0">{icerik()}</div>

      {!lgEkran && depolar && depolar.length > 0 && (
        <>
          <div className="fixed inset-x-0 bottom-[calc(4rem+env(safe-area-inset-bottom))] z-30 flex items-center gap-4 border-t border-kenar bg-yuzey px-4 py-3 shadow-lg">
            <div className="flex min-w-0 flex-1 flex-col">
              <span className="text-sm text-ink-700">Toplam (KDV dahil)</span>
              <span className="tutar truncate text-2xl font-bold text-ink-900">{tlMetin(toplam)}</span>
            </div>
            <Button boyut="lg" onClick={() => setOdemeAcik(true)} disabled={sepet.length === 0}>
              Ödeme
            </Button>
          </div>
          <Modal
            acik={odemeAcik}
            kapat={() => setOdemeAcik(false)}
            baslik="Ödeme"
            aciklama={`Toplam ${tlMetin(toplam)} (KDV dahil)`}
            altEylemler={
              <>
                <Button variant="ikincil" onClick={() => setOdemeAcik(false)}>
                  Vazgeç
                </Button>
                <Button yukleniyor={kaydediliyor} disabled={tamamlaDevredisi} onClick={satisiTamamla}>
                  Satışı tamamla
                </Button>
              </>
            }
          >
            <div className="flex flex-col gap-5">
              {odemeIcerigi}
              {kaydetUyarisi}
            </div>
          </Modal>
        </>
      )}

      {temizleOnayi && (
        <OnayPaneli
          baslik="Sepet temizlensin mi?"
          mesaj={`${sepet.length} kalem ürün sepetten çıkarılacak. Bu işlem geri alınamaz.`}
          onayMetni="Sepeti temizle"
          tehlikeli
          onOnay={sepetiTemizle}
          onVazgec={() => setTemizleOnayi(false)}
        />
      )}
    </>
  );
}
