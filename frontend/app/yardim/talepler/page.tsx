'use client';

import { useCallback, useMemo, useState, useSyncExternalStore, type FormEvent } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { Skeleton } from '@/components/ui';
import { hasSession } from '@/lib/api';
import { useYukleme } from '@/lib/useYukleme';
import {
  KONU_MAX,
  istemciDegeri,
  sessizAbonelik,
  sunucuDegeri,
  KONU_MIN,
  METIN_MAX,
  TALEP_DURUM_ETIKET,
  TALEP_KATEGORI_ETIKET,
  mesajEkle,
  talepAc,
  talepDetayGetir,
  talepKapat,
  talepleriGetir,
  type TalepDetay,
  type TalepDurum,
  type TalepKategori,
  type TalepOncelik,
  type TalepOzet,
} from '@/lib/destek';

const KART = 'bg-white rounded-lg shadow p-5';
const ETIKET = 'block text-sm font-medium text-gray-700 mb-1';
const GIRDI = 'w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500';
const DURUM_RENK: Record<TalepDurum, string> = {
  acik: 'bg-blue-100 text-blue-800',
  yanitlandi: 'bg-green-100 text-green-800',
  kapali: 'bg-gray-200 text-gray-700',
};

const TARIH = new Intl.DateTimeFormat('tr-TR', { dateStyle: 'short', timeStyle: 'short' });

function tarih(iso: string): string {
  return TARIH.format(new Date(iso));
}

