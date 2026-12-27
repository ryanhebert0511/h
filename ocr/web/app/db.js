// What stays on this phone between visits. With a passcode set, everything but the look of the page is scrambled.
let base, key = null, box = null;                    // box: the salt and check of the passcode, when there is one
const mem = new Map();                               // used when the browser keeps nothing (a private window)
const enc = new TextEncoder(), dec = new TextDecoder();
const run = (mode, f) => new Promise((yes, no) => { const t = base.transaction("kv", mode), r = f(t.objectStore("kv")); t.oncomplete = () => yes(r?.result); t.onerror = t.onabort = () => no(t.error || new Error("the browser did not save it")); });
export const kept = () => !!base;
export async function start() {
  try {
    base = await new Promise((yes, no) => { const r = indexedDB.open("ocrplus", 1); r.onupgradeneeded = () => r.result.createObjectStore("kv"); r.onsuccess = () => yes(r.result); r.onerror = () => no(r.error); setTimeout(() => no(new Error("slow")), 6000); });
    base.onversionchange = () => base.close();
    box = await run("readonly", (s) => s.get("lock")) || null;
  } catch { base = null; }
  return { locked: !!box };
}
async function make(pass, salt, rounds) {
  const k = await crypto.subtle.importKey("raw", enc.encode(pass.normalize("NFKC")), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({ name: "PBKDF2", hash: "SHA-256", salt, iterations: rounds }, k, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
}
export async function seal(text, k = key) { const iv = crypto.getRandomValues(new Uint8Array(12)); return { iv, box: new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, k, enc.encode(text))) }; }
export async function unseal(o, k = key) { return dec.decode(await crypto.subtle.decrypt({ name: "AES-GCM", iv: o.iv }, k, o.box)); }
const ROUNDS = 600000;
export async function unlock(pass) {
  const k = await make(pass, box.salt, box.rounds);
  try { if (await unseal(box.check, k) !== "ocrplus") return false; } catch { return false; }
  key = k; return true;
}
export async function get(name, other) {
  const v = base ? await run("readonly", (s) => s.get(name)) : mem.get(name);
  if (v === undefined) return other;
  return v && v.iv && v.box ? JSON.parse(await unseal(v)) : JSON.parse(v);
}
export async function set(name, value) {
  const t = JSON.stringify(value), v = key ? await seal(t) : t;
  if (base) await run("readwrite", (s) => s.put(v, name)); else mem.set(name, v);
}
export const del = (name) => base ? run("readwrite", (s) => s.delete(name)) : Promise.resolve(mem.delete(name));
export async function names(start = "") { const all = base ? await run("readonly", (s) => s.getAllKeys()) : [...mem.keys()]; return all.filter((k) => k.startsWith(start) && k !== "lock"); }
export async function lockWith(pass) {                // scrambles everything already kept, in one go
  const salt = crypto.getRandomValues(new Uint8Array(16)), k = await make(pass, salt, ROUNDS), all = {};
  for (const n of await names()) all[n] = JSON.stringify(await get(n));
  const out = {}; for (const [n, t] of Object.entries(all)) out[n] = await seal(t, k);
  const next = { salt, rounds: ROUNDS, check: await seal("ocrplus", k) };
  if (base) await run("readwrite", (s) => { s.put(next, "lock"); for (const [n, v] of Object.entries(out)) s.put(v, n); }); else for (const [n, v] of Object.entries(out)) mem.set(n, v);
  key = k; box = next;
}
export async function unlockForGood() {
  const all = {}; for (const n of await names()) all[n] = JSON.stringify(await get(n));
  if (base) await run("readwrite", (s) => { s.delete("lock"); for (const [n, t] of Object.entries(all)) s.put(t, n); }); else for (const [n, t] of Object.entries(all)) mem.set(n, t);
  key = null; box = null;
}
export const hasLock = () => !!box;
export async function wipe() { key = null; box = null; mem.clear(); if (base) await run("readwrite", (s) => s.clear()); }
export async function pack(text, pass) {              // a backup file with a passcode of its own
  const salt = crypto.getRandomValues(new Uint8Array(16)), o = await seal(text, await make(pass, salt, ROUNDS)), b = (a) => { let s = ""; for (let i = 0; i < a.length; i += 32768) s += String.fromCharCode(...a.subarray(i, i + 32768)); return btoa(s); };
  return JSON.stringify({ ocrplus: "locked backup", salt: b(salt), rounds: ROUNDS, iv: b(o.iv), box: b(o.box) });
}
export async function unpack(o, pass) { const a = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0)); return unseal({ iv: a(o.iv), box: a(o.box) }, await make(pass, a(o.salt), Math.min(5e6, o.rounds))); }
export async function space() { try { const e = await navigator.storage.estimate(); return { used: e.usage || 0, of: e.quota || 0, safe: await navigator.storage.persisted?.() }; } catch { return { used: 0, of: 0, safe: false }; } }
