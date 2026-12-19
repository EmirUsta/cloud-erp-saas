'use client';

import { Fragment, useCallback, useEffect, useState, type FormEvent } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { apiJson, hasSession} from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import { benBilgisi } from '@/lib/kullanici';
import { tarihMetin } from '@/lib/bicim';
import {
  Baglanti,
  DURUM_ETIKET,
  DURUM_SINIF,
  EslemesizSatir,
  Esleme,
  FaturalaSonuc,
  PAZARYERI_ETIKET,
  PAZARYERI_SECENEKLERI,
  PazaryeriAdi,
  PazaryeriHatasi,
  Saglayici,
  Siparis,
  TopluSonuc,
  baglantiEkle,
  baglantiSil,
  baglantilariGetir,
  eslemeEkle,
  eslemeSil,
  eslemeleriGetir,
  faturala,
  saglayicilariGetir,
  senkronEt,
  siparisleriGetir,
  topluFaturala,
  tutarGoster,
} from '@/lib/pazaryeri';

interface UrunSecim {
  id: string;
  kod: string;
  ad: string;
}

interface EslemeBekleyen {
  siparisId: string;
  siparisNo: string;
  pazaryeri: PazaryeriAdi;
  satirlar: EslemesizSatir[];
}

interface SonFatura extends FaturalaSonuc {
  siparisNo: string;
}

const BOS_BAGLANTI = { pazaryeri: 'mock' as PazaryeriAdi, ad: '', api_anahtar: '', api_gizli: '' };
const BOS_ESLEME = { pazaryeri: 'mock' as PazaryeriAdi, barkod: '', stok_kodu: '', urun_id: '' };
const DURUM_SECENEKLERI = ['yeni', 'faturalandi', 'iptal', 'hata'];

const inputSinif =
  'w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent';
const butonSinif =
  'px-4 py-2 bg-blue-600 text-white font-medium rounded-lg hover:bg-blue-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed';
const ikincilButon =
  'px-3 py-1.5 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 text-sm disabled:opacity-50';

