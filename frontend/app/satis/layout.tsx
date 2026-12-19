import type { ReactNode } from 'react';
import { ToastSaglayici } from '@/components/ui';
import { SATIS_YASAL_NOT } from '@/lib/perakende';

export default function SatisLayout({ children }: { children: ReactNode }) {
  return (
    <ToastSaglayici>
      <div className="flex min-h-full flex-col gap-6 p-4 sm:p-6">
        {children}
        <p className="mt-auto border-t border-kenar pt-4 text-sm text-ink-600">{SATIS_YASAL_NOT}</p>
      </div>
    </ToastSaglayici>
  );
}
