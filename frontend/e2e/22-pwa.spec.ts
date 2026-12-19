import { expect, test } from './support/fixtures';
import { MARKA } from '../lib/marka';

test('manifest alanları kurulabilirlik için doğru', async ({ request }) => {
  const yanit = await request.get('/manifest.webmanifest');
  expect(yanit.status()).toBe(200);
  const manifest = await yanit.json();
  expect(manifest.name).toBe(MARKA.ad);
  expect(manifest.short_name).toBe(MARKA.ad);
  expect(manifest.start_url).toBe('/panel');
  expect(manifest.display).toBe('standalone');
  expect(manifest.theme_color).toBe('#1d4ed8');
  expect(manifest.background_color).toBe('#ffffff');
  const boyutlar = (manifest.icons as { sizes: string; purpose?: string }[]).map((i) => `${i.sizes}:${i.purpose ?? 'any'}`);
  expect(boyutlar).toEqual(expect.arrayContaining(['192x192:any', '512x512:any', '192x192:maskable', '512x512:maskable']));
});

test('manifest ikon URL leri 200 döner', async ({ request }) => {
  const manifest = await (await request.get('/manifest.webmanifest')).json();
  const kaynaklar = (manifest.icons as { src: string }[]).map((i) => i.src);
  expect(kaynaklar.length).toBeGreaterThan(0);
  for (const src of kaynaklar) {
    const yanit = await request.get(src);
    expect(yanit.status(), src).toBe(200);
  }
});

test('apple-touch-icon 200 döner', async ({ request }) => {
  const yanit = await request.get('/apple-touch-icon.png');
  expect(yanit.status()).toBe(200);
});

test('sw.js 200 döner ve API yanıtlarını önbelleğe almaz', async ({ request }) => {
  const yanit = await request.get('/sw.js');
  expect(yanit.status()).toBe(200);
  const kod = await yanit.text();
  expect(kod).toMatch(/pathname\s*===\s*'\/api'\s*\|\|\s*url\.pathname\.startsWith\('\/api\/'\)\)\s*return;/);
  expect(kod).toContain('/offline.html');
  expect(kod).toMatch(/const SURUM = '[^']+'/);
  expect(kod).toContain("startsWith(SURUM)");
});

test('offline.html 200 döner ve Türkçe içerir', async ({ request }) => {
  const yanit = await request.get('/offline.html');
  expect(yanit.status()).toBe(200);
  expect(await yanit.text()).toContain('Çevrimdışısınız');
});
