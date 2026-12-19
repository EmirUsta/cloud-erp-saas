'use client';

import { useState, type FormEvent } from 'react';
import { Alert, Button, Field, Input, MoneyInput, Modal, Select } from '@/components/ui';
import { apiCall, getErrorMessage } from '@/lib/api';
import { barkodHatasi, TIP_SECENEKLERI, type UrunTip } from '@/lib/stok';

interface UrunFormuProps {
  acik: boolean;
  kapat: () => void;
  onKaydedildi: () => void;
}

interface FormDurumu {
  tip: UrunTip;
  kod: string;
  ad: string;
  birim: string;
  kdv_orani: string;
  alis_fiyati: string;
  satis_fiyati: string;
  barkod: string;
}

const BOS_FORM: FormDurumu = {
  tip: 'stoklu',
  kod: '',
  ad: '',
  birim: '',
  kdv_orani: '20',
  alis_fiyati: '',
  satis_fiyati: '',
  barkod: '',
};

const FORM_ID = 'yeni-urun-formu';

export function UrunFormu({ acik, kapat, onKaydedildi }: UrunFormuProps) {
  const [form, setForm] = useState<FormDurumu>(BOS_FORM);
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [formHatasi, setFormHatasi] = useState('');

  const stoklu = form.tip === 'stoklu';
  const barkodHata = stoklu && form.barkod ? barkodHatasi(form.barkod) : undefined;

  function guncelle<K extends keyof FormDurumu>(alan: K, deger: FormDurumu[K]) {
    setForm((onceki) => ({ ...onceki, [alan]: deger }));
  }

  async function kaydet(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    if (!form.kod || !form.ad || !form.birim || !form.alis_fiyati || !form.satis_fiyati) {
      setFormHatasi('Tüm alanlar gereklidir');
      return;
    }
    if (barkodHata) return;

    try {
      setKaydediliyor(true);
      setFormHatasi('');

      const yanit = await apiCall('/api/stok', {
        method: 'POST',
        body: JSON.stringify({
          kod: form.kod,
          ad: form.ad,
          birim: form.birim,
          kdv_orani: parseInt(form.kdv_orani, 10),
          alis_fiyati: parseFloat(form.alis_fiyati),
          satis_fiyati: parseFloat(form.satis_fiyati),
          aktif: true,
          tip: form.tip,
          barkod: stoklu && form.barkod.trim() ? form.barkod.trim() : null,
        }),
      });

      if (!yanit.ok) {
        throw new Error(await getErrorMessage(yanit, `Ürün eklenemedi: ${yanit.status}`));
      }

      onKaydedildi();
      kapat();
    } catch (err) {
      setFormHatasi(err instanceof Error ? err.message : 'Ürün eklenemedi');
    } finally {
      setKaydediliyor(false);
    }
  }

  return (
    <Modal
      acik={acik}
      kapat={kapat}
      baslik="Yeni ürün"
      aciklama="Ürün tipini seçin, ardından bilgileri girin."
      altEylemler={
        <>
          <Button variant="ikincil" onClick={kapat} disabled={kaydediliyor}>
            Vazgeç
          </Button>
          <Button type="submit" form={FORM_ID} yukleniyor={kaydediliyor}>
            Ekle
          </Button>
        </>
      }
    >
      {acik && (
        <form id={FORM_ID} onSubmit={kaydet} className="flex flex-col gap-5">
          {formHatasi && <Alert tonu="hata">{formHatasi}</Alert>}

          <fieldset className="flex min-w-0 flex-col gap-3">
            <legend className="mb-2 text-base font-medium text-ink-800">Ürün tipi</legend>
            <div className="grid gap-3 sm:grid-cols-2">
              {TIP_SECENEKLERI.map((secenek) => (
                <label
                  key={secenek.deger}
                  className="flex min-h-24 cursor-pointer flex-col gap-1 rounded-lg border-2 border-kenar bg-yuzey p-4 transition-colors has-checked:border-brand-600 has-checked:bg-brand-50 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-brand-600 has-disabled:cursor-not-allowed"
                >
                  <span className="flex items-center gap-3">
                    <input
                      type="radio"
                      name="tip"
                      value={secenek.deger}
                      checked={form.tip === secenek.deger}
                      onChange={() => guncelle('tip', secenek.deger)}
                      className="size-5 shrink-0 accent-brand-600"
                    />
                    <span className="text-lg font-semibold text-ink-900">{secenek.ad}</span>
                  </span>
                  <span className="ps-8 text-base text-ink-600">{secenek.aciklama}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="grid gap-5 sm:grid-cols-2">
            <Field etiket="Ürün kodu" zorunlu>
              <Input
                id="kod"
                value={form.kod}
                onChange={(e) => guncelle('kod', e.target.value)}
                required
                autoComplete="off"
                placeholder="U001"
              />
            </Field>

            <Field etiket="Birim" zorunlu>
              <Input
                id="birim"
                value={form.birim}
                onChange={(e) => guncelle('birim', e.target.value)}
                required
                autoComplete="off"
                placeholder={stoklu ? 'adet, kg, m' : 'saat, sefer'}
              />
            </Field>

            <Field etiket="Ürün adı" zorunlu className="sm:col-span-2">
              <Input
                id="ad"
                value={form.ad}
                onChange={(e) => guncelle('ad', e.target.value)}
                required
                autoComplete="off"
                placeholder={stoklu ? 'Ürün adı' : 'Örn. Servis işçiliği'}
              />
            </Field>

            <Field etiket="KDV oranı">
              <Select id="kdv_orani" value={form.kdv_orani} onChange={(e) => guncelle('kdv_orani', e.target.value)}>
                <option value="20">%20</option>
                <option value="10">%10</option>
                <option value="1">%1</option>
                <option value="0">%0</option>
              </Select>
            </Field>

            <Field etiket="Alış fiyatı" zorunlu>
              <MoneyInput
                id="alis_fiyati"
                value={form.alis_fiyati}
                onChange={(deger) => guncelle('alis_fiyati', deger)}
                required
                placeholder="0,00"
              />
            </Field>

            <Field etiket="Satış fiyatı" zorunlu>
              <MoneyInput
                id="satis_fiyati"
                value={form.satis_fiyati}
                onChange={(deger) => guncelle('satis_fiyati', deger)}
                required
                placeholder="0,00"
              />
            </Field>

            {stoklu && (
              <Field
                etiket="Barkod"
                ipucu="İsteğe bağlı. 8, 12, 13 veya 14 rakam."
                hata={barkodHata}
                className="sm:col-span-2"
              >
                <Input
                  id="barkod"
                  inputMode="numeric"
                  autoComplete="off"
                  maxLength={14}
                  value={form.barkod}
                  onChange={(e) => guncelle('barkod', e.target.value.replace(/\s/g, ''))}
                  placeholder="8690000000007"
                />
              </Field>
            )}
          </div>
        </form>
      )}
    </Modal>
  );
}
