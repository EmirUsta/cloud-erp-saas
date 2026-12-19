import { ChevronDown } from 'lucide-react';
import NavBaglanti from './NavBaglanti';
import { ogeAktif, type MenuGrup } from './menuTanimi';

interface Props {
  grup: MenuGrup;
  yol: string;
  acik: boolean;
  dugmeId: string;
  menuId: string;
  onDegistir: () => void;
}

export default function MasaustuGrup({ grup, yol, acik, dugmeId, menuId, onDegistir }: Props) {
  const grupAktif = grup.ogeler.some((o) => ogeAktif(o, yol));
  return (
    <li>
      <button
        id={dugmeId}
        type="button"
        aria-expanded={acik}
        aria-controls={menuId}
        onClick={onDegistir}
        className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-sm font-semibold transition-colors ${
          grupAktif ? 'text-blue-600' : 'text-gray-900 hover:bg-gray-100'
        }`}
      >
        <span>{grup.etiket}</span>
        <ChevronDown
          aria-hidden="true"
          className={`h-4 w-4 shrink-0 transition-transform ${acik ? 'rotate-180' : ''}`}
        />
      </button>
      {acik && (
        <ul id={menuId} className="mt-1 flex flex-col gap-0.5 pl-2">
          {grup.ogeler.map((oge) => (
            <li key={oge.href}>
              <NavBaglanti oge={oge} yol={yol} />
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}
