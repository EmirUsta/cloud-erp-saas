import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { PASSWORD, apiJsonOk, registerTenant, seedSession, withApi, type Tenant } from './support/tenant';

let tenant: Tenant;
let cariId: string;
const TCKN = '10000000146';
const UNVAN = 'KVKK Müşteri Ayşe';

test.beforeAll(async () => {
  tenant = await registerTenant('kvkk');
  await withApi(tenant, async (api) => {
    const cari = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', {
      unvan: UNVAN,
      vergi_no: TCKN,
      ad: 'Ayşe',
      soyad: 'Kaya',
      tip: 'musteri',
      telefon: '05321234567',
      email: 'kvkk-musteri@example.com',
      adres: 'Kadıköy / İstanbul',
    });
    cariId = cari.id;
  });
});

test('KVKK sayfası TCKN ile sorgu sonucunu gösterir ve indirme düğmelerini sunar', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/kvkk');

  await expect(page.getByRole('heading', { name: 'KVKK', exact: true })).toBeVisible();
  await page.getByLabel('TCKN (11 hane)').fill(TCKN);
  await page.getByRole('button', { name: 'Sorgula' }).click();

  await expect(page.getByText(UNVAN)).toBeVisible();
  await expect(page.getByRole('button', { name: 'JSON indir' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Excel indir' })).toBeVisible();
});

test('aydınlatma metni varsayılan taslak uyarısı ile gelir ve envanter listelenir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/kvkk');

  await expect(page.getByText('Bu metin varsayılan taslaktır')).toBeVisible();
  await expect(page.getByRole('cell', { name: 'pazaryeri', exact: true })).toBeVisible();
});

test('cari detayından anonimleştirme parola onayı ile yapılır', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto(`/cariler/${cariId}`);

  await page.getByRole('button', { name: 'Kişisel verileri anonimleştir' }).click();
  await page.getByLabel('Onay için parolanızı girin').fill(PASSWORD);
  await page.getByRole('button', { name: 'Evet, anonimleştir' }).click();

  await expect(page.getByRole('status')).toContainText('Kişisel veriler anonimleştirildi');
  await expect(page.getByText(UNVAN)).toHaveCount(0);

  await page.goto('/kvkk');
  await expect(page.getByText(/Anonim Kişi #/).first()).toBeVisible();
});
