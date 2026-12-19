import { expect, type Page } from '@playwright/test';
import { test } from './support/fixtures';
import { cariSec } from './support/cariSec';
import { tutarYaz } from './support/akis';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

interface TeklifYaniti {
  durum: string;
  genel_toplam: string;
  fatura_id: string | null;
  satirlar: { toplam: string }[];
}

const CARI_UNVAN = 'Öztürk Elektrik Tesisat Ltd. Şti.';
const ARMATUR = { aciklama: 'LED Tavan Armatürü 18 W', miktar: '2', birim: 'Adet', fiyat: '129,50', kdv: '20' };
const KABLO = { aciklama: 'NYM 3x2,5 mm² Kablo', miktar: '100', birim: 'Metre', fiyat: '24,50', iskonto: '10', kdv: '20' };
const GENEL_TOPLAM_TL = '2.956,80';
const GENEL_TOPLAM_DB = '2956.80';
const TEKLIF_ID_DESEN = /\/teklif\/([0-9a-f-]{36})$/;

let tenant: Tenant;
let cariId: string;

test.beforeAll(async () => {
  tenant = await registerTenant('teklif');
  cariId = await withApi(tenant, async (api) => {
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: CARI_UNVAN, tip: 'musteri' });
    return c.id;
  });
});

function teklifIdUrldenAl(url: string): string {
  return TEKLIF_ID_DESEN.exec(url)?.[1] ?? '';
}

function ikiHaneTutar(metin: string): string {
  const [tam = '', kesir = ''] = metin.split('.');
  const iki = kesir.padEnd(2, '0');
  return /^0*$/.test(iki.slice(2)) ? `${tam}.${iki.slice(0, 2)}` : metin;
}

async function teklifiGetir(id: string): Promise<TeklifYaniti> {
  return withApi(tenant, (api) => apiJsonOk<TeklifYaniti>(api, 'get', `/api/teklif/${id}`));
}

async function teklifSatirlariniDoldur(page: Page) {
  await cariSec(page, page.getByLabel('Cari', { exact: true }), { id: cariId, unvan: CARI_UNVAN });

  const satir1 = page.getByRole('region', { name: 'Satır 1', exact: true });
  await satir1.getByLabel('Açıklama', { exact: true }).fill(ARMATUR.aciklama);
  await satir1.getByLabel('Miktar', { exact: true }).fill(ARMATUR.miktar);
  await satir1.getByLabel('Birim', { exact: true }).fill(ARMATUR.birim);
  await tutarYaz(satir1.getByLabel('Birim fiyat', { exact: true }), ARMATUR.fiyat);
  await satir1.getByLabel('KDV oranı', { exact: true }).selectOption(ARMATUR.kdv);

  await page.getByRole('button', { name: 'Satır ekle', exact: true }).click();

  const satir2 = page.getByRole('region', { name: 'Satır 2', exact: true });
  await satir2.getByLabel('Açıklama', { exact: true }).fill(KABLO.aciklama);
  await satir2.getByLabel('Miktar', { exact: true }).fill(KABLO.miktar);
  await satir2.getByLabel('Birim', { exact: true }).fill(KABLO.birim);
  await tutarYaz(satir2.getByLabel('Birim fiyat', { exact: true }), KABLO.fiyat);
  await satir2.getByLabel('İskonto (%)', { exact: true }).fill(KABLO.iskonto);
  await satir2.getByLabel('KDV oranı', { exact: true }).selectOption(KABLO.kdv);
}

