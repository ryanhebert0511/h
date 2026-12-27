// What is on the desk: pages, their facts, dates, receipts, and the evidence log.
import * as store from "./store.js";
import * as T from "./text.js";
import { readFile, sha256, camera, stop } from "./reader.js";
import { cleanDoc, cleanCase, cleanDate } from "./sound.js";
import { el, ask, btn, toast, newId, plural } from "./core.js";
export const S = { docs: [], mine: [], cases: [], opt: { theme: "", size: "100", keep: true, name: "", budget: "", remind: "2" }, ready: false, demo: false, hurt: 0 };
const byNew = (a, b) => a.added < b.added ? 1 : a.added > b.added ? -1 : 0;
export async function load() {
  const kept = await store.open(); S.docs = (await store.all("docs")).map(cleanDoc).filter(Boolean).sort(byNew); S.mine = [await store.get("kv", "dates")].flat().map(cleanDate).filter(Boolean); const logs = await store.all("evidence"); S.cases = logs.filter(cleanCase); S.hurt = logs.length - S.cases.length; Object.assign(S.opt, await store.get("kv", "options") || {}); S.ready = true; return kept;
}
export const saveOptions = () => store.put("kv", "options", S.opt);
export const find = (id) => S.docs.find((d) => d.id === id);
let asked = false; // once something is kept, the browser is asked not to clear it away; Safari decides that by itself, without a question
export async function save(doc) { doc.changed = new Date().toISOString(); await store.put("docs", doc.id, doc); if (!asked) { asked = true; store.keepSafe(); } if (!find(doc.id)) S.docs.unshift(doc); S.docs.sort(byNew); return doc; }
export async function remove(doc) { for (const p of doc.pages) if (p.img) await store.drop(p.img); await store.del("docs", doc.id); S.docs = S.docs.filter((d) => d.id !== doc.id); }
export const linesOf = (doc) => doc.pages.flatMap((p) => p.lines.map((l) => l.t));
export const textOf = (doc) => doc.kind === "Chat" && doc.chat ? doc.chat.messages.map((m) => m.who === "note" ? m.text : `${m.who === "me" ? S.opt.name || "Me" : doc.chat.name || "Them"}: ${m.text}`).join("\n") : linesOf(doc).join("\n");
export const dayOf = (doc, lines = linesOf(doc)) => T.dayOf(lines, (doc.taken || doc.added).slice(0, 10)); // the day a page was written: "by January 5" in a letter of December is next year
export const spendOf = (doc) => doc.receipt;
const said = (p) => T.bubbles(p.lines.filter((l) => l.box), p.w, p.h);
// Works out what the words of a page mean. What the person already corrected or ticked off stays.
export function understand(doc, kind) {
  const lines = linesOf(doc); if (kind) doc.kind = kind; else if (!doc.kind) doc.kind = T.kindOf(lines);
  if (doc.kind === "Receipt" && !doc.receipt?.fixed) { doc.receipt = sums(doc, lines); } if (doc.kind !== "Receipt") delete doc.receipt;
  if (doc.kind === "Form" && !doc.form?.fixed) doc.form = { list: T.formAnswers(lines).map(({ q, a }) => ({ q, a })) };
  if (doc.kind === "Chat" && !doc.chat?.fixed) { const c = T.mergeChats(doc.pages.map(said)); doc.chat = { name: doc.chat?.name || "", messages: c.messages, joined: c.joined, gaps: c.gaps }; }
  const old = doc.due || []; doc.due = doc.kind === "Chat" ? [] : T.deadlines(lines, dayOf(doc, lines)).filter((d, i, all) => all.findIndex((x) => x.iso === d.iso && x.what === d.what) === i).map(({ iso, time, what }) => ({ iso, time, what, done: !!old.find((o) => o.iso === iso && o.what === what)?.done })); return doc;
}
// A receipt's lines with their second readings; where the sum shows which was right, the words themselves are put right too.
function sums(doc, lines) {
  const all = doc.pages.flatMap((p) => p.lines), { swapped, ...r } = T.receiptOf(lines, all.map((l) => l.words?.some((w) => w.alt) ? l.words.map((w) => w.alt || w.t).join(" ") : ""));
  for (const i of swapped) { for (const w of all[i].words) if (w.alt) { [w.t, w.alt] = [w.alt, w.t]; w.conf = 90; } all[i].t = T.tidy(all[i].words.map((w) => w.t).join(" ")); } return r;
}
export async function make(pages, more = {}) {
  const doc = { id: newId(), name: more.name || pages[0]?.name || "Page", added: new Date().toISOString(), kind: more.kind || "", tags: more.tags || [], note: "", hash: more.hash || [], taken: more.taken || "", demo: !!S.demo, ...(more.next ? { next: more.next } : {}), pages: [] };
  if (more.kind === "Chat" && pages.length > 1) pages = T.chatOrder(pages.map(said)).map((i) => pages[i]); // Photos hands screenshots over in the order they were tapped
  for (const [i, p] of pages.entries()) { let img = ""; if (p.image && S.opt.keep) { img = `${doc.id}-${i}`; await store.put("files", img, p.image); } doc.pages.push({ name: p.name, w: p.w, h: p.h, lines: p.lines, img }); }
  understand(doc, more.kind); if (doc.kind === "Receipt" && doc.receipt.store) doc.name = `${doc.receipt.store}${doc.receipt.date ? " " + doc.receipt.date : ""}`; else if (!more.name) doc.name = title(doc);
  return save(doc);
}
const CAMERA = /^(?:(?:img|images?|photos?|dscn?f?|screen|shots?|screenshots?|scan(?:ned|s)?|pictures?|pasted|camera|roll|documents?|docs?|files?|unnamed|text|page|p|copy|of|at|am|pm|jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec|january|february|march|april|august|september|october|november|december)?\d*|(?=[a-f]*\d)[\da-f]{4,})$/i; // each part of a name that a camera, a scanner or the clock gave
export function title(doc) { const plain = (doc.pages[0]?.name || "").replace(/ p\d+$/, "").replace(/\.[a-z0-9]{2,5}$/i, ""); if (plain.split(/[^\p{L}\p{N}]+/u).some((w) => w && !CAMERA.test(w))) return plain; const l = linesOf(doc).find((t) => /[A-Za-z]{3}/.test(t)); return l ? l.slice(0, 60) : plain || "Page"; }

