const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8002';

export const YETKI_YOK_MESAJI = 'Bu işlem için yetkiniz yok';
export const EPOSTA_DOGRULANMADI_MESAJI =
  'E-posta adresiniz doğrulanmadı. Kayıt sırasında gönderilen doğrulama bağlantısını kullanın.';

const CSRF_COOKIE = 'erp_csrf';

let accessToken: string | null = null;
let tokenSurumu = 0;
let cikisBasladi = false;

const YENILEME_KILIDI = 'erp-refresh';
const YENILEME_KANALI = 'erp-refresh-kanali';
export const YARIS_BEKLEME_MS = 400;
const YARIS_DENEME_SAYISI = 3;
const YENILENDI_SINYALI = 'yenilendi';

export type YenilemeSonucu = 'basarili' | 'basarisiz' | 'mesgul';

function tokenAyarla(token: string | null) {
  accessToken = token;
  tokenSurumu += 1;
}

export function tekUcusla<T>(kilit: string, is: () => Promise<T>): Promise<T> {
  if (typeof navigator !== 'undefined' && navigator.locks) {
    return navigator.locks.request(kilit, () => is()) as unknown as Promise<T>;
  }
  return is();
}

export function bekle(ms: number): Promise<void> {
  return new Promise((coz) => setTimeout(coz, ms));
}

export function yenilemeKanali(ad: string, bildir: () => void): () => void {
  if (typeof window === 'undefined' || typeof BroadcastChannel === 'undefined') {
    return () => {};
  }
  const kanal = new BroadcastChannel(ad);
  kanal.onmessage = (e: MessageEvent<unknown>) => {
    if (e.data === YENILENDI_SINYALI) bildir();
  };
  return () => kanal.postMessage(YENILENDI_SINYALI);
}

const yenilemeSinyaliGonder = yenilemeKanali(YENILEME_KANALI, () => {
  accessToken = null;
});

export function readCookie(ad: string): string | null {
  if (typeof document === 'undefined') return null;
  try {
    const parca = document.cookie.split('; ').find((c) => c.startsWith(`${ad}=`));
    return parca ? decodeURIComponent(parca.slice(ad.length + 1)) : null;
  } catch {
    return null;
  }
}

export function csrfBasligi(): Record<string, string> {
  const csrf = readCookie(CSRF_COOKIE);
  return csrf ? { 'X-CSRF-Token': csrf } : {};
}

export function isTenantView(): boolean {
  if (typeof window === 'undefined') return false;
  try {
    return !!sessionStorage.getItem('tenant_view_token');
  } catch {
    return false;
  }
}

export function getToken(): string | null {
  if (typeof window === 'undefined') return null;
  try {
    return sessionStorage.getItem('tenant_view_token') || accessToken;
  } catch {
    return accessToken;
  }
}

export function hasSession(): boolean {
  return !!getToken() || !!readCookie(CSRF_COOKIE);
}

export function oturumuBaslat(token: string) {
  tokenAyarla(token);
}

export function exitTenantView() {
  sessionStorage.removeItem('tenant_view_token');
  sessionStorage.removeItem('tenant_view_firma');
}

export function clearSession() {
  tokenAyarla(null);
}

interface FetchOptions extends RequestInit {
  includeAuth?: boolean;
}

let refreshPromise: Promise<YenilemeSonucu> | null = null;

