'use client';

import { useRef, useState } from 'react';
import { Button } from './Button';
import { Modal } from './Modal';

export interface OnayPaneliProps {
  baslik: string;
  mesaj: string;
  onayMetni?: string;
  tehlikeli?: boolean;
  isleniyor?: boolean;
  onOnay: () => void | Promise<unknown>;
  onVazgec: () => void;
}

export function OnayPaneli({
  baslik,
  mesaj,
  onayMetni = 'Onayla',
  tehlikeli = false,
  isleniyor = false,
  onOnay,
  onVazgec,
}: OnayPaneliProps) {
  const [islemde, setIslemde] = useState(false);
  const kilitRef = useRef(false);
  const mesgul = isleniyor || islemde;

  function onayla() {
    if (mesgul || kilitRef.current) return;
    kilitRef.current = true;
    const sonuc = onOnay();
    if (sonuc instanceof Promise) {
      setIslemde(true);
      sonuc
        .catch(() => undefined)
        .finally(() => {
          kilitRef.current = false;
          setIslemde(false);
        });
    } else {
      kilitRef.current = false;
    }
  }

  return (
    <Modal
      acik
      kapat={onVazgec}
      baslik={baslik}
      aciklama={mesaj}
      rol="alertdialog"
      altEylemler={
        <>
          <Button variant="ikincil" onClick={onVazgec} disabled={mesgul}>
            Vazgeç
          </Button>
          <Button
            variant={tehlikeli ? 'tehlike' : 'birincil'}
            onClick={onayla}
            yukleniyor={mesgul}
            disabled={mesgul}
          >
            {onayMetni}
          </Button>
        </>
      }
    />
  );
}
