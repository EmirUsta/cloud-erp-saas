'use client';

import { useState, type FormEvent } from 'react';
import { Alert, Button, Field, Input, Select } from '@/components/ui';
import { apiCall, getErrorMessage } from '@/lib/api';
import { depoEtiket, type Depo, type Urun } from '@/lib/stok';

interface HareketFormuProps {
  stokluUrunler: Urun[];
  depolar: Depo[];
  salt: boolean;
  onKaydedildi: () => void;
  onBilgi: (mesaj: string) => void;
}

export function HareketFormu({ stokluUrunler, depolar, salt, onKaydedildi, onBilgi }: HareketFormuProps) {
  const [urunId, setUrunId] = useState('');
  const [depoId, setDepoId] = useState('');
  const [miktar, setMiktar] = useState('');
  const [aciklama, setAciklama] = useState('');
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [hata, setHata] = useState('');

  const aktifDepolar = depolar.filter((d) => d.aktif);
  const seciliDepo = aktifDepolar.some((d) => d.id === depoId) ? depoId : '';
  const seciliUrun = stokluUrunler.some((u) => u.id === urunId) ? urunId : '';

  async function kaydet(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    if (!seciliUrun || !miktar) {
      setHata('Ürün ve miktar gereklidir');
      return;
    }
    if (Number(miktar) === 0) {
      setHata('Miktar sıfır olamaz');
      return;
    }

    try {
      setKaydediliyor(true);
      setHata('');

      const yanit = await apiCall('/api/stok/duzeltme', {
        method: 'POST',
        body: JSON.stringify({
          urun_id: seciliUrun,
          depo_id: seciliDepo || null,
          miktar,
          aciklama: aciklama || null,
        }),
      });

      if (!yanit.ok) {
        throw new Error(await getErrorMessage(yanit, `Stok hareketi eklenemedi: ${yanit.status}`));
      }

      setUrunId('');
      setMiktar('');
      setAciklama('');
      onBilgi('Stok hareketi kaydedildi');
      onKaydedildi();
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Stok hareketi eklenemedi');
    } finally {
      setKaydediliyor(false);
    }
  }

  return (
    <fieldset disabled={salt || kaydediliyor} className="min-w-0">
      <form onSubmit={kaydet} className="flex flex-col gap-5">
        {hata && <Alert tonu="hata">{hata}</Alert>}
        <div className="grid gap-5 sm:grid-cols-2">
          <Field etiket="Ürün" zorunlu>
            <Select id="movement-urun" value={seciliUrun} onChange={(e) => setUrunId(e.target.value)} required>
              <option value="">Ürün seçiniz...</option>
              {stokluUrunler.map((urun) => (
                <option key={urun.id} value={urun.id}>
                  {urun.kod} - {urun.ad}
                </option>
              ))}
            </Select>
          </Field>

          <Field etiket="Depo" ipucu="Seçilmezse varsayılan depo kullanılır.">
            <Select id="movement-depo" value={seciliDepo} onChange={(e) => setDepoId(e.target.value)}>
              <option value="">Varsayılan depo</option>
              {aktifDepolar.map((depo) => (
                <option key={depo.id} value={depo.id}>
                  {depoEtiket(depo)}
                </option>
              ))}
            </Select>
          </Field>

          <Field etiket="Miktar" zorunlu ipucu="Pozitif: giriş. Negatif: çıkış veya düzeltme.">
            <Input
              id="movement-miktar"
              type="number"
              step="0.0001"
              inputMode="decimal"
              value={miktar}
              onChange={(e) => setMiktar(e.target.value)}
              required
              placeholder="0"
            />
          </Field>

          <Field etiket="Açıklama">
            <Input
              id="movement-aciklama"
              type="text"
              value={aciklama}
              onChange={(e) => setAciklama(e.target.value)}
              autoComplete="off"
              placeholder="Opsiyonel açıklama"
            />
          </Field>
        </div>

        <div className="flex justify-end">
          <Button type="submit" variant="ikincil" yukleniyor={kaydediliyor} disabled={salt}>
            Hareket Ekle
          </Button>
        </div>
      </form>
    </fieldset>
  );
}
