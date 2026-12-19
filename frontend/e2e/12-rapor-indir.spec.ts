import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';
import { butonIleIndir } from './support/download';

let tenant: Tenant;

test.beforeAll(async () => {
  tenant = await registerTenant('rapor');
  await withApi(tenant, async (api) => {
    await apiJsonOk(api, 'post', '/api/muhasebe/baslat');
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: 'Rapor Testi Müşteri A.Ş.', tip: 'musteri' });
    const f = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: c.id,
      satirlar: [{ miktar: '3', birim_fiyat: '100', kdv_orani: 20 }],
    });
    await apiJsonOk(api, 'post', `/api/fatura/${f.id}/onayla`);
  });
});

test('mizan Excel ve PDF olarak indirilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/muhasebe/rapor/mizan');
  const excel = page.getByRole('button', { name: 'Excel indir', exact: true });
  await expect(excel).toBeVisible();
  const xlsx = await butonIleIndir(page, excel);
  expect(xlsx.ad).toBe('mizan.xlsx');
  expect(xlsx.boyut).toBeGreaterThan(0);
  expect(xlsx.imza).toBe('PK\u0003\u0004');

  const pdf = await butonIleIndir(page, page.getByRole('button', { name: 'PDF indir', exact: true }));
  expect(pdf.ad).toBe('mizan.pdf');
  expect(pdf.boyut).toBeGreaterThan(0);
  expect(pdf.imza).toBe('%PDF');
});

test('yevmiye raporu Excel ve PDF olarak indirilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/muhasebe/rapor/yevmiye');
  const excel = page.getByRole('button', { name: 'Excel indir', exact: true });
  await expect(excel).toBeVisible();
  const xlsx = await butonIleIndir(page, excel);
  expect(xlsx.boyut).toBeGreaterThan(0);
  expect(xlsx.imza).toBe('PK\u0003\u0004');

  const pdf = await butonIleIndir(page, page.getByRole('button', { name: 'PDF indir', exact: true }));
  expect(pdf.boyut).toBeGreaterThan(0);
  expect(pdf.imza).toBe('%PDF');
});
