import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { cariSec } from './support/cariSec';
import { registerTenant, seedSession, withApi, apiJsonOk, cariBakiye, type Tenant } from './support/tenant';

let tenant: Tenant;
let cariId: string;
const CEK_NO = 'CEK-E2E-7781';

test.beforeAll(async () => {
  tenant = await registerTenant('cek');
  cariId = await withApi(tenant, async (api) => {
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: 'Çiçek & Hediye Kırtasiye Ltd.', tip: 'musteri' });
    const f = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: c.id,
      satirlar: [{ miktar: '3', birim_fiyat: '100', kdv_orani: 20 }],
    });
    await apiJsonOk(api, 'post', `/api/fatura/${f.id}/onayla`);
    return c.id;
  });
});

test('alınan çek girişi yapılır, cari bakiyesi düşer ve detayda hareket görünür', async ({ page }) => {
  expect(Number(await cariBakiye(tenant, cariId))).toBeCloseTo(360, 2);

  await seedSession(page, tenant);
  await page.goto('/cek/yeni?tur=alinan_cek');
  await expect(page.getByRole('heading', { name: 'Yeni Alınan Çek' })).toBeVisible();
  await page.locator('#c-no').fill(CEK_NO);
  await page.locator('#c-banka').fill('Garanti BBVA');
  await page.locator('#c-sube').fill('Kadıköy');
  await page.locator('#c-hesap').fill('TR12 0006 2000 0000 1234 5678 90');
  await page.locator('#c-kesideci').fill('Ahmet Şükrü Işık');
  await page.locator('#c-vade').fill('2026-12-31');
  await page.locator('#c-tutar').fill('100,00');
  await cariSec(page, page.locator('#c-cari'), { id: cariId, unvan: 'Çiçek & Hediye Kırtasiye Ltd.' });
  await page.getByRole('button', { name: 'Kaydet', exact: true }).click();

  await expect(page).toHaveURL(/\/cek\/[0-9a-f-]{36}$/);
  await expect(page.getByRole('heading', { level: 1 })).toContainText(CEK_NO);
  await expect(page.getByText('Portföy', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('Giriş → Portföy')).toBeVisible();

  expect(Number(await cariBakiye(tenant, cariId))).toBeCloseTo(260, 2);

  await page.goto('/cek');
  await expect(page.getByRole('row', { name: new RegExp(CEK_NO) })).toBeVisible();
});

test('çek formunda cari seçilmeden kayıt yapılamaz', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/cek/yeni?tur=alinan_cek');
  await page.locator('#c-no').fill('CEK-E2E-SIZ');
  await page.locator('#c-vade').fill('2026-12-31');
  await page.locator('#c-tutar').fill('50,00');
  await page.getByRole('button', { name: 'Kaydet', exact: true }).click();
  await expect(page.locator('#c-cari')).toHaveJSProperty('validity.valueMissing', true);
  await expect(page).toHaveURL(/\/cek\/yeni/);
  await expect(page.getByRole('heading', { name: 'Yeni Alınan Çek' })).toBeVisible();
});
