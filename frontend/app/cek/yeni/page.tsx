'use client';

import { Suspense, useEffect, useState, type FormEvent } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { ArrowLeft } from 'lucide-react';
import { apiCall, hasSession, getErrorMessage } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { CariSecici } from '@/components/CariSecici';
import { useVarsayilanTarih } from '@/lib/tarih';
import {
  type CekTur,
  TURLER,
  TUR_ETIKET,
  bugunIso,
  isCek,
  tutarGecerli,
  tutarNormalize,
} from '@/lib/cek';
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
} from '@/components/ui';

function isCekTur(s: string | null): s is CekTur {
  return TURLER.includes(s as CekTur);
}

interface CekFormu {
  no: string;
  banka_adi: string;
  sube: string;
  hesap_no: string;
  kesideci: string;
  duzenleyen: string;
  vade: string;
  tutar: string;
  cari_id: string;
}

const BOS_FORM: CekFormu = {
  no: '',
  banka_adi: '',
  sube: '',
  hesap_no: '',
  kesideci: '',
  duzenleyen: '',
  vade: '',
  tutar: '',
  cari_id: '',
};

function YeniCekForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const turParam = searchParams.get('tur');

  const [tur, setTur] = useState<CekTur>(() => (isCekTur(turParam) ? turParam : 'alinan_cek'));
  const [turKaynak, setTurKaynak] = useState(turParam);
  if (turKaynak !== turParam) {
    setTurKaynak(turParam);
    setTur(isCekTur(turParam) ? turParam : 'alinan_cek');
  }
  const [form, setForm] = useState<CekFormu>(BOS_FORM);
  const [tarih, setTarih] = useVarsayilanTarih(bugunIso);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState('');
  const tenantView = useTenantView();

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
  }, [router]);

  function alanGuncelle(alan: keyof CekFormu, deger: string) {
    setForm((f) => ({ ...f, [alan]: deger }));
  }

  async function kaydet(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');

    if (!form.no.trim()) {
      setError('Çek/senet numarası zorunludur');
      return;
    }
    if (!form.vade) {
      setError('Vade tarihi zorunludur');
      return;
    }
    if (!tutarGecerli(form.tutar)) {
      setError('Tutar pozitif bir sayı olmalıdır (en fazla 4 ondalık)');
      return;
    }
    if (!form.cari_id) {
      setError('Cari seçimi zorunludur');
      return;
    }

    const bosToNull = (s: string) => (s.trim() ? s.trim() : null);
    const cek = isCek(tur);
    const body = {
      tur,
      no: form.no.trim(),
      banka_adi: cek ? bosToNull(form.banka_adi) : null,
      sube: cek ? bosToNull(form.sube) : null,
      hesap_no: cek ? bosToNull(form.hesap_no) : null,
      kesideci: cek ? bosToNull(form.kesideci) : null,
      duzenleyen: cek ? null : bosToNull(form.duzenleyen),
      vade: form.vade,
      tutar: tutarNormalize(form.tutar),
      para_birimi: 'TRY',
      cari_id: form.cari_id,
      tarih: tarih || null,
    };

    setIsSaving(true);
    try {
      const response = await apiCall('/api/cek', {
        method: 'POST',
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'Kayıt oluşturulamadı'));
      }
      const yeni = (await response.json()) as { id: string };
      router.push(`/cek/${yeni.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kayıt oluşturulamadı');
      setIsSaving(false);
    }
  }

  const cek = isCek(tur);
  const kapali = tenantView || isSaving;

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik={`Yeni ${TUR_ETIKET[tur]}`}
        aciklama="Çek veya senet bilgilerini girin ve vade tarihiyle kaydedin."
        geri={
          <Button variant="hayalet" boyut="sm" ikon={ArrowLeft} onClick={() => router.push('/cek')}>
            Çek / Senet listesine dön
          </Button>
        }
      />

      {tenantView && <Alert tonu="uyari">Salt okunur görünüm</Alert>}
      {error && <Alert tonu="hata">{error}</Alert>}

      <form onSubmit={kaydet} className="flex flex-col gap-6">
        <Card>
          <fieldset disabled={kapali} className="grid grid-cols-1 gap-5 md:grid-cols-2">
            <Field etiket="Tür">
              <Select id="c-tur" value={tur} onChange={(e) => setTur(e.target.value as CekTur)}>
                {TURLER.map((t) => (
                  <option key={t} value={t}>
                    {TUR_ETIKET[t]}
                  </option>
                ))}
              </Select>
            </Field>

            <Field etiket="No" zorunlu>
              <Input
                id="c-no"
                type="text"
                required
                maxLength={64}
                value={form.no}
                onChange={(e) => alanGuncelle('no', e.target.value)}
              />
            </Field>

            {cek ? (
              <>
                <Field etiket="Banka adı">
                  <Input
                    id="c-banka"
                    type="text"
                    maxLength={255}
                    value={form.banka_adi}
                    onChange={(e) => alanGuncelle('banka_adi', e.target.value)}
                  />
                </Field>
                <Field etiket="Şube">
                  <Input
                    id="c-sube"
                    type="text"
                    maxLength={255}
                    value={form.sube}
                    onChange={(e) => alanGuncelle('sube', e.target.value)}
                  />
                </Field>
                <Field etiket="Hesap no">
                  <Input
                    id="c-hesap"
                    type="text"
                    maxLength={64}
                    value={form.hesap_no}
                    onChange={(e) => alanGuncelle('hesap_no', e.target.value)}
                  />
                </Field>
                <Field etiket="Keşideci">
                  <Input
                    id="c-kesideci"
                    type="text"
                    maxLength={255}
                    value={form.kesideci}
                    onChange={(e) => alanGuncelle('kesideci', e.target.value)}
                  />
                </Field>
              </>
            ) : (
              <Field etiket="Düzenleyen" className="md:col-span-2">
                <Input
                  id="c-duzenleyen"
                  type="text"
                  maxLength={255}
                  value={form.duzenleyen}
                  onChange={(e) => alanGuncelle('duzenleyen', e.target.value)}
                />
              </Field>
            )}

            <Field etiket="Vade" zorunlu>
              <Input
                id="c-vade"
                type="date"
                required
                value={form.vade}
                onChange={(e) => alanGuncelle('vade', e.target.value)}
              />
            </Field>

            <Field etiket="Tutar (TL)" zorunlu ipucu="Örnek: 1.500,00">
              <MoneyInput
                id="c-tutar"
                required
                placeholder="0,00"
                value={form.tutar}
                onChange={(deger) => alanGuncelle('tutar', deger)}
              />
            </Field>

            <CariSecici
              id="c-cari"
              label="Cari"
              value={form.cari_id}
              onChange={(id) => alanGuncelle('cari_id', id)}
              required
            />

            <Field etiket="Kayıt tarihi">
              <Input id="c-tarih" type="date" value={tarih} onChange={(e) => setTarih(e.target.value)} />
            </Field>
          </fieldset>
        </Card>

        <div className="sticky bottom-[calc(4.5rem+env(safe-area-inset-bottom))] z-10 -mx-5 -mb-5 grid grid-cols-2 gap-3 border-t border-kenar bg-yuzey px-5 py-4 sm:-mx-6 sm:-mb-6 sm:px-6 lg:static lg:m-0 lg:flex lg:justify-end lg:border-0 lg:bg-transparent lg:p-0">
          <Button variant="ikincil" onClick={() => router.push('/cek')} disabled={isSaving}>
            Vazgeç
          </Button>
          <Button type="submit" yukleniyor={isSaving} disabled={kapali}>
            {isSaving ? 'Kaydediliyor...' : 'Kaydet'}
          </Button>
        </div>
      </form>
    </div>
  );
}

export default function YeniCekPage() {
  return (
    <Suspense fallback={<Skeleton varyant="satir" adet={3} etiket="Yükleniyor" />}>
      <YeniCekForm />
    </Suspense>
  );
}
