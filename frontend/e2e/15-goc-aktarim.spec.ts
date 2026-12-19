import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';
import { butonIleIndir } from './support/download';

let tenant: Tenant;

test.beforeAll(async () => {
  tenant = await registerTenant('goc');
});

test('cari şablonu xlsx olarak indirilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/goc');
  await expect(page.getByRole('heading', { name: 'Veri Aktarımı (GOC)' })).toBeVisible();
  const sablon = await butonIleIndir(page, page.getByRole('button', { name: 'Şablonu İndir', exact: true }));
  expect(sablon.ad).toBe('goc-cari-sablon.xlsx');
  expect(sablon.boyut).toBeGreaterThan(0);
  expect(sablon.imza).toBe('PK\u0003\u0004');
});

test('cari CSV dosyası ön izlenir, içe aktarılır ve carilerde görünür', async ({ page }) => {
  const unvan = 'Göç Testi Lojistik Ltd. Şti.';
  const csv = Buffer.from(`Ünvan,Vergi No,Tip\n${unvan},5550001112,musteri\n`, 'utf-8');
  await seedSession(page, tenant);
  await page.goto('/goc');
  await expect(page.locator('#goc-profil option[value="parasut"]')).toHaveCount(1);
  await page.locator('input[type="file"]').setInputFiles({ name: 'cari-e2e.csv', mimeType: 'text/csv', buffer: csv });
  await page.getByRole('button', { name: 'Ön İzle', exact: true }).click();

  await expect(page.getByRole('heading', { name: 'Ön İzleme Özeti' })).toBeVisible();
  await expect(page.getByText('Toplam Satır', { exact: true })).toBeVisible();
  await page.getByLabel('Ön izlemeyi gözden geçirdim ve içe aktar').check();
  await page.getByRole('button', { name: 'İçe Aktar', exact: true }).click();

  await expect(page.getByRole('heading', { name: 'İçe Aktarma Başarılı' })).toBeVisible();
  const cariler = await withApi(tenant, (api) => apiJsonOk<{ unvan: string }[]>(api, 'get', '/api/cari'));
  expect(cariler.map((c) => c.unvan)).toContain(unvan);
});
