// What stays on this phone between visits. Nothing here is sent anywhere.
let base = null, lasting = false; const mem = { docs: new Map(), files: new Map(), evidence: new Map(), kv: new Map() };
const NAMES = Object.keys(mem);
const done = (r) => new Promise((yes, no) => { r.onsuccess = () => yes(r.result); r.onerror = () => no(r.error); });
const connect = (wait) => new Promise((yes, no) => {
  const r = indexedDB.open("paperdesk", 1); let late = false; const t = setTimeout(() => { late = true; no(new Error("slow")); }, wait), end = (f) => (...a) => { clearTimeout(t); f(...a); };
  r.onupgradeneeded = () => { for (const n of NAMES) if (!r.result.objectStoreNames.contains(n)) r.result.createObjectStore(n); }; r.onerror = end(() => no(r.error)); r.onblocked = end(() => no(new Error("blocked")));
  r.onsuccess = end(() => { const b = r.result, gone = () => { if (base === b) base = null; }; if (late) { b.close(); return; } b.onversionchange = () => { b.close(); gone(); }; b.onclose = gone; yes(b); });
});
export async function open() { for (const wait of [6000, 12000]) { try { base = await connect(wait); break; } catch { base = null; } } lasting = !!base; return lasting; }
export const kept = () => lasting;
// An iPhone may cut a page off from its storage while it's in the background. Then it's opened again and the step is done once more.
async function on(f) {
  for (let again = 0; ; again = 1) { try { if (!base) base = await connect(10000); return await f(base); } catch (e) {
    if (e?.name === "QuotaExceededError") throw new Error("This phone gives the page no more room. Save a backup, then delete some pages.");
    if (/^Data/.test(e?.name || "")) throw new Error("It wasn't saved: " + e.message); if (again) throw new Error("The phone's storage didn't answer, so that wasn't done. Close Paper Desk, open it again and try once more."); try { base?.close(); } catch { /* closed already */ } base = null;
  } }
}
const step = (name, mode, f) => on((b) => new Promise((yes, no) => { const t = b.transaction(name, mode), r = f(t.objectStore(name)); t.oncomplete = () => yes(r.result); t.onerror = t.onabort = () => no(t.error || r.error || new Error("stopped")); }));
// Files are kept as plain bytes with their type: Safari's private tabs refuse to keep Blobs.
const open_ = (v) => v?.bytes instanceof ArrayBuffer ? new Blob([v.bytes], { type: v.type }) : v;
export const get = async (name, key) => open_(lasting ? await step(name, "readonly", (s) => s.get(key)) : mem[name].get(key));
export async function put(name, key, value) {
  if (!lasting) { mem[name].set(key, value); return; }
  if (value instanceof Blob) value = { type: value.type, bytes: await value.arrayBuffer() }; await step(name, "readwrite", (s) => s.put(value, key));
}
export const del = async (name, key) => lasting ? step(name, "readwrite", (s) => s.delete(key)) : void mem[name].delete(key);
export const all = async (name) => lasting ? step(name, "readonly", (s) => s.getAll()) : [...mem[name].values()];
export const keys = async (name) => lasting ? step(name, "readonly", (s) => s.getAllKeys()) : [...mem[name].keys()];
export async function wipe() { for (const n of NAMES) { if (lasting) await step(n, "readwrite", (s) => s.clear()); else mem[n].clear(); } }
// Small copies of pictures, for lists: kept beside the pictures as t/NAME, never part of a backup.
export const isSmall = (key) => String(key).startsWith("t/");
export async function drop(key) { await del("files", key); await del("files", "t/" + key); }
export async function room() { try { const e = await navigator.storage.estimate(); return { used: e.usage || 0, of: e.quota || 0, safe: !!(await navigator.storage.persisted?.()) }; } catch { return { used: 0, of: 0, safe: false }; } }
export async function keepSafe() { try { return !!(await navigator.storage.persist?.()); } catch { return false; } }
// The chats OCR Plus keeps on this same phone, read only: [{name, text}]. None when it isn't used, or has a passcode.
export async function ocrPlus() {
  try {
    const list = await indexedDB.databases?.(); if (!list?.some((d) => d.name === "ocrplus")) return { chats: [], locked: false };
    const b = await done(indexedDB.open("ocrplus")); if (!b.objectStoreNames.contains("kv")) { b.close(); return { chats: [], locked: false }; }
    const s = b.transaction("kv", "readonly").objectStore("kv"), [ks, vs] = await Promise.all([done(s.getAllKeys()), done(s.getAll())]); b.close();
    const chats = [], locked = ks.includes("lock");
    const strings = (o, out, deep = 0) => { if (deep > 7) return out; if (typeof o === "string") { if (o.length > 1 && o.length < 5000 && !/^data:/.test(o)) out.push(o); } else if (Array.isArray(o)) o.forEach((x) => strings(x, out, deep + 1)); else if (o && typeof o === "object") Object.values(o).forEach((x) => strings(x, out, deep + 1)); return out; };
    const read = (k) => { const v = vs[ks.indexOf(k)]; try { return typeof v === "string" ? JSON.parse(v) : null; } catch { return null; } }; // one entry per file it read, one chat per screen in it
    if (!locked) for (const f of read("files") || []) { const d = read("file:" + f.id); if (!d) continue; const screens = Array.isArray(d.screens) && d.screens.length ? d.screens : [d]; for (const s of screens) { const who = s.title || s.name || f.name || "OCR Plus", said = Array.isArray(s.messages) ? s.messages.map((m) => m?.text).filter((t) => t && typeof t === "string") : [], lines = said.length ? said : strings(s, []).filter((t) => t !== who); if (lines.length) { const same = chats.find((c) => c.name === who); if (same) same.lines.push(...lines); else chats.push({ name: String(who), lines }); } } }
    return { chats, locked };
  } catch { return { chats: [], locked: false }; }
}
