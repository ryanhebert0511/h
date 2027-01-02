// Everything with a date, day by day: messages, papers, plans, voice notes, videos, and what you write down yourself. It can be saved as a PDF or a spreadsheet.
import { h, icon, hand, toast, sheet, btn, field, empty, plural, local, today, dayDiff, dayName, clock, low, face } from "./core.js?v=9e84d16a818a";
import { S, saveMine, jot, jotted, changed, plans, summary } from "./state.js?v=9e84d16a818a";
import { top, to, ui, shortApp, whoSaid } from "./views.js?v=9e84d16a818a";
import { paperOf, money, dueWords } from "./papers.js?v=9e84d16a818a";
import { Sheet } from "./pdf.js?v=9e84d16a818a";

const KINDS = [["", "Everything"], ["chat", "Messages"], ["paper", "Papers"], ["plan", "Plans"], ["sound", "Voice and video"], ["mine", "My notes"]], ICON = { chat: "chat", paper: "doc", plan: "cal", sound: "mic", mine: "edit" };
const full = (iso) => new Date(iso + "T00:00").toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", year: "numeric" }), isDay = (s) => /^\d{4}-\d\d-\d\d$/.test(s || "");
export const notesOf = () => S.mine.events ??= [];
export function entries() {                              // -> [{ date, time, kind, title, text, href, ... }], oldest first
  const out = [];
  for (const c of S.last?.result.chats || []) {
    const days = new Map(); for (const m of c.messages) { const d = (m.ts || "").slice(0, 10); if (isDay(d)) days.has(d) ? days.get(d).push(m) : days.set(d, [m]); }
    for (const [date, ms] of days) { const t = ms.map((m) => m.ts).filter((x) => x.length > 10).sort(), a = t[0]?.slice(11, 16) || "", b = t.at(-1)?.slice(11, 16) || "", said = ms.filter((m) => !["reaction", "system"].includes(m.kind) && m.text); out.push({ date, time: a, till: b !== a ? b : "", kind: "chat", title: c.show, app: c.app, who: c.show, n: ms.length, text: said.length ? `"${face(said.at(-1).text)}"` : "", href: to("chat", c.pk), c, ms }); }
  }
  for (const f of S.files) {
    const day = (f.taken || f.added || "").slice(0, 10), time = (f.taken || "").slice(11, 16); if (!isDay(day)) continue;
    if (f.kind === "paper") { const p = paperOf(f), who = p.who || f.name; out.push({ date: day, time, kind: "paper", title: who, who, text: [p.kind, money(p.total), p.due && `date on it: ${dayName(p.due)}`].filter(Boolean).join(", "), href: to("file", f.id), f }); if (isDay(p.due)) out.push({ date: p.due, time: "", kind: "paper", title: `${p.kind === "Appointment" ? "Appointment" : "Due"}: ${who}`, who, text: [money(p.total), p.done ? "done" : dueWords(p.due)].filter(Boolean).join(", "), href: to("file", f.id), f }); }
    else if (f.kind === "voice" || f.kind === "video") out.push({ date: day, time, kind: "sound", title: f.name, who: "", text: summary(f), href: to("file", f.id), f });
  }
  for (const p of plans()) if (isDay(p.date)) out.push({ date: p.date, time: p.time || "", kind: "plan", title: p.name, who: p.name, app: p.app, text: face(p.text || ""), href: to("plans") });
  for (const e of notesOf()) if (isDay(e.date)) out.push({ date: e.date, time: e.time || "", kind: "mine", title: e.title, who: "", text: e.text || "", id: e.id });
  return out.sort((a, b) => a.date.localeCompare(b.date) || (a.time || "99").localeCompare(b.time || "99") || a.title.localeCompare(b.title));
}
const state = () => ui.tl ??= { kind: "", who: "", days: 30, from: "", to: "", q: "", shown: 30 };
export function picked(all, t = state()) {
  const from = t.days === "own" ? t.from : t.days ? local(Date.now() - (t.days - 1) * 864e5).slice(0, 10) : "", till = t.days === "own" ? t.to : "", w = low(t.q).split(/\s+/).filter(Boolean);
  return all.filter((e) => (!t.kind || e.kind === t.kind) && (!t.who || e.who === t.who) && (!from || e.date >= from) && (!till || e.date <= till) && (!w.length || w.every((x) => low(`${e.title} ${e.app || ""} ${e.ms ? e.ms.map((m) => m.text).join(" ") : e.text}`).includes(x))));
}
export function noteSheet(e) {
  const key = e?.id || "new", kept = S.mine.drafts[key], n = { ...(e || { date: today(), time: local().slice(11, 16), title: "", text: "" }), ...kept }, d = h("input", { type: "date", value: n.date }), t = h("input", { type: "time", value: n.time }), a = h("input", { type: "text", value: n.title, placeholder: "What happened, in a few words", autocomplete: "off" }), b = h("textarea", { rows: 5, value: n.text, placeholder: "The details, if you want" });
  for (const x of [d, t, a, b]) x.addEventListener("input", () => { if (a.value.trim() || b.value.trim()) S.mine.drafts[key] = { date: d.value, time: t.value, title: a.value, text: b.value }; else delete S.mine.drafts[key]; jot(); });      // closed by a slip of the finger, or by the phone: it is still here the next time
  sheet(e ? "Change this note" : "Write something down", (shut) => [kept && h("p", { class: "soft", id: "drafted" }, "You had started this, and it was kept. ", h("button", { type: "button", class: "plain", onclick: () => { delete S.mine.drafts[key]; saveMine(); shut(); noteSheet(e); } }, "Start over")), h("div", { class: "pair" }, field("Day", d), field("Time", t, "Leave it empty if you don't know")), field("What", a), field("More", b), h("div", { class: "acts" }, btn("Save", () => {
    if (!isDay(d.value)) return toast("Pick a day"); if (!a.value.trim() && !b.value.trim()) return toast("Write a few words first");
    const v = { date: d.value, time: t.value, title: a.value.trim() || b.value.trim().slice(0, 60), text: a.value.trim() ? b.value.trim() : b.value.trim().slice(60) }, own = notesOf(); if (e) S.mine.events = own.map((x) => x.id === e.id ? { ...x, ...v, changed: local() } : x); else S.mine.events = [...own, { id: "n" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), made: local(), ...v }];
    delete S.mine.drafts[key]; saveMine(); shut(); changed("papers"); toast("Saved");
  }, "main"), e && btn("Delete", () => { delete S.mine.drafts[key]; const old = S.mine.events; S.mine.events = old.filter((x) => x.id !== e.id); saveMine(); shut(); changed("papers"); toast("Deleted", "Undo", () => { S.mine.events = [...S.mine.events, e]; saveMine(); changed("papers"); }); }, "danger", "bin"))], { done: jotted });
}
const times = (e) => e.time ? clock(`${e.date}T${e.time}`) + (e.till ? ` to ${clock(`${e.date}T${e.till}`)}` : "") : "";
export function timelinePdf(es, { title = "Timeline", every = false } = {}) {
  const p = new Sheet(title), files = new Map(); p.say(title, { size: 20, bold: true }).say([`${full(es[0].date)} to ${full(es.at(-1).date)}`, `${plural(es.length, "entry", "entries")} on ${plural(new Set(es.map((e) => e.date)).size, "day")}`, `Made on ${full(today())} at ${clock(local())} with OCR Plus ${window.ocr.version}`].join("\n"), { gap: 6, grey: 0.25 }).rule(9); let day = "";
  for (const e of es) {
    if (e.date !== day) { day = e.date; p.say(full(day), { size: 12, bold: true, gap: 11, keep: 3 }); }
    if (e.f) files.set(e.f.id, e.f); for (const n of e.c?.files || []) { const f = S.files.find((x) => x.name === n); if (f) files.set(f.id, f); }
    const side = e.time ? clock(`${e.date}T${e.time}`) : "", what = { chat: `Messages with ${e.title}${e.app ? `, ${shortApp(e.app)}` : ""}: ${plural(e.n || 0, "message")}${e.till ? `, until ${clock(`${e.date}T${e.till}`)}` : ""}`, paper: /^(Due|Appointment):/.test(e.title) ? e.title : `Paper: ${e.title}`, plan: `Plan: ${e.title}`, sound: e.title, mine: `Own note: ${e.title}` }[e.kind];
    p.say(what, { gap: 5, left: 62, side, bold: true, keep: 2 }); if (e.kind === "chat" && every) for (const m of e.ms) p.say(`${whoSaid(e.c, m, "Me", "Not sure who")}${m.ts?.length > 10 ? `, ${clock(m.ts)}` : ""}${m.needs_review || m.clipped ? " *" : ""}: ${m.text}`, { gap: 2, left: 74 }); else if (e.text) p.say(e.kind === "chat" ? `Last: ${e.text}` : e.text, { gap: 1, left: 62, grey: 0.2 });
  }
  if (files.size) { p.rule(14).say("Where it comes from", { size: 12, bold: true, gap: 4, keep: 3 }); for (const f of files.values()) p.say(`${f.name}${f.taken ? `, file dated ${full(f.taken.slice(0, 10))}` : ""}${f.sha ? `\nSHA-256 ${f.sha}` : ""}`, { size: 9, gap: 3, grey: 0.25 }); p.say("Messages and papers were read by a program from these files. Compare them with the originals before relying on this. A star marks a message it was not sure of.", { size: 9, gap: 6, grey: 0.25 }); }
  if (p.lost.n) p.say(`${plural(p.lost.n, "letter")} from another alphabet could not be printed and show as a question mark.`, { size: 9, gap: 6, grey: 0.35 });
  return p.done((n, of) => `${title}, page ${n} of ${of}`);
}
const cell = (x) => { const t = String(x ?? ""); return '"' + (/^[=+\-@]/.test(t) ? "'" + t : t).replaceAll('"', '""') + '"'; };
export const timelineCsv = (es, every) => "\ufeff" + ["day,time,kind,name,app,who,text", ...es.flatMap((e) => e.kind === "chat" && every ? e.ms.map((m) => [e.date, m.ts.slice(11, 16), "Message", e.title, shortApp(e.app), whoSaid(e.c, m, "Me", "Not sure who"), m.text]) : [[e.date, e.time, { chat: "Messages", paper: "Paper", plan: "Plan", sound: "Voice or video", mine: "Own note" }[e.kind], e.title, e.app ? shortApp(e.app) : "", "", e.kind === "chat" ? plural(e.n, "message") : e.text]]).map((r) => r.map(cell).join(","))].join("\r\n") + "\r\n";
function saveSheet(es) {
  if (!es.length) return toast("There's nothing in it to save"); const name = h("input", { type: "text", value: "Timeline", autocomplete: "off" }), every = h("input", { type: "checkbox", role: "switch", checked: !!ui.tlEvery, onchange: (e) => { ui.tlEvery = e.target.checked; } });
  sheet("Save this timeline", (shut) => [h("p", {}, `${plural(es.length, "entry", "entries")}, ${dayName(es[0].date)} to ${dayName(es.at(-1).date)}. Only what the list shows now goes in.`), field("Name", name), h("label", { class: "switch", style: "margin-top:0.7rem" }, h("span", {}, "Write out every message"), every), h("div", { class: "acts grow" }, btn("Save as PDF", () => { const t = name.value.trim() || "Timeline", x = every.checked; shut(); hand(t + ".pdf", "application/pdf", timelinePdf(es, { title: t, every: x })); }, "main", "doc"), btn("Save as spreadsheet", () => { const t = name.value.trim() || "Timeline", x = every.checked; shut(); hand(t + ".csv", "text/csv", timelineCsv(es, x)); }, "", "chart"))]);
}
export function timelineView() {
  const t = state(), all = entries(), add = h("button", { class: "round", "aria-label": "Write something down", onclick: () => noteSheet() }, icon("edit"));
  if (!all.length) return h("div", {}, top("Timeline", "Everything with a date, day by day.", add), empty("Nothing with a date yet", "Add chats, papers or recordings, or write down something that happened. It all lands here in order, ready to save as a PDF.", btn("Write something down", () => noteSheet(), "main", "edit")));
  const es = picked(all, t).reverse(), days = [...new Set(es.map((e) => e.date))], who = [...new Set(all.filter((e) => e.who && (!t.kind || e.kind === t.kind)).map((e) => e.who))].sort((a, b) => a.localeCompare(b)), chip = (label, on, act) => h("button", { type: "button", "aria-pressed": String(on), onclick: act }, label), set = (v) => { Object.assign(t, { shown: 30 }, v); changed("view"); };
  const box = h("div", { id: "days" }), q = h("input", { type: "search", placeholder: "Look for a word", "aria-label": "Look for a word in the timeline", value: t.q, oninput: (e) => { t.q = e.target.value; clearTimeout(q.t); q.t = setTimeout(() => { const now = picked(all, t).reverse(); draw(now, [...new Set(now.map((x) => x.date))]); }, 160); } });
  const draw = (es, days) => box.replaceChildren(...(es.length ? days.slice(0, t.shown).map((d) => { const mine = es.filter((e) => e.date === d).reverse(); return h("section", { class: "tday" }, h("h2", {}, dayName(d) === "Today" ? `Today, ${full(d).split(", ").slice(1).join(", ")}` : full(d)), h("ul", { class: "rows" }, mine.map((e) => { const inner = [icon(ICON[e.kind]), h("div", {}, h("b", {}, e.title), e.kind === "chat" ? h("p", {}, `${shortApp(e.app)}, ${plural(e.n, "message")}${e.text ? ". " + e.text : ""}`) : e.text && h("p", {}, e.text)), h("span", { class: "end" }, e.time ? clock(`${e.date}T${e.time}`) : "")]; return h("li", {}, e.id ? h("button", { class: "row", onclick: () => noteSheet(notesOf().find((x) => x.id === e.id)) }, inner) : h("a", { class: "row", href: e.href }, inner)); }))); }) : [empty("Nothing fits that", "Try another period, or take a filter off.")]), ...(days.length > t.shown ? [h("div", { class: "acts" }, btn(`Show ${Math.min(60, days.length - t.shown)} more days`, () => { t.shown += 60; draw(es, days); }, "big"))] : [])); draw(es, days);
  const own = t.days === "own" ? h("div", { class: "pair", style: "margin-bottom:0.8rem" }, field("From", h("input", { type: "date", value: t.from, onchange: (e) => set({ from: e.target.value }) })), field("To", h("input", { type: "date", value: t.to, onchange: (e) => set({ to: e.target.value }) }))) : null;
  return h("div", {}, top("Timeline", `${plural(es.length, "entry", "entries")} on ${plural(days.length, "day")}.`, add), h("div", { class: "find" }, icon("search"), q), h("div", { class: "chips" }, KINDS.filter(([k]) => !k || k === t.kind || all.some((e) => e.kind === k)).map(([k, n]) => chip(n, t.kind === k, () => set({ kind: k, who: "" })))),
    h("div", { class: "chips" }, [[7, "7 days"], [30, "30 days"], [90, "90 days"], [0, "All of it"], ["own", "Pick days"]].map(([n, l]) => chip(l, t.days === n, () => set({ days: n, ...(n === "own" && !t.from ? { from: es.at(-1)?.date || today(), to: es[0]?.date || today() } : {}) })))), own,
    who.length > 1 && h("select", { "aria-label": "Only one person or sender", style: "margin-bottom:0.9rem", onchange: (e) => set({ who: e.target.value }) }, h("option", { value: "" }, "Everyone"), who.map((w) => h("option", { value: w, selected: w === t.who }, w))),
    h("div", { class: "acts", style: "margin:0 0 0.4rem" }, btn("Save as PDF or spreadsheet", () => saveSheet(picked(all, t)), "", "share"), btn("Write something down", () => noteSheet(), "", "edit")), box);
}
