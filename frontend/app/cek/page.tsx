'use client';

import { Suspense, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { Plus } from 'lucide-react';
import { apiCall, apiJson, hasSession, getErrorMessage } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import type { CariLite } from '@/lib/fatura';
import { paraMetin } from '@/lib/bicim';
import { useBugun } from '@/lib/tarih';
import {
  type Cek,
  type CekTur,
  DURUMLAR,
  DURUM_ETIKET,
  TUR_ETIKET,
  TURLER,
  type VadeKalem,
  type VadeRaporu,
  bugunIso,
  isAcik,
  isAlinan,
  toplamParaMetin,
} from '@/lib/cek';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Input,
  PageHeader,
  ResponsiveTable,
  Select,
  Skeleton,
  Stat,
  type TabloKolonu,
} from '@/components/ui';
import { cekRozetDurumu } from './durum';

const YENI_KAYITLAR: { tur: CekTur; etiket: string }[] = [
  { tur: 'alinan_cek', etiket: 'Yeni Alınan Çek' },
  { tur: 'alacak_senedi', etiket: 'Yeni Alacak Senedi' },
  { tur: 'verilen_cek', etiket: 'Yeni Verilen Çek' },
  { tur: 'borc_senedi', etiket: 'Yeni Borç Senedi' },
];

interface TurOzeti {
  tur: CekTur;
  gelecek: VadeKalem[];
  gecikmis: VadeKalem[];
}

function VadeRaporuKarti({ rapor, cariler }: { rapor: VadeRaporu; cariler: Map<string, string> }) {
  const gecikmisler = rapor.kalemler.filter((k: VadeKalem) => k.gecikmis);
  const gelecekler = rapor.kalemler.filter((k: VadeKalem) => !k.gecikmis);
  const alinanToplamlar = rapor.toplamlar.filter((t) => isAlinan(t.tur));
  const verilenToplamlar = rapor.toplamlar.filter((t) => !isAlinan(t.tur));
  const gecikmisToplam = toplamParaMetin(gecikmisler.map((k) => k.tutar));
  const ozetler: TurOzeti[] = TURLER.map((tur) => ({
    tur,
    gelecek: gelecekler.filter((k) => k.tur === tur),
    gecikmis: gecikmisler.filter((k) => k.tur === tur),
  }));

  const kolonlar: TabloKolonu<TurOzeti>[] = [
    { anahtar: 'tur', baslik: 'Tür', hucre: (s) => TUR_ETIKET[s.tur], mobilde: 'baslik' },
    { anahtar: 'adet', baslik: 'Vadesi gelen', hizala: 'sag', hucre: (s) => s.gelecek.length },
    {
      anahtar: 'tutar',
      baslik: 'Tutar',
      hizala: 'sag',
      hucre: (s) => (s.gelecek.length ? toplamParaMetin(s.gelecek.map((k) => k.tutar)) : '-'),
    },
    {
      anahtar: 'gecikmis',
      baslik: 'Gecikmiş',
      hizala: 'sag',
      hucre: (s) => <span className="text-danger-700">{s.gecikmis.length}</span>,
    },
    {
      anahtar: 'gecikmisTutar',
      baslik: 'Gecikmiş tutar',
      hizala: 'sag',
      hucre: (s) => (
        <span className="text-danger-700">
          {s.gecikmis.length ? toplamParaMetin(s.gecikmis.map((k) => k.tutar)) : '-'}
        </span>
      ),
    },
  ];

  return (
    <Card baslik={`Vade raporu (önümüzdeki ${rapor.gun} gün)`} aciklama={`${rapor.bas} – ${rapor.bit}`}>
      <div className="flex flex-col gap-6">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Stat
            etiket="Tahsil edilecek"
            deger={`${toplamParaMetin(alinanToplamlar.map((t) => t.toplam))} TL`}
            tutar
            altMetin={`${alinanToplamlar.reduce((n, t) => n + t.adet, 0)} kayıt`}
          />
          <Stat
            etiket="Ödenecek"
            deger={`${toplamParaMetin(verilenToplamlar.map((t) => t.toplam))} TL`}
            tutar
            altMetin={`${verilenToplamlar.reduce((n, t) => n + t.adet, 0)} kayıt`}
          />
          <Stat
            etiket="Gecikmiş açık kayıt"
            deger={gecikmisler.length}
            egilim={gecikmisler.length > 0 ? { yon: 'asagi', metin: 'Vadesi geçti', iyi: false } : undefined}
            altMetin={gecikmisler.length > 0 ? `${gecikmisToplam} TL` : 'Yok'}
          />
        </div>

        <ResponsiveTable
          etiket="Vade raporu türe göre"
          columns={kolonlar}
          satirlar={ozetler}
          satirAnahtari={(s) => s.tur}
        />

        {gecikmisler.length > 0 && (
          <Alert tonu="hata" baslik="Gecikmiş açık kayıtlar">
            <ul className="flex flex-col gap-1">
              {gecikmisler.map((k) => (
                <li key={k.id}>
                  <Link
                    href={`/cek/${k.id}`}
                    className="inline-flex min-h-11 items-center font-semibold text-danger-800 underline underline-offset-4 hover:no-underline"
                  >
                    {k.no}
                  </Link>{' '}
                  · vade {k.vade} · {cariler.get(k.cari_id) ?? '-'} · {paraMetin(k.tutar)} TL
                </li>
              ))}
            </ul>
          </Alert>
        )}
      </div>
    </Card>
  );
}

