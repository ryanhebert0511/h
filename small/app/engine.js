// Pictures, recordings, sound and pages of paper -> words. Python runs in a worker, Tesseract reads the letters, Whisper hears speech. All of it on this phone.
import { readable, flattened, under } from "./ruled.js?v=9e84d16a818a";
import { local, dated, cut, told, part, nap as rest } from "./core.js?v=9e84d16a818a";
let worker, calls = new Map(), n = 0, boot, lens, used = 0, mode = "6";
const within = (p, ms) => Promise.race([p, rest(ms)]), asError = (e) => e instanceof Error ? e : new Error(String(e?.message || e || "it stopped without saying why"));
// An iPhone gives a page only so much memory, and each reader sets a lot of it aside. When one no longer fits, the others are closed; they open again by themselves.
export const noRoom = (e) => /out of memory|\boom\b|memoryerror|memory access|cannot enlarge memory|maximum memory|could ?n.t allocate|(failed|could not|unable) to allocate|allocation (failed|size)|(memory|buffer) allocation|canvas (area|memory)/i.test(e?.message || String(e));
export const broken = (e) => /fatally failed|the reader (was closed|stopped by itself)|unreachable|null function|indirect call|table index/i.test(e?.message || String(e));      // it can't be used again, but a fresh one can
// A reader can also hang without a word: nothing comes back from it, ever, as when its memory runs out while it starts. So each one is listened to for as long as it owes an answer, and it gives a sign now and then while it works. Two minutes of silence, five for a whole library, not counting time asleep, close it, and whoever waited is told.
const HUNG = "the reader stopped by itself", CLOSED = "the reader was closed";
function alarm(most, ring) { let sum = 0, was = 0; const so = spent(), t = setInterval(() => { const now = so(); if (!document.hidden) sum += now - was; was = now; if (sum > most()) { clearInterval(t); ring(); } }, 1000); return { heard: () => { sum = 0; }, off: () => clearInterval(t) }; }      // out of sight the phone may hold it up: that time doesn't count
const listened = (p, most, give) => new Promise((yes, no) => { const a = alarm(() => most, () => no(new Error(HUNG))); give?.(a.heard); p.then(yes, no).finally(a.off); });
const soon = (p) => listened(p, 120000);                // the same for what the phone itself opens: a picture, a page of a PDF, the sound of a recording
let owed, awake = false;
const BIG = /^(source|folder|word_file|taken|against|keep|finish)$/, patience = () => !awake ? 900000 : [...calls.values()].some((c) => BIG.test(c.cmd)) ? 300000 : 120000;      // a first visit on a weak signal may take its time
const heard = () => { if (calls.size) owed?.heard(); else { owed?.off(); owed = undefined; } };
export let turn = 0;                                    // goes up each time Python is closed: what it held has to be handed over again
const shut = (w, e) => { if (!w || worker !== w) return; worker = boot = undefined; awake = false; turn++; w.terminate(); const all = [...calls.values()]; calls.clear(); heard(); all.forEach((c) => c.no(e)); };
export function python(cmd, args = [], move = []) {
  if (!worker) return getReady().then(() => python(cmd, args, move));                 // it was closed to make room: open it again
  const w = worker, id = ++n;
  return new Promise((yes, no) => {
    w.postMessage({ id, cmd, args }, move); calls.set(id, { yes, no, cmd });
    owed ??= alarm(patience, () => { owed = undefined; shut(w, new Error(HUNG)); });
  });
}
export async function ask(cmd, args = []) {             // a question that needs nothing from before: when the reader is closed in the middle of it, it is asked once more
  for (let go = 1; ; go++) try { await getReady(); return await python(cmd, args); } catch (e) { if (go === 2 || !broken(e)) throw e; }
}
export function getReady(go = 1) {
  if (boot) return boot;
  const mine = (async () => {
    await 0;
    // on the very first visit, give the saver a moment to take over so the big files are kept for later
    if (navigator.serviceWorker && !navigator.serviceWorker.controller) await within(new Promise((k) => navigator.serviceWorker.addEventListener("controllerchange", k, { once: true })), 2500);
    if (boot !== mine) throw new Error(CLOSED);
    const w = worker = new Worker("reader.js?v=9e84d16a818a", { type: "module" });
    w.onmessage = (e) => { const c = calls.get(e.data.id); calls.delete(e.data.id); heard(); if (!c) return; if (!("bad" in e.data)) return c.yes(e.data.ok); const x = new Error(e.data.bad); c.no(x); if (broken(x)) shut(w, x); };
    w.onerror = (e) => { e.preventDefault?.(); shut(w, new Error(e.message ? "the reader stopped by itself: " + e.message : "the reader could not start")); };
    return (await Promise.all([python("ready").then((v) => { awake = true; return v; }), letters()]))[0];
  })().catch(async (e) => {
    if (boot === mine) { shut(worker, asError(e)); boot = undefined; }
    if (e?.message === CLOSED || go > 1 || navigator.onLine === false) throw told(e);
    if (noRoom(e)) quiet(); await rest(1500); return getReady(go + 1);                 // whatever kept it from starting, it gets one more go by itself
  });
  return boot = mine;
}
// The reader of letters. Its memory only ever grows, so after a long video or a pile of pictures it is closed, and opens fresh for the next one.
let eyes;                                               // who listens to it right now
// Tesseract hands out nothing to close when it fails while it starts, so its worker is caught here: one that didn't make it isn't left behind in memory.
function born(f) { const W = window.Worker; let w; window.Worker = function (...a) { return w = new W(...a); }; try { return [f(), w]; } finally { window.Worker = W; } }
const script = () => new Promise((yes, no) => { const s = document.createElement("script"); s.onload = yes; s.onerror = () => no(new Error("the reader of letters did not load")); s.src = "lib/tesseract.min.js?again=" + Date.now(); document.head.append(s); });      // the very first visit lost it on the way
function letters() {
  if (lens) return lens;
  const mine = (async () => {
    if (!window.Tesseract) await script();
    const here = new URL("./lib/", document.baseURI).href; let w;
    const opening = new Promise((yes, no) => { const [p, made] = born(() => Tesseract.createWorker("eng", 1, { workerPath: new URL("letters.js?v=9e84d16a818a", document.baseURI).href, corePath: here, langPath: here, workerBlobURL: false, gzip: true, logger: () => eyes?.(), errorHandler: (e) => no(asError(e)) })); w = made; p.then(yes, no); });
    try {
      const o = await listened(opening, 300000, (f) => { eyes = f; });
      await o.setParameters({ tessedit_pageseg_mode: "6" }); mode = "6"; used = 0;
      return o;
    } catch (e) { w?.terminate(); throw e; }
  })().catch((e) => { if (lens === mine) lens = undefined; throw asError(e); });
  return lens = mine;
}
let queue = Promise.resolve();
const closeLetters = async () => { if (!lens) return; const l = lens; lens = undefined; try { await within((async () => (await l).terminate())(), 4000); } catch { /* already gone */ } };
const shutLetters = (after = -1) => { const p = queue.then(() => used > after ? closeLetters() : undefined); queue = p.catch(() => {}); return p; };      // in its turn, after the look that is going on: closed under it, whoever asked for that look would wait for good, and everything behind it in the line too
const recognize = (blob, psm) => { const p = queue.then(() => readTable(blob, psm).catch((e) => { if (e.message !== HUNG) throw e; return readTable(blob, psm); })); queue = p.catch(() => {}); return p; };      // one picture at a time, also when a tool asks while files are read
async function readTable(blob, psm) {                   // a picture -> Tesseract's table of words
  const ocr = await letters(); used++;
  const look = async () => { if (psm !== mode) { await ocr.setParameters({ tessedit_pageseg_mode: psm }); mode = psm; } return ocr.recognize(blob, {}, { text: false, tsv: true }); };
  try { return (await listened(look(), 120000, (f) => { eyes = f; })).data.tsv || ""; }
  catch (e) { await closeLetters(); throw asError(e); }
}
export async function letGo(all) {                      // all: the speech reader too
  if (all) quiet(); const b = boot, w = worker; if (!b) { await shutLetters(); return false; }
  if (!all) try { await b; } catch { /* it never opened */ }
  if (boot === b) { shut(w, new Error(CLOSED)); boot = undefined; } await shutLetters();
  return true;
}
async function readAll(req) { while (req) req = await python("feed", [await recognize(new Blob([req.png], { type: "image/png" }), req.psm)]); }

