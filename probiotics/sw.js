/* Keeps a copy of the Probiotic field guide so it opens with no signal. The page always comes from the internet first, so a
   new version shows the next time it opens. It only handles the files listed here; every other folder on this site is left alone.
   Each file has a fingerprint: a version is saved whole and unmixed, or not at all. */
"use strict";
const BUILD = "2.1.0-7ee9e790a7", CACHE = "pfg-app-" + BUILD, FILES = {"": "bb19ea8884993f65", "manifest.webmanifest": "e0657e2330f86ab6", "icon-180.png": "006e1573701ced3f", "icon-192.png": "e42bd3a187720a3f", "icon-512.png": "b9aed003301abc2d", "icon-maskable-512.png": "7b584343986b880c", "gabarito.woff2": "d47c15d0736e8d89", "figtree.woff2": "85d7f36bea5381fb"};
const HOME = new URL("./", self.location).href;
const mark = async r => [...new Uint8Array(await crypto.subtle.digest("SHA-256", await r.arrayBuffer()))].slice(0, 8).map(b => b.toString(16).padStart(2, "0")).join("");
self.addEventListener("install", e => e.waitUntil((async () => {
  // Every file is read and checked first. If one is wrong this stops here, nothing is saved, and the next visit tries again.
  const got = await Promise.all(Object.entries(FILES).map(async ([f, want]) => {
    const r = await fetch(HOME + f + "?v=" + want, {cache: "reload"});
    if (!r.ok || await mark(r.clone()) !== want) throw new Error((f || "the page") + " is not the one that belongs to this version yet");
    return [HOME + f, await r.blob(), r.headers.get("Content-Type") || ""];
  }));
  try { const c = await caches.open(CACHE); for (const [at, body, type] of got) await c.put(at, new Response(body, {headers: {"Content-Type": type}})); }
  catch (x) { await caches.delete(CACHE); throw x; }
  // No skipWaiting and no claim on purpose: a new worker takes over when the app is closed, never while it is in use.
})()));
self.addEventListener("activate", e => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith("pfg-app-") && k !== CACHE) await caches.delete(k);
})()));
const kept = async f => (await caches.has(CACHE) && await (await caches.open(CACHE)).match(HOME + f)) || caches.match(HOME + f);
const html = body => new Response(body, {headers: {"Content-Type": "text/html; charset=utf-8"}});
/* The page is read whole before it is shown or saved. Saving a page while it is still arriving can leave the saved copy locked. */
async function page(e) {
  const fresh = fetch(HOME, {cache: "no-cache"}).then(async r => {
    if (!r.ok) throw new Error("not ready");
    const body = await r.blob(), keep = async () => { if (await caches.has(CACHE)) await (await caches.open(CACHE)).put(HOME, html(body)); };
    try { e.waitUntil(keep().catch(() => {})); } catch (x) { /* it arrived after the saved copy was already shown */ }
    return html(body);
  });
  const slow = new Promise(done => setTimeout(done, 3500, null));
  try { const r = await Promise.race([fresh, slow]); if (r) return r; } catch (x) { const old = await kept(""); if (old) return old; throw x; }
  fresh.catch(() => {}); return (await kept("")) || fresh;
}
self.addEventListener("fetch", e => {
  const q = e.request, u = new URL(q.url), at = u.origin + u.pathname;
  if (q.method !== "GET" || !at.startsWith(HOME)) return;
  if (q.mode === "navigate") { if (at === HOME || at === HOME + "index.html") e.respondWith(page(e)); return; }
  const f = at.slice(HOME.length);
  if (f && f in FILES && !u.search) e.respondWith(kept(f).then(r => r || fetch(q)));
});
