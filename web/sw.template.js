const CACHE_PREFIX = "ridicak-volne-preview-";
const CACHE = CACHE_PREFIX + "__BUILD_HASH__";
const FILES = __BUILD_FILES__;
const MEDIA = new Set(__BUILD_MEDIA__);

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await cache.addAll(FILES.filter((path) => !path.startsWith("./media/"))
      .map((path) => new Request(path, { cache: "reload" })));
    await Promise.all(FILES.filter((path) => path.startsWith("./media/")).map(async (path) => {
      // Question images have content-addressed paths, so an older release can supply them.
      const existing = await caches.match(path);
      if (existing) {
        await cache.put(path, existing);
      } else {
        await cache.add(new Request(path, { cache: "reload" }));
      }
    }));
    await self.skipWaiting();
  })());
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
  if (request.mode === "navigate") {
    event.respondWith((async () => {
      try {
        return await fetch(request, { cache: "no-cache" });
      } catch {
        const cache = await caches.open(CACHE);
        return await cache.match("./") ?? Response.error();
      }
    })());
    return;
  }
  if (!FILES.includes(path) && !MEDIA.has(path)) return;
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const cached = await cache.match(path);
    if (cached) return cached;
    const response = await fetch(request);
    if (MEDIA.has(path) && response.ok && response.headers.get("Content-Type")?.startsWith("image/")) {
      await cache.put(path, response.clone()).catch(() => {});
    }
    return response;
  })());
});
