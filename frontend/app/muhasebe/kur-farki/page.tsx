'use client';

import { useState } from 'react';
import { Alert, Button, Card, Field, Input, OnayPaneli, Stat } from '@/components/ui';
import { apiCall, getErrorMessage } from '@/lib/api';
import { bugunIso, Fis } from '@/lib/muhasebe';
import { useOturumKontrol } from '@/app/muhasebe/rapor/RaporOrtak';
import {
  HataKutusu,
  KayitTablosu,
  RaporHucre,
  RaporSayfasi,
} from '@/app/muhasebe/rapor/RaporKabugu';
import { tarihGoster, tutarGoster } from '@/lib/muhasebe-rapor';
import { paraMetin } from '@/lib/bicim';
import { useVarsayilanTarih } from '@/lib/tarih';

interface DegerlemeSatir {
  cari_id: string;
  unvan: string;
  para_birimi: string;
  hesap_kodu: string;
  acik_doviz: string;
  kur: string | null;
  kur_tarihi: string | null;
  guncel_tl: string;
  tasinan_tl: string;
  fark: string;
}

interface DegerlemeYanit {
  tarih: string;
  satirlar: DegerlemeSatir[];
  eksik_kurlar: string[];
  eksik_maliyet: string[];
  toplam_fark: string;
  fis: Fis | null;
}

interface GerceklesenSatir {
  cari_id: string;
  unvan: string;
  para_birimi: string;
  hesap_kodu: string;
  kapanan_doviz: string;
  fatura_tl: string;
  tahsilat_tl: string;
  fark: string;
}

interface GerceklesenYanit {
  baslangic: string;
  bitis: string;
  satirlar: GerceklesenSatir[];
  toplam_fark: string;
  eksik: string[];
  notlar: string[];
}

interface KesimSatir {
  cari_id: string;
  unvan: string;
  para_birimi: string;
  hesap_kodu: string;
  tutar: string;
}

interface KesimYanit {
  bitis: string;
  satirlar: KesimSatir[];
  fis: Fis | null;
}

function hataMetni(err: unknown): string {
  return err instanceof Error ? err.message : 'İşlem tamamlanamadı';
}

function ayBasiIso(iso: string): string {
  return `${iso.slice(0, 8)}01`;
}

async function istek<T>(endpoint: string, init?: RequestInit): Promise<T> {
  const response = await apiCall(endpoint, init);
  if (!response.ok) {
    throw new Error(await getErrorMessage(response, 'İşlem tamamlanamadı'));
  }
  return (await response.json()) as T;
}

interface OnayBekleyen {
  tur: 'degerleme' | 'kesim';
  tarih: string;
}

function onayMetni(onay: OnayBekleyen): string {
  return onay.tur === 'degerleme'
    ? `${tarihGoster(onay.tarih)} tarihi için kur değerlemesi fişi kesilecek. Devam edilsin mi?`
    : `${tarihGoster(onay.tarih)} tarihi için gerçekleşen kur farkı fişi kesilecek. Devam edilsin mi?`;
}

function FisOzeti({ fis }: { fis: Fis }) {
  return <Alert tonu="basari">Fiş oluşturuldu: {fis.yil}/{fis.fis_no} ({tarihGoster(fis.tarih)})</Alert>;
}

