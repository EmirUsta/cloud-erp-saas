'use client';

import { useEffect, useState, type FormEvent } from 'react';
import Link from 'next/link';
import { Copy, Send } from 'lucide-react';
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Field,
  Input,
  MoneyInput,
  Select,
  Skeleton,
  Textarea,
  useToast,
} from '@/components/ui';
import { bugunIso } from '@/lib/cek';
import { useBugun, useVarsayilanTarih } from '@/lib/tarih';
import {
  AbonelikHatasi,
  DONEM_ETIKETI,
  hataMesaji,
  odemeBilgisiGetir,
  odemeBildirimiGonder,
  type OdemeBilgisi,
  type OdemeDonemi,
  type UcretliPlanKodu,
} from '@/lib/abonelik';

interface HavaleBolumuProps {
  plan: UcretliPlanKodu;
  planAdi: string;
  yonetici: boolean;
  onimTutari: string;
  onBildirimGonderildi: () => void;
}

interface FormHatalari {
  tutar?: string;
  odemeTarihi?: string;
  gonderenAd?: string;
  dekontNo?: string;
  aciklama?: string;
  sozlesmeOnay?: string;
}

const IBAN_YOK_MESAJI = 'Havale bilgileri henüz tanımlanmadı. Ödeme için destek ekibine ulaşın.';

