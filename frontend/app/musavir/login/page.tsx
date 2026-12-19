'use client';

import { FormEvent, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { clearTenantView, musavirAuth, musavirMfaGiris } from '@/lib/musavir';
import { Alert, Button, Field, Input, Tabs } from '@/components/ui';
import { KimlikBaglanti, KimlikDuzeni, SifreGirdisi } from '@/components/KimlikDuzeni';

type Kip = 'login' | 'register';

export default function MusavirLoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<Kip>('login');
  const [ad, setAd] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [mfaToken, setMfaToken] = useState<string | null>(null);
  const [kod, setKod] = useState('');

  useEffect(() => {
    clearTenantView();
  }, []);

  async function mfaSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!mfaToken) return;
    setError('');
    setLoading(true);
    try {
      await musavirMfaGiris(mfaToken, kod);
      router.push('/musavir');
    } catch (err) {
      const mesaj = err instanceof Error ? err.message : 'Bir hata oluştu';
      setError(mesaj);
      if (mesaj.startsWith('Oturum süresi doldu')) {
        setMfaToken(null);
        setKod('');
      }
    } finally {
      setLoading(false);
    }
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const payload: Record<string, string> = { email, password };
      if (mode === 'register') payload.ad = ad;
      const bekleyenToken = await musavirAuth(mode, payload);
      if (bekleyenToken) {
        setMfaToken(bekleyenToken);
        setKod('');
        return;
      }
      router.push('/musavir');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Bir hata oluştu');
    } finally {
      setLoading(false);
    }
  }

  function kipDegistir(yeniKip: string) {
    setMode(yeniKip === 'register' ? 'register' : 'login');
    setError('');
  }

  if (mfaToken) {
    return (
      <KimlikDuzeni
        baslik="İki Aşamalı Doğrulama"
        aciklama="Authenticator uygulamanızdaki 6 haneli kodu ya da bir kurtarma kodunu girin."
      >
        <form onSubmit={mfaSubmit} className="flex flex-col gap-5">
          {error && <Alert tonu="hata">{error}</Alert>}
          <Field etiket="Doğrulama kodu">
            <Input
              id="mfa-kod"
              value={kod}
              onChange={(e) => setKod(e.target.value)}
              required
              minLength={6}
              maxLength={32}
              autoComplete="one-time-code"
              disabled={loading}
              className="font-mono"
            />
          </Field>
          <Button type="submit" boyut="lg" tamGenislik yukleniyor={loading}>
            {loading ? 'Doğrulanıyor...' : 'Doğrula'}
          </Button>
        </form>
      </KimlikDuzeni>
    );
  }

  const formIcerik = (
    <form onSubmit={submit} className="flex flex-col gap-5">
      {error && <Alert tonu="hata">{error}</Alert>}

      {mode === 'register' && (
        <Field etiket="Ad Soyad / Büro Adı">
          <Input
            id="ad"
            value={ad}
            onChange={(e) => setAd(e.target.value)}
            required
            maxLength={255}
            disabled={loading}
          />
        </Field>
      )}

      <Field etiket="E-posta">
        <Input
          id="email"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
          autoComplete="email"
          inputMode="email"
          disabled={loading}
        />
      </Field>

      <div className="flex flex-col gap-1">
        <Field etiket="Şifre" ipucu={mode === 'register' ? 'En az 8 karakter' : undefined}>
          <SifreGirdisi
            id="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={mode === 'register' ? 8 : undefined}
            maxLength={72}
            autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
            disabled={loading}
          />
        </Field>
        {mode === 'login' && (
          <div className="flex justify-end">
            <KimlikBaglanti href="/musavir/forgot-password">Şifremi unuttum</KimlikBaglanti>
          </div>
        )}
      </div>

      <Button type="submit" boyut="lg" tamGenislik yukleniyor={loading}>
        {loading ? 'Bekleyin...' : mode === 'login' ? 'Giriş Yap' : 'Kayıt Ol'}
      </Button>
    </form>
  );

  return (
    <KimlikDuzeni baslik="Müşavir Girişi">
      <Tabs
        etiket="Hesap işlemi"
        aktif={mode}
        onDegistir={kipDegistir}
        sekmeler={[
          { anahtar: 'login', etiket: 'Giriş Yap', icerik: formIcerik },
          { anahtar: 'register', etiket: 'Kayıt Ol', icerik: formIcerik },
        ]}
      />
    </KimlikDuzeni>
  );
}
