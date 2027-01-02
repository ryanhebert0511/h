// Today, Chats, one chat, People, one person, Plans, Search and Insights.
import { $, h, icon, low, plural, local, today, clock, when, dayName, face, toast, copy, hand, sheet, sure, btn, link, field, empty, marked, say, dayDiff } from "./core.js?v=9e84d16a818a";
import { S, LOOK, pictureOf, waiting, slow, answered, setMeta, jotMeta, metaOf, personBy, personId, sinceYou, fix, rename, same, apart, plans, saveMine, changed, redo, chatOf, fileData } from "./state.js?v=9e84d16a818a";
import { columns, bars, tiles, heat, grid } from "./charts.js?v=9e84d16a818a";
import { replyPad, askClaude } from "./reply.js?v=9e84d16a818a";
import { dueSoon, paperRow } from "./papers.js?v=9e84d16a818a";
import { chatRecord, daySheet } from "./record.js?v=9e84d16a818a";
import { GUIDE } from "./guide.js?v=9e84d16a818a";

export const to = (view, x = "") => "#" + view + (x === "" ? "" : "/" + encodeURIComponent(x));
export const go = (view, x = "") => { location.hash = to(view, x); };
const APPS = { "Facebook Dating": "Dating", Messenger: "Messenger", Messages: "Messages" };
export const shortApp = (a) => APPS[a] || a || "Chat";
export const top = (title, line, ...right) => h("div", { class: "head" }, h("div", {}, h("h1", {}, title), line && h("p", {}, line)), ...right);
export const back = (view, label) => h("a", { class: "backto", href: to(view) }, icon("back"), label);
export const pick = (id, label, cls = "main big", ic) => btn(label, () => $(id).click(), cls, ic);
const searchBtn = () => h("a", { class: "round", href: to("search"), "aria-label": "Search everything" }, icon("search"));
const chip = (label, on, act) => h("button", { type: "button", "aria-pressed": String(!!on), onclick: act }, label);
const letter = (n) => h("span", { class: "face", "aria-hidden": "true" }, (String(n).match(/[\p{L}\p{N}]/u) || ["?"])[0].toUpperCase());
const words = (q) => low(q).split(/\s+/).filter(Boolean);
export const appLinks = (it, cls = "btn") => (it.links || []).map(([t, u], i) => link(t, u, i || cls !== "btn" ? cls : "btn main", { "aria-label": `${t}: ${it.show}`, ...(u.startsWith("http") ? { target: "_blank", rel: "noopener" } : {}) }));
const state = { app: "", tag: "", q: "", chatq: "", kind: "", days: 30, iapp: "", month: today().slice(0, 7), day: "", all: false, find: "", pick: null };
export const ui = state;
const wide = {}, few = (key, list, n, draw) => wide[key] || list.length <= n * 1.2 ? [list, null] : [list.slice(0, n), h("div", { class: "acts" }, btn(`Show all ${list.length.toLocaleString("en-US")}`, () => { wide[key] = 1; draw ? draw() : changed("view"); }, "big"))];

// ---------------------------------------------------------------- today
const BOXES = [["Called", (it) => it.marks.some((m) => /called/.test(m))], ["Asked a question", (it) => it.questions.length || it.marks.includes("asked you something")], ["Gave a number", (it) => it.marks.some((m) => /gave you her number|number is here/.test(m))],
  ["Wants to meet", (it) => sinceYou(it, true).some((m) => m.plans?.length || m.days?.length)], ["Message request", (it) => it.marks.some((m) => /message requests/.test(m))], ["New since last time", (it) => it.isNew]];
const SAID = [/called and you missed/, /^asked you something$/, /gave you her number/, /number is here/, /message requests/, /^from an earlier run$/];
export function slip(it) {
  const n = Math.min(3, sinceYou(it)), much = sinceYou(it), d = it.days, extra = it.marks.filter((m) => !SAID.some((r) => r.test(m))), number = it.marks.some((m) => /gave you her number/.test(m));
  const c = S.last.result.chats.find((x) => x.pk === it.pk), on = state.pick;
  const li = h("li", { class: "slip" + (on?.has(it.id) ? " picked" : ""), data: { n: String(n), pk: it.pk } },
    on && h("label", { class: "pickbox" }, h("input", { type: "checkbox", checked: on.has(it.id), onchange: (e) => { e.target.checked ? on.add(it.id) : on.delete(it.id); li.classList.toggle("picked", e.target.checked); pickBar(); } }), h("span", {}, `Pick ${it.show}`)),
    h("div", { class: "to" }, h("h2", {}, it.meta.pin && icon("pin"), h("a", { href: it.person ? to("person", personId(it.person)) : to("today") }, it.show)),
      h("p", { class: "soft" }, [shortApp(it.app), when(it.since), it.town].filter(Boolean).join(", ")),
      h("div", { class: "age" + (d >= 7 ? " late" : d >= 3 ? " soon" : "") }, h("b", {}, d === null || d === undefined ? "?" : String(d)), h("span", {}, d === null || d === undefined ? "day not read" : d === 1 ? "day" : "days"))),
    h("p", { class: "said cut", onclick: (e) => e.currentTarget.classList.toggle("cut") }, face(it.last) || "The message wasn't read"),
    h("ul", { class: "ticks" }, BOXES.map(([t, f]) => { const y = f(it); return h("li", { class: y ? "yes" : "", "aria-hidden": y ? null : "true" }, t); })),
    much > 1 && h("p", { class: "note" }, `${much} messages since you last wrote`),
    extra.map((m) => h("p", { class: /scam|did not send/.test(m) ? "flag" : "note" }, m[0].toUpperCase() + m.slice(1))),
    it.meta.note && h("p", { class: "note" }, h("b", {}, "Your note: "), it.meta.note),
    it.meta.draft && !number && h("p", { class: "note" }, h("b", {}, "Your draft: "), it.meta.draft),
    (it.meta.tags || []).length ? h("p", { class: "note" }, it.meta.tags.map((t) => h("span", { class: "tag" }, t))) : null,
    !on && h("div", { class: "acts" }, btn("Answered", () => { li.classList.add("off"); setTimeout(() => { answered(it); toast(`${it.show} is off the list`, "Undo", () => answered(it, false)); }, 180); }, "done"),
      (it.links || []).slice(0, 1).map(([t, u]) => link(t, u, "btn main", { "aria-label": `Open ${t} for ${it.show}`, ...(u.startsWith("http") ? { target: "_blank", rel: "noopener" } : {}) })), btn(number ? "Number" : "Reply", () => replyPad(it, c)), h("button", { type: "button", class: "dots", "aria-label": "More", onclick: () => slipMenu(it, number) }, icon("dots"))));
  li.querySelector(".done")?.setAttribute("aria-label", "I answered " + it.show);
  return li;
}
const chosen = () => waiting().list.filter((i) => state.pick?.has(i.id));
function pickBar() { const b = $("pickbar"); if (!b) return; const n = chosen().length; b.querySelector("b").textContent = n ? `${n} picked` : "Pick some"; b.querySelectorAll("[data-need]").forEach((x) => { x.disabled = !n; }); }
const picker = (list) => h("div", { id: "pickbar", role: "group", "aria-label": "What to do with the picked ones" }, h("b", { role: "status" }, "Pick some"), h("div", { class: "acts" },
  btn("All", () => { const all = list.every((i) => state.pick.has(i.id)); state.pick = new Set(all ? [] : list.map((i) => i.id)); changed("view"); }), ...[["Answered", () => { const xs = chosen(); state.pick = null; answered(xs); toast(`${plural(xs.length, "person is", "people are")} off the list`, "Undo", () => answered(xs, false)); }],
    ["Later", () => { const xs = chosen(); sheet(`Put off ${plural(xs.length, "person", "people")}`, (shut) => h("div", { class: "acts grow" }, LATER().map(([t, at]) => btn(t, () => { shut(); state.pick = null; xs.forEach((i) => setMeta(i.person, { later: at })); toast(`They come back ${when(at)}`, "Undo", () => xs.forEach((i) => setMeta(i.person, { later: "" }))); }, "", "clock")))); }],
    ["Remind me", () => remindIcs(chosen())], ["Copy", () => copy(listText(chosen()))]].map(([t, f]) => { const b = btn(t, () => chosen().length ? f() : toast("Pick someone first")); b.dataset.need = "1"; b.disabled = true; return b; }), btn("Done", () => { state.pick = null; changed("view"); }, "main")));
