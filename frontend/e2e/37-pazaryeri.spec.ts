import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { apiJsonOk, registerTenant, seedSession, withApi, type Tenant } from './support/tenant';

let tenant: Tenant;
const baglantiAdi = `E2E Mock Mağaza ${Date.now().toString(36)}`;

test.beforeAll(async () => {
  tenant = await registerTenant('pazaryeri');
  await withApi(tenant, async (api) => {
    await apiJsonOk(api, 'post', '/api/stok', {
      kod: 'KOD-A',
      ad: 'Kahve 250g',
      birim: 'adet',
      kdv_orani: 20,
      alis_fiyati: '50',
      satis_fiyati: '119.90',
    });
    await apiJsonOk(api, 'post', '/api/stok', {
      kod: 'KALEM-1',
      ad: 'Kalem',
      birim: 'adet',
      kdv_orani: 20,
      alis_fiyati: '5',
      satis_fiyati: '10',
    });
    const baglanti = await apiJsonOk<{ id: string }>(api, 'post', '/api/pazaryeri/baglantilar', {
      pazaryeri: 'mock',
      ad: baglantiAdi,
    });
    await apiJsonOk(api, 'post', `/api/pazaryeri/${baglanti.id}/senkron`, {
      baslangic: '2026-10-01',
      bitis: '2026-10-08',
    });
  });
});

test('mock bağlantı ile sipariş listesi görünür ve iptal siparişi faturalanamaz', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/pazaryeri');

  await expect(page.getByRole('heading', { name: 'Pazaryeri', exact: true })).toBeVisible();
  await expect(page.getByText(baglantiAdi)).toBeVisible();

  const satir1001 = page.locator('tr', { hasText: 'MOCK-1001' });
  await expect(satir1001).toContainText('Yeni');

  const satir1003 = page.locator('tr', { hasText: 'MOCK-1003' });
  await expect(satir1003).toContainText('İptal / İade');
  await expect(satir1003.getByRole('button', { name: 'Faturala' })).toHaveCount(0);
});

test('senkron düğmesi mesaj gösterir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/pazaryeri');

  const satir = page.locator('tr', { hasText: baglantiAdi });
  await satir.getByRole('button', { name: 'Senkronize et' }).click();
  await expect(page.getByRole('status')).toContainText('sipariş tarandı');
});

test.describe('eşleme gerektiren sipariş', () => {
  test.use({ allowConsole: [/status of 422/] });

  test('eşlenmemiş satır için ürün eşleme paneli açılır, eşleme sonrası taslak faturaya gidilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/pazaryeri');

  const satir1005 = page.locator('tr', { hasText: 'MOCK-1005' });
  await satir1005.getByRole('button', { name: 'Faturala' }).click();

  const panel = page.getByRole('region', { name: 'Eşlenmemiş satırlar' });
  await expect(panel).toBeVisible();
  await expect(panel).toContainText('Bilinmeyen Ürün');

  await panel.locator('select').first().selectOption({ index: 1 });
  await panel.getByRole('button', { name: 'Eşlemeleri kaydet' }).click();
  await expect(page.getByRole('status')).toContainText('yeniden faturalayabilirsiniz');

  await page.locator('tr', { hasText: 'MOCK-1005' }).getByRole('button', { name: 'Faturala' }).click();
  const sonuc = page.getByRole('region', { name: 'Fatura taslağı sonucu' });
  await expect(sonuc).toBeVisible();
  await expect(sonuc.getByRole('link', { name: 'Taslak faturaya git' })).toBeVisible();
});
});
