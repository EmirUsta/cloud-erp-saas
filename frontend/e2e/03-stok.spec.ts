import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

let tenant: Tenant;

test.beforeAll(async () => {
  tenant = await registerTenant('stok');
});

test('ürün eklenir ve stok girişi yapılınca bakiye ve depo kırılımı görünür', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/stok');
  await expect(page.getByRole('heading', { name: 'Stok Yönetimi' })).toBeVisible();

  await page.getByRole('button', { name: 'Yeni ürün', exact: true }).click();
  await page.locator('#kod').fill('ÜRN-ÇÖ-01');
  await page.locator('#ad').fill('Çöp Torbası Büyük (Ş)');
  await page.locator('#birim').fill('adet');
  await page.locator('#kdv_orani').selectOption('20');
  await page.locator('#alis_fiyati').fill('12.50');
  await page.locator('#satis_fiyati').fill('20');
  await page.getByRole('button', { name: 'Ekle', exact: true }).click();

  const satir = page.getByRole('row', { name: /ÜRN-ÇÖ-01/ });
  await expect(satir).toBeVisible();
  await expect(satir.getByRole('cell', { name: 'Çöp Torbası Büyük (Ş)' })).toBeVisible();

  await page.locator('#movement-urun').selectOption({ label: 'ÜRN-ÇÖ-01 - Çöp Torbası Büyük (Ş)' });
  await page.locator('#movement-miktar').fill('25');
  await page.locator('#movement-aciklama').fill('Açılış girişi');
  await page.getByRole('button', { name: 'Hareket Ekle' }).click();

  const urunSatiri = page.getByRole('row', { name: /ÜRN-ÇÖ-01/ });
  await expect(urunSatiri.getByRole('cell', { name: '25', exact: true })).toBeVisible();
  await expect(urunSatiri.getByRole('cell', { name: 'adet', exact: true })).toBeVisible();

  await page.getByRole('button', { name: /ÜRN-ÇÖ-01/ }).click();
  await expect(page.getByRole('cell', { name: 'Aktif', exact: true })).toBeVisible();
  await expect(page.getByRole('cell', { name: '25 adet', exact: true })).toBeVisible();
});

test('ürün kodu boşken ürün eklenmez', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/stok');
  await page.getByRole('button', { name: 'Yeni ürün', exact: true }).click();
  await page.locator('#ad').fill('Kodsuz Ürün');
  await page.locator('#birim').fill('adet');
  await page.locator('#alis_fiyati').fill('1');
  await page.locator('#satis_fiyati').fill('2');
  await page.getByRole('button', { name: 'Ekle', exact: true }).click();
  await expect(page.getByRole('row', { name: /Kodsuz Ürün/ })).toHaveCount(0);
});

test('stok hareketi sonrası bakiye, ilk yükleme yanıtı geç gelse de güncel kalır', async ({ page }) => {
  const taze = await registerTenant('yaris');
  const kod = 'YAR-E2E-02';
  await withApi(taze, (api) => apiJsonOk(api, 'post', '/api/stok', { kod, ad: 'Yarış Testi', birim: 'adet', kdv_orani: 10, alis_fiyati: '1', satis_fiyati: '2' }));
  let birakYanit!: () => void;
  const yanitiBirak = new Promise<void>((r) => (birakYanit = r));
  let ilkBakiye = true;
  await page.route('**/api/stok/bakiyeler*', async (route) => {
    if (ilkBakiye) {
      ilkBakiye = false;
      await yanitiBirak;
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([]),
      });
      return;
    }
    await route.continue();
  });
  try {
    await seedSession(page, taze);
    await page.goto('/stok');
    await page.getByRole('tab', { name: 'Ürünler', exact: true }).click();
    await expect(page.locator('#movement-urun option', { hasText: kod })).toHaveCount(1);
    await page.locator('#movement-urun').selectOption({ label: `${kod} - Yarış Testi` });
    await page.locator('#movement-miktar').fill('7');
    const yanit = page.waitForResponse((r) => r.url().endsWith('/api/stok/duzeltme') && r.request().method() === 'POST');
    await page.getByRole('button', { name: 'Hareket Ekle' }).click();
    await yanit;
    await expect(page.getByRole('row', { name: new RegExp(kod) }).getByRole('cell', { name: '7', exact: true })).toBeVisible();
    birakYanit();
    await page.waitForTimeout(1500);
    await expect(page.getByRole('row', { name: new RegExp(kod) }).getByRole('cell', { name: '7', exact: true })).toBeVisible();
  } finally {
    birakYanit();
    await page.unrouteAll({ behavior: 'ignoreErrors' });
  }
});
