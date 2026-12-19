'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { hasSession } from '@/lib/api';
import { raporIndir } from '@/lib/muhasebe-rapor';
import { VERI_ZIP_YOL, hesapDurumGetir, hesapIptalEt, hesapIptalGeriAl, tarihMetni, type HesapDurum } from '@/lib/veri';
import { PageHeader } from '@/components/ui';

export default function VeriPage() {
  const router = useRouter();
  const [durum, setDurum] = useState<HesapDurum | null>(null);
  const [indiriliyor, setIndiriliyor] = useState(false);
  const [parola, setParola] = useState('');
  const [gerekce, setGerekce] = useState('');
  const [onayAcik, setOnayAcik] = useState(false);
  const [islemde, setIslemde] = useState(false);
  const [hata, setHata] = useState('');
  const [bilgi, setBilgi] = useState('');

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    hesapDurumGetir()
      .then(setDurum)
      .catch((e: unknown) => setHata(e instanceof Error ? e.message : 'Hesap durumu alınamadı'));
  }, [router]);

  const tumVerimiIndir = async () => {
    setHata('');
    setBilgi('');
    setIndiriliyor(true);
    try {
      await raporIndir(VERI_ZIP_YOL, {}, 'turkiye-erp-veri.zip');
    } catch (e) {
      setHata(e instanceof Error ? e.message : 'Veriler indirilemedi');
    } finally {
      setIndiriliyor(false);
    }
  };

  const iptalEt = async () => {
    setHata('');
    setBilgi('');
    setIslemde(true);
    try {
      const yeni = await hesapIptalEt(parola, gerekce);
      setDurum(yeni);
      setParola('');
      setGerekce('');
      setOnayAcik(false);
      setBilgi('Hesabınız iptal edildi. Yazma işlemleri kapatıldı; verilerinizi dışa aktarabilirsiniz.');
    } catch (e) {
      setHata(e instanceof Error ? e.message : 'Hesap iptal edilemedi');
      setOnayAcik(false);
    } finally {
      setIslemde(false);
    }
  };

  const geriAl = async () => {
    setHata('');
    setBilgi('');
    setIslemde(true);
    try {
      setDurum(await hesapIptalGeriAl());
      setBilgi('İptal geri alındı. Hesabınız yeniden kullanılabilir.');
    } catch (e) {
      setHata(e instanceof Error ? e.message : 'İptal geri alınamadı');
    } finally {
      setIslemde(false);
    }
  };

  return (
    <div className="w-full">
      <div className="max-w-3xl mx-auto px-4 py-8">
        <PageHeader baslik="Verilerim" aciklama="Hesabınıza ait verileri dışa aktarın veya hesabınızı kapatma sürecini yönetin." />

        {hata && (
          <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg text-red-700 whitespace-pre-wrap">
            {hata}
          </div>
        )}
        {bilgi && (
          <div className="mb-6 p-4 bg-green-50 border border-green-200 rounded-lg text-green-800">{bilgi}</div>
        )}

        <section className="bg-white rounded-lg border border-gray-200 p-6 mb-8">
          <h2 className="text-xl font-semibold text-gray-900 mb-2">Tüm verimi indir</h2>
          <p className="text-gray-600 mb-4">
            Firmanızın tüm tabloları CSV (Excel uyumlu, noktalı virgül ayraçlı) ve tek bir Excel dosyası olarak,
            e-Fatura XML&apos;leriyle birlikte bir ZIP arşivinde indirilir. Parola ve oturum özetleri dışarıda tutulur.
          </p>
          <button
            type="button"
            onClick={tumVerimiIndir}
            disabled={indiriliyor}
            className="px-6 py-3 rounded-lg bg-blue-600 text-white font-medium hover:bg-blue-700 disabled:opacity-50"
          >
            {indiriliyor ? 'Hazırlanıyor...' : 'Tüm verimi indir'}
          </button>
        </section>

        <section className="bg-white rounded-lg border border-gray-200 p-6">
          <h2 className="text-xl font-semibold text-gray-900 mb-2">Hesap iptali</h2>

          {!durum && <p className="text-gray-500">Yükleniyor...</p>}

          {durum?.iptal && (
            <div className="space-y-4">
              <div className="p-4 bg-amber-50 border border-amber-200 rounded-lg text-amber-900">
                <p className="font-medium">Hesabınız iptal edildi.</p>
                <p className="mt-1">
                  Yazma işlemleri kapalıdır. Verileriniz {tarihMetni(durum.silinme_planlanan)} tarihine kadar
                  saklanır; bu tarihten önce iptali geri alabilirsiniz.
                </p>
              </div>
              <button
                type="button"
                onClick={geriAl}
                disabled={islemde}
                className="px-6 py-3 rounded-lg bg-blue-600 text-white font-medium hover:bg-blue-700 disabled:opacity-50"
              >
                İptali geri al
              </button>
            </div>
          )}

          {durum && !durum.iptal && (
            <div className="space-y-4">
              <p className="text-gray-600">
                Hesabı iptal ederseniz yazma işlemleri kapanır, verilerinizi dışa aktarmaya devam edebilirsiniz. Hesap
                30 gün sonra silinmek üzere planlanır ve bu süre içinde geri alınabilir.
              </p>
              <div>
                <label htmlFor="iptal-parola" className="block text-sm font-medium text-gray-700 mb-1">
                  Parola
                </label>
                <input
                  id="iptal-parola"
                  type="password"
                  autoComplete="current-password"
                  value={parola}
                  onChange={(e) => setParola(e.target.value)}
                  className="w-full max-w-sm px-3 py-2 border border-gray-300 rounded-lg"
                />
              </div>
              <div>
                <label htmlFor="iptal-gerekce" className="block text-sm font-medium text-gray-700 mb-1">
                  Gerekçe (isteğe bağlı)
                </label>
                <textarea
                  id="iptal-gerekce"
                  value={gerekce}
                  maxLength={500}
                  onChange={(e) => setGerekce(e.target.value)}
                  rows={3}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg"
                />
              </div>

              {!onayAcik ? (
                <button
                  type="button"
                  onClick={() => setOnayAcik(true)}
                  disabled={!parola || islemde}
                  className="px-6 py-3 rounded-lg bg-red-600 text-white font-medium hover:bg-red-700 disabled:opacity-50"
                >
                  Hesabı iptal et
                </button>
              ) : (
                <div className="p-4 bg-red-50 border border-red-200 rounded-lg space-y-3">
                  <p className="text-red-800">Hesabınız iptal edilecek. Onaylıyor musunuz?</p>
                  <div className="flex gap-3">
                    <button
                      type="button"
                      onClick={iptalEt}
                      disabled={islemde}
                      className="px-5 py-2 rounded-lg bg-red-600 text-white font-medium hover:bg-red-700 disabled:opacity-50"
                    >
                      Evet, iptal et
                    </button>
                    <button
                      type="button"
                      onClick={() => setOnayAcik(false)}
                      className="px-5 py-2 rounded-lg border border-gray-300 text-gray-700 hover:bg-gray-100"
                    >
                      Vazgeç
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
