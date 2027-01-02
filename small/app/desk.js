// The bigger jobs with files: a binder made of PDFs, photos and records, smaller pictures, and a table out of a picture.
import { h, icon, copy, hand, handAll, toast, btn, field, plural, size, local, sheet, choose, part, stayOn } from "./core.js?v=9e84d16a818a";
import { S, changed } from "./state.js?v=9e84d16a818a";
import { ui, shortApp } from "./views.js?v=9e84d16a818a";
import { openPdf, openedPic, pagePicture, blobOf, fit, wordsIn, lookAgain, cellIn, cents, spent } from "./engine.js?v=9e84d16a818a";
import { readable, cutsOf } from "./ruled.js?v=9e84d16a818a";
import { chatRecord, daySheet } from "./record.js?v=9e84d16a818a";
import { plain } from "./pdf.js?v=9e84d16a818a";

let lib; const pdfLib = () => lib ??= part("pdf/pdf-lib.mjs").catch((e) => { lib = undefined; throw e; });
const isPdf = (f) => /\.pdf$/i.test(f.name || "") || f.type === "application/pdf", stem = (n) => String(n || "").replace(/\.[^.\s]{1,5}$/, "");
async function openImage(file) { const url = URL.createObjectURL(file); try { return [await openedPic(url, `${file.name || "That file"} isn't a picture this phone can open`), () => URL.revokeObjectURL(url)]; } catch (e) { URL.revokeObjectURL(url); throw e; } }
function drawn(src, w, h_, paper = true, part = null) { const c = document.createElement("canvas"); c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h_)); const g = c.getContext("2d"); if (!g) throw new Error("out of memory for the picture"); if (paper) { g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); } g.imageSmoothingQuality = "high"; part ? g.drawImage(src, ...part, 0, 0, c.width, c.height) : g.drawImage(src, 0, 0, c.width, c.height); return c; }

