'use client';

import { useState, type FormEvent } from 'react';
import { Alert, Button, Field, Input, Textarea } from '@/components/ui';
import { apiCall, getErrorMessage } from '@/lib/api';
import { vknTcknHatasi } from '@/lib/kurulum';

export interface FirmaProfili {
  unvan: string;
  vkn: string;
  ad: string | null;
  soyad: string | null;
  vergi_dairesi: string | null;
  adres: string | null;
  il: string | null;
  ilce: string | null;
  posta_kodu: string | null;
  ulke: string;
  email: string | null;
  telefon: string | null;
}

type Alan = 'vkn' | 'unvan' | 'ad' | 'soyad' | 'postaKodu';

const ALAN_SIRASI: Alan[] = ['vkn', 'unvan', 'ad', 'soyad', 'postaKodu'];

const ALAN_KIMLIGI: Record<Alan, string> = {
  vkn: 'firma-vkn',
  unvan: 'firma-unvan',
  ad: 'firma-ad',
  soyad: 'firma-soyad',
  postaKodu: 'firma-posta-kodu',
};

interface FirmaFormuProps {
  profil: FirmaProfili | null;
  kilitli: boolean;
  onKaydedildi: (profil: FirmaProfili) => void;
}

export function FirmaFormu({ profil, kilitli, onKaydedildi }: FirmaFormuProps) {
  const [vkn, setVkn] = useState(profil?.vkn ?? '');
  const [unvan, setUnvan] = useState(profil?.unvan ?? '');
  const [vergiDairesi, setVergiDairesi] = useState(profil?.vergi_dairesi ?? '');
  const [il, setIl] = useState(profil?.il ?? '');
  const [ilce, setIlce] = useState(profil?.ilce ?? '');
  const [postaKodu, setPostaKodu] = useState(profil?.posta_kodu ?? '');
  const [adres, setAdres] = useState(profil?.adres ?? '');
  const [ad, setAd] = useState(profil?.ad ?? '');
  const [soyad, setSoyad] = useState(profil?.soyad ?? '');
  const [hatalar, setHatalar] = useState<Partial<Record<Alan, string>>>({});
  const [genelHata, setGenelHata] = useState('');
  const [kaydediliyor, setKaydediliyor] = useState(false);

  async function gonder(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (kilitli || kaydediliyor) return;

    const yeniHatalar: Partial<Record<Alan, string>> = {};
    const vknHata = vknTcknHatasi(vkn);
    if (vknHata) yeniHatalar.vkn = vknHata;
    if (unvan.trim() === '') yeniHatalar.unvan = 'Unvan giriniz';
    if (vkn.trim().length === 11) {
      if (ad.trim() === '') yeniHatalar.ad = 'TCKN ile kayıtlı firmada ad zorunludur';
      if (soyad.trim() === '') yeniHatalar.soyad = 'TCKN ile kayıtlı firmada soyad zorunludur';
    }
    if (postaKodu.trim() !== '' && !/^\d{5}$/.test(postaKodu.trim())) {
      yeniHatalar.postaKodu = 'Posta kodu 5 haneli olmalıdır';
    }

    setHatalar(yeniHatalar);
    setGenelHata('');
    const ilkHata = ALAN_SIRASI.find((alan) => yeniHatalar[alan]);
    if (ilkHata) {
      document.getElementById(ALAN_KIMLIGI[ilkHata])?.focus();
      return;
    }

    setKaydediliyor(true);
    try {
      const yanit = await apiCall('/api/efatura/firma-profili', {
        method: 'PUT',
        body: JSON.stringify({
          unvan: unvan.trim(),
          vkn: vkn.trim(),
          ad: ad.trim() || null,
          soyad: soyad.trim() || null,
          vergi_dairesi: vergiDairesi.trim() || null,
          il: il.trim() || null,
          ilce: ilce.trim() || null,
          posta_kodu: postaKodu.trim() || null,
          adres: adres.trim() || null,
          ulke: profil?.ulke || 'Türkiye',
          email: profil?.email ?? null,
          telefon: profil?.telefon ?? null,
        }),
      });
      if (!yanit.ok) {
        setGenelHata(await getErrorMessage(yanit, 'Firma bilgileri kaydedilemedi'));
        return;
      }
      onKaydedildi((await yanit.json()) as FirmaProfili);
    } catch {
      setGenelHata('Firma bilgileri kaydedilemedi');
    } finally {
      setKaydediliyor(false);
    }
  }

  return (
    <form onSubmit={gonder} aria-label="Firma bilgileri düzenleme" noValidate>
      <div className="flex flex-col gap-5 p-5 sm:p-6">
        <div className="grid gap-5 sm:grid-cols-2">
          <Field etiket="VKN / TCKN" zorunlu ipucu="10 veya 11 haneli" hata={hatalar.vkn}>
            <Input
              id={ALAN_KIMLIGI.vkn}
              inputMode="numeric"
              maxLength={11}
              value={vkn}
              onChange={(e) => setVkn(e.target.value.replace(/\D/g, ''))}
              disabled={kilitli}
              autoComplete="off"
            />
          </Field>
          <Field etiket="Unvan" zorunlu hata={hatalar.unvan}>
            <Input
              id={ALAN_KIMLIGI.unvan}
              value={unvan}
              onChange={(e) => setUnvan(e.target.value)}
              disabled={kilitli}
              maxLength={255}
            />
          </Field>
          {vkn.length === 11 && (
            <>
              <Field etiket="Ad" zorunlu hata={hatalar.ad}>
                <Input
                  id={ALAN_KIMLIGI.ad}
                  value={ad}
                  onChange={(e) => setAd(e.target.value)}
                  disabled={kilitli}
                  maxLength={64}
                />
              </Field>
              <Field etiket="Soyad" zorunlu hata={hatalar.soyad}>
                <Input
                  id={ALAN_KIMLIGI.soyad}
                  value={soyad}
                  onChange={(e) => setSoyad(e.target.value)}
                  disabled={kilitli}
                  maxLength={64}
                />
              </Field>
            </>
          )}
          <Field etiket="Vergi dairesi">
            <Input value={vergiDairesi} onChange={(e) => setVergiDairesi(e.target.value)} disabled={kilitli} maxLength={128} />
          </Field>
          <Field etiket="İl">
            <Input value={il} onChange={(e) => setIl(e.target.value)} disabled={kilitli} maxLength={64} />
          </Field>
          <Field etiket="İlçe">
            <Input value={ilce} onChange={(e) => setIlce(e.target.value)} disabled={kilitli} maxLength={64} />
          </Field>
          <Field etiket="Posta kodu" hata={hatalar.postaKodu}>
            <Input
              id={ALAN_KIMLIGI.postaKodu}
              inputMode="numeric"
              maxLength={5}
              value={postaKodu}
              onChange={(e) => setPostaKodu(e.target.value.replace(/\D/g, ''))}
              disabled={kilitli}
            />
          </Field>
          <Field etiket="Adres" className="sm:col-span-2">
            <Textarea rows={3} value={adres} onChange={(e) => setAdres(e.target.value)} disabled={kilitli} />
          </Field>
        </div>
        {genelHata && <Alert tonu="hata">{genelHata}</Alert>}
      </div>
      {!kilitli && (
        <div className="sticky bottom-[calc(5.5rem+env(safe-area-inset-bottom))] z-10 rounded-b-lg border-t border-kenar bg-yuzey px-5 py-4 lg:bottom-0 sm:flex sm:justify-end sm:px-6">
          <Button type="submit" tamGenislik className="sm:w-auto" yukleniyor={kaydediliyor}>
            {kaydediliyor ? 'Kaydediliyor...' : 'Kaydet'}
          </Button>
        </div>
      )}
    </form>
  );
}
