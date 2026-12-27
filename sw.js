// Makes Paper Desk open without a connection. It only looks after its own files; every other page here goes straight to the network.
const NAME = "paper-desk-1", ROOT = new URL("./", self.location).pathname;
const SHELL = ["", "manifest.webmanifest", "paper/app.css", "paper/app.js", "paper/core.js", "paper/store.js", "paper/cloud.js", "paper/model.js", "paper/text.js", "paper/files.js", "paper/reader.js", "paper/samples.js", "paper/commands.js", "paper/features.js", "paper/view-home.js", "paper/view-page.js", "paper/view-chats.js", "paper/view-blackout.js", "paper/view-money.js", "paper/view-dates.js", "paper/view-compare.js", "paper/view-evidence.js", "paper/view-search.js", "paper/view-phone.js", "paper/view-about.js", "paper/icon-180.png", "paper/lib/archivo.woff2"];
self.addEventListener("install", (e) => { self.skipWaiting(); e.waitUntil(caches.open(NAME).then((c) => Promise.all(SHELL.map((f) => c.add(new Request(ROOT + f, { cache: "reload" })).catch(() => {}))))); });
self.addEventListener("activate", (e) => { e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k.startsWith("paper-desk-") && k !== NAME).map((k) => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url); if (e.request.method !== "GET" || u.origin !== self.location.origin || !u.pathname.startsWith(ROOT)) return;
  const rest = u.pathname.slice(ROOT.length); if (!(rest === "" || rest === "index.html" || rest === "manifest.webmanifest" || rest.startsWith("paper/"))) return;
  const key = ROOT + (rest === "index.html" ? "" : rest), keep = (r) => { if (r.ok && r.status === 200) { const copy = r.clone(); caches.open(NAME).then((c) => c.put(key, copy)).catch(() => {}); } return r; };
  if (rest.startsWith("paper/lib/")) { e.respondWith(caches.match(key).then((r) => r || fetch(e.request).then(keep))); return; } // big and never changing
  e.respondWith((async () => { const old = await caches.match(key), net = fetch(e.request, { cache: "no-cache" }).then(keep); if (!old) return net; net.catch(() => {}); return Promise.race([net.catch(() => old), new Promise((yes) => setTimeout(() => yes(old), 4000))]); })());
});
