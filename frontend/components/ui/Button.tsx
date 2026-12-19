import type { ComponentProps } from 'react';
import Link from 'next/link';
import type { LucideIcon } from 'lucide-react';
import { Spinner } from './Spinner';
import { sinif } from './yardimci';

export type ButtonVariant = 'birincil' | 'ikincil' | 'hayalet' | 'tehlike';
export type ButtonBoyut = 'sm' | 'md' | 'lg';

export interface ButtonProps extends ComponentProps<'button'> {
  variant?: ButtonVariant;
  boyut?: ButtonBoyut;
  yukleniyor?: boolean;
  ikon?: LucideIcon;
  tamGenislik?: boolean;
  href?: string;
  target?: string;
  rel?: string;
}

const TEMEL =
  'inline-flex items-center justify-center gap-2 rounded-md font-semibold select-none transition-colors disabled:cursor-not-allowed disabled:opacity-60';

const VARIANT: Record<ButtonVariant, string> = {
  birincil: 'bg-brand-600 text-white shadow-sm hover:bg-brand-700 active:bg-brand-800',
  ikincil: 'border border-ink-300 bg-yuzey text-ink-900 shadow-sm hover:bg-ink-50 active:bg-ink-100',
  hayalet: 'text-brand-700 hover:bg-brand-50 active:bg-brand-100',
  tehlike: 'bg-danger-600 text-white shadow-sm hover:bg-danger-700 active:bg-danger-800',
};

const BOYUT: Record<ButtonBoyut, string> = {
  sm: 'min-h-11 px-4 text-sm',
  md: 'min-h-12 px-5 text-base',
  lg: 'min-h-14 px-6 text-lg',
};

export function bagintiDisMi(href: string): boolean {
  return /^([a-z][a-z\d+.-]*:|\/\/)/i.test(href);
}

export function bagintiRel(href: string, target?: string, rel?: string): string | undefined {
  if (rel !== undefined) return rel;
  return bagintiDisMi(href) || target === '_blank' ? 'noopener noreferrer' : undefined;
}

export function Button({
  variant = 'birincil',
  boyut = 'md',
  yukleniyor = false,
  ikon: Ikon,
  tamGenislik = false,
  disabled,
  className,
  type = 'button',
  children,
  href,
  target,
  rel,
  ...rest
}: ButtonProps) {
  const ikonBoyutu = boyut === 'lg' ? 'size-6' : 'size-5';
  const siniflar = sinif(TEMEL, VARIANT[variant], BOYUT[boyut], tamGenislik && 'w-full', className);
  const icerik = (
    <>
      {yukleniyor ? (
        <Spinner boyut="sm" />
      ) : Ikon ? (
        <Ikon aria-hidden="true" className={sinif(ikonBoyutu, 'shrink-0')} />
      ) : null}
      <span>{children}</span>
    </>
  );

  if (href !== undefined) {
    const pasif = disabled || yukleniyor;
    return (
      <Link
        {...(rest as unknown as Omit<ComponentProps<typeof Link>, 'href'>)}
        href={href}
        target={target}
        rel={bagintiRel(href, target, rel)}
        aria-busy={yukleniyor || undefined}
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
        {icerik}
      </Link>
    );
  }

  return (
    <button
      type={type}
      disabled={disabled || yukleniyor}
      aria-busy={yukleniyor || undefined}
      className={siniflar}
      {...rest}
    >
      {icerik}
    </button>
  );
}
