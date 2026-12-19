'use client';

import { FormEvent, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { benBilgisi } from '@/lib/kullanici';
import { hasSession } from '@/lib/api';
import {
  AYDINLATMA_MIN_UZUNLUK,
  AydinlatmaMetni,
  EnvanterSatir,
  KisiSorguSonuc,
  KvkkIslem,
  SorguTuru,
  aydinlatmaGetir,
  aydinlatmaKaydet,
  alanEtiketi,
  envanterGetir,
  islemleriGetir,
  kisiIndir,
  kisiSorgula,
} from '@/lib/kvkk';
import { BUTON_BIRINCIL, BUTON_IKINCIL, HataKutusu } from '@/app/muhasebe/rapor/RaporOrtak';

const TARIH = new Intl.DateTimeFormat('tr-TR', { timeZone: 'Europe/Istanbul', day: '2-digit', month: '2-digit', year: 'numeric' });
const SAAT = new Intl.DateTimeFormat('tr-TR', { timeZone: 'Europe/Istanbul', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });

function tarihGoster(iso: string): string {
  const t = Date.parse(iso);
  return Number.isNaN(t) ? iso : TARIH.format(new Date(t));
}

function zamanGoster(iso: string): string {
  const t = Date.parse(iso);
  return Number.isNaN(t) ? iso : SAAT.format(new Date(t));
}

const inputSinif = 'w-full px-3 py-2 border border-gray-300 rounded focus:ring-2 focus:ring-blue-500 focus:border-transparent';
const bolumBasligi = 'mb-3 text-lg font-semibold text-gray-900';

function OzetKarti({ etiket, sayi }: { etiket: string; sayi: number }) {
  return (
    <div className="rounded border border-gray-200 bg-white p-4 text-center">
      <div className="text-2xl font-bold text-gray-900">{sayi}</div>
      <div className="text-sm text-gray-600">{etiket}</div>
    </div>
  );
}

function SorguBolumu() {
  const [tur, setTur] = useState<SorguTuru>('tckn');
  const [deger, setDeger] = useState('');
  const [sonuc, setSonuc] = useState<KisiSorguSonuc | null>(null);
  const [hata, setHata] = useState('');
  const [mesgul, setMesgul] = useState(false);
  const [indirmeHata, setIndirmeHata] = useState('');

  function sorgula(e: FormEvent) {
    e.preventDefault();
    setHata('');
    setIndirmeHata('');
    setMesgul(true);
    kisiSorgula(tur, deger)
      .then(setSonuc)
      .catch((err: unknown) => {
        setSonuc(null);
        setHata(err instanceof Error ? err.message : 'Sorgu yapılamadı');
      })
      .finally(() => setMesgul(false));
  }

  async function indir(bicim: 'json' | 'xlsx') {
    setIndirmeHata('');
    try {
      await kisiIndir(tur, deger, bicim);
    } catch (err) {
      setIndirmeHata(err instanceof Error ? err.message : 'Dosya indirilemedi');
    }
  }

  return (
    <section className="mb-8 rounded bg-white p-6 shadow-sm">
      <h2 className={bolumBasligi}>Veri sahibi bilgi talebi</h2>
      <p className="mb-4 text-sm text-gray-600">
        Bir kişinin TCKN veya e-posta adresiyle firmanızda tutulan kayıtları listelenir. Her sorgu denetim kaydına
        yazılır. Sonuç yalnızca bu firmanın verisini içerir.
      </p>
      <form onSubmit={sorgula} className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-[180px_1fr_auto] sm:items-end">
        <label className="block text-sm">
          <span className="mb-1 block text-gray-700">Sorgu türü</span>
          <select className={inputSinif} value={tur} onChange={(e) => setTur(e.target.value as SorguTuru)}>
            <option value="tckn">TCKN</option>
            <option value="email">E-posta</option>
          </select>
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-gray-700">{tur === 'tckn' ? 'TCKN (11 hane)' : 'E-posta'}</span>
          <input
            className={inputSinif}
            value={deger}
            onChange={(e) => setDeger(e.target.value)}
            inputMode={tur === 'tckn' ? 'numeric' : 'email'}
            maxLength={tur === 'tckn' ? 11 : 255}
            required
          />
        </label>
        <button type="submit" className={BUTON_BIRINCIL} disabled={mesgul || deger.trim() === ''}>
          {mesgul ? 'Sorgulanıyor...' : 'Sorgula'}
        </button>
      </form>

      {hata && <HataKutusu mesaj={hata} />}
      {indirmeHata && <HataKutusu mesaj={indirmeHata} />}

      {sonuc && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-gray-700">
              Sorgu değeri: <span className="font-mono">{sonuc.sorgu_degeri_maske}</span> · Üretilme:{' '}
              {zamanGoster(sonuc.uretilme)}
            </p>
            <div className="flex gap-2">
              <button type="button" className={BUTON_IKINCIL} onClick={() => indir('json')}>
                JSON indir
              </button>
              <button type="button" className={BUTON_IKINCIL} onClick={() => indir('xlsx')}>
                Excel indir
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <OzetKarti etiket="Cari" sayi={sonuc.ozet.cari} />
            <OzetKarti etiket="Fatura" sayi={sonuc.ozet.fatura} />
            <OzetKarti etiket="İrsaliye" sayi={sonuc.ozet.irsaliye} />
            <OzetKarti etiket="Pazaryeri siparişi" sayi={sonuc.ozet.pazaryeri_siparisi} />
          </div>

          {sonuc.cariler.length > 0 && (
            <div>
              <h3 className="mb-2 font-medium text-gray-800">Cariler</h3>
              <ul className="divide-y divide-gray-200 rounded border border-gray-200 text-sm">
                {sonuc.cariler.map((c) => (
                  <li key={c.id} className="px-4 py-2">
                    <span className="font-medium">{c.unvan}</span> · {c.tip === 'musteri' ? 'Müşteri' : 'Tedarikçi'}
                    {c.vergi_no ? ` · ${c.vergi_no}` : ''}
                    {c.email ? ` · ${c.email}` : ''}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {sonuc.faturalar.length > 0 && (
            <div>
              <h3 className="mb-2 font-medium text-gray-800">Faturalar</h3>
              <ul className="divide-y divide-gray-200 rounded border border-gray-200 text-sm">
                {sonuc.faturalar.map((f) => (
                  <li key={f.id} className="px-4 py-2">
                    {f.no ?? 'Taslak'} · {tarihGoster(f.tarih)} · {f.durum} · {f.genel_toplam} {f.para_birimi}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {sonuc.irsaliyeler.length > 0 && (
            <div>
              <h3 className="mb-2 font-medium text-gray-800">İrsaliyeler</h3>
              <ul className="divide-y divide-gray-200 rounded border border-gray-200 text-sm">
                {sonuc.irsaliyeler.map((i) => (
                  <li key={i.id} className="px-4 py-2">
                    {i.no ?? 'Taslak'} · {tarihGoster(i.tarih)} · {i.durum}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {sonuc.pazaryeri_siparisleri.length > 0 && (
            <div>
              <h3 className="mb-2 font-medium text-gray-800">Pazaryeri siparişleri</h3>
              <ul className="divide-y divide-gray-200 rounded border border-gray-200 text-sm">
                {sonuc.pazaryeri_siparisleri.map((s) => (
                  <li key={s.id} className="px-4 py-2">
                    {s.siparis_no} · {s.pazaryeri} · {tarihGoster(s.siparis_tarihi)} · {s.durum}
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-gray-500">Ham sipariş verisi JSON ve Excel dosyalarında yer alır.</p>
            </div>
          )}

          {sonuc.ozet.cari + sonuc.ozet.fatura + sonuc.ozet.irsaliye + sonuc.ozet.pazaryeri_siparisi === 0 && (
            <p className="text-sm text-gray-600">Bu bilgilerle eşleşen kayıt bulunamadı.</p>
          )}
        </div>
      )}
    </section>
  );
}

function AydinlatmaBolumu() {
  const [kayit, setKayit] = useState<AydinlatmaMetni | null>(null);
  const [taslak, setTaslak] = useState('');
  const [hata, setHata] = useState('');
  const [mesaj, setMesaj] = useState('');
  const [kaydediliyor, setKaydediliyor] = useState(false);

  useEffect(() => {
    let iptal = false;
    aydinlatmaGetir()
      .then((veri) => {
        if (iptal) return;
        setKayit(veri);
        setTaslak(veri.metin);
      })
      .catch((err: unknown) => {
        if (!iptal) setHata(err instanceof Error ? err.message : 'Aydınlatma metni alınamadı');
      });
    return () => {
      iptal = true;
    };
  }, []);

  function kaydet(e: FormEvent) {
    e.preventDefault();
    setHata('');
    setMesaj('');
    setKaydediliyor(true);
    aydinlatmaKaydet(taslak)
      .then((veri) => {
        setKayit(veri);
        setTaslak(veri.metin);
        setMesaj('Aydınlatma metni kaydedildi.');
      })
      .catch((err: unknown) => setHata(err instanceof Error ? err.message : 'Kaydedilemedi'))
      .finally(() => setKaydediliyor(false));
  }

  return (
    <section className="mb-8 rounded bg-white p-6 shadow-sm">
      <h2 className={bolumBasligi}>Aydınlatma metni şablonu</h2>
      <p className="mb-3 text-sm text-gray-600">
        Bu metin, firmanızın kendi müşterilerine göstereceği aydınlatma metni için bir şablondur. Firma başına saklanır;
        kullanılmadan önce firma bilgileriyle düzenlenmeli ve hukukçu veya müşavir tarafından teyit edilmelidir.
      </p>
      {kayit?.varsayilan && (
        <div role="note" className="mb-3 rounded border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Bu metin varsayılan taslaktır. Hukukçu teyidi gerekir; köşeli parantez içindeki alanları doldurun.
        </div>
      )}
      {hata && <HataKutusu mesaj={hata} />}
      {mesaj && (
        <div role="status" className="mb-3 rounded border border-green-300 bg-green-50 px-4 py-3 text-green-800">
          {mesaj}
        </div>
      )}
      <form onSubmit={kaydet} className="space-y-3">
        <label className="block text-sm">
          <span className="mb-1 block text-gray-700">Metin</span>
          <textarea
            className={`${inputSinif} min-h-[260px] font-mono text-sm`}
            value={taslak}
            onChange={(e) => setTaslak(e.target.value)}
            aria-label="Aydınlatma metni"
          />
        </label>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs text-gray-500">
            {kayit && !kayit.varsayilan && kayit.guncelleme_zamani
              ? `Son güncelleme: ${zamanGoster(kayit.guncelleme_zamani)}`
              : 'Henüz kaydedilmiş bir metin yok.'}
          </span>
          <button
            type="submit"
            className={BUTON_BIRINCIL}
            disabled={kaydediliyor || taslak.trim().length < AYDINLATMA_MIN_UZUNLUK}
          >
            {kaydediliyor ? 'Kaydediliyor...' : 'Metni kaydet'}
          </button>
        </div>
      </form>
    </section>
  );
}

function EnvanterBolumu() {
  const [satirlar, setSatirlar] = useState<EnvanterSatir[]>([]);
  const [hata, setHata] = useState('');

  useEffect(() => {
    let iptal = false;
    envanterGetir()
      .then((veri) => {
        if (!iptal) setSatirlar(veri);
      })
      .catch((err: unknown) => {
        if (!iptal) setHata(err instanceof Error ? err.message : 'Envanter alınamadı');
      });
    return () => {
      iptal = true;
    };
  }, []);

  return (
    <section className="mb-8 rounded bg-white p-6 shadow-sm">
      <h2 className={bolumBasligi}>Veri işleme envanteri</h2>
      <p className="mb-4 text-sm text-gray-600">
        Sistemde kişisel veri içeren kategoriler ve bunların bulunduğu modüller. Bu liste bilgilendirme amaçlıdır.
      </p>
      {hata && <HataKutusu mesaj={hata} />}
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm">
          <thead>
            <tr className="border-b text-left text-gray-600">
              <th className="px-3 py-2">Kategori</th>
              <th className="px-3 py-2">Veri</th>
              <th className="px-3 py-2">Modül</th>
              <th className="px-3 py-2">Anonimleştirme</th>
            </tr>
          </thead>
          <tbody>
            {satirlar.map((s) => (
              <tr key={s.kategori} className="border-b align-top">
                <td className="px-3 py-2 font-medium text-gray-900">{s.kategori}</td>
                <td className="px-3 py-2 text-gray-700">{s.veri.join(', ')}</td>
                <td className="px-3 py-2 font-mono text-xs text-gray-700">{s.modul}</td>
                <td className="px-3 py-2 text-gray-700">{s.anonimlestirme}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function IslemGecmisiBolumu() {
  const [islemler, setIslemler] = useState<KvkkIslem[]>([]);
  const [hata, setHata] = useState('');

  useEffect(() => {
    let iptal = false;
    islemleriGetir()
      .then((veri) => {
        if (!iptal) setIslemler(veri);
      })
      .catch((err: unknown) => {
        if (!iptal) setHata(err instanceof Error ? err.message : 'İşlem kayıtları alınamadı');
      });
    return () => {
      iptal = true;
    };
  }, []);

  return (
    <section className="rounded bg-white p-6 shadow-sm">
      <h2 className={bolumBasligi}>Anonimleştirme kayıtları</h2>
      <p className="mb-4 text-sm text-gray-600">Bu kayıtlar değiştirilemez ve silinemez.</p>
      {hata && <HataKutusu mesaj={hata} />}
      {islemler.length === 0 && !hata && <p className="text-sm text-gray-600">Henüz anonimleştirme yapılmadı.</p>}
      <ul className="divide-y divide-gray-200 text-sm">
        {islemler.map((k) => (
          <li key={k.id} className="py-3">
            <div className="font-medium text-gray-900">
              {zamanGoster(k.created_at)} · {k.etiket}
            </div>
            <div className="text-gray-700">Değişen: {k.degisen_alanlar.map(alanEtiketi).join(', ') || '-'}</div>
            <div className="text-gray-600">
              Korunan: {k.korunan_alanlar.map((a) => a.alan).join(', ') || '-'}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function KvkkIcerik() {
  const router = useRouter();
  const [yetkili, setYetkili] = useState<boolean | null>(null);

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    let iptal = false;
    benBilgisi()
      .then((kullanici) => {
        if (!iptal) setYetkili(!!kullanici?.roles.includes('yonetici'));
      })
      .catch(() => {
        if (!iptal) setYetkili(false);
      });
    return () => {
      iptal = true;
    };
  }, [router]);

  return (
    <div className="w-full">
      <div className="mx-auto max-w-5xl px-4 py-8">
        <h1 className="mb-2 text-3xl font-bold text-gray-900">KVKK</h1>
        <p className="mb-6 text-sm text-gray-600">
          Kişisel verilerin sorgulanması, anonimleştirilmesi ve aydınlatma metni yönetimi. Bu sayfa yalnızca
          yöneticiler içindir.
        </p>

        {yetkili === null && <p className="text-gray-600">Yükleniyor...</p>}
        {yetkili === false && <HataKutusu mesaj="Bu sayfa için yönetici yetkisi gerekir" />}
        {yetkili && (
          <>
            <SorguBolumu />
            <AydinlatmaBolumu />
            <EnvanterBolumu />
            <IslemGecmisiBolumu />
          </>
        )}
      </div>
    </div>
  );
}

export default function KvkkPage() {
  return <KvkkIcerik />;
}
