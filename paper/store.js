// What stays on this phone between visits. Nothing here is sent anywhere.
let base = null; const mem = { docs: new Map(), files: new Map(), evidence: new Map(), kv: new Map() };
const NAMES = Object.keys(mem);
const done = (r) => new Promise((yes, no) => { r.onsuccess = () => yes(r.result); r.onerror = () => no(r.error); });
export async function open() {
  try {
    base = await new Promise((yes, no) => { const r = indexedDB.open("paperdesk", 1); r.onupgradeneeded = () => { for (const n of NAMES) if (!r.result.objectStoreNames.contains(n)) r.result.createObjectStore(n); }; r.onsuccess = () => yes(r.result); r.onerror = () => no(r.error); r.onblocked = () => no(new Error("blocked")); setTimeout(() => no(new Error("slow")), 6000); });
    base.onversionchange = () => base.close();
  } catch { base = null; }
  return !!base;
}
export const kept = () => !!base;
const tx = (name, mode) => base.transaction(name, mode).objectStore(name);
// Files are kept as plain bytes with their type: Safari's private tabs refuse to keep Blobs.
const open_ = (v) => v?.bytes instanceof ArrayBuffer ? new Blob([v.bytes], { type: v.type }) : v;
export const get = async (name, key) => open_(base ? await done(tx(name, "readonly").get(key)) : mem[name].get(key));
export async function put(name, key, value) {
  if (!base) { mem[name].set(key, value); return; }
  if (value instanceof Blob) value = { type: value.type, bytes: await value.arrayBuffer() };
  await new Promise((yes, no) => { const t = base.transaction(name, "readwrite"); t.objectStore(name).put(value, key); t.oncomplete = () => yes(); t.onerror = t.onabort = () => no(t.error?.name === "QuotaExceededError" ? new Error("This phone gives the page no more room. Save a backup, then delete some pages.") : t.error || new Error("It wasn't saved.")); });
}
export const del = async (name, key) => base ? done(tx(name, "readwrite").delete(key)) : void mem[name].delete(key);
export const all = async (name) => base ? done(tx(name, "readonly").getAll()) : [...mem[name].values()];
export const keys = async (name) => base ? done(tx(name, "readonly").getAllKeys()) : [...mem[name].keys()];
export async function wipe() { for (const n of NAMES) { if (base) await done(tx(n, "readwrite").clear()); else mem[n].clear(); } }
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
