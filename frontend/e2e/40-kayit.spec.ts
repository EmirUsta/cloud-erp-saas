import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { PASSWORD } from './support/tenant';

const benzersiz = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;

test('kayıt formu firma adından kısa adı otomatik önerir', async ({ page }) => {
  await page.goto('/kayit');

  await page.getByLabel('Firma adı').fill('Çağrı Işık Ltd. Şti.');
  await expect(page.getByLabel('Firma kısa adı (giriş kodu)')).toHaveValue('cagri-isik-ltd-sti');
});

test('UI üzerinden kayıt olunca e-posta doğrulama bilgisi gösterilir', async ({ page }) => {
  const id = benzersiz();
  const slug = `e2e-kayit-${id}`.slice(0, 63);
  const email = `e2e-kayit-${id}@example.com`;

  await page.goto('/kayit');

  await page.getByLabel('Firma adı').fill(`E2E Kayıt ${id}`);
  await page.getByLabel('Firma kısa adı (giriş kodu)').fill(slug);
  await page.getByLabel('Ad soyad').fill('E2E Kullanıcı');
  await page.getByLabel('E-posta', { exact: true }).fill(email);
  await page.getByLabel('Şifre', { exact: true }).fill(PASSWORD);
  await page.getByLabel('Şifre (tekrar)').fill(PASSWORD);
  await page.getByLabel(/Kullanım koşullarını/).check();

  await page.getByRole('button', { name: 'Kayıt Ol', exact: true }).click();

  const durum = page.getByRole('status');
  await expect(durum).toContainText(email);
  await expect(durum).toContainText('doğrulama bağlantısı gönderdik');
  await expect(durum.locator('strong').last()).toHaveText(slug);
});

test('şifreler eşleşmezse kayıt gönderilmez', async ({ page }) => {
  await page.goto('/kayit');

  await page.getByLabel('Firma adı').fill('E2E Eşleşme Ltd.');
  await page.getByLabel('E-posta', { exact: true }).fill(`e2e-esles-${benzersiz()}@example.com`);
  await page.getByLabel('Şifre', { exact: true }).fill(PASSWORD);
  await page.getByLabel('Şifre (tekrar)').fill(`${PASSWORD}x`);
  await page.getByLabel(/Kullanım koşullarını/).check();
  await page.getByRole('button', { name: 'Kayıt Ol', exact: true }).click();

  await expect(page.locator('form').getByRole('alert')).toContainText('Şifreler eşleşmiyor');
});

test('login sayfasında kayıt bağlantısı ve yasal bağlantılar bulunur', async ({ page }) => {
  await page.goto('/login');

  await expect(page.getByRole('link', { name: 'Kayıt ol' })).toHaveAttribute('href', '/kayit');
  await expect(page.getByRole('link', { name: 'Gizlilik' })).toHaveAttribute('href', '/gizlilik');
  await expect(page.getByRole('link', { name: 'Kullanım Koşulları' })).toHaveAttribute('href', '/kullanim-kosullari');
  await expect(page.getByRole('link', { name: 'KVKK Aydınlatma' })).toHaveAttribute('href', '/aydinlatma');
});
