const CACHE_NAME = 'sahaay-cache-v1';
const ASSETS = [
  '/',
  '/index.html',
  '/styles.css',
  '/app.js',
  '/manifest.webmanifest',
  '/static/img/mhcicon.png',
  '/static/icon-192.svg',
  '/static/icon-512.svg'
];

// install
self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(cache => cache.addAll(ASSETS)).then(()=>self.skipWaiting())
  );
});

// activate
self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys => Promise.all(
      keys.map(k => (k !== CACHE_NAME) ? caches.delete(k) : Promise.resolve())
    )).then(()=>self.clients.claim())
  );
});

// fetch: network-first for API and navigation; cache-first for static assets
self.addEventListener('fetch', event => {
  const req = event.request;
  const url = new URL(req.url);

  // API calls -> network-first
  if (url.pathname.startsWith('/get') || url.pathname.startsWith('/contact')) {
    event.respondWith(
      fetch(req).catch(()=> caches.match(req))
    );
    return;
  }

  // for navigation requests, serve index.html fallback
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req).then(r => {
        // cache navigation responses
        const copy = r.clone();
        caches.open(CACHE_NAME).then(c => c.put(req, copy));
        return r;
      }).catch(()=> caches.match('/index.html'))
    );
    return;
  }

  // static assets: cache-first
  event.respondWith(
    caches.match(req).then(match => match || fetch(req).then(r=>{
      // optionally cache fetched assets
      if (req.method === 'GET' && r && r.status === 200 && r.type === 'basic') {
        const copy = r.clone();
        caches.open(CACHE_NAME).then(c=> c.put(req, copy));
      }
      return r;
    })).catch(()=> caches.match('/index.html'))
  );
// --- Service Worker registration (optional but recommended) ---
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/static/sw.js')
      .then(reg => console.log('ServiceWorker registered:', reg.scope))
      .catch(err => console.warn('SW registration failed:', err));
  });
}

});
