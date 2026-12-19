'use client';

import { Suspense, useEffect, useState, useSyncExternalStore, type ComponentType } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { Alert, Button, Card, PageHeader, Skeleton } from '@/components/ui';
import { hasSession, isTenantView } from '@/lib/api';
import {
  SIHIRBAZ_ADIMLARI,
  adimTamamMi,
  atlananEkle,
  atlananlariOku,
  ilkEksikAdim,
  kurulumDurumuGetir,
  type KurulumDurumu,
} from '@/lib/kurulum';
import {
  FaturaAdimi,
  FirmaAdimi,
  KasaAdimi,
  MuhasebeAdimi,
  MusavirAdimi,
  UrunAdimi,
  VeriAdimi,
  type AdimProps,
} from './AdimFormlari';

const BILESENLER: Record<number, ComponentType<AdimProps>> = {
  1: FirmaAdimi,
  2: KasaAdimi,
  3: VeriAdimi,
  4: UrunAdimi,
  5: MuhasebeAdimi,
  6: MusavirAdimi,
  7: FaturaAdimi,
};

const SON_ADIM = SIHIRBAZ_ADIMLARI.length;

function KurulumIcerik() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const adimParam = Number(searchParams.get('adim'));
  const [durum, setDurum] = useState<KurulumDurumu | null>(null);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [hata, setHata] = useState('');
  const salt = useSyncExternalStore(() => () => {}, isTenantView, () => false);
  const [atlanan, setAtlanan] = useState<number[]>([]);

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    kurulumDurumuGetir()
      .then((veri) => {
        setAtlanan(atlananlariOku());
        setDurum(veri);
      })
      .catch(() => setHata('Kurulum durumu yüklenemedi'))
      .finally(() => setYukleniyor(false));
  }, [router]);

  const gecerliAdimParam = Number.isInteger(adimParam) && adimParam >= 1 && adimParam <= SON_ADIM;
  const aktifNo = gecerliAdimParam ? adimParam : ilkEksikAdim(durum);
  const adim = SIHIRBAZ_ADIMLARI[aktifNo - 1];
  const Bilesen = BILESENLER[aktifNo];
  const tamam = adimTamamMi(durum, adim);
  const oran = durum && durum.toplam > 0 ? Math.round((durum.tamamlanan / durum.toplam) * 100) : 0;
  const tumuTamam = durum !== null && durum.tamamlanan === durum.toplam;

  function adimaGit(no: number) {
    router.push(`/kurulum?adim=${no}`);
  }

  async function kaydedildi() {
    try {
      setDurum(await kurulumDurumuGetir());
    } catch {
      setHata('Kurulum durumu yenilenemedi');
    }
    if (aktifNo < SON_ADIM) adimaGit(aktifNo + 1);
  }

  function atla() {
    setAtlanan(atlananEkle(aktifNo));
    if (aktifNo < SON_ADIM) adimaGit(aktifNo + 1);
  }

  const ileriGosterilsin = tamam || aktifNo === 6 || aktifNo === SON_ADIM;
  const ileriBirincil = aktifNo === 6;

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="Kurulum"
        aciklama="Firmanızı birkaç adımda hazırlayın. Her adım atlanabilir; istediğiniz zaman geri dönebilirsiniz."
      />

      {salt && <Alert tonu="uyari">Müşavir görünümündesiniz. Sihirbaz yalnızca okunur.</Alert>}

      {hata && <Alert tonu="hata">{hata}</Alert>}

      {yukleniyor && <Skeleton varyant="kart" adet={2} etiket="Kurulum durumu yükleniyor" />}

      {durum && (
        <>
          <Card baslik="İlerleme" aciklama={`${durum.tamamlanan} / ${durum.toplam} adım tamamlandı`} eylem={<span className="text-base font-semibold text-ink-900">%{oran}</span>}>
            <div
              role="progressbar"
              aria-label="Kurulum ilerlemesi"
              aria-valuemin={0}
              aria-valuemax={durum.toplam}
              aria-valuenow={durum.tamamlanan}
              className="h-3 w-full overflow-hidden rounded-full bg-ink-100"
            >
              <div className="h-full rounded-full bg-brand-600" style={{ width: `${oran}%` }} />
            </div>
          </Card>

          {tumuTamam && (
            <Alert
              tonu="basari"
              eylem={
                <Button variant="hayalet" boyut="sm" onClick={() => router.push('/panel')}>
                  Panele dön
                </Button>
              }
            >
              Kurulum tamamlandı.
            </Alert>
          )}

          <div className="grid gap-6 lg:grid-cols-3">
            <div className="order-2 lg:order-1 lg:col-span-1">
              <Card baslik="Adımlar" baslikDuzeyi={3} className="h-fit">
                <nav aria-label="Kurulum adımları">
                  <ol className="flex flex-col gap-1">
                    {SIHIRBAZ_ADIMLARI.map((a) => {
                      const etkin = a.no === aktifNo;
                      const bitti = adimTamamMi(durum, a);
                      return (
                        <li key={a.no}>
                          <button
                            type="button"
                            onClick={() => adimaGit(a.no)}
                            aria-label={`Adım ${a.no}: ${a.baslik}`}
                            aria-current={etkin ? 'step' : undefined}
                            className={`flex min-h-11 w-full items-center gap-3 rounded-md px-3 py-2 text-start text-base transition-colors ${
                              etkin ? 'bg-brand-50 font-semibold text-brand-800' : 'text-ink-800 hover:bg-ink-50'
                            }`}
                          >
                            <span
                              aria-hidden="true"
                              className={`inline-flex size-7 shrink-0 items-center justify-center rounded-full text-sm font-semibold ${
                                bitti
                                  ? 'bg-success-600 text-white'
                                  : atlanan.includes(a.no)
                                    ? 'bg-ink-300 text-ink-900'
                                    : 'bg-ink-100 text-ink-700'
                              }`}
                            >
                              {bitti ? '✓' : a.no}
                            </span>
                            <span className="min-w-0">
                              {a.baslik}
                              {bitti && <span className="block text-sm font-normal text-ink-600">Tamamlandı</span>}
                              {!bitti && atlanan.includes(a.no) && (
                                <span className="block text-sm font-normal text-ink-600">Atlandı</span>
                              )}
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ol>
                </nav>
              </Card>
            </div>

            <div className="order-1 lg:order-2 lg:col-span-2">
              <Card
                baslik={adim.baslik}
                aciklama={adim.aciklama}
                eylem={<span className="text-sm font-medium text-ink-600">Adım {aktifNo} / {SON_ADIM}</span>}
              >
                <div className="flex flex-col gap-6">
                  <Bilesen salt={salt} durum={durum} tamam={tamam} onKaydedildi={kaydedildi} />

                  <div className="flex flex-col gap-3 border-t border-kenar pt-5 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
                    <div>
                      {aktifNo > 1 && (
                        <Button variant="ikincil" onClick={() => adimaGit(aktifNo - 1)}>
                          Geri
                        </Button>
                      )}
                    </div>
                    <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap">
                      {!salt && !tamam && aktifNo < SON_ADIM && (
                        <Button variant="hayalet" onClick={atla}>
                          Bu adımı atla
                        </Button>
                      )}
                      {ileriGosterilsin && aktifNo < SON_ADIM && (
                        <Button variant={ileriBirincil ? 'birincil' : 'ikincil'} onClick={() => adimaGit(aktifNo + 1)}>
                          İleri
                        </Button>
                      )}
                      {aktifNo === SON_ADIM && (
                        <Button variant="birincil" onClick={() => router.push('/panel')}>
                          Panele dön
                        </Button>
                      )}
                    </div>
                  </div>
                </div>
              </Card>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

export default function KurulumSayfasi() {
  return (
    <Suspense fallback={<Skeleton varyant="kart" adet={2} etiket="Kurulum yükleniyor" />}>
      <KurulumIcerik />
    </Suspense>
  );
}
