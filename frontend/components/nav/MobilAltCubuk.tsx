import Link from 'next/link';
import type { ReactNode } from 'react';
import { Ellipsis, LayoutDashboard, Plus, Receipt, Users } from 'lucide-react';

interface Props {
  yol: string;
  yeniAcik: boolean;
  yeniId: string;
  dahaAcik: boolean;
  dahaId: string;
  onYeni: () => void;
  onDaha: () => void;
}

function Sekme({ href, aktif, children }: { href: string; aktif: boolean; children: ReactNode }) {
  return (
    <Link
      href={href}
      aria-current={aktif ? 'page' : undefined}
      className={`flex w-full flex-col items-center gap-1 py-2 text-[11px] font-medium transition-colors ${
        aktif ? 'text-blue-600' : 'text-gray-600 hover:text-gray-900'
      }`}
    >
      {children}
    </Link>
  );
}

export default function MobilAltCubuk({ yol, yeniAcik, yeniId, dahaAcik, dahaId, onYeni, onDaha }: Props) {
  const satisAktif = yol.startsWith('/fatura') || yol.startsWith('/teklif');
  return (
    <nav
      aria-label="Alt menü"
      className="fixed inset-x-0 bottom-0 z-40 border-t border-gray-200 bg-white lg:hidden"
      style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}
    >
      <ul className="grid grid-cols-5 items-end">
        <li>
          <Sekme href="/panel" aktif={yol === '/panel'}>
            <LayoutDashboard aria-hidden="true" className="h-5 w-5" />
            Panel
          </Sekme>
        </li>
        <li>
          <Sekme href="/fatura" aktif={satisAktif}>
            <Receipt aria-hidden="true" className="h-5 w-5" />
            Satış
          </Sekme>
        </li>
        <li className="flex justify-center">
          <button
            type="button"
            aria-haspopup="dialog"
            aria-expanded={yeniAcik}
            aria-controls={yeniId}
            onClick={onYeni}
            className="flex -translate-y-3 flex-col items-center gap-1 text-[11px] font-semibold text-blue-700"
          >
            <span className="flex h-14 w-14 items-center justify-center rounded-full bg-blue-600 text-white shadow-lg">
              <Plus aria-hidden="true" className="h-7 w-7" />
            </span>
            Yeni
          </button>
        </li>
        <li>
          <Sekme href="/cariler" aktif={yol.startsWith('/cariler')}>
            <Users aria-hidden="true" className="h-5 w-5" />
            Cariler
          </Sekme>
        </li>
        <li>
          <button
            type="button"
            aria-haspopup="dialog"
            aria-expanded={dahaAcik}
            aria-controls={dahaId}
            onClick={onDaha}
            className="flex w-full flex-col items-center gap-1 py-2 text-[11px] font-medium text-gray-600 hover:text-gray-900"
          >
            <Ellipsis aria-hidden="true" className="h-5 w-5" />
            Daha Fazla
          </button>
        </li>
      </ul>
    </nav>
  );
}
