'use client';

import { FormEvent, Suspense, useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { ArrowLeft, Ban, CircleCheck, Download, Mail, MessageCircle, Send, Share2, Trash2 } from 'lucide-react';
import { apiCall, hasSession, getErrorMessage } from '@/lib/api';
import {
  BelgePdfHatasi,
  WHATSAPP_EK_METNI,
  belgePdfAl,
  belgeyiPaylas,
  dosyaIndir,
  firmaBilgileriBaglantisi,
  whatsappBaglantisi,
} from '@/lib/belgePaylas';
import { useTenantView } from '@/lib/tenantView';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Input,
  Modal,
  OnayPaneli,
  PageHeader,
  ResponsiveTable,
  Skeleton,
  Textarea,
  type TabloKolonu,
} from '@/components/ui';
import {
  Fatura,
  FaturaSatir,
  KUR_KAYNAK_ETIKET,
  ONAYDA_HESAPLANACAK,
  TarafBilgi,
  TIP_ETIKET,
  kurMetin,
  karsiTaraf,
  paraMetin,
} from '@/lib/fatura';
import {
  EPOSTA_KUYRUK_METNI,
  FaturaGonderim,
  GONDERIM_DURUM_ETIKET,
  GonderimGirdi,
  boyutMetin,
  eEpostaGecerli,
  varsayilanKonu,
  varsayilanMesaj,
  zamanMetin,
} from '@/lib/faturaBelge';
import { STOPAJ_TURLERI } from '@/lib/beyan';
import {
  EfaturaGonderim,
  efaturaDurumEtiket,
  efaturaGonder,
  efaturaGonderimleri,
  efaturaSonucMetni,
  sonEfaturaGonderimi,
} from '@/lib/efatura';
import { tarihMetin } from '@/lib/bicim';

type Eylem = 'onayla' | 'sil' | 'iptal' | 'efatura';

const YOKLAMA_ARALIGI_MS = 3000;
const YOKLAMA_EN_COK = 10;

async function gonderimListesi(faturaId: string): Promise<FaturaGonderim[]> {
  const response = await apiCall(`/api/fatura/${faturaId}/gonderimler`);
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Gönderim geçmişi yüklenemedi'));
  }
  return (await response.json()) as FaturaGonderim[];
}

function stopajEtiketi(kod: string): string {
  return STOPAJ_TURLERI.find((t) => t.kod === kod)?.etiket ?? kod;
}

function tlDeger(v: string | null, isaret = ''): string {
  return v === null ? ONAYDA_HESAPLANACAK : `${isaret}${paraMetin(v)} TL`;
}

function faturaPaylasMetni(f: Fatura, unvan: string | null): string {
  const noMetin = f.no ? `${f.no} numaralı ` : '';
  return `Sayın ${unvan ?? 'Yetkili'}, ${noMetin}${paraMetin(f.genel_toplam)} ${f.para_birimi} tutarlı faturanız ektedir.`;
}

function adresMetni(bilgi: TarafBilgi | null): string {
  if (!bilgi) return '';
  return [bilgi.adres, bilgi.ilce, bilgi.il, bilgi.posta_kodu].filter(Boolean).join(' ');
}

const ONAY_METIN: Record<Eylem, string> = {
  onayla: 'Fatura onaylansın mı? Onaylandıktan sonra düzenlenemez.',
  sil: 'Taslak fatura kalıcı olarak silinsin mi?',
  iptal: 'Onaylı fatura iptal edilsin mi?',
  efatura: 'Fatura e-Fatura / e-Arşiv olarak gönderilsin mi?',
};

function Alan({ etiket, children }: { etiket: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <dt className="text-sm text-ink-600">{etiket}</dt>
      <dd className="break-words text-base font-medium text-ink-900">{children}</dd>
    </div>
  );
}

