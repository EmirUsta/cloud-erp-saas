import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

let owner: Tenant;
const cariUnvan = `Denetim Test Ltd. ${Date.now().toString(36)}`;

test.beforeAll(async () => {
  owner = await registerTenant('denetim');
  await withApi(owner, async (api) => {
    await apiJsonOk(api, 'post', '/api/muhasebe/baslat');
    await apiJsonOk(api, 'post', '/api/cari', { unvan: cariUnvan, tip: 'musteri' });
  });
});

test('cari eklenince denetim kaydında POST /api/cari satırı görünür', async ({ page }) => {
  await seedSession(page, owner);
  await page.goto('/ayarlar/denetim');
  await expect(page.getByRole('heading', { name: 'Denetim Kaydı', exact: true })).toBeVisible();
  await page.getByLabel('Yol öneki').fill('/api/cari');
  await page.getByRole('button', { name: 'Filtrele' }).click();
  const satir = page.locator('tbody tr', { has: page.getByText('POST', { exact: true }) }).first();
  await expect(satir).toBeVisible();
  await expect(satir.getByText('/api/cari', { exact: true })).toBeVisible();
  await expect(satir.getByText('201', { exact: true })).toBeVisible();
});
