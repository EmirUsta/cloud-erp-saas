'use client';

import Link from 'next/link';
import { FormEvent, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  ArrowLeftRight,
  BookOpen,
  Landmark,
  Library,
  Package,
  Percent,
  Receipt,
  Scale,
  type LucideIcon,
} from 'lucide-react';
import {
  Alert,
  Button,
  Card,
  EmptyState,
  Field,
  Input,
  PageHeader,
  ResponsiveTable,
  Select,
  Skeleton,
  Tabs,
  type TabloKolonu,
} from '@/components/ui';
import { apiCall, hasSession, getErrorMessage } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { TIP_ETIKET } from '@/lib/fatura';
import {
  Ayar,
  Hesap,
  HESAP_TIPLERI,
  HESAP_TIP_ETIKET,
  KOD_REGEX,
  MuhasebelesmemisFatura,
  NEDEN_ETIKET,
  ayarGetir,
  bekleyenleriGetir,
  hesaplariGetir,
  tarihMetin,
  tutarMetin,
  tutarOnbinlik,
} from '@/lib/muhasebe';

type Sekme = 'hesaplar' | 'bekleyen' | 'ayarlar';
type Durum = 'yukleniyor' | 'baslatilmamis' | 'hazir' | 'hata';
type AyarAlan =
  | 'satis_hesabi'
  | 'alis_hesabi'
  | 'alici_hesabi'
  | 'satici_hesabi'
  | 'hesaplanan_kdv'
  | 'indirilecek_kdv';

const AYAR_ALANLARI: { anahtar: AyarAlan; etiket: string }[] = [
  { anahtar: 'satis_hesabi', etiket: 'Satış hesabı' },
  { anahtar: 'alis_hesabi', etiket: 'Alış hesabı' },
  { anahtar: 'alici_hesabi', etiket: 'Alıcılar (cari) hesabı' },
  { anahtar: 'satici_hesabi', etiket: 'Satıcılar (cari) hesabı' },
  { anahtar: 'hesaplanan_kdv', etiket: 'Hesaplanan KDV hesabı' },
  { anahtar: 'indirilecek_kdv', etiket: 'İndirilecek KDV hesabı' },
];

const RAPOR_KARTLARI: { href: string; baslik: string; aciklama: string; ikon: LucideIcon }[] = [
  { href: '/muhasebe/rapor/mizan', baslik: 'Mizan', aciklama: 'Hesap bazında açılış, dönem ve kapanış bakiyeleri.', ikon: Scale },
  { href: '/muhasebe/rapor/yevmiye', baslik: 'Yevmiye Defteri', aciklama: 'Fiş fiş kayıtlar ve dönem toplamları.', ikon: BookOpen },
  { href: '/muhasebe/rapor/defter-kebir', baslik: 'Defter-i Kebir', aciklama: 'Seçilen hesabın hareketleri ve yürüyen bakiyesi.', ikon: Library },
  { href: '/muhasebe/beyan/kdv', baslik: 'KDV Beyan Hazırlık', aciklama: 'Dönemin KDV özeti, tevkifat ve ödenecek tutar.', ikon: Percent },
  { href: '/muhasebe/muhtasar', baslik: 'Muhtasar Hazırlık', aciklama: 'Faturalı stopaj özeti ve kesilen vergi.', ikon: Landmark },
  { href: '/muhasebe/stok-maliyet', baslik: 'Stok Maliyeti', aciklama: 'Ürün bazında ortalama maliyet ve stok değeri.', ikon: Package },
  { href: '/muhasebe/kur-farki', baslik: 'Kur Farkı', aciklama: 'Dövizli bakiyelerin değerlemesi ve gerçekleşen fark.', ikon: ArrowLeftRight },
  { href: '/muhasebe/fis', baslik: 'Yevmiye Fişleri', aciklama: 'Fişleri listele, manuel fiş oluştur veya ters fiş kes.', ikon: Receipt },
];

function Uyari({ mesaj }: { mesaj: string }) {
  return <Alert tonu="hata">{mesaj}</Alert>;
}

