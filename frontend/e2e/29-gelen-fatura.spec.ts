import path from 'node:path';
import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

const FIXTURE = path.join(__dirname, '..', '..', 'backend', 'tests', 'fixtures', 'gelen', 'tedarikci_temel.xml');

let tenant: Tenant;

test.beforeAll(async () => {
  tenant = await registerTenant('gfatura');
  await withApi(tenant, async (api) => {
    await apiJsonOk(api, 'post', '/api/stok', {
      kod: 'KGT-A4',
      ad: 'A4 kağıt paketi',
      birim: 'adet',
      kdv_orani: 20,
      alis_fiyati: '80',
      satis_fiyati: '100',
    });
  });
});

test('gelen e-fatura yüklenir, önizlenir ve taslağa aktarılır', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/gelen-fatura');
  await expect(page.getByText('Yükleniyor...')).toHaveCount(0);

  await page.locator('#dosya').setInputFiles(FIXTURE);
  await page.getByRole('button', { name: 'Önizle', exact: true }).click();

  await page.waitForURL(/\/gelen-fatura\/[0-9a-f-]{36}$/);
  await expect(page.getByText('Yükleniyor...')).toHaveCount(0);
  await expect(page.locator('dd', { hasText: 'TDR2026000000001' })).toBeVisible();
  await expect(page.getByText('Bu VKN ile kayıtlı cari yok')).toBeVisible();
  await expect(page.getByText('Ürün kodu eşleşti')).toBeVisible();
  await expect(page.getByText('Toplamlar eşleşiyor.')).toBeVisible();

  const aktarButon = page.getByRole('button', { name: 'Taslağa aktar', exact: true });
  await expect(aktarButon).toBeDisabled();
  await page.getByLabel('Yeni tedarikçi kartı oluşturulsun').check();
  await expect(aktarButon).toBeEnabled();
  await aktarButon.focus();
  await page.keyboard.press('Enter');

  await page.waitForURL(/\/fatura\/[0-9a-f-]{36}$/);
  await expect(page.getByText('Yükleniyor...')).toHaveCount(0);
  await expect(page.getByText('Tedarikci Ticaret AS').first()).toBeVisible();

  await page.goto('/gelen-fatura');
  await expect(page.locator('td', { hasText: 'Taslağa aktarıldı' }).first()).toBeVisible();
});
