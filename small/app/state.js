// Everything the page knows: the files it kept, what they add up to, and what you changed by hand.
import * as db from "./db.js?v=9e84d16a818a";
import { python, getReady, readVideo, readPicture, isVideo, isChatFile, isPaper, isSound, hear, readPaper, stopped, freshStart, stop, turn, letGo, noRoom, broken, openedPic } from "./engine.js?v=9e84d16a818a";
import { local, low, today, dayDiff, plural, toast, dated, stayOn } from "./core.js?v=9e84d16a818a";
import { facts } from "./papers.js?v=9e84d16a818a";
import { sha256 } from "./sha.js?v=9e84d16a818a";

const J = JSON.stringify;
export const S = { files: [], last: null, mine: null, demo: false, busy: false, adding: false, problems: [], ready: "", lib: {}, era: 0, later: [], cut: 0, shut: "" };      // lib: a new object each time the whole library is another one
const fresh = () => ({ meta: {}, done: {}, fixes: [], aliases: {}, carried: [], plans: [], events: [], prefs: {}, known: null, news: {}, drafts: {} });      // drafts: timeline notes you started and didn't save yet
S.mine = fresh();
const flat = (x) => !!x && typeof x === "object" && !Array.isArray(x);
const tidy = (m) => { const f = fresh(), o = { ...f, ...(flat(m) ? m : {}) }; for (const k in f) if (f[k] !== null && (!o[k] || typeof o[k] !== "object" || Array.isArray(o[k]) !== Array.isArray(f[k]))) o[k] = f[k]; return o; };
const KINDS = ["chat", "video", "voice", "paper"], sane = (x) => (Array.isArray(x) ? x : []).filter((f) => flat(f) && /^[\w-]{3,60}$/.test(f.id) && KINDS.includes(f.kind)).map((f) => ({ ...f, name: String(f.name || "file"), added: String(f.added || local()) }));
const order = (fs) => fs.sort((x, y) => y.added.localeCompare(x.added) || y.id.localeCompare(x.id)), strip = (fs) => J(fs.map(({ text, ...f }) => f));
export const LOOK = { get() { try { return JSON.parse(localStorage.getItem("ocrplus.look")) || {}; } catch { return {}; } }, set(v) { try { localStorage.setItem("ocrplus.look", J({ ...LOOK.get(), ...v })); } catch { /* private window */ } } };
const hearers = new Set();
export const on = (f) => hearers.add(f);
export const changed = (what = "") => hearers.forEach((f) => f(what));

// ---------------------------------------------------------------- writing it down
let aside = null;                                       // your own library, while made-up people are shown
const own = () => aside || S;                           // only this one is ever written down
let was = { files: "[]", mine: J(fresh()) };            // the two lists as they were last read or written, to tell what each tab changed
const loose = new Map();                                // words of files that could not be written because the storage closed
const eq = (a, b) => J(a) === J(b);
export function blend(old, a, b) {                      // two tabs changed the same thing since `old`: both changes stay
  if (eq(a, old)) return b; if (eq(b, old) || eq(a, b)) return a;
  if (flat(a) && flat(b)) { const o = flat(old) ? old : {}, out = {}; for (const k of new Set([...Object.keys(b), ...Object.keys(a)])) { const v = blend(o[k], a[k], b[k]); if (v !== undefined) out[k] = v; } return out; }
  if (Array.isArray(a) && Array.isArray(b)) { const id = (x) => x?.id ?? J(x), o = new Map((Array.isArray(old) ? old : []).map((x) => [id(x), x])), A = new Map(a.map((x) => [id(x), x])), B = new Set(b.map(id)); return [...b.filter((x) => A.has(id(x)) || !o.has(id(x))).map((x) => A.has(id(x)) ? blend(o.get(id(x)), A.get(id(x)), x) : x), ...a.filter((x) => !B.has(id(x)) && !o.has(id(x)))]; }
  return a;
}
// write({ name: () => JSON text }, [names to take out]): all of it or nothing. If another tab wrote meanwhile, its changes are taken in first.
async function write(make, gone = []) {
  const era = S.era;
  for (let go = 0; ; go++) {
    const out = {}; for (const [n, f] of Object.entries(make)) out[n] = f();
    try { await db.put(out, gone, () => era === S.era); if (out.files) was.files = out.files; if (out.mine) was.mine = out.mine; return true; }
    catch (e) {
      if (e.name === "Stale") return false;                // everything was erased meanwhile
      if (e.name === "Moved" && go < 8) { await catchUp(); continue; }
      if (e.name === "Moved" || db.full(e)) throw e;
      const l = own(), safe = await db.setAside({ ...Object.fromEntries(Object.entries(out).filter(([n]) => /^(file|pic):/.test(n))), files: J([JSON.parse(out.files || strip(l.files)), JSON.parse(was.files)]), mine: J([l.mine, JSON.parse(was.mine)]) });
      for (const [n, t] of Object.entries(out)) if (n.startsWith("file:")) loose.set(n.slice(5), t);
      S.shut = safe ? "This phone closed the page's storage. Reload the page and carry on: what you did since is set aside and comes back." : "This phone closed the page's storage, so the last change isn't kept. Reload the page."; changed("shut"); return safe;
    }
  }
}
const save = async (make, gone) => { if (aside) return true; try { return await write(make, gone); } catch (e) { toast(db.full(e) ? "This phone is out of room, so that wasn't kept" : "That wasn't kept: " + e.message); return false; } };
const MINE = { mine: () => J(own().mine) }, FILES = { files: () => strip(own().files) }, WRONG = { problems: () => J(own().problems) };
export const saveMine = () => save(MINE);
let jotting = 0;                                        // what you are typing is kept as you go: an iPhone may close the page at any moment
export const jotted = () => { if (jotting) { clearTimeout(jotting); jotting = 0; saveMine(); } }, jot = () => { clearTimeout(jotting); jotting = setTimeout(jotted, 300); };
export const saveFiles = () => save(FILES);
let catching;
export function catchUp() {                             // takes in what another tab, or the same page opened twice, wrote
  return catching ??= (async () => {
    try {
      const what = await db.refresh(); if (!what) return;
      if (what === "lock") { location.reload(); return await new Promise(() => {}); }       // the passcode was set or taken off there
      const files = order(sane(await db.get("files", []))), mine = tidy(await db.get("mine", {})), l = own(), before = sumOf(l.files);
      l.files = order(blend(JSON.parse(was.files), l.files, files)); l.mine = tidy(blend(JSON.parse(was.mine), l.mine, mine)); was = { files: strip(files), mine: J(mine) };
      if (before !== sumOf(l.files)) { const last = await db.get("last", null).catch(() => null); if (shaped(last) && last.of === sumOf(l.files)) l.last = last; else if (!aside) redo(); }
      if (!aside) changed("last");
    } finally { catching = undefined; }
  })();
}