function RaporKarti({
  href,
  baslik,
  aciklama,
  ikon: Ikon,
}: {
  href: string;
  baslik: string;
  aciklama: string;
  ikon: LucideIcon;
}) {
  return (
    <article className="relative flex gap-4 rounded-lg border border-kenar bg-yuzey p-5 shadow-sm transition-colors hover:border-brand-400 hover:bg-brand-50/40">
      <span className="flex size-11 shrink-0 items-center justify-center rounded-md bg-brand-50 text-brand-700">
        <Ikon aria-hidden="true" className="size-6" />
      </span>
      <div className="min-w-0">
        <h3 className="text-lg font-semibold text-ink-900">
          <Link
            href={href}
            className="rounded-sm after:absolute after:inset-0 after:content-[''] focus-visible:outline-offset-4"
          >
            {baslik}
          </Link>
        </h3>
        <p className="mt-1 text-base text-ink-600">{aciklama}</p>
      </div>
    </article>
  );
}

export default function MuhasebePage() {
  const router = useRouter();
  const [durum, setDurum] = useState<Durum>('yukleniyor');
  const [ayar, setAyar] = useState<Ayar | null>(null);
  const [sekme, setSekme] = useState<Sekme>('hesaplar');
  const [hata, setHata] = useState('');
  const [bilgi, setBilgi] = useState('');
  const tenantView = useTenantView();
  const [isBusy, setIsBusy] = useState(false);

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    ayarGetir()
      .then((a) => {
        setAyar(a);
        setDurum(a ? 'hazir' : 'baslatilmamis');
      })
      .catch((err) => {
        setHata(err instanceof Error ? err.message : 'Muhasebe ayarları yüklenemedi');
        setDurum('hata');
      });
  }, [router]);

  async function baslat() {
    setIsBusy(true);
    setHata('');
    setBilgi('');
    try {
      const response = await apiCall('/api/muhasebe/baslat', { method: 'POST' });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'Muhasebe başlatılamadı'));
      }
      const sonuc = (await response.json()) as { hesap_sayisi: number; ayar_olusturuldu: boolean };
      const a = await ayarGetir();
      setAyar(a);
      setDurum(a ? 'hazir' : 'baslatilmamis');
      setBilgi(`Muhasebe başlatıldı. Hesap planında ${sonuc.hesap_sayisi} hesap var.`);
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Muhasebe başlatılamadı');
    } finally {
      setIsBusy(false);
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <PageHeader
        baslik="Muhasebe"
        aciklama={durum === 'hazir' ? 'Raporlar, beyan hazırlık ekranları ve hesap planı.' : undefined}
      />

      {tenantView && <Alert tonu="uyari">Salt okunur görünüm</Alert>}
      {bilgi && <Alert tonu="basari">{bilgi}</Alert>}
      {hata && <Uyari mesaj={hata} />}

      {durum === 'yukleniyor' && <Skeleton varyant="kart" adet={2} etiket="Muhasebe yükleniyor" />}

      {durum === 'baslatilmamis' && (
        <Card baslik="Muhasebe henüz başlatılmamış" aciklama="Başlatma, firma için hesap planı şablonunu ve varsayılan muhasebe ayarlarını oluşturur.">
          <div className="flex flex-col gap-4">
            <Alert tonu="uyari">
              Hesap planı şablonu genel bir başlangıç şablonudur. Firmanıza uygun olup olmadığı ve hesap kodlarının
              doğruluğu mali müşavir tarafından doğrulanmalıdır.
            </Alert>
            {tenantView ? (
              <EmptyState baslik="Salt okunur görünümde muhasebe başlatılamaz." className="py-4" />
            ) : (
              <div>
                <Button onClick={baslat} yukleniyor={isBusy}>
                  {isBusy ? 'Başlatılıyor...' : 'Muhasebeyi Başlat'}
                </Button>
              </div>
            )}
          </div>
        </Card>
      )}

      {durum === 'hazir' && ayar && (
        <>
          <Card baslik="Raporlar ve beyanlar" aciklama="Dönem sonu raporları ve beyan hazırlık ekranları.">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {RAPOR_KARTLARI.map((kart) => (
                <RaporKarti key={kart.href} {...kart} />
              ))}
            </div>
          </Card>

          <Tabs
            etiket="Muhasebe bölümleri"
            aktif={sekme}
            onDegistir={(anahtar) => setSekme(anahtar as Sekme)}
            sekmeler={[
              { anahtar: 'hesaplar', etiket: 'Hesap Planı', icerik: <HesapPlani tenantView={tenantView} /> },
              {
                anahtar: 'bekleyen',
                etiket: 'Muhasebeleştirilmemiş Faturalar',
                icerik: <BekleyenFaturalar tenantView={tenantView} />,
              },
              {
                anahtar: 'ayarlar',
                etiket: 'Ayarlar',
                icerik: <AyarlarPaneli ayar={ayar} tenantView={tenantView} onGuncellendi={(a) => setAyar(a)} />,
              },
            ]}
          />
        </>
      )}
    </div>
  );
}

