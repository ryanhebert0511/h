// Puts everything on the phone: the three tools in a-Shell, the icon, and the readers for use with no signal. One tap starts it; the page does the rest by itself.
import { $, h, icon, toast, sheet, btn, link, copy, size, local, when, plural, stayOn } from "./core.js?v=315f9fa0b3dd";
import * as db from "./db.js?v=315f9fa0b3dd";
import { S, changed } from "./state.js?v=315f9fa0b3dd";
import { getReady, python, wordsIn } from "./engine.js?v=315f9fa0b3dd";
import { sha256 } from "./sha.js?v=315f9fa0b3dd";
import { top } from "./views.js?v=315f9fa0b3dd";

const page = () => new URL("./", document.baseURI).href, rest = (ms) => new Promise((k) => setTimeout(k, ms));
const LIVE = "https://ryanhebert0511.github.io/h/ocr/", from = () => /^https:\/\/[^/]+\.github\.io\//.test(page()) ? page() : LIVE;
export const shell = (line) => "ashell:" + [...new TextEncoder().encode(line)].map((b) => "%" + b.toString(16).toUpperCase().padStart(2, "0")).join("");     // every letter as a code: a-Shell logs a link it is started by as format text, where a plain "%20s" makes it crash
export const allLine = () => `curl -fsSL ${from()}all.sh | sh`, appLine = () => `curl -fsSL ${from()}all-app.sh | sh`, oneLine = () => `curl -fsSL ${from()}install.sh | sh`;
export const home = () => navigator.standalone === true || matchMedia("(display-mode: standalone)").matches;
export const phone = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || navigator.maxTouchPoints > 1;
const STORE = "https://apps.apple.com/app/id1543537943", out = { target: "_blank", rel: "noopener" };

const KEY = "ocrplus.setup";                            // how far the install is, on this phone, in this browser or in the app of the icon
export const setup = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
const note = (v) => { try { localStorage.setItem(KEY, JSON.stringify({ ...setup(), ...v })); } catch { /* private window */ } };

