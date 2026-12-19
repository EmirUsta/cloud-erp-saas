import { expect, type BrowserContext, type Locator, type Page, type Route } from '@playwright/test';

export interface GirisBilgisi {
  slug: string;
  email: string;
  parola: string;
}

export async function girisYap(page: Page, { slug, email, parola }: GirisBilgisi): Promise<void> {
  await page.goto('/login');
  await page.getByLabel('Firma Kodu', { exact: true }).fill(slug);
  await page.getByLabel('E-posta', { exact: true }).fill(email);
  await page.getByLabel('Şifre', { exact: true }).fill(parola);
  await page.getByRole('button', { name: 'Giriş Yap', exact: true }).click();
  await expect(page).not.toHaveURL(/\/login(\?|$)/);
}

function mobilMi(page: Page): boolean {
  const boyut = page.viewportSize();
  return boyut !== null && boyut.width < 768;
}

export async function menudenGit(page: Page, grup: string | null, link: string): Promise<void> {
  if (mobilMi(page)) {
    const menuDugmesi = page.getByRole('button', { name: 'Menü', exact: true });
    if ((await menuDugmesi.getAttribute('aria-expanded')) !== 'true') {
      await menuDugmesi.click();
    }
    const kapsam = grup === null ? page.getByRole('navigation').first() : page.getByRole('group', { name: grup, exact: true });
    await kapsam.getByRole('link', { name: link, exact: true }).click();
    return;
  }
  const nav = page.getByRole('navigation').first();
  if (grup !== null) {
    const grupDugmesi = nav.getByRole('button', { name: grup, exact: true });
    if ((await grupDugmesi.getAttribute('aria-expanded')) !== 'true') {
      await grupDugmesi.click();
    }
  }
  await nav.getByRole('link', { name: link, exact: true }).click();
}

export async function tutarYaz(alan: Locator, metin: string): Promise<void> {
  if (!/^-?\d{1,3}(\.\d{3})*(,\d{1,2})?$|^-?\d+(,\d{1,2})?$/.test(metin)) {
    throw new Error(`tutarYaz: Türkçe tutar biçimi bekleniyor (ör. 1.234,56), gelen: "${metin}"`);
  }
  await alan.click();
  await alan.fill('');
  await alan.pressSequentially(metin);
  await alan.blur();
}

export async function basariMesajiBekle(page: Page, metin: string | RegExp): Promise<void> {
  const mesaj = page.locator('main').getByRole('status').filter({ hasText: metin });
  await expect(mesaj.first()).toBeVisible();
}

export async function agKes(page: Page, desen: string | RegExp): Promise<() => Promise<void>> {
  await page.route(desen, (route: Route) => route.abort('internetdisconnected'));
  return async () => {
    await page.unroute(desen);
  };
}

export async function oturumuSonlandir(context: BrowserContext): Promise<void> {
  await context.clearCookies();
}
