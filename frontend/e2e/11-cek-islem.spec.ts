import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { cariSec } from './support/cariSec';
import { registerTenant, seedSession, withApi, apiJsonOk, cariBakiye, type Tenant } from './support/tenant';

let tenant: Tenant;
let bankaId: string;
let musteriId: string;
let tedarikciId: string;

interface CekYanit {
  id: string;
}

async function cekOlustur(tur: 'alinan_cek' | 'verilen_cek', no: string, tutar: string, cariId: string): Promise<string> {
  return withApi(tenant, async (api) => {
    const c = await apiJsonOk<CekYanit>(api, 'post', '/api/cek', { tur, no, vade: '2026-12-31', tutar, cari_id: cariId, kesideci: 'E2E Kesideci' });
    return c.id;
  });
}

async function hesapBakiye(id: string): Promise<number> {
  return withApi(tenant, async (api) => {
    const b = await apiJsonOk<{ bakiye: string }>(api, 'get', `/api/kasa/hesaplar/${id}/bakiye`);
    return Number(b.bakiye);
  });
}

test.beforeAll(async () => {
  tenant = await registerTenant('cekisl');
  await withApi(tenant, async (api) => {
    const h = await apiJsonOk<{ id: string }>(api, 'post', '/api/kasa/hesaplar', { ad: 'E2E Çek Bankası', tip: 'banka', para_birimi: 'TRY' });
    bankaId = h.id;
    const m = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: 'Çek İşlem Müşteri A.Ş.', tip: 'musteri' });
    musteriId = m.id;
    const t = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: 'Çek İşlem Tedarikçi Ltd. Şti.', tip: 'tedarikci' });
    tedarikciId = t.id;
  });
});

test('alınan çek tahsil edilir, kasa girişi oluşur ve hareket geçmişinde görünür', async ({ page }) => {
  const id = await cekOlustur('alinan_cek', 'E2E-TAH-1', '150', musteriId);
  const onceki = await hesapBakiye(bankaId);
  await seedSession(page, tenant);
  await page.goto(`/cek/${id}`);
  await expect(page.getByRole('heading', { level: 1 })).toContainText('E2E-TAH-1');
  await page.getByRole('button', { name: 'Tahsil Et', exact: true }).click();
  const onay = page.getByRole('alertdialog', { name: 'Tahsil Et onayı' });
  await expect(onay).toBeVisible();
  await onay.locator('#islem-hesap').selectOption(bankaId);
  await onay.getByRole('button', { name: 'Onayla', exact: true }).click();

  await expect(page.getByText('Tahsil edildi', { exact: true }).first()).toBeVisible();
  await expect(page.getByRole('alertdialog', { name: 'Tahsil Et onayı' })).toHaveCount(0);
  await expect(page.locator('ol').filter({ hasText: 'Giriş → Portföy' })).toContainText('Portföy → Tahsil edildi');
  expect(await hesapBakiye(bankaId)).toBeCloseTo(onceki + 150, 2);

  await page.goto('/cek');
  await expect(page.getByRole('row', { name: /E2E-TAH-1/ })).toBeVisible();
});

test('alınan çek ciro edilir, çek portföyden çıkar ve cari bakiyesi tutar kadar değişir', async ({ page }) => {
  const id = await cekOlustur('alinan_cek', 'E2E-CIRO-1', '80', musteriId);
  const onceki = Number(await cariBakiye(tenant, tedarikciId));
  await seedSession(page, tenant);
  await page.goto(`/cek/${id}`);
  await page.getByRole('button', { name: 'Ciro Et', exact: true }).click();
  const onay = page.getByRole('alertdialog', { name: 'Ciro Et onayı' });
  await cariSec(page, onay.locator('#islem-cari'), { id: tedarikciId, unvan: 'Çek İşlem Tedarikçi Ltd. Şti.' });
  await onay.getByRole('button', { name: 'Onayla', exact: true }).click();

  await expect(page.getByText('Ciro edildi', { exact: true }).first()).toBeVisible();
  await expect(page.getByRole('button', { name: 'Ciro Et', exact: true })).toHaveCount(0);
  expect(Number(await cariBakiye(tenant, tedarikciId)) - onceki).toBeCloseTo(80, 2);
});

test('alınan çek karşılıksız işaretlenir ve müşteri cari bakiyesi tutar kadar artar', async ({ page }) => {
  const id = await cekOlustur('alinan_cek', 'E2E-KARS-1', '60', musteriId);
  const onceki = Number(await cariBakiye(tenant, musteriId));
  await seedSession(page, tenant);
  await page.goto(`/cek/${id}`);
  await page.getByRole('button', { name: 'Karşılıksız', exact: true }).click();
  const onay = page.getByRole('alertdialog', { name: 'Karşılıksız onayı' });
  await expect(onay).toBeVisible();
  await onay.getByRole('button', { name: 'Onayla', exact: true }).click();

  await expect(page.getByText('Karşılıksız', { exact: true }).first()).toBeVisible();
  expect(Number(await cariBakiye(tenant, musteriId))).toBeCloseTo(onceki + 60, 2);
});

test('portföydeki alınan çek iptal edilir ve durumu İptal olur', async ({ page }) => {
  const id = await cekOlustur('alinan_cek', 'E2E-IPT-1', '30', musteriId);
  await seedSession(page, tenant);
  await page.goto(`/cek/${id}`);
  await page.getByRole('button', { name: 'İptal', exact: true }).click();
  await page.getByRole('alertdialog', { name: 'İptal onayı' }).getByRole('button', { name: 'Onayla', exact: true }).click();
  await expect(page.getByText('İptal', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('Bu durumda uygulanabilir işlem yok.')).toBeVisible();
});

test('verilen çek ödenir, banka hesabından çıkış yazılır ve durum Ödendi olur', async ({ page }) => {
  const id = await cekOlustur('verilen_cek', 'E2E-VER-1', '200', tedarikciId);
  const onceki = await hesapBakiye(bankaId);
  await seedSession(page, tenant);
  await page.goto(`/cek/${id}`);
  await expect(page.getByRole('heading', { level: 1 })).toContainText('E2E-VER-1');
  await page.getByRole('button', { name: 'Öde', exact: true }).click();
  const onay = page.getByRole('alertdialog', { name: 'Öde onayı' });
  await onay.locator('#islem-hesap').selectOption(bankaId);
  await onay.getByRole('button', { name: 'Onayla', exact: true }).click();

  await expect(page.getByText('Ödendi', { exact: true }).first()).toBeVisible();
  expect(await hesapBakiye(bankaId)).toBeCloseTo(onceki - 200, 2);
});