export default function PazaryeriPage() {
  const router = useRouter();
  const tenantView = useTenantView();
  const [yonetici, setYonetici] = useState(false);
  const [saglayicilar, setSaglayicilar] = useState<Saglayici[]>([]);
  const [baglantilar, setBaglantilar] = useState<Baglanti[]>([]);
  const [siparisler, setSiparisler] = useState<Siparis[]>([]);
  const [eslemeler, setEslemeler] = useState<Esleme[]>([]);
  const [urunler, setUrunler] = useState<UrunSecim[]>([]);
  const [durumFiltre, setDurumFiltre] = useState('');
  const [secili, setSecili] = useState<Set<string>>(new Set());
  const [acik, setAcik] = useState<string | null>(null);
  const [eslemeBekleyen, setEslemeBekleyen] = useState<EslemeBekleyen | null>(null);
  const [eslemeTaslak, setEslemeTaslak] = useState<Record<number, string>>({});
  const [sonFatura, setSonFatura] = useState<SonFatura | null>(null);
  const [topluSonuclar, setTopluSonuclar] = useState<TopluSonuc[] | null>(null);
  const [silinecekBaglanti, setSilinecekBaglanti] = useState<Baglanti | null>(null);
  const [yeniBaglanti, setYeniBaglanti] = useState(BOS_BAGLANTI);
  const [yeniEsleme, setYeniEsleme] = useState(BOS_ESLEME);
  const [mesaj, setMesaj] = useState('');
  const [hata, setHata] = useState('');
  const [mesgul, setMesgul] = useState<string | null>(null);

  const yenile = useCallback(async () => {
    const [b, s, e] = await Promise.all([
      baglantilariGetir(),
      siparisleriGetir(durumFiltre),
      eslemeleriGetir(),
    ]);
    setBaglantilar(b);
    setSiparisler(s);
    setEslemeler(e);
  }, [durumFiltre]);

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    let iptal = false;
    Promise.all([benBilgisi(), saglayicilariGetir(), apiJson<UrunSecim[]>('/api/stok').catch(() => [])])
      .then(([kullanici, sagla, urunListesi]) => {
        if (iptal) return;
        setYonetici(!!kullanici?.roles.includes('yonetici'));
        setSaglayicilar(sagla);
        setUrunler(urunListesi);
      })
      .catch(() => undefined);
    return () => {
      iptal = true;
    };
  }, [router]);

  useEffect(() => {
    if (!hasSession()) return;
    let iptal = false;
    Promise.all([baglantilariGetir(), siparisleriGetir(durumFiltre), eslemeleriGetir()])
      .then(([b, s, e]) => {
        if (iptal) return;
        setBaglantilar(b);
        setSiparisler(s);
        setEslemeler(e);
      })
      .catch((err: unknown) => {
        if (!iptal) setHata(err instanceof Error ? err.message : 'Veriler yüklenemedi');
      });
    return () => {
      iptal = true;
    };
  }, [durumFiltre]);

  async function islem(anahtar: string, is: () => Promise<void>) {
    setMesgul(anahtar);
    setHata('');
    setMesaj('');
    try {
      await is();
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'İşlem başarısız');
    } finally {
      setMesgul(null);
    }
  }

  function baglantiGonder(e: FormEvent) {
    e.preventDefault();
    const gerekiyor = yeniBaglanti.pazaryeri !== 'mock';
    if (!yeniBaglanti.ad.trim()) {
      setHata('Bağlantı adı zorunludur');
      return;
    }
    if (gerekiyor && yeniBaglanti.api_anahtar.trim().length < 4) {
      setHata('API anahtarı en az 4 karakter olmalıdır');
      return;
    }
    islem('baglanti-ekle', async () => {
      await baglantiEkle({
        pazaryeri: yeniBaglanti.pazaryeri,
        ad: yeniBaglanti.ad.trim(),
        api_anahtar: gerekiyor ? yeniBaglanti.api_anahtar.trim() : undefined,
        api_gizli: gerekiyor && yeniBaglanti.api_gizli.trim() ? yeniBaglanti.api_gizli.trim() : undefined,
      });
      setYeniBaglanti(BOS_BAGLANTI);
      setMesaj('Bağlantı eklendi');
      await yenile();
    });
  }

  function baglantiKaldirOnayla(b: Baglanti) {
    setSilinecekBaglanti(null);
    islem(`sil-${b.id}`, async () => {
      await baglantiSil(b.id);
      setMesaj('Bağlantı silindi');
      await yenile();
    });
  }

  function senkronla(b: Baglanti) {
    islem(`senk-${b.id}`, async () => {
      const sonuc = await senkronEt(b.id);
      const iptal = sonuc.iptal_uyari > 0 ? `, ${sonuc.iptal_uyari} faturalı sipariş iptal edildi` : '';
      setMesaj(
        `${b.ad}: ${sonuc.toplam} sipariş tarandı, ${sonuc.yeni} yeni, ${sonuc.guncellenen} güncellendi${iptal}.`
      );
      await yenile();
    });
  }

  function faturalaTikla(s: Siparis) {
    setSonFatura(null);
    islem(`fatura-${s.id}`, async () => {
      try {
        const sonuc = await faturala(s.id);
        setEslemeBekleyen(null);
        setSonFatura({ ...sonuc, siparisNo: s.siparis_no });
        setMesaj(`${s.siparis_no} için satış faturası taslağı oluşturuldu. Onayı fatura ekranında verin.`);
      } catch (err) {
        if (err instanceof PazaryeriHatasi && err.eslemesiz.length > 0) {
          setEslemeBekleyen({
            siparisId: s.id,
            siparisNo: s.siparis_no,
            pazaryeri: s.pazaryeri,
            satirlar: err.eslemesiz,
          });
          setEslemeTaslak({});
        }
        throw err;
      } finally {
        await yenile();
      }
    });
  }

  function eslemeleriKaydet() {
    if (!eslemeBekleyen) return;
    const bekleyen = eslemeBekleyen;
    const secimler = bekleyen.satirlar.filter((s) => eslemeTaslak[s.sira]);
    if (secimler.length === 0) {
      setHata('Önce en az bir satır için ürün seçin');
      return;
    }
    islem('esleme-kaydet', async () => {
      for (const satir of secimler) {
        await eslemeEkle({
          pazaryeri: bekleyen.pazaryeri,
          barkod: satir.barkod,
          stok_kodu: satir.stok_kodu,
          urun_id: eslemeTaslak[satir.sira],
        });
      }
      setEslemeBekleyen(null);
      setEslemeTaslak({});
      setMesaj(`${secimler.length} satır eşlendi. ${bekleyen.siparisNo} siparişini yeniden faturalayabilirsiniz.`);
      await yenile();
    });
  }

  function eslemeKaydet(e: FormEvent) {
    e.preventDefault();
    const barkod = yeniEsleme.barkod.trim();
    const stokKodu = yeniEsleme.stok_kodu.trim();
    if (!barkod && !stokKodu) {
      setHata('Barkod veya stok kodundan en az biri zorunludur');
      return;
    }
    if (!yeniEsleme.urun_id) {
      setHata('Ürün seçin');
      return;
    }
    islem('esleme-ekle', async () => {
      await eslemeEkle({
        pazaryeri: yeniEsleme.pazaryeri,
        barkod: barkod || null,
        stok_kodu: stokKodu || null,
        urun_id: yeniEsleme.urun_id,
      });
      setYeniEsleme(BOS_ESLEME);
      setMesaj('Eşleme kaydedildi');
      await yenile();
    });
  }

  function eslemeKaldir(e: Esleme) {
    islem(`esleme-sil-${e.id}`, async () => {
      await eslemeSil(e.id);
      setMesaj('Eşleme silindi');
      await yenile();
    });
  }

  function topluGonder() {
    const ids = Array.from(secili);
    if (ids.length === 0) return;
    islem('toplu', async () => {
      const sonuc = await topluFaturala(ids);
      setTopluSonuclar(sonuc);
      setSecili(new Set());
      const basarili = sonuc.filter((s) => s.basarili).length;
      setMesaj(`Toplu faturalama tamamlandı: ${basarili} başarılı, ${sonuc.length - basarili} başarısız.`);
      await yenile();
    });
  }

  function secimDegistir(id: string) {
    setSecili((onceki) => {
      const yeni = new Set(onceki);
      if (yeni.has(id)) yeni.delete(id);
      else yeni.add(id);
      return yeni;
    });
  }

  const yazilabilir = !tenantView;
  const faturalanabilirler = siparisler.filter((s) => s.durum === 'yeni');
  const pazaryeriAdi = (ad: string) => PAZARYERI_ETIKET[ad as PazaryeriAdi] ?? ad;
  const urunAdi = (id: string) => {
    const u = urunler.find((x) => x.id === id);
    return u ? `${u.kod} - ${u.ad}` : id;
  };

  return (
    <div className="w-full">
      <div className="max-w-7xl mx-auto px-4 py-8 space-y-8">
        <div className="flex flex-wrap justify-between items-center gap-4">
          <h1 className="text-2xl font-bold tracking-tight text-ink-900 sm:text-3xl">Pazaryeri</h1>
          {tenantView && (
            <div className="px-4 py-2 bg-yellow-50 border border-yellow-200 rounded text-yellow-800 text-sm">
              Salt okunur görünüm
            </div>
          )}
        </div>

        {hata && (
          <div role="alert" className="p-4 bg-red-50 border border-red-200 rounded-lg text-red-700">
            {hata}
          </div>
        )}
        {mesaj && (
          <div role="status" className="p-4 bg-green-50 border border-green-200 rounded-lg text-green-800">
            {mesaj}
          </div>
        )}

        <section className="bg-white rounded-lg shadow border border-gray-200 p-6 space-y-4">
          <h2 className="text-2xl font-semibold text-gray-900">Bağlantılar</h2>
          {silinecekBaglanti && (
            <div
              role="alertdialog"
              aria-label="Onay"
              className="p-4 bg-yellow-50 border border-yellow-200 rounded-lg flex flex-wrap items-center justify-between gap-4"
            >
              <span className="text-yellow-900">
                &quot;{silinecekBaglanti.ad}&quot; bağlantısı silinsin mi? Daha önce çekilen siparişler korunur.
              </span>
              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => baglantiKaldirOnayla(silinecekBaglanti)}
                  disabled={mesgul !== null}
                  className={ikincilButon}
                >
                  Evet
                </button>
                <button
                  type="button"
                  onClick={() => setSilinecekBaglanti(null)}
                  disabled={mesgul !== null}
                  className={ikincilButon}
                >
                  Vazgeç
                </button>
              </div>
            </div>
          )}
          {baglantilar.length === 0 ? (
            <p className="text-gray-600">Henüz bağlantı yok.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead className="text-left text-gray-600 border-b">
                  <tr>
                    <th className="py-2 pr-4">Pazaryeri</th>
                    <th className="py-2 pr-4">Ad</th>
                    <th className="py-2 pr-4">API anahtarı</th>
                    <th className="py-2 pr-4">Son senkron</th>
                    <th className="py-2 pr-4">İşlem</th>
                  </tr>
                </thead>
                <tbody>
                  {baglantilar.map((b) => (
                    <tr key={b.id} className="border-b last:border-0">
                      <td className="py-2 pr-4">{pazaryeriAdi(b.pazaryeri)}</td>
                      <td className="py-2 pr-4">{b.ad}</td>
                      <td className="py-2 pr-4 font-mono">{b.api_anahtar_maske ?? '-'}</td>
                      <td className="py-2 pr-4">
                        {b.son_senkron ? new Date(b.son_senkron).toLocaleString('tr-TR') : 'Henüz yok'}
                      </td>
                      <td className="py-2 pr-4">
                        <div className="flex flex-wrap gap-2">
                          {yazilabilir && (
                            <button
                              type="button"
                              className={ikincilButon}
                              disabled={!b.aktif || mesgul !== null}
                              onClick={() => senkronla(b)}
                            >
                              {mesgul === `senk-${b.id}` ? 'Senkronize ediliyor...' : 'Senkronize et'}
                            </button>
                          )}
                          {yazilabilir && yonetici && (
                            <button
                              type="button"
                              className={ikincilButon}
                              disabled={mesgul !== null}
                              onClick={() => setSilinecekBaglanti(b)}
                            >
                              Sil
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {yazilabilir && yonetici && (
            <form onSubmit={baglantiGonder} className="grid gap-4 md:grid-cols-2 pt-4 border-t">
              <h3 className="md:col-span-2 text-lg font-medium text-gray-900">Bağlantı ekle</h3>
              <div>
                <label htmlFor="bag-pazaryeri" className="block text-sm font-medium text-gray-700 mb-1">
                  Pazaryeri
                </label>
                <select
                  id="bag-pazaryeri"
                  className={inputSinif}
                  value={yeniBaglanti.pazaryeri}
                  onChange={(e) =>
                    setYeniBaglanti({ ...yeniBaglanti, pazaryeri: e.target.value as PazaryeriAdi })
                  }
                >
                  {PAZARYERI_SECENEKLERI.map((p) => {
                    const adapterHazir = saglayicilar.find((s) => s.ad === p)?.adapter_hazir ?? p === 'mock';
                    return (
                      <option key={p} value={p}>
                        {PAZARYERI_ETIKET[p]}
                        {adapterHazir ? '' : ' (adapter hazır değil)'}
                      </option>
                    );
                  })}
                </select>
              </div>
              <div>
                <label htmlFor="bag-ad" className="block text-sm font-medium text-gray-700 mb-1">
                  Bağlantı adı
                </label>
                <input
                  id="bag-ad"
                  className={inputSinif}
                  value={yeniBaglanti.ad}
                  onChange={(e) => setYeniBaglanti({ ...yeniBaglanti, ad: e.target.value })}
                  maxLength={120}
                />
              </div>
              {yeniBaglanti.pazaryeri !== 'mock' && (
                <>
                  <div>
                    <label htmlFor="bag-anahtar" className="block text-sm font-medium text-gray-700 mb-1">
                      API anahtarı
                    </label>
                    <input
                      id="bag-anahtar"
                      type="password"
                      autoComplete="off"
                      className={inputSinif}
                      value={yeniBaglanti.api_anahtar}
                      onChange={(e) => setYeniBaglanti({ ...yeniBaglanti, api_anahtar: e.target.value })}
                    />
                  </div>
                  <div>
                    <label htmlFor="bag-gizli" className="block text-sm font-medium text-gray-700 mb-1">
                      API gizli anahtar (varsa)
                    </label>
                    <input
                      id="bag-gizli"
                      type="password"
                      autoComplete="off"
                      className={inputSinif}
                      value={yeniBaglanti.api_gizli}
                      onChange={(e) => setYeniBaglanti({ ...yeniBaglanti, api_gizli: e.target.value })}
                    />
                  </div>
                </>
              )}
              <div className="md:col-span-2">
                <button type="submit" className={butonSinif} disabled={mesgul !== null}>
                  Bağlantıyı ekle
                </button>
              </div>
            </form>
          )}
        </section>

        <section className="bg-white rounded-lg shadow border border-gray-200 p-6 space-y-4">
          <div className="flex flex-wrap justify-between items-end gap-4">
            <h2 className="text-2xl font-semibold text-gray-900">Siparişler</h2>
            <div className="flex flex-wrap items-end gap-3">
              <div>
                <label htmlFor="durum-filtre" className="block text-sm font-medium text-gray-700 mb-1">
                  Durum
                </label>
                <select
                  id="durum-filtre"
                  className={inputSinif}
                  value={durumFiltre}
                  onChange={(e) => setDurumFiltre(e.target.value)}
                >
                  <option value="">Tümü</option>
                  {DURUM_SECENEKLERI.map((d) => (
                    <option key={d} value={d}>
                      {DURUM_ETIKET[d]}
                    </option>
                  ))}
                </select>
              </div>
              {yazilabilir && (
                <button
                  type="button"
                  className={butonSinif}
                  disabled={secili.size === 0 || mesgul !== null}
                  onClick={topluGonder}
                >
                  Seçilenleri faturala ({secili.size})
                </button>
              )}
            </div>
          </div>

          {siparisler.length === 0 ? (
            <p className="text-gray-600">Sipariş bulunamadı. Bir bağlantıyı senkronize edin.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead className="text-left text-gray-600 border-b">
                  <tr>
                    <th className="py-2 pr-3">
                      <span className="sr-only">Seç</span>
                    </th>
                    <th className="py-2 pr-4">Sipariş</th>
                    <th className="py-2 pr-4">Tarih</th>
                    <th className="py-2 pr-4">Pazaryeri</th>
                    <th className="py-2 pr-4">Müşteri</th>
                    <th className="py-2 pr-4 text-right">Tutar (KDV dahil)</th>
                    <th className="py-2 pr-4 text-right">Komisyon</th>
                    <th className="py-2 pr-4 text-right">Kargo</th>
                    <th className="py-2 pr-4">Durum</th>
                    <th className="py-2 pr-4">İşlem</th>
                  </tr>
                </thead>
                <tbody>
                  {siparisler.map((s) => (
                    <Fragment key={s.id}>
                      <tr className="border-b">
                        <td className="py-2 pr-3">
                          {yazilabilir && s.durum === 'yeni' && (
                            <input
                              type="checkbox"
                              aria-label={`${s.siparis_no} seç`}
                              checked={secili.has(s.id)}
                              onChange={() => secimDegistir(s.id)}
                            />
                          )}
                        </td>
                        <td className="py-2 pr-4 font-mono">
                          <button
                            type="button"
                            className="text-blue-700 hover:underline"
                            aria-expanded={acik === s.id}
                            onClick={() => setAcik(acik === s.id ? null : s.id)}
                          >
                            {s.siparis_no}
                          </button>
                        </td>
                        <td className="py-2 pr-4">{tarihMetin(s.siparis_tarihi)}</td>
                        <td className="py-2 pr-4">{pazaryeriAdi(s.pazaryeri)}</td>
                        <td className="py-2 pr-4">
                          {s.musteri_ad}
                          {s.musteri_tckn_vkn && (
                            <div className="text-xs text-gray-500 font-mono">{s.musteri_tckn_vkn}</div>
                          )}
                        </td>
                        <td className="py-2 pr-4 text-right">{tutarGoster(s.toplam_kdv_dahil)}</td>
                        <td className="py-2 pr-4 text-right">{tutarGoster(s.komisyon_tutari)}</td>
                        <td className="py-2 pr-4 text-right">{tutarGoster(s.kargo_tutari)}</td>
                        <td className="py-2 pr-4">
                          <span className={`inline-block px-2 py-0.5 rounded border text-xs ${DURUM_SINIF[s.durum]}`}>
                            {DURUM_ETIKET[s.durum]}
                          </span>
                          {s.iptal_uyari && (
                            <div className="mt-1 text-xs text-red-700">
                              Faturalandıktan sonra iptal edildi, faturayı kontrol edin
                            </div>
                          )}
                          {s.hata_mesaji && <div className="mt-1 text-xs text-red-700">{s.hata_mesaji}</div>}
                        </td>
                        <td className="py-2 pr-4">
                          {s.fatura_id ? (
                            <Link href={`/fatura/${s.fatura_id}`} className="text-blue-700 hover:underline">
                              Faturaya git
                            </Link>
                          ) : (
                            yazilabilir &&
                            s.durum === 'yeni' && (
                              <button
                                type="button"
                                className={ikincilButon}
                                disabled={mesgul !== null}
                                onClick={() => faturalaTikla(s)}
                              >
                                {mesgul === `fatura-${s.id}` ? 'Hazırlanıyor...' : 'Faturala'}
                              </button>
                            )
                          )}
                        </td>
                      </tr>
                      {acik === s.id && (
                        <tr className="bg-gray-50 border-b">
                          <td colSpan={10} className="py-3 px-4">
                            <div className="overflow-x-auto">
                              <table className="min-w-full text-xs">
                                <thead className="text-left text-gray-500">
                                  <tr>
                                    <th className="py-1 pr-3">Ürün</th>
                                    <th className="py-1 pr-3">Barkod</th>
                                    <th className="py-1 pr-3">Stok kodu</th>
                                    <th className="py-1 pr-3 text-right">Adet</th>
                                    <th className="py-1 pr-3 text-right">Birim (KDV dahil)</th>
                                    <th className="py-1 pr-3 text-right">KDV</th>
                                    <th className="py-1 pr-3 text-right">Komisyon</th>
                                    <th className="py-1 pr-3 text-right">Kargo</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {s.satirlar.map((x) => (
                                    <tr key={x.sira}>
                                      <td className="py-1 pr-3">{x.ad}</td>
                                      <td className="py-1 pr-3 font-mono">{x.barkod ?? '-'}</td>
                                      <td className="py-1 pr-3 font-mono">{x.stok_kodu ?? '-'}</td>
                                      <td className="py-1 pr-3 text-right">{x.miktar}</td>
                                      <td className="py-1 pr-3 text-right">{tutarGoster(x.birim_fiyat)}</td>
                                      <td className="py-1 pr-3 text-right">%{x.kdv_orani}</td>
                                      <td className="py-1 pr-3 text-right">{tutarGoster(x.komisyon)}</td>
                                      <td className="py-1 pr-3 text-right">{tutarGoster(x.kargo)}</td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {faturalanabilirler.length > 0 && yazilabilir && (
            <p className="text-xs text-gray-500">
              Komisyon ve kargo bilgi amaçlıdır; faturalama sırasında gider kaydı oluşturulmaz.
            </p>
          )}
        </section>

        {sonFatura && (
          <section
            role="region"
            aria-label="Fatura taslağı sonucu"
            className="bg-white rounded-lg shadow border border-green-200 p-6 space-y-2"
          >
            <h2 className="text-xl font-semibold text-gray-900">{sonFatura.siparisNo} için taslak hazır</h2>
            <p className="text-gray-700">
              Matrah {tutarGoster(sonFatura.matrah)}, KDV {tutarGoster(sonFatura.kdv)}, genel toplam{' '}
              {tutarGoster(sonFatura.genel_toplam)}.
            </p>
            {Number(sonFatura.yuvarlama_farki) !== 0 && (
              <p className="text-sm text-amber-700">
                Yuvarlama farkı {tutarGoster(sonFatura.yuvarlama_farki)} oluştu. Taslağı kontrol edin.
              </p>
            )}
            <p className="text-sm text-gray-600">{sonFatura.gider_bilgisi}</p>
            <Link
              href={`/fatura/${sonFatura.fatura_id}`}
              className="inline-block mt-2 px-4 py-2 bg-green-600 text-white font-medium rounded-lg hover:bg-green-700"
            >
              Taslak faturaya git
            </Link>
          </section>
        )}

        {eslemeBekleyen && yazilabilir && (
          <section
            role="region"
            aria-label="Eşlenmemiş satırlar"
            className="bg-white rounded-lg shadow border border-amber-200 p-6 space-y-4"
          >
            <h2 className="text-xl font-semibold text-gray-900">
              {eslemeBekleyen.siparisNo}: ürüne eşlenmemiş satırlar
            </h2>
            <p className="text-sm text-gray-600">
              Bu satırları stok ürünlerine eşleyin. Eşleme bir kez kaydedilir ve sonraki siparişlerde hatırlanır.
            </p>
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead className="text-left text-gray-600 border-b">
                  <tr>
                    <th className="py-2 pr-4">Ürün adı</th>
                    <th className="py-2 pr-4">Barkod</th>
                    <th className="py-2 pr-4">Stok kodu</th>
                    <th className="py-2 pr-4">Stok ürünü</th>
                  </tr>
                </thead>
                <tbody>
                  {eslemeBekleyen.satirlar.map((x) => (
                    <tr key={x.sira} className="border-b last:border-0">
                      <td className="py-2 pr-4">{x.ad}</td>
                      <td className="py-2 pr-4 font-mono">{x.barkod ?? '-'}</td>
                      <td className="py-2 pr-4 font-mono">{x.stok_kodu ?? '-'}</td>
                      <td className="py-2 pr-4">
                        <label htmlFor={`esle-${x.sira}`} className="sr-only">
                          {x.ad} için stok ürünü
                        </label>
                        <select
                          id={`esle-${x.sira}`}
                          className={inputSinif}
                          value={eslemeTaslak[x.sira] ?? ''}
                          onChange={(e) => setEslemeTaslak({ ...eslemeTaslak, [x.sira]: e.target.value })}
                        >
                          <option value="">Seçin</option>
                          {urunler.map((u) => (
                            <option key={u.id} value={u.id}>
                              {u.kod} - {u.ad}
                            </option>
                          ))}
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex gap-3">
              <button type="button" className={butonSinif} disabled={mesgul !== null} onClick={eslemeleriKaydet}>
                Eşlemeleri kaydet
              </button>
              <button type="button" className={ikincilButon} onClick={() => setEslemeBekleyen(null)}>
                Vazgeç
              </button>
            </div>
          </section>
        )}

        {topluSonuclar && (
          <section className="bg-white rounded-lg shadow border border-gray-200 p-6 space-y-3">
            <div className="flex justify-between items-center">
              <h2 className="text-xl font-semibold text-gray-900">Toplu faturalama sonucu</h2>
              <button type="button" className={ikincilButon} onClick={() => setTopluSonuclar(null)}>
                Kapat
              </button>
            </div>
            <ul className="space-y-2 text-sm">
              {topluSonuclar.map((t) => {
                const siparis = siparisler.find((s) => s.id === t.siparis_id);
                return (
                  <li key={t.siparis_id} className="flex flex-wrap gap-2 items-center">
                    <span className="font-mono">{siparis?.siparis_no ?? t.siparis_id}</span>
                    {t.basarili && t.fatura_id ? (
                      <Link href={`/fatura/${t.fatura_id}`} className="text-green-700 hover:underline">
                        Taslak oluşturuldu
                      </Link>
                    ) : (
                      <span className="text-red-700">{t.hata ?? 'Başarısız'}</span>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        )}

        <section className="bg-white rounded-lg shadow border border-gray-200 p-6 space-y-4">
          <h2 className="text-2xl font-semibold text-gray-900">Ürün eşlemeleri</h2>
          {eslemeler.length === 0 ? (
            <p className="text-gray-600">Henüz eşleme yok.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead className="text-left text-gray-600 border-b">
                  <tr>
                    <th className="py-2 pr-4">Pazaryeri</th>
                    <th className="py-2 pr-4">Barkod</th>
                    <th className="py-2 pr-4">Stok kodu</th>
                    <th className="py-2 pr-4">Stok ürünü</th>
                    <th className="py-2 pr-4">İşlem</th>
                  </tr>
                </thead>
                <tbody>
                  {eslemeler.map((e) => (
                    <tr key={e.id} className="border-b last:border-0">
                      <td className="py-2 pr-4">{pazaryeriAdi(e.pazaryeri)}</td>
                      <td className="py-2 pr-4 font-mono">{e.barkod ?? '-'}</td>
                      <td className="py-2 pr-4 font-mono">{e.stok_kodu ?? '-'}</td>
                      <td className="py-2 pr-4">{urunAdi(e.urun_id)}</td>
                      <td className="py-2 pr-4">
                        {yazilabilir && (
                          <button
                            type="button"
                            className={ikincilButon}
                            disabled={mesgul !== null}
                            onClick={() => eslemeKaldir(e)}
                          >
                            Kaldır
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {yazilabilir && (
            <form onSubmit={eslemeKaydet} className="grid gap-4 md:grid-cols-4 pt-4 border-t">
              <div>
                <label htmlFor="esle-pazaryeri" className="block text-sm font-medium text-gray-700 mb-1">
                  Pazaryeri
                </label>
                <select
                  id="esle-pazaryeri"
                  className={inputSinif}
                  value={yeniEsleme.pazaryeri}
                  onChange={(e) => setYeniEsleme({ ...yeniEsleme, pazaryeri: e.target.value as PazaryeriAdi })}
                >
                  {PAZARYERI_SECENEKLERI.map((p) => (
                    <option key={p} value={p}>
                      {PAZARYERI_ETIKET[p]}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="esle-barkod" className="block text-sm font-medium text-gray-700 mb-1">
                  Barkod
                </label>
                <input
                  id="esle-barkod"
                  className={inputSinif}
                  value={yeniEsleme.barkod}
                  onChange={(e) => setYeniEsleme({ ...yeniEsleme, barkod: e.target.value })}
                  maxLength={64}
                />
              </div>
              <div>
                <label htmlFor="esle-stok" className="block text-sm font-medium text-gray-700 mb-1">
                  Pazaryeri stok kodu
                </label>
                <input
                  id="esle-stok"
                  className={inputSinif}
                  value={yeniEsleme.stok_kodu}
                  onChange={(e) => setYeniEsleme({ ...yeniEsleme, stok_kodu: e.target.value })}
                  maxLength={64}
                />
              </div>
              <div>
                <label htmlFor="esle-urun" className="block text-sm font-medium text-gray-700 mb-1">
                  Stok ürünü
                </label>
                <select
                  id="esle-urun"
                  className={inputSinif}
                  value={yeniEsleme.urun_id}
                  onChange={(e) => setYeniEsleme({ ...yeniEsleme, urun_id: e.target.value })}
                >
                  <option value="">Seçin</option>
                  {urunler.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.kod} - {u.ad}
                    </option>
                  ))}
                </select>
              </div>
              <div className="md:col-span-4">
                <button type="submit" className={butonSinif} disabled={mesgul !== null}>
                  Eşleme ekle
                </button>
              </div>
            </form>
          )}
        </section>
      </div>
    </div>
  );
}