// ---------------------------------------------------------------- the binder
export function pagesOf(text, n) {                      // "1-3, 5, 8-" -> the pages, counted from 0; null when it can't be meant
  const t = String(text || "").replace(/[\u2013\u2014]/g, "-").replace(/\s*-\s*/g, "-").trim(); if (!t) return Array.from({ length: n }, (_, i) => i);
  const out = []; for (const bit of t.split(/[,;\s]+/).filter(Boolean)) { const m = bit.match(/^(\d+)?(-)?(\d+)?$/); if (!m || !m[1] && !m[3]) return null; const a = m[1] ? +m[1] : 1, b = m[3] ? +m[3] : m[2] ? n : a; if (a < 1 || b < 1 || a > n || b > n) return null; for (let i = a; a <= b ? i <= b : i >= b; i += a <= b ? 1 : -1) out.push(i - 1); }
  return out.length ? out : null;
}
export const letterOf = (i) => { let s = ""; for (let n = i + 1; n; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + (n - 1) % 26) + s; return s; };
// where a point of the page as you see it (u from the left, v from the bottom) lies in the file's own measure, whichever way the page is turned
const spot = (box, turn, u, v) => turn === 90 ? [box.x + box.width - v, box.y + u] : turn === 180 ? [box.x + box.width - u, box.y + box.height - v] : turn === 270 ? [box.x + v, box.y + box.height - u] : [box.x + u, box.y + v];
export async function bind(items, { title = "Binder", contents = true, numbers = true, letters = "" } = {}, say = () => {}) {
  const L = await pdfLib(), out = await L.PDFDocument.create({ updateMetadata: false }), font = await out.embedFont(L.StandardFonts.Helvetica), bold = await out.embedFont(L.StandardFonts.HelveticaBold), ink = L.rgb(0.09, 0.13, 0.23), grey = L.rgb(0.36, 0.4, 0.46), parts = [];
  out.setTitle(title); out.setProducer("OCR Plus"); out.setCreator("OCR Plus"); out.setCreationDate(new Date()); out.setModificationDate(new Date());
  for (const [i, it] of items.entries()) {
    say(`Adding ${i + 1} of ${items.length}: ${it.name}`); const from = out.getPageCount();
    if (it.kind === "pic") {
      const [im, done] = await openImage(it.blob); let c;
      try {
        const cuts = cutsOf(im, im.naturalWidth, im.naturalHeight), some = pagesOf(it.range, cuts.length); if (!some) throw new Error(`${it.name} has ${plural(cuts.length, "page")}, so "${it.range}" doesn't fit`);
        for (const q of some) { const [from, tall] = cuts[q], wide = im.naturalWidth, k = Math.min(1, 2200 / Math.max(wide, tall), fit(wide, tall)); c = drawn(im, wide * k, tall * k, true, [0, from, wide, tall]);      // a long screenshot fills several pages instead of one with tiny letters
        if (it.turn) { const side = it.turn % 180, t = document.createElement("canvas"); t.width = side ? c.height : c.width; t.height = side ? c.width : c.height; const g = t.getContext("2d"); g.translate(t.width / 2, t.height / 2); g.rotate(it.turn * Math.PI / 180); g.drawImage(c, -c.width / 2, -c.height / 2); c.width = c.height = 0; c = t; }
        const flat = c.width > c.height, W = flat ? 792 : 612, H = flat ? 612 : 792, low = numbers ? 40 : 24, s = Math.min((W - 48) / c.width, (H - 24 - low) / c.height), jpg = await out.embedJpg(new Uint8Array(await (await blobOf(c, "image/jpeg", 0.82)).arrayBuffer()));
        out.addPage([W, H]).drawImage(jpg, { x: (W - c.width * s) / 2, y: low + (H - 24 - low - c.height * s) / 2, width: c.width * s, height: c.height * s }); c.width = c.height = 0; }
      } finally { done(); if (c) c.width = c.height = 0; }
    } else {
      const raw = new Uint8Array(await it.blob.arrayBuffer()), open = () => L.PDFDocument.load(raw.slice(), { updateMetadata: false }).catch((e) => { throw new Error(/encrypt|password/i.test(e.message) ? `${it.name} is locked with a password. Open it in Files, save a copy without one, and add that` : `${it.name} is damaged or not a PDF`); });
      let src = await open(); try { const f = src.getForm(); if (f.getFields().length) f.flatten(); } catch { src = await open(); }      // what was filled in on a form becomes part of the page
      const want = pagesOf(it.range, src.getPageCount()); if (!want) throw new Error(`${it.name} has ${plural(src.getPageCount(), "page")}, so "${it.range}" doesn't fit`);
      for (const p of await out.copyPages(src, want)) { out.addPage(p); if (it.turn) p.setRotation(L.degrees((((p.getRotation().angle + it.turn) % 360) + 360) % 360)); }
    }
    parts.push({ name: it.name, from, pages: out.getPageCount() - from, mark: letters ? `${letters === "letter" ? "" : letters + " "}${letterOf(i)}`.trim() : "" });
  }
  say("Putting it together"); const PER = 27, front = contents ? Math.max(1, Math.ceil(parts.length / PER)) : 0, body = out.getPages(), all = body.length + front, ctx = out.context, N = L.PDFName;
  const text = (p, t, u, v, { size: z = 10, f = font, color = ink, pad = 0, line = false } = {}) => {      // upright as you see the page, with white behind it so it can be read on anything
    const box = p.getCropBox(), turn = ((p.getRotation().angle % 360) + 360) % 360, w = f.widthOfTextAtSize(t, z), at = (a, b) => { const [x, y] = spot(box, turn, a, b); return { x, y, rotate: L.degrees(turn) }; };
    if (pad) p.drawRectangle({ ...at(u - pad, v - pad * 0.75), width: w + 2 * pad, height: z * 0.75 + pad * 1.5, color: L.rgb(1, 1, 1), opacity: 0.88, ...(line ? { borderColor: ink, borderWidth: 0.8 } : {}) }); p.drawText(t, { ...at(u, v), size: z, font: f, color }); return w;
  };
  const wideOf = (p) => { const b = p.getCropBox(), side = p.getRotation().angle % 180 !== 0; return [side ? b.height : b.width, side ? b.width : b.height]; };
  if (numbers) body.forEach((p, i) => { const t = `${i + 1 + front} of ${all}`, [W] = wideOf(p); text(p, t, (W - font.widthOfTextAtSize(t, 9)) / 2, 14, { size: 9, color: grey, pad: 3 }); });
  for (const q of parts) if (q.mark && q.pages) { const p = body[q.from], [W, H] = wideOf(p), t = plain(q.mark), w = bold.widthOfTextAtSize(t, 12); text(p, t, W - w - 22, H - 28, { size: 12, f: bold, pad: 6, line: true }); }
  const links = [];
  for (let k = 0; k < front; k++) {
    const p = out.insertPage(k, [612, 792]); let y = 724; if (!k) { const fits = (s) => { let t = plain(s).replace(/\n/g, " "); while (t.length > 3 && bold.widthOfTextAtSize(t, 22) > 500) t = t.slice(0, -1); return t; }; p.drawText(fits(title), { x: 54, y, size: 22, font: bold, color: ink }); y -= 20; p.drawText(`${plural(parts.length, "part")}, ${plural(all, "page")}, put together ${new Date().toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" })}`, { x: 54, y, size: 10, font, color: grey }); y -= 30; } else { p.drawText("Contents, continued", { x: 54, y, size: 13, font: bold, color: ink }); y -= 28; }
    for (const q of parts.slice(k * PER, (k + 1) * PER)) {
      const no = String(q.from + front + 1), left = q.mark ? 54 + Math.max(24, ...parts.map((x) => bold.widthOfTextAtSize(plain(x.mark), 11) + 14)) : 54; let t = plain(q.name).replace(/\n/g, " "); while (t.length > 3 && font.widthOfTextAtSize(t, 11) > 500 - left) t = t.slice(0, -2).trimEnd() + (t.endsWith("...") ? "" : "..."); if (q.mark) p.drawText(plain(q.mark), { x: 54, y, size: 11, font: bold, color: ink }); p.drawText(t, { x: left, y, size: 11, font, color: ink });
      const a = left + font.widthOfTextAtSize(t, 11) + 6, b = 558 - font.widthOfTextAtSize(no, 11); if (b - a > 14) p.drawLine({ start: { x: a, y: y + 2.5 }, end: { x: b - 6, y: y + 2.5 }, thickness: 0.6, color: grey, opacity: 0.6, dashArray: [1, 3] }); p.drawText(no, { x: b, y, size: 11, font, color: ink });
      const to = body[q.from]; if (to) p.node.addAnnot(ctx.register(ctx.obj({ Type: "Annot", Subtype: "Link", Rect: [50, y - 6, 562, y + 15], Border: [0, 0, 0], Dest: [to.ref, "Fit"] }))); y -= 23;
    }
    if (numbers) { const t = `${k + 1} of ${all}`; p.drawText(t, { x: (612 - font.widthOfTextAtSize(t, 9)) / 2, y: 14, size: 9, font, color: grey }); }
  }
  // the same list as bookmarks, for the side panel of a PDF reader
  const real = parts.filter((q) => q.pages), root = ctx.nextRef(), kids = real.map(() => ctx.nextRef());
  if (kids.length) { real.forEach((q, i) => ctx.assign(kids[i], ctx.obj({ Title: L.PDFHexString.fromText(`${q.mark ? q.mark + ": " : ""}${q.name}`), Parent: root, Dest: [body[q.from].ref, "Fit"], ...(i ? { Prev: kids[i - 1] } : {}), ...(i < kids.length - 1 ? { Next: kids[i + 1] } : {}) }))); ctx.assign(root, ctx.obj({ Type: "Outlines", First: kids[0], Last: kids.at(-1), Count: kids.length })); out.catalog.set(N.of("Outlines"), root); }
  return { blob: new Blob([await out.save({ useObjectStreams: true })], { type: "application/pdf" }), pages: all, parts };
}
const stack = []; let binding = false; const said = h("p", { class: "soft", role: "status", id: "bindsaid", style: "margin-top:0.7rem" }), again = (t = "binder") => changed("tool/" + t);      // drawn anew only while you look at it: it may end its work while you type somewhere else
export async function toBinder(files) {
  for (const f of files) {
    try {
      if (isPdf(f)) { const [, doc, close] = await openPdf(f); try { const c = await pagePicture(await doc.getPage(1), 130, 4e5); stack.push({ kind: "pdf", blob: f, name: stem(f.name) || "Pages", pages: doc.numPages, range: "", turn: 0, url: c.toDataURL("image/jpeg", 0.7) }); c.width = c.height = 0; } finally { close(); } }
      else { const [im, done] = await openImage(f), cuts = cutsOf(im, im.naturalWidth, im.naturalHeight), c = drawn(im, 130, 130 * cuts[0][1] / im.naturalWidth, true, [0, 0, im.naturalWidth, cuts[0][1]]); stack.push({ kind: "pic", blob: f, name: stem(f.name) || "Photo", pages: cuts.length, range: "", turn: 0, url: c.toDataURL("image/jpeg", 0.7) }); c.width = c.height = 0; done(); }
    } catch (e) { toast(e.message); }
  }
  again();
}
export function binderTool() {
  const o = ui.bind ??= { title: `Binder ${local().slice(0, 10)}`, contents: true, numbers: true, letters: "" }, sw = (k, t) => h("label", { class: "switch" }, h("span", {}, t), h("input", { type: "checkbox", role: "switch", checked: o[k], onchange: (e) => { o[k] = e.target.checked; } }));
  const swap = (i, n) => { const [x] = stack.splice(i, 1); stack.splice(i + n, 0, x); again(); }, act = (label, aria, f) => h("button", { type: "button", "aria-label": aria, onclick: f }, label);
  const addChat = () => { const cs = S.last?.result.chats || []; sheet("Add a chat as a dated record", (shut) => cs.length ? [h("p", { class: "soft" }, "Every message with its number, its day and who said it."), h("ul", { class: "rows", style: "margin-top:0.7rem" }, cs.slice(0, 60).map((c) => h("li", {}, h("button", { class: "row", onclick: async () => { shut(); await toBinder([new File([chatRecord(c)], `Messages with ${c.show}, ${shortApp(c.app)}.pdf`, { type: "application/pdf" })]); } }, icon("chat"), h("div", {}, h("b", {}, c.show), h("p", {}, `${shortApp(c.app)}, ${plural(c.messages.length, "message")}`)), ""))))] : h("p", {}, "There are no chats here yet.")); };
  const make = async () => { if (binding) return; for (const x of stack) { if (x.typed) x.name = x.typed.trim() || x.name; if (x.span && pagesOf(x.span, x.pages)) x.range = x.span.trim(); delete x.typed; delete x.span; } const sleep = stayOn(); binding = true; again(); try { const r = await bind(stack.map((x) => ({ ...x })), { ...o, title: o.title.trim() || "Binder" }, (t) => { said.className = "soft"; said.textContent = t; }); said.className = "ok"; said.textContent = `${plural(r.pages, "page")}, ${size(r.blob.size)}.`; await hand((o.title.trim() || "Binder") + ".pdf", "application/pdf", r.blob); } catch (e) { said.className = "bad"; said.textContent = "Stopped: " + e.message; } finally { binding = false; sleep(); again(); } };
  const total = stack.reduce((n, x) => n + (pagesOf(x.range, x.pages)?.length || 0), 0);
  return h("div", {}, h("div", { class: "acts grow", style: "margin-top:0" }, btn(stack.length ? "Add more files" : "Choose PDFs and photos", () => choose("application/pdf,.pdf,image/*", toBinder, true), stack.length ? "" : "main big", "doc"), btn("Add a chat's record", addChat, "", "chat"), S.last ? btn("Add today's day sheet", () => toBinder([new File([daySheet()], `Day sheet ${local().slice(0, 10)}.pdf`, { type: "application/pdf" })]), "", "cal") : null),
    stack.length ? [h("ol", { class: "rows", id: "stack", style: "margin-top:0.9rem" }, stack.map((x, i) => h("li", {}, h("div", { class: "row part" }, h("img", { src: x.url, alt: "", style: x.turn ? `transform:rotate(${x.turn}deg)` : null }), h("div", {},
      h("input", { type: "text", value: x.typed ?? x.name, "aria-label": `Name of part ${i + 1}`, autocomplete: "off", oninput: (e) => { x.typed = e.target.value; }, onchange: (e) => { x.name = e.target.value = e.target.value.trim() || x.name; delete x.typed; } }), x.pages > 1 ? h("div", { class: "pp" }, h("input", { type: "text", value: x.span ?? x.range, placeholder: `All ${x.pages} pages`, "aria-label": `Pages of part ${i + 1}, like 1-3, 5`, inputmode: "text", autocomplete: "off", oninput: (e) => { x.span = e.target.value; }, onchange: (e) => { delete x.span; if (!pagesOf(e.target.value, x.pages)) { e.target.value = x.range; return toast(`It has ${x.pages} pages. Write them like 1-3, 5`); } x.range = e.target.value.trim(); again(); } })) : null,
      h("div", { class: "acts" }, i > 0 && act("Up", `Move ${x.name} up`, () => swap(i, -1)), i < stack.length - 1 && act("Down", `Move ${x.name} down`, () => swap(i, 1)), act("Turn", `Turn ${x.name} a quarter`, () => { x.turn = (x.turn + 90) % 360; again(); }), act("Out", `Take ${x.name} out`, () => { stack.splice(i, 1); again(); }))))))),
      field("Name of the file", h("input", { type: "text", value: o.title, autocomplete: "off", oninput: (e) => { o.title = e.target.value; } })), h("div", { style: "margin-top:0.6rem" }, sw("contents", "Contents page in front"), sw("numbers", "Page numbers")), field("Mark each part", h("select", { onchange: (e) => { o.letters = e.target.value; } }, [["", "No"], ["Exhibit", "Exhibit A, Exhibit B"], ["Attachment", "Attachment A, Attachment B"], ["letter", "A, B, C"]].map(([v, t]) => h("option", { value: v, selected: v === o.letters }, t)))),
      h("div", { class: "acts" }, h("button", { type: "button", class: "main big", disabled: binding, onclick: make }, binding ? "Making it" : `Make one PDF, ${plural(total, "page")}`))] : null, said,
    h("p", { class: "soft", style: "margin-top:0.8rem" }, "Your files stay as they are; the binder is a new one. In a PDF reader, tap a line of the contents page to jump there."));
}

