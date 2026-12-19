'use client';

import { Suspense, useCallback, useState, type FormEvent } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { ArrowDownToLine, ArrowUpFromLine, History, Landmark, Plus, RefreshCw, Wallet } from 'lucide-react';
import { apiCall, apiJson, getErrorMessage, hasSession } from '@/lib/api';
import { useIlkYukleme } from '@/lib/useYukleme';
import { useTenantView } from '@/lib/tenantView';
import { CariSecici } from '@/components/CariSecici';
import { yeniIstemciId } from '@/lib/perakende';
import { paraMetin, zamanTarihMetin } from '@/lib/bicim';
import {
  PARA_BIRIMLERI,
  type KurYaniti,
  bugunIso,
  kurGirdiGecerli,
  kurGirdiNormalize,
  sayiGoster,
  tlOnizleme,
} from '@/lib/doviz';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Input,
  MoneyInput,
  PageHeader,
  ResponsiveTable,
  Select,
  Skeleton,
  Stat,
  Tabs,
  type BadgeDurum,
  type TabloKolonu,
  type TabOgesi,
} from '@/components/ui';

const HESAP_PARA_BIRIMLERI = ['TRY', ...PARA_BIRIMLERI] as const;

type Sekme = 'tahsilat' | 'odeme' | 'hareketler' | 'hesaplar';
type IslemTuru = 'tahsilat' | 'odeme';
type HesapTip = 'kasa' | 'banka';

interface Hesap {
  id: string;
  ad: string;
  tip: HesapTip;
  para_birimi: string;
  iban?: string;
  bakiye?: string;
  created_at: string;
}

interface HesapBakiye {
  hesap_id: string;
  bakiye: string;
}

interface HesapHareket {
  id: string;
  hesap_id: string;
  tip: string;
  tutar: string;
  kur?: string | null;
  tutar_tl?: string | null;
  tarih: string;
  cari_id?: string;
  aciklama?: string;
  created_at: string;
}

interface IslemForm {
  hesap_id: string;
  cari_id: string;
  tutar: string;
  kur: string;
  aciklama: string;
  tarih: string;
}

const BOS_FORM: IslemForm = {
  hesap_id: '',
  cari_id: '',
  tutar: '',
  kur: '',
  aciklama: '',
  tarih: '',
};

function birimEtiketi(paraBirimi: string): string {
  return paraBirimi === 'TRY' ? 'TL' : paraBirimi;
}

function hareketTipi(tip: string): { durum: BadgeDurum; etiket: string } {
  if (tip === 'tahsilat') return { durum: 'onayli', etiket: 'Tahsilat' };
  if (tip === 'odeme') return { durum: 'iptal', etiket: 'Ödeme' };
  return { durum: 'taslak', etiket: tip };
}

