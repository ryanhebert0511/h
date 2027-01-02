// Starts Tesseract's own worker. When its engine finds no room in memory, that one keeps it to itself and the page would wait for good. Here it is passed on as an error.
self.addEventListener("unhandledrejection", (e) => { setTimeout(() => { throw e.reason instanceof Error ? e.reason : new Error(String(e.reason)); }); });
importScripts("lib/worker.min.js");
