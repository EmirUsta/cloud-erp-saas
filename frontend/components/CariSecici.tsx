'use client';

import { KeyboardEvent, useEffect, useEffectEvent, useId, useRef, useState } from 'react';
import { apiJson } from '@/lib/api';
import { GIRDI_SINIFI, sinif } from '@/components/ui/yardimci';
import { CARI_ARAMA_LIMIT, CariOzet, useCariArama } from '@/lib/useCariArama';

export interface CariSeciciProps {
  id: string;
  label: string;
  value: string;
  onChange: (id: string, cari?: CariOzet) => void;
  required?: boolean;
  disabled?: boolean;
  tipFiltresi?: 'musteri' | 'tedarikci';
  className?: string;
}

export function CariSecici({
  id,
  label,
  value,
  onChange,
  required = false,
  disabled = false,
  tipFiltresi,
  className,
}: CariSeciciProps) {
  const listeId = useId();
  const girisRef = useRef<HTMLInputElement>(null);
  const [acik, setAcik] = useState(false);
  const [sorgu, setSorgu] = useState<string | null>(null);
  const [aktif, setAktif] = useState(-1);
  const [secili, setSecili] = useState<CariOzet | null>(null);
  const [yuklenemedi, setYuklenemedi] = useState(false);
  const { sonuclar, hata, yukleniyor } = useCariArama(sorgu ?? '', {
    tip: tipFiltresi,
    etkin: acik && !disabled,
  });

  const degeriTemizle = useEffectEvent(() => onChange(''));

  useEffect(() => {
    if (!value || secili?.id === value) return;
    const denetleyici = new AbortController();
    apiJson<CariOzet>(`/api/cari/${value}`, { signal: denetleyici.signal })
      .then((cari) => {
        if (denetleyici.signal.aborted) return;
        setSecili(cari);
        setYuklenemedi(false);
      })
      .catch(() => {
        if (denetleyici.signal.aborted) return;
        setSecili(null);
        setYuklenemedi(true);
        degeriTemizle();
      });
    return () => denetleyici.abort();
  }, [value, secili?.id]);

  useEffect(() => {
    girisRef.current?.setCustomValidity(required && !value ? 'Listeden bir cari seçin' : '');
  }, [required, value]);

  const seciliAd = value && secili?.id === value ? secili.unvan : '';
  const metin = sorgu ?? seciliAd;
  const aktifGecerli = aktif >= 0 && aktif < sonuclar.length ? aktif : -1;
  const seceneekId = (indeks: number) => `${listeId}-s${indeks}`;

  function kapat() {
    setAcik(false);
    setSorgu(null);
    setAktif(-1);
  }

  function seg(cari: CariOzet) {
    setSecili(cari);
    setYuklenemedi(false);
    kapat();
    onChange(cari.id, cari);
  }

  function klavye(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setAcik(true);
      setAktif((a) => Math.min(a + 1, sonuclar.length - 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setAcik(true);
      setAktif((a) => Math.max(a - 1, 0));
    } else if (e.key === 'Enter' && acik) {
      e.preventDefault();
      if (aktifGecerli >= 0) seg(sonuclar[aktifGecerli]);
    } else if (e.key === 'Escape' && acik) {
      e.preventDefault();
      e.stopPropagation();
      kapat();
    }
  }

  const durumMetni = hata
    ? hata
    : yukleniyor && sonuclar.length === 0
      ? 'Aranıyor...'
      : !yukleniyor && sonuclar.length === 0
        ? 'Sonuç bulunamadı'
        : sonuclar.length >= CARI_ARAMA_LIMIT
          ? `İlk ${CARI_ARAMA_LIMIT} sonuç gösteriliyor; daha fazlası için aramayı daraltın`
          : '';

  return (
    <div className={sinif('relative', className)}>
      <div className="mb-1 block text-sm font-medium text-ink-800">
        <label htmlFor={id}>{label}</label>
        {required && <span aria-hidden="true" className="text-danger-700"> *</span>}
      </div>
      <input
        ref={girisRef}
        id={id}
        type="text"
        role="combobox"
        autoComplete="off"
        aria-autocomplete="list"
        aria-expanded={acik}
        aria-controls={listeId}
        aria-activedescendant={aktifGecerli >= 0 ? seceneekId(aktifGecerli) : undefined}
        aria-required={required || undefined}
        required={required}
        disabled={disabled}
        value={metin}
        placeholder="Unvan veya vergi no ile arayın"
        onFocus={() => {
          if (!disabled) setAcik(true);
        }}
        onChange={(e) => {
          const yeni = e.target.value;
          setSorgu(yeni);
          if (value && (!seciliAd || yeni.trim() !== seciliAd)) onChange('');
          setAcik(true);
          setAktif(-1);
        }}
        onBlur={kapat}
        onKeyDown={klavye}
        className={GIRDI_SINIFI}
      />
      {yuklenemedi && (
        <p role="alert" className="mt-1 text-sm text-danger-700">
          Seçili cari bulunamadı, yeniden seçin
        </p>
      )}
      {acik && durumMetni && (
        <p role="status" className="mt-1 text-sm text-ink-600">
          {durumMetni}
        </p>
      )}
      <ul
        id={listeId}
        role="listbox"
        aria-label={`${label} önerileri`}
        hidden={!acik}
        className="absolute z-20 mt-1 max-h-64 w-full overflow-y-auto rounded-md border border-kenar bg-yuzey p-1 shadow-lg"
      >
        {sonuclar.map((cari, indeks) => (
          <li
            key={cari.id}
            id={seceneekId(indeks)}
            role="option"
            aria-selected={cari.id === value}
            data-cari-id={cari.id}
            onMouseDown={(e) => {
              e.preventDefault();
              seg(cari);
            }}
            onMouseEnter={() => setAktif(indeks)}
            className={sinif(
              'min-h-11 cursor-pointer rounded-md px-3 py-2 text-base text-ink-900 hover:bg-brand-50',
              indeks === aktifGecerli && 'bg-brand-50',
              cari.id === value && 'font-semibold text-brand-800',
            )}
          >
            <div>{cari.unvan}</div>
            {cari.vergi_no && <div className="text-sm text-ink-600">{cari.vergi_no}</div>}
          </li>
        ))}
      </ul>
    </div>
  );
}
