import { expect, type Page } from '@playwright/test';
import { test } from './support/fixtures';
import { cariSec } from './support/cariSec';
import { registerTenant, seedSession, withApi, apiJsonOk, cariBakiye, type Tenant } from './support/tenant';

let tenant: Tenant;
let cariId: string;
const CARI_UNVAN = 'Ülker Mühendislik ve Tekstil San. Tic. Ltd. Şti.';

test.beforeAll(async () => {
  tenant = await registerTenant('fatura');
  cariId = await withApi(tenant, async (api) => {
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: CARI_UNVAN, tip: 'musteri' });
    return c.id;
  });
});

async function satisSatiriDoldur(page: Page, miktar: string, birimFiyat: string, kdv: string) {
  await cariSec(page, page.getByLabel('Cari', { exact: true }), { id: cariId, unvan: CARI_UNVAN });
  await page.getByLabel('Miktar').first().fill(miktar);
  await page.getByLabel('Birim fiyat').first().fill(birimFiyat);
  await page.getByLabel('KDV oranı').first().selectOption(kdv);
}

test('satış faturası taslak olarak önizlenir, onaylanır ve iptal edilince bakiye sıfırlanır', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/fatura/yeni?tip=satis');
  await expect(page.getByRole('heading', { name: 'Yeni Satış Faturası' })).toBeVisible();

  await satisSatiriDoldur(page, '3', '100', '20');
  await page.getByLabel('Açıklama').fill('Çift taraflı test faturası');
  const toplam = page.getByRole('region', { name: 'Özet' });
  await expect(toplam.getByText('Matrah:')).toContainText('300,00');
  await expect(toplam.getByText('KDV:')).toContainText('60,00');
  await expect(toplam).toContainText('Genel Toplam: 360,00');

  await page.getByRole('button', { name: 'Taslak Kaydet' }).click();
  await expect(page).toHaveURL(/\/fatura\/[0-9a-f-]{36}$/);
  await expect(page.getByText('Taslak', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('Genel Toplam', { exact: false }).first()).toBeVisible();

  expect(await cariBakiye(tenant, cariId)).toMatch(/^0(\.0+)?$/);

  await page.getByRole('button', { name: 'Onayla', exact: true }).click();
  const onay = page.getByRole('alertdialog', { name: 'Onay' });
  await expect(onay).toBeVisible();
  await onay.getByRole('button', { name: 'Evet' }).click();

  const baslik = page.getByRole('heading', { level: 1 });
  await expect(baslik).toContainText(/SAT2026\S+/);
  const no = (await baslik.textContent())?.match(/SAT2026\S+/)?.[0] ?? '';
  expect(no).toMatch(/^SAT2026\S+$/);
  await expect(page.getByText('Onaylı', { exact: true }).first()).toBeVisible();

  expect(Number(await cariBakiye(tenant, cariId))).toBeCloseTo(360, 2);

  await page.getByRole('button', { name: 'İptal Et' }).click();
  await page.getByRole('alertdialog', { name: 'Onay' }).getByRole('button', { name: 'Evet' }).click();
  await expect(page.getByText('İptal', { exact: true }).first()).toBeVisible();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('SAT2026');

  expect(Number(await cariBakiye(tenant, cariId))).toBeCloseTo(0, 2);
});

test('tevkifatlı satış faturası önizlemesinde tevkifat düşülmüş genel toplam gösterilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/fatura/yeni?tip=satis');
  await satisSatiriDoldur(page, '2', '100', '20');
  await page.getByLabel('Tevkifat aç').check();
  await page.getByLabel('Tevkifat Pay', { exact: true }).fill('5');
  await page.getByLabel('Tevkifat Payda', { exact: true }).fill('10');

  const toplam = page.getByRole('region', { name: 'Özet' });
  await expect(toplam.getByText('Matrah:')).toContainText('200,00');
  await expect(toplam.getByText('KDV:')).toContainText('40,00');
  await expect(toplam.getByText('Tevkifat:')).toContainText('-20,00');
  await expect(toplam).toContainText('Genel Toplam: 220,00');
});