// ---------------------------------------------------------------- opening what was kept
const counts = (f) => f.kind === "chat" || f.kind === "video", sumOf = (fs) => fs.filter(counts).map((f) => f.id).sort().join();
const shaped = (l) => flat(l) && Array.isArray(l.result?.chats) && Array.isArray(l.result.waiting) && Array.isArray(l.people);
export const behind = () => S.files.some(counts) ? S.last?.of !== sumOf(S.files) : !!S.last?.of;      // are there files the lists don't count yet?
const sums = (d) => { const s = d.screens || [], chats = s.filter((x) => x.type === "chat"); return { chats: chats.length, messages: chats.reduce((n, x) => n + (x.messages?.length || 0), 0), rows: s.filter((x) => x.type !== "chat").reduce((n, x) => n + (x.rows?.length || 0), 0), lines: (d.videos || []).reduce((n, v) => n + (v.lines?.length || 0), 0), apps: [...new Set(s.map((x) => x.app || x.rows?.[0]?.app).filter(Boolean))] }; };
function recOf(id, d) {                                 // a file whose line in the list was lost: made again from its own words
  if (!flat(d)) return null; const o = d.of || {}, kind = o.kind || (Array.isArray(d.parts) ? "voice" : Array.isArray(d.screens) ? (!d.screens.length && d.videos?.length ? "video" : "chat") : Array.isArray(d.lines) ? "paper" : ""); if (!KINDS.includes(kind)) return null;
  const t = parseInt(id.slice(0, 8), 36), added = local(t > 1.5e12 && t < 4e12 ? t : Date.now());
  return { id, size: 0, taken: d.screens?.[0]?.shot || added, added, name: d.screens?.[0]?.file || d.videos?.[0]?.file || (kind === "voice" ? "Voice message" : d.lines?.find((x) => String(x).trim())?.slice(0, 40) || "Page"), ...o, kind, ...(kind === "voice" ? { lines: d.parts.length } : kind === "paper" ? { lines: d.lines.length, facts: facts(d) } : sums(d)) };
}
const retold = (d, from, to) => { for (const s of [...(d.screens || []), ...(d.videos || [])]) { if (s.file === from) s.file = to; for (const m of [...(s.messages || []), ...(s.rows || [])]) if (m.file === from) m.file = to; } if (d.of) d.of.name = to; return d; };
const label = (n, fs = S.files) => { const have = new Set(fs.map((f) => f.name)); if (!have.has(n)) return n; const [, a, b = ""] = n.match(/^([^]*?)(\.[^.\s]{1,5})?$/); for (let k = 2; ; k++) if (!have.has(`${a} (${k})${b}`)) return `${a} (${k})${b}`; };     // two files of one name can be told apart
export async function load() {
  const bad = [], get = async (n, other) => { try { return await db.get(n, other) ?? other; } catch (e) { if (!["SyntaxError", "OperationError", "TypeError"].includes(e.name)) throw e; bad.push(n); return other; } };
  S.mine = tidy(await get("mine", {})); S.files = order(sane(await get("files", []))); const last = await get("last", null), wrong = await get("problems", []); S.last = shaped(last) ? last : null; S.problems = Array.isArray(wrong) ? wrong.filter((p) => flat(p) && p.file) : [];
  was = { files: strip(S.files), mine: J(S.mine) }; let fix = bad.includes("files") || bad.includes("mine");
  const back = await db.takeBack(), pair = (n) => { try { const p = JSON.parse(back[n]); return Array.isArray(p) && p.length === 2 ? p : null; } catch { return null; } }, more = {};       // set aside when the storage closed
  if (Object.keys(back).length) { const m = pair("mine"), f = pair("files"); if (m) S.mine = tidy(blend(m[1], m[0], S.mine)); if (f) S.files = order(sane(blend(f[1], f[0], S.files))); for (const [n, t] of Object.entries(back)) if (/^(file|pic):/.test(n)) more[n] = () => t; fix = true; }
  const have = new Set(S.files.map((f) => f.id));
  for (const n of await db.names("file:")) { const id = n.slice(5); if (have.has(id)) continue; const r = recOf(id, await db.get(n, null).catch(() => null)); if (r) { S.files.push({ ...r, name: label(r.name) }); fix = true; } }
  order(S.files);
  const names = new Set(); for (const f of [...S.files].reverse()) { if (names.has(f.name)) { const d = await fileData(f).catch(() => null), to = label(f.name); if (d) more["file:" + f.id] = () => J(d); if (d) retold(d, f.name, to); f.name = to; fix = true; } names.add(f.name); }
  const cut = await get("reading", null);                // the page was closed, by the phone or by hand, while it was still reading
  if (Array.isArray(cut) && cut.length) { S.cut = cut.length; S.problems = cut.map((file) => ({ file: String(file), why: "the page was closed before this was read. Add it again" })); await save({ ...WRONG, reading: () => "null" }); }
  if (fix && await save({ ...more, ...FILES, ...MINE }) && Object.keys(back).length) await db.doneBack();
  bringOver();
}
function bringOver() {                               // what version 3 of this page had kept
  let h, s; try { h = JSON.parse(localStorage.getItem("ocrplus.history")); s = JSON.parse(localStorage.getItem("ocrplus.settings")); } catch { return; }
  if (!h && !s) return;
  if (h?.people?.length) S.mine.carried = h.people.filter((p) => p.state === "waiting");
  if (s) S.mine.prefs = { number: s.number || "", ignore: s.ignore || "", days: s.days || "", ...S.mine.prefs };
  localStorage.removeItem("ocrplus.history"); localStorage.removeItem("ocrplus.settings"); saveMine();
  if (S.mine.carried.length) S.stale = true;
}

