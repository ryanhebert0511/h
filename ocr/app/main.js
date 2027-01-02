// Starts the page: the tabs, the reading line at the top, the file pickers, pasting and dropping.
import { $, h, icon, toast, shutAll, sheet, btn } from "./core.js?v=9e84d16a818a";
import * as db from "./db.js?v=9e84d16a818a";
import { S, LOOK, on, load, read, redo, leaveDemo, waiting, changed, catchUp, behind, jotted } from "./state.js?v=9e84d16a818a";
import { getReady, stop, isVideo, folderFile, noRoom } from "./engine.js?v=9e84d16a818a";
import * as V from "./views.js?v=9e84d16a818a";
import { toolsView, toolView, fileView, usePicture, looking } from "./tools.js?v=9e84d16a818a";
import * as M from "./more.js?v=9e84d16a818a";
import * as I from "./setup.js?v=9e84d16a818a";
import { papersView, addShots, fillFacts } from "./papers.js?v=9e84d16a818a";
import { timelineView } from "./timeline.js?v=9e84d16a818a";
import { startView } from "./start.js?v=9e84d16a818a";

const VERSION = "4.2.1";
const ROUTES = {
  today: [() => V.todayView(M), "Today"], chats: [V.chatsView, "Chats"], chat: [V.chatView, "Chat"], people: [V.peopleView, "People"], person: [V.personView, "Person"], plans: [V.plansView, "Plans"], papers: [papersView, "Papers"], timeline: [timelineView, "Timeline"], start: [() => startView(), "Front page"], insights: [V.insightsView, "Insights"], search: [V.searchView, "Search"],
  more: [M.moreView, "More"], connect: [M.connectView, "Connect"], tools: [toolsView, "Tools"], tool: [toolView, "Tool"], files: [M.filesView, "Files"], file: [fileView, "File"], settings: [M.settingsView, "Settings"], backup: [M.backupView, "Backup"], install: [I.installView, "Install"], guide: [M.guideView, "Guide"], check: [M.checkView, "Check"],
};
const HOME = { chat: "chats", person: "people", tool: "tools", file: "files" };
let here = "", drawn = "", locked = false, owed = false; const spot = {};
const where = () => { const [a, ...b] = location.hash.slice(1).split("/"); let x = b.join("/"); try { x = decodeURIComponent(x); } catch { /* as it is */ } return ROUTES[a] ? [a, x] : [!a && ROUTES[LOOK.get().start] ? LOOK.get().start : "today", ""]; };
// Drawing a screen anew keeps what you had unfolded on it, a row you had slid sideways, and your place, also when lines came in above it.
const folds = () => { const n = {}; return [...$("main").querySelectorAll("details")].map((d) => { const t = (d.querySelector("summary")?.textContent || "").replace(/\d+/g, "#"); n[t] = (n[t] || 0) + 1; return [t + n[t], d]; }); }, slides = () => [...$("main").querySelectorAll(".chips")];
const LINES = "#main a[href], #main .msg, #main li, #main h2, #main tr", upper = () => { for (const n of document.querySelectorAll(LINES)) { const r = n.getBoundingClientRect(); if (r.top >= 0 && r.height) return [n, r.top]; } return null; };      // the first line you see
let put = -1; const roll = (f) => { f(); put = Math.round(scrollY); };      // where the page itself has scrolled to, so that isn't taken for your finger
function place(y, top) {
  roll(() => scrollTo(0, y)); const key = here, t0 = Date.now();
  if (top) { const [n, seen] = top, at = [...document.querySelectorAll(LINES)].filter((m) => m.tagName === n.tagName && m.textContent === n.textContent).map((m) => m.getBoundingClientRect().top - seen).sort((a, b) => Math.abs(a) - Math.abs(b))[0]; if (at) roll(() => scrollBy(0, at)); return; }
  const wait = () => { if (here !== key || touched > t0 || scrollY >= y - 1 || Date.now() - t0 > 3000) return; roll(() => scrollTo(0, y)); requestAnimationFrame(wait); }; if (key.startsWith("file/")) requestAnimationFrame(wait);      // a file's words come a moment after its screen
}
const sign = (id) => { const f = S.files.find((x) => x.id === id); return f ? JSON.stringify([{ ...f, text: 0 }, S.mine.papers?.[id], (S.last?.clips || []).filter((c) => c.from === id).length]) : ""; };      // all that a file's own screen shows
function show(again) {                                  // again: the same screen once more, after something you did on it, or "news" when something happened behind it
  if (locked) return; owed = false;
  const [name, x] = where(), key = name + "/" + x, same = again && key === here, y = same ? scrollY : spot[key] || 0, act = again && document.activeElement?.closest?.("#main") ? document.activeElement : null, mark = act && [act.tagName, act.getAttribute("aria-label") || act.textContent];
  const open = new Set(same ? folds().filter(([, d]) => d.open).map(([k]) => k) : []), slid = same ? slides().map((n) => n.scrollLeft) : [], top = same && again === "news" && y > 0 && name !== "file" ? upper() : null;
  if (!again && here && here !== key) { spot[here] = scrollY; if (name === "chat") { /* a search word carries over only from Search */ } }
  let node; try { node = ROUTES[name][0](x); } catch (e) { console.error(e); node = h("div", { class: "empty" }, h("h2", {}, "This screen hit a problem"), h("p", {}, e.message), h("div", { class: "acts" }, btn("Try again", () => show()), btn("Go to Today", () => { location.hash = "#today"; }))); }
  $("main").replaceChildren(node); document.title = `${ROUTES[name][1]}, OCR Plus`; drawn = name === "file" ? sign(x) : "";
  for (const [k, d] of folds()) if (open.has(k)) d.open = true; const rows = slides(); if (rows.length === slid.length) rows.forEach((n, i) => { if (slid[i]) n.scrollLeft = slid[i]; });
  const fresh = here !== key, first = !here; here = key; tabs(name);
  if (fresh) { if (!first) shutAll(); if (!["search"].includes(name)) $("main").focus({ preventScroll: true }); roll(() => scrollTo(0, HOME[name] ? 0 : y)); } else { place(y, top); if (mark) [...$("main").querySelectorAll(mark[0])].find((n) => (n.getAttribute("aria-label") || n.textContent) === mark[1])?.focus({ preventScroll: true }); }
}
function tabs(name) {
  const on_ = HOME[name] || name, n = S.last ? waiting().list.length : 0, a = (view, ic, label, cls = "", bubble = 0) => h("a", { href: "#" + view, class: cls, "aria-current": on_ === view ? "page" : null }, icon(ic), h("span", {}, label), bubble ? h("b", { "aria-label": `${bubble} waiting` }, String(bubble)) : null);
  const inMore = !["today", "chats", "people"].includes(on_);
  $("nav").replaceChildren(a("today", "slip", "Today", "", n), a("chats", "chat", "Chats"), h("button", { class: "add", type: "button", onclick: M.addSheet, "aria-label": "Add" }, icon("plus"), h("span", {}, "Add")), a("people", "people", "People"), h("a", { href: "#more", class: "phone", "aria-current": inMore ? "page" : null }, icon("more"), h("span", {}, "More")),
    ...[["plans", "cal", "Plans"], ["timeline", "clock", "Timeline"], ["papers", "doc", "Papers"], ["insights", "chart", "Insights"], ["search", "search", "Search"], ["connect", "plug", "Connect"], ["tools", "cover", "Tools"], ["files", "zip", "Files"], ["install", "down", "Install"], ["backup", "lock", "Backup and passcode"], ["settings", "gear", "Settings"], ["guide", "book", "Guide"], ["check", "check", "Check that it works"], ["start", "star", "Front page"]].map(([v, i, t]) => a(v, i, t, "side")));
  M.badge();
}
function banner() { $("demo").hidden = !S.demo; $("work").hidden = !(S.busy || S.adding); if (S.adding && !S.busy) { $("line").textContent = "Updating"; $("bar").removeAttribute("value"); $("enough").hidden = true; } }
const typing = () => { const a = document.activeElement; return !!a?.matches?.("#main textarea, #main input") && !/^(checkbox|radio|range|date|time|button|file)$/.test(a.type); };
const steady = (f) => { const was = $("main").getBoundingClientRect().top; f(); const by = $("main").getBoundingClientRect().top - was; if (by && scrollY > 0) roll(() => scrollBy(0, by)); };      // a line that comes or goes above the screen doesn't push what you're looking at
on((what) => {
  steady(banner); if (what === "setup") { steady(I.band); if (where()[0] === "install") show(true); return; }
  if (what === "shut") return trouble(S.shut, "Reload", () => location.reload()); if (what === "busy") return; if (what.startsWith("tool/")) return here === what && show(true); if (["last", "files", "papers"].includes(what)) V.freshSearch();
  ["last", "files", "papers"].includes(what) ? news() : show(true);
});
const alone = () => { const [a, x] = where(); return ["guide", "start", "install", "check"].includes(a) || a === "tool" && !["video", "voice", "paper"].includes(x) || a === "file" && !!drawn && sign(x) === drawn; };      // nothing on these screens comes from what is kept, or nothing of it changed: drawing them anew would only take your work or your place away
let touched = 0, down = false, rolled = 0, rolling, chosen = 0, menu = 0; const WHEEL = "select, input[type=date], input[type=time]"; const picked = () => { const s = getSelection(); return Date.now() - chosen < 60000 && !!s && !s.isCollapsed && $("main").contains(s.anchorNode); };      // words selected to be copied; a minute later they have been
const busy = () => typing() || picked() || Date.now() - menu < 60000;      // menu: when a list of choices or a date wheel was opened
const calm = () => { if (owed && !busy() && !down && Date.now() - rolled > 250) show("news"); }, lifted = () => { down = false; calm(); };
function news() {                                       // from behind the scenes: it waits until you are done typing, choosing, selecting or scrolling and your finger is off the screen, and a tool is left alone
  if (alone()) return tabs(where()[0]); owed = true; calm(); if (!owed) return;
  setTimeout(down ? lifted : calm, down ? 3000 : 400); if (busy()) setTimeout(calm, 60500); tabs(where()[0]);
}
addEventListener("scroll", () => { if (Math.abs(scrollY - put) < 2) return; put = -1; rolled = Date.now(); clearTimeout(rolling); rolling = setTimeout(calm, 400); }, { passive: true });
document.addEventListener("selectionchange", () => { chosen = Date.now(); if (owed) setTimeout(calm, 400); });
$("main").addEventListener("pointerdown", (e) => { touched = Date.now(); down = true; rolled = 0; if (e.target.closest?.(WHEEL)) menu = touched; }, { capture: true, passive: true }); $("main").addEventListener("keydown", (e) => { touched = Date.now(); if (e.target.matches?.(WHEEL)) menu = touched; }, true); addEventListener("wheel", () => { touched = Date.now(); }, { passive: true });
$("main").addEventListener("change", (e) => { if (e.target.tagName === "SELECT") menu = 0; if (owed) setTimeout(calm, 400); });
$("main").addEventListener("click", () => { down = false; setTimeout(lifted, 0); }, true); for (const e of ["pointerup", "pointercancel"]) addEventListener(e, () => { if (down) setTimeout(lifted, 400); }, true);      // the click of a tap comes after the finger is gone: what it was meant for has to be there still
$("main").addEventListener("focusout", (e) => { if (e.target.matches?.(WHEEL)) menu = 0; if (owed) setTimeout(calm, 400); });
function trouble(text, label, act) { const t = $("trouble"); steady(() => { t.hidden = !text; t.replaceChildren(text || "", ...(label ? [" ", h("button", { type: "button", class: "plain", onclick: act }, label)] : [])); }); }

