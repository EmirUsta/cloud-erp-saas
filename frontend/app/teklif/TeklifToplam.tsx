import { Card } from '@/components/ui';

export interface TeklifToplamDegerleri {
  ara: string;
  iskonto: string;
  kdv: string;
  genel: string;
}

function Satir({ etiket, deger, vurgu = false }: { etiket: string; deger: string; vurgu?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-4">
      <dt className={vurgu ? 'text-lg font-semibold text-ink-900' : 'text-base text-ink-700'}>{etiket}</dt>
      <dd className={vurgu ? 'tutar text-xl font-bold text-ink-900' : 'tutar text-base font-medium text-ink-900'}>
        {deger} ₺
      </dd>
    </div>
  );
}

export function TeklifToplam({ ara, iskonto, kdv, genel }: TeklifToplamDegerleri) {
  return (
    <Card baslik="Toplam">
      <dl className="flex flex-col gap-3">
        <Satir etiket="Ara toplam" deger={ara} />
        <Satir etiket="İskonto" deger={iskonto} />
        <Satir etiket="KDV" deger={kdv} />
        <div className="border-t border-kenar pt-3">
          <Satir etiket="Genel toplam" deger={genel} vurgu />
        </div>
      </dl>
    </Card>
  );
}
