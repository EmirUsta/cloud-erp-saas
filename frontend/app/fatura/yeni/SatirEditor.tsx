'use client';

import { Fragment, type KeyboardEvent, type RefObject } from 'react';
import { Trash2 } from 'lucide-react';
import { Checkbox, Field, IconButton, Input, MoneyInput, Select } from '@/components/ui';
import { STOPAJ_TURLERI } from '@/lib/beyan';
import { kurusMetin } from '@/lib/fatura';
import { useMedya } from '../useMedya';
import { satirTutari, type Satir, type Urun } from './satir';

type Tip = 'satis' | 'alis';
type Guncelle = (key: number, patch: Partial<Satir>) => void;

interface SatirEditorProps {
  satirlar: Satir[];
  tip: Tip;
  urunler: Urun[];
  paraBirimi: string;
  alanRef: RefObject<HTMLDivElement | null>;
  guncelle: Guncelle;
  urunSec: (key: number, urunId: string) => void;
  satirSil: (key: number) => void;
  tusBas: (e: KeyboardEvent<HTMLInputElement>, idx: number) => void;
}

function tevkifatGoster(satir: Satir): boolean {
  return satir.tevkifat_ac && satir.kdv_orani > 0;
}

function ekAlanlarVar(satir: Satir, tip: Tip): boolean {
  return tip === 'alis' || satir.kdv_orani === 0 || satir.tevkifat_ac;
}

function EkAlanlar({ satir, tip, guncelle }: { satir: Satir; tip: Tip; guncelle: Guncelle }) {
  if (!ekAlanlarVar(satir, tip)) return null;

  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {tip === 'alis' && (
        <Field etiket="Stopaj türü" className="sm:col-span-2">
          <Select value={satir.stopaj_turu} onChange={(e) => guncelle(satir.key, { stopaj_turu: e.target.value })}>
            <option value="">Stopaj yok</option>
            {STOPAJ_TURLERI.map((t) => (
              <option key={t.kod} value={t.kod}>
                {t.etiket} - {t.dayanak} %{t.oran}
              </option>
            ))}
          </Select>
        </Field>
      )}
      {satir.kdv_orani === 0 && (
        <>
          <Field etiket="İstisna kodu">
            <Input
              maxLength={3}
              value={satir.istisna_kodu}
              placeholder="Kod"
              onChange={(e) => guncelle(satir.key, { istisna_kodu: e.target.value })}
            />
          </Field>
          <Field etiket="İstisna sebebi" className="sm:col-span-2 xl:col-span-3">
            <Input
              maxLength={255}
              value={satir.istisna_sebebi}
              placeholder="Sebep"
              onChange={(e) => guncelle(satir.key, { istisna_sebebi: e.target.value })}
            />
          </Field>
        </>
      )}
      {tevkifatGoster(satir) && (
        <>
          <Field etiket="Tevkifat Pay">
            <Input
              type="number"
              min="0"
              value={satir.tevkifat_pay}
              onChange={(e) => guncelle(satir.key, { tevkifat_pay: e.target.value })}
            />
          </Field>
          <Field etiket="Tevkifat Payda">
            <Input
              type="number"
              min="1"
              value={satir.tevkifat_payda}
              onChange={(e) => guncelle(satir.key, { tevkifat_payda: e.target.value })}
            />
          </Field>
          <Field etiket="GİB tevkifat kodu" ipucu="Geçerli kodlar: 601-627, 650, 801-825" className="sm:col-span-2">
            <Input
              maxLength={3}
              value={satir.tevkifat_kodu}
              onChange={(e) => guncelle(satir.key, { tevkifat_kodu: e.target.value })}
            />
          </Field>
        </>
      )}
    </div>
  );
}

