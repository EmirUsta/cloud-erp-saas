import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { cariSec } from './support/cariSec';
import { registerTenant, seedSession, withApi, apiJsonOk, cariBakiye, type Tenant } from './support/tenant';

let tenant: Tenant;
let musteriId: string;
let tedarikciId: string;

test.beforeAll(async () => {
  tenant = await registerTenant('kasa');
  await withApi(tenant, async (api) => {
    await apiJsonOk(api, 'post', '/api/kasa/hesaplar', { ad: 'E2E Ana Kasa', tip: 'kasa', para_birimi: 'TRY' });
    const m = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: 'Kasa Testi Müşteri Ltd. Şti.', tip: 'musteri' });
    musteriId = m.id;
    const t = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: 'Kasa Testi Tedarikçi A.Ş.', tip: 'tedarikci' });
    tedarikciId = t.id;
    const fs = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: musteriId,
      satirlar: [{ miktar: '3', birim_fiyat: '100', kdv_orani: 20 }],
    });
    await apiJsonOk(api, 'post', `/api/fatura/${fs.id}/onayla`);
    const fa = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'alis',
      cari_id: tedarikciId,
      satirlar: [{ miktar: '2', birim_fiyat: '100', kdv_orani: 20 }],
    });
    await apiJsonOk(api, 'post', `/api/fatura/${fa.id}/onayla`);
  });
});

async function kasaIdAl(): Promise<string> {
  const hesaplar = await withApi(tenant, (api) => apiJsonOk<{ id: string; ad: string }[]>(api, 'get', '/api/kasa/hesaplar'));
  const kasa = hesaplar.find((h) => h.ad === 'E2E Ana Kasa');
  if (!kasa) throw new Error('E2E Ana Kasa hesabı bulunamadı');
  return kasa.id;
}

async function hesapBakiye(hesapId: string): Promise<number> {
  return withApi(tenant, async (api) => {
    const b = await apiJsonOk<{ bakiye: string }>(api, 'get', `/api/kasa/hesaplar/${hesapId}/bakiye`);
    return Number(b.bakiye);
  });
}

test('kasa sayfasında yeni kasa hesabı oluşturulur ve kartta görünür', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/kasa');
  await expect(page.getByText('Kasa Yönetimi', { exact: true })).toBeVisible();
  await expect(page.getByText('Veriler yükleniyor...')).toHaveCount(0);

  await page.getByRole('tab', { name: 'Hesaplar', exact: true }).click();
  await page.locator('#ad').fill('E2E UI Kasa');
  await page.getByRole('button', { name: 'Hesap Ekle', exact: true }).click();

  const kart = page.getByRole('list', { name: 'Hesap bakiyeleri' }).getByRole('listitem').filter({ hasText: 'E2E UI Kasa' }).first();
  await expect(kart.getByText('E2E UI Kasa', { exact: true })).toBeVisible();
  await expect(kart).toContainText('Kasa');
  await expect(kart).toContainText('TRY');
  await expect(page.locator('#ad')).toHaveValue('');

  const hesaplar = await withApi(tenant, (api) => apiJsonOk<{ id: string; ad: string; tip: string }[]>(api, 'get', '/api/kasa/hesaplar'));
  expect(hesaplar.find((h) => h.ad === 'E2E UI Kasa')?.tip).toBe('kasa');
});

test('banka tipinde hesap IBAN ile oluşturulur', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/kasa');
  await page.getByRole('tab', { name: 'Hesaplar', exact: true }).click();
  await page.locator('#ad').fill('E2E Vadesiz Hesap');
  await page.locator('#tip').selectOption('banka');
  await page.locator('#iban').fill('TR330006100519786457841326');
  await page.getByRole('button', { name: 'Hesap Ekle', exact: true }).click();

  const kart = page.getByRole('list', { name: 'Hesap bakiyeleri' }).getByRole('listitem').filter({ hasText: 'E2E Vadesiz Hesap' }).first();
  await expect(kart.getByText('E2E Vadesiz Hesap', { exact: true })).toBeVisible();
  await expect(kart).toContainText('Banka');
  await expect(kart).toContainText('IBAN: TR330006100519786457841326');
});

