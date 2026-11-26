// Bump this version number to force a cache clear on updates
const CACHE = 'maims-v2'; 
const ASSETS = [
  '/', 
  '/static/css/style.css', 
  '/static/js/app.js',
  '/static/manifest.json'
];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(ASSETS)));
  self.skipWaiting();
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  
  const url = new URL(e.request.url);

  // 1. For API calls and HTML pages, use Network-First
  // This ensures you always get live weather and correct dates.
  if (url.pathname.startsWith('/api/') || e.request.headers.get('accept')?.includes('text/html')) {
    e.respondWith(
      fetch(e.request).then(res => {
        // Don't cache the weather page, but cache other HTML pages if needed
        if (res.ok && url.pathname !== '/weather/') {
          const copy = res.clone();
          caches.open(CACHE).then(c => c.put(e.request, copy));
        }
        return res;
      }).catch(() => caches.match(e.request).then(cached => cached || caches.match('/')))
    );
    return;
  }

  // 2. For static assets (CSS, JS, Images), use Cache-First
  e.respondWith(
    caches.match(e.request).then(cached => {
      return cached || fetch(e.request).then(res => {
        const copy = res.clone();
        caches.open(CACHE).then(c => c.put(e.request, copy));
        return res;
      });
    })
  );
});