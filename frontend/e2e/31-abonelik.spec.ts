import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

test.use({ allowConsole: [/status of 503/] });

let deneme: Tenant;
let ucretsizden: Tenant;
let ucretsizTenant: Tenant;

test.describe.serial('abonelik', () => {
  test.beforeAll(async () => {
    deneme = await registerTenant('abonelik');
    ucretsizden = await registerTenant('abonelik-odeme');
    ucretsizTenant = await registerTenant('abonelik-ucretsiz');
    await withApi(ucretsizden, async (api) => {
      await apiJsonOk(api, 'post', '/api/abonelik/degistir', { plan: 'ucretsiz' });
      await apiJsonOk(api, 'post', '/api/abonelik/degistir', { plan: 'baslangic' });
    });
  });

  test('deneme planı, kullanım çubukları ve paket tablosu görünür', async ({ page }) => {
    await seedSession(page, deneme);
    await page.goto('/abonelik');
    await expect(page.getByRole('heading', { name: 'Abonelik', exact: true })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Mevcut plan: Profesyonel' })).toBeVisible();
    await expect(page.getByText('Deneme', { exact: true })).toBeVisible();
    await expect(page.getByRole('progressbar', { name: 'Kullanıcı' })).toHaveAttribute('aria-valuenow', '10');

    const paketler = page.getByRole('region', { name: 'Paketler' });
    await expect(paketler).toBeVisible();
    const musavir = paketler.getByRole('region', { name: /^Mali Müşavir Paketi/ });
    await expect(musavir.getByText('Yakında', { exact: true })).toBeVisible();
  });

  test('deneme sürecinde ücretli pakete geçiş ödeme onayına kadar bekler ve mevcut plan değişmez', async ({ page }) => {
    await seedSession(page, deneme);
    await page.goto('/abonelik');
    await page.getByRole('region', { name: /^Başlangıç/ }).getByRole('button', { name: 'Düşür' }).click();
    await expect(page.getByText(/ödeme bekleniyor/i).first()).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Havale/EFT ile öde' })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Mevcut plan: Profesyonel' })).toBeVisible();
    await expect(page.getByText('Bekleyen geçiş', { exact: true })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Mevcut plan: Başlangıç' })).toHaveCount(0);
  });

  test('ücretsiz pakete geçiş anında uygulanır', async ({ page }) => {
    await seedSession(page, ucretsizTenant);
    await page.goto('/abonelik');
    await page.getByRole('region', { name: /^Ücretsiz/ }).getByRole('button', { name: 'Ücretsize geç (iptal)' }).click();
    await expect(page.getByText('Plan güncellendi.', { exact: true })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Mevcut plan: Ücretsiz' })).toBeVisible();
    await expect(page.getByText(/ödeme bekleniyor/i)).toHaveCount(0);
  });

  test('ödeme bekleyen abonelikte havale bilgileri görünür', async ({ page }) => {
    await seedSession(page, ucretsizden);
    await page.goto('/abonelik');
    await expect(page.getByText('Ödeme bekleniyor', { exact: true })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Havale/EFT ile öde' })).toBeVisible();
    await expect(
      page
        .getByText('IBAN', { exact: true })
        .or(page.getByText('Havale bilgileri henüz tanımlanmadı. Ödeme için destek ekibine ulaşın.')),
    ).toBeVisible();
  });
});