const LATER = () => { const at = (d, hh) => { const t = new Date(); t.setDate(t.getDate() + d); t.setHours(hh, 0, 0, 0); return local(t.getTime()); }, now = new Date().getHours(); return [now < 18 && ["This evening", at(0, 18)], ["Tomorrow morning", at(1, 9)], ["In three days", at(3, 9)], ["In a week", at(7, 9)]].filter(Boolean); };
function slipMenu(it, number) {
  sheet(it.show, (shut) => {
    const p = it.person, act = (f) => () => { shut(); f(); };
    return [h("p", { class: "soft" }, face(it.last)),
      (it.links || []).length ? h("div", { class: "acts grow" }, appLinks(it)) : null,
      number && h("p", { class: "note" }, "This one gave you a number, so save the card and text from there."),
      h("div", { class: "acts grow" }, p && btn("See the whole chat", act(() => openChat(p, it.pk)), "", "chat"), it.number && btn("Save contact card", act(() => cardFor(it.show, it.app, it.number)), "", "person"), btn(it.meta.pin ? "Unpin" : "Pin to the top", act(() => setMeta(p, { pin: !it.meta.pin })), "", "pin"),
        btn("Copy the message", act(() => copy(it.last)), "", "copy"), btn("Read it aloud", () => say(`${it.show} said: ${it.last}`), "", "play"), btn("Remind me in Calendar", act(() => remindIcs([it])), "", "cal")),
      h("h3", { style: "margin-top:1.2rem" }, "Put it off"), h("div", { class: "acts grow" }, LATER().map(([t, at]) => btn(t, act(() => { setMeta(p, { later: at }); toast(`${it.show} comes back ${when(at)}`, "Undo", () => setMeta(p, { later: "" })); }), "", "clock"))),
      field("Your note", h("textarea", { rows: 2, value: it.meta.note || "", placeholder: "Only you see this", oninput: (e) => jotMeta(p, { note: e.target.value.trim() }), onchange: (e) => setMeta(p, { note: e.target.value.trim() }) }))];
  });
}
const openChat = (p, pk) => { const i = S.last.result.chats.findIndex((c) => c.pk === pk); if (i >= 0) go("chat", S.last.result.chats[i].pk); else if (p) go("person", personId(p)); };
const esc = (t) => String(t).replace(/([\\;,])/g, "\\$1").replace(/\n/g, "\\n");
const stamp = (iso) => iso.replace(/[-:]/g, "").slice(0, 15).padEnd(15, "0"), utc = () => new Date().toISOString().replace(/[-:]|\.\d+/g, "");
const CRLF = "\r\n", bytes = new TextEncoder();
export const folded = (l) => { let out = "", n = 0; for (const c of l) { const k = bytes.encode(c).length; if (n + k > 75) { out += CRLF + " "; n = 1; } out += c; n += k; } return out; };      // a calendar file wants no line over 75 bytes
export function ics(items) {                          // [{title, text, at, minutes, alarm}]; an `at` with no time is a whole day
  const day = (x) => x.at.length === 10, next = (d) => local(new Date(d + "T12:00").getTime() + 864e5).slice(0, 10).replaceAll("-", "");
  return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//OCR Plus//EN", ...items.flatMap((x, i) => ["BEGIN:VEVENT", `UID:${stamp(x.at)}-${i}-${Math.abs([...x.title].reduce((n, c) => (n * 31 + c.codePointAt(0)) | 0, 7))}@ocrplus`, "DTSTAMP:" + utc(), ...(day(x) ? ["DTSTART;VALUE=DATE:" + x.at.replaceAll("-", ""), "DTEND;VALUE=DATE:" + next(x.at)] : ["DTSTART:" + stamp(x.at), "DTEND:" + stamp(local(new Date(x.at).getTime() + (x.minutes || 30) * 6e4))]), x.unsure ? "STATUS:TENTATIVE" : "STATUS:CONFIRMED", "SUMMARY:" + esc(x.title), "DESCRIPTION:" + esc(x.text || ""), ...(x.alarm ? ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + esc(x.title), day(x) ? "TRIGGER:PT9H" : "TRIGGER:-PT" + (x.lead || 0) + "M", "END:VALARM"] : []), "END:VEVENT"]), "END:VCALENDAR", ""].map(folded).join(CRLF);
}
function remindIcs(items) { const t = new Date(); t.setHours(18, 30, 0, 0); if (t < new Date()) t.setDate(t.getDate() + 1); hand(items.length === 1 ? `Answer ${items[0].show}.ics` : "Answer reminder.ics", "text/calendar", ics([{ title: "Answer " + items.slice(0, 3).map((i) => i.show).join(", ") + (items.length > 3 ? ` and ${items.length - 3} more` : ""), text: items.map((i) => `${i.show}, ${shortApp(i.app)}: ${face(i.last)}`).join("\n"), at: local(t.getTime()), minutes: 30, alarm: true }])); }
export function cardFor(name, app, e164) { const v = (t) => esc(t), fn = v([name, app].filter(Boolean).join(" ")); return hand(`${name} ${app}.vcf`, "text/vcard", ["BEGIN:VCARD", "VERSION:3.0", "FN:" + fn, `N:;${fn};;;`, "TEL;TYPE=CELL:" + e164, "NOTE:" + v(app ? "From " + app : "Saved with OCR Plus"), "END:VCARD", ""].join(CRLF)); }
const EVERY = { "Facebook Dating": 0, Messenger: 1, Messages: 2 };
const appsOf = (xs) => [...new Set(xs.map((x) => x.app))].sort((a, b) => (EVERY[a] ?? 9) - (EVERY[b] ?? 9) || a.localeCompare(b));

