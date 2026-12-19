'use client';

import { useEffect, useId, useState } from 'react';
import Link from 'next/link';
import { LifeBuoy, LogOut } from 'lucide-react';
import MasaustuGrup from './MasaustuGrup';
import NavBaglanti from './NavBaglanti';
import { URUN_ADI, type MenuOgesi, type YardimTetik } from './menuTanimi';

interface Props {
  gorunur: MenuOgesi[];
  yol: string;
  kullaniciEtiketi: string;
  tenantView: boolean;
  onCikis: () => void;
  yardim?: YardimTetik;
}

export default function MasaustuKenar({ gorunur, yol, kullaniciEtiketi, tenantView, onCikis, yardim }: Props) {
  const kimlik = useId();
  const [acikGrup, setAcikGrup] = useState<{ anahtar: string; yol: string } | null>(null);
  const acikAnahtar = acikGrup !== null && acikGrup.yol === yol ? acikGrup.anahtar : null;

  useEffect(() => {
    if (acikAnahtar === null) return;

    function tusBasildi(e: KeyboardEvent) {
      if (e.key !== 'Escape') return;
      const anahtar = acikAnahtar;
      setAcikGrup(null);
      document.getElementById(`${kimlik}-${anahtar}`)?.focus();
    }

    document.addEventListener('keydown', tusBasildi);
    return () => {
      document.removeEventListener('keydown', tusBasildi);
    };
  }, [acikAnahtar, kimlik]);

  return (
    <aside className="sticky top-0 hidden h-dvh w-[260px] shrink-0 flex-col border-r border-gray-200 bg-white lg:flex">
      <nav aria-label="Ana menü" className="flex min-h-0 flex-1 flex-col">
        <div className="px-5 py-5">
          <Link href="/panel" className="text-lg font-bold tracking-tight text-gray-900">
            {URUN_ADI}
          </Link>
        </div>
        <ul className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto px-3 pb-4">
          {gorunur.map((ust) =>
            ust.tip === 'link' ? (
              <li key={ust.oge.href}>
                <NavBaglanti oge={ust.oge} yol={yol} />
              </li>
            ) : (
              <MasaustuGrup
                key={ust.anahtar}
                grup={ust}
                yol={yol}
                acik={acikAnahtar === ust.anahtar}
                dugmeId={`${kimlik}-${ust.anahtar}`}
                menuId={`${kimlik}-${ust.anahtar}-menu`}
                onDegistir={() =>
                  setAcikGrup(acikAnahtar === ust.anahtar ? null : { anahtar: ust.anahtar, yol })
                }
              />
            ),
          )}
        </ul>
        <div className="flex flex-col gap-3 border-t border-gray-200 p-4">
          {kullaniciEtiketi && (
            <p className="truncate text-xs text-gray-500" title={kullaniciEtiketi}>
              {kullaniciEtiketi}
            </p>
          )}
          {yardim && (
            <button
              type="button"
              id={yardim.id}
              onClick={yardim.onTikla}
              aria-expanded={yardim.acik}
              aria-controls={yardim.acik ? yardim.panelId : undefined}
              className="inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-800 transition-colors hover:bg-gray-50"
            >
              <LifeBuoy aria-hidden="true" className="h-4 w-4" />
              Yardım
            </button>
          )}
          <button
            type="button"
            onClick={onCikis}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-red-700"
          >
            {!tenantView && <LogOut aria-hidden="true" className="h-4 w-4" />}
            {tenantView ? 'Panele Dön' : 'Çıkış'}
          </button>
        </div>
      </nav>
    </aside>
  );
}
