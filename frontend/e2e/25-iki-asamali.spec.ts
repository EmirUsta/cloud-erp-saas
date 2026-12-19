import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, PASSWORD, type Tenant } from './support/tenant';
import { totpKod } from './support/totp';

test.describe.configure({ mode: 'serial' });

let owner: Tenant;
let kurtarmaKodlari: string[] = [];

test.beforeAll(async () => {
  owner = await registerTenant('mfa');
});

test('güvenlik sayfasında 2FA kurulur ve kurtarma kodları bir kez gösterilir', async ({ page }) => {
  await seedSession(page, owner);
  await page.goto('/ayarlar/guvenlik');
  await expect(page.getByRole('heading', { name: 'İki Aşamalı Doğrulama' })).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: /^Kapalı$/ })).toBeVisible();

  await page.getByLabel('Parolanız', { exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: 'Kurulumu başlat' }).click();
  await expect(page.getByLabel('Kurulum bağlantısı (otpauth)')).toHaveValue(/^otpauth:\/\/totp\//);

  const gizli = ((await page.getByTestId('mfa-secret').textContent()) ?? '').trim();
  expect(gizli.length).toBe(32);

  await page.getByLabel('Doğrulama kodu', { exact: true }).fill(totpKod(gizli));
  await page.getByRole('button', { name: 'Etkinleştir' }).click();

  const kodlar = page.getByTestId('mfa-kurtarma').locator('li');
  await expect(kodlar).toHaveCount(10);
  kurtarmaKodlari = await kodlar.allTextContents();

  await page.getByRole('button', { name: 'Kaydettim' }).click();
  await expect(page.getByRole('status').filter({ hasText: /^Açık$/ })).toBeVisible();
});

test('girişte 2FA adımı yanlış kodu reddeder ve kurtarma kodu ile giriş yapılır', async ({ browser }) => {
  const ctx = await browser.newContext({ baseURL: 'http://localhost:3100', viewport: { width: 1280, height: 900 } });
  try {
    const page = await ctx.newPage();
    await page.goto('/login');
    await page.getByLabel('Firma Kodu').fill(owner.slug);
    await page.getByLabel('E-posta', { exact: true }).fill(owner.email);
    await page.getByLabel('Şifre', { exact: true }).fill(PASSWORD);
    await page.getByRole('button', { name: 'Giriş Yap' }).click();

    await expect(page.getByRole('heading', { name: 'İki Aşamalı Doğrulama' })).toBeVisible();
    await page.getByLabel('Doğrulama kodu', { exact: true }).fill('000000');
    await page.getByRole('button', { name: 'Doğrula' }).click();
    await expect(page.getByRole('alert').filter({ hasText: 'Doğrulama kodu' })).toContainText('Doğrulama kodu geçersiz');

    await page.getByLabel('Doğrulama kodu', { exact: true }).fill(kurtarmaKodlari[0]);
    await page.getByRole('button', { name: 'Doğrula' }).click();
    await expect(page).toHaveURL(/\/panel$/);
  } finally {
    await ctx.close();
  }
});

test('2FA kurtarma kodu ile kapatılır ve güvenlik durumu Kapalı olur', async ({ page }) => {
  await seedSession(page, owner);
  await page.goto('/ayarlar/guvenlik');
  await expect(page.getByRole('status').filter({ hasText: /^Açık$/ })).toBeVisible();

  await page.getByLabel('Parolanız', { exact: true }).fill(PASSWORD);
  await page.getByLabel('Doğrulama kodu veya kurtarma kodu', { exact: true }).fill(kurtarmaKodlari[1]);
  await page.getByRole('button', { name: 'İki aşamalı doğrulamayı kapat' }).click();
  await expect(page.getByRole('status').filter({ hasText: /^Kapalı$/ })).toBeVisible();
});
