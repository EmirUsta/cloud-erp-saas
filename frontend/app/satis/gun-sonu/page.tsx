'use client';

import { Suspense, useCallback, useState, type FormEvent, type ReactNode } from 'react';
import { useRouter } from 'next/navigation';
import { Alert, Button, Card, Field, Input, MoneyInput, PageHeader, ResponsiveTable, Skeleton, Stat, Textarea, useToast, type TabloKolonu } from '@/components/ui';
import { tarihMetin } from '@/lib/bicim';
import {
  gunOzetiGetir,
  gunSonlariniGetir,
  gunSonuKaydet,
  istanbulBugunIso,
  kurusCevir,
  tlMetin,
  type GunOzeti,
  type GunSonu,
  type KdvKirilim,
} from '@/lib/perakende';
import { useVarsayilanTarih } from '@/lib/tarih';
import { useYukleme } from '@/lib/useYukleme';

interface GunVerisi {
  tarih: string;
  ozet?: GunOzeti;
  sonlar?: GunSonu[];
  hata?: string;
}

interface AlanHatasi {
  zNo?: string;
  zToplam?: string;
}

function hataMetni(hata: unknown, varsayilan: string): string {
  return hata instanceof Error ? hata.message : varsayilan;
}

const KDV_KOLONLARI: TabloKolonu<KdvKirilim>[] = [
  { anahtar: 'oran', baslik: 'KDV oranı', hucre: (satir) => `%${satir.kdv_orani}`, mobilde: 'baslik' },
  {
    anahtar: 'matrah',
    baslik: 'Matrah',
    hizala: 'sag',
    hucre: (satir) => <span className="tutar">{tlMetin(kurusCevir(satir.matrah))}</span>,
    mobilde: 'alt',
  },
  {
    anahtar: 'kdv',
    baslik: 'KDV',
    hizala: 'sag',
    hucre: (satir) => <span className="tutar">{tlMetin(kurusCevir(satir.kdv))}</span>,
    mobilde: 'alt',
  },
  {
    anahtar: 'toplam',
    baslik: 'Toplam (KDV dahil)',
    hizala: 'sag',
    hucre: (satir) => <span className="tutar">{tlMetin(kurusCevir(satir.tutar_kdv_dahil))}</span>,
    mobilde: 'ust-sag',
  },
];

function FarkKarti({ fark }: { fark: string }) {
  const kurus = kurusCevir(fark);

  if (kurus === 0) {
    return (
      <div className="flex flex-col gap-2 rounded-lg border border-success-100 bg-success-50 p-5 text-success-800">
        <p className="text-2xl font-bold">Tutarlı</p>
        <p className="text-base text-ink-900">Z toplamı sistem toplamıyla eşleşiyor. Fark yok.</p>
      </div>
    );
  }

  const fazla = kurus > 0;
  return (
    <div
      className={
        fazla
          ? 'flex flex-col gap-2 rounded-lg border border-warning-300 bg-warning-50 p-5 text-warning-800'
          : 'flex flex-col gap-2 rounded-lg border border-danger-100 bg-danger-50 p-5 text-danger-800'
      }
    >
      <p className="text-base font-semibold">Fark: {fazla ? 'Z toplamı sistemden yüksek' : 'Z toplamı sistemden düşük'}</p>
      <p className="tutar text-4xl font-bold">
        {fazla ? '+' : ''}
        {tlMetin(kurus)}
      </p>
      <p className="text-base text-ink-900">Fark = Z toplamı − sistem toplamı.</p>
    </div>
  );
}

function DetayKalemi({ etiket, deger }: { etiket: string; deger: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="text-base text-ink-700">{etiket}</dt>
      <dd className="tutar text-base font-semibold text-ink-900">{deger}</dd>
    </div>
  );
}

export default function GunSonuSayfasi() {
  return (
    <Suspense fallback={<Skeleton varyant="kart" adet={2} etiket="Gün sonu yükleniyor" />}>
      <GunSonuEkrani />
    </Suspense>
  );
}

