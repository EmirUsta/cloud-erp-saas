import type { Ref } from 'react';
import { LifeBuoy, LogOut, X } from 'lucide-react';
import NavBaglanti from './NavBaglanti';
import type { MenuOgesi } from './menuTanimi';

interface Props {
  id: string;
  gorunur: MenuOgesi[];
  yol: string;
  tenantView: boolean;
  kullaniciEtiketi: string;
  panelRef: Ref<HTMLDivElement>;
  onKapat: () => void;
  onCikis: () => void;
  onYardim?: () => void;
}

export default function CekmeceMenu({
  id,
  gorunur,
  yol,
  tenantView,
  kullaniciEtiketi,
  panelRef,
  onKapat,
  onCikis,
  onYardim,
}: Props) {
  return (
    <div id={id} className="fixed inset-0 z-50 lg:hidden">
      <button
        type="button"
        tabIndex={-1}
        aria-label="Menüyü kapat"
        onClick={onKapat}
        className="absolute inset-0 bg-gray-900/40"
      />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-label="Menü"
        className="absolute inset-x-0 bottom-0 flex max-h-[85dvh] flex-col rounded-t-2xl bg-white shadow-2xl"
        style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}
      >
        <div className="flex items-center justify-between border-b border-gray-200 px-5 py-4">
          <p className="text-base font-semibold text-gray-900">Tüm menü</p>
          <button
            type="button"
            onClick={onKapat}
            className="inline-flex h-10 w-10 items-center justify-center rounded-lg text-gray-700 hover:bg-gray-100"
          >
            <span className="sr-only">Kapat</span>
            <X aria-hidden="true" className="h-5 w-5" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto px-3 py-4">
          <div className="flex flex-col gap-5">
            {gorunur.map((ust) =>
              ust.tip === 'link' ? (
                <NavBaglanti key={ust.oge.href} oge={ust.oge} yol={yol} onTikla={onKapat} />
              ) : (
                <div key={ust.anahtar} role="group" aria-labelledby={`${id}-${ust.anahtar}`} className="flex flex-col gap-1">
                  <span id={`${id}-${ust.anahtar}`} className="px-3 text-xs font-semibold uppercase tracking-wide text-gray-500">
                    {ust.etiket}
                  </span>
                  {ust.ogeler.map((oge) => (
                    <NavBaglanti key={oge.href} oge={oge} yol={yol} onTikla={onKapat} />
                  ))}
                </div>
              ),
            )}
            {onYardim && (
              <button
                type="button"
                onClick={onYardim}
                className="inline-flex min-h-11 items-center gap-3 rounded-lg px-3 text-base font-medium text-gray-800 hover:bg-gray-50"
              >
                <LifeBuoy aria-hidden="true" className="h-5 w-5" />
                Hızlı yardım
              </button>
            )}
          </div>
        </div>
        <div className="flex items-center justify-between gap-3 border-t border-gray-200 px-5 py-4">
          <p className="min-w-0 truncate text-xs text-gray-500">{kullaniciEtiketi}</p>
          <button
            type="button"
            onClick={onCikis}
            className="inline-flex shrink-0 items-center gap-2 rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700"
          >
            {!tenantView && <LogOut aria-hidden="true" className="h-4 w-4" />}
            {tenantView ? 'Panele Dön' : 'Çıkış'}
          </button>
        </div>
      </div>
    </div>
  );
}
