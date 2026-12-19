'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { ArrowLeftRight, Package, Warehouse } from 'lucide-react';
import { apiCall, apiJson, getErrorMessage, hasSession } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { useIlkYukleme } from '@/lib/useYukleme';
import { Alert, PageHeader, Tabs, type TabOgesi } from '@/components/ui';
import { type Depo, type Urun, type UrunBakiye } from '@/lib/stok';
import { UrunlerSekmesi, type TipFiltresi } from './_bilesenler/UrunlerSekmesi';
import { DepolarSekmesi } from './_bilesenler/DepolarSekmesi';
import { TransferSekmesi } from './_bilesenler/TransferSekmesi';

type Sekme = 'urunler' | 'depolar' | 'transfer';

function sekmeMi(deger: string): deger is Sekme {
  return deger === 'urunler' || deger === 'depolar' || deger === 'transfer';
}

function hataMetni(err: unknown, yedek: string): string {
  return err instanceof Error ? err.message : yedek;
}

function tabloSorgusu(aramaSorgu: string, tip: TipFiltresi): string {
  const params = new URLSearchParams();
  if (aramaSorgu) params.set('q', aramaSorgu);
  if (tip !== 'tumu') params.set('tip', tip);
  const metin = params.toString();
  return metin ? `/api/stok?${metin}` : '/api/stok';
}

export default function StokPage() {
  const router = useRouter();
  const salt = useTenantView();
  const [sekme, setSekme] = useState<Sekme>('urunler');
  const [arama, setArama] = useState('');
  const [aramaSorgu, setAramaSorgu] = useState('');
  const [tip, setTip] = useState<TipFiltresi>('tumu');
  const [urunler, setUrunler] = useState<Urun[] | null>(null);
  const [tabloHatasi, setTabloHatasi] = useState('');
  const [stokluUrunler, setStokluUrunler] = useState<Urun[]>([]);
  const [bakiyeler, setBakiyeler] = useState<Map<string, string>>(new Map());
  const [depolar, setDepolar] = useState<Depo[] | null>(null);
  const [yenileme, setYenileme] = useState(0);
  const [depoYenileme, setDepoYenileme] = useState(0);
  const [hata, setHata] = useState('');
  const [bilgi, setBilgi] = useState('');

  useIlkYukleme(() => {
    if (!hasSession()) router.push('/login');
  });

  useEffect(() => {
    const zamanlayici = window.setTimeout(() => setAramaSorgu(arama.trim()), 300);
    return () => window.clearTimeout(zamanlayici);
  }, [arama]);

  useEffect(() => {
    if (!hasSession()) return;
    let iptal = false;
    apiJson<Urun[]>(tabloSorgusu(aramaSorgu, tip))
      .then((veri) => {
        if (iptal) return;
        setUrunler(veri);
        setTabloHatasi('');
      })
      .catch((err) => {
        if (!iptal) setTabloHatasi(hataMetni(err, 'Ürünler yüklenemedi'));
      });
    return () => {
      iptal = true;
    };
  }, [aramaSorgu, tip, yenileme]);

  useEffect(() => {
    if (!hasSession()) return;
    let iptal = false;
    const hatayiYaz = (yedek: string) => (err: unknown) => {
      if (!iptal) setHata(hataMetni(err, yedek));
    };
    apiJson<Urun[]>('/api/stok?tip=stoklu')
      .then((veri) => {
        if (!iptal) setStokluUrunler(veri);
      })
      .catch(hatayiYaz('Ürünler yüklenemedi'));
    apiJson<UrunBakiye[]>('/api/stok/bakiyeler')
      .then((veri) => {
        if (!iptal) setBakiyeler(new Map(veri.map((b) => [b.urun_id, b.bakiye])));
      })
      .catch(hatayiYaz('Bakiyeler yüklenemedi'));
    return () => {
      iptal = true;
    };
  }, [yenileme]);

  useEffect(() => {
    if (!hasSession()) return;
    let iptal = false;
    apiCall('/api/stok/depolar')
      .then(async (yanit) => {
        if (!yanit.ok) {
          throw new Error(await getErrorMessage(yanit, `Depolar yüklenemedi: ${yanit.status}`));
        }
        return (await yanit.json()) as Depo[];
      })
      .then((veri) => {
        if (!iptal) setDepolar(veri);
      })
      .catch((err) => {
        if (!iptal) setHata(hataMetni(err, 'Depolar yüklenemedi'));
      });
    return () => {
      iptal = true;
    };
  }, [depoYenileme]);

  function stokYenile() {
    setYenileme((n) => n + 1);
    setDepoYenileme((n) => n + 1);
  }

  function depolariYenile() {
    setDepoYenileme((n) => n + 1);
  }

  function sekmeSec(anahtar: string) {
    if (!sekmeMi(anahtar)) return;
    setHata('');
    setBilgi('');
    setSekme(anahtar);
  }

  const filtreliMi = arama.trim() !== '' || tip !== 'tumu';

  const sekmeler: TabOgesi[] = [
    {
      anahtar: 'urunler',
      etiket: 'Ürünler',
      ikon: Package,
      icerik: (
        <UrunlerSekmesi
          urunler={urunler}
          tabloHatasi={tabloHatasi}
          stokluUrunler={stokluUrunler}
          bakiyeler={bakiyeler}
          depolar={depolar ?? []}
          arama={arama}
          onAramaDegistir={setArama}
          tip={tip}
          onTipDegistir={setTip}
          filtreliMi={filtreliMi}
          yenileme={yenileme}
          onYenile={stokYenile}
          onBilgi={setBilgi}
          salt={salt}
        />
      ),
    },
    {
      anahtar: 'depolar',
      etiket: 'Depolar',
      ikon: Warehouse,
      icerik: (
        <DepolarSekmesi depolar={depolar} salt={salt} onDegisti={depolariYenile} onBilgi={setBilgi} />
      ),
    },
    {
      anahtar: 'transfer',
      etiket: 'Transfer',
      ikon: ArrowLeftRight,
      icerik: (
        <TransferSekmesi
          stokluUrunler={stokluUrunler}
          depolar={depolar ?? []}
          salt={salt}
          onYenile={stokYenile}
        />
      ),
    },
  ];

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="Stok Yönetimi"
        aciklama="Ürünleri, depoları ve depolar arası stok transferlerini yönetin."
      />
      {salt && <Alert tonu="uyari">Salt okunur görünüm</Alert>}
      {hata && <Alert tonu="hata">{hata}</Alert>}
      {bilgi && <Alert tonu="basari">{bilgi}</Alert>}
      <Tabs etiket="Stok bölümleri" sekmeler={sekmeler} aktif={sekme} onDegistir={sekmeSec} />
    </div>
  );
}