function ToplamSatiri({ etiket, deger, vurgu = false }: { etiket: string; deger: string; vurgu?: boolean }) {
  return (
    <div
      className={
        vurgu
          ? 'flex items-baseline justify-between gap-4 border-t border-kenar pt-3 text-xl text-ink-900'
          : 'flex items-baseline justify-between gap-4 text-base text-ink-700'
      }
    >
      <dt>{etiket}</dt>
      <dd className={vurgu ? 'tutar font-bold' : 'tutar font-medium text-ink-900'}>{deger}</dd>
    </div>
  );
}

function TarafBlok({ etiket, bilgi }: { etiket: string; bilgi: TarafBilgi | null }) {
  const adres = adresMetni(bilgi);
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <h3 className="text-sm font-medium text-ink-600">{etiket}</h3>
      <p className="break-words text-base font-semibold text-ink-900">{bilgi?.unvan ?? '-'}</p>
      {bilgi?.vergi_no && <p className="text-sm text-ink-700">Vergi no: {bilgi.vergi_no}</p>}
      {bilgi?.vergi_dairesi && <p className="text-sm text-ink-700">Vergi dairesi: {bilgi.vergi_dairesi}</p>}
      {adres && <p className="text-sm text-ink-700">{adres}</p>}
    </div>
  );
}

const GONDERIM_KOLONLARI: TabloKolonu<FaturaGonderim>[] = [
  { anahtar: 'zaman', baslik: 'Tarih', hucre: (g) => zamanMetin(g.zaman), mobilde: 'alt' },
  { anahtar: 'alici', baslik: 'Alıcı', hucre: (g) => g.alici, mobilde: 'baslik' },
  { anahtar: 'konu', baslik: 'Konu', hucre: (g) => g.konu },
  { anahtar: 'ek', baslik: 'Ek', hucre: (g) => `${g.ek_adi} (${boyutMetin(g.ek_boyutu)})` },
  {
    anahtar: 'durum',
    baslik: 'Durum',
    mobilde: 'ust-sag',
    hucre: (g) => (
      <span
        className={
          g.durum === 'gonderildi'
            ? 'text-success-700'
            : g.durum === 'hata'
              ? 'text-danger-700'
              : 'text-ink-700'
        }
      >
        {GONDERIM_DURUM_ETIKET[g.durum]}
        {g.hata && <span className="block text-xs text-danger-700">{g.hata}</span>}
      </span>
    ),
  },
];

