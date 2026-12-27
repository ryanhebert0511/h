// Starts the page: the tabs, the reading line at the top, the file pickers, pasting and dropping.
import { $, h, icon, toast, shutAll, sheet, btn } from "./core.js?v=f948b7fcce08";
import * as db from "./db.js?v=f948b7fcce08";
import { S, LOOK, on, load, read, redo, leaveDemo, waiting, changed } from "./state.js?v=f948b7fcce08";
import { getReady, stop, isVideo, folderFile } from "./engine.js?v=f948b7fcce08";
import * as V from "./views.js?v=f948b7fcce08";
import { toolsView, toolView, fileView, usePicture } from "./tools.js?v=f948b7fcce08";
import * as M from "./more.js?v=f948b7fcce08";
import { papersView, addShots, fillFacts } from "./papers.js?v=f948b7fcce08";

const VERSION = "4.1.1";
const ROUTES = {
  today: [() => V.todayView(M), "Today"], chats: [V.chatsView, "Chats"], chat: [V.chatView, "Chat"], people: [V.peopleView, "People"], person: [V.personView, "Person"], plans: [V.plansView, "Plans"], papers: [papersView, "Papers"], insights: [V.insightsView, "Insights"], search: [V.searchView, "Search"],
  more: [M.moreView, "More"], connect: [M.connectView, "Connect"], tools: [toolsView, "Tools"], tool: [toolView, "Tool"], files: [M.filesView, "Files"], file: [fileView, "File"], settings: [M.settingsView, "Settings"], backup: [M.backupView, "Backup"], install: [M.installView, "Install"], guide: [M.guideView, "Guide"], check: [M.checkView, "Check"],
};
const HOME = { chat: "chats", person: "people", tool: "tools", file: "files" };
let here = "", locked = false; const spot = {};
const where = () => { const [a, ...b] = location.hash.slice(1).split("/"); let x = b.join("/"); try { x = decodeURIComponent(x); } catch { /* as it is */ } return ROUTES[a] ? [a, x] : [!a && ROUTES[LOOK.get().start] ? LOOK.get().start : "today", ""]; };
function show(again) {
  if (locked) return;
  const [name, x] = where(), key = name + "/" + x, y = again && key === here ? scrollY : spot[key] || 0, act = again && document.activeElement?.closest?.("#main") ? document.activeElement : null, mark = act && [act.tagName, act.getAttribute("aria-label") || act.textContent];
  if (!again && here && here !== key) { spot[here] = scrollY; if (name === "chat") { /* a search word carries over only from Search */ } }
  let node; try { node = ROUTES[name][0](x); } catch (e) { console.error(e); node = h("div", { class: "empty" }, h("h2", {}, "This screen hit a problem"), h("p", {}, e.message), h("div", { class: "acts" }, btn("Try again", () => show()), btn("Go to Today", () => { location.hash = "#today"; }))); }
  $("main").replaceChildren(node); document.title = `${ROUTES[name][1]}, OCR Plus`;
  const fresh = here !== key; here = key; tabs(name);
  if (fresh) { shutAll(); if (!["search"].includes(name)) $("main").focus({ preventScroll: true }); scrollTo(0, HOME[name] ? 0 : y); } else { scrollTo(0, y); if (mark) [...$("main").querySelectorAll(mark[0])].find((n) => (n.getAttribute("aria-label") || n.textContent) === mark[1])?.focus({ preventScroll: true }); }
}
function tabs(name) {
  const on_ = HOME[name] || name, n = S.last ? waiting().list.length : 0, a = (view, ic, label, cls = "", bubble = 0) => h("a", { href: "#" + view, class: cls, "aria-current": on_ === view ? "page" : null }, icon(ic), h("span", {}, label), bubble ? h("b", { "aria-label": `${bubble} waiting` }, String(bubble)) : null);
  const inMore = !["today", "chats", "people"].includes(on_);
  $("nav").replaceChildren(a("today", "slip", "Today", "", n), a("chats", "chat", "Chats"), h("button", { class: "add", type: "button", onclick: M.addSheet, "aria-label": "Add" }, icon("plus"), h("span", {}, "Add")), a("people", "people", "People"), h("a", { href: "#more", class: "phone", "aria-current": inMore ? "page" : null }, icon("more"), h("span", {}, "More")),
    ...[["plans", "cal", "Plans"], ["papers", "doc", "Papers"], ["insights", "chart", "Insights"], ["search", "search", "Search"], ["connect", "plug", "Connect"], ["tools", "cover", "Tools"], ["files", "zip", "Files"], ["install", "down", "Install"], ["backup", "lock", "Backup and passcode"], ["settings", "gear", "Settings"], ["guide", "book", "Guide"], ["check", "check", "Check that it works"]].map(([v, i, t]) => a(v, i, t, "side")));
  M.badge();
}
function banner() { $("demo").hidden = !S.demo; $("work").hidden = !(S.busy || S.adding); if (S.adding && !S.busy) { $("line").textContent = "Updating"; $("bar").removeAttribute("value"); $("enough").hidden = true; } }
on((what) => { banner(); if (what !== "busy") show(true); });

