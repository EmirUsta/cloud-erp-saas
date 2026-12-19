import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { cariSec } from './support/cariSec';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

let tenant: Tenant;
let cariId: string;
let usdHesapId: string;
const bugun = new Date().toISOString().slice(0, 10);

test.beforeAll(async () => {
  tenant = await registerTenant('dvz');
  await withApi(tenant, async (api) => {
    await apiJsonOk(api, 'post', '/api/doviz/firma-kurlari', { tarih: bugun, para_birimi: 'USD', kur: '52' });
    const usd = await apiJsonOk<{ id: string }>(api, 'post', '/api/kasa/hesaplar', {
      ad: 'E2E USD Banka',
      tip: 'banka',
      para_birimi: 'USD',
    });
    usdHesapId = usd.id;
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', {
      unvan: 'Dövizli Müşteri Ltd.',
      tip: 'musteri',
    });
    cariId = c.id;
    const f = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: cariId,
      satirlar: [{ miktar: '2', birim_fiyat: '100', kdv_orani: 20 }],
      para_birimi: 'USD',
      kur: '50',
    });
    await apiJsonOk(api, 'post', `/api/fatura/${f.id}/onayla`);
  });
});

test('dövizli tahsilat elle kurla kaydedilir ve cari döviz bakiyesi görünür', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/kasa');
  await expect(page.getByText('Veriler yükleniyor...')).toHaveCount(0);

  await page.locator('#hesap_id').selectOption(usdHesapId);
  await expect(page.getByLabel(/Kur \(USD\)/)).toBeVisible();
  await cariSec(page, page.locator('#cari_id'), { id: cariId, unvan: 'Dövizli Müşteri Ltd.' });
  await page.locator('#tutar').fill('100');
  await page.locator('#kur').fill('48');
  await expect(page.getByText(/TL karşılığı: ≈ 4\.800,00 TL/)).toBeVisible();
  await page.getByRole('button', { name: 'Tahsilat Yap', exact: true }).click();
  await page.getByRole('tab', { name: 'Hareketler', exact: true }).click();

  const satir = page.getByRole('row').filter({ hasText: 'USD' }).filter({ hasText: '4.800,00' });
  await expect(satir.first()).toBeVisible();

  await page.goto(`/cariler/${cariId}`);
  await expect(page.getByText('Yükleniyor...')).toHaveCount(0);
  const kart = page.getByRole('row', { name: /USD/ }).filter({ hasText: '140,00' });
  await expect(kart.first().getByRole('cell').nth(1)).toHaveText('140,00');
  await expect(kart.first().getByRole('cell').nth(2)).toHaveText('7.200,00');
  await expect(kart.first().getByRole('cell').nth(3)).toHaveText('52,000000');
  await expect(kart.first().getByRole('cell').nth(4)).toHaveText('7.280,00');
  await expect(kart.first().getByRole('cell').nth(5)).toHaveText('80,00');

  const ekstreSatiri = page.getByRole('row').filter({ hasText: 'USD' }).filter({ hasText: '240,00' });
  await expect(ekstreSatiri.first()).toBeVisible();
  await expect(page.getByText('Kur farkı yalnızca bilgi amaçlıdır, kayıt oluşturmaz.')).toBeVisible();
});
