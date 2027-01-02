// What stays on this phone between visits. With a passcode set, everything but the look of the page is scrambled.
// Several things are written at once, all of them or none, and a mark says which tab wrote last, so two open tabs never write over each other.
let base, opening, key = null, box = null, real = true;   // box: the salt and check of the passcode, when there is one
const mem = new Map();                               // used when the browser keeps nothing (a private window), or when you go on without storage
const enc = new TextEncoder(), dec = new TextDecoder(), rest = (ms) => new Promise((k) => setTimeout(k, ms));
const named = (name, text = name) => Object.assign(new Error(text), { name }), OWN = ["lock", "rev"];
export const full = (e) => /quota|not enough space|no space|out of space|disk is full/i.test(`${e?.name} ${e?.message}`);
const drop = () => { try { base?.close(); } catch { /* it was closed already */ } base = undefined; };
const connect = () => base ? Promise.resolve(base) : (opening ??= new Promise((yes, no) => {
  let late = false; const t = setTimeout(() => { late = true; no(named("Slow", "the phone's storage did not answer")); }, 6000);
  const r = indexedDB.open("ocrplus", 1); r.onupgradeneeded = () => r.result.createObjectStore("kv"); r.onerror = () => { clearTimeout(t); no(r.error || named("Shut", "the phone's storage did not open")); };
  r.onsuccess = () => { clearTimeout(t); const b = r.result; if (late) return b.close(); b.onclose = b.onversionchange = () => { if (base === b) drop(); }; yes(base = b); };
}).finally(() => { opening = undefined; }));
// iPhone can cut the line to the storage while the page sleeps: then it is opened again and the same thing is asked once more
async function run(mode, f) {
  for (let go = 1; ; go++) {
    let why;
    try {
      const b = await connect();
      return await new Promise((yes, no) => {
        const t = b.transaction("kv", mode), r = f(t.objectStore("kv"), (e) => { why = e; t.abort(); }); let s = 0;
        const late = mode === "readonly" ? setInterval(() => { if (!document.hidden && ++s > 15) end(no, named("Slow", "the phone's storage did not answer")); }, 1000) : 0, end = (g, x) => { clearInterval(late); g(x); };      // a question that is never answered is asked again, on a new line
        t.oncomplete = () => end(yes, r?.result); t.onerror = t.onabort = () => end(no, why || t.error || new Error("the browser did not save it"));
      });
    } catch (e) { if (["Moved", "Stale"].includes(e.name) || full(e) || go === 3) throw e; drop(); await rest(go * 250); }
  }
}
export const kept = () => real;
export async function start() {                      // -> { locked, shut }; shut: storage is there but would not open
  try { if (!window.indexedDB) throw named("SecurityError"); box = await run("readonly", (s) => s.get("lock")) || null; seen = await run("readonly", (s) => s.get("rev")); }
  catch (e) { if (/Security|InvalidState|NotSupported/.test(e.name)) { real = false; return { locked: false }; } return { locked: false, shut: e }; }
  return { locked: !!box };
}
export const without = () => { real = false; };      // go on with nothing kept

