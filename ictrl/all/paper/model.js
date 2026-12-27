// What is on the desk: pages, their facts, dates, receipts, and the evidence log.
import * as store from "./store.js";
import * as T from "./text.js";
import { readFile, sha256, camera, stop } from "./reader.js";
import { el, ask, btn, toast, newId, plural } from "./core.js";
export const S = { docs: [], mine: [], cases: [], opt: { theme: "", size: "100", keep: true, name: "", budget: "", remind: "2" }, ready: false, demo: false };
const byNew = (a, b) => a.added < b.added ? 1 : -1;
export async function load() {
  const kept = await store.open(); S.docs = (await store.all("docs")).sort(byNew); S.mine = await store.get("kv", "dates") || []; S.cases = await store.all("evidence"); Object.assign(S.opt, await store.get("kv", "options") || {}); S.ready = true; return kept;
}
export const saveOptions = () => store.put("kv", "options", S.opt);
export const find = (id) => S.docs.find((d) => d.id === id);
export async function save(doc) { await store.put("docs", doc.id, doc); if (!find(doc.id)) S.docs.unshift(doc); S.docs.sort(byNew); return doc; }
export async function remove(doc) { for (const p of doc.pages) if (p.img) await store.del("files", p.img); await store.del("docs", doc.id); S.docs = S.docs.filter((d) => d.id !== doc.id); }
export const linesOf = (doc) => doc.pages.flatMap((p) => p.lines.map((l) => l.t));
export const textOf = (doc) => doc.kind === "Chat" && doc.chat ? doc.chat.messages.map((m) => m.who === "note" ? m.text : `${m.who === "me" ? S.opt.name || "Me" : doc.chat.name || "Them"}: ${m.text}`).join("\n") : linesOf(doc).join("\n");
export const yearOf = (doc) => +(linesOf(doc).flatMap((l) => T.dates(l))[0]?.iso.slice(0, 4) || doc.added.slice(0, 4));
export const spendOf = (doc) => doc.receipt;
// Works out what the words of a page mean. What the person already corrected or ticked off stays.
export function understand(doc, kind) {
  const lines = linesOf(doc); if (kind) doc.kind = kind; else if (!doc.kind) doc.kind = T.kindOf(lines);
  if (doc.kind === "Receipt" && !doc.receipt?.fixed) { doc.receipt = sums(doc, lines); } if (doc.kind !== "Receipt") delete doc.receipt;
  if (doc.kind === "Form" && !doc.form?.fixed) doc.form = { list: T.formAnswers(lines).map(({ q, a }) => ({ q, a })) };
  if (doc.kind === "Chat" && !doc.chat?.fixed) { const c = T.mergeChats(doc.pages.map((p) => T.bubbles(p.lines.filter((l) => l.box), p.w, p.h))); doc.chat = { name: doc.chat?.name || "", messages: c.messages, joined: c.joined, gaps: c.gaps }; }
  const old = doc.due || []; doc.due = doc.kind === "Chat" ? [] : T.deadlines(lines, yearOf(doc)).filter((d, i, all) => all.findIndex((x) => x.iso === d.iso && x.what === d.what) === i).map(({ iso, time, what }) => ({ iso, time, what, done: !!old.find((o) => o.iso === iso && o.what === what)?.done })); return doc;
}
// A receipt's lines with their second readings; where the sum shows which was right, the words themselves are put right too.
function sums(doc, lines) {
  const all = doc.pages.flatMap((p) => p.lines), { swapped, ...r } = T.receiptOf(lines, all.map((l) => l.words?.some((w) => w.alt) ? l.words.map((w) => w.alt || w.t).join(" ") : ""));
  for (const i of swapped) { for (const w of all[i].words) if (w.alt) { [w.t, w.alt] = [w.alt, w.t]; w.conf = 90; } all[i].t = T.tidy(all[i].words.map((w) => w.t).join(" ")); } return r;
}
export async function make(pages, more = {}) {
  const doc = { id: newId(), name: more.name || pages[0]?.name || "Page", added: new Date().toISOString(), kind: more.kind || "", tags: more.tags || [], note: "", hash: more.hash || [], taken: more.taken || "", demo: !!S.demo, pages: [] };
  for (const [i, p] of pages.entries()) { let img = ""; if (p.image && S.opt.keep) { img = `${doc.id}-${i}`; await store.put("files", img, p.image); } doc.pages.push({ name: p.name, w: p.w, h: p.h, lines: p.lines, img }); }
  understand(doc, more.kind); if (doc.kind === "Receipt" && doc.receipt.store) doc.name = `${doc.receipt.store}${doc.receipt.date ? " " + doc.receipt.date : ""}`; else if (!more.name) doc.name = title(doc);
  return save(doc);
}
export function title(doc) { const file = doc.pages[0]?.name || "", plain = file.replace(/\.[a-z0-9]{2,5}( p\d+)?$/i, ""); if (plain && !/^(img|image|photo|dsc|screenshot|scan|picture|pasted|camera|document|[\da-f-]{8,}|\d+)[\s_\d-]*/i.test(plain)) return plain; const l = linesOf(doc).find((t) => /[A-Za-z]{3}/.test(t)); return l ? l.slice(0, 60) : plain || "Page"; }

