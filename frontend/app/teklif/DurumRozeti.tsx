import { Badge } from '@/components/ui';
import { DURUM_ETIKET, DURUM_ROZET, gecerliliGecmisMi, type Teklif } from '@/lib/teklif';

export function suresiDolduMu(teklif: Teklif, bugun: string): boolean {
  return (
    (teklif.durum === 'taslak' || teklif.durum === 'gonderildi') &&
    gecerliliGecmisMi(teklif.gecerlilik_tarihi, bugun)
  );
}

export function DurumRozeti({ teklif, bugun }: { teklif: Teklif; bugun: string }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <Badge durum={DURUM_ROZET[teklif.durum]}>{DURUM_ETIKET[teklif.durum]}</Badge>
      {suresiDolduMu(teklif, bugun) && <Badge durum="beklemede">Süresi doldu</Badge>}
    </span>
  );
}
