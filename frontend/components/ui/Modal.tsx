'use client';

import { useEffect, useId, useRef, type ReactNode } from 'react';
import { X } from 'lucide-react';
import { IconButton } from './IconButton';
import { sinif } from './yardimci';

export interface ModalProps {
  acik: boolean;
  kapat: () => void;
  baslik: string;
  aciklama?: ReactNode;
  rol?: 'dialog' | 'alertdialog';
  altEylemler?: ReactNode;
  children?: ReactNode;
}

export function Modal({ acik, kapat, baslik, aciklama, rol = 'dialog', altEylemler, children }: ModalProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const baslikId = useId();
  const aciklamaId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (acik && !dialog.open) dialog.showModal();
    if (!acik && dialog.open) dialog.close();
  }, [acik]);

  return (
    <dialog
      ref={ref}
      role={rol}
      aria-labelledby={baslikId}
      aria-describedby={aciklama ? aciklamaId : undefined}
      onClose={kapat}
      onClick={(e) => {
        if (e.target === e.currentTarget) kapat();
      }}
      className="m-0 mt-auto mb-0 w-full max-w-none rounded-t-xl bg-yuzey p-0 text-ink-900 shadow-lg backdrop:bg-ink-900/50 sm:m-auto sm:max-w-lg sm:rounded-xl"
    >
      <div className="flex max-h-[90dvh] flex-col">
        <div className="flex items-start justify-between gap-4 border-b border-kenar px-5 py-4 sm:px-6">
          <div className="min-w-0">
            <h2 id={baslikId} className="text-xl font-semibold text-ink-900">
              {baslik}
            </h2>
            {aciklama && (
              <p id={aciklamaId} className="mt-1 text-base text-ink-700">
                {aciklama}
              </p>
            )}
          </div>
          <IconButton ikon={X} aria-label="Kapat" onClick={kapat} />
        </div>
        {children && <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5 sm:px-6">{children}</div>}
        {altEylemler && (
          <div
            className={sinif(
              'flex flex-col-reverse gap-2 border-t border-kenar px-5 py-4 sm:flex-row sm:justify-end sm:px-6',
              '[&>*]:w-full sm:[&>*]:w-auto',
            )}
          >
            {altEylemler}
          </div>
        )}
      </div>
    </dialog>
  );
}
