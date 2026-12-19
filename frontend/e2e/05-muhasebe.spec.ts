import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

let tenant: Tenant;
let faturaNo = '';
let manuelFisUrl = '';

test.beforeAll(async () => {
  tenant = await registerTenant('muhasebe');
  faturaNo = await withApi(tenant, async (api) => {
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: 'Muhasebe Test Müşterisi A.Ş.', tip: 'musteri' });
    const f = await apiJsonOk<{ id: string; no: string | null }>(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: c.id,
      satirlar: [{ miktar: '3', birim_fiyat: '100', kdv_orani: 20 }],
    });
    const onayli = await apiJsonOk<{ no: string }>(api, 'post', `/api/fatura/${f.id}/onayla`);
    return onayli.no;
  });
});

test.describe.configure({ mode: 'serial' });

test.describe('başlatma', () => {
test.use({ allowConsole: [/status of 404/] });

test('muhasebe başlatılır ve muhasebeleştirilmemiş fatura listede görünür', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/muhasebe');
  await expect(page.getByRole('heading', { name: 'Muhasebe', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Muhasebeyi Başlat' }).click();
  await expect(page.getByRole('tab', { name: 'Hesap Planı' })).toBeVisible();

  await page.getByRole('tab', { name: 'Muhasebeleştirilmemiş Faturalar' }).click();
  const satir = page.getByRole('row', { name: new RegExp(faturaNo) });
  await expect(satir).toBeVisible();
  await expect(satir.getByText('360,00')).toBeVisible();
  await satir.getByRole('button', { name: 'Muhasebeleştir' }).click();
  await expect(page.getByText('Muhasebeleştirilmemiş fatura bulunmuyor')).toBeVisible();
});
});

test('dengesiz manuel fişte Kaydet devre dışıdır, dengeli fiş kaydedilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/muhasebe/fis/yeni');
  await expect(page.getByRole('heading', { name: 'Yeni Manuel Fiş' })).toBeVisible();

  await page.locator('#s-hesap-0').selectOption('100');
  await page.locator('#s-borc-0').fill('150,00');
  await page.locator('#s-hesap-1').selectOption('600');
  await page.locator('#s-alacak-1').fill('100,00');
  const kaydet = page.getByRole('button', { name: 'Kaydet', exact: true });
  await expect(kaydet).toBeDisabled();
  await expect(page.getByText('(borç fazla)')).toBeVisible();

  await page.locator('#s-borc-0').fill('100,00');
  await expect(page.getByText('Tamam')).toHaveCount(2);
  await expect(kaydet).toBeEnabled();
  await page.locator('#f-aciklama').fill('E2E manuel tahsilat fişi');
  await kaydet.click();
  await expect(page).toHaveURL(/\/muhasebe\/fis\/[0-9a-f-]{36}$/);
  await expect(page.getByText('E2E manuel tahsilat fişi').first()).toBeVisible();
  manuelFisUrl = page.url();
});

test('fişin ters kaydı oluşturulur ve mizan dengede kalır', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto(manuelFisUrl);
  await expect(page.getByText('E2E manuel tahsilat fişi').first()).toBeVisible();

  await page.getByRole('button', { name: 'Ters Fiş', exact: true }).click();
  await page.getByRole('button', { name: 'Ters Fişi Oluştur' }).click();
  await expect(page).toHaveURL(/\/muhasebe\/fis\/[0-9a-f-]{36}$/);
  await expect(page).not.toHaveURL(manuelFisUrl);

  await page.goto('/muhasebe/rapor/mizan');
  await page.getByRole('button', { name: 'Raporu getir' }).click();
  await expect(page.getByText('Mizan dengede')).toBeVisible();
  await expect(page.getByText('Mizan dengesiz')).toHaveCount(0);
});
