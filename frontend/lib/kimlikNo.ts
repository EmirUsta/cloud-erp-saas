export function vknGecerli(deger: string): boolean {
  if (!/^\d{10}$/.test(deger)) return false;
  const d = deger.split('').map(Number);
  let toplam = 0;
  for (let i = 0; i < 9; i++) {
    const tmp = (d[i] + 9 - i) % 10;
    let agirlikli = (tmp * 2 ** (9 - i)) % 9;
    if (tmp !== 0 && agirlikli === 0) agirlikli = 9;
    toplam += agirlikli;
  }
  return (10 - (toplam % 10)) % 10 === d[9];
}

export function tcknGecerli(deger: string): boolean {
  if (!/^\d{11}$/.test(deger) || deger[0] === '0') return false;
  const d = deger.split('').map(Number);
  const tekToplam = d[0] + d[2] + d[4] + d[6] + d[8];
  const ciftToplam = d[1] + d[3] + d[5] + d[7];
  const onuncu = (((tekToplam * 7 - ciftToplam) % 10) + 10) % 10;
  if (onuncu !== d[9]) return false;
  const ilkOnToplam = d.slice(0, 10).reduce((a, b) => a + b, 0);
  return ilkOnToplam % 10 === d[10];
}

export function kimlikNoHatasi(vergiNo: string, ad: string, soyad: string): string | null {
  const temiz = vergiNo.trim();
  if (temiz === '') return null;
  if (temiz.length === 10) return vknGecerli(temiz) ? null : 'Geçersiz VKN (vergi kimlik numarası)';
  if (temiz.length === 11) {
    if (!tcknGecerli(temiz)) return 'Geçersiz TCKN';
    if (ad.trim() === '' || soyad.trim() === '') return 'TCKN ile kayıtlı carilerde ad ve soyad zorunludur';
    return null;
  }
  return 'Vergi no 10 haneli VKN veya 11 haneli TCKN olmalıdır';
}