// ---------------------------------------------------------------- the passcode
async function make(pass, salt, rounds) {
  const k = await crypto.subtle.importKey("raw", enc.encode(pass.normalize("NFKC")), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({ name: "PBKDF2", hash: "SHA-256", salt, iterations: rounds }, k, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
}
export async function seal(text, k = key) { const iv = crypto.getRandomValues(new Uint8Array(12)); return { iv, box: new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, k, enc.encode(text))) }; }
export async function unseal(o, k = key) { return dec.decode(await crypto.subtle.decrypt({ name: "AES-GCM", iv: o.iv }, k, o.box)); }
const ROUNDS = 600000, plain = async (v) => v && v.iv && v.box ? unseal(v) : v;
export async function unlock(pass) {
  const k = await make(pass, box.salt, box.rounds);
  try { if (await unseal(box.check, k) !== "ocrplus") return false; } catch { return false; }
  key = k; return true;
}
// Face ID or Touch ID: a passkey made on this phone gives a secret that only comes out after a scan, and that secret unwraps the passcode's key.
const wrapKey = async (secret) => crypto.subtle.deriveKey({ name: "HKDF", hash: "SHA-256", salt: enc.encode("ocrplus"), info: enc.encode("face") }, await crypto.subtle.importKey("raw", secret, "HKDF", false, ["deriveKey"]), { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
const first = (c) => { const r = c.getClientExtensionResults().prf?.results?.first; return r && new Uint8Array(r); };
const scan = async (id, salt) => { const r = first(await navigator.credentials.get({ publicKey: { challenge: crypto.getRandomValues(new Uint8Array(32)), allowCredentials: [{ type: "public-key", id, transports: ["internal"] }], userVerification: "required", timeout: 60000, extensions: { prf: { eval: { first: salt } } } } })); if (!r) throw new Error("this phone's passkey can't hold a secret"); return r; };
export const canFace = async () => { try { return !!window.PublicKeyCredential && real && await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable(); } catch { return false; } };
export const hasFace = () => !!box?.face;
const lockAs = (next) => inLine(async () => { const mark = stamp(); await run("readwrite", (s, stop) => mine(s, stop, () => { s.put(next, "lock"); s.put(mark, "rev"); })); box = next; told(mark); });
export async function faceOn(pass) {                   // -> nothing when it is on, or what to call after one more tap
  const raw = new Uint8Array(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: box.salt, iterations: box.rounds }, await crypto.subtle.importKey("raw", enc.encode(pass.normalize("NFKC")), "PBKDF2", false, ["deriveBits"]), 256)), k = await crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["decrypt"]);
  try { await unseal(box.check, k); } catch { throw new Error("That's not the passcode"); }
  const salt = crypto.getRandomValues(new Uint8Array(32)), c = await navigator.credentials.create({ publicKey: { challenge: crypto.getRandomValues(new Uint8Array(32)), rp: { name: "OCR Plus", id: location.hostname }, user: { id: crypto.getRandomValues(new Uint8Array(16)), name: "OCR Plus on this phone", displayName: "OCR Plus on this phone" }, pubKeyCredParams: [{ type: "public-key", alg: -7 }, { type: "public-key", alg: -257 }], authenticatorSelection: { authenticatorAttachment: "platform", residentKey: "preferred", userVerification: "required" }, timeout: 60000, extensions: { prf: { eval: { first: salt } } } } });
  if (c.getClientExtensionResults().prf?.enabled === false) throw new Error("This phone's passkey can't hold a secret");
  const id = new Uint8Array(c.rawId), finish = async (secret) => { const w = await wrapKey(secret), iv = crypto.getRandomValues(new Uint8Array(12)); await lockAs({ ...box, face: { id, salt, iv, key: new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, w, raw)) } }); };
  const now = first(c); if (now) return finish(now);     // some phones hand the secret over right away
  const again = async () => finish(await scan(id, salt));
  try { await again(); } catch (e) { if (e.name !== "NotAllowedError") throw e; return again; }   // iPhone may want its own tap for the second look
}
export async function faceOff() { const { face, ...next } = box; await lockAs(next); }
export async function faceOpen() {
  const f = box.face, w = await wrapKey(await scan(f.id, f.salt)), raw = await crypto.subtle.decrypt({ name: "AES-GCM", iv: f.iv }, w, f.key), k = await crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["encrypt", "decrypt"]);
  if (await unseal(box.check, k) !== "ocrplus") throw new Error("that didn't open it"); key = k; return true;
}

