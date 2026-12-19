import type { ComponentProps } from 'react';
import { GIRDI_SINIFI, sinif } from './yardimci';

export type TextareaProps = ComponentProps<'textarea'>;

export function Textarea({ className, rows = 4, ...rest }: TextareaProps) {
  return <textarea rows={rows} className={sinif(GIRDI_SINIFI, 'min-h-24 resize-y', className)} {...rest} />;
}
