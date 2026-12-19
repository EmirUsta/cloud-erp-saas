import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';
import { butonIleIndir } from './support/download';

let tenant: Tenant;
const YIL = String(new Date().getFullYear());
const AY = String(new Date().getMonth() + 1);

test.beforeAll(async () => {
  tenant = await registerTenant('kdv');
  await withApi(tenant, async (api) => {
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: 'KDV Testi Müşteri Ltd.', tip: 'musteri' });
    const f = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: c.id,
      satirlar: [{ miktar: '3', birim_fiyat: '100', kdv_orani: 20 }],
    });
    await apiJsonOk(api, 'post', `/api/fatura/${f.id}/onayla`);
  });
});

test('satış faturası sonrası KDV beyan hazırlık değerleri görünür ve dosyalar indirilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/muhasebe/beyan/kdv');
  await expect(page.getByRole('heading', { name: 'KDV Beyan Hazırlık' })).toBeVisible();
  await page.getByLabel('Yıl').fill(YIL);
  await page.locator('select[name="ay"]').selectOption(AY);
  await page.getByRole('button', { name: 'Raporu getir', exact: true }).click();

  await expect(page.getByText(/Dönem: .* \(/)).toBeVisible();
  await expect(page.getByText('60,00', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('ÖDENECEK KDV').first()).toBeVisible();

  const excel = await butonIleIndir(page, page.getByRole('button', { name: 'Excel indir', exact: true }));
  expect(excel.boyut).toBeGreaterThan(0);
  expect(excel.imza).toBe('PK\u0003\u0004');
  const pdf = await butonIleIndir(page, page.getByRole('button', { name: 'PDF indir', exact: true }));
  expect(pdf.boyut).toBeGreaterThan(0);
  expect(pdf.imza).toBe('%PDF');
});
