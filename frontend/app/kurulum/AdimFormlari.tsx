'use client';

import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { useRouter } from 'next/navigation';
import { Button, Alert, Card, Field, Input, MoneyInput, Select, Textarea } from '@/components/ui';
import { apiCall, apiJson, getErrorMessage } from '@/lib/api';
import { PARA_BIRIMLERI } from '@/lib/doviz';
import { vknTcknHatasi, type KurulumDurumu } from '@/lib/kurulum';
import { kimlikNoHatasi } from '@/lib/kimlikNo';

export interface AdimProps {
  salt: boolean;
  durum: KurulumDurumu | null;
  tamam: boolean;
  onKaydedildi: () => Promise<void>;
}

interface FirmaProfiliCevap {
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

interface HesapCevap {
  id: string;
  ad: string;
  tip: 'kasa' | 'banka';
  para_birimi: string;
}

type KdvDeger = '0' | '1' | '10' | '20';

function Bolum({ baslik, children }: { baslik: string; children: ReactNode }) {
  return (
    <Card baslik={baslik} baslikDuzeyi={3}>
      {children}
    </Card>
  );
}

function Durum({ tamam, metin }: { tamam: boolean; metin: string }) {
  return <Alert tonu={tamam ? 'basari' : 'uyari'}>{`${tamam ? 'Tamamlandı: ' : 'Henüz yapılmadı: '}${metin}`}</Alert>;
}

function Hata({ mesaj }: { mesaj: string }) {
  if (!mesaj) return null;
  return <Alert tonu="hata">{mesaj}</Alert>;
}

function fiyatCevir(deger: string): string | null {
  const temiz = deger.trim().replace(',', '.');
  if (temiz === '') return '0';
  return /^\d+(\.\d{1,4})?$/.test(temiz) ? temiz : null;
}

export function FirmaAdimi({ salt, onKaydedildi }: AdimProps) {
  const [vkn, setVkn] = useState('');
  const [unvan, setUnvan] = useState('');
  const [vergiDairesi, setVergiDairesi] = useState('');
  const [il, setIl] = useState('');
  const [ilce, setIlce] = useState('');
  const [postaKodu, setPostaKodu] = useState('');
  const [adres, setAdres] = useState('');
  const [ad, setAd] = useState('');
  const [soyad, setSoyad] = useState('');
  const [mevcut, setMevcut] = useState<FirmaProfiliCevap | null>(null);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [hata, setHata] = useState('');

  useEffect(() => {
    let iptal = false;
    apiCall('/api/efatura/firma-profili')
      .then(async (res) => {
        if (!res.ok || iptal) return;
        const veri = (await res.json()) as FirmaProfiliCevap;
        if (iptal) return;
        setMevcut(veri);
        setVkn(veri.vkn);
        setUnvan(veri.unvan);
        setVergiDairesi(veri.vergi_dairesi ?? '');
        setIl(veri.il ?? '');
        setIlce(veri.ilce ?? '');
        setPostaKodu(veri.posta_kodu ?? '');
        setAdres(veri.adres ?? '');
        setAd(veri.ad ?? '');
        setSoyad(veri.soyad ?? '');
      })
      .catch(() => {
        if (!iptal) setHata('Firma bilgileri yüklenemedi');
      })
      .finally(() => {
        if (!iptal) setYukleniyor(false);
      });
    return () => {
      iptal = true;
    };
  }, []);

  async function gonder(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (salt || kaydediliyor) return;
    const vknHata = vknTcknHatasi(vkn);
    if (vknHata) {
      setHata(vknHata);
      return;
    }
    if (unvan.trim() === '') {
      setHata('Unvan giriniz');
      return;
    }
    if (vkn.trim().length === 11 && (ad.trim() === '' || soyad.trim() === '')) {
      setHata('TCKN ile kayıtlı firmada ad ve soyad zorunludur');
      return;
    }
    if (postaKodu.trim() !== '' && !/^\d{5}$/.test(postaKodu.trim())) {
      setHata('Posta kodu 5 haneli olmalıdır');
      return;
    }
    setHata('');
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
          ulke: mevcut?.ulke || 'Türkiye',
          email: mevcut?.email ?? null,
          telefon: mevcut?.telefon ?? null,
        }),
      });
      if (!yanit.ok) {
        setHata(await getErrorMessage(yanit, 'Firma bilgileri kaydedilemedi'));
        return;
      }
      await onKaydedildi();
    } catch {
      setHata('Firma bilgileri kaydedilemedi');
    } finally {
      setKaydediliyor(false);
    }
  }

  if (yukleniyor) return <p className="text-base text-ink-600">Yükleniyor...</p>;

  return (
    <form onSubmit={gonder} className="flex flex-col gap-6" aria-label="Firma bilgileri">
      <div className="grid gap-5 sm:grid-cols-2">
        <Field etiket="VKN / TCKN" zorunlu ipucu="10 veya 11 haneli">
          <Input
            inputMode="numeric"
            maxLength={11}
            value={vkn}
            onChange={(e) => setVkn(e.target.value.replace(/\D/g, ''))}
            disabled={salt}
            placeholder="10 veya 11 haneli"
            autoComplete="off"
          />
        </Field>
        <Field etiket="Unvan" zorunlu>
          <Input value={unvan} onChange={(e) => setUnvan(e.target.value)} disabled={salt} maxLength={255} />
        </Field>
        {vkn.length === 11 && (
          <>
            <Field etiket="Ad" zorunlu>
              <Input value={ad} onChange={(e) => setAd(e.target.value)} disabled={salt} maxLength={64} />
            </Field>
            <Field etiket="Soyad" zorunlu>
              <Input value={soyad} onChange={(e) => setSoyad(e.target.value)} disabled={salt} maxLength={64} />
            </Field>
          </>
        )}
        <Field etiket="Vergi dairesi">
          <Input value={vergiDairesi} onChange={(e) => setVergiDairesi(e.target.value)} disabled={salt} maxLength={128} />
        </Field>
        <Field etiket="İl">
          <Input value={il} onChange={(e) => setIl(e.target.value)} disabled={salt} maxLength={64} />
        </Field>
        <Field etiket="İlçe">
          <Input value={ilce} onChange={(e) => setIlce(e.target.value)} disabled={salt} maxLength={64} />
        </Field>
        <Field etiket="Posta kodu">
          <Input
            inputMode="numeric"
            maxLength={5}
            value={postaKodu}
            onChange={(e) => setPostaKodu(e.target.value.replace(/\D/g, ''))}
            disabled={salt}
          />
        </Field>
        <Field etiket="Adres" className="sm:col-span-2">
          <Textarea rows={3} value={adres} onChange={(e) => setAdres(e.target.value)} disabled={salt} />
        </Field>
      </div>
      <Hata mesaj={hata} />
      {!salt && (
        <Button type="submit" tamGenislik className="sm:w-auto" yukleniyor={kaydediliyor}>
          {kaydediliyor ? 'Kaydediliyor...' : 'Kaydet ve devam et'}
        </Button>
      )}
    </form>
  );
}

