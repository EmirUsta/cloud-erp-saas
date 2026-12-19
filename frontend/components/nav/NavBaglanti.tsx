import Link from 'next/link';
import { ogeAktif, type MenuOge } from './menuTanimi';

interface Props {
  oge: MenuOge;
  yol: string;
  temel?: string;
  onTikla?: () => void;
}

export default function NavBaglanti({
  oge,
  yol,
  temel = 'flex items-center rounded-lg px-3 py-2 text-sm font-medium transition-colors',
  onTikla,
}: Props) {
  const aktif = ogeAktif(oge, yol);
  return (
    <Link
      href={oge.href}
      aria-current={aktif ? 'page' : undefined}
      onClick={onTikla}
      className={`${temel} ${
        aktif ? 'bg-blue-50 text-blue-700' : 'text-gray-700 hover:bg-gray-100 hover:text-gray-900'
      }`}
    >
      {oge.etiket}
    </Link>
  );
}
