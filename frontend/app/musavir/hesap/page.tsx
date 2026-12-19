'use client';

import { FormEvent, useCallback, useState } from 'react';
import Link from 'next/link';
import { musavirFetch, saveMusavirTokens } from '@/lib/musavir';
import { istekHatasi, parolaKontrol, PAROLA_MAX, PAROLA_MIN, SUNUCU_HATASI } from '@/lib/hesap';
import { useYukleme } from '@/lib/useYukleme';
import IkiAsamaliBolumu from '@/components/IkiAsamaliBolumu';

interface MusavirHesap {
  email: string;
  ad: string;
  email_verified: boolean;
  iki_asamali_aktif: boolean;
}

export default function MusavirHesapPage() {
  const [hesap, setHesap] = useState<MusavirHesap | null>(null);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [loadError, setLoadError] = useState('');

  const [dogrulamaBusy, setDogrulamaBusy] = useState(false);
  const [dogrulamaMesaj, setDogrulamaMesaj] = useState('');
  const [dogrulamaHata, setDogrulamaHata] = useState('');

  const [eski, setEski] = useState('');
  const [yeni, setYeni] = useState('');
  const [tekrar, setTekrar] = useState('');
  const [sifreBusy, setSifreBusy] = useState(false);
  const [sifreMesaj, setSifreMesaj] = useState('');
  const [sifreHata, setSifreHata] = useState('');

  const yukle = useCallback(async () => {
    try {
      const res = await musavirFetch('/api/musavir/me');
      setLoadError('');
      if (!res.ok) {
        setLoadError(await istekHatasi(res, 'Hesap bilgileri yüklenemedi'));
        return;
      }
      setHesap(await res.json());
    } catch {
      setLoadError(SUNUCU_HATASI);
    } finally {
      setYukleniyor(false);
    }
  }, []);

  useYukleme(yukle);

  async function tekrarGonder() {
    setDogrulamaBusy(true);
    setDogrulamaMesaj('');
    setDogrulamaHata('');
    try {
      const res = await musavirFetch('/api/musavir/auth/verify-email/request', { method: 'POST' });
      if (res.status === 202) {
        setDogrulamaMesaj('Doğrulama e-postası gönderildi. Gelen kutunuzu kontrol edin.');
      } else {
        setDogrulamaHata(await istekHatasi(res, 'Doğrulama e-postası gönderilemedi'));
      }
    } catch {
      setDogrulamaHata(SUNUCU_HATASI);
    } finally {
      setDogrulamaBusy(false);
    }
  }

  async function sifreDegistir(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSifreMesaj('');
    setSifreHata('');
    const hata = parolaKontrol(yeni, tekrar);
    if (hata) {
      setSifreHata(hata);
      return;
    }
    setSifreBusy(true);
    try {
      const res = await musavirFetch('/api/musavir/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({ old_password: eski, new_password: yeni }),
      });
      if (!res.ok) {
        setSifreHata(await istekHatasi(res, 'Şifre değiştirilemedi, lütfen tekrar deneyin'));
        return;
      }
      const data: { access_token: string } = await res.json();
      saveMusavirTokens(data.access_token);
      setEski('');
      setYeni('');
      setTekrar('');
      setSifreMesaj('Şifreniz değiştirildi. Diğer oturumlarınız kapatıldı.');
    } catch {
      setSifreHata(SUNUCU_HATASI);
    } finally {
      setSifreBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white shadow-md border-b border-gray-200">
        <div className="max-w-3xl mx-auto px-4 py-4 flex justify-between items-center">
          <h1 className="text-xl font-bold text-gray-900">Müşavir Hesap Ayarları</h1>
          <Link href="/musavir" className="text-sm text-blue-600 hover:underline">
            Panele dön
          </Link>
        </div>
      </header>

      <main className="max-w-3xl mx-auto px-4 py-8 space-y-8">
        {yukleniyor && <p className="text-gray-600">Yükleniyor...</p>}

        {loadError && (
          <div role="alert" className="p-3 bg-red-50 border border-red-200 rounded text-red-700 text-sm">
            {loadError}
          </div>
        )}

        {hesap && (
          <>
            <IkiAsamaliBolumu
              aktif={hesap.iki_asamali_aktif}
              onDegisti={yukle}
              istek={(yol, govde) =>
                musavirFetch(`/api/musavir/auth${yol}`, { method: 'POST', body: JSON.stringify(govde) })
              }
            />

            <section aria-labelledby="eposta-baslik" className="bg-white rounded-lg shadow p-6 space-y-4">
              <h2 id="eposta-baslik" className="text-lg font-semibold text-gray-900">E-posta Doğrulama</h2>
              <p className="text-sm text-gray-700">
                <span className="font-medium">{hesap.email}</span>
              </p>
              {hesap.email_verified ? (
                <p role="status" className="inline-block px-3 py-1 rounded-full bg-green-100 text-green-800 text-sm font-medium">
                  Doğrulandı
                </p>
              ) : (
                <div className="space-y-3">
                  <p role="status" className="inline-block px-3 py-1 rounded-full bg-amber-100 text-amber-800 text-sm font-medium">
                    Doğrulanmadı
                  </p>
                  <div>
                    <button
                      type="button"
                      onClick={tekrarGonder}
                      disabled={dogrulamaBusy}
                      className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-400 font-medium"
                    >
                      {dogrulamaBusy ? 'Gönderiliyor...' : 'Doğrulama e-postasını tekrar gönder'}
                    </button>
                  </div>
                </div>
              )}
              {dogrulamaMesaj && <p role="status" className="text-sm text-green-700">{dogrulamaMesaj}</p>}
              {dogrulamaHata && <p role="alert" className="text-sm text-red-700">{dogrulamaHata}</p>}
            </section>

            <section aria-labelledby="sifre-baslik" className="bg-white rounded-lg shadow p-6 space-y-4">
              <h2 id="sifre-baslik" className="text-lg font-semibold text-gray-900">Şifre Değiştir</h2>
              <form onSubmit={sifreDegistir} className="space-y-4">
                {sifreHata && (
                  <div role="alert" className="p-3 bg-red-50 border border-red-200 rounded text-red-700 text-sm">
                    {sifreHata}
                  </div>
                )}
                {sifreMesaj && (
                  <div role="status" className="p-3 bg-green-50 border border-green-200 rounded text-green-800 text-sm">
                    {sifreMesaj}
                  </div>
                )}

                <div>
                  <label htmlFor="eski-sifre" className="block text-sm font-medium text-gray-700 mb-2">
                    Mevcut Şifre
                  </label>
                  <input
                    id="eski-sifre"
                    type="password"
                    value={eski}
                    onChange={(e) => setEski(e.target.value)}
                    required
                    maxLength={256}
                    autoComplete="current-password"
                    disabled={sifreBusy}
                    className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                  />
                </div>

                <div>
                  <label htmlFor="yeni-sifre" className="block text-sm font-medium text-gray-700 mb-2">
                    Yeni Şifre
                  </label>
                  <input
                    id="yeni-sifre"
                    type="password"
                    value={yeni}
                    onChange={(e) => setYeni(e.target.value)}
                    required
                    minLength={PAROLA_MIN}
                    maxLength={PAROLA_MAX}
                    autoComplete="new-password"
                    disabled={sifreBusy}
                    className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                  />
                  <p className="text-xs text-gray-500 mt-1">En az {PAROLA_MIN} karakter</p>
                </div>

                <div>
                  <label htmlFor="tekrar-sifre" className="block text-sm font-medium text-gray-700 mb-2">
                    Yeni Şifre (Tekrar)
                  </label>
                  <input
                    id="tekrar-sifre"
                    type="password"
                    value={tekrar}
                    onChange={(e) => setTekrar(e.target.value)}
                    required
                    maxLength={PAROLA_MAX}
                    autoComplete="new-password"
                    disabled={sifreBusy}
                    className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                  />
                </div>

                <button
                  type="submit"
                  disabled={sifreBusy}
                  className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-400 font-medium"
                >
                  {sifreBusy ? 'Kaydediliyor...' : 'Şifreyi Değiştir'}
                </button>
              </form>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