test('teklif taslak olarak oluşturulur, gönderilir, kabul edilir ve faturaya dönüştürülür', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/teklif');
  await expect(page.getByRole('heading', { name: 'Teklifler', level: 1, exact: true })).toBeVisible();
  await expect(page.getByText('Henüz teklif yok', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Yeni Teklif', exact: true }).click();
  await expect(page).toHaveURL(/\/teklif\/yeni$/);
  await expect(page.getByRole('heading', { name: 'Yeni Teklif', level: 1, exact: true })).toBeVisible();

  await teklifSatirlariniDoldur(page);
  await expect(page.getByRole('region', { name: 'Toplam', exact: true })).toContainText(`${GENEL_TOPLAM_TL} ₺`);
  await page.getByRole('button', { name: 'Taslak Kaydet', exact: true }).click();

  await expect(page).toHaveURL(TEKLIF_ID_DESEN);
  const teklifId = teklifIdUrldenAl(page.url());
  await expect(page.getByRole('heading', { level: 1 })).toContainText(/TKL\d+/);
  await expect(page.getByText('Taslak', { exact: true }).first()).toBeVisible();
  await expect(page.getByRole('table', { name: 'Teklif satırları', exact: true })).toContainText('2.646,00');
  await expect(page.getByRole('region', { name: 'Toplam', exact: true })).toContainText(`${GENEL_TOPLAM_TL} ₺`);

  const kaydedilen = await teklifiGetir(teklifId);
  expect(kaydedilen.durum).toBe('taslak');
  expect(ikiHaneTutar(kaydedilen.genel_toplam)).toBe(GENEL_TOPLAM_DB);
  expect(kaydedilen.satirlar).toHaveLength(2);

  await page.getByRole('button', { name: 'Gönder', exact: true }).click();
  await expect(page.getByText('Gönderildi', { exact: true }).first()).toBeVisible();
  await expect.poll(async () => (await teklifiGetir(teklifId)).durum).toBe('gonderildi');

  await page.getByRole('button', { name: 'Kabul edildi', exact: true }).click();
  await expect(page.getByText('Kabul edildi', { exact: true }).first()).toBeVisible();
  await expect.poll(async () => (await teklifiGetir(teklifId)).durum).toBe('kabul');

  await page.getByRole('button', { name: 'Faturaya dönüştür', exact: true }).click();
  const onay = page.getByRole('alertdialog', { name: 'Faturaya dönüştürülsün mü?', exact: true });
  await expect(onay).toBeVisible();
  await onay.getByRole('button', { name: 'Evet, faturaya dönüştür', exact: true }).click();

  await expect(page).toHaveURL(/\/fatura\/[0-9a-f-]{36}$/);
  const faturalanan = await teklifiGetir(teklifId);
  expect(faturalanan.durum).toBe('faturalandi');
  const faturaId = faturalanan.fatura_id ?? '';
  expect(faturaId).toMatch(/^[0-9a-f-]{36}$/);
  expect(page.url()).toContain(`/fatura/${faturaId}`);

  const fatura = await withApi(tenant, (api) =>
    apiJsonOk<{ genel_toplam: string }>(api, 'get', `/api/fatura/${faturaId}`),
  );
  expect(ikiHaneTutar(fatura.genel_toplam)).toBe(GENEL_TOPLAM_DB);
  await expect(page.locator('body')).toContainText(GENEL_TOPLAM_TL);

  await page.goto('/teklif');
  const liste = page.getByRole('table', { name: 'Teklif listesi', exact: true });
  await expect(liste).toContainText('Faturalandı');
  await expect(liste).toContainText(GENEL_TOPLAM_TL);
});

test('@mobil teklif oluşturma formu telefonda tek sütunda çalışır ve kaydet çubuğu görünür', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/teklif/yeni');
  await expect(page.getByRole('heading', { name: 'Yeni Teklif', level: 1, exact: true })).toBeVisible();

  await teklifSatirlariniDoldur(page);
  await expect(page.getByRole('region', { name: 'Toplam', exact: true })).toContainText(`${GENEL_TOPLAM_TL} ₺`);

  const kaydet = page.getByRole('button', { name: 'Taslak Kaydet', exact: true });
  await expect(kaydet).toBeInViewport();
  await kaydet.click();

  await expect(page).toHaveURL(TEKLIF_ID_DESEN);
  const teklifId = teklifIdUrldenAl(page.url());
  const kaydedilen = await teklifiGetir(teklifId);
  expect(kaydedilen.durum).toBe('taslak');
  expect(ikiHaneTutar(kaydedilen.genel_toplam)).toBe(GENEL_TOPLAM_DB);
});