function CekListe() {
  const router = useRouter();
  const [cekler, setCekler] = useState<Cek[]>([]);
  const [cariler, setCariler] = useState<Map<string, string>>(new Map());
  const [rapor, setRapor] = useState<VadeRaporu | null>(null);
  const [raporHata, setRaporHata] = useState('');
  const [tur, setTur] = useState('');
  const [durum, setDurum] = useState('');
  const [vadeBas, setVadeBas] = useState('');
  const [vadeBit, setVadeBit] = useState('');
  const bugun = useBugun(bugunIso);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const tenantView = useTenantView();
  const filtreVar = Boolean(tur || durum || vadeBas || vadeBit);

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    apiJson<CariLite[]>('/api/cari')
      .then((data) => setCariler(new Map(data.map((c) => [c.id, c.unvan]))))
      .catch(() => setCariler(new Map()));
    apiCall('/api/cek/vade-raporu?gun=30')
      .then(async (response) => {
        if (!response.ok) {
          throw new Error(await getErrorMessage(response, 'Vade raporu yüklenemedi'));
        }
        setRapor((await response.json()) as VadeRaporu);
      })
      .catch((err) => setRaporHata(err instanceof Error ? err.message : 'Vade raporu yüklenemedi'));
  }, [router]);

  useEffect(() => {
    if (!hasSession()) return;
    async function yukle() {
      try {
        setIsLoading(true);
        setError('');
        const q = new URLSearchParams({ limit: '500' });
        if (tur) q.set('tur', tur);
        if (durum) q.set('durum', durum);
        if (vadeBas) q.set('vade_bas', vadeBas);
        if (vadeBit) q.set('vade_bit', vadeBit);
        const response = await apiCall(`/api/cek?${q.toString()}`);
        if (!response.ok) {
          throw new Error(await getErrorMessage(response, 'Çek/senetler yüklenemedi'));
        }
        setCekler((await response.json()) as Cek[]);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Çek/senetler yüklenemedi');
      } finally {
        setIsLoading(false);
      }
    }
    yukle();
  }, [tur, durum, vadeBas, vadeBit]);

  function filtreleriTemizle() {
    setTur('');
    setDurum('');
    setVadeBas('');
    setVadeBit('');
  }

  const kolonlar: TabloKolonu<Cek>[] = [
    { anahtar: 'tur', baslik: 'Tür', hucre: (c) => TUR_ETIKET[c.tur] },
    {
      anahtar: 'no',
      baslik: 'No',
      mobilde: 'baslik',
      hucre: (c) => (
        <Link
          href={`/cek/${c.id}`}
          className="inline-flex min-h-11 items-center whitespace-nowrap font-semibold text-brand-700 underline underline-offset-4 hover:no-underline"
        >
          {c.no}
        </Link>
      ),
    },
    { anahtar: 'banka', baslik: 'Banka', hucre: (c) => c.banka_adi ?? '-' },
    {
      anahtar: 'vade',
      baslik: 'Vade',
      mobilde: 'alt',
      hucre: (c) => {
        const gecikmis = isAcik(c.durum) && !!bugun && c.vade < bugun;
        return (
          <span className={`whitespace-nowrap${gecikmis ? ' font-semibold text-danger-700' : ''}`}>
            {c.vade}
            {gecikmis && <span className="ms-2 text-sm">(gecikmiş)</span>}
          </span>
        );
      },
    },
    {
      anahtar: 'tutar',
      baslik: 'Tutar',
      hizala: 'sag',
      hucre: (c) => <span className="tutar whitespace-nowrap">{paraMetin(c.tutar, { birim: c.para_birimi })}</span>,
    },
    { anahtar: 'cari', baslik: 'Cari', hucre: (c) => cariler.get(c.cari_id) ?? '-' },
    {
      anahtar: 'durum',
      baslik: 'Durum',
      hucre: (c) => <Badge durum={cekRozetDurumu(c.durum)}>{DURUM_ETIKET[c.durum] ?? c.durum}</Badge>,
    },
  ];

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <div className="flex flex-col gap-4">
        <PageHeader
          baslik="Çek / Senet"
          aciklama="Alınan ve verilen çek ile senetlerinizi vade ve durumlarıyla takip edin."
        />
        <div className="flex flex-wrap gap-3">
          {YENI_KAYITLAR.map((k, indeks) => (
            <Button
              key={k.tur}
              variant={indeks === 0 ? 'birincil' : 'ikincil'}
              ikon={Plus}
              disabled={tenantView}
              onClick={() => router.push(`/cek/yeni?tur=${k.tur}`)}
            >
              {k.etiket}
            </Button>
          ))}
        </div>
      </div>

      {tenantView && <Alert tonu="uyari">Salt okunur görünüm</Alert>}
      {raporHata && <Alert tonu="hata">{raporHata}</Alert>}
      {!raporHata && !rapor && <Skeleton varyant="kart" adet={1} etiket="Vade raporu yükleniyor" />}
      {rapor && <VadeRaporuKarti rapor={rapor} cariler={cariler} />}

      <Card baslik="Çek ve senetler" aciklama="Vade tarihine göre sıralı liste.">
        <div className="flex flex-col gap-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Field etiket="Tür">
              <Select id="f-tur" value={tur} onChange={(e) => setTur(e.target.value)}>
                <option value="">Tümü</option>
                {TURLER.map((t) => (
                  <option key={t} value={t}>
                    {TUR_ETIKET[t]}
                  </option>
                ))}
              </Select>
            </Field>
            <Field etiket="Durum">
              <Select id="f-durum" value={durum} onChange={(e) => setDurum(e.target.value)}>
                <option value="">Tümü</option>
                {DURUMLAR.map((d) => (
                  <option key={d} value={d}>
                    {DURUM_ETIKET[d]}
                  </option>
                ))}
              </Select>
            </Field>
            <Field etiket="Vade başlangıç">
              <Input
                id="f-vade-bas"
                type="date"
                value={vadeBas}
                max={vadeBit || undefined}
                onChange={(e) => setVadeBas(e.target.value)}
              />
            </Field>
            <Field etiket="Vade bitiş">
              <Input
                id="f-vade-bit"
                type="date"
                value={vadeBit}
                min={vadeBas || undefined}
                onChange={(e) => setVadeBit(e.target.value)}
              />
            </Field>
          </div>

          {filtreVar && (
            <div className="flex justify-end">
              <Button variant="ikincil" boyut="sm" onClick={filtreleriTemizle}>
                Filtreleri temizle
              </Button>
            </div>
          )}

          {error && <Alert tonu="hata">{error}</Alert>}

          {isLoading ? (
            <Skeleton varyant="satir" adet={4} etiket="Çek ve senetler yükleniyor" />
          ) : (
            <ResponsiveTable
              etiket="Çek ve senet listesi"
              columns={kolonlar}
              satirlar={cekler}
              satirAnahtari={(c) => c.id}
              bos={
                filtreVar ? (
                  <EmptyState
                    baslik="Filtreye uyan kayıt yok"
                    aciklama="Filtreleri temizleyip tüm çek ve senetleri görebilirsiniz."
                    eylem={
                      <Button variant="ikincil" onClick={filtreleriTemizle}>
                        Filtreleri temizle
                      </Button>
                    }
                  />
                ) : (
                  <EmptyState
                    baslik="Henüz çek veya senet yok"
                    aciklama="Alınan ya da verilen çekleri kaydederek vadelerini takip edin."
                    eylem={
                      tenantView ? undefined : (
                        <Button variant="birincil" ikon={Plus} onClick={() => router.push('/cek/yeni?tur=alinan_cek')}>
                          Yeni Alınan Çek
                        </Button>
                      )
                    }
                  />
                )
              }
            />
          )}
        </div>
      </Card>
    </div>
  );
}

export default function CekListePage() {
  return (
    <Suspense fallback={<Skeleton varyant="satir" adet={3} etiket="Yükleniyor" />}>
      <CekListe />
    </Suspense>
  );
}
