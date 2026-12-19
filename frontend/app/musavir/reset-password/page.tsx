'use client';

import { FormEvent, Suspense, useEffect, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { genelPost, istekHatasi, parolaKontrol, PAROLA_MAX, PAROLA_MIN, SUNUCU_HATASI } from '@/lib/hesap';
import { Alert, Button, Field } from '@/components/ui';
import { KimlikBaglanti, KimlikDuzeni, SifreGirdisi } from '@/components/KimlikDuzeni';

function MusavirResetPasswordForm() {
  const router = useRouter();
  const ilkToken = useSearchParams().get('token') ?? '';
  const [token] = useState(ilkToken);
  useEffect(() => {
    if (ilkToken) window.history.replaceState(null, '', window.location.pathname);
  }, [ilkToken]);
  const [yeni, setYeni] = useState('');
  const [tekrar, setTekrar] = useState('');
  const [loading, setLoading] = useState(false);
  const [basarili, setBasarili] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!basarili) return;
    const t = setTimeout(() => router.replace('/musavir/login'), 5000);
    return () => clearTimeout(t);
  }, [basarili, router]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    const hata = parolaKontrol(yeni, tekrar);
    if (hata) {
      setError(hata);
      return;
    }
    setLoading(true);
    try {
      const res = await genelPost('/api/musavir/auth/password-reset/confirm', { token, new_password: yeni });
      if (res.status === 204) {
        setBasarili(true);
        setYeni('');
        setTekrar('');
      } else {
        setError(await istekHatasi(res, 'Şifre sıfırlanamadı, lütfen tekrar deneyin'));
      }
    } catch {
      setError(SUNUCU_HATASI);
    } finally {
      setLoading(false);
    }
  }

  if (basarili) {
    return (
      <div className="flex flex-col gap-5">
        <Alert tonu="basari">
          Şifreniz güncellendi. Güvenliğiniz için tüm oturumlar kapatıldı; yeni şifrenizle giriş yapın.
        </Alert>
        <Button type="button" boyut="lg" tamGenislik onClick={() => router.push('/musavir/login')}>
          Girişe git
        </Button>
      </div>
    );
  }

  if (!token) {
    return (
      <div className="flex flex-col gap-5">
        <Alert tonu="hata">Bağlantı geçersiz, süresi dolmuş veya kullanılmış</Alert>
        <KimlikBaglanti href="/musavir/forgot-password" className="self-center">
          Yeni bağlantı iste
        </KimlikBaglanti>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      {error && <Alert tonu="hata">{error}</Alert>}

      <Field etiket="Yeni Şifre" ipucu={`En az ${PAROLA_MIN} karakter`}>
        <SifreGirdisi
          id="yeni"
          value={yeni}
          onChange={(e) => setYeni(e.target.value)}
          required
          minLength={PAROLA_MIN}
          maxLength={PAROLA_MAX}
          autoComplete="new-password"
          disabled={loading}
        />
      </Field>

      <Field etiket="Yeni Şifre (Tekrar)">
        <SifreGirdisi
          id="tekrar"
          value={tekrar}
          onChange={(e) => setTekrar(e.target.value)}
          required
          maxLength={PAROLA_MAX}
          autoComplete="new-password"
          disabled={loading}
        />
      </Field>

      <Button type="submit" boyut="lg" tamGenislik yukleniyor={loading}>
        {loading ? 'Kaydediliyor...' : 'Şifreyi Güncelle'}
      </Button>
    </form>
  );
}

export default function MusavirResetPasswordPage() {
  return (
    <KimlikDuzeni baslik="Yeni Şifre Belirle">
      <Suspense fallback={<p className="text-center text-base text-ink-600">Yükleniyor...</p>}>
        <MusavirResetPasswordForm />
      </Suspense>
    </KimlikDuzeni>
  );
}