// ---------------------------------------------------------------- pictures and recordings to plain pixels
const TILE = 1500, MOST = 16e6;                         // iPhones before iOS 18 give up above 16.7 million points
export const fit = (w, h, most = MOST) => Math.min(1, Math.sqrt(most / (w * h)));
function board(w, h) {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  let g;
  try { g = c.getContext("2d", { willReadFrequently: true, colorSpace: "display-p3" }); } catch { /* older Safari */ }
  g ||= c.getContext("2d"); if (!g) throw new Error("out of memory for the picture"); return g;
}
export const blobOf = (c, type = "image/png", q) => new Promise((yes, no) => c.toBlob((b) => b ? yes(b) : no(new Error("out of memory for the picture")), type, q));
function pixels(src, w, h, ground = "") {
  const rgb = new Uint8Array(w * h * 3), g = board(w, Math.min(TILE, h)), sh = src.naturalHeight || src.videoHeight || src.height, sw = src.naturalWidth || src.videoWidth || src.width, k = sh / h;
  for (let y = 0, o = 0; y < h; y += TILE) {
    const t = Math.min(TILE, h - y);
    g.clearRect(0, 0, w, t); if (ground) { g.fillStyle = ground; g.fillRect(0, 0, w, t); }
    g.drawImage(src, 0, y * k, sw, t * k, 0, 0, w, t);
    const d = g.getImageData(0, 0, w, t).data;
    for (let i = 0; i < d.length; i += 4) { rgb[o++] = d[i]; rgb[o++] = d[i + 1]; rgb[o++] = d[i + 2]; }
  }
  g.canvas.width = g.canvas.height = 0;
  return rgb;
}
const NOT_PIC = "this phone can't open that picture";
export async function openedPic(url, why = NOT_PIC) {     // -> the picture, ready to be drawn
  const im = new Image(); im.src = url; try { await soon(im.decode()); } catch (e) { throw e.message === HUNG ? e : new Error(why); } if (!im.naturalWidth) throw new Error(why); return im;
}
export async function openPicture(file) {
  const url = URL.createObjectURL(file);
  try {
    const im = await openedPic(url), k = fit(im.naturalWidth, im.naturalHeight, 30e6), w = Math.round(im.naturalWidth * k), h = Math.round(im.naturalHeight * k); return { rgb: pixels(im, w, h, under(im)), w, h };
  } finally { URL.revokeObjectURL(url); }
}
// How long something took without the time the phone slept: in a page that just woke up, a plain alarm would call a good video broken and a page of numbers finished.
export const spent = (most = 1500) => { let sum = 0, last = performance.now(); return () => { const now = performance.now(); sum += Math.min(now - last, most); last = now; return sum; }; };
const NOT_VIDEO = "this phone can't open that video; MOV and MP4 work";
const once = (t, ev, ms = 15000) => new Promise((yes, no) => {
  const so = spent(), end = () => { clearInterval(timer); t.removeEventListener(ev, ok); t.removeEventListener("error", bad); };
  const ok = () => { end(); yes(); }, bad = (e) => { end(); no(Object.assign(new Error(NOT_VIDEO), { late: !e })); };
  const timer = setInterval(() => { if (so() > (ms.call ? ms() : ms)) bad(); }, 250); t.addEventListener(ev, ok); t.addEventListener("error", bad);
});
export const isVideo = (f) => !!f.type?.startsWith("video/") || /\.(mov|mp4|m4v|webm|mkv|avi|3gp|mpe?g)$/i.test(f.name || "");
export const isChatFile = (f) => /\.(zip|json|jsonl|html?|txt|log|db)$/i.test(f.name || "");
// a folder picked in Files: only its message files are looked at
export function folderFile(list) {
  const all = [...list].filter((f) => f.webkitRelativePath), root = all[0]?.webkitRelativePath.split("/")[0] || "folder", mine = all.filter((f) => /\.(json|html?)$/i.test(f.name) && /(^|\/)(messages|dating|your_facebook_activity|facebook_dating)\//i.test(f.webkitRelativePath)), dbs = all.filter((f) => /^(chat|sms)\.db$/i.test(f.name));
  const use = mine.length ? mine : dbs.length ? dbs : all.filter((f) => /\.(json|html?)$/i.test(f.name));
  return use.length ? { name: root, size: use.reduce((n, f) => n + f.size, 0), type: "", lastModified: use.reduce((n, f) => Math.max(n, f.lastModified || 0), 0) || Date.now(), folder: use.map((f) => [f.webkitRelativePath, f]) } : null;
}
export const isPaper = (f) => /\.(pdf|docx)$/i.test(f.name || "") || f.type === "application/pdf";
export const isSound = (f) => !!f.type?.startsWith("audio/") || /\.(m4a|mp3|wav|aac|caf|ogg|opus|amr)$/i.test(f.name || "");
let enough = false;
export const stop = () => { enough = true; };
export const stopped = () => enough;
export const freshStart = () => { enough = false; };
const woken = [];                                      // players a tap has woken and nobody has used yet
const made = () => { const v = document.createElement("video"); v.muted = v.playsInline = true; v.setAttribute("playsinline", ""); v.preload = "auto"; v.className = "peek"; v.setAttribute("aria-hidden", "true"); return v; };
const player = () => { const v = woken.pop() || made(); document.body.append(v); return v; };      // Safari hands over blank frames from a video that is off the page or was never started, so it sits in a corner and is started once
// In Low Power Mode, when it is hot, or with Auto-Play Video Previews off, iPhone opens and plays nothing without a tap. A player that was woken by a tap may go on without one: so every tap on the page keeps a few of them ready, and each video gets one of its own.
addEventListener("click", (e) => { if (e.isTrusted) while (woken.length < 24) { const v = made(); v.load(); woken.push(v); } }, true);
const TAP = "iPhone opens a video only after a tap while Low Power Mode is on or Auto-Play is off. Tap anywhere on this page, then add it again";
async function startVideo(v, url) {                    // opens a clip and stops it at its start -> how wide and high it is
  let size = [0, 0], no = false; const look = () => { if (v.videoWidth) size = [v.videoWidth, v.videoHeight]; };
  for (let go = 1, late = 0; ; go++) {                  // a video sometimes fails to open the first time, most of all on a phone that has just started
    const loaded = once(v, "loadeddata", () => no ? 6000 : 40000);
    v.src = url; v.play().catch((e) => { no = e?.name === "NotAllowedError"; });
    try { await loaded; look(); break; } catch (e) { if (no) throw new Error(TAP); if (go === 4 || e.late && ++late === 2) throw e; v.removeAttribute("src"); v.load(); await rest(150 * go); }
  }
  await rest(200); look();
  v.pause(); return size;
}
const LONG = 900, PIECE = 60, LAP = 2;                  // a chat recording is read up to a quarter of an hour, a minute at a time, each minute starting a little before the last one ended
export async function readVideo(file, name, say) {      // -> "sound" when there is no picture in it, else nothing: what it read is with Python
  const v = player(), url = URL.createObjectURL(file);
  try {
    const [wide, high] = await startVideo(v, url); if (!wide) return "sound";
    const seek = async (t) => {
      for (let go = 1; ; go++) {                         // the phone can close the player while the page sleeps, or when room is short: then it is opened again and goes on where it was
        try { if (!v.videoWidth) throw new Error(NOT_VIDEO); const s = once(v, "seeked"); v.currentTime = t; await s; break; } catch (e) { if (go === 3) throw e; await startVideo(v, url); }
      }
      if (v.requestVideoFrameCallback) await within(new Promise((k) => v.requestVideoFrameCallback(k)), 60);
    };
    if (!isFinite(v.duration)) await seek(1e7);          // some recorders leave the length out until the end was visited
    const long = isFinite(v.duration) ? v.duration : v.currentTime, tall = high > wide, short = long <= 130, chatty = tall && long <= LONG;
    if (!(long > 0)) throw new Error("this phone can't tell how long that video is, so it can't step through it");
    // the first pictures can come back blank until the phone has caught up: a blank one is taken again, up to about five seconds over the whole video
    let spare = 50; const flat = (d) => { for (let i = 0; i < d.length; i += 4) if (Math.abs(d[i] - d[0]) > 3 || Math.abs(d[i + 1] - d[1]) > 3) return false; return true; };
    const at = (t) => Math.min(t + 0.02, Math.max(0, long - 0.03)); let show = false;
    const dots = async (t, g, w, h) => {                 // the small picture the video really shows at t, once it does
      for (let go = 1; ; go++) { await seek(at(t)); while (v.videoWidth || go === 4) { g.drawImage(v, 0, 0, w, h); const d = g.getImageData(0, 0, w, h).data; if (!flat(d) || spare-- <= 0) return d; await rest(100); } }
    };
    const look = async (from, to, step, w, h) => {       // small grey pictures of one stretch, back to back
      const small = board(w, h), count = Math.max(1, Math.ceil((to - from) / step - 0.01)), grey = new Uint8Array(w * h * count);
      for (let k = 0; k < count && !enough; k++) {
        const d = await dots(from + k * step, small, w, h);
        for (let i = 1, o = k * w * h; i < d.length; i += 4) grey[o++] = d[i];
        if (k % 6 === 0) say(`looking through it, ${Math.round(100 * (from + k * step) / long)}%`);
      }
      small.canvas.width = small.canvas.height = 0; show ||= grey.some((x) => x !== grey[0]); return grey;
    };
    const grab = async (t, W) => { const H = Math.round(high * W / wide), big = board(W, H), g = board(120, 120); await dots(t, g, 120, 120); big.drawImage(v, 0, 0, W, H); const p = pixels(big.canvas, W, H); big.canvas.width = big.canvas.height = g.canvas.width = g.canvas.height = 0; return [p, W, H]; };
    const HIDDEN = "this browser would not show the video's pictures; use screenshots instead", sizeOf = (w) => [w, Math.round(high * w / wide)];
    await python("video");
    if (chatty) {
      const [w, h] = sizeOf(240), step = 1 / 6, W = Math.min(1000, wide), most = short ? 60 : 90; let done = 0, skipped = 0;
      for (let from = 0, part = 1; from < long - (part > 1 ? LAP : 0) && !enough; from += PIECE, part++) {
        const to = short ? long : Math.min(long, from + PIECE + LAP), grey = await look(from, to, step, w, h), where = short ? "" : `minute ${part} of ${Math.ceil((long - LAP) / PIECE)}, `;
        if (enough) break; if (!show) { if (short) throw new Error(HIDDEN); continue; }
        const plan = JSON.parse(await python("plan", [grey, w, h], [grey.buffer]));
        if (plan.flat().length > most) skipped++; else for (const [i, seg] of plan.entries()) {
          if (enough || !short && done === 8 && !await python("chats", [1])) break;           // eight screens and none of them a chat: it isn't one
          say(`${where}reading screen ${i + 1} of ${plan.length}`); done++;
          for (const [k] of seg) { const p = await grab(from + k * step, W); await python("add_frame", p, [p[0].buffer]); }
          await readAll(await python("join", [JSON.stringify(seg.map(([, o]) => o * W / w)), name, local(dated(file))]));
        }
        if (short || (done >= 8 || part === 2) && !await python("chats", [1])) break;
      }
      if (!show && !enough) throw new Error(HIDDEN);
      if (await python("chats")) { if (skipped) await python("note", [name, `${skipped === 1 ? "one minute" : skipped + " minutes"} moved too fast to read; scroll slower there`]); return; }
      if (enough) return;
    }
    // not a chat: every word it shows, with times
    const quick = chatty && short, step = quick ? 0.5 : Math.max(0.5, long / 960), [w, h] = sizeOf(long <= 240 ? 240 : 160), grey = quick ? null : await look(0, long, step, w, h);
    if (enough && !quick) return; if (!show) throw new Error(HIDDEN);
    const { picks, found } = JSON.parse(await python("scenes", quick ? [new Uint8Array(0), 0, 0, step] : [grey, w, h, step], quick ? [] : [grey.buffer]));
    for (const [i, [k, since]] of picks.entries()) {
      if (enough) break;
      say(`reading the words in it, picture ${i + 1} of ${picks.length}`);
      const p = await grab(k * step, Math.min(1600, wide));
      await readAll(await python("frame", [...p, since * step, k * step, name], [p[0].buffer]));
    }
    await python("words", [name, long, found, enough ? "you stopped it early" : tall && !chatty ? "over a quarter of an hour, so it was read as plain words and not sorted into chats" : ""]);
  } finally { await shutLetters(30); v.removeAttribute("src"); v.load(); v.remove(); URL.revokeObjectURL(url); }
}
export async function openVideoWords(file) {           // for the page's own check: one frame of a clip, as words
  const v = player(), url = URL.createObjectURL(file);
  try {
    await startVideo(v, url); const s = once(v, "seeked"); v.currentTime = Math.min(1, v.duration / 2); await s;
    for (let go = 0; ; go++) {                            // blank until the phone has caught up
      await rest(go ? 500 : 80); const w = (await wordsIn(v, v.videoWidth, v.videoHeight, "6")).flat().map((x) => x.text).join(" "); if (w || go === 8) return w;
    }
  }
  finally { v.removeAttribute("src"); v.load(); v.remove(); URL.revokeObjectURL(url); }
}
export async function readPicture(f, name) {
  const [p, head] = await Promise.all([openPicture(f), f.slice(0, 262144).arrayBuffer()]);
  await shutLetters(200);
  await readAll(await python("start", [p.rgb, p.w, p.h, name, new Uint8Array(head), local(dated(f))], [p.rgb.buffer]));
}
// $16 14, $16. 14 and $16:14 are $16.14; $2.021.57, $2 021.57 and $2, 021.57 are $2,021.57
export const cents = (t) => t.replace(/^([-(]?[$€£]\d[\d,]*)[., ]{1,2}(\d\d[).,]?)$/, "$1.$2").replace(/^([-(]?[$€£]\d[\d,]*):(\d\d[).,]?)$/, "$1.$2").replace(/^([-(]?[$€£]\d{1,3})(?:\.|, | ,? ?)(\d{3}\.\d\d[).,]?)$/, "$1,$2");
// every word in a picture and where it stands, for plain text and for covering things up
export async function wordsIn(src, w, h, psm = "3") {
  await getReady();
  const near = Math.min(Math.max(1, Math.min(2, 1600 / w)), Math.sqrt(MOST / (w * h))), s = near > 1 && near <= 1.05 ? 1 : near, W = Math.max(1, Math.round(w * s)), H = Math.max(1, Math.round(h * s)), g = board(W, H); g.imageSmoothingQuality = "high"; g.drawImage(src, 0, 0, W, H);
  let blob; try { blob = await blobOf(g.canvas); } finally { g.canvas.width = g.canvas.height = 0; }
  const lines = new Map();
  for (const row of (await recognize(blob, psm)).split("\n")) {
    const x = row.split("\t"); if (x[0] !== "5" || !x[11]?.trim() || +x[10] < 20) continue;
    const id = x.slice(1, 5).join("."), word = { text: cents(x[11].trim()), x: x[6] / s, y: x[7] / s, w: x[8] / s, h: x[9] / s, sure: +x[10] };
    if (!lines.has(id)) lines.set(id, []); lines.get(id).push(word);
  }
  for (const l of lines.values()) l.forEach((w, i) => { const n = l[i + 1]; if (w.text === "|" && n && /^\p{Ll}/u.test(n.text) && n.x - w.x - w.w < 1.3 * n.h && w.h > 0.6 * n.h && w.h < 2.2 * n.h) w.text = "I"; });      // "| can pick it up" is "I can"
  return [...lines.values()];
}
// A point or a minus is easily lost in a whole page. So a number, and any word the reader doubted, is looked at again by itself, enlarged. Where the looks differ, more of them decide, and what stays doubtful is marked (shaky).
const ODD = /\d[\][|(){}!lIOoSsBZ]|[\][|(){}!lIOoSsBZ]\d|\d[.,]$|^[.,]\d/;      // a number with something in it that is rarely part of one
async function closer(src, x, y, wide, high, tall, psm, pad = [0, 0]) {      // one piece of a picture, enlarged until it is `tall` dots high -> { t, s }: what it says and how sure
  const s = tall / high, g = board(Math.max(1, Math.round((wide + pad[0] + pad[1]) * s)), Math.round(tall)), c = g.canvas; g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); g.imageSmoothingQuality = "high";
  try { g.drawImage(src, x, y, wide, high, Math.round(pad[0] * s), 0, Math.round(wide * s), c.height); const got = (await wordsIn(c, c.width, c.height, psm)).flat(); return got.length ? { t: cents(got.map((q) => q.text).join(" ")), s: got.reduce((q, r) => q + r.sure, 0) / got.length } : null; } finally { c.width = c.height = 0; }
}
export async function cellIn(src, b, H) { for (const [tall, psm] of [[32, "7"], [40, "8"], [48, "7"]]) { const s = await closer(src, b.x, b.y, b.w, b.h, tall * b.h / H, psm); if (s && s.s >= 40) return s.t; } return ""; }
export async function lookAgain(src, lines, say = () => {}, doubt = null) {      // doubt: which words to look at; without it every number, and those twice
  const hs = lines.flat().map((w) => w.h).sort((a, b) => a - b), H = hs[hs.length >> 1] || 0; let n = 0;
  for (const l of lines) for (let i = 0; i < l.length - 1; i++) { const a = l[i], b = l[i + 1]; if (/^[-(]?[$€£]\d[\d,]*[.,]?$/.test(a.text) && /^\d\d[).,]?$/.test(b.text) && b.x - a.x - a.w < 0.8 * H) { const y = Math.min(a.y, b.y); l.splice(i, 2, { text: a.text.replace(/[.,]$/, "") + "." + b.text, x: a.x, y, w: b.x + b.w - a.x, h: Math.max(a.y + a.h, b.y + b.h) - y, sure: 50 }); } }      // $16 14: the point between them was lost
  const all = H < 4 ? [] : lines.flatMap((l) => l.map((w, i) => [w, l[i - 1], l[i + 1]])).filter(([w]) => doubt ? doubt(w) : /\d/.test(w.text) || w.sure < 75).slice(0, 600), so = spent(5000), long = doubt ? 8000 : 40000;
  for (const [k, [w, before, after]] of all.entries()) {
    if (so() > long) { for (const [r] of all.slice(k)) r.shaky = /\d/.test(r.text) && r.sure < 92; break; }      // a blurry page may not take minutes: what wasn't looked at again keeps its first reading
    say.still?.(); if (n++ % 10 === 0 && all.length > 20) say(n, all.length);
    const m = H / 2, left = before ? Math.max(1, Math.min(m, (w.x - before.x - before.w) / 2)) : m, right = after ? Math.max(1, Math.min(m, (after.x - w.x - w.w) / 2)) : m, look = (tall, psm) => closer(src, w.x - left, w.y + w.h / 2 - H, w.w + left + right, 2 * H, 2 * tall, psm, [m - left, m - right]), same = (t) => t === w.text || !/\d/.test(t) && t.toLowerCase() === w.text.toLowerCase();
    const seen = [{ t: w.text, s: w.sure }], one = await look(32, "7"), fine = one && same(one.t) && one.s >= 60 && !ODD.test(one.t); if (fine && doubt) continue; if (one) seen.push(one);
    const two = await look(48, "8"); if (fine && two && same(two.t)) continue; if (two) seen.push(two); const three = await look(48, "7"); if (three) seen.push(three);
    const sum = new Map(); for (const q of seen) { const t = same(q.t) ? w.text : q.t; sum.set(t, (sum.get(t) || 0) + q.s * (ODD.test(t) ? 0.6 : 1)); }
    for (const [t, s] of [...sum]) { const bare = t.replace(/(\d)[.,](?=\d)/g, "$1"); if (bare !== t && sum.has(bare)) sum.set(t, s + sum.get(bare)); }      // the same digits with a point between them: a point gets lost, it isn't dreamed up
    let [best] = [...sum].sort((p, q) => q[1] - p[1])[0], votes = seen.filter((q) => q.t === best || best === w.text && same(q.t)), top = Math.max(...votes.map((q) => q.s)); const digits = (t) => t.replace(/\D/g, "");
    const torn = digits(best) !== digits(w.text) && w.sure > top + 10; if (torn) { best = w.text; top = w.sure; }      // the same piece read wrongly twice is no better than the whole row read with more certainty: keep that, and say that it is in doubt
    w.shaky = torn || votes.length < 2 || ODD.test(best); w.sure = top; w.text = best;
  }
  return lines;
}

