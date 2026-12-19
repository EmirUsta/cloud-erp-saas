import { test, expect } from './support/fixtures';
import { registerTenant, seedSession, type Tenant } from './support/tenant';

const oturumluSayfalar: { yol: string; h1: string }[] = [
  { yol: '/ayarlar/hesap', h1: 'Hesap Ayarları' },
  { yol: '/panel/hatirlatmalar', h1: 'Hatırlatmalar' },
  { yol: '/muhasebe/stok-maliyet', h1: 'Stok Maliyeti' },
  { yol: '/muhasebe/fis', h1: 'Yevmiye Fişleri' },
];

const oturumsuzSayfalar: { yol: string; h1: string }[] = [
  { yol: '/gizlilik', h1: 'Gizlilik Politikası' },
  { yol: '/kullanim-kosullari', h1: 'Kullanım Koşulları' },
  { yol: '/aydinlatma', h1: 'Kişisel Verilerin İşlenmesine İlişkin Aydınlatma Metni' },
  { yol: '/mesafeli-satis', h1: 'Mesafeli Satış Sözleşmesi' },
  { yol: '/on-bilgilendirme', h1: 'Ön Bilgilendirme Formu' },
  { yol: '/forgot-password', h1: 'Şifremi Unuttum' },
];

let tenant: Tenant;

test.describe('oturumlu sayfa duman testi', () => {
  test.beforeAll(async () => {
    tenant = await registerTenant('smoke');
  });

  for (const { yol, h1 } of oturumluSayfalar) {
    test(`${yol} açılır ve "${h1}" başlığını gösterir`, async ({ page }) => {
      await seedSession(page, tenant);
      await page.goto(yol);
      await expect(page.getByRole('heading', { level: 1, name: h1, exact: true })).toBeVisible();
    });
  }
});

test.describe('oturumsuz sayfa duman testi', () => {
  for (const { yol, h1 } of oturumsuzSayfalar) {
    test(`${yol} oturumsuz açılır ve "${h1}" başlığını gösterir`, async ({ page }) => {
      await page.goto(yol);
      await expect(page.getByRole('heading', { level: 1, name: h1, exact: true })).toBeVisible();
    });
  }
});