async function yenilemeIstegi(baslangicSurumu: number): Promise<YenilemeSonucu> {
  if (tokenSurumu !== baslangicSurumu) return accessToken !== null ? 'basarili' : 'basarisiz';
  for (let deneme = 0; deneme < YARIS_DENEME_SAYISI; deneme++) {
    const csrf = readCookie(CSRF_COOKIE);
    if (!csrf) return 'basarisiz';
    try {
      const res = await fetch(`${API_URL}/api/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'X-CSRF-Token': csrf },
      });
      if (res.status === 409) {
        if (deneme < YARIS_DENEME_SAYISI - 1) {
          await bekle(YARIS_BEKLEME_MS * 2 ** deneme);
          continue;
        }
        return 'mesgul';
      }
      if (!res.ok) {
        tokenAyarla(null);
        return 'basarisiz';
      }
      const data = (await res.json()) as { access_token?: string };
      if (!data.access_token) return 'basarisiz';
      tokenAyarla(data.access_token);
      yenilemeSinyaliGonder();
      return 'basarili';
    } catch {
      return 'basarisiz';
    }
  }
  return 'mesgul';
}

export function yenidenDenemeYaniti(): Response {
  return new Response(JSON.stringify({ detail: 'Oturum yenileniyor, lütfen tekrar deneyin' }), {
    status: 409,
    headers: { 'Content-Type': 'application/json' },
  });
}

function refreshAccessToken(): Promise<YenilemeSonucu> {
  if (refreshPromise) return refreshPromise;
  const baslangicSurumu = tokenSurumu;
  refreshPromise = tekUcusla(YENILEME_KILIDI, () => yenilemeIstegi(baslangicSurumu)).finally(() => {
    refreshPromise = null;
  });
  return refreshPromise;
}

export function oturumuHazirla(): Promise<boolean> {
  if (typeof window === 'undefined') return Promise.resolve(false);
  if (getToken()) return Promise.resolve(true);
  return refreshAccessToken().then((sonuc) => sonuc === 'basarili');
}

export async function apiCall(
  endpoint: string,
  options: FetchOptions = {}
): Promise<Response> {
  if (cikisBasladi) return new Promise<Response>(() => {});

  const { includeAuth = true, ...fetchOptions } = options;

  const url = `${API_URL}${endpoint}`;
  const isAuthEndpoint =
    endpoint.startsWith('/api/auth/login') || endpoint.startsWith('/api/auth/refresh');
  const tarayici = typeof window !== 'undefined';

  const send = () => {
    const headers: Record<string, string> = {};
    if (!(typeof FormData !== 'undefined' && fetchOptions.body instanceof FormData)) {
      headers['Content-Type'] = 'application/json';
    }
    if (fetchOptions.headers && typeof fetchOptions.headers === 'object') {
      Object.assign(headers, fetchOptions.headers);
    }
    if (includeAuth && tarayici) {
      const token = getToken();
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }
    }
    return fetch(url, { ...fetchOptions, headers, credentials: 'include' });
  };

  if (includeAuth && tarayici && !isAuthEndpoint && !getToken()) {
    await refreshAccessToken();
  }

  const kullanilan = accessToken;
  const response = await send();

  if (response.status !== 401 || !includeAuth || isAuthEndpoint || !tarayici) {
    return response;
  }

  if (isTenantView()) {
    exitTenantView();
    window.location.href = '/musavir';
    return new Promise<Response>(() => {});
  }

  const baskaIstekYeniledi = accessToken !== null && accessToken !== kullanilan;
  if (!baskaIstekYeniledi) {
    const sonuc = await refreshAccessToken();
    if (sonuc === 'mesgul') return yenidenDenemeYaniti();
    if (sonuc === 'basarisiz') {
      redirectToLogin();
      return new Promise<Response>(() => {});
    }
  }

  const retry = await send();
  if (retry.status === 401) {
    redirectToLogin();
    return new Promise<Response>(() => {});
  }
  return retry;
}

function redirectToLogin() {
  clearSession();
  if (window.location.pathname !== '/login') {
    window.location.href = '/login';
  }
}

export async function cikisYap(): Promise<void> {
  const tarayici = typeof window !== 'undefined';
  cikisBasladi = true;
  if (tarayici && !isTenantView()) {
    await fetch(`${API_URL}/api/auth/logout`, {
      method: 'POST',
      credentials: 'include',
      headers: csrfBasligi(),
    }).catch(() => null);
  }
  clearSession();
  if (tarayici) {
    window.location.href = '/login';
  }
}

export async function apiJson<T>(
  endpoint: string,
  options: FetchOptions = {}
): Promise<T> {
  const response = await apiCall(endpoint, options);

  if (response.status === 403 && isTenantView()) {
    throw new Error('Müşavir erişimi salt okunurdur');
  }
  if (response.status === 403) {
    throw new Error(YETKI_YOK_MESAJI);
  }

  if (!response.ok) {
    throw new Error(`API Error: ${response.status} ${response.statusText}`);
  }

  return response.json() as Promise<T>;
}

export async function getErrorMessage(response: Response, fallback: string): Promise<string> {
  try {
    const body = await response.json();
    const detail = body?.detail;

    if (response.status === 403 && isTenantView()) {
      return 'Müşavir erişimi salt okunurdur';
    }

    if (response.status === 403 && !(typeof detail === 'string' && detail.includes('Access revoked'))) {
      return YETKI_YOK_MESAJI;
    }

    if (typeof detail === 'string') {
      if (detail.includes('Access revoked')) {
        return 'Bu firmaya erişiminiz kaldırıldı';
      }
      return detail;
    }

    if (Array.isArray(detail)) {
      const messages = detail
        .map((d: { msg?: string }) => d?.msg)
        .filter(Boolean)
        .join('; ');
      return messages || fallback;
    }
  } catch {
    return `${fallback} (${response.status})`;
  }
  return fallback;
}
