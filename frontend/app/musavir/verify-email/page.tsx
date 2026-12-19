'use client';

import { Suspense, useEffect, useRef, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { genelPost, istekHatasi, SUNUCU_HATASI, TOKEN_GECERSIZ } from '@/lib/hesap';
import { Alert, Button, Spinner } from '@/components/ui';
import { KimlikBaglanti, KimlikDuzeni } from '@/components/KimlikDuzeni';

type Durum = 'yukleniyor' | 'ok' | 'hata';

function MusavirVerifyEmailContent() {
  const router = useRouter();
  const ilkToken = useSearchParams().get('token') ?? '';
  const [token] = useState(ilkToken);
  useEffect(() => {
    if (ilkToken) window.history.replaceState(null, '', window.location.pathname);
  }, [ilkToken]);
  const [durum, setDurum] = useState<Durum>(token ? 'yukleniyor' : 'hata');
  const [mesaj, setMesaj] = useState(token ? '' : TOKEN_GECERSIZ);
  const basladi = useRef(false);

  useEffect(() => {
    if (!token || basladi.current) return;
    basladi.current = true;
    (async () => {
      try {
        const res = await genelPost('/api/musavir/auth/verify-email/confirm', { token });
        if (res.status === 204) {
          setDurum('ok');
          return;
        }
        setMesaj(await istekHatasi(res, 'E-posta doğrulanamadı, lütfen tekrar deneyin'));
        setDurum('hata');
      } catch {
        setMesaj(SUNUCU_HATASI);
        setDurum('hata');
      }
    })();
  }, [token]);

  if (durum === 'yukleniyor') {
    return (
      <div className="flex items-center justify-center gap-3 py-4 text-base text-ink-700">
        <Spinner boyut="sm" />
        <p>E-posta adresiniz doğrulanıyor...</p>
      </div>
    );
  }

  if (durum === 'ok') {
    return (
      <div className="flex flex-col gap-5">
        <Alert tonu="basari">E-posta adresiniz doğrulandı.</Alert>
        <Button type="button" boyut="lg" tamGenislik onClick={() => router.push('/musavir/login')}>
          Girişe git
        </Button>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-5">
      <Alert tonu="hata">{mesaj}</Alert>
      <KimlikBaglanti href="/musavir/login" className="self-center">
        Girişe git ve yeni doğrulama e-postası isteyin
      </KimlikBaglanti>
    </div>
  );
}

export default function MusavirVerifyEmailPage() {
  return (
    <KimlikDuzeni baslik="Müşavir E-posta Doğrulama">
      <Suspense fallback={<p className="text-center text-base text-ink-600">Yükleniyor...</p>}>
        <MusavirVerifyEmailContent />
      </Suspense>
    </KimlikDuzeni>
  );
}