export function todayView(more) {
  const w = waiting(), r = S.last?.result, nothing = !S.files.length && !S.last;
  if (nothing) return more.welcome();
  const apps = appsOf(w.list), list = w.list.filter((i) => !state.app || i.app === state.app), oldest = Math.max(0, ...w.list.map((i) => i.days || 0)), slim = LOOK.get().slim;
  const nums = S.last?.people.flatMap((p) => p.numbers.map((n) => ({ ...n, p }))) || [];
  const late = slow(), line = w.list.length ? `${plural(w.list.length, "person is", "people are")} waiting on you.${oldest ? ` The longest wait is ${plural(oldest, "day")}.` : ""}` : "Nobody is waiting on you.";
  const news = (r?.news || []).filter((n) => !state.app || n.app === state.app), quiet = (r?.quiet || []), alone = r?.alone || [], ends = plans().filter((p) => p.date >= today()).slice(0, 4), shots = [...(r?.chats || []), ...(r?.inbox || [])].map((x) => x.shot).filter(Boolean).sort().at(-1), old = shots ? dayDiff(today(), shots) : 0, [some, rest] = few("today" + state.app, list, 50);
  const out = h("div", {}, top("While you were out", line, searchBtn()),
    old > 1 && h("p", { class: "soft", style: "margin:-0.4rem 0 0.9rem" }, `The newest thing you gave it is ${plural(old, "day")} old, so anything you answered since then isn't counted.`),
    h("div", { class: "chips", role: "group", "aria-label": "Which app" }, chip(`All ${w.list.length}`, !state.app, () => { state.app = ""; changed("view"); }), apps.map((a) => chip(`${shortApp(a)} ${w.list.filter((i) => i.app === a).length}`, state.app === a, () => { state.app = state.app === a ? "" : a; changed("view"); })), w.list.length > 1 && chip("Pick several", !!state.pick, () => { state.pick = state.pick ? null : new Set(); changed("view"); }), chip(slim ? "Show full slips" : "Show short slips", false, () => { LOOK.set({ slim: !slim }); changed("view"); })),
    state.pick && picker(list), h("ol", { class: "slips" + (slim ? " slim" : ""), id: "waiting" }, some.map(slip)), rest,
    !list.length && empty(w.list.length ? "Nobody in this app" : "All caught up", w.list.length ? "Someone is waiting in another app. Tap All to see them." : "Add newer screenshots or a fresh log to check again.", pick("files", "Choose screenshots or video", "main", "pic")));
  const extra = h("div", { id: "more" });
  if (w.list.length) extra.append(h("div", { class: "acts grow", id: "chatacts" }, btn("Copy this list", () => copy(listText(w.list)), "", "copy"), late.length ? btn(`Remind me to answer ${late.length === 1 ? "1 of them" : late.length + " of them"}`, () => remindIcs(slow()), "", "cal") : null, btn("Read the list aloud", () => say(w.list.slice(0, 12).map((i) => `${i.show}, ${plural(i.days ?? 0, "day")}. ${face(i.last)}`).join(" Next. ")), "", "play"), btn("Save or share", saveMenu, "", "share")));
  const bills = dueSoon(14); if (bills.length) extra.append(h("section", { id: "bills" }, h("div", { class: "headline" }, h("h2", {}, "Papers with a date coming"), link("All papers", to("papers"), "")), h("ul", { class: "rows" }, bills.slice(0, 5).map(paperRow))));
  if (state.pick) setTimeout(pickBar, 0);
  if (nums.length) extra.append(h("section", { id: "numbers" }, h("div", { class: "headline" }, h("h2", {}, "Phone numbers"), S.last.vcf && h("button", { class: "plain", id: "card", onclick: () => hand("new contacts.vcf", "text/vcard", S.last.vcf) }, "Save all to Contacts")), h("ul", { class: "rows" }, nums.map((n) => h("li", {}, h("a", { class: "row", href: to("person", personId(n.p)) }, icon("phone"), h("div", {}, h("b", {}, n.p.name), h("p", {}, [n.area, n.check && "check the digits", n.toll_free && "toll-free, not a personal phone"].filter(Boolean).join(", ") || shortApp(n.p.apps[0]))), h("span", { class: "end" }, n.pretty)))))));
  if (news.length) extra.append(h("section", { id: "news" }, h("h2", {}, `New in your apps (${news.length})`), h("ul", { class: "rows" }, news.map((n) => h("li", {}, h("a", { class: "row", href: personBy(n.pk) ? to("person", personId(personBy(n.pk))) : to("today") }, icon(/call/.test(n.what) ? "phone" : /match|liked|crush/.test(n.what) ? "star" : "slip"), h("div", {}, h("b", {}, n.show), h("p", {}, n.what)), h("span", { class: "end" }, n.when ? when(n.when) : shortApp(n.app))))))));
  if (ends.length) extra.append(h("section", {}, h("div", { class: "headline" }, h("h2", {}, "Coming up"), link("All plans", to("plans"), "")), planRows(ends)));
  const fold = (t, xs, note) => xs.length && h("details", { class: "more" }, h("summary", {}, `${t} (${xs.length})`), note && h("p", { class: "soft" }, note), xs);
  extra.append(h("section", {}, fold("Put off until later", w.later.map((i) => foldRow(i, `back ${when(i.meta.later)}`, "Bring back", () => setMeta(i.person, { later: "" })))) || "", fold("Answered", w.done.map((i) => foldRow(i, `you answered ${when(S.mine.done[i.id])}`, "Undo", () => answered(i, false))), "They come back by themselves when they write again.") || "",
    fold("Went quiet after you wrote", quiet.map((i) => foldRow(i, `${plural(i.days ?? 0, "day")}, ${shortApp(i.app)}`))) || "", fold("Leave alone, they asked you to stop", alone.map((i) => foldRow(i, shortApp(i.app)))) || "", S.problems.length ? h("details", { class: "more", open: S.problems.some((p) => !p.same), id: "notread" }, h("summary", {}, `Not read (${S.problems.length})`), S.problems.map((p) => h("p", { style: "margin-top:0.4rem" }, h("b", {}, p.file + ": "), p.why))) : ""));
  out.append(extra); return out;
}
const foldRow = (i, note, label, act) => h("div", { style: "display:flex;gap:0.8rem;align-items:center;justify-content:space-between;padding:0.45rem 0" }, h("div", { style: "min-width:0" }, h("a", { href: personBy(i.pk) ? to("person", personId(personBy(i.pk))) : to("today") }, h("b", {}, i.show)), h("p", { class: "soft" }, note)), label && btn(label, act));
const listText = (xs) => `WAITING ON ME (${xs.length})\n` + xs.map((i, n) => `${n + 1}. ${i.show}, ${shortApp(i.app)}, ${i.days ?? "?"} ${i.days === 1 ? "day" : "days"}\n   "${face(i.last)}"${i.marks.length ? "\n   " + i.marks.join("; ") : ""}`).join("\n");
export function saveMenu() {
  const L = S.last; if (!L) return toast("Nothing to save yet");
  sheet("Save or share", [h("p", { class: "soft" }, "Each one opens the Share menu, so you can save it to Files or send it to yourself."), h("div", { class: "acts grow" }, btn("Day sheet to print", () => hand(`Day sheet ${today()}.pdf`, "application/pdf", daySheet()), "main", "slip"), btn("Full report", () => hand("chat report.txt", "text/plain", L.report), "", "doc"), btn("Spreadsheet", () => hand("chat report.csv", "text/csv", L.csv), "", "chart"), L.timeline && btn("One timeline per person", () => hand("timelines.txt", "text/plain", L.timeline), "", "clock"), L.vcf && btn("Contact cards", () => hand("new contacts.vcf", "text/vcard", L.vcf), "", "person"),
    plans().length ? btn("Plans for Calendar", () => hand("plans.ics", "text/calendar", plansIcs(plans())), "", "cal") : null, btn("Everything, as data", () => hand("ocr plus.json", "application/json", JSON.stringify(L.result, null, 1)), "", "zip"), btn("Copy the full report", () => copy(L.report), "", "copy"), btn("Print or save as PDF", () => window.print(), "", "doc"))]);
}