// ---------------------------------------------------------------- Python's copy of the library
let has = new Set(), hasTurn = -1, giving;              // the files Python holds, and which opening of the reader that was: closing it to make room means giving them again
const fileText = async (f) => f.text ?? loose.get(f.id) ?? await db.text("file:" + f.id);
export const fileData = async (f) => { const t = await fileText(f); return t ? JSON.parse(t) : null; };
function handOver() {                                   // makes Python hold exactly the files of the list, once, however many ask for it
  const give = async () => {
    for (;;) {
      await getReady(); S.ready ||= await python("ready");
      if (hasTurn !== turn) { const t = turn; await python("clear"); if (t === turn) { hasTurn = t; has = new Set(); } continue; }
      const want = S.files.filter(counts), ids = new Set(want.map((f) => f.id)), out = [...has].find((x) => !ids.has(x)), add = want.find((f) => !has.has(f.id));
      if (out) { await python("drop", [out]); has.delete(out); }
      else if (add) { const t = turn, text = await fileText(add).catch(() => null); if (text) await python("keep", [add.id, text]); if (t === turn && hasTurn === t) has.add(add.id); }
      else return;
    }
  };
  return giving ??= (async () => { try { await give().catch((e) => { if (!broken(e)) throw e; return give(); }); } finally { giving = undefined; } })();      // the reader was closed or got stuck meanwhile: once more
}
const list = (t) => String(t || "").split(/[,\n]/).map((x) => x.trim()).filter(Boolean);
export const waitKey = (i) => `${i.pk}|${i.last}`;
let working, more = false, firsts = false;
export function work(first) {                          // adds up everything kept; asked for while it is at it, it goes round once more
  firsts ||= !!first; if (working) { more = true; return working; }
  return working = (async () => { try { do { more = false; const f = firsts; firsts = false; try { await addUp(f); } catch (e) { if (!broken(e)) throw e; await addUp(f); } } while (more); } finally { working = undefined; } })();      // the reader was closed to make room meanwhile: once more
}
async function addUp(first) {
  const lib = S.lib; await handOver(); if (lib !== S.lib) return;
  const m = S.mine, p = m.prefs, names = {}, of = [...has].sort().join();
  for (const x of list(p.usernames)) { const k = x.split("="); if (k.length === 2) names[k[0].trim()] = k[1].trim(); }
  const last = JSON.parse(await python("finish", [J({ now: local(), my_number: p.number || "", ignore: list(p.ignore), my_names: list(p.names), usernames: names, aliases: m.aliases, fixes: m.fixes, carried: m.carried, done: Object.keys(m.done), remind: Math.min(60, parseInt(p.days, 10) || 3) })]));
  if (lib !== S.lib) return;
  const now = {}, mine = S.mine; for (const i of last.result.waiting) now[i.pk] = i.last;
  if (first) {                                         // new since the files before these
    const old = mine.known; mine.news = {};
    if (old) for (const [k, t] of Object.entries(now)) if (old[k] !== t) mine.news[k] = 1;
    mine.known = now;
  }
  for (const id of last.bad || []) { const f = S.files.find((x) => x.id === id); if (f && !S.problems.some((x) => x.id === id)) S.problems.push({ id, file: f.name, why: "what was kept of it is damaged, so it isn't counted. Remove it and add it again" }); }
  last.of = of; last.at = local(); S.last = last; S.stale = false;
  await save({ last: () => J(own().last), ...MINE }); if (lib === S.lib) changed("last");
}
let due, asked = [], saying = "";
export function redo(say = "") {                       // after a change by hand; quick ones after each other are done once, and all of them hear when it is
  if (say) saying = say; clearTimeout(due);
  return new Promise((yes) => { asked.push(yes); due = setTimeout(async () => { const who = asked, lib = S.lib, t = saying; asked = []; saying = ""; S.adding = true; changed("busy"); try { await work(false); if (t) toast(t); } catch (e) { if (lib === S.lib) toast("Couldn't update: " + e.message); } finally { if (lib === S.lib) { S.adding = false; changed("busy"); } who.forEach((f) => f()); } }, 30); });
}

