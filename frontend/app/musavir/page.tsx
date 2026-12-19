'use client';

import { useCallback, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  OzetFirma,
  TenantToken,
  clearMusavirTokens,
  clearTenantView,
  musavirFetch,
  musavirJson,
  musavirOturumVar,
  musavirOturumuHazirla,
  davetKabuluKod,
  para,
} from '@/lib/musavir';
import { dogrulamaHatasiCevir, istekHatasi, SUNUCU_HATASI } from '@/lib/hesap';
import { useYukleme } from '@/lib/useYukleme';

export default function MusavirPanelPage() {
  const router = useRouter();
  const [kod, setKod] = useState('');
  const [firmalar, setFirmalar] = useState<OzetFirma[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState<string | null>(null);
  const [davetKoduBusy, setDavetKoduBusy] = useState(false);
  const [emailDogrulandi, setEmailDogrulandi] = useState<boolean | null>(null);
  const [dogrulamaBusy, setDogrulamaBusy] = useState(false);
  const [dogrulamaMesaj, setDogrulamaMesaj] = useState('');

  const load = useCallback(async () => {
    try {
      const o = await musavirJson<OzetFirma[]>('/api/musavir/ozet');
      setError('');
      setFirmalar(o);
    } catch (err) {
      setError(err instanceof Error ? dogrulamaHatasiCevir(err.message) : 'Veriler yüklenemedi');
    } finally {
      setLoading(false);
    }
  }, []);

  const girisKontrolYukle = useCallback(async () => {
    clearTenantView();
    if (!musavirOturumVar() || !(await musavirOturumuHazirla())) {
      router.push('/musavir/login');
      return;
    }
    load();
    musavirJson<{ email_verified: boolean }>('/api/musavir/me')
      .then((m) => setEmailDogrulandi(m.email_verified))
      .catch(() => setEmailDogrulandi(null));
  }, [router, load]);

  useYukleme(girisKontrolYukle);

  async function dogrulamaGonder() {
    setDogrulamaBusy(true);
    setDogrulamaMesaj('');
    try {
      const res = await musavirFetch('/api/musavir/auth/verify-email/request', { method: 'POST' });
      if (res.status === 202) {
        setDogrulamaMesaj('Doğrulama e-postası gönderildi. Gelen kutunuzu kontrol edin.');
      } else {
        setDogrulamaMesaj(await istekHatasi(res, 'Doğrulama e-postası gönderilemedi'));
      }
    } catch {
      setDogrulamaMesaj(SUNUCU_HATASI);
    } finally {
      setDogrulamaBusy(false);
    }
  }

  async function kodIleEkle() {
    if (!kod.trim()) return;
    setError('');
    setDavetKoduBusy(true);
    try {
      await davetKabuluKod(kod);
      setKod('');
      await load();
    } catch (err) {
      setError(err instanceof Error ? dogrulamaHatasiCevir(err.message) : 'Davet kabul edilemedi');
    } finally {
      setDavetKoduBusy(false);
    }
  }

  async function girisYap(f: OzetFirma) {
    setBusy(f.tenant_id);
    try {
      const t = await musavirJson<TenantToken>(`/api/musavir/firmalar/${f.tenant_id}/token`, {
        method: 'POST',
      });
      sessionStorage.setItem('tenant_view_token', t.access_token);
      sessionStorage.setItem('tenant_view_firma', f.ad);
      router.push('/cariler');
    } catch (err) {
      const errMsg = err instanceof Error ? dogrulamaHatasiCevir(err.message) : 'Firmaya girilemedi';
      if (errMsg.includes('Access revoked')) {
        setError('Bu firmaya erişiminiz kaldırıldı');
        setTimeout(() => load(), 1500);
      } else {
        setError(errMsg);
      }
      setBusy(null);
    }
  }

  function cikis() {
    clearMusavirTokens();
    router.push('/musavir/login');
  }

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white shadow-md border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 py-4 flex justify-between items-center">
          <div className="flex items-center space-x-8">
            <h1 className="text-xl font-bold text-gray-900">Müşavir Paneli</h1>
            <nav aria-label="Müşavir menüsü">
              <Link href="/musavir" className="font-medium text-blue-600">
                Panel
              </Link>
            </nav>
          </div>
          <button
            onClick={cikis}
            className="px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 font-medium"
          >
            Çıkış
          </button>
        </div>
      </header>
      <main className="max-w-7xl mx-auto px-4 py-8 space-y-8">
        {emailDogrulandi === false && (
          <div role="alert" className="p-4 bg-yellow-50 border border-yellow-300 rounded-lg text-yellow-900 text-sm space-y-3">
            <p className="font-medium">E-posta adresiniz henüz doğrulanmadı. Firma erişimi için e-postanızı doğrulayın.</p>
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={dogrulamaGonder}
                disabled={dogrulamaBusy}
                className="px-4 py-2 bg-yellow-600 text-white rounded-lg hover:bg-yellow-700 disabled:bg-gray-400 font-medium"
              >
                {dogrulamaBusy ? 'Gönderiliyor...' : 'Doğrulama e-postasını tekrar gönder'}
              </button>
              {dogrulamaMesaj && <span role="status">{dogrulamaMesaj}</span>}
            </div>
          </div>
        )}
        {error && (
          <div role="alert" className="p-3 bg-red-50 border border-red-200 rounded text-red-700 text-sm">
            {error}
          </div>
        )}
        {loading ? (
          <p className="text-gray-600">Yükleniyor...</p>
        ) : (
          <>
            <section aria-labelledby="davet-kodu-baslik">
              <h2 id="davet-kodu-baslik" className="text-lg font-semibold text-gray-900 mb-3">
                Davet Kodu ile Firma Ekle
              </h2>
              <div className="bg-white rounded-lg shadow p-4 flex gap-3 items-end">
                <div className="flex-1">
                  <label htmlFor="davet-kodu-input" className="block text-sm font-medium text-gray-700 mb-2">
                    Davet kodu
                  </label>
                  <input
                    id="davet-kodu-input"
                    type="text"
                    value={kod}
                    onChange={(e) => setKod(e.target.value.trim())}
                    disabled={davetKoduBusy}
                    placeholder="Kodu buraya yapıştırın"
                    className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                  />
                </div>
                <button
                  onClick={kodIleEkle}
                  disabled={davetKoduBusy || !kod.trim()}
                  className="px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:bg-gray-400 font-medium"
                >
                  Kabul Et
                </button>
              </div>
            </section>

            <section aria-labelledby="firmalar-baslik">
              <h2 id="firmalar-baslik" className="text-lg font-semibold text-gray-900 mb-3">
                Firmalar
              </h2>
              {firmalar.length === 0 ? (
                <p className="text-gray-500 text-sm">Henüz erişiminiz olan firma yok.</p>
              ) : (
                <div className="bg-white rounded-lg shadow overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="bg-gray-100 text-gray-700">
                      <tr>
                        <th scope="col" className="text-left px-4 py-3">Firma</th>
                        <th scope="col" className="text-right px-4 py-3">Cari Bakiye Toplamı</th>
                        <th scope="col" className="text-right px-4 py-3">Taslak Fatura</th>
                        <th scope="col" className="text-right px-4 py-3">Bu Ay Onaylı Satış Matrahı</th>
                        <th scope="col" className="px-4 py-3"><span className="sr-only">İşlem</span></th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-200">
                      {firmalar.map((f) => (
                        <tr key={f.tenant_id}>
                          <td className="px-4 py-3">
                            <div className="font-medium text-gray-900">{f.ad}</div>
                            <div className="text-xs text-gray-500">{f.slug}</div>
                            {f.hata && (
                              <div className="mt-1 text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded px-2 py-1">
                                Uyarı: {f.hata}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-3 text-right">{para(f.cari_bakiye)}</td>
                          <td className="px-4 py-3 text-right">{f.taslak_fatura_sayisi ?? '-'}</td>
                          <td className="px-4 py-3 text-right">{para(f.ay_onayli_satis_matrah)}</td>
                          <td className="px-4 py-3 text-right">
                            <button
                              onClick={() => girisYap(f)}
                              disabled={busy === f.tenant_id}
                              className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-400 font-medium"
                            >
                              Firmaya Gir
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
