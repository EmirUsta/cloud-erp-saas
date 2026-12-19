'use client';

import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { useRouter } from 'next/navigation';
import { Landmark } from 'lucide-react';
import { apiCall, apiJson, getErrorMessage, hasSession } from '@/lib/api';
import { useYukleme } from '@/lib/useYukleme';
import { useTenantView } from '@/lib/tenantView';
import { CariSecici } from '@/components/CariSecici';
import { hataMesaji, type Fatura } from '@/lib/fatura';
import { paraMetin, zamanTarihMetin } from '@/lib/bicim';
import {
  type BankaHesap,
  type Ekstre,
  type EkstreSatir,
  SATIR_DURUM_ETIKET,
  type TopluSonuc,
  ekstreYukle,
  guvenSeviye,
} from '@/lib/banka';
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
  Select,
  Skeleton,
  type BadgeDurum,
  type TabloKolonu,
} from '@/components/ui';

interface Cari {
  id: string;
  unvan: string;
}

interface OnayHedef {
  satir: EkstreSatir;
  cariId: string;
  faturaId: string | null;
  faturaNo: string | null;
}

interface Eslestirme {
  satir: EkstreSatir;
  cariId: string;
  faturaId: string;
}

type DurumFiltre = 'bekliyor' | 'eslesti' | 'yok_sayildi';

const CARI_AD_PARALEL = 8;
const DURUM_FILTRELERI: DurumFiltre[] = ['bekliyor', 'eslesti', 'yok_sayildi'];

function guvenRozeti(guven: string): { etiket: string; durum: BadgeDurum } {
  const { etiket } = guvenSeviye(guven);
  if (etiket === 'Yüksek') return { etiket, durum: 'onayli' };
  if (etiket === 'Orta') return { etiket, durum: 'beklemede' };
  return { etiket, durum: 'iptal' };
}

