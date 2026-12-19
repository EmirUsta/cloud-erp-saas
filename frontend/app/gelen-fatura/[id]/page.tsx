'use client';

import { Suspense, useEffect, useState, useSyncExternalStore } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { apiCall, apiJson, hasSession, isTenantView } from '@/lib/api';
import { kurMetin, paraMetin } from '@/lib/fatura';
import { tarihMetin } from '@/lib/bicim';
import {
  AktarYanit,
  GELEN_DURUM_ETIKET,
  OnizlemeIcerik,
  OnizlemeSatir,
  StokUrun,
  gelenHataBilgisi,
  ilkSecimler,
  kdvEtiketi,
  miktarMetin,
  oneriEtiketi,
} from '@/lib/gelenFatura';

const girdi =
  'w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent';

const sessizAbonelik = () => () => {};

function useTenantGorunumu(): boolean {
  return useSyncExternalStore(sessizAbonelik, isTenantView, () => false);
}

function GelenFaturaOnizleme() {
  const router = useRouter();
  const tenantView = useTenantGorunumu();
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [icerik, setIcerik] = useState<OnizlemeIcerik | null>(null);
  const [urunler, setUrunler] = useState<StokUrun[]>([]);
  const [secimler, setSecimler] = useState<Record<number, string>>({});
  const [yeniOnay, setYeniOnay] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    let iptal = false;
    async function yukle() {
      try {
        setIsLoading(true);
        setError('');
        const response = await apiCall(`/api/gelen-fatura/${id}`);
        if (!response.ok) {
          const bilgi = await gelenHataBilgisi(response, 'Gelen fatura yüklenemedi');
          throw new Error(bilgi.mesaj);
        }
        const veri = (await response.json()) as OnizlemeIcerik;
        const stok = await apiJson<StokUrun[]>('/api/stok');
        if (iptal) return;
        setIcerik(veri);
        setSecimler(ilkSecimler(veri.satirlar));
        setUrunler(stok.filter((u) => u.aktif));
      } catch (err) {
        if (!iptal) setError(err instanceof Error ? err.message : 'Gelen fatura yüklenemedi');
      } finally {
        if (!iptal) setIsLoading(false);
      }
    }
    yukle();
    return () => {
      iptal = true;
    };
  }, [id, router]);

  const yeniTedarikciEngeli = icerik?.tedarikci.yeni === true && !yeniOnay;

  async function handleAktar() {
    if (!icerik) return;
    setIsBusy(true);
    setError('');
    try {
      const govde = {
        yeni_tedarikci_onay: yeniOnay,
        satirlar: icerik.satirlar.map((s: OnizlemeSatir) => ({
          sira: s.sira,
          urun_id: secimler[s.sira] ? secimler[s.sira] : null,
        })),
      };
      const response = await apiCall(`/api/gelen-fatura/${icerik.gelen_fatura_id}/aktar`, {
        method: 'POST',
        body: JSON.stringify(govde),
      });
      if (!response.ok) {
        const bilgi = await gelenHataBilgisi(response, 'Taslağa aktarılamadı');
        throw new Error(bilgi.mesaj);
      }
      const yanit = (await response.json()) as AktarYanit;
      router.push(`/fatura/${yanit.fatura_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Taslağa aktarılamadı');
      setIsBusy(false);
    }
  }

  if (isLoading) {
    return (
      <div className="w-full">
        <div className="p-8 text-center text-gray-500">Yükleniyor...</div>
      </div>
    );
  }

  if (!icerik) {
    return (
      <div className="w-full">
        <div className="max-w-4xl mx-auto px-4 py-8">
          <div className="p-4 bg-red-50 border border-red-200 rounded-lg text-red-700">
            {error || 'Gelen fatura bulunamadı'}
          </div>
          <Link href="/gelen-fatura" className="mt-4 inline-block text-blue-600 hover:underline">
            Gelen faturalara dön
          </Link>
        </div>
      </div>
    );
  }

  const aktarildi = icerik.durum !== 'onizleme';
  const pb = icerik.para_birimi;

  return (
    <div className="w-full">
      <div className="max-w-7xl mx-auto px-4 py-8">
        <div className="mb-4">
          <Link href="/gelen-fatura" className="text-blue-600 hover:underline">
            ← Gelen faturalar
          </Link>
        </div>
        <div className="flex flex-wrap justify-between items-start gap-4 mb-6">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-ink-900 sm:text-3xl">Gelen Fatura Önizleme</h1>
            <p className="mt-1 text-gray-600">
              {icerik.fatura_no} · {tarihMetin(icerik.tarih)} · {icerik.satici.unvan}
            </p>
          </div>
          <span className="px-3 py-1 rounded bg-gray-200 text-gray-800 text-sm font-medium">
            {GELEN_DURUM_ETIKET[icerik.durum] ?? icerik.durum}
          </span>
        </div>

        {error && (
          <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg text-red-700">{error}</div>
        )}

        {aktarildi && icerik.fatura_id && (
          <div className="mb-6 p-4 bg-green-50 border border-green-200 rounded-lg text-green-800">
            Bu fatura taslağa aktarılmış.{' '}
            <Link href={`/fatura/${icerik.fatura_id}`} className="underline font-medium">
              Taslağı aç
            </Link>
          </div>
        )}

        <div className="grid gap-6 md:grid-cols-2 mb-6">
          <div className="bg-white rounded-lg shadow p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-3">Tedarikçi</h2>
            <dl className="text-sm space-y-1">
              <div>
                <dt className="inline text-gray-500">Unvan: </dt>
                <dd className="inline">{icerik.satici.unvan}</dd>
              </div>
              <div>
                <dt className="inline text-gray-500">VKN/TCKN: </dt>
                <dd className="inline">{icerik.satici.vkn}</dd>
              </div>
              {icerik.satici.vergi_dairesi && (
                <div>
                  <dt className="inline text-gray-500">Vergi dairesi: </dt>
                  <dd className="inline">{icerik.satici.vergi_dairesi}</dd>
                </div>
              )}
              {icerik.satici.adres && (
                <div>
                  <dt className="inline text-gray-500">Adres: </dt>
                  <dd className="inline">
                    {[icerik.satici.adres, icerik.satici.ilce, icerik.satici.il].filter(Boolean).join(', ')}
                  </dd>
                </div>
              )}
            </dl>
            <div className="mt-4">
              {icerik.tedarikci.yeni ? (
                <div className="p-3 bg-amber-50 border border-amber-200 rounded text-amber-900 text-sm">
                  <p>Bu VKN ile kayıtlı cari yok. Onaylarsanız tedarikçi kartı oluşturulacak.</p>
                  {!aktarildi && (
                    <label className="mt-2 flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={yeniOnay}
                        onChange={(e) => setYeniOnay(e.target.checked)}
                        disabled={tenantView}
                      />
                      Yeni tedarikçi kartı oluşturulsun
                    </label>
                  )}
                </div>
              ) : (
                <div className="p-3 bg-green-50 border border-green-200 rounded text-green-800 text-sm">
                  Mevcut cari kullanılacak: {icerik.tedarikci.unvan}
                </div>
              )}
            </div>
          </div>

          <div className="bg-white rounded-lg shadow p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-3">Belge</h2>
            <dl className="text-sm space-y-1">
              <div>
                <dt className="inline text-gray-500">Fatura no: </dt>
                <dd className="inline">{icerik.fatura_no}</dd>
              </div>
              <div>
                <dt className="inline text-gray-500">Tarih: </dt>
                <dd className="inline">{tarihMetin(icerik.tarih)}</dd>
              </div>
              <div>
                <dt className="inline text-gray-500">Profil / tip: </dt>
                <dd className="inline">
                  {icerik.profil} / {icerik.tip}
                </dd>
              </div>
              <div>
                <dt className="inline text-gray-500">Para birimi: </dt>
                <dd className="inline">
                  {pb}
                  {icerik.kur ? ` (kur ${kurMetin(icerik.kur)} TL)` : ''}
                </dd>
              </div>
              <div>
                <dt className="inline text-gray-500">ETTN: </dt>
                <dd className="inline break-all">{icerik.ettn}</dd>
              </div>
            </dl>
          </div>
        </div>

        {icerik.uyarilar.length > 0 && (
          <div className="mb-6 p-4 bg-amber-50 border border-amber-200 rounded-lg text-amber-900 text-sm">
            <ul className="list-disc pl-5 space-y-1">
              {icerik.uyarilar.map((u, i) => (
                <li key={i}>{u}</li>
              ))}
            </ul>
          </div>
        )}

        <div className="bg-white rounded-lg shadow overflow-hidden mb-6">
          <div className="px-6 py-4 border-b border-gray-200 font-semibold text-gray-900">
            Kalemler ve ürün eşlemesi
          </div>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead className="bg-gray-50 border-b border-gray-200">
                <tr>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-gray-900">Kalem</th>
                  <th className="px-4 py-3 text-right text-sm font-semibold text-gray-900">Miktar</th>
                  <th className="px-4 py-3 text-right text-sm font-semibold text-gray-900">Birim fiyat</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-gray-900">Vergi</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-gray-900">Ürün</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {icerik.satirlar.map((satir) => {
                  const secili = secimler[satir.sira] ?? '';
                  return (
                    <tr key={satir.sira} className="align-top">
                      <td className="px-4 py-3 text-sm">
                        <div className="font-medium text-gray-900">{satir.ad}</div>
                        {satir.satici_kodu && (
                          <div className="text-xs text-gray-500">Satıcı kodu: {satir.satici_kodu}</div>
                        )}
                        {satir.iskonto_tutar && (
                          <div className="text-xs text-gray-500">İskonto: {paraMetin(satir.iskonto_tutar)}</div>
                        )}
                      </td>
                      <td className="px-4 py-3 text-sm text-right whitespace-nowrap">
                        {miktarMetin(satir.miktar)} {satir.birim_kodu}
                      </td>
                      <td className="px-4 py-3 text-sm text-right whitespace-nowrap">
                        {paraMetin(satir.birim_fiyat)} {pb}
                      </td>
                      <td className="px-4 py-3 text-sm">{kdvEtiketi(satir)}</td>
                      <td className="px-4 py-3 text-sm min-w-[260px]">
                        <select
                          aria-label={`Satır ${satir.sira} ürün`}
                          value={secili}
                          disabled={aktarildi || tenantView}
                          onChange={(e) =>
                            setSecimler((prev) => ({ ...prev, [satir.sira]: e.target.value }))
                          }
                          className={girdi}
                        >
                          <option value="">Eşleme yok (hizmet/masraf)</option>
                          {urunler.map((u) => (
                            <option key={u.id} value={u.id}>
                              {u.kod} · {u.ad}
                            </option>
                          ))}
                        </select>
                        <div className="mt-1 text-xs">
                          {satir.oneri && secili === satir.oneri.urun_id ? (
                            <span
                              className={`px-2 py-0.5 rounded ${
                                satir.oneri.kaynak === 'hafiza'
                                  ? 'bg-blue-100 text-blue-800'
                                  : 'bg-gray-100 text-gray-700'
                              }`}
                            >
                              {oneriEtiketi(satir.oneri)}
                            </span>
                          ) : (
                            <span className="text-gray-500">
                              {satir.oneri ? `Öneri: ${satir.oneri.kod} · ${satir.oneri.ad}` : 'Öneri yok'}
                            </span>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="grid gap-6 md:grid-cols-2 mb-8">
          <div className="bg-white rounded-lg shadow p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-3">Toplamlar (XML)</h2>
            <dl className="text-sm space-y-1">
              <div className="flex justify-between">
                <dt className="text-gray-500">Mal/hizmet toplamı</dt>
                <dd>{paraMetin(icerik.toplam.matrah)} {pb}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">KDV</dt>
                <dd>{paraMetin(icerik.toplam.kdv)} {pb}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Tevkifat</dt>
                <dd>{paraMetin(icerik.toplam.tevkifat)} {pb}</dd>
              </div>
              <div className="flex justify-between font-semibold">
                <dt>Ödenecek</dt>
                <dd>{paraMetin(icerik.toplam.odenecek)} {pb}</dd>
              </div>
            </dl>
          </div>

          <div
            className={`rounded-lg shadow p-6 ${
              icerik.mutabakat.uyari ? 'bg-amber-50 border border-amber-300' : 'bg-white'
            }`}
          >
            <h2 className="text-lg font-semibold text-gray-900 mb-3">Mutabakat</h2>
            <dl className="text-sm space-y-1">
              <div className="flex justify-between">
                <dt className="text-gray-500">XML ödenecek tutar</dt>
                <dd>{paraMetin(icerik.mutabakat.odenecek_tutar)} {pb}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Taslak genel toplam</dt>
                <dd>{paraMetin(icerik.mutabakat.taslak_genel_toplam)} {pb}</dd>
              </div>
              <div className="flex justify-between font-semibold">
                <dt>Fark</dt>
                <dd>{paraMetin(icerik.mutabakat.fark)} {pb}</dd>
              </div>
            </dl>
            {icerik.mutabakat.uyari ? (
              <p className="mt-3 text-sm text-amber-900">
                Uyarı: {icerik.mutabakat.mesaj ?? 'Toplamlar farklı'}. Taslağa yine de aktarabilirsiniz.
              </p>
            ) : (
              <p className="mt-3 text-sm text-green-700">Toplamlar eşleşiyor.</p>
            )}
          </div>
        </div>

        {!aktarildi && (
          <div className="flex justify-end gap-3">
            <Link
              href="/gelen-fatura"
              className="px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-100"
            >
              Vazgeç
            </Link>
            <button
              type="button"
              onClick={handleAktar}
              disabled={isBusy || tenantView || yeniTedarikciEngeli}
              className="px-4 py-2 bg-blue-600 text-white font-medium rounded-lg hover:bg-blue-700 transition-colors disabled:bg-gray-400"
            >
              {isBusy ? 'Aktarılıyor...' : 'Taslağa aktar'}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

export default function GelenFaturaOnizlemePage() {
  return (
    <Suspense fallback={<div className="p-8 text-center text-gray-500">Yükleniyor...</div>}>
      <GelenFaturaOnizleme />
    </Suspense>
  );
}
