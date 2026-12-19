import { sinif } from './yardimci';

export interface SpinnerProps {
  etiket?: string;
  boyut?: 'sm' | 'md' | 'lg';
  className?: string;
}

const OLCU = {
  sm: 'size-4',
  md: 'size-6',
  lg: 'size-8',
} as const;

export function Spinner({ etiket, boyut = 'md', className }: SpinnerProps) {
  const simge = (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className={sinif(OLCU[boyut], 'shrink-0 motion-safe:animate-spin', className)}
    >
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity="0.25" strokeWidth="3" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );

  if (!etiket) return simge;

  return (
    <span role="status" className="inline-flex items-center gap-2 text-base text-ink-700">
      {simge}
      <span>{etiket}</span>
    </span>
  );
}
