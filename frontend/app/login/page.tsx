'use client';

import { FormEvent, useState } from 'react';
import { useRouter } from 'next/navigation';
import { apiCall, EPOSTA_DOGRULANMADI_MESAJI, oturumuBaslat } from '@/lib/api';
import { Alert, Button, Field, Input } from '@/components/ui';
import { KimlikBaglanti, KimlikDuzeni, SifreGirdisi } from '@/components/KimlikDuzeni';

export default function LoginPage() {
  const router = useRouter();
  const [tenantSlug, setTenantSlug] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [mfaToken, setMfaToken] = useState<string | null>(null);
  const [kod, setKod] = useState('');
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  function girisBasarili(data: { access_token?: string }) {
    if (!data.access_token) {
      throw new Error('No token received from server');
    }
    oturumuBaslat(data.access_token);
    router.push('/panel');
  }

  async function responseMessage(response: Response): Promise<string> {
    const errorData = await response.json().catch(() => ({}));
    if (errorData.detail === 'Invalid verification code') return 'Doğrulama kodu geçersiz';
    if (errorData.detail === 'Invalid MFA token') return 'Oturum süresi doldu, lütfen baştan giriş yapın';
    return typeof errorData.detail === 'string'
      ? errorData.detail
      : errorData.message || `Login failed: ${response.status}`;
  }

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    setIsLoading(true);

    try {
      if (mfaToken) {
        const response = await apiCall('/api/auth/login/2fa', {
          method: 'POST',
          body: JSON.stringify({ mfa_token: mfaToken, kod }),
          includeAuth: false,
        });
        if (!response.ok) {
          const message = await responseMessage(response);
          if (message.startsWith('Oturum süresi doldu')) {
            setMfaToken(null);
            setKod('');
          }
          throw new Error(message);
        }
        girisBasarili(await response.json());
        return;
      }

      const response = await apiCall('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({
          tenant_slug: tenantSlug.toLowerCase(),
          email,
          password,
        }),
        includeAuth: false,
      });

      if (!response.ok) {
        const body = await response.clone().json().catch(() => ({}));
        if (response.status === 403 && body?.kod === 'eposta_dogrulanmadi') {
          setError(EPOSTA_DOGRULANMADI_MESAJI);
          return;
        }
        throw new Error(await responseMessage(response));
      }

      const data = await response.json();
      if (data.mfa_required && data.mfa_token) {
        setMfaToken(data.mfa_token);
        setKod('');
        return;
      }
      girisBasarili(data);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'An error occurred';
      setError(message);
    } finally {
      setIsLoading(false);
    }
  }

  if (mfaToken) {
    return (
      <KimlikDuzeni
        baslik="İki Aşamalı Doğrulama"
        aciklama="Authenticator uygulamanızdaki 6 haneli kodu ya da bir kurtarma kodunu girin."
      >
        <form onSubmit={handleSubmit} className="flex flex-col gap-5">
          {error && <Alert tonu="hata">{error}</Alert>}

          <Field etiket="Doğrulama kodu">
            <Input
              id="mfaKod"
              type="text"
              value={kod}
              onChange={(e) => setKod(e.target.value)}
              required
              minLength={6}
              maxLength={32}
              autoComplete="one-time-code"
              className="font-mono"
              disabled={isLoading}
            />
          </Field>

          <Button type="submit" boyut="lg" tamGenislik yukleniyor={isLoading}>
            {isLoading ? 'Doğrulanıyor...' : 'Doğrula'}
          </Button>
        </form>
      </KimlikDuzeni>
    );
  }

  return (
    <KimlikDuzeni
      baslik="Giriş yap"
      aciklama="Firma kodunuz, e-posta adresiniz ve şifrenizle devam edin."
      altBaglanti={
        <p>
          Hesabın yok mu?{' '}
          <KimlikBaglanti href="/kayit" className="min-h-11 px-1">
            Kayıt ol
          </KimlikBaglanti>
        </p>
      }
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-5">
        {error && <Alert tonu="hata">{error}</Alert>}

        <Field etiket="Firma Kodu">
          <Input
            id="tenantSlug"
            type="text"
            value={tenantSlug}
            onChange={(e) => setTenantSlug(e.target.value)}
            required
            autoCapitalize="none"
            spellCheck={false}
            placeholder="firma-kodu"
            disabled={isLoading}
          />
        </Field>

        <Field etiket="E-posta">
          <Input
            id="email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            autoComplete="email"
            inputMode="email"
            placeholder="ornek@email.com"
            disabled={isLoading}
          />
        </Field>

        <div className="flex flex-col gap-1">
          <Field etiket="Şifre">
            <SifreGirdisi
              id="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete="current-password"
              placeholder="••••••••"
              disabled={isLoading}
            />
          </Field>
          <div className="flex justify-end">
            <KimlikBaglanti href="/forgot-password">Şifremi unuttum</KimlikBaglanti>
          </div>
        </div>

        <Button type="submit" boyut="lg" tamGenislik yukleniyor={isLoading}>
          {isLoading ? 'Giriş yapılıyor...' : 'Giriş Yap'}
        </Button>
      </form>
    </KimlikDuzeni>
  );
}
