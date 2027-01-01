/* Lets Key Desk open without a connection. It looks after this page's own files only. The page and version.json
   come from the network when there is one, so an update is never hidden; the copy kept here is for when there is none.
   build_page.py writes this file from site/sw.js.in. */
var NAME = "key-desk-91bfafdd37a7";
var ROOT = new URL("./", self.location).pathname;
var KEEP = ["", "manifest.webmanifest", "icon-180.png", "icon-512.png"];

self.addEventListener("install", function (event) {
  self.skipWaiting();
  event.waitUntil(caches.open(NAME).then(function (cache) {
    return Promise.all(KEEP.map(function (name) {
      return cache.add(new Request(ROOT + name, { cache: "reload" })).catch(function () {});
    }));
  }));
});

self.addEventListener("activate", function (event) {
  event.waitUntil(caches.keys().then(function (names) {
    return Promise.all(names.filter(function (name) { return name.indexOf("key-desk-") === 0 && name !== NAME; }).map(function (name) { return caches.delete(name); }));
  }).then(function () { return self.clients.claim(); }));
});

self.addEventListener("fetch", function (event) {
  var url = new URL(event.request.url), name = url.pathname.slice(ROOT.length);
  if (event.request.method !== "GET" || url.origin !== self.location.origin || url.pathname.indexOf(ROOT) !== 0) return;
  if (name === "index.html") name = "";
  if (KEEP.indexOf(name) < 0 || event.request.cache === "no-store") return;   /* the page's own look at version.json asks with no-store */
  event.respondWith(new Promise(function (answer, refuse) {
    var done = false;
    function kept() { return caches.match(ROOT + name).then(function (old) { if (old && !done) { done = true; answer(old); } return Boolean(old); }); }
    var slow = setTimeout(kept, 4000);
    fetch(event.request, { cache: "no-cache" }).then(function (fresh) {
      clearTimeout(slow);
      if (fresh.ok) { var copy = fresh.clone(); caches.open(NAME).then(function (cache) { return cache.put(ROOT + name, copy); }).catch(function () {}); }
      if (!done) { done = true; answer(fresh); }
    }, function (error) {
      clearTimeout(slow);
      kept().then(function (found) { if (!found && !done) { done = true; refuse(error); } });
    });
  }));
});
