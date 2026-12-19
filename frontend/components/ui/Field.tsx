'use client';

import { cloneElement, isValidElement, useId, type ReactElement } from 'react';
import { sinif } from './yardimci';

interface FieldKontrolProps {
  id?: string;
  'aria-describedby'?: string;
  'aria-invalid'?: boolean;
  'aria-required'?: boolean;
}

export interface FieldProps {
  etiket: string;
  id?: string;
  ipucu?: string;
  hata?: string;
  zorunlu?: boolean;
  className?: string;
  children: ReactElement<FieldKontrolProps>;
}

export function Field({ etiket, id, ipucu, hata, zorunlu = false, className, children }: FieldProps) {
  const otomatikId = useId();
  const temelId = id ?? otomatikId;
  const ipucuId = `${temelId}-ipucu`;
  const hataId = `${temelId}-hata`;

  if (!isValidElement<FieldKontrolProps>(children)) {
    return null;
  }

  const kontrolId = children.props.id ?? temelId;
  const tarifler = [hata ? hataId : null, !hata && ipucu ? ipucuId : null].filter(Boolean).join(' ') || undefined;

  const kontrol = cloneElement(children, {
    id: kontrolId,
    'aria-describedby': tarifler,
    'aria-invalid': hata ? true : undefined,
    'aria-required': zorunlu ? true : undefined,
  });

  return (
    <div className={sinif('flex flex-col gap-1.5', className)}>
      <div className="flex items-baseline gap-1">
        <label htmlFor={kontrolId} className="text-base font-medium text-ink-800">
          {etiket}
        </label>
        {zorunlu && (
          <span aria-hidden="true" className="font-semibold text-danger-700">
            *
          </span>
        )}
      </div>
      {kontrol}
      {!hata && ipucu && (
        <p id={ipucuId} className="text-sm text-ink-600">
          {ipucu}
        </p>
      )}
      {hata && (
        <p id={hataId} aria-live="polite" className="text-sm font-medium text-danger-700">
          {hata}
        </p>
      )}
    </div>
  );
}
