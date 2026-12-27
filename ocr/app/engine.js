// Pictures, recordings, sound and pages of paper -> words. Python runs in a worker, Tesseract reads the letters, Whisper hears speech. All of it on this phone.
import { local } from "./core.js?v=f948b7fcce08";
let worker, calls = new Map(), n = 0, boot, lens, used = 0, mode = "6";
export function python(cmd, args = [], move = []) {
  if (!worker) return getReady().then(() => python(cmd, args, move));                 // it was closed to make room: open it again
  return new Promise((yes, no) => { calls.set(++n, { yes, no }); worker.postMessage({ id: n, cmd, args }, move); });
}
export function getReady() {
  boot ??= (async () => {
    // on the very first visit, give the saver a moment to take over so the big files are kept for later
    if (navigator.serviceWorker && !navigator.serviceWorker.controller) await Promise.race([new Promise((k) => navigator.serviceWorker.addEventListener("controllerchange", k, { once: true })), new Promise((k) => setTimeout(k, 2500))]);
    worker = new Worker("reader.js?v=f948b7fcce08", { type: "module" });
    worker.onmessage = (e) => { const c = calls.get(e.data.id); calls.delete(e.data.id); if (c) "bad" in e.data ? c.no(new Error(e.data.bad)) : c.yes(e.data.ok); };
    worker.onerror = (e) => { calls.forEach((c) => c.no(new Error(e.message || "the reader could not start"))); calls.clear(); };
    return (await Promise.all([python("ready"), letters()]))[0];
  })().catch(async (e) => { boot = undefined; worker?.terminate(); worker = undefined; if (ear && noRoom(e)) { quiet(); await rest(1500); return getReady(); } throw e; });
  return boot;
}
// The reader of letters. Its memory only ever grows, so after a long video or a pile of pictures it is closed, and opens fresh for the next one.
function letters() {
  lens ??= (async () => {
    const here = new URL("./lib/", document.baseURI).href, o = await Tesseract.createWorker("eng", 1, { workerPath: here + "worker.min.js", corePath: here, langPath: here, workerBlobURL: false, gzip: true });
    await o.setParameters({ tessedit_pageseg_mode: "6" }); mode = "6"; used = 0;
    return o;
  })().catch((e) => { lens = undefined; throw e; });
  return lens;
}
async function shutLetters(after = 0) { if (!lens || used <= after) return; const l = lens; lens = undefined; try { await (await l).terminate(); } catch { /* already gone */ } }
// An iPhone gives a page only so much memory, and each reader sets a lot of it aside. When one no longer fits, the others are closed; they open again by themselves.
const rest = (ms) => new Promise((k) => setTimeout(k, ms));
export const noRoom = (e) => /out of memory|memory access|cannot enlarge memory|allocation failed/i.test(e?.message || String(e));
export let turn = 0;                                    // goes up each time the readers are closed: what they held has to be handed over again
export async function letGo() {
  if (!boot) return false;
  const b = boot, w = worker; try { await b; } catch { /* it never opened */ }
  if (boot !== b) return true;
  boot = worker = undefined; turn++;
  calls.forEach((c) => c.no(new Error("the reader was closed"))); calls.clear(); w?.terminate(); await shutLetters();
  return true;
}
async function readAll(req) {
  while (req) {
    const ocr = await letters(); used++;
    if (req.psm !== mode) await ocr.setParameters({ tessedit_pageseg_mode: (mode = req.psm) });
    const { data } = await ocr.recognize(new Blob([req.png], { type: "image/png" }), {}, { text: false, tsv: true });
    req = await python("feed", [data.tsv || ""]);
  }
}