// Keeps the screen on while something long runs: an iPhone that locks stops the page.
function awake() { let l = null, over = false; const on = async () => { if (over || document.visibilityState !== "visible") return; try { const x = await navigator.wakeLock?.request("screen"); if (over) x?.release(); else l = x; } catch { /* it isn't allowed now */ } }; on(); document.addEventListener("visibilitychange", on); return () => { over = true; document.removeEventListener("visibilitychange", on); l?.release?.().catch?.(() => {}); }; }
// Reads files one by one with a window that shows how far it is. as: "each" page its own, "one" document, or "chat".
export async function readMany(files, { as = "each", how = {}, kind = "" } = {}) {
  files = [...files]; if (!files.length) return []; let off = false, close; const bar = el("progress", { max: 1, value: 0 }), what = el("p", { class: "soft" }, "Starting"), docs = [], bad = [], all = [];
  const window_ = ask(files.length > 1 ? `Reading ${files.length} files` : "Reading", (c) => { close = c; return [what, bar, el("p", { class: "soft small" }, "Your pictures are read here, on this device."), btn("Stop", () => { off = true; what.textContent = "Stopping"; stop(); })]; }, true).then(() => { off = true; }); window_.catch(() => {});
  const meta = [], rest = awake(); let left = 0;
  for (const [i, f] of files.entries()) {
    if (off) break; let said = f.name || "picture"; const tell = (t, p) => { if (t) said = t; what.textContent = files.length > 1 ? `${i + 1} of ${files.length}: ${said}` : said; bar.value = (i + Math.min(1, p || 0)) / files.length; };
    try {
      const data = await f.arrayBuffer(), mark = await sha256(data), part = (n) => n > 1 ? `${mark}:${n}` : mark; let from = 1, old; while (from && as === "each" && !how.again && (old = S.docs.find((d) => d.hash.includes(part(from))))) { docs.push(old); from = old.next || 0; } if (!from) { toast(`${docs.at(-1).name} is on your desk already`); continue; } // a long PDF that was stopped goes on with its missing part
      const taken = camera(data), name = f.name?.replace(/\.pdf$/i, "") || "PDF"; // a long PDF comes in parts, one after the other
      do {
        const pages = await readFile(f, { ...how, from, rows: as !== "chat" }, tell, () => off); if (off) break;
        if (as === "each") { const end = from + pages.length - 1; docs.push(await make(pages, { hash: [part(from)], taken, kind, next: pages.next || 0, ...(pages.of > pages.length ? { name: `${name}, pages ${from} to ${end}` } : {}) })); } else { all.push(...pages); if (from === 1) meta.push({ mark, taken }); }
        from = pages.next || 0; if (from) left = pages.of;
      } while (from); if (off) break;
    } catch (e) { if (off) break; console.warn(e); bad.push(`${f.name || "picture"}: ${e.message || e}`); }
  }
  if (all.length && !off) docs.push(await make(all, { hash: meta.map((m) => m.mark), taken: meta[0].taken, kind: as === "chat" ? "Chat" : kind })); close?.(); await window_; rest(); if (left && !off) toast(`A PDF of ${left} pages came in parts of 40`);
  if (bad.length) await ask(bad.length === files.length ? "Nothing could be read" : `${plural(bad.length, "file")} couldn't be read`, (c) => [el("ul", {}, bad.map((b) => el("li", {}, b))), btn("OK", () => c(), "main")]);
  return docs;
}
export async function reread(doc, how) { // the kept pictures again, with other settings
  const blobs = []; for (const p of doc.pages) { if (!p.img) throw new Error("The picture wasn't kept, so it can't be read again."); blobs.push(new File([await store.get("files", p.img)], p.name || "page.jpg", { type: "image/jpeg" })); }
  let close, off = false; const bar = el("progress", { max: 1, value: 0 }), rest = awake(), fresh = [], wait = ask("Reading it again", (c) => { close = c; return [bar, btn("Stop", () => { off = true; stop(); })]; }, true);
  try { for (const [i, f] of blobs.entries()) { const [p] = await readFile(f, { ...how, rows: doc.kind !== "Chat" }, (t, x) => { bar.value = (i + (x || 0)) / blobs.length; }); if (off) return doc; fresh.push(p.lines); } fresh.forEach((l, i) => { doc.pages[i].lines = l; }); delete doc.receipt; delete doc.form; if (doc.chat) doc.chat.fixed = false; understand(doc); await save(doc); } catch (e) { if (!off) throw e; } finally { close(); await wait; rest(); } return doc;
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
// One entry after the other, even when Paper Desk is open twice: each carries the fingerprint of the one before.
let queue = Promise.resolve(); const alone = (f) => navigator.locks ? navigator.locks.request("paper-desk-log", f) : (queue = queue.catch(() => {}).then(f));
export const logFile = (c, file, note, text) => alone(() => logOne(c, file, note, text));
async function logOne(c, file, note, text) { // keeps the file exactly as it came, then writes its line
  const kept = await store.get("evidence", c.name); if (kept && kept.log.length > c.log.length) c.log = kept.log;
  const data = await file.arrayBuffer(), mark = await sha256(data), old = c.log.find((e) => e.sha256 === mark); if (old) return { entry: old, old: true };
  const number = c.log.length + 1, name = file.name || "picture.jpg", e = { number, logged: stampNow(), file: name, kept: `${T.pad(number, 4)}-${name.replace(/[^\p{L}\p{N}_.-]+/gu, "_")}`, size: data.byteLength, sha256: mark, taken: camera(data) || null, note: note || "", text: (text || []).map(T.tidy).filter(Boolean), before: c.log.at(-1)?.entry || "" };
  e.entry = await entryHash(e); const key = evKey(c, e); await store.put("files", key, new Blob([data], { type: file.type }));
  if (await sha256(await (await store.get("files", key)).arrayBuffer()) !== mark) { await store.drop(key); throw new Error("The copy didn't come out the same, so nothing was logged."); }
  c.log.push(e); try { await store.put("evidence", c.name, c); } catch (x) { c.log.pop(); await store.drop(key); throw x; } return { entry: e, old: false };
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
export async function dropCase(c) { for (const e of c.log) await store.drop(evKey(c, e)); await store.del("evidence", c.name); S.cases = S.cases.filter((x) => x !== c); }

// ---------------------------------------------------------------- all of it, out and back in
export async function backup() {
  const { zipBlob } = await import("./files.js"), keys = (await store.keys("files")).filter((k) => !store.isSmall(k));
  return zipBlob([["paper-desk.json", () => JSON.stringify({ app: "Paper Desk", form: 1, made: new Date().toISOString(), docs: S.docs, dates: S.mine, options: S.opt, cases: S.cases })], ...keys.map((k) => ["files/" + k, async () => new Uint8Array(await (await store.get("files", k)).arrayBuffer())])]);
}
// Brings a backup back beside what is here. What was changed here later stays; an evidence log is never replaced by another one. Says what it did.
export async function restore(data) {
  const { openZip } = await import("./files.js"), list = await openZip(new Uint8Array(data)), main = list.find(([n]) => /(^|\/)paper-desk\.json$/.test(n)); if (!main) throw new Error("This zip isn't a Paper Desk backup."); let j; try { j = JSON.parse(new TextDecoder().decode(main[1])); } catch { throw new Error("This backup is damaged."); } if (j?.app !== "Paper Desk" || !Array.isArray(j.docs)) throw new Error("This zip isn't a Paper Desk backup.");
  const top = main[0].slice(0, -"paper-desk.json".length) + "files/", files = new Map(list.filter(([n]) => n.startsWith(top)).map(([n, b]) => [n.slice(top.length), b])), type = (n) => /\.png$/i.test(n) ? "image/png" : /\.pdf$/i.test(n) ? "application/pdf" : "image/jpeg", done = { docs: 0, stayed: 0, cases: 0, renamed: [], bad: 0 };
  const bring = async (from, to = from, over = false) => { if (files.has(from) && (over || !await store.get("files", to))) await store.put("files", to, new Blob([files.get(from)], { type: type(from) })); };
  for (const raw of j.docs) {
    const d = cleanDoc(raw); if (!d) { done.bad++; continue; } const mine = find(d.id); if (mine && (mine.changed || mine.added) > (d.changed || d.added)) { for (const p of mine.pages) if (p.img) await bring(p.img); done.stayed++; continue; }
    for (const p of d.pages) if (p.img) { await bring(p.img); if (!files.has(p.img) && !await store.get("files", p.img)) p.img = ""; } await store.put("docs", d.id, d); S.docs = S.docs.filter((x) => x.id !== d.id); S.docs.push(d); done.docs++;
  } S.docs.sort(byNew);
  for (const raw of [j.dates].flat()) { const d = cleanDate(raw); if (d && !S.mine.some((x) => x.id === d.id)) S.mine.push(d); } await store.put("kv", "dates", S.mine);
  for (const c of [j.cases].flat()) {
    if (!c) continue; if (!cleanCase(c)) { done.bad++; continue; } const mine = S.cases.find((x) => x.name.toLowerCase() === c.name.toLowerCase()), n = mine ? Math.min(mine.log.length, c.log.length) : 0, same = !mine || mine.log.slice(0, n).every((e, i) => e.entry === c.log[i].entry); let into = mine;
    if (!mine || !same) { let name = c.name; for (let k = 1; S.cases.some((x) => x.name.toLowerCase() === name.toLowerCase()); k++) name = `${c.name} from backup${k > 1 ? " " + k : ""}`; if (name !== c.name) done.renamed.push(name); into = { ...c, name }; S.cases.push(into); done.cases++; } else if (c.log.length > mine.log.length) { mine.log = c.log; done.cases++; }
    for (const e of into.log) await bring(evKey(c, e), evKey(into, e)); await store.put("evidence", into.name, into);
  }
  for (const k of ["name", "budget", "theme"]) if (!S.opt[k] && typeof j.options?.[k] === "string") S.opt[k] = j.options[k]; await saveOptions(); return done;
}