function FaturaDetay() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [fatura, setFatura] = useState<Fatura | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState('');
  const [bekleyen, setBekleyen] = useState<Eylem | null>(null);
  const tenantView = useTenantView();
  const [cariEmail, setCariEmail] = useState('');
  const [gonderimler, setGonderimler] = useState<FaturaGonderim[]>([]);
  const [pdfIndiriliyor, setPdfIndiriliyor] = useState(false);
  const [epostaAcik, setEpostaAcik] = useState(false);
  const [epostaForm, setEpostaForm] = useState<GonderimGirdi>({ alici_email: '', konu: '', mesaj: '' });
  const [epostaGonderiliyor, setEpostaGonderiliyor] = useState(false);
  const [epostaAlanHatasi, setEpostaAlanHatasi] = useState('');
  const [epostaHata, setEpostaHata] = useState('');
  const [bilgi, setBilgi] = useState('');
  const [efaturaGonderimler, setEfaturaGonderimler] = useState<EfaturaGonderim[]>([]);
  const [efaturaGonderiliyor, setEfaturaGonderiliyor] = useState(false);
  const [efaturaSonuc, setEfaturaSonuc] = useState<{ tur: 'basari' | 'hata'; metin: string } | null>(null);
  const [yoklamaSayisi, setYoklamaSayisi] = useState(0);
  const [belgeHata, setBelgeHata] = useState<{ metin: string; firmaEksik: boolean } | null>(null);
  const [paylasiliyor, setPaylasiliyor] = useState(false);
  const [paylasDosyasi, setPaylasDosyasi] = useState<File | null>(null);
  const belgeHataRef = useRef<HTMLDivElement>(null);
  const dovizli = fatura !== null && fatura.para_birimi !== 'TRY';
  const sonEfatura = sonEfaturaGonderimi(efaturaGonderimler);
  const stopajVar = fatura !== null && parseFloat(fatura.stopaj_toplam) !== 0;
  const kuyrukta =
    gonderimler.some((g) => g.durum === 'kuyrukta') ||
    efaturaGonderimler.some((g) => g.durum === 'kuyrukta' || g.durum === 'gonderiliyor');

  useEffect(() => {
    if (belgeHata) belgeHataRef.current?.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }, [belgeHata]);

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    async function yukle() {
      try {
        const response = await apiCall(`/api/fatura/${id}`);
        if (!response.ok) {
          throw new Error(await getErrorMessage(response, 'Fatura yüklenemedi'));
        }
        const f = (await response.json()) as Fatura;
        setFatura(f);
        setCariEmail(karsiTaraf(f)?.email ?? '');
        setGonderimler(await gonderimListesi(id));
        setEfaturaGonderimler(await efaturaGonderimleri(id).catch(() => []));
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Fatura yüklenemedi');
      } finally {
        setIsLoading(false);
      }
    }
    yukle();
  }, [id, router]);

  const gonderimleriYenile = useCallback(async () => {
    const [epostaListesi, efaturaListesi] = await Promise.all([
      gonderimListesi(id),
      efaturaGonderimleri(id).catch(() => null),
    ]);
    setGonderimler(epostaListesi);
    if (efaturaListesi) setEfaturaGonderimler(efaturaListesi);
  }, [id]);

  useEffect(() => {
    if (!kuyrukta || yoklamaSayisi >= YOKLAMA_EN_COK) return;
    const zamanlayici = setTimeout(() => {
      gonderimleriYenile()
        .catch(() => undefined)
        .finally(() => setYoklamaSayisi((sayi) => sayi + 1));
    }, YOKLAMA_ARALIGI_MS);
    return () => clearTimeout(zamanlayici);
  }, [kuyrukta, yoklamaSayisi, gonderimleriYenile]);

  async function uygula(eylem: Exclude<Eylem, 'efatura'>) {
    setIsBusy(true);
    setError('');
    try {
      const response =
        eylem === 'sil'
          ? await apiCall(`/api/fatura/${id}`, { method: 'DELETE' })
          : await apiCall(`/api/fatura/${id}/${eylem}`, { method: 'POST' });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'İşlem başarısız'));
      }
      if (eylem === 'sil') {
        router.push('/fatura');
        return;
      }
      setFatura((await response.json()) as Fatura);
      setBekleyen(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem başarısız');
      setBekleyen(null);
    } finally {
      setIsBusy(false);
    }
  }

  function belgeHatasiGoster(err: unknown) {
    if (err instanceof BelgePdfHatasi) {
      setBelgeHata({ metin: err.message, firmaEksik: err.firmaProfiliEksik });
      return;
    }
    setBelgeHata({ metin: err instanceof Error ? err.message : 'PDF oluşturulamadı', firmaEksik: false });
  }

  async function pdfIndir() {
    setPdfIndiriliyor(true);
    setBelgeHata(null);
    try {
      const dosya = await belgePdfAl(`/api/fatura/${id}/pdf`, `fatura-${id}.pdf`);
      dosyaIndir(dosya, dosya.name);
    } catch (err) {
      belgeHatasiGoster(err);
    } finally {
      setPdfIndiriliyor(false);
    }
  }

  async function paylas() {
    if (!fatura) return;
    setPaylasiliyor(true);
    setBelgeHata(null);
    try {
      const dosya = await belgePdfAl(`/api/fatura/${id}/pdf`, `fatura-${id}.pdf`);
      const sonuc = await belgeyiPaylas({
        dosya,
        baslik: `Fatura ${fatura.no ?? ''}`.trim(),
        metin: faturaPaylasMetni(fatura, karsiTaraf(fatura)?.unvan ?? null),
      });
      if (sonuc === 'desteklenmiyor') setPaylasDosyasi(dosya);
    } catch (err) {
      belgeHatasiGoster(err);
    } finally {
      setPaylasiliyor(false);
    }
  }

  async function efaturaGonderOnayli() {
    setBekleyen(null);
    setEfaturaGonderiliyor(true);
    setEfaturaSonuc(null);
    try {
      const kayit = await efaturaGonder(id);
      setEfaturaGonderimler((onceki) => [...onceki, kayit]);
      setEfaturaSonuc({ tur: 'basari', metin: efaturaSonucMetni(kayit) });
      setYoklamaSayisi(0);
    } catch (err) {
      setEfaturaSonuc({ tur: 'hata', metin: err instanceof Error ? err.message : 'e-Fatura gönderilemedi' });
    } finally {
      setEfaturaGonderiliyor(false);
    }
  }

  function epostaAc() {
    if (!fatura) return;
    setEpostaForm({
      alici_email: cariEmail,
      konu: varsayilanKonu(fatura.tip, fatura.no),
      mesaj: varsayilanMesaj(),
    });
    setEpostaAlanHatasi('');
    setEpostaHata('');
    setBilgi('');
    setEpostaAcik(true);
  }

  async function epostaGonder(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!eEpostaGecerli(epostaForm.alici_email)) {
      setEpostaAlanHatasi('Geçerli bir e-posta adresi girin');
      return;
    }
    setEpostaAlanHatasi('');
    setEpostaGonderiliyor(true);
    setEpostaHata('');
    try {
      const response = await apiCall(`/api/fatura/${id}/gonder`, {
        method: 'POST',
        body: JSON.stringify({
          alici_email: epostaForm.alici_email.trim(),
          konu: epostaForm.konu.trim() || null,
          mesaj: epostaForm.mesaj.trim() || null,
        }),
      });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'E-posta gönderilemedi'));
      }
      const kayit = (await response.json()) as FaturaGonderim;
      setGonderimler(await gonderimListesi(id));
      if (kayit.durum === 'hata') {
        setEpostaHata(kayit.hata ?? 'E-posta gönderilemedi');
      } else {
        setEpostaAcik(false);
        setBilgi(`${EPOSTA_KUYRUK_METNI}: ${kayit.alici}`);
        setYoklamaSayisi(0);
      }
    } catch (err) {
      setEpostaHata(err instanceof Error ? err.message : 'E-posta gönderilemedi');
    } finally {
      setEpostaGonderiliyor(false);
    }
  }

  const eylemGrubu = fatura ? (
    <div className="grid grid-cols-2 gap-3 sm:flex sm:flex-wrap sm:justify-end">
      {!tenantView && fatura.durum === 'taslak' && (
        <Button variant="birincil" ikon={CircleCheck} onClick={() => setBekleyen('onayla')} disabled={isBusy}>
          Onayla
        </Button>
      )}
      {!tenantView && fatura.durum === 'onayli' && (
        <Button
          variant="birincil"
          ikon={Send}
          className="col-span-2 sm:col-span-1"
          yukleniyor={efaturaGonderiliyor}
          onClick={() => {
            setEfaturaSonuc(null);
            setBekleyen('efatura');
          }}
          disabled={isBusy || efaturaGonderiliyor}
        >
          {efaturaGonderiliyor ? 'Gönderiliyor...' : 'e-Fatura / e-Arşiv gönder'}
        </Button>
      )}
      <Button variant="ikincil" ikon={Download} yukleniyor={pdfIndiriliyor} onClick={pdfIndir}>
        {pdfIndiriliyor ? 'Hazırlanıyor...' : 'PDF indir'}
      </Button>
      <Button
        variant="ikincil"
        ikon={Share2}
        yukleniyor={paylasiliyor}
        disabled={pdfIndiriliyor}
        onClick={paylas}
      >
        Paylaş
      </Button>
      {!tenantView && fatura.durum === 'onayli' && (
        <Button variant="ikincil" ikon={Mail} onClick={epostaAc} disabled={isBusy}>
          E-posta ile gönder
        </Button>
      )}
      {!tenantView && fatura.durum === 'taslak' && (
        <Button variant="tehlike" ikon={Trash2} onClick={() => setBekleyen('sil')} disabled={isBusy}>
          Sil
        </Button>
      )}
      {!tenantView && fatura.durum === 'onayli' && (
        <Button variant="tehlike" ikon={Ban} onClick={() => setBekleyen('iptal')} disabled={isBusy}>
          İptal Et
        </Button>
      )}
    </div>
  ) : undefined;

  const satirKolonlari: TabloKolonu<FaturaSatir>[] = [
    { anahtar: 'sira', baslik: '#', hucre: (s) => s.sira + 1, mobilde: 'gizle' },
    {
      anahtar: 'aciklama',
      baslik: 'Açıklama',
      mobilde: 'baslik',
      hucre: (s) => (
        <span className="block">
          {s.aciklama ?? '-'}
          {(s.istisna_kodu || s.tevkifat_kodu || s.stopaj_turu) && (
            <span className="mt-1 block text-xs text-ink-600">
              {s.istisna_kodu && <span className="block">İstisna: {s.istisna_kodu}</span>}
              {s.tevkifat_kodu && s.tevkifat_pay && s.tevkifat_payda && (
                <span className="block">
                  Tevkifat: {s.tevkifat_pay}/{s.tevkifat_payda} ({s.tevkifat_kodu})
                </span>
              )}
              {s.stopaj_turu && (
                <span className="block">
                  Stopaj: {stopajEtiketi(s.stopaj_turu)} %{Number(s.stopaj_orani)} ({paraMetin(s.stopaj_tutar)})
                </span>
              )}
            </span>
          )}
        </span>
      ),
    },
    {
      anahtar: 'miktar',
      baslik: 'Miktar',
      hizala: 'sag',
      mobilde: 'alt',
      hucre: (s) => `${parseFloat(s.miktar)} ${s.birim}`,
    },
    { anahtar: 'birim_fiyat', baslik: 'Birim fiyat', hizala: 'sag', hucre: (s) => paraMetin(s.birim_fiyat) },
    { anahtar: 'iskonto', baslik: 'İskonto', hizala: 'sag', hucre: (s) => paraMetin(s.iskonto_hesap) },
    { anahtar: 'matrah', baslik: 'Matrah', hizala: 'sag', hucre: (s) => paraMetin(s.matrah) },
    ...(dovizli
      ? [
          {
            anahtar: 'matrah_tl',
            baslik: 'Matrah (TL)',
            hizala: 'sag' as const,
            hucre: (s: FaturaSatir) => (s.matrah_tl !== null ? paraMetin(s.matrah_tl) : '-'),
          },
        ]
      : []),
    {
      anahtar: 'kdv',
      baslik: 'KDV',
      hizala: 'sag',
      hucre: (s) => `${paraMetin(s.kdv_tutar)} (%${s.kdv_orani})`,
    },
    {
      anahtar: 'tevkifat',
      baslik: 'Tevkifat',
      hizala: 'sag',
      hucre: (s) => (s.tevkifat_tutar && parseFloat(s.tevkifat_tutar) !== 0 ? paraMetin(s.tevkifat_tutar) : '-'),
    },
    {
      anahtar: 'toplam',
      baslik: 'Toplam',
      hizala: 'sag',
      mobilde: 'ust-sag',
      hucre: (s) => <span className="tutar">{paraMetin(s.toplam)}</span>,
    },
  ];

  const karsi = fatura ? karsiTaraf(fatura) : null;
  const efaturaBildirimi =
    efaturaSonuc?.tur === 'basari' && sonEfatura
      ? { tur: sonEfatura.durum === 'hata' ? ('hata' as const) : ('basari' as const), metin: efaturaSonucMetni(sonEfatura) }
      : efaturaSonuc;
  const yoklamaTukendi = kuyrukta && yoklamaSayisi >= YOKLAMA_EN_COK;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        baslik={fatura ? `${TIP_ETIKET[fatura.tip]} Faturası ${fatura.no ?? ''}`.trim() : 'Fatura'}
        aciklama={fatura ? <Badge durum={fatura.durum} /> : undefined}
        geri={
          <Link
            href="/fatura"
            className="inline-flex min-h-11 items-center gap-2 rounded-md font-semibold text-brand-700 hover:underline"
          >
            <ArrowLeft aria-hidden="true" className="size-5" />
            Faturalara dön
          </Link>
        }
        eylemler={eylemGrubu}
      />

      {belgeHata && (
        <div ref={belgeHataRef}>
          <Alert
            tonu="hata"
            eylem={
              belgeHata.firmaEksik ? (
                <Button variant="birincil" boyut="sm" href={firmaBilgileriBaglantisi(`/fatura/${id}`)}>
                  Firma bilgilerini gir
                </Button>
              ) : undefined
            }
          >
            {belgeHata.metin}
          </Alert>
        </div>
      )}
      {error && <Alert tonu="hata">{error}</Alert>}
      {tenantView && <Alert tonu="uyari">Salt okunur görünüm</Alert>}
      {bilgi && <Alert tonu="basari">{bilgi}</Alert>}
      {efaturaBildirimi && <Alert tonu={efaturaBildirimi.tur}>{efaturaBildirimi.metin}</Alert>}

      {isLoading ? (
        <Skeleton varyant="kart" adet={3} etiket="Fatura yükleniyor" />
      ) : (
        fatura && (
          <>
            <Card baslik="Fatura bilgileri">
              <dl className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
                <Alan etiket="Cari">{karsi?.unvan ?? '-'}</Alan>
                <Alan etiket="Tarih">{tarihMetin(fatura.tarih)}</Alan>
                <Alan etiket="Vade Tarihi">{fatura.vade_tarihi !== null ? tarihMetin(fatura.vade_tarihi) : '-'}</Alan>
                <Alan etiket="Açıklama">{fatura.aciklama ?? '-'}</Alan>
                {dovizli && (
                  <>
                    <Alan etiket="Para Birimi">{fatura.para_birimi}</Alan>
                    <Alan etiket="Kur">{fatura.kur !== null ? kurMetin(fatura.kur) : ONAYDA_HESAPLANACAK}</Alan>
                    <Alan etiket="Kur Kaynağı">
                      {fatura.kur_kaynak !== null ? KUR_KAYNAK_ETIKET[fatura.kur_kaynak] : ONAYDA_HESAPLANACAK}
                    </Alan>
                    <Alan etiket="Kur Tarihi">
                      {fatura.kur_tarihi !== null ? tarihMetin(fatura.kur_tarihi) : '-'}
                    </Alan>
                  </>
                )}
              </dl>
            </Card>

            <Card baslik="Taraflar">
              <div className="grid gap-6 sm:grid-cols-2">
                <TarafBlok etiket="Satıcı" bilgi={fatura.satici_bilgi} />
                <TarafBlok etiket="Alıcı" bilgi={fatura.alici_bilgi} />
              </div>
            </Card>

            <div className="grid gap-6 lg:grid-cols-3 lg:items-start">
              <div className="min-w-0 lg:col-span-2">
                <Card baslik="Satırlar">
                  <ResponsiveTable
                    etiket="Fatura satırları"
                    columns={satirKolonlari}
                    satirlar={fatura.satirlar}
                    satirAnahtari={(s) => s.id}
                  />
                </Card>
              </div>

              <div className="flex min-w-0 flex-col gap-6">
                <Card baslik="Toplamlar">
                  <dl className="flex flex-col gap-3">
                    <ToplamSatiri etiket="Matrah" deger={paraMetin(fatura.matrah)} />
                    <ToplamSatiri etiket="KDV" deger={paraMetin(fatura.kdv_toplam)} />
                    {parseFloat(fatura.tevkifat_toplam) !== 0 && (
                      <ToplamSatiri etiket="Tevkifat" deger={`-${paraMetin(fatura.tevkifat_toplam)}`} />
                    )}
                    {stopajVar && <ToplamSatiri etiket="Stopaj" deger={`-${paraMetin(fatura.stopaj_toplam)}`} />}
                    <ToplamSatiri
                      etiket={stopajVar ? 'Net ödenecek' : 'Genel Toplam'}
                      deger={`${paraMetin(fatura.genel_toplam)} ${fatura.para_birimi}`}
                      vurgu
                    />
                  </dl>

                  {dovizli && (
                    <div className="mt-5 flex flex-col gap-3 border-t border-kenar pt-5">
                      <p className="text-sm font-semibold text-ink-900">TL karşılığı</p>
                      <dl className="flex flex-col gap-3">
                        <ToplamSatiri etiket="Matrah" deger={tlDeger(fatura.matrah_tl)} />
                        <ToplamSatiri etiket="KDV" deger={tlDeger(fatura.kdv_toplam_tl)} />
                        {(fatura.tevkifat_toplam_tl === null || parseFloat(fatura.tevkifat_toplam_tl) !== 0) && (
                          <ToplamSatiri etiket="Tevkifat" deger={tlDeger(fatura.tevkifat_toplam_tl, '-')} />
                        )}
                        {fatura.stopaj_toplam_tl !== null && parseFloat(fatura.stopaj_toplam_tl) !== 0 && (
                          <ToplamSatiri etiket="Stopaj" deger={tlDeger(fatura.stopaj_toplam_tl, '-')} />
                        )}
                        <ToplamSatiri
                          etiket={
                            fatura.stopaj_toplam_tl !== null && parseFloat(fatura.stopaj_toplam_tl) !== 0
                              ? 'Net ödenecek'
                              : 'Genel Toplam'
                          }
                          deger={tlDeger(fatura.genel_toplam_tl)}
                          vurgu
                        />
                      </dl>
                    </div>
                  )}
                </Card>

                {sonEfatura && (
                  <Card baslik="e-Fatura / e-Arşiv Durumu">
                    <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-1">
                      <Alan etiket="Durum">{efaturaDurumEtiket(sonEfatura.durum)}</Alan>
                      <Alan etiket="ETTN">
                        <span className="break-all">{sonEfatura.ettn}</span>
                      </Alan>
                      <Alan etiket="Sağlayıcı">
                        {sonEfatura.saglayici}
                        {sonEfatura.saglayici_ref ? ` (${sonEfatura.saglayici_ref})` : ''}
                      </Alan>
                      <Alan etiket="Gönderim Zamanı">{zamanMetin(sonEfatura.created_at)}</Alan>
                      <Alan etiket="Saklama Bitişi">{tarihMetin(sonEfatura.saklama_bitis)}</Alan>
                      {sonEfatura.mesaj && <Alan etiket="Mesaj">{sonEfatura.mesaj}</Alan>}
                    </dl>
                  </Card>
                )}
              </div>
            </div>

            <Card baslik="E-posta Gönderim Geçmişi">
              <ResponsiveTable
                etiket="E-posta gönderim geçmişi"
                columns={GONDERIM_KOLONLARI}
                satirlar={gonderimler}
                satirAnahtari={(g) => g.id}
                bos={<EmptyState baslik="Bu fatura için henüz e-posta gönderilmedi." />}
              />
              {yoklamaTukendi && (
                <div className="mt-4 flex justify-end">
                  <Button
                    variant="ikincil"
                    onClick={() => {
                      setYoklamaSayisi(0);
                      gonderimleriYenile().catch(() => undefined);
                    }}
                  >
                    Yenile
                  </Button>
                </div>
              )}
            </Card>
          </>
        )
      )}

      {bekleyen && (
        <OnayPaneli
          baslik="Onay"
          mesaj={ONAY_METIN[bekleyen]}
          onayMetni="Evet"
          tehlikeli={bekleyen === 'sil' || bekleyen === 'iptal'}
          onOnay={() => (bekleyen === 'efatura' ? efaturaGonderOnayli() : uygula(bekleyen))}
          onVazgec={() => setBekleyen(null)}
        />
      )}

      <Modal
        acik={epostaAcik}
        kapat={() => setEpostaAcik(false)}
        baslik="E-posta ile gönder"
        aciklama="Fatura PDF olarak e-postaya eklenir."
        altEylemler={
          <>
            <Button variant="ikincil" onClick={() => setEpostaAcik(false)} disabled={epostaGonderiliyor}>
              Vazgeç
            </Button>
            <Button type="submit" form="eposta-formu" yukleniyor={epostaGonderiliyor}>
              {epostaGonderiliyor ? 'Gönderiliyor...' : 'Gönder'}
            </Button>
          </>
        }
      >
        <form id="eposta-formu" onSubmit={epostaGonder} className="flex flex-col gap-5">
          <Field etiket="Alıcı e-posta" zorunlu hata={epostaAlanHatasi || undefined}>
            <Input
              type="email"
              required
              autoComplete="email"
              value={epostaForm.alici_email}
              onChange={(e) => setEpostaForm({ ...epostaForm, alici_email: e.target.value })}
            />
          </Field>
          <Field etiket="Konu">
            <Input
              type="text"
              maxLength={200}
              value={epostaForm.konu}
              onChange={(e) => setEpostaForm({ ...epostaForm, konu: e.target.value })}
            />
          </Field>
          <Field etiket="Mesaj">
            <Textarea
              rows={4}
              maxLength={5000}
              value={epostaForm.mesaj}
              onChange={(e) => setEpostaForm({ ...epostaForm, mesaj: e.target.value })}
            />
          </Field>
          {epostaHata && <Alert tonu="hata">{epostaHata}</Alert>}
        </form>
      </Modal>

      <Modal
        acik={paylasDosyasi !== null}
        kapat={() => setPaylasDosyasi(null)}
        baslik="Paylaş"
        aciklama="Bu cihazda doğrudan paylaşım kullanılamıyor. Bir seçenek seçin."
        altEylemler={
          <Button variant="ikincil" onClick={() => setPaylasDosyasi(null)}>
            Vazgeç
          </Button>
        }
      >
        {paylasDosyasi && fatura && (
          <div className="flex flex-col gap-3">
            <Button
              variant="birincil"
              ikon={MessageCircle}
              tamGenislik
              href={whatsappBaglantisi(
                karsiTaraf(fatura)?.telefon ?? null,
                `${faturaPaylasMetni(fatura, karsiTaraf(fatura)?.unvan ?? null)} ${WHATSAPP_EK_METNI}`,
              )}
              target="_blank"
              onClick={() => dosyaIndir(paylasDosyasi, paylasDosyasi.name)}
            >
              WhatsApp ile gönder
            </Button>
            {!tenantView && fatura.durum === 'onayli' && (
              <Button
                variant="ikincil"
                ikon={Mail}
                tamGenislik
                onClick={() => {
                  setPaylasDosyasi(null);
                  epostaAc();
                }}
              >
                E-posta ile gönder
              </Button>
            )}
            <Button
              variant="ikincil"
              ikon={Download}
              tamGenislik
              onClick={() => dosyaIndir(paylasDosyasi, paylasDosyasi.name)}
            >
              PDF indir
            </Button>
          </div>
        )}
      </Modal>
    </div>
  );
}

export default function FaturaDetayPage() {
  return (
    <Suspense fallback={<Skeleton varyant="kart" adet={3} etiket="Fatura yükleniyor" />}>
      <FaturaDetay />
    </Suspense>
  );
}
