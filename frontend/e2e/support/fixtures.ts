import { test as base, expect } from '@playwright/test';

const OVERLAY_JS = () => {
  const portal = document.querySelector('nextjs-portal');
  const root = portal?.shadowRoot;
  if (!root) return '';
  const dialog = root.querySelector('[data-nextjs-dialog], [data-nextjs-error-overlay], [data-nextjs-dialog-content]');
  if (!dialog) return '';
  return (dialog.textContent ?? '').replace(/\s+/g, ' ').slice(0, 400);
};

const GELISTIRME_GURULTUSU: RegExp[] = [/webpack-hmr/, /\[HMR\]/, /Fast Refresh/, /React DevTools/];

export const test = base.extend<{ allowConsole: RegExp[] }>({
  allowConsole: [[], { option: true }],
  page: async ({ page, allowConsole }, kullan) => {
    const problems: string[] = [];
    const allowed = (text: string) => [...GELISTIRME_GURULTUSU, ...allowConsole].some((re) => re.test(text));
    page.on('console', (msg) => {
      if (msg.type() !== 'error') return;
      const text = msg.text();
      if (!allowed(text)) problems.push(`console.error: ${text}`);
    });
    page.on('pageerror', (err) => {
      problems.push(`pageerror: ${err.message}`);
    });
    page.on('dialog', async (dialog) => {
      problems.push(`window.${dialog.type()} açıldı: "${dialog.message()}"`);
      await dialog.dismiss();
    });
    await kullan(page);
    const overlay = await page.evaluate(OVERLAY_JS).catch(() => '');
    if (overlay) problems.push(`Next dev overlay: ${overlay}`);
    expect(problems, 'Sayfa konsolu / çalışma zamanı hataları').toEqual([]);
  },
});

export { expect };