// ---------------------------------------------------------------- the readers: every big file, checked against its fingerprint
const P = { on: false, got: 0, all: 0, why: "", stop: null };
const list = async () => (await fetch("parts.json?v=315f9fa0b3dd")).json();
const can = (...b) => { try { return WebAssembly.validate(new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0, 1, 5, 1, 96, 0, 1, 123, 3, 2, 1, 0, 10, ...b])); } catch { return false; } };
const CORE = () => can(15, 1, 13, 0, 65, 1, 253, 15, 65, 2, 253, 15, 253, 128, 2, 11) ? "core-relaxedsimd-lstm" : can(10, 1, 8, 0, 65, 0, 253, 15, 253, 98, 11) ? "core-simd-lstm" : "core-lstm";      // the one of its three forms this phone will ask for
const shown = () => new Promise((yes) => { if (!document.hidden) return yes(); const f = () => { if (!document.hidden) { document.removeEventListener("visibilitychange", f); yes(); } }; document.addEventListener("visibilitychange", f); });
export const tell = () => document.querySelectorAll("[data-parts]").forEach((n) => { const p = n.querySelector("progress"), s = n.querySelector("span"); if (p) { p.hidden = !P.on; if (P.all) { p.max = P.all; p.value = P.got; } } if (s) s.textContent = P.on ? `${n.dataset.parts}${size(P.got)} of ${size(P.all || 9e7)}` : P.why; });
async function parts(signal) {
  const { parts: all, lib } = await list(), core = CORE(), want = Object.entries(all).filter(([f]) => !f.includes("tesseract-core") || f.includes(core)), c = await caches.open("ocrplus-lib-" + lib);
  P.all = want.reduce((n, [, x]) => n + x[0], 0); P.got = 0; tell();
  for (const [f, [bytes, sum]] of want) {
    const key = new URL(f, document.baseURI).href, had = await c.match(key), before = P.got;
    if (!had || await sha256(await had.blob()) !== sum) for (let go = 1; ; go++) {
      await shown(); while (S.busy) await rest(500);      // it waits while the page is out of sight, and while something is being read
      try {
        const r = await fetch(`${f}?part=${sum.slice(0, 12)}${go > 1 ? "." + go : ""}`, { signal, cache: go > 1 ? "reload" : "default" }); if (!r.ok) throw new Error(`the site answered ${r.status}`);
        const bits = [], read = r.body?.getReader(); if (read) for (let x; !(x = await read.read()).done;) { bits.push(x.value); P.got += x.value.length; tell(); } else bits.push(await r.arrayBuffer());
        const b = new Blob(bits, { type: r.headers.get("content-type") || "application/octet-stream" }); if (await sha256(b) !== sum) throw new Error("a part arrived broken");
        await c.put(key, new Response(b, { headers: { "content-type": b.type, "content-length": String(b.size) } })); break;
      } catch (e) { P.got = before; tell(); if (signal.aborted) throw e; if (db.full(e)) throw new Error("there is no room left on this phone"); if (go === 7) throw new Error(navigator.onLine === false ? "there is no signal" : e.message); await rest(Math.min(20000, 700 * 2 ** go)); }
    }
    P.got = before + bytes; tell();
  }
  return [want.length, lib];
}
export async function readsLetters() {                 // the quickest honest test: a line drawn here, read by the reader
  await getReady(); S.ready ||= await python("ready"); const c = document.createElement("canvas"); c.width = 620; c.height = 120; const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, 620, 120); g.fillStyle = "#111"; g.font = "44px Arial, sans-serif"; g.fillText("Dinner Friday at seven", 24, 76);
  const w = (await wordsIn(c, 620, 120, "6")).flat().map((x) => x.text).join(" "); c.width = 0; if (!/dinner friday at seven/i.test(w)) throw new Error("it read: " + (w || "nothing")); return w;
}
let running;
export const getParts = () => running ??= (async () => {
  const a = new AbortController(), sleep = stayOn(); Object.assign(P, { on: true, why: "", stop: () => a.abort() }); changed("setup");
  try {
    if (!window.caches) throw new Error("this browser keeps nothing for later");
    const [n, lib] = await parts(a.signal); await readsLetters(); const safe = await navigator.storage?.persist?.().catch(() => false);
    note({ parts: lib, n, tested: local(), safe: !!safe, later: "" }); toast(home() ? "Everything is installed. It works with no signal now." : "The readers are on this phone. It works with no signal now."); return true;
  } catch (e) { P.why = a.signal.aborted ? "" : "Stopped: " + e.message + ". What came is kept, so the next try goes on from there."; if (a.signal.aborted) note({ later: local() }); return false; }
  finally { sleep(); P.on = false; running = undefined; changed("setup"); tell(); }
})();
const there = async () => { const s = setup(); if (!s.parts || !window.caches) return false; try { return (await list()).lib === s.parts && await caches.has("ocrplus-lib-" + s.parts); } catch { return false; } };
export async function finishInstall() {                // opened from the icon: whatever is still missing comes by itself
  if (!home() || !window.caches || P.on) return; const s = setup();
  if (s.later && Date.now() - new Date(s.later) < 20 * 36e5 || navigator.onLine === false || await there()) return;
  await rest(1200); getParts();
}
export function band() {                               // the thin line at the top while it comes in
  const b = $("setup"); b.hidden = !P.on; if (b.hidden) return; if (!b.children.length) b.append(h("progress"), h("span"), btn("Later", () => P.stop?.()));
  b.dataset.parts = "Finishing the install, "; tell();
}

// ---------------------------------------------------------------- the tools in a-Shell
export const readyIcon = () => { const l = document.querySelector('link[rel="manifest"]'); if (l && !home() && setup().tools === 3) l.href = "ready.webmanifest"; };      // an icon made from now on starts at #today/ready, so the app of the icon knows that the tools are there
export const fromSafari = () => { if (home() && !setup().tools) note({ tools: 3, v: "", at: local() }); };
export function cameBack(x) {                          // a-Shell opens the page again with ?installed/3/4.2.0
  const [n, v] = x.split("/"), k = /^[1-9]$/.test(n) ? Math.min(3, +n) : 0; if (!k) return;
  note({ tools: k, v: /^[\d.]{1,12}$/.test(v || "") ? v : "", at: local(), sent: "" }); toast(k === 3 ? "All three tools are installed and tested" : `${k} of 3 installed. a-Shell says why.`); readyIcon(); if (!home() && phone() && k === 3) setTimeout(iconGuide, 900);
}
const opening = () => {
  let went = false; const hint = (hidden) => { const n = $("nothing"); if (n) n.hidden = hidden; }, left = () => { if (document.hidden) { went = true; hint(true); } };
  note({ sent: local() }); document.addEventListener("visibilitychange", left); setTimeout(() => changed("setup"), 600); setTimeout(() => { if (!went) hint(false); }, 4500); setTimeout(() => document.removeEventListener("visibilitychange", left), 3e5);
};
export const start = () => { opening(); location.href = shell(home() ? appLine() : allLine()); };

