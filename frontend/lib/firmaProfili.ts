export const FIRMA_BILGILERI_YOLU = '/ayarlar/firma';

export function firmaProfiliEksikMi(response: Response): boolean {
  return response.status === 422 && response.headers.get('X-Hata-Kodu') === 'firma_profili_eksik';
}
