'use client';

import { useEffect, useState, type FormEvent } from 'react';
import { useRouter } from 'next/navigation';
import { Plus, Trash2 } from 'lucide-react';
import { CariSecici } from '@/components/CariSecici';
import { Alert, Button, Card, Field, IconButton, Input, MoneyInput, Select, Textarea, useToast } from '@/components/ui';
import { useBugun } from '@/lib/tarih';
import {
  GECERLILIK_GUN,
  KDV_ORANLARI,
  VARSAYILAN_BIRIM,
  bosSatir,
  dortHaneMetin,
  gunEkle,
  istanbulIso,
  kurusMetin,
  satirHatasiVarMi,
  satirHatalari,
  teklifGovdesi,
  teklifIstegi,
  teklifSatiriTaslagi,
  teklifToplamKurus,
  type KdvOrani,
  type SatirTaslak,
  type StokUrunOzeti,
  type Teklif,
} from '@/lib/teklif';
import { EylemCubugu } from './EylemCubugu';
import { TeklifToplam } from './TeklifToplam';

export function TeklifFormu({ baslangic }: { baslangic?: Teklif }) {
  const router = useRouter();
  const { goster } = useToast();
  const bugun = useBugun(() => istanbulIso(new Date()));
  const [cariId, setCariId] = useState(baslangic?.cari_id ?? '');
  const [tarihSecim, setTarihSecim] = useState<string | null>(baslangic?.tarih ?? null);
  const [gecerlilikSecim, setGecerlilikSecim] = useState<string | null>(
    baslangic ? (baslangic.gecerlilik_tarihi ?? '') : null,
  );
  const [notlar, setNotlar] = useState(baslangic?.notlar ?? '');
  const [satirlar, setSatirlar] = useState<SatirTaslak[]>(() =>
    baslangic ? baslangic.satirlar.map(teklifSatiriTaslagi) : [bosSatir()],
  );
  const [urunler, setUrunler] = useState<StokUrunOzeti[] | null>(null);
  const [urunHatasi, setUrunHatasi] = useState('');
  const [denendi, setDenendi] = useState(false);
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [hata, setHata] = useState('');

  const tarih = tarihSecim ?? bugun;
  const gecerlilik = gecerlilikSecim ?? gunEkle(tarih, GECERLILIK_GUN);

  useEffect(() => {
    let iptal = false;
    teklifIstegi<StokUrunOzeti[]>('/api/stok?aktif=true&limit=500', 'Ürünler yüklenemedi')
      .then((liste) => {
        if (!iptal) setUrunler(liste);
      })
      .catch((err: unknown) => {
        if (!iptal) setUrunHatasi(err instanceof Error ? err.message : 'Ürünler yüklenemedi');
      });
    return () => {
      iptal = true;
    };
  }, []);

  const satirHatalariListesi = satirlar.map(satirHatalari);
  const satirlarGecerli = satirHatalariListesi.every((h) => !satirHatasiVarMi(h));
  const cariHata = cariId ? '' : 'Listeden bir cari seçin';
  const tarihHata = tarih ? '' : 'Tarih girin';
  const gecerlilikHata = !gecerlilik
    ? 'Geçerlilik tarihi girin'
    : tarih && gecerlilik < tarih
      ? 'Geçerlilik tarihi teklif tarihinden önce olamaz'
      : '';
  const toplam = teklifToplamKurus(satirlar);
  const urunIpucu =
    urunHatasi ||
    (urunler === null
      ? 'Ürün listesi yükleniyor'
      : urunler.length === 0
        ? 'Stokta kayıtlı ürün yok'
        : 'Seçince açıklama, birim, fiyat ve KDV doldurulur');

  function satirGuncelle(anahtar: string, yama: Partial<SatirTaslak>) {
    setSatirlar((onceki) => onceki.map((s) => (s.anahtar === anahtar ? { ...s, ...yama } : s)));
  }

  function satirSil(anahtar: string) {
    setSatirlar((onceki) => onceki.filter((s) => s.anahtar !== anahtar));
  }

  function urunSec(anahtar: string, urunId: string) {
    if (urunId === '') {
      satirGuncelle(anahtar, { urunId: null });
      return;
    }
    const urun = urunler?.find((u) => u.id === urunId);
    if (!urun) return;
    satirGuncelle(anahtar, {
      urunId: urun.id,
      aciklama: urun.ad,
      birim: urun.birim || VARSAYILAN_BIRIM,
      birimFiyat: dortHaneMetin(urun.satis_fiyati),
      kdvOrani: KDV_ORANLARI.find((oran) => oran === urun.kdv_orani) ?? 20,
    });
  }

  async function kaydet(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setDenendi(true);
    setHata('');
    if (cariHata || tarihHata || gecerlilikHata || !satirlarGecerli) {
      setHata('Eksik veya hatalı alanları düzeltin');
      return;
    }
    setKaydediliyor(true);
    const govde = JSON.stringify(teklifGovdesi({ cariId, tarih, gecerlilik, notlar, satirlar }));
    try {
      const sonuc = baslangic
        ? await teklifIstegi<Teklif>(`/api/teklif/${baslangic.id}`, 'Teklif kaydedilemedi', { method: 'PATCH', body: govde })
        : await teklifIstegi<Teklif>('/api/teklif', 'Teklif kaydedilemedi', { method: 'POST', body: govde });
      goster({ mesaj: baslangic ? 'Teklif güncellendi' : 'Teklif taslak olarak kaydedildi', tonu: 'basari' });
      router.push(`/teklif/${sonuc.id}`);
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Teklif kaydedilemedi');
      setKaydediliyor(false);
    }
  }

  return (
    <form onSubmit={kaydet} noValidate className="flex flex-col gap-6 pb-44 lg:pb-32">
      {hata && <Alert tonu="hata">{hata}</Alert>}

      <Card baslik="Genel bilgiler">
        <div className="grid gap-5 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <CariSecici id="teklif-cari" label="Cari" value={cariId} onChange={(id) => setCariId(id)} required />
            {denendi && cariHata && (
              <p role="alert" className="mt-1.5 text-sm font-medium text-danger-700">
                {cariHata}
              </p>
            )}
          </div>
          <Field etiket="Tarih" zorunlu hata={denendi ? tarihHata : undefined}>
            <Input type="date" value={tarih} onChange={(e) => setTarihSecim(e.target.value)} />
          </Field>
          <Field
            etiket="Geçerlilik tarihi"
            zorunlu
            ipucu={`Varsayılan: tarihten ${GECERLILIK_GUN} gün sonra`}
            hata={denendi ? gecerlilikHata : undefined}
          >
            <Input type="date" value={gecerlilik} onChange={(e) => setGecerlilikSecim(e.target.value)} />
          </Field>
          <div className="sm:col-span-2">
            <Field etiket="Notlar" ipucu="Ödeme koşulu, teslim süresi gibi bilgiler">
              <Textarea value={notlar} onChange={(e) => setNotlar(e.target.value)} rows={3} maxLength={2000} />
            </Field>
          </div>
        </div>
      </Card>

      <section aria-labelledby="teklif-satirlar-baslik" className="flex flex-col gap-4">
        <h2 id="teklif-satirlar-baslik" className="text-lg font-semibold text-ink-900">
          Satırlar
        </h2>

        {satirlar.map((satir, indeks) => {
          const hatalar = denendi ? satirHatalariListesi[indeks] : {};
          return (
            <Card
              key={satir.anahtar}
              baslik={`Satır ${indeks + 1}`}
              baslikDuzeyi={3}
              eylem={
                <IconButton
                  ikon={Trash2}
                  variant="tehlike"
                  aria-label={`Satır ${indeks + 1} sil`}
                  disabled={satirlar.length === 1}
                  onClick={() => satirSil(satir.anahtar)}
                />
              }
            >
              <div className="grid gap-5 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <Field etiket="Ürün" ipucu={urunIpucu}>
                    <Select
                      value={satir.urunId ?? ''}
                      disabled={!urunler || urunler.length === 0}
                      onChange={(e) => urunSec(satir.anahtar, e.target.value)}
                    >
                      <option value="">{urunler === null ? 'Ürünler yükleniyor' : 'Stoktan seçmeden doldurun'}</option>
                      {(urunler ?? []).map((u) => (
                        <option key={u.id} value={u.id}>
                          {u.kod} · {u.ad}
                        </option>
                      ))}
                    </Select>
                  </Field>
                </div>
                <div className="sm:col-span-2">
                  <Field etiket="Açıklama" zorunlu hata={hatalar?.aciklama}>
                    <Input
                      value={satir.aciklama}
                      maxLength={255}
                      onChange={(e) => satirGuncelle(satir.anahtar, { aciklama: e.target.value })}
                    />
                  </Field>
                </div>
                <Field etiket="Miktar" zorunlu hata={hatalar?.miktar}>
                  <Input
                    inputMode="decimal"
                    autoComplete="off"
                    value={satir.miktar}
                    onChange={(e) => satirGuncelle(satir.anahtar, { miktar: e.target.value })}
                  />
                </Field>
                <Field etiket="Birim" zorunlu hata={hatalar?.birim}>
                  <Input
                    maxLength={16}
                    value={satir.birim}
                    onChange={(e) => satirGuncelle(satir.anahtar, { birim: e.target.value })}
                  />
                </Field>
                <Field etiket="Birim fiyat" zorunlu hata={hatalar?.birimFiyat}>
                  <MoneyInput
                    ondalik={4}
                    value={satir.birimFiyat}
                    onChange={(deger) => satirGuncelle(satir.anahtar, { birimFiyat: deger })}
                  />
                </Field>
                <Field etiket="İskonto (%)" ipucu="Boş bırakırsanız uygulanmaz" hata={hatalar?.iskonto}>
                  <Input
                    inputMode="decimal"
                    autoComplete="off"
                    value={satir.iskonto}
                    onChange={(e) => satirGuncelle(satir.anahtar, { iskonto: e.target.value })}
                  />
                </Field>
                <Field etiket="KDV oranı">
                  <Select
                    value={String(satir.kdvOrani)}
                    onChange={(e) => satirGuncelle(satir.anahtar, { kdvOrani: Number(e.target.value) as KdvOrani })}
                  >
                    {KDV_ORANLARI.map((oran) => (
                      <option key={oran} value={oran}>
                        %{oran}
                      </option>
                    ))}
                  </Select>
                </Field>
              </div>
            </Card>
          );
        })}

        <div>
          <Button variant="ikincil" ikon={Plus} onClick={() => setSatirlar((onceki) => [...onceki, bosSatir()])}>
            Satır ekle
          </Button>
        </div>
      </section>

      <TeklifToplam
        ara={kurusMetin(toplam.ara)}
        iskonto={kurusMetin(toplam.iskonto)}
        kdv={kurusMetin(toplam.kdv)}
        genel={kurusMetin(toplam.genel)}
      />

      <EylemCubugu tutar={kurusMetin(toplam.genel)}>
        <Button type="submit" yukleniyor={kaydediliyor}>
          {baslangic ? 'Değişiklikleri Kaydet' : 'Taslak Kaydet'}
        </Button>
      </EylemCubugu>
    </form>
  );
}