function GunSonuEkrani() {
  const router = useRouter();
  const { goster } = useToast();
  const [tarih, setTarih] = useVarsayilanTarih(istanbulBugunIso);
  const [veri, setVeri] = useState<GunVerisi | null>(null);
  const [sonKayit, setSonKayit] = useState<GunSonu | null>(null);
  const [zNo, setZNo] = useState('');
  const [zToplam, setZToplam] = useState('');
  const [zKdv, setZKdv] = useState('');
  const [sayilanNakit, setSayilanNakit] = useState('');
  const [aciklama, setAciklama] = useState('');
  const [alanHatasi, setAlanHatasi] = useState<AlanHatasi>({});
  const [genelHata, setGenelHata] = useState<string | null>(null);
  const [kaydediliyor, setKaydediliyor] = useState(false);

  const verileriYukle = useCallback(async () => {
    if (!tarih) return;
    const hedef = tarih;
    try {
      const [ozet, sonlar] = await Promise.all([
        gunOzetiGetir(hedef),
        gunSonlariniGetir().catch((): GunSonu[] => []),
      ]);
      setVeri({ tarih: hedef, ozet, sonlar });
    } catch (hata) {
      setVeri({ tarih: hedef, hata: hataMetni(hata, 'Gün özeti yüklenemedi') });
    }
  }, [tarih]);
  const yenile = useYukleme(verileriYukle);

  const yukleniyor = Boolean(tarih) && (veri === null || veri.tarih !== tarih);
  const ozet = !yukleniyor && veri?.ozet ? veri.ozet : null;
  const kayit =
    sonKayit?.tarih === tarih ? sonKayit : (!yukleniyor && veri?.sonlar?.find((satir) => satir.tarih === tarih)) || null;

  async function kaydet(olay: FormEvent<HTMLFormElement>) {
    olay.preventDefault();
    if (!tarih || kaydediliyor) return;
    const yeniHata: AlanHatasi = {
      zNo: zNo.trim() ? undefined : 'Z no girin',
      zToplam: zToplam ? undefined : 'Z toplamını girin',
    };
    setAlanHatasi(yeniHata);
    if (yeniHata.zNo || yeniHata.zToplam) return;

    setKaydediliyor(true);
    setGenelHata(null);
    try {
      const yeni = await gunSonuKaydet({
        tarih,
        z_no: zNo.trim(),
        z_toplam: zToplam,
        z_kdv: zKdv || undefined,
        nakit_sayim: sayilanNakit || undefined,
        aciklama: aciklama.trim() || undefined,
      });
      setSonKayit(yeni);
      setZNo('');
      setZToplam('');
      setZKdv('');
      setSayilanNakit('');
      setAciklama('');
      goster({ tonu: 'basari', mesaj: `Z raporu kaydedildi: ${yeni.z_no}` });
      yenile();
    } catch (hata) {
      setGenelHata(hataMetni(hata, 'Gün sonu kaydedilemedi'));
    } finally {
      setKaydediliyor(false);
    }
  }

  function icerik() {
    if (!tarih) {
      return <Alert tonu="uyari">Gün özetini görmek için bir tarih seçin.</Alert>;
    }
    if (yukleniyor) {
      return <Skeleton varyant="kart" adet={2} etiket="Gün özeti yükleniyor" />;
    }
    if (veri?.hata || !ozet) {
      return (
        <Alert
          tonu="hata"
          eylem={
            <Button variant="ikincil" boyut="sm" onClick={yenile}>
              Yeniden dene
            </Button>
          }
        >
          {veri?.hata ?? 'Gün özeti yüklenemedi'}
        </Alert>
      );
    }

    return (
      <div className="flex flex-col gap-6">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
          <Stat etiket="Fiş sayısı" deger={ozet.fis_sayisi} altMetin={`${ozet.iade_sayisi} iade`} />
          <Stat etiket="Satış toplamı" deger={tlMetin(kurusCevir(ozet.satis_toplam))} tutar />
          <Stat etiket="İade toplamı" deger={tlMetin(kurusCevir(ozet.iade_toplam))} tutar />
          <Stat etiket="Nakit" deger={tlMetin(kurusCevir(ozet.nakit))} tutar />
          <Stat etiket="Kart" deger={tlMetin(kurusCevir(ozet.kart))} tutar />
          <Stat etiket="Net toplam" deger={tlMetin(kurusCevir(ozet.net_toplam))} tutar altMetin="Z ile karşılaştırılan tutar" />
        </div>

        <Card baslik="KDV kırılımı">
          <ResponsiveTable
            etiket="KDV oranlarına göre kırılım"
            columns={KDV_KOLONLARI}
            satirlar={ozet.kdv_kirilim}
            satirAnahtari={(satir) => String(satir.kdv_orani)}
            bos={<p className="px-6 py-8 text-center text-base text-ink-600">Bu güne ait satış yok.</p>}
          />
        </Card>
      </div>
    );
  }

  return (
    <>
      <PageHeader
        baslik="Gün sonu"
        aciklama="Güne ait satışları özetleyin ve Z raporu toplamıyla karşılaştırın."
        eylemler={
          <>
            <Button variant="hayalet" onClick={() => router.push('/satis/fisler')}>
              Fişler
            </Button>
            <Button variant="ikincil" onClick={() => router.push('/satis')}>
              Hızlı Satış
            </Button>
          </>
        }
      />

      <div className="flex flex-col gap-6">
        <Field etiket="Tarih" className="sm:max-w-xs">
          <Input type="date" value={tarih} onChange={(olay) => setTarih(olay.target.value)} />
        </Field>

        {icerik()}

        {kayit ? (
          <Card baslik={`Z raporu: ${kayit.z_no}`} aciklama={`${tarihMetin(kayit.tarih)} tarihli gün sonu kaydı`}>
            <div className="flex flex-col gap-5">
              <FarkKarti fark={kayit.fark} />
              <dl className="flex flex-col gap-2">
                <DetayKalemi etiket="Z toplamı" deger={tlMetin(kurusCevir(kayit.z_toplam))} />
                <DetayKalemi etiket="Sistem toplamı" deger={tlMetin(kurusCevir(kayit.sistem_toplam))} />
                {kayit.z_kdv !== null && <DetayKalemi etiket="Z KDV toplamı" deger={tlMetin(kurusCevir(kayit.z_kdv))} />}
                {kayit.nakit_sayim !== null && (
                  <DetayKalemi etiket="Sayılan nakit" deger={tlMetin(kurusCevir(kayit.nakit_sayim))} />
                )}
              </dl>
              {kayit.aciklama && <p className="text-base text-ink-900">Açıklama: {kayit.aciklama}</p>}
            </div>
          </Card>
        ) : (
          <Card baslik="Z raporu" aciklama="Yazarkasadan alınan Z raporu bilgilerini girin. Kaydedince fark gösterilir.">
            <form onSubmit={kaydet} noValidate className="flex flex-col gap-5">
              <Field etiket="Z no" zorunlu hata={alanHatasi.zNo} ipucu="Yazarkasa Z raporu numarası">
                <Input
                  value={zNo}
                  onChange={(olay) => setZNo(olay.target.value)}
                  autoComplete="off"
                  maxLength={64}
                  disabled={!ozet}
                />
              </Field>
              <Field etiket="Z toplamı" zorunlu hata={alanHatasi.zToplam} ipucu="Z raporundaki genel toplam (KDV dahil)">
                <MoneyInput value={zToplam} onChange={setZToplam} disabled={!ozet} />
              </Field>
              <Field etiket="Z KDV toplamı" ipucu="İsteğe bağlı">
                <MoneyInput value={zKdv} onChange={setZKdv} disabled={!ozet} />
              </Field>
              <Field etiket="Sayılan nakit" ipucu="İsteğe bağlı. Kasada sayılan nakit tutar.">
                <MoneyInput value={sayilanNakit} onChange={setSayilanNakit} disabled={!ozet} />
              </Field>
              <Field etiket="Açıklama" ipucu="İsteğe bağlı">
                <Textarea value={aciklama} onChange={(olay) => setAciklama(olay.target.value)} maxLength={500} disabled={!ozet} />
              </Field>
              {genelHata && <Alert tonu="hata">{genelHata}</Alert>}
              <div>
                <Button type="submit" boyut="lg" yukleniyor={kaydediliyor} disabled={!ozet} tamGenislik className="sm:w-auto">
                  Z raporunu kaydet
                </Button>
              </div>
            </form>
          </Card>
        )}
      </div>
    </>
  );
}
