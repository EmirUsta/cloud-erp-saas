import { expect, type APIRequestContext, type Locator, type Page } from '@playwright/test';
import { test } from './support/fixtures';
import { tutarYaz } from './support/akis';
import { apiJsonOk, registerTenant, seedSession, withApi, type Tenant } from './support/tenant';
import { marketUrunleriUret, tutarMetni, type Urun } from './support/veri';

const BANKA_IBAN = 'TR330006100519786457841326';

interface Kurulum {
  tenant: Tenant;
  depoId: string;
  urunler: Urun[];
}

async function depoAl(api: APIRequestContext): Promise<string> {
  const depolar = await apiJsonOk<{ id: string }[]>(api, 'get', '/api/stok/depolar');
  if (depolar.length > 0) return depolar[0].id;
  const yeni = await apiJsonOk<{ id: string }>(api, 'post', '/api/stok/depolar', {
    kod: 'MRK',
    ad: 'E2E Market Deposu',
    varsayilan: true,
  });
  return yeni.id;
}

async function kurulumYap(etiket: string): Promise<Kurulum> {
  const tenant = await registerTenant(etiket);
  const urunler = marketUrunleriUret();
  const depoId = await withApi(tenant, async (api) => {
    await apiJsonOk(api, 'post', '/api/kasa/hesaplar', { ad: 'E2E Market Kasa', tip: 'kasa', para_birimi: 'TRY' });
    await apiJsonOk(api, 'post', '/api/kasa/hesaplar', {
      ad: 'E2E Market POS',
      tip: 'banka',
      para_birimi: 'TRY',
      iban: BANKA_IBAN,
    });
    const depo = await depoAl(api);
    for (const [sira, urun] of urunler.entries()) {
      const olusan = await apiJsonOk<{ id: string }>(api, 'post', '/api/stok', {
        kod: `MRK-${sira + 1}`,
        ad: urun.ad,
        birim: urun.birim,
        kdv_orani: urun.kdvOrani,
        alis_fiyati: ((urun.fiyatKurus * 0.7) / 100).toFixed(2),
        satis_fiyati: (urun.fiyatKurus / 100).toFixed(2),
        barkod: urun.barkod,
      });
      await apiJsonOk(api, 'post', '/api/stok/duzeltme', { urun_id: olusan.id, miktar: '50', depo_id: depo });
    }
    return depo;
  });
  return { tenant, depoId, urunler };
}

function urunBul(urunler: Urun[], ad: string): Urun {
  const urun = urunler.find((u) => u.ad === ad);
  if (!urun) throw new Error(`Ürün bulunamadı: ${ad}`);
  return urun;
}

function barkodAlani(page: Page): Locator {
  return page.getByLabel('Barkod veya ürün adı', { exact: true });
}

async function barkodOku(page: Page, barkod: string): Promise<void> {
  const alan = barkodAlani(page);
  await alan.fill(barkod);
  await alan.press('Enter');
  await expect(alan).toHaveValue('');
  await expect(alan).toBeFocused();
}

function sepetSatiri(page: Page, ad: string): Locator {
  return page.getByRole('listitem').filter({ hasText: ad });
}

function sepetMiktari(page: Page, ad: string): Locator {
  return page.getByRole('textbox', { name: `${ad} miktarı`, exact: true });
}

function fisSatiri(page: Page, fisNo: string): Locator {
  return page.getByRole('row').filter({ has: page.getByRole('cell', { name: fisNo, exact: true }) });
}

async function sonFisNo(page: Page): Promise<string> {
  const toast = page.getByRole('status').filter({ hasText: 'Satış tamamlandı' }).last();
  await expect(toast).toBeVisible();
  const metin = (await toast.textContent()) ?? '';
  const eslesme = /Fiş no: (PRK\d+)/.exec(metin);
  if (!eslesme) throw new Error(`Fiş no toast metninde yok: ${metin}`);
  return eslesme[1];
}

