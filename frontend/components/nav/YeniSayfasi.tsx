import type { Ref } from 'react';
import Link from 'next/link';
import { X } from 'lucide-react';
import { YENI_ISLEMLER } from './menuTanimi';

interface Props {
  id: string;
  panelRef: Ref<HTMLDivElement>;
  onKapat: () => void;
}

export default function YeniSayfasi({ id, panelRef, onKapat }: Props) {
  return (
    <div id={id} className="fixed inset-0 z-50 lg:hidden">
      <button
        type="button"
        tabIndex={-1}
        aria-label="Yeni işlem menüsünü kapat"
        onClick={onKapat}
        className="absolute inset-0 bg-gray-900/40"
      />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-label="Yeni işlem"
        className="absolute inset-x-0 bottom-0 rounded-t-2xl bg-white p-5 shadow-2xl"
        style={{ paddingBottom: 'calc(1.25rem + env(safe-area-inset-bottom))' }}
      >
        <div className="mb-3 flex items-center justify-between">
          <p className="text-base font-semibold text-gray-900">Yeni işlem</p>
          <button
            type="button"
            onClick={onKapat}
            className="inline-flex h-10 w-10 items-center justify-center rounded-lg text-gray-700 hover:bg-gray-100"
          >
            <span className="sr-only">Kapat</span>
            <X aria-hidden="true" className="h-5 w-5" />
          </button>
        </div>
        <ul className="flex flex-col gap-1">
          {YENI_ISLEMLER.map((islem) => (
            <li key={islem.href}>
              <Link
                href={islem.href}
                onClick={onKapat}
                className="flex items-center rounded-xl px-4 py-3 text-sm font-medium text-gray-800 hover:bg-gray-100"
              >
                {islem.etiket}
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
