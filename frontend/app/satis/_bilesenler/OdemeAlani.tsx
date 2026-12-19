'use client';

import { useId, type Ref } from 'react';
import { Button, Field, MoneyInput } from '@/components/ui';
import { ondalikMetin, tlMetin, type OdemeOzeti, type OdemeTipi } from '@/lib/perakende';

const SECENEKLER: { deger: OdemeTipi; etiket: string }[] = [
  { deger: 'nakit', etiket: 'Nakit' },
  { deger: 'kart', etiket: 'Kart' },
  { deger: 'karma', etiket: 'Karma' },
];

const HIZLI_TUTARLAR = [
  { etiket: '50 TL', kurus: 5000 },
  { etiket: '100 TL', kurus: 10000 },
  { etiket: '200 TL', kurus: 20000 },
];

interface OdemeAlaniProps {
  tip: OdemeTipi;
  onTip: (tip: OdemeTipi) => void;
  toplam: number;
  nakitMetin: string | null;
  onNakitMetin: (metin: string) => void;
  odeme: OdemeOzeti;
  nakitRef?: Ref<HTMLInputElement>;
}

function OzetSatiri({ etiket, deger, buyuk = false, uyari = false }: { etiket: string; deger: string; buyuk?: boolean; uyari?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-3 rounded-lg bg-ink-50 px-4 py-3">
      <span className="text-base font-semibold text-ink-800">{etiket}</span>
      <span
        className={
          buyuk
            ? `tutar text-3xl font-bold ${uyari ? 'text-danger-700' : 'text-ink-900'}`
            : `tutar text-xl font-semibold ${uyari ? 'text-danger-700' : 'text-ink-900'}`
        }
      >
        {deger}
      </span>
    </div>
  );
}

export function OdemeAlani({ tip, onTip, toplam, nakitMetin, onNakitMetin, odeme, nakitRef }: OdemeAlaniProps) {
  const grupAdi = useId();
  const nakitDegeri = nakitMetin ?? (tip === 'nakit' ? ondalikMetin(toplam) : '');
  const eksik = tip === 'nakit' && odeme.nakit < toplam ? toplam - odeme.nakit : 0;

  return (
    <div className="flex flex-col gap-5">
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-base font-medium text-ink-800">Ödeme yöntemi</legend>
        <div className="grid grid-cols-3 gap-2">
          {SECENEKLER.map((secenek) => (
            <label
              key={secenek.deger}
              className="flex min-h-12 cursor-pointer items-center justify-center rounded-md border border-ink-300 bg-yuzey text-base font-semibold text-ink-800 transition-colors has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50 has-[:checked]:text-brand-800 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-brand-600"
            >
              <input
                type="radio"
                name={grupAdi}
                value={secenek.deger}
                checked={tip === secenek.deger}
                onChange={() => onTip(secenek.deger)}
                className="sr-only"
              />
              {secenek.etiket}
            </label>
          ))}
        </div>
      </fieldset>

      {tip !== 'kart' && (
        <div className="flex flex-col gap-3">
          <Field
            etiket={tip === 'karma' ? 'Nakit tutar' : 'Alınan tutar'}
            ipucu={tip === 'karma' ? 'Kartla alınacak kısım toplamdan otomatik hesaplanır.' : undefined}
            hata={odeme.hata ?? undefined}
          >
            <MoneyInput
              ref={nakitRef}
              value={nakitDegeri}
              onChange={onNakitMetin}
              placeholder="0,00"
              enterKeyHint="done"
            />
          </Field>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Button variant="ikincil" boyut="sm" onClick={() => onNakitMetin(ondalikMetin(toplam))}>
              Tam tutar
            </Button>
            {HIZLI_TUTARLAR.map((hizli) => (
              <Button key={hizli.etiket} variant="ikincil" boyut="sm" onClick={() => onNakitMetin(ondalikMetin(hizli.kurus))}>
                {hizli.etiket}
              </Button>
            ))}
          </div>
        </div>
      )}

      {tip === 'nakit' && (
        eksik > 0 ? (
          <OzetSatiri etiket="Eksik tutar" deger={tlMetin(eksik)} buyuk uyari />
        ) : (
          <OzetSatiri etiket="Para üstü" deger={tlMetin(odeme.paraUstu)} buyuk />
        )
      )}

      {tip === 'karma' && <OzetSatiri etiket="Kart tutarı" deger={tlMetin(odeme.kart)} />}

      {tip === 'kart' && <OzetSatiri etiket="Karta çekilecek" deger={tlMetin(toplam)} buyuk />}
    </div>
  );
}
