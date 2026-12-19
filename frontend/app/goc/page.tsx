'use client';

import { useEffect, useRef, useState, type ChangeEvent } from 'react';
import { useRouter } from 'next/navigation';
import { Download } from 'lucide-react';
import { apiCall, apiJson, hasSession, getErrorMessage } from '@/lib/api';
import { useTenantView } from '@/lib/tenantView';
import {
  GOC_TURLERI,
  STRATEJI_ETIKETLERI,
  gocSorgu,
  mutabakatFarki,
  sayiBicimi,
  type CariBakiyeOut,
  type GocIstek,
  type GocProfil,
  type GocStrateji,
  type GocTur,
  type HataOut,
  type MukerrerKarari,
  type MutabakatOut,
  type OnizlemeOut,
  type UygulaOut,
} from '@/lib/goc';
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Field,
  Input,
  PageHeader,
  ResponsiveTable,
  Select,
  Stat,
  type TabloKolonu,
} from '@/components/ui';

type EslemeTaslagi = Record<number, string | null>;

const KARAR_ETIKETLERI: Record<MukerrerKarari, string> = {
  varsayilan: 'Varsayılan',
  atla: 'Atla',
  guncelle: 'Güncelle',
  hata: 'Hata',
};

function eslemeTaslaginiKur(onizleme: OnizlemeOut): EslemeTaslagi {
  const taslak: EslemeTaslagi = {};
  for (const s of onizleme.sutunlar) {
    taslak[s.indeks] = s.alan;
  }
  return taslak;
}

function eslemeAyni(a: EslemeTaslagi, b: EslemeTaslagi): boolean {
  const anahtarlar = new Set([...Object.keys(a), ...Object.keys(b)]);
  for (const k of anahtarlar) {
    if ((a[Number(k)] ?? null) !== (b[Number(k)] ?? null)) {
      return false;
    }
  }
  return true;
}

type HataSatiri = HataOut & { sira: number };

const HATA_KOLONLARI: TabloKolonu<HataSatiri>[] = [
  { anahtar: 'satir', baslik: 'Satır', hucre: (h) => h.satir, mobilde: 'baslik' },
  { anahtar: 'alan', baslik: 'Alan', hucre: (h) => h.alan, mobilde: 'alt' },
  { anahtar: 'mesaj', baslik: 'Mesaj', hucre: (h) => h.mesaj, mobilde: 'alt' },
];

