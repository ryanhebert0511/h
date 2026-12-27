// Small shared pieces: making elements, messages, saving and sharing files, icons.
import * as store from "./store.js";
import { cloud } from "./cloud.js";
export const SITE = "https://ryanhebert0511.github.io/h/";
export const $ = (q, from = document) => from.querySelector(q);
// el("a", {class: "btn", href: "#x", onclick: f}, "text", otherElement): text is always text, never markup.
export function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) { if (v === undefined || v === null || v === false) continue; if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (k === "value") e.value = v; else if (k === "style") Object.assign(e.style, v); else if (k === "data") Object.assign(e.dataset, v); else e.setAttribute(k, v === true ? "" : v); }
  e.append(...kids.flat(9).filter((x) => x !== null && x !== undefined && x !== false)); return e;
}
const PATHS = {
  desk: "M4 5h11l5 5v9H4zM15 5v5h5M8 13h8M8 16h5", read: "M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M8 9h8M8 12h8M8 15h5", find: "M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM15.5 15.5 21 21", dates: "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4M8 14h3v3H8z", more: "M4 7h16M4 12h16M4 17h16",
  chats: "M4 5h12v8H9l-4 3v-3H4zM18 9h2v8h-1v3l-4-3h-5", black: "M4 6h16M4 18h10M4 10h10v4H4zM17 10h3M17 14h3", forms: "M5 3h14v18H5zM8 7h2v2H8zM8 12h2v2H8zM13 8h3M13 13h3M8 17h8", receipts: "M6 3h12v18l-2-1.5L14 21l-2-1.5L10 21l-2-1.5L6 21zM9 8h6M9 12h6M9 15h3", compare: "M4 4h7v16H4zM13 4h7v16h-7zM6 8h3M6 11h3M15 8h3M15 14h3", evidence: "M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6zM9 12l2 2 4-4", tool: "M4 5h16v14H4zM7 9l3 3-3 3M12 15h5", install: "M12 3v11M8 10l4 4 4-4M5 17v3h14v-3", options: "M4 7h9M17 7h3M15 5v4M4 17h3M11 17h9M9 15v4", help: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.6 9.5a2.5 2.5 0 1 1 3.4 2.3c-.7.3-1 .8-1 1.7M12 16.8v.2", back: "M14 6l-6 6 6 6", phone: "M8 3h8v18H8zM11 18h2", people: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM3 20c0-4 2.5-6 6-6s6 2 6 6M16 5a3 3 0 0 1 0 6M17 14c2.6.4 4 2.400 4 6",
};
export function icon(name) { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS("http://www.w3.org/2000/svg", "path"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("class", "icon"); s.setAttribute("aria-hidden", "true"); p.setAttribute("d", PATHS[name] || PATHS.desk); s.append(p); return s; }
export const btn = (text, onclick, kind = "", more = {}) => el("button", { type: "button", class: "btn " + kind, onclick, ...more }, text);
export const link = (text, href, kind = "", more = {}) => el("a", { class: "btn " + kind, href, ...(/^https?:/.test(href) ? { target: "_blank", rel: "noopener" } : {}), ...more }, text);
export const field = (label, input, more = {}) => el("label", { class: "box", ...more }, el("span", {}, label), input);
export const input = (value, onchange, more = {}) => el("input", { value, onchange: (e) => onchange?.(e.target.value, e), autocomplete: "off", ...more });
export const select = (value, list, onchange, more = {}) => { const s = el("select", { onchange: (e) => onchange?.(e.target.value), ...more }, list.map((o) => { const [v, t] = Array.isArray(o) ? o : [o, o]; return el("option", { value: v }, t); })); s.value = value; return s; };
export const tick = (label, on, onchange, more = {}) => { const i = el("input", { type: "checkbox", onchange: (e) => onchange?.(e.target.checked), ...more }); i.checked = !!on; return el("label", { class: "tick" }, i, label); };
export const lead = (title, say, back) => [back === null ? null : el("a", { class: "back", href: back?.[1] || "#home" }, icon("back"), back?.[0] || "Desk"), el("header", { class: "lead" }, el("h1", {}, title), say ? el("p", { class: "soft" }, say) : null)];
export const sheet = (title, ...kids) => el("section", { class: "sheet" }, title ? el("h2", {}, title) : null, ...kids);
export const plural = (n, one, many = one + "s") => `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
export const newId = () => [...crypto.getRandomValues(new Uint8Array(8))].map((b) => (b % 36).toString(36)).join("");

let toastEnd = 0;
export function toast(text, ms = 3200) { const t = $("#toast"); t.textContent = text; t.classList.add("on"); clearTimeout(toastEnd); toastEnd = setTimeout(() => t.classList.remove("on"), Math.max(ms, text.length * 55)); }
export const sorry = (e) => { if (e?.name === "AbortError") return; console.warn(e); toast(e?.message || String(e), 6000); };
export const guard = (f) => async (...a) => { try { return await f(...a); } catch (e) { sorry(e); } };
// A small window. make(close) gives what is in it. Resolves with what close() was given.
export function ask(title, make, keep = false) { // keep: stays open when the screen behind it changes
  return new Promise((yes) => { const d = el("dialog", { "aria-label": title, data: keep ? { keep: "1" } : {} }), close = (v) => { d.close(); d.remove(); yes(v); }; d.append(el("div", { class: "in" }, el("h2", {}, title), make(close))); d.addEventListener("cancel", (e) => { e.preventDefault(); close(undefined); }); d.addEventListener("click", (e) => { if (e.target === d && !keep) close(undefined); }); document.body.append(d); d.showModal(); });
}
export const sure = (title, text, go, kind = "danger") => ask(title, (close) => [el("p", {}, text), el("div", { class: "row" }, btn(go, () => close(true), kind), btn("Cancel", () => close(false)))]);
export async function askText(title, label, value = "", go = "Save", more = {}) { return ask(title, (close) => { const i = more.long ? el("textarea", { rows: 7, value }) : input(value, null, more); return el("form", { method: "dialog", onsubmit: (e) => { e.preventDefault(); close(i.value.trim()); } }, more.say ? el("p", { class: "soft" }, more.say) : null, field(label, i), el("div", { class: "row" }, el("button", { class: "btn main", type: "submit" }, go), btn("Cancel", () => close(undefined)))); }); }

export async function copy(text, said = "Copied") {
  try { await navigator.clipboard.writeText(text); } catch { const t = el("textarea", { value: text, style: { position: "fixed", opacity: 0 }, readonly: true }); document.body.append(t); t.select(); const ok = document.execCommand("copy"); t.remove(); if (!ok) { await ask("Copy this", (close) => [el("textarea", { class: "code", rows: 9, value: text, readonly: true, onfocus: (e) => e.target.select() }), btn("Close", () => close())]); return; } }
  toast(said);
}
const TYPES = { txt: "text/plain", csv: "text/csv", ics: "text/calendar", vcf: "text/vcard", pdf: "application/pdf", zip: "application/zip", json: "application/json", jpg: "image/jpeg", png: "image/png", xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" };
export const fileName = (s) => (String(s).replace(/[^\p{L}\p{N} ._-]+/gu, " ").replace(/\s+/g, " ").trim().slice(0, 70) || "Paper Desk");
// Hands over a file: the share sheet on a phone (Save to Files, Messages, Mail ...), a download elsewhere.
export async function hand(name, data) {
  const end = name.split(".").pop(), type = TYPES[end] || "application/octet-stream", blob = data instanceof Blob ? data : new Blob([data], { type }); name = fileName(name.slice(0, -end.length - 1)) + "." + end; self.lastHanded = { name, blob };
  if (cloud.downloads) { await cloud.downloads.save({ filename: name, data: blob }); return; }
  const f = new File([blob], name, { type }); if (matchMedia("(pointer: coarse)").matches && navigator.canShare?.({ files: [f] })) { const send = () => navigator.share({ files: [f] }); try { await send(); return; } catch (e) {
    if (e.name === "AbortError") return; // Safari opens the share sheet only right after a tap. When the file took longer to make, it needs a new one.
    if (e.name === "NotAllowedError" && await ask("Your file is ready", (close) => [el("p", {}, name), el("div", { class: "row" }, btn("Save or share it", () => send().then(() => close(true), (x) => close(x.name === "AbortError")), "main", { id: "handover" }), btn("Cancel", () => close(true)))], true)) return;
  } }
  if (cloud.inClaude) { toast("Files can't be saved from this copy. Open Paper Desk in Safari for that."); return; }
  const u = URL.createObjectURL(blob), a = el("a", { href: u, download: name }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 60000); toast("Saved " + name);
}
// A row of ways to take something with you: ways = {txt: () => data, docx: ...}
export function takeAway(name, ways, text) { return el("div", { class: "row" }, text ? btn("Copy text", () => copy(text())) : null, Object.entries(ways).map(([k, f]) => btn({ txt: "Text file", docx: "Word", xlsx: "Excel", csv: "CSV", pdf: "PDF", zip: "Zip", ics: "Calendar file", vcf: "Contact card" }[k] || k, guard(async () => hand(name + "." + k, await f())))), cloud.mcp && ways.pdf ? btn("PDF to Google Drive", guard(async () => { const { toDrive } = await import("./cloud.js"); toast("Sending to Google Drive"); await toDrive(fileName(name) + ".pdf", new Blob([await ways.pdf()], { type: "application/pdf" })); toast("It's in your Google Drive"); })) : null); }
export function speak(text) { const s = self.speechSynthesis; if (!s) { toast("This browser can't read out loud."); return; } if (s.speaking) { s.cancel(); return; } for (const part of text.match(/[^.!?\n]+[.!?\n]*/g) || []) { const u = new SpeechSynthesisUtterance(part); u.lang = "en-US"; s.speak(u); } }
let urls = new Map(), stale = []; // one address per stored picture; the old screen's are let go once the new screen stands
export async function pictureUrl(key) { if (urls.has(key)) return urls.get(key); const b = await store.get("files", key); if (!b) return ""; if (urls.has(key)) return urls.get(key); const u = URL.createObjectURL(b instanceof Blob ? b : new Blob([b])); urls.set(key, u); return u; }
const making = new Map(); let line = Promise.resolve(); // one at a time: each takes the room of a full picture
async function smallUrl(key) {
  const k = "t/" + key; if (urls.has(k)) return urls.get(k); let b = await store.get("files", k);
  if (!b) { if (!making.has(key)) making.set(key, line = line.catch(() => {}).then(async () => { const big = await store.get("files", key); if (!big) return null; const { picture, canvas, pen, toBlob, free } = await import("./reader.js"), src = await picture(big), s = Math.min(1, 200 / Math.min(src.width, src.height)), c = canvas(src.width * s, Math.min(src.height * s, 600)), p = pen(c); p.imageSmoothingQuality = "high"; p.drawImage(src, 0, 0, c.width, src.height * s); const out = await toBlob(c, "image/jpeg", 0.75); free(src, c); if (await store.get("files", key)) await store.put("files", k, out).catch(() => {}); return out; }).finally(() => making.delete(key))); b = await making.get(key); }
  if (!b) return ""; if (urls.has(k)) return urls.get(k); const u = URL.createObjectURL(b); urls.set(k, u); return u;
}
// Does something when an element comes near the screen, so long lists and long documents stay light.
export function whenNear(e, f) { if (!self.IntersectionObserver) { f(); return e; } const o = new IntersectionObserver((l) => { if (l.some((x) => x.isIntersecting)) { o.disconnect(); f(); } }, { rootMargin: "700px" }); o.observe(e); return e; }
// A small picture for a list. `instead` shows until it's there, and stays when there is none.
export const small = (key, instead) => key ? whenNear(instead, () => smallUrl(key).then((u) => { if (u) instead.replaceWith(el("img", { class: "thumb", src: u, alt: "" })); }).catch(() => {})) : instead;
export const newScreen = () => { stale.push(...urls.values()); urls = new Map(); };
export const letGo = () => { for (const u of stale) URL.revokeObjectURL(u); stale = []; };
export function shown(text, hits) { const out = []; let at = 0; for (const [a, b] of [...hits].sort((x, y) => x[0] - y[0])) { if (a < at) continue; out.push(text.slice(at, a), el("mark", {}, text.slice(a, b))); at = b; } out.push(text.slice(at)); return out; }