// ---------------------------------------------------------------- smaller pictures, with no place and camera details in them
export async function shrunk(file, { side = 0, most = 0, png = false } = {}) {
  const [im, done] = await openImage(file); let k = Math.min(1, side ? side / Math.max(im.naturalWidth, im.naturalHeight) : 1, fit(im.naturalWidth, im.naturalHeight)), blob, w, H;
  try {
    for (;;) {
      const c = drawn(im, im.naturalWidth * k, im.naturalHeight * k, !png); w = c.width; H = c.height;
      try { for (const q of png ? [1] : [0.88, 0.78, 0.68, 0.56]) { blob = await blobOf(c, png ? "image/png" : "image/jpeg", q); if (!most || blob.size <= most) break; } } finally { c.width = c.height = 0; }
      if (!most || blob.size <= most || Math.max(w, H) < 200) break; k *= Math.max(0.5, Math.min(0.88, Math.sqrt(most / blob.size)));
    }
  } finally { done(); }
  return { blob, w, h: H };
}
const small = { files: [], out: [], busy: false };
export function shrinkTool() {
  const o = ui.small ??= { side: 2000, most: 0, png: false }, said = h("p", { class: "soft", role: "status" }), sel = (v, xs, f) => h("select", { onchange: (e) => { f(e.target.value); small.out = []; again("shrink"); } }, xs.map(([k, t]) => h("option", { value: k, selected: +k === +v }, t)));
  const run = async () => { if (small.busy) return; const sleep = stayOn(); small.busy = true; small.out = []; again("shrink"); const names = new Set(); for (const f of small.files) { try { const r = await shrunk(f, o); let n = `${stem(f.name) || "Picture"}`, x = o.png ? ".png" : ".jpg", full = n + x; for (let i = 2; names.has(full.toLowerCase()); i++) full = `${n} ${i}${x}`; names.add(full.toLowerCase()); small.out.push({ f: new File([r.blob], full, { type: r.blob.type }), ...r, was: f.size }); } catch (e) { small.out.push({ bad: e.message, name: f.name, was: f.size }); } again("shrink"); } small.busy = false; sleep(); again("shrink"); };
  const ok = small.out.filter((x) => x.f), a = ok.reduce((n, x) => n + x.was, 0), b = ok.reduce((n, x) => n + x.blob.size, 0); if (small.out.length) said.textContent = small.busy ? `Working on ${Math.min(small.out.length + 1, small.files.length)} of ${small.files.length}` : `${plural(ok.length, "picture")}: ${size(a)} before, ${size(b)} now.`;
  return h("div", {}, btn(small.files.length ? "Choose others" : "Choose pictures", () => choose("image/*", (fs) => { small.files = fs; small.out = []; run(); }, true), small.files.length ? "" : "main big", "pic"),
    h("div", { class: "pair", style: "margin-top:0.4rem" }, field("Longest side", sel(o.side, [[0, "As it is"], [3000, "3,000 dots"], [2000, "2,000 dots"], [1200, "1,200 dots"], [800, "800 dots"]], (v) => { o.side = +v; })), field("At most", sel(o.most, [[0, "Any size"], [5e6, "5 MB each"], [2e6, "2 MB each"], [1e6, "1 MB each"], [5e5, "500 KB each"], [2e5, "200 KB each"]], (v) => { o.most = +v; }))), field("Kind", h("select", { onchange: (e) => { o.png = e.target.value === "png"; small.out = []; again("shrink"); } }, h("option", { value: "jpg", selected: !o.png }, "JPEG, for photos"), h("option", { value: "png", selected: o.png }, "PNG, for screenshots and drawings"))),
    small.files.length ? [h("div", { class: "acts grow" }, !small.out.length || small.busy ? h("button", { type: "button", class: "main", disabled: small.busy, onclick: run }, small.busy ? "Working" : "Make them smaller") : btn(ok.length > 1 ? `Save all ${ok.length}` : "Save it", () => ok.length ? handAll(ok.map((x) => x.f)) : toast("None of them could be opened"), "main", "share")), said, small.out.length ? h("ul", { class: "rows", id: "small", style: "margin-top:0.8rem" }, small.out.map((x) => h("li", {}, h("div", { class: "row" }, icon("pic"), h("div", {}, h("b", {}, x.f ? x.f.name : x.name), h("p", {}, x.f ? `${x.w} by ${x.h}, ${size(x.was)} before` : x.bad)), h("span", { class: "end" }, x.f ? size(x.blob.size) : ""))))) : null] : null,
    h("p", { class: "soft", style: "margin-top:0.8rem" }, "The new copies hold no place, date or camera details. Photos from an iPhone (HEIC) come out as JPEG, which every office can open. Your own photos aren't touched."));
}