// ---------------------------------------------------------------- chats
export function chatsView() {
  const r = S.last?.result; if (!r || !(r.chats.length + r.inbox.length)) return h("div", {}, top("Chats", "", searchBtn()), empty("No chats yet", "Add screenshots of a chat or an inbox, a screen recording, or a message download.", pick("files", "Choose screenshots or video", "main", "pic"), link("Connect the apps", to("connect"))));
  const list = h("ul", { class: "rows" }), foot = h("div"), apps = appsOf(r.chats), w = waiting().list, pks = new Set(w.map((i) => i.pk)), wt = new Map(w.map((i) => [i.pk, i]));
  const draw = () => {
    const q = words(state.chatq), hit = r.chats.map((c, i) => ({ c, i })).filter(({ c }) => (!state.app || c.app === state.app) && (state.kind !== "waiting" || pks.has(c.pk)) && (state.kind !== "group" || c.group) && (state.kind !== "number" || c.numbers.length) && (!q.length || q.every((x) => low(c.show + " " + c.messages.map((m) => m.text).join(" ")).includes(x))));
    hit.sort((a, b) => (b.c.last_ts || b.c.shot || "").localeCompare(a.c.last_ts || a.c.shot || ""));
    const [some, rest] = few("chats", hit, 150, draw); foot.replaceChildren(...(rest ? [rest] : []));
    list.replaceChildren(...some.map(({ c }) => h("li", {}, h("a", { class: "row", href: to("chat", c.pk) }, letter(c.show), h("div", {}, h("b", {}, wt.get(c.pk)?.isNew && h("i", { class: "dot", role: "img", "aria-label": "New" }), marked(c.show, q)), h("p", {}, (c.messages.at(-1)?.side === "ME" ? "You: " : "") + face(c.last_text || c.messages.at(-1)?.text || ""))), h("span", { class: "end" }, dayName(c.last_ts || c.shot || local()), h("br"), pks.has(c.pk) ? h("span", { class: "bad" }, "waiting") : shortApp(c.app))))));
    if (!hit.length) list.replaceChildren(h("li", {}, h("p", { style: "padding:1rem" }, "Nothing matches. Clear the words or the filter.")));
  };
  const f = (k, t) => chip(t, state.kind === k, (e) => { state.kind = state.kind === k ? "" : k; changed("view"); });
  draw();
  return h("div", {}, top("Chats", `${plural(r.chats.length, "chat")}, ${plural(r.chats.reduce((n, c) => n + c.messages.length, 0), "message")}`, searchBtn()), h("div", { class: "find" }, icon("search"), h("input", { type: "search", placeholder: "A name or any words", "aria-label": "Search the chats", value: state.chatq, oninput: (e) => { state.chatq = e.target.value; draw(); } })),
    h("div", { class: "chips" }, chip("All", !state.app && !state.kind, () => { state.app = state.kind = ""; changed("view"); }), f("waiting", "Waiting"), f("number", "With a number"), r.chats.some((c) => c.group) && f("group", "Groups"), apps.length > 1 && apps.map((a) => chip(shortApp(a), state.app === a, () => { state.app = state.app === a ? "" : a; changed("view"); }))), r.chats.length ? list : null, foot,
    r.inbox.length ? h("section", {}, h("h2", {}, `Inbox rows (${r.inbox.length})`), h("ul", { class: "rows" }, r.inbox.map((x) => h("li", {}, h(personBy(x.pk) ? "a" : "div", { class: "row", href: personBy(x.pk) ? to("person", personId(personBy(x.pk))) : null }, letter(x.show), h("div", {}, h("b", {}, x.show), h("p", {}, (x.from_me ? "You: " : "") + face(x.preview || "not read"))), h("span", { class: "end" }, x.when, h("br"), shortApp(x.app))))))) : null);
}
const SIDE = { ME: "You", HER: "Them", UNK: "Not sure who" };
export const whoSaid = (c, m, me = "Me", none = "?") => m.side === "ME" ? me : m.from || (m.side === "HER" ? c.group ? none : c.show : m.event ? "The app" : none);      // in a group the group's own name says nothing about who wrote
export const chatText = (c) => { let d = ""; return c.messages.map((m) => { const day = (m.ts || "").slice(0, 10), head = day && day !== d ? `\n${dayName(day)}\n` : ""; d = day || d; return head + `${whoSaid(c, m)}${m.ts?.length > 10 ? " (" + clock(m.ts) + ")" : ""}: ${face(m.text)}`; }).join("\n").trim(); };
export function chatView(pk) {
  const r = S.last?.result, c = r?.chats.find((x) => x.pk === pk); if (!c) return h("div", {}, back("chats", "Chats"), empty("That chat isn't here", "Its file may have been removed, or its name changed.", link("See all chats", to("chats"))));
  const p = personBy(c.pk), it = waiting().list.find((i) => i.pk === pk), talk = h("div", { class: "talk" });
  const draw = () => {
    const q = words(state.find); let day = "";
    const out = [];
    for (const m of c.messages) {
      if (q.length && !q.every((x) => low(m.text).includes(x))) continue;
      const d = (m.ts || "").slice(0, 10); if (d && d !== day) { day = d; out.push(h("p", { class: "day" }, dayName(d))); }
      const me = m.side === "ME", app = m.event && ["system", "match", "like", "gone", "request"].includes(m.kind);
      out.push(h("button", { type: "button", class: "msg" + (app ? " app" : me ? " me" : m.side === "HER" ? "" : " un"), onclick: () => msgMenu(c, m) }, !app && h("span", { class: "vh" }, `${SIDE[m.side] || "The app"}: `), m.from && !me && h("small", {}, h("b", {}, m.from)), m.reply_to && h("q", {}, face(m.reply_to)), q.length ? marked(face(m.text), q) : face(m.text), (m.ts?.length > 10 || m.needs_review || m.clipped || m.receipt) && !app && h("small", {}, [m.ts?.length > 10 && clock(m.ts), m.clipped ? "cut off by the screen edge" : m.needs_review && "check who said this", m.receipt === "not delivered" && "did not send"].filter(Boolean).join(", "))));
      if (m.reactions?.length) out.push(h("p", { class: "react" + (me ? " me" : "") }, "Reacted " + face(m.reactions.join(" "))));
    }
    const long = !q.length && !wide["c" + c.pk] && out.length > 400;
    talk.replaceChildren(...(long ? [btn(`Show the ${(out.length - 300).toLocaleString("en-US")} earlier ones`, () => { wide["c" + c.pk] = 1; draw(); }), ...out.slice(-300)] : out.length ? out : [h("p", { class: "soft" }, q.length ? "No message has those words." : "No messages.")]));
  };
  draw();
  return h("div", {}, back("chats", "Chats"), top(c.show, [shortApp(c.app), c.group && "group", c.town, plural(c.messages.length, "message")].filter(Boolean).join(", ")),
    it && h("p", { class: "box", style: "margin-bottom:0.8rem" }, `Waiting on you for ${plural(it.days ?? 0, "day")}. `, h("button", { class: "plain", onclick: () => { answered(it); toast("Off the list", "Undo", () => answered(it, false)); } }, "I answered")),
    c.scam_level !== "none" && h("p", { class: "box bad", style: "margin-bottom:0.8rem" }, `${c.scam_level[0].toUpperCase() + c.scam_level.slice(1)}: ${c.scam_why.join(", ")}`), c.stop && h("p", { class: "box bad", style: "margin-bottom:0.8rem" }, "They asked you to stop. Leave this one alone."),
    c.open_questions.length ? h("div", { class: "box", style: "margin-bottom:0.8rem" }, h("h2", {}, "Still unanswered"), c.open_questions.map((x) => h("p", {}, face(x)))) : null,
    h("div", { class: "acts grow", style: "margin:0 0 0.9rem" }, !c.stop && btn("Write a reply", () => replyPad(it || { pk: c.pk, id: "", show: c.show, app: c.app, last: c.last_text || c.messages.filter((m) => m.side === "HER").at(-1)?.text || "", marks: c.no_reply_draft ? ["gave you her number: no draft"] : [], number: c.numbers[0]?.e164 || "", links: c.links, person: p }, c), "main", "edit"), appLinks({ ...c }, "btn"), btn("Copy or export", () => chatMenu(c), "", "share"), p && link("About " + p.name, to("person", personId(p)))),
    c.messages.length > 8 && h("div", { class: "find" }, icon("search"), h("input", { type: "search", placeholder: "Find in this chat", "aria-label": "Find in this chat", value: state.find, oninput: (e) => { state.find = e.target.value; draw(); } })), talk,
    h("p", { class: "soft", style: "margin-top:1.2rem" }, "Tap a message to fix it. ", c.notes.length ? "Notes: " + [...new Set(c.notes)].join("; ") + ". " : "", "From " + c.files.join(", ") + "."), h("div", { class: "acts" }, btn("Change the name", () => nameSheet(c), "", "edit")));
}
function msgMenu(c, m) {
  const f = { app: c.app, name: c.name, was: m.text, side: m.side, ts: m.ts || "" }, t = h("textarea", { rows: 3, value: m.text, "aria-label": "The words" });
  sheet(SIDE[m.side] ? `${SIDE[m.side]}${m.ts ? ", " + when(m.ts) : ""}` : "From the app", (shut) => [t, h("div", { class: "acts grow" }, btn("Save these words", () => { shut(); if (t.value.trim() && t.value !== m.text) fix({ ...f, do: "text", to: t.value.trim() }, "Fixed"); }, "main"), btn("Copy", () => { shut(); copy(m.text); }, "", "copy"), m.side !== "ME" && btn("I said this", () => { shut(); fix({ ...f, do: "side", to: "ME" }, "Moved to your side"); }), m.side !== "HER" && btn("They said this", () => { shut(); fix({ ...f, do: "side", to: "HER" }, "Moved to their side"); }), btn("Check this message", () => { shut(); state.check = m.text; state.checkNow = true; go("tool", "check"); }, "", "ask"), S.files.some((x) => x.name === m.file && isShot(x)) && btn("See the screenshot", () => seeShot(m.file), "", "pic"), btn("Read aloud", () => say(m.text), "", "play"), btn("Remove it", () => { shut(); fix({ ...f, do: "drop" }, "Removed"); }, "danger", "bin")),
    h("p", { class: "soft", style: "margin-top:0.9rem" }, "From " + m.file + ". This changes what this page keeps, not the chat in the app.")]);
}
const isShot = (f) => f.kind === "chat" && /\.(png|jpe?g|heic|webp)$/i.test(f.name);
async function seeShot(name) {
  const f = S.files.find((x) => x.name === name && isShot(x)), src = f && await pictureOf(f);
  sheet(name, src ? h("img", { src, alt: "The screenshot this was read from", style: "width:100%;border-radius:10px;display:block" }) : [h("p", {}, "The picture itself isn't kept. Turn on Keep a small copy of each screenshot in Settings, and new ones will show here."), h("div", { class: "acts" }, link("Settings", to("settings")))]);
}
function chatMenu(c) {
  const t = chatText(c), csv = "who,when,words\r\n" + c.messages.map((m) => [whoSaid(c, m), m.ts || "", m.text].map((x) => '"' + String(/^[=+\-@]/.test(x) ? "'" + x : x).replaceAll('"', '""') + '"').join(",")).join("\r\n");
  sheet("Copy or export", [h("div", { class: "acts grow" }, btn("Copy as text", () => copy(t), "", "copy"), btn("Copy to ask Claude", () => askClaude(c), "", "copy"), btn("Dated record, PDF", () => hand(`Messages with ${c.show}.pdf`, "application/pdf", chatRecord(c)), "", "doc"), btn("Save as text", () => hand(`${c.show}.txt`, "text/plain", t), "", "doc"), btn("Save as spreadsheet", () => hand(`${c.show}.csv`, "text/csv", csv), "", "chart"), btn("Print or save as PDF", () => window.print(), "", "doc"), btn("Read the last ones aloud", () => say(c.messages.slice(-4).map((m) => `${whoSaid(c, m, "You", "Someone")}: ${m.text}`).join(". ")), "", "play"))]);
}
function nameSheet(c) { const i = h("input", { type: "text", value: c.name, "aria-label": "Name", autocomplete: "off" }); sheet("Change the name", (shut) => [i, h("div", { class: "acts" }, btn("Save", () => { shut(); const v = i.value.trim(); if (v && v !== c.name) rename(c, v).then(() => go("chat", `${low(c.app)}|${low(v)}`)); }, "main")), h("p", { class: "soft", style: "margin-top:0.8rem" }, "Use this when the name was cut off or read wrong. Later screenshots with the old name join it too.")]); }

