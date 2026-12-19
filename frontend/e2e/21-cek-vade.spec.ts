import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

let tenant: Tenant;

const gunEkle = (n: number) => new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);

const CEKLER = [
  { tur: 'alinan_cek', no: 'VADE-G1', gun: -5, tutar: '100.00' },
  { tur: 'alinan_cek', no: 'VADE-A10', gun: 10, tutar: '250.50' },
  { tur: 'verilen_cek', no: 'VADE-V15', gun: 15, tutar: '1000.00' },
  { tur: 'alinan_cek', no: 'VADE-A20', gun: 20, tutar: '49.50' },
  { tur: 'alinan_cek', no: 'VADE-A60', gun: 60, tutar: '700.00' },
] as const;

test.beforeAll(async () => {
  tenant = await registerTenant('cekvade');
  await withApi(tenant, async (api) => {
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: 'Vade Raporu Müşterisi Ltd. Şti.', tip: 'musteri' });
    for (const ck of [...CEKLER].reverse()) {
      await apiJsonOk(api, 'post', '/api/cek', {
        tur: ck.tur,
        no: ck.no,
        vade: gunEkle(ck.gun),
        tutar: ck.tutar,
        cari_id: c.id,
      });
    }
  });
});

test.describe.configure({ mode: 'serial' });

test('API vade raporu 30 gün penceresinde türe göre toplam ve gecikme bayrağı verir', async () => {
  const rapor = await withApi(tenant, (api) =>
    apiJsonOk<{
      gun: number;
      kalemler: { no: string; gecikmis: boolean; vade: string }[];
      toplamlar: { tur: string; adet: number; toplam: string }[];
    }>(api, 'get', '/api/cek/vade-raporu?gun=30'),
  );
  expect(rapor.gun).toBe(30);
  expect(rapor.kalemler.map((k) => k.no)).toEqual(['VADE-G1', 'VADE-A10', 'VADE-V15', 'VADE-A20']);
  expect(rapor.kalemler.map((k) => k.gecikmis)).toEqual([true, false, false, false]);
  const vadeler = rapor.kalemler.map((k) => k.vade);
  expect([...vadeler].sort()).toEqual(vadeler);

  const alinan = rapor.toplamlar.find((t) => t.tur === 'alinan_cek');
  const verilen = rapor.toplamlar.find((t) => t.tur === 'verilen_cek');
  expect(alinan?.adet).toBe(3);
  expect(Number(alinan?.toplam)).toBeCloseTo(400, 2);
  expect(verilen?.adet).toBe(1);
  expect(Number(verilen?.toplam)).toBeCloseTo(1000, 2);
});

test('API vade raporu pencere genişleyince 60 günlük çeki de içerir', async () => {
  const rapor = await withApi(tenant, (api) =>
    apiJsonOk<{ kalemler: { no: string }[]; toplamlar: { tur: string; adet: number; toplam: string }[] }>(
      api,
      'get',
      '/api/cek/vade-raporu?gun=90',
    ),
  );
  expect(rapor.kalemler.map((k) => k.no)).toEqual(['VADE-G1', 'VADE-A10', 'VADE-V15', 'VADE-A20', 'VADE-A60']);
  const alinan = rapor.toplamlar.find((t) => t.tur === 'alinan_cek');
  expect(alinan?.adet).toBe(4);
  expect(Number(alinan?.toplam)).toBeCloseTo(1100, 2);
});

test('/cek sayfasında vade raporu türe göre toplamları ve gecikmiş kayıtları gösterir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/cek');
  const rapor = page.getByRole('region', { name: 'Vade raporu (önümüzdeki 30 gün)' });
  await expect(rapor).toBeVisible();

  const alinanSatir = rapor.getByRole('row', { name: /Alınan Çek/ });
  await expect(alinanSatir.getByRole('cell').nth(1)).toHaveText('2');
  await expect(alinanSatir.getByRole('cell').nth(2)).toHaveText('300,00');
  await expect(alinanSatir.getByRole('cell').nth(3)).toHaveText('1');
  await expect(alinanSatir.getByRole('cell').nth(4)).toHaveText('100,00');

  const verilenSatir = rapor.getByRole('row', { name: /Verilen Çek/ });
  await expect(verilenSatir.getByRole('cell').nth(1)).toHaveText('1');
  await expect(verilenSatir.getByRole('cell').nth(2)).toHaveText('1.000,00');
  await expect(verilenSatir.getByRole('cell').nth(3)).toHaveText('0');
  await expect(verilenSatir.getByRole('cell').nth(4)).toHaveText('-');

  await expect(rapor.getByText('Gecikmiş açık kayıtlar')).toBeVisible();
  await expect(rapor.getByRole('link', { name: 'VADE-G1' })).toBeVisible();
  await expect(rapor.getByText('VADE-A60')).toHaveCount(0);
});

test('/cek listesi çekleri vade tarihine göre sıralar ve tür filtresi uygular', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/cek');
  const liste = page.getByRole('table').filter({ has: page.getByRole('columnheader', { name: 'Vade', exact: true }) });
  const satirlar = liste.locator('tbody tr');
  await expect(satirlar).toHaveCount(5);
  const sira = await satirlar.evaluateAll((trs) => trs.map((tr) => tr.querySelectorAll('td')[1]?.textContent?.trim() ?? ''));
  expect(sira).toEqual(['VADE-G1', 'VADE-A10', 'VADE-V15', 'VADE-A20', 'VADE-A60']);

  await page.locator('#f-tur').selectOption('verilen_cek');
  await expect(satirlar).toHaveCount(1);
  await expect(satirlar.first().getByRole('cell').nth(1)).toHaveText('VADE-V15');
});
