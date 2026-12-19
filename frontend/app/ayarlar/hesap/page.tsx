'use client';

import { FormEvent, useCallback, useState } from 'react';
import { Alert, Badge, Button, Card, Field, Input, PageHeader, Skeleton } from '@/components/ui';
import { apiCall, oturumuBaslat } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { istekHatasi, parolaKontrol, PAROLA_MAX, PAROLA_MIN, SUNUCU_HATASI } from '@/lib/hesap';
import { useYukleme } from '@/lib/useYukleme';

interface Kullanici {
  email: string;
  email_verified: boolean;
}

export default function HesapAyarlariPage() {
  const [kullanici, setKullanici] = useState<Kullanici | null>(null);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [loadError, setLoadError] = useState('');
  const tenantView = useTenantView();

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
      const res = await apiCall('/api/auth/me');
      setLoadError('');
      if (!res.ok) {
        setLoadError(await istekHatasi(res, 'Hesap bilgileri yüklenemedi'));
        return;
      }
      setKullanici(await res.json());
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
      const res = await apiCall('/api/auth/verify-email/request', { method: 'POST' });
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
      const res = await apiCall('/api/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({ old_password: eski, new_password: yeni }),
      });
      if (!res.ok) {
        setSifreHata(await istekHatasi(res, 'Şifre değiştirilemedi, lütfen tekrar deneyin'));
        return;
      }
      const data: { access_token?: string } = await res.json();
      if (data.access_token) oturumuBaslat(data.access_token);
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
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader baslik="Hesap Ayarları" aciklama="E-posta doğrulamanızı ve şifrenizi buradan yönetin." />

      {yukleniyor && <Skeleton varyant="kart" adet={2} etiket="Hesap bilgileri yükleniyor" />}

      {loadError && <Alert tonu="hata">{loadError}</Alert>}

      {kullanici && (
        <>
          <Card
            baslik="E-posta Doğrulama"
            aciklama={kullanici.email}
            eylem={
              <span role="status">
                {kullanici.email_verified ? (
                  <Badge durum="onayli">Doğrulandı</Badge>
                ) : (
                  <Badge durum="beklemede">Doğrulanmadı</Badge>
                )}
              </span>
            }
          >
            {!kullanici.email_verified && (
              <div className="flex flex-col gap-4">
                <div>
                  <Button variant="ikincil" onClick={tekrarGonder} yukleniyor={dogrulamaBusy}>
                    {dogrulamaBusy ? 'Gönderiliyor...' : 'Doğrulama e-postasını tekrar gönder'}
                  </Button>
                </div>
              </div>
            )}
            {dogrulamaMesaj && <Alert tonu="basari" className="mt-4">{dogrulamaMesaj}</Alert>}
            {dogrulamaHata && <Alert tonu="hata" className="mt-4">{dogrulamaHata}</Alert>}
          </Card>

          <Card baslik="Şifre Değiştir">
            {tenantView ? (
              <Alert tonu="uyari">
                Firma görünümündeyken şifre değiştirilemez. Lütfen müşavir panelinden çıkıp tekrar deneyin.
              </Alert>
            ) : (
              <form onSubmit={sifreDegistir} className="flex flex-col gap-5">
                {sifreHata && <Alert tonu="hata">{sifreHata}</Alert>}
                {sifreMesaj && <Alert tonu="basari">{sifreMesaj}</Alert>}

                <Field etiket="Mevcut Şifre" zorunlu>
                  <Input
                    type="password"
                    value={eski}
                    onChange={(e) => setEski(e.target.value)}
                    required
                    maxLength={256}
                    autoComplete="current-password"
                    disabled={sifreBusy}
                  />
                </Field>

                <Field etiket="Yeni Şifre" zorunlu ipucu={`En az ${PAROLA_MIN} karakter`}>
                  <Input
                    type="password"
                    value={yeni}
                    onChange={(e) => setYeni(e.target.value)}
                    required
                    minLength={PAROLA_MIN}
                    maxLength={PAROLA_MAX}
                    autoComplete="new-password"
                    disabled={sifreBusy}
                  />
                </Field>

                <Field etiket="Yeni Şifre (Tekrar)" zorunlu>
                  <Input
                    type="password"
                    value={tekrar}
                    onChange={(e) => setTekrar(e.target.value)}
                    required
                    maxLength={PAROLA_MAX}
                    autoComplete="new-password"
                    disabled={sifreBusy}
                  />
                </Field>

                <div>
                  <Button type="submit" yukleniyor={sifreBusy} className="w-full sm:w-auto">
                    {sifreBusy ? 'Kaydediliyor...' : 'Şifreyi Değiştir'}
                  </Button>
                </div>
              </form>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
