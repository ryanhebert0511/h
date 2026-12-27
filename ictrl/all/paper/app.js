// Which screen is showing, and what is around it.
import { $, el, icon, letGo, newScreen, sorry, toast } from "./core.js";
import { S, load, readMany } from "./model.js";
import { cloud, begin } from "./cloud.js";
export const TOOLS = [["home", "desk", "Desk", ""], ["chats", "chats", "Chats", "Screenshots joined into one conversation"], ["receipts", "receipts", "Receipts", "What you spent, by month and store"], ["dates", "dates", "Dates", "What is due, with reminders"], ["blackout", "black", "Black out", "Cover private details before you share"], ["compare", "compare", "Compare", "What changed between two letters"], ["forms", "forms", "Forms", "Questions, answers and blanks"], ["evidence", "evidence", "Evidence", "Untouched originals in a sealed log"], ["search", "find", "Search", "By word, person, date or kind"], ["tool", "tool", "a-Shell commands", "All 212 things the phone tool does"], ["install", "install", "Install", "One tap sets up a-Shell"], ["options", "options", "Options", "Look, storage and backup"], ["help", "help", "Help and test", "How it works, and a test of itself"]];
const VIEWS = { home: "home", page: "page", chats: "chats", receipts: "money", dates: "dates", blackout: "blackout", compare: "compare", forms: "money", evidence: "evidence", search: "search", tool: "phone", install: "phone", options: "about", help: "about", selftest: "about", tools: "about" };
export const go = (hash) => { if (location.hash === "#" + hash) show(); else location.hash = hash; };
let turn = 0;
export async function show() {
  const my = ++turn, [, name, id = ""] = (location.hash.slice(1) || "home").match(/^(.*?)(?:--(.*))?$/s), view = VIEWS[name] ? name : "home"; for (const d of document.querySelectorAll("dialog")) if (!d.dataset.keep) { d.dispatchEvent(new Event("cancel")); }
  try { const mod = await import(`./view-${VIEWS[view]}.js`); if (my !== turn) return; newScreen(); let what = id; try { what = decodeURIComponent(id); } catch { /* as it stands */ } const body = await mod[view](what); if (my !== turn) return; const old = $("#main"); old.replaceChildren(el("div", { class: "view", data: { view } }, body)); letGo(); const t = $("h1", old)?.textContent; document.title = view === "home" || !t ? "Paper Desk" : `${t} | Paper Desk`; mark(view); if (id !== last.id || view !== last.view) { scrollTo(0, 0); if (last.view && document.activeElement !== $("#q")) old.focus({ preventScroll: true }); } last = { view, id }; } catch (e) { const { torn, mend } = await import("./start.js"); if (torn(e) && !$("dialog") && await mend()) return; sorry(e); if (!last.view) $("#main").replaceChildren(el("h1", {}, "This page didn't load"), el("p", {}, e.message), el("button", { class: "btn main", onclick: () => location.reload() }, "Load it again")); }
}
let last = { view: "", id: "" };
const near = { page: "search", selftest: "help", tools: "tools" };
function mark(view) { for (const a of document.querySelectorAll("#tabs a, #rail a")) { const v = a.getAttribute("href").slice(1), on = v === view || v === near[view] || (a.closest("#tabs") && v === "tools" && !["home", "search", "dates", "page"].includes(view)); if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); } if (view !== "search") $("#q").value = ""; }
export function look() { const r = document.documentElement; if (S.opt.theme) r.dataset.theme = S.opt.theme; else if (!cloud.inClaude) delete r.dataset.theme; r.style.setProperty("--size", (S.opt.size || "100") + "%"); }
export function choose({ many = true, camera = false, accept = "image/*,application/pdf,.pdf,.heic,.heif,.txt" } = {}) { return new Promise((yes) => { const i = el("input", { type: "file", accept, multiple: many, ...(camera ? { capture: "environment" } : {}), style: { position: "fixed", left: "-999px" }, id: "picker" }); $("#picker")?.remove(); document.body.append(i); i.addEventListener("change", () => { const f = [...i.files]; i.remove(); yes(f); }); i.addEventListener("cancel", () => { i.remove(); yes([]); }); i.click(); }); }
export async function take(files, more) { const docs = await readMany(files, more); if (docs.length === 1) go(`page--${docs[0].id}`); else if (docs.length) { toast(`${docs.length} pages are on your desk`); go("home"); show(); } return docs; }

