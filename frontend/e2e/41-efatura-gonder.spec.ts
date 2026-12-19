import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { apiJsonOk, registerTenant, seedSession, withApi, type Tenant } from './support/tenant';

let tenant: Tenant;
let onayliId: string;
let taslakId: string;
const unvan = `EFatura Müşteri ${Date.now().toString(36)}`;

test.beforeAll(async () => {
  tenant = await registerTenant('efatura-gonder');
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

    const cari = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', {
      unvan,
      vergi_no: '1234567890',
      tip: 'musteri',
      email: `efatura-${Date.now().toString(36)}@example.com`,
    });
    const satirlar = [{ miktar: '1', birim_fiyat: '500', kdv_orani: 20, aciklama: 'Yazılım lisansı' }];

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

test('onaylı fatura e-Fatura olarak gönderilir, başarı mesajı ve e-belge durumu görünür', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto(`/fatura/${onayliId}`);
  await expect(page.getByRole('heading', { name: /Satış Faturası/ })).toBeVisible();

  const gonderDugmesi = page.getByRole('button', { name: 'e-Fatura / e-Arşiv gönder' });
  await gonderDugmesi.click();
  const onay = page.getByRole('alertdialog', { name: 'Onay' });
  await expect(onay).toContainText('e-Fatura / e-Arşiv olarak gönderilsin mi?');

  await onay.getByRole('button', { name: 'Vazgeç' }).click();
  await expect(onay).toHaveCount(0);

  await gonderDugmesi.click();
  await page.getByRole('alertdialog', { name: 'Onay' }).getByRole('button', { name: 'Evet' }).click();

  await expect(page.getByRole('status')).toContainText('e-Fatura gönderimi kuyruğa alındı');
  await expect(page.getByRole('status')).toContainText('Gönderildi', { timeout: 30_000 });

  const durum = page.locator('section', { has: page.getByRole('heading', { name: 'e-Fatura / e-Arşiv Durumu' }) });
  await expect(durum).toBeVisible();
  await expect(durum).toContainText('Gönderildi');
  await expect(durum).toContainText('mock');
  await expect(durum.getByText(/^\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}$/)).toBeVisible();
});

test('taslak faturada e-Fatura gönder düğmesi yoktur', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto(`/fatura/${taslakId}`);
  await expect(page.getByRole('heading', { name: /Satış Faturası/ })).toBeVisible();

  await expect(page.getByRole('button', { name: 'e-Fatura / e-Arşiv gönder' })).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'e-Fatura / e-Arşiv Durumu' })).toHaveCount(0);
});
