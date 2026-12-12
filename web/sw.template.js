const CACHE_PREFIX = "ridicak-volne-preview-";
const CACHE = CACHE_PREFIX + "__BUILD_HASH__";
const INTEGRITY = __BUILD_INTEGRITY__;
const FILES = __BUILD_FILES__;
const MEDIA = new Set(__BUILD_MEDIA__);

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE);
      await cache.addAll(
        FILES.filter((path) => !path.startsWith("./media/")).map(
          (path) => new Request(path, { cache: "reload", integrity: INTEGRITY[path] }),
        ),
      );
      await Promise.all(
        FILES.filter((path) => path.startsWith("./media/")).map(async (path) => {
          // Question images have content-addressed paths, so an older release can supply them.
          const existing = await caches.match(path);
          if (existing) {
            await cache.put(path, existing);
          } else {
            await cache.add(new Request(path, { cache: "reload" }));
          }
        }),
      );
      // Keep the installed version waiting while an older tab is using its shell.
      // Reuse already cached optional images by content hash, without downloading them.
      const keys = await caches.keys();
      for (const key of keys.filter((name) => name.startsWith(CACHE_PREFIX) && name !== CACHE)) {
        const previous = await caches.open(key);
        for (const request of await previous.keys()) {
          const path = "./" + request.url.slice(self.registration.scope.length);
          if (!MEDIA.has(path)) continue;
          const response = await previous.match(request);
          if (response) await cache.put(request, response);
        }
      }
    })(),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(
        keys.filter((key) => key.startsWith(CACHE_PREFIX) && key !== CACHE).map((key) => caches.delete(key)),
      );
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  const scope = new URL(self.registration.scope);
  if (url.origin !== scope.origin || !url.pathname.startsWith(scope.pathname)) return;
  const path = "./" + url.pathname.slice(scope.pathname.length);
  if (request.mode === "navigate") {
    event.respondWith(
      (async () => {
        const cache = await caches.open(CACHE);
        return (await cache.match("./")) ?? fetch(request);
      })(),
    );
    return;
  }
  if (!FILES.includes(path) && !MEDIA.has(path)) return;
  event.respondWith(
    (async () => {
      const cache = await caches.open(CACHE);
      const cached = await cache.match(path);
      if (cached) return cached;
      const response = await fetch(request);
      if (MEDIA.has(path) && response.ok && response.headers.get("Content-Type")?.startsWith("image/")) {
        await cache.put(path, response.clone()).catch(() => {});
      }
      return response;
    })(),
  );
});