// ---------------------------------------------------------------- adding things
const lineShow = { line: (t) => { $("line").textContent = t; }, bar: (a, b) => { const p = $("bar"); if (b) { p.max = b; p.value = a; } else p.removeAttribute("value"); } };
const line = [];                                        // what was added while something else was still being read: it comes next, by itself
let up; const opened = new Promise((yes) => { up = yes; });      // nothing is added or put back before what was kept is here
const lineNames = () => { S.later = line.flatMap((x) => x.files.map((f) => f.name || "a picture")); };
async function add(files, words = "", more = false, from = { hash: location.hash, at: Date.now() }) {
  files = [...files].filter(Boolean); if (!files.length && !words) return;
  await opened; if (S.demo) leaveDemo();
  if (S.busy) { const p = new Promise((yes) => line.push({ files, words, yes, from })); lineNames(); toast(files.length > 1 ? `Those ${files.length} come next` : "That one comes next"); return p; }
  const lib = S.era; trouble(""); $("bar").removeAttribute("value"); $("enough").hidden = !(files.length > 1 || files.some(isVideo)); $("enough").disabled = false; $("line").textContent = "Starting";
  const voice = files.length && files.every((f) => f.asSound), paper = files.length && files.every((f) => /\.(pdf|docx)$/i.test(f.name || "") || f.asPaper);
  try {
    const r = await read(files, words, { ...lineShow, more }); V.freshSearch(); if (!r) return;
    const bad = S.problems.filter((p) => !p.same).length, twins = S.problems.filter((p) => p.same), same = twins.length;
    const one = (voice || paper) && !r.kept && same === 1 && !bad ? twins[0].id : r.kept === 1 && (voice || paper || S.files[0]?.kind === "video" && r.tried === 1) ? S.files[0].id : "";
    const goes = one ? "#file/" + one : paper && r.kept ? "#papers" : ["today", "chats", "connect"].includes(where()[0]) ? "" : r.kept ? "#today" : "#files", stay = looking() || typing() || !!document.querySelector("dialog[open]") || location.hash !== from.hash || touched > from.at;      // you went on to something else while it was read, or a tool is still looking through a picture: nothing is pulled away, and the note leads there
    toast(r.kept ? `Read ${r.kept === 1 ? "1 file" : r.kept + " files"}${bad ? `, ${bad} not read` : ""}${same ? `, ${same} you already had` : ""}` : same && !bad ? same === 1 ? "You already had that one" : "You already had those" : "Nothing could be read", stay && goes && goes !== location.hash && "Show", () => { location.hash = goes; });
    if (stay || line.length) return news(); if (goes) location.hash = goes; show(true);
  } catch (e) {
    if (e?.signal) trouble(e.message, "Try again", () => add(files, words, more));
    else trouble(noRoom(e) ? "The phone ran out of memory for the reader. Close other tabs, then reload this page. What was read is kept." : `The reader stopped: ${e?.message || e}. Reload the page and try again. What was read is kept.`, "Reload", () => location.reload());
  } finally { const n = lib === S.era ? line.shift() : line.splice(0).forEach((x) => x.yes()); lineNames(); if (n) add(n.files, n.words, true, n.from).finally(n.yes); }
}
const cast = (list, as) => [...list].map((f) => { f[as] = true; return f; });
for (const id of ["files", "sources"]) $(id).addEventListener("change", (e) => { const f = [...e.target.files]; e.target.value = ""; add(f); });
$("sound").addEventListener("change", (e) => { const f = [...e.target.files].map((x) => new File([x], x.name, { type: x.type.startsWith("audio/") ? x.type : "audio/mp4", lastModified: x.lastModified })); e.target.value = ""; add(cast(f, "asSound")); });
$("papers").addEventListener("change", (e) => { const f = [...e.target.files]; e.target.value = ""; add(cast(f, "asPaper")); });
$("pages").addEventListener("change", (e) => { const f = [...e.target.files]; e.target.value = ""; if (!f.length) return; addShots(f); location.hash.startsWith("#tool/scan") ? show(true) : (location.hash = "#tool/scan"); });
$("picture").addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; if (f) { usePicture(f); show(true); } });
$("backup").addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; if (f) opened.then(() => M.restoreFile(f)); });
if (M.canFolder) { const i = h("input", { type: "file", id: "folder", tabindex: "-1", webkitdirectory: true, multiple: true }); $("files").after(i); i.addEventListener("change", (e) => { const f = folderFile(e.target.files); e.target.value = ""; if (f) add([f]); else toast("There are no message files in that folder"); }); }
for (const id of ["files", "sources", "folder", "papers"]) $(id)?.addEventListener("click", () => { getReady().catch(() => {}); });
$("enough").onclick = (e) => { stop(); const n = line.splice(0); lineNames(); n.forEach((x) => { x.files.forEach((f) => S.problems.push({ file: f.name || "a picture", why: "you stopped before this one" })); x.yes(); }); e.target.disabled = true; $("line").textContent = "Stopping after this one"; };
$("demoout").onclick = () => { leaveDemo(); toast("Cleared"); location.hash = "#today"; };
async function paste() {
  let files = [], words = "";
  try { for (const [i, it] of (await navigator.clipboard.read()).entries()) { const kind = it.types.find((t) => t.startsWith("image/")); if (kind) files.push(new File([await it.getType(kind)], `Pasted screenshot ${i + 1}.${kind.slice(6)}`, { type: kind, lastModified: Date.now() })); else if (it.types.includes("text/plain")) words += (words ? "\n" : "") + await (await it.getType("text/plain")).text(); } }
  catch { return toast("Nothing came through. Copy a screenshot first, then tap the small Paste bubble that iPhone shows."); }
  if (!files.length && !words.trim()) return toast("There's no screenshot on the clipboard. Take one, tap Done, then Copy and Delete.");
  add(files, files.length ? "" : words);
}
document.addEventListener("paste", (e) => { if (/INPUT|TEXTAREA/.test(e.target.tagName)) return; const f = [...(e.clipboardData?.files || [])]; if (f.length) { e.preventDefault(); add(f); } });
let drags = 0; addEventListener("dragenter", (e) => { if (e.dataTransfer?.types.includes("Files")) { drags++; document.body.classList.add("drop"); } }); addEventListener("dragleave", () => { if (drags && !--drags) document.body.classList.remove("drop"); }); addEventListener("dragover", (e) => e.preventDefault());
addEventListener("drop", (e) => { e.preventDefault(); drags = 0; document.body.classList.remove("drop"); add([...(e.dataTransfer?.files || [])]); });
addEventListener("keydown", (e) => { if (e.metaKey || e.ctrlKey || e.altKey || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName) || document.querySelector("dialog[open]")) return; const k = { "/": "search", t: "today", c: "chats", p: "people", l: "plans", i: "insights", b: "papers", d: "timeline" }[e.key]; if (k) { e.preventDefault(); location.hash = "#" + k; } else if (e.key === "a") { e.preventDefault(); M.addSheet(); } });

