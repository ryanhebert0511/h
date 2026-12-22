// Keeps what the page has already loaded, so it opens and reads with no signal.
// Big library files are kept until they change; the small files are refreshed whenever there is a connection.
const LIB = "ocrplus-lib-a52f83e45e0d", APP = "ocrplus-app";
self.addEventListener("install", (e) => e.waitUntil((async () => {
  const c = await caches.open(APP);
  await c.addAll(["./", "app.js", "reader.js", "web.py", "ocr_plus.py", "features.txt", "manifest.webmanifest", "icon-180.png", "icon-192.png"]);
  await (await caches.open(LIB)).add("lib/tesseract.min.js");     // the page loads this one before this file is in charge
  await self.skipWaiting();
})()));
self.addEventListener("activate", (e) => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith("ocrplus-") && k !== LIB && k !== APP) await caches.delete(k);
  await self.clients.claim();
})()));
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || !u.pathname.startsWith(new URL("./", location.href).pathname)) return;
  const lib = /\/(lib|voice)\//.test(u.pathname);
  e.respondWith((async () => {
    const c = await caches.open(lib ? LIB : APP), key = u.pathname.endsWith("/index.html") ? new URL("./", location.href).href : u.origin + u.pathname;
    if (lib) { const hit = await c.match(key); if (hit) return hit; }
    try {
      const r = await fetch(e.request);
      if (r.status === 200) await c.put(key, r.clone()).catch(() => {});
      return r.ok ? r : (await c.match(key)) || r;
    } catch (err) {
      const hit = await c.match(key);
      if (hit) return hit;
      throw err;
    }
  })());
});