// ---------------------------------------------------------------- pictures and recordings to plain pixels
const TILE = 1500;
function board(w, h) {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  let g;
  try { g = c.getContext("2d", { willReadFrequently: true, colorSpace: "display-p3" }); } catch { /* older Safari */ }
  return g || c.getContext("2d");
}
function pixels(src, w, h) {
  const rgb = new Uint8Array(w * h * 3), g = board(w, Math.min(TILE, h));
  for (let y = 0, o = 0; y < h; y += TILE) {
    const t = Math.min(TILE, h - y);
    g.clearRect(0, 0, w, t);
    g.drawImage(src, 0, y, w, t, 0, 0, w, t);
    const d = g.getImageData(0, 0, w, t).data;
    for (let i = 0; i < d.length; i += 4) { rgb[o++] = d[i]; rgb[o++] = d[i + 1]; rgb[o++] = d[i + 2]; }
  }
  g.canvas.width = g.canvas.height = 0;
  return rgb;
}
export async function openPicture(file) {
  const url = URL.createObjectURL(file);
  try {
    const im = new Image(); im.src = url; await im.decode();
    return { rgb: pixels(im, im.naturalWidth, im.naturalHeight), w: im.naturalWidth, h: im.naturalHeight };
  } finally { URL.revokeObjectURL(url); }
}
const once = (t, ev, ms = 15000) => new Promise((yes, no) => {
  const end = () => { clearTimeout(timer); t.removeEventListener(ev, ok); t.removeEventListener("error", bad); };
  const ok = () => { end(); yes(); }, bad = () => { end(); no(new Error("this phone can't open that video; MOV and MP4 work")); };
  const timer = setTimeout(bad, ms); t.addEventListener(ev, ok); t.addEventListener("error", bad);
});
export const isVideo = (f) => f.type.startsWith("video/") || /\.(mov|mp4|m4v|webm|mkv|avi|3gp|mpe?g)$/i.test(f.name || "");
export const isChatFile = (f) => /\.(zip|json|jsonl|html?|txt|log|db)$/i.test(f.name || "");
// a folder picked in Files: only its message files are looked at
export function folderFile(list) {
  const all = [...list].filter((f) => f.webkitRelativePath), root = all[0]?.webkitRelativePath.split("/")[0] || "folder", mine = all.filter((f) => /\.(json|html?)$/i.test(f.name) && /(^|\/)(messages|dating|your_facebook_activity|facebook_dating)\//i.test(f.webkitRelativePath)), dbs = all.filter((f) => /^(chat|sms)\.db$/i.test(f.name));
  const use = mine.length ? mine : dbs.length ? dbs : all.filter((f) => /\.(json|html?)$/i.test(f.name));
  return use.length ? { name: root, size: use.reduce((n, f) => n + f.size, 0), type: "", lastModified: Math.max(...use.map((f) => f.lastModified || 0)) || Date.now(), folder: use.map((f) => [f.webkitRelativePath, f]) } : null;
}
export const isPaper = (f) => /\.(pdf|docx)$/i.test(f.name || "") || f.type === "application/pdf";
export const isSound = (f) => f.type.startsWith("audio/") || /\.(m4a|mp3|wav|aac|caf|ogg|opus|amr)$/i.test(f.name || "");
let enough = false;
export const stop = () => { enough = true; };
export const stopped = () => enough;
export const freshStart = () => { enough = false; };
async function startVideo(v, url) {                    // opens a clip and stops it at its start
  for (let go = 1, t0 = Date.now(); ; go++) {           // a video sometimes fails to open the first time, most of all on a phone that has just started
    const loaded = once(v, "loadeddata", 40000);
    v.src = url; v.play().catch(() => {});
    try { await loaded; break; } catch (e) { if (go === 4 || Date.now() - t0 > 60000) throw e; v.removeAttribute("src"); v.load(); await new Promise((k) => setTimeout(k, 150 * go)); }
  }
  await new Promise((k) => setTimeout(k, 200));
  v.pause();
}
export async function readVideo(file, name, say) {
  const v = document.createElement("video"), url = URL.createObjectURL(file);
  // Safari hands over blank frames from a video that is off the page or was never started, so it sits in a corner and is started once
  v.muted = v.playsInline = true; v.setAttribute("playsinline", ""); v.preload = "auto"; v.className = "peek"; v.setAttribute("aria-hidden", "true");
  document.body.append(v);
  try {
    await startVideo(v, url);
    const seek = async (t) => { const s = once(v, "seeked"); v.currentTime = t; await s; if (v.requestVideoFrameCallback) await Promise.race([new Promise((k) => v.requestVideoFrameCallback(k)), new Promise((k) => setTimeout(k, 60))]); };
    if (!isFinite(v.duration)) await seek(1e7);          // some recorders leave the length out until the end was visited
    const long = v.duration, tall = v.videoHeight > v.videoWidth, chatty = tall && long <= 130;
    const step = chatty ? 1 / 6 : Math.max(0.5, long / 960), w = long <= 240 ? 240 : 160, h = Math.round(v.videoHeight * w / v.videoWidth);
    // the first pictures can come back blank until the phone has caught up: a blank one is taken again, up to about five seconds over the whole video
    let spare = 50; const flat = (d) => { for (let i = 0; i < d.length; i += 4) if (Math.abs(d[i] - d[0]) > 3 || Math.abs(d[i + 1] - d[1]) > 3) return false; return true; };
    const small = board(w, h), seen = async () => { for (;;) { small.drawImage(v, 0, 0, w, h); const d = small.getImageData(0, 0, w, h).data; if (!flat(d) || spare-- <= 0) return d; await new Promise((k) => setTimeout(k, 100)); } };
    const at = (t) => Math.min(t + 0.02, Math.max(0, long - 0.03)), grab = async (t, W) => {
      const H = Math.round(v.videoHeight * W / v.videoWidth), big = board(W, H);
      await seek(at(t)); await seen(); big.drawImage(v, 0, 0, W, H);
      const p = pixels(big.canvas, W, H); big.canvas.width = big.canvas.height = 0; return [p, W, H];
    };
    await python("video");
    const count = Math.max(1, Math.ceil(long / step - 0.01)), grey = new Uint8Array(w * h * count);
    for (let k = 0; k < count && !enough; k++) {
      await seek(at(k * step)); const d = await seen();
      for (let i = 1, o = k * w * h; i < d.length; i += 4) grey[o++] = d[i];
      if (k % 6 === 0) say(`looking through it, ${Math.round(100 * k / count)}%`);
    }
    if (enough) return;
    if (!grey.some((x) => x !== grey[0])) throw new Error("this browser would not show the video's pictures; use screenshots instead");
    if (chatty) {
      const plan = JSON.parse(await python("plan", [grey, w, h], [grey.buffer]));
      if (plan.flat().length <= 60) for (const [i, seg] of plan.entries()) {
        if (enough) break;
        say(`reading screen ${i + 1} of ${plan.length}`);
        const W = Math.min(1000, v.videoWidth);
        for (const [k] of seg) { const p = await grab(k * step, W); await python("add_frame", p, [p[0].buffer]); }
        await readAll(await python("join", [JSON.stringify(seg.map(([, o]) => o * W / w)), name, local(file.lastModified)]));
      }
      if (await python("chats")) return;
    }
    // not a chat: every word it shows, with times
    const gap = chatty ? 0.5 : step, { picks, found } = JSON.parse(await python("scenes", chatty ? [new Uint8Array(0), 0, 0, gap] : [grey, w, h, gap], chatty ? [] : [grey.buffer]));
    for (const [i, [k, since]] of picks.entries()) {
      if (enough) break;
      say(`reading the words in it, picture ${i + 1} of ${picks.length}`);
      const p = await grab(k * gap, Math.min(1600, v.videoWidth));
      await readAll(await python("frame", [...p, since * gap, k * gap, name], [p[0].buffer]));
    }
    const note = enough ? "you stopped it early" : tall && !chatty ? "over two minutes, so it was read as plain words and not sorted into chats" : "";
    await python("words", [name, long, found, note]);
  } finally { await shutLetters(30); v.removeAttribute("src"); v.load(); v.remove(); URL.revokeObjectURL(url); }
}


export async function openVideoWords(file) {           // for the page's own check: one frame of a clip, as words
  const v = document.createElement("video"), url = URL.createObjectURL(file); v.muted = v.playsInline = true; v.setAttribute("playsinline", ""); v.className = "peek"; v.setAttribute("aria-hidden", "true"); document.body.append(v);
  try {
    await startVideo(v, url); const s = once(v, "seeked"); v.currentTime = Math.min(1, v.duration / 2); await s;
    for (let go = 0; ; go++) {                            // blank until the phone has caught up
      await new Promise((k) => setTimeout(k, go ? 500 : 80)); const w = (await wordsIn(v, v.videoWidth, v.videoHeight, "6")).flat().map((x) => x.text).join(" "); if (w || go === 8) return w;
    }
  }
  finally { v.remove(); URL.revokeObjectURL(url); }
}
export async function readPicture(f, name) {
  const [p, head] = await Promise.all([openPicture(f), f.slice(0, 262144).arrayBuffer()]);
  await shutLetters(200);
  await readAll(await python("start", [p.rgb, p.w, p.h, name, new Uint8Array(head), local(f.lastModified)], [p.rgb.buffer]));
}
// every word in a picture and where it stands, for plain text and for covering things up
export async function wordsIn(src, w, h, psm = "3") {
  await getReady();
  const c = board(w, h); c.drawImage(src, 0, 0, w, h);
  const scale = Math.max(1, Math.min(2, 1600 / w)), k = scale > 1.05 ? board(Math.round(w * scale), Math.round(h * scale)) : c;
  if (k !== c) { k.imageSmoothingQuality = "high"; k.drawImage(src, 0, 0, k.canvas.width, k.canvas.height); }
  const blob = await new Promise((y) => k.canvas.toBlob(y, "image/png"));
  const ocr = await letters(); used++; await ocr.setParameters({ tessedit_pageseg_mode: (mode = psm) });
  const { data } = await ocr.recognize(blob, {}, { text: false, tsv: true }), s = k === c ? 1 : scale, lines = new Map();
  for (const row of (data.tsv || "").split("\n")) {
    const x = row.split("\t"); if (x[0] !== "5" || !x[11]?.trim() || +x[10] < 20) continue;
    const id = x.slice(1, 5).join("."), word = { text: x[11].trim(), x: x[6] / s, y: x[7] / s, w: x[8] / s, h: x[9] / s, sure: +x[10] };
    if (!lines.has(id)) lines.set(id, []); lines.get(id).push(word);
  }
  c.canvas.width = c.canvas.height = k.canvas.width = k.canvas.height = 0;
  return [...lines.values()];
}

// ---------------------------------------------------------------- pages of paper
let pdf;
export async function readPaper(f, step) {             // -> the lines of a photo, a PDF, a Word file or a text file
  if (/\.docx$/i.test(f.name || "")) { await getReady(); return JSON.parse(await python("word_file", [f])); }
  if (/\.(txt|md|csv|log)$/i.test(f.name || "") || f.type.startsWith("text/")) return (await f.text()).split(/\r?\n/);
  if (/\.pdf$/i.test(f.name || "") || f.type === "application/pdf") {
    step("Opening the PDF");
    pdf ??= import(new URL("pdf/pdf.min.mjs", document.baseURI).href).then((m) => { m.GlobalWorkerOptions.workerSrc = new URL("pdf/pdf.worker.min.mjs", document.baseURI).href; return m; }).catch((e) => { pdf = undefined; throw e; });
    const m = await pdf, task = m.getDocument({ data: await f.arrayBuffer(), useWorkerFetch: false, wasmUrl: new URL("pdf/wasm/", document.baseURI).href, isOffscreenCanvasSupported: false, isImageDecoderSupported: false, verbosity: 0 });
    let doc;
    try { doc = await task.promise; } catch (e) { throw new Error(e.name === "PasswordException" ? "That PDF has a password. Open it in Files, save a copy without one, and pick that." : "That PDF is damaged or not a PDF."); }
    const out = [];
    try {
      for (let n = 1; n <= doc.numPages && !enough; n++) {
        step(`Reading page ${n} of ${doc.numPages}`);
        const page = await doc.getPage(n), t = await page.getTextContent(), rows = [];
        for (const it of t.items) {                   // words that stand on one line belong together, whatever order the file keeps them in
          if (!it.str?.trim()) continue;
          const x = it.transform[4], y = it.transform[5], tall = Math.abs(it.transform[3]) || it.height || 10, r = rows.find((q) => Math.abs(q.y - y) < tall * 0.5);
          if (r) r.bits.push({ x, end: x + it.width, s: it.str, tall }); else rows.push({ y, bits: [{ x, end: x + it.width, s: it.str, tall }] });
        }
        let lines = rows.sort((a, b) => b.y - a.y).map((r) => r.bits.sort((a, b) => a.x - b.x).reduce((s, b, i, all) => s + (i && b.x - all[i - 1].end > b.tall * 0.18 && !/\s$/.test(s) ? (b.x - all[i - 1].end > b.tall * 1.6 ? "   " : " ") : "") + b.s, "").trimEnd());
        if (lines.join("").replace(/\s/g, "").length < 12) {      // a scan: read it as a picture
          const one = page.getViewport({ scale: 1 }), v = page.getViewport({ scale: Math.min(4, 1700 / one.width) }), g = board(Math.round(v.width), Math.round(v.height));
          await page.render({ canvas: g.canvas, canvasContext: g, viewport: v }).promise;
          lines = (await wordsIn(g.canvas, g.canvas.width, g.canvas.height)).map((l) => l.map((q) => q.text).join(" ")); g.canvas.width = g.canvas.height = 0;
        }
        if (n > 1) out.push(""); out.push(...lines); page.cleanup();
      }
    } finally { task.destroy(); }
    return out;
  }
  step("Reading the picture");
  const url = URL.createObjectURL(f);
  try { const im = new Image(); im.src = url; await im.decode().catch(() => { throw new Error("This phone can't open that file. Pictures, PDF, Word and text files work."); }); const s = Math.min(1, 3200 / Math.max(im.naturalWidth, im.naturalHeight)); return (await wordsIn(im, Math.round(im.naturalWidth * s), Math.round(im.naturalHeight * s))).map((l) => l.map((q) => q.text).join(" ")); }
  finally { URL.revokeObjectURL(url); }
}

// ---------------------------------------------------------------- speech
let ear, idle;
const quiet = () => { clearTimeout(idle); ear?.terminate(); ear = undefined; };
async function soundOf(file) {
  const C = window.AudioContext || window.webkitAudioContext, c = new C(), raw = await file.arrayBuffer();
  let b;
  try { b = await new Promise((yes, no) => { const p = c.decodeAudioData(raw, yes, no); p?.catch?.(no); }); }
  catch { throw new Error("There's no sound this phone can open in that file."); }
  finally { c.close?.(); }
  if (b.duration > 600) throw new Error("That's over ten minutes. Trim it to the voice message first.");
  const o = new OfflineAudioContext(1, Math.max(1, Math.ceil(b.duration * 16000)), 16000), s = o.createBufferSource();
  s.buffer = b; s.connect(o.destination); s.start();
  const w = (await o.startRendering()).getChannelData(0);
  let top = 0; for (const x of w) top = Math.max(top, Math.abs(x));
  if (top < 0.004) throw new Error("That recording is silent. Screen recordings only keep sound that played out loud, not a call.");
  if (top < 0.5) for (let i = 0; i < w.length; i++) w[i] *= 0.7 / top;
  return w;
}
export async function hear(file, step) {                // step(text, done, all)
  step("Getting the sound out of the recording");
  const sound = await soundOf(file); let r;
  clearTimeout(idle); step("Getting the speech reader ready");
  for (let go = 1; ; go++) {
    try { r = await listen(sound.slice(), step); break; }
    catch (e) {
      if (!noRoom(e)) throw e;
      quiet(); if (go === 3) throw e;
      step("Making room for the speech reader"); await letGo(); await rest(go * 1500);
    }
  }
  idle = setTimeout(quiet, 90000);                      // it takes the most memory of all, so it doesn't stay open for nothing
  const parts = r.parts.filter((p) => p.text && !/^[[(*].*[\])*]$/.test(p.text)).map((p) => ({ from: p.from || 0, to: p.to || 0, text: p.text }));
  if (!parts.length) throw new Error("No words were heard in that recording.");
  return parts;
}
function listen(sound, step) {
  const got = {};
  ear ??= new Worker(new URL("voice/voice.js", document.baseURI), { type: "module" });
  return new Promise((yes, no) => {
    ear.onerror = (e) => { ear = undefined; no(new Error(e.message || "The speech reader could not start.")); };
    ear.onmessage = ({ data: d }) => {
      if (d.ok) return yes(d.ok);
      if (d.bad) return no(new Error(navigator.onLine === false ? "You're offline and the speech reader isn't saved yet. Connect once first." : "The speech reader stopped: " + d.bad));
      if (d.p.reading) return step("Listening");
      got[d.p.file] = d.p;
      const a = Object.values(got).reduce((n, x) => n + x.got, 0), z = Object.values(got).reduce((n, x) => n + x.all, 0);
      step(`Downloading the speech reader, ${Math.round(a / 1e6)} of ${Math.round(z / 1e6)} MB`, a, z);
    };
    ear.postMessage({ id: 1, sound }, [sound.buffer]);
  });
}
