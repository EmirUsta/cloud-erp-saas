'use client';

import { useId, useState, type ChangeEvent, type ComponentProps, type FocusEvent } from 'react';
import { GIRDI_SINIFI, sinif } from './yardimci';

interface TutarAyrisim {
  negatif: boolean;
  tam: string;
  ondalik: string;
  virgullu: boolean;
}

const GRUP_ORNEGI = /^\d+(\.\d{3})+$/;
const SIFIR_TAM = /^0*$/;

function noktaBinlikMi(govde: string, basamak: number): boolean {
  const noktaSayisi = govde.split('.').length - 1;
  if (noktaSayisi > 1) return true;
  return basamak < 3 && GRUP_ORNEGI.test(govde) && !SIFIR_TAM.test(govde.split('.')[0]);
}

function ayristir(metin: string, basamak: number): TutarAyrisim {
  const temiz = metin.replace(/\s/g, '').replace(/[^\d.,-]/g, '');
  const negatif = temiz.startsWith('-');
  const govde = temiz.replace(/-/g, '');

  let tam: string;
  let ondalik = '';
  let virgullu = false;

  if (govde.includes(',')) {
    const ilk = govde.indexOf(',');
    tam = govde.slice(0, ilk).replace(/\./g, '');
    ondalik = govde.slice(ilk + 1).replace(/[.,]/g, '');
    virgullu = true;
  } else if (govde.includes('.') && noktaBinlikMi(govde, basamak)) {
    tam = govde.replace(/\./g, '');
  } else if (govde.includes('.')) {
    const ilk = govde.indexOf('.');
    tam = govde.slice(0, ilk);
    ondalik = govde.slice(ilk + 1);
  } else {
    tam = govde;
  }

  return {
    negatif,
    tam: tam.replace(/\D/g, ''),
    ondalik: ondalik.replace(/\D/g, ''),
    virgullu,
  };
}

function birlestir({ negatif, tam, ondalik }: TutarAyrisim): string {
  if (!tam && !ondalik) return '';
  const sonuc = `${tam || '0'}${ondalik ? `.${ondalik}` : ''}`;
  return negatif && sonuc.replace(/[.0]/g, '') !== '' ? `-${sonuc}` : sonuc;
}

export function tutarNormalize(metin: string, ondalik = 2): string {
  const basamak = Math.max(0, Math.floor(ondalik));
  const ayrisim = ayristir(metin, basamak);
  const rakamVar = ayrisim.tam !== '' || ayrisim.ondalik !== '';
  const kesir = ayrisim.virgullu && rakamVar ? ayrisim.ondalik.padEnd(basamak, '0') : ayrisim.ondalik;
  return birlestir({ ...ayrisim, ondalik: kesir });
}

function kanonik(deger: string, ondalik: number): string {
  return tutarNormalize(deger, ondalik)
    .replace(/(\.\d*?)0+$/, '$1')
    .replace(/\.$/, '');
}

export function tutarGoster(deger: string, ondalik = 2): string {
  if (!deger) return '';

  const negatif = deger.startsWith('-');
  const [tam = '0', kesirHam] = deger.replace('-', '').split('.');
  const gruplu = tam.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  const basamak = Math.max(0, Math.floor(ondalik));
  const kesir = basamak === 0 ? '' : `,${(kesirHam ?? '').padEnd(basamak, '0')}`;

  return `${negatif ? '-' : ''}${gruplu}${kesir}`;
}

function kirpiliGoster(deger: string, ondalik: number): string {
  const goster = tutarGoster(deger, ondalik);
  if (ondalik <= 2) return goster;

  const virgul = goster.indexOf(',');
  if (virgul === -1) return goster;

  const kesir = goster.slice(virgul + 1).replace(/0+$/, '');
  return `${goster.slice(0, virgul + 1)}${kesir.padEnd(2, '0')}`;
}

export interface MoneyInputProps
  extends Omit<ComponentProps<'input'>, 'value' | 'defaultValue' | 'onChange' | 'type' | 'inputMode'> {
  value?: string;
  onChange?: (deger: string) => void;
  ondalik?: number;
}

export function MoneyInput({
  value = '',
  onChange,
  onBlur,
  className,
  ref,
  ondalik = 2,
  'aria-describedby': tanimlayici,
  'aria-invalid': ariaInvalid,
  ...rest
}: MoneyInputProps) {
  const basamak = Math.max(0, Math.floor(ondalik));
  const hataId = useId();
  const [metin, setMetin] = useState(() => tutarGoster(value, basamak));
  const [sonDeger, setSonDeger] = useState(value);
  const [ondalikHatasi, setOndalikHatasi] = useState(false);

  if (value !== sonDeger) {
    setSonDeger(value);
    if (kanonik(metin, basamak) !== kanonik(value, basamak)) {
      setMetin(tutarGoster(value, basamak));
    }
  }

  function degisti(e: ChangeEvent<HTMLInputElement>) {
    const yeni = e.target.value;
    if (ayristir(yeni, basamak).ondalik.length > basamak) {
      setOndalikHatasi(true);
      return;
    }
    setOndalikHatasi(false);
    setMetin(yeni);
    onChange?.(tutarNormalize(yeni, basamak));
  }

  function odaktanCikti(e: FocusEvent<HTMLInputElement>) {
    const normal = tutarNormalize(e.target.value, basamak);
    setMetin(kirpiliGoster(normal, basamak));
    setOndalikHatasi(false);
    onBlur?.(e);
  }

  const tanimlayicilar = sinif(tanimlayici, ondalikHatasi && hataId) || undefined;

  return (
    <div className="relative">
      <span
        aria-hidden="true"
        className="pointer-events-none absolute start-3 top-1/2 -translate-y-1/2 text-base font-medium text-ink-600"
      >
        ₺
      </span>
      <input
        ref={ref}
        type="text"
        inputMode="decimal"
        autoComplete="off"
        value={metin}
        onChange={degisti}
        onBlur={odaktanCikti}
        aria-invalid={ondalikHatasi ? true : ariaInvalid}
        aria-describedby={tanimlayicilar}
        className={sinif(GIRDI_SINIFI, 'tutar text-end ps-9', className)}
        {...rest}
      />
      {ondalikHatasi && (
        <p id={hataId} role="alert" className="mt-1 text-sm text-danger-700">
          En fazla {basamak} ondalık basamak girilebilir.
        </p>
      )}
    </div>
  );
}
