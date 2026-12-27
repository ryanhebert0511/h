// Reads pictures and PDFs on this device: Tesseract for pictures, pdf.js for PDFs. Both are files of this page.
import { tidy } from "./text.js";
const here = new URL("./lib/", import.meta.url).href;
let worker = null, starting = null, tell = null, engineOnce = null, halt = null, life = 0;
export const SIDE = 2600;               // a page is read with its longer side at most this many dots
export function canvas(w, h) { const c = document.createElement("canvas"); c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h)); return c; }
export const free = (...cs) => { for (const c of cs) if (c) c.width = c.height = 0; }; // an iPhone gives a page only so much room for canvases, and takes it back late
export const pen = (c) => c.getContext("2d", { willReadFrequently: true });
export const toBlob = (c, type = "image/jpeg", q = 0.86) => new Promise((yes, no) => c.toBlob((b) => b ? yes(b) : no(new Error("The picture couldn't be saved.")), type, q));
export async function sha256(data) { const d = await crypto.subtle.digest("SHA-256", data); return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join(""); }
async function bring(name, note) { // a file of this page, with how far it is
  const r = await fetch(here + name); if (!r.ok) throw new Error(`Part of this page couldn't be loaded (${name}, ${r.status}). Check the connection and try again.`);
  const size = +r.headers.get("Content-Length") || 0; if (!r.body?.getReader) return new Uint8Array(await r.arrayBuffer());
  const parts = []; let got = 0; const from = r.body.getReader(); for (;;) { const { done, value } = await from.read(); if (done) break; parts.push(value); got += value.length; note?.(size && got <= size ? got / size : 0); }
  const out = new Uint8Array(got); let at = 0; for (const p of parts) { out.set(p, at); at += p.length; } return out;
}
const script = (src) => engineOnce ||= new Promise((yes, no) => { const s = document.createElement("script"); s.src = src; s.onload = yes; s.onerror = () => { engineOnce = null; no(new Error("The reader couldn't be loaded. Check the connection and try again.")); }; document.head.append(s); });
export function ready(note) {
  if (worker) return Promise.resolve(worker);
  if (starting) return starting; const mine = life, on = () => { if (mine !== life) throw new Error("Stopped."); };
  return starting = (async () => {
    note?.("Getting the reader ready (first time only)", 0);
    await script(here + "tesseract.min.js");
    // The library adds "/eng.traineddata.gz" to langPath; as a question it still names our one file. Fetching it here first shows how far it is.
    await bring("eng.bin?of=/eng.traineddata.gz", (p) => note?.("Getting the reader ready (first time only)", p * 0.8)); on();
    const w = await self.Tesseract.createWorker("eng", 1, { workerPath: here + "worker.min.js", corePath: here + "tesseract-core-simd-lstm.wasm.js", langPath: here + "eng.bin?of=", workerBlobURL: false, cacheMethod: "none", logger: (m) => { if (m.status === "recognizing text") tell?.(m.progress); }, errorHandler: () => {} });
    if (mine === life) await w.setParameters({ preserve_interword_spaces: "0", user_defined_dpi: "200" }); if (mine !== life) { w.terminate().catch(() => {}); on(); }
    return worker = w;
  })().catch((e) => { if (mine === life) { starting = null; worker = null; } throw e instanceof Error ? e : new Error("The reader didn't start: " + e); });
}
// Ends the reader at once. Whoever was waiting for it hears so, or they would wait forever.
export async function stop() { life++; const w = worker; worker = null; starting = null; tell = null; halt?.(new Error("Stopped.")); halt = null; try { await w?.terminate(); } catch { /* gone already */ } }

