'use client';

import { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  PageHeader,
  ResponsiveTable,
  Skeleton,
  ToastSaglayici,
  type BadgeDurum,
  type TabloKolonu,
} from '@/components/ui';
import { paraMetin, tarihMetin } from '@/lib/bicim';
import { benBilgisi } from '@/lib/kullanici';
import {
  ALAN_ETIKETI,
  BILDIRIM_ETIKETI,
  DONEM_ETIKETI,
  DURUM_ETIKETI,
  abonelikGetir,
  fiyatSayisi,
  hataMesaji,
  kullanimOrani,
  limitMetni,
  odemeBildirimleriGetir,
  planDegistir,
  planlariGetir,
  ucretliPlanMi,
  type Abonelik,
  type AbonelikDurumu,
  type OdemeBildirimDurumu,
  type OdemeBildirimi,
  type Plan,
  type PlanKodu,
  type UcretliPlanKodu,
} from '@/lib/abonelik';
import HavaleBolumu from './HavaleBolumu';

const ALAN_SIRASI = ['aylik_fatura', 'kullanici', 'depo'] as const;

const DURUM_ROZETI: Record<AbonelikDurumu, BadgeDurum> = {
  deneme: 'beklemede',
  aktif: 'onayli',
  odeme_bekliyor: 'beklemede',
  iptal: 'taslak',
};

const BILDIRIM_ROZETI: Record<OdemeBildirimDurumu, BadgeDurum> = {
  bekliyor: 'beklemede',
  onaylandi: 'onayli',
  reddedildi: 'iptal',
};

const UCRETLI_KODLAR: readonly string[] = ['baslangic', 'profesyonel'];

function ucretliKod(kod: PlanKodu | null): UcretliPlanKodu | null {
  return kod !== null && UCRETLI_KODLAR.includes(kod) ? (kod as UcretliPlanKodu) : null;
}

export default function AbonelikPage() {
  return (
    <ToastSaglayici>
      <AbonelikIcerik />
    </ToastSaglayici>
  );
}