// ---------------------------------------------------------------- words or a screenshot handed over by a Shortcut
const back = location.search.match(/^\?(installed\/[\w./-]{1,40})/); if (back) history.replaceState(null, "", location.pathname + "#" + back[1]);      // a-Shell writes a # as %23 when it opens a page, so its result comes behind a question mark
function handed() {
  const p = location.hash.slice(1);
  if (p === "paste") { history.replaceState(null, "", location.pathname + "#today"); show(); sheet("Read what you copied", (shut) => [btn("Paste", () => { shut(); paste(); }, "main big", "copy"), h("p", { class: "soft", style: "margin-top:0.7rem" }, "iPhone shows a small Paste bubble: tap it once more.")]); return true; }
  if (p.startsWith("installed/")) { history.replaceState(null, "", location.pathname + "#install"); I.cameBack(p.slice(10)); show(); return true; }      // a-Shell is done and brings the result
  if (p === "today/ready") { history.replaceState(null, "", location.pathname + "#today"); I.fromSafari(); show(); return true; }      // opened from an icon that was made after the tools were installed
  if (p === "go") { history.replaceState(null, "", location.pathname + "#install"); show(); I.start(); return true; }
  if (p === "add") { history.replaceState(null, "", location.pathname + "#today"); show(); M.addSheet(); return true; }
  const t = new URLSearchParams(p).get("text"); if (!t) return false;
  history.replaceState(null, "", location.pathname + "#today");          // the words don't stay in the address bar or the history
  show(); add([], t); return true;
}
addEventListener("hashchange", () => { if (!locked && !handed()) show(); });
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", M.applyLook);
let day = new Date().toDateString();
addEventListener("visibilitychange", () => { if (!document.hidden && !locked && S.last && new Date().toDateString() !== day) { day = new Date().toDateString(); news(); } });
// back from another tab or from sleep: take in what the other one changed
let soon; const look = () => { if (locked || document.hidden) return; clearTimeout(soon); soon = setTimeout(() => catchUp().catch(() => {}), 250); };
for (const e of ["visibilitychange", "pageshow", "focus"]) addEventListener(e, look); db.onMoved(look);
for (const e of ["visibilitychange", "pagehide"]) addEventListener(e, jotted);

