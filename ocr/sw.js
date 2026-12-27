// Keeps the page on the phone, so it opens at once and works with no signal.
// The page's own files come as one set: a new version is fetched whole, then takes over. Big library files are kept until they change.
const LIB = "ocrplus-lib-a52f83e45e0d", APP = "ocrplus-app-f948b7fcce08", SHELL = ["./", "app.css", "franklin.woff2", "check.mp4", "reader.js", "web.py", "ocr_plus.py", "features.txt", "entries.txt", "manifest.webmanifest", "icon-180.png", "icon-192.png", "app/charts.js", "app/core.js", "app/db.js", "app/demo.js", "app/engine.js", "app/guide.js", "app/main.js", "app/more.js", "app/papers.js", "app/pdf.js", "app/qr.js", "app/record.js", "app/reply.js", "app/state.js", "app/tools.js", "app/views.js"];
const root = new URL("./", location.href).href;
self.addEventListener("install", (e) => e.waitUntil((async () => {
  const c = await caches.open(APP);
  await Promise.all(SHELL.map(async (f) => { const u = new URL(f, root).href, r = await fetch(u, { cache: "reload" }); if (!r.ok) throw new Error(f); await c.put(u, r); }));
  const l = await caches.open(LIB), t = root + "lib/tesseract.min.js";                    // the page loads this one before this file is in charge
  if (!(await l.match(t))) await l.add(t);
  await self.skipWaiting();
})()));
self.addEventListener("activate", (e) => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith("ocrplus-") && k !== LIB && k !== APP) await caches.delete(k);
  await self.clients.claim();
})()));
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url), key = u.origin + u.pathname.replace(/\/index\.html$/, "/");
  if (e.request.method !== "GET" || !key.startsWith(root)) return;
  const lib = /\/(lib|voice|pdf)\//.test(u.pathname);
  e.respondWith((async () => {
    const c = await caches.open(lib ? LIB : APP), hit = await c.match(key);
    if (hit) return hit;
    const r = await fetch(e.request);
    if (lib && r.status === 200) await c.put(key, r.clone()).catch(() => {});
    return r;
  })());
});
