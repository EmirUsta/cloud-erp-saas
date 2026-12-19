'use client';

import { FormEvent, KeyboardEvent, Suspense, useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { ArrowLeft, Plus } from 'lucide-react';
import { apiCall, apiJson, hasSession, isTenantView, getErrorMessage } from '@/lib/api';
import { Alert, Button, Card, Field, Input, PageHeader, Select, Skeleton } from '@/components/ui';
import { CariSecici } from '@/components/CariSecici';
import {
  Fatura,
  KUR_KAYNAK_ETIKET,
  KurKaynak,
  PARA_BIRIMLERI,
  kurGirdiGecerli,
  kurMetin,
  kurusMetin,
  parseKur,
  tlToplamHesapla,
} from '@/lib/fatura';
import { Depo, depoEtiket } from '@/lib/stok';
import { stopajKurus, stopajOran } from '@/lib/beyan';
import { SatirEditor } from './SatirEditor';
import {
  Satir,
  Urun,
  belgeKurusHesapla,
  birimFiyatDegeri,
  bosSatir,
  brutKurus,
  satirGirdisi,
  satirKurusHesapla,
} from './satir';

interface KurCevap {
  para_birimi: string;
  tur: string;
  kur: string;
  kaynak: KurKaynak;
  istenen_tarih: string;
  gercek_tarih: string;
}

function bugun(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

let bugunAnlik = '';

function bugunAboneligi(degis: () => void): () => void {
  bugunAnlik = bugun();
  degis();
  return () => {};
}

function bugunGorunumu(): string {
  return bugunAnlik;
}

function bugunSunucuGorunumu(): string {
  return '';
}

function OzetSatiri({ etiket, deger, vurgu = false }: { etiket: string; deger: string; vurgu?: boolean }) {
  return (
    <div
      className={
        vurgu
          ? 'flex items-baseline justify-between gap-4 border-t border-kenar pt-3 text-xl text-ink-900'
          : 'flex items-baseline justify-between gap-4'
      }
    >
      {etiket}:{' '}
      <span className={vurgu ? 'tutar text-end font-bold' : 'tutar text-end font-medium text-ink-900'}>{deger}</span>
    </div>
  );
}

function YeniFatura() {
  const router = useRouter();
  const params = useSearchParams();
  const tip = params.get('tip') === 'alis' ? 'alis' : 'satis';
  const [urunler, setUrunler] = useState<Urun[]>([]);
  const [cariId, setCariId] = useState(() => {
    const ilk = params.get('cari') ?? '';
    return /^[A-Za-z0-9-]{1,64}$/.test(ilk) ? ilk : '';
  });
  const bugunDegeri = useSyncExternalStore(bugunAboneligi, bugunGorunumu, bugunSunucuGorunumu);
  const [tarihSecimi, setTarihSecimi] = useState<string | null>(null);
  const tarih = tarihSecimi ?? bugunDegeri;
  const [vade, setVade] = useState('');
  const [depolar, setDepolar] = useState<Depo[]>([]);
  const [depoId, setDepoId] = useState('');
  const [aciklama, setAciklama] = useState('');
  const [paraBirimi, setParaBirimi] = useState<string>('TRY');
  const [kur, setKur] = useState('');
  const [kurBilgi, setKurBilgi] = useState<KurCevap | null>(null);
  const [kurYukleniyor, setKurYukleniyor] = useState(false);
  const [kurHata, setKurHata] = useState('');
  const [satirlar, setSatirlar] = useState<Satir[]>(() => [bosSatir()]);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState('');
  const alanRef = useRef<HTMLDivElement>(null);
  const odakSon = useRef(false);

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    if (isTenantView()) {
      router.push('/fatura');
      return;
    }
    Promise.all([
      apiJson<Urun[]>('/api/stok'),
      apiJson<Depo[]>('/api/stok/depolar?aktif=true'),
    ])
      .then(([u, d]) => {
        setUrunler(u.filter((x) => x.aktif));
        setDepolar(d);
        setDepoId(d.find((x) => x.varsayilan)?.id ?? d[0]?.id ?? '');
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Veriler yüklenemedi'))
      .finally(() => setIsLoading(false));
  }, [router]);

  useEffect(() => {
    if (odakSon.current) {
      odakSon.current = false;
      const kutular = alanRef.current?.querySelectorAll<HTMLElement>('[data-satir]');
      const son = kutular?.[kutular.length - 1];
      son?.querySelector<HTMLElement>('select')?.focus();
    }
  }, [satirlar.length]);

  const dovizli = paraBirimi !== 'TRY';
  const kurGecersiz = dovizli && !kurGirdiGecerli(kur);
  const kurMikro = dovizli ? parseKur(kur) : null;

  const girdiler = useMemo(() => satirlar.map(satirGirdisi), [satirlar]);

  const toplam = useMemo(() => belgeKurusHesapla(satirlar), [satirlar]);

  const ozet = useMemo(() => {
    let brut = BigInt(0);
    const kirilim = new Map<number, { matrah: bigint; kdv: bigint }>();
    satirlar.forEach((s) => {
      brut += brutKurus(s);
      const r = satirKurusHesapla(s);
      const onceki = kirilim.get(s.kdv_orani) ?? { matrah: BigInt(0), kdv: BigInt(0) };
      kirilim.set(s.kdv_orani, { matrah: onceki.matrah + r.matrah, kdv: onceki.kdv + r.kdv });
    });
    return { brut, kirilim: [...kirilim.entries()].sort((a, b) => a[0] - b[0]) };
  }, [satirlar]);

  const stopaj = useMemo(() => {
    let belge = BigInt(0);
    let tl = BigInt(0);
    satirlar.forEach((s, i) => {
      const oran = tip === 'alis' ? stopajOran(s.stopaj_turu) : null;
      if (oran === null) return;
      belge += stopajKurus(satirKurusHesapla(s).matrah, oran);
      if (kurMikro !== null) {
        tl += stopajKurus(tlToplamHesapla([girdiler[i]], kurMikro).matrah, oran);
      }
    });
    return { belge, tl: kurMikro !== null ? tl : null };
  }, [satirlar, girdiler, tip, kurMikro]);

  const tlToplam = useMemo(
    () => (kurMikro !== null ? tlToplamHesapla(girdiler, kurMikro) : null),
    [girdiler, kurMikro]
  );

  const iskonto = ozet.brut - toplam.matrah;
  const netBelge = toplam.genel - stopaj.belge;
  const netEtiket = stopaj.belge > BigInt(0) ? 'Net ödenecek' : 'Genel Toplam';

  let kurIpucu: string | undefined;
  if (!kurGecersiz) {
    if (!kur.trim()) kurIpucu = 'Onayda TCMB döviz alış kuru otomatik alınır.';
    else if (!kurBilgi) kurIpucu = 'Girilen kur elle girilmiş olarak kaydedilir.';
  }

  async function tcmbKuruGetir() {
    if (!tarih) {
      setKurHata('Önce fatura tarihini seçiniz');
      return;
    }
    setKurYukleniyor(true);
    setKurHata('');
    try {
      const q = new URLSearchParams({ tarih, para_birimi: paraBirimi, tur: 'doviz_alis' });
      const response = await apiCall(`/api/doviz/kur?${q.toString()}`);
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'TCMB kuru alınamadı'));
      }
      const veri = (await response.json()) as KurCevap;
      setKur(kurMetin(String(veri.kur)));
      setKurBilgi(veri);
    } catch (err) {
      setKurBilgi(null);
      setKurHata(err instanceof Error ? err.message : 'TCMB kuru alınamadı');
    } finally {
      setKurYukleniyor(false);
    }
  }

  function paraBirimiDegistir(yeni: string) {
    setParaBirimi(yeni);
    setKur('');
    setKurBilgi(null);
    setKurHata('');
  }

  function guncelle(key: number, patch: Partial<Satir>) {
    setSatirlar((prev) => prev.map((s) => (s.key === key ? { ...s, ...patch } : s)));
  }

  function urunSec(key: number, urunId: string) {
    const u = urunler.find((x) => x.id === urunId);
    if (!u) {
      guncelle(key, { urun_id: '' });
      return;
    }
    guncelle(key, {
      urun_id: u.id,
      birim: u.birim,
      birim_fiyat: birimFiyatDegeri(tip === 'satis' ? u.satis_fiyati : u.alis_fiyati),
      kdv_orani: u.kdv_orani,
    });
  }

  function satirEkle() {
    odakSon.current = true;
    setSatirlar((prev) => [...prev, bosSatir()]);
  }

  function satirSil(key: number) {
    setSatirlar((prev) => (prev.length > 1 ? prev.filter((s) => s.key !== key) : prev));
  }

  function tusBas(e: KeyboardEvent<HTMLInputElement>, idx: number) {
    if (e.key !== 'Enter') return;
    e.preventDefault();
    if (idx === satirlar.length - 1) {
      satirEkle();
      return;
    }
    const kutular = alanRef.current?.querySelectorAll<HTMLElement>('[data-satir]');
    kutular?.[idx + 1]?.querySelector<HTMLElement>('select')?.focus();
  }

  async function kaydet(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!cariId) {
      setError('Cari seçiniz');
      return;
    }
    if (kurGecersiz) {
      setError("Kur geçersiz: 0'dan büyük ve en fazla 6 ondalık basamaklı olmalı");
      return;
    }
    setIsSaving(true);
    setError('');
    try {
      const body = {
        tip,
        cari_id: cariId,
        tarih,
        vade_tarihi: vade || null,
        para_birimi: paraBirimi,
        ...(dovizli && kur.trim() && !kurBilgi ? { kur: kur.trim().replace(',', '.') } : {}),
        depo_id: depoId || null,
        aciklama: aciklama || null,
        satirlar: satirlar.map((s) => {
          const line: Record<string, unknown> = {
            urun_id: s.urun_id || null,
            miktar: s.miktar,
            birim: s.birim || 'adet',
            birim_fiyat: s.birim_fiyat || '0',
            iskonto_yuzde: s.iskonto_yuzde === '' ? null : s.iskonto_yuzde,
            kdv_orani: s.kdv_orani,
          };

          if (s.kdv_orani === 0 && s.istisna_kodu) {
            line.istisna_kodu = s.istisna_kodu;
          }
          if (s.kdv_orani === 0 && s.istisna_sebebi) {
            line.istisna_sebebi = s.istisna_sebebi;
          }

          if (tip === 'alis' && s.stopaj_turu) {
            line.stopaj_turu = s.stopaj_turu;
          }

          if (s.tevkifat_ac && s.kdv_orani > 0) {
            const pay = parseInt(String(s.tevkifat_pay), 10);
            const payda = parseInt(String(s.tevkifat_payda), 10);
            if (!isNaN(pay) && !isNaN(payda) && payda > 0) {
              line.tevkifat_pay = pay;
              line.tevkifat_payda = payda;
            }
            if (s.tevkifat_kodu) {
              line.tevkifat_kodu = s.tevkifat_kodu;
            }
          }

          return line;
        }),
      };
      const response = await apiCall('/api/fatura', { method: 'POST', body: JSON.stringify(body) });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'Fatura kaydedilemedi'));
      }
      const fatura = (await response.json()) as Fatura;
      router.push(`/fatura/${fatura.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Fatura kaydedilemedi');
      setIsSaving(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        baslik={tip === 'satis' ? 'Yeni Satış Faturası' : 'Yeni Alış Faturası'}
        geri={
          <Link
            href="/fatura"
            className="inline-flex min-h-11 items-center gap-2 rounded-md font-semibold text-brand-700 hover:underline"
          >
            <ArrowLeft aria-hidden="true" className="size-5" />
            Faturalara dön
          </Link>
        }
      />

      {error && <Alert tonu="hata">{error}</Alert>}

      {isLoading ? (
        <Skeleton varyant="kart" adet={2} etiket="Fatura formu yükleniyor" />
      ) : (
        <form
          id="fatura-form"
          onSubmit={kaydet}
          className="grid gap-6 pb-44 lg:grid-cols-[minmax(0,1fr)_22rem] lg:items-start lg:pb-0"
        >
          <div className="flex min-w-0 flex-col gap-6">
            <Card baslik="Fatura bilgileri">
              <div className="grid gap-5 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <CariSecici id="cari" label="Cari" value={cariId} onChange={(id) => setCariId(id)} required />
                </div>
                <Field etiket="Tarih" id="tarih" zorunlu>
                  <Input
                    type="date"
                    value={tarih}
                    required
                    onChange={(e) => {
                      setTarihSecimi(e.target.value);
                      setKurBilgi(null);
                    }}
                  />
                </Field>
                <Field etiket="Vade Tarihi" id="vade">
                  <Input type="date" value={vade} onChange={(e) => setVade(e.target.value)} />
                </Field>
                <Field etiket="Para Birimi" id="para-birimi">
                  <Select value={paraBirimi} onChange={(e) => paraBirimiDegistir(e.target.value)}>
                    {PARA_BIRIMLERI.map((pb) => (
                      <option key={pb} value={pb}>
                        {pb}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field etiket="Depo" id="depo">
                  <Select value={depoId} onChange={(e) => setDepoId(e.target.value)}>
                    {depolar.length === 0 && <option value="">Aktif depo yok</option>}
                    {depolar.map((d) => (
                      <option key={d.id} value={d.id}>
                        {depoEtiket(d)}
                      </option>
                    ))}
                  </Select>
                </Field>
                {dovizli && (
                  <div className="flex flex-col gap-3 sm:col-span-2">
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
                      <Field
                        etiket="Kur (TL)"
                        id="kur"
                        className="min-w-0 flex-1"
                        hata={kurGecersiz ? "Kur geçersiz: 0'dan büyük, en fazla 6 ondalık basamak" : undefined}
                        ipucu={kurIpucu}
                      >
                        <Input
                          inputMode="decimal"
                          value={kur}
                          placeholder="Örn. 32,1234"
                          onChange={(e) => {
                            setKur(e.target.value);
                            setKurBilgi(null);
                            setKurHata('');
                          }}
                        />
                      </Field>
                      <Button
                        variant="ikincil"
                        onClick={tcmbKuruGetir}
                        disabled={!tarih}
                        yukleniyor={kurYukleniyor}
                        tamGenislik
                        className="sm:w-auto"
                      >
                        TCMB kurunu getir
                      </Button>
                    </div>
                    {kurHata && <Alert tonu="hata">{kurHata}</Alert>}
                    {kurBilgi && (
                      <div className="flex flex-col gap-1 text-sm text-ink-700">
                        <p>
                          {kurBilgi.para_birimi} alış kuru:{' '}
                          <span className="font-medium">{kurMetin(kurBilgi.kur)}</span> · Kaynak:{' '}
                          {KUR_KAYNAK_ETIKET[kurBilgi.kaynak] ?? kurBilgi.kaynak} · Kur tarihi: {kurBilgi.gercek_tarih}
                        </p>
                        {kurBilgi.gercek_tarih !== kurBilgi.istenen_tarih && (
                          <p className="text-warning-800">
                            {kurBilgi.istenen_tarih} için kur yayımlanmadığından {kurBilgi.gercek_tarih} tarihli kur getirildi.
                          </p>
                        )}
                        <p>Kur onayda TCMB kaynağıyla sabitlenir; elle değiştirirseniz elle girilmiş sayılır.</p>
                      </div>
                    )}
                  </div>
                )}
                <Field etiket="Açıklama" id="aciklama" className="sm:col-span-2">
                  <Input value={aciklama} onChange={(e) => setAciklama(e.target.value)} />
                </Field>
              </div>
            </Card>

            <Card baslik="Satırlar" aciklama="Ürün seçildiğinde fiyat ve KDV oranı otomatik dolar.">
              <SatirEditor
                satirlar={satirlar}
                tip={tip}
                urunler={urunler}
                paraBirimi={paraBirimi}
                alanRef={alanRef}
                guncelle={guncelle}
                urunSec={urunSec}
                satirSil={satirSil}
                tusBas={tusBas}
              />
              <div className="mt-5">
                <Button variant="ikincil" ikon={Plus} tamGenislik onClick={satirEkle} className="sm:w-auto">
                  Satır Ekle
                </Button>
              </div>
            </Card>
          </div>

          <aside className="flex flex-col gap-6 lg:sticky lg:top-6">
            <Card baslik="Özet">
              <div className="flex flex-col gap-3 text-base text-ink-700">
                <OzetSatiri etiket="Ara toplam" deger={`${kurusMetin(ozet.brut)} ${paraBirimi}`} />
                {iskonto > BigInt(0) && (
                  <OzetSatiri etiket="İskonto" deger={`-${kurusMetin(iskonto)} ${paraBirimi}`} />
                )}
                <OzetSatiri etiket="Matrah" deger={`${kurusMetin(toplam.matrah)} ${paraBirimi}`} />
                {ozet.kirilim.length > 0 && (
                  <div className="flex flex-col gap-2 rounded-md bg-ink-50 p-3 text-sm text-ink-700">
                    {ozet.kirilim.map(([oran, v]) => (
                      <div key={oran} className="flex items-baseline justify-between gap-3">
                        <span>%{oran} oranı</span>
                        <span className="tutar text-end">
                          {kurusMetin(v.matrah)} · KDV {kurusMetin(v.kdv)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
                <OzetSatiri etiket="KDV" deger={`${kurusMetin(toplam.kdv)} ${paraBirimi}`} />
                {toplam.tevkifat > BigInt(0) && (
                  <OzetSatiri etiket="Tevkifat" deger={`-${kurusMetin(toplam.tevkifat)} ${paraBirimi}`} />
                )}
                {stopaj.belge > BigInt(0) && (
                  <OzetSatiri etiket="Stopaj" deger={`-${kurusMetin(stopaj.belge)} ${paraBirimi}`} />
                )}
                <OzetSatiri etiket={netEtiket} deger={`${kurusMetin(netBelge)} ${paraBirimi}`} vurgu />
              </div>

              {tlToplam && (
                <div className="mt-4 flex flex-col gap-3 border-t border-kenar pt-4 text-base text-ink-700">
                  <p className="text-sm font-semibold text-ink-900">TL karşılığı (kur {kurMetin(kur)})</p>
                  <OzetSatiri etiket="Matrah" deger={`${kurusMetin(tlToplam.matrah)} TL`} />
                  <OzetSatiri etiket="KDV" deger={`${kurusMetin(tlToplam.kdv)} TL`} />
                  {tlToplam.tevkifat > BigInt(0) && (
                    <OzetSatiri etiket="Tevkifat" deger={`-${kurusMetin(tlToplam.tevkifat)} TL`} />
                  )}
                  {stopaj.tl !== null && stopaj.tl > BigInt(0) && (
                    <OzetSatiri etiket="Stopaj" deger={`-${kurusMetin(stopaj.tl)} TL`} />
                  )}
                  <OzetSatiri
                    etiket={stopaj.tl !== null && stopaj.tl > BigInt(0) ? 'Net ödenecek' : 'Genel Toplam'}
                    deger={`${kurusMetin(tlToplam.genel - (stopaj.tl ?? BigInt(0)))} TL`}
                    vurgu
                  />
                </div>
              )}

              <p className="mt-4 text-sm text-ink-600">
                Önizleme yalnızca bilgi amaçlıdır; kaydedilen tutarlar sunucudan gelir.
              </p>
              <div className="mt-5 hidden lg:block">
                <Button type="submit" tamGenislik yukleniyor={isSaving}>
                  {isSaving ? 'Kaydediliyor...' : 'Taslak Kaydet'}
                </Button>
              </div>
            </Card>
          </aside>

          <div className="fixed inset-x-0 bottom-[calc(5.5rem+env(safe-area-inset-bottom))] z-30 border-t border-kenar bg-yuzey px-4 py-3 shadow-lg lg:hidden">
            <div className="mx-auto flex max-w-xl items-center justify-between gap-4">
              <div className="min-w-0">
                <p className="text-sm text-ink-600">{netEtiket}</p>
                <p className="tutar text-xl font-bold text-ink-900">
                  {kurusMetin(netBelge)} {paraBirimi}
                </p>
              </div>
              <Button type="submit" yukleniyor={isSaving} className="shrink-0">
                {isSaving ? 'Kaydediliyor...' : 'Taslak Kaydet'}
              </Button>
            </div>
          </div>
        </form>
      )}
    </div>
  );
}

export default function YeniFaturaPage() {
  return (
    <Suspense fallback={<Skeleton varyant="kart" adet={2} etiket="Fatura formu yükleniyor" />}>
      <YeniFatura />
    </Suspense>
  );
}