// ---------------------------------------------------------------- people
export function peopleView() {
  const ps = S.last?.people || []; if (!ps.length) return h("div", {}, top("People", "", searchBtn()), empty("Nobody yet", "Everyone you chat with shows up here once, with all their apps together.", pick("files", "Choose screenshots or video", "main", "pic")));
  const list = h("ul", { class: "rows" }), foot = h("div"), pks = new Map(waiting().list.map((i) => [i.pk, i])), tags = [...new Set(ps.flatMap((p) => metaOf(p).tags || []))].sort();
  const at = (p) => p.chats.map((i) => chatOf(i).last_ts || chatOf(i).shot || "").concat(p.rows.map((i) => S.last.result.inbox[i].when_iso || "")).sort().at(-1) || "";
  const draw = () => {
    const q = words(state.q), xs = ps.filter((p) => { const m = metaOf(p); return (!state.tag || (m.tags || []).includes(state.tag) || state.tag === "#pin" && m.pin || state.tag === "#num" && p.numbers.length) && (!q.length || q.every((x) => low([p.name, m.note, ...(m.tags || []), ...p.numbers.map((n) => n.pretty)].join(" ")).includes(x))); });
    xs.sort((a, b) => (metaOf(b).pin ? 1 : 0) - (metaOf(a).pin ? 1 : 0) || at(b).localeCompare(at(a)) || a.name.localeCompare(b.name));
    const [some, rest] = few("people", xs, 150, draw); foot.replaceChildren(...(rest ? [rest] : []));
    list.replaceChildren(...some.map((p) => { const m = metaOf(p), w = p.keys.map((k) => pks.get(k)).find(Boolean); return h("li", {}, h("a", { class: "row", href: to("person", personId(p)) }, letter(p.name), h("div", {}, h("b", {}, m.pin && icon("pin"), marked(p.name, q)), h("p", {}, p.apps.map(shortApp).join(" and "), p.numbers[0] && [", ", h("span", { class: "whole" }, p.numbers[0].pretty)], m.note ? ". " + m.note : "")), h("span", { class: "end" }, at(p) && dayName(at(p)), w && h("span", { class: "bad" }, h("br"), `${w.days ?? "?"} ${w.days === 1 ? "day" : "days"}`))));}));
    if (!xs.length) list.replaceChildren(h("li", {}, h("p", { style: "padding:1rem" }, "Nobody matches.")));
  };
  draw(); const t = (k, l) => chip(l, state.tag === k, () => { state.tag = state.tag === k ? "" : k; changed("view"); });
  return h("div", {}, top("People", plural(ps.length, "person", "people"), searchBtn()), h("div", { class: "find" }, icon("search"), h("input", { type: "search", placeholder: "Name, number, note or tag", "aria-label": "Search people", value: state.q, oninput: (e) => { state.q = e.target.value; draw(); } })), h("div", { class: "chips" }, t("", "Everyone"), t("#num", "With a number"), t("#pin", "Pinned"), tags.map((x) => t(x, x))), list, foot);
}
export function personView(k) {
  const p = personBy(k); if (!p) return h("div", {}, back("people", "People"), empty("They aren't here any more", "The file they came from was removed, or the name changed.", link("See everyone", to("people"))));
  const m = metaOf(p), cs = p.chats.map(chatOf), all = cs.flatMap((c) => c.messages.map((x) => ({ ...x, c }))), mine = all.filter((x) => x.side === "ME").length, hers = all.filter((x) => x.side === "HER").length, ts = all.map((x) => x.ts).filter(Boolean).sort(), stop = cs.some((c) => c.stop), w = waiting().list.filter((i) => p.keys.includes(i.pk)), pl = plans().filter((x) => p.keys.includes(x.pk) || low(x.name) === low(p.name)), rows = p.rows.map((i) => S.last.result.inbox[i]);
  const twin = S.last.people.find((o) => o !== p && o.chats.length && p.chats.length && o.name.includes(" ") && low(o.name) === low(p.name)), asked = cs.flatMap((c) => c.open_questions);
  const tagIn = h("input", { type: "text", placeholder: "Add a tag", "aria-label": "Add a tag", autocomplete: "off", onkeydown: (e) => { if (e.key === "Enter" && e.target.value.trim()) setMeta(p, { tags: [...new Set([...(m.tags || []), e.target.value.trim()])] }); }, onchange: (e) => { if (e.target.value.trim()) setMeta(p, { tags: [...new Set([...(m.tags || []), e.target.value.trim()])] }); } });
  return h("div", {}, back("people", "People"), top(p.name, p.apps.map(shortApp).join(" and "), h("button", { class: "round", "aria-label": m.pin ? "Unpin" : "Pin to the top", "aria-pressed": String(!!m.pin), onclick: () => setMeta(p, { pin: !m.pin }) }, icon("pin"))),
    stop && h("p", { class: "box bad", style: "margin-bottom:0.8rem" }, "They asked you to stop. Leave this one alone."),
    w.length ? h("ol", { class: "slips" }, w.map(slip)) : null,
    !stop && p.numbers.length ? h("section", {}, h("h2", {}, "Phone"), h("ul", { class: "rows" }, p.numbers.map((n) => h("li", {}, h("div", { class: "row two" }, h("div", {}, h("b", {}, n.pretty), h("p", {}, [n.area, n.check && "check the digits", n.saved && "saved as " + n.saved].filter(Boolean).join(", ") || "from your chat")), h("div", { class: "acts", style: "margin:0" }, link("Text", "sms:" + n.e164), link("Call", "tel:" + n.e164), btn("Save", () => cardFor(p.name, p.apps[0], n.e164))))))) ) : null,
    twin && h("p", { class: "box", style: "margin-top:0.9rem" }, `There's also a ${twin.name} in ${twin.apps.map(shortApp).join(" and ")}. `, h("button", { class: "plain", onclick: () => same(p, twin) }, "Same person, join them")),
    asked.length ? h("section", {}, h("h2", {}, "Asked you, still open"), h("div", { class: "box" }, asked.map((x) => h("p", {}, face(x))))) : null,
    cs.length ? h("section", {}, h("h2", {}, "Chats"), h("ul", { class: "rows" }, cs.map((c) => h("li", {}, h("a", { class: "row", href: to("chat", c.pk) }, icon("chat"), h("div", {}, h("b", {}, shortApp(c.app)), h("p", {}, (c.messages.at(-1)?.side === "ME" ? "You: " : "") + face(c.last_text || c.messages.at(-1)?.text))), h("span", { class: "end" }, plural(c.messages.length, "message"))))))) : null,
    rows.length ? h("section", {}, h("h2", {}, "Seen in your inbox"), h("div", { class: "box" }, rows.map((x) => h("p", {}, h("span", { class: "soft" }, `${shortApp(x.app)} ${x.when} `), (x.from_me ? "You: " : "") + face(x.preview || "not read"))))) : null,
    h("section", {}, h("h2", {}, "Your notes"), h("div", { class: "box" }, h("textarea", { rows: 3, placeholder: "Only on this phone. What you want to remember before you write back.", "aria-label": "Your note", value: m.note || "", oninput: (e) => jotMeta(p, { note: e.target.value.trim() }), onchange: (e) => setMeta(p, { note: e.target.value.trim() }) }), h("div", { class: "chips", style: "margin:0.7rem 0 0;padding:0;flex-wrap:wrap" }, (m.tags || []).map((t) => h("button", { type: "button", "aria-label": `Remove the tag ${t}`, onclick: () => setMeta(p, { tags: m.tags.filter((x) => x !== t) }) }, t + "  ×"))), tagIn)),
    pl.length ? h("section", {}, h("h2", {}, "Plans"), planRows(pl)) : null,
    all.length > 1 ? h("section", {}, h("h2", {}, "So far"), tiles([[String(hers), "from them"], [String(mine), "from you"], ts[0] && [dayName(ts[0]), "first message here"], ts.length && [dayName(ts.at(-1)), "last message"]].filter(Boolean))) : null,
    p.chats.length > 1 ? h("section", {}, h("details", { class: "more" }, h("summary", {}, "One timeline, every app"), all.filter((x) => x.ts).sort((a, b) => a.ts.localeCompare(b.ts)).map((x) => h("p", { style: "margin-top:0.35rem" }, h("span", { class: "soft" }, `${when(x.ts)}, ${shortApp(x.c.app)} `), h("b", {}, x.side === "ME" ? "You: " : ""), face(x.text))))) : null,
    h("div", { class: "acts" }, S.last.people.length > 1 && p.chats.length ? btn("Same person as...", () => joinSheet(p)) : null, p.chats.length > 1 && Object.keys(S.mine.aliases).length ? btn("Not the same person", () => apart(p)) : null, btn("Keep off the list", () => { S.mine.prefs.ignore = [S.mine.prefs.ignore, ...cs.map((c) => c.label), ...(cs.length ? [] : [p.name])].filter(Boolean).join(", "); saveMine(); redo(`${p.name} stays off the list. Undo it in Settings.`); })));
}
function joinSheet(p) { const list = h("ul", { class: "rows", style: "margin-top:0.7rem" }), others = S.last.people.filter((o) => o !== p && o.chats.length); let shut; const draw = (q) => list.replaceChildren(...others.filter((o) => low(o.name).includes(low(q))).slice(0, 40).map((o) => h("li", {}, h("button", { class: "row", onclick: () => { shut(); same(p, o); } }, letter(o.name), h("div", {}, h("b", {}, o.name), h("p", {}, o.apps.map(shortApp).join(" and "))), "")))); draw(""); shut = sheet(`${p.name} is the same person as`, [h("input", { type: "search", placeholder: "Search", "aria-label": "Search", oninput: (e) => draw(e.target.value) }), list]); }