test.describe('masaüstü market kasası', () => {
  let kurulum: Kurulum;
  let fisNo1 = '';
  let fisNo2 = '';

  test.beforeAll(async () => {
    kurulum = await kurulumYap('market');
  });

  test('üç farklı barkod okutulur, nakit satış para üstüyle tamamlanır ve fiş listesinde görünür', async ({ page }) => {
    const { urunler, tenant } = kurulum;
    const sut = urunBul(urunler, urunler[0].ad);
    const peynir = urunBul(urunler, urunler[1].ad);
    const deterjan = urunBul(urunler, urunler[6].ad);

    await seedSession(page, tenant);
    await page.goto('/satis');
    await expect(page.getByRole('heading', { name: 'Hızlı Satış', exact: true })).toBeVisible();
    await expect(barkodAlani(page)).toBeFocused();

    await barkodOku(page, sut.barkod);
    await barkodOku(page, peynir.barkod);
    await barkodOku(page, sut.barkod);
    await barkodOku(page, deterjan.barkod);

    await expect(sepetMiktari(page, sut.ad)).toHaveValue('2');
    await expect(sepetMiktari(page, peynir.ad)).toHaveValue('1');

    const toplam = 2 * sut.fiyatKurus + peynir.fiyatKurus + deterjan.fiyatKurus;
    const kasa = page.getByRole('region', { name: 'Ödeme', exact: true });
    await expect(kasa.getByText(`${tutarMetni(toplam)} TL`, { exact: true })).toBeVisible();

    await tutarYaz(kasa.getByLabel('Alınan tutar', { exact: true }), '500');
    const paraUstu = 50000 - toplam;
    await expect(kasa.getByText(`${tutarMetni(paraUstu)} TL`, { exact: true })).toBeVisible();

    await kasa.getByRole('button', { name: 'Satışı tamamla', exact: true }).click();

    await expect(page.getByRole('status').filter({ hasText: 'Satış tamamlandı' }).last()).toContainText(
      `Para üstü: ${tutarMetni(paraUstu)} TL`
    );
    await expect(page.getByText('Sepet boş', { exact: true })).toBeVisible();
    await expect(barkodAlani(page)).toBeFocused();

    fisNo1 = await sonFisNo(page);

    await page.goto('/satis/fisler');
    await expect(page.getByRole('heading', { name: 'Satış fişleri', exact: true })).toBeVisible();
    await expect(page.getByRole('cell', { name: fisNo1, exact: true })).toBeVisible();
  });

  test('ikinci satış karma ödemeyle tamamlanır', async ({ page }) => {
    const { urunler, tenant } = kurulum;
    const deterjan = urunBul(urunler, urunler[6].ad);
    const peynir = urunBul(urunler, urunler[1].ad);

    await seedSession(page, tenant);
    await page.goto('/satis');
    await expect(page.getByRole('heading', { name: 'Hızlı Satış', exact: true })).toBeVisible();

    await barkodOku(page, deterjan.barkod);
    await barkodOku(page, peynir.barkod);

    const toplam = deterjan.fiyatKurus + peynir.fiyatKurus;
    const kasa = page.getByRole('region', { name: 'Ödeme', exact: true });
    await kasa.getByRole('group', { name: 'Ödeme yöntemi', exact: true }).getByText('Karma', { exact: true }).click();
    await expect(kasa.getByRole('radio', { name: 'Karma', exact: true })).toBeChecked();
    await tutarYaz(kasa.getByLabel('Nakit tutar', { exact: true }), '100');
    await expect(kasa.getByText(`${tutarMetni(toplam - 10000)} TL`, { exact: true })).toBeVisible();

    await kasa.getByRole('button', { name: 'Satışı tamamla', exact: true }).click();
    await expect(page.getByText('Sepet boş', { exact: true })).toBeVisible();
    await expect(barkodAlani(page)).toBeFocused();

    fisNo2 = await sonFisNo(page);

    await page.goto('/satis/fisler');
    await expect(page.getByRole('cell', { name: fisNo2, exact: true })).toBeVisible();
  });

  test('satış fişi iade edilir ve iade fişi bağlanır', async ({ page }) => {
    const { tenant } = kurulum;

    await seedSession(page, tenant);
    await page.goto('/satis/fisler');
    await fisSatiri(page, fisNo2).click();

    const detay = page.getByRole('dialog', { name: `Fiş ${fisNo2}` });
    await expect(detay).toBeVisible();
    await detay.getByRole('button', { name: 'İade et', exact: true }).click();

    const onay = page.getByRole('alertdialog', { name: 'Fiş iade edilsin mi?' });
    await expect(onay).toBeVisible();
    await onay.getByRole('button', { name: 'İade et', exact: true }).click();

    await expect(page.getByRole('status').filter({ hasText: 'İade fişi oluşturuldu' }).last()).toBeVisible();

    const bagli = await withApi(tenant, async (api) => {
      const fisler = await apiJsonOk<{ id: string; no: string }[]>(api, 'get', '/api/perakende/fis?limit=20');
      const orijinal = fisler.find((fis) => fis.no === fisNo2);
      if (!orijinal) throw new Error(`Fiş bulunamadı: ${fisNo2}`);
      const detayVeri = await apiJsonOk<{ iade_fis_id: string | null }>(api, 'get', `/api/perakende/fis/${orijinal.id}`);
      return detayVeri.iade_fis_id;
    });
    expect(bagli).not.toBeNull();
  });

  test('gün sonu Z tutarı farkla kaydedilir', async ({ page }) => {
    const { tenant } = kurulum;

    const { netKurus, bugun } = await withApi(tenant, async (api) => {
      const tarih = new Date().toLocaleDateString('en-CA', { timeZone: 'Europe/Istanbul' });
      const ozet = await apiJsonOk<{ net_toplam: string }>(api, 'get', `/api/perakende/gun-ozeti?tarih=${tarih}`);
      return { netKurus: Math.round(Number(ozet.net_toplam) * 100), bugun: tarih };
    });

    await seedSession(page, tenant);
    await page.goto('/satis/gun-sonu');
    await expect(page.getByRole('heading', { name: 'Gün sonu', exact: true })).toBeVisible();
    await expect(page.getByRole('region', { name: 'Z raporu' })).toBeVisible();

    await page.getByLabel('Z no', { exact: true }).fill(`Z-E2E-${bugun}`);
    await tutarYaz(page.getByLabel('Z toplamı', { exact: true }), tutarMetni(netKurus + 100));
    await page.getByRole('button', { name: 'Z raporunu kaydet', exact: true }).click();

    await expect(page.getByText('Fark: Z toplamı sistemden yüksek')).toBeVisible();
    await expect(page.getByText('+1,00 TL', { exact: true })).toBeVisible();

    const fark = await withApi(tenant, async (api) => {
      const kayitlar = await apiJsonOk<{ tarih: string; fark: string }[]>(api, 'get', '/api/perakende/gun-sonu');
      return kayitlar.find((kayit) => kayit.tarih === bugun)?.fark;
    });
    expect(Number(fark)).toBeCloseTo(1, 2);
  });

  test('"Kilogram" birimli ürün 0,750 miktarla satılır', async ({ page }) => {
    const { tenant, depoId } = kurulum;
    const ad = 'E2E Tartılı Kaşar';
    const barkod = '8690000000012';

    await withApi(tenant, async (api) => {
      const olusan = await apiJsonOk<{ id: string }>(api, 'post', '/api/stok', {
        kod: 'MRK-KG',
        ad,
        birim: 'Kilogram',
        kdv_orani: 10,
        alis_fiyati: '80.00',
        satis_fiyati: '120.00',
        barkod,
      });
      await apiJsonOk(api, 'post', '/api/stok/duzeltme', { urun_id: olusan.id, miktar: '10', depo_id: depoId });
    });

    await seedSession(page, tenant);
    await page.goto('/satis');
    await expect(page.getByRole('heading', { name: 'Hızlı Satış', exact: true })).toBeVisible();

    await barkodOku(page, barkod);
    const miktar = sepetMiktari(page, ad);
    await expect(miktar).toHaveValue('1');

    await miktar.fill('0,750');
    await expect(miktar).toHaveValue('0,750');

    const toplam = 9000;
    const kasa = page.getByRole('region', { name: 'Ödeme', exact: true });
    await expect(kasa.getByText(`${tutarMetni(toplam)} TL`, { exact: true })).toBeVisible();

    await tutarYaz(kasa.getByLabel('Alınan tutar', { exact: true }), '100');
    await expect(kasa.getByText(`${tutarMetni(10000 - toplam)} TL`, { exact: true })).toBeVisible();

    await kasa.getByRole('button', { name: 'Satışı tamamla', exact: true }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Satış tamamlandı' }).last()).toContainText(
      `Para üstü: ${tutarMetni(10000 - toplam)} TL`
    );
    await expect(page.getByText('Sepet boş', { exact: true })).toBeVisible();
  });
});

test.describe('telefon market kasası', () => {
  let kurulum: Kurulum;

  test.beforeAll(async () => {
    kurulum = await kurulumYap('market-mobil');
  });

  test('@mobil telefonda tek ürün satışı ödeme sayfasından tamamlanır', async ({ page }) => {
    const { urunler, tenant } = kurulum;
    const sut = urunBul(urunler, urunler[0].ad);

    await seedSession(page, tenant);
    await page.goto('/satis');
    await expect(page.getByRole('heading', { name: 'Hızlı Satış', exact: true })).toBeVisible();

    await barkodOku(page, sut.barkod);
    await expect(sepetSatiri(page, sut.ad)).toBeVisible();

    await page.getByRole('button', { name: 'Ödeme', exact: true }).click();
    const odeme = page.getByRole('dialog', { name: 'Ödeme', exact: true });
    await expect(odeme).toBeVisible();
    await odeme.getByRole('button', { name: 'Satışı tamamla', exact: true }).click();

    await expect(page.getByRole('status').filter({ hasText: 'Satış tamamlandı' }).last()).toBeVisible();
    await expect(odeme).toBeHidden();
    await expect(barkodAlani(page)).toBeFocused();
  });
});
