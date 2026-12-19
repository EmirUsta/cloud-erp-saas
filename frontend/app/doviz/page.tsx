'use client';

import { FormEvent, Suspense, useEffect, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { apiCall, getErrorMessage, hasSession, isTenantView, YETKI_YOK_MESAJI } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { useBugun } from '@/lib/tarih';
import { useAnahtarliVeri } from '@/lib/useVeri';
import {
  Alert,
  Button,
  Card,
  EmptyState,
  Field,
  Input,
  OnayPaneli,
  PageHeader,
  ResponsiveTable,
  Select,
  Skeleton,
  Tabs,
  type TabloKolonu,
} from '@/components/ui';
import { RaporHucre, RaporTablo } from '@/app/muhasebe/rapor/RaporKabugu';
import {
  DIGER,
  FirmaKuru,
  KurListesi,
  PARA_BIRIMLERI,
  TcmbGuncelleme,
  bugunIso,
  gecerliTarih,
  kurGirdiGecerli,
  kurGirdiNormalize,
  paraBirimiGoster,
  sayiGoster,
  tarihGoster,
} from '@/lib/doviz';

type Sekme = 'tcmb' | 'firma';

async function hataMesaji(res: Response, varsayilan: string): Promise<string> {
  if (res.status === 403 && !isTenantView()) {
    return YETKI_YOK_MESAJI;
  }
  return getErrorMessage(res, varsayilan);
}

function HataKutusu({ mesaj }: { mesaj: string }) {
  return <Alert tonu="hata">{mesaj}</Alert>;
}

function BilgiKutusu({ mesaj }: { mesaj: string }) {
  return <Alert tonu="basari">{mesaj}</Alert>;
}

function SaltOkunurUyari() {
  return <Alert tonu="uyari">Salt okunur görünüm</Alert>;
}

function kurlarGetir(anahtar: string): Promise<KurListesi | null> {
  const tarih = anahtar.split('|')[0];
  if (!tarih) return Promise.resolve(null);
  return apiCall(`/api/doviz/kurlar?tarih=${encodeURIComponent(tarih)}`).then(async (res) => {
    if (!res.ok) {
      throw new Error(await hataMesaji(res, 'TCMB kurları alınamadı'));
    }
    return (await res.json()) as KurListesi;
  });
}

function TcmbSekmesi({
  tarih,
  tenantView,
  onTarih,
}: {
  tarih: string;
  tenantView: boolean;
  onTarih: (yeni: string) => void;
}) {
  const [islemHata, setHata] = useState('');
  const [bilgi, setBilgi] = useState('');
  const [guncelleniyor, setGuncelleniyor] = useState(false);
  const [yenileSayac, setYenileSayac] = useState(0);

  const kurSonuc = useAnahtarliVeri<KurListesi | null>(`${tarih}|${yenileSayac}`, kurlarGetir, 'TCMB kurları alınamadı');
  const liste = kurSonuc.veri;
  const yukleniyor = kurSonuc.yukleniyor;
  const hata = islemHata || kurSonuc.hata;

  async function tcmbdenYenidenCek() {
    setGuncelleniyor(true);
    setHata('');
    setBilgi('');
    try {
      const res = await apiCall(`/api/doviz/tcmb/guncelle?tarih=${encodeURIComponent(tarih)}`, {
        method: 'POST',
      });
      if (res.status === 404) {
        throw new Error('Seçilen gün için TCMB bülteni yok');
      }
      if (res.status === 502) {
        throw new Error('TCMB erişilemiyor, daha sonra tekrar deneyin');
      }
      if (!res.ok) {
        throw new Error(await hataMesaji(res, 'TCMB kurları güncellenemedi'));
      }
      const sonuc = (await res.json()) as TcmbGuncelleme;
      setBilgi(
        `${tarihGoster(sonuc.bulten_tarihi)} tarihli bülten yeniden çekildi (${sonuc.kur_sayisi} kur).`
      );
      setYenileSayac((s) => s + 1);
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'TCMB kurları güncellenemedi');
    } finally {
      setGuncelleniyor(false);
    }
  }

  const gercekFarkli = liste !== null && liste.gercek_tarih !== liste.istenen_tarih;

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <div className="flex flex-col gap-4 sm:flex-row sm:flex-wrap sm:items-end">
          <Field etiket="Tarih" className="sm:w-56">
            <Input
              id="tcmb-tarih"
              type="date"
              value={tarih}
              onChange={(e) => {
                if (e.target.value) onTarih(e.target.value);
              }}
            />
          </Field>
          <Button
            variant="ikincil"
            boyut="sm"
            onClick={tcmbdenYenidenCek}
            disabled={tenantView || guncelleniyor || !tarih}
            yukleniyor={guncelleniyor}
          >
            {guncelleniyor ? 'Çekiliyor...' : "TCMB'den yeniden çek"}
          </Button>
        </div>
      </Card>

      {tenantView && <SaltOkunurUyari />}
      {hata && <HataKutusu mesaj={hata} />}
      {bilgi && <BilgiKutusu mesaj={bilgi} />}

      {gercekFarkli && liste && (
        <Alert tonu="uyari">
          Seçilen gün için bülten yok; {tarihGoster(liste.gercek_tarih)} tarihli son bülten gösteriliyor
        </Alert>
      )}

      {yukleniyor || !tarih ? (
        <Skeleton adet={4} etiket="Kurlar yükleniyor" />
      ) : liste && liste.kurlar.length > 0 ? (
        <RaporTablo
          etiket="TCMB döviz kurları"
          kolonlar={[
            { etiket: 'Para Birimi', sabit: true },
            { etiket: 'Birim', sag: true },
            { etiket: 'Döviz Alış', sag: true },
            { etiket: 'Döviz Satış', sag: true },
            { etiket: 'Efektif Alış', sag: true },
            { etiket: 'Efektif Satış', sag: true },
          ]}
        >
          {liste.kurlar.map((k) => (
            <tr key={k.id}>
              <RaporHucre sabit>
                <span className="font-semibold text-ink-900">{paraBirimiGoster(k.para_birimi, k.birim)}</span>
              </RaporHucre>
              <RaporHucre sag>{k.birim}</RaporHucre>
              <RaporHucre sag tutar>{sayiGoster(k.doviz_alis)}</RaporHucre>
              <RaporHucre sag tutar>{sayiGoster(k.doviz_satis)}</RaporHucre>
              <RaporHucre sag tutar>{sayiGoster(k.efektif_alis)}</RaporHucre>
              <RaporHucre sag tutar>{sayiGoster(k.efektif_satis)}</RaporHucre>
            </tr>
          ))}
        </RaporTablo>
      ) : (
        !hata && (
          <EmptyState
            baslik="Bu gün için kur kaydı yok"
            aciklama="Seçilen tarihin bültenini TCMB'den yeniden çekerek kurları getirebilirsiniz."
          />
        )
      )}
    </div>
  );
}

