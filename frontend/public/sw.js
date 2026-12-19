const SURUM = 'turkiye-erp-v1';
const STATIK_ONBELLEK = `${SURUM}-statik`;
const CEVRIMDISI_SAYFA = '/offline.html';
const ONBELLEK_ONCEDEN = [CEVRIMDISI_SAYFA, '/icon.svg', '/icon-192.png', '/icon-512.png', '/icon-maskable-192.png', '/icon-maskable-512.png', '/apple-touch-icon.png'];
const STATIK_IKONLAR = new Set(ONBELLEK_ONCEDEN.filter((p) => p !== CEVRIMDISI_SAYFA));

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(STATIK_ONBELLEK).then((cache) => cache.addAll(ONBELLEK_ONCEDEN)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((anahtarlar) => Promise.all(
        anahtarlar.filter((anahtar) => !anahtar.startsWith(SURUM)).map((anahtar) => caches.delete(anahtar))
      ))
      .then(() => self.clients.claim())
  );
});

function statikMi(url) {
  return url.pathname.startsWith('/_next/static/') || STATIK_IKONLAR.has(url.pathname);
}

function gezinme(request) {
  return fetch(request).catch(() => caches.match(CEVRIMDISI_SAYFA).then((yanit) => yanit || Response.error()));
}

function statikIste(event, request) {
  event.respondWith(
    caches.open(STATIK_ONBELLEK).then((cache) =>
      cache.match(request).then((onbellekli) => {
        if (onbellekli) return onbellekli;
        return fetch(request).then((yanit) => {
          if (yanit.ok) cache.put(request, yanit.clone());
          return yanit;
        });
      })
    )
  );
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname === '/api' || url.pathname.startsWith('/api/')) return;

  if (request.mode === 'navigate') {
    event.respondWith(gezinme(request));
    return;
  }

  if (statikMi(url)) {
    statikIste(event, request);
  }
});