function KasaIcerik() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const varsayilanCari = searchParams.get('cari') ?? '';
  const tenantView = useTenantView();
  const [hesaplar, setHesaplar] = useState<Hesap[]>([]);
  const [bakiyeler, setBakiyeler] = useState<Map<string, string>>(new Map());
  const [hareketler, setHareketler] = useState<HesapHareket[]>([]);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [yuklemeHatasi, setYuklemeHatasi] = useState('');
  const [sekme, setSekme] = useState<Sekme>('tahsilat');

  const yukle = useCallback(async () => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    try {
      const hesapListesi = await apiJson<Hesap[]>('/api/kasa/hesaplar');
      setHesaplar(hesapListesi);
      setYuklemeHatasi('');

      const yeniBakiyeler = new Map<string, string>();
      const bakiyesiEksik: Hesap[] = [];
      for (const hesap of hesapListesi) {
        if (hesap.bakiye === undefined) {
          bakiyesiEksik.push(hesap);
        } else {
          yeniBakiyeler.set(hesap.id, hesap.bakiye);
        }
      }
      const eksikBakiyeler = await Promise.all(
        bakiyesiEksik.map((hesap) => apiJson<HesapBakiye>(`/api/kasa/hesaplar/${hesap.id}/bakiye`)),
      );
      bakiyesiEksik.forEach((hesap, i) => yeniBakiyeler.set(hesap.id, eksikBakiyeler[i].bakiye));
      setBakiyeler(yeniBakiyeler);

      const hareketData = await apiJson<HesapHareket[]>('/api/kasa/hareketler');
      setHareketler(hareketData.slice(0, 50));
    } catch (err) {
      setYuklemeHatasi(err instanceof Error ? err.message : 'Veriler yüklenemedi');
    } finally {
      setYukleniyor(false);
    }
  }, [router]);

  useIlkYukleme(yukle);

  const yenile = yukle;

  function hesapEklendi(yeni: Hesap) {
    setHesaplar((onceki) => [...onceki, yeni]);
    setBakiyeler((onceki) => new Map(onceki).set(yeni.id, '0'));
  }

  const sekmeler: TabOgesi[] = [
    {
      anahtar: 'tahsilat',
      etiket: 'Tahsilat',
      ikon: ArrowDownToLine,
      icerik: (
        <IslemFormu
          tur="tahsilat"
          hesaplar={hesaplar}
          varsayilanCari={varsayilanCari}
          kapali={tenantView}
          onKaydedildi={yenile}
          onHesapGerekli={() => setSekme('hesaplar')}
        />
      ),
    },
    {
      anahtar: 'odeme',
      etiket: 'Ödeme',
      ikon: ArrowUpFromLine,
      icerik: (
        <IslemFormu
          tur="odeme"
          hesaplar={hesaplar}
          varsayilanCari={varsayilanCari}
          kapali={tenantView}
          onKaydedildi={yenile}
          onHesapGerekli={() => setSekme('hesaplar')}
        />
      ),
    },
    {
      anahtar: 'hareketler',
      etiket: 'Hareketler',
      ikon: History,
      icerik: (
        <HareketTablosu hareketler={hareketler} hesaplar={hesaplar} onTahsilatGir={() => setSekme('tahsilat')} />
      ),
    },
    {
      anahtar: 'hesaplar',
      etiket: 'Hesaplar',
      ikon: Landmark,
      icerik: <HesapFormu kapali={tenantView} onEklendi={hesapEklendi} />,
    },
  ];

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="Kasa Yönetimi"
        aciklama="Hesap bakiyelerini izleyin; tahsilat, ödeme ve hareketleri tek ekrandan yönetin."
      />

      {tenantView && <Alert tonu="uyari">Salt okunur görünüm</Alert>}
      {yuklemeHatasi && <Alert tonu="hata">{yuklemeHatasi}</Alert>}

      {yukleniyor ? (
        <Skeleton varyant="kart" adet={2} etiket="Hesap bakiyeleri yükleniyor" className="md:grid md:grid-cols-2 md:gap-4" />
      ) : hesaplar.length === 0 ? (
        <Card>
          <EmptyState
            ikon={Landmark}
            baslik="Henüz kasa veya banka hesabı yok"
            aciklama="Tahsilat ve ödeme kaydetmek için önce bir hesap ekleyin."
            eylem={
              <Button variant="birincil" ikon={Plus} onClick={() => setSekme('hesaplar')} disabled={tenantView}>
                Hesap oluştur
              </Button>
            }
          />
        </Card>
      ) : (
        <ul
          aria-label="Hesap bakiyeleri"
          tabIndex={0}
          className="flex snap-x snap-mandatory gap-3 overflow-x-auto pb-2 md:grid md:grid-cols-2 md:snap-none md:overflow-visible xl:grid-cols-3"
        >
          {hesaplar.map((hesap) => (
            <li key={hesap.id} className="min-w-64 snap-start md:min-w-0">
              <Stat
                className="h-full"
                etiket={hesap.ad}
                deger={paraMetin(bakiyeler.get(hesap.id) || '0', { birim: birimEtiketi(hesap.para_birimi) })}
                tutar
                ikon={hesap.tip === 'kasa' ? Wallet : Landmark}
                altMetin={
                  <span className="flex flex-col gap-0.5">
                    <span>
                      {hesap.tip === 'kasa' ? 'Kasa' : 'Banka'} · {hesap.para_birimi}
                    </span>
                    <span className="break-all">IBAN: {hesap.iban || 'Yok'}</span>
                  </span>
                }
              />
            </li>
          ))}
        </ul>
      )}

      <Card>
        {yukleniyor ? (
          <Skeleton varyant="satir" adet={4} etiket="Kasa işlemleri yükleniyor" />
        ) : (
          <Tabs
            etiket="Kasa işlemleri"
            sekmeler={sekmeler}
            aktif={sekme}
            onDegistir={(anahtar) => setSekme(anahtar as Sekme)}
          />
        )}
      </Card>
    </div>
  );
}

interface IslemFormuProps {
  tur: IslemTuru;
  hesaplar: Hesap[];
  varsayilanCari: string;
  kapali: boolean;
  onKaydedildi: () => Promise<void>;
  onHesapGerekli: () => void;
}