async function firmaKurlariGetir(): Promise<FirmaKuru[]> {
  const res = await apiCall('/api/doviz/firma-kurlari');
  if (!res.ok) {
    throw new Error(await hataMesaji(res, 'Firma kurları alınamadı'));
  }
  const veri = (await res.json()) as FirmaKuru[];
  return [...veri].sort((a, b) => b.tarih.localeCompare(a.tarih) || a.para_birimi.localeCompare(b.para_birimi));
}

function FirmaSekmesi({ tenantView, bugun }: { tenantView: boolean; bugun: string }) {
  const [islemHata, setHata] = useState('');
  const [bilgi, setBilgi] = useState('');
  const [yenileSayac, setYenileSayac] = useState(0);

  const [formTarihSecim, setFormTarih] = useState<string | null>(null);
  const formTarih = formTarihSecim ?? bugun;
  const [formPb, setFormPb] = useState<string>(PARA_BIRIMLERI[0]);
  const [formDiger, setFormDiger] = useState('');
  const [formKur, setFormKur] = useState('');
  const [formAciklama, setFormAciklama] = useState('');
  const [formHata, setFormHata] = useState('');
  const [kaydediliyor, setKaydediliyor] = useState(false);

  const [duzenleme, setDuzenleme] = useState<FirmaKuru | null>(null);
  const [dKur, setDKur] = useState('');
  const [dAciklama, setDAciklama] = useState('');
  const [dHata, setDHata] = useState('');
  const [dKaydediliyor, setDKaydediliyor] = useState(false);

  const [silinecekId, setSilinecekId] = useState<string | null>(null);

  const firmaSonuc = useAnahtarliVeri<FirmaKuru[] | null>(String(yenileSayac), firmaKurlariGetir, 'Firma kurları alınamadı');
  const kurlar = firmaSonuc.veri ?? [];
  const yukleniyor = firmaSonuc.yukleniyor;
  const hata = islemHata || firmaSonuc.hata;

  const formPbDegeri = (formPb === DIGER ? formDiger : formPb).trim().toUpperCase();

  function formDogrula(): string | null {
    if (!formTarih) return 'Tarih gereklidir';
    if (!/^[A-Z]{3}$/.test(formPbDegeri)) return 'Para birimi 3 harfli olmalıdır';
    if (!kurGirdiGecerli(formKur)) {
      return 'Kur sıfırdan büyük, en fazla 6 ondalıklı bir sayı olmalıdır';
    }
    if (formAciklama.length > 255) return 'Açıklama en fazla 255 karakter olabilir';
    return null;
  }

  async function firmaKuruEkle(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const dogrulamaHatasi = formDogrula();
    if (dogrulamaHatasi) {
      setFormHata(dogrulamaHatasi);
      return;
    }
    setKaydediliyor(true);
    setFormHata('');
    setBilgi('');
    try {
      const res = await apiCall('/api/doviz/firma-kurlari', {
        method: 'POST',
        body: JSON.stringify({
          tarih: formTarih,
          para_birimi: formPbDegeri,
          kur: kurGirdiNormalize(formKur),
          aciklama: formAciklama.trim() || null,
        }),
      });
      if (!res.ok) {
        throw new Error(await hataMesaji(res, 'Firma kuru eklenemedi'));
      }
      setFormKur('');
      setFormAciklama('');
      setBilgi('Firma kuru eklendi');
      setYenileSayac((s) => s + 1);
    } catch (err) {
      setFormHata(err instanceof Error ? err.message : 'Firma kuru eklenemedi');
    } finally {
      setKaydediliyor(false);
    }
  }

  function duzenlemeyiAc(kayit: FirmaKuru) {
    setDuzenleme(kayit);
    setDKur(kayit.kur.replace('.', ','));
    setDAciklama(kayit.aciklama ?? '');
    setDHata('');
    setBilgi('');
    setSilinecekId(null);
  }

  async function duzenlemeyiKaydet(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!duzenleme) return;
    if (!kurGirdiGecerli(dKur)) {
      setDHata('Kur sıfırdan büyük, en fazla 6 ondalıklı bir sayı olmalıdır');
      return;
    }
    if (dAciklama.length > 255) {
      setDHata('Açıklama en fazla 255 karakter olabilir');
      return;
    }
    setDKaydediliyor(true);
    setDHata('');
    try {
      const res = await apiCall(`/api/doviz/firma-kurlari/${duzenleme.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          kur: kurGirdiNormalize(dKur),
          aciklama: dAciklama.trim() || null,
        }),
      });
      if (!res.ok) {
        throw new Error(await hataMesaji(res, 'Firma kuru güncellenemedi'));
      }
      setDuzenleme(null);
      setBilgi('Firma kuru güncellendi');
      setYenileSayac((s) => s + 1);
    } catch (err) {
      setDHata(err instanceof Error ? err.message : 'Firma kuru güncellenemedi');
    } finally {
      setDKaydediliyor(false);
    }
  }

  async function firmaKuruSil(id: string) {
    setHata('');
    setBilgi('');
    try {
      const res = await apiCall(`/api/doviz/firma-kurlari/${id}`, { method: 'DELETE' });
      if (!res.ok) {
        throw new Error(await hataMesaji(res, 'Firma kuru silinemedi'));
      }
      setSilinecekId(null);
      if (duzenleme?.id === id) setDuzenleme(null);
      setBilgi('Firma kuru silindi');
      setYenileSayac((s) => s + 1);
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Firma kuru silinemedi');
      setSilinecekId(null);
    }
  }

  const kolonlar: TabloKolonu<FirmaKuru>[] = [
    { anahtar: 'tarih', baslik: 'Tarih', hucre: (k) => tarihGoster(k.tarih), mobilde: 'alt' },
    { anahtar: 'pb', baslik: 'Para Birimi', hucre: (k) => <span className="font-semibold">{k.para_birimi}</span>, mobilde: 'baslik' },
    { anahtar: 'kur', baslik: 'Kur', hizala: 'sag', hucre: (k) => <span className="tutar">{sayiGoster(k.kur)}</span> },
    { anahtar: 'aciklama', baslik: 'Açıklama', hucre: (k) => k.aciklama || '—' },
    {
      anahtar: 'islem',
      baslik: 'İşlemler',
      hizala: 'sag',
      hucre: (k) => (
        <span className="inline-flex flex-wrap justify-end gap-2">
          <Button variant="ikincil" boyut="sm" onClick={() => duzenlemeyiAc(k)} disabled={tenantView}>
            Düzenle
          </Button>
          <Button
            variant="ikincil"
            boyut="sm"
            onClick={() => {
              setBilgi('');
              setSilinecekId(k.id);
            }}
            disabled={tenantView}
          >
            Sil
          </Button>
        </span>
      ),
    },
  ];

  return (
    <div className="flex flex-col gap-6">
      {tenantView && <SaltOkunurUyari />}
      {hata && <HataKutusu mesaj={hata} />}
      {bilgi && <BilgiKutusu mesaj={bilgi} />}

      {silinecekId && (
        <OnayPaneli
          baslik="Firma kurunu sil"
          mesaj="Bu firma kurunu silmek istiyor musunuz?"
          onayMetni="Evet, sil"
          tehlikeli
          onOnay={() => {
            if (silinecekId) void firmaKuruSil(silinecekId);
          }}
          onVazgec={() => setSilinecekId(null)}
        />
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-1">
          {duzenleme ? (
            <Card baslik="Firma Kurunu Düzenle" aciklama={`${tarihGoster(duzenleme.tarih)} · ${duzenleme.para_birimi}`}>
              {dHata && <HataKutusu mesaj={dHata} />}
              <form onSubmit={duzenlemeyiKaydet}>
                <fieldset disabled={tenantView || dKaydediliyor} className="flex flex-col gap-4">
                  <Field etiket="Kur">
                    <Input
                      id="firma-d-kur"
                      type="text"
                      inputMode="decimal"
                      value={dKur}
                      onChange={(e) => setDKur(e.target.value)}
                      placeholder="0,000000"
                    />
                  </Field>
                  <Field etiket="Açıklama (İsteğe Bağlı)">
                    <Input
                      id="firma-d-aciklama"
                      type="text"
                      maxLength={255}
                      value={dAciklama}
                      onChange={(e) => setDAciklama(e.target.value)}
                    />
                  </Field>
                  <div className="flex flex-wrap gap-3">
                    <Button type="submit" yukleniyor={dKaydediliyor} className="flex-1">
                      {dKaydediliyor ? 'Kaydediliyor...' : 'Kaydet'}
                    </Button>
                    <Button variant="ikincil" onClick={() => setDuzenleme(null)}>
                      Vazgeç
                    </Button>
                  </div>
                </fieldset>
              </form>
            </Card>
          ) : (
            <Card baslik="Yeni Firma Kuru">
              {formHata && <HataKutusu mesaj={formHata} />}
              <form onSubmit={firmaKuruEkle}>
                <fieldset disabled={tenantView || kaydediliyor} className="flex flex-col gap-4">
                  <Field etiket="Tarih">
                    <Input id="firma-tarih" type="date" value={formTarih} onChange={(e) => setFormTarih(e.target.value)} />
                  </Field>
                  <Field etiket="Para Birimi">
                    <Select id="firma-pb" value={formPb} onChange={(e) => setFormPb(e.target.value)}>
                      {PARA_BIRIMLERI.map((pb) => (
                        <option key={pb} value={pb}>
                          {pb}
                        </option>
                      ))}
                      <option value={DIGER}>Diğer</option>
                    </Select>
                  </Field>
                  {formPb === DIGER && (
                    <Field etiket="Diğer para birimi kodu">
                      <Input
                        id="firma-pb-diger"
                        maxLength={3}
                        value={formDiger}
                        onChange={(e) => setFormDiger(e.target.value.toUpperCase())}
                        placeholder="Örn. SAR"
                      />
                    </Field>
                  )}
                  <Field etiket="Kur" ipucu="Örnek: 45,500000">
                    <Input
                      id="firma-kur"
                      type="text"
                      inputMode="decimal"
                      value={formKur}
                      onChange={(e) => setFormKur(e.target.value)}
                      placeholder="45,500000"
                    />
                  </Field>
                  <Field etiket="Açıklama (İsteğe Bağlı)">
                    <Input
                      id="firma-aciklama"
                      type="text"
                      maxLength={255}
                      value={formAciklama}
                      onChange={(e) => setFormAciklama(e.target.value)}
                    />
                  </Field>
                  <Button type="submit" tamGenislik yukleniyor={kaydediliyor}>
                    {kaydediliyor ? 'Ekleniyor...' : 'Firma Kuru Ekle'}
                  </Button>
                </fieldset>
              </form>
            </Card>
          )}
        </div>

        <div className="lg:col-span-2">
          {yukleniyor ? (
            <Skeleton adet={4} etiket="Firma kurları yükleniyor" />
          ) : (
            <ResponsiveTable
              etiket="Firma kurları"
              columns={kolonlar}
              satirlar={kurlar}
              satirAnahtari={(k) => k.id}
              bos={
                <EmptyState
                  baslik="Henüz firma kuru tanımlanmamış"
                  aciklama="Aynı gün için TCMB kurunun yerine geçecek bir kur eklemek için formu kullanın."
                />
              }
            />
          )}
        </div>
      </div>
    </div>
  );
}

function DovizIcerik() {
  const router = useRouter();
  const params = useSearchParams();
  const [sekme, setSekme] = useState<Sekme>('tcmb');
  const bugun = useBugun(bugunIso);
  const tenantView = useTenantView();

  const tarih = gecerliTarih(params.get('tarih')) ?? bugun;

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
  }, [router]);

  function tarihDegistir(yeni: string) {
    router.push(`/doviz?tarih=${encodeURIComponent(yeni)}`);
  }

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <PageHeader
        baslik="Döviz Kurları"
        aciklama="TCMB kurlarını görüntüleyin veya firma kuru tanımlayın. Firma kuru, aynı gün için TCMB kurunun yerine geçer ve faturalarda öncelikli kullanılır."
      />

      <Tabs
        etiket="Döviz sekmeleri"
        aktif={sekme}
        onDegistir={(anahtar) => setSekme(anahtar as Sekme)}
        sekmeler={[
          {
            anahtar: 'tcmb',
            etiket: 'TCMB Kurları',
            icerik: <TcmbSekmesi tarih={tarih} tenantView={tenantView} onTarih={tarihDegistir} />,
          },
          {
            anahtar: 'firma',
            etiket: 'Firma Kurları',
            icerik: <FirmaSekmesi tenantView={tenantView} bugun={bugun} />,
          },
        ]}
      />
    </div>
  );
}

export default function DovizPage() {
  return (
    <Suspense fallback={<Skeleton adet={3} etiket="Döviz kurları yükleniyor" />}>
      <DovizIcerik />
    </Suspense>
  );
}