// ---------------------------------------------------------------- adding things
const lineShow = { line: (t) => { $("line").textContent = t; }, bar: (a, b) => { const p = $("bar"); if (b) { p.max = b; p.value = a; } else p.removeAttribute("value"); } };
async function add(files, words = "") {
  files = [...files].filter(Boolean); if (!files.length && !words) return;
  if (S.busy) return toast("Still reading the last ones");
  $("trouble").hidden = true; $("bar").removeAttribute("value"); $("enough").hidden = !(files.length > 1 || files.some(isVideo)); $("enough").disabled = false; $("line").textContent = "Starting";
  const voice = files.length && files.every((f) => f.asSound), paper = files.length && files.every((f) => /\.(pdf|docx)$/i.test(f.name || "") || f.asPaper);
  try {
    const r = await read(files, words, lineShow); V.freshSearch(); if (!r) return;
    const bad = S.problems.filter((p) => !p.same).length, same = S.problems.filter((p) => p.same).length;
    toast(r.kept ? `Read ${r.kept === 1 ? "1 file" : r.kept + " files"}${bad ? `, ${bad} not read` : ""}${same ? `, ${same} you already had` : ""}` : same && !bad ? "You already had those" : "Nothing could be read");
    if ((voice || paper) && r.kept === 1) location.hash = "#file/" + S.files[0].id;
    else if (S.files[0]?.kind === "video" && r.kept === 1 && r.tried === 1) location.hash = "#file/" + S.files[0].id;
    else if (paper && r.kept) location.hash = "#papers";
    else if (!["today", "chats", "connect"].includes(where()[0])) location.hash = r.kept ? "#today" : "#files";
    show(true);
  } catch (e) {
    $("trouble").hidden = false; $("trouble").textContent = navigator.onLine === false && !S.ready ? "You're offline and the reader isn't saved on this phone yet. Connect once, then it works without a signal." : `The reader stopped: ${e.message}. Reload the page and try again.`;
  }
}
const cast = (list, as) => [...list].map((f) => { f[as] = true; return f; });
for (const id of ["files", "sources"]) $(id).addEventListener("change", (e) => { const f = [...e.target.files]; e.target.value = ""; add(f); });
$("sound").addEventListener("change", (e) => { const f = [...e.target.files].map((x) => new File([x], x.name, { type: x.type.startsWith("audio/") ? x.type : "audio/mp4", lastModified: x.lastModified })); e.target.value = ""; add(cast(f, "asSound")); });
$("papers").addEventListener("change", (e) => { const f = [...e.target.files]; e.target.value = ""; add(cast(f, "asPaper")); });
$("pages").addEventListener("change", (e) => { const f = [...e.target.files]; e.target.value = ""; if (!f.length) return; addShots(f); location.hash.startsWith("#tool/scan") ? show(true) : (location.hash = "#tool/scan"); });
$("picture").addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; if (f) { usePicture(f); show(true); } });
$("backup").addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; if (f) M.restoreFile(f); });
if (M.canFolder) { const i = h("input", { type: "file", id: "folder", tabindex: "-1", webkitdirectory: true, multiple: true }); $("files").after(i); i.addEventListener("change", (e) => { const f = folderFile(e.target.files); e.target.value = ""; if (f) add([f]); else toast("There are no message files in that folder"); }); }
for (const id of ["files", "sources", "folder", "papers"]) $(id)?.addEventListener("click", () => { getReady().catch(() => {}); });
$("enough").onclick = (e) => { stop(); e.target.disabled = true; $("line").textContent = "Stopping after this one"; };
$("demoout").onclick = async () => { await leaveDemo(); toast("Cleared"); location.hash = "#today"; };
async function paste() {
  if (S.busy) return toast("Still reading the last ones"); let files = [], words = "";
  try { for (const [i, it] of (await navigator.clipboard.read()).entries()) { const kind = it.types.find((t) => t.startsWith("image/")); if (kind) files.push(new File([await it.getType(kind)], `Pasted screenshot ${i + 1}.${kind.slice(6)}`, { type: kind, lastModified: Date.now() })); else if (it.types.includes("text/plain")) words += (words ? "\n" : "") + await (await it.getType("text/plain")).text(); } }
  catch { return toast("Nothing came through. Copy a screenshot first, then tap the small Paste bubble that iPhone shows."); }
  if (!files.length && !words.trim()) return toast("There's no screenshot on the clipboard. Take one, tap Done, then Copy and Delete.");
  add(files, files.length ? "" : words);
}
document.addEventListener("paste", (e) => { if (/INPUT|TEXTAREA/.test(e.target.tagName)) return; const f = [...(e.clipboardData?.files || [])]; if (f.length) { e.preventDefault(); add(f); } });
let drags = 0; addEventListener("dragenter", (e) => { if (e.dataTransfer?.types.includes("Files")) { drags++; document.body.classList.add("drop"); } }); addEventListener("dragleave", () => { if (drags && !--drags) document.body.classList.remove("drop"); }); addEventListener("dragover", (e) => e.preventDefault());
addEventListener("drop", (e) => { e.preventDefault(); drags = 0; document.body.classList.remove("drop"); add([...(e.dataTransfer?.files || [])]); });
addEventListener("keydown", (e) => { if (e.metaKey || e.ctrlKey || e.altKey || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName) || document.querySelector("dialog[open]")) return; const k = { "/": "search", t: "today", c: "chats", p: "people", l: "plans", i: "insights", b: "papers" }[e.key]; if (k) { e.preventDefault(); location.hash = "#" + k; } else if (e.key === "a") { e.preventDefault(); M.addSheet(); } });