export default function BankaPage() {
  const router = useRouter();
  const tenantView = useTenantView();
  const dosyaRef = useRef<HTMLInputElement>(null);
  const [hesaplar, setHesaplar] = useState<BankaHesap[]>([]);
  const [cariAd, setCariAd] = useState<Map<string, string>>(new Map());
  const [hesapId, setHesapId] = useState('');
  const [ekstreler, setEkstreler] = useState<Ekstre[]>([]);
  const [satirlar, setSatirlar] = useState<EkstreSatir[]>([]);
  const [durum, setDurum] = useState<DurumFiltre>('bekliyor');
  const [yukleniyor, setYukleniyor] = useState(true);
  const [satirYukleniyor, setSatirYukleniyor] = useState(false);
  const [hata, setHata] = useState('');
  const [bilgi, setBilgi] = useState('');
  const [dosya, setDosya] = useState<File | null>(null);
  const [yukleniyorDosya, setYukleniyorDosya] = useState(false);
  const [dosyaHata, setDosyaHata] = useState('');
  const [esik, setEsik] = useState(90);
  const [topluOnay, setTopluOnay] = useState(false);
  const [topluSonuc, setTopluSonuc] = useState<TopluSonuc | null>(null);
  const [topluSatirlar, setTopluSatirlar] = useState<EkstreSatir[]>([]);
  const [islemde, setIslemde] = useState(false);
  const [onayHedef, setOnayHedef] = useState<OnayHedef | null>(null);
  const [eslestirme, setEslestirme] = useState<Eslestirme | null>(null);
  const [faturalar, setFaturalar] = useState<Fatura[]>([]);
  const [faturaYukleniyor, setFaturaYukleniyor] = useState(false);
  const [faturaHata, setFaturaHata] = useState('');

  const onerilenCariIdleri = useMemo(
    () => [...new Set(satirlar.map((s) => s.onerilen_cari_id).filter((id): id is string => id !== null))],
    [satirlar],
  );
  const hesap = hesaplar.find((h) => h.id === hesapId);

  const yukleSatirlar = useCallback(async (hid: string, d: DurumFiltre) => {
    setSatirYukleniyor(true);
    try {
      const [s, e] = await Promise.all([
        apiJson<EkstreSatir[]>(`/api/banka/satirlar?hesap_id=${hid}&durum=${d}&limit=500`),
        apiJson<Ekstre[]>(`/api/banka/ekstre?hesap_id=${hid}`),
      ]);
      setSatirlar(s);
      setEkstreler(e);
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Satırlar yüklenemedi');
    } finally {
      setSatirYukleniyor(false);
    }
  }, []);

  useEffect(() => {
    const eksik = onerilenCariIdleri.filter((id) => !cariAd.has(id));
    if (eksik.length === 0) return;
    const denetleyici = new AbortController();
    (async () => {
      for (let i = 0; i < eksik.length; i += CARI_AD_PARALEL) {
        const sonuc = await Promise.all(
          eksik.slice(i, i + CARI_AD_PARALEL).map((id) =>
            apiJson<Cari>(`/api/cari/${id}`, { signal: denetleyici.signal }).catch(() => null),
          ),
        );
        if (denetleyici.signal.aborted) return;
        const kayitlar = sonuc.filter((c): c is Cari => c !== null);
        if (kayitlar.length > 0) {
          setCariAd((p) => {
            const yeni = new Map(p);
            for (const c of kayitlar) yeni.set(c.id, c.unvan);
            return yeni;
          });
        }
      }
    })();
    return () => denetleyici.abort();
  }, [onerilenCariIdleri, cariAd]);

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    (async () => {
      try {
        const h = await apiJson<BankaHesap[]>('/api/kasa/hesaplar');
        const banka = h.filter((x) => x.tip === 'banka');
        setHesaplar(banka);
        if (banka.length > 0) setHesapId(banka[0].id);
      } catch (err) {
        setHata(err instanceof Error ? err.message : 'Veriler yüklenemedi');
      } finally {
        setYukleniyor(false);
      }
    })();
  }, [router]);

  const satirlariYukle = useCallback(() => {
    if (hesapId) void yukleSatirlar(hesapId, durum);
  }, [hesapId, durum, yukleSatirlar]);
  useYukleme(satirlariYukle);

  async function handleYukle(e: FormEvent) {
    e.preventDefault();
    setDosyaHata('');
    setBilgi('');
    if (!hesapId || !dosya) {
      setDosyaHata('Hesap ve dosya seçiniz.');
      return;
    }
    const ad = dosya.name.toLowerCase();
    if (!ad.endsWith('.csv') && !ad.endsWith('.xlsx')) {
      setDosyaHata('Yalnızca .csv veya .xlsx dosyaları yüklenebilir.');
      return;
    }
    setYukleniyorDosya(true);
    try {
      const r = await ekstreYukle(hesapId, dosya);
      setBilgi(
        `Ekstre yüklendi: ${r.toplam_satir} satır, ${r.eklenen} eklendi, ${r.mukerrer_atlanan} mükerrer atlandı, ${r.onerili} satıra öneri üretildi.`,
      );
      setDosya(null);
      if (dosyaRef.current) dosyaRef.current.value = '';
      await yukleSatirlar(hesapId, durum);
    } catch (err) {
      setDosyaHata(err instanceof Error ? err.message : 'Ekstre yüklenemedi');
    } finally {
      setYukleniyorDosya(false);
    }
  }

  function onayAc(satir: EkstreSatir) {
    setHata('');
    if (satir.onerilen_cari_id) {
      setOnayHedef({
        satir,
        cariId: satir.onerilen_cari_id,
        faturaId: satir.onerilen_fatura_id,
        faturaNo: null,
      });
      return;
    }
    setFaturalar([]);
    setFaturaHata('');
    setEslestirme({ satir, cariId: '', faturaId: '' });
  }

  async function cariSecildi(cariId: string) {
    setEslestirme((e) => (e ? { ...e, cariId, faturaId: '' } : e));
    setFaturalar([]);
    setFaturaHata('');
    if (!cariId) return;
    setFaturaYukleniyor(true);
    try {
      const f = await apiJson<Fatura[]>(`/api/fatura?cari_id=${cariId}&durum=onayli`);
      setFaturalar(f);
    } catch (err) {
      setFaturaHata(err instanceof Error ? err.message : 'Faturalar yüklenemedi');
    } finally {
      setFaturaYukleniyor(false);
    }
  }

  function eslestirmeDevam() {
    if (!eslestirme || !eslestirme.cariId) return;
    const fatura = faturalar.find((x) => x.id === eslestirme.faturaId);
    setOnayHedef({
      satir: eslestirme.satir,
      cariId: eslestirme.cariId,
      faturaId: eslestirme.faturaId || null,
      faturaNo: fatura?.no ?? null,
    });
    setEslestirme(null);
  }

  async function onayla() {
    if (!onayHedef) return;
    setIslemde(true);
    setHata('');
    try {
      const body: { cari_id: string; fatura_id?: string } = { cari_id: onayHedef.cariId };
      if (onayHedef.faturaId) body.fatura_id = onayHedef.faturaId;
      const res = await apiCall(`/api/banka/satirlar/${onayHedef.satir.id}/onayla`, {
        method: 'POST',
        body: JSON.stringify(body),
      });
      if (!res.ok) throw new Error(await getErrorMessage(res, 'Satır onaylanamadı'));
      setBilgi('Satır onaylandı, kasa hareketi oluşturuldu.');
      setOnayHedef(null);
      await yukleSatirlar(hesapId, durum);
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Satır onaylanamadı');
      setOnayHedef(null);
    } finally {
      setIslemde(false);
    }
  }

  async function yoksay(satir: EkstreSatir) {
    setIslemde(true);
    setHata('');
    try {
      const res = await apiCall(`/api/banka/satirlar/${satir.id}/yoksay`, { method: 'POST' });
      if (!res.ok) throw new Error(await getErrorMessage(res, 'Satır yok sayılamadı'));
      setBilgi('Satır yok sayıldı.');
      await yukleSatirlar(hesapId, durum);
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Satır yok sayılamadı');
    } finally {
      setIslemde(false);
    }
  }

  const etkilenen = useMemo(
    () =>
      satirlar.filter((s) => s.durum === 'bekliyor' && s.onerilen_cari_id && parseFloat(s.guven) >= esik),
    [satirlar, esik],
  );

  function topluAc() {
    setTopluSatirlar(etkilenen);
    setTopluSonuc(null);
    setTopluOnay(true);
  }

  async function topluOnayla() {
    setIslemde(true);
    setHata('');
    try {
      const res = await apiCall('/api/banka/satirlar/toplu-onayla', {
        method: 'POST',
        body: JSON.stringify({ esik, hesap_id: hesapId }),
      });
      if (!res.ok) throw new Error(await hataMesaji(res, 'Toplu onay başarısız'));
      setTopluSonuc((await res.json()) as TopluSonuc);
      setTopluOnay(false);
      await yukleSatirlar(hesapId, durum);
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Toplu onay başarısız');
      setTopluOnay(false);
    } finally {
      setIslemde(false);
    }
  }

  function hareketOzet(satir: EkstreSatir, cariId: string) {
    const giris = parseFloat(satir.tutar) >= 0;
    const mutlak = satir.tutar.replace('-', '');
    return {
      tur: giris ? 'Tahsilat' : 'Ödeme',
      tutar: paraMetin(mutlak),
      cari: cariAd.get(cariId) || 'Bilinmeyen cari',
    };
  }

  function satirOnayMetni(h: OnayHedef): string {
    const o = hareketOzet(h.satir, h.cariId);
    const fatura = h.faturaId ? `, fatura ${h.faturaNo ?? 'seçili fatura'}` : ', faturaya bağlanmadan';
    return `Bu satır onaylanınca ${o.tur} hareketi oluşturulacak: tutar ${o.tutar} ${hesap?.para_birimi ?? ''}, cari ${o.cari}${fatura}. Devam edilsin mi?`;
  }

  function satirAd(id: string): string {
    const s = [...satirlar, ...topluSatirlar].find((x) => x.id === id);
    return s ? `${zamanTarihMetin(s.tarih)} - ${s.aciklama}` : id;
  }

  const satirKolonlari: TabloKolonu<EkstreSatir>[] = [
    {
      anahtar: 'tarih',
      baslik: 'Tarih',
      hucre: (s) => <span className="whitespace-nowrap">{zamanTarihMetin(s.tarih)}</span>,
      mobilde: 'alt',
    },
    {
      anahtar: 'aciklama',
      baslik: 'Açıklama',
      hucre: (s) => s.aciklama,
      mobilde: 'baslik',
    },
    {
      anahtar: 'tutar',
      baslik: 'Tutar',
      hizala: 'sag',
      mobilde: 'alt',
      hucre: (s) => {
        const giris = parseFloat(s.tutar) >= 0;
        return (
          <span className={`tutar whitespace-nowrap font-semibold ${giris ? 'text-success-700' : 'text-danger-700'}`}>
            {giris ? '+' : '-'}
            {paraMetin(s.tutar.replace('-', ''))}
          </span>
        );
      },
    },
    {
      anahtar: 'onerilenCari',
      baslik: 'Önerilen cari',
      hucre: (s) => (s.onerilen_cari_id ? cariAd.get(s.onerilen_cari_id) || 'Bilinmeyen cari' : '-'),
    },
    {
      anahtar: 'onerilenFatura',
      baslik: 'Önerilen fatura',
      hucre: (s) => (s.onerilen_fatura_id ? <FaturaNo id={s.onerilen_fatura_id} /> : '-'),
    },
    {
      anahtar: 'guven',
      baslik: 'Güven',
      hucre: (s) => {
        if (!s.onerilen_cari_id) return '-';
        const g = guvenRozeti(s.guven);
        return (
          <Badge durum={g.durum} className="whitespace-nowrap">
            {`%${Math.round(parseFloat(s.guven))} ${g.etiket}`}
          </Badge>
        );
      },
    },
    {
      anahtar: 'islem',
      baslik: 'İşlem',
      hucre: (s) =>
        s.durum === 'bekliyor' ? (
          <div className="flex items-center gap-2 whitespace-nowrap">
            <Button boyut="sm" variant="ikincil" onClick={() => onayAc(s)} disabled={islemde || tenantView}>
              Onayla
            </Button>
            <Button boyut="sm" variant="hayalet" onClick={() => yoksay(s)} disabled={islemde || tenantView}>
              Yoksay
            </Button>
          </div>
        ) : (
          <Badge durum={s.durum === 'eslesti' ? 'onayli' : 'taslak'}>{SATIR_DURUM_ETIKET[s.durum]}</Badge>
        ),
    },
  ];

  const filtreGrubu = (
    <div role="group" aria-label="Durum filtresi" className="flex flex-wrap gap-2">
      {DURUM_FILTRELERI.map((d) => (
        <Button
          key={d}
          boyut="sm"
          variant={durum === d ? 'birincil' : 'ikincil'}
          aria-pressed={durum === d}
          onClick={() => setDurum(d)}
        >
          {SATIR_DURUM_ETIKET[d]}
        </Button>
      ))}
    </div>
  );

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="Banka Ekstresi"
        aciklama="Ekstre dosyasını yükleyin, satırları cari ve faturalarla eşleştirip kasa hareketine çevirin."
      />

      {tenantView && <Alert tonu="uyari">Salt okunur görünüm</Alert>}
      {hata && <Alert tonu="hata">{hata}</Alert>}

      {yukleniyor ? (
        <Card>
          <Skeleton varyant="kart" adet={2} etiket="Banka hesapları yükleniyor" />
        </Card>
      ) : hesaplar.length === 0 ? (
        <Card baslik="Ekstre yükleme">
          <EmptyState
            ikon={Landmark}
            baslik="Banka tipinde hesap yok"
            aciklama="Ekstre yüklemek için önce Kasa sayfasından banka hesabı ekleyin."
            eylem={
              <Button variant="birincil" onClick={() => router.push('/kasa')}>
                Kasa sayfasına git
              </Button>
            }
          />
        </Card>
      ) : (
        <>
          <Card baslik="Ekstre yükleme" aciklama="CSV veya XLSX dosyasını seçin. Aynı dosya ikinci kez yüklenemez.">
            <form onSubmit={handleYukle} className="flex flex-col gap-5">
              {dosyaHata && <Alert tonu="hata">{dosyaHata}</Alert>}
              <fieldset
                disabled={tenantView || yukleniyorDosya}
                className="grid gap-5 md:grid-cols-2 md:items-start"
              >
                <Field etiket="Banka hesabı" zorunlu>
                  <Select
                    id="banka-hesap"
                    value={hesapId}
                    onChange={(e) => {
                      setHesapId(e.target.value);
                      setTopluSonuc(null);
                      setTopluOnay(false);
                    }}
                  >
                    {hesaplar.map((h) => (
                      <option key={h.id} value={h.id}>
                        {h.ad} ({h.para_birimi})
                      </option>
                    ))}
                  </Select>
                </Field>

                <Field
                  etiket="Ekstre dosyası (.csv, .xlsx)"
                  ipucu={dosya ? `Seçili dosya: ${dosya.name}` : 'En fazla 5 MB. Yalnızca .csv veya .xlsx.'}
                >
                  <Input
                    id="ekstre-dosya"
                    ref={dosyaRef}
                    type="file"
                    accept=".csv,.xlsx"
                    onChange={(e) => setDosya(e.target.files?.[0] ?? null)}
                    className="min-h-28! cursor-pointer file:mr-4 file:min-h-11 file:rounded-md file:border-0 file:bg-brand-600 file:px-4 file:font-semibold file:text-white hover:file:bg-brand-700"
                  />
                </Field>

                <Button
                  type="submit"
                  yukleniyor={yukleniyorDosya}
                  disabled={!dosya || tenantView || yukleniyorDosya}
                  className="w-full md:w-auto md:justify-self-start"
                >
                  Ekstreyi Yükle
                </Button>
              </fieldset>
            </form>
          </Card>

          <Card
            baslik={`Ekstre Satırları${hesap ? ` - ${hesap.ad}` : ''}`}
            aciklama="Önerisi olan satırları tek tek onaylayın ya da eşik üzerindekileri toplu onaylayın."
            eylem={filtreGrubu}
          >
            <div className="flex flex-col gap-6">
              {bilgi && <Alert tonu="basari">{bilgi}</Alert>}

              <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
                <Field
                  etiket={`Güven eşiği: %${esik}`}
                  className="md:max-w-sm"
                  ipucu={
                    durum !== 'bekliyor'
                      ? 'Toplu onay için durum filtresini "Bekliyor" yapın.'
                      : `Eşik ve üzerinde önerisi olan ${etkilenen.length} bekleyen satır etkilenecek.`
                  }
                >
                  <input
                    id="esik"
                    type="range"
                    min={0}
                    max={100}
                    step={1}
                    value={esik}
                    onChange={(e) => {
                      setEsik(Number(e.target.value));
                      setTopluOnay(false);
                    }}
                    className="h-11 w-full accent-brand-600"
                  />
                </Field>
                <Button
                  variant="ikincil"
                  onClick={topluAc}
                  disabled={islemde || durum !== 'bekliyor' || etkilenen.length === 0 || tenantView}
                  className="w-full md:w-auto"
                >
                  Eşiğin üstündekileri onayla
                </Button>
              </div>

              {topluSonuc && (
                <div className="flex flex-col gap-3">
                  <p className="font-semibold text-ink-900">
                    Sonuç: {topluSonuc.onaylanan} başarılı, {topluSonuc.basarisiz} başarısız (eşik %
                    {parseFloat(topluSonuc.esik)})
                  </p>
                  <ul className="flex flex-col divide-y divide-kenar overflow-hidden rounded-lg border border-kenar">
                    {topluSonuc.sonuclar.map((r) => (
                      <li key={r.satir_id} className="flex flex-wrap items-center gap-2 px-4 py-3">
                        <Badge durum={r.basarili ? 'onayli' : 'iptal'}>{r.basarili ? 'Başarılı' : 'Başarısız'}</Badge>
                        <span className="text-base text-ink-900">{satirAd(r.satir_id)}</span>
                        {r.hata && <span className="text-base text-danger-700">{r.hata}</span>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {satirYukleniyor ? (
                <Skeleton varyant="satir" adet={4} etiket="Satırlar yükleniyor" />
              ) : (
                <ResponsiveTable
                  etiket={`Ekstre satırları${hesap ? ` - ${hesap.ad}` : ''}`}
                  columns={satirKolonlari}
                  satirlar={satirlar}
                  satirAnahtari={(s) => s.id}
                  bos={
                    <EmptyState
                      baslik="Bu durumda satır yok"
                      aciklama={
                        durum === 'bekliyor'
                          ? 'Ekstre yüklediğinizde bekleyen satırlar burada listelenir.'
                          : 'Bu filtrede kayıt bulunmuyor.'
                      }
                    />
                  }
                />
              )}
            </div>
          </Card>

          <Card baslik="Yüklenen ekstreler">
            <ResponsiveTable<Ekstre>
              etiket="Yüklenen ekstreler"
              columns={[
                { anahtar: 'dosya', baslik: 'Dosya', hucre: (x) => x.dosya_adi, mobilde: 'baslik' },
                { anahtar: 'satir', baslik: 'Satır', hizala: 'sag', hucre: (x) => x.satir_sayisi },
                {
                  anahtar: 'yukleme',
                  baslik: 'Yüklenme',
                  hucre: (x) => new Date(x.created_at).toLocaleString('tr-TR', { timeZone: 'Europe/Istanbul' }),
                },
              ]}
              satirlar={ekstreler}
              satirAnahtari={(x) => x.id}
              bos={<EmptyState baslik="Bu hesap için ekstre yüklenmemiş" />}
            />
          </Card>
        </>
      )}

      {eslestirme && (
        <Modal
          acik
          kapat={() => setEslestirme(null)}
          baslik="Cari ve fatura seçin"
          aciklama={`${zamanTarihMetin(eslestirme.satir.tarih)} - ${eslestirme.satir.aciklama}`}
          altEylemler={
            <>
              <Button variant="ikincil" onClick={() => setEslestirme(null)}>
                Vazgeç
              </Button>
              <Button onClick={eslestirmeDevam} disabled={!eslestirme.cariId || faturaYukleniyor}>
                Devam
              </Button>
            </>
          }
        >
          <div className="flex flex-col gap-5">
            {faturaHata && <Alert tonu="hata">{faturaHata}</Alert>}
            <CariSecici
              id={`cari-${eslestirme.satir.id}`}
              label="Cari seçin"
              value={eslestirme.cariId}
              onChange={(id, c) => {
                if (c) setCariAd((p) => new Map(p).set(c.id, c.unvan));
                void cariSecildi(id);
              }}
            />
            <Field
              etiket="Fatura (isteğe bağlı)"
              ipucu={
                eslestirme.cariId && !faturaYukleniyor && faturalar.length === 0
                  ? 'Bu carinin onaylı faturası yok'
                  : undefined
              }
            >
              <Select
                id={`fatura-${eslestirme.satir.id}`}
                value={eslestirme.faturaId}
                onChange={(e) => setEslestirme((x) => (x ? { ...x, faturaId: e.target.value } : x))}
                disabled={!eslestirme.cariId || faturaYukleniyor}
              >
                <option value="">{faturaYukleniyor ? 'Yükleniyor...' : 'Faturaya bağlama'}</option>
                {faturalar.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.no ?? 'Numarasız'} - {paraMetin(f.genel_toplam)} {f.para_birimi}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
        </Modal>
      )}

      {onayHedef && (
        <OnayPaneli
          baslik="Satır onayı"
          mesaj={satirOnayMetni(onayHedef)}
          onayMetni="Evet, onayla"
          onOnay={onayla}
          onVazgec={() => setOnayHedef(null)}
        />
      )}

      {topluOnay && (
        <OnayPaneli
          baslik="Toplu onay"
          mesaj={`%${esik} ve üzeri güvene sahip ${topluSatirlar.length} satır onaylanacak ve her biri için kasa hareketi (giriş: tahsilat, çıkış: ödeme) oluşturulacak. Devam edilsin mi?`}
          onayMetni="Evet, onayla"
          onOnay={topluOnayla}
          onVazgec={() => setTopluOnay(false)}
        />
      )}
    </div>
  );
}

function FaturaNo({ id }: { id: string }) {
  const [no, setNo] = useState<string | null>(null);
  useEffect(() => {
    let iptal = false;
    apiJson<Fatura>(`/api/fatura/${id}`)
      .then((f) => {
        if (!iptal) setNo(f.no ?? 'Numarasız');
      })
      .catch(() => {
        if (!iptal) setNo('Bulunamadı');
      });
    return () => {
      iptal = true;
    };
  }, [id]);
  return <>{no ?? '...'}</>;
}
