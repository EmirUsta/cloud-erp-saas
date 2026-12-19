'use client';

import { useEffect, useRef, useState, type FormEvent } from 'react';
import Link from 'next/link';
import { X } from 'lucide-react';
import { Alert, Button, Field, IconButton, Input, Select, Textarea } from '@/components/ui';
import {
  KONU_MAX,
  KONU_MIN,
  METIN_MAX,
  sssAra,
  talepAc,
  TALEP_KATEGORI_ETIKET,
  type TalepKategori,
} from '@/lib/destek';
import { SSS } from '@/app/yardim/sss';

const EN_FAZLA_SONUC = 5;

interface YardimPaneliProps {
  id: string;
  yol: string;
  onKapat: () => void;
}

export function YardimPaneli({ id, yol, onKapat }: YardimPaneliProps) {
  const panelRef = useRef<HTMLElement>(null);
  const [mod, setMod] = useState<'ara' | 'talep'>('ara');
  const [sorgu, setSorgu] = useState('');
  const [konu, setKonu] = useState('');
  const [kategori, setKategori] = useState<TalepKategori>('diger');
  const [metin, setMetin] = useState('');
  const [gonderiliyor, setGonderiliyor] = useState(false);
  const [hata, setHata] = useState<string | null>(null);
  const [tamam, setTamam] = useState(false);

  useEffect(() => {
    panelRef.current?.focus();
  }, []);

  useEffect(() => {
    function tusBasildi(e: KeyboardEvent) {
      if (e.key !== 'Escape') return;
      onKapat();
    }
    document.addEventListener('keydown', tusBasildi);
    return () => document.removeEventListener('keydown', tusBasildi);
  }, [onKapat]);

  const sonuclar = sssAra(sorgu, SSS).slice(0, EN_FAZLA_SONUC);

  async function gonder(e: FormEvent<HTMLFormElement>) {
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
    setGonderiliyor(true);
    try {
      await talepAc({
        konu: temizKonu,
        kategori,
        oncelik: 'normal',
        metin: temizMetin,
        sayfa_yolu: yol.slice(0, 512),
      });
      setKonu('');
      setMetin('');
      setTamam(true);
    } catch (err) {
      setHata((err as Error).message);
    } finally {
      setGonderiliyor(false);
    }
  }

  return (
    <section
      ref={panelRef}
      id={id}
      tabIndex={-1}
      aria-label="Yardım paneli"
      className="fixed inset-x-3 bottom-[calc(5rem+env(safe-area-inset-bottom))] z-50 flex max-h-[60dvh] flex-col overflow-y-auto rounded-xl border border-ink-200 bg-yuzey p-4 text-base text-ink-900 shadow-xl outline-none lg:bottom-4 lg:left-[276px] lg:right-auto lg:max-h-[80dvh] lg:w-[380px]"
    >
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-ink-900">Yardım</h2>
        <IconButton ikon={X} variant="hayalet" aria-label="Yardım panelini kapat" onClick={onKapat} />
      </div>

      <div className="mb-4 flex gap-2" role="group" aria-label="Yardım bölümü">
        <Button
          variant={mod === 'ara' ? 'birincil' : 'ikincil'}
          boyut="sm"
          aria-pressed={mod === 'ara'}
          onClick={() => setMod('ara')}
          className="flex-1"
        >
          Soru ara
        </Button>
        <Button
          variant={mod === 'talep' ? 'birincil' : 'ikincil'}
          boyut="sm"
          aria-pressed={mod === 'talep'}
          onClick={() => {
            setMod('talep');
            setHata(null);
          }}
          className="flex-1"
        >
          Talep oluştur
        </Button>
      </div>

      {mod === 'ara' && (
        <div className="flex flex-col gap-3">
          <Field etiket="Aranacak kelime" ipucu="Sorunuzdaki bir kelimeyi yazın">
            <Input
              type="search"
              value={sorgu}
              onChange={(e) => setSorgu(e.target.value)}
              placeholder="Örn. tevkifat"
            />
          </Field>
          {sorgu.trim() === '' ? (
            <p className="text-ink-700">Sık sorulan sorular için yukarıya bir kelime yazın.</p>
          ) : sonuclar.length === 0 ? (
            <p className="text-ink-700">Eşleşen bir soru yok. Talep oluşturabilirsiniz.</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {sonuclar.map((m) => (
                <li key={m.id}>
                  <details className="rounded-lg border border-ink-200 p-3">
                    <summary className="flex min-h-11 cursor-pointer items-center font-medium text-ink-900">
                      {m.soru}
                    </summary>
                    <div className="mt-2 flex flex-col gap-2 text-ink-800">
                      <p>{m.cevap[0]}</p>
                      <Link href="/yardim" className="inline-flex min-h-11 items-center text-brand-700 underline">
                        Tüm sorular
                      </Link>
                    </div>
                  </details>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {mod === 'talep' && !tamam && (
        <form onSubmit={gonder} className="flex flex-col gap-4" noValidate>
          <p className="text-sm text-ink-700">
            Bu talep <code className="rounded bg-ink-100 px-1">{yol}</code> sayfasından açılıyor.
          </p>
          <Field etiket="Konu" zorunlu>
            <Input value={konu} maxLength={KONU_MAX} onChange={(e) => setKonu(e.target.value)} required />
          </Field>
          <Field etiket="Kategori">
            <Select value={kategori} onChange={(e) => setKategori(e.target.value as TalepKategori)}>
              {(Object.keys(TALEP_KATEGORI_ETIKET) as TalepKategori[]).map((k) => (
                <option key={k} value={k}>
                  {TALEP_KATEGORI_ETIKET[k]}
                </option>
              ))}
            </Select>
          </Field>
          <Field etiket="Sorunuz" zorunlu>
            <Textarea
              value={metin}
              maxLength={METIN_MAX}
              onChange={(e) => setMetin(e.target.value)}
              className="min-h-28"
              required
            />
          </Field>
          {hata && <Alert tonu="hata">{hata}</Alert>}
          <Button type="submit" tamGenislik yukleniyor={gonderiliyor}>
            {gonderiliyor ? 'Gönderiliyor...' : 'Talebi gönder'}
          </Button>
        </form>
      )}

      {mod === 'talep' && tamam && (
        <Alert
          tonu="basari"
          eylem={
            <Link href="/yardim/talepler" className="inline-flex min-h-11 items-center text-brand-700 underline">
              Destek taleplerim
            </Link>
          }
        >
          Talebiniz alındı.
        </Alert>
      )}
    </section>
  );
}
