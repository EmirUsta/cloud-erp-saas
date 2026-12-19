'use client';

import { Suspense, useEffect, useState, type ReactNode } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { ArrowLeft, Ban, History } from 'lucide-react';
import { apiCall, apiJson, hasSession, getErrorMessage } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { CariSecici } from '@/components/CariSecici';
import { paraMetin, tarihMetin, zamanTarihMetin } from '@/lib/bicim';
import type { CariOzet } from '@/lib/useCariArama';
import {
  type CekDetay,
  DURUM_ETIKET,
  type Hesap,
  TUR_ETIKET,
  isAcik,
  isAlinan,
} from '@/lib/cek';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Modal,
  PageHeader,
  Select,
  Skeleton,
} from '@/components/ui';
import { cekRozetDurumu } from '../durum';

type Islem = 'tahsil' | 'ciro' | 'karsiliksiz' | 'ode' | 'iptal';

const ISLEM_ETIKET: Record<Islem, string> = {
  tahsil: 'Tahsil Et',
  ciro: 'Ciro Et',
  karsiliksiz: 'Karşılıksız',
  ode: 'Öde',
  iptal: 'İptal',
};

function Bilgi({ etiket, sayisal = false, children }: { etiket: string; sayisal?: boolean; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-base text-ink-600">{etiket}</dt>
      <dd className={sayisal ? 'tutar text-lg font-semibold text-ink-900' : 'text-base font-medium text-ink-900 break-words'}>
        {children}
      </dd>
    </div>
  );
}

