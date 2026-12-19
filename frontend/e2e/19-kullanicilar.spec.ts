import { expect, request as pwRequest, type BrowserContext, type Page } from '@playwright/test';
import { test } from './support/fixtures';
import { cariSec } from './support/cariSec';
import { API, registerTenant, seedSession, withApi, apiJsonOk, PASSWORD, type Tenant } from './support/tenant';

let owner: Tenant;
let cariId = '';
let davetKodu = '';
const satisEmail = `satis.${Date.now().toString(36)}@example.com`;
let satisCtx: BrowserContext | undefined;
let satisPage: Page | undefined;

async function epostaDogrula(email: string): Promise<void> {
  const ctx = await pwRequest.newContext({ baseURL: API });
  try {
    const yanit = await ctx.post('/api/dev/eposta-dogrula', { data: { email } });
    expect(yanit.status()).toBe(204);
  } finally {
    await ctx.dispose();
  }
}

test.beforeAll(async () => {
  owner = await registerTenant('kullanici');
  cariId = await withApi(owner, async (api) => {
    await apiJsonOk(api, 'post', '/api/muhasebe/baslat');
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', {
      unvan: 'Yetki Test Müşterisi Ltd. Şti.',
      tip: 'musteri',
    });
    return c.id;
  });
});

test.describe.configure({ mode: 'serial' });

test('yönetici satış rolüyle davet oluşturur ve kodu modalda gösterir', async ({ page }) => {
  await seedSession(page, owner);
  await page.goto('/ayarlar/kullanicilar');
  await expect(page.getByRole('heading', { name: 'Kullanıcılar', exact: true })).toBeVisible();
  await page.getByLabel('E-posta', { exact: true }).fill(satisEmail);
  await page.getByLabel('Rol', { exact: true }).selectOption('satis');
  await page.getByRole('button', { name: 'Davet Et' }).click();

  const modal = page.getByRole('dialog', { name: 'Davet Kodu' });
  await expect(modal).toBeVisible();
  await expect(modal.getByText('Bu kod bir daha gösterilmeyecek')).toBeVisible();
  davetKodu = ((await modal.locator('.font-mono').textContent()) ?? '').trim();
  expect(davetKodu.length).toBeGreaterThanOrEqual(20);
  await expect(modal).toContainText(satisEmail);
  await modal.getByRole('button', { name: 'Kapat' }).click();
  await expect(modal).toHaveCount(0);
});

test('davet kodu yeni sekmede kabul edilir ve hesap oluşturulur', async ({ page }) => {
  const kabul = await page.context().newPage();
  await kabul.goto(`/davet-kabul?kod=${encodeURIComponent(davetKodu)}`);
  await expect(kabul.getByLabel('Davet kodu')).toHaveValue(davetKodu);
  await kabul.getByLabel('Ad Soyad').fill('Satış Personeli');
  await kabul.getByLabel('Parola').fill(PASSWORD);
  await kabul.getByRole('button', { name: 'Hesabı Oluştur' }).click();
  await expect(kabul.getByText('Hesabınız oluşturuldu')).toBeVisible();
  await expect(kabul.getByText(owner.slug)).toBeVisible();
  await kabul.close();
});