// ---------------------------------------------------------------- a table out of a picture
const marked = (row, shaky) => Object.assign(row, { shaky: shaky.map(Boolean) }), middle = (xs) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)];      // a row knows which of its cells were hard to read
export function tableOf(lines) {                        // the words with their places -> rows of cells; .box(y, x) tells where a cell stands in the picture
  const ws = lines.flat().filter((w) => w.text && w.h > 2 && !/^[|_\-–—=~.·•[\]{}()\\/]+$/.test(w.text) || /^\d$/.test(w.text)); if (!ws.length) return [];
  const H = middle(ws.map((w) => w.h)), letter = middle(ws.filter((w) => w.text.length > 2).map((w) => w.w / w.text.length)) || H * 0.6, near = Math.max(0.95 * H, 1.5 * letter), rows = [];
  // a photo is rarely quite straight: the lean of the lines is taken out first
  const leans = lines.filter((l) => l.length > 2).map((l) => { const a = l[0], b = l.at(-1), dx = b.x + b.w / 2 - a.x - a.w / 2; return dx > 8 * H ? ((b.y + b.h) - (a.y + a.h)) / dx : null; }).filter((x) => x !== null), lean = leans.length ? middle(leans) : 0;
  for (const w of ws.map((q) => ({ ...q, m: q.y + q.h / 2 - lean * (q.x + q.w / 2) })).sort((a, b) => a.m - b.m)) { const r = rows.at(-1); if (r && w.m - r.m < 0.62 * H) { r.w.push(w); r.m = r.w.reduce((n, x) => n + x.m, 0) / r.w.length; } else rows.push({ m: w.m, w: [w] }); }
  const cells = rows.map((r) => r.w.sort((a, b) => a.x - b.x).reduce((o, w) => { const l = o.at(-1); if (l && w.x - l.to < near) { l.text += (w.x - l.to < 0.12 * H && /[$€£.,]$/.test(l.text) ? "" : " ") + w.text; l.to = Math.max(l.to, w.x + w.w); l.shaky ||= w.shaky; } else o.push({ from: w.x, to: w.x + w.w, text: w.text, shaky: w.shaky }); return o; }, []));
  for (const c of cells.flat()) { const t = c.text.replace(/^[|[\]](?=\p{Ll})/u, "I").replace(/^0(?=\p{Ll}{2})/u, "O").replace(/^[|[\]{}\u2018\u2019\u201C\u201D"'`]+\s*(?=[\p{L}\p{N}$(])/u, ""); if (t !== c.text && !/[|[\]{}\u2018\u2019\u201C\u201D"'`]/.test(t)) c.text = t; }      // a piece of the printed line in front of a word
  const many = cells.filter((r) => r.length > 1), left = Math.min(...cells.flat().map((c) => c.from)), right = Math.max(...cells.flat().map((c) => c.to)), cuts = [];
  if (many.length) {                                     // a gap that nearly every row leaves open is the space between two columns
    const step = H / 5, open = []; for (let x = left; x <= right; x += step) open.push(many.filter((r) => !r.some((c) => c.from <= x && c.to >= x)).length / many.length);
    let run = null; open.forEach((f, i) => { if (f >= 0.86) { if (!run) run = { a: i, best: f, at: [i] }; if (f > run.best + 1e-9) { run.best = f; run.at = [i]; } else if (f >= run.best - 1e-9) run.at.push(i); run.b = i; } if ((f < 0.86 || i === open.length - 1) && run) { if (run.b - run.a >= 2 && many.filter((r) => r.some((c) => c.to < left + run.at[0] * step) && r.some((c) => c.from > left + run.at.at(-1) * step)).length >= Math.max(1, many.length * 0.3)) cuts.push(left + (run.at[0] + run.at.at(-1)) / 2 * step); run = null; } });
  }
  const out = cells.map((r) => { const o = Array(cuts.length + 1).fill(""), d = o.map(() => false), e = o.map(() => null); d.ends = e; for (const c of r) { const m = r.length === 1 ? c.from + H : (c.from + c.to) / 2, k = cuts.filter((x) => x < m).length; o[k] = o[k] ? o[k] + " " + c.text : c.text; e[k] = e[k] ? [Math.min(e[k][0], c.from), Math.max(e[k][1], c.to)] : [c.from, c.to]; d[k] ||= !!c.shaky || /[^\p{L}\p{N}\s.,$€£¢%:;#&()'"/+*@!?-]/u.test(c.text); } return Object.assign(marked(o.map((t) => cents(t).replace(/^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)(\d{1,2})$/i, "$1 $2")), d), { ends: e }); });
  for (let k = 0; k <= cuts.length; k++) { const col = out.map((r) => r[k]).filter((t) => /^\p{L}/u.test(t)); if (col.length > 3 && col.filter((t) => /^\p{Lu}/u.test(t)).length >= 0.7 * col.length) for (const r of out) r[k] = r[k].replace(/^[cosuvwxzpk](?=[\p{Ll} ])/u, (x) => x.toUpperCase()); }      // c and C have one shape: the rest of the column tells which it is
  for (let k = 0; k <= cuts.length; k++) { const col = out.map((r) => r[k]).filter((t) => /\d/.test(t)); if (col.length > 3 && col.filter((t) => /^[-(]?[$€£]?[\d,]*\.\d+[)%-]?$/.test(t)).length >= 0.6 * col.length) for (const r of out) r[k] = r[k].replace(/^([-(]?\d+):(\d{1,2}[)%-]?)$/, "$1.$2").replace(/^([-(]?\d{1,3})(?:\.|, )(\d{3}\.\d\d[)%-]?)$/, "$1,$2"); }      // in a column of amounts 5:93 is no time
  const edges = [left - H / 2, ...cuts, right + H / 2], used = out[0].map((_, i) => i).filter((i) => out.some((r) => r[i])), res = out.map((r) => marked(used.map((i) => r[i]), used.map((i) => r.shaky[i])));
  res.box = (y, x) => { const a = edges[used[x]], b = edges[used[x] + 1], m = rows[y].m + lean * (a + b) / 2; return { x: a, y: m - H * 0.8, w: b - a, h: H * 1.6 }; }; res.ends = (y, x) => out[y].ends[used[x]]; res.high = H; return res;
}
const inked = (g, b) => { const x = Math.max(0, Math.round(b.x)), y = Math.max(0, Math.round(b.y)), w = Math.min(g.canvas.width - x, Math.round(b.w)), h = Math.min(g.canvas.height - y, Math.round(b.h)); if (w < 4 || h < 4) return false; const d = g.getImageData(x, y, w, h).data, v = []; for (let i = 1; i < d.length; i += 4) v.push(d[i]); const s = [...v].sort((p, q) => p - q), paper = s[s.length >> 1]; return v.filter((q) => Math.abs(q - paper) > 60).length > Math.max(8, v.length * 0.006); };      // is anything printed there at all?
export async function tableFrom(src, W, H, say = () => {}) {      // a picture -> rows of cells, each number looked at twice
  const p = readable(src, W, H, 3000), c = p.canvas, g = c.getContext("2d");
  try {
    const rs = tableOf(await lookAgain(c, await wordsIn(c, c.width, c.height, "6"), (i, n) => say(`Checking the numbers, ${i} of ${n}`))); if (rs.length < 2 || rs[0].length < 2) return rs;
    // what a column usually holds tells which cell to look at once more: an empty one where all the others have something, or one without a number in a column of numbers
    const so = spent(5000); for (let x = 0; x < rs[0].length; x++) {
      const col = rs.map((r) => r[x]), full = col.filter(Boolean).length, digits = col.filter((t) => /\d/.test(t)).length, cents = col.filter((t) => /\d[.,]\d\d\)?-?$/.test(t)).length, nums = col.filter((t) => numberIn(t) !== null).length;
      for (let y = 0; y < rs.length; y++) {
        const t = rs[y][x], e = rs.ends(y, x), one = rs.box(y, x), free = (k) => { const q = rs.ends(y, x + k); return !q || (k < 0 ? q[1] < one.x : q[0] > one.x + one.w); }, gap = 0.35 * rs.high, lost = t && e && (free(-1) && inked(g, { ...one, w: e[0] - gap - one.x }) || free(1) && inked(g, { ...one, x: e[1] + gap, w: one.x + one.w - e[1] - gap }));      // ink beside the words that were read: a part of the cell was missed
        const hole = !t && full >= rs.length * 0.7, odd = t && y && !/\d/.test(t) && digits >= (rs.length - 1) * 0.75, bare = /\d/.test(t) && !/[.,]\d\d\)?-?$/.test(t) && nums >= 4 && cents >= (nums - 1) * 0.85; if (!hole && !odd && !bare && !lost) continue;
        const b = one; if (hole && !inked(g, b)) continue; if (so() > 30000) { rs[y].shaky[x] = true; continue; }      // a big bad picture: the rest is marked instead
        const got = (await cellIn(c, b, rs.high)).replace(/^\W+$/, ""); if (hole) { rs[y][x] = got; rs[y].shaky[x] = true; } else if (lost) { const flat = (s) => s.toLowerCase().replace(/[^\p{L}\p{N}]/gu, ""); if (flat(got).length > flat(t).length && flat(got).includes(flat(t))) rs[y][x] = got; rs[y].shaky[x] = true; } else if (odd && /\d/.test(got) || bare && /\d[.,]\d\d\)?-?$/.test(got)) { rs[y][x] = got; rs[y].shaky[x] = true; } else rs[y].shaky[x] = true;
      }
    }
    return rs;
  } finally { p.free(); }
}
export const numberIn = (t) => { const s = String(t).trim(), m = s.match(/^\(?-?\s*[$€£]?\s*-?\s*(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*%?\)?-?$/); if (!m) return null; const v = parseFloat(m[1].replaceAll(",", "") + (m[2] || "")); return /^\(.*\)$|^-|^[$€£]\s*-|-$/.test(s) ? -v : v; };
const csvCell = (t) => '"' + (/^[=+@]|^-(?![\d.,$ ]+$)/.test(t) ? "'" + t : t).replaceAll('"', '""') + '"', tab = { rows: null, name: "", busy: false };
async function readTable([f]) {
  if (tab.busy) return; const sleep = stayOn(); tab.busy = true; tab.rows = null; tab.name = stem(f.name) || "Table"; again("table"); const say = (t, c = "soft") => { const n = document.getElementById("tablesaid"); if (n) { n.className = c; n.textContent = t; } };
  try {
    say("Reading it"); let words = [];
    if (isPdf(f)) { const [, doc, close] = await openPdf(f); try { for (let n = 1; n <= Math.min(doc.numPages, 10); n++) { say(`Reading page ${n} of ${doc.numPages}`); const c = await pagePicture(await doc.getPage(n), 2000); try { words.push(await tableFrom(c, c.width, c.height, (t) => say(doc.numPages > 1 ? `Page ${n}: ${t}` : t))); } finally { c.width = c.height = 0; } } } finally { close(); } }
    else { const [im, done] = await openImage(f); try { words.push(await tableFrom(im, im.naturalWidth, im.naturalHeight, say)); } finally { done(); } }
    const rows = words.flat(), n = Math.max(0, ...rows.map((r) => r.length)); tab.rows = rows.map((r) => marked([...r, ...Array(n - r.length).fill("")], [...r.shaky, ...Array(n - r.length).fill(false)])); if (!rows.length) toast("No words were found in it");
  } catch (e) { toast(e.message); } finally { tab.busy = false; sleep(); again("table"); }
}
export function tableTool() {
  const rs = tab.rows, doubts = (rs || []).reduce((n, r) => n + (r.shaky || []).filter(Boolean).length, 0), sums = h("p", { class: "soft", id: "sums" }), draw = () => { if (!rs?.length) return; const t = rs[0].map((_, i) => { const xs = rs.map((r) => numberIn(r[i])).filter((x) => x !== null); return xs.length > 1 && xs.length >= rs.length * 0.4 ? { i, n: xs.length, s: xs.reduce((a, b) => a + b, 0) } : null; }).filter(Boolean); sums.textContent = t.length ? `Added up: ${t.map((x) => `column ${x.i + 1} is ${x.s.toLocaleString("en-US", { minimumFractionDigits: Number.isInteger(x.s) ? 0 : 2, maximumFractionDigits: 2 })} (${plural(x.n, "number")})`).join(", ")}. A total printed in the table is counted too.` : ""; }; setTimeout(draw, 0);
  const cut = (f) => { tab.rows = f; again("table"); }, tsv = () => rs.map((r) => r.map((c) => c.replace(/\s+/g, " ")).join("\t")).join("\n"), csv = () => "\ufeff" + rs.map((r) => r.map(csvCell).join(",")).join("\r\n") + "\r\n";
  return h("div", {}, btn(rs ? "Choose another" : "Choose a picture or PDF", () => choose("image/*,application/pdf,.pdf", readTable), rs ? "" : "main big", "pic"), h("p", { id: "tablesaid", class: "soft", role: "status", style: "margin-top:0.6rem" }, tab.busy ? "Reading it" : ""),
    rs?.length ? [h("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": "The table" }, h("table", { class: "grid" }, h("tbody", {}, rs.map((r, y) => h("tr", {}, r.map((c, x) => h("td", {}, h("input", { type: "text", value: c, class: r.shaky?.[x] ? "shaky" : null, "aria-label": `Row ${y + 1}, column ${x + 1}`, title: r.shaky?.[x] ? "Hard to read, check it" : null, autocomplete: "off", size: Math.max(4, Math.min(28, c.length + 1)), oninput: (e) => { r[x] = e.target.value; if (r.shaky?.[x]) { r.shaky[x] = false; e.target.classList.remove("shaky"); e.target.removeAttribute("title"); } draw(); } }))), h("td", {}, h("button", { type: "button", class: "plain", "aria-label": `Take row ${y + 1} out`, onclick: () => cut(rs.filter((_, i) => i !== y)) }, icon("bin")))))))), doubts ? h("p", { id: "doubts" }, `${plural(doubts, "cell")} ${doubts === 1 ? "was" : "were"} hard to read and ${doubts === 1 ? "is" : "are"} marked. Check ${doubts === 1 ? "it" : "them"} against the picture.`) : null, sums,
      h("div", { class: "acts grow" }, btn("Save as spreadsheet", () => hand(tab.name + ".csv", "text/csv", csv()), "main", "chart"), btn("Copy for Sheets or Excel", () => copy(tsv(), "Copied. Paste it in the first cell."), "", "copy"))] : null,
    h("p", { class: "soft", style: "margin-top:0.8rem" }, "For printed rows and columns on a screen, a scan or a photo. Every number is looked at twice, and a yellow cell is one the reader wasn't sure of. Tap a cell to put it right."));
}
