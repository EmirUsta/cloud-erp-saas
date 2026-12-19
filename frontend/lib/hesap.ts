const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8002';

export const PAROLA_MIN = 8;
export const PAROLA_MAX = 72;

export const TOKEN_GECERSIZ = 'Bağlantı geçersiz, süresi dolmuş veya kullanılmış';
export const DOGRULAMA_GEREKLI = 'Önce e-postanızı doğrulayın';
export const SUNUCU_HATASI = 'Sunucuya ulaşılamadı, lütfen tekrar deneyin';

export function parolaKontrol(yeni: string, tekrar: string): string | null {
  if (yeni.length < PAROLA_MIN) return `Yeni şifre en az ${PAROLA_MIN} karakter olmalı`;
  if (yeni.length > PAROLA_MAX) return `Yeni şifre en fazla ${PAROLA_MAX} karakter olabilir`;
  if (yeni !== tekrar) return 'Şifreler eşleşmiyor';
  return null;
}

export function dogrulamaHatasiCevir(mesaj: string): string {
  return mesaj.includes('email not verified') ? DOGRULAMA_GEREKLI : mesaj;
}

export async function istekHatasi(res: Response, fallback: string): Promise<string> {
  if (res.status === 429) {
    const saniye = res.headers.get('retry-after') || '60';
    return `Çok fazla deneme, ${saniye} saniye sonra tekrar deneyin`;
  }
  const body = await res.json().catch(() => ({}));
  const detail = typeof body?.detail === 'string' ? body.detail : '';
  if (res.status === 403 && detail.includes('email not verified')) return DOGRULAMA_GEREKLI;
  if (res.status === 400 && detail.includes('Invalid current password')) return 'Mevcut şifre hatalı';
  if (res.status === 400 && detail.includes('Invalid or expired token')) return TOKEN_GECERSIZ;
  return fallback;
}

export async function genelPost(yol: string, govde: unknown): Promise<Response> {
  return fetch(`${API_URL}${yol}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(govde),
  });
}