// ---------------------------------------------------------------- reading files
async function small(f) {                              // a light copy of a screenshot, only when the setting asks for it
  try { const url = URL.createObjectURL(f), im = await openedPic(url), k = Math.min(1, 720 / im.naturalWidth), c = document.createElement("canvas"); c.width = Math.round(im.naturalWidth * k); c.height = Math.round(im.naturalHeight * k); c.getContext("2d").drawImage(im, 0, 0, c.width, c.height); URL.revokeObjectURL(url); const d = c.toDataURL("image/jpeg", 0.68); c.width = c.height = 0; return d.length > 200 ? d : ""; } catch { return ""; }
}
export const isPic = (f) => !!f && (f.type?.startsWith("image/") || /\.(png|jpe?g|heic|webp)$/i.test(f.name || ""));
export async function pictureOf(rec) { const f = held.get(rec.id); if (f instanceof Blob && isPic(f)) return URL.createObjectURL(f); return S.demo ? "" : await db.get("pic:" + rec.id, "").catch(() => ""); }
const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
export const held = new Map();                         // the files themselves, only until the page is closed
const group = (kind) => kind === "video" ? "chat" : kind, reason = (e) => broken(e) ? "the reader stopped twice while it read this one. Reload this page and add it again. Everything you have is kept" : noRoom(e) ? "the phone ran out of memory for it. Close other tabs, reload this page and add it again. Everything you have is kept" : db.full(e) ? "there is no room left on this phone to keep it. Free some space, then add it again" : String(e?.message || e || "could not be opened");
export async function read(files, words = "", show = {}) {
  if (S.busy || !(files.length || words)) return null;
  if (S.demo) leaveDemo();
  S.busy = true; freshStart(); if (!show.more) S.problems = []; changed("busy");
  const lib = S.lib, gone = () => lib !== S.lib, line = (t) => { if (!gone()) show.line?.(t); }, bar = (a, b) => { if (!gone()) show.bar?.(a, b); }, sleep = stayOn(); let kept = 0, sum = !!words || !S.last, at = 0, noted = -1, done = false;
  const names = files.map((f, i) => f.name || (isVideo(f) ? `video ${i + 1}` : `picture ${i + 1}`)), LEFT = { reading: () => { const x = [...names.slice(at), ...S.later]; return x.length ? J(x) : "null"; } };
  const mark = async () => { if (noted !== at) { noted = at; await save(LEFT); } };
  try {
    const slow = files.some((f) => !isSound(f)) || words;
    if (slow) { line(S.ready ? "Getting ready" : "Getting the reader ready. The first time downloads about 20 MB; after that it works offline."); await handOver(); }
    bar(0, files.length || 1);
    // one file, with everything that was read from it, goes in at once; the ones it takes the place of go out in the same step
    const keep = async (f, kind, name, sha, text, extra = {}, over = []) => {
      const pic = kind === "chat" && isPic(f) && LOOK.get().pics ? await small(f) : "", old = S.files.filter((o) => over.includes(o.id)), out = over.flatMap((x) => ["file:" + x, "pic:" + x]), was_ = old.flatMap((o) => [...(o.was || []), { sha: o.sha || "", name: o.name, added: o.added, taken: o.taken }]).slice(-12);
      const rec = { id: newId(), ...(sha ? { sha } : {}), ...(pic ? { pic: 1 } : {}), kind, name, size: f.size || 0, added: local(), taken: local(dated(f)), ...(was_.length ? { was: was_ } : {}), ...extra }, { id, facts: f_, ...of } = rec;
      at++; noted = at;
      const all = { ["file:" + id]: () => text.trimEnd().slice(0, -1) + `,"of":${J(of)}}`, files: () => strip([rec, ...own().files.filter((o) => !over.includes(o.id) && o.id !== id)]), ...LEFT };
      try { if (!await write(pic ? { ...all, ["pic:" + id]: () => J(pic) } : all, out) && gone()) return; } catch (e) { noted = -1; if (!pic || !db.full(e)) { at--; throw e; } delete rec.pic; await write(all, out); noted = at; }
      S.files = [rec, ...S.files.filter((o) => !over.includes(o.id) && o.id !== id)]; held.set(id, f); kept++;
      if (counts(rec)) { sum = true; const t = turn; try { await python("keep", [id, text]); if (t === turn && hasTurn === t) has.add(id); } catch { /* it is handed over again before the lists are made */ } }
    };
    const twin = (sha, kind) => sha && S.files.find((o) => group(o.kind) === kind && (o.sha === sha || o.was?.some((w) => w.sha === sha)));
    const skip = (name, o, why) => { S.problems.push({ file: name, why: why + (o.name !== name ? `, as ${o.name}` : ""), same: true, id: o.id }); };
    const spoken = async (f, name, sha) => { const parts = await hear(f, line); await keep(f, "voice", label(name), sha, J({ parts }), { lines: parts.length }); };
    const file = async (f, name) => {
      const kind = isSound(f) ? "voice" : isPaper(f) || f.asPaper ? "paper" : "chat"; if (f.size > 5e7) line("Checking it");
      const sha = f instanceof Blob && f.size ? await sha256(f).catch(() => "") : "", same = twin(sha, kind); if (same) return skip(name, same, "you already had it");
      if (kind === "voice") return spoken(f, name, sha);
      await handOver();
      if (kind === "paper") { const lines = await readPaper(f, line), got = JSON.parse(await python("paper", [J(lines), ""])); if (!got.lines.length) throw new Error("no words were found in it"); return keep(f, "paper", label(name), sha, J({ lines, ...got }), { lines: got.lines.length, facts: facts({ ...got, head: lines }) }); }
      await python("begin"); const source = f.folder || isChatFile(f), as = label(name);
      if (f.folder) { line(`Reading the messages in ${name}`); await python("folder", [name, f.folder, S.mine.prefs.number || "", local()]); }
      else if (source) { line(`Reading the messages in ${name}`); await python("source", [f, S.mine.prefs.number || "", local()]); }
      else if (isVideo(f)) { if (await readVideo(f, as, (t) => line(`Video${files.length > 1 ? ` ${files.indexOf(f) + 1} of ${files.length}` : ""}: ${t}`)) === "sound") return spoken(f, name, sha); }
      else await readPicture(f, as);
      await store(f, name, source ? "" : as, sha);
    };
    const store = async (f, name, as, sha) => {
      const by = as ? {} : JSON.parse(await python("against", [local()])), old = S.files.find((o) => o.id === by.have), over = (by.over || []).filter((x) => S.files.some((o) => o.id === x));     // a log or download beside the ones kept before
      if (old) { await python("begin"); return skip(name, old, "you already had everything in it"); }
      as ||= label(name, S.files.filter((o) => !over.includes(o.id)));
      const text = await python("taken", [as]), d = JSON.parse(text);
      for (const [x, y] of d.errors) S.problems.push({ file: x, why: y }); for (const x of d.odd) S.problems.push({ file: x.file, why: x.why }); for (const x of d.skipped) S.problems.push({ file: x, why: "the same screen as one you already have", same: true });
      if (d.screens.length || d.videos.length) await keep(f, d.videos.length && !d.screens.length ? "video" : "chat", as, sha, text, sums(d), over);
    };
    if (words) { await python("begin"); await python("text", [words, local()]); at = -1; await store({ name: "pasted text", size: words.length }, "pasted text", label("pasted text"), ""); at = 0; }
    for (const [i, f] of files.entries()) {
      if (gone()) break;
      at = i; if (stopped()) { names.slice(i).forEach((file) => S.problems.push({ file, why: "you stopped before this one" })); break; }
      line(`Reading ${i + 1} of ${files.length}`); await mark();
      for (let go = 1; ; go++) {
        try { await file(f, names[i]); break; }
        catch (e) { if (gone()) break; if (noRoom(e) || broken(e)) { await letGo(true); if (go === 1) { line(noRoom(e) ? "Making room, then once more" : "The reader got stuck. Once more"); continue; } } S.problems.push({ file: names[i], why: reason(e) }); break; }      // the other readers are closed and this file gets one more try by itself
      }
      at = i + 1; bar(i + 1, files.length);
    }
    at = files.length; await mark(); if (gone()) return null;
    if (sum && (S.ready || slow)) { line("Adding it all up"); await work(true); } else changed("last");          // a page of paper or a voice message changes nothing about the chats
    if (gone()) return null;
    done = true; await save(WRONG); return { kept, tried: files.length || 1 };
  } finally { sleep(); if (!gone()) { S.busy = false; if (!done) save(WRONG); changed("busy"); } }
}
export async function remove(which, quiet) {          // one file, or a list of them
  const ids = new Set([which].flat()), rs = S.files.filter((f) => ids.has(f.id)); if (!rs.length) return;
  const lib = S.lib, back = {}, before = S.files; if (!quiet) for (const f of rs) { const t = await fileText(f).catch(() => null), p = f.pic && !S.demo ? await db.text("pic:" + f.id).catch(() => null) : null; if (t) back["file:" + f.id] = () => t; if (p) back["pic:" + f.id] = () => p; }
  if (lib !== S.lib) return; const kept = rs.map((f) => [f.id, held.get(f.id)]);
  S.files = S.files.filter((f) => !ids.has(f.id)); rs.forEach((f) => held.delete(f.id));
  await save(FILES, rs.flatMap((f) => ["file:" + f.id, "pic:" + f.id])); if (quiet) return;
  const chat = rs.some(counts); if (chat) await redo(); else changed("files"); if (lib !== S.lib) return;
  toast("Removed", rs.every((f) => back["file:" + f.id]) && "Undo", async () => { if (lib !== S.lib) return; const at = new Map(before.map((f, i) => [f.id, i])); S.files = [...S.files, ...rs.filter((f) => !S.files.some((x) => x.id === f.id))].sort((a, b) => (at.get(a.id) ?? -1) - (at.get(b.id) ?? -1)); kept.forEach(([id, f]) => f && held.set(id, f)); await save({ ...back, ...FILES }); if (chat) await redo("It's back"); else { changed("files"); toast("It's back"); } });
}

