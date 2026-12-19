import type { BadgeDurum } from '@/components/ui';
import type { CekDurum } from '@/lib/cek';

const ROZET: Record<CekDurum, BadgeDurum> = {
  portfoy: 'beklemede',
  tahsilde: 'beklemede',
  tahsil_edildi: 'onayli',
  ciro_edildi: 'onayli',
  odendi: 'onayli',
  karsiliksiz: 'iptal',
  iptal: 'iptal',
};

export function cekRozetDurumu(durum: CekDurum): BadgeDurum {
  return ROZET[durum] ?? 'taslak';
}
