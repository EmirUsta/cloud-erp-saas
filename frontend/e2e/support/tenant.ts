import { request as pwRequest, type Page, type APIRequestContext } from '@playwright/test';

export const API = process.env.E2E_API_URL || 'http://localhost:8002';
export const PASSWORD = 'Test12345!';

export interface Tenant {
  slug: string;
  email: string;
  password: string;
  access: string;
  refresh: string;
  csrf: string;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function postWithRetry(ctx: APIRequestContext, url: string, data: unknown) {
  for (let attempt = 0; attempt < 8; attempt++) {
    const res = await ctx.post(url, { data });
    if (res.status() === 429) {
      const wait = Number(res.headers()['retry-after'] ?? '15');
      await sleep((wait + 1) * 1000);
      continue;
    }
    return res;
  }
  throw new Error(`${url}: 429 tekrar denemeleri tükendi`);
}

export async function registerTenant(label: string): Promise<Tenant> {
  const suffix = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  const slug = `e2e-${label}-${suffix}`.slice(0, 63);
  const email = `${slug}@example.com`;
  const ctx = await pwRequest.newContext({ baseURL: API });
  try {
    const kayit = await postWithRetry(ctx, '/api/auth/register', {
      tenant_name: `E2E ${label} Ltd. Şti.`,
      tenant_slug: slug,
      email,
      password: PASSWORD,
    });
    if (kayit.status() !== 201) {
      throw new Error(`register ${kayit.status()}: ${await kayit.text()}`);
    }

    const dogrula = await postWithRetry(ctx, '/api/dev/eposta-dogrula', { email });
    if (!dogrula.ok()) {
      throw new Error(`eposta-dogrula ${dogrula.status()}: ${await dogrula.text()}`);
    }

    const giris = await postWithRetry(ctx, '/api/auth/login', {
      tenant_slug: slug,
      email,
      password: PASSWORD,
    });
    if (!giris.ok()) {
      throw new Error(`login ${giris.status()}: ${await giris.text()}`);
    }
    const body = (await giris.json()) as { access_token: string };

    const durum = await ctx.storageState();
    const refresh = durum.cookies.find((c) => c.name === 'erp_refresh')?.value;
    const csrf = durum.cookies.find((c) => c.name === 'erp_csrf')?.value;
    if (!refresh || !csrf) {
      throw new Error('login yanıtında erp_refresh / erp_csrf çerezi yok');
    }
    return { slug, email, password: PASSWORD, access: body.access_token, refresh, csrf };
  } finally {
    await ctx.dispose();
  }
}

type Kimlik = Pick<Tenant, 'slug' | 'email' | 'password'> & Partial<Pick<Tenant, 'access' | 'refresh' | 'csrf'>>;

export interface Oturum {
  access: string;
  refresh: string;
  csrf: string;
}

export async function oturumAc(t: Kimlik): Promise<Oturum> {
  const ctx = await pwRequest.newContext({ baseURL: API });
  try {
    const giris = await postWithRetry(ctx, '/api/auth/login', {
      tenant_slug: t.slug,
      email: t.email,
      password: t.password,
    });
    if (!giris.ok()) {
      throw new Error(`login ${giris.status()}: ${await giris.text()}`);
    }
    const body = (await giris.json()) as { access_token?: string };
    const durum = await ctx.storageState();
    const refresh = durum.cookies.find((c) => c.name === 'erp_refresh')?.value;
    const csrf = durum.cookies.find((c) => c.name === 'erp_csrf')?.value;
    if (!refresh || !csrf || !body.access_token) {
      if (t.refresh && t.csrf && t.access) {
        return { access: t.access, refresh: t.refresh, csrf: t.csrf };
      }
      throw new Error('login yanıtında oturum yok (2FA etkin hesap olabilir)');
    }
    return { access: body.access_token, refresh, csrf };
  } finally {
    await ctx.dispose();
  }
}

export async function seedSession(page: Page, t: Kimlik | Pick<Oturum, 'refresh' | 'csrf'>) {
  const oturum: Pick<Oturum, 'refresh' | 'csrf'> = 'slug' in t ? await oturumAc(t) : t;
  await page.context().addCookies([
    {
      name: 'erp_refresh',
      value: oturum.refresh,
      domain: 'localhost',
      path: '/api/auth',
      httpOnly: true,
      sameSite: 'Strict',
    },
    {
      name: 'erp_csrf',
      value: oturum.csrf,
      domain: 'localhost',
      path: '/',
      httpOnly: false,
      sameSite: 'Strict',
    },
  ]);
}

export async function withApi<T>(t: Tenant, fn: (api: APIRequestContext) => Promise<T>): Promise<T> {
  const oturum = await oturumAc(t);
  const ctx = await pwRequest.newContext({
    baseURL: API,
    extraHTTPHeaders: { Authorization: `Bearer ${oturum.access}` },
  });
  try {
    return await fn(ctx);
  } finally {
    await ctx.dispose();
  }
}

export async function apiJsonOk<T>(api: APIRequestContext, method: 'get' | 'post' | 'patch', url: string, data?: unknown): Promise<T> {
  const res = method === 'get' ? await api.get(url) : method === 'post' ? await api.post(url, { data }) : await api.patch(url, { data });
  if (!res.ok()) {
    throw new Error(`${method.toUpperCase()} ${url} -> ${res.status()}: ${await res.text()}`);
  }
  return (await res.json()) as T;
}

export async function cariBakiye(t: Tenant, cariId: string): Promise<string> {
  return withApi(t, async (api) => {
    const b = await apiJsonOk<{ bakiye: string }>(api, 'get', `/api/cari-hareket/bakiye/${cariId}`);
    return b.bakiye;
  });
}