const AG_DENEME_SAYISI = 3;

function IslemFormu({ tur, hesaplar, varsayilanCari, kapali, onKaydedildi, onHesapGerekli }: IslemFormuProps) {
  const [form, setForm] = useState<IslemForm>(() => ({ ...BOS_FORM, cari_id: varsayilanCari }));
  const [istemciId, setIstemciId] = useState(() => yeniIstemciId());
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [kurYukleniyor, setKurYukleniyor] = useState(false);
  const [hata, setHata] = useState('');
  const [basari, setBasari] = useState('');

  const etiket = tur === 'tahsilat' ? 'Tahsilat' : 'Ödeme';
  const endpoint = tur === 'tahsilat' ? '/api/kasa/tahsilat' : '/api/kasa/odeme';
  const secilenHesap = hesaplar.find((h) => h.id === form.hesap_id);
  const dovizliHesap = !!secilenHesap && secilenHesap.para_birimi !== 'TRY';
  const tlKarsiligi = dovizliHesap && form.kur ? tlOnizleme(form.tutar || '0', form.kur) : null;
  const pasif = kapali || kaydediliyor;

  function alanGuncelle(alan: keyof IslemForm, deger: string) {
    setForm((onceki) => ({ ...onceki, [alan]: deger }));
  }

  async function tcmbKurGetir() {
    if (!secilenHesap) return;
    setKurYukleniyor(true);
    setHata('');
    try {
      const response = await apiCall(
        `/api/doviz/kur?tarih=${bugunIso()}&para_birimi=${secilenHesap.para_birimi}&tur=doviz_alis`,
      );
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, `Kur alınamadı: ${response.status}`));
      }
      const veri = (await response.json()) as KurYaniti;
      alanGuncelle('kur', veri.kur);
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Kur alınamadı');
    } finally {
      setKurYukleniyor(false);
    }
  }

  async function gonderIdempotent(body: Record<string, unknown>): Promise<Response> {
    let sonHata: unknown;
    for (let deneme = 1; deneme <= AG_DENEME_SAYISI; deneme++) {
      try {
        return await apiCall(endpoint, {
          method: 'POST',
          body: JSON.stringify(body),
        });
      } catch (err) {
        sonHata = err;
        if (deneme < AG_DENEME_SAYISI) {
          await new Promise((coz) => setTimeout(coz, 400 * deneme));
        }
      }
    }
    throw sonHata;
  }

  async function kaydet(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBasari('');

    if (!form.hesap_id || !form.cari_id || !form.tutar) {
      setHata('Tüm alanlar gereklidir');
      return;
    }
    if (dovizliHesap && form.kur && !kurGirdiGecerli(form.kur)) {
      setHata('Geçerli bir kur girin');
      return;
    }

    setKaydediliyor(true);
    setHata('');
    try {
      const body: Record<string, unknown> = {
        istemci_id: istemciId,
        hesap_id: form.hesap_id,
        cari_id: form.cari_id,
        tutar: parseFloat(form.tutar),
      };
      if (dovizliHesap && form.kur) {
        body.kur = kurGirdiNormalize(form.kur);
      }
      if (form.aciklama) {
        body.aciklama = form.aciklama;
      }
      if (form.tarih) {
        body.tarih = new Date(`${form.tarih}T12:00:00+03:00`).toISOString();
      }

      const response = await gonderIdempotent(body);
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, `İşlem eklenemedi: ${response.status}`));
      }

      setForm({ ...BOS_FORM });
      setIstemciId(yeniIstemciId());
      await onKaydedildi();
      setBasari(`${etiket} kaydedildi`);
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'İşlem eklenemedi');
    } finally {
      setKaydediliyor(false);
    }
  }

  if (hesaplar.length === 0) {
    return (
      <EmptyState
        ikon={Landmark}
        baslik="Önce bir kasa veya banka hesabı ekleyin"
        aciklama="Tahsilat ve ödemeler bir hesaba işlenir."
        eylem={
          <Button variant="birincil" ikon={Plus} onClick={onHesapGerekli} disabled={kapali}>
            Hesaplara git
          </Button>
        }
      />
    );
  }

  return (
    <form onSubmit={kaydet} className="flex flex-col gap-5">
      {hata && <Alert tonu="hata">{hata}</Alert>}
      {basari && <Alert tonu="basari">{basari}</Alert>}

      <fieldset disabled={pasif} className="flex flex-col gap-5">
        <Field etiket="Hesap" zorunlu>
          <Select
            id="hesap_id"
            value={form.hesap_id}
            onChange={(e) => alanGuncelle('hesap_id', e.target.value)}
            required
          >
            <option value="">Hesap seçiniz</option>
            {hesaplar.map((h) => (
              <option key={h.id} value={h.id}>
                {h.ad} ({h.para_birimi})
              </option>
            ))}
          </Select>
        </Field>

        <CariSecici
          id="cari_id"
          label="Cari"
          value={form.cari_id}
          onChange={(id) => alanGuncelle('cari_id', id)}
          required
          disabled={pasif}
        />

        <Field etiket="Tutar" zorunlu ipucu="Örnek: 1.500,00">
          <MoneyInput
            id="tutar"
            value={form.tutar}
            onChange={(deger) => alanGuncelle('tutar', deger)}
            required
            placeholder="0,00"
          />
        </Field>

        {dovizliHesap && secilenHesap && (
          <div className="flex flex-col gap-3">
            <Field etiket={`Kur (${secilenHesap.para_birimi})`} ipucu="Boş bırakılırsa TCMB döviz alış kuru kullanılır.">
              <Input
                id="kur"
                inputMode="decimal"
                value={form.kur}
                onChange={(e) => alanGuncelle('kur', e.target.value)}
                placeholder="Örnek: 48,25"
              />
            </Field>
            <Button
              variant="ikincil"
              boyut="sm"
              ikon={RefreshCw}
              onClick={tcmbKurGetir}
              disabled={kurYukleniyor || pasif}
              className="self-start"
            >
              {kurYukleniyor ? 'Alınıyor...' : "TCMB'den getir"}
            </Button>
            {tlKarsiligi && (
              <p className="text-base text-ink-700">
                TL karşılığı: <span className="tutar font-semibold text-ink-900">≈ {tlKarsiligi} TL</span>
              </p>
            )}
          </div>
        )}

        <Field etiket="Tarih" ipucu="Boş bırakılırsa bugünün tarihi kullanılır.">
          <Input id="tarih" type="date" value={form.tarih} onChange={(e) => alanGuncelle('tarih', e.target.value)} />
        </Field>

        <Field etiket="Açıklama">
          <Input
            id="aciklama"
            value={form.aciklama}
            onChange={(e) => alanGuncelle('aciklama', e.target.value)}
            placeholder="Örnek: Mart ayı ödemesi"
          />
        </Field>
      </fieldset>

      <div className="sticky bottom-[calc(4.5rem+env(safe-area-inset-bottom))] z-10 -mx-5 -mb-5 border-t border-kenar bg-yuzey px-5 py-4 sm:-mx-6 sm:-mb-6 sm:px-6 lg:static lg:m-0 lg:border-0 lg:bg-transparent lg:p-0">
        <Button type="submit" tamGenislik boyut="lg" yukleniyor={kaydediliyor} disabled={kapali}>
          {kaydediliyor ? `${etiket} yapılıyor...` : `${etiket} Yap`}
        </Button>
      </div>
    </form>
  );
}