function KurFarkiIcerik() {
  useOturumKontrol();
  const [tarih, setTarih] = useVarsayilanTarih(bugunIso);
  const [degerleme, setDegerleme] = useState<DegerlemeYanit | null>(null);
  const [degerlemeHata, setDegerlemeHata] = useState('');
  const [degerlemeMesaj, setDegerlemeMesaj] = useState('');
  const [bas, setBas] = useVarsayilanTarih(() => ayBasiIso(bugunIso()));
  const [bit, setBit] = useVarsayilanTarih(bugunIso);
  const [rapor, setRapor] = useState<GerceklesenYanit | null>(null);
  const [raporHata, setRaporHata] = useState('');
  const [kesim, setKesim] = useState<KesimYanit | null>(null);
  const [kesimHata, setKesimHata] = useState('');
  const [kesimMesaj, setKesimMesaj] = useState('');
  const [mesgul, setMesgul] = useState(false);
  const [onay, setOnay] = useState<OnayBekleyen | null>(null);

  async function degerlemeOnizle() {
    setDegerlemeHata('');
    setDegerlemeMesaj('');
    setMesgul(true);
    try {
      setDegerleme(await istek<DegerlemeYanit>(`/api/muhasebe/kur-farki/degerleme?tarih=${tarih}`));
    } catch (err) {
      setDegerleme(null);
      setDegerlemeHata(hataMetni(err));
    } finally {
      setMesgul(false);
    }
  }

  function degerlemeOnayIste() {
    if (!tarih) return;
    setOnay({ tur: 'degerleme', tarih });
  }

  async function degerlemeFisKes(degerlemeTarihi: string) {
    setDegerlemeHata('');
    setDegerlemeMesaj('');
    setMesgul(true);
    try {
      const yanit = await istek<DegerlemeYanit>('/api/muhasebe/kur-farki/degerleme', {
        method: 'POST',
        body: JSON.stringify({ tarih: degerlemeTarihi }),
      });
      setDegerleme(yanit);
      setDegerlemeMesaj(yanit.fis ? '' : 'Değerleme farkı yok, fiş oluşturulmadı.');
    } catch (err) {
      setDegerlemeHata(hataMetni(err));
    } finally {
      setMesgul(false);
    }
  }

  async function raporla() {
    setRaporHata('');
    setMesgul(true);
    try {
      setRapor(await istek<GerceklesenYanit>(`/api/muhasebe/kur-farki/gerceklesen?baslangic=${bas}&bitis=${bit}`));
    } catch (err) {
      setRapor(null);
      setRaporHata(hataMetni(err));
    } finally {
      setMesgul(false);
    }
  }

  async function kesimOnizle() {
    setKesimHata('');
    setKesimMesaj('');
    setMesgul(true);
    try {
      setKesim(await istek<KesimYanit>(`/api/muhasebe/kur-farki/gerceklesen/kesim?bitis=${bit}`));
    } catch (err) {
      setKesim(null);
      setKesimHata(hataMetni(err));
    } finally {
      setMesgul(false);
    }
  }

  function kesimOnayIste() {
    if (!bit) return;
    setOnay({ tur: 'kesim', tarih: bit });
  }

  async function kesimFisKes(kesimTarihi: string) {
    setKesimHata('');
    setKesimMesaj('');
    setMesgul(true);
    try {
      const yanit = await istek<KesimYanit>('/api/muhasebe/kur-farki/gerceklesen/kesim', {
        method: 'POST',
        body: JSON.stringify({ bitis: kesimTarihi }),
      });
      setKesim(yanit);
      setKesimMesaj(yanit.fis ? '' : 'Kesilecek gerçekleşen kur farkı yok, fiş oluşturulmadı.');
    } catch (err) {
      setKesimHata(hataMetni(err));
    } finally {
      setMesgul(false);
    }
  }

  function onayUygula() {
    if (!onay) return;
    const secim = onay;
    setOnay(null);
    if (secim.tur === 'degerleme') void degerlemeFisKes(secim.tarih);
    else void kesimFisKes(secim.tarih);
  }

  return (
    <RaporSayfasi
      baslik="Kur Farkı"
      aciklama="Dövizli cari bakiyelerin kur değerlemesi ve gerçekleşen kur farkı fişleri."
    >
      <Card
        baslik="1. Dönem sonu kur değerlemesi (VUK 280)"
        aciklama="Dövizli cari bakiyeler, seçilen tarihteki TCMB döviz alış kuru (veya firma kuru) ile değerlenir. Fark kadar 120/320 ile 646/656 arasında fiş kesilir. Aynı tarih için ikinci değerleme yapılamaz."
      >
        <div className="flex flex-col gap-4 sm:flex-row sm:flex-wrap sm:items-end">
          <Field etiket="Değerleme tarihi" className="sm:w-56">
            <Input type="date" value={tarih} onChange={(e) => setTarih(e.target.value)} />
          </Field>
          <div className="flex flex-wrap gap-2 sm:ms-auto">
            <Button variant="ikincil" boyut="sm" onClick={degerlemeOnizle} disabled={mesgul || !tarih}>
              Önizle
            </Button>
            <Button boyut="sm" onClick={degerlemeOnayIste} disabled={mesgul || !tarih}>
              Onayla ve fiş kes
            </Button>
          </div>
        </div>
      </Card>

      {onay?.tur === 'degerleme' && (
        <OnayPaneli
          baslik="Kur değerlemesi fişi"
          mesaj={onayMetni(onay)}
          onayMetni="Evet, fiş kes"
          onOnay={onayUygula}
          onVazgec={() => setOnay(null)}
        />
      )}

      {degerlemeHata && <HataKutusu mesaj={degerlemeHata} />}
      {degerlemeMesaj && <Alert tonu="bilgi">{degerlemeMesaj}</Alert>}
      {degerleme?.fis && <FisOzeti fis={degerleme.fis} />}

      {degerleme !== null && (
        <Card baslik="Değerleme sonucu" aciklama={`${tarihGoster(degerleme.tarih)} tarihi itibarıyla`}>
          <div className="flex flex-col gap-4">
            {degerleme.eksik_kurlar.length > 0 && (
              <HataKutusu mesaj={`Kur bulunamadı: ${degerleme.eksik_kurlar.join(', ')}. Değerleme yapılamaz.`} />
            )}
            {degerleme.eksik_maliyet.length > 0 && (
              <HataKutusu
                mesaj={`Maliyet hesaplanamadı (fatura yok): ${degerleme.eksik_maliyet.join(', ')}. Bu cariler atlanır.`}
              />
            )}
            <KayitTablosu
              etiket="Kur değerlemesi satırları"
              satirSayisi={degerleme.satirlar.length}
              kolonlar={[
                { etiket: 'Cari', sabit: true },
                { etiket: 'PB' },
                { etiket: 'Hesap' },
                { etiket: 'Açık döviz', sag: true },
                { etiket: 'Kur', sag: true },
                { etiket: 'Güncel TL', sag: true },
                { etiket: 'Taşınan TL', sag: true },
                { etiket: 'Kur farkı', sag: true },
              ]}
            >
              {degerleme.satirlar.map((s) => (
                <tr key={`${s.cari_id}-${s.para_birimi}`}>
                  <RaporHucre sabit>{s.unvan}</RaporHucre>
                  <RaporHucre mono>{s.para_birimi}</RaporHucre>
                  <RaporHucre mono>{s.hesap_kodu}</RaporHucre>
                  <RaporHucre sag tutar>{paraMetin(s.acik_doviz, { ondalik: 4 })}</RaporHucre>
                  <RaporHucre sag tutar>{s.kur === null ? '-' : paraMetin(s.kur, { ondalik: 4 })}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.guncel_tl)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.tasinan_tl)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.fark)}</RaporHucre>
                </tr>
              ))}
            </KayitTablosu>
            {degerleme.satirlar.length > 0 && (
              <Stat etiket="Toplam kur farkı" deger={`${tutarGoster(degerleme.toplam_fark)} TL`} tutar />
            )}
          </div>
        </Card>
      )}

      <Card
        baslik="2. Gerçekleşen kur farkı"
        aciklama="Dövizli faturanın dövizli tahsilat veya ödemeyle kapanmasında oluşan TL farkıdır. Fatura kuru ağırlıklı ortalama alınarak hesaplanır. Fiş kesmek için bitiş tarihi kullanılır."
      >
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-4 sm:flex-row sm:flex-wrap sm:items-end">
            <Field etiket="Başlangıç" className="sm:w-56">
              <Input type="date" value={bas} onChange={(e) => setBas(e.target.value)} />
            </Field>
            <Field etiket="Bitiş" className="sm:w-56">
              <Input type="date" value={bit} onChange={(e) => setBit(e.target.value)} />
            </Field>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button boyut="sm" onClick={raporla} disabled={mesgul || !bas || !bit}>
              Raporla
            </Button>
            <Button variant="ikincil" boyut="sm" onClick={kesimOnizle} disabled={mesgul || !bit}>
              Fiş önizle
            </Button>
            <Button variant="ikincil" boyut="sm" onClick={kesimOnayIste} disabled={mesgul || !bit}>
              Kur farkı fişi kes
            </Button>
          </div>
        </div>
      </Card>

      {onay?.tur === 'kesim' && (
        <OnayPaneli
          baslik="Kur farkı fişi"
          mesaj={onayMetni(onay)}
          onayMetni="Evet, fiş kes"
          onOnay={onayUygula}
          onVazgec={() => setOnay(null)}
        />
      )}

      {raporHata && <HataKutusu mesaj={raporHata} />}
      {kesimHata && <HataKutusu mesaj={kesimHata} />}
      {kesimMesaj && <Alert tonu="bilgi">{kesimMesaj}</Alert>}
      {kesim?.fis && <FisOzeti fis={kesim.fis} />}

      {rapor !== null && (
        <Card baslik="Gerçekleşen kur farkı raporu">
          <div className="flex flex-col gap-4">
            {rapor.eksik.length > 0 && (
              <HataKutusu mesaj={`Fatura kuru bulunamadığı için hesaplanamayan cariler: ${rapor.eksik.join(', ')}`} />
            )}
            <KayitTablosu
              etiket="Gerçekleşen kur farkı satırları"
              satirSayisi={rapor.satirlar.length}
              kolonlar={[
                { etiket: 'Cari', sabit: true },
                { etiket: 'PB' },
                { etiket: 'Hesap' },
                { etiket: 'Kapanan döviz', sag: true },
                { etiket: 'Fatura TL', sag: true },
                { etiket: 'Tahsilat/Ödeme TL', sag: true },
                { etiket: 'Gerçekleşen fark', sag: true },
              ]}
            >
              {rapor.satirlar.map((s) => (
                <tr key={`${s.cari_id}-${s.para_birimi}`}>
                  <RaporHucre sabit>{s.unvan}</RaporHucre>
                  <RaporHucre mono>{s.para_birimi}</RaporHucre>
                  <RaporHucre mono>{s.hesap_kodu}</RaporHucre>
                  <RaporHucre sag tutar>{paraMetin(s.kapanan_doviz, { ondalik: 4 })}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.fatura_tl)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.tahsilat_tl)}</RaporHucre>
                  <RaporHucre sag tutar>{tutarGoster(s.fark)}</RaporHucre>
                </tr>
              ))}
            </KayitTablosu>
            {rapor.satirlar.length > 0 && (
              <Stat etiket="Toplam gerçekleşen fark" deger={`${tutarGoster(rapor.toplam_fark)} TL`} tutar />
            )}
            {rapor.notlar.length > 0 && (
              <ul className="list-disc ps-5 text-base text-ink-700">
                {rapor.notlar.map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
            )}
          </div>
        </Card>
      )}

      {kesim !== null && (
        <Card
          baslik="Fiş önizleme"
          aciklama={`${tarihGoster(kesim.bitis)} itibarıyla, daha önce kesilmemiş tutarlar`}
        >
          <KayitTablosu
            etiket="Kur farkı fişi önizleme satırları"
            satirSayisi={kesim.satirlar.length}
            kolonlar={[
              { etiket: 'Cari', sabit: true },
              { etiket: 'PB' },
              { etiket: 'Hesap' },
              { etiket: 'Kesilecek tutar', sag: true },
            ]}
          >
            {kesim.satirlar.map((s) => (
              <tr key={`${s.cari_id}-${s.para_birimi}`}>
                <RaporHucre sabit>{s.unvan}</RaporHucre>
                <RaporHucre mono>{s.para_birimi}</RaporHucre>
                <RaporHucre mono>{s.hesap_kodu}</RaporHucre>
                <RaporHucre sag tutar>{tutarGoster(s.tutar)}</RaporHucre>
              </tr>
            ))}
          </KayitTablosu>
        </Card>
      )}
    </RaporSayfasi>
  );
}

export default function KurFarkiPage() {
  return <KurFarkiIcerik />;
}
