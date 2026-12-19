import { paraMetin } from '@/lib/bicim';
import {
  bekle,
  EPOSTA_DOGRULANMADI_MESAJI,
  readCookie,
  tekUcusla,
  yenidenDenemeYaniti,
  yenilemeKanali,
  YARIS_BEKLEME_MS,
  type YenilemeSonucu,
} from '@/lib/api';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8002';

export interface Davet {
  id: string;
  email: string;
  durum: string;
  musavir_id: string | null;
  created_at: string;
  kabul_tarihi: string | null;
}

export interface OzetFirma {
  tenant_id: string;
  ad: string;
  slug: string;
  cari_bakiye: string | number | null;
  taslak_fatura_sayisi: number | null;
  ay_onayli_satis_matrah: string | number | null;
  hata: string | null;
}

export interface TenantToken {
  access_token: string;
  expires_in: number;
  tenant_id: string;
}

export interface FirmaMusavir {
  id: string;
  email: string;
  durum: string;
  musavir_id: string | null;
  created_at: string;
  kabul_tarihi: string | null;
}

const MUSAVIR_CSRF_COOKIE = 'erp_m_csrf';

let musavirAccess: string | null = null;
let musavirSurum = 0;

const MUSAVIR_YENILEME_KILIDI = 'erp-musavir-refresh';
const MUSAVIR_YENILEME_KANALI = 'erp-musavir-refresh-kanali';

function musavirTokenAyarla(token: string | null) {
  musavirAccess = token;
  musavirSurum += 1;
}

const musavirYenilemeSinyaliGonder = yenilemeKanali(MUSAVIR_YENILEME_KANALI, () => {
  musavirAccess = null;
});

function musavirCsrfBasligi(): Record<string, string> {
  const csrf = readCookie(MUSAVIR_CSRF_COOKIE);
  return csrf ? { 'X-CSRF-Token': csrf } : {};
}

export function saveMusavirTokens(access: string) {
  musavirTokenAyarla(access);
}

export function clearMusavirTokens() {
  musavirTokenAyarla(null);
}

export function musavirOturumVar(): boolean {
  return !!musavirAccess || !!readCookie(MUSAVIR_CSRF_COOKIE);
}

export function clearTenantView() {
  sessionStorage.removeItem('tenant_view_token');
  sessionStorage.removeItem('tenant_view_firma');
}

export function hataMetni(detail: unknown, fallback: string): string {
  return typeof detail === 'string' ? detail : fallback;
}

let refreshing: Promise<YenilemeSonucu> | null = null;

const MUSAVIR_YARIS_DENEME_SAYISI = 3;

