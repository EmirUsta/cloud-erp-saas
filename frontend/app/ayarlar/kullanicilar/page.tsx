'use client';

import { FormEvent, useCallback, useEffect, useState } from 'react';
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
  PageHeader,
  ResponsiveTable,
  Select,
  Skeleton,
  type TabloKolonu,
} from '@/components/ui';
import { apiCall, getErrorMessage, hasSession } from '@/lib/api';
import { useYukleme } from '@/lib/useYukleme';
import {
  benBilgisi,
  Kullanici,
  ROL_ETIKETLERI,
  ROL_SECENEKLERI,
  Rol,
} from '@/lib/kullanici';

interface DavetKoduYaniti {
  email: string;
  rol: Rol;
  kod: string;
  kod_son_kullanma: string;
}

interface Guncelleme {
  rol?: Rol;
  is_active?: boolean;
}

export default function KullanicilarPage() {
  const router = useRouter();
  const [kullanicilar, setKullanicilar] = useState<Kullanici[]>([]);
  const [benimId, setBenimId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [email, setEmail] = useState('');
  const [rol, setRol] = useState<Rol>('satis');
  const [sending, setSending] = useState(false);
  const [davetKodu, setDavetKodu] = useState<DavetKoduYaniti | null>(null);
  const [sonKullanma, setSonKullanma] = useState('');
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!hasSession()) {
      router.push('/login');
      return;
    }
    try {
      const res = await apiCall('/api/kullanicilar');
      setError('');
      if (!res.ok) {
        throw new Error(await getErrorMessage(res, 'Kullanıcılar yüklenemedi'));
      }
      setKullanicilar(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kullanıcılar yüklenemedi');
    } finally {
      setLoading(false);
    }
  }, [router]);

  useYukleme(load);

  useEffect(() => {
    if (!hasSession()) return;
    benBilgisi().then((b) => setBenimId(b?.id ?? null));
  }, []);

  async function davetEt(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');
    setInfo('');
    setSending(true);
    try {
      const res = await apiCall('/api/kullanicilar/davet', {
        method: 'POST',
        body: JSON.stringify({ email, rol }),
      });
      if (!res.ok) {
        throw new Error(await getErrorMessage(res, 'Davet gönderilemedi'));
      }
      const yanit: DavetKoduYaniti = await res.json();
      setSonKullanma(new Date(yanit.kod_son_kullanma).toLocaleString('tr-TR'));
      setDavetKodu(yanit);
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

  async function guncelle(id: string, govde: Guncelleme, basari: string) {
    setError('');
    setInfo('');
    setBusyId(id);
    try {
      const res = await apiCall(`/api/kullanicilar/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(govde),
      });
      if (!res.ok) {
        throw new Error(await getErrorMessage(res, 'Kullanıcı güncellenemedi'));
      }
      setConfirmId(null);
      setInfo(basari);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kullanıcı güncellenemedi');
    } finally {
      setBusyId(null);
    }
  }

  const kolonlar: TabloKolonu<Kullanici>[] = [
    {
      anahtar: 'email',
      baslik: 'E-posta',
      mobilde: 'baslik',
      hucre: (k) => (
        <span className="block">
          <span className="block break-all font-semibold text-ink-900">
            {k.email}
            {k.id === benimId && <span className="ms-2 text-sm font-normal text-ink-600">(siz)</span>}
          </span>
          {(k.full_name || !k.email_verified) && (
            <span className="block text-sm text-ink-600">
              {k.full_name ?? ''}
              {!k.email_verified && (k.full_name ? ' · ' : '') + 'E-posta doğrulanmadı'}
            </span>
          )}
        </span>
      ),
    },
    {
      anahtar: 'rol',
      baslik: 'Rol',
      hucre: (k) => (
        <Select
          aria-label={`${k.email} için yetki`}
          value={k.rol ?? ''}
          disabled={busyId === k.id}
          onChange={(e) => guncelle(k.id, { rol: e.target.value as Rol }, 'Rol güncellendi')}
          className="min-h-11 py-2"
        >
          {ROL_SECENEKLERI.map((r) => (
            <option key={r} value={r}>
              {ROL_ETIKETLERI[r]}
            </option>
          ))}
        </Select>
      ),
    },
    {
      anahtar: 'durum',
      baslik: 'Durum',
      hucre: (k) => (
        <Badge durum={k.is_active ? 'onayli' : 'taslak'}>{k.is_active ? 'Aktif' : 'Pasif'}</Badge>
      ),
    },
    {
      anahtar: 'iki-asama',
      baslik: 'İki Aşamalı Doğrulama',
      hucre: (k) => (k.iki_asamali_aktif ? 'Açık' : 'Kapalı'),
    },
    {
      anahtar: 'islem',
      baslik: 'İşlem',
      mobilde: 'alt',
      hucre: (k) =>
        k.is_active ? (
          confirmId === k.id ? (
            <span className="flex flex-col items-start gap-2 py-1">
              <span className="text-base text-ink-800">Pasifleştirilsin mi? Açık oturumları hemen kapanır.</span>
              <span className="flex flex-wrap gap-2">
                <Button
                  variant="tehlike"
                  boyut="sm"
                  onClick={() => guncelle(k.id, { is_active: false }, 'Kullanıcı pasifleştirildi')}
                  disabled={busyId === k.id}
                >
                  Evet, pasifleştir
                </Button>
                <Button variant="ikincil" boyut="sm" onClick={() => setConfirmId(null)}>
                  Vazgeç
                </Button>
              </span>
            </span>
          ) : (
            <Button variant="ikincil" boyut="sm" onClick={() => setConfirmId(k.id)} disabled={busyId === k.id}>
              Pasifleştir
            </Button>
          )
        ) : (
          <Button
            variant="ikincil"
            boyut="sm"
            onClick={() => guncelle(k.id, { is_active: true }, 'Kullanıcı aktifleştirildi')}
            disabled={busyId === k.id}
          >
            Aktifleştir
          </Button>
        ),
    },
  ];

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
      <PageHeader
        baslik="Kullanıcılar"
        aciklama="Firmanıza erişecek kişileri davet edin, rollerini ve erişimlerini yönetin."
      />

      {error && <Alert tonu="hata">{error}</Alert>}
      {info && <Alert tonu="basari">{info}</Alert>}

      <Card baslik="Kullanıcı davet et" aciklama="Davet kodu yalnızca bir kez gösterilir; kodu kullanıcıya kendi kanalınızdan iletin.">
        <form onSubmit={davetEt} className="grid gap-4 sm:grid-cols-[1fr_200px_auto] sm:items-end">
          <Field etiket="E-posta" zorunlu>
            <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required disabled={sending} />
          </Field>
          <Field etiket="Rol">
            <Select value={rol} onChange={(e) => setRol(e.target.value as Rol)} disabled={sending}>
              {ROL_SECENEKLERI.map((r) => (
                <option key={r} value={r}>
                  {ROL_ETIKETLERI[r]}
                </option>
              ))}
            </Select>
          </Field>
          <Button type="submit" yukleniyor={sending} tamGenislik className="sm:w-auto">
            {sending ? 'Gönderiliyor...' : 'Davet Et'}
          </Button>
        </form>
      </Card>

      {loading && <Skeleton varyant="kart" adet={1} etiket="Kullanıcılar yükleniyor" />}

      {!loading && (
        <Card baslik="Firma kullanıcıları">
          <ResponsiveTable
            etiket="Firma kullanıcıları"
            columns={kolonlar}
            satirlar={kullanicilar}
            satirAnahtari={(k) => k.id}
            bos={<EmptyState baslik="Henüz kullanıcı yok" aciklama="Yukarıdaki formdan bir kullanıcı davet edebilirsiniz." />}
          />
        </Card>
      )}

      <Modal
        acik={davetKodu !== null}
        kapat={() => setDavetKodu(null)}
        baslik="Davet Kodu"
        aciklama={davetKodu ? `${davetKodu.email} için ${ROL_ETIKETLERI[davetKodu.rol]} rolünde davet oluşturuldu.` : undefined}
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
              Bu kod bir daha gösterilmeyecek. Kodu kullanıcıya kendi kanalınızdan iletin. Kodu bilen herkes son kullanma
              tarihine kadar hesap oluşturabilir ve kod yalnızca bir kez kullanılabilir.
            </Alert>
          </div>
        )}
      </Modal>
    </div>
  );
}
