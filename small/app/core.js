// Small helpers every screen uses. No library, nothing from another site.
export const $ = (id) => document.getElementById(id);
export function h(tag, props, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (k === "data") Object.assign(n.dataset, v);
    else if (k === "style") n.style.cssText = v;
    else if (["value", "checked", "disabled", "open", "hidden", "selected"].includes(k)) n[k] = v;
    else n.setAttribute(k, v === true ? "" : v);
  }
  n.append(...kids.flat(3).filter((x) => x !== null && x !== undefined && x !== false));
  return n;
}
const P = {
  slip: "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6", chat: "M4 5h16v11H10l-5 4v-4H4z", people: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2.5 20c0-4 3-6 6.5-6s6.5 2 6.5 6M16 4.500a3.5 3.5 0 0 1 0 6.500M18 14.500c2.2.8 3.5 2.7 3.5 5.5",
  plus: "M12 5v14M5 12h14", more: "M4 7h16M4 12h16M4 17h16", search: "M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM15.5 15.5 21 21", cal: "M4 6h16v14H4zM4 10h16M8 3v5M16 3v5", chart: "M4 20V4M4 20h16M8 16v-5M12 16V7M16 16v-3",
  pic: "M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 5M15.5 9.500h.01", zip: "M6 3h8l4 4v14H6zM14 3v4h4M12 11v6M9.5 14.5 12 17l2.5-2.5", mic: "M12 15a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zM5.5 11.500a6.5 6.5 0 0 0 13 0M12 18v3",
  doc: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6", cover: "M3 5h18v14H3zM7 12h10M7 12v0", check: "M5 12.5 10 17.5 19.5 7", phone: "M5 3h4l1.5 5L8 10c1 2.5 3.5 5 6 6l2-2.5 5 1.500v4c0 1-1 2-2 2C11 21 3 13 3 5c0-1 1-2 2-2z", gear: "M12 15.500a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.600l2.2 2.200M16.2 16.200l2.2 2.200M5.6 18.400l2.2-2.200M16.2 7.800l2.2-2.2",
  down: "M12 4v11M7.5 11 12 15.5 16.5 11M4 20h16", book: "M5 4h9a4 4 0 0 1 4 4v12H8a3 3 0 0 1-3-3zM5 17a3 3 0 0 1 3-3h10", back: "M15 5l-7 7 7 7", pin: "M9 3h6l-1 7 3 3H7l3-3zM12 13v8", clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3.5 2",
  bin: "M5 7h14M10 7V4h4v3M7 7l1 14h8l1-14M10 11v6M14 11v6", share: "M12 15V4M8 7.5 12 3.500l4 4M6 11H4.500v9.500h15V11H18", copy: "M9 9h11v11H9zM15 9V4H4v11h5", edit: "M4 20l1-4L16 5l3 3L8 19zM14 7l3 3", lock: "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3", film: "M3 5h18v14H3zM10 9l5 3-5 3z",
  dots: "M5 12h.01M12 12h.01M19 12h.01", lines: "M4 7.500h16M4 12h16M4 16.500h9", chev: "M6 9.500l6 6 6-6", addbox: "M5 5h14v14H5zM12 9v6M9 12h6", arrow: "M12 4v15M5.500 13 12 19.500 18.500 13",
  qr: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 14h2v2h-2zM14 18h2v2h-2zM18 18h2v2h-2z", palette: "M12 21a9 9 0 1 1 9-9c0 2-1.500 3-3 3h-2a2 2 0 0 0-1.500 3.300c.6.8.2 2.700-2.500 2.700zM7.500 12h.01M10 8h.01M14.500 8h.01",
  device: "M8 2.500h8a1.500 1.500 0 0 1 1.500 1.500v16a1.500 1.500 0 0 1-1.500 1.500H8a1.500 1.500 0 0 1-1.500-1.500V4A1.500 1.500 0 0 1 8 2.500zM11 18.500h2",
  grid: "M4 5h16v14H4zM4 10h16M4 14.500h16M10 5v14", binder: "M6 3h13v18H6zM9.5 3v18M3.5 7H8M3.5 12H8M3.5 17H8M13 8h3", shrink: "M4 4h16v16H4zM14 10l4-4M14 6v4h4M10 14l-4 4M10 18v-4H6", compare: "M4 4h7v16H4zM13 4h7v16h-7zM6.500 9h2M6.500 13h2M15.500 9h2M15.500 13h2",
  plug: "M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4", ask: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.5 9.500a2.5 2.5 0 1 1 3.5 2.300c-.7.3-1 .8-1 1.700M12 16.500h.01", play: "M7 4l13 8-13 8z", person: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4.5 21c0-4.5 3.5-7 7.5-7s7.5 2.5 7.5 7", tag: "M3 12V4h8l10 10-7 7zM7.5 8h.01", star: "M12 3l2.7 5.8 6.3.8-4.6 4.3 1.2 6.300L12 17.100l-5.6 3.1 1.2-6.300L3 9.600l6.3-.8z",
};
export function icon(name) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS("http://www.w3.org/2000/svg", "path");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("class", "i"); s.setAttribute("aria-hidden", "true"); p.setAttribute("d", P[name] || P.ask); s.append(p);
  return s;
}
export const low = (x) => String(x || "").trim().toLowerCase();
export const plural = (k, one, many = one + "s") => `${k.toLocaleString("en-US")} ${k === 1 ? one : many}`;
export const local = (d = Date.now()) => new Date(d - new Date(d).getTimezoneOffset() * 60000).toISOString().slice(0, 19);
export const dated = (f) => f?.lastModified > 946e9 && f.lastModified < Date.now() + 864e5 ? f.lastModified : Date.now();      // a file with no date of its own, or an impossible one, counts as new
export const today = () => local().slice(0, 10);
export const dayDiff = (a, b) => Math.round((Date.UTC(...a.slice(0, 10).split("-").map((x, i) => x - (i === 1))) - Date.UTC(...b.slice(0, 10).split("-").map((x, i) => x - (i === 1)))) / 864e5);
const at = (iso) => new Date(iso.length === 10 ? iso + "T00:00" : iso);
export const clock = (iso) => at(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
export function dayName(iso) {
  const n = dayDiff(today(), iso), d = at(iso);
  if (n === 0) return "Today"; if (n === 1) return "Yesterday"; if (n === -1) return "Tomorrow";
  return d.toLocaleDateString("en-US", n > 0 && n < 7 ? { weekday: "long" } : d.getFullYear() === new Date().getFullYear() ? { weekday: "short", month: "short", day: "numeric" } : { month: "short", day: "numeric", year: "numeric" });
}
export const when = (iso) => !iso ? "" : iso.length > 10 ? `${dayName(iso)}, ${clock(iso)}` : dayName(iso);
export const face = (t) => String(t || "").replaceAll("[emoji]", "(emoji)");
export const size = (n) => n > 1e6 ? (n / 1e6).toFixed(n > 1e8 ? 0 : 1) + " MB" : Math.max(1, Math.round(n / 1e3)) + " KB";

// A weak signal cuts downloads off. What arrived is kept, so the rest is asked for once more by itself; after that it is said in plain words.
export const cut = (e) => /failed to fetch|load failed|network|not found locally|did not load|could not start|import(ing|scripts)|fake worker|connection .*(lost|closed|reset)/i.test(e?.message || String(e));
export const told = (e) => e?.signal || !cut(e) ? e : Object.assign(new Error(navigator.onLine === false ? "You're offline, and this part isn't saved on the phone yet. Connect once, then it works without a signal." : "The signal dropped while the reader was being downloaded. What arrived is kept. Try again where the signal is better."), { signal: true });
export const nap = (ms) => new Promise((k) => setTimeout(k, ms));
let missed = 0;                                         // a browser may remember a failed try for good, so the next one goes to an address it doesn't know yet
export async function part(f) {                         // a piece of the page that is fetched when it is first needed
  for (let go = 1; ; go++) try { return await import(new URL(f + (missed ? (f.includes("?") ? "&" : "?") + "try=" + missed : ""), document.baseURI).href); } catch (e) { missed++; if (go === 2 || navigator.onLine === false) throw told(e); await nap(1500); }
}
export const codes = () => part("app/qr.js?v=9e84d16a818a");      // makes and finds QR codes

// Keeps the screen on while something long runs, also after you looked at another app for a moment -> what to call when it is done
export function stayOn() {
  let lock, over = false; const ask = async () => { if (over || document.hidden) return; try { const l = await navigator.wakeLock?.request("screen"); if (over) l?.release(); else lock = l; } catch { /* the phone may dim: what runs goes on when it is opened again */ } };
  ask(); document.addEventListener("visibilitychange", ask); return () => { over = true; document.removeEventListener("visibilitychange", ask); lock?.release?.().catch(() => {}); };
}
export const awake = async (f) => { const sleep = stayOn(); try { return await f(); } finally { sleep(); } };      // the same around one piece of work
let bye;
export function toast(text, action, act) {
  const box = $("toast"); clearTimeout(bye);
  box.replaceChildren(h("span", {}, text)); if (action) box.append(h("button", { onclick: () => { box.hidden = true; act(); } }, action));
  box.hidden = false; bye = setTimeout(() => { box.hidden = true; }, action ? 7000 : 3200);
}
export async function copy(text, what = "Copied") {
  try { await navigator.clipboard.writeText(text); toast(what); return true; }
  catch { sheet("Copy this by hand", [h("p", { class: "soft" }, "This browser didn't allow copying. Select the words below."), h("textarea", { rows: 10, readonly: true, "aria-label": "The words to copy" }, text)]); return false; }
}
// hands files over: to the share menu on a phone, as a download elsewhere -> true when they were saved or sent on, false when you closed the menu
async function give(files, again) {
  if (navigator.canShare?.({ files })) {
    try { await navigator.share({ files }); return true; }
    catch (e) {
      if (e.name === "AbortError") return false;
      if (e.name === "NotAllowedError" && !again) return new Promise((yes) => { let took = false; sheet("It's ready", (shut) => [h("p", {}, `${files.length > 1 ? `${files.length} files are` : `${files[0].name} is`} made. iPhone needs one more tap to save ${files.length > 1 ? "them" : "it"}.`), h("div", { class: "acts" }, h("button", { class: "main big", onclick: () => { took = true; shut(); yes(give(files, true)); } }, files.length > 1 ? "Save them" : "Save it"))], { done: () => { if (!took) yes(false); } }); });
    }
  }
  for (const f of files) { const a = h("a", { href: URL.createObjectURL(f), download: f.name }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); if (files.length > 1) await new Promise((k) => setTimeout(k, 250)); }
  toast(files.length > 1 ? `Saved ${files.length} files` : `Saved ${files[0].name}`); return true;
}
export const fileName = (n) => String(n).replace(/[\\/:*?"<>|\u0000-\u001f]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 120) || "File";
export const hand = (name, type, data) => give([data instanceof File ? data : new File([data], fileName(name), { type })]);
export const handAll = (files) => give(files);
let took; export function choose(accept, act, many) { const i = $("any"); i.accept = accept; i.multiple = !!many; i.onchange = () => { const f = [...i.files]; i.value = ""; if (f.length) took?.(f); }; took = act; i.click(); }      // one file button for every tool, outside the screens, so a refresh never closes it
let open = [];
export function sheet(title, kids, opts = {}) {
  const d = h("dialog", { class: "sheet" + (opts.wide ? " wide" : ""), "aria-label": title });
  const shut = () => { if (d.open) d.close(); };
  d.append(h("div", { class: "sheet-top" }, h("h2", { tabindex: "-1", autofocus: true }, title), h("button", { class: "x", "aria-label": "Close", onclick: shut }, "Close")), h("div", { class: "sheet-body" }, typeof kids === "function" ? kids(shut) : kids));
  d.addEventListener("click", (e) => { if (e.target === d) shut(); });
  d.addEventListener("close", () => { d.remove(); open = open.filter((x) => x !== d); opts.done?.(); });
  document.body.append(d); d.showModal(); open.push(d);
  if (!opts.focus) d.querySelector(".sheet-body").scrollTop = 0;
  return shut;
}
export const shutAll = () => open.slice().forEach((d) => d.close());
export const sure = (title, text, yes, act, danger = true) => sheet(title, (shut) => [h("p", {}, text), h("div", { class: "acts" }, h("button", { class: danger ? "danger" : "main", onclick: () => { shut(); act(); } }, yes), h("button", { onclick: shut }, "Keep it"))]);
export const btn = (label, onclick, cls = "", ic) => h("button", { class: cls, onclick, type: "button" }, ic && icon(ic), label);
export const link = (label, href, cls = "btn", more = {}) => h("a", { href, class: cls, ...more }, label);
export const field = (label, input, note) => h("label", { class: "field" }, h("span", {}, label), input, note && h("small", {}, note));
export const empty = (title, text, ...acts) => h("div", { class: "empty" }, h("h2", {}, title), h("p", {}, text), acts.length ? h("div", { class: "acts" }, acts) : null);
export function marked(text, words) {                // the words looked for, marked in the text
  const f = document.createDocumentFragment(), t = String(text), l = t.toLowerCase().length === t.length ? t.toLowerCase() : [...t].map((c) => c.toLowerCase().length === c.length ? c.toLowerCase() : c).join(""), w = words.filter(Boolean); let i = 0;
  while (w.length) {
    const hit = w.map((x) => [l.indexOf(x, i), x.length]).filter((x) => x[0] >= 0).sort((a, b) => a[0] - b[0] || b[1] - a[1])[0];
    if (!hit) break;
    f.append(t.slice(i, hit[0]), h("mark", {}, t.slice(hit[0], hit[0] + hit[1]))); i = hit[0] + hit[1];
  }
  f.append(t.slice(i)); return f;
}
export const say = (text) => { const s = window.speechSynthesis; if (!s) return toast("This browser can't read aloud"); if (s.speaking) { s.cancel(); return; } s.speak(Object.assign(new SpeechSynthesisUtterance(text), { lang: "en-US" })); };
