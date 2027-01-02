// Starts the page: the tabs, the reading line at the top, the file pickers, pasting and dropping.
import { $, h, icon, toast, shutAll, sheet, btn } from "./core.js?v=315f9fa0b3dd";
import * as db from "./db.js?v=315f9fa0b3dd";
import { S, LOOK, on, load, read, redo, leaveDemo, waiting, changed, catchUp, behind } from "./state.js?v=315f9fa0b3dd";
import { getReady, stop, isVideo, folderFile } from "./engine.js?v=315f9fa0b3dd";
import * as V from "./views.js?v=315f9fa0b3dd";
import { toolsView, toolView, fileView, usePicture } from "./tools.js?v=315f9fa0b3dd";
import * as M from "./more.js?v=315f9fa0b3dd";
import * as I from "./setup.js?v=315f9fa0b3dd";
import { papersView, addShots, fillFacts } from "./papers.js?v=315f9fa0b3dd";
import { timelineView } from "./timeline.js?v=315f9fa0b3dd";
import { startView } from "./start.js?v=315f9fa0b3dd";

const VERSION = "4.2.0";
const ROUTES = {
  today: [() => V.todayView(M), "Today"], chats: [V.chatsView, "Chats"], chat: [V.chatView, "Chat"], people: [V.peopleView, "People"], person: [V.personView, "Person"], plans: [V.plansView, "Plans"], papers: [papersView, "Papers"], timeline: [timelineView, "Timeline"], start: [() => startView(), "Front page"], insights: [V.insightsView, "Insights"], search: [V.searchView, "Search"],
  more: [M.moreView, "More"], connect: [M.connectView, "Connect"], tools: [toolsView, "Tools"], tool: [toolView, "Tool"], files: [M.filesView, "Files"], file: [fileView, "File"], settings: [M.settingsView, "Settings"], backup: [M.backupView, "Backup"], install: [I.installView, "Install"], guide: [M.guideView, "Guide"], check: [M.checkView, "Check"],
};
const HOME = { chat: "chats", person: "people", tool: "tools", file: "files" };
let here = "", locked = false, owed = false; const spot = {};
const where = () => { const [a, ...b] = location.hash.slice(1).split("/"); let x = b.join("/"); try { x = decodeURIComponent(x); } catch { /* as it is */ } return ROUTES[a] ? [a, x] : [!a && ROUTES[LOOK.get().start] ? LOOK.get().start : "today", ""]; };
function show(again) {
  if (locked) return; owed = false;
  const [name, x] = where(), key = name + "/" + x, y = again && key === here ? scrollY : spot[key] || 0, act = again && document.activeElement?.closest?.("#main") ? document.activeElement : null, mark = act && [act.tagName, act.getAttribute("aria-label") || act.textContent];
  if (!again && here && here !== key) { spot[here] = scrollY; if (name === "chat") { /* a search word carries over only from Search */ } }
  let node; try { node = ROUTES[name][0](x); } catch (e) { console.error(e); node = h("div", { class: "empty" }, h("h2", {}, "This screen hit a problem"), h("p", {}, e.message), h("div", { class: "acts" }, btn("Try again", () => show()), btn("Go to Today", () => { location.hash = "#today"; }))); }
  $("main").replaceChildren(node); document.title = `${ROUTES[name][1]}, OCR Plus`;
  const fresh = here !== key, first = !here; here = key; tabs(name);
  if (fresh) { if (!first) shutAll(); if (!["search"].includes(name)) $("main").focus({ preventScroll: true }); scrollTo(0, HOME[name] ? 0 : y); } else { scrollTo(0, y); if (mark) [...$("main").querySelectorAll(mark[0])].find((n) => (n.getAttribute("aria-label") || n.textContent) === mark[1])?.focus({ preventScroll: true }); }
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
on((what) => {
  banner(); if (what === "setup") { I.band(); if (where()[0] === "install") show(true); return; }
  if (what === "shut") return trouble(S.shut, "Reload", () => location.reload()); if (what === "busy") return; if (["last", "files", "papers"].includes(what)) V.freshSearch();
  if (["last", "files", "papers"].includes(what) && typing()) { owed = true; const [n] = where(); tabs(n); return; }      // news from behind the scenes waits until you are done typing
  show(true);
});
$("main").addEventListener("focusout", () => { if (owed) setTimeout(() => { if (owed && !typing()) show(true); }, 400); });
function trouble(text, label, act) { const t = $("trouble"); t.hidden = !text; t.replaceChildren(text || "", ...(label ? [" ", h("button", { type: "button", class: "plain", onclick: act }, label)] : [])); }

// ---------------------------------------------------------------- adding things
const lineShow = { line: (t) => { $("line").textContent = t; }, bar: (a, b) => { const p = $("bar"); if (b) { p.max = b; p.value = a; } else p.removeAttribute("value"); } };
const line = [];                                        // what was added while something else was still being read: it comes next, by itself
let up; const opened = new Promise((yes) => { up = yes; });      // nothing is added or put back before what was kept is here
const lineNames = () => { S.later = line.flatMap((x) => x.files.map((f) => f.name || "a picture")); };
async function add(files, words = "", more = false) {
  files = [...files].filter(Boolean); if (!files.length && !words) return;
  await opened; if (S.demo) leaveDemo();
  if (S.busy) { const p = new Promise((yes) => line.push({ files, words, yes })); lineNames(); toast(files.length > 1 ? `Those ${files.length} come next` : "That one comes next"); return p; }
  const lib = S.era; trouble(""); $("bar").removeAttribute("value"); $("enough").hidden = !(files.length > 1 || files.some(isVideo)); $("enough").disabled = false; $("line").textContent = "Starting";
  const voice = files.length && files.every((f) => f.asSound), paper = files.length && files.every((f) => /\.(pdf|docx)$/i.test(f.name || "") || f.asPaper);
  try {
    const r = await read(files, words, { ...lineShow, more }); V.freshSearch(); if (!r) return;
    const bad = S.problems.filter((p) => !p.same).length, twins = S.problems.filter((p) => p.same), same = twins.length;
    toast(r.kept ? `Read ${r.kept === 1 ? "1 file" : r.kept + " files"}${bad ? `, ${bad} not read` : ""}${same ? `, ${same} you already had` : ""}` : same && !bad ? same === 1 && twins[0].id ? "You already had that one" : "You already had those" : "Nothing could be read");
    if (line.length) return show(true);
    if ((voice || paper) && !r.kept && same === 1 && !bad && twins[0].id) location.hash = "#file/" + twins[0].id;
    else if ((voice || paper) && r.kept === 1) location.hash = "#file/" + S.files[0].id;
    else if (S.files[0]?.kind === "video" && r.kept === 1 && r.tried === 1) location.hash = "#file/" + S.files[0].id;
    else if (paper && r.kept) location.hash = "#papers";
    else if (!["today", "chats", "connect"].includes(where()[0])) location.hash = r.kept ? "#today" : "#files";
    show(true);
  } catch (e) {
    trouble(navigator.onLine === false && !S.ready ? "You're offline and the reader isn't saved on this phone yet. Connect once, then it works without a signal." : `The reader stopped: ${e?.message || e}. Reload the page and try again. What was read is kept.`, "Reload", () => location.reload());
  } finally { const n = lib === S.era ? line.shift() : line.splice(0).forEach((x) => x.yes()); lineNames(); if (n) add(n.files, n.words, true).finally(n.yes); }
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
addEventListener("visibilitychange", () => { if (!document.hidden && !locked && S.last && new Date().toDateString() !== day) { day = new Date().toDateString(); show(true); } });
// back from another tab or from sleep: take in what the other one changed
let soon; const look = () => { if (locked || document.hidden) return; clearTimeout(soon); soon = setTimeout(() => catchUp().catch(() => {}), 250); };
for (const e of ["visibilitychange", "pageshow", "focus"]) addEventListener(e, look); db.onMoved(look);

const errors = [], note = (x) => { errors.push(`${new Date().toISOString().slice(11, 19)} ${String(x?.stack || x?.message || x).slice(0, 300)}`); if (errors.length > 12) errors.shift(); };
addEventListener("error", (e) => note(e.error || e.message)); addEventListener("unhandledrejection", (e) => note(e.reason));
window.ocr = { S, version: VERSION, read: add, paste, show: lineShow, errors, get last() { return S.last; } };
M.applyLook();
async function begin() {
  locked = false; try { await load(); } catch (e) { return stuck(e); } up();
  $("nav").hidden = false; banner(); if (!handed()) show(); fillFacts().catch(() => {}); I.readyIcon(); I.finishInstall();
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
