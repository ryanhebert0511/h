// Everything the page knows: the files it kept, what they add up to, and what you changed by hand.
import * as db from "./db.js?v=f948b7fcce08";
import { python, getReady, readVideo, readPicture, isVideo, isChatFile, isPaper, isSound, hear, readPaper, stopped, freshStart, turn, letGo, noRoom } from "./engine.js?v=f948b7fcce08";
import { local, low, today, dayDiff, plural, toast } from "./core.js?v=f948b7fcce08";
import { facts } from "./papers.js?v=f948b7fcce08";

export const S = { files: [], last: null, mine: null, demo: false, busy: false, problems: [], ready: "" };
const fresh = () => ({ meta: {}, done: {}, fixes: [], aliases: {}, carried: [], plans: [], prefs: {}, known: null, news: {} });
S.mine = fresh();
export const LOOK = { get() { try { return JSON.parse(localStorage.getItem("ocrplus.look")) || {}; } catch { return {}; } }, set(v) { try { localStorage.setItem("ocrplus.look", JSON.stringify({ ...LOOK.get(), ...v })); } catch { /* private window */ } } };
const hearers = new Set();
export const on = (f) => hearers.add(f);
export const changed = (what = "") => hearers.forEach((f) => f(what));
const save = async (name, v) => { if (S.demo) return; try { await db.set(name, v); } catch (e) { toast(/quota/i.test(e.name + e.message) ? "This phone is out of room, so that wasn't kept" : "That wasn't kept: " + e.message); } };
export const saveMine = () => save("mine", S.mine);
export const saveFiles = () => save("files", S.files.map(({ text, ...f }) => f));

