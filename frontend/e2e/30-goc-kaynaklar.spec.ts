import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

let tenant: Tenant;

const PARASUT_CSV = [
  'Paraşüt Cari Hesap Listesi;;;;',
  'Oluşturma Tarihi: 01.01.2026;;;;',
  '',
  'Ticari Unvan;Vergi Kimlik No;Vergi Dairesi;Cari Tipi;E-posta',
  'E2E Çelik Ltd.;1234567890;Kadıköy;Müşteri;info@celik.com.tr',
  'E2E Dökmeci Ltd.;9876543217;Beşiktaş;Tedarikçi;omer@ornek.com',
  '',
].join('\n');

const BILINMEYEN_BASLIK_CSV = [
  'Kod;Malzeme Adı;Birim',
  'M-001;Çay Bardağı;adet',
  '',
].join('\n');

function csvDosyasi(ad: string, icerik: string) {
  return { name: ad, mimeType: 'text/csv', buffer: Buffer.from(icerik, 'utf-8') };
}

test.beforeAll(async () => {
  tenant = await registerTenant('goc');
});

test('parasut dosyası otomatik tespit edilir, önizlenir ve içe aktarılır', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/goc');
  await expect(page.locator('#goc-profil option[value="parasut"]')).toHaveCount(1);

  await page.locator('#goc-dosya').setInputFiles(csvDosyasi('parasut.csv', PARASUT_CSV));
  await page.getByRole('button', { name: 'Ön İzle' }).click();

  await expect(page.getByText(/Kaynak: Paraşüt \(otomatik tespit\)/)).toBeVisible();
  await expect(page.getByText(/Başlık satırı:\s*4/)).toBeVisible();
  await expect(page.getByText('Doğrulanamadı', { exact: false }).first()).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Sütun Eşleme' })).toBeVisible();

  await expect(page.getByLabel('Ticari Unvan hedef alan')).toHaveValue('unvan');
  await expect(page.getByRole('button', { name: 'Eşlemeyi Yeniden Kontrol Et' })).toBeDisabled();

  await page.getByRole('checkbox', { name: /Ön izlemeyi gözden geçirdim/ }).check();
  await page.getByRole('button', { name: 'İçe Aktar', exact: true }).click();

  await expect(page.getByRole('heading', { name: 'İçe Aktarma Başarılı' })).toBeVisible();
  await expect(page.getByText('Yazılan', { exact: true })).toBeVisible();

  const cariler = await withApi(tenant, (api) => apiJsonOk<Array<{ vergi_no: string; tip: string }>>(api, 'get', '/api/cari'));
  const celik = cariler.find((c) => c.vergi_no === '1234567890');
  expect(celik?.tip).toBe('musteri');
});

test('mükerrer kayıt satır bazında güncelleme olarak seçilebilir', async ({ page }) => {
  await withApi(tenant, (api) =>
    apiJsonOk(api, 'post', '/api/cari', { unvan: 'Eski Unvan', vergi_no: '1111111114', tip: 'musteri' }),
  );
  await seedSession(page, tenant);
  await page.goto('/goc');
  await expect(page.locator('#goc-profil option[value="parasut"]')).toHaveCount(1);

  const csv = 'Ünvan;Vergi No;Tip\nE2E Yeni Unvan;1111111114;musteri\n';
  await page.locator('#goc-dosya').setInputFiles(csvDosyasi('mukerrer.csv', csv));
  await page.getByRole('button', { name: 'Ön İzle' }).click();

  await expect(page.getByRole('heading', { name: 'Mükerrer Kayıtlar' })).toBeVisible();
  const karar = page.getByLabel('Satır 2 mükerrer kararı');
  await expect(karar).toHaveValue('varsayilan');
  await karar.selectOption('guncelle');

  await page.getByRole('checkbox', { name: /Ön izlemeyi gözden geçirdim/ }).check();
  await page.getByRole('button', { name: 'İçe Aktar', exact: true }).click();

  await expect(page.getByRole('heading', { name: 'İçe Aktarma Başarılı' })).toBeVisible();
  const cariler = await withApi(tenant, (api) =>
    apiJsonOk<Array<{ vergi_no: string; unvan: string }>>(api, 'get', '/api/cari'),
  );
  expect(cariler.find((c) => c.vergi_no === '1111111114')?.unvan).toBe('E2E Yeni Unvan');
});

test('sütun eşlemesi elle düzeltilir ve doğrulama yeniden yapılır', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/goc');
  await expect(page.locator('#goc-profil option[value="parasut"]')).toHaveCount(1);
  await page.getByRole('button', { name: 'Stoklar', exact: true }).click();

  await page.getByLabel('Kaynak Program').selectOption('genel');
  await page.locator('#goc-dosya').setInputFiles(csvDosyasi('malzeme.csv', BILINMEYEN_BASLIK_CSV));
  await page.getByRole('button', { name: 'Ön İzle' }).click();

  await expect(page.getByText('Zorunlu sütun bulunamadı', { exact: false })).toBeVisible();

  await page.getByLabel('Malzeme Adı hedef alan').selectOption('ad');
  await page.getByRole('button', { name: 'Eşlemeyi Yeniden Kontrol Et' }).click();

  await expect(page.getByText('Zorunlu sütun bulunamadı', { exact: false })).toHaveCount(0);
  await expect(page.getByText('Geçerli', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Otomatik Eşlemeye Dön' })).toBeVisible();
});
