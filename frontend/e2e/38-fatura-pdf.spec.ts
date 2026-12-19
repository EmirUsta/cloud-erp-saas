import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { butonIleIndir } from './support/download';
import { apiJsonOk, registerTenant, seedSession, withApi, type Tenant } from './support/tenant';

let tenant: Tenant;
let onayliId: string;
let taslakId: string;
const alici = `pdf-alici-${Date.now().toString(36)}@example.com`;
const unvan = `PDF Müşteri ${Date.now().toString(36)}`;

test.beforeAll(async () => {
  tenant = await registerTenant('fatura-pdf');
  await withApi(tenant, async (api) => {
    const profil = await api.put('/api/efatura/firma-profili', {
      data: {
        unvan: 'Çağrı Ölçü Ticaret A.Ş.',
        vkn: '1234567890',
        vergi_dairesi: 'Kadıköy',
        adres: 'Bağdat Caddesi No: 12',
        il: 'İstanbul',
        ilce: 'Kadıköy',
      },
    });
    if (!profil.ok()) throw new Error(`firma profili: ${profil.status()}`);

    const cari = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan, tip: 'musteri', email: alici });
    const satirlar = [{ miktar: '2', birim_fiyat: '150', kdv_orani: 20, aciklama: 'Danışmanlık' }];

    const onayli = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: cari.id,
      satirlar,
    });
    await apiJsonOk(api, 'post', `/api/fatura/${onayli.id}/onayla`);
    onayliId = onayli.id;

    const taslak = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: cari.id,
      satirlar,
    });
    taslakId = taslak.id;
  });
});

test('onaylı fatura PDF olarak indirilir ve e-posta ile gönderilip geçmişte görünür', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto(`/fatura/${onayliId}`);
  await expect(page.getByRole('heading', { name: /Satış Faturası/ })).toBeVisible();

  const pdf = await butonIleIndir(page, page.getByRole('button', { name: 'PDF indir' }));
  expect(pdf.imza).toBe('%PDF');
  expect(pdf.ad).toMatch(/\.pdf$/);
  expect(pdf.boyut).toBeGreaterThan(2000);

  await page.getByRole('button', { name: 'E-posta ile gönder' }).click();
  const diyalog = page.getByRole('dialog', { name: 'E-posta ile gönder' });
  await expect(diyalog).toBeVisible();
  await expect(diyalog.getByLabel('Alıcı e-posta')).toHaveValue(alici);

  await diyalog.getByRole('button', { name: 'Gönder', exact: true }).click();
  await expect(diyalog).toHaveCount(0);
  await expect(page.getByRole('status')).toContainText(`Gönderim kuyruğa alındı: ${alici}`);

  const gecmis = page.locator('section', { has: page.getByRole('heading', { name: 'E-posta Gönderim Geçmişi' }) });
  const satir = gecmis.locator('tbody tr', { hasText: alici });
  await expect(satir).toHaveCount(1);
  await expect(satir).toContainText('Gönderildi', { timeout: 30_000 });
  await expect(satir).toContainText('.pdf');
});

test('taslak faturada PDF indirilebilir, e-posta gönderme düğmesi yoktur', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto(`/fatura/${taslakId}`);
  await expect(page.getByRole('heading', { name: /Satış Faturası/ })).toBeVisible();

  const pdf = await butonIleIndir(page, page.getByRole('button', { name: 'PDF indir' }));
  expect(pdf.imza).toBe('%PDF');
  await expect(page.getByRole('button', { name: 'E-posta ile gönder' })).toHaveCount(0);
});
