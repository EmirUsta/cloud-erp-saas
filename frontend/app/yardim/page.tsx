'use client';

import { useMemo, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { Button, Card, EmptyState, Field, Input, PageHeader } from '@/components/ui';
import { sssAra, type SssKategori, type SssMaddesi } from '@/lib/destek';
import { MUHASEBECI_NOTU, SSS } from './sss';

const KATEGORILER: ('Tümü' | SssKategori)[] = ['Tümü', 'Başlangıç', 'Fatura', 'e-Belge', 'Vergi', 'Muhasebe', 'Hesap', 'Veri'];

export default function YardimPage() {
  const router = useRouter();
  const [sorgu, setSorgu] = useState('');
  const [kategori, setKategori] = useState<'Tümü' | SssKategori>('Tümü');

  const sonuc = useMemo<SssMaddesi[]>(() => {
    const kategorililer = kategori === 'Tümü' ? SSS : SSS.filter((m) => m.kategori === kategori);
    return sssAra(sorgu, kategorililer);
  }, [sorgu, kategori]);

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="Yardım merkezi"
        aciklama="Sık sorulan soruların cevaplarını aşağıda bulabilirsiniz. Aradığınızı bulamazsanız destek talebi oluşturabilirsiniz."
      />

      <Card>
        <div className="flex flex-col gap-4">
          <Field etiket="Soru ara" ipucu="Örn: tevkifat, e-arşiv, rol">
            <Input type="search" value={sorgu} onChange={(e) => setSorgu(e.target.value)} placeholder="Örn: tevkifat, e-arşiv, rol" />
          </Field>
          <div className="flex flex-wrap gap-2" role="group" aria-label="Kategoriye göre filtrele">
            {KATEGORILER.map((k) => (
              <Button
                key={k}
                variant={kategori === k ? 'birincil' : 'ikincil'}
                boyut="sm"
                aria-pressed={kategori === k}
                onClick={() => setKategori(k)}
              >
                {k}
              </Button>
            ))}
          </div>
        </div>
      </Card>

      {sonuc.length === 0 ? (
        <div role="status" className="rounded-lg border border-kenar bg-yuzey shadow-sm">
          <EmptyState
            baslik="Aramanıza uygun bir soru bulunamadı"
            aciklama="Farklı bir kelime deneyebilir ya da destek talebi oluşturabilirsiniz."
          />
        </div>
      ) : (
        <ul className="flex flex-col gap-3" aria-label="Sık sorulan sorular">
          {sonuc.map((madde) => (
            <li key={madde.id} className="rounded-lg border border-kenar bg-yuzey shadow-sm">
              <details className="group p-4 sm:p-5">
                <summary className="flex cursor-pointer list-none items-start justify-between gap-3 text-base font-semibold text-ink-900">
                  <span>{madde.soru}</span>
                  <span className="shrink-0 text-sm font-medium text-ink-600">{madde.kategori}</span>
                </summary>
                <div className="mt-3 flex flex-col gap-2 text-base text-ink-800">
                  {madde.cevap.map((paragraf, i) => (
                    <p key={i}>{paragraf}</p>
                  ))}
                </div>
                {madde.muhasebeciNotu && (
                  <p className="mt-3 rounded-md border border-warning-300 bg-warning-50 p-3 text-base text-warning-800">
                    <strong>Not:</strong> {MUHASEBECI_NOTU}
                  </p>
                )}
                {madde.ilgili.length > 0 && (
                  <div className="mt-3 text-base">
                    <span className="text-ink-600">İlgili sayfa: </span>
                    {madde.ilgili.map((s, i) => (
                      <span key={s.yol}>
                        {i > 0 && ', '}
                        <Link href={s.yol} className="font-medium text-brand-700 underline-offset-2 hover:underline">
                          {s.etiket}
                        </Link>
                      </span>
                    ))}
                  </div>
                )}
              </details>
            </li>
          ))}
        </ul>
      )}

      <Card baslik="Cevabı bulamadınız mı?" aciklama="Destek talebi oluşturun. Talebiniz bulunduğunuz sayfa bilgisiyle birlikte ekibe iletilir.">
        <Button onClick={() => router.push('/yardim/talepler?yeni=1')}>Destek talebi oluştur</Button>
      </Card>
    </div>
  );
}
