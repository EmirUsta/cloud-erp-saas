import type { ReactNode } from 'react';
import { LifeBuoy, Menu } from 'lucide-react';
import { IconButton } from '@/components/ui';
import type { YardimTetik } from './menuTanimi';

interface Props {
  sayfaBasligi: string;
  acik: boolean;
  menuId: string;
  onTikla: () => void;
  yardim?: YardimTetik;
  children?: ReactNode;
}

export default function MobilUstCubuk({ sayfaBasligi, acik, menuId, onTikla, yardim, children }: Props) {
  return (
    <nav aria-label="Üst çubuk" className="sticky top-0 border-b border-gray-200 bg-white lg:hidden">
      <div className="flex h-14 items-center gap-3 px-4">
        <button
          type="button"
          aria-label="Menü"
          aria-expanded={acik}
          aria-controls={menuId}
          onClick={onTikla}
          className="inline-flex size-11 shrink-0 items-center justify-center rounded-lg text-gray-700 hover:bg-gray-100"
        >
          <Menu aria-hidden="true" className="h-6 w-6" />
        </button>
        <p className="min-w-0 truncate text-base font-semibold text-gray-900">{sayfaBasligi}</p>
        {yardim && (
          <IconButton
            ikon={LifeBuoy}
            aria-label="Yardım"
            id={yardim.id}
            onClick={yardim.onTikla}
            aria-expanded={yardim.acik}
            aria-controls={yardim.acik ? yardim.panelId : undefined}
            className="ml-auto"
          />
        )}
      </div>
      {children}
    </nav>
  );
}
