import { Button } from './Button';
import { sinif } from './yardimci';

export interface PaginationProps {
  sayfa: number;
  sonrakiVar: boolean;
  yukleniyor?: boolean;
  onDegistir: (yeniSayfa: number) => void;
  className?: string;
}

export function Pagination({ sayfa, sonrakiVar, yukleniyor = false, onDegistir, className }: PaginationProps) {
  if (sayfa === 1 && !sonrakiVar) return null;

  return (
    <nav
      aria-label="Sayfalama"
      className={sinif('flex items-center justify-between gap-4 border-t border-kenar pt-4', className)}
    >
      <Button
        variant="ikincil"
        boyut="sm"
        disabled={sayfa <= 1 || yukleniyor}
        onClick={() => onDegistir(sayfa - 1)}
      >
        Önceki
      </Button>
      <span aria-live="polite" className="text-base font-medium text-ink-700">
        Sayfa {sayfa}
      </span>
      <Button
        variant="ikincil"
        boyut="sm"
        disabled={!sonrakiVar || yukleniyor}
        onClick={() => onDegistir(sayfa + 1)}
      >
        Sonraki
      </Button>
    </nav>
  );
}
