import { sinif } from './yardimci';

export interface SkeletonProps {
  varyant?: 'satir' | 'kart';
  satir?: boolean | number;
  adet?: number;
  etiket?: string;
  className?: string;
}

export function Skeleton({ varyant, satir, adet, etiket = 'Yükleniyor', className }: SkeletonProps) {
  const gercekVaryant = varyant ?? 'satir';
  const gercekAdet = adet ?? (typeof satir === 'number' ? satir : 3);

  return (
    <div role="status" className={sinif('flex flex-col gap-3', className)}>
      <span className="sr-only">{etiket}</span>
      {Array.from({ length: gercekAdet }, (_, index) => (
        <div
          key={index}
          aria-hidden="true"
          className={sinif(
            'w-full motion-safe:animate-pulse rounded-md bg-ink-100',
            gercekVaryant === 'kart' ? 'h-28 rounded-lg' : 'h-5',
          )}
        />
      ))}
    </div>
  );
}
