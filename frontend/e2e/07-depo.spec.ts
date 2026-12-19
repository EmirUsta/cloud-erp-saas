import { expect, type Locator } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

const URUN_KOD = 'DEP-E2E-01';
const URUN_ETIKET = `${URUN_KOD} - Depo Testi Ürünü`;
let tenant: Tenant;

async function secenekDegeri(select: Locator, eslesen: (metin: string) => boolean): Promise<string> {
  const secenekler = select.locator('option');
  const sayi = await secenekler.count();
  for (let i = 0; i < sayi; i++) {
    const metin = ((await secenekler.nth(i).textContent()) ?? '').trim();
    const deger = (await secenekler.nth(i).getAttribute('value')) ?? '';
    if (deger && eslesen(metin)) return deger;
  }
  throw new Error('uygun seçenek bulunamadı');
}

const KAYNAK = (metin: string) => metin.includes('Merkez Depo');
const HEDEF = (metin: string) => metin.includes('İstanbul Sevkiyat');

async function urunOlustur(t: Tenant) {
  await withApi(t, async (api) => {
    await apiJsonOk(api, 'post', '/api/stok', {
      kod: URUN_KOD,
      ad: 'Depo Testi Ürünü',
      birim: 'adet',
      kdv_orani: 20,
      alis_fiyati: '5',
      satis_fiyati: '9',
    });
  });
}

test.beforeAll(async () => {
  tenant = await registerTenant('depo');
  await urunOlustur(tenant);
});

test.describe('depo akışı', () => {
test.describe.configure({ mode: 'serial' });

test('yeni depo eklenir, stok girişi ve depolar arası transfer yapılır, kırılım doğru görünür', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/stok');
  await expect(page.getByRole('heading', { name: 'Stok Yönetimi' })).toBeVisible();

  await page.getByRole('tab', { name: 'Ürünler', exact: true }).click();
  await page.waitForLoadState('networkidle');
  await page.locator('#movement-urun').selectOption({ label: URUN_ETIKET });
  await page.locator('#movement-miktar').fill('10');
  await page.getByRole('button', { name: 'Hareket Ekle' }).click();
  await expect(page.getByRole('row', { name: new RegExp(URUN_KOD) }).getByRole('cell', { name: '10', exact: true })).toBeVisible();

  await page.reload();
  await page.getByRole('tab', { name: 'Depolar', exact: true }).click();
  await expect(page.getByRole('cell', { name: 'Merkez Depo' })).toBeVisible();
  const depoPanel = page.locator('#panel-depolar');
  await depoPanel.locator('#depo-kod').fill('IST-2');
  await depoPanel.locator('#depo-ad').fill('İstanbul Sevkiyat Deposu');
  await depoPanel.locator('#depo-adres').fill('Esenyurt, İstanbul');
  await depoPanel.getByRole('button', { name: 'Depo Ekle', exact: true }).click();
  await expect(page.getByRole('cell', { name: 'İstanbul Sevkiyat Deposu' })).toBeVisible();
  await expect(page.getByRole('cell', { name: 'Esenyurt, İstanbul' })).toBeVisible();

  await page.reload();
  await page.getByRole('tab', { name: 'Transfer', exact: true }).click();
  const trPanel = page.locator('#panel-transfer');
  await trPanel.locator('#transfer-urun').selectOption({ label: URUN_ETIKET });
  await expect(trPanel.locator('#transfer-kaynak option', { hasText: 'Merkez Depo' })).toHaveCount(1);
  await trPanel.locator('#transfer-kaynak').selectOption(await secenekDegeri(trPanel.locator('#transfer-kaynak'), KAYNAK));
  await expect(trPanel.locator('#transfer-hedef option', { hasText: 'İstanbul Sevkiyat' })).toHaveCount(1);
  await trPanel.locator('#transfer-hedef').selectOption(await secenekDegeri(trPanel.locator('#transfer-hedef'), HEDEF));
  await trPanel.locator('#transfer-miktar').fill('4');
  await trPanel.locator('#transfer-aciklama').fill('E2E sevkiyat');
  await trPanel.getByRole('button', { name: 'Transfer Et', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Son Transfer' })).toBeVisible();
  await expect(page.getByText('Transfer miktarı:')).toContainText('4 adet');

  await page.getByRole('tab', { name: 'Ürünler', exact: true }).click();
  await page.getByRole('button', { name: new RegExp(URUN_KOD) }).click();
  await expect(page.getByRole('row', { name: /IST-2 - İstanbul Sevkiyat Deposu/ }).getByRole('cell', { name: '4 adet', exact: true })).toBeVisible();
  await expect(page.getByRole('row', { name: /MERKEZ - Merkez Depo/ }).getByRole('cell', { name: '6 adet', exact: true })).toBeVisible();
});


test('kaynak bakiyeyi aşan transfer uyarıyla kabul edilir ve negatif bakiye uyarısı gösterilir', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/stok');
  await page.getByRole('tab', { name: 'Transfer', exact: true }).click();
  const trPanel = page.locator('#panel-transfer');
  await trPanel.locator('#transfer-urun').selectOption({ label: URUN_ETIKET });
  await expect(trPanel.locator('#transfer-kaynak option', { hasText: 'Merkez Depo' })).toHaveCount(1);
  await trPanel.locator('#transfer-kaynak').selectOption(await secenekDegeri(trPanel.locator('#transfer-kaynak'), KAYNAK));
  await expect(trPanel.locator('#transfer-hedef option', { hasText: 'İstanbul Sevkiyat' })).toHaveCount(1);
  await trPanel.locator('#transfer-hedef').selectOption(await secenekDegeri(trPanel.locator('#transfer-hedef'), HEDEF));
  await trPanel.locator('#transfer-miktar').fill('999');
  await trPanel.getByRole('button', { name: 'Transfer Et', exact: true }).click();
  await expect(page.getByText('Kaynak depo bakiyesi negatife düştü')).toBeVisible();
  await expect(page.getByText('Transfer miktarı:')).toContainText('999 adet');
});
});
