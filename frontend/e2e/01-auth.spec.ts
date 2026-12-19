import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, type Tenant, PASSWORD } from './support/tenant';

let tenant: Tenant;

test.beforeAll(async () => {
  tenant = await registerTenant('auth');
});

test('giriş formundan firma kodu, e-posta ve şifre ile giriş yapılır', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('Firma Kodu').fill(tenant.slug);
  await page.getByLabel('E-posta').fill(tenant.email);
  await page.getByLabel('Şifre', { exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: 'Giriş Yap' }).click();
  await expect(page).toHaveURL(/\/panel$/);
  await expect(page.getByRole('heading', { name: 'Panel' })).toBeVisible();
  const cerezler = await page.context().cookies();
  expect(cerezler.find((c) => c.name === 'erp_refresh')).toBeDefined();
  expect(cerezler.find((c) => c.name === 'erp_csrf')).toBeDefined();
});

test.describe('401 beklenen senaryolar', () => {
test.use({ allowConsole: [/status of 401/] });

test('hatalı şifre ile giriş hata mesajı gösterir ve oturum açmaz', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('Firma Kodu').fill(tenant.slug);
  await page.getByLabel('E-posta').fill(tenant.email);
  await page.getByLabel('Şifre', { exact: true }).fill('YanlisSifre123');
  await page.getByRole('button', { name: 'Giriş Yap' }).click();
  await expect(page.getByText(/Login failed|Invalid|Geçersiz|hatalı|yanlış/i).first()).toBeVisible();
  await expect(page).toHaveURL(/\/login$/);
});

test('süresi dolmuş / geçersiz token ile korunan sayfa login sayfasına yönlendirir', async ({ page }) => {
  await seedSession(page, { refresh: 'gecersiz-refresh', csrf: tenant.csrf });
  await page.goto('/cariler');
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByLabel('Firma Kodu')).toBeVisible();
});
});

test('oturum yokken korunan sayfa login sayfasına yönlendirir', async ({ page }) => {
  await page.goto('/stok');
  await expect(page).toHaveURL(/\/login$/);
});

test('panel ana sayfası oturumla yüklenir ve kartları gösterir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/panel');
  await expect(page.getByRole('heading', { name: 'Panel' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Cari listesine git' }).first()).toBeVisible();
  await expect(page.getByRole('link', { name: 'Muhasebeye git' }).first()).toBeVisible();
});

test.describe('oturum kapatma', () => {
test('çıkış yapınca oturum temizlenir ve login sayfasına dönülür', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/panel');
  await expect(page.getByRole('heading', { name: 'Panel' })).toBeVisible();
  await page.waitForLoadState('networkidle');
  const cikistanSonraIstekler: string[] = [];
  page.on('request', (istek) => {
    if (istek.url().includes('/api/')) cikistanSonraIstekler.push(istek.url());
  });
  await page.getByRole('button', { name: 'Çıkış' }).click();
  await expect(page).toHaveURL(/\/login$/);
  expect(cikistanSonraIstekler.filter((u) => !u.includes('/api/auth/logout'))).toEqual([]);
  await page.goto('/panel');
  await expect(page).toHaveURL(/\/login$/);
});
});
