import type { Locator, Page } from '@playwright/test';

export async function cariSec(page: Page, combo: Locator, cari: { id: string; unvan: string }): Promise<void> {
  await combo.fill(cari.unvan);
  await page.locator(`[role="option"][data-cari-id="${cari.id}"]`).click();
}