// ---------------------------------------------------------------- people: notes, tags, pins, later, answered
export const keysOf = (p) => p ? p.keys : [];
export const personId = (p) => p.keys[0];
export const personBy = (k) => S.last?.people.find((p) => p.keys.includes(k)) || null;
export const metaOf = (p) => { for (const k of keysOf(p)) if (S.mine.meta[k]) return S.mine.meta[k]; return {}; };
const putMeta = (p, v) => { const k = keysOf(p).find((x) => S.mine.meta[x]) || p.keys[0]; S.mine.meta[k] = { ...S.mine.meta[k], ...v }; };
export function setMeta(p, v) { if (!p) return; putMeta(p, v); saveMine(); changed("meta"); }
export function jotMeta(p, v) { if (!p) return; putMeta(p, v); jot(); }      // the same without drawing the screen anew
export const daysOf = (i) => i.since ? Math.max(0, dayDiff(today(), i.since)) : i.days;
export function waiting() {
  const m = S.mine, now = local(), out = { list: [], later: [], done: [] };
  for (const i of S.last?.result.waiting || []) {
    const p = personBy(i.pk), x = metaOf(p), it = { ...i, days: daysOf(i), person: p, meta: x, isNew: !!m.news[i.pk], id: waitKey(i) };
    if (m.done[it.id]) out.done.push(it); else if (x.later && x.later > now) out.later.push(it); else out.list.push(it);
  }
  out.list.sort((a, b) => (b.meta.pin ? 1 : 0) - (a.meta.pin ? 1 : 0) || (b.days ?? -1) - (a.days ?? -1) || a.show.localeCompare(b.show));
  return out;
}
export const slow = () => { const n = Math.min(60, parseInt(S.mine.prefs.days, 10) || 3); return waiting().list.filter((i) => (i.days || 0) >= n); };      // who has waited as long as the setting says, counted today
export function answered(xs, yes = true) {           // one, or several at once
  xs = [xs].flat().filter(Boolean); if (!xs.length) return;
  for (const it of xs) if (yes) S.mine.done[it.id] = local(); else delete S.mine.done[it.id];
  const cut = local(Date.now() - 120 * 864e5); for (const [k, t] of Object.entries(S.mine.done)) if (t < cut) delete S.mine.done[k];
  if (yes) S.mine.carried = S.mine.carried.filter((c) => !xs.some((it) => low(c.app) === low(it.app) && low(c.name) === low(it.name) && c.last === it.last));
  saveMine(); changed("meta");
}
export const chatOf = (i) => S.last?.result.chats[i];
export function sinceYou(it, them) {                   // how many messages came since you last wrote, or the messages themselves
  const c = S.last?.result.chats.find((x) => x.pk === it.pk), got = [];
  for (let k = (c?.messages.length || 0) - 1; k >= 0; k--) { const m = c.messages[k]; if (m.side === "ME") break; if (m.side === "HER" && !["reaction", "system"].includes(m.kind)) got.push(m); }
  return them ? got : Math.max(1, got.length);
}
export async function fix(f, say) { S.mine.fixes.push({ ...f, id: newId() }); saveMine(); await redo(say); }
export async function rename(c, to) {
  const old = metaOf(personBy(c.pk)), k = `${low(c.app)}|${low(to)}`;
  if (Object.keys(old).length && !S.mine.meta[k]) S.mine.meta[k] = { ...old };
  await fix({ do: "rename", app: c.app, name: c.name, to }, `Now called ${to}`);
}
export async function same(p, q) {                    // two names, one person
  const names = [...new Set([...p.chats, ...q.chats].map((i) => low(chatOf(i).name)))], [main, ...rest] = names; const a = S.mine.aliases, old = [];
  for (const [k, v] of Object.entries(a)) if (names.includes(k) || v.some((x) => names.includes(x))) { old.push(k, ...v); delete a[k]; }
  a[main] = [...new Set([...rest, ...old])].filter((x) => x !== main); saveMine(); await redo("Joined");
}
export async function apart(p) { const names = p.chats.map((i) => low(chatOf(i).name)); for (const [k, v] of Object.entries(S.mine.aliases)) if (names.includes(k) || v.some((x) => names.includes(x))) delete S.mine.aliases[k]; saveMine(); await redo("Split again"); }

