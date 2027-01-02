// Keeps the page on the phone, so it opens at once and works with no signal.
// The page's own files come as one set. Each is checked against its fingerprint before the new version takes over; if one arrives broken, the old version stays.
// The big library files are fetched when they are first needed, checked the same way, and kept until they change.
const APP = "ocrplus-app-315f9fa0b3dd", LIB = "ocrplus-lib-8eefac759bc2", SHELL = {"./": "b9beaa99b2b4100d6681614ca392d184fcd5ba88c871d62c5a4eeb4c84a15f6c", "app.css": "2d52e5d50ac33fb08943edc2dca6916d666a4a41d8df52d21beba4104536f33e", "franklin.woff2": "73e6e36e718583f9d7f6bff4cb3ff0dfd9a93685908e3fdaffc770e6cd9c57fc", "check.mp4": "200252a18f6cfa12c79bef6b28bf55aa6ba7317be16f8e1254049b1a183ec434", "reader.js": "2cc447108b4987add339372fed9ceb9010656e9affc65456352a7d3cc92ec70e", "web.py": "450533c76662ca3299506e7211f359fe8508dacd79ab6ef899071b529f2632f3", "ocr_plus.py": "bfaf296929cb481f79ab43572b87b71e96b967f034475dc73ed8a76f41957f68", "features.txt": "e43ff162992db8dfcc6c262f74066b2f64f3ca0df410f035fe7c646d51476a0a", "entries.txt": "772e3c1de234b995e9458c0ce86c23e8dc6774dd918e784a0f9c298299945efb", "parts.json": "34fcba2a9c7827a75c611867b546674414a23493eaff338116aabbfbc8723416", "manifest.webmanifest": "e3ca341b87e6f2f2fbd64d32332b80c089c08d6ae0a609a732882ad92fb61cee", "ready.webmanifest": "762f635ec26248c35f96b0c30f2d4180737d2687b5e8b0c5bde862a67eb36b41", "icon-180.png": "7df3b88e3aea212e6c3bdd3c61ffcf53c8197be99afc154f1856c53cb10d4335", "icon-192.png": "5e06245f6ecc58564d1caf28bc1ceac2e917b349bc8124ccfd59c74772515491", "app/charts.js": "d101836a8d727c6131ee473b9dd5f4cc4088ab2acb96be13ef6a9553732c4a2e", "app/core.js": "fd6d73dced69bf8d22fe782c74665e6b001c6dc0244c5378787f16c4234a8b5b", "app/db.js": "06533e6764e916f1a4fce3dc226ceaf675c11e28206f17900ae563591c6d6e5f", "app/demo.js": "59cb5a3402b414fdfe969e3f3c058e6ecbc5d0a59f76213be8e76f7f288a80e1", "app/desk.js": "d26c802cb8a3127f7742951cc693f460e7d73c79132bf92a302545c8ee38181e", "app/engine.js": "5f5ed1a4955264b95a4171731ddd64a69543dd122351a2636ff302429372ee45", "app/guide.js": "804689549317d7ae59b41420957610fd26a0ca110fdf492152fc89bece7507ac", "app/main.js": "8ec2cc298e43c04cd604be41fc33a8f22ab1aa7f883062c145db902697088180", "app/more.js": "1259051ed10b905b3644043764eec4415df99ec7b3c51d1de457eefaf10a03f4", "app/papers.js": "fdd4b2f60b878f958e88e09b411f24ae22a126cb77efab6e57330312563ac7c9", "app/pdf.js": "c7aaa4caa41fe06394a1b09eded1e735cfd568e4394568406a049ba3efe82340", "app/qr.js": "f9e0c396bdbcb26634393442afe26b4693ef1a71b0d4c6388258e7e0af1d13b9", "app/record.js": "3289feae5dcfa8194e1547201b809b43e1f0ba1b07817c2ade664a01276e023e", "app/reply.js": "6a2be7600aadd633113b629e92c471588bdf10883b49a666f27afe74a66aeb87", "app/ruled.js": "c19668f78d6889c2b867227fc510cc04d5865d5f212c4ecfc568ec8052f1a9f3", "app/setup.js": "6302c51857dd7e47230e16eb20c0bea5e656eee63d6049b76f16f66ca0786762", "app/sha.js": "6feade4d0b22e975cda54a3b23aadd7ecf4f9ef3577b26c66dcabf7ade402225", "app/start.js": "48e6cef53415c5ccfb33c3429afa88c9050a7aec30aceb37f79658df3272f4ed", "app/state.js": "848c42af58d8d2e2d1db2ce49017950087a6d4ebbfbc65017b675050f4ad8d21", "app/timeline.js": "d94ab6229eec6194ce43b9e4a067416b5e2757520332f65a60a47334c963d713", "app/tools.js": "7288cd6f93fd465ff6de7c062c15a974f34b09215432f3bc85518d1316fcb9db", "app/views.js": "565f7ae301b647925aafcde9befcead5ee0d83e2aa1e4e48c153b289d0dad3f4", "app/words.js": "1c24c7de779b870d48b8d83cb625f3b44baf0cd7b8b430a6d9c316ad7311c4b4"}, PARTS = {"lib/eng.traineddata.gz": "45b4cb346724ac1774f1c36f42f182b887bcdb28ebe63e6fff90ac41f3fcff91", "lib/pyodide-lock.json": "8a70a11baceb44fe9ff4e6100bb7744dc6535f77bd8a064595b087ee2db30e24", "lib/pyodide.asm.mjs": "22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972", "lib/pyodide.asm.wasm": "e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329", "lib/pyodide.mjs": "f126304e074782d62ef847d3f2d6c4e89872fa265b6d0e5ec8abdcb0699caf3d", "lib/python_stdlib.zip": "2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28", "lib/tesseract-core-lstm.wasm.js": "eef5f8b2f8e20e150680b20adaec4a60babafee3adbe8a94583c81fee46e8680", "lib/tesseract-core-relaxedsimd-lstm.wasm.js": "861a536cf9ef8e63cb644d57bab39c388f37f7d6b6f60024b741c5f6b39a59b3", "lib/tesseract-core-simd-lstm.wasm.js": "c58b46a4c796c0b8afccf77591d5b875b6896b45d402bbce8caa6f5362447b38", "lib/tesseract.min.js": "6795ee3bde03681e64fa4ddd747c4d9acb388bb9f5e35870fe71dd22feaa1ea1", "lib/worker.min.js": "f113187fae220d9f895d7bd28d2b94d7640261ae91031b0d6005c2773fcb9861", "pdf/pdf-lib.mjs": "d4eb0a531a98f128b166a4a2795a29c0864d5c830a151e214c67326d11d537b3", "pdf/pdf.min.mjs": "3a88402882cfa3e7e72c2c9b5149f52f0f88baf1c5b62aa11a41abdbc2072440", "pdf/pdf.worker.min.mjs": "1e64c8240e54735ec5913b37acd5134747799cb8c6bb3777c70adbc01232d2aa", "pdf/wasm/jbig2.wasm": "466f45c2a61a698152fb5400c27e56ff2ceb73dcb71fde3fc366a502308eaab0", "pdf/wasm/jbig2_nowasm_fallback.js": "70150223396487e1ccfef7eac61fc780074ad7fcc9e843b702a8a3bc23107494", "pdf/wasm/openjpeg.wasm": "7ea4b2b04613370ad4e9c1162da750cc88b4b176eac0d0c164b3caff23fc0a46", "pdf/wasm/openjpeg_nowasm_fallback.js": "2855f1590e7fd7abbbf204cd13a5c09d30c92fe2c9313fb72b64aa763fe8b4f3", "pdf/wasm/qcms_bg.wasm": "663d86126d5f5fcb1c61490f94353e2a8375660b8c5498ab3ebab5a34b08800e", "voice/model/config.json": "251ea843b5901a99efa58c0b99b8052c6019aa3e7d2baf46693a1128ff606233", "voice/model/generation_config.json": "7b2e8451ed5f118e75fdd991409d72119d21d2fef1eba9723f68fb9c57fe5dc9", "voice/model/onnx/decoder_model_merged_quantized.onnx": "c0592d0749413c960569e1c7fb806b060d5d18f3ebad4a95cbf9a77dc6e9be52", "voice/model/onnx/encoder_model_quantized.onnx": "e93ec822f16a8fd264e7de972ad17d615ea7334b75a52d54c50c2e18dd503a25", "voice/model/preprocessor_config.json": "a6a76d28c93edb273669eb9e0b0636a2bddbb1272c3261e47b7ca6dfdbac1b8d", "voice/model/tokenizer.json": "5eb60cec1e77aeeb6869a2bb5a8e01a84c3fe5d072d75369343021fe6f5310d0", "voice/model/tokenizer_config.json": "93879c3dccdd4b976f709acd85b44778873f30c275e67026f30ca1e4c975230c", "voice/ort-wasm-simd-threaded.mjs": "c57ca56328877353a575e51bbca6f18450027d6c9bf2307a2cb2c41363b4de9f", "voice/ort-wasm-simd-threaded.wasm": "06ba057753da3847e4c24f02d91ab133455b0817c69a44993a9a53a2146df9e3", "voice/voice.js": "bc1fde1f0a7d794d77560677a8824039cfac824eea4fabadcbc0654f76f982ce"};      // file: SHA-256
const root = new URL("./", location.href).href, full = (f) => new URL(f, root).href, rest = (ms) => new Promise((k) => setTimeout(k, ms));
const print = async (b) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", b))].map((x) => x.toString(16).padStart(2, "0")).join("");
const made = (b, type) => new Response(b, { headers: { "content-type": type || "application/octet-stream", "content-length": String(b.byteLength) } });
async function fetched(f, sum) {                       // -> the file, exactly as it was published, or an error
  for (let go = 1; ; go++) {
    try {
      const r = await fetch(`${full(f)}?v=315f9fa0b3dd${go > 1 ? "." + go : ""}`, { cache: "reload" }); if (!r.ok) throw new Error(`${f} answered ${r.status}`);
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
