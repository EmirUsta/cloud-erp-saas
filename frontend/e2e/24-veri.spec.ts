import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, PASSWORD, type Tenant } from './support/tenant';
import { butonIleIndir } from './support/download';

const IPTAL_MESAJI = 'Hesap iptal edildi; verilerinizi dışa aktarabilirsiniz';

let tenant: Tenant;

test.beforeAll(async () => {
  tenant = await registerTenant('veri');
  await withApi(tenant, async (api) => {
    await apiJsonOk(api, 'post', '/api/muhasebe/baslat');
    await apiJsonOk(api, 'post', '/api/cari', { unvan: 'Veri Testi Müşterisi A.Ş.', tip: 'musteri' });
  });
});

test.describe.configure({ mode: 'serial' });

test('tüm veri ZIP olarak indirilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/veri');
  const dugme = page.getByRole('button', { name: 'Tüm verimi indir', exact: true });
  await expect(dugme).toBeVisible();
  const zip = await butonIleIndir(page, dugme);
  expect(zip.ad).toBe('turkiye-erp-veri.zip');
  expect(zip.boyut).toBeGreaterThan(0);
  expect(zip.imza).toBe('PK\u0003\u0004');
});

test('hesap iptal edilir, yazma engellenir ve iptal geri alınır', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/veri');
  await expect(page.getByRole('heading', { name: 'Hesap iptali', exact: true })).toBeVisible();

  await page.getByLabel('Parola', { exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: 'Hesabı iptal et', exact: true }).click();
  await page.getByRole('button', { name: 'Evet, iptal et', exact: true }).click();
  await expect(page.getByText('Hesabınız iptal edildi.', { exact: true })).toBeVisible();

  const yazma = await withApi(tenant, async (api) => {
    const r = await api.post('/api/cari', { data: { unvan: 'Yazma Denemesi Ltd.', tip: 'musteri' } });
    return { durum: r.status(), govde: await r.json() };
  });
  expect(yazma.durum).toBe(403);
  expect(yazma.govde.detail).toBe(IPTAL_MESAJI);

  await page.getByRole('button', { name: 'İptali geri al', exact: true }).click();
  await expect(page.getByText(/^İptal geri alındı\./)).toBeVisible();

  const yazmaTekrar = await withApi(tenant, async (api) => {
    const r = await api.post('/api/cari', { data: { unvan: 'Yazma Denemesi Ltd.', tip: 'musteri' } });
    return r.status();
  });
  expect(yazmaTekrar).toBe(201);
});
