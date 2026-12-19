'use client';

import { Suspense, useEffect, useState, FormEvent } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import {
  Alert,
  Button,
  Card,
  Field,
  Input,
  MoneyInput,
  PageHeader,
  Select,
  Skeleton,
  Textarea,
} from '@/components/ui';
import { apiCall, apiJson, hasSession, isTenantView } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { CariSecici } from '@/components/CariSecici';
import { CariLite } from '@/lib/fatura';
import { Depo, depoEtiket } from '@/lib/stok';
import { tcknGecerli } from '@/lib/kimlikNo';
import { useVarsayilanTarih } from '@/lib/tarih';
import {
  Irsaliye,
  IrsaliyeGirdi,
  IrsaliyeSatirGirdi,
  IrsaliyeTip,
  bugunIstanbul,
  birimFiyatGecerli,
  irsaliyeHataMesaji,
  miktarGecerli,
  ondalikNormalize,
} from '@/lib/irsaliye';

interface CariAdresli extends CariLite {
  adres?: string | null;
  il?: string | null;
  ilce?: string | null;
  posta_kodu?: string | null;
}

interface Urun {
  id: string;
  kod: string;
  ad: string;
  birim: string;
  aktif: boolean;
}

interface Satir {
  key: number;
  urun_id: string;
  birim: string;
  miktar: string;
  birim_fiyat: string;
}

let sayac = 0;

function bosSatir(): Satir {
  sayac += 1;
  return { key: sayac, urun_id: '', birim: 'adet', miktar: '1', birim_fiyat: '' };
}

function cariTeslimat(cari: CariAdresli | undefined) {
  return {
    adres: cari?.adres ?? '',
    il: cari?.il ?? '',
    ilce: cari?.ilce ?? '',
    postaKodu: cari?.posta_kodu ?? '',
  };
}

function bosaNull(deger: string): string | null {
  const t = deger.trim();
  return t === '' ? null : t;
}

