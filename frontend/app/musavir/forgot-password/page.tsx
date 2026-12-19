'use client';

import { FormEvent, useState } from 'react';
import { genelPost, istekHatasi, SUNUCU_HATASI } from '@/lib/hesap';
import { Alert, Button, Field, Input } from '@/components/ui';
import { KimlikBaglanti, KimlikDuzeni } from '@/components/KimlikDuzeni';

export default function MusavirForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [loading, setLoading] = useState(false);
  const [gonderildi, setGonderildi] = useState(false);
  const [error, setError] = useState('');

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = await genelPost('/api/musavir/auth/password-reset/request', { email: email.trim() });
      if (res.status === 202) {
        setGonderildi(true);
      } else {
        setError(await istekHatasi(res, 'İstek gönderilemedi, lütfen tekrar deneyin'));
      }
    } catch {
      setError(SUNUCU_HATASI);
    } finally {
      setLoading(false);
    }
  }

  return (
    <KimlikDuzeni
      baslik="Müşavir Şifremi Unuttum"
      aciklama="E-posta adresinizi girin. Hesabınıza ait bir şifre sıfırlama bağlantısı göndereceğiz."
      altBaglanti={<KimlikBaglanti href="/musavir/login">Girişe dön</KimlikBaglanti>}
    >
      {gonderildi ? (
        <Alert tonu="basari">Hesap varsa e-posta gönderildi. Gelen kutunuzu ve gereksiz e-posta klasörünü kontrol edin.</Alert>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-5">
          {error && <Alert tonu="hata">{error}</Alert>}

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
              placeholder="ornek@email.com"
            />
          </Field>

          <Button type="submit" boyut="lg" tamGenislik yukleniyor={loading}>
            {loading ? 'Gönderiliyor...' : 'Bağlantı Gönder'}
          </Button>
        </form>
      )}
    </KimlikDuzeni>
  );
}