// ---------------------------------------------------------------- plans
const planTitle = (p) => p.from === "you" ? p.name : `${p.name}${p.app ? ", " + shortApp(p.app) : ""}`;
export const plansIcs = (xs) => ics(xs.map((p) => ({ title: p.from === "you" ? p.name : `${p.name} (check: from a chat)`, text: p.text, at: p.time ? p.date + "T" + p.time : p.date, minutes: 120, unsure: p.from !== "you", alarm: true, lead: 120 })));
const planRows = (xs) => h("ul", { class: "rows" }, xs.map((p) => h("li", {}, h("button", { class: "row", onclick: () => planMenu(p) }, icon("cal"), h("div", {}, h("b", {}, planTitle(p)), h("p", {}, face(p.text))), h("span", { class: "end" }, dayName(p.date), p.time && h("br"), p.time && clock(p.date + "T" + p.time))))));
function planMenu(p) {
  const k = [p.name, p.date, p.time].join("|");
  sheet(planTitle(p), (shut) => [h("p", {}, face(p.text)), h("p", { class: "soft", style: "margin-top:0.4rem" }, `${dayName(p.date)}${p.time ? " at " + clock(p.date + "T" + p.time) : ", no time given"}${p.from === "chat" ? ". Read from a chat, so check it before you rely on it." : ""}`), h("div", { class: "acts grow" }, btn("Add to Calendar", () => { shut(); hand(`${p.name} ${p.date}.ics`, "text/calendar", plansIcs([p])); }, "main", "cal"), p.pk && link("See the chat", to("chat", p.pk)), btn("Remove", () => { shut(); if (p.from === "you") S.mine.plans = S.mine.plans.filter((x) => x.id !== p.id); else (S.mine.hidden ??= []).push(k); saveMine(); changed("plans"); }, "danger", "bin"))]);
  document.querySelectorAll("dialog a").forEach((a) => a.addEventListener("click", () => a.closest("dialog").close()));
}
export function plansView() {
  const all = plans(), [y, mo] = state.month.split("-").map(Number), first = new Date(y, mo - 1, 1), count = new Date(y, mo, 0).getDate(), by = {}; for (const p of all) (by[p.date] ??= []).push(p);
  const move = (n) => { state.month = local(new Date(y, mo - 1 + n, 15).getTime()).slice(0, 7); state.day = ""; changed("view"); }, cells = [...Array(first.getDay()).fill(0), ...Array.from({ length: count }, (_, i) => i + 1)], weeks = []; while (cells.length) weeks.push(cells.splice(0, 7)); while (weeks.at(-1).length < 7) weeks.at(-1).push(0);
  const shown = state.day ? by[state.day] || [] : all.filter((p) => p.date >= today()), past = all.filter((p) => p.date < today());
  return h("div", {}, top("Plans", all.length ? `${plural(all.filter((p) => p.date >= today()).length, "plan")} coming up` : "Days and times people mention land here.", h("button", { class: "round", "aria-label": "Add a plan", onclick: addPlan }, icon("plus"))),
    h("div", { class: "month" }, h("div", { style: "display:flex;justify-content:space-between;align-items:center" }, h("button", { class: "plain", onclick: () => move(-1), "aria-label": "Month before" }, icon("back")), h("h2", { "aria-live": "polite" }, first.toLocaleDateString("en-US", { month: "long", year: "numeric" })), h("button", { class: "plain", onclick: () => move(1), "aria-label": "Month after", style: "transform:scaleX(-1)" }, icon("back"))),
      h("table", {}, h("thead", {}, h("tr", {}, ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((d) => h("th", { scope: "col" }, d)))), h("tbody", {}, weeks.map((wk) => h("tr", {}, wk.map((d) => { if (!d) return h("td"); const iso = `${state.month}-${String(d).padStart(2, "0")}`, n = by[iso]?.length; return h("td", {}, h("button", { class: n ? "has" : "", "aria-current": iso === today() ? "date" : null, "aria-pressed": String(state.day === iso), "aria-label": `${dayName(iso)} ${d}, ${plural(n || 0, "plan")}`, onclick: () => { state.day = state.day === iso ? "" : iso; changed("view"); } }, String(d))); })))))),
    h("section", {}, h("h2", {}, state.day ? dayName(state.day) : "Coming up"), shown.length ? planRows(shown) : empty(state.day ? "Nothing that day" : "Nothing coming up", "When someone writes \"Friday at 7\", it shows up here with the message it came from.", btn("Add a plan", addPlan, "main"))),
    all.length ? h("div", { class: "acts" }, btn("Add all to Calendar", () => hand("plans.ics", "text/calendar", plansIcs(shown.length ? shown : all)), "", "cal"), S.mine.hidden?.length && btn(`Bring back ${plural(S.mine.hidden.length, "removed plan")}`, () => { S.mine.hidden = []; saveMine(); changed("plans"); })) : null, past.length && !state.day ? h("section", {}, h("details", { class: "more" }, h("summary", {}, `Past (${past.length})`), planRows(past.reverse()))) : null);
}
function addPlan() {
  const n = h("input", { type: "text", placeholder: "Coffee with Kim", autocomplete: "off" }), d = h("input", { type: "date", value: state.day || today() }), t = h("input", { type: "time", value: "19:00" }), w = h("input", { type: "text", placeholder: "Where, or anything else", autocomplete: "off" });
  sheet("Add a plan", (shut) => [field("What", n), field("Day", d), field("Time", t), field("Note", w), h("div", { class: "acts" }, btn("Add it", () => { if (!n.value.trim() || !d.value) return toast("Give it a name and a day"); S.mine.plans.push({ id: Date.now().toString(36), name: n.value.trim(), date: d.value, time: t.value, text: w.value.trim() || "Added by you" }); saveMine(); state.month = d.value.slice(0, 7); shut(); changed("plans"); toast("Added"); }, "main"))]);
}