function AbonelikIcerik() {
  const [abonelik, setAbonelik] = useState<Abonelik | null>(null);
  const [planlar, setPlanlar] = useState<Plan[]>([]);
  const [yonetici, setYonetici] = useState(false);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [yuklemeHatasi, setYuklemeHatasi] = useState('');
  const [yenilemeSayaci, setYenilemeSayaci] = useState(0);
  const [islemde, setIslemde] = useState(false);
  const [mesaj, setMesaj] = useState('');
  const [hata, setHata] = useState('');
  const [planUyarilari, setPlanUyarilari] = useState<string[]>([]);
  const [secilenPlan, setSecilenPlan] = useState<UcretliPlanKodu | null>(null);
  const [havaleTutari, setHavaleTutari] = useState('');
  const [bildirimler, setBildirimler] = useState<OdemeBildirimi[] | null>(null);
  const [bildirimHatasi, setBildirimHatasi] = useState('');

  useEffect(() => {
    let iptal = false;
    Promise.all([abonelikGetir(), planlariGetir(), benBilgisi()])
      .then(([abonelikVeri, planVeri, ben]) => {
        if (iptal) return;
        setAbonelik(abonelikVeri);
        setPlanlar(planVeri);
        setYonetici(Boolean(ben?.roles.includes('yonetici')));
        setYuklemeHatasi('');
      })
      .catch((error: unknown) => {
        if (!iptal) setYuklemeHatasi(hataMesaji(error));
      })
      .finally(() => {
        if (!iptal) setYukleniyor(false);
      });
    return () => {
      iptal = true;
    };
  }, [yenilemeSayaci]);

  const bildirimleriYenile = useCallback(() => {
    return odemeBildirimleriGetir()
      .then((veri) => {
        setBildirimler(veri);
        setBildirimHatasi('');
      })
      .catch((error: unknown) => {
        setBildirimHatasi(hataMesaji(error));
      });
  }, []);

  useEffect(() => {
    if (yonetici) void bildirimleriYenile();
  }, [yonetici, bildirimleriYenile, yenilemeSayaci]);

  function yenidenDene() {
    setYukleniyor(true);
    setYuklemeHatasi('');
    setYenilemeSayaci((sayac) => sayac + 1);
  }

  function geriBildirimTemizle() {
    setMesaj('');
    setHata('');
    setPlanUyarilari([]);
  }

  function degistirMesaji(bekleyen: PlanKodu | null, odemeGerekli: boolean): string {
    if (bekleyen) {
      const ad = planlar.find((p) => p.kod === bekleyen)?.ad ?? bekleyen;
      if (odemeGerekli) return `Ödemeniz onaylanınca ${ad} paketine geçilecek.`;
      return `Geçiş ${ad} paketine dönem sonunda uygulanacak.`;
    }
    if (odemeGerekli) return 'Plan güncellendi. Yeni paket için ödeme bekleniyor.';
    return 'Plan güncellendi.';
  }

  async function planSec(kod: PlanKodu) {
    setIslemde(true);
    geriBildirimTemizle();
    try {
      const sonuc = await planDegistir(kod);
      setAbonelik(sonuc.abonelik);
      setPlanUyarilari(sonuc.uyarilar);
      setMesaj(degistirMesaji(sonuc.abonelik.bekleyen_plan, sonuc.odeme_gerekli));
      const ucretli = ucretliKod(kod);
      if (sonuc.odeme_gerekli && sonuc.tutar && ucretli) {
        setSecilenPlan(ucretli);
        setHavaleTutari(sonuc.tutar);
      }
    } catch (error) {
      setHata(hataMesaji(error));
    } finally {
      setIslemde(false);
    }
  }

  function planAksiyonu(plan: Plan): { etiket: string; kod: PlanKodu | null } {
    if (!abonelik) return { etiket: '', kod: null };
    if (plan.kod === abonelik.plan.kod) return { etiket: 'Mevcut plan', kod: null };
    if (!plan.secilebilir) return { etiket: 'Yakında', kod: null };
    if (abonelik.bekleyen_plan === plan.kod) return { etiket: 'Geçiş planlandı', kod: null };
    if (plan.kod === 'ucretsiz') return { etiket: 'Ücretsize geç (iptal)', kod: plan.kod };
    return fiyatSayisi(plan) > fiyatSayisi(abonelik.plan)
      ? { etiket: 'Yükselt', kod: plan.kod }
      : { etiket: 'Düşür', kod: plan.kod };
  }

  function havaleyeGec(kod: UcretliPlanKodu) {
    setSecilenPlan(kod);
    setHavaleTutari('');
    document.getElementById('havale-bolumu')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  const varsayilanHavalePlani: UcretliPlanKodu | null =
    abonelik !== null && (abonelik.durum === 'odeme_bekliyor' || abonelik.bekleyen_plan !== null)
      ? ucretliKod(abonelik.bekleyen_plan ?? abonelik.plan.kod)
      : null;
  const aktifHavalePlani = secilenPlan ?? varsayilanHavalePlani;
  const aktifHavalePlanAdi = planlar.find((p) => p.kod === aktifHavalePlani)?.ad ?? aktifHavalePlani ?? '';

  const bildirimKolonlari: TabloKolonu<OdemeBildirimi>[] = [
    {
      anahtar: 'paket',
      baslik: 'Paket',
      mobilde: 'baslik',
      hucre: (oge) => (
        <span className="block">
          {planlar.find((p) => p.kod === oge.plan_kodu)?.ad ?? oge.plan_kodu}
          <span className="block text-sm font-normal text-ink-600">{DONEM_ETIKETI[oge.donem]}</span>
        </span>
      ),
    },
    {
      anahtar: 'tarih',
      baslik: 'Ödeme tarihi',
      hucre: (oge) => <span className="whitespace-nowrap">{tarihMetin(oge.odeme_tarihi)}</span>,
    },
    {
      anahtar: 'gonderen',
      baslik: 'Gönderen',
      hucre: (oge) => oge.gonderen_ad,
    },
    {
      anahtar: 'tutar',
      baslik: 'Tutar',
      hizala: 'sag',
      hucre: (oge) => <span className="tutar whitespace-nowrap">{paraMetin(oge.tutar)} TL</span>,
    },
    {
      anahtar: 'durum',
      baslik: 'Durum',
      mobilde: 'ust-sag',
      hucre: (oge) => (
        <span className="flex flex-col items-start gap-1">
          <Badge durum={BILDIRIM_ROZETI[oge.durum]}>{BILDIRIM_ETIKETI[oge.durum]}</Badge>
          {oge.karar_notu && <span className="text-sm text-ink-600">{oge.karar_notu}</span>}
        </span>
      ),
    },
  ];

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader baslik="Abonelik" aciklama="Paketinizi, kullanımınızı ve ödeme durumunuzu buradan takip edin." />

      {yukleniyor && <Skeleton varyant="kart" adet={3} etiket="Abonelik bilgileri yükleniyor" />}

      {yuklemeHatasi && (
        <Alert
          tonu="hata"
          eylem={
            <Button variant="ikincil" boyut="sm" ikon={RefreshCw} onClick={yenidenDene}>
              Yeniden dene
            </Button>
          }
        >
          {yuklemeHatasi}
        </Alert>
      )}

      {mesaj && <Alert tonu="basari">{mesaj}</Alert>}
      {hata && <Alert tonu="hata">{hata}</Alert>}
      {planUyarilari.length > 0 && (
        <Alert tonu="uyari">
          <ul className="list-inside list-disc space-y-1">
            {planUyarilari.map((u) => (
              <li key={u}>{u}</li>
            ))}
          </ul>
        </Alert>
      )}

      {abonelik && (
        <Card
          baslik={`Mevcut plan: ${abonelik.plan.ad}`}
          aciklama={abonelik.plan.aciklama}
          eylem={<Badge durum={DURUM_ROZETI[abonelik.durum]}>{DURUM_ETIKETI[abonelik.durum]}</Badge>}
        >
          <div className="flex flex-col gap-5">
            <p className="text-base text-ink-900">
              Aylık ücret: <span className="tutar font-semibold">{paraMetin(abonelik.plan.fiyat_aylik)} TL</span>{' '}
              <span className="text-ink-600">(KDV hariç)</span>
            </p>

            <dl className="grid gap-4 text-base sm:grid-cols-2">
              {abonelik.deneme_kalan_gun !== null && abonelik.deneme_bitis && (
                <div className="flex flex-col gap-1">
                  <dt className="text-sm font-medium text-ink-600">Deneme süresi</dt>
                  <dd className="font-medium text-ink-900">
                    {abonelik.deneme_kalan_gun} gün kaldı ({tarihMetin(abonelik.deneme_bitis)} tarihine kadar)
                  </dd>
                </div>
              )}
              {abonelik.bekleyen_plan && (
                <div className="flex flex-col gap-1">
                  <dt className="text-sm font-medium text-ink-600">Bekleyen geçiş</dt>
                  <dd className="font-medium text-ink-900">
                    {planlar.find((p) => p.kod === abonelik.bekleyen_plan)?.ad ?? abonelik.bekleyen_plan}
                  </dd>
                </div>
              )}
              {abonelik.donem_bitis && (
                <div className="flex flex-col gap-1">
                  <dt className="text-sm font-medium text-ink-600">Dönem sonu</dt>
                  <dd className="font-medium text-ink-900">{tarihMetin(abonelik.donem_bitis)}</dd>
                </div>
              )}
              {abonelik.odeme_tolerans_bitis && (
                <div className="flex flex-col gap-1">
                  <dt className="text-sm font-medium text-ink-600">Ödeme için son gün</dt>
                  <dd className="font-medium text-ink-900">{tarihMetin(abonelik.odeme_tolerans_bitis)}</dd>
                </div>
              )}
            </dl>

            {abonelik.uyarilar.length > 0 && (
              <Alert tonu={abonelik.kayit_kilitli ? 'hata' : 'uyari'}>
                <ul className="list-inside list-disc space-y-1">
                  {abonelik.uyarilar.map((u) => (
                    <li key={u}>{u}</li>
                  ))}
                </ul>
              </Alert>
            )}
          </div>
        </Card>
      )}

      {abonelik && aktifHavalePlani && (
        <div id="havale-bolumu" className="scroll-mt-6">
          <HavaleBolumu
            key={`${aktifHavalePlani}|${havaleTutari}`}
            plan={aktifHavalePlani}
            planAdi={aktifHavalePlanAdi}
            yonetici={yonetici}
            onimTutari={havaleTutari}
            onBildirimGonderildi={() => void bildirimleriYenile()}
          />
        </div>
      )}

      {planlar.length > 0 && (
        <section aria-labelledby="paketler-baslik" className="flex flex-col gap-4">
          <div className="flex flex-col gap-1">
            <h2 id="paketler-baslik" className="text-xl font-semibold text-ink-900">
              Paketler
            </h2>
            <p className="text-base text-ink-600">
              Fiyatlar aylık ve KDV hariç gösterilir. Yükseltme hemen, düşürme dönem sonunda uygulanır.
            </p>
            {abonelik && !yonetici && (
              <p className="text-base text-ink-600">Paket değişikliği yalnızca yönetici tarafından yapılabilir.</p>
            )}
          </div>

          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            {planlar.map((plan) => {
              const aksiyon = abonelik ? planAksiyonu(plan) : { etiket: '', kod: null };
              const mevcut = abonelik?.plan.kod === plan.kod;
              const havaleAcilabilir = ucretliPlanMi(plan) && !mevcut && plan.secilebilir;
              return (
                <Card
                  key={plan.kod}
                  baslik={plan.ad}
                  baslikDuzeyi={3}
                  eylem={mevcut ? <Badge durum="onayli">Mevcut plan</Badge> : undefined}
                  className="flex flex-col"
                >
                  <div className="flex flex-1 flex-col gap-4">
                    <p className="text-base text-ink-600">{plan.aciklama}</p>
                    <p className="text-ink-900">
                      <span className="tutar text-2xl font-bold">{paraMetin(plan.fiyat_aylik)} TL</span>
                      <span className="text-sm text-ink-600"> / ay, KDV hariç</span>
                    </p>
                    <dl className="divide-y divide-kenar text-base">
                      <div className="flex justify-between gap-3 py-2">
                        <dt className="text-ink-600">Aylık fatura</dt>
                        <dd className="tutar font-medium text-ink-900">{plan.aylik_fatura ?? 'Sınırsız'}</dd>
                      </div>
                      <div className="flex justify-between gap-3 py-2">
                        <dt className="text-ink-600">Kullanıcı</dt>
                        <dd className="tutar font-medium text-ink-900">{plan.kullanici ?? 'Sınırsız'}</dd>
                      </div>
                      <div className="flex justify-between gap-3 py-2">
                        <dt className="text-ink-600">Depo</dt>
                        <dd className="tutar font-medium text-ink-900">{plan.depo ?? 'Sınırsız'}</dd>
                      </div>
                      <div className="flex justify-between gap-3 py-2">
                        <dt className="text-ink-600">Döviz</dt>
                        <dd className="font-medium text-ink-900">{plan.doviz ? 'Var' : 'Yok'}</dd>
                      </div>
                      <div className="flex justify-between gap-3 py-2">
                        <dt className="text-ink-600">e-Belge</dt>
                        <dd className="font-medium text-ink-900">{plan.e_belge_sinirsiz ? 'Sınırsız' : 'Kontörlü'}</dd>
                      </div>
                    </dl>
                    <div className="mt-auto flex flex-col gap-2">
                      {aksiyon.kod ? (
                        <Button
                          variant="ikincil"
                          tamGenislik
                          disabled={islemde || !yonetici}
                          onClick={() => aksiyon.kod && planSec(aksiyon.kod)}
                        >
                          {aksiyon.etiket}
                        </Button>
                      ) : (
                        !mevcut && <p className="py-2 text-center text-base text-ink-600">{aksiyon.etiket}</p>
                      )}
                      {havaleAcilabilir && (
                        <Button
                          variant="hayalet"
                          tamGenislik
                          onClick={() => {
                            const kod = ucretliKod(plan.kod);
                            if (kod) havaleyeGec(kod);
                          }}
                        >
                          Havale ile öde
                        </Button>
                      )}
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>

          <p className="text-sm text-ink-600">
            Paket fiyatları kesinleşmemiştir. Mali müşavir paketi bilgi amaçlı olup henüz satışa sunulmamıştır.
          </p>
        </section>
      )}

      {abonelik && (
        <Card baslik="Kullanım" aciklama="Limit aşıldığında yalnızca yeni kayıt oluşturulamaz. Verilerinize erişim ve dışa aktarma her zaman açıktır.">
          <ul className="flex flex-col gap-5">
            {ALAN_SIRASI.map((alan) => {
              const kalem = abonelik.kullanim[alan];
              const oran = kullanimOrani(kalem);
              return (
                <li key={alan} className="flex flex-col gap-2">
                  <div className="flex items-baseline justify-between gap-3 text-base">
                    <span className="font-medium text-ink-900">{ALAN_ETIKETI[alan]}</span>
                    <span className="tutar text-ink-700">{limitMetni(kalem)}</span>
                  </div>
                  {oran !== null ? (
                    <div
                      role="progressbar"
                      aria-label={ALAN_ETIKETI[alan]}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={oran}
                      className="h-3 w-full overflow-hidden rounded-full bg-ink-100"
                    >
                      <div
                        className={`h-full rounded-full ${oran >= 100 ? 'bg-danger-600' : oran >= 80 ? 'bg-warning-600' : 'bg-brand-600'}`}
                        style={{ width: `${oran}%` }}
                      />
                    </div>
                  ) : (
                    <p className="text-sm text-ink-600">Bu pakette sınır yok</p>
                  )}
                </li>
              );
            })}
          </ul>
        </Card>
      )}

      {yonetici && (
        <Card
          baslik="Ödeme bildirimleri"
          aciklama="Gönderdiğiniz havale bildirimlerinin onay durumu."
        >
          {bildirimHatasi && (
            <Alert
              tonu="hata"
              eylem={
                <Button variant="ikincil" boyut="sm" ikon={RefreshCw} onClick={() => void bildirimleriYenile()}>
                  Yeniden dene
                </Button>
              }
            >
              {bildirimHatasi}
            </Alert>
          )}
          {!bildirimHatasi && bildirimler === null && <Skeleton varyant="satir" adet={2} etiket="Ödeme bildirimleri yükleniyor" />}
          {bildirimler && (
            <ResponsiveTable
              etiket="Ödeme bildirimleri"
              columns={bildirimKolonlari}
              satirlar={bildirimler}
              satirAnahtari={(oge) => oge.id}
              bos={
                <EmptyState
                  baslik="Henüz ödeme bildiriminiz yok"
                  aciklama="Havale ile ödeme yaptığınızda bildirimi yukarıdaki formdan gönderin. Onay durumunu bu listeden takip edebilirsiniz."
                  eylem={
                    <Button
                      variant="ikincil"
                      boyut="sm"
                      onClick={() => document.getElementById('havale-bolumu')?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
                    >
                      Bildirim formuna git
                    </Button>
                  }
                />
              }
            />
          )}
        </Card>
      )}
    </div>
  );
}