// Reads files one by one with a window that shows how far it is. as: "each" page its own, "one" document, or "chat".
export async function readMany(files, { as = "each", how = {}, kind = "" } = {}) {
  files = [...files]; if (!files.length) return []; let off = false, close; const bar = el("progress", { max: 1, value: 0 }), what = el("p", { class: "soft" }, "Starting"), docs = [], bad = [], all = [];
  const window_ = ask(files.length > 1 ? `Reading ${files.length} files` : "Reading", (c) => { close = c; return [what, bar, el("p", { class: "soft small" }, "Your pictures are read here, on this device."), btn("Stop", () => { off = true; what.textContent = "Stopping"; stop(); })]; }, true).then(() => { off = true; }); window_.catch(() => {});
  const meta = [];
  for (const [i, f] of files.entries()) {
    if (off) break; let said = f.name || "picture"; const tell = (t, p) => { if (t) said = t; what.textContent = files.length > 1 ? `${i + 1} of ${files.length}: ${said}` : said; bar.value = (i + Math.min(1, p || 0)) / files.length; };
    try {
      const data = await f.arrayBuffer(), mark = await sha256(data), old = as === "each" && !how.again && S.docs.find((d) => d.hash.includes(mark)); if (old) { docs.push(old); toast(`${old.name} is on your desk already`); continue; }
      const pages = await readFile(f, { ...how, rows: as !== "chat" }, tell, () => off); if (off) break; const taken = camera(data);
      if (as === "each") docs.push(await make(pages, { hash: [mark], taken, kind })); else { all.push(...pages); meta.push({ mark, taken }); }
    } catch (e) { if (off) break; console.warn(e); bad.push(`${f.name || "picture"}: ${e.message || e}`); }
  }
  if (all.length && !off) docs.push(await make(all, { hash: meta.map((m) => m.mark), taken: meta[0].taken, kind: as === "chat" ? "Chat" : kind })); close?.(); await window_;
  if (bad.length) await ask(bad.length === files.length ? "Nothing could be read" : `${plural(bad.length, "file")} couldn't be read`, (c) => [el("ul", {}, bad.map((b) => el("li", {}, b))), btn("OK", () => c(), "main")]);
  return docs;
}
export async function reread(doc, how) { // the kept pictures again, with other settings
  const blobs = []; for (const p of doc.pages) { if (!p.img) throw new Error("The picture wasn't kept, so it can't be read again."); blobs.push(new File([await store.get("files", p.img)], p.name || "page.jpg", { type: "image/jpeg" })); }
  let close, off = false; const bar = el("progress", { max: 1, value: 0 }), wait = ask("Reading it again", (c) => { close = c; return [bar, btn("Stop", () => { off = true; stop(); })]; }, true);
  try { for (const [i, f] of blobs.entries()) { const [p] = await readFile(f, { ...how, rows: doc.kind !== "Chat" }, (t, x) => { bar.value = (i + (x || 0)) / blobs.length; }); if (off) return doc; doc.pages[i].lines = p.lines; } delete doc.receipt; delete doc.form; if (doc.chat) doc.chat.fixed = false; understand(doc); await save(doc); } catch (e) { if (!off) throw e; } finally { close(); await wait; } return doc;
}

// ---------------------------------------------------------------- dates
export function agenda() { // everything wanted by a day: from pages and added by hand
  return [...S.docs.flatMap((doc) => (doc.due || []).map((d, i) => ({ ...d, doc, i, title: d.what }))), ...S.mine.map((d) => ({ ...d, title: d.what, mine: true }))].sort((a, b) => a.iso + a.time < b.iso + b.time ? -1 : 1);
}
export async function setDone(d, on) { if (d.mine) { S.mine.find((x) => x.id === d.id).done = on; await store.put("kv", "dates", S.mine); } else { d.doc.due[d.i].done = on; await save(d.doc); } }
export async function addDate(what, iso, time = "") { S.mine.push({ id: newId(), what, iso, time, done: false }); await store.put("kv", "dates", S.mine); }
export async function dropDate(d) { if (d.mine) { S.mine = S.mine.filter((x) => x.id !== d.id); await store.put("kv", "dates", S.mine); } else { d.doc.due.splice(d.i, 1); await save(d.doc); } }