// A photo or scan of a page -> its rows of words, each with its place in the picture as it came. Shadows, a lean and printed lines are taken out first; a page lying on its side is turned.
const alnum = (t) => t.replace(/[^\p{L}\p{N}]/gu, "").length, weigh = (ls, from = 70) => ls.flat().reduce((n, w) => n + (w.sure >= from && alnum(w.text) > 1 ? alnum(w.text) : 0), 0), shaky = (w) => /\d/.test(w.text) ? w.sure < 92 || ODD.test(w.text) : w.sure < 60 && w.text.length > 2;
async function sliced(src, W, H, say, read) {            // a long screenshot is read piece by piece, so its letters keep their size
  if (H < 2.4 * W || H < 2600) return read(src, W, H, say); const step = Math.round(Math.min(2400, 2 * W)), over = Math.round(step * 0.08), n = Math.max(1, Math.ceil((H - over) / step)), out = [];
  for (let i = 0; i < n; i++) {
    say(`Part ${i + 1} of ${n}`); const y = i * step, h = Math.min(step + over, H - y), g = board(W, h); g.drawImage(src, 0, y, W, h, 0, 0, W, h);
    try { for (const l of await read(g.canvas, W, h, say)) { const m = l.reduce((q, w) => q + w.y + w.h / 2, 0) / l.length; if (i && m < over / 2 || i < n - 1 && m >= step + over / 2) continue; for (const w of l) w.y += y; out.push(l); } } finally { g.canvas.width = g.canvas.height = 0; }      // a line in the overlap is taken once
  }
  return out;
}
const unsure = (ls) => weigh(ls) < 60 || weigh(ls) < 0.7 * weigh(ls, 0);
export async function pageWords(src, W, H, say = () => {}, stay = false, lies = true) {      // stay: the places are those on the straightened page (see upright), not on the picture as it came
  let p = readable(src, W, H);
  try {
    let ls = await wordsIn(p.canvas, p.canvas.width, p.canvas.height, "6");
    if (lies && unsure(ls)) {                            // little was read, or little of it with certainty: does it lie on its side or upside down?
      let best = [Math.max(25, weigh(ls) * 1.4), 0]; for (const t of [90, 270, 180]) { const q = readable(src, W, H, 1500, t); try { const n = weigh(await wordsIn(q.canvas, q.canvas.width, q.canvas.height, "6")); if (n > best[0]) best = [n, t]; } finally { q.free(); } }
      if (best[1]) { p.free(); p = readable(src, W, H, 2600, best[1]); ls = await wordsIn(p.canvas, p.canvas.width, p.canvas.height, "6"); }
    }
    ls = await lookAgain(p.canvas, ls, Object.assign((i, n) => say(`Checking the numbers, ${i} of ${n}`), { still: say.still }), shaky);
    const high = ls.flat().map((w) => w.h).sort((a, b) => a - b), tall = high[high.length >> 1] || 10;
    for (const l of ls) { const gaps = l.slice(1).map((b, i) => b.x - l[i].x - l[i].w), wide = gaps.length > 1 ? [...gaps].sort((a, b) => a - b)[gaps.length >> 1] * 0.55 : 0; for (let i = 0; i < l.length - 1;) { const a = l[i], b = l[i + 1], small = Math.min(a.h, b.h); if (/\p{L}$/u.test(a.text) && /^\p{Ll}/u.test(b.text) && small > 1.25 * tall && b.x - a.x - a.w < Math.min(0.3 * small, Math.max(0.14 * small, wide))) { l.splice(i, 2, { ...a, text: a.text + b.text, w: b.x + b.w - a.x, sure: Math.min(a.sure, b.sure) }); } else i++; } }      // big letters stand wide apart: Com pany is one word
    ls = ls.map((l) => l.filter((w) => w.sure >= (/\d/.test(w.text) ? 30 : 45) && !/^[|_~=\-–—.·•]+$/.test(w.text) || /^[-–—•*]$/.test(w.text) && w === l[0])).filter((l) => { const n = l.reduce((k, w) => k + alnum(w.text), 0), avg = l.reduce((k, w) => k + w.sure, 0) / l.length; return n && avg >= 50 && (l.some((w) => /\d\d|\d[.,]\d/.test(w.text)) || (l.length > 1 ? n / l.length >= 1.7 : n > 1 || avg >= 88)); });      // crumbs of a picture aren't words
    const rows = inColumns(ls, tall).map((l) => l.map((w, i) => ({ ...w, far: i > 0 && w.x - l[i - 1].x - l[i - 1].w > 1.6 * tall })));
    if (!stay) for (const w of rows.flat()) { const [x, y] = p.back(w.x + w.w / 2, w.y + w.h / 2); w.w *= p.scale; w.h *= p.scale; if (p.turn % 180) [w.w, w.h] = [w.h, w.w]; w.x = x - w.w / 2; w.y = y - w.h / 2; }
    rows.turn = p.turn; rows.lean = p.lean; return rows;
  } finally { p.free(); }
}
function inColumns(ls, tall) {                           // running text in two columns is read one column after the other; a table stays as it is
  const two = ls.map((l) => { let g = null; for (let i = 1; i < l.length; i++) { const a = l[i - 1].x + l[i - 1].w, b = l[i].x; if (b - a > 1.1 * tall && i >= 3 && l.length - i >= 3 && (!g || b - a > g[1] - g[0])) g = [a, b, i]; } return g; }), seen = two.filter(Boolean); if (seen.length < 8) return ls;
  const at = [...seen].map((g) => (g[0] + g[1]) / 2).sort((a, b) => a - b)[seen.length >> 1], fits = (g) => g && g[0] < at && g[1] > at; if (seen.filter(fits).length < 0.75 * seen.length) return ls;
  const out = []; let L = [], R = []; const flush = () => { out.push(...L, ...R); L = []; R = []; };
  for (const [k, l] of ls.entries()) { const left = l.filter((w) => w.x + w.w <= at), right = l.filter((w) => w.x >= at); if (fits(two[k]) || L.length && left.length + right.length === l.length && (!left.length || !right.length)) { if (left.length) L.push(left); if (right.length) R.push(right); } else { flush(); out.push(l); } } flush(); return out;
}
async function screenWords(src, W, H, psm) { const f = flattened(src, W, H); if (!f) return []; try { const ls = await wordsIn(f.canvas, f.canvas.width, f.canvas.height, psm); for (const w of ls.flat()) { w.x *= f.scale; w.y *= f.scale; w.w *= f.scale; w.h *= f.scale; } return ls; } finally { f.free(); } }      // a screen with words on grounds of more than one color
// The words of any picture, a page or a screen: read in three ways, and the one that says most is taken
export const bestWords = (src, W, H, say = () => {}) => sliced(src, W, H, say, oneBest);
async function oneBest(src, W, H, say) { const plain = await wordsIn(src, W, H), ways = [await pageWords(src, W, H, say, false, unsure(plain)), plain, await screenWords(src, W, H, "3")], n = ways.map((w, i) => weigh(w) * (i ? 1 : 1.05)); return ways[n.indexOf(Math.max(...n))]; }
// Every word that either way of reading finds, row by row, for covering things up: there a missed word is worse than a doubtful one
export const everyWord = (src, W, H, say = () => {}) => sliced(src, W, H, say, oneEvery);
export const paperWords = (src, W, H, say = () => {}) => sliced(src, W, H, say, H < 2.4 * W ? pageWords : (a, b, c, d) => pageWords(a, b, c, d, false, false));
async function oneEvery(src, W, H, say) {
  const all = (await pageWords(src, W, H, say)).flat(), loose = [...(await wordsIn(src, W, H, "11")).flat(), ...(await screenWords(src, W, H, "11")).flat()], big = (w) => w.w * w.h, both = (a, b) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));
  for (const w of loose) { const on = all.filter((q) => both(q, w) > 0.5 * Math.min(big(q), big(w))); if (on.length) on.forEach((q) => { (q.also ||= []).push(w.text); }); else all.push(w); }
  const rows = []; for (const w of all.sort((a, b) => a.y + a.h / 2 - b.y - b.h / 2)) { const y = w.y + w.h / 2, r = rows.find((r) => Math.abs(r.y - y) < 0.5 * Math.min(r.h, w.h)); if (r) r.ws.push(w); else rows.push({ y, h: w.h, ws: [w] }); }
  return rows.map((r) => r.ws.sort((a, b) => a.x - b.x));
}
export const rowText = (l) => l.map((w, i) => (i ? w.far ? "   " : " " : "") + w.text).join("");

