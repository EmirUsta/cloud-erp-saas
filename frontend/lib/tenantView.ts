import { useSyncExternalStore } from 'react';
import { isTenantView } from '@/lib/api';

const sessizAbonelik = () => () => {};

export function useTenantView(): boolean {
  return useSyncExternalStore(sessizAbonelik, isTenantView, () => false);
}
