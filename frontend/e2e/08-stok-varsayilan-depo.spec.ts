import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk } from './support/tenant';

const URUN_KOD = 'VDP-E2E-03';
const URUN_ETIKET = `${URUN_KOD} - Varsayılan Depo Testi`;

test('hareket sonrası ilk oluşan varsayılan depo, sayfa yenilenmeden transfer listesinde görünür', async ({ page }) => {
  const taze = await registerTenant('vdepo');
  await withApi(taze, (api) => apiJsonOk(api, 'post', '/api/stok', { kod: URUN_KOD, ad: 'Varsayılan Depo Testi', birim: 'adet', kdv_orani: 20, alis_fiyati: '5', satis_fiyati: '9' }));
  await seedSession(page, taze);
  await page.goto('/stok');
  await page.getByRole('tab', { name: 'Ürünler', exact: true }).click();
  await page.locator('#movement-urun').selectOption({ label: URUN_ETIKET });
  await page.locator('#movement-miktar').fill('5');
  await page.getByRole('button', { name: 'Hareket Ekle' }).click();
  await expect(page.getByRole('row', { name: new RegExp(URUN_KOD) }).getByRole('cell', { name: '5', exact: true })).toBeVisible();

  await page.getByRole('tab', { name: 'Transfer', exact: true }).click();
  await expect(page.locator('#panel-transfer #transfer-kaynak option', { hasText: 'Merkez Depo' })).toHaveCount(1);
});
