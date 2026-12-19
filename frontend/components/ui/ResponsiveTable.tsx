import type { KeyboardEvent, ReactNode } from 'react';
import { sinif } from './yardimci';

export type KolonHizasi = 'sol' | 'orta' | 'sag';
export type KolonMobil = 'baslik' | 'alt' | 'gizle' | 'ust-sag';

export interface TabloKolonu<T> {
  anahtar: string;
  baslik: string;
  hucre: (satir: T) => ReactNode;
  hizala?: KolonHizasi;
  mobilde?: KolonMobil;
}

export interface ResponsiveTableProps<T> {
  columns: TabloKolonu<T>[];
  satirlar: T[];
  satirAnahtari: (satir: T) => string;
  onSatirTikla?: (satir: T) => void;
  bos?: ReactNode;
  etiket: string;
  className?: string;
}

const HIZA: Record<KolonHizasi, string> = {
  sol: 'text-start',
  orta: 'text-center',
  sag: 'text-end',
};

export function ResponsiveTable<T>({
  columns,
  satirlar,
  satirAnahtari,
  onSatirTikla,
  bos,
  etiket,
  className,
}: ResponsiveTableProps<T>) {
  if (satirlar.length === 0) {
    return <div className={className}>{bos ?? <p className="px-6 py-10 text-center text-base text-ink-600">Kayıt bulunamadı.</p>}</div>;
  }

  const baslikKolonu = columns.find((kolon) => kolon.mobilde === 'baslik');
  const sagUstKolon = columns.find((kolon) => kolon.mobilde === 'ust-sag');
  const altKolonlar = columns.filter((kolon) => kolon.mobilde === 'alt');
  const satirKolonlari = columns.filter((kolon) => kolon.mobilde === undefined);

  return (
    <div className={className}>
      <div className="hidden overflow-x-auto rounded-lg border border-kenar bg-yuzey shadow-sm md:block">
        <table className="w-full min-w-[40rem] border-collapse text-base text-ink-900">
          <caption className="sr-only">{etiket}</caption>
          <thead className="bg-ink-50 text-ink-700">
            <tr>
              {columns.map((kolon) => (
                <th
                  key={kolon.anahtar}
                  scope="col"
                  className={sinif('px-4 py-3 text-sm font-semibold', HIZA[kolon.hizala ?? 'sol'])}
                >
                  {kolon.baslik}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {satirlar.map((satir) => {
              const anahtar = satirAnahtari(satir);
              return (
                <tr
                  key={anahtar}
                  tabIndex={onSatirTikla ? 0 : undefined}
                  onClick={onSatirTikla ? () => onSatirTikla(satir) : undefined}
                  onKeyDown={
                    onSatirTikla
                      ? (e: KeyboardEvent<HTMLTableRowElement>) => {
                          if (e.key === 'Enter') onSatirTikla(satir);
                        }
                      : undefined
                  }
                  className={sinif(
                    'border-t border-kenar',
                    onSatirTikla && 'cursor-pointer hover:bg-brand-50 focus-visible:bg-brand-50',
                  )}
                >
                  {columns.map((kolon) => (
                    <td key={kolon.anahtar} className={sinif('px-4 py-3 align-middle', HIZA[kolon.hizala ?? 'sol'])}>
                      {kolon.hucre(satir)}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <ul className="flex flex-col gap-3 md:hidden">
        {satirlar.map((satir) => {
          const anahtar = satirAnahtari(satir);
          const icerik = (
            <>
              {sagUstKolon ? (
                <span className="flex items-baseline justify-between gap-3">
                  {baslikKolonu && (
                    <span className="min-w-0 break-words text-lg font-semibold text-ink-900">
                      {baslikKolonu.hucre(satir)}
                    </span>
                  )}
                  <span className="shrink-0 text-lg font-semibold text-ink-900">{sagUstKolon.hucre(satir)}</span>
                </span>
              ) : (
                baslikKolonu && (
                  <span className="block text-lg font-semibold text-ink-900">{baslikKolonu.hucre(satir)}</span>
                )
              )}
              {altKolonlar.length > 0 && (
                <span className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-sm text-ink-600">
                  {altKolonlar.map((kolon) => (
                    <span key={kolon.anahtar}>{kolon.hucre(satir)}</span>
                  ))}
                </span>
              )}
              <span className="mt-3 block divide-y divide-kenar">
                {satirKolonlari.map((kolon) => (
                  <span key={kolon.anahtar} className="flex items-center justify-between gap-4 py-2.5 text-base">
                    <span className="text-ink-600">{kolon.baslik}</span>
                    <span className="text-end font-medium text-ink-900">{kolon.hucre(satir)}</span>
                  </span>
                ))}
              </span>
            </>
          );

          return (
            <li key={anahtar}>
              {onSatirTikla ? (
                <button
                  type="button"
                  onClick={() => onSatirTikla(satir)}
                  className="block w-full rounded-lg border border-kenar bg-yuzey p-4 text-start shadow-sm transition-colors active:bg-ink-50"
                >
                  {icerik}
                </button>
              ) : (
                <div className="rounded-lg border border-kenar bg-yuzey p-4 shadow-sm">{icerik}</div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
