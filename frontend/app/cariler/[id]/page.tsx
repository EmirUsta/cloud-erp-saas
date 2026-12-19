'use client';

import Link from 'next/link';
import { FormEvent, Suspense, useCallback, useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { ArrowLeft, FileText, Pencil, ReceiptText, Wallet } from 'lucide-react';
import {
  Alert,
  Button,
  Card,
  Field,
  Input,
  Modal,
  PageHeader,
  ResponsiveTable,
  Skeleton,
  Stat,
  type TabloKolonu,
} from '@/components/ui';
import { apiCall, getErrorMessage } from '@/lib/api';
import { DovizBakiye, sayiGoster, type DovizBakiyeSatir } from '@/lib/doviz';
import { benBilgisi } from '@/lib/kullanici';
import { useAnahtarliVeri } from '@/lib/useVeri';
import { cariAnonimlestir } from '@/lib/kvkk';
import { paraMetin } from '@/lib/bicim';
import { useTenantView } from '@/lib/tenantView';
import { useOturumKontrol } from '@/app/muhasebe/rapor/RaporOrtak';
import {
  RaporFormat,
  mutlakTutar,
  raporGetir,
  raporIndir,
  sorguMetni,
  tarihAraligiHatasi,
  tarihGoster,
  tutarGoster,
} from '@/lib/muhasebe-rapor';
import {
  cariFormDegeri,
  cariGuncellemeGovdesi,
  tipEtiketi,
  type CariFormDegeri,
  type CariKaydi,
} from '../cariOrtak';
import { CariFormu } from '../CariFormu';

interface EkstreSatir {
  tarih: string;
  tip: string;
  aciklama: string | null;
  borc: string;
  alacak: string;
  bakiye: string;
  para_birimi: string;
  doviz_borc: string | null;
  doviz_alacak: string | null;
  kur: string | null;
}

interface Ekstre {
  cari_id: string;
  unvan: string;
  baslangic: string | null;
  bitis: string | null;
  acilis_bakiyesi: string;
  toplam_borc: string;
  toplam_alacak: string;
  kapanis_bakiyesi: string;
  doviz_kolonlari: boolean;
  satirlar: EkstreSatir[];
}

interface EkstreGorunum {
  anahtar: string;
  tarih: string;
  aciklama: string;
  dovizPb?: string;
  dovizBorc?: string;
  dovizAlacak?: string;
  kur?: string;
  borc: string;
  alacak: string;
  bakiye: string;
  toplam?: boolean;
}

function dovizTutari(deger: string | null): string {
  return deger === null || Number(deger) === 0 ? '-' : paraMetin(deger);
}

function bakiyeMetin(deger: string): string {
  const metin = paraMetin(mutlakTutar(deger));
  if (Number(deger) === 0) return metin;
  return `${metin} ${deger.startsWith('-') ? 'A' : 'B'}`;
}

function bakiyeAciklamasi(deger: string): string {
  if (Number(deger) === 0) return 'Bakiye sıfır';
  return deger.startsWith('-') ? 'A: alacak bakiyesi' : 'B: borç bakiyesi';
}

const TARIH_BICIMI = new Intl.DateTimeFormat('tr-TR', {
  timeZone: 'Europe/Istanbul',
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
});

function islemTarihi(iso: string): string {
  const t = Date.parse(iso);
  return Number.isNaN(t) ? iso : TARIH_BICIMI.format(t);
}

function hareketTutari(deger: string): string {
  return Number(deger) === 0 ? '-' : paraMetin(deger);
}

function ekstreKolonlari(dovizli: boolean): TabloKolonu<EkstreGorunum>[] {
  const dovizKolonlari: TabloKolonu<EkstreGorunum>[] = dovizli
    ? [
        { anahtar: 'pb', baslik: 'Para Birimi', hucre: (s) => s.dovizPb ?? '' },
        { anahtar: 'doviz_borc', baslik: 'Döviz Borç', hizala: 'sag', hucre: (s) => s.dovizBorc ?? '' },
        { anahtar: 'doviz_alacak', baslik: 'Döviz Alacak', hizala: 'sag', hucre: (s) => s.dovizAlacak ?? '' },
        { anahtar: 'kur', baslik: 'Kur', hizala: 'sag', hucre: (s) => s.kur ?? '' },
      ]
    : [];

  return [
    { anahtar: 'tarih', baslik: 'Tarih', mobilde: 'alt', hucre: (s) => s.tarih },
    { anahtar: 'aciklama', baslik: 'Açıklama', mobilde: 'baslik', hucre: (s) => s.aciklama },
    ...dovizKolonlari,
    { anahtar: 'borc', baslik: 'Borç', hizala: 'sag', hucre: (s) => <span className="tutar">{s.borc}</span> },
    { anahtar: 'alacak', baslik: 'Alacak', hizala: 'sag', hucre: (s) => <span className="tutar">{s.alacak}</span> },
    { anahtar: 'bakiye', baslik: 'Bakiye', hizala: 'sag', hucre: (s) => <span className="tutar">{s.bakiye}</span> },
  ];
}

const DOVIZ_KOLONLARI: TabloKolonu<DovizBakiyeSatir>[] = [
  { anahtar: 'pb', baslik: 'Para birimi', mobilde: 'baslik', hucre: (b) => <span className="font-medium">{b.para_birimi}</span> },
  { anahtar: 'doviz', baslik: 'Döviz bakiye', hizala: 'sag', hucre: (b) => <span className="tutar">{tutarGoster(b.doviz_bakiye)}</span> },
  { anahtar: 'kayitli', baslik: 'Kayıtlı TL', hizala: 'sag', hucre: (b) => <span className="tutar">{tutarGoster(b.kayitli_tl)}</span> },
  { anahtar: 'kur', baslik: 'Güncel kur', hizala: 'sag', hucre: (b) => <span className="tutar">{b.kur ? sayiGoster(b.kur) : '-'}</span> },
  { anahtar: 'guncel', baslik: 'Güncel TL', hizala: 'sag', hucre: (b) => <span className="tutar">{b.guncel_tl ? tutarGoster(b.guncel_tl) : '-'}</span> },
  { anahtar: 'fark', baslik: 'Kur farkı', hizala: 'sag', hucre: (b) => <span className="tutar">{b.kur_farki ? tutarGoster(b.kur_farki) : '-'}</span> },
];

function bakiyeSatiri(deger: string, pb: string): string {
  return `${tutarGoster(mutlakTutar(deger))} ${pb} ${deger.startsWith('-') ? 'A' : 'B'}`;
}

function CariDetayIcerik() {
  useOturumKontrol();
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const tenantView = useTenantView();
  const yol = `/api/rapor/cari-ekstre/${id}`;

  const [cari, setCari] = useState<CariKaydi | null>(null);
  const [cariHata, setCariHata] = useState('');
  const [basari, setBasari] = useState('');

  const [baslangic, setBaslangic] = useState('');
  const [bitis, setBitis] = useState('');
  const [uygulanan, setUygulanan] = useState({ baslangic: '', bitis: '' });
  const [formHata, setFormHata] = useState('');

  const [dovizBakiye, setDovizBakiye] = useState<DovizBakiye | null>(null);
  const [dovizHata, setDovizHata] = useState('');
  const [indirmeHata, setIndirmeHata] = useState('');
  const [indiriliyor, setIndiriliyor] = useState(false);
  const [yonetici, setYonetici] = useState(false);
  const [anonimAcik, setAnonimAcik] = useState(false);
  const [anonimParola, setAnonimParola] = useState('');
  const [anonimHata, setAnonimHata] = useState('');
  const [anonimMesaj, setAnonimMesaj] = useState('');
  const [anonimMesgul, setAnonimMesgul] = useState(false);

  const [duzenleAcik, setDuzenleAcik] = useState(false);
  const [duzenleKaydediliyor, setDuzenleKaydediliyor] = useState(false);
  const [duzenleHata, setDuzenleHata] = useState('');

  useEffect(() => {
    let iptal = false;
    benBilgisi()
      .then((kullanici) => {
        if (!iptal) setYonetici(!!kullanici?.roles.includes('yonetici'));
      })
      .catch(() => undefined);
    return () => {
      iptal = true;
    };
  }, []);

  const bakiyeGetir = useCallback(async (): Promise<string> => {
    const yanit = await apiCall(`/api/cari-hareket/bakiye/${id}`);
    if (!yanit.ok) {
      throw new Error(await getErrorMessage(yanit, 'Bakiye alınamadı'));
    }
    const veri = (await yanit.json()) as { bakiye: string };
    return String(veri.bakiye);
  }, [id]);
  const bakiyeSonuc = useAnahtarliVeri<string>(id, bakiyeGetir, 'Bakiye alınamadı');

  function anonimlestir(e: FormEvent) {
    e.preventDefault();
    setAnonimHata('');
    setAnonimMesaj('');
    setAnonimMesgul(true);
    cariAnonimlestir(id, anonimParola)
      .then(async (sonuc) => {
        setAnonimParola('');
        setAnonimAcik(false);
        setAnonimMesaj(`Kişisel veriler anonimleştirildi. Yeni ad: ${sonuc.etiket}. Onaylı faturalar değiştirilmedi.`);
        const yanit = await apiCall(`/api/cari/${id}`);
        if (yanit.ok) setCari((await yanit.json()) as CariKaydi);
      })
      .catch((err: unknown) => setAnonimHata(err instanceof Error ? err.message : 'Anonimleştirme yapılamadı'))
      .finally(() => setAnonimMesgul(false));
  }

  async function duzenleKaydet(degerler: CariFormDegeri) {
    setDuzenleKaydediliyor(true);
    setDuzenleHata('');
    try {
      const yanit = await apiCall(`/api/cari/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(cariGuncellemeGovdesi(degerler)),
      });
      if (!yanit.ok) {
        throw new Error(await getErrorMessage(yanit, `Cari güncellenemedi: ${yanit.status}`));
      }
      setCari((await yanit.json()) as CariKaydi);
      setDuzenleAcik(false);
      setBasari('Cari bilgileri güncellendi.');
    } catch (err) {
      setDuzenleHata(err instanceof Error ? err.message : 'Cari güncellenemedi');
    } finally {
      setDuzenleKaydediliyor(false);
    }
  }

  useEffect(() => {
    let iptal = false;
    apiCall(`/api/cari/${id}`)
      .then(async (response) => {
        if (!response.ok) {
          throw new Error(await getErrorMessage(response, 'Cari bilgisi alınamadı'));
        }
        return response.json() as Promise<CariKaydi>;
      })
      .then((veri) => {
        if (!iptal) setCari(veri);
      })
      .catch((err: unknown) => {
        if (!iptal) setCariHata(err instanceof Error ? err.message : 'Cari bilgisi alınamadı');
      });
    return () => {
      iptal = true;
    };
  }, [id]);

  useEffect(() => {
    let iptal = false;
    apiCall(`/api/cari/${id}/doviz-bakiye`)
      .then(async (response) => {
        if (!response.ok) {
          throw new Error(await getErrorMessage(response, 'Döviz bakiyesi alınamadı'));
        }
        return response.json() as Promise<DovizBakiye>;
      })
      .then((veri) => {
        if (!iptal) setDovizBakiye(veri);
      })
      .catch((err: unknown) => {
        if (!iptal) setDovizHata(err instanceof Error ? err.message : 'Döviz bakiyesi alınamadı');
      });
    return () => {
      iptal = true;
    };
  }, [id]);

  const ekstreGetir = useCallback(
    (a: string) => {
      const p = new URLSearchParams(a);
      return raporGetir<Ekstre>(yol, { baslangic: p.get('baslangic') ?? '', bitis: p.get('bitis') ?? '' });
    },
    [yol]
  );
  const ekstreSonuc = useAnahtarliVeri<Ekstre | null>(
    sorguMetni({ baslangic: uygulanan.baslangic, bitis: uygulanan.bitis }),
    ekstreGetir,
    'Ekstre alınamadı'
  );
  const ekstre = ekstreSonuc.veri;
  const hata = ekstreSonuc.hata;
  const yukleniyor = ekstreSonuc.yukleniyor;

  const filtrele = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const aralikHatasi = tarihAraligiHatasi(baslangic, bitis);
    if (aralikHatasi) {
      setFormHata(aralikHatasi);
      return;
    }
    setFormHata('');
    setUygulanan({ baslangic, bitis });
  };

  const indir = async (format: RaporFormat) => {
    setIndirmeHata('');
    setIndiriliyor(true);
    try {
      await raporIndir(yol, { baslangic: uygulanan.baslangic, bitis: uygulanan.bitis, format }, `cari-ekstre-${id}.${format}`);
    } catch (err) {
      setIndirmeHata(err instanceof Error ? err.message : 'Dosya indirilemedi');
    } finally {
      setIndiriliyor(false);
    }
  };

  const bakiye = bakiyeSonuc.veri;
  const ekstreSatirlari: EkstreGorunum[] = ekstre
    ? [
        {
          anahtar: 'devir',
          tarih: ekstre.baslangic ? tarihGoster(ekstre.baslangic) : '-',
          aciklama: 'Devir',
          borc: '-',
          alacak: '-',
          bakiye: bakiyeMetin(ekstre.acilis_bakiyesi),
        },
        ...ekstre.satirlar.map((satir, i) => ({
          anahtar: `hareket-${i}`,
          tarih: islemTarihi(satir.tarih),
          aciklama: satir.aciklama || '-',
          dovizPb: satir.para_birimi,
          dovizBorc: dovizTutari(satir.doviz_borc),
          dovizAlacak: dovizTutari(satir.doviz_alacak),
          kur: satir.kur ? sayiGoster(satir.kur) : '-',
          borc: hareketTutari(satir.borc),
          alacak: hareketTutari(satir.alacak),
          bakiye: bakiyeMetin(satir.bakiye),
        })),
        {
          anahtar: 'toplam',
          tarih: '',
          aciklama: 'Toplam',
          borc: paraMetin(ekstre.toplam_borc),
          alacak: paraMetin(ekstre.toplam_alacak),
          bakiye: bakiyeMetin(ekstre.kapanis_bakiyesi),
          toplam: true,
        },
      ]
    : [];

  return (
    <div className="flex flex-col gap-6 px-4 py-6 sm:px-6">
      <PageHeader
        baslik={cari?.unvan ?? 'Cari'}
        aciklama={
          cari
            ? [
                tipEtiketi(cari.tip),
                `Vergi no: ${cari.vergi_no || '-'}`,
                cari.ad || cari.soyad ? [cari.ad, cari.soyad].filter(Boolean).join(' ') : null,
              ]
                .filter(Boolean)
                .join(' · ')
            : undefined
        }
        geri={
          <Link href="/cariler" className="inline-flex min-h-11 items-center gap-2 text-base font-medium text-brand-700 hover:underline">
            <ArrowLeft aria-hidden="true" className="size-5" />
            Cariler
          </Link>
        }
        eylemler={
          <>
            <Button ikon={Wallet} disabled={tenantView || !cari} onClick={() => router.push(`/kasa?cari=${id}`)}>
              Tahsilat al
            </Button>
            <Button
              variant="ikincil"
              ikon={FileText}
              disabled={tenantView || !cari}
              onClick={() => router.push(`/fatura/yeni?cari=${id}`)}
            >
              Fatura kes
            </Button>
            <Button
              variant="ikincil"
              ikon={ReceiptText}
              disabled={tenantView || !cari}
              onClick={() => router.push(`/teklif/yeni?cari=${id}`)}
            >
              Teklif hazırla
            </Button>
            <Button variant="ikincil" ikon={Pencil} disabled={tenantView || !cari} onClick={() => setDuzenleAcik(true)}>
              Düzenle
            </Button>
          </>
        }
      />

      {basari && <Alert tonu="basari">{basari}</Alert>}
      {cariHata && <Alert tonu="hata">{cariHata}</Alert>}

      <Stat
        etiket="Güncel bakiye"
        deger={bakiye === null ? '-' : `${paraMetin(mutlakTutar(bakiye))} TL`}
        altMetin={bakiye === null ? (bakiyeSonuc.hata || 'Bakiye hesaplanıyor') : bakiyeAciklamasi(bakiye)}
        tutar
        className="max-w-md"
      />

      {dovizBakiye && dovizBakiye.bakiyeler.some((b) => b.para_birimi !== 'TRY') && (
        <Card baslik="Döviz bakiyeleri">
          <div className="flex flex-col gap-4">
            <ResponsiveTable
              columns={DOVIZ_KOLONLARI}
              satirlar={dovizBakiye.bakiyeler.filter((b) => b.para_birimi !== 'TRY')}
              satirAnahtari={(b) => b.para_birimi}
              etiket="Döviz bakiyeleri"
            />
            <div className="flex flex-col gap-1 text-base text-ink-800">
              <p>
                TL bakiye: <span className="font-medium tutar">{bakiyeSatiri(dovizBakiye.tl_bakiye, 'TL')}</span>
                {' · '}Gerçekleşmemiş kur farkı: <span className="font-medium tutar">{tutarGoster(dovizBakiye.toplam_kur_farki)} TL</span>
              </p>
              {dovizBakiye.eksik_kurlar.length > 0 && (
                <p className="text-warning-800">Şu para birimleri için kur alınamadı: {dovizBakiye.eksik_kurlar.join(', ')}</p>
              )}
              <p className="text-sm text-ink-600">Kur farkı yalnızca bilgi amaçlıdır, kayıt oluşturmaz.</p>
            </div>
          </div>
        </Card>
      )}
      {dovizHata && <Alert tonu="hata">{dovizHata}</Alert>}

      <Card baslik="Cari Ekstresi" aciklama="Tarih aralığını seçip ekstreyi getirin; Excel veya PDF olarak indirin.">
        <div className="flex flex-col gap-6">
          <form onSubmit={filtrele} noValidate className="grid gap-4 sm:grid-cols-[repeat(2,minmax(0,1fr))_auto] sm:items-end">
            <Field etiket="Başlangıç">
              <Input type="date" value={baslangic} onChange={(e) => setBaslangic(e.target.value)} />
            </Field>
            <Field etiket="Bitiş" hata={formHata || undefined}>
              <Input type="date" value={bitis} onChange={(e) => setBitis(e.target.value)} />
            </Field>
            <Button type="submit" variant="ikincil" tamGenislik className="sm:w-auto">
              Ekstreyi getir
            </Button>
          </form>

          <div className="flex flex-wrap gap-2">
            <Button
              variant="hayalet"
              boyut="sm"
              disabled={indiriliyor || yukleniyor || !ekstre}
              onClick={() => void indir('xlsx')}
            >
              Excel indir
            </Button>
            <Button
              variant="hayalet"
              boyut="sm"
              disabled={indiriliyor || yukleniyor || !ekstre}
              onClick={() => void indir('pdf')}
            >
              PDF indir
            </Button>
          </div>

          {indirmeHata && <Alert tonu="hata">{indirmeHata}</Alert>}
          {hata && <Alert tonu="hata">{hata}</Alert>}

          {yukleniyor && !ekstre && <Skeleton etiket="Yükleniyor..." adet={3} />}

          {ekstre && (
            <>
              <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                <div className="flex flex-col gap-1 rounded-md bg-ink-50 p-4">
                  <dt className="text-base text-ink-700">Devir</dt>
                  <dd className="text-lg font-semibold tutar text-ink-900">{bakiyeMetin(ekstre.acilis_bakiyesi)}</dd>
                </div>
                <div className="flex flex-col gap-1 rounded-md bg-ink-50 p-4">
                  <dt className="text-base text-ink-700">Toplam borç</dt>
                  <dd className="text-lg font-semibold tutar text-ink-900">{paraMetin(ekstre.toplam_borc)}</dd>
                </div>
                <div className="flex flex-col gap-1 rounded-md bg-ink-50 p-4">
                  <dt className="text-base text-ink-700">Toplam alacak</dt>
                  <dd className="text-lg font-semibold tutar text-ink-900">{paraMetin(ekstre.toplam_alacak)}</dd>
                </div>
                <div className="flex flex-col gap-1 rounded-md bg-ink-50 p-4">
                  <dt className="text-base text-ink-700">Kapanış bakiyesi</dt>
                  <dd className="text-lg font-semibold tutar text-ink-900">{bakiyeMetin(ekstre.kapanis_bakiyesi)}</dd>
                </div>
              </dl>

              <ResponsiveTable
                columns={ekstreKolonlari(ekstre.doviz_kolonlari)}
                satirlar={ekstreSatirlari}
                satirAnahtari={(s) => s.anahtar}
                etiket="Cari ekstresi"
              />
              {ekstre.satirlar.length === 0 && (
                <p className="text-center text-base text-ink-600">Bu aralıkta hareket yok</p>
              )}
            </>
          )}
        </div>
      </Card>

      {duzenleAcik && cari && (
        <Modal
          acik
          kapat={() => setDuzenleAcik(false)}
          baslik="Cari bilgilerini düzenle"
          altEylemler={
            <>
              <Button variant="ikincil" onClick={() => setDuzenleAcik(false)} disabled={duzenleKaydediliyor}>
                Vazgeç
              </Button>
              <Button type="submit" form="cari-duzenle-formu" yukleniyor={duzenleKaydediliyor}>
                Kaydet
              </Button>
            </>
          }
        >
          <CariFormu
            baslangic={cariFormDegeri(cari)}
            formId="cari-duzenle-formu"
            pasif={tenantView || duzenleKaydediliyor}
            kaydediliyor={duzenleKaydediliyor}
            sunucuHatasi={duzenleHata || undefined}
            altButonGoster={false}
            kaydetMetni="Kaydet"
            onKaydet={duzenleKaydet}
          />
        </Modal>
      )}

      {cari && yonetici && (
        <Card baslik="Tehlikeli işlemler" className="border-danger-100">
          <div className="flex flex-col gap-4">
            <div>
              <p className="font-semibold text-ink-900">Kişisel veri anonimleştirme</p>
              <p className="mt-1 text-base text-ink-700">
                Ünvan, TCKN/vergi no, telefon, e-posta ve adres bilgileri silinir. Pazaryeri siparişlerindeki kişisel
                alanlar maskelenir. Onaylı faturalar ve e-Fatura XML dosyaları yasal saklama yükümlülüğü nedeniyle
                değiştirilmez. Bu işlem geri alınamaz.
              </p>
            </div>
            {anonimMesaj && <Alert tonu="basari">{anonimMesaj}</Alert>}
            {anonimHata && <Alert tonu="hata">{anonimHata}</Alert>}
            {!anonimAcik ? (
              <div>
                <Button
                  variant="ikincil"
                  onClick={() => {
                    setAnonimAcik(true);
                    setAnonimMesaj('');
                  }}
                >
                  Kişisel verileri anonimleştir
                </Button>
              </div>
            ) : (
              <form onSubmit={anonimlestir} className="flex flex-col gap-4 sm:flex-row sm:items-end">
                <Field etiket="Onay için parolanızı girin" zorunlu className="sm:max-w-xs">
                  <Input
                    type="password"
                    autoComplete="current-password"
                    value={anonimParola}
                    onChange={(e) => setAnonimParola(e.target.value)}
                    required
                  />
                </Field>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Button
                    type="submit"
                    variant="tehlike"
                    yukleniyor={anonimMesgul}
                    disabled={anonimParola === ''}
                  >
                    {anonimMesgul ? 'Anonimleştiriliyor...' : 'Evet, anonimleştir'}
                  </Button>
                  <Button
                    variant="ikincil"
                    onClick={() => {
                      setAnonimAcik(false);
                      setAnonimParola('');
                      setAnonimHata('');
                    }}
                  >
                    Vazgeç
                  </Button>
                </div>
              </form>
            )}
          </div>
        </Card>
      )}
    </div>
  );
}

export default function CariDetayPage() {
  return (
    <Suspense fallback={<Skeleton etiket="Cari yükleniyor..." />}>
      <CariDetayIcerik />
    </Suspense>
  );
}
