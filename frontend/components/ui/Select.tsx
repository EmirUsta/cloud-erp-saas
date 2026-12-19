import type { ComponentProps } from 'react';
import { ChevronDown } from 'lucide-react';
import { GIRDI_SINIFI, sinif } from './yardimci';

export type SelectProps = ComponentProps<'select'>;

export function Select({ className, children, ...rest }: SelectProps) {
  return (
    <div className="relative">
      <select className={sinif(GIRDI_SINIFI, 'appearance-none pe-11', className)} {...rest}>
        {children}
      </select>
      <ChevronDown
        aria-hidden="true"
        className="pointer-events-none absolute end-3 top-1/2 size-5 -translate-y-1/2 text-ink-600"
      />
    </div>
  );
}
