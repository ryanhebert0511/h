// Bills, letters and other pages: what each one is, what it asks for and by when. And photos of pages made into one searchable PDF.
import { $, h, icon, low, plural, local, today, dayDiff, dayName, when, toast, hand, sheet, btn, link, field, empty } from "./core.js?v=f948b7fcce08";
import { S, LOOK, fileData, saveMine, changed, saveFiles } from "./state.js?v=f948b7fcce08";
import { wordsIn, getReady } from "./engine.js?v=f948b7fcce08";
import { top, to, pick, ics, back } from "./views.js?v=f948b7fcce08";
import { Pdf, scanPage } from "./pdf.js?v=f948b7fcce08";

const DUE = /\b(due|pay(?:ment)? by|respond by|reply by|return by|no later than|not later than|deadline|expires?|expiration|renew(?:al)? by|on or before|must be received|postmarked)\b/i, MEET = /\b(appointment|scheduled|hearing|visit|your next)\b/i, LATE = /\b(late fee|after|past due|previous|last payment|was due)\b/i;
const calm = (t) => /\p{Ll}/u.test(t) ? t : t.toLowerCase().replace(/[\p{L}\d']+/gu, (w, i) => i && /^(of|the|and|for|in|at|on|to|a)$/.test(w) ? w : /[aeiouy]/.test(w) ? w[0].toUpperCase() + w.slice(1) : w.toUpperCase());   // no shouting
export function facts(d) {                             // -> { who, kind, total, due }
  const ls = d.lines || [], all = ls.join("\n"), f = d.found || {}, line = (x) => ls[+x.line - 1] || "";
  const kind = /\b(receipt|thank you for your (?:purchase|payment|order)|change due|subtotal)\b/i.test(all) && !/\b(amount|payment|balance|total) due\b/i.test(all) ? "Receipt" : /\b(hearing|determination|appeal|respond by|notice of|denied|approved)\b/i.test(all) ? "Notice" : /\b(amount|payment|balance|total) due\b|\bpay(?:ment)? by\b|\bbill(?:ing)? date\b|\binvoice\b|\bstatement date\b/i.test(all) ? "Bill" : /\bappointment\b/i.test(all) ? "Appointment" : /^\s*dear\b/im.test(all) ? "Letter" : "Page";
  const who = ls.slice(0, 8).map((x) => x.trim()).find((x) => (x.match(/\p{L}/gu) || []).length >= 4 && (x.match(/\d/g) || []).length < 4 && !/^(statement|invoice|bill|page|dear|account|date|receipt|notice|total|amount|questions|to|from|re)\b/i.test(x)) || "";
  const near = (f.dates || []).filter((x) => /^\d{4}-\d\d-\d\d$/.test(x.value)).map((x) => { const a = line(x), b = ls[+x.line - 2] || "", here = DUE.test(a) || !/\d/.test(b) && DUE.test(b), meet = MEET.test(a) || !/\d/.test(b) && MEET.test(b); return { v: x.value, score: (here ? 4 : 0) + (meet ? 3 : 0) - (LATE.test(a) ? 3 : 0) }; }).filter((x) => x.score > 0).sort((a, b) => b.score - a.score || a.v.localeCompare(b.v))[0];
  const t = f.total?.[0]?.value || (kind !== "Letter" && f.amounts?.length === 1 ? f.amounts[0].value : "");
  return { who: calm(who.replace(/\s+/g, " ").slice(0, 48)), kind, total: t && !isNaN(t) ? +t : null, due: near?.v || "" };
}
export const paperOf = (f) => ({ ...(f.facts || {}), ...(S.mine.papers?.[f.id] || {}) });
export const setPaper = (id, v) => { (S.mine.papers ??= {})[id] = { ...S.mine.papers[id], ...v }; saveMine(); changed("papers"); };
export async function fillFacts() {                    // pages read before this version had none
  let n = 0; for (const f of S.files) if (f.kind === "paper" && !f.facts) { const d = await fileData(f).catch(() => null); f.facts = d ? facts(d) : {}; n++; }
  if (n) { saveFiles(); changed("papers"); }
}
export const money = (n) => n === null || n === undefined || n === "" || isNaN(n) ? "" : (+n).toLocaleString("en-US", { style: "currency", currency: "USD" });
export const dueWords = (iso) => { const n = dayDiff(iso, today()); return n < 0 ? `${plural(-n, "day")} late` : n === 0 ? "due today" : n === 1 ? "due tomorrow" : n < 15 ? `due in ${n} days` : `due ${dayName(iso)}`; };
export const openPapers = () => S.files.filter((f) => f.kind === "paper").map((f) => ({ f, p: paperOf(f) })).filter((x) => !x.p.done);
export const dueSoon = (days = 14) => openPapers().filter((x) => x.p.due && dayDiff(x.p.due, today()) <= days).sort((a, b) => a.p.due.localeCompare(b.p.due));
export const paperRow = ({ f, p }) => h("li", {}, h("a", { class: "row", href: to("file", f.id) }, icon("doc"), h("div", {}, h("b", {}, p.who || f.name), h("p", {}, [p.kind, p.who && f.name].filter(Boolean).join(", "))), h("span", { class: "end" }, money(p.total), p.due && !p.done && h("span", { class: dayDiff(p.due, today()) < 3 ? "bad" : "" }, h("br"), dueWords(p.due)), p.done && h("span", { class: "ok" }, h("br"), "done"))));
export const duesIcs = (xs) => ics(xs.map(({ f, p }) => ({ title: `${p.kind === "Appointment" ? "" : "Due: "}${p.who || f.name}${p.total ? ` ${money(p.total)}` : ""}`, text: `From ${f.name}`, at: p.due + "T09:00", minutes: 30, alarm: true, lead: 1440 })));
export function papersView() {
  const all = S.files.filter((f) => f.kind === "paper").map((f) => ({ f, p: paperOf(f) })); if (all.some((x) => !x.f.facts)) fillFacts();
  const add = h("div", { class: "acts grow" }, btn("Add pages", () => $("papers").click(), "main", "plus"), link("Photos to one PDF", to("tool", "scan"), "btn"));
  if (!all.length) return h("div", {}, top("Papers", "Bills, letters and forms, with what they ask for and by when."), empty("No papers yet", "Take a photo of a bill or letter, or pick a PDF or Word file. It finds who it's from, the total and the due date.", btn("Add pages", () => $("papers").click(), "main", "plus"), link("Photos to one PDF", to("tool", "scan"))));
  const open = all.filter((x) => !x.p.done), due = open.filter((x) => x.p.due).sort((a, b) => a.p.due.localeCompare(b.p.due)), rest = open.filter((x) => !x.p.due), done = all.filter((x) => x.p.done), owed = open.filter((x) => x.p.kind === "Bill").reduce((n, x) => n + (+x.p.total || 0), 0), cell = (x) => { const t = String(x ?? ""); return '"' + (/^[=+\-@]/.test(t) ? "'" + t : t).replaceAll('"', '""') + '"'; };
  const part = (t, xs) => xs.length ? h("section", {}, h("h2", {}, t), h("ul", { class: "rows" }, xs.map(paperRow))) : null;
  return h("div", {}, top("Papers", [plural(all.length, "page"), owed && `${money(owed)} in open bills`, due[0] && `next one ${dueWords(due[0].p.due)}`].filter(Boolean).join(", ") + "."), add, part("With a date", due), part("No date found", rest), part("Done", done),
    h("div", { class: "acts" }, due.length ? btn("Put the dates in Calendar", () => hand("papers.ics", "text/calendar", duesIcs(due)), "", "cal") : null, btn("Save as spreadsheet", () => hand("papers.csv", "text/csv", ["from,kind,total,due,done,file,added", ...all.map(({ f, p }) => [p.who, p.kind, p.total ?? "", p.due, p.done ? "yes" : "", f.name, f.added.slice(0, 10)].map(cell).join(","))].join("\r\n") + "\r\n"), "", "chart")), h("p", { class: "soft", style: "margin-top:0.9rem" }, "Read from the page by a program, so check a total or date against the paper before you act on it. Open one to change it."));
}
export function paperFacts(f) {                        // the box on top of one page: what it is, with a way to put it right
  const p = paperOf(f), row = (a, b) => h("tr", {}, h("th", { scope: "row" }, a), h("td", {}, b));
  const edit = () => sheet("What this page is", (shut) => { const w = h("input", { type: "text", value: p.who || "", autocomplete: "off" }), k = h("select", {}, ["Bill", "Notice", "Letter", "Receipt", "Appointment", "Page"].map((x) => h("option", { value: x, selected: x === p.kind }, x))), t = h("input", { type: "text", inputmode: "decimal", value: p.total ?? "", autocomplete: "off" }), d = h("input", { type: "date", value: p.due || "" }); return [field("From", w), field("Kind", k), field("Total", t), field("Due or on", d), h("div", { class: "acts" }, btn("Save", () => { const n = t.value.replace(/[^\d.]/g, ""); shut(); setPaper(f.id, { who: w.value.trim(), kind: k.value, total: n ? +n : null, due: d.value }); toast("Saved"); }, "main"))]; });
  return h("div", { class: "box", id: "facts" }, h("table", { class: "table" }, h("tbody", {}, row("From", p.who || "Not found"), row("Kind", p.kind || "Page"), p.total !== null && p.total !== undefined && row("Total", money(p.total)), p.due && row(p.kind === "Bill" ? "Due" : "Date", p.done ? dayName(p.due) : h("span", { class: dayDiff(p.due, today()) < 3 ? "bad" : "" }, `${dayName(p.due)}, ${dueWords(p.due)}`)))), h("div", { class: "acts" }, btn(p.done ? "Not done yet" : "Mark as done", () => { setPaper(f.id, { done: p.done ? "" : local() }); toast(p.done ? "Open again" : "Done", "Undo", () => setPaper(f.id, { done: p.done || "" })); }, p.done ? "" : "main", "check"), btn("Change it", edit, "", "edit"), p.due && !p.done && btn("Remind me", () => hand("reminder.ics", "text/calendar", duesIcs([{ f, p }])), "", "cal")));
}

// ---------------------------------------------------------------- photos of pages -> one PDF that can be searched
let shots = [];
export const addShots = (files) => { for (const f of files) shots.push({ f, url: URL.createObjectURL(f) }); };
export function scanTool() {
  const said = h("p", { class: "soft", role: "status", style: "margin-top:0.7rem" }), grey = h("input", { type: "checkbox", role: "switch", checked: !!LOOK.get().grey, onchange: (e) => LOOK.set({ grey: e.target.checked }) }), name = h("input", { type: "text", value: `Scan ${local().slice(0, 10)}`, autocomplete: "off" }), redraw = () => changed("view");
  const run = async (e) => {
    const b = e.currentTarget; b.disabled = true; const pdf = new Pdf(name.value.trim() || "Scan"); let words = 0;
    try {
      said.textContent = "Getting the reader ready"; await getReady();
      for (const [i, s] of shots.entries()) {
        said.textContent = `Reading page ${i + 1} of ${shots.length}`;
        const im = new Image(); im.src = s.url; await im.decode().catch(() => { throw new Error(`${s.f.name || "a picture"} can't be opened on this phone`); });
        const k = Math.min(1, 2200 / Math.max(im.naturalWidth, im.naturalHeight)), w = Math.round(im.naturalWidth * k), H = Math.round(im.naturalHeight * k), c = document.createElement("canvas"); c.width = w; c.height = H; const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, w, H); g.drawImage(im, 0, 0, w, H);
        const lines = await wordsIn(c, w, H); words += lines.flat().length;
        if (grey.checked) { const d = g.getImageData(0, 0, w, H), q = d.data; for (let j = 0; j < q.length; j += 4) { const y = 0.299 * q[j] + 0.587 * q[j + 1] + 0.114 * q[j + 2], v = Math.max(0, Math.min(255, (y - 60) * 1.5)); q[j] = q[j + 1] = q[j + 2] = v; } g.putImageData(d, 0, 0); }
        const blob = await new Promise((y) => c.toBlob(y, "image/jpeg", grey.checked ? 0.6 : 0.8)); scanPage(pdf, new Uint8Array(await blob.arrayBuffer()), w, H, lines); c.width = c.height = 0;
      }
      said.textContent = `${plural(shots.length, "page")}, ${plural(words, "word")} you can search.`; await hand((name.value.trim() || "Scan") + ".pdf", "application/pdf", pdf.done());
    } catch (x) { said.textContent = "Stopped: " + x.message; } b.disabled = false;
  };
  const move = (i, n) => { const [s] = shots.splice(i, 1); shots.splice(i + n, 0, s); redraw(); };
  return h("div", {}, btn(shots.length ? "Add more photos" : "Choose photos of the pages", () => $("pages").click(), shots.length ? "" : "main big", "pic"),
    shots.length ? [h("ol", { class: "rows", id: "shots", style: "margin-top:0.9rem" }, shots.map((s, i) => h("li", {}, h("div", { class: "row shot" }, h("img", { src: s.url, alt: `Page ${i + 1}`, loading: "lazy" }), h("div", {}, h("b", {}, `Page ${i + 1}`), h("p", {}, s.f.name || "photo")), h("div", { class: "acts", style: "margin:0" }, i > 0 && h("button", { "aria-label": `Move page ${i + 1} up`, onclick: () => move(i, -1) }, "Up"), i < shots.length - 1 && h("button", { "aria-label": `Move page ${i + 1} down`, onclick: () => move(i, 1) }, "Down"), h("button", { "aria-label": `Take page ${i + 1} out`, onclick: () => { URL.revokeObjectURL(s.url); shots.splice(i, 1); redraw(); } }, "Out")))))), field("Name of the file", name), h("label", { class: "switch", style: "margin-top:0.6rem" }, h("span", {}, "Gray with more contrast, a smaller file"), grey), h("div", { class: "acts grow" }, btn("Make the PDF", run, "main big", "doc"), btn("Clear the pages", () => { shots.forEach((s) => URL.revokeObjectURL(s.url)); shots = []; redraw(); })), said] : null,
    h("p", { class: "soft", style: "margin-top:0.8rem" }, "The words go in invisibly behind each photo, so you can search the file and copy from it wherever it goes."));
}
