// The reply pad: a place to write an answer, with a few starters. It copies and opens the app. It never sends.
import { h, icon, copy, toast, sheet, btn, link, dayName, clock, today, dayDiff, low, face, local } from "./core.js?v=315f9fa0b3dd";
import { S, saveMine, changed, answered, waiting, personBy, metaOf } from "./state.js?v=315f9fa0b3dd";
const metaKey = (p, it) => p ? p.keys.find((x) => S.mine.meta[x]) || p.keys[0] : it.pk;
import { shortApp, chatText, cardFor } from "./views.js?v=315f9fa0b3dd";
import { letters } from "./words.js?v=315f9fa0b3dd";

const own = (t, it) => t.replaceAll("{name}", () => (it.show || "").replace(/ \d+$/, "").split(" ")[0]).replaceAll("{number}", () => S.mine.prefs.number || "").replace(/\s+/g, " ").trim();
export function ideas(it, c) {                         // starters drawn from what the last messages say
  const out = [], last = it.last || "", ms = c?.messages || [], since = []; for (let i = ms.length - 1; i >= 0 && ms[i].side !== "ME"; i--) since.unshift(ms[i]);
  const plan = since.flatMap((m) => m.plans || []).filter((p) => p.date >= today()).at(-1), at = plan?.time ? ` at ${clock(plan.date + "T" + plan.time).replace(":00", "")}` : "";
  if (plan) { const d = dayName(plan.date), next = new Date(plan.date + "T12:00"); next.setDate(next.getDate() + 1); out.push(`${d}${at} works for me. Want to pick the place or should I?`, `I can't do ${d}. How about ${next.toLocaleDateString("en-US", { weekday: "long" })}${at}?`); }
  if (it.marks?.some((m) => /called and you missed/.test(m))) out.push("Sorry I missed your call. Is now a good time?");
  if ((it.days || 0) >= 3) out.push("Sorry for the slow answer. These last few days got away from me.");
  if (/\b(photo|picture|pic)\b/i.test(last) && !/\?/.test(last)) out.push("That's a good one. Where was that?");
  if (/\b(good morning|morning)\b/i.test(last)) out.push("Good morning! How's your day looking?"); else if (/\b(good night|goodnight)\b/i.test(last)) out.push("I fell asleep on you. How did your day turn out?");
  if (/\bhow (are|have) you|how'?s it going|how was your\b/i.test(last)) out.push("Doing well, thanks for asking. How about you?");
  const mine = ms.filter((m) => m.side === "ME").map((m) => m.text.replace(/\D/g, "")).join(" "), num = String(S.mine.prefs.number || "").replace(/\D/g, "").slice(-10);
  if (num.length === 10 && it.app !== "Messages" && !mine.includes(num)) out.push("My days and nights have been all over with projects and travel. Easier to catch me by text: {number}. No pressure.");
  return [...new Set(out)].slice(0, 5);
}
export const askClaude = (c, it) => copy(`Here is my ${shortApp(c.app)} chat with ${c.show}, oldest first.${it ? ` The last message has waited ${it.days ?? "a few"} days.` : ""} Give me three short answers to the last message in my own voice. Don't make anything up about me or what we said. If this person gave me a phone number, tell me that first and don't write an answer.\n\n${chatText(c)}`, "Copied. Paste it into Claude.");
export function replyPad(it, c, anyway) {
  const p = it.person || personBy(it.pk), k = metaKey(p, it), m = p ? metaOf(p) : S.mine.meta[k] || {}, gave = it.marks?.some((x) => /gave you her number/.test(x)), stop = c?.stop, scam = c?.scam_level && c.scam_level !== "none", app = (it.links || c?.links || [])[0], name = it.show;
  if (stop) return sheet(name, [h("p", {}, "They asked you to stop, so there's no reply to write here.")]);
  if (gave && !anyway) return sheet(name, (shut) => [h("p", {}, "This one gave you a number. Save the card and text from there."), h("div", { class: "acts grow" }, it.number && btn("Save contact card", () => { shut(); cardFor(name, it.app, it.number); }, "main", "person"), it.number && link("Text", "sms:" + it.number, "btn"), btn("Write a reply anyway", () => { shut(); replyPad(it, c, true); }))]);
  const box = h("textarea", { rows: 4, value: m.draft || "", placeholder: "Write it here. It's kept until you send it.", "aria-label": "Your reply", oninput: () => keep() });
  const first = it.app === "Facebook Dating" && !(c?.messages || []).some((x) => x.side === "ME"), size = h("p", { class: "counter soft", role: "status" }), count = () => { const n = letters(box.value.trim()); size.textContent = !n ? "" : first ? `${n} of 50, the room a first message has in Dating` : `${n}`; size.classList.toggle("bad", first && n > 50); }; setTimeout(count, 0);
  const keep = () => { count(); if (!k) return; S.mine.meta[k] = { ...S.mine.meta[k], draft: box.value.trim() }; clearTimeout(keep.t); keep.t = setTimeout(() => { keep.t = 0; saveMine(); }, 300); };
  const put = (t) => { box.value = box.value.trim() ? box.value.trimEnd() + " " + own(t, it) : own(t, it); keep(); box.focus(); }, lines = h("div", { class: "lines" });
  const draw = () => lines.replaceChildren(...[...ideas(it, c).map((t) => btn(own(t, it), () => put(t))), ...(S.mine.lines || []).map((t) => h("span", { class: "mineline" }, btn(own(t, it), () => put(t)), h("button", { "aria-label": "Remove this line: " + t, onclick: () => { S.mine.lines = S.mine.lines.filter((x) => x !== t); saveMine(); draw(); } }, icon("bin"))))]); draw();
  const words = () => { if (!box.value.trim()) { toast("Write something first"); return false; } copy(box.value.trim(), "Copied. Paste it in the chat."); return true; };
  sheet(`Answer ${name}`, (shut) => [h("p", { class: "soft", style: "margin-bottom:0.6rem" }, face(it.last || "")), scam && h("p", { class: "bad", style: "margin-bottom:0.6rem" }, `Careful: ${c.scam_level}. ${c.scam_why[0] || ""}`), box, size,
    h("div", { class: "acts grow" }, app ? h("a", { class: "btn main", href: app[1], ...(app[1].startsWith("http") ? { target: "_blank", rel: "noopener" } : {}), onclick: () => { if (box.value.trim()) words(); } }, `Copy and open ${app[0]}`) : btn("Copy it", words, "main", "copy"), waiting().list.some((x) => x.id === it.id) && btn("I sent it", () => { box.value = ""; keep(); shut(); answered(it); toast(`${name} is off the list`, "Undo", () => answered(it, false)); }, "", "check")),
    h("h3", { style: "margin-top:1.1rem" }, "Starters"), h("p", { class: "soft" }, "Tap one to put it in the box, then make it yours."), lines,
    h("div", { class: "acts" }, btn("Keep my words as a line", () => { const t = box.value.trim(); if (!t) return toast("Write something first"); S.mine.lines = [...new Set([...(S.mine.lines || []), t])].slice(-30); saveMine(); draw(); toast("Kept"); }, "", "pin"), c && btn("Copy the chat to ask Claude", () => askClaude(c, it), "", "copy"))], { done: () => { if (keep.t) { clearTimeout(keep.t); saveMine(); } changed("meta"); } });
}
