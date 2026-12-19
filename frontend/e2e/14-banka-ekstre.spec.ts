import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

let tenant: Tenant;
let bankaId: string;

const EKSTRE = Buffer.from(
  'Tarih,Açıklama,Tutar,Bakiye\n' +
    '2026-10-03,OZKAN INSAAT HAVALE,"1.250,00","6.250,00"\n' +
    '2026-10-04,Gider,-250.00,6000\n',
  'utf-8',
);

test.beforeAll(async () => {
  tenant = await registerTenant('banka');
  await withApi(tenant, async (api) => {
    const h = await apiJsonOk<{ id: string }>(api, 'post', '/api/kasa/hesaplar', { ad: 'E2E Ziraat Vadesiz', tip: 'banka', para_birimi: 'TRY' });
    bankaId = h.id;
    await apiJsonOk(api, 'post', '/api/cari', { unvan: 'Özkan İnşaat A.Ş.', vergi_no: '1234567890', tip: 'musteri' });
  });
});

test('CSV ekstre yüklenir, satırlar listelenir ve cari önerisi görünür', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/banka');
  await expect(page.getByRole('heading', { name: 'Banka Ekstresi' })).toBeVisible();
  await page.locator('#banka-hesap').selectOption(bankaId);
  await page.locator('#ekstre-dosya').setInputFiles({ name: 'ekstre-e2e.csv', mimeType: 'text/csv', buffer: EKSTRE });
  await page.getByRole('button', { name: 'Ekstreyi Yükle', exact: true }).click();

  await expect(page.getByText(/Ekstre yüklendi: 2 satır, 2 eklendi, 0 mükerrer atlandı/)).toBeVisible();
  await expect(page.getByRole('heading', { name: /Ekstre Satırları - E2E Ziraat Vadesiz/ })).toBeVisible();
  for (const b of ['Tarih', 'Açıklama', 'Tutar', 'Önerilen cari', 'Önerilen fatura', 'Güven', 'İşlem']) {
    await expect(page.getByRole('columnheader', { name: b, exact: true })).toBeVisible();
  }
  const satir = page.getByRole('row', { name: /OZKAN INSAAT HAVALE/ });
  await expect(satir.getByRole('cell', { name: 'Özkan İnşaat A.Ş.' })).toBeVisible();
  await expect(satir.getByRole('cell', { name: /%\d+/ })).toBeVisible();
});

test('önerilen satır onaylanınca banka hareketi oluşur ve bakiye artar', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/banka');
  await page.locator('#banka-hesap').selectOption(bankaId);
  await expect(page.getByRole('row', { name: /OZKAN INSAAT HAVALE/ })).toBeVisible();

  await page.getByRole('row', { name: /OZKAN INSAAT HAVALE/ }).getByRole('button', { name: 'Onayla', exact: true }).click();
  const onay = page.getByRole('alertdialog', { name: 'Satır onayı' });
  await expect(onay).toBeVisible();
  await onay.getByRole('button', { name: 'Evet, onayla', exact: true }).click();

  await expect(page.getByText('Satır onaylandı, kasa hareketi oluşturuldu.')).toBeVisible();
  const bakiye = await withApi(tenant, (api) => apiJsonOk<{ bakiye: string }>(api, 'get', `/api/kasa/hesaplar/${bankaId}/bakiye`));
  expect(Number(bakiye.bakiye)).toBeCloseTo(1250, 2);
});
