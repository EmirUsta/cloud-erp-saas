'use client';

import { FormEvent, useCallback, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Input,
  Modal,
  OnayPaneli,
  PageHeader,
  Skeleton,
  type BadgeDurum,
} from '@/components/ui';
import { apiCall, hasSession, YETKI_YOK_MESAJI } from '@/lib/api';
import { FirmaMusavir, hataMetni } from '@/lib/musavir';
import { useYukleme } from '@/lib/useYukleme';
import { zamanTarihMetin } from '@/lib/bicim';

const DURUM: Record<string, string> = {
  davet: 'Davet bekliyor',
  aktif: 'Aktif',
  iptal: 'İptal edildi',
};

const DURUM_ROZETI: Record<string, BadgeDurum> = {
  davet: 'beklemede',
  aktif: 'onayli',
  iptal: 'iptal',
};

interface DavetKoduYaniti {
  kod: string;
  kod_son_kullanma: string;
}

export default function MusavirlerPage() {
  const router = useRouter();
  const [links, setLinks] = useState<FirmaMusavir[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [email, setEmail] = useState('');
  const [sending, setSending] = useState(false);
  const [iptalAdayi, setIptalAdayi] = useState<FirmaMusavir | null>(null);
  const [davetKodu, setDavetKodu] = useState<DavetKoduYaniti | null>(null);
  const [sonKullanma, setSonKullanma] = useState('');

  const load = useCallback(async () => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    try {
      const res = await apiCall('/api/musavir-davet');
      setError('');
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(
          res.status === 403
            ? YETKI_YOK_MESAJI
            : hataMetni(b.detail, `Hata: ${res.status}`)
        );
      }
      setLinks(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Liste yüklenemedi');
    } finally {
      setLoading(false);
    }
  }, [router]);

  useYukleme(load);

  async function davetEt(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    setInfo('');
    setSending(true);
    try {
      const res = await apiCall('/api/musavir-davet', {
        method: 'POST',
        body: JSON.stringify({ email }),
      });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(hataMetni(b.detail, 'Davet gönderilemedi'));
      }
      const data: DavetKoduYaniti = await res.json();
      setSonKullanma(new Date(data.kod_son_kullanma).toLocaleString('tr-TR'));
      setDavetKodu(data);
      setEmail('');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Davet gönderilemedi');
    } finally {
      setSending(false);
    }
  }

  function koduKopyala() {
    if (davetKodu) {
      navigator.clipboard.writeText(davetKodu.kod);
      setInfo('Kod kopyalandı');
    }
  }

  async function iptal(id: string) {
    setError('');
    setInfo('');
    try {
      const res = await apiCall(`/api/musavir-davet/${id}`, { method: 'DELETE' });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(hataMetni(b.detail, 'Erişim iptal edilemedi'));
      }
      setIptalAdayi(null);
      setInfo('Erişim iptal edildi');
      await load();
    } catch (err) {
      setIptalAdayi(null);
      setError(err instanceof Error ? err.message : 'Erişim iptal edilemedi');
    }
  }

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="Müşavirler"
        aciklama="Mali müşavirinizin firmanızı kendi hesabından yönetmesi için davet oluşturun."
      />

      {error && <Alert tonu="hata">{error}</Alert>}
      {info && <Alert tonu="basari">{info}</Alert>}

      <Card baslik="Müşavir daveti" aciklama="Davet kodu yalnızca bir kez gösterilir. Kodu müşavirinize kendi kanalınızdan iletin.">
        <form onSubmit={davetEt} className="flex flex-col gap-4 sm:flex-row sm:items-end">
          <div className="min-w-0 flex-1">
            <Field etiket="Müşavir e-posta adresi" zorunlu>
              <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required disabled={sending} />
            </Field>
          </div>
          <Button type="submit" yukleniyor={sending} className="w-full sm:w-auto">
            {sending ? 'Gönderiliyor...' : 'Davet Et'}
          </Button>
        </form>
      </Card>

      {loading && <Skeleton varyant="kart" adet={1} etiket="Müşavir bağlantıları yükleniyor" />}

      {!loading && (
        <Card baslik="Müşavir bağlantıları">
          {links.length === 0 ? (
            <EmptyState baslik="Henüz müşavir bağlantısı yok" aciklama="Yukarıdaki formdan müşavirinize davet gönderebilirsiniz." />
          ) : (
            <ul className="flex flex-col divide-y divide-kenar">
              {links.map((l) => (
                <li key={l.id} className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex min-w-0 flex-col gap-1">
                    <span className="break-all font-semibold text-ink-900">{l.email}</span>
                    <span className="flex flex-wrap items-center gap-2 text-sm text-ink-600">
                      <Badge durum={DURUM_ROZETI[l.durum] ?? 'taslak'}>{DURUM[l.durum] || l.durum}</Badge>
                      <span>Davet: {zamanTarihMetin(l.created_at)}</span>
                      {l.kabul_tarihi && <span>Kabul: {zamanTarihMetin(l.kabul_tarihi)}</span>}
                    </span>
                    {l.durum === 'davet' && (
                      <span className="text-sm text-warning-800">
                        Kod gösterilemez; kaybolduysa daveti iptal edip yeniden gönderin.
                      </span>
                    )}
                  </div>
                  {l.durum !== 'iptal' && (
                    <div className="shrink-0">
                      <Button variant="ikincil" boyut="sm" onClick={() => setIptalAdayi(l)} className="w-full sm:w-auto">
                        Erişimi İptal Et
                      </Button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      {iptalAdayi && (
        <OnayPaneli
          baslik="Erişim iptal edilsin mi?"
          mesaj={`${iptalAdayi.email} adresli müşavirin firmanıza erişimi kapatılır.`}
          onayMetni="Evet, iptal et"
          tehlikeli
          onOnay={() => iptal(iptalAdayi.id)}
          onVazgec={() => setIptalAdayi(null)}
        />
      )}

      <Modal
        acik={davetKodu !== null}
        kapat={() => setDavetKodu(null)}
        baslik="Davet Kodu"
      >
        {davetKodu && (
          <div className="flex flex-col gap-5">
            <div className="flex flex-col gap-2">
              <p className="text-base text-ink-700">Davet kodu:</p>
              <div className="flex flex-col gap-2 sm:flex-row">
                <div className="font-mono min-w-0 flex-1 break-all rounded-md border border-ink-300 bg-ink-100 px-3 py-2 text-base font-bold text-ink-900">
                  {davetKodu.kod}
                </div>
                <Button variant="ikincil" onClick={koduKopyala}>
                  Kopyala
                </Button>
              </div>
            </div>
            <p className="text-base text-ink-700">Son kullanma: {sonKullanma}</p>
            <Alert tonu="uyari">
              Bu kod bir daha gösterilmeyecek. Müşavire kendi kanalınızdan iletin (telefon, mesaj...). Kodu bilen herkes
              erişim kabul edebilir.
            </Alert>
          </div>
        )}
      </Modal>
    </div>
  );
}