export async function picture(blob) { // any picture this browser can show, the right way up, as a canvas
  let im; try { im = await createImageBitmap(blob, { imageOrientation: "from-image" }); } catch { im = await new Promise((yes, no) => { const i = new Image(), u = URL.createObjectURL(blob); i.onload = () => { yes(i); setTimeout(() => URL.revokeObjectURL(u), 2000); }; i.onerror = () => { URL.revokeObjectURL(u); no(new Error("This file isn't a picture this browser can open.")); }; i.src = u; }); }
  const w = im.naturalWidth || im.width, h = im.naturalHeight || im.height; if (!w || !h) throw new Error("This picture is empty.");
  const k = Math.min(1, SIDE / Math.max(w, h), Math.sqrt(12e6 / (w * h))), tall = h / w > 3 ? Math.min(1, Math.sqrt(12e6 / (w * h)), 1400 / w) : k, c = canvas(w * tall, h * tall), p = pen(c); p.fillStyle = "#fff"; p.fillRect(0, 0, c.width, c.height); p.imageSmoothingQuality = "high"; p.drawImage(im, 0, 0, c.width, c.height); im.close?.(); return c;
}
// A copy made easier to read: gray, dark on light, full contrast. how: {contrast, invert, turn}
export function prepared(src, how = {}) {
  const small = Math.max(src.width, src.height) < 1100 ? 2 : 1, turn = ((how.turn || 0) % 360 + 360) % 360, side = turn % 180 !== 0, w = src.width * small, h = src.height * small, c = canvas(side ? h : w, side ? w : h), p = pen(c);
  p.imageSmoothingQuality = "high"; p.translate(c.width / 2, c.height / 2); p.rotate(turn * Math.PI / 180); p.drawImage(src, -w / 2, -h / 2, w, h); p.setTransform(1, 0, 0, 1, 0, 0);
  const im = p.getImageData(0, 0, c.width, c.height), d = im.data, bins = new Uint32Array(256); for (let i = 0; i < d.length; i += 4) { const g = (d[i] * 77 + d[i + 1] * 150 + d[i + 2] * 29) >> 8; d[i] = g; bins[g]++; }
  const n = d.length / 4, cut = (from, step, part) => { let s = 0, g = from; while (s < n * part && g >= 0 && g < 256) { s += bins[g]; g += step; } return g - step; }, low = cut(0, 1, how.contrast ? 0.03 : 0.004), high = cut(255, -1, how.contrast ? 0.05 : 0.004); let mean = 0; for (let g = 0; g < 256; g++) mean += g * bins[g]; mean /= n;
  const flip = how.invert ?? mean < 105, span = Math.max(1, high - low); for (let i = 0; i < d.length; i += 4) { let g = Math.max(0, Math.min(255, (d[i] - low) * 255 / span)); if (flip) g = 255 - g; d[i] = d[i + 1] = d[i + 2] = g; d[i + 3] = 255; }
  p.putImageData(im, 0, 0); return { canvas: c, scale: small, turn, w, h };
}
// Light words on dark patches (your own chat bubbles, the colored bar on a bill): the same page with only those patches, dark on white. null when there are none.
export function patches(c) {
  const W = c.width, H = c.height, d = pen(c).getImageData(0, 0, W, H).data, S = 8, cw = Math.ceil(W / S), ch = Math.ceil(H / S), dark = new Uint8Array(cw * ch);
  for (let y = 0; y < ch; y++) for (let x = 0; x < cw; x++) { let n = 0, all = 0; for (let j = y * S; j < Math.min(H, y * S + S); j += 2) for (let i = x * S; i < Math.min(W, x * S + S); i += 2) { all++; if (d[(j * W + i) * 4] < 178) n++; } dark[y * cw + x] = n > all * 0.5 ? 1 : 0; }
  const seen = new Uint8Array(cw * ch), found = [];
  for (let k = 0; k < dark.length; k++) if (dark[k] && !seen[k]) { let x0 = cw, x1 = 0, y0 = ch, y1 = 0, n = 0; const todo = [k]; seen[k] = 1; while (todo.length) { const q = todo.pop(), x = q % cw, y = (q - x) / cw; n++; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); for (const r of [x > 0 && q - 1, x < cw - 1 && q + 1, y > 0 && q - cw, y < ch - 1 && q + cw]) if (r !== false && dark[r] && !seen[r]) { seen[r] = 1; todo.push(r); } } const w = x1 - x0 + 1, h = y1 - y0 + 1; if (w >= 7 && h >= 4 && n > w * h * 0.5) found.push([x0 * S, y0 * S, Math.min(W, (x1 + 1) * S), Math.min(H, (y1 + 1) * S)]); }
  if (!found.length) return null; const out = canvas(W, H), o = pen(out), im = o.createImageData(W, H), t = im.data; t.fill(255); let any = false;
  for (const [x0, y0, x1, y1] of found) {
    const w = x1 - x0, h = y1 - y0, v = new Uint8Array(w * h), out_ = new Uint8Array(w * h), bins = new Uint32Array(256); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const g = d[((y + y0) * W + x + x0) * 4]; v[y * w + x] = g; bins[g]++; } let bg = 0; for (let g = 1, best = 0; g < 200; g++) if (bins[g] > best) { best = bins[g]; bg = g; } if (255 - bg < 60) continue;
    const edge = (bg + 255) / 2; // outside the patch's rounded corners there's page, not words
    for (let y = 0; y < h; y++) { let x = 0; while (x < w && v[y * w + x] > edge) out_[y * w + x++] = 1; x = w - 1; while (x >= 0 && v[y * w + x] > edge) out_[y * w + x--] = 1; } for (let x = 0; x < w; x++) { let y = 0; while (y < h && v[y * w + x] > edge) out_[y++ * w + x] = 1; y = h - 1; while (y >= 0 && v[y * w + x] > edge) out_[y-- * w + x] = 1; }
    let light = 0, deep = 0; for (let k = 0; k < v.length; k++) if (!out_[k]) { if (v[k] > bg + 60) light++; else if (v[k] < bg - 60) deep++; } if (Math.max(light, deep) < w * h * 0.01) continue; any = true; // light words on a dark patch, or dark words on a middling one
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const k = y * w + x; if (out_[k]) continue; const g = light >= deep ? 255 - Math.max(0, Math.min(255, (v[k] - bg - 12) * 255 / (235 - bg))) : Math.min(255, v[k] * 255 / Math.max(1, bg - 14)), q = ((y + y0) * W + x + x0) * 4; t[q] = t[q + 1] = t[q + 2] = g; }
  }
  if (!any) return null; o.putImageData(im, 0, 0); out.rects = found; return out;
}
// Is there a row of ink that no line read covers? The usual mode leaves out a line it finds too hard (stars on a card slip); then a second mode is asked.
function missed(c, boxes) {
  const W = c.width, H = c.height, d = pen(c).getImageData(0, 0, W, H).data, S = 8, cw = Math.ceil(W / S), ch = Math.ceil(H / S), open = new Uint8Array(cw * ch).fill(1); for (const [x0, y0, x1, y1] of boxes) for (let y = Math.max(0, Math.floor((y0 - 8) / S)); y <= Math.min(ch - 1, Math.floor((y1 + 8) / S)); y++) open.fill(0, y * cw + Math.max(0, Math.floor((x0 - 8) / S)), y * cw + Math.min(cw - 1, Math.floor((x1 + 8) / S)) + 1);
  let tall = 0, most = 0; for (let y = 0; y <= ch; y++) { let n = 0; if (y < ch) for (let x = 0; x < cw; x++) if (open[y * cw + x]) { let ink = 0; for (let j = y * S; j < Math.min(H, y * S + S); j += 2) for (let i = x * S; i < Math.min(W, x * S + S); i += 2) if (d[(j * W + i) * 4] < 120) ink++; if (ink >= 2) n++; } if (n >= 5) { tall++; most = Math.max(most, n); } else { if (tall >= 3 && tall <= 16 && most >= 8) return true; tall = 0; most = 0; } } return false;
}
const box = (b) => [b.x0, b.y0, b.x1, b.y1];
export async function recognize(src, how, note) { // [{t, conf, box, words}] in the dots of `src`
  const w = await ready(note), made = prepared(src, how), light = patches(made.canvas), passes = light ? 2 : 1, out = await sweep(w, made.canvas, (p) => note?.(null, p / passes));
  const over = (a, b) => Math.min(a[2], b[2]) - Math.max(a[0], b[0]) > 4 && Math.min(a[3], b[3]) - Math.max(a[1], b[1]) > (Math.min(a[3] - a[1], b[3] - b[1])) * 0.4;
  if (light) for (const l of await sweep(w, light, (p) => note?.(null, (1 + p) / passes))) { const sure = l.words.reduce((s, x) => s + x.conf, 0) / l.words.length; if (sure < 55 || !l.words.some((x) => /[A-Za-z0-9]{2}|^[AIai]$/.test(x.t))) continue; for (const o of out) o.words = o.words.filter((x) => !(l.words.some((y) => over(x.box, y.box)) && x.conf <= sure + 5)); if (!out.some((o) => o.words.some((x) => l.words.some((y) => over(x.box, y.box))))) out.push({ ...l, on: light }); }
  if (missed(made.canvas, [...out.flatMap((l) => l.words.map((x) => x.box)), ...(light?.rects || [])])) { if (worker !== w) throw new Error("Stopped."); await w.setParameters({ tessedit_pageseg_mode: "4" }); try { for (const l of await sweep(w, made.canvas, () => {})) { const sure = l.words.reduce((s, x) => s + x.conf, 0) / l.words.length; if (sure >= 30 && l.words.some((x) => /[A-Za-z0-9]{3}/.test(x.t)) && !out.some((o) => o.words.some((x) => l.words.some((y) => over(x.box, y.box))))) out.push(l); } } finally { if (worker === w) await w.setParameters({ tessedit_pageseg_mode: "6" }); } }
  await twice(w, made.canvas, out); free(made.canvas, light);
  const back = ([x0, y0, x1, y1]) => { const s = made.scale; if (made.turn === 0) return [x0 / s, y0 / s, x1 / s, y1 / s]; if (made.turn === 180) return [(made.w - x1) / s, (made.h - y1) / s, (made.w - x0) / s, (made.h - y0) / s]; return made.turn === 90 ? [y0 / s, (made.h - x1) / s, y1 / s, (made.h - x0) / s] : [(made.w - y1) / s, x0 / s, (made.w - y0) / s, x1 / s]; };
  return out.filter((l) => l.words.some((x) => /[\p{L}\p{N}]/u.test(x.t)) || l.words.map((x) => x.t).join("").length > 2).sort((a, b) => a.words[0].box[1] - b.words[0].box[1]).map(({ words }) => { const ws = words.map((x, i) => ({ t: mend(x.t, words[i - 1]?.t, words[i + 1]?.t), conf: x.conf, box: back(x.box).map(Math.round), ...(x.alt ? { alt: x.alt } : {}) })); return lineOf(ws); });
}
const mend = (t, before = "", after = "") => /^[|l]$/.test(t) && (/^[a-z]/.test(after) || /^[a-z]+$/i.test(before)) ? "I" : t.replace(/^\|(?=['\u2019][a-z])/, "I").replace(/^([Ii])tis$/, "$1t is"); // what this reader often gets wrong
// Numbers are read a second time, at another size: a digit that comes out differently is marked as doubtful and keeps both readings (alt).
const plain = (t) => t.replace(/^[^\w$(]+|[^\w%)]+$/g, "").replace(/\s/g, ""), shaped = (t) => /^\(?-?\$?\d{1,3}(,?\d{3})*\.\d\d\)?$|^\d{1,2}([/-])\d{1,2}\2(\d{2}|\d{4})$|^(\(?[2-9]\d\d\)?[-.]?)?[2-9]\d\d[-.]\d{4}$/.test(t);
async function twice(w, page, out) { // in parts that every iPhone has the room for
  const rows = out.filter((l) => l.words.some((x) => /\d/.test(x.t))).slice(0, 240), most = 9e6 / (page.width * 1.5), tall = (l) => (Math.max(...l.words.map((x) => x.box[3])) - Math.min(...l.words.map((x) => x.box[1]))) * 3; let part = [], h = 0;
  for (const l of rows) { if (part.length && h + tall(l) > most) { await twiceOf(w, page, part); part = []; h = 0; } part.push(l); h += tall(l); } if (part.length) await twiceOf(w, page, part);
}
async function twiceOf(w, page, rows) {
  if (worker !== w) return;
  const tall = rows.map((l) => Math.max(...l.words.map((x) => x.box[3])) - Math.min(...l.words.map((x) => x.box[1]))).sort((a, b) => a - b)[rows.length >> 1], r = tall > 42 ? 0.7 : 1.5, at = []; let y = 10;
  for (const l of rows) { const y0 = Math.min(...l.words.map((x) => x.box[1])), y1 = Math.max(...l.words.map((x) => x.box[3])), pad = (y1 - y0) * 0.22, top = Math.max(0, y0 - pad), h = Math.min(page.height, y1 + pad) - top; at.push([y, h * r, top, h]); y += h * r + tall * r * 0.5; }
  const c = canvas(page.width * r, y + 10), p = pen(c); p.fillStyle = "#fff"; p.fillRect(0, 0, c.width, c.height); p.imageSmoothingQuality = "high"; rows.forEach((l, i) => { const [ty, th, top, h] = at[i]; p.drawImage(l.on || page, 0, top, page.width, h, 0, ty, page.width * r, th); });
  const again = (await sweep(w, c, () => {})).flatMap((l) => l.words.map((x) => { const mid = (x.box[1] + x.box[3]) / 2, i = at.findIndex(([ty, th]) => mid > ty + th * 0.2 && mid < ty + th * 0.8); return { i, t: x.t, conf: x.conf, x0: x.box[0] / r, x1: x.box[2] / r }; })); free(c);
  rows.forEach((l, i) => { for (const x of l.words) { if (!/\d/.test(x.t)) continue; const [x0, , x1] = x.box, same = again.filter((q) => q.i === i && Math.min(q.x1, x1) - Math.max(q.x0, x0) > Math.min(q.x1 - q.x0, x1 - x0) * 0.5); if (!same.length) { x.conf = Math.min(x.conf, 60); continue; }
    const t = same.map((q) => q.t).join(""), conf = Math.min(...same.map((q) => q.conf)); if (plain(t) === plain(x.t)) { x.conf = Math.max(x.conf, conf); continue; } if (same.some((q) => q.x0 < x0 - (x1 - x0) * 0.4 || q.x1 > x1 + (x1 - x0) * 0.4) || !/\d/.test(t)) { x.conf = Math.min(x.conf, 60); continue; } // the two readings cut the words differently
    const better = shaped(plain(t)) !== shaped(plain(x.t)) ? shaped(plain(t)) : conf > x.conf + 2; [x.t, x.alt] = better ? [t, x.t] : [x.t, t]; x.conf = Math.min(x.conf, conf, 60); } });
}
async function sweep(w, whole, note) { // a tall screenshot is read in pieces that overlap
  const H = whole.height, step = 3000, out = [], pieces = []; if (H <= 4200) pieces.push([0, H]); else for (let y = 0; y < H; y += step - 200) { pieces.push([y, Math.min(H, y + step)]); if (y + step >= H) break; }
  for (let i = 0; i < pieces.length; i++) {
    if (worker !== w) throw new Error("Stopped."); const [top, end] = pieces[i]; let c = whole; if (pieces.length > 1) { c = canvas(whole.width, end - top); pen(c).drawImage(whole, 0, -top); }
    tell = (p) => note?.((i + p) / pieces.length); const { data } = await Promise.race([w.recognize(c, {}, { blocks: true, text: false }), new Promise((_, no) => { halt = no; })]); if (c !== whole) free(c);
    for (const b of data.blocks || []) for (const para of b.paragraphs || []) for (const l of para.lines || []) {
      const words = (l.words || []).map((x) => ({ t: tidy(x.text), conf: Math.round(x.confidence), box: box(x.bbox) })).filter((x) => x.t && (x.conf > 12 || /\w{2}/.test(x.t))); if (!words.length || words.every((x) => !/[\p{L}\p{N}]/u.test(x.t)) && words.map((x) => x.t).join("").length < 3) continue;
      words.forEach((x) => { x.box = [x.box[0], x.box[1] + top, x.box[2], x.box[3] + top]; }); const mid = (Math.min(...words.map((x) => x.box[1])) + Math.max(...words.map((x) => x.box[3]))) / 2;
      if ((i && mid < top + 100) || (i < pieces.length - 1 && mid >= end - 100)) continue; out.push({ words }); // each line belongs to the piece that shows it whole
    }
  }
  return out;
}
export const lineOf = (words) => ({ t: tidy(words.map((x) => x.t).join(" ")), conf: Math.round(words.reduce((s, x) => s + x.conf, 0) / words.length), box: [Math.min(...words.map((x) => x.box[0])), Math.min(...words.map((x) => x.box[1])), Math.max(...words.map((x) => x.box[2])), Math.max(...words.map((x) => x.box[3]))], words });
// Rows that stand side by side (a thing and its price) come out as one line, top to bottom.
export function inRows(lines) {
  const rows = []; for (const l of [...lines].sort((a, b) => a.box[1] - b.box[1])) { const mid = (l.box[1] + l.box[3]) / 2, r = rows.find((x) => mid > x.y0 && mid < x.y1 && !x.parts.some((p) => p.box[0] < l.box[2] && l.box[0] < p.box[2])); if (r) r.parts.push(l); else rows.push({ y0: l.box[1], y1: l.box[3], parts: [l] }); }
  return rows.map((r) => r.parts.length === 1 ? r.parts[0] : lineOf(r.parts.sort((a, b) => a.box[0] - b.box[0]).flatMap((p) => p.words)));
}
let pdfLib = null;
// Safari's own image decoder leaves the first scanned picture out, so PDF.js uses its own.
async function pdf(data) { if (!pdfLib) { pdfLib = await import(here + "pdf.min.mjs"); pdfLib.GlobalWorkerOptions.workerSrc = here + "pdf.worker.min.mjs"; } return pdfLib.getDocument({ data, isEvalSupported: false, isImageDecoderSupported: false, disableAutoFetch: true, wasmUrl: here + "pdf/" }).promise; }
const PART = 40; // pages of a PDF at a time: a longer one goes on where the last part ended
// One file as pages: [{name, w, h, lines, image: Blob}]. how.from: the first page of a PDF to read; .next on the answer: where to go on, 0 when that was all.
export async function readFile(file, how, note, stopped = () => false) {
  const name = file.name || "picture"; note?.(name, 0);
  if (/pdf$/i.test(file.type) || /\.pdf$/i.test(name)) {
    let doc; try { doc = await pdf(new Uint8Array(await file.arrayBuffer())); } catch (e) { throw new Error(/password/i.test(e?.name + e?.message) ? "This PDF has a password. Open it in Files, take a screenshot of the page, and use that." : "This PDF couldn't be opened."); }
    try {
      const out = [], from = how?.from || 1, last = Math.min(doc.numPages, from + PART - 1);
      for (let n = from; n <= last && !stopped(); n++) {
        note?.(`${name}, page ${n} of ${doc.numPages}`, (n - from) / (last - from + 1)); const page = await doc.getPage(n), one = page.getViewport({ scale: 1 }), v = page.getViewport({ scale: Math.min(2.4, SIDE / Math.max(one.width, one.height)) }), c = canvas(v.width, v.height); await page.render({ canvasContext: pen(c), viewport: v, background: "#fff" }).promise;
        const typed = await typedOn(page, v), letters = typed.reduce((s, l) => s + l.t.length, 0); let lines = typed;
        // A scan with a court's stamp typed over it: the stamp is text, the letter itself is a picture. Both are wanted.
        if (letters <= 40 || (letters < 1500 && await pictured(page))) { const seen = await recognize(c, how, note), over = (b) => typed.some((l) => Math.min(b[2], l.box[2]) - Math.max(b[0], l.box[0]) > (b[2] - b[0]) * 0.5 && Math.min(b[3], l.box[3]) - Math.max(b[1], l.box[1]) > (b[3] - b[1]) * 0.4); lines = [...typed, ...seen.map((l) => l.words.filter((w) => !over(w.box))).filter((ws) => ws.length).map(lineOf)]; }
        out.push({ name: doc.numPages > 1 ? `${name} p${n}` : name, w: c.width, h: c.height, lines: inRows(lines), image: how?.text ? null : await toBlob(c) }); free(c); page.cleanup();
      }
      out.next = last < doc.numPages && !stopped() ? last + 1 : 0; out.of = doc.numPages; out.from = from; return out;
    } finally { doc.loadingTask?.destroy?.().catch?.(() => {}); }
  }
  if (/^text\//.test(file.type) || /\.(txt|md|csv)$/i.test(name)) return [{ name, w: 0, h: 0, lines: (await file.text()).split(/\r\n?|\n/).map(tidy).filter(Boolean).map((t) => ({ t, conf: 100 })), image: null }];
  const c = await picture(file), raw = await recognize(c, how, note), out = [{ name, w: c.width, h: c.height, lines: how?.rows === false ? raw : inRows(raw), image: how?.text ? null : await toBlob(c) }]; free(c); return out;
}
// Only the words of a file, however long it is.
export async function wordsOf(file, note, stopped = () => false) { const out = []; let from = 1; do { const p = await readFile(file, { from, text: true }, note, stopped); out.push(...p.flatMap((x) => x.lines.map((l) => l.t))); from = p.next || 0; } while (from && !stopped()); return out; }
async function typedOn(page, v) { // the text a PDF brings itself, with what was typed or ticked in its form
  const at = (x0, y0, x1, y1) => { const [a, b] = v.convertToViewportPoint(x0, y0), [c, d] = v.convertToViewportPoint(x1, y1); return [Math.min(a, c), Math.min(b, d), Math.max(a, c), Math.max(b, d)].map(Math.round); }, ws = [];
  for (const x of (await page.getTextContent()).items) if (x.str?.trim()) { const [, , , , ex, ey] = x.transform, [px, py] = v.convertToViewportPoint(ex, ey), hh = Math.max(6, (x.height || Math.hypot(x.transform[2], x.transform[3])) * v.scale); ws.push({ t: tidy(x.str), conf: 100, box: [px, py - hh, px + x.width * v.scale, py + hh * 0.2].map(Math.round) }); }
  for (const a of await page.getAnnotations().catch(() => [])) {
    if (a.hidden || !a.rect) continue; const b = at(...a.rect); if (a.subtype === "FreeText" && a.contentsObj?.str) { ws.push({ t: tidy(a.contentsObj.str.replace(/\s+/g, " ")), conf: 100, box: b }); continue; } if (a.subtype !== "Widget") continue;
    if (a.fieldType === "Btn") { if (a.checkBox || a.radioButton) { const on = a.checkBox ? a.fieldValue && a.fieldValue !== "Off" && a.fieldValue === a.exportValue : a.fieldValue && a.fieldValue === a.buttonValue; ws.push({ t: on ? "[x]" : "[ ]", conf: 100, box: b }); } continue; }
    const said = [a.fieldValue].flat().filter((x) => typeof x === "string").join(", "); if (!said.trim() || a.password) continue;
    const rows = a.multiLine ? said.split(/\r\n?|\n/) : [said], h = (b[3] - b[1]) / rows.length; rows.forEach((t, i) => { if (t.trim()) ws.push({ t: tidy(t), conf: 100, box: [b[0], Math.round(b[1] + h * i), b[2], Math.round(b[1] + h * (i + 1))] }); });
  }
  return inRows(ws.filter((x) => x.t).map((x) => lineOf(split(x))));
}
async function pictured(page) { const { fnArray } = await page.getOperatorList(), O = pdfLib.OPS; return fnArray.some((f) => f === O.paintImageXObject || f === O.paintInlineImageXObject || f === O.paintImageMaskXObject || f === O.paintImageXObjectRepeat); }
function split(x) { const parts = x.t.split(" "); if (parts.length < 2) return [x]; const total = x.t.length, w = x.box[2] - x.box[0]; let at = 0; return parts.map((t) => { const a = x.box[0] + w * at / total; at += t.length + 1; return { t, conf: x.conf, box: [Math.round(a), x.box[1], Math.round(a + w * t.length / total), x.box[3]] }; }); }
export function camera(data) { // the date the photo itself gives, from its EXIF: "2026-12-20 14:05:06" or ""
  const b = new Uint8Array(data), v = new DataView(b.buffer, b.byteOffset, b.length); try { if (b[0] !== 255 || b[1] !== 216) return ""; let i = 2; while (i < b.length - 4 && b[i] === 255) { const size = v.getUint16(i + 2); if (b[i + 1] === 0xe1 && String.fromCharCode(...b.subarray(i + 4, i + 8)) === "Exif") { const t = i + 10, le = b[t] === 73, u2 = (o) => v.getUint16(t + o, le), u4 = (o) => v.getUint32(t + o, le), find = (at, tag) => { for (let k = 0, n = u2(at); k < n; k++) if (u2(at + 2 + k * 12) === tag) return at + 2 + k * 12; return 0; }, text = (e) => { const n = u4(e + 4), o = n > 4 ? u4(e + 8) : e + 8; return String.fromCharCode(...b.subarray(t + o, t + o + n - 1)); }, ifd = u4(4), sub = find(ifd, 0x8769), e = (sub && find(u4(sub + 8), 0x9003)) || find(ifd, 0x0132); const m = e && text(e).match(/^(\d{4}):(\d\d):(\d\d) (\d\d:\d\d:\d\d)/); return m ? `${m[1]}-${m[2]}-${m[3]} ${m[4]}` : ""; } if (b[i + 1] === 0xda) break; i += 2 + size; } } catch { /* no date in it */ } return "";
}