async function musavirYenilemeIstegi(baslangicSurum: number): Promise<YenilemeSonucu> {
  if (musavirSurum !== baslangicSurum) return musavirAccess !== null ? 'basarili' : 'basarisiz';
  for (let deneme = 0; deneme < MUSAVIR_YARIS_DENEME_SAYISI; deneme++) {
    const csrf = readCookie(MUSAVIR_CSRF_COOKIE);
    if (!csrf) return 'basarisiz';
    try {
      const res = await fetch(`${API_URL}/api/musavir/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'X-CSRF-Token': csrf },
      });
      if (res.status === 409) {
        if (deneme < MUSAVIR_YARIS_DENEME_SAYISI - 1) {
          await bekle(YARIS_BEKLEME_MS * 2 ** deneme);
          continue;
        }
        return 'mesgul';
      }
      if (!res.ok) {
        musavirTokenAyarla(null);
        return 'basarisiz';
      }
      const data = (await res.json()) as { access_token?: string };
      if (!data.access_token) return 'basarisiz';
      musavirTokenAyarla(data.access_token);
      musavirYenilemeSinyaliGonder();
      return 'basarili';
    } catch {
      return 'basarisiz';
    }
  }
  return 'mesgul';
}

function refreshMusavir(): Promise<YenilemeSonucu> {
  if (refreshing) return refreshing;
  const baslangicSurum = musavirSurum;
  refreshing = tekUcusla(MUSAVIR_YENILEME_KILIDI, () => musavirYenilemeIstegi(baslangicSurum)).finally(() => {
    refreshing = null;
  });
  return refreshing;
}

export function musavirOturumuHazirla(): Promise<boolean> {
  if (typeof window === 'undefined') return Promise.resolve(false);
  if (musavirAccess) return Promise.resolve(true);
  return refreshMusavir().then((sonuc) => sonuc === 'basarili');
}

export async function musavirCikisYap(): Promise<void> {
  await fetch(`${API_URL}/api/musavir/auth/logout`, {
    method: 'POST',
    credentials: 'include',
    headers: musavirCsrfBasligi(),
  }).catch(() => null);
  clearMusavirTokens();
  window.location.href = '/musavir/login';
}

export async function musavirFetch(endpoint: string, options: RequestInit = {}): Promise<Response> {
  const send = () => {
    const headers: Record<string, string> = { 'Content-Type': 'application/json' };
    if (musavirAccess) headers['Authorization'] = `Bearer ${musavirAccess}`;
    return fetch(`${API_URL}${endpoint}`, { ...options, headers, credentials: 'include' });
  };

  if (!musavirAccess) {
    await refreshMusavir();
  }

  const kullanilan = musavirAccess;
  let res = await send();
  if (res.status === 401) {
    const baskaIstekYeniledi = musavirAccess !== null && musavirAccess !== kullanilan;
    const sonuc = baskaIstekYeniledi ? 'basarili' : await refreshMusavir();
    if (sonuc === 'mesgul') {
      return yenidenDenemeYaniti();
    }
    if (sonuc === 'basarili') {
      res = await send();
    }
    if (res.status === 401) {
      clearMusavirTokens();
      window.location.href = '/musavir/login';
      return new Promise<Response>(() => {});
    }
  }
  return res;
}

export async function musavirJson<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const res = await musavirFetch(endpoint, options);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(hataMetni(body.detail, `Hata: ${res.status}`));
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export async function musavirAuth(
  mode: 'login' | 'register',
  payload: Record<string, string>
): Promise<string | null> {
  const res = await fetch(`${API_URL}/api/musavir/auth/${mode}`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    if (res.status === 429) {
      const retryAfter = res.headers.get('retry-after') || '60';
      throw new Error(`Çok fazla deneme, ${retryAfter} saniye sonra tekrar deneyin`);
    }
    const body = await res.json().catch(() => ({}));
    if (res.status === 403 && body?.kod === 'eposta_dogrulanmadi') {
      throw new Error(EPOSTA_DOGRULANMADI_MESAJI);
    }
    throw new Error(hataMetni(body.detail, `İşlem başarısız: ${res.status}`));
  }
  const data = await res.json();
  if (data.mfa_required && data.mfa_token) {
    return data.mfa_token as string;
  }
  if (!data.access_token) {
    throw new Error('Sunucudan oturum bilgisi alınamadı');
  }
  saveMusavirTokens(data.access_token);
  return null;
}

export async function musavirMfaGiris(mfaToken: string, kod: string): Promise<void> {
  const res = await fetch(`${API_URL}/api/musavir/auth/login/2fa`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mfa_token: mfaToken, kod }),
  });
  if (!res.ok) {
    if (res.status === 429) {
      const retryAfter = res.headers.get('retry-after') || '60';
      throw new Error(`Çok fazla deneme, ${retryAfter} saniye sonra tekrar deneyin`);
    }
    const body = await res.json().catch(() => ({}));
    const detail = typeof body.detail === 'string' ? body.detail : '';
    if (detail === 'Invalid verification code') throw new Error('Doğrulama kodu geçersiz');
    if (detail === 'Invalid MFA token') throw new Error('Oturum süresi doldu, lütfen baştan giriş yapın');
    throw new Error(`Doğrulama başarısız: ${res.status}`);
  }
  const data = await res.json();
  saveMusavirTokens(data.access_token);
}

export interface DavetKabuluResponse {
  tenant_id: string;
  firma_ad: string;
}

export async function davetKabuluKod(kod: string): Promise<DavetKabuluResponse> {
  const res = await musavirFetch('/api/musavir/davetler/kabul', {
    method: 'POST',
    body: JSON.stringify({ kod }),
  });
  if (!res.ok) {
    if (res.status === 429) {
      const retryAfter = res.headers.get('retry-after') || '60';
      throw new Error(`Çok fazla deneme, ${retryAfter} saniye sonra tekrar deneyin`);
    }
    if (res.status === 404) {
      throw new Error('Kod geçersiz, süresi dolmuş veya daha önce kullanılmış');
    }
    const body = await res.json().catch(() => ({}));
    throw new Error(hataMetni(body.detail, `Davet kabul edilemedi: ${res.status}`));
  }
  if (res.status === 204) {
    return { tenant_id: '', firma_ad: '' };
  }
  return res.json();
}

export function para(v: string | number | null): string {
  if (v === null || v === undefined) return '-';
  return paraMetin(typeof v === 'string' && v.trim() === '' ? 0 : v);
}
