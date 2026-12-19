'use client';

import { FormEvent, useState } from 'react';
import { istekHatasi, SUNUCU_HATASI } from '@/lib/hesap';

export interface MfaKurulum {
  secret: string;
  otpauth_uri: string;
}

type Istek = (yol: string, govde: unknown) => Promise<Response>;

const DETAY_CEVIRI: Record<string, string> = {
  'Invalid verification code': 'Doğrulama kodu geçersiz',
  'Invalid current password': 'Mevcut şifre hatalı',
  'İki aşamalı doğrulama zaten açık': 'İki aşamalı doğrulama zaten açık',
  'İki aşamalı doğrulama açık değil': 'İki aşamalı doğrulama açık değil',
  'Önce kurulumu başlatın': 'Önce kurulumu başlatın',
};

async function hataMesaji(res: Response, fallback: string): Promise<string> {
  if (res.status === 429) return istekHatasi(res, fallback);
  const body = await res.json().catch(() => ({}));
  const detail = typeof body?.detail === 'string' ? body.detail : '';
  return DETAY_CEVIRI[detail] ?? fallback;
}

export default function IkiAsamaliBolumu({
  aktif,
  istek,
  onDegisti,
}: {
  aktif: boolean;
  istek: Istek;
  onDegisti: () => void;
}) {
  const [parola, setParola] = useState('');
  const [kod, setKod] = useState('');
  const [kurulum, setKurulum] = useState<MfaKurulum | null>(null);
  const [kurtarmaKodlari, setKurtarmaKodlari] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [hata, setHata] = useState('');
  const [mesaj, setMesaj] = useState('');

  async function kurulumBaslat(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setHata('');
    setMesaj('');
    setBusy(true);
    try {
      const res = await istek('/2fa/kurulum', { parola });
      if (!res.ok) {
        setHata(await hataMesaji(res, 'Kurulum başlatılamadı'));
        return;
      }
      setKurulum(await res.json());
      setParola('');
      setKod('');
    } catch {
      setHata(SUNUCU_HATASI);
    } finally {
      setBusy(false);
    }
  }

  async function etkinlestir(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setHata('');
    setBusy(true);
    try {
      const res = await istek('/2fa/etkinlestir', { kod });
      if (!res.ok) {
        setHata(await hataMesaji(res, 'Doğrulama kodu geçersiz'));
        return;
      }
      const data = await res.json();
      setKod('');
      setKurtarmaKodlari(data.kurtarma_kodlari);
    } catch {
      setHata(SUNUCU_HATASI);
    } finally {
      setBusy(false);
    }
  }

  function kurulumuBitir() {
    setKurulum(null);
    setKurtarmaKodlari(null);
    setMesaj('İki aşamalı doğrulama açıldı.');
    onDegisti();
  }

  async function kodlariKopyala() {
    if (!kurtarmaKodlari) return;
    try {
      await navigator.clipboard.writeText(kurtarmaKodlari.join('\n'));
      setMesaj('Kurtarma kodları panoya kopyalandı.');
    } catch {
      setHata('Kopyalanamadı, kodları elle kaydedin.');
    }
  }

  async function kapat(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setHata('');
    setMesaj('');
    setBusy(true);
    try {
      const res = await istek('/2fa/kapat', { parola, kod });
      if (!res.ok) {
        setHata(await hataMesaji(res, 'İki aşamalı doğrulama kapatılamadı'));
        return;
      }
      setParola('');
      setKod('');
      setMesaj('İki aşamalı doğrulama kapatıldı.');
      onDegisti();
    } catch {
      setHata(SUNUCU_HATASI);
    } finally {
      setBusy(false);
    }
  }

  const durumRozeti = aktif ? (
    <p role="status" className="inline-block px-3 py-1 rounded-full bg-green-100 text-green-800 text-sm font-medium">
      Açık
    </p>
  ) : (
    <p role="status" className="inline-block px-3 py-1 rounded-full bg-gray-100 text-gray-700 text-sm font-medium">
      Kapalı
    </p>
  );

  return (
    <section aria-labelledby="iki-asamali-baslik" className="bg-white rounded-lg shadow p-6 space-y-5">
      <div className="flex items-center justify-between gap-4">
        <h2 id="iki-asamali-baslik" className="text-lg font-semibold text-gray-900">İki Aşamalı Doğrulama</h2>
        {durumRozeti}
      </div>
      <p className="text-sm text-gray-600">
        Girişte parolanıza ek olarak authenticator uygulamanızdaki 6 haneli kod istenir.
      </p>

      {hata && <p role="alert" className="text-sm text-red-700">{hata}</p>}
      {mesaj && <p role="status" className="text-sm text-green-700">{mesaj}</p>}

      {!aktif && !kurulum && !kurtarmaKodlari && (
        <form onSubmit={kurulumBaslat} className="space-y-4 max-w-md">
          <div>
            <label htmlFor="mfa-kurulum-parola" className="block text-sm font-medium text-gray-700 mb-2">
              Parolanız
            </label>
            <input
              id="mfa-kurulum-parola"
              type="password"
              value={parola}
              onChange={(e) => setParola(e.target.value)}
              required
              maxLength={256}
              autoComplete="current-password"
              disabled={busy}
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-400 font-medium"
          >
            {busy ? 'Hazırlanıyor...' : 'Kurulumu başlat'}
          </button>
        </form>
      )}

      {!aktif && kurulum && !kurtarmaKodlari && (
        <div className="space-y-4">
          <ol className="list-decimal list-inside text-sm text-gray-700 space-y-1">
            <li>Authenticator uygulamanızda yeni bir hesap ekleyin (Google Authenticator, Microsoft Authenticator vb.).</li>
            <li>Aşağıdaki bağlantıyı uygulamaya aktarın ya da gizli anahtarı elle girin.</li>
            <li>Uygulamada görünen 6 haneli kodu aşağıya yazın.</li>
          </ol>
          <div>
            <label htmlFor="mfa-otpauth" className="block text-sm font-medium text-gray-700 mb-2">
              Kurulum bağlantısı (otpauth)
            </label>
            <input
              id="mfa-otpauth"
              readOnly
              value={kurulum.otpauth_uri}
              onFocus={(e) => e.currentTarget.select()}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg font-mono text-xs bg-gray-50"
            />
          </div>
          <div>
            <p className="text-sm font-medium text-gray-700 mb-1">Gizli anahtar</p>
            <code data-testid="mfa-secret" className="block px-3 py-2 bg-gray-100 rounded font-mono text-sm break-all">
              {kurulum.secret}
            </code>
          </div>
          <form onSubmit={etkinlestir} className="space-y-4 max-w-md">
            <div>
              <label htmlFor="mfa-etkinlestir-kod" className="block text-sm font-medium text-gray-700 mb-2">
                Doğrulama kodu
              </label>
              <input
                id="mfa-etkinlestir-kod"
                value={kod}
                onChange={(e) => setKod(e.target.value)}
                required
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                disabled={busy}
                className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 font-mono tracking-widest"
              />
            </div>
            <button
              type="submit"
              disabled={busy}
              className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-400 font-medium"
            >
              {busy ? 'Doğrulanıyor...' : 'Etkinleştir'}
            </button>
          </form>
        </div>
      )}

      {kurtarmaKodlari && (
        <div className="space-y-4">
          <div role="alert" className="p-3 bg-amber-50 border border-amber-200 rounded text-amber-800 text-sm">
            Bu kurtarma kodları yalnızca şimdi gösterilir. Her biri bir kez kullanılabilir; güvenli bir yere kaydedin.
          </div>
          <ol data-testid="mfa-kurtarma" className="grid grid-cols-2 gap-2 max-w-md font-mono text-sm">
            {kurtarmaKodlari.map((k) => (
              <li key={k} className="px-3 py-2 bg-gray-100 rounded">{k}</li>
            ))}
          </ol>
          <div className="flex gap-3">
            <button
              type="button"
              onClick={kodlariKopyala}
              className="px-4 py-2 border border-gray-300 rounded-lg hover:bg-gray-50 font-medium"
            >
              Kodları kopyala
            </button>
            <button
              type="button"
              onClick={kurulumuBitir}
              className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 font-medium"
            >
              Kaydettim
            </button>
          </div>
        </div>
      )}

      {aktif && (
        <form onSubmit={kapat} className="space-y-4 max-w-md">
          <p className="text-sm text-gray-600">
            Kapatmak için parolanızı ve authenticator kodunuzu ya da bir kurtarma kodunuzu girin.
          </p>
          <div>
            <label htmlFor="mfa-kapat-parola" className="block text-sm font-medium text-gray-700 mb-2">
              Parolanız
            </label>
            <input
              id="mfa-kapat-parola"
              type="password"
              value={parola}
              onChange={(e) => setParola(e.target.value)}
              required
              maxLength={256}
              autoComplete="current-password"
              disabled={busy}
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <div>
            <label htmlFor="mfa-kapat-kod" className="block text-sm font-medium text-gray-700 mb-2">
              Doğrulama kodu veya kurtarma kodu
            </label>
            <input
              id="mfa-kapat-kod"
              value={kod}
              onChange={(e) => setKod(e.target.value)}
              required
              minLength={6}
              maxLength={32}
              autoComplete="one-time-code"
              disabled={busy}
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 font-mono"
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:bg-gray-400 font-medium"
          >
            {busy ? 'Kapatılıyor...' : 'İki aşamalı doğrulamayı kapat'}
          </button>
        </form>
      )}
    </section>
  );
}
