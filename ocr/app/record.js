// Papers made from what the page keeps: a dated record of one chat, and a one-page sheet for the day.
import { local, plural, dayName, clock, today, dayDiff, low } from "./core.js?v=315f9fa0b3dd";
import { S, waiting, plans } from "./state.js?v=315f9fa0b3dd";
import { Sheet } from "./pdf.js?v=315f9fa0b3dd";
import { shortApp, whoSaid } from "./views.js?v=315f9fa0b3dd";
import { dueSoon, dueWords, money } from "./papers.js?v=315f9fa0b3dd";
const full = (iso) => iso ? new Date(iso.length === 10 ? iso + "T00:00" : iso).toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", year: "numeric" }) : "";
export function chatRecord(c) {
  const p = new Sheet(`Messages with ${c.show}`), ms = c.messages, days = ms.map((m) => m.ts).filter(Boolean).sort(), files = c.files.map((n) => S.files.find((f) => f.name === n) || { name: n }), doubt = ms.filter((m) => m.needs_review || m.clipped).length, fixes = S.mine.fixes.filter((f) => low(f.app) === low(c.app) && [low(c.name), low(c.show)].some((n) => n === low(f.name) || n === low(f.to)));
  p.say(`Messages with ${c.show}`, { size: 19, bold: true }).say([`App: ${c.app || "not known"}`, days.length ? `From ${full(days[0].slice(0, 10))} to ${full(days.at(-1).slice(0, 10))}` : "No dates were shown", `${plural(ms.length, "message")}, numbered in order`, `Made on ${full(local().slice(0, 10))} at ${clock(local())} with OCR Plus ${window.ocr.version}`].join("\n"), { gap: 6, grey: 0.25 }).rule(9);
  p.say("Where it comes from", { size: 12, bold: true, gap: 4, keep: 3 });
  for (const f of files) {
    p.say(`${f.name}${f.taken ? `, file dated ${full(f.taken.slice(0, 10))}, ${clock(f.taken)}` : ""}${f.sha ? `\nSHA-256 ${f.sha}` : f.id ? "\nNo fingerprint: added by an older version, as a folder, or by pasting" : "\nThis file is no longer kept here"}`, { size: 9, gap: 3, grey: 0.25 });
    for (const w of f.was || []) p.say(`An earlier copy of it, ${w.name}, read ${full(w.added.slice(0, 10))}${w.sha ? `\nSHA-256 ${w.sha}` : ""}`, { size: 9, gap: 2, grey: 0.25, left: 14 });
  }
  p.say(`Read by a program from the files above${doubt ? `. A star marks ${plural(doubt, "message")} it was not sure of` : ""}. Compare it with the original files before relying on it.${fixes.length ? ` ${plural(fixes.length, "change")} made by hand, listed at the end.` : ""}`, { size: 9, gap: 5, grey: 0.25 }).rule(9);
  let day = "";
  ms.forEach((m, i) => {
    const d = (m.ts || "").slice(0, 10); if (d && d !== day) { day = d; p.say(full(d), { size: 11, bold: true, gap: 9, keep: 3 }); }
    const who = whoSaid(c, m, "Me", "Not sure who");
    p.say(`${who}${m.ts?.length > 10 ? `, ${clock(m.ts)}` : ""}${m.needs_review || m.clipped ? " *" : ""}: ${m.text}${m.reactions?.length ? ` [reacted ${m.reactions.join(" ")}]` : ""}`, { gap: 3, left: 34, side: `${i + 1}.` });
  });
  if (fixes.length) { p.rule(12).say("Changed by hand", { size: 12, bold: true, gap: 4, keep: 3 }); for (const f of fixes) p.say(f.do === "rename" ? `Name "${f.name}" changed to "${f.to}"` : f.do === "drop" ? `Removed: "${f.was}"` : f.do === "side" ? `"${f.was}" moved to ${f.to === "ME" ? "my" : "their"} side` : `"${f.was}" changed to "${f.to}"`, { size: 9.5, gap: 3 }); }
  if (p.lost.n) p.say(`${plural(p.lost.n, "letter")} from another alphabet could not be printed and show as a question mark.`, { size: 9, gap: 8, grey: 0.35 });
  return p.done((n, of) => `Messages with ${c.show}, page ${n} of ${of}`);
}
export function daySheet() {
  const p = new Sheet(`Day sheet ${today()}`), w = waiting(), soon = plans().filter((x) => x.date >= today() && dayDiff(x.date, today()) <= 7), due = dueSoon(14), head = (t) => p.say(t, { size: 13, bold: true, gap: 12, keep: 3 });
  p.say(full(today()), { size: 20, bold: true }).say(`${plural(w.list.length, "person is", "people are")} waiting on you, ${plural(soon.length, "plan")} this week, ${plural(due.length, "paper")} with a date coming.`, { gap: 5, grey: 0.25 }).rule(8);
  head("Answer"); if (!w.list.length) p.say("Nobody is waiting.", { gap: 3 });
  w.list.slice(0, 40).forEach((i) => p.say(`${i.show}, ${shortApp(i.app)}, ${i.days ?? "?"} ${i.days === 1 ? "day" : "days"}${i.town ? `, ${i.town}` : ""}\n"${i.last}"${i.meta.draft ? `\nDraft: ${i.meta.draft}` : ""}${i.meta.note ? `\nNote: ${i.meta.note}` : ""}`, { gap: 6, left: 20, side: "[  ]", keep: 2 }));
  if (w.list.length > 40) p.say(`and ${w.list.length - 40} more`, { gap: 5, left: 20 });
  head("Plans, next 7 days"); if (!soon.length) p.say("Nothing yet.", { gap: 3 }); soon.forEach((x) => p.say(`${dayName(x.date)}${x.time ? `, ${clock(x.date + "T" + x.time)}` : ""}: ${x.name}\n${x.text}`, { gap: 5, left: 20, side: "[  ]", keep: 2 }));
  if (due.length) { head("Papers"); due.forEach(({ f, p: q }) => p.say(`${q.who || f.name}, ${dueWords(q.due)}${q.total ? `, ${money(q.total)}` : ""}`, { gap: 5, left: 20, side: "[  ]" })); }
  return p.done((n, of) => `OCR Plus day sheet, page ${n} of ${of}`);
}
