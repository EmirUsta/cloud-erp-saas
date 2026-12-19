'use client';

import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Plus, Receipt } from 'lucide-react';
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
  Skeleton,
  type TabloKolonu,
} from '@/components/ui';
import { useTenantView } from '@/lib/tenantView';
import { paraMetin, tarihMetin } from '@/lib/bicim';
import { useAnahtarliVeri } from '@/lib/useVeri';
import { useBugun } from '@/lib/tarih';
import {
  DURUM_ETIKET,
  LISTE_DURUMLARI,
  LISTE_SAYFA_BOYUTU,
  istanbulIso,
  teklifIstegi,
  type Teklif,
  type TeklifDurum,
} from '@/lib/teklif';
import { DurumRozeti } from './DurumRozeti';

export default function TeklifListePage() {
  const router = useRouter();
  const tenantView = useTenantView();
  const bugun = useBugun(() => istanbulIso(new Date()));
  const [durum, setDurum] = useState<TeklifDurum | ''>('');
  const [aranan, setAranan] = useState('');
  const [sorgu, setSorgu] = useState('');
  const [sayfa, setSayfa] = useState(1);
  const [surum, setSurum] = useState(0);

  useEffect(() => {
    const zamanlayici = window.setTimeout(() => {
      setSorgu(aranan.trim());
      setSayfa(1);
    }, 300);
    return () => window.clearTimeout(zamanlayici);
  }, [aranan]);

  const getir = useCallback(() => {
    const params = new URLSearchParams({
      limit: String(LISTE_SAYFA_BOYUTU + 1),
      offset: String((sayfa - 1) * LISTE_SAYFA_BOYUTU),
    });
    if (durum) params.set('durum', durum);
    if (sorgu) params.set('q', sorgu);
    return teklifIstegi<Teklif[]>(`/api/teklif?${params.toString()}`, 'Teklifler yüklenemedi');
  }, [durum, sorgu, sayfa]);

  const { veri, hata, yukleniyor } = useAnahtarliVeri(
    `${durum}|${sorgu}|${sayfa}|${surum}`,
    getir,
    'Teklifler yüklenemedi',
  );

  const kayitlar = veri ?? [];
  const gosterilen = kayitlar.slice(0, LISTE_SAYFA_BOYUTU);
  const sonrakiVar = kayitlar.length > LISTE_SAYFA_BOYUTU;
  const filtreli = durum !== '' || sorgu !== '';

  function durumSec(yeni: TeklifDurum | '') {
    setDurum(yeni);
    setSayfa(1);
  }

  function filtreleriTemizle() {
    setAranan('');
    setSorgu('');
    durumSec('');
  }

  const kolonlar: TabloKolonu<Teklif>[] = [
    { anahtar: 'cari', baslik: 'Cari', hucre: (t) => t.alici_bilgi?.unvan ?? '-', mobilde: 'baslik' },
    { anahtar: 'no', baslik: 'Teklif no', hucre: (t) => t.no, mobilde: 'alt' },
    { anahtar: 'tarih', baslik: 'Tarih', hucre: (t) => tarihMetin(t.tarih), mobilde: 'alt' },
    { anahtar: 'gecerlilik', baslik: 'Geçerlilik', hucre: (t) => tarihMetin(t.gecerlilik_tarihi) },
    {
      anahtar: 'tutar',
      baslik: 'Tutar',
      hizala: 'sag',
      hucre: (t) => <span className="tutar">{paraMetin(t.genel_toplam)} ₺</span>,
    },
    { anahtar: 'durum', baslik: 'Durum', hucre: (t) => <DurumRozeti teklif={t} bugun={bugun} /> },
  ];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        baslik="Teklifler"
        aciklama="Müşterilerinize verdiğiniz fiyat teklifleri"
        eylemler={
          tenantView ? undefined : (
            <Button ikon={Plus} onClick={() => router.push('/teklif/yeni')}>
              Yeni Teklif
            </Button>
          )
        }
      />

      {tenantView && <Alert tonu="bilgi">Salt okunur görünüm: teklifleri inceleyebilirsiniz.</Alert>}

      <Card>
        <div className="flex flex-col gap-4">
          <Field etiket="Teklif ara">
            <Input
              type="search"
              autoComplete="off"
              placeholder="Teklif no veya cari unvanı"
              value={aranan}
              onChange={(e) => setAranan(e.target.value)}
            />
          </Field>
          <div role="group" aria-label="Duruma göre filtrele" className="flex flex-wrap gap-2">
            <Button
              boyut="sm"
              variant={durum === '' ? 'birincil' : 'ikincil'}
              aria-pressed={durum === ''}
              onClick={() => durumSec('')}
            >
              Tümü
            </Button>
            {LISTE_DURUMLARI.map((d) => (
              <Button
                key={d}
                boyut="sm"
                variant={durum === d ? 'birincil' : 'ikincil'}
                aria-pressed={durum === d}
                onClick={() => durumSec(d)}
              >
                {DURUM_ETIKET[d]}
              </Button>
            ))}
          </div>
        </div>
      </Card>

      {hata ? (
        <Alert
          tonu="hata"
          eylem={
            <Button variant="ikincil" boyut="sm" onClick={() => setSurum((s) => s + 1)}>
              Yeniden dene
            </Button>
          }
        >
          {hata}
        </Alert>
      ) : yukleniyor ? (
        <Skeleton varyant="kart" adet={3} etiket="Teklifler yükleniyor" />
      ) : (
        <ResponsiveTable
          etiket="Teklif listesi"
          columns={kolonlar}
          satirlar={gosterilen}
          satirAnahtari={(t) => t.id}
          onSatirTikla={(t) => router.push(`/teklif/${t.id}`)}
          bos={
            <Card>
              {filtreli ? (
                <EmptyState
                  ikon={Receipt}
                  baslik="Filtreye uyan teklif yok"
                  aciklama="Arama metnini ya da durum filtresini değiştirip yeniden deneyin."
                  eylem={
                    <Button variant="ikincil" boyut="sm" onClick={filtreleriTemizle}>
                      Filtreleri temizle
                    </Button>
                  }
                />
              ) : (
                <EmptyState
                  ikon={Receipt}
                  baslik="Henüz teklif yok"
                  aciklama="Müşterinize fiyat teklifi hazırlayın. Kabul edilen teklifi tek adımda faturaya dönüştürebilirsiniz."
                  eylem={
                    tenantView ? undefined : (
                      <Button ikon={Plus} onClick={() => router.push('/teklif/yeni')}>
                        Teklif oluştur
                      </Button>
                    )
                  }
                />
              )}
            </Card>
          }
        />
      )}

      {!hata && (
        <Pagination
          sayfa={sayfa}
          sonrakiVar={sonrakiVar}
          yukleniyor={yukleniyor}
          onDegistir={setSayfa}
        />
      )}
    </div>
  );
}
