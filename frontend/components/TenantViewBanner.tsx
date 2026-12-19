'use client';

import { useSyncExternalStore } from 'react';
import { useRouter } from 'next/navigation';
import { exitTenantView, isTenantView } from '@/lib/api';

const sessizAbonelik = () => () => {};

function firmaAdi(): string | null {
  try {
    if (!isTenantView()) return null;
    return sessionStorage.getItem('tenant_view_firma') || 'Firma';
  } catch {
    return null;
  }
}

export default function TenantViewBanner() {
  const router = useRouter();
  const firma = useSyncExternalStore(sessizAbonelik, firmaAdi, () => null);

  if (!firma) return null;

  function panele() {
    exitTenantView();
    router.push('/musavir');
  }

  return (
    <div
      role="status"
      className="sticky top-0 z-50 flex items-center justify-between gap-4 bg-yellow-300 px-4 py-2 text-sm font-medium text-yellow-900 border-b border-yellow-500"
    >
      <span>{firma} firmasını salt okunur görüntülüyorsunuz</span>
      <button
        onClick={panele}
        className="px-3 py-1 bg-yellow-900 text-white rounded hover:bg-yellow-800"
      >
        Panele dön
      </button>
    </div>
  );
}