export default function HavaleBolumu({ plan, planAdi, yonetici, onimTutari, onBildirimGonderildi }: HavaleBolumuProps) {
  const { goster } = useToast();
  const bugun = useBugun(bugunIso);
  const [odemeTarihi, setOdemeTarihi] = useVarsayilanTarih(bugunIso);
  const [bilgi, setBilgi] = useState<OdemeBilgisi | null>(null);
  const [bilgiHatasi, setBilgiHatasi] = useState('');
  const [donem, setDonem] = useState<OdemeDonemi>('aylik');
  const [tutar, setTutar] = useState(onimTutari);
  const [gonderenAd, setGonderenAd] = useState('');
  const [dekontNo, setDekontNo] = useState('');
  const [aciklama, setAciklama] = useState('');
  const [sozlesmeOnay, setSozlesmeOnay] = useState(false);
  const [formHatalari, setFormHatalari] = useState<FormHatalari>({});
  const [gonderiliyor, setGonderiliyor] = useState(false);
  const [gonderildi, setGonderildi] = useState(false);
  const [bildirimHatasi, setBildirimHatasi] = useState('');

  useEffect(() => {
    let iptal = false;
    odemeBilgisiGetir(plan)
      .then((veri) => {
        if (!iptal) setBilgi(veri);
      })
      .catch((error: unknown) => {
        if (iptal) return;
        if (error instanceof AbonelikHatasi && error.status === 503) {
          setBilgiHatasi(IBAN_YOK_MESAJI);
        } else {
          setBilgiHatasi(hataMesaji(error));
        }
      });
    return () => {
      iptal = true;
    };
  }, [plan]);

  async function ibanKopyala() {
    if (!bilgi) return;
    try {
      await navigator.clipboard.writeText(bilgi.iban);
      goster({ mesaj: 'IBAN panoya kopyalandı', tonu: 'basari' });
    } catch {
      goster({ mesaj: 'IBAN kopyalanamadı, numarayı elle seçip kopyalayın', tonu: 'hata' });
    }
  }

  function dogrula(): FormHatalari {
    const hatalar: FormHatalari = {};
    if (!(Number(tutar) > 0)) hatalar.tutar = 'Ödediğiniz tutarı girin';
    if (!odemeTarihi) hatalar.odemeTarihi = 'Ödeme tarihini seçin';
    else if (bugun && odemeTarihi > bugun) hatalar.odemeTarihi = 'Ödeme tarihi bugünden ileri olamaz';
    if (gonderenAd.trim().length < 2) hatalar.gonderenAd = 'Gönderen adı en az 2 karakter olmalı';
    if (dekontNo.trim().length > 64) hatalar.dekontNo = 'Dekont no en fazla 64 karakter olabilir';
    if (aciklama.trim().length > 255) hatalar.aciklama = 'Açıklama en fazla 255 karakter olabilir';
    if (!sozlesmeOnay) hatalar.sozlesmeOnay = 'Bildirimi göndermek için formu ve sözleşmeyi onaylayın';
    return hatalar;
  }

  async function bildirimGonder(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const hatalar = dogrula();
    setFormHatalari(hatalar);
    if (Object.keys(hatalar).length > 0) return;

    setGonderiliyor(true);
    setGonderildi(false);
    setBildirimHatasi('');
    try {
      await odemeBildirimiGonder({
        plan_kodu: plan,
        donem,
        tutar,
        odeme_tarihi: odemeTarihi,
        gonderen_ad: gonderenAd.trim(),
        dekont_no: dekontNo.trim() || null,
        aciklama: aciklama.trim() || null,
      });
      setGonderildi(true);
      setTutar('');
      setGonderenAd('');
      setDekontNo('');
      setAciklama('');
      setSozlesmeOnay(false);
      setFormHatalari({});
      onBildirimGonderildi();
    } catch (error) {
      setBildirimHatasi(hataMesaji(error));
    } finally {
      setGonderiliyor(false);
    }
  }

  return (
    <Card baslik="Havale/EFT ile öde" aciklama={`${planAdi} paketi için banka havalesi bilgileri.`}>
      <div className="flex flex-col gap-6">
        {bilgiHatasi && <Alert tonu="uyari">{bilgiHatasi}</Alert>}

        {!bilgiHatasi && !bilgi && <Skeleton varyant="satir" adet={3} etiket="Havale bilgileri yükleniyor" />}

        {bilgi && (
          <dl className="grid gap-4 text-base sm:grid-cols-2">
            <div className="flex flex-col gap-1 sm:col-span-2">
              <dt className="text-sm font-medium text-ink-600">IBAN</dt>
              <dd className="flex flex-wrap items-center gap-3">
                <span className="tutar break-all font-semibold text-ink-900">{bilgi.iban}</span>
                <Button variant="ikincil" boyut="sm" ikon={Copy} onClick={ibanKopyala}>
                  IBAN’ı kopyala
                </Button>
              </dd>
            </div>
            <div className="flex flex-col gap-1">
              <dt className="text-sm font-medium text-ink-600">Alıcı</dt>
              <dd className="font-medium text-ink-900">{bilgi.alici_unvan}</dd>
            </div>
            <div className="flex flex-col gap-1">
              <dt className="text-sm font-medium text-ink-600">Banka</dt>
              <dd className="font-medium text-ink-900">{bilgi.banka}</dd>
            </div>
            <div className="flex flex-col gap-1 sm:col-span-2">
              <dt className="text-sm font-medium text-ink-600">Havale açıklaması</dt>
              <dd className="font-semibold text-ink-900">{`Açıklamaya yazın: ${bilgi.aciklama_kodu}`}</dd>
            </div>
          </dl>
        )}

        {bilgi && !yonetici && (
          <Alert tonu="bilgi">Ödeme bildirimi göndermek için yönetici yetkisi gerekir.</Alert>
        )}

        {bilgi && yonetici && (
          <form id="havale-bildirim" onSubmit={bildirimGonder} noValidate className="flex flex-col gap-5 border-t border-kenar pt-6">
            <h3 className="text-lg font-semibold text-ink-900">Ödemeyi bildirin</h3>

            {gonderildi && (
              <Alert tonu="basari" rol="status">
                Bildiriminiz alındı, en geç 1 iş günü içinde hesabınız aktifleşir.
              </Alert>
            )}
            {bildirimHatasi && <Alert tonu="hata">{bildirimHatasi}</Alert>}

            <div className="grid gap-5 sm:grid-cols-2">
              <Field etiket="Dönem" zorunlu>
                <Select value={donem} onChange={(e) => setDonem(e.target.value as OdemeDonemi)}>
                  {(Object.keys(DONEM_ETIKETI) as OdemeDonemi[]).map((d) => (
                    <option key={d} value={d}>
                      {DONEM_ETIKETI[d]}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field etiket="Tutar (TL)" zorunlu ipucu="Havale ettiğiniz tutarı yazın." hata={formHatalari.tutar}>
                <MoneyInput value={tutar} onChange={setTutar} />
              </Field>
              <Field etiket="Ödeme tarihi" zorunlu hata={formHatalari.odemeTarihi}>
                <Input type="date" value={odemeTarihi} max={bugun || undefined} onChange={(e) => setOdemeTarihi(e.target.value)} />
              </Field>
              <Field etiket="Gönderen ad soyad" zorunlu hata={formHatalari.gonderenAd} ipucu="Havaleyi yapan kişi ya da firma.">
                <Input value={gonderenAd} autoComplete="name" onChange={(e) => setGonderenAd(e.target.value)} />
              </Field>
              <Field etiket="Dekont no" ipucu="Varsa banka dekont numarası." hata={formHatalari.dekontNo}>
                <Input value={dekontNo} onChange={(e) => setDekontNo(e.target.value)} />
              </Field>
              <Field etiket="Açıklama" hata={formHatalari.aciklama}>
                <Textarea rows={2} value={aciklama} onChange={(e) => setAciklama(e.target.value)} />
              </Field>
            </div>

            <div className="flex flex-col gap-1.5">
              <Checkbox
                id="havale-sozlesme-onay"
                name="sozlesmeOnay"
                checked={sozlesmeOnay}
                onChange={(e) => setSozlesmeOnay(e.target.checked)}
                required
                aria-invalid={formHatalari.sozlesmeOnay ? true : undefined}
                aria-describedby={formHatalari.sozlesmeOnay ? 'havale-sozlesme-onay-hata' : undefined}
                etiket={
                  <>
                    <Link
                      href="/on-bilgilendirme"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-11 items-center font-medium text-brand-700 underline underline-offset-4"
                    >
                      Ön Bilgilendirme Formu&apos;nu
                    </Link>{' '}
                    ve{' '}
                    <Link
                      href="/mesafeli-satis"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-11 items-center font-medium text-brand-700 underline underline-offset-4"
                    >
                      Mesafeli Satış Sözleşmesi&apos;ni
                    </Link>{' '}
                    okudum, onaylıyorum.
                  </>
                }
              />
              {formHatalari.sozlesmeOnay && (
                <p id="havale-sozlesme-onay-hata" aria-live="polite" className="text-sm font-medium text-danger-700">
                  {formHatalari.sozlesmeOnay}
                </p>
              )}
            </div>

            <div className="sticky bottom-0 -mx-5 -mb-5 border-t border-kenar bg-yuzey px-5 py-4 sm:static sm:mx-0 sm:mb-0 sm:border-0 sm:bg-transparent sm:p-0">
              <Button type="submit" tamGenislik boyut="md" ikon={Send} yukleniyor={gonderiliyor} className="sm:w-auto">
                Bildirimi gönder
              </Button>
            </div>
          </form>
        )}
      </div>
    </Card>
  );
}

