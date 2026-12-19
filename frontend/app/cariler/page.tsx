'use client';

import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Plus } from 'lucide-react';
import {
  Alert,
  Button,
  Card,
  EmptyState,
  Field,
  Input,
  PageHeader,
  Pagination,
  ResponsiveTable,
  Select,
  Skeleton,
  type TabloKolonu,
} from '@/components/ui';
import { sayfaKesimi, sayfaSorgusu } from '@/components/Sayfalama';
import { apiCall, apiJson, getErrorMessage, hasSession } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { useAnahtarliVeri } from '@/lib/useVeri';
import {
  bakiyeTutari,
  tipEtiketi,
  yeniCariGovdesi,
  BOS_CARI_FORMU,
  type CariFormDegeri,
  type CariListeSatiri,
  type CariTipi,
} from './cariOrtak';
import { CariFormu } from './CariFormu';

type TipFiltresi = '' | CariTipi;

interface Liste {
  kayitlar: CariListeSatiri[];
  sonrakiVar: boolean;
}

const KOLONLAR: TabloKolonu<CariListeSatiri>[] = [
  {
    anahtar: 'unvan',
    baslik: 'Ünvan',
    mobilde: 'baslik',
    hucre: (cari) => (
      <Link href={`/cariler/${cari.id}`} className="font-medium text-brand-700 hover:underline">
        {cari.unvan}
      </Link>
    ),
  },
  { anahtar: 'vergi_no', baslik: 'Vergi no', mobilde: 'alt', hucre: (cari) => cari.vergi_no ?? '-' },
  { anahtar: 'il', baslik: 'İl', mobilde: 'alt', hucre: (cari) => cari.il ?? '-' },
  { anahtar: 'tip', baslik: 'Tip', hucre: (cari) => tipEtiketi(cari.tip) },
  {
    anahtar: 'bakiye',
    baslik: 'Bakiye',
    hizala: 'sag',
    hucre: (cari) => <span className="tutar">{bakiyeTutari(cari.bakiye)}</span>,
  },
];