function HesapPlani({ tenantView }: { tenantView: boolean }) {
  const [hesaplar, setHesaplar] = useState<Hesap[]>([]);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [hata, setHata] = useState('');
  const [busyKod, setBusyKod] = useState<string | null>(null);
  const [kod, setKod] = useState('');
  const [ad, setAd] = useState('');
  const [tip, setTip] = useState('varlik');
  const [ustKod, setUstKod] = useState('');
  const [formHata, setFormHata] = useState('');
  const [formBusy, setFormBusy] = useState(false);

  useEffect(() => {
    let iptal = false;
    hesaplariGetir()
      .then((l) => {
        if (!iptal) setHesaplar(l);
      })
      .catch((err) => {
        if (!iptal) setHata(err instanceof Error ? err.message : 'Hesap planı yüklenemedi');
      })
      .finally(() => {
        if (!iptal) setYukleniyor(false);
      });
    return () => {
      iptal = true;
    };
  }, []);

  async function aktifDegistir(h: Hesap) {
    setBusyKod(h.kod);
    setHata('');
    try {
      const response = await apiCall(`/api/muhasebe/hesaplar/${encodeURIComponent(h.kod)}`, {
        method: 'PATCH',
        body: JSON.stringify({ aktif: !h.aktif }),
      });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'Hesap güncellenemedi'));
      }
      const guncel = (await response.json()) as Hesap;
      setHesaplar((onceki) => onceki.map((x) => (x.kod === guncel.kod ? guncel : x)));
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Hesap güncellenemedi');
    } finally {
      setBusyKod(null);
    }
  }

  async function hesapEkle(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setFormHata('');
    const k = kod.trim();
    const u = ustKod.trim();
    if (!KOD_REGEX.test(k)) {
      setFormHata('Hesap kodu 2 veya 3 haneli olmalı; alt hesap için 120.01 biçiminde girin');
      return;
    }
    if (!ad.trim()) {
      setFormHata('Hesap adı zorunlu');
      return;
    }
    if (u && !KOD_REGEX.test(u)) {
      setFormHata('Üst hesap kodu geçersiz');
      return;
    }
    setFormBusy(true);
    try {
      const response = await apiCall('/api/muhasebe/hesaplar', {
        method: 'POST',
        body: JSON.stringify({ kod: k, ad: ad.trim(), tip, ust_kod: u || null }),
      });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'Hesap eklenemedi'));
      }
      const yeni = (await response.json()) as Hesap;
      setHesaplar((onceki) =>
        [...onceki, yeni].sort((a, b) => a.kod.localeCompare(b.kod, 'tr', { numeric: true }))
      );
      setKod('');
      setAd('');
      setUstKod('');
    } catch (err) {
      setFormHata(err instanceof Error ? err.message : 'Hesap eklenemedi');
    } finally {
      setFormBusy(false);
    }
  }

  const kolonlar: TabloKolonu<Hesap>[] = [
    {
      anahtar: 'kod',
      baslik: 'Kod',
      hucre: (h) => <span className={h.ust_kod ? 'font-mono ps-6' : 'font-mono'}>{h.kod}</span>,
      mobilde: 'alt',
    },
    { anahtar: 'ad', baslik: 'Ad', hucre: (h) => h.ad, mobilde: 'baslik' },
    { anahtar: 'tip', baslik: 'Tip', hucre: (h) => HESAP_TIP_ETIKET[h.tip] ?? h.tip },
    {
      anahtar: 'durum',
      baslik: 'Durum',
      hucre: (h) => (
        <span className="flex flex-wrap items-center gap-2">
          <span>{h.aktif ? 'Aktif' : 'Pasif'}</span>
          {h.sistem && <span className="rounded-full bg-ink-100 px-2 py-0.5 text-sm text-ink-700">Sistem</span>}
        </span>
      ),
    },
    {
      anahtar: 'islem',
      baslik: 'İşlem',
      hizala: 'sag',
      hucre: (h) =>
        h.sistem ? (
          <span className="text-base text-ink-600">Düzenlenemez</span>
        ) : (
          !tenantView && (
            <Button
              variant="ikincil"
              boyut="sm"
              yukleniyor={busyKod === h.kod}
              onClick={() => aktifDegistir(h)}
            >
              {h.aktif ? 'Pasife Al' : 'Aktifleştir'}
            </Button>
          )
        ),
    },
  ];

  return (
    <div className="flex flex-col gap-6">
      {hata && <Uyari mesaj={hata} />}

      {!tenantView && (
        <Card baslik="Yeni Hesap">
          <form onSubmit={hesapEkle} className="flex flex-col gap-4">
            {formHata && <Uyari mesaj={formHata} />}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <Field etiket="Kod">
                <Input id="h-kod" value={kod} onChange={(e) => setKod(e.target.value)} placeholder="120.01" className="font-mono" />
              </Field>
              <Field etiket="Ad" className="lg:col-span-2">
                <Input id="h-ad" value={ad} onChange={(e) => setAd(e.target.value)} />
              </Field>
              <Field etiket="Tip">
                <Select id="h-tip" value={tip} onChange={(e) => setTip(e.target.value)}>
                  {HESAP_TIPLERI.map((t) => (
                    <option key={t} value={t}>
                      {HESAP_TIP_ETIKET[t]}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field etiket="Üst hesap (isteğe bağlı)">
                <Input id="h-ust" value={ustKod} onChange={(e) => setUstKod(e.target.value)} placeholder="120" className="font-mono" />
              </Field>
            </div>
            <div>
              <Button type="submit" yukleniyor={formBusy}>
                {formBusy ? 'Ekleniyor...' : 'Hesap Ekle'}
              </Button>
            </div>
          </form>
        </Card>
      )}

      <Card baslik="Hesap planı">
        {yukleniyor ? (
          <Skeleton adet={4} etiket="Hesap planı yükleniyor" />
        ) : (
          <ResponsiveTable
            etiket="Hesap planı"
            columns={kolonlar}
            satirlar={hesaplar}
            satirAnahtari={(h) => h.id}
            bos={<EmptyState baslik="Hesap bulunamadı" aciklama="Hesap planı boş görünüyor. Başlatmayı yeniden deneyin." />}
          />
        )}
      </Card>
    </div>
  );
}

function BekleyenFaturalar({ tenantView }: { tenantView: boolean }) {
  const [liste, setListe] = useState<MuhasebelesmemisFatura[]>([]);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [hata, setHata] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);

  useEffect(() => {
    let iptal = false;
    bekleyenleriGetir()
      .then((l) => {
        if (!iptal) setListe(l);
      })
      .catch((err) => {
        if (!iptal) setHata(err instanceof Error ? err.message : 'Faturalar yüklenemedi');
      })
      .finally(() => {
        if (!iptal) setYukleniyor(false);
      });
    return () => {
      iptal = true;
    };
  }, []);

  async function muhasebelestir(f: MuhasebelesmemisFatura) {
    setBusyId(f.fatura_id);
    setHata('');
    try {
      const response = await apiCall(`/api/muhasebe/fatura/${f.fatura_id}/muhasebelestir`, {
        method: 'POST',
      });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'Muhasebeleştirme başarısız'));
      }
      setListe(await bekleyenleriGetir());
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Muhasebeleştirme başarısız');
    } finally {
      setBusyId(null);
    }
  }

  const kolonlar: TabloKolonu<MuhasebelesmemisFatura>[] = [
    { anahtar: 'no', baslik: 'No', hucre: (f) => f.no ?? 'Numarasız', mobilde: 'alt' },
    { anahtar: 'tarih', baslik: 'Tarih', hucre: (f) => tarihMetin(f.tarih), mobilde: 'alt' },
    { anahtar: 'cari', baslik: 'Cari', hucre: (f) => f.cari_unvan, mobilde: 'baslik' },
    { anahtar: 'tip', baslik: 'Tip', hucre: (f) => TIP_ETIKET[f.tip] ?? f.tip },
    {
      anahtar: 'tutar',
      baslik: 'Tutar',
      hizala: 'sag',
      hucre: (f) => <span className="tutar whitespace-nowrap">{tutarMetin(tutarOnbinlik(f.genel_toplam))}</span>,
    },
    { anahtar: 'neden', baslik: 'Neden', hucre: (f) => NEDEN_ETIKET[f.neden] ?? f.neden },
    {
      anahtar: 'islem',
      baslik: 'İşlem',
      hizala: 'sag',
      hucre: (f) =>
        f.neden === 'fis_yok' &&
        !tenantView && (
          <Button
            variant="ikincil"
            boyut="sm"
            yukleniyor={busyId === f.fatura_id}
            onClick={() => muhasebelestir(f)}
          >
            {busyId === f.fatura_id ? 'Muhasebeleştiriliyor...' : 'Muhasebeleştir'}
          </Button>
        ),
    },
  ];

  return (
    <div className="flex flex-col gap-6">
      {hata && <Uyari mesaj={hata} />}
      <Card baslik="Muhasebeleştirilmemiş faturalar" aciklama="Fişi olmayan faturaları tek tek muhasebeleştirin.">
        {yukleniyor ? (
          <Skeleton adet={4} etiket="Faturalar yükleniyor" />
        ) : (
          <ResponsiveTable
            etiket="Muhasebeleştirilmemiş faturalar"
            columns={kolonlar}
            satirlar={liste}
            satirAnahtari={(f) => f.fatura_id}
            bos={
              <EmptyState
                baslik="Muhasebeleştirilmemiş fatura bulunmuyor"
                aciklama="Yeni kesilen faturalar burada listelenir. Şu an bekleyen bir fatura yok."
              />
            }
          />
        )}
      </Card>
    </div>
  );
}