function frame() {
  $("#tabs").replaceChildren(...[["home", "desk", "Desk"], ["search", "find", "Search"], null, ["dates", "dates", "Dates"], ["tools", "more", "All tools"]].map((x) => x ? el("a", { href: "#" + x[0] }, icon(x[1]), x[2]) : el("button", { type: "button", onclick: async () => { const f = await choose(); if (f.length) take(f).catch(sorry); } }, icon("read"), "Read")));
  $("#rail").replaceChildren(...TOOLS.map(([v, i, t]) => el("a", { href: "#" + v }, icon(i), t)));
  const q = $("#q"); $("#find").addEventListener("submit", (e) => { e.preventDefault(); q.blur(); }); let wait; q.addEventListener("input", () => { clearTimeout(wait); wait = setTimeout(async () => { const { setQuery } = await import("./view-search.js"); setQuery(q.value); if (!location.hash.startsWith("#search")) go("search"); else show(); }, 180); });
  addEventListener("hashchange", show); addEventListener("dragover", (e) => { if (e.dataTransfer?.types.includes("Files")) { e.preventDefault(); $(".pad")?.classList.add("over"); } }); addEventListener("dragleave", (e) => { if (!e.relatedTarget) $(".pad")?.classList.remove("over"); }); addEventListener("drop", (e) => { if (e.dataTransfer?.files.length) { e.preventDefault(); $(".pad")?.classList.remove("over"); take(e.dataTransfer.files).catch(sorry); } });
  addEventListener("paste", (e) => { const f = [...(e.clipboardData?.files || [])]; if (f.length) { e.preventDefault(); take(f).catch(sorry); } }); addEventListener("unhandledrejection", (e) => { sorry(e.reason); });
}
async function start() {
  frame(); const kept = await load().catch(() => false); look(); await show(); document.documentElement.dataset.ready = "1";
  begin(() => { look(); const a = document.activeElement; if (!$("dialog") && !a?.isContentEditable && !/^(INPUT|TEXTAREA|SELECT)$/.test(a?.tagName || "")) show(); }); // new buttons, but never under someone's fingers
  if (!kept && !cloud.inClaude) toast("This browser won't keep anything after you close the page. Private tabs do that.", 7000);
  if ("serviceWorker" in navigator && $('link[rel="manifest"]') && isSecureContext) fresh().catch(() => {});
}
// A newer version is fetched whole in the background, and starts when you say so: never in the middle of something.
async function fresh() {
  const sw = navigator.serviceWorker, had = !!sw.controller, r = await sw.register("sw.js", { updateViaCache: "none" }); let asked = false;
  const offer = (w) => { if (!w || !had || $("#fresh")) return; document.body.append(el("div", { id: "fresh", class: "fresh", role: "status" }, el("span", {}, "A newer Paper Desk is ready."), el("button", { type: "button", class: "btn main", onclick: () => { asked = true; w.postMessage("start"); setTimeout(() => location.reload(), 4000); } }, "Start it"), el("button", { type: "button", class: "btn", onclick: () => $("#fresh").remove() }, "Later"))); };
  sw.addEventListener("controllerchange", () => { if (asked) location.reload(); }); const watch = (w) => w?.addEventListener("statechange", () => { if (w.state === "installed") offer(w); }); offer(r.waiting); watch(r.installing); r.addEventListener("updatefound", () => watch(r.installing)); // it may have begun before this line
  let at = Date.now(); document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && Date.now() - at > 3600e3) { at = Date.now(); r.update().catch(() => {}); } }); // one that stays open for days still hears of it
}
start(); // not awaited here: the screens import this file, so it has to be done loading first
