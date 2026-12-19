import type { ComponentProps, ReactNode } from 'react';
import { sinif } from './yardimci';

export interface CheckboxProps extends Omit<ComponentProps<'input'>, 'type'> {
  etiket: ReactNode;
  ipucu?: ReactNode;
}

export function Checkbox({ etiket, ipucu, className, ...rest }: CheckboxProps) {
  return (
    <label
      className={sinif(
        'flex min-h-11 cursor-pointer items-start gap-3 py-1 text-base text-ink-900 has-disabled:cursor-not-allowed has-disabled:text-ink-600',
        className,
      )}
    >
      <input type="checkbox" className="mt-1 size-5 shrink-0 accent-brand-600" {...rest} />
      <span className="flex flex-col">
        <span>{etiket}</span>
        {ipucu && <span className="text-sm text-ink-600">{ipucu}</span>}
      </span>
    </label>
  );
}
