import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, type Tenant } from './support/tenant';

test.use({ allowConsole: [/status of 404/] });

let tenant: Tenant;

test.beforeAll(async () => {
  tenant = await registerTenant('kurulum');
});

test('yeni firma kurulum kartını görür ve sihirbazda ilerler', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/panel');
  await expect(page.getByRole('heading', { name: 'Panel' })).toBeVisible();

  const kart = page.locator('section', { has: page.getByRole('heading', { name: 'Kurulum', exact: true }) });
  await expect(kart).toBeVisible();
  await expect(kart).toContainText('0 / 7 adım tamamlandı');

  await kart.getByRole('link', { name: 'Kurulumu tamamla' }).click();
  await expect(page).toHaveURL(/\/kurulum/);
  await expect(page.getByRole('heading', { name: 'Kurulum', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Firma bilgileri', exact: true })).toBeVisible();

  await page.getByLabel('VKN / TCKN').fill('1234567890');
  await page.getByLabel('Unvan').fill('Kurulum E2E A.Ş.');
  await page.getByRole('button', { name: 'Kaydet ve devam et' }).click();

  await expect(page).toHaveURL(/adim=2/);
  await expect(page.getByRole('heading', { name: 'Kasa / banka hesabı', exact: true })).toBeVisible();

  await page.getByLabel('Hesap adı').fill('Ana Kasa');
  await page.getByRole('button', { name: 'Hesabı ekle ve devam et' }).click();
  await expect(page).toHaveURL(/adim=3/);
  await expect(page.getByRole('heading', { name: 'Veri aktarımı', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Bu adımı atla' }).click();

  await expect(page).toHaveURL(/adim=4/);
  await expect(page.getByRole('heading', { name: 'İlk ürün ya da hizmet', exact: true })).toBeVisible();
  await page.getByLabel('Ürün adı', { exact: true }).fill('Danışmanlık');
  await page.getByLabel('Kod', { exact: true }).fill('DNS-001');
  await page.getByLabel('Satış fiyatı', { exact: true }).fill('1500,50');
  await page.getByRole('button', { name: 'Ürünü ekle ve devam et' }).click();

  await expect(page).toHaveURL(/adim=5/);
  await expect(page.getByRole('heading', { name: 'Muhasebeyi başlat', exact: true })).toBeVisible();

  await page.goto('/panel');
  const kartYeni = page.locator('section', { has: page.getByRole('heading', { name: 'Kurulum', exact: true }) });
  await expect(kartYeni).toContainText('3 / 7 adım tamamlandı');
});