test('satış kullanıcısı taslak fatura oluşturur, fiş kaydedemez ve Kullanıcılar menüsünü görmez', async ({ browser }) => {
  await epostaDogrula(satisEmail);
  satisCtx = await browser.newContext({ baseURL: 'http://localhost:3100', viewport: { width: 1280, height: 900 } });
  satisPage = await satisCtx.newPage();
  const page = satisPage;

  await page.goto('/login');
  await page.getByLabel('Firma Kodu').fill(owner.slug);
  await page.getByLabel('E-posta').fill(satisEmail);
  await page.getByLabel('Şifre', { exact: true }).fill(PASSWORD);
  const meYaniti = page.waitForResponse((r) => r.url().includes('/api/auth/me'));
  await page.getByRole('button', { name: 'Giriş Yap' }).click();
  await expect(page).toHaveURL(/\/panel$/);
  await meYaniti;
  await page.getByRole('button', { name: 'Satış & Alış' }).click();
  await expect(page.getByRole('link', { name: 'Cariler' })).toBeVisible();
  const ayarlar = page.getByRole('button', { name: 'Ayarlar' });
  if (await ayarlar.count()) await ayarlar.click();
  await expect(page.getByRole('link', { name: 'Kullanıcılar', exact: true })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Müşavirler', exact: true })).toHaveCount(0);

  await page.goto('/ayarlar/kullanicilar');
  await expect(page.getByText('Bu işlem için yetkiniz yok')).toBeVisible();

  await page.goto('/fatura/yeni?tip=satis');
  await expect(page.getByRole('heading', { name: 'Yeni Satış Faturası' })).toBeVisible();
  await expect(page.getByLabel('Cari', { exact: true })).toBeVisible();
  await cariSec(page, page.getByLabel('Cari', { exact: true }), { id: cariId, unvan: 'Yetki Test Müşterisi Ltd. Şti.' });
  await page.getByLabel('Miktar').first().fill('2');
  await page.getByLabel('Birim fiyat').first().fill('100');
  await page.getByLabel('KDV oranı').first().selectOption('20');
  await page.getByRole('button', { name: 'Taslak Kaydet' }).click();
  await expect(page).toHaveURL(/\/fatura\/[0-9a-f-]{36}$/);

  await page.goto('/muhasebe/fis/yeni');
  await expect(page.getByRole('heading', { name: 'Yeni Manuel Fiş' })).toBeVisible();
  await page.locator('#s-hesap-0').selectOption('100');
  await page.locator('#s-borc-0').fill('100,00');
  await page.locator('#s-hesap-1').selectOption('600');
  await page.locator('#s-alacak-1').fill('100,00');
  await page.locator('#f-aciklama').fill('Satış yetkisiyle fiş denemesi');
  await page.getByRole('button', { name: 'Kaydet', exact: true }).click();
  await expect(page.getByText('Bu işlem için yetkiniz yok')).toBeVisible();
  await expect(page).toHaveURL(/\/muhasebe\/fis\/yeni$/);
});

test('yönetici satış kullanıcısını pasifleştirir', async ({ page }) => {
  await seedSession(page, owner);
  await page.goto('/ayarlar/kullanicilar');
  const satir = page.getByRole('row', { name: new RegExp(satisEmail) });
  await expect(satir).toBeVisible();
  await expect(satir.getByRole('combobox')).toHaveValue('satis');
  await expect(satir).toContainText('Aktif');
  await satir.getByRole('button', { name: 'Pasifleştir', exact: true }).click();
  await satir.getByRole('button', { name: 'Evet, pasifleştir' }).click();
  await expect(page.getByRole('status')).toContainText('Kullanıcı pasifleştirildi');
  await expect(satir).toContainText('Pasif');
});

test('pasifleştirilen satış kullanıcısı bir sonraki istekte giriş sayfasına düşer', async () => {
  if (!satisPage || !satisCtx) throw new Error('satış oturumu test 3 içinde açılmalı');
  await satisPage.goto('/fatura');
  await expect(satisPage).toHaveURL(/\/login$/);
  await expect(satisPage.getByLabel('Firma Kodu')).toBeVisible();

  await satisPage.getByLabel('Firma Kodu').fill(owner.slug);
  await satisPage.getByLabel('E-posta').fill(satisEmail);
  await satisPage.getByLabel('Şifre', { exact: true }).fill(PASSWORD);
  await satisPage.getByRole('button', { name: 'Giriş Yap' }).click();
  await expect(satisPage.getByText('Invalid credentials')).toBeVisible();
  await satisCtx.close();
});