export default function GocPage() {
  const router = useRouter();
  const [activeTab, setActiveTab] = useState<GocTur>('cari');
  const [file, setFile] = useState<File | null>(null);
  const [strateji, setStrateji] = useState<GocStrateji>('atla');
  const [atlaHatalilari, setAtlaHatalilari] = useState(false);
  const [tarih, setTarih] = useState('');
  const [beklenenBakiye, setBeklenenBakiye] = useState('');
  const [profiller, setProfiller] = useState<GocProfil[]>([]);
  const [profilSecimi, setProfilSecimi] = useState<string>('otomatik');
  const [esleme, setEsleme] = useState<EslemeTaslagi | undefined>(undefined);
  const [taslak, setTaslak] = useState<EslemeTaslagi>({});
  const [kararlar, setKararlar] = useState<Record<number, MukerrerKarari>>({});

  const [preview, setPreview] = useState<OnizlemeOut | null>(null);
  const [previewIstek, setPreviewIstek] = useState<GocIstek | null>(null);
  const [result, setResult] = useState<UygulaOut | null>(null);
  const [uygulamaHatalari, setUygulamaHatalari] = useState<HataOut[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [confirmImport, setConfirmImport] = useState(false);
  const tenantView = useTenantView();
  const istekNo = useRef(0);

  useEffect(() => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    apiJson<GocProfil[]>('/api/goc/profiller')
      .then(setProfiller)
      .catch(() => setProfiller([]));
  }, [router]);

  const profilAdi = (id: string): string => profiller.find((p) => p.id === id)?.ad ?? id;

  const istekKur = (ustune: Partial<GocIstek> = {}): GocIstek => ({
    strateji,
    profil: profilSecimi,
    esleme,
    kararlar,
    atlaHatalilari,
    tarih: tarih || undefined,
    beklenenBakiye: beklenenBakiye || undefined,
    ...ustune,
  });

  const downloadTemplate = async () => {
    try {
      setError('');
      const response = await apiCall(`/api/goc/sablon/${activeTab}?format=xlsx`, {
        method: 'GET',
      });

      if (!response.ok) {
        throw new Error(`Şablon indirilemedi: ${response.status}`);
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `goc-${activeTab}-sablon.xlsx`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Şablon indirilemedi';
      setError(message);
    }
  };

  const sifirla = () => {
    setPreview(null);
    setPreviewIstek(null);
    setResult(null);
    setUygulamaHatalari([]);
    setConfirmImport(false);
    setEsleme(undefined);
    setTaslak({});
    setKararlar({});
  };

  const handleFileSelect = (e: ChangeEvent<HTMLInputElement>) => {
    const selectedFile = e.target.files?.[0];
    if (selectedFile) {
      setFile(selectedFile);
      setError('');
      sifirla();
    }
  };

  const onizlemeYap = async (istek: GocIstek) => {
    if (!file) {
      setError('Lütfen bir dosya seçiniz');
      return;
    }
    const no = ++istekNo.current;
    try {
      setLoading(true);
      setError('');
      const formData = new FormData();
      formData.append('dosya', file);

      const response = await apiCall(`/api/goc/onizleme/${activeTab}?${gocSorgu(istek)}`, {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        const errorMessage = await getErrorMessage(response, `Ön izleme yapılamadı: ${response.status}`);
        throw new Error(errorMessage);
      }

      const data = (await response.json()) as OnizlemeOut;
      if (no !== istekNo.current) {
        return;
      }
      setPreview(data);
      setPreviewIstek(istek);
      setTaslak(eslemeTaslaginiKur(data));
      setResult(null);
      setUygulamaHatalari([]);
      setConfirmImport(false);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Ön izleme yapılamadı';
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  const handlePreview = () => {
    setEsleme(undefined);
    setKararlar({});
    void onizlemeYap(istekKur({ esleme: undefined, kararlar: {} }));
  };

  const profilDegistir = (yeni: string) => {
    setProfilSecimi(yeni);
    setEsleme(undefined);
    setTaslak({});
    if (preview) {
      void onizlemeYap(istekKur({ profil: yeni, esleme: undefined }));
    }
  };

  const eslemeUygula = () => {
    if (!preview) return;
    const yeniEsleme: Record<number, string | null> = {};
    for (const s of preview.sutunlar) {
      yeniEsleme[s.indeks] = taslak[s.indeks] ?? null;
    }
    setEsleme(yeniEsleme);
    void onizlemeYap(istekKur({ esleme: yeniEsleme }));
  };

  const otomatikEslemeyeDon = () => {
    setEsleme(undefined);
    void onizlemeYap(istekKur({ esleme: undefined }));
  };

  const kararDegistir = (satir: number, karar: MukerrerKarari) => {
    const yeni = { ...kararlar, [satir]: karar };
    setKararlar(yeni);
    if (preview) {
      void onizlemeYap(istekKur({ kararlar: yeni }));
    }
  };

  const stratejiDegistir = (yeni: GocStrateji) => {
    setStrateji(yeni);
    if (preview) {
      void onizlemeYap(istekKur({ strateji: yeni }));
    }
  };

  const handleImport = async () => {
    if (!file || !preview || !previewIstek) {
      setError('Lütfen dosya seçiniz ve ön izleme yapınız');
      return;
    }

    if (!confirmImport) {
      setError('Lütfen ön izlemeyi gözden geçirme onayını işaretleyiniz');
      return;
    }

    if (activeTab === 'acilis-bakiye' && !tarih) {
      setError('Açılış bakiyesi için tarih gereklidir');
      return;
    }

    try {
      setLoading(true);
      setError('');
      setUygulamaHatalari([]);
      const formData = new FormData();
      formData.append('dosya', file);

      const response = await apiCall(
        `/api/goc/uygula/${activeTab}?${gocSorgu({
          ...previewIstek,
          atlaHatalilari,
          tarih: tarih || undefined,
          beklenenBakiye: beklenenBakiye || undefined,
        })}`,
        { method: 'POST', body: formData },
      );

      if (response.status === 422) {
        const errorData = (await response.json()) as { detail?: { mesaj?: string; hatalar?: HataOut[] } | string };
        const detay = errorData.detail;
        if (typeof detay === 'string') {
          setError(detay);
        } else {
          setError(detay?.mesaj || 'İçe aktarma sırasında hata oluştu');
          setUygulamaHatalari(detay?.hatalar ?? []);
        }
        return;
      }

      if (!response.ok) {
        const errorMessage = await getErrorMessage(response, `İçe aktarma yapılamadı: ${response.status}`);
        throw new Error(errorMessage);
      }

      const data = (await response.json()) as UygulaOut;
      setResult(data);
      setPreview(null);
      setPreviewIstek(null);
      setConfirmImport(false);
      setFile(null);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'İçe aktarma yapılamadı';
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  const handleTabChange = (tab: GocTur) => {
    setActiveTab(tab);
    setFile(null);
    setError('');
    setTarih('');
    setBeklenenBakiye('');
    setProfilSecimi('otomatik');
    sifirla();
  };

  const eslemeDegisti = preview ? !eslemeAyni(taslak, eslemeTaslaginiKur(preview)) : false;
  const mutabakatSonucu: boolean | null = preview
    ? beklenenBakiye
      ? Number(preview.dosya_net) === Number(beklenenBakiye)
      : mutabakatFarki(preview.dosya_net, preview.bakiye_toplami)
    : null;

  const uygulamaHatalariSatirlari: HataSatiri[] = uygulamaHatalari.slice(0, 50).map((h, sira) => ({ ...h, sira }));
  const onizlemeHatalariSatirlari: HataSatiri[] = (preview?.hatalar ?? []).slice(0, 20).map((h, sira) => ({ ...h, sira }));

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="Veri Aktarımı (GOC)"
        aciklama="Cari, stok ve açılış bakiyelerini Excel veya CSV dosyasından içe aktarın."
      />

      <div role="group" aria-label="Aktarım türü" className="flex gap-1 overflow-x-auto border-b border-kenar">
        {Object.entries(GOC_TURLERI).map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-pressed={activeTab === key}
            onClick={() => handleTabChange(key as GocTur)}
            className={`-mb-px min-h-11 whitespace-nowrap border-b-2 px-4 text-base font-semibold transition-colors ${
              activeTab === key
                ? 'border-brand-600 text-brand-700'
                : 'border-transparent text-ink-600 hover:text-ink-900'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tenantView && <Alert tonu="uyari">Salt okunur görünüm</Alert>}

      {error && <Alert tonu="hata">{error}</Alert>}

      {uygulamaHatalari.length > 0 && (
        <Card baslik="Hatalı Satırlar" baslikDuzeyi={3}>
          <ResponsiveTable
            etiket="Hatalı satırlar"
            columns={HATA_KOLONLARI}
            satirlar={uygulamaHatalariSatirlari}
            satirAnahtari={(h) => String(h.sira)}
          />
        </Card>
      )}

      {result && (
        <Alert tonu="basari" rol="status">
          <div className="flex flex-col gap-6">
            <h2 className="text-lg font-semibold text-ink-900">İçe Aktarma Başarılı</h2>

            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              <Stat etiket="Yazılan" deger={result.olusturulan} />
              <Stat etiket="Güncellenen" deger={result.guncellenen} />
              <Stat etiket="Atlanan (Mükerrer)" deger={result.atlanan_mukerrer} />
              <Stat etiket="Atlanan (Hatalı)" deger={result.atlanan_hatali} />
            </div>

            {result.mutabakat && (
              <MutabakatKarti
                mutabakat={result.mutabakat}
                toplamBorc={result.toplam_borc}
                toplamAlacak={result.toplam_alacak}
              />
            )}

            {activeTab === 'acilis-bakiye' && result.cariler.length > 0 && (
              <CariBakiyeTablosu cariler={result.cariler} />
            )}

            {result.hatalar.length > 0 && (
              <Card baslik="Atlanan Satırlar" baslikDuzeyi={3}>
                <ResponsiveTable
                  etiket="Atlanan satırlar"
                  columns={HATA_KOLONLARI}
                  satirlar={result.hatalar.map((h, sira) => ({ ...h, sira }))}
                  satirAnahtari={(h) => String(h.sira)}
                />
              </Card>
            )}

            <div>
              <Button
                variant="ikincil"
                onClick={() => {
                  setResult(null);
                  setFile(null);
                  setTarih('');
                  setBeklenenBakiye('');
                }}
              >
                Yeni İçe Aktarma
              </Button>
            </div>
          </div>
        </Alert>
      )}

      {!result && (
        <fieldset disabled={loading || tenantView} className="flex min-w-0 flex-col gap-6">
          <Card
            baslik={`${GOC_TURLERI[activeTab]} İçe Aktar`}
            eylem={
              !tenantView && (
                <Button variant="ikincil" ikon={Download} onClick={downloadTemplate}>
                  Şablonu İndir
                </Button>
              )
            }
          >
            <div className="flex flex-col gap-6">
              <Field etiket="Dosya Seçiniz (.xlsx, .csv)" id="goc-dosya" ipucu={file ? undefined : 'Dosya seçtikten sonra ön izleme yapabilirsiniz.'}>
                <Input id="goc-dosya" type="file" accept=".xlsx,.csv" onChange={handleFileSelect} className="file:me-4 file:rounded-md file:border-0 file:bg-ink-100 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-ink-900" />
              </Field>
              {file && (
                <p className="-mt-3 text-sm text-ink-600">
                  Seçili dosya: <span className="font-medium text-ink-900">{file.name}</span>
                </p>
              )}

              <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
                <Field
                  etiket="Kaynak Program"
                  id="goc-profil"
                  ipucu={
                    profilSecimi === 'otomatik'
                      ? 'Başlıklara göre en uygun profil seçilir.'
                      : profiller.find((p) => p.id === profilSecimi)?.aciklama
                  }
                >
                  <Select value={profilSecimi} onChange={(e) => profilDegistir(e.target.value)}>
                    <option value="otomatik">Otomatik tespit</option>
                    {profiller.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.ad}
                      </option>
                    ))}
                  </Select>
                </Field>

                <Field etiket="Mükerrer Kayıt Varsayılanı" id="goc-strateji">
                  <Select value={strateji} onChange={(e) => stratejiDegistir(e.target.value as GocStrateji)}>
                    {(Object.keys(STRATEJI_ETIKETLERI) as GocStrateji[]).map((s) => (
                      <option key={s} value={s}>
                        {STRATEJI_ETIKETLERI[s]}
                      </option>
                    ))}
                  </Select>
                </Field>
              </div>

              {activeTab === 'acilis-bakiye' && (
                <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
                  <Field etiket="Tarih (Zorunlu)" id="goc-tarih">
                    <Input id="goc-tarih" type="date" value={tarih} onChange={(e) => setTarih(e.target.value)} />
                  </Field>
                  <Field etiket="Beklenen Toplam Bakiye (İsteğe Bağlı)" id="goc-beklenen">
                    <Input
                      id="goc-beklenen"
                      type="number"
                      step="0.01"
                      value={beklenenBakiye}
                      onChange={(e) => setBeklenenBakiye(e.target.value)}
                      placeholder="0.00"
                    />
                  </Field>
                </div>
              )}

              {strateji === 'atla' && (
                <Checkbox
                  etiket="Hatalı satırları atla"
                  checked={atlaHatalilari}
                  onChange={(e) => setAtlaHatalilari(e.target.checked)}
                />
              )}

              <div>
                <Button onClick={handlePreview} disabled={!file || loading || tenantView} yukleniyor={loading} tamGenislik className="sm:w-auto">
                  {loading ? 'İşleniyor...' : 'Ön İzle'}
                </Button>
              </div>
            </div>
          </Card>

          {preview && (
            <Card baslik="Ön İzleme Özeti">
              <div className="flex flex-col gap-6">
                <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
                  <Stat etiket="Toplam Satır" deger={preview.toplam_satir} />
                  <Stat etiket="Geçerli" deger={preview.gecerli_sayisi} />
                  <Stat etiket="Hatalı" deger={preview.hatali_sayisi} />
                  <Stat etiket="Mükerrer" deger={preview.mukerrer_sayisi} />
                </div>

                <div className="flex flex-col gap-1 rounded-lg bg-ink-50 p-4 text-base text-ink-900">
                  <div>
                    Kaynak: <span className="font-semibold">{profilAdi(preview.profil)}</span>
                    {preview.profil_otomatik ? ' (otomatik tespit)' : ' (elle seçildi)'}
                  </div>
                  <div>
                    Başlık satırı: <span className="font-semibold">{preview.baslik_satiri ?? '-'}</span>
                    {preview.ustte_atlanan > 0 && ` (üstteki ${preview.ustte_atlanan} satır yok sayıldı)`}
                  </div>
                  {preview.profil_otomatik && preview.profil_adaylari.length > 0 && (
                    <div className="text-ink-600">
                      Adaylar: {preview.profil_adaylari.map((a) => `${a.ad} ${a.puan}`).join(' · ')}
                    </div>
                  )}
                </div>

                {preview.dogrulanamadi && <Alert tonu="uyari" baslik="Uyarı">{preview.dogrulanamadi}</Alert>}

                {preview.sutun_hatalari.length > 0 && (
                  <Alert tonu="hata">
                    <ul className="flex flex-col gap-1">
                      {preview.sutun_hatalari.map((m, idx) => (
                        <li key={idx}>{m}</li>
                      ))}
                    </ul>
                  </Alert>
                )}

                <Card baslik="Sütun Eşleme" baslikDuzeyi={3} aciklama="Her kaynak sütununun hangi alana yazılacağını seçin. “Yok say” sütunu içe aktarmaz.">
                  <div className="flex flex-col gap-4">
                    <ul className="flex flex-col divide-y divide-kenar">
                      {preview.sutunlar.map((s) => (
                        <li key={s.indeks} className="grid gap-3 py-4 md:grid-cols-2 md:items-end">
                          <div className="min-w-0">
                            <p className="break-words font-semibold text-ink-900">{s.baslik}</p>
                            <p className="text-sm text-ink-600">
                              Otomatik öneri: {s.onerilen ? preview.alan_secenekleri[s.onerilen] ?? s.onerilen : 'yok'}
                            </p>
                          </div>
                          <Field etiket="Hedef alan">
                            <Select
                              aria-label={`${s.baslik} hedef alan`}
                              value={taslak[s.indeks] ?? ''}
                              onChange={(e) => setTaslak({ ...taslak, [s.indeks]: e.target.value || null })}
                            >
                              <option value="">— Yok say —</option>
                              {Object.entries(preview.alan_secenekleri).map(([alan, etiket]) => (
                                <option key={alan} value={alan}>
                                  {etiket}
                                </option>
                              ))}
                            </Select>
                          </Field>
                        </li>
                      ))}
                    </ul>
                    <div className="flex flex-col gap-3 sm:flex-row">
                      <Button variant="ikincil" onClick={eslemeUygula} disabled={!eslemeDegisti || loading}>
                        Eşlemeyi Yeniden Kontrol Et
                      </Button>
                      {esleme !== undefined && (
                        <Button variant="hayalet" onClick={otomatikEslemeyeDon} disabled={loading}>
                          Otomatik Eşlemeye Dön
                        </Button>
                      )}
                    </div>
                  </div>
                </Card>

                {preview.mukerrerler.length > 0 && (
                  <Card baslik="Mükerrer Kayıtlar" baslikDuzeyi={3} aciklama={'Aynı anahtarlı kayıtlar için satır bazında karar verebilirsiniz. “Varsayılan”, üstteki mükerrer kayıt seçeneğini kullanır.'}>
                    <ul className="flex flex-col divide-y divide-kenar">
                      {preview.mukerrerler.map((m) => (
                        <li key={m.satir} className="grid gap-3 py-4 md:grid-cols-[1fr_16rem] md:items-end">
                          <div className="min-w-0 text-base text-ink-900">
                            <p className="break-words font-semibold">{m.anahtar}</p>
                            <p className="text-sm text-ink-600">
                              Satır {m.satir} · {m.kaynak === 'dosya' ? 'Dosya içi' : 'Veritabanında kayıtlı'} · İlk satır: {m.ilk_satir ?? '-'}
                            </p>
                          </div>
                          <Field etiket="Karar">
                            <Select
                              aria-label={`Satır ${m.satir} mükerrer kararı`}
                              value={kararlar[m.satir] ?? 'varsayilan'}
                              onChange={(e) => kararDegistir(m.satir, e.target.value as MukerrerKarari)}
                            >
                              {(Object.keys(KARAR_ETIKETLERI) as MukerrerKarari[]).map((k) => (
                                <option key={k} value={k}>
                                  {k === 'varsayilan' ? `Varsayılan (${KARAR_ETIKETLERI[strateji]})` : KARAR_ETIKETLERI[k]}
                                </option>
                              ))}
                            </Select>
                          </Field>
                        </li>
                      ))}
                    </ul>
                  </Card>
                )}

                {preview.hatalar.length > 0 && (
                  <Card baslik="Hatalı Satırlar" baslikDuzeyi={3}>
                    <div className="flex flex-col gap-3">
                      <ResponsiveTable
                        etiket="Önizleme hataları"
                        columns={HATA_KOLONLARI}
                        satirlar={onizlemeHatalariSatirlari}
                        satirAnahtari={(h) => String(h.sira)}
                      />
                      {preview.hatalar.length > 20 && (
                        <p className="text-sm text-ink-600">ve {preview.hatalar.length - 20} daha fazla hata...</p>
                      )}
                    </div>
                  </Card>
                )}

                {preview.eslesmeyen_sutunlar.length > 0 && (
                  <Alert tonu="uyari" baslik="Eşleşmeyen Sütunlar (yok sayıldı)">
                    <ul className="flex flex-col gap-1">
                      {preview.eslesmeyen_sutunlar.map((sutun, idx) => (
                        <li key={idx}>{sutun}</li>
                      ))}
                    </ul>
                  </Alert>
                )}

                {preview.uyarilar.length > 0 && (
                  <Alert tonu="bilgi" baslik="Uyarılar">
                    <ul className="flex flex-col gap-1">
                      {preview.uyarilar.map((uyari, idx) => (
                        <li key={idx}>{uyari}</li>
                      ))}
                    </ul>
                  </Alert>
                )}

                {activeTab === 'acilis-bakiye' && preview.dosya_net !== null && (
                  <MutabakatKarti
                    mutabakat={{
                      beklenen_bakiye: beklenenBakiye || preview.bakiye_toplami,
                      yazilan_net: preview.dosya_net,
                      uyusuyor: mutabakatSonucu ?? true,
                      kaynak: beklenenBakiye
                        ? 'Girilen beklenen bakiye'
                        : preview.bakiye_toplami !== null
                          ? 'Bakiye sütunu toplamı'
                          : 'Karşılaştırma yok',
                    }}
                    toplamBorc={preview.toplam_borc}
                    toplamAlacak={preview.toplam_alacak}
                    dosyaNetEtiketi="Dosya net toplamı"
                    karsilastirilabilir={mutabakatSonucu !== null}
                  />
                )}

                <div className="flex flex-col gap-4 border-t border-kenar pt-6">
                  <Checkbox
                    etiket="Ön izlemeyi gözden geçirdim ve içe aktar"
                    checked={confirmImport}
                    onChange={(e) => setConfirmImport(e.target.checked)}
                  />
                  <div className="flex flex-col gap-3 sm:flex-row sm:justify-end">
                    <Button variant="ikincil" onClick={() => setPreview(null)}>
                      Geri
                    </Button>
                    <Button onClick={handleImport} disabled={!confirmImport || loading || tenantView} yukleniyor={loading}>
                      {loading ? 'İçe Aktarılıyor...' : 'İçe Aktar'}
                    </Button>
                  </div>
                </div>
              </div>
            </Card>
          )}
        </fieldset>
      )}
    </div>
  );
}

function MutabakatKarti({
  mutabakat,
  toplamBorc,
  toplamAlacak,
  dosyaNetEtiketi = 'Yazılan net',
  karsilastirilabilir = true,
}: {
  mutabakat: MutabakatOut;
  toplamBorc?: string | null;
  toplamAlacak?: string | null;
  dosyaNetEtiketi?: string;
  karsilastirilabilir?: boolean;
}) {
  const uyumlu = karsilastirilabilir && mutabakat.uyusuyor;
  const mesaj = karsilastirilabilir
    ? uyumlu
      ? `Mutabakat uyumlu (${mutabakat.kaynak}).`
      : `Mutabakat uyuşmuyor (${mutabakat.kaynak}).`
    : 'Karşılaştırılacak beklenen bakiye yok.';

  return (
    <Card baslik="Muhasebe Mutabakatı" baslikDuzeyi={3}>
      <div className="flex flex-col gap-4">
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          <Stat etiket="Toplam Borç" deger={sayiBicimi(toplamBorc)} />
          <Stat etiket="Toplam Alacak" deger={sayiBicimi(toplamAlacak)} />
          <Stat etiket={dosyaNetEtiketi} deger={sayiBicimi(mutabakat.yazilan_net)} />
          <Stat etiket="Beklenen" deger={sayiBicimi(mutabakat.beklenen_bakiye)} />
        </div>
        <Alert tonu={uyumlu ? 'basari' : 'uyari'}>{mesaj}</Alert>
      </div>
    </Card>
  );
}

type BakiyeSatiri = CariBakiyeOut;

const BAKIYE_KOLONLARI: TabloKolonu<BakiyeSatiri>[] = [
  { anahtar: 'unvan', baslik: 'Ünvan', hucre: (c) => c.unvan, mobilde: 'baslik' },
  { anahtar: 'vergi_no', baslik: 'Vergi No', hucre: (c) => c.vergi_no || '-', mobilde: 'alt' },
  { anahtar: 'onceki', baslik: 'Önceki', hucre: (c) => sayiBicimi(c.onceki_bakiye), hizala: 'sag', mobilde: 'alt' },
  { anahtar: 'yazilan', baslik: 'Yazılan', hucre: (c) => sayiBicimi(c.yazilan_net), hizala: 'sag', mobilde: 'alt' },
  { anahtar: 'sonuc', baslik: 'Sonuç', hucre: (c) => sayiBicimi(c.sonuc_bakiye), hizala: 'sag', mobilde: 'ust-sag' },
];

function CariBakiyeTablosu({ cariler }: { cariler: CariBakiyeOut[] }) {
  return (
    <Card baslik="Bakiye Özeti" baslikDuzeyi={3}>
      <ResponsiveTable
        etiket="Bakiye özeti"
        columns={BAKIYE_KOLONLARI}
        satirlar={cariler}
        satirAnahtari={(c) => c.cari_id}
      />
    </Card>
  );
}