// ---------------------------------------------------------------- pages of paper
let pdf, pdfs = 0;
export async function openPdf(f) {                      // -> [the library, the document, close]
  for (let go = 1; ; go++) {
    pdf ??= part("pdf/pdf.min.mjs" + (pdfs ? "?" + pdfs : "")).then((m) => { m.GlobalWorkerOptions.workerSrc = new URL("pdf/pdf.worker.min.mjs" + (pdfs ? "?" + pdfs : ""), document.baseURI).href; return m; }).catch((e) => { pdf = undefined; throw e; });
    const m = await pdf, task = m.getDocument({ data: await f.arrayBuffer(), useWorkerFetch: false, wasmUrl: new URL("pdf/wasm/", document.baseURI).href, isOffscreenCanvasSupported: false, isImageDecoderSupported: false, verbosity: 0 });
    try { return [m, await soon(task.promise), () => task.destroy()]; }
    catch (e) {
      task.destroy(); if (e.name === "PasswordException") throw new Error("That PDF has a password. Open it in Files, save a copy without one, and pick that."); if (!cut(e) && e.message !== HUNG) throw new Error("That PDF is damaged or not a PDF.");
      pdf = undefined; pdfs++; if (go === 2 || navigator.onLine === false) throw told(e); await rest(1500);                 // its worker was lost on the way, and a PDF reader that lost it once never asks again: a fresh one does
    }
  }
}
export async function pagePicture(page, wide, most = MOST) {      // one page of a PDF, drawn
  const v = page.getViewport({ scale: 1 }), big = page.getViewport({ scale: Math.min(4, wide / v.width, Math.sqrt(most / (v.width * v.height))) }), g = board(Math.round(big.width), Math.round(big.height));
  try { await soon(page.render({ canvas: g.canvas, canvasContext: g, viewport: big }).promise); } catch (e) { g.canvas.width = g.canvas.height = 0; throw e; } return g.canvas;
}
const letterCount = (ls) => ls.join("").replace(/\s/g, "").length;
function rowsOf(bits) {                                 // words that stand on one line belong together, whatever order the file keeps them in
  const rows = [];
  for (const b of bits) { const r = rows.find((q) => Math.abs(q.y - b.y) < b.tall * 0.5); if (r) r.bits.push(b); else rows.push({ y: b.y, bits: [b] }); }
  return rows.sort((a, b) => a.y - b.y).map((r) => r.bits.sort((a, b) => a.x - b.x).reduce((s, b, i, all) => s + (i && b.x - all[i - 1].end > b.tall * 0.18 && !/\s$/.test(s) ? (b.x - all[i - 1].end > b.tall * 1.6 ? "   " : " ") : "") + b.s, "").trimEnd());
}
async function pdfPage(m, page) {                       // -> the lines of one page
  const v = page.getViewport({ scale: 1 }), t = await soon(page.getTextContent()), across = [], down = [], up = [];
  for (const it of t.items) {                          // where each piece stands as the page is shown, also when it is stored turned
    if (!it.str?.trim()) continue; const k = m.Util.transform(v.transform, it.transform), tall = Math.hypot(k[2], k[3]) || it.height || 10, wide = (it.width || 0) * (page.userUnit || 1);
    if (Math.abs(k[0]) >= Math.abs(k[1])) across.push({ x: k[4], end: k[4] + wide, y: k[5], tall, s: it.str }); else (k[1] > 0 ? down : up).push({ x: k[1] > 0 ? k[5] : -k[5], end: (k[1] > 0 ? k[5] : -k[5]) + wide, y: k[1] > 0 ? -k[4] : k[4], tall, s: it.str });
  }
  let lines = [...rowsOf(across), ...rowsOf(down), ...rowsOf(up)]; const own = letterCount(lines);
  // a scan, or a scan with only a fax line of real text on top: read it as a picture, and keep whichever gave more
  if (own < 12 || own < 300 && (await soon(page.getOperatorList())).fnArray.some((x) => [m.OPS.paintImageXObject, m.OPS.paintInlineImageXObject, m.OPS.paintImageMaskXObject, m.OPS.paintImageXObjectRepeat].includes(x))) {
    const c = await pagePicture(page, 1900);
    try { const seen = (await paperWords(c, c.width, c.height)).map(rowText); if (letterCount(seen) > own * 1.3) return seen; } finally { c.width = c.height = 0; }
  }
  const typed = [];                                      // what was filled in on a form, or written on top of the page
  for (const a of await soon(page.getAnnotations()).catch(() => [])) {
    if (a.hidden || a.noView) continue; const said = a.subtype === "Widget" ? (a.fieldType === "Btn" ? (a.checkBox || a.radioButton ? (a.fieldValue && a.fieldValue !== "Off" && a.fieldValue === (a.exportValue ?? a.buttonValue) ? "[x]" : "") : "") : [a.fieldValue].flat().filter((x) => typeof x === "string").join(", ")) : a.subtype === "FreeText" ? a.contentsObj?.str || "" : ""; if (!said.trim()) continue;
    const k = v.transform, on = (x, y) => [k[0] * x + k[2] * y + k[4], k[1] * x + k[3] * y + k[5]], [x1, y1] = on(a.rect[0], a.rect[1]), [x2, y2] = on(a.rect[2], a.rect[3]), x = Math.min(x1, x2), y = Math.max(y1, y2), high = Math.abs(y1 - y2), ls = said.split(/\r\n?|\n/), tall = Math.min(12, high / ls.length || 12); ls.forEach((s, i) => typed.push({ x, end: x + s.length * tall * 0.5, y: y - (high - tall * ls.length) / 2 - (ls.length - 1 - i) * tall - tall * 0.22, tall, s }));
  }
  return typed.length ? [...rowsOf([...across, ...typed]), ...rowsOf(down), ...rowsOf(up)] : lines;
}
export async function readPaper(f, step) {             // -> the lines of a photo, a PDF, a Word file or a text file
  if (/\.docx$/i.test(f.name || "")) { await getReady(); return JSON.parse(await python("word_file", [f])); }
  if (/\.(txt|md|csv|log)$/i.test(f.name || "") || f.type.startsWith("text/")) return (await f.text()).split(/\r?\n/);
  if (/\.pdf$/i.test(f.name || "") || f.type === "application/pdf") {
    step("Opening the PDF");
    const [m, doc, close] = await openPdf(f), out = [];
    try {
      for (let n = 1; n <= doc.numPages && !enough; n++) {
        step(`Reading page ${n} of ${doc.numPages}`); const page = await soon(doc.getPage(n)), lines = await pdfPage(m, page);
        if (n > 1) out.push(""); out.push(...lines); page.cleanup();
      }
    } finally { close(); }
    return out;
  }
  step("Reading the picture");
  const url = URL.createObjectURL(f);
  try { const im = await openedPic(url, "This phone can't open that file. Pictures, PDF, Word and text files work."); return (await paperWords(im, im.naturalWidth, im.naturalHeight, step)).map(rowText); }
  finally { URL.revokeObjectURL(url); }
}

