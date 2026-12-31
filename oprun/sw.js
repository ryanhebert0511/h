/* Keeps a copy of the oprun page so it opens with no signal. The page comes from the internet
   first, so a new version shows the next time it opens; after four seconds without an answer the
   saved copy is used. Only this page and its icons are handled. Everything else, and every other
   folder on this site, is left alone. build.py fills in the name below. */
"use strict";
var CACHE = "oprun-site-da337795771f";
var FILES = ["./", "manifest.webmanifest", "zilla.woff2", "icon-180.png", "icon-192.png", "icon-512.png", "icon-maskable-512.png"];
var HOME = new URL("./", self.location).href;

self.addEventListener("install", function (event) {
  event.waitUntil(caches.open(CACHE).then(function (cache) {
    return cache.addAll(FILES.map(function (name) { return new Request(name, { cache: "reload" }); }));
  }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener("activate", function (event) {
  event.waitUntil(caches.keys().then(function (names) {
    return Promise.all(names.filter(function (name) { return name.indexOf("oprun-site-") === 0 && name !== CACHE; })
      .map(function (name) { return caches.delete(name); }));
  }).then(function () { return self.clients.claim(); }));
});

function saved(name) {
  return caches.open(CACHE).then(function (cache) { return cache.match(name); });
}

function page() {
  var fresh = fetch(HOME, { cache: "no-cache" }).then(function (reply) {
    if (!reply.ok) { throw new Error("not ready"); }
    var copy = reply.clone();
    return caches.open(CACHE).then(function (cache) { return cache.put("./", copy); })
      .then(function () { return reply; }, function () { return reply; });
  });
  var patience = new Promise(function (resolve) { setTimeout(resolve, 4000, null); });
  function fallback(error) {
    return saved("./").then(function (copy) { if (copy) { return copy; } if (error) { throw error; } return fresh; });
  }
  return Promise.race([fresh, patience]).then(function (reply) { return reply || fallback(); }, fallback);
}

self.addEventListener("fetch", function (event) {
  var request = event.request, address = new URL(request.url), path = address.origin + address.pathname;
  if (request.method !== "GET") { return; }
  if (request.mode === "navigate") {
    if (path === HOME || path === HOME + "index.html") { event.respondWith(page()); }
    return;
  }
  if (FILES.slice(1).some(function (name) { return path === HOME + name; })) {
    event.respondWith(saved(path).then(function (copy) { return copy || fetch(request); }));
  }
});
