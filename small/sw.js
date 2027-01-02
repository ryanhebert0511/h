// Keeps the page on the phone, so it opens at once and works with no signal.
// The page's own files come as one set. Each is checked against its fingerprint before the new version takes over; if one arrives broken, the old version stays.
// The big library files are fetched when they are first needed, checked the same way, and kept until they change.
const APP = "ocrplus-app-9e84d16a818a", LIB = "ocrplus-lib-8eefac759bc2", SHELL = {"./": "6a588188378f581454a179aea38189876377dfc1ceba5faa9086c3db26b3dddc", "app.css": "5fa2c7ff14726863410d4a4f136413156ffd5db751255b6b31fc24d6074d9e70", "franklin.woff2": "73e6e36e718583f9d7f6bff4cb3ff0dfd9a93685908e3fdaffc770e6cd9c57fc", "check.mp4": "200252a18f6cfa12c79bef6b28bf55aa6ba7317be16f8e1254049b1a183ec434", "reader.js": "74bc0bc56f9cc4686bc994cf76a7d9ae225e5eaf07241a71ae3666ab9a9c18b5", "letters.js": "e5d2d75ac16ca256e1cb7078892dde525419d207da6ff1a7c0cce9d569e293a4", "web.py": "450533c76662ca3299506e7211f359fe8508dacd79ab6ef899071b529f2632f3", "ocr_plus.py": "f55fe919df4c4d07e1d2a423909a860775aadb2d91d7e887a7d16bfc92635647", "features.txt": "e43ff162992db8dfcc6c262f74066b2f64f3ca0df410f035fe7c646d51476a0a", "entries.txt": "772e3c1de234b995e9458c0ce86c23e8dc6774dd918e784a0f9c298299945efb", "parts.json": "dfbec53a12ed1f8733af6c930e006b030154c24b3da2c7242848798ee4a709ca", "manifest.webmanifest": "e3ca341b87e6f2f2fbd64d32332b80c089c08d6ae0a609a732882ad92fb61cee", "ready.webmanifest": "762f635ec26248c35f96b0c30f2d4180737d2687b5e8b0c5bde862a67eb36b41", "icon-180.png": "7df3b88e3aea212e6c3bdd3c61ffcf53c8197be99afc154f1856c53cb10d4335", "icon-192.png": "5e06245f6ecc58564d1caf28bc1ceac2e917b349bc8124ccfd59c74772515491", "app/charts.js": "3f66f5e17b830ffee89cdb48164c31db9fcd409b95ae88110bfaa4103784577c", "app/core.js": "3816ffae5eca0643a288cb0692ca3b1713e8dcfbf33525624eb68af398c7b8b9", "app/db.js": "ffb349eb824f1fafde34e7ec56d604fa9a85f1f229683e793a50d845c57b1c8b", "app/demo.js": "e289f4230debf27fc4efe171c1c9c83fd4684180bf6adde9b3ea744d6aad5891", "app/desk.js": "fd4349f64e07c0d77f340dfb2d827389db3d8e19502381a3bbfbb32777bc060c", "app/engine.js": "3ddfc43db680cb241b2786242f44e5a5c9cdf54bdbf23e297b941bfe83d85304", "app/guide.js": "ccf9992939cec164aa0c23a147baa38caf6a8ea4c7751a241f3fa9a56fb775a5", "app/main.js": "7874f0ac50b99543de347c49d683050439d0620e33ab10b89fdc6dbf11f830f4", "app/more.js": "95e489bd8290d30fb90b2f7f271410fadc133dbedc2c9e57dfe3d908f85550e3", "app/papers.js": "e003ab84a45b97df444535312710a3e276a70a7719cd59d1aa8f67a179362bed", "app/pdf.js": "c7aaa4caa41fe06394a1b09eded1e735cfd568e4394568406a049ba3efe82340", "app/qr.js": "f9e0c396bdbcb26634393442afe26b4693ef1a71b0d4c6388258e7e0af1d13b9", "app/record.js": "21697cbbff4659fc4a53688da5debc760811798af8ad088d8ad3bc697921237d", "app/reply.js": "423e0f62097a93c1753c50b24c90d539b5775ef5c5517db083777811ae181364", "app/ruled.js": "c19668f78d6889c2b867227fc510cc04d5865d5f212c4ecfc568ec8052f1a9f3", "app/setup.js": "9aec74f373d52d98cdbdc557d918fdb034f7a9020390baedbf9bd841f746d34b", "app/sha.js": "6feade4d0b22e975cda54a3b23aadd7ecf4f9ef3577b26c66dcabf7ade402225", "app/start.js": "074050fb6c5be9d40c198c5f2ab241b22055b63057144cac826a43d3b569c6fe", "app/state.js": "d2f2efe0b854d713c018b2b8f55c8f8f3c1f50ee225bcbb5c46861834f6b4c27", "app/timeline.js": "60a85e46052c3d6d0c957f3a4e3161abc0a524d8d961dc1dfb2f436bc919dece", "app/tools.js": "f5153ec636027cf1ceb20f6f5f4563cf6871da86665dad9b9434b41a363a2583", "app/views.js": "b55e57d967d930eabdea2e65085d1a0abe2c5b6acce7e769ad35aa5f6d8cbbe5", "app/words.js": "11a6d6c529951d9b765a9111661526793b615c6d8cf6b52c2fb1ce0303824f00"}, PARTS = {"lib/eng.traineddata.gz": "45b4cb346724ac1774f1c36f42f182b887bcdb28ebe63e6fff90ac41f3fcff91", "lib/pyodide-lock.json": "8a70a11baceb44fe9ff4e6100bb7744dc6535f77bd8a064595b087ee2db30e24", "lib/pyodide.asm.mjs": "22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972", "lib/pyodide.asm.wasm": "e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329", "lib/pyodide.mjs": "f126304e074782d62ef847d3f2d6c4e89872fa265b6d0e5ec8abdcb0699caf3d", "lib/python_stdlib.zip": "2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28", "lib/tesseract-core-lstm.wasm.js": "eef5f8b2f8e20e150680b20adaec4a60babafee3adbe8a94583c81fee46e8680", "lib/tesseract-core-relaxedsimd-lstm.wasm.js": "861a536cf9ef8e63cb644d57bab39c388f37f7d6b6f60024b741c5f6b39a59b3", "lib/tesseract-core-simd-lstm.wasm.js": "c58b46a4c796c0b8afccf77591d5b875b6896b45d402bbce8caa6f5362447b38", "lib/tesseract.min.js": "6795ee3bde03681e64fa4ddd747c4d9acb388bb9f5e35870fe71dd22feaa1ea1", "lib/worker.min.js": "f113187fae220d9f895d7bd28d2b94d7640261ae91031b0d6005c2773fcb9861", "pdf/pdf-lib.mjs": "d4eb0a531a98f128b166a4a2795a29c0864d5c830a151e214c67326d11d537b3", "pdf/pdf.min.mjs": "3a88402882cfa3e7e72c2c9b5149f52f0f88baf1c5b62aa11a41abdbc2072440", "pdf/pdf.worker.min.mjs": "1e64c8240e54735ec5913b37acd5134747799cb8c6bb3777c70adbc01232d2aa", "pdf/wasm/jbig2.wasm": "466f45c2a61a698152fb5400c27e56ff2ceb73dcb71fde3fc366a502308eaab0", "pdf/wasm/jbig2_nowasm_fallback.js": "70150223396487e1ccfef7eac61fc780074ad7fcc9e843b702a8a3bc23107494", "pdf/wasm/openjpeg.wasm": "7ea4b2b04613370ad4e9c1162da750cc88b4b176eac0d0c164b3caff23fc0a46", "pdf/wasm/openjpeg_nowasm_fallback.js": "2855f1590e7fd7abbbf204cd13a5c09d30c92fe2c9313fb72b64aa763fe8b4f3", "pdf/wasm/qcms_bg.wasm": "663d86126d5f5fcb1c61490f94353e2a8375660b8c5498ab3ebab5a34b08800e", "voice/model/config.json": "251ea843b5901a99efa58c0b99b8052c6019aa3e7d2baf46693a1128ff606233", "voice/model/generation_config.json": "7b2e8451ed5f118e75fdd991409d72119d21d2fef1eba9723f68fb9c57fe5dc9", "voice/model/onnx/decoder_model_merged_quantized.onnx": "c0592d0749413c960569e1c7fb806b060d5d18f3ebad4a95cbf9a77dc6e9be52", "voice/model/onnx/encoder_model_quantized.onnx": "e93ec822f16a8fd264e7de972ad17d615ea7334b75a52d54c50c2e18dd503a25", "voice/model/preprocessor_config.json": "a6a76d28c93edb273669eb9e0b0636a2bddbb1272c3261e47b7ca6dfdbac1b8d", "voice/model/tokenizer.json": "5eb60cec1e77aeeb6869a2bb5a8e01a84c3fe5d072d75369343021fe6f5310d0", "voice/model/tokenizer_config.json": "93879c3dccdd4b976f709acd85b44778873f30c275e67026f30ca1e4c975230c", "voice/ort-wasm-simd-threaded.mjs": "c57ca56328877353a575e51bbca6f18450027d6c9bf2307a2cb2c41363b4de9f", "voice/ort-wasm-simd-threaded.wasm": "06ba057753da3847e4c24f02d91ab133455b0817c69a44993a9a53a2146df9e3", "voice/voice.js": "bc1fde1f0a7d794d77560677a8824039cfac824eea4fabadcbc0654f76f982ce"};      // file: SHA-256
const root = new URL("./", location.href).href, full = (f) => new URL(f, root).href, rest = (ms) => new Promise((k) => setTimeout(k, ms));
const print = async (b) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", b))].map((x) => x.toString(16).padStart(2, "0")).join("");
const made = (b, type) => new Response(b, { headers: { "content-type": type || "application/octet-stream", "content-length": String(b.byteLength) } });
async function fetched(f, sum) {                       // -> the file, exactly as it was published, or an error
  for (let go = 1; ; go++) {
    try {
      const r = await fetch(`${full(f)}?v=9e84d16a818a${go > 1 ? "." + go : ""}`, { cache: "no-store" }); if (!r.ok) throw new Error(`${f} answered ${r.status}`);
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