interface HareketTablosuProps {
  hareketler: HesapHareket[];
  hesaplar: Hesap[];
  onTahsilatGir: () => void;
}

function HareketTablosu({ hareketler, hesaplar, onTahsilatGir }: HareketTablosuProps) {
  const hesapBul = (hesapId: string) => hesaplar.find((h) => h.id === hesapId);

  const kolonlar: TabloKolonu<HesapHareket>[] = [
    {
      anahtar: 'hesap',
      baslik: 'Hesap',
      hucre: (h) => hesapBul(h.hesap_id)?.ad ?? 'Bilinmiyor',
      mobilde: 'alt',
    },
    {
      anahtar: 'tip',
      baslik: 'Tip',
      hucre: (h) => {
        const tip = hareketTipi(h.tip);
        return <Badge durum={tip.durum}>{tip.etiket}</Badge>;
      },
      mobilde: 'alt',
    },
    {
      anahtar: 'tutar',
      baslik: 'Tutar',
      hizala: 'sag',
      mobilde: 'baslik',
      hucre: (h) => {
        const hesap = hesapBul(h.hesap_id);
        return (
          <span className="tutar whitespace-nowrap font-semibold text-ink-900">
            {paraMetin(h.tutar, { birim: hesap ? birimEtiketi(hesap.para_birimi) : undefined })}
          </span>
        );
      },
    },
    {
      anahtar: 'kur',
      baslik: 'Kur',
      hizala: 'sag',
      hucre: (h) => {
        const hesap = hesapBul(h.hesap_id);
        return hesap && hesap.para_birimi !== 'TRY' && h.kur ? sayiGoster(h.kur) : '-';
      },
    },
    {
      anahtar: 'tlKarsiligi',
      baslik: 'TL karşılığı',
      hizala: 'sag',
      hucre: (h) => (h.tutar_tl ? <span className="tutar">{paraMetin(h.tutar_tl)}</span> : '-'),
    },
    {
      anahtar: 'tarih',
      baslik: 'Tarih',
      hucre: (h) => zamanTarihMetin(h.tarih),
    },
    {
      anahtar: 'aciklama',
      baslik: 'Açıklama',
      hucre: (h) => h.aciklama || '-',
    },
  ];

  return (
    <ResponsiveTable
      etiket="Son hareketler"
      columns={kolonlar}
      satirlar={hareketler}
      satirAnahtari={(h) => h.id}
      bos={
        <EmptyState
          ikon={History}
          baslik="Henüz hareket yok"
          aciklama="Tahsilat veya ödeme kaydettiğinizde hareketler burada listelenir."
          eylem={
            <Button variant="ikincil" onClick={onTahsilatGir}>
              Tahsilat gir
            </Button>
          }
        />
      }
    />
  );
}

