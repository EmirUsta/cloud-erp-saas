'use client';

import { useState } from 'react';
import { Plus } from 'lucide-react';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Input,
  ResponsiveTable,
  Skeleton,
  type TabloKolonu,
} from '@/components/ui';
import { paraMetin } from '@/lib/bicim';
import { miktarBicimle, stokluMu, tipEtiket, type Depo, type Urun, type UrunTip } from '@/lib/stok';
import { HareketFormu } from './HareketFormu';
import { KirilimKarti } from './KirilimKarti';
import { UrunFormu } from './UrunFormu';

export type TipFiltresi = 'tumu' | UrunTip;

const TIP_FILTRELERI: { deger: TipFiltresi; etiket: string }[] = [
  { deger: 'tumu', etiket: 'Tümü' },
  { deger: 'stoklu', etiket: 'Stoklu' },
  { deger: 'hizmet', etiket: 'Hizmet' },
];

interface UrunlerSekmesiProps {
  urunler: Urun[] | null;
  tabloHatasi: string;
  stokluUrunler: Urun[];
  bakiyeler: Map<string, string>;
  depolar: Depo[];
  arama: string;
  onAramaDegistir: (deger: string) => void;
  tip: TipFiltresi;
  onTipDegistir: (deger: TipFiltresi) => void;
  filtreliMi: boolean;
  yenileme: number;
  onYenile: () => void;
  onBilgi: (mesaj: string) => void;
  salt: boolean;
}

export function UrunlerSekmesi({
  urunler,
  tabloHatasi,
  stokluUrunler,
  bakiyeler,
  depolar,
  arama,
  onAramaDegistir,
  tip,
  onTipDegistir,
  filtreliMi,
  yenileme,
  onYenile,
  onBilgi,
  salt,
}: UrunlerSekmesiProps) {
  const [acikUrunId, setAcikUrunId] = useState<string | null>(null);
  const [formAcik, setFormAcik] = useState(false);
  const [formSayaci, setFormSayaci] = useState(0);

  const acikUrun = urunler?.find((u) => u.id === acikUrunId) ?? null;

  function kirilimDegistir(urunId: string) {
    setAcikUrunId((mevcut) => (mevcut === urunId ? null : urunId));
  }

  function formuAc() {
    setFormSayaci((n) => n + 1);
    setFormAcik(true);
  }

  function urunKaydedildi() {
    onBilgi('Ürün eklendi');
    onYenile();
  }

  function filtreleriTemizle() {
    onAramaDegistir('');
    onTipDegistir('tumu');
  }

  const kolonlar: TabloKolonu<Urun>[] = [
    {
      anahtar: 'kod',
      baslik: 'Kod',
      mobilde: 'baslik',
      hucre: (u) =>
        stokluMu(u) ? (
          <Button
            variant="hayalet"
            boyut="sm"
            aria-expanded={acikUrunId === u.id}
            onClick={() => kirilimDegistir(u.id)}
          >
            {u.kod}
          </Button>
        ) : (
          u.kod
        ),
    },
    { anahtar: 'ad', baslik: 'Ad', mobilde: 'alt', hucre: (u) => u.ad },
    {
      anahtar: 'tip',
      baslik: 'Tip',
      hucre: (u) => <Badge durum={stokluMu(u) ? 'taslak' : 'beklemede'}>{tipEtiket(u.tip)}</Badge>,
    },
    {
      anahtar: 'barkod',
      baslik: 'Barkod',
      hucre: (u) => <span className="tutar">{u.barkod ?? '—'}</span>,
    },
    { anahtar: 'birim', baslik: 'Birim', hucre: (u) => u.birim },
    {
      anahtar: 'satis',
      baslik: 'Satış fiyatı',
      hizala: 'sag',
      hucre: (u) => <span className="tutar">{paraMetin(u.satis_fiyati, { birim: '₺' })}</span>,
    },
    {
      anahtar: 'stok',
      baslik: 'Stok miktarı',
      hizala: 'sag',
      hucre: (u) =>
        stokluMu(u) ? (
          <span className="tutar">{miktarBicimle(bakiyeler.get(u.id) ?? '0')}</span>
        ) : (
          '—'
        ),
    },
    { anahtar: 'kdv', baslik: 'KDV', hizala: 'sag', hucre: (u) => `%${u.kdv_orani}` },
  ];

  function listeIcerigi() {
    if (urunler === null) {
      return tabloHatasi ? null : <Skeleton varyant="satir" adet={4} etiket="Ürünler yükleniyor" />;
    }
    if (urunler.length === 0) {
      return filtreliMi ? (
        <EmptyState
          baslik="Aramanıza uygun ürün yok"
          aciklama="Farklı bir kelime deneyin veya filtreyi temizleyin."
          eylem={
            <Button variant="ikincil" boyut="sm" onClick={filtreleriTemizle}>
              Filtreyi temizle
            </Button>
          }
        />
      ) : (
        <EmptyState
          baslik="Henüz ürün eklenmemiş"
          aciklama="Başlamak için Yeni ürün düğmesini kullanın. Ürünü stoklu ya da hizmet olarak tanımlayabilirsiniz."
        />
      );
    }
    return (
      <ResponsiveTable
        etiket="Ürün listesi"
        columns={kolonlar}
        satirlar={urunler}
        satirAnahtari={(u) => u.id}
      />
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <Card
        baslik="Ürün listesi"
        aciklama={urunler ? `${urunler.length} ürün` : undefined}
        eylem={
          <Button ikon={Plus} disabled={salt} onClick={formuAc}>
            Yeni ürün
          </Button>
        }
      >
        <div className="flex flex-col gap-5">
          <Field etiket="Ürün ara" ipucu="Ad, kod veya barkod ile arayın.">
            <Input
              type="search"
              value={arama}
              onChange={(e) => onAramaDegistir(e.target.value)}
              placeholder="Örn. U001 veya barkod"
              autoComplete="off"
              enterKeyHint="search"
            />
          </Field>
          <div role="group" aria-label="Ürün tipine göre filtrele" className="flex flex-wrap gap-2">
            {TIP_FILTRELERI.map((filtre) => {
              const secili = tip === filtre.deger;
              return (
                <Button
                  key={filtre.deger}
                  variant="ikincil"
                  boyut="sm"
                  aria-pressed={secili}
                  onClick={() => onTipDegistir(filtre.deger)}
                  className={secili ? 'border-brand-600 bg-brand-50 text-brand-800' : undefined}
                >
                  {filtre.etiket}
                </Button>
              );
            })}
          </div>
          {tabloHatasi && (
            <Alert
              tonu="hata"
              eylem={
                <Button variant="ikincil" boyut="sm" onClick={onYenile}>
                  Yeniden dene
                </Button>
              }
            >
              {tabloHatasi}
            </Alert>
          )}
          {listeIcerigi()}
        </div>
      </Card>

      {acikUrun && (
        <KirilimKarti
          urun={acikUrun}
          yenileme={yenileme}
          onKapat={() => setAcikUrunId(null)}
        />
      )}

      <Card
        baslik="Stok hareketi"
        aciklama="Pozitif miktar stok girişi, negatif miktar çıkış veya düzeltmedir."
      >
        <HareketFormu
          stokluUrunler={stokluUrunler}
          depolar={depolar}
          salt={salt}
          onKaydedildi={onYenile}
          onBilgi={onBilgi}
        />
      </Card>

      <UrunFormu
        key={formSayaci}
        acik={formAcik}
        kapat={() => setFormAcik(false)}
        onKaydedildi={urunKaydedildi}
      />
    </div>
  );
}
