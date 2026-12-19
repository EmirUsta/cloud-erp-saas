import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

let yonetici: Tenant;

test.beforeAll(async () => {
  yonetici = await registerTenant('kurfarki');
  await withApi(yonetici, (api) => apiJsonOk(api, 'post', '/api/muhasebe/baslat', {}));
});

test.describe('kur farkı', () => {
  test('sayfa açılır ve değerleme önizlemesi tablo gösterir', async ({ page }) => {
    await seedSession(page, yonetici);
    await page.goto('/muhasebe/kur-farki');
    await expect(page.getByRole('heading', { name: 'Kur Farkı', exact: true })).toBeVisible();

    const tarih = page.locator('input[type="date"]').first();
    await tarih.fill('2026-12-31');
    await page.getByRole('button', { name: 'Önizle', exact: true }).click();
    await expect(page.getByText('Kayıt yok.').first()).toBeVisible();
  });

  test('gerçekleşen kur farkı raporu çalışır', async ({ page }) => {
    await seedSession(page, yonetici);
    await page.goto('/muhasebe/kur-farki');
    const bas = page.locator('input[type="date"]').nth(1);
    const bit = page.locator('input[type="date"]').nth(2);
    await bas.fill('2026-01-01');
    await bit.fill('2026-12-31');
    await page.getByRole('button', { name: 'Raporla', exact: true }).click();
    await expect(page.getByText('Kayıt yok.').first()).toBeVisible();
  });

  test('muhasebe raporlar listesinden erişilir', async ({ page }) => {
    await seedSession(page, yonetici);
    await page.goto('/muhasebe');
    await page.getByRole('link', { name: 'Kur Farkı', exact: true }).click();
    await expect(page).toHaveURL(/\/muhasebe\/kur-farki$/);
  });
});
