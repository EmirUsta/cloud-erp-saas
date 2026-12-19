import fs from 'node:fs';
import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { oturumAc, registerTenant, seedSession, API, PASSWORD, type Tenant } from './support/tenant';

let owner: Tenant;

test.beforeAll(async () => {
  owner = await registerTenant('guvenlik');
});

test.describe('müşavir davet akışı', () => {
  test.describe.configure({ mode: 'serial' });
  test.use({ allowConsole: [/status of 403/] });

  const musavirEmail = `musavir.${Date.now().toString(36)}@example.com`;
  let davetKodu = '';

  test('yönetici müşavir daveti gönderir ve davet kodunu modalda görür', async ({ page }) => {
    await seedSession(page, owner);
    await page.goto('/ayarlar/musavirler');
    await expect(page.getByRole('heading', { name: 'Müşavirler' })).toBeVisible();
    await page.getByLabel('E-posta').fill(musavirEmail);
    await page.getByRole('button', { name: 'Davet Et' }).click();

    const modal = page.getByRole('dialog', { name: 'Davet Kodu' });
    await expect(modal).toBeVisible();
    await expect(modal.getByText('Bu kod bir daha gösterilmeyecek')).toBeVisible();
    davetKodu = ((await modal.locator('.font-mono').textContent()) ?? '').trim();
    expect(davetKodu.length).toBeGreaterThanOrEqual(6);

    await modal.getByRole('button', { name: 'Kapat' }).click();
    await expect(modal).toHaveCount(0);
    await expect(page.getByText(musavirEmail).first()).toBeVisible();
    await expect(page.getByText('Davet bekliyor').first()).toBeVisible();
  });

  test('e-posta doğrulanmamış müşavir davet kodunu kabul edemez ve giriş yapamaz', async ({ page }) => {
    const ctx = await (await import('@playwright/test')).request.newContext({ baseURL: API });
    const ad = 'Doğrulanmamış Müşavir';
    const kayit = await ctx.post('/api/musavir/auth/register', { data: { email: musavirEmail, password: PASSWORD, ad } });
    expect(kayit.status()).toBe(201);
    expect(await kayit.json()).not.toHaveProperty('access_token');

    const kabul = await ctx.post('/api/musavir/davetler/kabul', { data: { kod: davetKodu } });
    expect(kabul.status()).toBe(401);

    const yanlisParola = await ctx.post('/api/musavir/auth/login', {
      data: { email: musavirEmail, password: 'YanlisParola123' },
    });
    expect(yanlisParola.status()).toBe(401);

    const dogruParola = await ctx.post('/api/musavir/auth/login', {
      data: { email: musavirEmail, password: PASSWORD },
    });
    expect(dogruParola.status()).toBe(403);
    expect(await dogruParola.json()).toMatchObject({ kod: 'eposta_dogrulanmadi' });
    await ctx.dispose();

    await page.goto('/musavir/login');
    await page.getByLabel('E-posta').fill(musavirEmail);
    await page.getByLabel('Şifre', { exact: true }).fill(PASSWORD);
    await page.getByRole('button', { name: 'Giriş Yap' }).click();
    await expect(page).toHaveURL(/\/musavir\/login$/);
    await expect(page.getByText('E-posta adresiniz doğrulanmadı').first()).toBeVisible();
  });

  test('e-posta doğrulaması sonrası müşavir kodu kabul eder ve firmayı salt okunur görür', async ({ page }) => {
    const logYolu = process.env.E2E_EMAIL_LOG ?? '/tmp/uvicorn.log';
    test.skip(!fs.existsSync(logYolu), 'EMAIL_BACKEND=console log dosyası yok');
    const log = fs.readFileSync(logYolu, 'utf8');
    const bas = log.lastIndexOf(`to=${musavirEmail} `);
    expect(bas).toBeGreaterThan(-1);
    const eslesme = /\/musavir\/verify-email\?token=(\S+)/.exec(log.slice(bas));
    expect(eslesme).not.toBeNull();

    await page.goto(`/musavir/verify-email?token=${eslesme![1]}`);
    await expect(page.getByText(/doğrulandı/i).first()).toBeVisible();

    await page.goto('/musavir/login');
    await page.getByLabel('E-posta').fill(musavirEmail);
    await page.getByLabel('Şifre', { exact: true }).fill(PASSWORD);
    await page.getByRole('button', { name: 'Giriş Yap' }).click();
    await expect(page).toHaveURL(/\/musavir$/);

    await page.getByPlaceholder(/kod/i).first().fill(davetKodu);
    await page.getByRole('button', { name: 'Kabul Et' }).click();
    const firmaGir = page.getByRole('button', { name: 'Firmaya Gir' }).first();
    await expect(firmaGir).toBeVisible();
    await firmaGir.click();

    await expect(page.getByText('Salt okunur görünüm').first()).toBeVisible();
    await page.goto('/cariler');
    await expect(page.getByRole('button', { name: 'Ekle', exact: true })).toBeDisabled();
  });
});

test.describe('salt okunur firma görünümü (simülasyon)', () => {
  test('müşavir görünümünde yazma düğmeleri devre dışı ve banner görünür', async ({ page }) => {
    const oturum = await oturumAc(owner);
    await seedSession(page, oturum);
    await page.addInitScript((token) => {
      try {
        if (!sessionStorage.getItem('__e2e_seeded')) {
          sessionStorage.setItem('tenant_view_token', token);
          sessionStorage.setItem('tenant_view_firma', 'E2E Salt Okunur Firma');
          sessionStorage.setItem('__e2e_seeded', '1');
        }
      } catch {
        return;
      }
    }, oturum.access);
    await page.goto('/cariler');
    await expect(page.getByText('Salt okunur görünüm').first()).toBeVisible();
    await expect(page.getByRole('button', { name: 'Ekle', exact: true })).toBeDisabled();
    await expect(page.getByRole('button', { name: 'Panele Dön' }).first()).toBeVisible();
    await expect(page.getByRole('link', { name: 'Müşavirler' })).toHaveCount(0);

    await page.goto('/muhasebe/fis/yeni');
    await expect(page.getByText('Salt okunur görünüm').first()).toBeVisible();
    await expect(page.getByRole('button', { name: 'Kaydet', exact: true })).toBeDisabled();
  });
});