// ---------------------------------------------------------------- search
let papers = null, asked = 0; export const freshSearch = () => { papers = null; asked++; };
export async function loadPapers() { const my = ++asked, got = []; for (const f of S.files.slice()) if (f.kind !== "chat") { const d = await fileData(f).catch(() => null); if (my !== asked) return; if (d) got.push({ f, lines: (f.kind === "voice" ? d.parts?.map((x) => x.text) : f.kind === "video" ? d.videos?.flatMap((v) => v.lines.map((x) => x.text)) : d.lines) || [] }); } papers = got; }
export function searchView() {
  const out = h("div"), input = h("input", { type: "search", id: "q", placeholder: "People, words, numbers, tools", "aria-label": "Search everything", autocomplete: "off", value: state.all || "", oninput: (e) => { state.all = e.target.value; draw(); } });
  const group = (t, xs, n) => xs.length ? h("section", {}, h("h2", {}, `${t} (${n ?? xs.length})`), h("ul", { class: "rows" }, xs)) : null, row = (href, ic, a, b, end) => h("li", {}, h("a", { class: "row", href }, typeof ic === "string" ? icon(ic) : ic, h("div", {}, h("b", {}, a), h("p", {}, b)), h("span", { class: "end" }, end || "")));
  const draw = () => {
    const raw = String(state.all || ""), q = words(raw), hit = (t) => q.every((x) => low(t).includes(x)), digits = raw.replace(/\D/g, "");
    if (!q.length) return out.replaceChildren(h("p", { class: "soft" }, "It looks through every message, inbox row, video, voice message, page of paper, note and plan you've added, and through this site's own tools and help."), group("Go to", GUIDE.places.slice(0, 13).map((g) => row(g.to, g.icon, g.name, g.what))));
    const r = S.last?.result, ps = (S.last?.people || []).filter((p) => { const m = metaOf(p); return hit([p.name, m.note, ...(m.tags || [])].join(" ")) || digits.length > 3 && p.numbers.some((n) => n.e164.includes(digits)); });
    const ms = (r?.chats || []).flatMap((c) => c.messages.filter((m) => hit(m.text) || digits.length > 5 && m.phones.some((n) => n.e164.includes(digits))).map((m) => ({ c, m }))).sort((a, b) => (b.m.ts || "").localeCompare(a.m.ts || "")), rows = (r?.inbox || []).filter((x) => hit(x.show + " " + x.preview)), pl = plans().filter((p) => hit(p.name + " " + p.text)), pages = (papers || []).flatMap(({ f, lines }) => lines.filter(hit).slice(0, 6).map((l) => ({ f, l }))), places = GUIDE.places.filter((g) => hit(g.name + " " + g.what + " " + (g.more || ""))), help = GUIDE.faq.filter((g) => hit(g[0] + " " + g[1]));
    const parts = [group("People", ps.slice(0, 12).map((p) => row(to("person", personId(p)), letter(p.name), marked(p.name, q), p.apps.map(shortApp).join(" and "))), ps.length), group("Messages", ms.slice(0, 60).map(({ c, m }) => h("li", {}, h("a", { class: "row", href: to("chat", c.pk), onclick: () => { state.find = raw; } }, letter(c.show), h("div", {}, h("b", {}, c.show), h("p", {}, m.side === "ME" ? "You: " : "", marked(face(m.text), q))), h("span", { class: "end" }, m.ts ? dayName(m.ts) : shortApp(c.app))))), ms.length), group("Inbox rows", rows.slice(0, 20).map((x) => row(personBy(x.pk) ? to("person", personId(personBy(x.pk))) : to("chats"), letter(x.show), x.show, marked(x.preview, q), x.when)), rows.length), group("Plans", pl.slice(0, 12).map((p) => row(to("plans"), "cal", p.name, marked(p.text, q), dayName(p.date)))), group("Videos, voice and paper", pages.slice(0, 40).map(({ f, l }) => row(to("file", f.id), f.kind === "voice" ? "mic" : f.kind === "video" ? "film" : "doc", f.name, marked(l, q))), pages.length), group("On this site", places.slice(0, 8).map((g) => row(g.to, g.icon, g.name, g.what))), group("Questions", help.slice(0, 6).map((g) => row(to("guide"), "ask", g[0], g[1])))].filter(Boolean);
    out.replaceChildren(...(parts.length ? parts : [empty("Nothing found", `Nothing here has "${raw}" in it. Try one word, or part of it.`)]));
  };
  if (!papers) loadPapers().then(() => { if (out.isConnected && state.all) draw(); });
  draw(); setTimeout(() => { if (!matchMedia("(pointer: coarse)").matches || !state.all) input.focus({ preventScroll: true }); }, 60);
  return h("div", {}, top("Search"), h("div", { class: "find" }, icon("search"), input), out);
}

