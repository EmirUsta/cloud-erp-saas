import { expect, type Locator, type Page } from '@playwright/test';
import { test } from './support/fixtures';
import { apiJsonOk, registerTenant, seedSession, withApi, type Tenant } from './support/tenant';
import { tohumluRng, vknUret } from './support/veri';

test.use({ allowConsole: [/status of 429/] });

let tenant: Tenant;
const UNVAN = `Tahsilat Hatirlatma Musterisi ${Date.now().toString(36)}`;
const TELEFON = '0532 111 22 33';
const EPOSTA = 'tahsilat-hatirlatma@example.com';
const TEKRAR_MESAJI = 'Bu cariye son 24 saatte hatırlatma gönderildi';

function gunOnce(gun: number): string {
  const d = new Date();
  d.setDate(d.getDate() - gun);
  return d.toISOString().slice(0, 10);
}

test.beforeAll(async () => {
  tenant = await registerTenant('tahsilat');
  await withApi(tenant, async (api) => {
    const firma = await api.put('/api/efatura/firma-profili', {
      data: {
        unvan: 'E2E Tahsilat Firma Ltd. Şti.',
        vkn: vknUret(tohumluRng(4545)),
        ad: null,
        soyad: null,
        vergi_dairesi: null,
        adres: null,
        il: null,
        ilce: null,
        posta_kodu: null,
        ulke: 'Türkiye',
        email: null,
        telefon: null,
      },
    });
    if (!firma.ok()) {
      throw new Error(`firma-profili ${firma.status()}: ${await firma.text()}`);
    }
    const kasa = await apiJsonOk<{ id: string }>(api, 'post', '/api/kasa/hesaplar', {
      ad: 'E2E Tahsilat Kasa',
      tip: 'kasa',
      para_birimi: 'TRY',
    });
    const cari = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', {
      unvan: UNVAN,
      tip: 'musteri',
      telefon: TELEFON,
      email: EPOSTA,
    });
    const fatura = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: cari.id,
      tarih: gunOnce(40),
      vade_tarihi: gunOnce(10),
      satirlar: [{ miktar: '3', birim_fiyat: '100', kdv_orani: 20 }],
    });
    await apiJsonOk(api, 'post', `/api/fatura/${fatura.id}/onayla`);
    await apiJsonOk(api, 'post', '/api/kasa/tahsilat', {
      hesap_id: kasa.id,
      cari_id: cari.id,
      tutar: '100.00',
      aciklama: 'E2E kısmi tahsilat',
    });
  });
});

function cariSatiri(page: Page): Locator {
  return page
    .getByRole('row', { name: new RegExp(UNVAN) })
    .or(page.getByRole('button', { name: new RegExp(UNVAN) }));
}

async function whatsappAkisi(page: Page) {
  await seedSession(page, tenant);
  await page.goto('/hatirlatma/tahsilat');
  await expect(page.getByRole('heading', { name: 'Tahsilat hatırlatmaları', exact: true })).toBeVisible();

  const satir = cariSatiri(page);
  await expect(satir).toBeVisible();
  await expect(satir).toContainText('260,00 TL');
  await satir.click();

  const pencere = page.getByRole('dialog', { name: UNVAN });
  await expect(pencere).toBeVisible();
  await expect(pencere).toContainText('260,00 TL');

  const whatsapp = pencere.getByRole('button', { name: 'WhatsApp ile gönder' });
  await expect(whatsapp).toBeEnabled();

  await page.evaluate(() => {
    const w = window as unknown as { __acilan: string[]; open: (url?: string | URL) => null };
    w.__acilan = [];
    w.open = (url) => {
      w.__acilan.push(String(url));
      return null;
    };
  });

  await whatsapp.click();
  await expect(pencere.getByRole('status').filter({ hasText: 'WhatsApp mesajı hazırlandı' })).toBeVisible();

  const acilan = await page.evaluate(() => (window as unknown as { __acilan: string[] }).__acilan);
  expect(acilan.some((url) => url.includes('wa.me/90'))).toBe(true);

  await whatsapp.click();
  await expect(pencere.getByRole('alert').filter({ hasText: TEKRAR_MESAJI })).toBeVisible();
}

test('vadesi geçen cari listelenir, WhatsApp hatırlatması gönderilir ve 24 saat içinde tekrarlanamaz', async ({
  page,
}) => {
  await whatsappAkisi(page);
});

test('@mobil vadesi geçen cari listelenir, WhatsApp hatırlatması gönderilir ve 24 saat içinde tekrarlanamaz', async ({
  page,
}) => {
  await whatsappAkisi(page);
});
