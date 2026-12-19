import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, type Tenant } from './support/tenant';

const ZARARLI = '<img src=x onerror="window.__xss = 1"><b>kalın</b>';

let firma: Tenant;

test.describe.serial('destek', () => {
  test.beforeAll(async () => {
    firma = await registerTenant('destek');
  });

  test('yardım merkezi girişsiz açılır, SSS aranır ve düğme gizlidir', async ({ page }) => {
    await page.goto('/yardim');
    await expect(page.getByRole('heading', { name: 'Yardım merkezi' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Yardım', exact: true })).toHaveCount(0);

    await page.getByLabel('Soru ara').fill('tevkifat');
    await expect(page.getByText('KDV tevkifatı nasıl uygulanır?')).toBeVisible();
    await expect(page.getByText('Stopaj nasıl hesaplanır?')).toHaveCount(0);

    await page.getByLabel('Soru ara').fill('');
    await page.getByRole('button', { name: 'e-Belge', exact: true }).click();
    await expect(page.getByText('e-Fatura ile e-Arşiv arasındaki fark nedir, uygulama hangisini kullanır?')).toBeVisible();
    await expect(page.getByText('KDV tevkifatı nasıl uygulanır?')).toHaveCount(0);
  });

  test('düğme giriş ve müşavir sayfalarında gizlidir', async ({ page }) => {
    await page.goto('/login');
    await expect(page.locator('form').first()).toBeVisible();
    await expect(page.getByRole('button', { name: 'Yardım', exact: true })).toHaveCount(0);

    await page.goto('/musavir/login');
    await expect(page.getByRole('button', { name: 'Yardım', exact: true })).toHaveCount(0);
  });

  test('panelden talep açılır, XSS içeriği düz metin görünür, yanıtlanır ve kapatılır', async ({ page }) => {
    await seedSession(page, firma);
    await page.goto('/panel');

    const dugme = page.getByRole('button', { name: 'Yardım', exact: true });
    await expect(dugme).toBeVisible();
    await dugme.click();

    const panel = page.getByRole('region', { name: 'Yardım paneli' });
    await expect(panel).toBeVisible();
    await panel.getByRole('button', { name: 'Talep oluştur' }).click();
    await panel.getByLabel('Konu').fill('E2E destek konusu');
    await panel.getByLabel('Sorunuz').fill(ZARARLI);
    await panel.getByRole('button', { name: 'Talebi gönder' }).click();
    await expect(panel.getByText('Talebiniz alındı.')).toBeVisible();

    await page.keyboard.press('Escape');
    await expect(page.getByRole('region', { name: 'Yardım paneli' })).toHaveCount(0);

    await page.goto('/yardim/talepler');
    const liste = page.getByRole('region', { name: 'Talepleriniz' });
    await liste.getByRole('button', { name: /E2E destek konusu/ }).click();

    const mesajlar = page.getByRole('list', { name: 'Mesajlar' });
    await expect(mesajlar.getByText(ZARARLI)).toBeVisible();
    await expect(page.locator('img[src="x"]')).toHaveCount(0);
    expect(await page.evaluate(() => (window as unknown as { __xss?: number }).__xss ?? null)).toBeNull();

    await expect(page.getByText('/panel', { exact: false }).first()).toBeVisible();

    await page.getByLabel('Yanıtınız').fill('Ek bilgi veriyorum');
    await page.getByRole('button', { name: 'Mesaj gönder' }).click();
    await expect(mesajlar.getByText('Ek bilgi veriyorum')).toBeVisible();

    await page.getByRole('button', { name: 'Talebi kapat' }).click();
    await expect(page.getByText('Bu talep kapatıldı.')).toBeVisible();
    await expect(page.getByLabel('Yanıtınız')).toHaveCount(0);
  });
});