interface HesapFormuProps {
  kapali: boolean;
  onEklendi: (hesap: Hesap) => void;
}

function HesapFormu({ kapali, onEklendi }: HesapFormuProps) {
  const [form, setForm] = useState({ ad: '', tip: 'kasa' as HesapTip, para_birimi: 'TRY', iban: '' });
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [hata, setHata] = useState('');
  const pasif = kapali || kaydediliyor;

  async function kaydet(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!form.ad.trim()) {
      setHata('Hesap adı gereklidir');
      return;
    }

    setKaydediliyor(true);
    setHata('');
    try {
      const body: Record<string, string> = {
        ad: form.ad,
        tip: form.tip,
        para_birimi: form.para_birimi,
      };
      if (form.iban) {
        body.iban = form.iban;
      }

      const response = await apiCall('/api/kasa/hesaplar', {
        method: 'POST',
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, `Hesap eklenemedi: ${response.status}`));
      }

      onEklendi((await response.json()) as Hesap);
      setForm({ ad: '', tip: 'kasa', para_birimi: 'TRY', iban: '' });
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Hesap eklenemedi');
    } finally {
      setKaydediliyor(false);
    }
  }

  return (
    <form onSubmit={kaydet} className="flex max-w-xl flex-col gap-5">
      <p className="text-base text-ink-700">Kasa veya banka hesabı ekleyerek bakiyelerini takip edin.</p>
      {hata && <Alert tonu="hata">{hata}</Alert>}

      <fieldset disabled={pasif} className="flex flex-col gap-5">
        <Field etiket="Hesap adı" zorunlu>
          <Input
            id="ad"
            value={form.ad}
            onChange={(e) => setForm({ ...form, ad: e.target.value })}
            required
            placeholder="Örnek: Ana kasa"
          />
        </Field>

        <Field etiket="Tip">
          <Select id="tip" value={form.tip} onChange={(e) => setForm({ ...form, tip: e.target.value as HesapTip })}>
            <option value="kasa">Kasa</option>
            <option value="banka">Banka</option>
          </Select>
        </Field>

        <Field etiket="Para birimi">
          <Select id="para_birimi" value={form.para_birimi} onChange={(e) => setForm({ ...form, para_birimi: e.target.value })}>
            {HESAP_PARA_BIRIMLERI.map((kod) => (
              <option key={kod} value={kod}>
                {kod}
              </option>
            ))}
          </Select>
        </Field>

        <Field etiket="IBAN" ipucu="İsteğe bağlı.">
          <Input
            id="iban"
            value={form.iban}
            onChange={(e) => setForm({ ...form, iban: e.target.value })}
            placeholder="TR00 0000 0000 0000 0000 0000 00"
          />
        </Field>

        <Button type="submit" boyut="lg" yukleniyor={kaydediliyor} disabled={kapali} className="w-full md:w-auto md:self-start">
          Hesap Ekle
        </Button>
      </fieldset>
    </form>
  );
}

export default function KasaPage() {
  return (
    <Suspense fallback={<Skeleton varyant="kart" adet={2} etiket="Kasa yükleniyor" />}>
      <KasaIcerik />
    </Suspense>
  );
}
