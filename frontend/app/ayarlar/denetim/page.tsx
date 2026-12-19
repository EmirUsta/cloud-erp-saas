'use client';

import { FormEvent, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  Alert,
  Button,
  Card,
  Checkbox,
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
import { hasSession } from '@/lib/api';
import {
  BOS_FILTRE,
  DENETIM_SAYFA_BOYUTU,
  DenetimFiltre,
  DenetimListe,
  KIMLIK_ETIKETLERI,
  OLAY_ETIKETLERI,
  denetimListele,
  denetimXlsxIndir,
} from '@/lib/denetim';

type DenetimSatiri = DenetimListe['items'][number];

export default function DenetimPage() {
  const router = useRouter();
  const [taslak, setTaslak] = useState<DenetimFiltre>(BOS_FILTRE);
  const [filtre, setFiltre] = useState<DenetimFiltre>(BOS_FILTRE);
  const [sayfa, setSayfa] = useState(1);
  const [veri, setVeri] = useState<DenetimListe | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [indiriliyor, setIndiriliyor] = useState(false);

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    let iptal = false;
    (async () => {
      try {
        const yanit = await denetimListele(filtre, sayfa);
        if (!iptal) {
          setVeri(yanit);
          setError('');
        }
      } catch (err) {
        if (!iptal) setError(err instanceof Error ? err.message : 'Denetim kayıtları yüklenemedi');
      } finally {
        if (!iptal) setLoading(false);
      }
    })();
    return () => {
      iptal = true;
    };
  }, [router, filtre, sayfa]);

  function uygula(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSayfa(1);
    setFiltre(taslak);
  }

  function temizle() {
    setTaslak(BOS_FILTRE);
    setSayfa(1);
    setFiltre(BOS_FILTRE);
  }

  async function indir() {
    setIndiriliyor(true);
    try {
      setError('');
      await denetimXlsxIndir(filtre);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Dosya indirilemedi');
    } finally {
      setIndiriliyor(false);
    }
  }

  const toplamSayfa = veri ? Math.max(1, Math.ceil(veri.toplam / DENETIM_SAYFA_BOYUTU)) : 1;

  const kolonlar: TabloKolonu<DenetimSatiri>[] = [
    {
      anahtar: 'zaman',
      baslik: 'Zaman',
      mobilde: 'alt',
      hucre: (satir) => <span className="whitespace-nowrap">{satir.zaman_metin}</span>,
    },
    {
      anahtar: 'yol',
      baslik: 'Yol',
      mobilde: 'baslik',
      hucre: (satir) => <span className="block break-all font-mono">{satir.yol}</span>,
    },
    {
      anahtar: 'durum',
      baslik: 'Durum',
      mobilde: 'ust-sag',
      hucre: (satir) => (
        <span className="inline-flex items-center gap-2">
          <span className="tutar font-semibold">{satir.durum_kodu}</span>
          {satir.durum_kodu >= 400 && <span className="text-sm text-danger-800">Hata</span>}
        </span>
      ),
    },
    {
      anahtar: 'kimlik',
      baslik: 'Kimlik',
      hucre: (satir) => KIMLIK_ETIKETLERI[satir.kimlik_turu],
    },
    {
      anahtar: 'olay',
      baslik: 'Olay',
      hucre: (satir) => OLAY_ETIKETLERI[satir.olay] ?? satir.olay,
    },
    {
      anahtar: 'yontem',
      baslik: 'Yöntem',
      hucre: (satir) => <span className="font-mono">{satir.yontem}</span>,
    },
    {
      anahtar: 'sure',
      baslik: 'Süre (ms)',
      hizala: 'sag',
      hucre: (satir) => <span className="tutar">{satir.sure_ms}</span>,
    },
    {
      anahtar: 'ip',
      baslik: 'IP',
      hucre: (satir) => <span className="font-mono">{satir.ip}</span>,
    },
  ];

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="Denetim Kaydı"
        aciklama="Hesabınızda yapılan işlemlerin kayıtlarını filtreleyin ve dışa aktarın."
        eylemler={
          <Button variant="ikincil" onClick={indir} yukleniyor={indiriliyor}>
            {indiriliyor ? 'Hazırlanıyor...' : 'Excel İndir'}
          </Button>
        }
      />

      {error && <Alert tonu="hata">{error}</Alert>}

      <Card baslik="Filtreler">
        <form onSubmit={uygula} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5 lg:items-end">
          <Field etiket="Başlangıç">
            <Input type="date" value={taslak.baslangic} onChange={(e) => setTaslak({ ...taslak, baslangic: e.target.value })} />
          </Field>
          <Field etiket="Bitiş">
            <Input type="date" value={taslak.bitis} onChange={(e) => setTaslak({ ...taslak, bitis: e.target.value })} />
          </Field>
          <Field etiket="Yol öneki">
            <Input
              type="text"
              placeholder="/api/cari"
              value={taslak.yol}
              onChange={(e) => setTaslak({ ...taslak, yol: e.target.value })}
            />
          </Field>
          <Field etiket="Olay">
            <Select value={taslak.olay} onChange={(e) => setTaslak({ ...taslak, olay: e.target.value })}>
              <option value="">Tümü</option>
              {Object.entries(OLAY_ETIKETLERI).map(([kod, etiket]) => (
                <option key={kod} value={kod}>
                  {etiket}
                </option>
              ))}
            </Select>
          </Field>
          <Checkbox
            etiket="Yalnızca hatalar"
            checked={taslak.yalnizca_hatalar}
            onChange={(e) => setTaslak({ ...taslak, yalnizca_hatalar: e.target.checked })}
          />
          <div className="flex flex-col gap-3 sm:col-span-2 sm:flex-row lg:col-span-5">
            <Button type="submit" className="w-full sm:w-auto">
              Filtrele
            </Button>
            <Button variant="ikincil" onClick={temizle} className="w-full sm:w-auto">
              Temizle
            </Button>
          </div>
        </form>
      </Card>

      <Card>
        {loading && !veri && <Skeleton varyant="satir" adet={4} etiket="Denetim kayıtları yükleniyor" />}
        {veri && (
          <div className="flex flex-col gap-4">
            <ResponsiveTable
              etiket="Denetim kayıtları"
              columns={kolonlar}
              satirlar={veri.items}
              satirAnahtari={(satir) => satir.id}
              bos={<EmptyState baslik="Kayıt bulunamadı" aciklama="Filtreleri değiştirerek yeniden deneyin." />}
            />
            <div className="flex flex-col gap-3 text-base text-ink-700 sm:flex-row sm:items-center sm:justify-between">
              <span>
                Toplam <span className="tutar">{veri.toplam}</span> kayıt, sayfa {sayfa} / {toplamSayfa}
              </span>
              <Pagination
                sayfa={sayfa}
                sonrakiVar={sayfa < toplamSayfa}
                yukleniyor={loading}
                onDegistir={setSayfa}
              />
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