function YeniIrsaliye() {
  const router = useRouter();
  const params = useSearchParams();
  const tip: IrsaliyeTip = params.get('tip') === 'alis' ? 'alis' : 'satis';
  const [urunler, setUrunler] = useState<Urun[]>([]);
  const [depolar, setDepolar] = useState<Depo[]>([]);
  const [cariId, setCariId] = useState('');
  const [tarih, setTarih] = useVarsayilanTarih(bugunIstanbul);
  const [sevkTarihi, setSevkTarihi] = useState('');
  const [depoId, setDepoId] = useState('');
  const [belgeNo, setBelgeNo] = useState('');
  const [teslimAlan, setTeslimAlan] = useState('');
  const [aracPlaka, setAracPlaka] = useState('');
  const [soforAdi, setSoforAdi] = useState('');
  const [soforTckn, setSoforTckn] = useState('');
  const [teslimatAdres, setTeslimatAdres] = useState('');
  const [teslimatIl, setTeslimatIl] = useState('');
  const [teslimatIlce, setTeslimatIlce] = useState('');
  const [teslimatPostaKodu, setTeslimatPostaKodu] = useState('');
  const [aciklama, setAciklama] = useState('');
  const [satirlar, setSatirlar] = useState<Satir[]>(() => [bosSatir()]);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState('');
  const tenantView = useTenantView();

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    if (isTenantView()) {
      router.push('/irsaliye');
      return;
    }
    Promise.all([
      apiJson<Urun[]>('/api/stok'),
      apiJson<Depo[]>('/api/stok/depolar?aktif=true'),
    ])
      .then(([u, d]) => {
        setUrunler(u.filter((x) => x.aktif));
        setDepolar(d);
        setDepoId(d.find((x) => x.varsayilan)?.id ?? d[0]?.id ?? '');
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Veriler yüklenemedi'))
      .finally(() => setIsLoading(false));
  }, [router]);

  function cariSec(id: string, cari?: CariAdresli) {
    setCariId(id);
    const t = cariTeslimat(cari);
    setTeslimatAdres(t.adres);
    setTeslimatIl(t.il);
    setTeslimatIlce(t.ilce);
    setTeslimatPostaKodu(t.postaKodu);
  }

  function guncelle(key: number, patch: Partial<Satir>) {
    setSatirlar((prev) => prev.map((s) => (s.key === key ? { ...s, ...patch } : s)));
  }

  function urunSec(key: number, urunId: string) {
    const u = urunler.find((x) => x.id === urunId);
    if (!u) {
      guncelle(key, { urun_id: '' });
      return;
    }
    guncelle(key, { urun_id: u.id, birim: u.birim });
  }

  function satirEkle() {
    setSatirlar((prev) => [...prev, bosSatir()]);
  }

  function satirSil(key: number) {
    setSatirlar((prev) => (prev.length > 1 ? prev.filter((s) => s.key !== key) : prev));
  }

  function dogrula(): string {
    if (!cariId) return 'Cari seçiniz';
    if (!tarih) return 'Tarih seçiniz';
    if (tip === 'alis' && belgeNo.trim() === '') return 'Alış irsaliyesinde belge no zorunludur';
    if (soforAdi.trim() !== '' && soforTckn.trim() === '') return 'Şoför verildiğinde şoför TCKN zorunludur';
    if (soforTckn.trim() !== '' && soforAdi.trim() === '') return 'Şoför TCKN için şoför adı ve soyadı giriniz';
    if (soforTckn.trim() !== '' && !tcknGecerli(soforTckn.trim())) return 'Şoför TCKN geçersiz';
    if (teslimatPostaKodu.trim() !== '' && !/^\d{5}$/.test(teslimatPostaKodu.trim())) {
      return 'Teslimat posta kodu 5 haneli olmalıdır';
    }
    for (const s of satirlar) {
      if (!s.urun_id) return 'Her satır için ürün seçiniz';
      if (!miktarGecerli(s.miktar)) return "Miktar 0'dan büyük, en fazla 4 ondalık basamaklı olmalı";
      if (!birimFiyatGecerli(s.birim_fiyat)) return 'Birim fiyat geçersiz: 0 veya daha büyük, en fazla 4 ondalık basamaklı olmalı';
    }
    return '';
  }

  async function kaydet(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const hata = dogrula();
    if (hata) {
      setError(hata);
      return;
    }
    setIsSaving(true);
    setError('');
    try {
      const satirGirdileri: IrsaliyeSatirGirdi[] = satirlar.map((s) => ({
        urun_id: s.urun_id,
        miktar: ondalikNormalize(s.miktar),
        birim: s.birim.trim() || 'adet',
        birim_fiyat: bosaNull(s.birim_fiyat) === null ? null : ondalikNormalize(s.birim_fiyat),
      }));
      const body: IrsaliyeGirdi = {
        tip,
        cari_id: cariId,
        no: tip === 'alis' ? belgeNo.trim() : null,
        tarih: tarih || null,
        sevk_tarihi: sevkTarihi || null,
        depo_id: depoId || null,
        teslim_alan: bosaNull(teslimAlan),
        arac_plaka: bosaNull(aracPlaka),
        sofor_adi: bosaNull(soforAdi),
        sofor_tckn: bosaNull(soforTckn),
        teslimat_adres: bosaNull(teslimatAdres),
        teslimat_il: bosaNull(teslimatIl),
        teslimat_ilce: bosaNull(teslimatIlce),
        teslimat_posta_kodu: bosaNull(teslimatPostaKodu),
        aciklama: bosaNull(aciklama),
        satirlar: satirGirdileri,
      };
      const response = await apiCall('/api/irsaliye', { method: 'POST', body: JSON.stringify(body) });
      if (!response.ok) {
        throw new Error(await irsaliyeHataMesaji(response, 'İrsaliye kaydedilemedi'));
      }
      const irsaliye = (await response.json()) as Irsaliye;
      router.push(`/irsaliye/${irsaliye.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'İrsaliye kaydedilemedi');
      setIsSaving(false);
    }
  }

  const baslik = tip === 'satis' ? 'Yeni Satış İrsaliyesi' : 'Yeni Alış İrsaliyesi';

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik={baslik}
        aciklama="Taslak olarak kaydedin; onaylandığında stok hareketleri oluşur."
        geri={
          <Link href="/irsaliye" className="inline-flex min-h-11 items-center font-semibold text-brand-700 hover:underline">
            İrsaliyelere dön
          </Link>
        }
      />

      {error && <Alert tonu="hata">{error}</Alert>}

      {isLoading ? (
        <Skeleton varyant="kart" adet={2} etiket="İrsaliye formu yükleniyor" />
      ) : (
        <form onSubmit={kaydet} className="flex flex-col gap-6">
          <Card baslik="Genel bilgiler">
            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              <div className="sm:col-span-2">
                <CariSecici
                  id="cari"
                  label="Cari"
                  value={cariId}
                  onChange={(id, cari) => cariSec(id, cari)}
                  required
                />
              </div>
              <Field etiket="Depo">
                <Select value={depoId} onChange={(e) => setDepoId(e.target.value)}>
                  {depolar.length === 0 && <option value="">Aktif depo yok</option>}
                  {depolar.map((d) => (
                    <option key={d.id} value={d.id}>
                      {depoEtiket(d)}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field
                etiket="Belge No"
                zorunlu={tip === 'alis'}
                ipucu={tip === 'satis' ? 'Onayda otomatik atanır.' : 'Tedarikçi belge no.'}
              >
                <Input
                  type="text"
                  value={belgeNo}
                  onChange={(e) => setBelgeNo(e.target.value)}
                  disabled={tip === 'satis'}
                  required={tip === 'alis'}
                  maxLength={32}
                  placeholder={tip === 'satis' ? 'Onayda otomatik atanır' : 'Tedarikçi belge no'}
                />
              </Field>
              <Field etiket="Tarih" zorunlu>
                <Input type="date" value={tarih} onChange={(e) => setTarih(e.target.value)} required />
              </Field>
              <Field etiket="Sevk Tarihi">
                <Input type="date" value={sevkTarihi} onChange={(e) => setSevkTarihi(e.target.value)} />
              </Field>
              <Field etiket="Teslim Alan">
                <Input type="text" value={teslimAlan} onChange={(e) => setTeslimAlan(e.target.value)} maxLength={255} />
              </Field>
              <Field etiket="Araç Plakası">
                <Input type="text" value={aracPlaka} onChange={(e) => setAracPlaka(e.target.value)} maxLength={16} />
              </Field>
              <Field etiket="Şoför Adı">
                <Input type="text" value={soforAdi} onChange={(e) => setSoforAdi(e.target.value)} maxLength={255} />
              </Field>
              <Field etiket="Şoför TCKN" ipucu="11 haneli">
                <Input
                  type="text"
                  inputMode="numeric"
                  autoComplete="off"
                  value={soforTckn}
                  onChange={(e) => setSoforTckn(e.target.value.replace(/\D/g, ''))}
                  maxLength={11}
                  placeholder="11 haneli"
                />
              </Field>
              <Field etiket="Açıklama" className="sm:col-span-2 lg:col-span-4">
                <Textarea rows={2} value={aciklama} onChange={(e) => setAciklama(e.target.value)} />
              </Field>
            </div>
          </Card>

          <Card baslik="Teslimat adresi" aciklama="Cari adresinden doldurulur, gerekirse değiştirebilirsiniz.">
            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              <Field etiket="Adres" className="sm:col-span-2">
                <Input type="text" value={teslimatAdres} onChange={(e) => setTeslimatAdres(e.target.value)} maxLength={1000} />
              </Field>
              <Field etiket="İl">
                <Input type="text" value={teslimatIl} onChange={(e) => setTeslimatIl(e.target.value)} maxLength={64} />
              </Field>
              <Field etiket="İlçe">
                <Input type="text" value={teslimatIlce} onChange={(e) => setTeslimatIlce(e.target.value)} maxLength={64} />
              </Field>
              <Field etiket="Posta Kodu">
                <Input
                  type="text"
                  inputMode="numeric"
                  maxLength={5}
                  value={teslimatPostaKodu}
                  onChange={(e) => setTeslimatPostaKodu(e.target.value.replace(/\D/g, ''))}
                />
              </Field>
            </div>
          </Card>

          <Card
            baslik="Satırlar"
            eylem={
              <Button variant="ikincil" boyut="sm" onClick={satirEkle}>
                Satır Ekle
              </Button>
            }
          >
            <div className="flex flex-col gap-5">
              {satirlar.map((s, index) => (
                <section
                  key={s.key}
                  aria-label={`${index + 1}. satır`}
                  className="grid gap-4 rounded-lg border border-kenar p-4 sm:grid-cols-2 lg:grid-cols-4"
                >
                  <div className="sm:col-span-2">
                    <Field etiket="Ürün" zorunlu>
                      <Select value={s.urun_id} onChange={(e) => urunSec(s.key, e.target.value)}>
                        <option value="">Ürün Seçiniz</option>
                        {urunler.map((u) => (
                          <option key={u.id} value={u.id}>
                            {u.kod} - {u.ad}
                          </option>
                        ))}
                      </Select>
                    </Field>
                  </div>
                  <Field etiket="Miktar" zorunlu>
                    <Input
                      type="text"
                      inputMode="decimal"
                      value={s.miktar}
                      onChange={(e) => guncelle(s.key, { miktar: e.target.value })}
                    />
                  </Field>
                  <Field etiket="Birim">
                    <Input
                      type="text"
                      value={s.birim}
                      maxLength={16}
                      onChange={(e) => guncelle(s.key, { birim: e.target.value })}
                    />
                  </Field>
                  <div className="sm:col-span-2">
                    <Field etiket="Birim fiyat" ipucu="İsteğe bağlı">
                      <MoneyInput value={s.birim_fiyat} onChange={(deger) => guncelle(s.key, { birim_fiyat: deger })} />
                    </Field>
                  </div>
                  <div className="flex justify-end sm:col-span-2 lg:col-span-4">
                    <Button
                      variant="hayalet"
                      boyut="sm"
                      onClick={() => satirSil(s.key)}
                      disabled={satirlar.length === 1}
                    >
                      Satırı sil
                    </Button>
                  </div>
                </section>
              ))}
            </div>
          </Card>

          <div className="sticky bottom-0 -mx-4 flex flex-col-reverse gap-3 border-t border-kenar bg-yuzey px-4 py-4 sm:static sm:mx-0 sm:flex-row sm:justify-end sm:border-0 sm:bg-transparent sm:p-0">
            <Button variant="ikincil" onClick={() => router.push('/irsaliye')} className="w-full sm:w-auto">
              Vazgeç
            </Button>
            <Button type="submit" disabled={isSaving || tenantView} yukleniyor={isSaving} className="w-full sm:w-auto">
              {isSaving ? 'Kaydediliyor...' : 'Taslak Kaydet'}
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}

export default function YeniIrsaliyePage() {
  return (
    <Suspense fallback={<Skeleton varyant="kart" adet={2} etiket="İrsaliye formu yükleniyor" />}>
      <YeniIrsaliye />
    </Suspense>
  );
}
