'use client';

export const SAYFA_BOYUTU = 50;

export function sayfaSorgusu(sayfa: number): { limit: string; offset: string } {
  return {
    limit: String(SAYFA_BOYUTU + 1),
    offset: String((sayfa - 1) * SAYFA_BOYUTU),
  };
}

export function sayfaKesimi<T>(veri: T[]): { kayitlar: T[]; sonrakiVar: boolean } {
  return {
    kayitlar: veri.slice(0, SAYFA_BOYUTU),
    sonrakiVar: veri.length > SAYFA_BOYUTU,
  };
}

interface SayfalamaProps {
  sayfa: number;
  sonrakiVar: boolean;
  yukleniyor?: boolean;
  onDegistir: (yeniSayfa: number) => void;
}

const BUTON =
  'px-3 py-1 text-sm border border-gray-300 rounded-lg hover:bg-gray-100 disabled:text-gray-400 disabled:hover:bg-white';

export default function Sayfalama({ sayfa, sonrakiVar, yukleniyor = false, onDegistir }: SayfalamaProps) {
  if (sayfa === 1 && !sonrakiVar) return null;

  return (
    <nav aria-label="Sayfalama" className="px-6 py-4 border-t border-gray-200 flex justify-between items-center gap-4">
      <button
        type="button"
        onClick={() => onDegistir(sayfa - 1)}
        disabled={sayfa <= 1 || yukleniyor}
        className={BUTON}
      >
        Önceki
      </button>
      <span className="text-sm text-gray-500" aria-live="polite">
        Sayfa {sayfa}
      </span>
      <button
        type="button"
        onClick={() => onDegistir(sayfa + 1)}
        disabled={!sonrakiVar || yukleniyor}
        className={BUTON}
      >
        Sonraki
      </button>
    </nav>
  );
}
