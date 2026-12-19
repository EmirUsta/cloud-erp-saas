import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, cariBakiye, type Tenant } from './support/tenant';
import { butonIleIndir } from './support/download';

let tenant: Tenant;
let musteriId: string;
let kasaId: string;

test.beforeAll(async () => {
  tenant = await registerTenant('ekstre');
  await withApi(tenant, async (api) => {
    const kasa = await apiJsonOk<{ id: string }>(api, 'post', '/api/kasa/hesaplar', { ad: 'E2E Ekstre Kasa', tip: 'kasa', para_birimi: 'TRY' });
    kasaId = kasa.id;
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: 'Ekstre Testi Müşteri A.Ş.', tip: 'musteri' });
    musteriId = c.id;
    const f = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: musteriId,
      satirlar: [{ miktar: '3', birim_fiyat: '100', kdv_orani: 20 }],
    });
    await apiJsonOk(api, 'post', `/api/fatura/${f.id}/onayla`);
    await apiJsonOk(api, 'post', '/api/kasa/tahsilat', {
      hesap_id: kasaId,
      cari_id: musteriId,
      tutar: '100',
      aciklama: 'E2E ekstre tahsilat',
    });
  });
});

test('cari ekstresinde fatura ve tahsilat satırları ile yürüyen bakiye görünür', async ({ page }) => {
  expect(Number(await cariBakiye(tenant, musteriId))).toBeCloseTo(260, 2);

  await seedSession(page, tenant);
  await page.goto('/cariler');
  await page.getByRole('link', { name: 'Ekstre Testi Müşteri A.Ş.', exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`/cariler/${musteriId}$`));
  await expect(page.getByRole('heading', { name: 'Cari Ekstresi' })).toBeVisible();
  await expect(page.getByText('Yükleniyor...')).toHaveCount(0);

  const satirlar = page.getByRole('row');
  const fatura = satirlar.filter({ hasText: '360,00' }).filter({ hasText: '360,00 B' });
  await expect(fatura.first()).toBeVisible();
  await expect(fatura.first().getByRole('cell').nth(2)).toHaveText('360,00');
  await expect(fatura.first().getByRole('cell').nth(4)).toHaveText('360,00 B');

  const tahsilat = satirlar.filter({ hasText: 'E2E ekstre tahsilat' });
  await expect(tahsilat).toBeVisible();
  await expect(tahsilat.getByRole('cell').nth(3)).toHaveText('100,00');
  await expect(tahsilat.getByRole('cell').nth(4)).toHaveText('260,00 B');

  const toplam = page.getByRole('row', { name: /Toplam/ });
  await expect(toplam.getByRole('cell').nth(2)).toHaveText('360,00');
  await expect(toplam.getByRole('cell').nth(3)).toHaveText('100,00');
  await expect(toplam.getByRole('cell').nth(4)).toHaveText('260,00 B');
});

test('tarih aralığı devri değiştirir ve boş aralık mesajı gösterilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto(`/cariler/${musteriId}`);
  await expect(page.getByText('Yükleniyor...')).toHaveCount(0);

  await page.getByLabel('Başlangıç').fill('2099-01-01');
  await page.getByRole('button', { name: 'Ekstreyi getir', exact: true }).click();
  await expect(page.getByText('Bu aralıkta hareket yok')).toBeVisible();
  await expect(page.getByRole('row', { name: /Devir/ }).getByRole('cell').nth(4)).toHaveText('260,00 B');

  await page.getByLabel('Başlangıç').fill('2099-02-01');
  await page.getByLabel('Bitiş').fill('2099-01-01');
  await page.getByRole('button', { name: 'Ekstreyi getir', exact: true }).click();
  await expect(page.getByText('Bitiş tarihi başlangıç tarihinden önce olamaz')).toBeVisible();
});

test('cari ekstresi Excel ve PDF olarak indirilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto(`/cariler/${musteriId}`);
  const excel = page.getByRole('button', { name: 'Excel indir', exact: true });
  await expect(excel).toBeEnabled();
  const xlsx = await butonIleIndir(page, excel);
  expect(xlsx.ad).toBe(`cari-ekstre-${musteriId}.xlsx`);
  expect(xlsx.boyut).toBeGreaterThan(0);
  expect(xlsx.imza.startsWith('PK')).toBe(true);

  const pdf = await butonIleIndir(page, page.getByRole('button', { name: 'PDF indir', exact: true }));
  expect(pdf.ad).toBe(`cari-ekstre-${musteriId}.pdf`);
  expect(pdf.boyut).toBeGreaterThan(0);
  expect(pdf.imza.startsWith('%PDF')).toBe(true);
});
