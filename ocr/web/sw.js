// Keeps the page on the phone, so it opens at once and works with no signal.
// The page's own files come as one set. Each is checked against its fingerprint before the new version takes over; if one arrives broken, the old version stays.
// The big library files are fetched when they are first needed, checked the same way, and kept until they change.
const APP = "ocrplus-app-@@BUILD@@", LIB = "ocrplus-lib-@@LIB@@", SHELL = @@FILES@@, PARTS = @@PARTS@@;      // file: SHA-256
const root = new URL("./", location.href).href, full = (f) => new URL(f, root).href, rest = (ms) => new Promise((k) => setTimeout(k, ms));
const print = async (b) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", b))].map((x) => x.toString(16).padStart(2, "0")).join("");
const made = (b, type) => new Response(b, { headers: { "content-type": type || "application/octet-stream", "content-length": String(b.byteLength) } });
async function fetched(f, sum) {                       // -> the file, exactly as it was published, or an error
  for (let go = 1; ; go++) {
    try {
      const r = await fetch(`${full(f)}?v=@@BUILD@@${go > 1 ? "." + go : ""}`, { cache: "no-store" }); if (!r.ok) throw new Error(`${f} answered ${r.status}`);
      const b = await r.arrayBuffer(); if (await print(b) !== sum) throw new Error(`${f} arrived changed`);
      return made(b, r.headers.get("content-type"));
    } catch (e) { if (go === 3) throw e; await rest(go * 800); }
  }
}
self.addEventListener("install", (e) => e.waitUntil((async () => {
  const all = await Promise.all(Object.entries(SHELL).map(async ([f, sum]) => [full(f), await fetched(f, sum)])), c = await caches.open(APP);
  for (const [u, r] of all) await c.put(u, r);
  const l = await caches.open(LIB), t = "lib/tesseract.min.js";                            // the page loads this one before this file is in charge
  if (!(await l.match(full(t)))) await l.put(full(t), await fetched(t, PARTS[t]));
  await self.skipWaiting();
})()));
// what an older version already downloaded and hasn't changed is taken over instead of fetched again
async function takeOver() {
  const want = new Map(Object.entries(PARTS).map(([f, sum]) => [sum, f])), to = await caches.open(LIB);
  for (const k of await caches.keys()) {
    const ours = k.startsWith("ocrplus-lib-") && k !== LIB, model = k === "transformers-cache"; if (!ours && !model) continue;
    const from = await caches.open(k);
    for (const q of await from.keys()) {
      if (model && !q.url.includes("onnx-community/whisper-tiny.en/")) continue;           // another page of this address may keep its own things there
      try { const r = await from.match(q), b = await r.arrayBuffer(), f = want.get(await print(b)); if (f && !(await to.match(full(f)))) await to.put(full(f), made(b, r.headers.get("content-type"))); } catch { /* it is fetched again when it's needed */ }
      await from.delete(q);
    }
    if (ours) await caches.delete(k);
  }
}
self.addEventListener("activate", (e) => e.waitUntil((async () => {
  await takeOver().catch(() => {});
  for (const k of await caches.keys()) if (k.startsWith("ocrplus-") && k !== LIB && k !== APP) await caches.delete(k);
  await self.clients.claim();
})()));
const busy = new Map();                                 // the same big file asked for twice at once is fetched once
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url), key = u.origin + u.pathname.replace(/\/index\.html$/, "/");
  const odd = e.request.mode === "navigate" && key.startsWith(root) && key.slice(root.length).match(/^%23([\w./-]{0,80})$/i); if (odd) return e.respondWith(Response.redirect(root + "#" + odd[1], 302));      // a-Shell writes a # as %23, and GitHub would say "not found"
  if (e.request.method !== "GET" || !key.startsWith(root) || u.searchParams.has("part")) return;      // ?part: the installer fetches, checks and keeps those itself, to show how far it is
  const f = key.slice(root.length), sum = PARTS[f];
  e.respondWith((async () => {
    const hit = await (await caches.open(sum ? LIB : APP)).match(key); if (hit) return hit;
    if (!sum) return fetch(e.request);
    let p = busy.get(f); if (!p) { p = fetched(f, sum).then(async (r) => { await (await caches.open(LIB)).put(key, r.clone()).catch(() => {}); return r; }).finally(() => busy.delete(f)); busy.set(f, p); }
    return (await p).clone();
  })().catch(() => Response.error()));
});
