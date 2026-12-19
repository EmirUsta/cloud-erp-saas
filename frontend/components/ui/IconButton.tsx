import type { ComponentProps } from 'react';
import Link from 'next/link';
import type { LucideIcon } from 'lucide-react';
import { bagintiRel } from './Button';
import { sinif } from './yardimci';

export interface IconButtonProps extends Omit<ComponentProps<'button'>, 'aria-label'> {
  'aria-label': string;
  ikon: LucideIcon;
  variant?: 'birincil' | 'ikincil' | 'hayalet' | 'tehlike';
  boyut?: 'md' | 'lg';
  href?: string;
  target?: string;
  rel?: string;
}

const TEMEL =
  'inline-flex items-center justify-center rounded-md transition-colors select-none disabled:cursor-not-allowed disabled:opacity-60';

const VARIANT: Record<NonNullable<IconButtonProps['variant']>, string> = {
  birincil: 'bg-brand-600 text-white shadow-sm hover:bg-brand-700 active:bg-brand-800',
  ikincil: 'border border-ink-300 bg-yuzey text-ink-800 shadow-sm hover:bg-ink-50 active:bg-ink-100',
  hayalet: 'text-ink-700 hover:bg-ink-100 active:bg-ink-200',
  tehlike: 'text-danger-700 hover:bg-danger-50 active:bg-danger-100',
};

const BOYUT: Record<NonNullable<IconButtonProps['boyut']>, { kutu: string; ikon: string }> = {
  md: { kutu: 'size-11', ikon: 'size-5' },
  lg: { kutu: 'size-14', ikon: 'size-6' },
};

export function IconButton({
  ikon: Ikon,
  variant = 'hayalet',
  boyut = 'md',
  type = 'button',
  className,
  title,
  href,
  target,
  rel,
  ...rest
}: IconButtonProps) {
  const olcu = BOYUT[boyut];
  const siniflar = sinif(TEMEL, VARIANT[variant], olcu.kutu, className);
  const ikonEleman = <Ikon aria-hidden="true" className={olcu.ikon} />;

  if (href !== undefined) {
    const pasif = rest.disabled;
    return (
      <Link
        {...(rest as unknown as Omit<ComponentProps<typeof Link>, 'href'>)}
        href={href}
        target={target}
        rel={bagintiRel(href, target, rel)}
        title={title ?? rest['aria-label']}
        aria-disabled={pasif || undefined}
        className={siniflar}
        onClick={(e) => {
          if (pasif) {
            e.preventDefault();
            return;
          }
          rest.onClick?.(e as unknown as Parameters<NonNullable<ComponentProps<'button'>['onClick']>>[0]);
        }}
      >
        {ikonEleman}
      </Link>
    );
  }

  return (
    <button
      type={type}
      title={title ?? rest['aria-label']}
      className={siniflar}
      {...rest}
    >
      {ikonEleman}
    </button>
  );
}
