import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';
import { butonIleIndir } from './support/download';

let tenant: Tenant;
const YIL = String(new Date().getFullYear());
const AY = String(new Date().getMonth() + 1);

test.beforeAll(async () => {
  tenant = await registerTenant('muhtasar');
  await withApi(tenant, async (api) => {
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', {
      unvan: 'Muhtasar Testi Serbest Meslek',
      vergi_no: '10000000146',
      ad: 'Muhtasar',
      soyad: 'Testi',
      tip: 'tedarikci',
    });
    const f = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'alis',
      cari_id: c.id,
      satirlar: [{ miktar: '1', birim_fiyat: '1000', kdv_orani: 20, stopaj_turu: 'serbest_meslek' }],
    });
    await apiJsonOk(api, 'post', `/api/fatura/${f.id}/onayla`);
  });
});

test('faturalı stopaj özeti görünür ve dosyalar indirilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/muhasebe/muhtasar');
  await expect(page.getByRole('heading', { name: 'Muhtasar ve Prim Hizmet Hazırlık' })).toBeVisible();
  await page.getByLabel('Yıl').fill(YIL);
  await page.locator('select[name="ay"]').selectOption(AY);
  await page.getByRole('button', { name: 'Raporu getir', exact: true }).click();

  await expect(page.getByText('Serbest meslek kazancı').first()).toBeVisible();
  await expect(page.getByText('GVK 94/2-b').first()).toBeVisible();
  await expect(page.getByText('200,00', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('Toplam kesilen vergi')).toBeVisible();

  const excel = await butonIleIndir(page, page.getByRole('button', { name: 'Excel indir', exact: true }));
  expect(excel.boyut).toBeGreaterThan(0);
  expect(excel.imza).toBe('PK\u0003\u0004');
  const pdf = await butonIleIndir(page, page.getByRole('button', { name: 'PDF indir', exact: true }));
  expect(pdf.boyut).toBeGreaterThan(0);
  expect(pdf.imza).toBe('%PDF');
});
