import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { registerTenant, seedSession, withApi, apiJsonOk, type Tenant } from './support/tenant';

let tenant: Tenant;
let faturaNo = '';
let bankaId = '';
let tahsilatCariId = '';
let tahsilatKasaId = '';
const CARI_UNVAN = 'Defter Kebir Müşterisi A.Ş.';

test.beforeAll(async () => {
  tenant = await registerTenant('defter');
  const sonuc = await withApi(tenant, async (api) => {
    const c = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan: CARI_UNVAN, tip: 'musteri' });
    const f = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: c.id,
      satirlar: [{ miktar: '3', birim_fiyat: '100', kdv_orani: 20 }],
    });
    const onayli = await apiJsonOk<{ no: string }>(api, 'post', `/api/fatura/${f.id}/onayla`);
    const kasa = await apiJsonOk<{ id: string }>(api, 'post', '/api/kasa/hesaplar', { ad: 'E2E Kasa', tip: 'kasa', para_birimi: 'TRY' });
    const banka = await apiJsonOk<{ id: string }>(api, 'post', '/api/kasa/hesaplar', { ad: 'E2E Defter Banka', tip: 'banka', para_birimi: 'TRY' });
    return { no: onayli.no, cariId: c.id, kasaId: kasa.id, bankaId: banka.id };
  });
  faturaNo = sonuc.no;
  bankaId = sonuc.bankaId;
  tahsilatCariId = sonuc.cariId;
  tahsilatKasaId = sonuc.kasaId;
});

test.describe.configure({ mode: 'serial' });

test.describe('muhasebe başlatma ve defter-i kebir', () => {
  test.use({ allowConsole: [/status of 404/] });

  test('muhasebe başlatılır, satış faturası muhasebeleştirilir', async ({ page }) => {
    await seedSession(page, tenant);
    await page.goto('/muhasebe');
    await page.getByRole('button', { name: 'Muhasebeyi Başlat' }).click();
    await expect(page.getByRole('tab', { name: 'Hesap Planı' })).toBeVisible();

    await page.getByRole('tab', { name: 'Muhasebeleştirilmemiş Faturalar' }).click();
    const satir = page.getByRole('row', { name: new RegExp(faturaNo) });
    await expect(satir).toBeVisible();
    await satir.getByRole('button', { name: 'Muhasebeleştir' }).click();
    await expect(page.getByText('Muhasebeleştirilmemiş fatura bulunmuyor')).toBeVisible();
  });

  test('tahsilat kaydedilir ve tahsilat fişi oluşur', async () => {
    await withApi(tenant, async (api) => {
      await apiJsonOk(api, 'post', '/api/kasa/tahsilat', {
        hesap_id: tahsilatKasaId,
        cari_id: tahsilatCariId,
        tutar: '100.00',
        aciklama: 'E2E defter tahsilat',
      });
    });
    const fisler = await withApi(tenant, (api) =>
      apiJsonOk<{ kaynak_tip: string }[]>(api, 'get', '/api/muhasebe/fisler'),
    );
    expect(fisler.map((f) => f.kaynak_tip)).toEqual(expect.arrayContaining(['fatura', 'tahsilat']));
  });

  test('120 Alıcılar defter-i kebirinde satırlar ve bakiyeler doğru', async ({ page }) => {
    await seedSession(page, tenant);
    await page.goto('/muhasebe/rapor/defter-kebir?kod=120');
    await expect(page.getByRole('heading', { name: 'Defter-i Kebir' })).toBeVisible();
    await expect(page.getByRole('combobox').first()).toHaveValue('120');

    const faturaSatir = page.getByRole('row', { name: /fatura/ }).filter({ hasText: '360,00' });
    await expect(faturaSatir).toHaveCount(1);
    await expect(faturaSatir.getByRole('cell').nth(4)).toHaveText('360,00');
    await expect(faturaSatir.getByRole('cell').nth(6)).toHaveText('360,00');
    await expect(faturaSatir.getByRole('cell').nth(7)).toHaveText('B');

    const tahsilatSatir = page.getByRole('row', { name: /tahsilat/ });
    await expect(tahsilatSatir).toHaveCount(1);
    await expect(tahsilatSatir.getByRole('cell').nth(5)).toHaveText('100,00');
    await expect(tahsilatSatir.getByRole('cell').nth(6)).toHaveText('260,00');
    await expect(tahsilatSatir.getByRole('cell').nth(7)).toHaveText('B');

    const toplam = page.locator('tfoot tr');
    await expect(toplam.getByRole('cell').nth(1)).toHaveText('360,00');
    await expect(toplam.getByRole('cell').nth(2)).toHaveText('100,00');
    await expect(toplam.getByRole('cell').nth(3)).toHaveText('260,00');
    await expect(toplam.getByRole('cell').nth(4)).toHaveText('B');
  });

  test('600 Yurtiçi Satışlar defter-i kebirinde alacak ve bakiye doğru', async ({ page }) => {
    await seedSession(page, tenant);
    await page.goto('/muhasebe/rapor/defter-kebir?kod=600');
    await expect(page.getByRole('combobox').first()).toHaveValue('600');

    const faturaSatir = page.getByRole('row', { name: /fatura/ });
    await expect(faturaSatir).toHaveCount(1);
    await expect(faturaSatir.getByRole('cell').nth(4)).toHaveText('0,00');
    await expect(faturaSatir.getByRole('cell').nth(5)).toHaveText('300,00');
    await expect(faturaSatir.getByRole('cell').nth(6)).toHaveText('300,00');
    await expect(faturaSatir.getByRole('cell').nth(7)).toHaveText('A');

    const toplam = page.locator('tfoot tr');
    await expect(toplam.getByRole('cell').nth(2)).toHaveText('300,00');
    await expect(toplam.getByRole('cell').nth(3)).toHaveText('300,00');
    await expect(toplam.getByRole('cell').nth(4)).toHaveText('A');
  });

  test('banka ekstresinde fatura numarası geçen satır fatura önerisi alır', async ({ page }) => {
    const ekstre = Buffer.from(
      `Tarih,Açıklama,Tutar,Bakiye\n2026-10-08,EFT ${faturaNo} ODEME,"360,00","360,00"\n`,
      'utf-8',
    );
    await seedSession(page, tenant);
    await page.goto('/banka');
    await page.locator('#banka-hesap').selectOption(bankaId);
    await page.locator('#ekstre-dosya').setInputFiles({ name: 'defter-ekstre.csv', mimeType: 'text/csv', buffer: ekstre });
    await page.getByRole('button', { name: 'Ekstreyi Yükle', exact: true }).click();
    await expect(page.getByText(/Ekstre yüklendi: 1 satır, 1 eklendi/)).toBeVisible();

    const satir = page.getByRole('row', { name: /EFT/ });
    await expect(satir.getByRole('cell', { name: faturaNo })).toBeVisible();
    await expect(satir.getByRole('cell', { name: CARI_UNVAN })).toBeVisible();
    await expect(satir.getByText(/%100/)).toBeVisible();
  });
});
