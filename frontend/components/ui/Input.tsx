import type { ComponentProps } from 'react';
import { GIRDI_SINIFI, sinif } from './yardimci';

export type InputProps = ComponentProps<'input'>;

export function Input({ type = 'text', className, ...rest }: InputProps) {
  return <input type={type} className={sinif(GIRDI_SINIFI, className)} {...rest} />;
}