export function KasaAdimi({ salt, durum, onKaydedildi }: AdimProps) {
  const [hesaplar, setHesaplar] = useState<HesapCevap[]>([]);
  const [ad, setAd] = useState('');
  const [tip, setTip] = useState<'kasa' | 'banka'>('kasa');
  const [paraBirimi, setParaBirimi] = useState<string>('TRY');
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [hata, setHata] = useState('');

  useEffect(() => {
    let iptal = false;
    apiJson<HesapCevap[]>('/api/kasa/hesaplar')
      .then((liste) => {
        if (!iptal) setHesaplar(liste);
      })
      .catch(() => {
        if (!iptal) setHata('Hesaplar yüklenemedi');
      });
    return () => {
      iptal = true;
    };
  }, [durum]);

  async function gonder(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (salt || kaydediliyor) return;
    if (ad.trim() === '') {
      setHata('Hesap adı giriniz');
      return;
    }
    setHata('');
    setKaydediliyor(true);
    try {
      const yanit = await apiCall('/api/kasa/hesaplar', {
        method: 'POST',
        body: JSON.stringify({ ad: ad.trim(), tip, para_birimi: paraBirimi }),
      });
      if (!yanit.ok) {
        setHata(await getErrorMessage(yanit, 'Hesap oluşturulamadı'));
        return;
      }
      setAd('');
      await onKaydedildi();
    } catch {
      setHata('Hesap oluşturulamadı');
    } finally {
      setKaydediliyor(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      {hesaplar.length > 0 && (
        <ul className="divide-y divide-kenar overflow-hidden rounded-lg border border-kenar">
          {hesaplar.map((h) => (
            <li key={h.id} className="flex justify-between gap-4 px-4 py-3 text-base">
              <span className="font-medium text-ink-900">{h.ad}</span>
              <span className="text-ink-600">{h.tip === 'kasa' ? 'Kasa' : 'Banka'} · {h.para_birimi}</span>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={gonder} className="flex flex-col gap-6" aria-label="Kasa veya banka hesabı">
        <div className="grid gap-5 sm:grid-cols-3">
          <Field etiket="Hesap adı" zorunlu className="sm:col-span-1">
            <Input
              value={ad}
              onChange={(e) => setAd(e.target.value)}
              disabled={salt}
              maxLength={255}
              placeholder="Ana kasa, Ziraat TL hesabı"
            />
          </Field>
          <Field etiket="Tür">
            <Select value={tip} onChange={(e) => setTip(e.target.value as 'kasa' | 'banka')} disabled={salt}>
              <option value="kasa">Kasa</option>
              <option value="banka">Banka</option>
            </Select>
          </Field>
          <Field etiket="Para birimi">
            <Select value={paraBirimi} onChange={(e) => setParaBirimi(e.target.value)} disabled={salt}>
              <option value="TRY">TRY</option>
              {PARA_BIRIMLERI.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <Hata mesaj={hata} />
        {!salt && (
          <Button type="submit" tamGenislik className="sm:w-auto" yukleniyor={kaydediliyor}>
            {kaydediliyor ? 'Ekleniyor...' : hesaplar.length > 0 ? 'Hesap ekle' : 'Hesabı ekle ve devam et'}
          </Button>
        )}
      </form>
      <p className="text-sm text-ink-600">Hesap, kasa ekranında tahsilat ve ödemeleri işlemek için kullanılır.</p>
    </div>
  );
}

export function VeriAdimi({ salt, durum, onKaydedildi }: AdimProps) {
  const router = useRouter();
  const ilkCari = durum?.adimlar.find((a) => a.kod === 'ilk_cari')?.tamam ?? false;
  const ilkUrun = durum?.adimlar.find((a) => a.kod === 'ilk_urun')?.tamam ?? false;
  const [unvan, setUnvan] = useState('');
  const [tip, setTip] = useState<'musteri' | 'tedarikci'>('musteri');
  const [vergiNo, setVergiNo] = useState('');
  const [ad, setAd] = useState('');
  const [soyad, setSoyad] = useState('');
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [hata, setHata] = useState('');

  async function gonder(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (salt || kaydediliyor) return;
    if (unvan.trim() === '') {
      setHata('Cari unvanı giriniz');
      return;
    }
    const vergiHata = kimlikNoHatasi(vergiNo, ad, soyad);
    if (vergiHata) {
      setHata(vergiHata);
      return;
    }
    const tckn = vergiNo.trim().length === 11;
    setHata('');
    setKaydediliyor(true);
    try {
      const yanit = await apiCall('/api/cari', {
        method: 'POST',
        body: JSON.stringify({
          unvan: unvan.trim(),
          tip,
          vergi_no: vergiNo.trim() || null,
          ad: tckn ? ad.trim() : null,
          soyad: tckn ? soyad.trim() : null,
        }),
      });
      if (!yanit.ok) {
        setHata(await getErrorMessage(yanit, 'Cari eklenemedi'));
        return;
      }
      setUnvan('');
      setVergiNo('');
      setAd('');
      setSoyad('');
      await onKaydedildi();
    } catch {
      setHata('Cari eklenemedi');
    } finally {
      setKaydediliyor(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <Bolum baslik="Excel'den aktar">
        <div className="flex flex-col gap-4">
          <p className="text-base text-ink-700">
            Cari ve ürün listeniz Excel dosyasındaysa, aktarım ekranında şablonu indirip dosyanızı yükleyebilirsiniz.
          </p>
          <div>
            <Button variant="ikincil" onClick={() => router.push('/goc')}>
              Excel aktarımına git
            </Button>
          </div>
          <Durum tamam={ilkUrun} metin={ilkUrun ? 'En az bir ürün var.' : 'Henüz ürün yok. Ürünleri stok sayfasından ya da Excel ile ekleyebilirsiniz.'} />
        </div>
      </Bolum>

      <Bolum baslik="İlk cariyi elle ekle">
        <div className="flex flex-col gap-5">
          <Durum tamam={ilkCari} metin={ilkCari ? 'En az bir cari var.' : 'Henüz cari yok.'} />
          <form onSubmit={gonder} className="flex flex-col gap-6" aria-label="İlk cari">
            <div className="grid gap-5 sm:grid-cols-3">
              <Field etiket="Unvan" zorunlu className="sm:col-span-1">
                <Input value={unvan} onChange={(e) => setUnvan(e.target.value)} disabled={salt} maxLength={255} />
              </Field>
              <Field etiket="Tür">
                <Select value={tip} onChange={(e) => setTip(e.target.value as 'musteri' | 'tedarikci')} disabled={salt}>
                  <option value="musteri">Müşteri</option>
                  <option value="tedarikci">Tedarikçi</option>
                </Select>
              </Field>
              <Field etiket="VKN / TCKN (isteğe bağlı)">
                <Input
                  inputMode="numeric"
                  maxLength={11}
                  value={vergiNo}
                  onChange={(e) => setVergiNo(e.target.value.replace(/\D/g, ''))}
                  disabled={salt}
                />
              </Field>
              {vergiNo.length === 11 && (
                <>
                  <Field etiket="Ad" zorunlu>
                    <Input value={ad} onChange={(e) => setAd(e.target.value)} disabled={salt} maxLength={64} required />
                  </Field>
                  <Field etiket="Soyad" zorunlu>
                    <Input value={soyad} onChange={(e) => setSoyad(e.target.value)} disabled={salt} maxLength={64} required />
                  </Field>
                </>
              )}
            </div>
            <Hata mesaj={hata} />
            {!salt && (
              <Button type="submit" tamGenislik className="sm:w-auto" yukleniyor={kaydediliyor}>
                {kaydediliyor ? 'Ekleniyor...' : 'Cariyi ekle ve devam et'}
              </Button>
            )}
          </form>
        </div>
      </Bolum>
    </div>
  );
}

export function UrunAdimi({ salt, tamam, onKaydedildi }: AdimProps) {
  const [ad, setAd] = useState('');
  const [kod, setKod] = useState('');
  const [birim, setBirim] = useState('Adet');
  const [kdv, setKdv] = useState<KdvDeger>('20');
  const [alis, setAlis] = useState('');
  const [satis, setSatis] = useState('');
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [hata, setHata] = useState('');

  async function gonder(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (salt || kaydediliyor) return;
    if (ad.trim() === '') {
      setHata('Ürün adı giriniz');
      return;
    }
    if (kod.trim() === '') {
      setHata('Ürün kodu giriniz');
      return;
    }
    if (birim.trim() === '') {
      setHata('Birim giriniz');
      return;
    }
    const satisFiyati = satis.trim() === '' ? null : fiyatCevir(satis);
    if (satisFiyati === null) {
      setHata('Satış fiyatı giriniz (en fazla 4 ondalık basamak)');
      return;
    }
    const alisFiyati = fiyatCevir(alis);
    if (alisFiyati === null) {
      setHata('Alış fiyatı geçerli bir sayı olmalıdır');
      return;
    }
    setHata('');
    setKaydediliyor(true);
    try {
      const yanit = await apiCall('/api/stok', {
        method: 'POST',
        body: JSON.stringify({
          kod: kod.trim(),
          ad: ad.trim(),
          birim: birim.trim(),
          kdv_orani: Number(kdv),
          alis_fiyati: alisFiyati,
          satis_fiyati: satisFiyati,
          aktif: true,
        }),
      });
      if (!yanit.ok) {
        setHata(await getErrorMessage(yanit, 'Ürün eklenemedi'));
        return;
      }
      setAd('');
      setKod('');
      setAlis('');
      setSatis('');
      await onKaydedildi();
    } catch {
      setHata('Ürün eklenemedi');
    } finally {
      setKaydediliyor(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <Durum tamam={tamam} metin={tamam ? 'En az bir ürün ya da hizmet var.' : 'Henüz ürün ya da hizmet yok.'} />
      <form onSubmit={gonder} className="flex flex-col gap-6" aria-label="İlk ürün ya da hizmet">
        <div className="grid gap-5 sm:grid-cols-3">
          <Field etiket="Ürün adı" zorunlu>
            <Input value={ad} onChange={(e) => setAd(e.target.value)} disabled={salt} maxLength={255} />
          </Field>
          <Field etiket="Kod" zorunlu>
            <Input value={kod} onChange={(e) => setKod(e.target.value)} disabled={salt} maxLength={64} />
          </Field>
          <Field etiket="Birim" zorunlu>
            <Input value={birim} onChange={(e) => setBirim(e.target.value)} disabled={salt} maxLength={16} />
          </Field>
          <Field etiket="KDV oranı">
            <Select value={kdv} onChange={(e) => setKdv(e.target.value as KdvDeger)} disabled={salt}>
              <option value="20">%20</option>
              <option value="10">%10</option>
              <option value="1">%1</option>
              <option value="0">%0</option>
            </Select>
          </Field>
          <Field etiket="Alış fiyatı" ipucu="Boş bırakılırsa 0">
            <MoneyInput value={alis} onChange={setAlis} disabled={salt} placeholder="0,00" />
          </Field>
          <Field etiket="Satış fiyatı" zorunlu>
            <MoneyInput value={satis} onChange={setSatis} disabled={salt} placeholder="0,00" />
          </Field>
        </div>
        <Hata mesaj={hata} />
        {!salt && (
          <Button type="submit" tamGenislik className="sm:w-auto" yukleniyor={kaydediliyor}>
            {kaydediliyor ? 'Ekleniyor...' : tamam ? 'Ürün ekle' : 'Ürünü ekle ve devam et'}
          </Button>
        )}
      </form>
      <p className="text-sm text-ink-600">Daha fazla ürün ve hizmeti stok sayfasından ya da Excel ile ekleyebilirsiniz.</p>
    </div>
  );
}

export function MuhasebeAdimi({ salt, tamam, onKaydedildi }: AdimProps) {
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [hata, setHata] = useState('');

  async function baslat() {
    if (salt || kaydediliyor || tamam) return;
    setHata('');
    setKaydediliyor(true);
    try {
      const yanit = await apiCall('/api/muhasebe/baslat', { method: 'POST' });
      if (!yanit.ok) {
        setHata(await getErrorMessage(yanit, 'Muhasebe başlatılamadı'));
        return;
      }
      await onKaydedildi();
    } catch {
      setHata('Muhasebe başlatılamadı');
    } finally {
      setKaydediliyor(false);
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <Durum tamam={tamam} metin={tamam ? 'Muhasebe başlatıldı.' : 'Muhasebe henüz başlatılmadı.'} />
      <p className="text-base text-ink-700">
        Başlatma, standart hesap planını ve fiş numaralandırmasını oluşturur. Müşavirinizle çalışmıyorsanız bu adımı atlayabilirsiniz.
      </p>
      <Hata mesaj={hata} />
      {!salt && !tamam && (
        <Button type="button" tamGenislik className="sm:w-auto" onClick={baslat} yukleniyor={kaydediliyor}>
          {kaydediliyor ? 'Başlatılıyor...' : 'Muhasebeyi başlat'}
        </Button>
      )}
    </div>
  );
}

export function MusavirAdimi({ salt, tamam }: AdimProps) {
  const router = useRouter();
  return (
    <div className="flex flex-col gap-5">
      <Durum tamam={tamam} metin={tamam ? 'Müşavir daveti gönderildi.' : 'Henüz müşavir daveti gönderilmedi.'} />
      <p className="text-base text-ink-700">
        Davet kodu oluşturulur; bu kodu müşavirinizle paylaşın. Kod yalnızca bir kez gösterilir. Müşavir kabul ettikten sonra firmanızı kendi hesabından yönetebilir.
      </p>
      {!salt && (
        <div>
          <Button variant="ikincil" onClick={() => router.push('/ayarlar/musavirler')}>
            Müşavirler sayfasına git
          </Button>
        </div>
      )}
    </div>
  );
}

export function FaturaAdimi({ salt, tamam }: AdimProps) {
  const router = useRouter();
  return (
    <div className="flex flex-col gap-5">
      <Durum tamam={tamam} metin={tamam ? 'En az bir onaylı fatura var.' : 'Henüz onaylı fatura yok.'} />
      <p className="text-base text-ink-700">
        Fatura oluşturduktan sonra onaylayın. Onaylı faturalar panelde ve muhasebe kayıtlarında görünür.
      </p>
      {!salt && (
        <div>
          <Button tamGenislik className="sm:w-auto" onClick={() => router.push('/fatura/yeni')}>
            İlk faturayı kes
          </Button>
        </div>
      )}
    </div>
  );
}