const errors = [], note = (x) => { errors.push(`${new Date().toISOString().slice(11, 19)} ${String(x?.stack || x?.message || x).slice(0, 300)}`); if (errors.length > 12) errors.shift(); };
addEventListener("error", (e) => note(e.error || e.message)); addEventListener("unhandledrejection", (e) => note(e.reason));
window.ocr = { S, version: VERSION, read: add, paste, show: lineShow, errors, get last() { return S.last; } };
M.applyLook();
async function begin() {
  locked = false; try { await load(); } catch (e) { return stuck(e); } up();
  $("nav").hidden = false; banner(); if (!handed()) show(); fillFacts().catch(() => {}); I.readyIcon(); I.finishInstall();
  try { if (sessionStorage.getItem("ocrplus.erased")) { sessionStorage.removeItem("ocrplus.erased"); toast("Erased"); } } catch { /* nothing to say */ }
  if (S.cut) { toast(S.cut === 1 ? "The page closed before one file was read. The rest is kept." : `The page closed before ${S.cut} files were read. The rest is kept.`, "Which?", () => { location.hash = "#files"; }); S.cut = 0; }
  if (S.stale || behind() || S.last && S.last.result.version !== VERSION) redo();
}
// the phone's storage is there but won't open: nothing is shown as empty, and nothing is written over
function stuck(e) { locked = true; $("nav").hidden = true; note(e); $("main").replaceChildren(h("div", { id: "stuck" }, h("div", { class: "head" }, h("div", {}, h("h1", {}, "This phone's storage didn't open"), h("p", {}, "What you kept is most likely fine: iPhone sometimes needs the page opened again."))), h("div", { class: "acts grow" }, btn("Reload the page", () => location.reload(), "main big"), btn("Go on without it", () => { db.without(); begin(); })), h("p", { class: "soft", style: "margin-top:0.8rem" }, "Going on without it shows an empty page and keeps nothing. If reloading doesn't help, close the tab or the app fully, or restart the iPhone."), h("p", { class: "soft" }, "The phone said: " + (e?.message || e)))); }
const slowly = setTimeout(() => { if (!here && !locked) $("main").replaceChildren(h("p", { class: "soft", role: "status" }, "Opening what you kept")); }, 1500);
const { locked: shut, shut: why } = await db.start(); clearTimeout(slowly);
if (why) stuck(why); else if (shut) { locked = true; $("nav").hidden = true; $("main").replaceChildren(M.lockedView(begin)); } else await begin();
if ("serviceWorker" in navigator) {
  const old = !!navigator.serviceWorker.controller; navigator.serviceWorker.register("sw.js").then((r) => { setInterval(() => r.update().catch(() => {}), 36e5); }).catch(() => {});
  navigator.serviceWorker.addEventListener("controllerchange", () => { if (old) toast("A newer version is ready", "Reload", () => location.reload()); });
}