// ---------------------------------------------------------------- reading and writing
let seen, count = 0, line = Promise.resolve();        // the last mark this tab knows of
const tab = Math.random().toString(36).slice(2, 9), stamp = () => `${tab}:${++count}`;
const inLine = (f) => { const p = line.then(f); line = p.catch(() => {}); return p; };          // one writing at a time in this tab
const mine = (s, stop, act) => { const r = s.get("rev"); r.onsuccess = () => { try { if (r.result !== seen && !String(r.result).startsWith(tab + ":")) stop(named("Moved")); else act(); } catch (e) { stop(e); } }; };
const call = "BroadcastChannel" in window ? new BroadcastChannel("ocrplus") : null, told = (mark) => { seen = mark; call?.postMessage(mark); };
export const onMoved = (f) => { if (call) call.onmessage = f; };
export async function refresh() {                    // did another tab write? -> "", "moved", or "lock" when the passcode was set or taken off there
  if (!real) return "";
  const rev = await run("readonly", (s) => s.get("rev")); if (rev === seen || String(rev).startsWith(tab + ":")) return "";
  const l = await run("readonly", (s) => s.get("lock")), same = (a, b) => String(a?.salt) === String(b?.salt); if (!same(l, box)) return "lock";
  if (l) box = l; seen = rev; return "moved";
}
export async function text(name) { const v = real ? await run("readonly", (s) => s.get(name)) : mem.get(name); return v === undefined ? undefined : plain(v); }
export async function get(name, other) { const t = await text(name); return t === undefined ? other : JSON.parse(t); }
// put({ name: JSON text }, [names to take out], () => still wanted?). Throws "Moved" when another tab wrote since, and nothing is written then.
export const put = (all, gone = [], ok = () => true) => inLine(async () => {
  const out = {}; for (const [n, t] of Object.entries(all)) out[n] = key ? await seal(t) : t;
  if (!ok()) throw named("Stale");
  if (!real) { for (const [n, v] of Object.entries(out)) mem.set(n, v); gone.forEach((n) => mem.delete(n)); return; }
  const mark = stamp(); await run("readwrite", (s, stop) => mine(s, stop, () => { if (!ok()) return stop(named("Stale")); for (const [n, v] of Object.entries(out)) s.put(v, n); for (const n of gone) s.delete(n); s.put(mark, "rev"); })); told(mark);
});
export const set = (name, value) => put({ [name]: JSON.stringify(value) });
export const del = (name) => put({}, [name]);
export async function names(start = "") { const all = real ? await run("readonly", (s) => s.getAllKeys()) : [...mem.keys()]; return all.filter((k) => String(k).startsWith(start) && !OWN.includes(k)); }
const swap = async (seals, next) => {                 // everything already kept, scrambled or opened up, in one go
  const all = {}, old = {}; for (const n of await names()) { try { all[n] = await text(n); } catch { old[n] = 1; } }              // a damaged one stays as it is
  const out = {}; for (const [n, t] of Object.entries(all)) out[n] = await seals(t);
  if (!real) { for (const [n, v] of Object.entries(out)) mem.set(n, v); return; }
  const mark = stamp(); await run("readwrite", (s, stop) => mine(s, stop, () => { next ? s.put(next, "lock") : s.delete("lock"); for (const [n, v] of Object.entries(out)) s.put(v, n); s.put(mark, "rev"); })); told(mark);
};
export const lockWith = (pass) => inLine(async () => { const salt = crypto.getRandomValues(new Uint8Array(16)), k = await make(pass, salt, ROUNDS), next = { salt, rounds: ROUNDS, check: await seal("ocrplus", k) }; await swap((t) => seal(t, k), next); key = k; box = next; });
export const unlockForGood = () => inLine(async () => { await swap((t) => t, null); key = null; box = null; });
export const hasLock = () => !!box;
export const wipe = () => inLine(async () => { key = null; box = null; mem.clear(); await window.caches?.delete(ASIDE).catch(() => {}); if (!real) return; const mark = stamp(); await run("readwrite", (s) => { s.clear(); return s.put(mark, "rev"); }); told(mark); });

// ---------------------------------------------------------------- when the storage closes and stays closed: what was changed waits here for the reload
const ASIDE = "unsaved-ocrplus", spot = (n) => new URL("unsaved/" + encodeURIComponent(n), document.baseURI).href;
export async function setAside(all) { try { const c = await caches.open(ASIDE); for (const [n, t] of Object.entries(all)) { const v = key ? await seal(t) : null; await c.put(spot(n), new Response(v ? new Blob([v.iv, v.box]) : t, { headers: { "x-sealed": v ? "1" : "" } })); } return true; } catch { return false; } }
export async function takeBack() {
  const out = {}; try { if (!window.caches || !await caches.has(ASIDE)) return out; const c = await caches.open(ASIDE); for (const q of await c.keys()) { const r = await c.match(q), n = decodeURIComponent(q.url.split("/").pop()); try { const b = new Uint8Array(await r.arrayBuffer()); out[n] = r.headers.get("x-sealed") ? await unseal({ iv: b.slice(0, 12), box: b.slice(12) }) : dec.decode(b); } catch { /* from another passcode */ } } } catch { /* no place for it here */ }
  return out;
}
export const doneBack = () => window.caches?.delete(ASIDE).catch(() => {});

export async function pack(text, pass) {              // a backup file with a passcode of its own
  const salt = crypto.getRandomValues(new Uint8Array(16)), o = await seal(text, await make(pass, salt, ROUNDS)), b = (a) => { let s = ""; for (let i = 0; i < a.length; i += 32768) s += String.fromCharCode(...a.subarray(i, i + 32768)); return btoa(s); };
  return JSON.stringify({ ocrplus: "locked backup", salt: b(salt), rounds: ROUNDS, iv: b(o.iv), box: b(o.box) });
}
export async function unpack(o, pass) { const a = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0)); return unseal({ iv: a(o.iv), box: a(o.box) }, await make(pass, a(o.salt), Math.min(5e6, o.rounds))); }
export async function space() { try { const e = await navigator.storage.estimate(); return { used: e.usage || 0, of: e.quota || 0, safe: await navigator.storage.persisted?.() }; } catch { return { used: 0, of: 0, safe: false }; } }