function AyarlarPaneli({
  ayar,
  tenantView,
  onGuncellendi,
}: {
  ayar: Ayar;
  tenantView: boolean;
  onGuncellendi: (a: Ayar) => void;
}) {
  const [form, setForm] = useState<Record<AyarAlan, string>>({
    satis_hesabi: ayar.satis_hesabi,
    alis_hesabi: ayar.alis_hesabi,
    alici_hesabi: ayar.alici_hesabi,
    satici_hesabi: ayar.satici_hesabi,
    hesaplanan_kdv: ayar.hesaplanan_kdv,
    indirilecek_kdv: ayar.indirilecek_kdv,
  });
  const [hesaplar, setHesaplar] = useState<Hesap[]>([]);
  const [kilitGirdi, setKilitGirdi] = useState(ayar.kilit_tarihi ?? '');
  const [hata, setHata] = useState('');
  const [bilgi, setBilgi] = useState('');
  const [isBusy, setIsBusy] = useState(false);
  const [kilitBusy, setKilitBusy] = useState(false);

  useEffect(() => {
    let iptal = false;
    hesaplariGetir(true)
      .then((l) => {
        if (!iptal) setHesaplar(l);
      })
      .catch((err) => {
        if (!iptal) setHata(err instanceof Error ? err.message : 'Hesap planı yüklenemedi');
      });
    return () => {
      iptal = true;
    };
  }, []);

  async function kaydet(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setIsBusy(true);
    setHata('');
    setBilgi('');
    try {
      const response = await apiCall('/api/muhasebe/ayarlar', {
        method: 'PUT',
        body: JSON.stringify(form),
      });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'Ayarlar kaydedilemedi'));
      }
      const guncel = (await response.json()) as Ayar;
      onGuncellendi(guncel);
      setBilgi('Ayarlar kaydedildi');
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Ayarlar kaydedilemedi');
    } finally {
      setIsBusy(false);
    }
  }

  async function kilitUygula(tarih: string | null) {
    setKilitBusy(true);
    setHata('');
    setBilgi('');
    try {
      const response = await apiCall('/api/muhasebe/kilit', {
        method: 'PUT',
        body: JSON.stringify({ tarih }),
      });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'Dönem kilidi güncellenemedi'));
      }
      const guncel = (await response.json()) as Ayar;
      onGuncellendi(guncel);
      setKilitGirdi(guncel.kilit_tarihi ?? '');
      setBilgi(
        guncel.kilit_tarihi
          ? `Dönem ${tarihMetin(guncel.kilit_tarihi)} tarihine kadar kilitlendi`
          : 'Dönem kilidi kaldırıldı'
      );
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Dönem kilidi güncellenemedi');
    } finally {
      setKilitBusy(false);
    }
  }

  function secenekler(deger: string) {
    const liste = hesaplar.some((h) => h.kod === deger)
      ? hesaplar
      : [...hesaplar, { id: deger, kod: deger, ad: 'Pasif veya tanımsız', tip: '', ust_kod: null, aktif: false, sistem: false }];
    return liste.map((h) => (
      <option key={h.id} value={h.kod}>
        {h.kod} - {h.ad}
      </option>
    ));
  }

  const kasaBankaSayisi = Object.keys(ayar.kasa_banka_hesap_esleme).length;

  return (
    <div className="flex flex-col gap-6">
      {hata && <Uyari mesaj={hata} />}
      {bilgi && <Alert tonu="basari">{bilgi}</Alert>}

      <Card baslik="Hesap eşlemeleri" aciklama="Faturalardan otomatik fiş oluşturulurken kullanılacak hesaplar. Ayarları değiştirmek yönetici yetkisi gerektirir.">
        <form onSubmit={kaydet} className="flex flex-col gap-4">
          <fieldset disabled={tenantView || isBusy} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {AYAR_ALANLARI.map((alan) => (
              <Field key={alan.anahtar} etiket={alan.etiket} id={`ayar-${alan.anahtar}`}>
                <Select
                  value={form[alan.anahtar]}
                  onChange={(e) => setForm({ ...form, [alan.anahtar]: e.target.value })}
                  className="font-mono"
                >
                  {secenekler(form[alan.anahtar])}
                </Select>
              </Field>
            ))}
          </fieldset>
          {!tenantView && (
            <div>
              <Button type="submit" yukleniyor={isBusy} disabled={isBusy}>
                {isBusy ? 'Kaydediliyor...' : 'Ayarları Kaydet'}
              </Button>
            </div>
          )}
        </form>
      </Card>

      <Card
        baslik="Dönem kilidi"
        aciklama={`Kilit tarihi dahil ve öncesine fiş eklenmesini engeller.${
          ayar.kilit_tarihi ? ` Mevcut kilit: ${tarihMetin(ayar.kilit_tarihi)}` : ' Dönem kilitli değil.'
        }`}
      >
        {!tenantView && (
          <div className="flex flex-col gap-4 sm:flex-row sm:flex-wrap sm:items-end">
            <Field etiket="Kilit tarihi" className="sm:w-56">
              <Input
                id="kilit-tarih"
                type="date"
                value={kilitGirdi}
                onChange={(e) => setKilitGirdi(e.target.value)}
                disabled={kilitBusy}
              />
            </Field>
            <div className="flex flex-wrap gap-2">
              <Button variant="ikincil" onClick={() => kilitUygula(kilitGirdi || null)} disabled={kilitBusy || !kilitGirdi}>
                Kilidi Ayarla
              </Button>
              <Button variant="tehlike" onClick={() => kilitUygula(null)} disabled={kilitBusy || !ayar.kilit_tarihi}>
                Kilidi Kaldır
              </Button>
            </div>
          </div>
        )}
      </Card>

      <Card baslik="Kasa ve banka eşlemesi">
        <p className="text-base text-ink-700">
          {kasaBankaSayisi === 0
            ? 'Kasa/banka hesap eşlemesi tanımlı değil.'
            : `${kasaBankaSayisi} kasa/banka eşlemesi tanımlı. Bu eşlemeler bu ekranda düzenlenmez.`}
        </p>
      </Card>
    </div>
  );
}
