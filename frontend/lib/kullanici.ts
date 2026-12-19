import { apiCall } from '@/lib/api';

export type Rol = 'yonetici' | 'muhasebe' | 'satis' | 'salt_okunur';

export const ROL_SECENEKLERI: Rol[] = ['yonetici', 'muhasebe', 'satis', 'salt_okunur'];

export const ROL_ETIKETLERI: Record<Rol, string> = {
  yonetici: 'Yönetici',
  muhasebe: 'Muhasebe',
  satis: 'Satış',
  salt_okunur: 'Salt okunur',
};

export interface Kullanici {
  id: string;
  email: string;
  full_name: string | null;
  rol: Rol | null;
  is_active: boolean;
  email_verified: boolean;
  iki_asamali_aktif: boolean;
  created_at: string;
}

export interface BenBilgisi {
  id: string;
  tenant_id: string;
  email: string;
  full_name: string | null;
  roles: string[];
  email_verified: boolean;
}

export async function benBilgisi(): Promise<BenBilgisi | null> {
  const res = await apiCall('/api/auth/me');
  if (!res.ok) return null;
  return (await res.json()) as BenBilgisi;
}
