import { readFileSync } from 'node:fs';
import type { Download, Locator, Page } from '@playwright/test';

export interface IndirilenDosya {
  ad: string;
  boyut: number;
  imza: string;
}

export async function indirilenDosya(d: Download): Promise<IndirilenDosya> {
  const yol = await d.path();
  if (!yol) throw new Error(`İndirme tamamlanmadı: ${d.suggestedFilename()}`);
  const buf = readFileSync(yol);
  return { ad: d.suggestedFilename(), boyut: buf.length, imza: buf.subarray(0, 4).toString('latin1') };
}

export async function butonIleIndir(page: Page, buton: Locator): Promise<IndirilenDosya> {
  const [d] = await Promise.all([page.waitForEvent('download'), buton.click()]);
  return indirilenDosya(d);
}