// ---------------------------------------------------------------- plans
export function plans() {
  const out = [];
  for (const c of S.last?.result.chats || []) for (const p of c.plans) if (p.date) out.push({ name: c.show, pk: c.pk, app: c.app, date: p.date, time: p.time || "", text: p.text, from: "chat" });
  for (const p of S.mine.plans) out.push({ ...p, from: "you" });
  const seen = new Set();
  return out.filter((p) => { const k = [p.name, p.date, p.time].join("|"); if (seen.has(k) || S.mine.hidden?.includes(k)) return false; seen.add(k); return true; }).sort((a, b) => (a.date + a.time).localeCompare(b.date + b.time));
}

// ---------------------------------------------------------------- made-up people, to look around with
let tour = 0;
export async function demo(text, more) {               // -> true when they are all there; clearing them while they load stops it
  if (S.demo || S.busy) return false;
  const my = ++tour, off = () => my !== tour;
  aside = { files: S.files, last: S.last, mine: S.mine, problems: S.problems };
  Object.assign(S, { demo: true, files: [], last: null, mine: fresh(), problems: [], lib: {}, busy: true, adding: false }); changed("busy");
  try {
    await getReady(); if (off()) return false; S.ready ||= await python("ready"); if (off()) return false;
    await python("begin"); if (off()) return false; await python("source", [new File([text], "live.txt", { type: "text/plain" }), "", local()]); if (off()) return false;
    const t = await python("taken", ["live.txt"]), d = JSON.parse(t); if (off()) return false;
    S.files = [{ id: "demo-log", kind: "chat", name: "live.txt", size: text.length, added: local(), taken: local(), ...sums(d), text: t }, ...more];
    await work(false); if (off()) return false; S.mine.news = Object.fromEntries(S.last.result.waiting.slice(-2).map((i) => [i.pk, 1])); changed("last"); return true;
  } catch (e) { if (off()) return false; leaveDemo(); throw e; } finally { if (!off()) { S.busy = false; changed("busy"); } }
}
export function leaveDemo() {
  if (!S.demo) return;
  tour++; Object.assign(S, aside, { demo: false, busy: false, adding: false, lib: {} }); aside = null; changed("busy"); changed("last");
  if (behind()) redo(); catchUp().catch(() => {});
}

