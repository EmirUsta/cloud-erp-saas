import { expect } from '@playwright/test';
import { test } from './support/fixtures';
import { apiJsonOk, registerTenant, seedSession, withApi, type Tenant } from './support/tenant';

let tenant: Tenant;
const unvan = `Vadesi Geçen Müşteri ${Date.now().toString(36)}`;

function gunOnce(gun: number): string {
  const d = new Date();
  d.setDate(d.getDate() - gun);
  return d.toISOString().slice(0, 10);
}

test.beforeAll(async () => {
  tenant = await registerTenant('hatirlatma');
  await withApi(tenant, async (api) => {
    const cari = await apiJsonOk<{ id: string }>(api, 'post', '/api/cari', { unvan, tip: 'musteri' });
    const fatura = await apiJsonOk<{ id: string }>(api, 'post', '/api/fatura', {
      tip: 'satis',
      cari_id: cari.id,
      tarih: gunOnce(10),
      vade_tarihi: gunOnce(3),
      satirlar: [{ miktar: '1', birim_fiyat: '100', kdv_orani: 20 }],
    });
    await apiJsonOk(api, 'post', `/api/fatura/${fatura.id}/onayla`);
  });
});

test('vadesi geçmiş fatura panelde hatırlatma olarak görünür ve ertelenince kaybolur', async ({ page }) => {
  await seedSession(page, tenant);
  await page.goto('/panel');

  const kart = page.locator('section', { has: page.getByRole('heading', { name: 'Hatırlatmalar', exact: true }) });
  await expect(kart).toBeVisible();

  const oge = kart.locator('li', { hasText: unvan });
  await expect(oge).toContainText('Vadesi geçmiş alacak');
  await expect(oge).toContainText('Yüksek');

  await oge.getByRole('button', { name: '7 gün ertele' }).click();

  await expect(kart.locator('li', { hasText: unvan })).toHaveCount(0);

  await page.reload();
  const kartYeni = page.locator('section', { has: page.getByRole('heading', { name: 'Hatırlatmalar', exact: true }) });
  await expect(kartYeni.locator('li', { hasText: unvan })).toHaveCount(0);
});
