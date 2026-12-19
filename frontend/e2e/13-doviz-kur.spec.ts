import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { cariSec } from './support/cariSec';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

let tenant: Tenant;
let cariId: string;

test.beforeAll(async () => {
  tenant = await registerTenant('doviz');
  cariId = await withApi(tenant, async (api) => {
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: 'Döviz Testi Müşteri A.Ş.', tip: 'musteri' });
    return c.id;
  });
});

test('firma kuru eklenir ve listede görünür', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/doviz');
  await expect(page.getByRole('heading', { name: 'Döviz Kurları' })).toBeVisible();
  await page.getByRole('tab', { name: 'Firma Kurları', exact: true }).click();

  await page.locator('#firma-tarih').fill('2026-10-05');
  await page.locator('#firma-pb').selectOption('USD');
  await page.locator('#firma-kur').fill('32,50');
  await page.getByRole('button', { name: 'Firma Kuru Ekle', exact: true }).click();

  await expect(page.locator('#firma-kur')).toHaveValue('');
  const kurlar = await withApi(tenant, (api) =>
    apiJsonOk<{ para_birimi: string; kur: string; tarih: string }[]>(api, 'get', '/api/doviz/firma-kurlari'),
  );
  const usd = kurlar.find((k) => k.para_birimi === 'USD' && k.tarih.startsWith('2026-10-05'));
  expect(Number(usd?.kur)).toBeCloseTo(32.5, 4);
});

test('USD faturada firma kuru ile TL karşılığı önizlemede hesaplanır', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/fatura/yeni?tip=satis');
  await cariSec(page, page.getByLabel('Cari', { exact: true }), { id: cariId, unvan: 'Döviz Testi Müşteri A.Ş.' });
  await page.locator('#para-birimi').selectOption('USD');
  await page.locator('#kur').fill('32,50');
  await expect(page.getByText('Girilen kur elle girilmiş olarak kaydedilir.')).toBeVisible();
  await page.getByLabel('Miktar').first().fill('2');
  await page.getByLabel('Birim fiyat').first().fill('100');
  await page.getByLabel('KDV oranı').first().selectOption('20');

  const toplam = page.getByRole('region', { name: 'Özet' });
  await expect(toplam).toContainText('TL karşılığı (kur 32,5000)');
  await expect(toplam).toContainText('Matrah: 6.500,00 TL');
  await expect(toplam).toContainText('KDV: 1.300,00 TL');
  await expect(toplam).toContainText('Genel Toplam: 7.800,00 TL');
});
