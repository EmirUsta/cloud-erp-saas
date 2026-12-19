import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

let tenant: Tenant;
const UNVAN = 'Panel Özet Müşteri A.Ş.';

test.beforeAll(async () => {
  tenant = await registerTenant('panel');
});

test('veri eklenince panel taslak ve alacak özetlerini günceller', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/panel');
  await expect(page.getByRole('heading', { name: 'Panel' })).toBeVisible();
  await expect(page.getByText('Taslak fatura yok.')).toBeVisible();
  await expect(page.getByText('Bakiye yok', { exact: true }).first()).toBeVisible();

  await withApi(tenant, async (api) => {
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: UNVAN, tip: 'musteri' });
    const onayli = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: c.id,
      satirlar: [{ miktar: '3', birim_fiyat: '100', kdv_orani: 20 }],
    });
    await apiJsonOk(api, 'post', `/api/fatura/${onayli.id}/onayla`);
    await apiJsonOk(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: c.id,
      satirlar: [{ miktar: '1', birim_fiyat: '50', kdv_orani: 20 }],
    });
  });

  await page.reload();
  await expect(page.getByText('1 taslak fatura onay bekliyor.')).toBeVisible();
  await expect(page.getByText('Taslak fatura yok.')).toHaveCount(0);
  const alacak = page.locator('section', { has: page.getByRole('heading', { name: 'Alacaklar', exact: true }) });
  await expect(alacak.getByText(UNVAN)).toBeVisible();
  await expect(alacak).toContainText('360,00 TL');
  await expect(alacak.getByText('Bakiye yok', { exact: true })).toHaveCount(0);
});
