import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, type Tenant } from './support/tenant';

let yonetici: Tenant;

const SATIS_GRUP = ['Faturalar', 'Gelen e-Fatura', 'İrsaliyeler', 'Cariler'];
const FINANS_GRUP = ['Kasa', 'Banka', 'Çek/Senet', 'Döviz'];
const AYARLAR_GRUP = ['Kullanıcılar', 'Müşavirler', 'Güvenlik', 'Denetim Kaydı', 'Abonelik', 'Verilerim', 'Veri Aktarımı'];

test.beforeAll(async () => {
  yonetici = await registerTenant('menu');
});

test.describe('gruplu menü (masaüstü)', () => {
  test('her grup açılır ve bağlantıları görünür', async ({ page }) => {
    await seedSession(page, yonetici);
    await page.goto('/panel');
    const nav = page.getByRole('navigation').first();
    await expect(nav.getByRole('link', { name: 'Panel', exact: true })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'Stok', exact: true })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'Muhasebe', exact: true })).toBeVisible();

    const gruplar: Array<[string, string[]]> = [
      ['Satış & Alış', SATIS_GRUP],
      ['Finans', FINANS_GRUP],
      ['Ayarlar', AYARLAR_GRUP],
    ];
    for (const [grupAdi, linkler] of gruplar) {
      const dugme = nav.getByRole('button', { name: grupAdi, exact: true });
      await expect(dugme).toHaveAttribute('aria-expanded', 'false');
      await dugme.click();
      await expect(dugme).toHaveAttribute('aria-expanded', 'true');
      for (const ad of linkler) {
        await expect(nav.getByRole('link', { name: ad, exact: true })).toBeVisible();
      }
      await page.keyboard.press('Escape');
      await expect(dugme).toHaveAttribute('aria-expanded', 'false');
    }
  });

  test('bağlantı doğru sayfaya gider, aktif grup vurgulanır ve menü kapanır', async ({ page }) => {
    await seedSession(page, yonetici);
    await page.goto('/panel');
    const nav = page.getByRole('navigation').first();
    const finans = nav.getByRole('button', { name: 'Finans', exact: true });
    await finans.click();
    await nav.getByRole('link', { name: 'Kasa', exact: true }).click();
    await expect(page).toHaveURL(/\/kasa$/);
    await expect(nav.getByRole('button', { name: 'Finans', exact: true })).toHaveAttribute('aria-expanded', 'false');
    await expect(nav.getByRole('button', { name: 'Finans', exact: true })).toHaveClass(/text-blue-600/);
  });

  test('dışarı tıklamak akordeonu açık bırakır', async ({ page }) => {
    await seedSession(page, yonetici);
    await page.goto('/panel');
    const nav = page.getByRole('navigation').first();
    const dugme = nav.getByRole('button', { name: 'Ayarlar', exact: true });
    await dugme.click();
    await expect(dugme).toHaveAttribute('aria-expanded', 'true');
    await page.locator('main').first().click({ position: { x: 20, y: 20 } });
    await expect(dugme).toHaveAttribute('aria-expanded', 'true');
    await expect(nav.getByRole('link', { name: 'Kullanıcılar', exact: true })).toBeVisible();
    await expect(page).toHaveURL(/\/panel$/);
  });
});

test.describe('gruplu menü (mobil)', () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test('hamburger ile gezinme ve Escape ile kapanma', async ({ page }) => {
    await seedSession(page, yonetici);
    await page.goto('/panel');
    const nav = page.getByRole('navigation').first();
    const hamburger = nav.getByRole('button', { name: 'Menü', exact: true });
    await expect(hamburger).toBeVisible();
    await expect(hamburger).toHaveAttribute('aria-expanded', 'false');
    await expect(nav.getByRole('link', { name: 'Kasa', exact: true })).toBeHidden();

    await hamburger.click();
    await expect(hamburger).toHaveAttribute('aria-expanded', 'true');
    for (const ad of [...FINANS_GRUP, ...AYARLAR_GRUP]) {
      await expect(nav.getByRole('link', { name: ad, exact: true })).toBeVisible();
    }

    await page.keyboard.press('Escape');
    await expect(hamburger).toHaveAttribute('aria-expanded', 'false');
    await expect(nav.getByRole('link', { name: 'Kasa', exact: true })).toBeHidden();

    await hamburger.click();
    await nav.getByRole('link', { name: 'Faturalar', exact: true }).click();
    await expect(page).toHaveURL(/\/fatura/);
    await expect(nav.getByRole('button', { name: 'Menü', exact: true })).toHaveAttribute('aria-expanded', 'false');
  });

  test('çekmecenin dışındaki arka plana tıklamak çekmeceyi kapatır', async ({ page }) => {
    await seedSession(page, yonetici);
    await page.goto('/panel');
    const nav = page.getByRole('navigation').first();
    const hamburger = nav.getByRole('button', { name: 'Menü', exact: true });
    await hamburger.click();
    await expect(hamburger).toHaveAttribute('aria-expanded', 'true');
    await page.getByRole('button', { name: 'Menüyü kapat' }).click({ position: { x: 10, y: 10 } });
    await expect(hamburger).toHaveAttribute('aria-expanded', 'false');
    await expect(nav.getByRole('link', { name: 'Kasa', exact: true })).toBeHidden();
  });
});
