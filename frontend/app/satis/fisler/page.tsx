'use client';

import { Suspense, useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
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
  Skeleton,
  useToast,
  type TabloKolonu,
} from '@/components/ui';
import {
  fisGetir,
  fisleriGetir,
  iadeEt,
  istanbulBugunIso,
  kurusCevir,
  tlMetin,
  type FisDetayGorunum,
  type FisOzet,
} from '@/lib/perakende';
import { useVarsayilanTarih } from '@/lib/tarih';

interface FisListesiVerisi {
  tarih: string;
  fisler?: FisOzet[];
  hata?: string;
}

interface SeciliFis {
  id: string;
  fis: FisDetayGorunum | null;
  hata: string | null;
}

function fisDurumu(durum: string) {
  return durum === 'iade' ? <Badge durum="iptal">İade</Badge> : <Badge durum="onayli">Tamam</Badge>;
}

function hataMetni(hata: unknown, varsayilan: string): string {
  return hata instanceof Error ? hata.message : varsayilan;
}

const KOLONLAR: TabloKolonu<FisOzet>[] = [
  { anahtar: 'no', baslik: 'Fiş no', hucre: (fis) => fis.no, mobilde: 'baslik' },
  { anahtar: 'saat', baslik: 'Saat', hucre: (fis) => fis.saat || '-', mobilde: 'alt' },
  { anahtar: 'durum', baslik: 'Durum', hucre: (fis) => fisDurumu(fis.durum), mobilde: 'alt' },
  {
    anahtar: 'tutar',
    baslik: 'Toplam',
    hizala: 'sag',
    hucre: (fis) => <span className="tutar">{tlMetin(kurusCevir(fis.toplam_kdv_dahil))}</span>,
    mobilde: 'ust-sag',
  },
];

export default function SatisFisleriSayfasi() {
  return (
    <Suspense fallback={<Skeleton varyant="kart" adet={2} etiket="Fişler yükleniyor" />}>
      <SatisFisleri />
    </Suspense>
  );
}