function SatirTablosu({
  satirlar,
  tip,
  urunler,
  paraBirimi,
  guncelle,
  urunSec,
  satirSil,
  tusBas,
}: Omit<SatirEditorProps, 'alanRef'>) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[56rem] border-collapse text-base text-ink-900">
        <caption className="sr-only">Fatura satırları</caption>
        <thead className="bg-ink-50 text-ink-700">
          <tr>
            <th scope="col" className="px-3 py-3 text-start text-sm font-semibold">Ürün</th>
            <th scope="col" className="px-3 py-3 text-start text-sm font-semibold">Miktar</th>
            <th scope="col" className="px-3 py-3 text-start text-sm font-semibold">Birim fiyat</th>
            <th scope="col" className="px-3 py-3 text-start text-sm font-semibold">İskonto %</th>
            <th scope="col" className="px-3 py-3 text-start text-sm font-semibold">KDV</th>
            <th scope="col" className="px-3 py-3 text-end text-sm font-semibold">Satır toplamı ({paraBirimi})</th>
            <th scope="col" className="px-3 py-3 text-center text-sm font-semibold">Tevkifat</th>
            <th scope="col" className="px-3 py-3">
              <span className="sr-only">İşlem</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {satirlar.map((s, idx) => (
            <Fragment key={s.key}>
              <tr data-satir className="border-t border-kenar align-top">
                <td className="min-w-56 px-3 py-3">
                  <Select aria-label="Ürün" value={s.urun_id} onChange={(e) => urunSec(s.key, e.target.value)}>
                    <option value="">Ürün seçiniz</option>
                    {urunler.map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.kod} - {u.ad}
                      </option>
                    ))}
                  </Select>
                </td>
                <td className="w-28 px-3 py-3">
                  <Input
                    aria-label="Miktar"
                    type="number"
                    step="0.0001"
                    min="0"
                    value={s.miktar}
                    onChange={(e) => guncelle(s.key, { miktar: e.target.value })}
                    onKeyDown={(e) => tusBas(e, idx)}
                  />
                </td>
                <td className="w-40 px-3 py-3">
                  <MoneyInput
                    aria-label="Birim fiyat"
                    ondalik={4}
                    value={s.birim_fiyat}
                    onChange={(deger) => guncelle(s.key, { birim_fiyat: deger })}
                    onKeyDown={(e) => tusBas(e, idx)}
                  />
                </td>
                <td className="w-28 px-3 py-3">
                  <Input
                    aria-label="İskonto yüzdesi"
                    type="number"
                    step="0.01"
                    min="0"
                    max="100"
                    value={s.iskonto_yuzde}
                    onChange={(e) => guncelle(s.key, { iskonto_yuzde: e.target.value })}
                    onKeyDown={(e) => tusBas(e, idx)}
                  />
                </td>
                <td className="w-32 px-3 py-3">
                  <Select
                    aria-label="KDV oranı"
                    value={s.kdv_orani}
                    onChange={(e) => guncelle(s.key, { kdv_orani: parseInt(e.target.value, 10) })}
                  >
                    <option value={0}>%0</option>
                    <option value={1}>%1</option>
                    <option value={10}>%10</option>
                    <option value={20}>%20</option>
                  </Select>
                </td>
                <td className="px-3 py-3 text-end">
                  <span className="tutar whitespace-nowrap text-base font-semibold">
                    {kurusMetin(satirTutari(s))}
                  </span>
                </td>
                <td className="px-3 py-3 text-center">
                  <label className="inline-flex size-11 cursor-pointer items-center justify-center">
                    <input
                      type="checkbox"
                      aria-label="Tevkifat aç"
                      checked={s.tevkifat_ac}
                      onChange={(e) => guncelle(s.key, { tevkifat_ac: e.target.checked })}
                      className="size-5 accent-brand-600"
                    />
                  </label>
                </td>
                <td className="px-3 py-3 text-end">
                  <IconButton
                    ikon={Trash2}
                    variant="tehlike"
                    aria-label="Satırı sil"
                    disabled={satirlar.length === 1}
                    onClick={() => satirSil(s.key)}
                  />
                </td>
              </tr>
              {ekAlanlarVar(s, tip) && (
                <tr className="bg-brand-50">
                  <td colSpan={8} className="px-3 py-4">
                    <EkAlanlar satir={s} tip={tip} guncelle={guncelle} />
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SatirKartlari({
  satirlar,
  tip,
  urunler,
  paraBirimi,
  guncelle,
  urunSec,
  satirSil,
  tusBas,
}: Omit<SatirEditorProps, 'alanRef'>) {
  return (
    <div className="flex flex-col gap-4">
      {satirlar.map((s, idx) => (
        <article
          key={s.key}
          data-satir
          className="flex flex-col gap-4 rounded-lg border border-kenar bg-yuzey p-4 shadow-sm"
        >
          <div className="flex items-center justify-between gap-3">
            <h3 className="text-base font-semibold text-ink-900">Satır {idx + 1}</h3>
            <IconButton
              ikon={Trash2}
              variant="tehlike"
              aria-label={`Satır ${idx + 1} sil`}
              disabled={satirlar.length === 1}
              onClick={() => satirSil(s.key)}
            />
          </div>
          <Field etiket="Ürün">
            <Select value={s.urun_id} onChange={(e) => urunSec(s.key, e.target.value)}>
              <option value="">Ürün seçiniz</option>
              {urunler.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.kod} - {u.ad}
                </option>
              ))}
            </Select>
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field etiket="Miktar">
              <Input
                type="number"
                step="0.0001"
                min="0"
                value={s.miktar}
                onChange={(e) => guncelle(s.key, { miktar: e.target.value })}
                onKeyDown={(e) => tusBas(e, idx)}
              />
            </Field>
            <Field etiket="Birim fiyat">
              <MoneyInput
                ondalik={4}
                value={s.birim_fiyat}
                onChange={(deger) => guncelle(s.key, { birim_fiyat: deger })}
                onKeyDown={(e) => tusBas(e, idx)}
              />
            </Field>
            <Field etiket="İskonto yüzdesi">
              <Input
                type="number"
                step="0.01"
                min="0"
                max="100"
                value={s.iskonto_yuzde}
                onChange={(e) => guncelle(s.key, { iskonto_yuzde: e.target.value })}
                onKeyDown={(e) => tusBas(e, idx)}
              />
            </Field>
            <Field etiket="KDV oranı">
              <Select
                value={s.kdv_orani}
                onChange={(e) => guncelle(s.key, { kdv_orani: parseInt(e.target.value, 10) })}
              >
                <option value={0}>%0</option>
                <option value={1}>%1</option>
                <option value={10}>%10</option>
                <option value={20}>%20</option>
              </Select>
            </Field>
          </div>
          <Checkbox
            etiket="Tevkifat aç"
            checked={s.tevkifat_ac}
            onChange={(e) => guncelle(s.key, { tevkifat_ac: e.target.checked })}
          />
          <EkAlanlar satir={s} tip={tip} guncelle={guncelle} />
          <div className="flex items-baseline justify-between gap-4 border-t border-kenar pt-3">
            <span className="text-base text-ink-700">Satır toplamı</span>
            <span className="tutar text-lg font-semibold text-ink-900">
              {kurusMetin(satirTutari(s))} {paraBirimi}
            </span>
          </div>
        </article>
      ))}
    </div>
  );
}

export function SatirEditor({ alanRef, ...ortak }: SatirEditorProps) {
  const masaustu = useMedya('(min-width: 768px)');

  return (
    <div ref={alanRef}>
      {masaustu ? <SatirTablosu {...ortak} /> : <SatirKartlari {...ortak} />}
    </div>
  );
}