function CekDetayIcerik() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [cek, setCek] = useState<CekDetay | null>(null);
  const [cariAdlari, setCariAdlari] = useState<Record<string, string>>({});
  const [hesaplar, setHesaplar] = useState<Hesap[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState('');
  const [basari, setBasari] = useState('');
  const tenantView = useTenantView();
  const [islem, setIslem] = useState<Islem | null>(null);
  const [hesapId, setHesapId] = useState('');
  const [cariId, setCariId] = useState('');

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    async function yukle() {
      try {
        const response = await apiCall(`/api/cek/${id}`);
        if (!response.ok) {
          throw new Error(await getErrorMessage(response, 'Çek/senet yüklenemedi'));
        }
        const cekKaydi = (await response.json()) as CekDetay;
        setCek(cekKaydi);
        const [cariKaydi, hesapListesi] = await Promise.all([
          apiJson<CariOzet>(`/api/cari/${cekKaydi.cari_id}`),
          apiJson<Hesap[]>('/api/kasa/hesaplar'),
        ]);
        setCariAdlari((p) => ({ ...p, [cariKaydi.id]: cariKaydi.unvan }));
        setHesaplar(hesapListesi);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Çek/senet yüklenemedi');
      } finally {
        setIsLoading(false);
      }
    }
    yukle();
  }, [id, router]);

  const cariAd = (cariKimligi: string) => cariAdlari[cariKimligi] ?? '-';

  function islemAc(yeni: Islem) {
    if (tenantView) return;
    setError('');
    setBasari('');
    setIslem(yeni);
    setHesapId(hesaplar[0]?.id ?? '');
    setCariId('');
  }

  function islemEtkisi(yeni: Islem): string {
    if (!cek) return '';
    const tutar = `${paraMetin(cek.tutar)} TL`;
    const cari = cariAd(cek.cari_id);
    const hesap = hesaplar.find((h) => h.id === hesapId)?.ad ?? 'seçilen hesap';
    const alinan = isAlinan(cek.tur);
    switch (yeni) {
      case 'tahsil':
        return `${hesap} hesabına ${tutar} giriş yazılır; çek "Tahsil edildi" olur. Hesap planı tanımlıysa muhasebe fişi de oluşur.`;
      case 'ciro':
        return `Ciro: ${cariAd(cariId)} carisine ${tutar} borç hareketi işlenir; çek "Ciro edildi" olur. Ciro edilen çek artık portföyde değildir.`;
      case 'karsiliksiz':
        return `${cari} carisine ${tutar} borç hareketi işlenir; çek "Karşılıksız" olur.`;
      case 'ode':
        return `${hesap} hesabından ${tutar} çıkış yazılır; çek "Ödendi" olur.`;
      case 'iptal':
        return `${cari} carisine ${tutar} ${alinan ? 'borç' : 'alacak'} hareketi işlenir; giriş fişi ters kayda alınır ve çek "İptal" olur.`;
    }
  }

  function islemGerekli(yeni: Islem): { hesap: boolean; cari: boolean } {
    return {
      hesap: yeni === 'tahsil' || yeni === 'ode',
      cari: yeni === 'ciro',
    };
  }

  function islemGecerli(): boolean {
    if (!islem) return false;
    const gereken = islemGerekli(islem);
    if (gereken.hesap && !hesapId) return false;
    if (gereken.cari && !cariId) return false;
    return true;
  }

  async function uygula() {
    if (!cek || !islem || !islemGecerli() || tenantView) return;
    const gereken = islemGerekli(islem);
    const body = gereken.hesap
      ? { hesap_id: hesapId }
      : gereken.cari
        ? { cari_id: cariId }
        : null;
    const tamamlanan = ISLEM_ETIKET[islem];

    setIsBusy(true);
    setError('');
    setBasari('');
    try {
      const response = await apiCall(`/api/cek/${cek.id}/${islem}`, {
        method: 'POST',
        body: body ? JSON.stringify(body) : undefined,
      });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'İşlem başarısız'));
      }
      setCek((await response.json()) as CekDetay);
      setIslem(null);
      setBasari(`${tamamlanan} işlemi tamamlandı.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İşlem başarısız');
    } finally {
      setIsBusy(false);
    }
  }

  function islemleriListele(): Islem[] {
    if (!cek) return [];
    const acik = isAcik(cek.durum);
    const portfoy = cek.durum === 'portfoy';
    if (isAlinan(cek.tur)) {
      const liste: Islem[] = [];
      if (acik) liste.push('tahsil');
      if (portfoy) liste.push('ciro');
      if (acik) liste.push('karsiliksiz');
      if (portfoy) liste.push('iptal');
      return liste;
    }
    const liste: Islem[] = [];
    if (portfoy) liste.push('ode', 'iptal');
    return liste;
  }

  if (isLoading) {
    return (
      <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
        <Skeleton varyant="satir" adet={4} etiket="Çek ve senet yükleniyor" />
      </div>
    );
  }

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      {error && <Alert tonu="hata">{error}</Alert>}

      {!cek ? null : (
        <>
          <PageHeader
            baslik={`${TUR_ETIKET[cek.tur]} ${cek.no}`}
            aciklama={<Badge durum={cekRozetDurumu(cek.durum)}>{DURUM_ETIKET[cek.durum] ?? cek.durum}</Badge>}
            geri={
              <Button variant="hayalet" boyut="sm" ikon={ArrowLeft} onClick={() => router.push('/cek')}>
                Çek / Senet listesine dön
              </Button>
            }
          />

          {tenantView && <Alert tonu="uyari">Salt okunur görünüm</Alert>}
          {basari && <Alert tonu="basari">{basari}</Alert>}

          <Card baslik="Çek bilgileri">
            <dl className="grid grid-cols-1 gap-x-6 gap-y-5 sm:grid-cols-2 lg:grid-cols-3">
              <Bilgi etiket="Cari">{cariAd(cek.cari_id)}</Bilgi>
              <Bilgi etiket="Vade">{tarihMetin(cek.vade)}</Bilgi>
              <Bilgi etiket="Tutar" sayisal>
                {`${paraMetin(cek.tutar)} ${cek.para_birimi}`}
              </Bilgi>
              <Bilgi etiket="Banka / Şube / Hesap">
                {[cek.banka_adi, cek.sube, cek.hesap_no].filter(Boolean).join(' / ') || '-'}
              </Bilgi>
              <Bilgi etiket="Keşideci">{cek.kesideci ?? '-'}</Bilgi>
              <Bilgi etiket="Düzenleyen">{cek.duzenleyen ?? '-'}</Bilgi>
            </dl>
          </Card>

          <Card baslik="İşlemler">
            {islemleriListele().length === 0 ? (
              <EmptyState
                ikon={Ban}
                baslik="Bu durumda uygulanabilir işlem yok."
                aciklama="Çekin durumu değiştiğinde uygun işlemler burada görünür."
              />
            ) : (
              <div className="flex flex-wrap gap-3">
                {islemleriListele().map((i, indeks) => (
                  <Button
                    key={i}
                    variant={i === 'iptal' ? 'tehlike' : indeks === 0 ? 'birincil' : 'ikincil'}
                    onClick={() => islemAc(i)}
                    disabled={isBusy || tenantView}
                  >
                    {ISLEM_ETIKET[i]}
                  </Button>
                ))}
              </div>
            )}
          </Card>

          <Card baslik="Hareket geçmişi">
            {cek.hareketler.length === 0 ? (
              <EmptyState ikon={History} baslik="Henüz hareket yok." />
            ) : (
              <ol className="relative ml-2 flex flex-col gap-6 border-l border-kenar">
                {cek.hareketler.map((h) => (
                  <li key={h.id} className="ml-6 flex flex-col gap-1">
                    <span className="absolute -left-1.5 mt-1.5 size-3 rounded-full bg-brand-600" aria-hidden="true" />
                    <span className="text-base text-ink-600">{zamanTarihMetin(h.tarih)}</span>
                    <span className="text-base font-semibold text-ink-900">
                      {h.eski_durum ? `${DURUM_ETIKET[h.eski_durum]} → ` : 'Giriş → '}
                      {DURUM_ETIKET[h.yeni_durum] ?? h.yeni_durum}
                    </span>
                    <span className="text-base text-ink-700">{h.aciklama}</span>
                  </li>
                ))}
              </ol>
            )}
          </Card>

          {islem && !tenantView && (
            <Modal
              acik
              kapat={() => setIslem(null)}
              baslik={`${ISLEM_ETIKET[islem]} onayı`}
              aciklama={islemEtkisi(islem)}
              rol="alertdialog"
              altEylemler={
                <>
                  <Button variant="ikincil" onClick={() => setIslem(null)} disabled={isBusy}>
                    Vazgeç
                  </Button>
                  <Button onClick={uygula} disabled={isBusy || !islemGecerli()} yukleniyor={isBusy}>
                    {isBusy ? 'İşleniyor...' : 'Onayla'}
                  </Button>
                </>
              }
            >
              <div className="flex flex-col gap-5">
                {islemGerekli(islem).hesap &&
                  (hesaplar.length === 0 ? (
                    <Alert tonu="hata">Önce kasa veya banka hesabı tanımlayın.</Alert>
                  ) : (
                    <Field etiket={islem === 'tahsil' ? 'Giriş hesabı' : 'Çıkış hesabı'} zorunlu>
                      <Select id="islem-hesap" value={hesapId} onChange={(e) => setHesapId(e.target.value)} disabled={isBusy}>
                        {hesaplar.map((h) => (
                          <option key={h.id} value={h.id}>
                            {h.ad} ({h.tip === 'kasa' ? 'Kasa' : 'Banka'}, {h.para_birimi})
                          </option>
                        ))}
                      </Select>
                    </Field>
                  ))}

                {islemGerekli(islem).cari && (
                  <CariSecici
                    id="islem-cari"
                    label="Ciro edilecek cari"
                    value={cariId}
                    onChange={(id, c) => {
                      setCariId(id);
                      if (c) setCariAdlari((p) => ({ ...p, [c.id]: c.unvan }));
                    }}
                    required
                    disabled={isBusy}
                  />
                )}
              </div>
            </Modal>
          )}
        </>
      )}
    </div>
  );
}

export default function CekDetayPage() {
  return (
    <Suspense fallback={<Skeleton varyant="satir" adet={4} etiket="Yükleniyor" />}>
      <CekDetayIcerik />
    </Suspense>
  );
}
