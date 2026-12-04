const CACHE_PREFIX = "ridicak-volne-preview-";
const CACHE = CACHE_PREFIX + "__BUILD_HASH__";
const FILES = __BUILD_FILES__;

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(FILES)));
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(
      keys.filter((key) => key.startsWith(CACHE_PREFIX) && key !== CACHE)
        .map((key) => caches.delete(key)),
    );
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  const scope = new URL(self.registration.scope);
  if (url.origin !== scope.origin || !url.pathname.startsWith(scope.pathname)) return;
  const path = "./" + url.pathname.slice(scope.pathname.length);
  const entry = request.mode === "navigate" ? "./" : path;
  if (!FILES.includes(entry)) return;
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    return await cache.match(entry) ?? await fetch(request);
  })());
});