// ---------------------------------------------------------------- the icon: Apple keeps these taps for your own finger. The note stays on top of the page while Safari's own menus open below it
const STEPS = () => {                                    // [what the button looks like, where it is, the same in one sentence]
  const ua = navigator.userAgent, other = /CriOS|FxiOS|EdgiOS|DuckDuckGo/.test(ua), old = !other && (+(ua.match(/Version\/(\d+)/) || [])[1] || 27) < 26, round = (i) => h("span", { class: "hc disc" }, icon(i)), row = (i, t) => h("span", { class: "hc" }, icon(i), t);
  return [...(other || old ? [[round("share"), other ? "in the address bar" : "in the bar below", "Tap the Share button, the square with an arrow."]] : [[round("lines"), "below, left end of the address bar", "Tap the lines at the left end of the address bar."], [row("share", "Share"), "top of that menu", "Tap Share."]]),
    old ? [round("chev"), "scroll down the list", "Scroll down the list."] : [round("chev"), "View More, on the right", "Tap View More, on the right."], [row("addbox", "Add to Home Screen"), "", "Tap Add to Home Screen."], [h("span", { class: "hc pill" }, "Add"), "at the top right", "Tap Add, at the top right."]];
};
export function iconGuide() {
  if (home()) return toast("You're using it from the icon now"); $("howto")?.remove(); $("iconarrow")?.remove();
  const steps = STEPS(), shut = () => { card.remove(); arrow.remove(); removeEventListener("hashchange", shut); }, arrow = h("div", { id: "iconarrow", class: steps.length < 5 ? "middle" : null, "aria-hidden": "true" }, h("b", {}, "1"), icon("arrow"));
  const card = h("section", { id: "howto", role: "region", "aria-labelledby": "howtoh", tabindex: "-1" }, h("div", { class: "hhead" }, h("h2", { id: "howtoh" }, "Put the icon on your Home Screen"), btn("Close", shut, "plain")),
    h("ol", { class: "steps", id: "iconsteps" }, steps.map(([pic, where, said]) => h("li", {}, h("span", { class: "vh" }, said), h("span", { "aria-hidden": "true" }, pic, where)))), h("p", { class: "soft" }, "Then open OCR Plus from its icon. ", steps.length === 5 && "A Share button instead of the lines? Tap it, then 3. ", "No Add to Home Screen? It's under Edit Actions."));
  document.body.append(card, arrow); addEventListener("hashchange", shut); card.focus({ preventScroll: true });
}

