import { createHmac } from 'node:crypto';

const BASAMAK = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';

export function base32Coz(girdi: string): Buffer {
  const cikti: number[] = [];
  let deger = 0;
  let bit = 0;
  for (const karakter of girdi.replace(/=+$/, '').toUpperCase()) {
    const indeks = BASAMAK.indexOf(karakter);
    if (indeks < 0) throw new Error(`geçersiz base32 karakteri: ${karakter}`);
    deger = ((deger << 5) | indeks) & 0xffff;
    bit += 5;
    if (bit >= 8) {
      cikti.push((deger >>> (bit - 8)) & 0xff);
      bit -= 8;
    }
  }
  return Buffer.from(cikti);
}

export function totpKod(gizli: string, anMs: number = Date.now()): string {
  const adim = Math.floor(anMs / 1000 / 30);
  const sayac = Buffer.alloc(8);
  sayac.writeBigUInt64BE(BigInt(adim));
  const ozet = createHmac('sha1', base32Coz(gizli)).update(sayac).digest();
  const ofset = ozet[ozet.length - 1] & 0x0f;
  const deger =
    ((ozet[ofset] & 0x7f) << 24) |
    (ozet[ofset + 1] << 16) |
    (ozet[ofset + 2] << 8) |
    ozet[ofset + 3];
  return String(deger % 1_000_000).padStart(6, '0');
}
