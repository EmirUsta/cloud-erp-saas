'use client';

import { useState, type FormEvent } from 'react';
import {
  Alert,
  Button,
  Card,
  Checkbox,
  EmptyState,
  Field,
  Input,
  OnayPaneli,
  ResponsiveTable,
  Skeleton,
  Textarea,
  type TabloKolonu,
} from '@/components/ui';
import { apiCall, getErrorMessage } from '@/lib/api';
import { depoEtiket, type Depo, type DepoSilYanit } from '@/lib/stok';
import { AltEylemCubugu } from './AltEylemCubugu';

interface FormDurumu {
  kod: string;
  ad: string;
  adres: string;
  varsayilan: boolean;
}

const BOS_FORM: FormDurumu = { kod: '', ad: '', adres: '', varsayilan: false };

const KORUMA_METNI = 'Varsayılan depo pasifleştirilemez veya silinemez. Önce başka bir depoyu varsayılan yapın.';

interface DepolarSekmesiProps {
  depolar: Depo[] | null;
  salt: boolean;
  onDegisti: () => void;
  onBilgi: (mesaj: string) => void;
}

export function DepolarSekmesi({ depolar, salt, onDegisti, onBilgi }: DepolarSekmesiProps) {
  const [form, setForm] = useState<FormDurumu>(BOS_FORM);
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [formHatasi, setFormHatasi] = useState('');
  const [islemDepoId, setIslemDepoId] = useState<string | null>(null);
  const [listeHatasi, setListeHatasi] = useState('');
  const [silinecek, setSilinecek] = useState<Depo | null>(null);

  async function ekle(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    if (!form.kod.trim() || !form.ad.trim()) {
      setFormHatasi('Depo kodu ve adı gereklidir');
      return;
    }

    try {
      setKaydediliyor(true);
      setFormHatasi('');

      const yanit = await apiCall('/api/stok/depolar', {
        method: 'POST',
        body: JSON.stringify({
          kod: form.kod.trim(),
          ad: form.ad.trim(),
          adres: form.adres.trim() || null,
          varsayilan: form.varsayilan,
        }),
      });

      if (!yanit.ok) {
        throw new Error(await getErrorMessage(yanit, `Depo eklenemedi: ${yanit.status}`));
      }

      setForm(BOS_FORM);
      onBilgi('Depo eklendi');
      onDegisti();
    } catch (err) {
      setFormHatasi(err instanceof Error ? err.message : 'Depo eklenemedi');
    } finally {
      setKaydediliyor(false);
    }
  }

  async function depoGuncelle(depo: Depo, patch: { varsayilan?: boolean; aktif?: boolean }, basari: string) {
    try {
      setIslemDepoId(depo.id);
      setListeHatasi('');

      const yanit = await apiCall(`/api/stok/depolar/${depo.id}`, {
        method: 'PATCH',
        body: JSON.stringify(patch),
      });

      if (!yanit.ok) {
        throw new Error(await getErrorMessage(yanit, `Depo güncellenemedi: ${yanit.status}`));
      }

      onBilgi(basari);
      onDegisti();
    } catch (err) {
      setListeHatasi(err instanceof Error ? err.message : 'Depo güncellenemedi');
    } finally {
      setIslemDepoId(null);
    }
  }

  async function depoSil(depo: Depo) {
    setSilinecek(null);

    try {
      setIslemDepoId(depo.id);
      setListeHatasi('');

      const yanit = await apiCall(`/api/stok/depolar/${depo.id}`, { method: 'DELETE' });

      if (!yanit.ok) {
        throw new Error(await getErrorMessage(yanit, `Depo silinemedi: ${yanit.status}`));
      }

      const sonuc = (await yanit.json()) as DepoSilYanit;
      onBilgi(
        sonuc.islem === 'silindi'
          ? `${depoEtiket(depo)} deposu silindi`
          : `${depoEtiket(depo)} deposunda hareket veya fatura kaydı olduğu için silinmedi, pasifleştirildi`,
      );
      onDegisti();
    } catch (err) {
      setListeHatasi(err instanceof Error ? err.message : 'Depo silinemedi');
    } finally {
      setIslemDepoId(null);
    }
  }

  function islemler(depo: Depo) {
    const mesgul = islemDepoId === depo.id;
    return (
      <div className="flex flex-col items-end gap-2">
        <div className="flex flex-wrap justify-end gap-2">
          {!depo.varsayilan && depo.aktif && (
            <Button
              variant="ikincil"
              boyut="sm"
              disabled={salt || mesgul}
              onClick={() => depoGuncelle(depo, { varsayilan: true }, `${depoEtiket(depo)} varsayılan depo yapıldı`)}
            >
              Varsayılan yap
            </Button>
          )}
          {depo.aktif ? (
            <Button
              variant="ikincil"
              boyut="sm"
              disabled={salt || mesgul || depo.varsayilan}
              onClick={() => depoGuncelle(depo, { aktif: false }, `${depoEtiket(depo)} pasifleştirildi`)}
            >
              Pasifleştir
            </Button>
          ) : (
            <Button
              variant="ikincil"
              boyut="sm"
              disabled={salt || mesgul}
              onClick={() => depoGuncelle(depo, { aktif: true }, `${depoEtiket(depo)} aktifleştirildi`)}
            >
              Aktifleştir
            </Button>
          )}
          <Button
            variant="ikincil"
            boyut="sm"
            disabled={salt || mesgul || depo.varsayilan}
            onClick={() => setSilinecek(depo)}
          >
            Sil
          </Button>
        </div>
        {depo.varsayilan && <p className="text-sm text-ink-600">{KORUMA_METNI}</p>}
      </div>
    );
  }

  const kolonlar: TabloKolonu<Depo>[] = [
    { anahtar: 'kod', baslik: 'Kod', mobilde: 'baslik', hucre: (d) => d.kod },
    {
      anahtar: 'ad',
      baslik: 'Adı',
      mobilde: 'alt',
      hucre: (d) => (
        <>
          <span>{d.ad}</span>
          {d.adres && <span className="block text-sm text-ink-600">{d.adres}</span>}
        </>
      ),
    },
    {
      anahtar: 'durum',
      baslik: 'Durum',
      hucre: (d) => `${d.varsayilan ? 'Varsayılan, ' : ''}${d.aktif ? 'Aktif' : 'Pasif'}`,
    },
    { anahtar: 'islemler', baslik: 'İşlemler', hizala: 'sag', hucre: islemler },
  ];

  return (
    <div id="panel-depolar" className="grid gap-6 pb-28 lg:grid-cols-3 lg:pb-0">
      <Card baslik="Yeni depo" className="lg:col-span-1">
        <form onSubmit={ekle} className="flex flex-col gap-5">
          <fieldset disabled={salt || kaydediliyor} className="flex min-w-0 flex-col gap-5">
            {formHatasi && <Alert tonu="hata">{formHatasi}</Alert>}
            <Field etiket="Depo kodu" zorunlu>
              <Input
                id="depo-kod"
                value={form.kod}
                onChange={(e) => setForm({ ...form, kod: e.target.value })}
                required
                maxLength={32}
                autoComplete="off"
                placeholder="D01"
              />
            </Field>
            <Field etiket="Depo adı" zorunlu>
              <Input
                id="depo-ad"
                value={form.ad}
                onChange={(e) => setForm({ ...form, ad: e.target.value })}
                required
                maxLength={255}
                autoComplete="off"
                placeholder="Merkez depo"
              />
            </Field>
            <Field etiket="Adres" ipucu="İsteğe bağlı.">
              <Textarea
                id="depo-adres"
                value={form.adres}
                onChange={(e) => setForm({ ...form, adres: e.target.value })}
                maxLength={1000}
                rows={3}
              />
            </Field>
            <Checkbox
              etiket="Varsayılan depo yap"
              checked={form.varsayilan}
              onChange={(e) => setForm({ ...form, varsayilan: e.target.checked })}
            />
          </fieldset>
          <AltEylemCubugu>
            <Button type="submit" disabled={salt} yukleniyor={kaydediliyor} className="w-full lg:w-auto">
              Depo Ekle
            </Button>
          </AltEylemCubugu>
        </form>
      </Card>

      <Card baslik="Depo listesi" aciklama={depolar ? `${depolar.length} depo` : undefined} className="lg:col-span-2">
        <div className="flex flex-col gap-5">
          {listeHatasi && <Alert tonu="hata">{listeHatasi}</Alert>}
          {depolar === null ? (
            <Skeleton varyant="satir" adet={3} etiket="Depolar yükleniyor" />
          ) : depolar.length === 0 ? (
            <EmptyState
              baslik="Henüz depo tanımlanmamış"
              aciklama="Depo formunu kullanarak ilk deponuzu ekleyin."
            />
          ) : (
            <ResponsiveTable
              etiket="Depo listesi"
              columns={kolonlar}
              satirlar={depolar}
              satirAnahtari={(d) => d.id}
            />
          )}
        </div>
      </Card>

      {silinecek && (
        <OnayPaneli
          baslik={`${depoEtiket(silinecek)} deposu silinsin mi?`}
          mesaj="Hareketi veya fatura satırı olan depo silinmez, pasifleştirilir."
          onayMetni="Evet, sil"
          tehlikeli
          onOnay={() => depoSil(silinecek)}
          onVazgec={() => setSilinecek(null)}
        />
      )}
    </div>
  );
}
