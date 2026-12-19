'use client';

import { useState, type ChangeEvent } from 'react';
import { Minus, Plus, Trash2 } from 'lucide-react';
import { IconButton, Input } from '@/components/ui';
import {
  kurusCevir,
  miktarAdimi,
  miktarAyristir,
  miktarEnAz,
  miktarGirdiGecerli,
  miktarYazi,
  sepetTutarKurus,
  tlMetin,
  type PerakendeUrun,
  type SepetSatiri,
} from '@/lib/perakende';

interface SepetListesiProps {
  sepet: SepetSatiri[];
  onMiktar: (urunId: string, yeniMili: number) => void;
  onSil: (urunId: string) => void;
}

interface MiktarAlaniProps {
  urun: PerakendeUrun;
  miktarMili: number;
  onDegis: (yeniMili: number) => void;
}

function MiktarAlani({ urun, miktarMili, onDegis }: MiktarAlaniProps) {
  const birim = urun.birim;
  const [metin, setMetin] = useState(() => miktarYazi(miktarMili, birim));
  const [sonMili, setSonMili] = useState(miktarMili);

  if (miktarMili !== sonMili) {
    setSonMili(miktarMili);
    if (miktarAyristir(metin, birim) !== miktarMili) {
      setMetin(miktarYazi(miktarMili, birim));
    }
  }

  function degisti(e: ChangeEvent<HTMLInputElement>) {
    const yeni = e.target.value;
    if (!miktarGirdiGecerli(yeni, birim)) return;
    setMetin(yeni);
    const mili = miktarAyristir(yeni, birim);
    if (mili !== null) onDegis(mili);
  }

  function odaktanCikti() {
    setMetin(miktarYazi(miktarMili, birim));
  }

  return (
    <Input
      aria-label={`${urun.ad} miktarı`}
      inputMode="decimal"
      autoComplete="off"
      value={metin}
      onChange={degisti}
      onBlur={odaktanCikti}
      className="tutar w-28 text-center text-xl font-semibold text-ink-900"
    />
  );
}

export function SepetListesi({ sepet, onMiktar, onSil }: SepetListesiProps) {
  return (
    <ul className="divide-y divide-kenar">
      {sepet.map((satir) => {
        const adim = miktarAdimi(satir.urun.birim);
        const enAz = miktarEnAz(satir.urun.birim);
        return (
          <li key={satir.urun.id} className="flex flex-wrap items-center gap-x-4 gap-y-3 py-4 first:pt-0 last:pb-0">
            <div className="min-w-0 flex-1 basis-40">
              <p className="break-words text-base font-semibold text-ink-900">{satir.urun.ad}</p>
              <p className="tutar text-sm text-ink-700">
                {tlMetin(kurusCevir(satir.urun.satis_fiyati))} / {satir.urun.birim}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <IconButton
                ikon={Minus}
                variant="ikincil"
                boyut="lg"
                aria-label={`${satir.urun.ad} miktarını azalt`}
                disabled={satir.miktarMili <= enAz}
                onClick={() => onMiktar(satir.urun.id, Math.max(enAz, satir.miktarMili - adim))}
              />
              <MiktarAlani
                urun={satir.urun}
                miktarMili={satir.miktarMili}
                onDegis={(yeni) => onMiktar(satir.urun.id, yeni)}
              />
              <IconButton
                ikon={Plus}
                variant="ikincil"
                boyut="lg"
                aria-label={`${satir.urun.ad} miktarını artır`}
                onClick={() => onMiktar(satir.urun.id, satir.miktarMili + adim)}
              />
            </div>
            <div className="ms-auto flex items-center gap-2">
              <p className="tutar min-w-28 text-end text-lg font-semibold text-ink-900">{tlMetin(sepetTutarKurus(satir))}</p>
              <IconButton
                ikon={Trash2}
                variant="tehlike"
                aria-label={`${satir.urun.ad} ürününü sil`}
                onClick={() => onSil(satir.urun.id)}
              />
            </div>
          </li>
        );
      })}
    </ul>
  );
}