function SatisFisleri() {
  const router = useRouter();
  const { goster } = useToast();
  const [tarih, setTarih] = useVarsayilanTarih(istanbulBugunIso);
  const [veri, setVeri] = useState<FisListesiVerisi | null>(null);
  const [yenileme, setYenileme] = useState(0);
  const [secili, setSecili] = useState<SeciliFis | null>(null);
  const [iadeHedefi, setIadeHedefi] = useState<FisOzet | FisDetayGorunum | null>(null);
  const [iadeYapiliyor, setIadeYapiliyor] = useState(false);

  const listeYukle = useCallback(async (hedefTarih: string) => {
    try {
      const fisler = await fisleriGetir(hedefTarih);
      setVeri({ tarih: hedefTarih, fisler });
    } catch (hata) {
      setVeri({ tarih: hedefTarih, hata: hataMetni(hata, 'Fişler yüklenemedi') });
    }
  }, []);

  useEffect(() => {
    if (!tarih) return;
    void listeYukle(tarih);
  }, [tarih, yenileme, listeYukle]);

  const yukleniyor = Boolean(tarih) && (veri === null || veri.tarih !== tarih);
  const fisler = !yukleniyor && veri?.fisler ? veri.fisler : [];

  function yenile() {
    setYenileme((n) => n + 1);
  }

  async function fisAc(id: string) {
    setSecili({ id, fis: null, hata: null });
    try {
      const fis = await fisGetir(id);
      setSecili((onceki) => (onceki?.id === id ? { id, fis, hata: null } : onceki));
    } catch (hata) {
      setSecili((onceki) => (onceki?.id === id ? { id, fis: null, hata: hataMetni(hata, 'Fiş detayı yüklenemedi') } : onceki));
    }
  }

  function iadeyeGec(fis: FisDetayGorunum) {
    setSecili(null);
    setIadeHedefi(fis);
  }

  async function iadeOnayla() {
    const hedef = iadeHedefi;
    if (!hedef || iadeYapiliyor) return;
    setIadeYapiliyor(true);
    try {
      const iade = await iadeEt(hedef.id);
      setIadeHedefi(null);
      goster({ tonu: 'basari', mesaj: `İade fişi oluşturuldu: ${iade.no}` });
      yenile();
    } catch (hata) {
      setIadeHedefi(null);
      goster({ tonu: 'hata', mesaj: hataMetni(hata, 'İade işlemi yapılamadı') });
    } finally {
      setIadeYapiliyor(false);
    }
  }

  const seciliFis = secili?.fis ?? null;
  const iadeEdilebilir = seciliFis !== null && seciliFis.durum !== 'iade' && !seciliFis.iade_fis_id;

  function tarihIcerigi() {
    if (!tarih) {
      return <Alert tonu="uyari">Listelemek için bir tarih seçin.</Alert>;
    }
    if (yukleniyor) {
      return <Skeleton varyant="kart" adet={1} etiket="Fişler yükleniyor" />;
    }
    if (veri?.hata) {
      return (
        <Alert
          tonu="hata"
          eylem={
            <Button variant="ikincil" boyut="sm" onClick={yenile}>
              Yeniden dene
            </Button>
          }
        >
          {veri.hata}
        </Alert>
      );
    }
    return (
      <ResponsiveTable
        etiket={`${tarih} tarihli satış fişleri`}
        columns={KOLONLAR}
        satirlar={fisler}
        satirAnahtari={(fis) => fis.id}
        onSatirTikla={(fis) => void fisAc(fis.id)}
        bos={
          <EmptyState
            baslik="Bu tarihte fiş yok"
            aciklama="Satış yapmak için Hızlı Satış ekranını açın."
            eylem={
              <Button variant="ikincil" onClick={() => router.push('/satis')}>
                Hızlı Satış ekranına git
              </Button>
            }
          />
        }
      />
    );
  }

  return (
    <>
      <PageHeader
        baslik="Satış fişleri"
        aciklama="Güne ait fişler. Detayını görmek için satıra dokunun."
        eylemler={
          <>
            <Button variant="hayalet" onClick={() => router.push('/satis/gun-sonu')}>
              Gün sonu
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

        <Card baslik="Fişler" aciklama={!yukleniyor && !veri?.hata ? `${fisler.length} fiş` : undefined}>
          {tarihIcerigi()}
        </Card>
      </div>

      <Modal
        acik={secili !== null}
        kapat={() => setSecili(null)}
        baslik={seciliFis ? `Fiş ${seciliFis.no}` : 'Fiş detayı'}
        aciklama={seciliFis ? `${seciliFis.tarihMetni} ${seciliFis.saat}` : undefined}
        altEylemler={
          <>
            <Button variant="ikincil" onClick={() => setSecili(null)}>
              Kapat
            </Button>
            {iadeEdilebilir && seciliFis && (
              <Button variant="tehlike" onClick={() => iadeyeGec(seciliFis)}>
                İade et
              </Button>
            )}
          </>
        }
      >
        {secili?.hata && <Alert tonu="hata">{secili.hata}</Alert>}
        {!secili?.hata && !seciliFis && <Skeleton varyant="satir" adet={4} etiket="Fiş detayı yükleniyor" />}
        {seciliFis && (
          <div className="flex flex-col gap-5">
            <div className="flex flex-wrap items-center gap-3">{fisDurumu(seciliFis.durum)}</div>

            {seciliFis.iade_fis_id && <Alert tonu="bilgi">Bu fiş iade edildi.</Alert>}
            {seciliFis.durum === 'iade' && <Alert tonu="bilgi">Bu bir iade fişidir.</Alert>}

            <ul className="divide-y divide-kenar">
              {seciliFis.satirlar.map((satir) => (
                <li key={satir.id} className="flex items-start justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <p className="break-words font-semibold text-ink-900">{satir.ad}</p>
                    <p className="tutar text-sm text-ink-700">
                      {satir.miktar} × {tlMetin(kurusCevir(satir.birim_fiyat_kdv_dahil))}
                    </p>
                  </div>
                  <p className="tutar shrink-0 font-semibold text-ink-900">{tlMetin(kurusCevir(satir.tutar_kdv_dahil))}</p>
                </li>
              ))}
            </ul>

            <dl className="flex flex-col gap-2 text-base">
              <div className="flex items-baseline justify-between gap-3">
                <dt className="font-semibold text-ink-900">Toplam (KDV dahil)</dt>
                <dd className="tutar font-bold text-ink-900">{tlMetin(kurusCevir(seciliFis.toplam_kdv_dahil))}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-3">
                <dt className="text-ink-700">KDV toplamı</dt>
                <dd className="tutar text-ink-900">{tlMetin(kurusCevir(seciliFis.kdv_toplam))}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-3">
                <dt className="text-ink-700">Nakit</dt>
                <dd className="tutar text-ink-900">{tlMetin(kurusCevir(seciliFis.nakit))}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-3">
                <dt className="text-ink-700">Kart</dt>
                <dd className="tutar text-ink-900">{tlMetin(kurusCevir(seciliFis.kart))}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-3">
                <dt className="text-ink-700">Para üstü</dt>
                <dd className="tutar text-ink-900">{tlMetin(kurusCevir(seciliFis.para_ustu))}</dd>
              </div>
            </dl>
          </div>
        )}
      </Modal>

      {iadeHedefi && (
        <OnayPaneli
          baslik="Fiş iade edilsin mi?"
          mesaj={`${iadeHedefi.no} numaralı fişteki ürünler stoka geri eklenir ve fişteki tahsilat geri alınır.`}
          onayMetni="İade et"
          tehlikeli
          onOnay={() => void iadeOnayla()}
          onVazgec={() => setIadeHedefi(null)}
        />
      )}
    </>
  );
}
