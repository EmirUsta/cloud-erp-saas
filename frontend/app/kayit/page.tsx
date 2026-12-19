'use client';

import { FormEvent, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { apiCall, getErrorMessage } from '@/lib/api';
import { PAROLA_MAX, PAROLA_MIN } from '@/lib/hesap';
import { Alert, Button, Checkbox, Field, Input } from '@/components/ui';
import { KimlikBaglanti, KimlikDuzeni, SifreGirdisi } from '@/components/KimlikDuzeni';

const TURKCE_HARF: Record<string, string> = {
  ç: 'c',
  ğ: 'g',
  ı: 'i',
  ö: 'o',
  ş: 's',
  ü: 'u',
};

function slugOner(firmaAdi: string): string {
  return firmaAdi
    .toLocaleLowerCase('tr-TR')
    .split('')
    .map((harf) => TURKCE_HARF[harf] ?? harf)
    .join('')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 63)
    .replace(/-+$/, '');
}

interface BasariliKayit {
  email: string;
  slug: string;
  mesaj: string | null;
}

export default function KayitPage() {
  const router = useRouter();
  const [firmaAdi, setFirmaAdi] = useState('');
  const [firmaSlug, setFirmaSlug] = useState('');
  const [slugElleDegisti, setSlugElleDegisti] = useState(false);
  const [adSoyad, setAdSoyad] = useState('');
  const [email, setEmail] = useState('');
  const [sifre, setSifre] = useState('');
  const [sifreTekrar, setSifreTekrar] = useState('');
  const [sozlesmeOnay, setSozlesmeOnay] = useState(false);
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [basarili, setBasarili] = useState<BasariliKayit | null>(null);

  function firmaAdiDegisti(deger: string) {
    setFirmaAdi(deger);
    if (!slugElleDegisti) {
      setFirmaSlug(slugOner(deger));
    }
  }

  function slugDegisti(deger: string) {
    setSlugElleDegisti(true);
    setFirmaSlug(deger.toLowerCase());
  }

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');

    if (sifre !== sifreTekrar) {
      setError('Şifreler eşleşmiyor');
      return;
    }

    setIsLoading(true);
    try {
      const response = await apiCall('/api/auth/register', {
        method: 'POST',
        body: JSON.stringify({
          tenant_name: firmaAdi.trim(),
          tenant_slug: firmaSlug,
          email: email.trim(),
          password: sifre,
          full_name: adSoyad.trim() || undefined,
        }),
        includeAuth: false,
      });

      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'Kayıt oluşturulamadı'));
      }

      const body = (await response.json().catch(() => ({}))) as { mesaj?: unknown };
      setBasarili({
        email: email.trim(),
        slug: firmaSlug,
        mesaj: typeof body.mesaj === 'string' ? body.mesaj : null,
      });
      setSifre('');
      setSifreTekrar('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kayıt oluşturulamadı');
    } finally {
      setIsLoading(false);
    }
  }

  if (basarili) {
    return (
      <KimlikDuzeni baslik="Kaydınız Oluşturuldu">
        <div className="flex flex-col gap-5">
          <Alert tonu="basari">
            <div className="flex flex-col gap-2">
              {basarili.mesaj && <p>{basarili.mesaj}</p>}
              <p>
                <strong>{basarili.email}</strong> adresine e-posta doğrulama bağlantısı gönderdik.
              </p>
              <p>Bağlantıya tıklayarak e-posta adresinizi doğrulayın, ardından giriş yapın.</p>
              <p>
                Giriş yaparken firma kodu olarak <strong className="font-mono">{basarili.slug}</strong> girin.
              </p>
            </div>
          </Alert>
          <Button type="button" boyut="lg" tamGenislik onClick={() => router.push('/login')}>
            Girişe git
          </Button>
        </div>
      </KimlikDuzeni>
    );
  }

  return (
    <KimlikDuzeni
      baslik="Firma Kaydı"
      aciklama="Yeni firmanızı ve yönetici hesabınızı oluşturun."
      altBaglanti={
        <p>
          Zaten hesabınız var mı?{' '}
          <KimlikBaglanti href="/login" className="min-h-11 px-1">
            Giriş yap
          </KimlikBaglanti>
        </p>
      }
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-5">
        {error && <Alert tonu="hata">{error}</Alert>}

        <Field etiket="Firma adı">
          <Input
            id="firmaAdi"
            name="firmaAdi"
            type="text"
            value={firmaAdi}
            onChange={(e) => firmaAdiDegisti(e.target.value)}
            required
            maxLength={255}
            autoComplete="organization"
            placeholder="Örnek Ticaret Ltd. Şti."
            disabled={isLoading}
          />
        </Field>

        <Field
          etiket="Firma kısa adı (giriş kodu)"
          ipucu="Yalnızca küçük harf, rakam ve tire. Firma adından otomatik önerilir."
        >
          <Input
            id="firmaSlug"
            name="firmaSlug"
            type="text"
            value={firmaSlug}
            onChange={(e) => slugDegisti(e.target.value)}
            required
            minLength={2}
            maxLength={63}
            pattern="[a-z0-9][a-z0-9\-]*"
            title="Küçük harf, rakam ve tire kullanın; rakam veya harfle başlayın"
            autoCapitalize="none"
            spellCheck={false}
            className="font-mono"
            placeholder="ornek-ticaret"
            disabled={isLoading}
          />
        </Field>

        <Field etiket="Ad soyad" ipucu="İsteğe bağlı">
          <Input
            id="adSoyad"
            name="adSoyad"
            type="text"
            value={adSoyad}
            onChange={(e) => setAdSoyad(e.target.value)}
            maxLength={255}
            autoComplete="name"
            disabled={isLoading}
          />
        </Field>

        <Field etiket="E-posta">
          <Input
            id="email"
            name="email"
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

        <Field etiket="Şifre" ipucu={`En az ${PAROLA_MIN}, en fazla ${PAROLA_MAX} karakter.`}>
          <SifreGirdisi
            id="sifre"
            name="sifre"
            value={sifre}
            onChange={(e) => setSifre(e.target.value)}
            required
            minLength={PAROLA_MIN}
            maxLength={PAROLA_MAX}
            autoComplete="new-password"
            placeholder="••••••••"
            disabled={isLoading}
          />
        </Field>

        <Field etiket="Şifre (tekrar)">
          <SifreGirdisi
            id="sifreTekrar"
            name="sifreTekrar"
            value={sifreTekrar}
            onChange={(e) => setSifreTekrar(e.target.value)}
            required
            minLength={PAROLA_MIN}
            maxLength={PAROLA_MAX}
            autoComplete="new-password"
            placeholder="••••••••"
            disabled={isLoading}
          />
        </Field>

        <Checkbox
          id="sozlesmeOnay"
          name="sozlesmeOnay"
          checked={sozlesmeOnay}
          onChange={(e) => setSozlesmeOnay(e.target.checked)}
          required
          disabled={isLoading}
          etiket={
            <>
              <Link
                href="/kullanim-kosullari"
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-11 items-center font-medium text-brand-700 underline underline-offset-4"
              >
                Kullanım koşullarını
              </Link>{' '}
              ve{' '}
              <Link
                href="/aydinlatma"
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-11 items-center font-medium text-brand-700 underline underline-offset-4"
              >
                aydınlatma metnini
              </Link>{' '}
              okudum, kabul ediyorum.
            </>
          }
        />

        <nav aria-label="Satış sözleşmeleri" className="flex flex-wrap gap-x-2 gap-y-1 text-sm">
          <Link
            href="/mesafeli-satis"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-11 items-center rounded-md px-2 text-ink-600 underline-offset-4 hover:text-ink-900 hover:underline"
          >
            Mesafeli Satış Sözleşmesi
          </Link>
          <Link
            href="/on-bilgilendirme"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-11 items-center rounded-md px-2 text-ink-600 underline-offset-4 hover:text-ink-900 hover:underline"
          >
            Ön Bilgilendirme Formu
          </Link>
        </nav>

        <Button type="submit" boyut="lg" tamGenislik disabled={!sozlesmeOnay} yukleniyor={isLoading}>
          {isLoading ? 'Kayıt oluşturuluyor...' : 'Kayıt Ol'}
        </Button>
      </form>
    </KimlikDuzeni>
  );
}
