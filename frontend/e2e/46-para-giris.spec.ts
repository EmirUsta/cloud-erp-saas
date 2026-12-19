import { expect, test } from '@playwright/test';
import { tutarNormalize } from '../components/ui/MoneyInput';
import { kurusCevir } from '../lib/perakende';

test.describe('tutarNormalize ondalik basamağa göre', () => {
  const durumlar: { girdi: string; ondalik: number; beklenen: string }[] = [
    { girdi: '0.125', ondalik: 4, beklenen: '0.125' },
    { girdi: '12,3456', ondalik: 4, beklenen: '12.3456' },
    { girdi: '1.234,5678', ondalik: 4, beklenen: '1234.5678' },
    { girdi: '1.500', ondalik: 2, beklenen: '1500' },
    { girdi: '1.500,25', ondalik: 2, beklenen: '1500.25' },
    { girdi: '12,5', ondalik: 2, beklenen: '12.50' },
    { girdi: '0.5', ondalik: 2, beklenen: '0.5' },
  ];

  for (const { girdi, ondalik, beklenen } of durumlar) {
    test(`ondalik=${ondalik} "${girdi}" -> "${beklenen}"`, () => {
      expect(tutarNormalize(girdi, ondalik)).toBe(beklenen);
    });
  }

  test('ondalik=4 alanda tek nokta binlik sayılmaz (0.125 değeri 125 olmaz)', () => {
    expect(tutarNormalize('0.125', 4)).not.toBe('0125');
    expect(Number(tutarNormalize('0.125', 4))).toBe(0.125);
  });

  test('ondalik=2 alanda "1.500" binlik olarak 1500 kabul edilir', () => {
    expect(Number(tutarNormalize('1.500', 2))).toBe(1500);
  });

  test('negatif ve boş girdi', () => {
    expect(tutarNormalize('-1.500,5', 2)).toBe('-1500.50');
    expect(tutarNormalize('', 2)).toBe('');
    expect(tutarNormalize('-', 2)).toBe('');
  });
});

test.describe('kurusCevir yarım yukarı yuvarlama', () => {
  const durumlar: { girdi: string | number; beklenen: number }[] = [
    { girdi: '1.005', beklenen: 101 },
    { girdi: 1.005, beklenen: 101 },
    { girdi: '1.004', beklenen: 100 },
    { girdi: '-1.005', beklenen: -101 },
    { girdi: '12.5', beklenen: 1250 },
    { girdi: '0.29', beklenen: 29 },
    { girdi: '999999999.995', beklenen: 100000000000 },
    { girdi: '1e3', beklenen: 100000 },
    { girdi: '', beklenen: 0 },
    { girdi: '1.234,50', beklenen: 0 },
  ];

  for (const { girdi, beklenen } of durumlar) {
    test(`kurusCevir(${JSON.stringify(girdi)}) = ${beklenen}`, () => {
      expect(kurusCevir(girdi)).toBe(beklenen);
    });
  }
});
