// The front page: what this is, a small working demonstration, things to try at once, and a way to every screen.
import { $, h, icon, btn, link, plural, copy, toast, today, size, codes } from "./core.js?v=9e84d16a818a";
import { S } from "./state.js?v=9e84d16a818a";
import { top, to, go, pick, ui } from "./views.js?v=9e84d16a818a";
import { GUIDE, GROUPS } from "./guide.js?v=9e84d16a818a";
import { home, phone, setup, start as install } from "./setup.js?v=9e84d16a818a";
import { counted, offDay, nextWorkday, letters } from "./words.js?v=9e84d16a818a";
import { startDemo } from "./more.js?v=9e84d16a818a";

// ---------------------------------------------------------------- a chat is read, and a slip comes out of it
function scene() {
  const msg = (t, me, box) => h("p", { class: (me ? "me" : "") + (box ? " hit" : "") }, t), tick = (t, on) => h("li", { class: on ? "yes" : "" }, t);
  return h("div", { class: "scene", "aria-hidden": "true" },
    h("div", { class: "sc-phone" }, h("b", {}, "Kim Lee"), msg("Fixed! It was the fuel line like you said"), msg("Told you. Next one is a beer", true), msg("That was fun. What are you up to Saturday?", false, true), msg("I have two tickets for the game", false, true), h("i", { class: "sc-beam" })),
    h("div", { class: "sc-slip" }, h("div", { class: "to" }, h("h2", {}, "Kim Lee"), h("div", { class: "age" }, h("b", {}, "3"), h("span", {}, "days")), h("p", { class: "soft" }, "Messages, 3:12 PM")), h("p", { class: "said" }, "I have two tickets for the game"), h("ul", { class: "ticks" }, tick("Called"), tick("Asked a question", true), tick("Gave a number"), tick("Wants to meet", true))));
}
// ---------------------------------------------------------------- three small tools that answer at once
function tryNow() {
  const box = h("div", { class: "box", id: "trybox" }), tabs = [["Count the days", days], ["Make a QR code", code], ["Count letters", count]], bar = h("div", { class: "chips", role: "group", "aria-label": "Pick one to try" }, tabs.map(([n, f], i) => h("button", { type: "button", "aria-pressed": String(!i), onclick: (e) => { [...bar.children].forEach((b) => b.setAttribute("aria-pressed", String(b === e.currentTarget))); box.replaceChildren(...f()); } }, n)));
  function days() {
    const n = h("input", { type: "number", inputmode: "numeric", min: 0, max: 9999, value: 30, "aria-label": "How many days", oninput: () => draw() }), out = h("p", { class: "bigday", role: "status" }), more = h("p", { class: "soft" });
    const draw = () => { const d = counted(today(), Math.max(0, Math.min(9999, Math.round(+n.value) || 0))), off = offDay(d), say = (s, o) => new Date(s + "T00:00").toLocaleDateString("en-US", o); out.textContent = say(d, { weekday: "long", month: "long", day: "numeric", year: "numeric" }); more.textContent = off ? `It's ${off}. The next working day is ${say(nextWorkday(d), { weekday: "long", month: "long", day: "numeric" })}.` : "A working day."; }; draw();
    return [h("div", { class: "inline" }, n, h("span", {}, "days from today is")), out, more, h("p", {}, link("Working days, weeks, months and the calendar", to("tool", "days"), ""))];
  }
  function code() {
    const t = h("input", { type: "text", value: "https://ryanhebert0511.github.io/h/ocr/", "aria-label": "What the code should say", autocomplete: "off", autocapitalize: "none", spellcheck: "false", oninput: () => { clearTimeout(t.w); t.w = setTimeout(draw, 200); } }), c = h("canvas", { class: "tryqr", role: "img", "aria-label": "The QR code" });
    const draw = async () => { try { const { draw: make } = await codes(), m = make(t.value || " "), s = Math.max(2, Math.floor(400 / (m.length + 8))), W = (m.length + 8) * s; c.width = c.height = W; const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, W, W); g.fillStyle = "#18203a"; m.forEach((r, y) => r.forEach((on, x) => { if (on) g.fillRect((x + 4) * s, (y + 4) * s, s, s); })); } catch (e) { toast(e.signal ? e.message : "That's too long for one code"); } }; draw();
    return [t, c, h("p", {}, link("Wi-Fi codes, contact codes, and what a code really says", to("tool", "qr"), ""))];
  }
  function count() {
    const out = h("p", { class: "bigday", role: "status" }), t = h("textarea", { rows: 2, value: "Is that your boat, or do you just fish off it?", "aria-label": "A text to count", oninput: () => draw() }), draw = () => { const n = letters(t.value); out.textContent = n <= 50 ? `${n} of 50. It fits.` : `${n}. That's ${n - 50} over 50.`; out.classList.toggle("bad", n > 50); }; draw();
    return [h("p", {}, "A first message in Facebook Dating has room for 50."), t, out, h("p", {}, link("Other limits, and tidying a text", to("tool", "tidy"), ""))];
  }
  box.replaceChildren(...days()); return h("section", { id: "trynow" }, h("h2", {}, "Try something now"), h("p", { class: "soft", style: "margin-bottom:0.6rem" }, "These three answer at once, right here."), bar, box);
}
const IN = [
  ["pic", "Screenshots", "PNG, JPEG or HEIC, light or dark", "Facebook Dating, Messenger, Messages, WhatsApp, Hinge, Tinder, Bumble, Instagram and Match. Chats and inboxes."],
  ["film", "Screen recordings and videos", "MOV and MP4, up to two hours", "Scroll through a chat while recording and every message comes out once. Any other video gives its words with times."],
  ["zip", "Downloads and backups", "zip, folder, JSON, HTML, chat.db, sms.db", "Facebook's own download, Messenger's encrypted chats, and the message database of a Mac or an iPhone backup."],
  ["plug", "Alerts as they come in", "live.txt, written by Shortcuts", "Three small automations note who wrote, and when."],
  ["mic", "Voice messages", "M4A, MP3, WAV, or record right here", "Speech to text in English, up to ten minutes."],
  ["doc", "Paper", "Photos, PDF, Word, text", "Bills, letters and forms, scanned ones too, with totals and due dates."],
  ["qr", "Codes", "QR codes in a picture", "Shows where a code really goes before you open it."],
];
const OUT = [["o-slip", "Slips", "Who is waiting on you, for how long, and what they want", "#today"], ["o-cal", "A calendar", "Every day and time people mentioned", "#plans"], ["o-line", "A timeline", "Messages, papers and your own notes in one order", "#timeline"], ["o-rec", "A dated record", "One chat as a PDF, numbered, with the file's fingerprint", "#chats"], ["o-bind", "A binder", "PDFs, photos and records in one file with page numbers", "#tool/binder"], ["o-grid", "Spreadsheets", "Papers, chats, or a table out of a picture", "#tool/table"]];
const drawing = (k) => h("span", { class: "od " + k }, ...({ "o-slip": [h("i"), h("i"), h("i")], "o-cal": Array.from({ length: 12 }, () => h("i")), "o-line": [h("i"), h("i"), h("i")], "o-rec": [h("i"), h("i"), h("i"), h("i")], "o-bind": [h("i"), h("i"), h("i")], "o-grid": Array.from({ length: 9 }, () => h("i")) }[k]));
export const places = (skip) => GROUPS.map(([g, name]) => { const xs = GUIDE.places.filter((p) => p.g === g && p.to !== skip); return h("section", { class: "index" }, h("h2", {}, name), h("ul", { class: "rows" }, xs.map((p) => h("li", {}, h("a", { class: "row", href: p.to }, icon(p.icon), h("div", {}, h("b", {}, p.name), h("p", {}, p.what)), ""))))); });
export function startView(first) {
  const mine = home(), s = setup(), done = mine && s.tools === 3;
  return h("div", { id: first ? "welcome" : "front" }, top("See who's waiting on you", "Give it chat screenshots, a screen recording or a message download. It lists everyone who wrote and got no answer, and remembers them for next time."),
    scene(), pick("files", "Choose screenshots or video", "main big", "pic"), h("div", { class: "acts grow" }, btn("Paste a screenshot", () => window.ocr.paste(), "", "copy"), btn("Message download or log", () => $("sources").click(), "", "zip"), btn("Voice message", () => $("sound").click(), "", "mic"), btn("Page, PDF or Word file", () => $("papers").click(), "", "doc")),
    !done && phone() ? h("section", { class: "band", id: "band" }, h("h2", {}, mine ? "One tap adds the tools" : "Put it all on this phone"), h("p", {}, mine ? "The app is here. Three typed tools for a-Shell go with it." : "One tap installs the tools and brings you back. Then the icon goes on your Home Screen, and the rest comes by itself."), h("div", { class: "acts" }, btn("Install everything", () => { go("install"); install(); }, "main", "down"), link("How it works", to("install"), "plain"))) : null,
    h("section", {}, h("h2", {}, "Look around first"), h("p", {}, "Fill it with made-up people to see every screen. Nothing of yours is touched."), h("div", { class: "acts" }, btn("Try it with made-up people", startDemo, "", "people"))),
    tryNow(),
    h("section", {}, h("h2", {}, "What goes in"), h("ul", { class: "rows ins" }, IN.map(([ic, t, k, d]) => h("li", {}, h("div", { class: "row" }, icon(ic), h("div", {}, h("b", {}, t), h("p", { class: "kinds" }, k), h("p", {}, d)), ""))))),
    h("section", {}, h("h2", {}, "What comes out"), h("ul", { class: "outs" }, OUT.map(([k, t, d, u]) => h("li", {}, h("a", { href: u }, drawing(k), h("b", {}, t), h("span", {}, d)))))),
    h("section", {}, h("h2", {}, "It stays on this phone"), h("ol", { class: "path" }, h("li", {}, icon("pic"), h("b", {}, "Your file"), h("span", {}, "Opened where it is")), h("li", {}, icon("device"), h("b", {}, "The reader"), h("span", {}, "Runs inside this page")), h("li", {}, icon("slip"), h("b", {}, "Your list"), h("span", {}, "Kept on this phone"))), h("p", {}, "Nothing is uploaded, there is no account, and no other site is asked for anything. It only reads: it never sends a message for you."), h("p", { style: "margin-top:0.5rem" }, link("Set a passcode or Face ID", to("backup"), ""))),
    h("section", {}, h("h2", {}, "Made to last"), h("dl", { class: "facts" }, [["No signal needed", "After the first run every screen and tool works in airplane mode."], ["Its own parts", "The letter reader, the video reader, the speech model and the PDF tools are kept on this same site and checked one by one against their fingerprints."], ["Safe updates", "A new version takes over only when every file arrived whole. If one didn't, the old version stays."], ["Your data opens anywhere", "A backup is one plain file you can read, or a scrambled one with your passcode. Everything else saves as PDF, spreadsheet, calendar or contact files."], ["Plain web pages", "No app store, no framework and no company behind it that can switch it off. All of the code is open."]].map(([a, b]) => [h("dt", {}, a), h("dd", {}, b)])), h("p", { style: "margin-top:0.7rem" }, link("See the code", "https://github.com/ryanhebert0511/h/tree/main/ocr", "", { target: "_blank", rel: "noopener" }), ", ", link("check it on this phone", to("check"), ""), ".")),
    h("div", { id: "index" }, places(first ? "#today" : "#start")),
    h("section", {}, h("h2", {}, "Asked most often"), GUIDE.faq.slice(0, 5).map(([q, a]) => h("details", { class: "more" }, h("summary", {}, q), h("p", {}, a))), h("p", { style: "margin-top:0.8rem" }, link(`All ${GUIDE.faq.length} questions, every feature and what's new`, to("guide"), ""))),
    h("p", { class: "soft", style: "margin-top:2rem" }, `OCR Plus ${window.ocr?.version || ""}. `, link("Notices", "NOTICES.txt", "")));
}
