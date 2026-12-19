'use client';

import { useState, type FormEvent, type RefObject } from 'react';
import { Alert, Button, Field, Input, Select } from '@/components/ui';
import { kimlikNoHatasi } from '@/lib/kimlikNo';
import type { CariFormDegeri, CariTipi } from './cariOrtak';

interface CariFormuProps {
  baslangic: CariFormDegeri;
  formId: string;
  pasif: boolean;
  kaydediliyor: boolean;
  sunucuHatasi?: string;
  altButonGoster?: boolean;
  kaydetMetni: string;
  unvanRef?: RefObject<HTMLInputElement | null>;
  onKaydet: (degerler: CariFormDegeri) => void;
}

export function CariFormu({
  baslangic,
  formId,
  pasif,
  kaydediliyor,
  sunucuHatasi,
  altButonGoster = true,
  kaydetMetni,
  unvanRef,
  onKaydet,
}: CariFormuProps) {
  const [d, setD] = useState<CariFormDegeri>(baslangic);
  const [denendi, setDenendi] = useState(false);

  const vergi = d.vergi_no.trim();
  const tckn = vergi.length === 11;
  const kimlikHata =
    vergi.length === 10 || tckn ? kimlikNoHatasi(vergi, d.ad, d.soyad) : null;
  const unvanHata = denendi && d.unvan.trim() === '' ? 'Unvan gereklidir' : undefined;
  const postaHata =
    denendi && d.posta_kodu !== '' && !/^\d{5}$/.test(d.posta_kodu)
      ? 'Posta kodu 5 haneli olmalıdır'
      : undefined;

  function degistir<K extends keyof CariFormDegeri>(anahtar: K, deger: CariFormDegeri[K]) {
    setD((onceki) => ({ ...onceki, [anahtar]: deger }));
  }

  function gonder(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setDenendi(true);
    if (d.unvan.trim() === '') {
      unvanRef?.current?.focus();
      return;
    }
    if (d.posta_kodu !== '' && !/^\d{5}$/.test(d.posta_kodu)) return;
    if (kimlikHata) return;
    onKaydet(d);
  }

  return (
    <form id={formId} onSubmit={gonder} noValidate className="flex flex-col gap-6">
      <fieldset disabled={pasif} className="m-0 flex min-w-0 flex-col gap-6 border-0 p-0">
        <div role="group" aria-labelledby={`${formId}-kimlik`} className="flex flex-col gap-4">
          <h3 id={`${formId}-kimlik`} className="text-lg font-semibold text-ink-900">
            Kimlik
          </h3>
          <Field etiket="Tip">
            <Select value={d.tip} onChange={(e) => degistir('tip', e.target.value as CariTipi)}>
              <option value="musteri">Müşteri</option>
              <option value="tedarikci">Tedarikçi</option>
            </Select>
          </Field>
          <Field etiket="Unvan" zorunlu hata={unvanHata}>
            <Input
              ref={unvanRef}
              value={d.unvan}
              onChange={(e) => degistir('unvan', e.target.value)}
              placeholder="İşletme ya da kişi unvanı"
              autoComplete="off"
            />
          </Field>
          <Field
            etiket="Vergi No"
            ipucu="10 haneli VKN veya 11 haneli TCKN"
            hata={kimlikHata ?? undefined}
          >
            <Input
              value={d.vergi_no}
              onChange={(e) => degistir('vergi_no', e.target.value)}
              inputMode="numeric"
              placeholder="VKN ya da TCKN"
              autoComplete="off"
            />
          </Field>
          {tckn && (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field etiket="Ad" zorunlu>
                <Input
                  value={d.ad}
                  onChange={(e) => degistir('ad', e.target.value)}
                  maxLength={64}
                  placeholder="Ad"
                  autoComplete="off"
                />
              </Field>
              <Field etiket="Soyad" zorunlu>
                <Input
                  value={d.soyad}
                  onChange={(e) => degistir('soyad', e.target.value)}
                  maxLength={64}
                  placeholder="Soyad"
                  autoComplete="off"
                />
              </Field>
            </div>
          )}
        </div>

        <div role="group" aria-labelledby={`${formId}-iletisim`} className="flex flex-col gap-4">
          <h3 id={`${formId}-iletisim`} className="text-lg font-semibold text-ink-900">
            İletişim
          </h3>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field etiket="Telefon">
              <Input
                type="tel"
                value={d.telefon}
                onChange={(e) => degistir('telefon', e.target.value)}
                placeholder="+90 555 123 4567"
                autoComplete="tel"
              />
            </Field>
            <Field etiket="E-posta">
              <Input
                type="email"
                value={d.email}
                onChange={(e) => degistir('email', e.target.value)}
                placeholder="ornek@firma.com"
                autoComplete="email"
              />
            </Field>
          </div>
        </div>

        <div role="group" aria-labelledby={`${formId}-adres`} className="flex flex-col gap-4">
          <h3 id={`${formId}-adres`} className="text-lg font-semibold text-ink-900">
            Adres
          </h3>
          <Field etiket="Adres">
            <Input
              value={d.adres}
              onChange={(e) => degistir('adres', e.target.value)}
              placeholder="Cadde, sokak, bina no"
              autoComplete="street-address"
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field etiket="İl">
              <Input
                value={d.il}
                onChange={(e) => degistir('il', e.target.value)}
                placeholder="İl adı"
                autoComplete="address-level1"
              />
            </Field>
            <Field etiket="İlçe">
              <Input
                value={d.ilce}
                onChange={(e) => degistir('ilce', e.target.value)}
                placeholder="İlçe adı"
                autoComplete="address-level2"
              />
            </Field>
            <Field etiket="Posta Kodu" hata={postaHata}>
              <Input
                value={d.posta_kodu}
                onChange={(e) => degistir('posta_kodu', e.target.value.replace(/\D/g, ''))}
                inputMode="numeric"
                maxLength={5}
                placeholder="5 haneli"
                autoComplete="postal-code"
              />
            </Field>
            <Field etiket="Vergi Dairesi">
              <Input
                value={d.vergi_dairesi}
                onChange={(e) => degistir('vergi_dairesi', e.target.value)}
                placeholder="Vergi dairesi"
                autoComplete="off"
              />
            </Field>
            <Field etiket="Ülke">
              <Input
                value={d.ulke}
                onChange={(e) => degistir('ulke', e.target.value)}
                placeholder="Ülke adı"
                autoComplete="country-name"
              />
            </Field>
          </div>
        </div>
      </fieldset>

      {sunucuHatasi && <Alert tonu="hata">{sunucuHatasi}</Alert>}

      {altButonGoster && (
        <Button type="submit" tamGenislik yukleniyor={kaydediliyor} disabled={pasif}>
          {kaydetMetni}
        </Button>
      )}
    </form>
  );
}
