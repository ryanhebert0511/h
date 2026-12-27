// Makes Paper Desk open without a connection. It only looks after its own files; every other page here goes straight to the network.
// FILES has the fingerprint of each one (written by checks/make_desk.py): a version is taken in whole and unmixed, or not at all.
const FILES = {"": "2f9f9a2dd6630506", "manifest.webmanifest": "e1b965b955ee6d65", "paper/app.css": "e58704752d071cd4", "paper/app.js": "6a46bf35619a6498", "paper/cloud.js": "d0966779f923cbce", "paper/commands.js": "1faf27baf2e84201", "paper/core.js": "cd6468adb2b6d981", "paper/features.js": "62d1468eb66c8779", "paper/files.js": "4cb245a41bc2e990", "paper/model.js": "e9ef3d1067e0fa01", "paper/reader.js": "eb46722783b05f42", "paper/samples.js": "a1be2134c4340f10", "paper/sound.js": "0b31211ddb155ceb", "paper/start.js": "3b3f2aac59646d9c", "paper/store.js": "ca5be35e4972624c", "paper/text.js": "0ca8aa2cde0bc719", "paper/view-about.js": "a778980208e87d51", "paper/view-blackout.js": "d3f971168d66523d", "paper/view-chats.js": "89cbf59def1ec612", "paper/view-compare.js": "eef6f0e230e93714", "paper/view-dates.js": "06ed4b3b79340967", "paper/view-evidence.js": "c012ecd1a9801164", "paper/view-home.js": "b19a9120fef52105", "paper/view-money.js": "f3713c8a6f2de567", "paper/view-page.js": "5c7e897dcdf3d7d8", "paper/view-phone.js": "c437aea5419af564", "paper/view-search.js": "7f6ebd9c244c40c8", "paper/icon-180.png": "30e1c11badbab5e0", "paper/lib/archivo.woff2": "39e5ac09cbca157a"}; const VERSION = "0c81f2b9479f";
const NAME = "paper-desk-" + VERSION, LIB = "paper-desk-lib-1", OLD = "paper-desk-1", ROOT = new URL("./", self.location).pathname;
const mark = async (r) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", await r.arrayBuffer()))].slice(0, 8).map((b) => b.toString(16).padStart(2, "0")).join("");
self.addEventListener("install", (e) => e.waitUntil((async () => {
  const c = await caches.open(NAME), list = Object.entries(FILES);
  try {
    await Promise.all(list.map(async ([f, want]) => { const r = await fetch(`${ROOT}${f}?v=${want}`, { cache: "reload" }); if (!r.ok || await mark(r.clone()) !== want) throw new Error(f + " isn't the one that belongs here yet"); await c.put(ROOT + f, new Response(await r.blob(), { headers: { "Content-Type": r.headers.get("Content-Type") || "", "Cache-Control": "no-cache" } })); }));
  } catch (x) { await caches.delete(NAME); throw x; } // tried again at the next visit
})()));
self.addEventListener("activate", (e) => e.waitUntil((async () => {
  if (await caches.has(OLD)) { const from = await caches.open(OLD), to = await caches.open(LIB); for (const k of await from.keys()) if (new URL(k.url).pathname.startsWith(ROOT + "paper/lib/") && !k.url.endsWith("archivo.woff2")) { const r = await from.match(k); if (r) await to.put(k, r); } }
  for (const k of await caches.keys()) if (k.startsWith("paper-desk-") && k !== NAME && k !== LIB) await caches.delete(k);
  await self.clients.claim();
})()));
self.addEventListener("message", (e) => { if (e.data === "start") self.skipWaiting(); });
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url); if (e.request.method !== "GET" || u.origin !== self.location.origin || !u.pathname.startsWith(ROOT) || e.request.headers.has("range")) return;
  const rest = u.pathname.slice(ROOT.length), f = rest === "index.html" ? "" : rest; if (f in FILES) { e.respondWith(caches.open(NAME).then((c) => c.match(ROOT + f)).then((r) => r || fetch(e.request))); return; }
  if (rest.startsWith("paper/lib/")) e.respondWith((async () => { const c = await caches.open(LIB), old = await c.match(ROOT + rest); if (old) return old; const r = await fetch(e.request); if (r.status === 200) { const copy = r.clone(); e.waitUntil(c.put(ROOT + rest, copy).catch(() => {})); } return r; })()); // big and never changing
});