// ---------------------------------------------------------------- words or a screenshot handed over by a Shortcut
function handed() {
  const p = location.hash.slice(1);
  if (p === "paste") { history.replaceState(null, "", location.pathname + "#today"); show(); sheet("Read what you copied", (shut) => [btn("Paste", () => { shut(); paste(); }, "main big", "copy"), h("p", { class: "soft", style: "margin-top:0.7rem" }, "iPhone shows a small Paste bubble: tap it once more.")]); return true; }
  if (p === "add") { history.replaceState(null, "", location.pathname + "#today"); show(); M.addSheet(); return true; }
  const t = new URLSearchParams(p).get("text"); if (!t) return false;
  history.replaceState(null, "", location.pathname + "#today");          // the words don't stay in the address bar or the history
  show(); add([], t); return true;
}
addEventListener("hashchange", () => { if (!locked && !handed()) show(); });
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", M.applyLook);
addEventListener("visibilitychange", () => { if (!document.hidden && !locked && S.last && new Date().toDateString() !== day) { day = new Date().toDateString(); show(true); } }); let day = new Date().toDateString();

window.ocr = { S, version: VERSION, read: add, paste, show: lineShow, get last() { return S.last; } };
M.applyLook();
async function begin() { locked = false; await load(); banner(); if (!handed()) show(); fillFacts().catch(() => {}); if (S.cut) toast(S.cut === 1 ? "The page closed before one file was read. The rest is kept." : `The page closed before ${S.cut} files were read. The rest is kept.`, "Which?", () => { location.hash = "#files"; }); if (S.stale || S.last && S.last.result.version !== VERSION) redo(); }
const { locked: shut } = await db.start();
if (shut) { locked = true; $("nav").hidden = true; $("main").replaceChildren(M.lockedView(() => { $("nav").hidden = false; begin(); })); } else await begin();
if ("serviceWorker" in navigator) {
  const old = !!navigator.serviceWorker.controller; navigator.serviceWorker.register("sw.js").then((r) => { setInterval(() => r.update().catch(() => {}), 36e5); }).catch(() => {});
  navigator.serviceWorker.addEventListener("controllerchange", () => { if (old) toast("A newer version is ready", "Reload", () => location.reload()); });
}