test('cariden tahsilat girilir, kasa bakiyesi artar ve cari bakiyesi düşer', async ({ page }) => {
  const cariOnce = Number(await cariBakiye(tenant, musteriId));
  expect(cariOnce).toBeCloseTo(360, 2);

  const kasaId = await kasaIdAl();
  await seedSession(page, tenant);
  await page.goto('/kasa');
  await expect(page.getByText('Veriler yükleniyor...')).toHaveCount(0);
  await page.getByRole('tab', { name: 'Tahsilat', exact: true }).click();
  await page.locator('#hesap_id').selectOption(kasaId);
  await cariSec(page, page.locator('#cari_id'), { id: musteriId, unvan: 'Kasa Testi Müşteri Ltd. Şti.' });
  await page.locator('#tutar').fill('100');
  await page.locator('#aciklama').fill('E2E tahsilat');
  await page.getByRole('button', { name: 'Tahsilat Yap', exact: true }).click();

  await expect(page.locator('#tutar')).toHaveValue('');
  await expect(page.locator('#cari_id')).toHaveValue('');
  await expect(page.getByRole('status')).toHaveText('Tahsilat kaydedildi');
  await expect(page.getByRole('list', { name: 'Hesap bakiyeleri' }).getByRole('listitem').filter({ hasText: 'E2E Ana Kasa' }).first()).toContainText('100,00 TL');

  expect(await hesapBakiye(kasaId)).toBeCloseTo(100, 2);
  expect(Number(await cariBakiye(tenant, musteriId))).toBeCloseTo(260, 2);
});

test('tedarikçiye ödeme yapılır, kasa bakiyesi düşer ve cari bakiyesi ödeme kadar kapanır', async ({ page }) => {
  const onceki = Number(await cariBakiye(tenant, tedarikciId));
  expect(onceki).toBeCloseTo(-240, 2);

  const kasaId = await kasaIdAl();
  await seedSession(page, tenant);
  await page.goto('/kasa');
  await expect(page.getByText('Veriler yükleniyor...')).toHaveCount(0);
  await page.getByRole('tab', { name: 'Ödeme', exact: true }).click();
  await page.locator('#hesap_id').selectOption(kasaId);
  await cariSec(page, page.locator('#cari_id'), { id: tedarikciId, unvan: 'Kasa Testi Tedarikçi A.Ş.' });
  await page.locator('#tutar').fill('40');
  await page.getByRole('button', { name: 'Ödeme Yap', exact: true }).click();

  await expect(page.locator('#tutar')).toHaveValue('');
  await expect(page.getByRole('status')).toHaveText('Ödeme kaydedildi');
  await expect(page.getByRole('list', { name: 'Hesap bakiyeleri' }).getByRole('listitem').filter({ hasText: 'E2E Ana Kasa' }).first()).toContainText('60,00 TL');
  expect(await hesapBakiye(kasaId)).toBeCloseTo(60, 2);
  const sonra = Number(await cariBakiye(tenant, tedarikciId));
  expect(Math.sign(sonra)).toBe(Math.sign(onceki));
  expect(sonra).toBeCloseTo(onceki + 40, 2);
});

test('tutar alanı boşken tahsilat gönderilmez ve form aynı sayfada kalır', async ({ page }) => {
  const kasaId = await kasaIdAl();
  await seedSession(page, tenant);
  await page.goto('/kasa');
  await expect(page.getByText('Veriler yükleniyor...')).toHaveCount(0);
  await page.getByRole('tab', { name: 'Tahsilat', exact: true }).click();
  await page.locator('#hesap_id').selectOption(kasaId);
  await cariSec(page, page.locator('#cari_id'), { id: musteriId, unvan: 'Kasa Testi Müşteri Ltd. Şti.' });
  await page.getByRole('button', { name: 'Tahsilat Yap', exact: true }).click();
  await expect(page.locator('#tutar')).toHaveJSProperty('validity.valueMissing', true);
  await expect(page).toHaveURL(/\/kasa$/);
  expect(await hesapBakiye(kasaId)).toBeCloseTo(60, 2);
});
