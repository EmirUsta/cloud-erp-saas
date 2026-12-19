'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { apiCall, hasSession, getErrorMessage } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { useAnahtarliVeri } from '@/lib/useVeri';
import { Alert, Button, Card, EmptyState, Field, PageHeader, Pagination, ResponsiveTable, Select, Input, Skeleton, type TabloKolonu } from '@/components/ui';
import { sayfaKesimi, sayfaSorgusu } from '@/components/Sayfalama';
import {
  Fis,
  KAYNAK_ETIKET,
  KAYNAK_TIPLERI,
  kalemleriTopla,
  tarihMetin,
  tutarMetin,
} from '@/lib/muhasebe';

async function fisleriGetir(a: string): Promise<Fis[]> {
  if (!hasSession()) return [];
  const response = await apiCall(`/api/muhasebe/fisler?${a}`);
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'Fişler yüklenemedi'));
  }
  return (await response.json()) as Fis[];
}

export default function FisListePage() {
  const router = useRouter();
  const [tarihBas, setTarihBas] = useState('');
  const [tarihBit, setTarihBit] = useState('');
  const [kaynakTip, setKaynakTip] = useState('');
  const [sayfa, setSayfa] = useState(1);
  const tenantView = useTenantView();

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
  }, [router]);

  const sorguAnahtari = new URLSearchParams(sayfaSorgusu(sayfa));
  if (tarihBas) sorguAnahtari.set('tarih_bas', tarihBas);
  if (tarihBit) sorguAnahtari.set('tarih_bit', tarihBit);
  if (kaynakTip) sorguAnahtari.set('kaynak_tip', kaynakTip);
  const fisSonuc = useAnahtarliVeri<Fis[] | null>(sorguAnahtari.toString(), fisleriGetir, 'Fişler yüklenemedi');
  const { kayitlar: fisler, sonrakiVar } = sayfaKesimi(fisSonuc.veri ?? []);
  const yukleniyor = fisSonuc.yukleniyor;
  const hata = fisSonuc.hata;

  function filtreDegisti(guncelle: () => void) {
    guncelle();
    setSayfa(1);
  }

  const kolonlar: TabloKolonu<Fis>[] = [
    {
      anahtar: 'fis_no',
      baslik: 'Fiş No',
      mobilde: 'baslik',
      hucre: (f) => (
        <Link
          href={`/muhasebe/fis/${f.id}`}
          className="inline-flex min-h-11 items-center font-mono font-semibold text-brand-700 underline-offset-4 hover:underline"
        >
          {f.fis_no}/{f.yil}
        </Link>
      ),
    },
    { anahtar: 'tarih', baslik: 'Tarih', mobilde: 'alt', hucre: (f) => tarihMetin(f.tarih) },
    { anahtar: 'aciklama', baslik: 'Açıklama', mobilde: 'alt', hucre: (f) => f.aciklama ?? '-' },
    { anahtar: 'kaynak', baslik: 'Kaynak', hucre: (f) => KAYNAK_ETIKET[f.kaynak_tip] ?? f.kaynak_tip },
    {
      anahtar: 'toplam',
      baslik: 'Toplam',
      hizala: 'sag',
      hucre: (f) => <span className="tutar whitespace-nowrap">{tutarMetin(kalemleriTopla(f.kalemler).borc)}</span>,
    },
  ];

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <div>
        <Link
          href="/muhasebe"
          className="inline-flex min-h-11 items-center text-base font-semibold text-brand-700 underline-offset-4 hover:underline"
        >
          Muhasebeye dön
        </Link>
      </div>

      <PageHeader
        baslik="Yevmiye Fişleri"
        aciklama="Fişleri tarih ve kaynağa göre süzün, fiş numarasına dokunarak ayrıntıyı görün."
        eylemler={
          tenantView ? (
            <Alert tonu="uyari">Salt okunur görünüm</Alert>
          ) : (
            <Button onClick={() => router.push('/muhasebe/fis/yeni')}>Yeni Manuel Fiş</Button>
          )
        }
      />

      {hata && <Alert tonu="hata">{hata}</Alert>}

      <Card>
        <div className="flex flex-col gap-4 sm:flex-row sm:flex-wrap sm:items-end">
          <Field etiket="Başlangıç" className="sm:w-52">
            <Input
              id="f-bas"
              type="date"
              value={tarihBas}
              onChange={(e) => filtreDegisti(() => setTarihBas(e.target.value))}
            />
          </Field>
          <Field etiket="Bitiş" className="sm:w-52">
            <Input
              id="f-bit"
              type="date"
              value={tarihBit}
              onChange={(e) => filtreDegisti(() => setTarihBit(e.target.value))}
            />
          </Field>
          <Field etiket="Kaynak" className="sm:w-64">
            <Select
              id="f-kaynak"
              value={kaynakTip}
              onChange={(e) => filtreDegisti(() => setKaynakTip(e.target.value))}
            >
              <option value="">Tümü</option>
              {KAYNAK_TIPLERI.map((k) => (
                <option key={k} value={k}>
                  {KAYNAK_ETIKET[k]}
                </option>
              ))}
            </Select>
          </Field>
        </div>
      </Card>

      {yukleniyor ? (
        <Skeleton adet={5} etiket="Fişler yükleniyor" />
      ) : (
        <ResponsiveTable
          etiket="Yevmiye fişleri"
          columns={kolonlar}
          satirlar={fisler}
          satirAnahtari={(f) => f.id}
          bos={
            <EmptyState
              baslik="Fiş bulunamadı"
              aciklama="Seçilen tarih veya kaynak için kayıt yok. Filtreleri temizleyin ya da yeni bir manuel fiş ekleyin."
              eylem={
                tenantView ? undefined : (
                  <Button variant="ikincil" onClick={() => router.push('/muhasebe/fis/yeni')}>
                    Yeni Manuel Fiş
                  </Button>
                )
              }
            />
          }
        />
      )}

      <Pagination sayfa={sayfa} sonrakiVar={sonrakiVar} yukleniyor={yukleniyor} onDegistir={setSayfa} />
    </div>
  );
}