export async function load() {
  S.mine = { ...fresh(), ...(await db.get("mine", {})) };
  S.last = await db.get("last", null);
  S.files = (await db.get("files", [])) || [];
  S.problems = await db.get("problems", []);
  const cut = await db.get("reading", null);             // the page was closed, by the phone or by hand, while it was still reading
  if (cut?.length) { S.problems = cut.map((file) => ({ file, why: "the page was closed before this was read. Add it again" })); S.cut = cut.length; S.stale = true; await save("problems", S.problems); await save("reading", null); }
  bringOver();
  if (S.last && !S.last.result) S.last = null;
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
let handed = -1;                                        // the reader that was given everything kept; closing it to make room means giving it again
async function handOver() {
  await getReady(); S.ready ||= await python("ready");
  if (handed === turn) return;
  await python("clear");
  for (const f of S.files) if (f.kind === "chat" || f.kind === "video") { const t = await fileText(f); if (t) await python("keep", [f.id, t]); }
  handed = turn;
}
const fileText = async (f) => S.demo ? f.text : await db.get("file:" + f.id, null).then((v) => v && JSON.stringify(v));
export const fileData = async (f) => { const t = await fileText(f); return t ? JSON.parse(t) : null; };
const list = (t) => String(t || "").split(/[,\n]/).map((x) => x.trim()).filter(Boolean);
export const waitKey = (i) => `${i.pk}|${i.last}`;
export async function work(first) {                    // adds up everything kept
  await handOver();
  const m = S.mine, p = m.prefs, names = {};
  for (const x of list(p.usernames)) { const k = x.split("="); if (k.length === 2) names[k[0].trim()] = k[1].trim(); }
  const last = JSON.parse(await python("finish", [JSON.stringify({ now: local(), my_number: p.number || "", ignore: list(p.ignore), my_names: list(p.names), usernames: names, aliases: m.aliases, fixes: m.fixes, carried: m.carried, done: Object.keys(m.done), remind: Math.min(60, parseInt(p.days, 10) || 3) })]));
  const now = {}; for (const i of last.result.waiting) now[i.pk] = i.last;
  if (first) {                                         // new since the files before these
    const old = m.known; m.news = {};
    if (old) for (const [k, t] of Object.entries(now)) if (old[k] !== t) m.news[k] = 1;
    m.known = now;
  }
  last.at = local(); S.last = last; S.stale = false;
  await save("last", last); saveMine(); changed("last");
}
let again;
export function redo(say = "") {                       // after a change by hand; two quick ones are done once
  clearTimeout(again); if (S.demo) S.mine = { ...S.mine };
  return new Promise((yes) => { again = setTimeout(async () => { S.adding = true; changed("busy"); try { await work(false); if (say) toast(say); } catch (e) { toast("Couldn't update: " + e.message); } finally { S.adding = false; changed("busy"); yes(); } }, 30); });
}

// ---------------------------------------------------------------- reading files
const hex = (b) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
async function print_(f) {                             // SHA-256 of the file, so a record can say exactly which file it was read from
  try { if (!(f instanceof Blob) || !f.size) return ""; if (f.size <= 64e6) return hex(await crypto.subtle.digest("SHA-256", await f.arrayBuffer())); return await python("print", [f]); } catch { return ""; }
}
async function small(f) {                              // a light copy of a screenshot, only when the setting asks for it
  try { const im = new Image(), url = URL.createObjectURL(f); im.src = url; await im.decode(); const k = Math.min(1, 720 / im.naturalWidth), c = document.createElement("canvas"); c.width = Math.round(im.naturalWidth * k); c.height = Math.round(im.naturalHeight * k); c.getContext("2d").drawImage(im, 0, 0, c.width, c.height); URL.revokeObjectURL(url); const d = c.toDataURL("image/jpeg", 0.68); c.width = c.height = 0; return d; } catch { return ""; }
}
export const isPic = (f) => !!f && (f.type?.startsWith("image/") || /\.(png|jpe?g|heic|webp)$/i.test(f.name || ""));
export async function pictureOf(rec) { const f = held.get(rec.id); if (f instanceof Blob && isPic(f)) return URL.createObjectURL(f); return S.demo ? "" : await db.get("pic:" + rec.id, "").catch(() => ""); }
const id = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
export const held = new Map();                         // the files themselves, only until the page is closed
export async function read(files, words = "", show = {}) {
  if (S.busy || !(files.length || words)) return null;
  if (S.demo) await leaveDemo();
  S.busy = true; freshStart(); S.problems = []; changed("busy");
  const line = show.line || (() => {}), bar = show.bar || (() => {}); let awake, kept = 0, words_ = 0, sum = !!words || !S.last;
  try { awake = await navigator.wakeLock?.request("screen"); } catch { /* the phone may dim: fine */ }
  try {
    const slow = files.some((f) => !isSound(f)) || words;
    if (slow) { line(S.ready ? "Getting ready" : "Getting the reader ready. The first time downloads about 20 MB; after that it works offline."); await handOver(); }
    bar(0, files.length || 1);
    const keep = async (f, kind, data, more = {}) => {
      const sha = await print_(f), pic = kind === "chat" && isPic(f) && LOOK.get().pics ? await small(f) : "";
      const rec = { id: id(), ...(sha ? { sha } : {}), ...(pic ? { pic: 1 } : {}), kind, name: f.name || "pasted", size: f.size || 0, added: local(), taken: local(f.lastModified || Date.now()), ...more };
      if (kind === "chat" || kind === "video") { sum = true; await python("keep", [rec.id, JSON.stringify(data)]); }
      if (pic) await save("pic:" + rec.id, pic);
      await save("file:" + rec.id, data); S.files.unshift(rec); held.set(rec.id, f); kept++; await save("files", S.files);
    };
    const file = async (f, name) => {
      if (isSound(f)) { const parts = await hear(f, (t) => line(t)); words_++; return keep(f, "voice", { parts }, { lines: parts.length }); }
      await handOver();
      if (isPaper(f) || f.asPaper) { const lines = await readPaper(f, line); const got = JSON.parse(await python("paper", [JSON.stringify(lines), ""])); if (!got.lines.length) throw new Error("no words were found in it"); return keep(f, "paper", { lines, ...got }, { lines: got.lines.length, facts: facts(got) }); }
      await python("begin");
      if (f.folder) { line(`Reading the messages in ${name}`); await python("folder", [name, f.folder, S.mine.prefs.number || "", local()]); }
      else if (isChatFile(f)) { line(`Reading the messages in ${name}`); await python("source", [f, S.mine.prefs.number || "", local()]); }
      else if (isVideo(f)) await readVideo(f, name, (t) => line(`Video${files.length > 1 ? ` ${files.indexOf(f) + 1} of ${files.length}` : ""}: ${t}`));
      else await readPicture(f, name);
      await store(f, name);
    };
    const store = async (f, name) => {
      const text = await python("taken"), d = JSON.parse(text), chats = d.screens.filter((s) => s.type === "chat"), rows = d.screens.filter((s) => s.type !== "chat").flatMap((s) => s.rows), n = chats.reduce((k, s) => k + s.messages.length, 0);
      for (const [x, y] of d.errors) S.problems.push({ file: x, why: y }); for (const x of d.odd) S.problems.push({ file: x.file, why: x.why }); for (const x of d.skipped) S.problems.push({ file: x, why: "the same screen as one you already have", same: true });
      if (!d.screens.length && !d.videos.length) return;
      const app = [...new Set(d.screens.map((s) => s.app || s.rows?.[0]?.app).filter(Boolean))];
      const same = (f.folder || isChatFile(f)) && S.files.find((o) => o.kind === "chat" && o.name === (f.name || "") && (f.folder || isChatFile(o)));   // the same log or download again takes the old one's place
      if (same) await remove(same.id, true);
      await keep(f, d.videos.length && !d.screens.length ? "video" : "chat", d, { chats: chats.length, messages: n, rows: rows.length, lines: d.videos.reduce((k, v) => k + v.lines.length, 0), apps: app });
    };
    if (words) { await python("begin"); await python("text", [words, local()]); await store({ name: "pasted text", size: words.length }, "pasted text"); }
    for (const [i, f] of files.entries()) {
      if (stopped()) break;
      const name = f.name || (isVideo(f) ? `video ${i + 1}` : `picture ${i + 1}`);
      line(`Reading ${i + 1} of ${files.length}`); await save("reading", files.slice(i).map((x) => x.name || "a picture"));
      try { await file(f, name); } catch (e) { if (noRoom(e)) await letGo(); S.problems.push({ file: name, why: noRoom(e) ? "the phone ran out of memory for it. Close other tabs, reload this page and add it again. Everything you have is kept" : e.message || "could not be opened" }); }
      bar(i + 1, files.length);
    }
    if (sum && (S.ready || slow)) { line("Adding it all up"); await work(true); } else changed("last");          // a page of paper or a voice message changes nothing about the chats
    await save("problems", S.problems); await save("reading", null);
    return { kept, tried: files.length || 1 };
  } finally { awake?.release?.().catch(() => {}); S.busy = false; changed("busy"); }
}
export async function remove(rid, quiet) {
  const at = S.files.findIndex((f) => f.id === rid), rec = S.files[at], data = quiet || !rec ? null : await fileData(rec).catch(() => null), pic = rec?.pic && !quiet ? await db.get("pic:" + rid, "").catch(() => "") : "", chat = rec && (rec.kind === "chat" || rec.kind === "video");
  S.files = S.files.filter((f) => f.id !== rid); held.delete(rid);
  if (!S.demo) { await db.del("file:" + rid); if (rec?.pic) await db.del("pic:" + rid); await save("files", S.files); }
  if (handed === turn) await python("drop", [rid]);
  if (quiet) return;
  if (chat) await redo(); else changed("files");
  toast("Removed", data && "Undo", async () => { if (!S.demo) { await save("file:" + rid, data); if (pic) await save("pic:" + rid, pic); } S.files.splice(Math.min(at, S.files.length), 0, rec); await saveFiles(); if (handed === turn && chat) await python("keep", [rid, JSON.stringify(data)]); if (chat) await redo("It's back"); else { changed("files"); toast("It's back"); } });
}

// ---------------------------------------------------------------- people: notes, tags, pins, later, answered
export const keysOf = (p) => p ? p.keys : [];
export const personId = (p) => p.keys[0];
export const personBy = (k) => S.last?.people.find((p) => p.keys.includes(k)) || null;
export const metaOf = (p) => { for (const k of keysOf(p)) if (S.mine.meta[k]) return S.mine.meta[k]; return {}; };
export function setMeta(p, v) { const k = keysOf(p).find((x) => S.mine.meta[x]) || p.keys[0]; S.mine.meta[k] = { ...S.mine.meta[k], ...v }; saveMine(); changed("meta"); }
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
export function answered(it, yes = true) {
  if (yes) S.mine.done[it.id] = local(); else delete S.mine.done[it.id];
  const cut = local(Date.now() - 120 * 864e5); for (const [k, t] of Object.entries(S.mine.done)) if (t < cut) delete S.mine.done[k];
  S.mine.carried = yes ? S.mine.carried.filter((c) => !(low(c.app) === low(it.app) && low(c.name) === low(it.name) && c.last === it.last)) : S.mine.carried;
  saveMine(); changed("meta");
}
export const chatOf = (i) => S.last?.result.chats[i];
export function sinceYou(it, them) {                   // how many messages came since you last wrote, or the messages themselves
  const c = S.last?.result.chats.find((x) => x.pk === it.pk), got = [];
  for (let k = (c?.messages.length || 0) - 1; k >= 0; k--) { const m = c.messages[k]; if (m.side === "ME") break; if (m.side === "HER" && !["reaction", "system"].includes(m.kind)) got.push(m); }
  return them ? got : Math.max(1, got.length);
}
export async function fix(f, say) { S.mine.fixes.push(f); saveMine(); await redo(say); }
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
let aside;
export async function demo(text, more) {
  aside = { files: S.files, last: S.last, mine: S.mine, problems: S.problems };
  S.demo = true; S.files = []; S.mine = fresh(); S.problems = []; S.busy = true; changed("busy");
  try {
    await getReady(); S.ready ||= await python("ready"); handed = turn; await python("clear");
    await python("source", [new File([text], "live.txt", { type: "text/plain" }), "", local()]);
    const t = await python("taken"), d = JSON.parse(t); await python("keep", ["demo", t]);
    S.files = [{ id: "demo", kind: "chat", name: "live.txt", size: text.length, added: local(), taken: local(), chats: d.screens.length, messages: d.screens.reduce((n, s) => n + s.messages.length, 0), rows: 0, lines: 0, apps: [...new Set(d.screens.map((s) => s.app))], text: t }, ...more];
    await work(false); S.mine.news = Object.fromEntries(S.last.result.waiting.slice(-2).map((i) => [i.pk, 1])); changed("last");
  } catch (e) { S.busy = false; await leaveDemo(); throw e; } finally { S.busy = false; changed("busy"); }
}
export async function leaveDemo() {
  if (!S.demo) return;
  Object.assign(S, aside, { demo: false }); aside = null; handed = -1; changed("last");
}

// ---------------------------------------------------------------- backup
export async function everything() { const files = {}, pics = {}; for (const f of S.files) { files[f.id] = await fileData(f); if (f.pic) pics[f.id] = await db.get("pic:" + f.id, ""); } return { ocrplus: "backup", version: 1, made: local(), list: S.files, files, pics, mine: S.mine, look: LOOK.get() }; }
export async function restore(b) {
  if (b?.ocrplus !== "backup" || !Array.isArray(b.list) || typeof b.files !== "object") throw new Error("That file isn't a backup from this page.");
  if (S.demo) await leaveDemo();
  const have = new Set(S.files.map((f) => f.id)); let n = 0;
  for (const f of b.list) if (!have.has(f.id) && b.files[f.id] && ["chat", "video", "voice", "paper"].includes(f.kind)) { await save("file:" + f.id, b.files[f.id]); if (b.pics?.[f.id]) await save("pic:" + f.id, b.pics[f.id]); S.files.push(f); n++; }
  S.files.sort((x, y) => String(y.added).localeCompare(String(x.added))); await save("files", S.files);
  const m = b.mine || {}, o = S.mine;
  S.mine = { ...fresh(), ...m, ...o, meta: { ...m.meta, ...o.meta }, done: { ...m.done, ...o.done }, aliases: { ...m.aliases, ...o.aliases }, papers: { ...m.papers, ...o.papers }, lines: [...new Set([...(m.lines || []), ...(o.lines || [])])], hidden: [...new Set([...(m.hidden || []), ...(o.hidden || [])])], prefs: { ...m.prefs, ...Object.fromEntries(Object.entries(o.prefs).filter(([, v]) => v)) },
    fixes: [...(m.fixes || []), ...o.fixes.filter((x) => !(m.fixes || []).some((y) => JSON.stringify(x) === JSON.stringify(y)))], plans: [...(m.plans || []), ...o.plans.filter((x) => !(m.plans || []).some((y) => y.id === x.id))], carried: [...(o.carried || []), ...(m.carried || []).filter((x) => !(o.carried || []).some((y) => y.name === x.name && y.app === x.app))], known: o.known || m.known, news: o.news || {} };
  await saveMine(); handed = -1; S.adding = true; changed("busy");
  try { await work(false); } finally { S.adding = false; changed("busy"); }
  return n;
}
export async function forgetAll() { await db.wipe(); S.files = []; S.last = null; S.mine = fresh(); S.problems = []; S.demo = false; handed = -1; held.clear(); try { Object.keys(localStorage).filter((k) => k.startsWith("ocrplus.")).forEach((k) => localStorage.removeItem(k)); } catch { /* nothing kept */ } changed("last"); }
export const summary = (f) => f.kind === "voice" ? `voice message, ${plural(f.lines || 0, "line")}` : f.kind === "paper" ? `page of paper, ${plural(f.lines || 0, "line")}` : f.kind === "video" ? `video, ${plural(f.lines || 0, "line")} of words` : [f.chats && plural(f.chats, "chat"), f.messages && plural(f.messages, "message"), f.rows && plural(f.rows, "inbox row")].filter(Boolean).join(", ") || "nothing new";