// ---------------------------------------------------------------- backup
export async function everything() {
  if (S.demo) throw new Error("These people are made up. Clear them first, then save your own.");
  const files = {}, pics = {}, lost = []; for (const f of S.files) { const d = await fileData(f).catch(() => null); if (d) files[f.id] = d; else lost.push(f.name); if (f.pic) pics[f.id] = await db.get("pic:" + f.id, "").catch(() => ""); }
  return { ocrplus: "backup", version: 1, made: local(), list: S.files, files, pics, mine: S.mine, look: LOOK.get(), ...(lost.length ? { lost } : {}) };
}
export async function restore(b) {
  if (b?.ocrplus !== "backup" || !Array.isArray(b.list) || !flat(b.files)) throw new Error("That file isn't a backup from this page.");
  if (S.demo) leaveDemo();
  const add = {}, came = [], ids = new Set(S.files.map((f) => f.id)), prints = new Set(S.files.filter((f) => f.sha).map((f) => group(f.kind) + f.sha));
  for (const f of sane(b.list)) {
    const d = b.files[f.id], print = f.sha && group(f.kind) + f.sha; if (ids.has(f.id) || print && prints.has(print) || !flat(d)) continue;
    const to = label(f.name, [...S.files, ...came]); if (to !== f.name) { retold(d, f.name, to); f.name = to; }
    came.push(f); ids.add(f.id); if (print) prints.add(print); const t = J(d), p = b.pics?.[f.id]; add["file:" + f.id] = () => t; if (typeof p === "string" && p.startsWith("data:image/")) add["pic:" + f.id] = () => J(p); else delete f.pic;
  }
  const m = tidy(b.mine), o = S.mine, key = (x) => J({ ...x, id: 0 }), both = (x = {}, y = {}) => ({ ...x, ...Object.fromEntries(Object.entries(y).map(([k, v]) => [k, flat(v) && flat(x[k]) ? { ...x[k], ...v } : v])) });      // what you know about a person from both, and what is here wins
  S.files = order([...S.files, ...came]);
  S.mine = { ...m, ...o, meta: both(m.meta, o.meta), done: { ...m.done, ...o.done }, aliases: { ...m.aliases, ...o.aliases }, papers: both(m.papers, o.papers), drafts: { ...m.drafts, ...o.drafts }, lines: [...new Set([...(m.lines || []), ...(o.lines || [])])], hidden: [...new Set([...(m.hidden || []), ...(o.hidden || [])])], prefs: { ...m.prefs, ...Object.fromEntries(Object.entries(o.prefs).filter(([, v]) => v)) },
    fixes: [...m.fixes, ...o.fixes.filter((x) => !m.fixes.some((y) => key(x) === key(y)))], plans: [...m.plans, ...o.plans.filter((x) => !m.plans.some((y) => y.id === x.id))], events: [...m.events.filter((x) => !o.events.some((y) => y.id === x.id)), ...o.events], carried: [...o.carried, ...m.carried.filter((x) => !o.carried.some((y) => y.name === x.name && y.app === x.app))], known: o.known || m.known, news: o.news };
  try { await write({ ...add, ...FILES, ...MINE }); } catch (e) { const no = new Set(came.map((f) => f.id)); S.files = S.files.filter((f) => !no.has(f.id)); S.mine = o; changed("files"); throw new Error(db.full(e) ? "There is no room left on this phone for that backup. Nothing was changed." : "Nothing was restored: " + e.message); }
  S.adding = true; changed("busy");
  try { await work(false); } finally { S.adding = false; changed("busy"); }
  return came.length;
}
export async function forgetAll() {                   // throws when the phone would not let go of it
  S.era++; tour++; clearTimeout(due); clearTimeout(jotting); jotting = 0; stop(); aside = null; held.clear(); loose.clear(); was = { files: "[]", mine: J(fresh()) };
  Object.assign(S, { files: [], last: null, mine: fresh(), problems: [], demo: false, busy: false, adding: false, lib: {}, later: [], cut: 0, stale: false }); asked.splice(0).forEach((f) => f()); letGo(true).catch(() => {});
  try { Object.keys(localStorage).filter((k) => k.startsWith("ocrplus.")).forEach((k) => localStorage.removeItem(k)); } catch { /* nothing kept */ }
  changed("busy"); changed("last"); await db.wipe();
}
export const summary = (f) => f.kind === "voice" ? `voice message, ${plural(f.lines || 0, "line")}` : f.kind === "paper" ? `page of paper, ${plural(f.lines || 0, "line")}` : f.kind === "video" ? `video, ${plural(f.lines || 0, "line")} of words` : [f.chats && plural(f.chats, "chat"), f.messages && plural(f.messages, "message"), f.rows && plural(f.rows, "inbox row")].filter(Boolean).join(", ") || "nothing new";
