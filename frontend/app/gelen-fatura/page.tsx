'use client';

import { FormEvent, Suspense, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { apiCall, hasSession, isTenantView } from '@/lib/api';
import { paraMetin } from '@/lib/fatura';
import { tarihMetin } from '@/lib/bicim';
import {
  GELEN_DURUM_ETIKET,
  GELEN_DURUM_RENK,
  GelenFaturaOzet,
  OnizlemeSonuc,
  OnizlemeYanit,
  YUKLEME_UZANTILARI,
  dosyaUygunMu,
  gelenHataBilgisi,
} from '@/lib/gelenFatura';

const girdi =
  'w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent';

const SONUC_RENK: Record<OnizlemeSonuc['durum'], string> = {
  onizleme: 'bg-yellow-100 text-yellow-800',
  mukerrer: 'bg-gray-200 text-gray-700',
  hata: 'bg-red-100 text-red-700',
};

const SONUC_ETIKET: Record<OnizlemeSonuc['durum'], string> = {
  onizleme: 'Önizleme hazır',
  mukerrer: 'Zaten içe aktarılmış',
  hata: 'Hata',
};

const sessizAbonelik = () => () => {};

function useTenantGorunumu(): boolean {
  return useSyncExternalStore(sessizAbonelik, isTenantView, () => false);
}

function GelenFaturaListesi() {
  const router = useRouter();
  const tenantView = useTenantGorunumu();
  const dosyaRef = useRef<HTMLInputElement>(null);
  const [liste, setListe] = useState<GelenFaturaOzet[]>([]);
  const [durum, setDurum] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const [dosya, setDosya] = useState<File | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [sonuclar, setSonuclar] = useState<OnizlemeSonuc[] | null>(null);
  const [uploadHata, setUploadHata] = useState('');
  const [mevcutId, setMevcutId] = useState<string | null>(null);

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
  }, [router]);

  useEffect(() => {
    if (!hasSession()) return;
    let iptal = false;
    async function yukle() {
      try {
        setIsLoading(true);
        setError('');
        const sorgu = durum ? `?durum=${durum}` : '';
        const response = await apiCall(`/api/gelen-fatura${sorgu}`);
        if (!response.ok) {
          const bilgi = await gelenHataBilgisi(response, 'Gelen faturalar yüklenemedi');
          throw new Error(bilgi.mesaj);
        }
        const data = (await response.json()) as GelenFaturaOzet[];
        if (!iptal) setListe(data);
      } catch (err) {
        if (!iptal) setError(err instanceof Error ? err.message : 'Gelen faturalar yüklenemedi');
      } finally {
        if (!iptal) setIsLoading(false);
      }
    }
    yukle();
    return () => {
      iptal = true;
    };
  }, [durum]);

  async function handleYukle(e: FormEvent) {
    e.preventDefault();
    setUploadHata('');
    setMevcutId(null);
    setSonuclar(null);
    if (!dosya) {
      setUploadHata('Önce bir XML veya ZIP dosyası seçin');
      return;
    }
    if (!dosyaUygunMu(dosya.name)) {
      setUploadHata('Yalnızca .xml veya .zip dosyası yüklenebilir');
      return;
    }
    setIsUploading(true);
    try {
      const form = new FormData();
      form.append('dosya', dosya);
      const response = await apiCall('/api/gelen-fatura/onizle', { method: 'POST', body: form });
      if (!response.ok) {
        const bilgi = await gelenHataBilgisi(response, 'Dosya önizlenemedi');
        setUploadHata(bilgi.mesaj);
        setMevcutId(bilgi.gelenFaturaId);
        return;
      }
      const data = (await response.json()) as OnizlemeYanit;
      const tek = data.sonuclar.length === 1 ? data.sonuclar[0] : null;
      if (tek && tek.durum === 'onizleme' && tek.gelen_fatura_id) {
        router.push(`/gelen-fatura/${tek.gelen_fatura_id}`);
        return;
      }
      setSonuclar(data.sonuclar);
      setDosya(null);
      if (dosyaRef.current) dosyaRef.current.value = '';
      const sorgu = durum ? `?durum=${durum}` : '';
      const liste2 = await apiCall(`/api/gelen-fatura${sorgu}`);
      if (liste2.ok) setListe((await liste2.json()) as GelenFaturaOzet[]);
    } catch (err) {
      setUploadHata(err instanceof Error ? err.message : 'Dosya önizlenemedi');
    } finally {
      setIsUploading(false);
    }
  }

  return (
    <div className="w-full">
      <div className="max-w-7xl mx-auto px-4 py-8">
        <div className="flex flex-wrap justify-between items-center gap-4 mb-8">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-ink-900 sm:text-3xl">Gelen Faturalar</h1>
            <p className="mt-2 text-gray-600">
              Tedarikçinizden gelen UBL-TR e-Fatura XML dosyasını (veya birden çok XML içeren ZIP) yükleyin.
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg text-red-700">{error}</div>
        )}

        {!tenantView && (
          <form
            onSubmit={handleYukle}
            className="mb-8 bg-white rounded-lg shadow p-6 flex flex-wrap items-end gap-4"
          >
            <div className="flex-1 min-w-[260px]">
              <label htmlFor="dosya" className="block text-sm font-medium text-gray-700 mb-1">
                Fatura dosyası (XML veya ZIP, en fazla 5 MB)
              </label>
              <input
                id="dosya"
                ref={dosyaRef}
                type="file"
                accept={YUKLEME_UZANTILARI}
                onChange={(e) => setDosya(e.target.files?.[0] ?? null)}
                className={girdi}
              />
            </div>
            <button
              type="submit"
              disabled={isUploading || !dosya}
              className="px-4 py-2 bg-blue-600 text-white font-medium rounded-lg hover:bg-blue-700 transition-colors disabled:bg-gray-400"
            >
              {isUploading ? 'Yükleniyor...' : 'Önizle'}
            </button>
          </form>
        )}

        {uploadHata && (
          <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg text-red-700">
            <p>{uploadHata}</p>
            {mevcutId && (
              <Link href={`/gelen-fatura/${mevcutId}`} className="text-blue-600 hover:underline">
                Mevcut kayda git
              </Link>
            )}
          </div>
        )}

        {sonuclar && (
          <div className="mb-8 bg-white rounded-lg shadow overflow-hidden">
            <div className="px-6 py-4 border-b border-gray-200 font-semibold text-gray-900">
              ZIP içeriği sonuçları
            </div>
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead className="bg-gray-50 border-b border-gray-200">
                  <tr>
                    <th className="px-6 py-3 text-left text-sm font-semibold text-gray-900">Dosya</th>
                    <th className="px-6 py-3 text-left text-sm font-semibold text-gray-900">Durum</th>
                    <th className="px-6 py-3 text-left text-sm font-semibold text-gray-900">Ayrıntı</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-200">
                  {sonuclar.map((s, i) => (
                    <tr key={`${s.dosya}-${i}`}>
                      <td className="px-6 py-4 text-sm">{s.dosya}</td>
                      <td className="px-6 py-4 text-sm">
                        <span className={`px-2 py-1 rounded text-xs font-medium ${SONUC_RENK[s.durum]}`}>
                          {SONUC_ETIKET[s.durum]}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-sm">
                        {s.durum === 'onizleme' && s.gelen_fatura_id ? (
                          <Link href={`/gelen-fatura/${s.gelen_fatura_id}`} className="text-blue-600 hover:underline">
                            Önizlemeyi aç
                          </Link>
                        ) : (
                          <span className="text-gray-700">{s.hata ?? ''}</span>
                        )}
                        {s.durum === 'mukerrer' && s.gelen_fatura_id && (
                          <Link
                            href={`/gelen-fatura/${s.gelen_fatura_id}`}
                            className="ml-3 text-blue-600 hover:underline"
                          >
                            Kayda git
                          </Link>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        <div className="bg-white rounded-lg shadow overflow-hidden">
          <div className="px-6 py-4 border-b border-gray-200 flex flex-wrap gap-4 items-center">
            <label htmlFor="durum" className="text-sm font-medium text-gray-700">
              Durum
            </label>
            <select
              id="durum"
              value={durum}
              onChange={(e) => setDurum(e.target.value)}
              className="px-3 py-2 border border-gray-300 rounded-lg"
            >
              <option value="">Tümü</option>
              <option value="onizleme">Önizleme</option>
              <option value="aktarildi">Taslağa aktarıldı</option>
            </select>
          </div>

          {isLoading ? (
            <div className="p-8 text-center text-gray-500">Yükleniyor...</div>
          ) : liste.length === 0 ? (
            <div className="p-8 text-center text-gray-500">Henüz gelen fatura yok.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead className="bg-gray-50 border-b border-gray-200">
                  <tr>
                    <th className="px-6 py-3 text-left text-sm font-semibold text-gray-900">Fatura No</th>
                    <th className="px-6 py-3 text-left text-sm font-semibold text-gray-900">Tarih</th>
                    <th className="px-6 py-3 text-left text-sm font-semibold text-gray-900">Tedarikçi</th>
                    <th className="px-6 py-3 text-right text-sm font-semibold text-gray-900">Ödenecek</th>
                    <th className="px-6 py-3 text-left text-sm font-semibold text-gray-900">Durum</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-200">
                  {liste.map((f) => (
                    <tr key={f.id} className="hover:bg-gray-50">
                      <td className="px-6 py-4 text-sm">
                        <Link href={`/gelen-fatura/${f.id}`} className="text-blue-600 hover:underline">
                          {f.fatura_no}
                        </Link>
                      </td>
                      <td className="px-6 py-4 text-sm">{tarihMetin(f.tarih)}</td>
                      <td className="px-6 py-4 text-sm">
                        <div>{f.satici_unvan}</div>
                        <div className="text-xs text-gray-500">VKN/TCKN {f.satici_vkn}</div>
                      </td>
                      <td className="px-6 py-4 text-sm text-right">
                        {paraMetin(f.odenecek_tutar)} {f.para_birimi}
                      </td>
                      <td className="px-6 py-4 text-sm">
                        <span className={`px-2 py-1 rounded text-xs font-medium ${GELEN_DURUM_RENK[f.durum] ?? ''}`}>
                          {GELEN_DURUM_ETIKET[f.durum] ?? f.durum}
                        </span>
                        {f.fatura_id && (
                          <Link href={`/fatura/${f.fatura_id}`} className="ml-3 text-blue-600 hover:underline">
                            Faturaya git
                          </Link>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function GelenFaturaPage() {
  return (
    <Suspense fallback={<div className="p-8 text-center text-gray-500">Yükleniyor...</div>}>
      <GelenFaturaListesi />
    </Suspense>
  );
}