// ---------------------------------------------------------------- evidence, in the same form as `ictrl-ocr evidence`
export const caseName = (s) => (s || "general").replace(/[^\p{L}\p{N}_ .-]/gu, " ").replace(/\s+/g, " ").replace(/^[ .-]+|[ .-]+$/g, "");
export const evKey = (c, e) => `ev/${c.name}/${e.kept}`;
const hashText = (t) => sha256(new TextEncoder().encode(t));
export const entryHash = (e) => { const { entry, ...rest } = e; return hashText(T.sortedJson(rest)); };
const stampNow = () => { const d = new Date(), z = -d.getTimezoneOffset(), p = T.pad; return `${T.isoDay(d)}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}${z < 0 ? "-" : "+"}${p(Math.floor(Math.abs(z) / 60))}:${p(Math.abs(z) % 60)}`; };
export async function newCase(name) { name = caseName(name); if (!name) throw new Error("Give the case a name with letters or numbers."); let c = S.cases.find((x) => x.name.toLowerCase() === name.toLowerCase()); if (!c) { c = { name, made: new Date().toISOString(), log: [] }; await store.put("evidence", name, c); S.cases.push(c); } return c; }
export async function logFile(c, file, note, text) { // keeps the file exactly as it came, then writes its line
  const data = await file.arrayBuffer(), mark = await sha256(data), old = c.log.find((e) => e.sha256 === mark); if (old) return { entry: old, old: true };
  const number = c.log.length + 1, name = file.name || "picture.jpg", e = { number, logged: stampNow(), file: name, kept: `${T.pad(number, 4)}-${name.replace(/[^\p{L}\p{N}_.-]+/gu, "_")}`, size: data.byteLength, sha256: mark, taken: camera(data) || null, note: note || "", text: (text || []).map(T.tidy).filter(Boolean), before: c.log.at(-1)?.entry || "" };
  e.entry = await entryHash(e); const key = evKey(c, e); await store.put("files", key, new Blob([data], { type: file.type }));
  if (await sha256(await (await store.get("files", key)).arrayBuffer()) !== mark) { await store.del("files", key); throw new Error("The copy didn't come out the same, so nothing was logged."); }
  c.log.push(e); try { await store.put("evidence", c.name, c); } catch (x) { c.log.pop(); await store.del("files", key); throw x; } return { entry: e, old: false };
}
export const sealOf = (c) => c.log.length ? `${c.log.length}-${c.log.at(-1).entry}` : "";
export async function verify(c, seal = "") { // what is wrong with a log; nothing when all is as it was
  const wrong = []; let before = "";
  for (const [i, e] of c.log.entries()) {
    if (e.number !== i + 1) wrong.push(`#${e.number} stands at place ${i + 1}: an entry was removed or moved`); if (e.before !== before) wrong.push(`#${e.number} doesn't follow the entry before it: one was removed, added or changed`); if (await entryHash(e) !== e.entry) wrong.push(`#${e.number}: what the log says about it was changed`); before = e.entry;
    const b = await store.get("files", evKey(c, e)); if (!b) wrong.push(`#${e.number}: the kept copy is gone (${e.kept})`); else if (await sha256(await b.arrayBuffer()) !== e.sha256) wrong.push(`#${e.number}: the kept copy was changed (${e.kept})`);
  }
  if (seal) { const m = seal.trim().toLowerCase().match(/^(\d{1,6})-([0-9a-f]{64})$/); if (!m) wrong.push("That isn't a seal. A seal looks like 5-3f0c and so on, 64 letters and numbers after the dash."); else if (c.log[+m[1] - 1]?.entry !== m[2]) wrong.push("The log isn't the one that seal was made from"); } return wrong;
}
export async function dropCase(c) { for (const e of c.log) await store.del("files", evKey(c, e)); await store.del("evidence", c.name); S.cases = S.cases.filter((x) => x !== c); }

// ---------------------------------------------------------------- all of it, out and back in
export async function backup() {
  const { zip } = await import("./files.js"), files = [["paper-desk.json", JSON.stringify({ app: "Paper Desk", form: 1, made: new Date().toISOString(), docs: S.docs, dates: S.mine, options: S.opt, cases: S.cases })]]; for (const k of await store.keys("files")) { const b = await store.get("files", k); files.push(["files/" + k, new Uint8Array(await b.arrayBuffer())]); } return zip(files);
}
export async function restore(data) {
  const { unzip } = await import("./files.js"), list = unzip(new Uint8Array(data)), main = list.find(([n]) => n === "paper-desk.json"); if (!main) throw new Error("This zip isn't a Paper Desk backup."); let j; try { j = JSON.parse(new TextDecoder().decode(main[1])); } catch { throw new Error("This backup is damaged."); } if (j.app !== "Paper Desk" || !Array.isArray(j.docs)) throw new Error("This zip isn't a Paper Desk backup.");
  for (const [n, b] of list) if (n.startsWith("files/")) await store.put("files", n.slice(6), new Blob([b], { type: /\.png$/i.test(n) ? "image/png" : /\.pdf$/i.test(n) ? "application/pdf" : "image/jpeg" })); let docs = 0;
  for (const d of j.docs) if (typeof d?.id === "string" && Array.isArray(d.pages) && Array.isArray(d.hash)) { const at = S.docs.findIndex((x) => x.id === d.id); if (at >= 0) S.docs.splice(at, 1); await save(d); docs++; } for (const d of j.dates || []) if (d?.iso && !S.mine.some((x) => x.id === d.id)) S.mine.push(d); await store.put("kv", "dates", S.mine);
  for (const c of j.cases || []) if (c?.name && Array.isArray(c.log)) { const mine = S.cases.find((x) => x.name === c.name); if (mine && mine.log.length >= c.log.length) continue; if (mine) mine.log = c.log; else S.cases.push(c); await store.put("evidence", c.name, mine || c); } return docs;
}