export default function DestekTalepleriPage() {
  const router = useRouter();
  const hazir = useSyncExternalStore(sessizAbonelik, istemciDegeri, sunucuDegeri);
  const [liste, setListe] = useState<TalepOzet[] | null>(null);
  const [secili, setSecili] = useState<TalepDetay | null>(null);
  const [yeniModSecimi, setYeniModSecimi] = useState<boolean | null>(null);
  const [hata, setHata] = useState<string | null>(null);
  const [mesaj, setMesaj] = useState<string | null>(null);
  const [kaydediliyor, setKaydediliyor] = useState(false);

  const [konu, setKonu] = useState('');
  const [kategori, setKategori] = useState<TalepKategori>('fatura');
  const [oncelik, setOncelik] = useState<TalepOncelik>('normal');
  const [metin, setMetin] = useState('');
  const [yanit, setYanit] = useState('');

  async function listeYenile(): Promise<TalepOzet[]> {
    const veri = await talepleriGetir();
    setListe(veri);
    return veri;
  }

  const urlParametreleri = useMemo(
    () => (hazir ? new URLSearchParams(window.location.search) : null),
    [hazir]
  );
  const sayfaYolu = useMemo(() => {
    const sayfa = urlParametreleri?.get('sayfa') ?? '';
    return sayfa.startsWith('/') ? sayfa : '';
  }, [urlParametreleri]);
  const yeniMod = yeniModSecimi ?? (urlParametreleri !== null && (urlParametreleri.has('yeni') || sayfaYolu !== ''));

  const ilkYukleme = useCallback(async () => {
    try {
      const liste = await talepleriGetir();
      setListe(liste);
    } catch (e) {
      setHata((e as Error).message);
    }
  }, []);

  const oturumYukle = useCallback(() => {
    if (!hazir) return;
    if (!hasSession()) {
      router.replace('/login');
      return;
    }
    void ilkYukleme();
  }, [hazir, router, ilkYukleme]);

  useYukleme(oturumYukle);

  async function detayAc(id: string) {
    setHata(null);
    setMesaj(null);
    setYeniModSecimi(false);
    setYanit('');
    try {
      setSecili(await talepDetayGetir(id));
    } catch (e) {
      setHata((e as Error).message);
    }
  }

  function yeniTalep() {
    setSecili(null);
    setHata(null);
    setMesaj(null);
    setYeniModSecimi(true);
  }

  async function talepGonder(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setHata(null);
    const temizKonu = konu.trim();
    const temizMetin = metin.trim();
    if (temizKonu.length < KONU_MIN || temizKonu.length > KONU_MAX) {
      setHata(`Konu ${KONU_MIN}-${KONU_MAX} karakter olmalı`);
      return;
    }
    if (temizMetin.length < 1 || temizMetin.length > METIN_MAX) {
      setHata(`Mesaj 1-${METIN_MAX} karakter olmalı`);
      return;
    }
    setKaydediliyor(true);
    try {
      const yeni = await talepAc({
        konu: temizKonu,
        kategori,
        oncelik,
        metin: temizMetin,
        sayfa_yolu: sayfaYolu,
      });
      setKonu('');
      setMetin('');
      setOncelik('normal');
      setYeniModSecimi(false);
      setSecili(yeni);
      setMesaj('Talebiniz alındı. Yanıt geldiğinde bu ekranda göreceksiniz.');
      await listeYenile();
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setKaydediliyor(false);
    }
  }

  async function yanitGonder(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!secili) return;
    const temiz = yanit.trim();
    if (temiz.length < 1 || temiz.length > METIN_MAX) {
      setHata(`Mesaj 1-${METIN_MAX} karakter olmalı`);
      return;
    }
    setHata(null);
    setKaydediliyor(true);
    try {
      const guncel = await mesajEkle(secili.id, temiz);
      setSecili(guncel);
      setYanit('');
      await listeYenile();
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setKaydediliyor(false);
    }
  }

  async function kapat() {
    if (!secili) return;
    setHata(null);
    try {
      const guncel = await talepKapat(secili.id);
      setSecili(guncel);
      await listeYenile();
    } catch (err) {
      setHata((err as Error).message);
    }
  }

  if (!hazir) {
    return <Skeleton varyant="kart" adet={2} etiket="Destek talepleri yükleniyor" className="px-4 py-6 sm:px-6" />;
  }

  return (
    <div className="w-full">
      <main className="max-w-6xl mx-auto px-4 py-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-ink-900 sm:text-3xl">Destek talepleri</h1>
            <p className="text-sm text-gray-600">
              <Link href="/yardim" className="text-blue-600 hover:underline">
                Yardım merkezine dön
              </Link>
            </p>
          </div>
          <button
            type="button"
            onClick={yeniTalep}
            className="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded text-sm"
          >
            Yeni talep
          </button>
        </div>

        {hata && (
          <p role="alert" className="mb-4 bg-red-50 border border-red-200 text-red-700 rounded p-3 text-sm">
            {hata}
          </p>
        )}
        {mesaj && (
          <p role="status" className="mb-4 bg-green-50 border border-green-200 text-green-800 rounded p-3 text-sm">
            {mesaj}
          </p>
        )}

        <div className="grid gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
          <section className={KART} aria-labelledby="talep-listesi-baslik">
            <h2 id="talep-listesi-baslik" className="text-lg font-semibold text-gray-900 mb-3">
              Talepleriniz
            </h2>
            {liste === null ? (
              <p className="text-sm text-gray-500">Yükleniyor...</p>
            ) : liste.length === 0 ? (
              <p className="text-sm text-gray-600">Henüz destek talebiniz yok.</p>
            ) : (
              <ul className="divide-y divide-gray-100">
                {liste.map((t) => (
                  <li key={t.id}>
                    <button
                      type="button"
                      onClick={() => detayAc(t.id)}
                      aria-current={secili?.id === t.id ? 'true' : undefined}
                      className={`w-full text-left py-3 px-2 rounded hover:bg-gray-50 ${
                        secili?.id === t.id ? 'bg-blue-50' : ''
                      }`}
                    >
                      <span className="block font-medium text-gray-900 text-sm">{t.konu}</span>
                      <span className="flex flex-wrap items-center gap-2 mt-1 text-xs text-gray-500">
                        <span className={`px-2 py-0.5 rounded ${DURUM_RENK[t.durum]}`}>
                          {TALEP_DURUM_ETIKET[t.durum]}
                        </span>
                        <span>{TALEP_KATEGORI_ETIKET[t.kategori]}</span>
                        <span>{tarih(t.guncelleme_zamani)}</span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className={KART} aria-live="polite">
            {yeniMod && !secili && (
              <form onSubmit={talepGonder} className="space-y-4" noValidate>
                <h2 className="text-lg font-semibold text-gray-900">Yeni destek talebi</h2>
                {sayfaYolu && (
                  <p className="text-sm text-gray-600">
                    Bu talep <code className="bg-gray-100 px-1 rounded">{sayfaYolu}</code> sayfasından açılıyor.
                  </p>
                )}
                <div>
                  <label htmlFor="talep-konu" className={ETIKET}>
                    Konu
                  </label>
                  <input
                    id="talep-konu"
                    className={GIRDI}
                    value={konu}
                    maxLength={KONU_MAX}
                    onChange={(e) => setKonu(e.target.value)}
                    required
                  />
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="talep-kategori" className={ETIKET}>
                      Kategori
                    </label>
                    <select
                      id="talep-kategori"
                      className={GIRDI}
                      value={kategori}
                      onChange={(e) => setKategori(e.target.value as TalepKategori)}
                    >
                      {(Object.keys(TALEP_KATEGORI_ETIKET) as TalepKategori[]).map((k) => (
                        <option key={k} value={k}>
                          {TALEP_KATEGORI_ETIKET[k]}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="talep-oncelik" className={ETIKET}>
                      Öncelik
                    </label>
                    <select
                      id="talep-oncelik"
                      className={GIRDI}
                      value={oncelik}
                      onChange={(e) => setOncelik(e.target.value as TalepOncelik)}
                    >
                      <option value="normal">Normal</option>
                      <option value="acil">Acil</option>
                    </select>
                  </div>
                </div>
                <div>
                  <label htmlFor="talep-metin" className={ETIKET}>
                    Sorunuz
                  </label>
                  <textarea
                    id="talep-metin"
                    className={`${GIRDI} min-h-[140px]`}
                    value={metin}
                    maxLength={METIN_MAX}
                    onChange={(e) => setMetin(e.target.value)}
                    required
                  />
                  <p className="text-xs text-gray-500 mt-1">
                    {metin.length} / {METIN_MAX}
                  </p>
                </div>
                <button
                  type="submit"
                  disabled={kaydediliyor}
                  className="bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white px-4 py-2 rounded text-sm"
                >
                  {kaydediliyor ? 'Gönderiliyor...' : 'Talebi gönder'}
                </button>
              </form>
            )}

            {secili && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-semibold text-gray-900">{secili.konu}</h2>
                    <p className="text-xs text-gray-500 mt-1">
                      {TALEP_KATEGORI_ETIKET[secili.kategori]} · {secili.oncelik === 'acil' ? 'Acil' : 'Normal'} ·{' '}
                      {tarih(secili.created_at)}
                      {secili.sayfa_yolu && <> · {secili.sayfa_yolu}</>}
                    </p>
                  </div>
                  <span className={`px-2 py-1 rounded text-xs ${DURUM_RENK[secili.durum]}`}>
                    {TALEP_DURUM_ETIKET[secili.durum]}
                  </span>
                </div>

                <ol className="space-y-3" aria-label="Mesajlar">
                  {secili.mesajlar.map((m) => (
                    <li
                      key={m.id}
                      className={`rounded p-3 text-sm ${
                        m.gonderen_tur === 'destek' ? 'bg-green-50 border border-green-100' : 'bg-gray-50'
                      }`}
                    >
                      <div className="text-xs text-gray-500 mb-1">
                        {m.gonderen_tur === 'destek' ? 'Destek ekibi' : 'Siz'} · {tarih(m.zaman)}
                      </div>
                      <p className="whitespace-pre-wrap break-words text-gray-800">{m.metin}</p>
                    </li>
                  ))}
                </ol>

                {secili.durum !== 'kapali' ? (
                  <form onSubmit={yanitGonder} className="space-y-2" noValidate>
                    <label htmlFor="talep-yanit" className={ETIKET}>
                      Yanıtınız
                    </label>
                    <textarea
                      id="talep-yanit"
                      className={`${GIRDI} min-h-[90px]`}
                      value={yanit}
                      maxLength={METIN_MAX}
                      onChange={(e) => setYanit(e.target.value)}
                    />
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="submit"
                        disabled={kaydediliyor}
                        className="bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white px-4 py-2 rounded text-sm"
                      >
                        Mesaj gönder
                      </button>
                      <button
                        type="button"
                        onClick={kapat}
                        className="border border-gray-300 hover:bg-gray-100 text-gray-700 px-4 py-2 rounded text-sm"
                      >
                        Talebi kapat
                      </button>
                    </div>
                  </form>
                ) : (
                  <p className="text-sm text-gray-600">Bu talep kapatıldı. Yeni bir konu için yeni talep açın.</p>
                )}
              </div>
            )}

            {!yeniMod && !secili && (
              <p className="text-sm text-gray-600">
                Soldan bir talep seçin ya da yeni bir talep oluşturun.
              </p>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}
