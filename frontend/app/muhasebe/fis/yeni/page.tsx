'use client';

import { FormEvent, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { apiCall, hasSession, getErrorMessage } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { useVarsayilanTarih } from '@/lib/tarih';
import { Alert, Button, Card, Field, Input, PageHeader, Select, Stat } from '@/components/ui';
import {
  Fis,
  Hesap,
  bugunIso,
  hesaplariGetir,
  tutarGecerli,
  tutarGonder,
  tutarMetin,
  tutarOnbinlik,
} from '@/lib/muhasebe';

interface SatirForm {
  hesap_kod: string;
  borc: string;
  alacak: string;
  aciklama: string;
}

const BOS_SATIR: SatirForm = { hesap_kod: '', borc: '', alacak: '', aciklama: '' };

function satirDurumu(s: SatirForm): { gecerli: boolean; mesaj: string } {
  const hesapVar = s.hesap_kod !== '';
  const borcVar = s.borc.trim() !== '';
  const alacakVar = s.alacak.trim() !== '';
  if (!hesapVar && !borcVar && !alacakVar) {
    return { gecerli: false, mesaj: 'Boş satır: hesap ve tutar girin ya da satırı silin' };
  }
  if (!hesapVar) return { gecerli: false, mesaj: 'Hesap seçin' };
  if (!borcVar && !alacakVar) return { gecerli: false, mesaj: 'Borç veya alacak tutarı girin' };
  if ((borcVar && !tutarGecerli(s.borc)) || (alacakVar && !tutarGecerli(s.alacak))) {
    return { gecerli: false, mesaj: 'Tutar en fazla 4 ondalık basamaklı pozitif sayı olmalı' };
  }
  const borc = tutarOnbinlik(s.borc);
  const alacak = tutarOnbinlik(s.alacak);
  if (borc > BigInt(0) && alacak > BigInt(0)) {
    return { gecerli: false, mesaj: 'Satır ya borç ya alacak tarafında olmalı' };
  }
  if (borc === BigInt(0) && alacak === BigInt(0)) {
    return { gecerli: false, mesaj: 'Tutar sıfırdan büyük olmalı' };
  }
  return { gecerli: true, mesaj: '' };
}

export default function YeniFisPage() {
  const router = useRouter();
  const [tarih, setTarih] = useVarsayilanTarih(bugunIso);
  const [aciklama, setAciklama] = useState('');
  const [satirlar, setSatirlar] = useState<SatirForm[]>([{ ...BOS_SATIR }, { ...BOS_SATIR }]);
  const [hesaplar, setHesaplar] = useState<Hesap[]>([]);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [hata, setHata] = useState('');
  const [isBusy, setIsBusy] = useState(false);
  const tenantView = useTenantView();

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    let iptal = false;
    hesaplariGetir(true)
      .then((l) => {
        if (!iptal) setHesaplar(l);
      })
      .catch((err) => {
        if (!iptal) setHata(err instanceof Error ? err.message : 'Hesap planı yüklenemedi');
      })
      .finally(() => {
        if (!iptal) setYukleniyor(false);
      });
    return () => {
      iptal = true;
    };
  }, [router]);

  function satirGuncelle(index: number, alan: keyof SatirForm, deger: string) {
    setSatirlar((onceki) => onceki.map((s, i) => (i === index ? { ...s, [alan]: deger } : s)));
  }

  function satirSil(index: number) {
    setSatirlar((onceki) => onceki.filter((_, i) => i !== index));
  }

  const satirDurumlari = satirlar.map(satirDurumu);
  const toplamBorc = satirlar.reduce((t, s) => t + tutarOnbinlik(s.borc), BigInt(0));
  const toplamAlacak = satirlar.reduce((t, s) => t + tutarOnbinlik(s.alacak), BigInt(0));
  const fark = toplamBorc - toplamAlacak;
  const dengeli = toplamBorc > BigInt(0) && fark === BigInt(0);
  const tumSatirlarGecerli = satirlar.length >= 2 && satirDurumlari.every((d) => d.gecerli);
  const aciklamaGecerli = aciklama.trim().length <= 500;
  const kaydedilebilir =
    !tenantView && !isBusy && tarih !== '' && aciklamaGecerli && tumSatirlarGecerli && dengeli;

  async function kaydet(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!kaydedilebilir) return;
    setIsBusy(true);
    setHata('');
    try {
      const response = await apiCall('/api/muhasebe/fisler', {
        method: 'POST',
        body: JSON.stringify({
          tarih,
          aciklama: aciklama.trim() || null,
          kalemler: satirlar.map((s) => ({
            hesap_kod: s.hesap_kod,
            borc: tutarGonder(s.borc),
            alacak: tutarGonder(s.alacak),
            aciklama: s.aciklama.trim() || null,
          })),
        }),
      });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response, 'Fiş kaydedilemedi'));
      }
      const fis = (await response.json()) as Fis;
      router.push(`/muhasebe/fis/${fis.id}`);
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Fiş kaydedilemedi');
      setIsBusy(false);
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6 pb-24 md:pb-0">
      <div>
        <Link
          href="/muhasebe/fis"
          className="inline-flex min-h-11 items-center text-base font-semibold text-brand-700 underline-offset-4 hover:underline"
        >
          Fişlere dön
        </Link>
      </div>

      <PageHeader
        baslik="Yeni Manuel Fiş"
        aciklama="Borç ve alacak toplamları eşit olmalı. Her satır ya borç ya alacak tutarı taşır."
      />

      {tenantView && <Alert tonu="uyari">Salt okunur görünüm</Alert>}
      {hata && <Alert tonu="hata">{hata}</Alert>}

      {!yukleniyor && hesaplar.length === 0 && (
        <Alert tonu="uyari">
          Aktif hesap bulunamadı. Önce <Link href="/muhasebe" className="underline">Muhasebe</Link> sayfasından
          muhasebeyi başlatın.
        </Alert>
      )}

      <form onSubmit={kaydet} className="flex flex-col gap-6">
        <fieldset disabled={tenantView || isBusy || yukleniyor} className="flex flex-col gap-6">
          <Card>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
              <Field etiket="Tarih">
                <Input id="f-tarih" type="date" value={tarih} onChange={(e) => setTarih(e.target.value)} />
              </Field>
              <Field etiket="Açıklama" className="md:col-span-3">
                <Input id="f-aciklama" value={aciklama} maxLength={500} onChange={(e) => setAciklama(e.target.value)} />
              </Field>
            </div>
          </Card>

          <Card baslik="Fiş satırları" aciklama="Her satır için hesap ve borç ya da alacak tutarı girin.">
            <ol className="flex flex-col gap-4">
              {satirlar.map((s, i) => {
                const durum = satirDurumlari[i];
                return (
                  <li
                    key={i}
                    className="flex flex-col gap-3 rounded-lg border border-kenar p-4 md:grid md:grid-cols-[minmax(14rem,2fr)_minmax(8rem,1fr)_minmax(8rem,1fr)_minmax(10rem,2fr)_auto] md:items-start md:gap-4 md:border-0 md:p-0"
                  >
                    <Field etiket={`${i + 1}. satır hesabı`} className="min-w-0">
                      <Select id={`s-hesap-${i}`} value={s.hesap_kod} onChange={(e) => satirGuncelle(i, 'hesap_kod', e.target.value)} className="font-mono">
                        <option value="">Hesap seçin</option>
                        {hesaplar.map((h) => (
                          <option key={h.id} value={h.kod}>
                            {h.kod} - {h.ad}
                          </option>
                        ))}
                      </Select>
                    </Field>
                    <Field etiket={`${i + 1}. satır borç`}>
                      <Input
                        id={`s-borc-${i}`}
                        inputMode="decimal"
                        value={s.borc}
                        placeholder="0,00"
                        onChange={(e) => satirGuncelle(i, 'borc', e.target.value)}
                        className="text-end font-mono"
                      />
                    </Field>
                    <Field etiket={`${i + 1}. satır alacak`}>
                      <Input
                        id={`s-alacak-${i}`}
                        inputMode="decimal"
                        value={s.alacak}
                        placeholder="0,00"
                        onChange={(e) => satirGuncelle(i, 'alacak', e.target.value)}
                        className="text-end font-mono"
                      />
                    </Field>
                    <Field etiket={`${i + 1}. satır açıklaması`} className="min-w-0">
                      <Input
                        id={`s-aciklama-${i}`}
                        value={s.aciklama}
                        maxLength={500}
                        onChange={(e) => satirGuncelle(i, 'aciklama', e.target.value)}
                      />
                    </Field>
                    <div className="flex flex-col gap-2 md:pt-8">
                      <p className={durum.gecerli ? 'text-base font-medium text-success-700' : 'text-base text-danger-700'}>
                        {durum.gecerli ? 'Tamam' : durum.mesaj}
                      </p>
                      <Button
                        variant="ikincil"
                        boyut="sm"
                        onClick={() => satirSil(i)}
                        disabled={satirlar.length <= 1}
                      >
                        Sil
                      </Button>
                    </div>
                  </li>
                );
              })}
            </ol>
            <div className="mt-4">
              <Button variant="ikincil" onClick={() => setSatirlar((onceki) => [...onceki, { ...BOS_SATIR }])}>
                Satır Ekle
              </Button>
            </div>
          </Card>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <Stat etiket="Toplam Borç" deger={tutarMetin(toplamBorc)} tutar />
            <Stat etiket="Toplam Alacak" deger={tutarMetin(toplamAlacak)} tutar />
            <Stat
              etiket="Fark"
              deger={
                <>
                  {tutarMetin(fark < BigInt(0) ? -fark : fark)}
                  {fark !== BigInt(0) && (fark < BigInt(0) ? ' (alacak fazla)' : ' (borç fazla)')}
                </>
              }
              altMetin={fark === BigInt(0) ? 'Fiş dengeli' : 'Fiş dengesiz'}
              tutar
            />
          </div>

        </fieldset>

        <div className="fixed inset-x-0 bottom-0 z-20 flex justify-end gap-3 border-t border-kenar bg-yuzey py-4 ps-4 pe-32 shadow-lg md:static md:z-auto md:border-0 md:bg-transparent md:py-0 md:ps-0 md:pe-32 md:shadow-none">
          <Button variant="ikincil" onClick={() => router.push('/muhasebe/fis')}>
            Vazgeç
          </Button>
          <Button type="submit" disabled={!kaydedilebilir} yukleniyor={isBusy}>
            {isBusy ? 'Kaydediliyor...' : 'Kaydet'}
          </Button>
        </div>
      </form>
    </div>
  );
}