export default function CarilerPage() {
  const router = useRouter();
  const tenantView = useTenantView();
  const unvanRef = useRef<HTMLInputElement>(null);

  const [aramaGirdisi, setAramaGirdisi] = useState('');
  const [q, setQ] = useState('');
  const [tip, setTip] = useState<TipFiltresi>('');
  const [sayfa, setSayfa] = useState(1);
  const [surum, setSurum] = useState(0);
  const [formSurumu, setFormSurumu] = useState(0);
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [formHata, setFormHata] = useState('');
  const [basari, setBasari] = useState('');

  useEffect(() => {
    if (!hasSession()) router.push('/login');
  }, [router]);

  useEffect(() => {
    const zamanlayici = setTimeout(() => {
      setQ(aramaGirdisi.trim());
      setSayfa(1);
    }, 300);
    return () => clearTimeout(zamanlayici);
  }, [aramaGirdisi]);

  const listeGetir = useCallback(async (): Promise<Liste> => {
    if (!hasSession()) return { kayitlar: [], sonrakiVar: false };
    const params = new URLSearchParams(sayfaSorgusu(sayfa));
    if (q) params.set('q', q);
    if (tip) params.set('tip', tip);
    const veri = await apiJson<CariListeSatiri[]>(`/api/cari?${params.toString()}`);
    return sayfaKesimi(veri);
  }, [q, tip, sayfa]);

  const anahtar = `${q}\u0000${tip}\u0000${sayfa}\u0000${surum}`;
  const sonuc = useAnahtarliVeri<Liste>(anahtar, listeGetir, 'Cariler yüklenemedi');
  const liste = sonuc.veri;
  const filtreAktif = q !== '' || tip !== '';

  function filtreleriTemizle() {
    setAramaGirdisi('');
    setQ('');
    setTip('');
    setSayfa(1);
  }

  function yeniCariyeOdaklan() {
    unvanRef.current?.focus();
  }

  async function yeniCariKaydet(degerler: CariFormDegeri) {
    setKaydediliyor(true);
    setFormHata('');
    setBasari('');
    try {
      const yanit = await apiCall('/api/cari', {
        method: 'POST',
        body: JSON.stringify(yeniCariGovdesi(degerler)),
      });
      if (!yanit.ok) {
        throw new Error(await getErrorMessage(yanit, `Cari eklenemedi: ${yanit.status}`));
      }
      setBasari(`${degerler.unvan.trim()} eklendi.`);
      setSurum((s) => s + 1);
      setFormSurumu((s) => s + 1);
    } catch (err) {
      setFormHata(err instanceof Error ? err.message : 'Cari eklenemedi');
    } finally {
      setKaydediliyor(false);
    }
  }

  let icerik;
  if (sonuc.yukleniyor) {
    icerik = <Skeleton etiket="Cariler yükleniyor..." adet={4} />;
  } else if (sonuc.hata) {
    icerik = (
      <Alert
        tonu="hata"
        eylem={
          <Button variant="ikincil" boyut="sm" onClick={() => setSurum((s) => s + 1)}>
            Yeniden dene
          </Button>
        }
      >
        {sonuc.hata}
      </Alert>
    );
  } else {
    icerik = (
      <ResponsiveTable
        columns={KOLONLAR}
        satirlar={liste?.kayitlar ?? []}
        satirAnahtari={(cari) => cari.id}
        etiket="Cari listesi"
        bos={
          filtreAktif ? (
            <EmptyState
              baslik="Aramanızla eşleşen cari yok"
              aciklama="Ünvan ya da vergi numarasını kontrol edin veya filtreleri temizleyin."
              eylem={
                <Button variant="ikincil" boyut="sm" onClick={filtreleriTemizle}>
                  Filtreleri temizle
                </Button>
              }
            />
          ) : (
            <EmptyState
              baslik="Henüz cari eklenmemiş"
              aciklama="Müşteri ve tedarikçilerinizi ekleyerek fatura, tahsilat ve ekstre takibine başlayın."
              eylem={
                <Button boyut="sm" onClick={yeniCariyeOdaklan} disabled={tenantView}>
                  İlk cariyi ekle
                </Button>
              }
            />
          )
        }
      />
    );
  }

  return (
    <div className="flex flex-col gap-6 px-4 py-6 sm:px-6">
      <PageHeader
        baslik="Cariler"
        aciklama="Müşteri ve tedarikçi kartlarınız, bakiyeleriniz ve ekstreleriniz."
        eylemler={
          <Button variant="ikincil" ikon={Plus} onClick={yeniCariyeOdaklan} disabled={tenantView}>
            Yeni Cari
          </Button>
        }
      />

      {tenantView && <Alert tonu="uyari">Salt okunur görünüm. Cari ekleme ve düzenleme kapalıdır.</Alert>}
      {basari && <Alert tonu="basari">{basari}</Alert>}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_24rem] lg:items-start">
        <Card baslik="Cari listesi" className="min-w-0">
          <div className="flex flex-col gap-6">
            <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_14rem] sm:items-end">
              <Field etiket="Cari ara" ipucu="Ünvan ya da vergi no ile arayın">
                <Input
                  type="search"
                  value={aramaGirdisi}
                  onChange={(e) => setAramaGirdisi(e.target.value)}
                  placeholder="Ör. Yıldız Elektrik"
                  autoComplete="off"
                  enterKeyHint="search"
                />
              </Field>
              <Field etiket="Cari türü">
                <Select
                  value={tip}
                  onChange={(e) => {
                    setTip(e.target.value as TipFiltresi);
                    setSayfa(1);
                  }}
                >
                  <option value="">Tümü</option>
                  <option value="musteri">Müşteri</option>
                  <option value="tedarikci">Tedarikçi</option>
                </Select>
              </Field>
            </div>

            {icerik}

            <Pagination
              sayfa={sayfa}
              sonrakiVar={liste?.sonrakiVar ?? false}
              yukleniyor={sonuc.yukleniyor}
              onDegistir={setSayfa}
            />
          </div>
        </Card>

        <div id="yeni-cari" className="scroll-mt-6">
          <Card baslik="Yeni cari">
            <CariFormu
              key={formSurumu}
              baslangic={BOS_CARI_FORMU}
              formId="yeni-cari-formu"
              pasif={tenantView || kaydediliyor}
              kaydediliyor={kaydediliyor}
              sunucuHatasi={formHata || undefined}
              kaydetMetni="Ekle"
              unvanRef={unvanRef}
              onKaydet={yeniCariKaydet}
            />
          </Card>
        </div>
      </div>
    </div>
  );
}