// ---------------------------------------------------------------- speech
let ear, idle, hush;
const quiet = () => { clearTimeout(idle); ear?.terminate(); ear = undefined; const f = hush; hush = undefined; f?.(new Error("the speech reader was closed")); };
async function soundOf(file) {                          // -> the sound of a file, one channel, 16,000 points a second
  if (file.size > 4e8) throw new Error("That file is too big for this phone to pull the sound from. Trim it to the voice message first.");
  const open = (c, raw) => soon(new Promise((yes, no) => { const p = c.decodeAudioData(raw, yes, no); p?.catch?.(no); })); let b, w;
  try { b = await open(new OfflineAudioContext(1, 1, 16000), await file.arrayBuffer()); }      // opened at the low rate right away: a third of the memory
  catch {
    const c = new (window.AudioContext || window.webkitAudioContext)();
    try { b = await open(c, await file.arrayBuffer()); } catch (e) { throw noRoom(e) || e?.message === HUNG ? e : new Error("There's no sound this phone can open in that file."); } finally { c.close?.(); }
  }
  if (b.duration > 600) throw new Error("That's over ten minutes. Trim it to the voice message first.");
  if (b.sampleRate === 16000) { w = b.getChannelData(0).slice(); for (let c = 1; c < b.numberOfChannels; c++) { const d = b.getChannelData(c); for (let i = 0; i < w.length; i++) w[i] += d[i]; } if (b.numberOfChannels > 1) for (let i = 0; i < w.length; i++) w[i] /= b.numberOfChannels; }
  else { const o = new OfflineAudioContext(1, Math.max(1, Math.ceil(b.duration * 16000)), 16000), s = o.createBufferSource(); s.buffer = b; s.connect(o.destination); s.start(); w = (await soon(o.startRendering())).getChannelData(0); }
  let top = 0; for (const x of w) top = Math.max(top, Math.abs(x));
  if (top < 0.004) throw new Error("That recording is silent. Screen recordings only keep sound that played out loud, not a call.");
  if (top < 0.5) for (let i = 0; i < w.length; i++) w[i] *= 0.7 / top;
  return w;
}
export async function hear(file, step) {                // step(text, done, all)
  step("Getting the sound out of the recording");
  const sound = await soundOf(file); let r;
  clearTimeout(idle); step("Getting the speech reader ready");
  try {
    for (let tight = 0, lost = 0; ;) {
      try { r = await listen(sound.slice(), step); break; }
      catch (e) {
        quiet(); const room = noRoom(e); if (room ? ++tight === 3 : ++lost === 2 || navigator.onLine === false || !cut(e)) throw told(e);
        step(room ? "Making room for the speech reader" : "The download was cut off. Once more"); if (room) await letGo(); await rest((tight + lost) * 1500);
      }
    }
  } finally { clearTimeout(idle); idle = setTimeout(quiet, 90000); }      // it takes the most memory of all, so it doesn't stay open for nothing
  const parts = r.parts.filter((p) => p.text && !/^[[(*].*[\])*]$/.test(p.text)).map((p) => ({ from: p.from || 0, to: p.to || 0, text: p.text }));
  if (!parts.length) throw new Error("No words were heard in that recording.");
  return parts;
}
function listen(sound, step) {
  const got = {}, me = ear ??= new Worker(new URL("voice/voice.js", document.baseURI), { type: "module" }), most = 300000 + sound.length / 4;      // five minutes and four times as long as the recording
  return new Promise((yes, no) => {
    const a = alarm(() => most, () => { stop_(new Error(HUNG)); if (ear === me) quiet(); }), end = (f) => (x) => { a.off(); if (hush === stop_) hush = undefined; f(x); }, stop_ = end(no); hush = stop_;
    me.onerror = (e) => { if (ear === me) { ear = undefined; me.terminate(); } stop_(new Error(e.message ? "The speech reader stopped: " + e.message : "The speech reader could not start.")); };
    me.onmessage = ({ data: d }) => {
      a.heard();
      if (d.ok) return end(yes)(d.ok);
      if (d.bad) return stop_(new Error("The speech reader stopped: " + d.bad));
      if (d.p.reading) return step("Listening");
      got[d.p.file] = d.p;
      const so = Object.values(got).reduce((n, x) => n + x.got, 0), z = Object.values(got).reduce((n, x) => n + x.all, 0);
      step(`Downloading the speech reader, ${Math.round(so / 1e6)} of ${Math.round(z / 1e6)} MB`, so, z);
    };
    me.postMessage({ id: 1, sound }, [sound.buffer]);
  });
}
