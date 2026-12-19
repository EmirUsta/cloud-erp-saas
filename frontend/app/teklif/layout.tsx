import type { ReactNode } from 'react';
import { ToastSaglayici } from '@/components/ui';

export default function TeklifLayout({ children }: { children: ReactNode }) {
  return <ToastSaglayici>{children}</ToastSaglayici>;
}
