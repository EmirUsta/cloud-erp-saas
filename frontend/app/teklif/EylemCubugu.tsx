import type { ReactNode } from 'react';

export interface EylemCubuguProps {
  etiket?: string;
  tutar?: string;
  children?: ReactNode;
}

export function EylemCubugu({ etiket = 'Genel toplam', tutar, children }: EylemCubuguProps) {
  return (
    <div className="fixed inset-x-0 bottom-16 z-30 border-t border-kenar bg-yuzey/95 px-4 py-3 shadow-lg backdrop-blur lg:bottom-0 lg:left-[260px] lg:px-6">
      <div className="mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-3">
        {tutar !== undefined && (
          <div className="min-w-0">
            <p className="text-sm font-medium text-ink-700">{etiket}</p>
            <p className="tutar text-xl font-bold text-ink-900">{tutar} ₺</p>
          </div>
        )}
        {children && <div className="flex flex-1 flex-wrap justify-end gap-2">{children}</div>}
      </div>
    </div>
  );
}