// ---------------------------------------------------------------- insights
const mid = (xs) => { const a = [...xs].sort((x, y) => x - y); return a.length ? a.length % 2 ? a[(a.length - 1) / 2] : (a[a.length / 2 - 1] + a[a.length / 2]) / 2 : null; };
const span = (m) => m === null ? "none yet" : m < 60 ? `${Math.max(1, Math.round(m))} min` : m < 48 * 60 ? `${Math.round(m / 6) / 10} hours` : `${Math.round(m / 144) / 10} days`;
export function insightsView() {
  const cs = (S.last?.result.chats || []).filter((c) => !c.group && (!state.iapp || c.app === state.iapp)), all = S.last?.result.chats || [], apps = appsOf(all.filter((c) => !c.group)), from = state.days ? local(Date.now() - (state.days - 1) * 864e5).slice(0, 10) : "";
  const ms = cs.flatMap((c) => c.messages.filter((m) => (m.side === "ME" || m.side === "HER") && m.kind !== "reaction" && !(m.event && m.kind !== "call")).map((m) => ({ ...m, c }))), dated = ms.filter((m) => m.ts && m.ts.slice(0, 10) >= from && m.ts.slice(0, 10) <= today());
  if (!dated.length) return h("div", {}, top("Insights"), filterRow(apps), empty(ms.length ? "No dated messages in this stretch" : "Nothing to count yet", ms.length ? "Pick a longer stretch. Screenshots only have dates when the app shows them; downloads and logs always do." : "Add a message download or a log. They carry the date and time of every message.", link("Connect the apps", to("connect"))));
  const days = {}, start = state.days ? from : dated.map((m) => m.ts.slice(0, 10)).sort()[0], len = Math.min(400, dayDiff(today(), start) + 1), step = len > 62 ? 7 : 1, col = [];
  for (const m of dated) { const d = m.ts.slice(0, 10); (days[d] ??= [0, 0])[m.side === "ME" ? 0 : 1]++; }
  for (let i = 0; i < len; i += step) { const v = [0, 0], a = local(new Date(start + "T12:00").getTime() + i * 864e5).slice(0, 10); for (let j = 0; j < step; j++) { const x = days[local(new Date(start + "T12:00").getTime() + (i + j) * 864e5).slice(0, 10)]; if (x) { v[0] += x[0]; v[1] += x[1]; } } col.push({ label: new Date(a + "T12:00").toLocaleDateString("en-US", { month: "short", day: "numeric" }), long: (step > 1 ? "Week of " : "") + dayName(a), values: v }); }
  const hours = Array.from({ length: 24 }, (_, i) => ({ label: i % 12 || 12, long: `${i % 12 || 12} ${i < 12 ? "AM" : "PM"}`, tick: i % 6 === 0 ? `${i % 12 || 12} ${i < 12 ? "AM" : "PM"}` : "", values: [0, 0] })); for (const m of dated) if (m.ts.length > 10) hours[+m.ts.slice(11, 13)].values[m.side === "ME" ? 0 : 1]++;
  const wk = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((d) => ({ label: d, tick: d, long: d, values: [0, 0] })); for (const m of dated) wk[new Date(m.ts.slice(0, 10) + "T12:00").getDay()].values[m.side === "ME" ? 0 : 1]++;
  const heatRows = Array.from({ length: 7 }, () => Array(24).fill(0)); for (const m of dated) if (m.ts.length > 10) heatRows[new Date(m.ts.slice(0, 10) + "T12:00").getDay()][+m.ts.slice(11, 13)]++;
  const before = state.days ? ms.filter((m) => { const d = (m.ts || "").slice(0, 10); return d && d < from && d >= local(new Date(from + "T12:00").getTime() - state.days * 864e5).slice(0, 10); }).length : 0, starts = [0, 0], each = new Map();
  for (const c of cs) { let prev = 0; const e = { me: 0, them: 0, gaps: [], last: "" }; let turn = null; for (const m of c.messages) { if (!m.ts || !["ME", "HER"].includes(m.side) || m.kind === "reaction" || m.ts.slice(0, 10) < from) continue; const t = new Date(m.ts.length > 10 ? m.ts : m.ts + "T12:00").getTime(); if (!prev || t - prev > 12 * 36e5) starts[m.side === "ME" ? 0 : 1]++; prev = t; e[m.side === "ME" ? "me" : "them"]++; e.last = m.ts; if (m.ts.length > 15) { if (turn && turn.side !== m.side && m.side === "HER") e.gaps.push((t - turn.t) / 6e4); if (!turn || turn.side !== m.side) turn = { side: m.side, t }; } } if (e.me + e.them) each.set(c, e); }
  const gaps = [], theirs = []; for (const c of cs) { let last = null; for (const m of c.messages) { if (!m.ts || m.ts.length < 16 || !["ME", "HER"].includes(m.side) || m.kind === "reaction") continue; if (last && last.side !== m.side) { const g = (new Date(m.ts) - new Date(last.first)) / 6e4; if (g >= 0 && m.ts.slice(0, 10) >= from) (m.side === "ME" ? gaps : theirs).push(g); } if (!last || last.side !== m.side) last = { side: m.side, first: m.ts }; } }
  const w = waiting().list.filter((i) => !state.iapp || i.app === state.iapp), ages = [["Today", 0, 0], ["1 to 2 days", 1, 2], ["3 to 6 days", 3, 6], ["1 to 2 weeks", 7, 13], ["Longer", 14, 9999]].map(([l, a, b]) => [l, w.filter((i) => (i.days ?? 0) >= a && (i.days ?? 0) <= b).length]);
  const per = Object.entries(dated.reduce((o, m) => { o[m.c.show] = (o[m.c.show] || 0) + 1; return o; }, {})).sort((a, b) => b[1] - a[1]).slice(0, 8), byApp = appsOf(dated.map((m) => m.c)).map((a) => [shortApp(a), dated.filter((m) => m.c.app === a).length]).sort((a, b) => b[1] - a[1]), kinds = Object.entries(dated.reduce((o, m) => { const k = { text: "Words", emoji: "Emoji only", photo: "Photos", voice: "Voice", video: "Video", gif: "GIFs", sticker: "Stickers", call: "Calls", link: "Links" }[m.kind] || "Other"; o[k] = (o[k] || 0) + 1; return o; }, {})).sort((a, b) => b[1] - a[1]);
  const me = dated.filter((m) => m.side === "ME").length, sides = ["You", "Them"];
  return h("div", {}, top("Insights", "Counted on this phone from what you've added.", searchBtn()), filterRow(apps),
    tiles([[dated.length.toLocaleString("en-US"), before ? `messages, ${dated.length >= before ? `${(dated.length - before).toLocaleString("en-US")} more` : `${(before - dated.length).toLocaleString("en-US")} fewer`} than the ${state.days} days before` : "messages"], [`${Math.round(100 * me / dated.length)}%`, "written by you"], [span(mid(gaps)), "your usual time to answer"], [span(mid(theirs)), "their usual time"], [String(w.length), "waiting on you now"], [starts[0] + starts[1] ? `${Math.round(100 * starts[0] / (starts[0] + starts[1]))}%` : "none yet", "of talks started by you"]]),
    h("div", { class: "plots" }, columns(step > 1 ? "Messages each week" : "Messages each day", col, sides), columns("Time of day", hours, sides), columns("Day of the week", wk, sides), heat("The busy hours", heatRows), w.length ? bars("How long people have waited", ages, "people") : null, bars("Who you talk with most", per, "messages"), byApp.length > 1 ? bars("By app", byApp, "messages") : null, kinds.length > 1 ? bars("What gets sent", kinds, "messages") : null), h("section", {}, h("h2", {}, "Person by person"), grid(["Who", "Messages", "Yours", "Their usual time", "Last"], [...each].sort((a, b) => b[1].me + b[1].them - a[1].me - a[1].them).slice(0, 40).map(([c, e]) => [h("a", { href: to("chat", c.pk) }, c.show), String(e.me + e.them), `${Math.round(100 * e.me / (e.me + e.them))}%`, span(mid(e.gaps)), dayName(e.last)]))));
}
const filterRow = (apps) => h("div", { class: "chips" }, [[7, "7 days"], [30, "30 days"], [90, "90 days"], [0, "Everything"]].map(([n, t]) => chip(t, state.days === n, () => { state.days = n; changed("view"); })), apps.length > 1 && apps.map((a) => chip(shortApp(a), state.iapp === a, () => { state.iapp = state.iapp === a ? "" : a; changed("view"); })));
