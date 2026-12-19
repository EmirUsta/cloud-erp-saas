import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, type Tenant } from './support/tenant';

let tenant: Tenant;

test.beforeAll(async () => {
  tenant = await registerTenant('cari');
});

test('Türkçe karakterli ünvanlı cari eklenir ve listede görünür', async ({ page }) => {
  const unvan = 'Çağlar Gıda Ürünleri İhracat ve Tic. A.Ş. Şükrü Öztürk';
  await seedSession(page, tenant);
  await page.goto('/cariler');
  await expect(page.getByRole('heading', { name: 'Cariler' })).toBeVisible();
  await expect(page.getByText('Henüz cari eklenmemiş')).toBeVisible();

  await page.getByLabel('Unvan').fill(unvan);
  await page.getByLabel('Vergi No').fill('1234567890');
  await page.getByLabel('Tip').selectOption('musteri');
  await page.getByLabel('İl', { exact: true }).fill('İzmir');
  await page.getByRole('button', { name: 'Ekle', exact: true }).click();

  const satir = page.getByRole('row', { name: new RegExp(unvan.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')) });
  await expect(satir).toBeVisible();
  await expect(satir.getByRole('cell', { name: '1234567890' })).toBeVisible();
  await expect(satir.getByRole('cell', { name: 'İzmir' })).toBeVisible();
  await expect(satir.getByRole('cell', { name: 'Müşteri' })).toBeVisible();
  await expect(page.getByLabel('Unvan')).toHaveValue('');
});

test('boş ünvanla Ekle gönderilmez ve listeye kayıt düşmez', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/cariler');
  await expect(page.getByText('Cariler yükleniyor...')).toHaveCount(0);
  const listedeki = await page.getByRole('row').count();
  await page.getByRole('button', { name: 'Ekle', exact: true }).click();
  await expect(page).toHaveURL(/\/cariler$/);
  await expect(page.getByLabel('Unvan')).toBeFocused();
  await expect(page.getByRole('row')).toHaveCount(listedeki);
});

test('yalnızca boşluktan oluşan ünvan kayda alınmaz', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/cariler');
  await page.getByLabel('Unvan').fill('   ');
  await page.getByRole('button', { name: 'Ekle', exact: true }).click();
  await expect(page.getByText('Unvan gereklidir')).toBeVisible();
  const cariler = await page.evaluate(async (access) => {
    const r = await fetch('http://localhost:8002/api/cari', {
      headers: { Authorization: `Bearer ${access}` },
    });
    return (await r.json()) as { unvan: string }[];
  }, tenant.access);
  expect(cariler.filter((c) => c.unvan.trim() === '')).toEqual([]);
});

test('tedarikçi tipi seçilip eklenebilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/cariler');
  await page.getByLabel('Unvan').fill('Öncü Metal Sanayi Ltd. Şti.');
  await page.getByLabel('Tip').selectOption('tedarikci');
  await page.getByRole('button', { name: 'Ekle', exact: true }).click();
  const satir = page.getByRole('row', { name: /Öncü Metal/ });
  await expect(satir.getByRole('cell', { name: 'Tedarikçi' })).toBeVisible();
});

test('geçerli TCKN ile ad ve soyadlı cari eklenir', async ({ page }) => {
  const unvan = 'E2E TCKN Müşteri';
  await seedSession(page, tenant);
  await page.goto('/cariler');

  await page.getByLabel('Unvan').fill(unvan);
  await page.getByLabel('Vergi No').fill('10000000146');
  await page.getByLabel('Ad', { exact: true }).fill('Ayşe');
  await page.getByLabel('Soyad', { exact: true }).fill('Kaya');
  await page.getByRole('button', { name: 'Ekle', exact: true }).click();

  const satir = page.getByRole('row', { name: /E2E TCKN Müşteri/ });
  await expect(satir).toBeVisible();
  await expect(satir.getByRole('cell', { name: '10000000146' })).toBeVisible();
});

test('TCKN 11 haneye ulaşınca Ad ve Soyad görünür ve geçersiz TCKN istemcide reddedilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/cariler');
  await expect(page.getByText('Cariler yükleniyor...')).toHaveCount(0);
  const listedeki = await page.getByRole('row').count();

  await expect(page.getByLabel('Ad', { exact: true })).toHaveCount(0);
  await page.getByLabel('Unvan').fill('E2E Geçersiz TCKN');
  await page.getByLabel('Vergi No').fill('12345678901');
  await expect(page.getByLabel('Ad', { exact: true })).toBeVisible();
  await expect(page.getByLabel('Soyad', { exact: true })).toBeVisible();

  await page.getByLabel('Ad', { exact: true }).fill('Ali');
  await page.getByLabel('Soyad', { exact: true }).fill('Veli');
  await page.getByRole('button', { name: 'Ekle', exact: true }).click();
  await expect(page.getByText('Geçersiz TCKN')).toBeVisible();
  await expect(page.getByRole('row')).toHaveCount(listedeki);
});

test('TCKN için ad ve soyad zorunluluğu form altında gösterilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/cariler');

  await page.getByLabel('Unvan').fill('E2E Adsız TCKN');
  await page.getByLabel('Vergi No').fill('10000000146');
  await expect(page.getByText('TCKN ile kayıtlı carilerde ad ve soyad zorunludur')).toBeVisible();
});

test('algoritmaya uymayan VKN için istemci hata mesajı gösterilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/cariler');

  await page.getByLabel('Unvan').fill('E2E Geçersiz VKN');
  await page.getByLabel('Vergi No').fill('1111111111');
  await expect(page.getByText('Geçersiz VKN (vergi kimlik numarası)')).toBeVisible();
  await page.getByRole('button', { name: 'Ekle', exact: true }).click();
  await expect(page.getByRole('row', { name: /E2E Geçersiz VKN/ })).toHaveCount(0);
});