// ---------------------------------------------------------------- the screen
const CMDS = [["ocrplus", "Reads the screenshots in a-Shell, ocrplus, shots"], ["ocrplus --photos", "Reads the screenshots in Photos. When the iPhone asks, tap Select Photos (Limit Access on iOS 26) and pick them"], ["ocrplus --waiting", "Only who is waiting on you"], ["ocrplus connect", "What Messages, Messenger and Dating have handed over"], ["ocrplus --remind 3", "Who has waited 3 days or more, with a calendar reminder"], ["ocrplus --timeline", "One timeline a person across every app"], ["ocrplus --doctor", "What this phone can do"], ["ocrplus --selftest", "Runs its own test"], ["ocrplus --list", "Every feature, numbered"], ["ocrplus --update", "Gets the newest version"], ["mytools report", "The result of the last install of all three"]];
const step = (state, title, text, ...more) => h("li", { class: state }, h("span", { class: "mark" }, icon(state === "ok" ? "check" : state === "on" ? "clock" : "down")), h("div", {}, h("h2", {}, title), h("p", {}, text), more));
export function installView() {
  const s = setup(), mine = home(), recent = s.sent && Date.now() - new Date(s.sent) < 30 * 6e4, all = s.tools === 3;
  const tools = step(all && !recent ? "ok" : recent ? "on" : "", "Three tools in a-Shell", recent ? mine ? `Sent to a-Shell, ${when(s.sent)}. It worked if a-Shell says 3 of 3 installed and tested.` : `Sent to a-Shell, ${when(s.sent)}. It comes back here when it's done.` : s.tools ? `${s.tools} of 3 installed and tested, ${when(s.at)}.${s.v ? ` OCR Plus ${s.v}.` : ""}${all ? "" : " a-Shell says why. Tap the button to try again."}` : "OCR Plus as a typed command, the picture reader ictrl-ocr and the key keeper claudekey.");
  const face = step(mine ? "ok" : "", "The icon on your Home Screen", mine ? "You opened it from there. What it keeps is safe from Safari's weekly cleaning." : "Apple wants these taps from your own finger. A note shows where.", !mine && h("div", { class: "acts" }, btn("Show me where", iconGuide, all ? "main" : "")));
  const line = h("div", { class: "coming", data: { parts: "" } }, h("progress", { hidden: !P.on }), h("span", { role: "status" }, P.why));
  const readers = step(s.parts && !P.on ? "ok" : P.on ? "on" : "", "The readers, for use with no signal", s.parts && !P.on ? `${plural(s.n || 0, "part")} checked and tested, ${when(s.tested)}.` : mine ? "Letters, video, PDF and speech, about 90 MB. They come by themselves." : "The app of the icon gets these by itself the first time you open it, about 90 MB.", line, h("div", { class: "acts" }, P.on ? btn("Stop", () => P.stop?.()) : btn(s.parts ? "Check them again" : mine ? "Get them now" : "Get them in this browser too", getParts)));
  setTimeout(tell, 0);
  return h("div", { id: "installer" }, top("Install", mine ? "The app is on your Home Screen. One tap adds the tools." : "One tap for the tools, then the icon. The rest happens by itself."),
    h("div", { class: "box", id: "one" }, link(all ? "Update everything" : "Install everything", shell(mine ? appLine() : allLine()), "btn main big", { id: "allshell", onclick: opening }),
      h("p", { class: "soft", style: "margin-top:0.7rem" }, mine ? "iPhone asks if a-Shell may open. Tap Open. When it says 3 of 3 installed and tested, come back here." : "iPhone asks if a-Shell may open. Tap Open. It installs and tests all three, then opens this page again with the result."),
      h("p", { id: "nothing", hidden: true }, "Did Safari say the address is invalid, or did nothing open? Then a-Shell isn't on this phone yet. ", link("Get a-Shell mini free on the App Store", STORE, "", out), ", open it once, and tap the button again. It is about 550 MB; the full a-Shell works too, at four times the size."),
      h("ol", { class: "todo" }, mine ? [face, readers, tools] : [tools, face, readers])),
    h("details", { class: "more" }, h("summary", {}, "Only a part of it, or by hand"), h("p", {}, "Paste a line into a-Shell and press return. Both can be used again any time to update."),
      h("p", { style: "margin-top:0.8rem" }, h("b", {}, "One link that starts it")), h("p", {}, h("code", {}, from() + "#go")), h("p", { class: "soft" }, "Open it on any iPhone with a-Shell and it asks to begin. Nothing else to tap on the page."), h("div", { class: "acts" }, btn("Copy the link", () => copy(from() + "#go"), "", "copy")),
      h("p", { style: "margin-top:0.8rem" }, h("b", {}, "All three tools")), h("p", {}, h("code", {}, allLine())), h("div", { class: "acts" }, btn("Copy the line", () => copy(allLine()), "", "copy")),
      h("p", { style: "margin-top:0.8rem" }, h("b", {}, "Only OCR Plus")), h("p", {}, h("code", {}, oneLine())), h("div", { class: "acts" }, link("Install OCR Plus", shell(oneLine()), "btn", { id: "ashell" }), btn("Copy the line", () => copy(oneLine()), "", "copy")), h("p", { class: "soft", style: "margin-top:0.6rem" }, link("More about the three tools", "https://ryanhebert0511.github.io/h/", "", out))),
    h("section", {}, h("h2", {}, "Commands you can tap"), h("p", { class: "soft", style: "margin-bottom:0.6rem" }, "Each one opens a-Shell and runs there."), h("ul", { class: "rows" }, CMDS.map(([c, d]) => h("li", {}, h("a", { class: "row two", href: shell(c) }, h("div", {}, h("code", {}, c), h("p", { style: "margin-top:0.2rem" }, d)), ""))))),
    h("details", { class: "more" }, h("summary", {}, "Remove it"), h("p", {}, "Website: Erase everything under Backup and passcode, then delete the icon. a-Shell: in Files, On My iPhone, a-Shell or a-Shell mini, delete the folder ocrplus and, in the folder bin, the file ocrplus.")));
}
