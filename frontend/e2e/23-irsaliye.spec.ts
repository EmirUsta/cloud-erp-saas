import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { cariSec } from './support/cariSec';
import { registerTenant, seedSession, withApi, apiJsonOk, cariBakiye, type Tenant } from './support/tenant';

const CARI_UNVAN = 'İrsaliye Testi Ticaret Ltd. Şti.';
const URUN_AD = 'İrsaliye Testi Ürünü';

interface Kurulum {
  tenant: Tenant;
  cariId: string;
  urunId: string;
}

async function kurulum(label: string): Promise<Kurulum> {
  const tenant = await registerTenant(label);
  const ids = await withApi(tenant, async (api) => {
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: CARI_UNVAN, tip: 'musteri' });
    const u = await apiJsonOk<{ id: string }>(api, 'post', '/api/stok', {
      kod: 'IRS-P1',
      ad: URUN_AD,
      birim: 'adet',
      kdv_orani: 20,
      alis_fiyati: '5',
      satis_fiyati: '100',
    });
    await apiJsonOk(api, 'post', '/api/stok/duzeltme', { urun_id: u.id, miktar: '10' });
    return { cariId: c.id, urunId: u.id };
  });
  return { tenant, ...ids };
}

async function stokBakiye(t: Tenant, urunId: string): Promise<number> {
  return withApi(t, async (api) => {
    const b = await apiJsonOk<{ bakiye: string }>(api, 'get', `/api/stok/${urunId}/bakiye`);
    return Number(b.bakiye);
  });
}

test('satış irsaliyesi onaylanınca stok düşer, faturaya dönüşür ve fatura onayında stok tekrar düşmez', async ({ page }) => {
  const { tenant, cariId, urunId } = await kurulum('irsaliye');
  await seedSession(page, tenant);

  await page.goto('/irsaliye/yeni?tip=satis');
  await expect(page.getByRole('heading', { name: 'Yeni Satış İrsaliyesi' })).toBeVisible();
  await cariSec(page, page.getByLabel('Cari', { exact: true }), { id: cariId, unvan: CARI_UNVAN });
  await page.getByLabel('Ürün').first().selectOption(urunId);
  await page.getByLabel('Miktar').first().fill('4');
  await page.getByLabel('Birim fiyat').first().fill('100');
  await page.getByRole('button', { name: 'Taslak Kaydet' }).click();

  await expect(page).toHaveURL(/\/irsaliye\/[0-9a-f-]{36}$/);
  const irsaliyeId = new URL(page.url()).pathname.split('/').pop() ?? '';
  await expect(page.getByText('Taslak', { exact: true }).first()).toBeVisible();
  expect(await stokBakiye(tenant, urunId)).toBe(10);

  await page.getByRole('button', { name: 'Onayla', exact: true }).click();
  await page.getByRole('group', { name: 'Onay' }).getByRole('button', { name: 'Evet, onayla' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText(/IRS\d{4}\d+/);
  await expect(page.getByText('Onaylı', { exact: true }).first()).toBeVisible();
  expect(await stokBakiye(tenant, urunId)).toBe(6);

  await page.getByRole('button', { name: 'Faturaya dönüştür' }).click();
  await page.getByRole('group', { name: 'Onay' }).getByRole('button', { name: 'Evet, faturaya dönüştür' }).click();

  await expect(page).toHaveURL(/\/fatura\/[0-9a-f-]{36}$/);
  await expect(page.getByText('Taslak', { exact: true }).first()).toBeVisible();
  expect(await stokBakiye(tenant, urunId)).toBe(6);

  await page.getByRole('button', { name: 'Onayla', exact: true }).click();
  await page.getByRole('alertdialog', { name: 'Onay' }).getByRole('button', { name: 'Evet' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText(/SAT2026\S+/);
  await expect(page.getByText('Onaylı', { exact: true }).first()).toBeVisible();

  expect(await stokBakiye(tenant, urunId)).toBe(6);
  expect(Number(await cariBakiye(tenant, cariId))).toBeCloseTo(480, 2);

  const irsaliye = await withApi(tenant, (api) =>
    apiJsonOk<{ durum: string; fatura_id: string | null }>(api, 'get', `/api/irsaliye/${irsaliyeId}`),
  );
  expect(irsaliye.durum).toBe('faturalandi');
  expect(irsaliye.fatura_id).not.toBeNull();
});

test('onaylı iki irsaliye aynı cari için tek faturada birleştirilir', async ({ page }) => {
  const { tenant, cariId, urunId } = await kurulum('irsaliye-birlestir');
  await withApi(tenant, async (api) => {
    for (const miktar of ['1', '2']) {
      const irs = await apiJsonOk<{ id: string }>(api, 'post', '/api/irsaliye', {
        tip: 'satis',
        cari_id: cariId,
        satirlar: [{ urun_id: urunId, miktar, birim: 'adet', birim_fiyat: '50' }],
      });
      await apiJsonOk(api, 'post', `/api/irsaliye/${irs.id}/onayla`);
    }
  });
  await seedSession(page, tenant);

  await page.goto('/irsaliye');
  await page.getByLabel('Faturalanmamış (onaylı)').check();
  const secimler = page.getByRole('checkbox', { name: /seç$/ });
  await expect(secimler).toHaveCount(2);
  await secimler.nth(0).check();
  await secimler.nth(1).check();
  await page.getByRole('button', { name: 'Faturaya dönüştür' }).click();
  await page.getByRole('group', { name: 'Onay' }).getByRole('button', { name: 'Evet, faturaya dönüştür' }).click();

  await expect(page).toHaveURL(/\/fatura\/[0-9a-f-]{36}$/);
  const faturaId = new URL(page.url()).pathname.split('/').pop() ?? '';
  const fatura = await withApi(tenant, (api) =>
    apiJsonOk<{ satirlar: unknown[]; cari_id: string }>(api, 'get', `/api/fatura/${faturaId}`),
  );
  expect(fatura.satirlar).toHaveLength(2);
  expect(fatura.cari_id).toBe(cariId);
});
