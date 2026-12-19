'use client';

import { FormEvent, Suspense, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { apiCall, getErrorMessage } from '@/lib/api';
import { PAROLA_MIN } from '@/lib/hesap';
import { Alert, Button, Field, Input } from '@/components/ui';
import { KimlikBaglanti, KimlikDuzeni, SifreGirdisi } from '@/components/KimlikDuzeni';

interface KabulSonucu {
  tenant_slug: string;
  email: string;
}

function DavetKabulFormu() {
  const router = useRouter();
  const params = useSearchParams();
  const [kod, setKod] = useState(params.get('kod') ?? '');
  const [ad, setAd] = useState('');
  const [parola, setParola] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [sonuc, setSonuc] = useState<KabulSonucu | null>(null);
  const [yenidenGonderiliyor, setYenidenGonderiliyor] = useState(false);
  const [yenidenMesaj, setYenidenMesaj] = useState('');
  const [yenidenHata, setYenidenHata] = useState('');

  async function dogrulamaYenidenGonder(kabul: KabulSonucu) {
    setYenidenGonderiliyor(true);
    setYenidenMesaj('');
    setYenidenHata('');
    try {
      const res = await apiCall('/api/auth/dogrulama-yeniden-gonder', {
        method: 'POST',
        includeAuth: false,
        body: JSON.stringify({ tenant_slug: kabul.tenant_slug, email: kabul.email }),
      });
      if (!res.ok) {
        throw new Error(await getErrorMessage(res, 'Doğrulama e-postası gönderilemedi'));
      }
      setYenidenMesaj('Talebiniz alındı. Bu adres kayıtlıysa doğrulama e-postası kısa süre içinde gelir.');
    } catch (err) {
      setYenidenHata(err instanceof Error ? err.message : 'Doğrulama e-postası gönderilemedi');
    } finally {
      setYenidenGonderiliyor(false);
    }
  }

  async function gonder(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    setSending(true);
    try {
      const res = await apiCall('/api/auth/davet-kabul', {
        method: 'POST',
        includeAuth: false,
        body: JSON.stringify({ kod: kod.trim(), ad: ad.trim(), parola }),
      });
      if (res.status === 422) {
        throw new Error(`Lütfen alanları kontrol edin. Parola en az ${PAROLA_MIN} karakter olmalıdır.`);
      }
      if (!res.ok) {
        throw new Error(await getErrorMessage(res, 'Davet kabul edilemedi'));
      }
      setSonuc((await res.json()) as KabulSonucu);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Davet kabul edilemedi');
    } finally {
      setSending(false);
    }
  }

  if (sonuc) {
    return (
      <div className="flex flex-col gap-5">
        <Alert tonu="basari">
          <div className="flex flex-col gap-2">
            <p>
              Hesabınız oluşturuldu. Giriş yapabilmek için e-posta adresinize gönderilen doğrulama bağlantısına tıklayın.
            </p>
            <p>
              Firma kodunuz: <span className="font-mono font-bold">{sonuc.tenant_slug}</span>
            </p>
          </div>
        </Alert>
        <div className="flex flex-col gap-3 text-base text-ink-800">
          <p>Doğrulama e-postası gelmedi mi?</p>
          <div>
            <Button
              type="button"
              variant="ikincil"
              boyut="sm"
              yukleniyor={yenidenGonderiliyor}
              onClick={() => void dogrulamaYenidenGonder(sonuc)}
            >
              Yeniden gönder
            </Button>
          </div>
          {yenidenMesaj && <Alert tonu="bilgi">{yenidenMesaj}</Alert>}
          {yenidenHata && <Alert tonu="hata">{yenidenHata}</Alert>}
        </div>
        <Button type="button" boyut="lg" tamGenislik onClick={() => router.push('/login')}>
          Giriş sayfasına git
        </Button>
      </div>
    );
  }

  return (
    <form onSubmit={gonder} className="flex flex-col gap-5">
      {error && <Alert tonu="hata">{error}</Alert>}

      <Field etiket="Davet kodu">
        <Input
          id="davet-kodu"
          type="text"
          value={kod}
          onChange={(e) => setKod(e.target.value)}
          required
          disabled={sending}
          autoCapitalize="none"
          spellCheck={false}
          className="font-mono"
        />
      </Field>

      <Field etiket="Ad Soyad">
        <Input
          id="davet-ad"
          type="text"
          value={ad}
          onChange={(e) => setAd(e.target.value)}
          required
          autoComplete="name"
          disabled={sending}
        />
      </Field>

      <Field etiket="Parola" ipucu={`En az ${PAROLA_MIN} karakter`}>
        <SifreGirdisi
          id="davet-parola"
          value={parola}
          onChange={(e) => setParola(e.target.value)}
          required
          minLength={PAROLA_MIN}
          autoComplete="new-password"
          disabled={sending}
        />
      </Field>

      <Button type="submit" boyut="lg" tamGenislik yukleniyor={sending}>
        {sending ? 'Hesap oluşturuluyor...' : 'Hesabı Oluştur'}
      </Button>
    </form>
  );
}

export default function DavetKabulPage() {
  return (
    <KimlikDuzeni
      baslik="Davet Kabul"
      aciklama="Davet kodunuzu ve bilgilerinizi girerek hesabınızı oluşturun."
      altBaglanti={<KimlikBaglanti href="/login">Zaten hesabım var, giriş yap</KimlikBaglanti>}
    >
      <Suspense fallback={<p className="text-center text-base text-ink-600">Yükleniyor...</p>}>
        <DavetKabulFormu />
      </Suspense>
    </KimlikDuzeni>
  );
}
