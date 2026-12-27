// Videos, voice messages, pages of paper, plain pictures, covering things up, checking one message, phone numbers.
import { $, h, icon, copy, hand, toast, btn, link, field, empty, plural, clock as clockOf, when, face, size, sure, say, sheet } from "./core.js?v=8bf5c1cd40ef";
import { S, fileData, remove, summary, held, read, pictureOf, isPic } from "./state.js?v=8bf5c1cd40ef";
import { paperFacts, paperOf, scanTool } from "./papers.js?v=8bf5c1cd40ef";
import { python, getReady, wordsIn, openPicture } from "./engine.js?v=8bf5c1cd40ef";
import { top, back, pick, to, go, ui, cardFor, ics } from "./views.js?v=8bf5c1cd40ef";
import { local, dayName } from "./core.js?v=8bf5c1cd40ef";

export const TOOLS = [["video", "film", "Words in a video", "Every word a video or screen recording shows, with times and subtitles"], ["voice", "mic", "Voice message to text", "Speech from a sound file or a recording, in English"], ["paper", "doc", "Read a page", "A bill, letter, PDF or Word file: the words, totals, dates and numbers in it"], ["scan", "doc", "Photos to one PDF", "Pages you photographed, as one file you can search and copy from"], ["text", "pic", "Picture to text", "Just the words in a picture, ready to copy"], ["cover", "cover", "Cover up names and numbers", "Black out words in a screenshot before you share it"], ["check", "ask", "Check a message", "What one message says: a plan, a question, a number, a scam sign, or the app talking"], ["numbers", "phone", "Phone numbers", "Where an area code is, and a contact card from any text"], ["qr", "qr", "QR codes", "See where a code goes before you open it, or make one"]];
export const toolsView = () => h("div", {}, top("Tools", "Each one works on this phone. Nothing is uploaded."), h("ul", { class: "rows" }, TOOLS.map(([k, ic, t, d]) => h("li", {}, h("a", { class: "row", href: to("tool", k) }, icon(ic), h("div", {}, h("b", {}, t), h("p", {}, d)), "")))));
const clock = (t) => `${Math.floor((t || 0) / 60)}:${String(Math.floor((t || 0) % 60)).padStart(2, "0")}`;
const stem = (n) => n.replace(/\.[^.]+$/, "");
const srtTime = (t) => { const ms = Math.round(t * 1000), p = (n, w = 2) => String(n).padStart(w, "0"); return `${p(Math.floor(ms / 36e5))}:${p(Math.floor(ms / 6e4) % 60)}:${p(Math.floor(ms / 1000) % 60)},${p(ms % 1000, 3)}`; };
const kept = (kinds) => S.files.filter((f) => kinds.includes(f.kind));
const fileRows = (fs) => fs.length ? h("section", {}, h("h2", {}, "Read before"), h("ul", { class: "rows" }, fs.map((f) => h("li", {}, h("a", { class: "row", href: to("file", f.id) }, icon({ voice: "mic", video: "film", paper: "doc", chat: "chat" }[f.kind]), h("div", {}, h("b", {}, f.name), h("p", {}, summary(f))), h("span", { class: "end" }, dayName(f.added))))))) : null;
export function toolView(k) {
  const t = TOOLS.find((x) => x[0] === k); if (!t) return toolsView();
  return h("div", {}, back("tools", "Tools"), top(t[2], t[3] + "."), { video, voice, paper, scan: scanTool, text, cover, check, numbers, qr }[k]());
}
const video = () => h("div", {}, pick("files", "Choose a video", "main big", "film"), h("p", { class: "soft", style: "margin-top:0.6rem" }, "Recordings of a chat go into Chats. Any other video gives its words. MOV and MP4 work, up to about two hours."), fileRows(kept(["video"])));
let rec = null;
const stopRec = () => { try { rec?.m.state !== "inactive" && rec?.m.stop(); } catch { /* it had ended */ } };
async function record(e) {                             // the microphone, straight to words; the sound is dropped when the page closes
  const b = e.currentTarget, line = b.nextSibling; if (rec) return stopRec();
  let s; try { s = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch (x) { return toast(x.name === "NotAllowedError" ? "The microphone is off for this page. Tap the page settings button by the address to allow it" : "No microphone could be used"); }
  const type = ["audio/mp4", "audio/webm;codecs=opus", "audio/webm"].find((t) => MediaRecorder.isTypeSupported(t)) || "", m = new MediaRecorder(s, type ? { mimeType: type } : {}), bits = [], t0 = Date.now(); rec = { m };
  const tick = setInterval(() => { const n = Math.floor((Date.now() - t0) / 1000); line.textContent = `Recording, ${clock(n)}`; if (n >= 590 || !b.isConnected) stopRec(); }, 250);
  m.ondataavailable = (x) => { if (x.data.size) bits.push(x.data); };
  m.onstop = () => { clearInterval(tick); s.getTracks().forEach((t) => t.stop()); rec = null; b.replaceChildren(icon("mic"), "Record now"); line.textContent = ""; const kind = (m.mimeType || type || "audio/mp4").split(";")[0], f = new File(bits, `Recorded ${local().slice(0, 16).replace("T", " ").replace(":", ".")}.${kind.includes("mp4") ? "m4a" : "webm"}`, { type: kind }); f.asSound = true; if (Date.now() - t0 < 700 || !f.size) return toast("That was too short"); window.ocr.read([f]); };
  m.start(1000); b.replaceChildren(icon("check"), "Stop and write it down"); line.textContent = "Recording, 0:00";
}
const voice = () => h("div", {}, pick("sound", "Choose a recording", "main big", "mic"), navigator.mediaDevices?.getUserMedia && window.MediaRecorder ? h("div", { style: "margin-top:0.6rem" }, btn("Record now", record, "big", "mic"), h("p", { class: "soft", role: "status", style: "margin-top:0.4rem" })) : null, h("p", { class: "soft", style: "margin-top:0.6rem" }, "To catch a voice message, start a screen recording, play the message out loud, then pick the recording here. Up to ten minutes. The first time downloads about 55 MB, so use Wi-Fi."), fileRows(kept(["voice"])));
const paper = () => h("div", {}, pick("papers", "Choose a page, PDF or Word file", "main big", "doc"), h("p", { class: "soft", style: "margin-top:0.6rem" }, "Several at once is fine. Scanned PDFs are read as pictures, a few seconds a page."), fileRows(kept(["paper"])));

// ---------------------------------------------------------------- one kept file
const FOUND = { total: "Total", dates: "Dates", amounts: "Amounts", sum: "All amounts added", phones: "Phone numbers", emails: "Email", links: "Links", addresses: "Addresses", refs: "Account and invoice numbers", tracking: "Tracking numbers", codes: "Codes", times: "Times", handles: "Names and tags", fields: "Labels", vins: "Car numbers", todo: "Lists" };
export function fileView(id) {
  const f = S.files.find((x) => x.id === id); if (!f) return h("div", {}, back("files", "Files"), empty("That file isn't here", "It may have been removed.", link("See all files", to("files"))));
  const body = h("div", {}, h("p", { class: "soft" }, "Opening it"));
  fileData(f).then((d) => { if (!d) return body.replaceChildren(empty("Its words are gone", "The browser cleared them. Add the file again.")); body.replaceChildren(...({ voice: voiceBody, paper: paperBody, video: videoBody }[f.kind] || chatBody)(f, d).filter(Boolean)); }).catch((e) => body.replaceChildren(empty("Couldn't open it", e.message)));
  return h("div", {}, back("files", "Files"), top(f.name, `${summary(f)[0].toUpperCase() + summary(f).slice(1)}. Added ${when(f.added)}.`), body, h("div", { class: "acts" }, btn("Remove this file", () => sure("Remove it?", "What was read from it leaves this page. The file on your phone stays where it is.", "Remove", async () => { await remove(f.id); go("files"); }), "danger", "bin")));
}
const lines = (xs) => h("div", { class: "box" }, xs.map(([t, w]) => h("p", { style: "margin-top:0.35rem" }, t && h("span", { class: "soft" }, t + "  "), face(w))));
function voiceBody(f, d) {
  const all = d.parts.map((p) => p.text).join(" "), srt = d.parts.map((p, i) => `${i + 1}\n${srtTime(p.from)} --> ${srtTime(p.to || p.from + 3)}\n${p.text}\n`).join("\n"), file = held.get(f.id);
  return [lines(d.parts.map((p) => [clock(p.from), p.text])), h("div", { class: "acts grow" }, btn("Copy the words", () => copy(all), "main", "copy"), btn("Save as text", () => hand(stem(f.name) + ".txt", "text/plain", all + "\n"), "", "doc"), btn("Save as subtitles", () => hand(stem(f.name) + ".srt", "application/x-subrip", srt), "", "film"), btn("Check this message", () => { ui.check = all; go("tool", "check"); }, "", "ask")), h("p", { class: "soft", style: "margin-top:0.8rem" }, "Heard by a small speech model. Check names and numbers against the recording."), file && h("audio", { controls: true, src: URL.createObjectURL(file), style: "width:100%;margin-top:0.8rem" })];
}
function videoBody(f, d) {
  const clips = (S.last?.clips || []).filter((c) => c.from === f.id), file = held.get(f.id);
  return d.videos.flatMap((v, i) => [v.notes.length ? h("p", { class: "soft" }, v.notes.join("; ")) : null, lines(v.lines.map((x) => [clock(x.t), x.text])), h("div", { class: "acts grow" }, btn("Copy the words", () => copy(v.lines.map((x) => x.text).join("\n")), "main", "copy"), clips[i] && btn("Save with times", () => hand(stem(f.name) + ".txt", "text/plain", clips[i].words + "\n"), "", "clock"), clips[i] && btn("Save as subtitles", () => hand(stem(f.name) + ".srt", "application/x-subrip", clips[i].srt), "", "film"), file && btn("Write down what's said too", () => read([new File([file], stem(f.name) + " (sound).m4a", { type: "audio/mp4", lastModified: file.lastModified })], "", window.ocr.show).then(() => go("tool", "voice")), "", "mic"))]);
}
function paperBody(f, d) {
  const found = Object.entries(FOUND).filter(([k]) => d.found?.[k]?.length && !(k === "sum" && d.found.total) && !(k === "total" && paperOf(f).total) && !(k === "times" && d.found.times.length > 12)), text = d.lines.join("\n"), dates = (d.found?.dates || []).filter((x) => /^\d{4}-\d\d-\d\d$/.test(x.value));
  return [paperFacts(f), found.length ? h("div", { class: "box" }, h("table", { class: "table" }, h("tbody", {}, found.map(([k, t]) => h("tr", {}, h("th", { scope: "row" }, t), h("td", {}, d.found[k].slice(0, 12).map((x) => h("div", {}, k === "phones" ? h("a", { href: "tel:" + x.value }, x.shown || x.value) : k === "emails" ? h("a", { href: "mailto:" + x.value }, x.value) : k === "dates" ? `${x.shown}${dates.includes(x) && x.shown !== x.value ? ` (${dayName(x.value)})` : ""}` : x.shown || x.value)), d.found[k].length > 12 && h("small", {}, `and ${d.found[k].length - 12} more`))))))) : null, h("div", { class: "acts grow" }, btn("Copy the words", () => copy(text), "main", "copy"), btn("Save as text", () => hand(stem(f.name) + ".txt", "text/plain", text + "\n"), "", "doc"), dates.length ? btn("Put a date in Calendar", () => sheet("Which date?", dates.slice(0, 8).map((x) => btn(`${dayName(x.value)}: ${d.lines[+x.line - 1]?.slice(0, 60) || x.shown}`, () => hand(`${stem(f.name)} ${x.value}.ics`, "text/calendar", ics([{ title: stem(f.name), text: d.lines[+x.line - 1] || "", at: x.value + "T09:00", minutes: 30, alarm: true }])), "big"))), "", "cal") : null, d.hidden && btn("Copy without private details", () => copy(d.hidden.join("\n"), "Copied with numbers, emails, cards and codes blanked"), "", "cover"), btn("Read it aloud", () => say(text), "", "play")), h("section", {}, h("h2", {}, "The words"), h("div", { class: "box", style: "white-space:pre-wrap" }, text))];
}
const shotBox = (f) => { const b = h("div", { style: "margin-top:0.9rem" }); if (isPic(f)) pictureOf(f).then((u) => { if (u) b.append(h("img", { src: u, alt: "The screenshot this was read from", style: "max-width:100%;border-radius:10px;display:block" })); }); return b; };
const chatBody = (f, d) => [h("div", { class: "box" }, d.screens.filter((s) => s.type === "chat").slice(0, 200).map((s) => h("p", {}, h("b", {}, s.name || "Name not read"), `, ${s.app || "chat"}, ${plural(s.messages.length, "message")}`)), d.screens.filter((s) => s.type !== "chat").map((s) => h("p", {}, `An inbox with ${plural(s.rows.length, "row")}`))), h("div", { class: "acts" }, link("See the chats", to("chats"), "btn main")), shotBox(f), f.sha && h("details", { class: "more" }, h("summary", {}, "Fingerprint of the file"), h("p", { class: "soft" }, "SHA-256. The same file always gives the same one, so it proves which file this was read from."), h("code", { class: "cmd" }, f.sha))];

// ---------------------------------------------------------------- picture to text
let shot = null;
export function usePicture(file) { shot = { file, url: URL.createObjectURL(file) }; }
function text() {
  const out = h("div");
  const run = async () => { out.replaceChildren(h("p", { class: "soft", role: "status" }, "Reading the words")); try { const im = await image(), ls = (await wordsIn(im, im.naturalWidth, im.naturalHeight)).map((l) => l.map((w) => w.text).join(" ")), t = h("textarea", { rows: Math.min(18, ls.length + 2), value: ls.join("\n"), "aria-label": "The words in the picture" }); out.replaceChildren(ls.length ? t : empty("No words found", "Try a sharper or bigger picture."), ls.length ? h("div", { class: "acts grow" }, btn("Copy the words", () => copy(t.value), "main", "copy"), btn("As one paragraph", () => { t.value = t.value.replace(/-\n(?=[a-z])/g, "").replace(/\s*\n\s*/g, " "); }), btn("Save as text", () => hand(stem(shot.file.name) + ".txt", "text/plain", t.value), "", "doc"), btn("Read it aloud", () => say(t.value), "", "play")) : null); } catch (e) { out.replaceChildren(empty("Couldn't read it", e.message)); } };
  if (shot) run();
  return h("div", {}, pick("picture", shot ? "Choose another picture" : "Choose a picture", shot ? "" : "main big", "pic"), shot && h("img", { src: shot.url, alt: "The picture you chose", style: "max-width:100%;max-height:16rem;border-radius:8px;margin:0.8rem 0;display:block" }), out);
}
async function image() { const im = new Image(); im.src = shot.url; await im.decode().catch(() => { throw new Error("This phone can't open that picture."); }); return im; }

// ---------------------------------------------------------------- covering things up: solid black, drawn into a new picture
const PRIVATE = [/^[+(]?\d[\d().\-]{5,}\d$/, /@/, /^\$?\d{1,3}(,\d{3})+(\.\d\d)?$/, /^(https?:|www\.)/i];
function cover() {
  const out = h("div"), names = h("input", { type: "text", placeholder: "Names to cover, separated by commas", autocomplete: "off", value: ui.cover || "", oninput: (e) => { ui.cover = e.target.value; mark(); } });
  let ws = [], im, mark = () => {};
  const run = async () => {
    out.replaceChildren(h("p", { class: "soft", role: "status" }, "Finding the words")); 
    try {
      im = await image(); const W = im.naturalWidth, H = im.naturalHeight; ws = (await wordsIn(im, W, H, "11")).flat();
      const box = h("div", { class: "cover" }, h("img", { src: shot.url, alt: "Your picture. Tap a word to cover it." }));
      const isPhone = (i) => { let s = ""; const on = []; for (let k = i; k < Math.min(ws.length, i + 4); k++) { if (!/^[+(]?[\d().\-]+$/.test(ws[k].text) || Math.abs(ws[k].y - ws[i].y) > ws[i].h) break; s += ws[k].text.replace(/\D/g, ""); on.push(k); if (s.length >= 10 && s.length <= 11) return on; } return []; };
      const auto = new Set(); ws.forEach((w, i) => { if (PRIVATE.some((r) => r.test(w.text))) auto.add(i); isPhone(i).forEach((k) => auto.add(k)); });
      const pad = (w) => Math.max(2, w.h * 0.18);
      ws.forEach((w, i) => { const p = pad(w); w.b = h("button", { type: "button", "aria-pressed": String(auto.has(i)), "aria-label": w.text, style: `left:${100 * (w.x - p) / W}%;top:${100 * (w.y - p) / H}%;width:${100 * (w.w + 2 * p) / W}%;height:${100 * (w.h + 2 * p) / H}%`, onclick: () => { w.hand = true; w.b.setAttribute("aria-pressed", String(w.b.getAttribute("aria-pressed") !== "true")); } }); box.append(w.b); });
      mark = () => { const list = (ui.cover || "").toLowerCase().split(",").flatMap((x) => x.trim().split(/\s+/)).filter((x) => x.length > 1); ws.forEach((w, i) => { if (!w.hand) w.b.setAttribute("aria-pressed", String(auto.has(i) || list.some((n) => w.text.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "").startsWith(n)))); }); }; mark();
      const top_ = h("input", { type: "checkbox", checked: false });
      const save = async () => { const c = document.createElement("canvas"); c.width = W; c.height = H; const g = c.getContext("2d"); g.drawImage(im, 0, 0); g.fillStyle = "#000"; ws.forEach((w) => { if (w.b.getAttribute("aria-pressed") === "true") { const p = pad(w); g.fillRect(w.x - p, w.y - p, w.w + 2 * p, w.h + 2 * p); } }); if (top_.checked) g.fillRect(0, 0, W, Math.round(H * 0.125)); const b = await new Promise((y) => c.toBlob(y, "image/png")); hand(stem(shot.file.name) + " covered.png", "image/png", new File([b], stem(shot.file.name) + " covered.png", { type: "image/png" })); };
      out.replaceChildren(h("p", { class: "soft", style: "margin-top:0.8rem" }, `${plural(ws.length, "word")} found. Phone numbers, emails and links are covered already. Tap any word to cover or uncover it.`), field("Names", names), h("label", { class: "switch", style: "margin-top:0.6rem" }, h("span", {}, "Cover the whole top, with the photo and name"), top_), box, h("div", { class: "acts grow" }, btn("Save the covered picture", save, "main", "share"), btn("Uncover everything", () => ws.forEach((w) => { w.hand = true; w.b.setAttribute("aria-pressed", "false"); }))), h("p", { class: "soft", style: "margin-top:0.7rem" }, "The black is drawn into a new picture, so nothing can be uncovered from it. Look it over before you send it: a word the reader missed is not covered."));
    } catch (e) { out.replaceChildren(empty("Couldn't read it", e.message)); }
  };
  if (shot) run();
  return h("div", {}, pick("picture", shot ? "Choose another picture" : "Choose a picture", shot ? "" : "main big", "pic"), out);
}

// ---------------------------------------------------------------- QR codes
const SHORT = /(^|\.)(bit\.ly|tinyurl\.com|t\.co|goo\.gl|is\.gd|ow\.ly|buff\.ly|rebrand\.ly|cutt\.ly|shorturl\.at|rb\.gy|qrco\.de|t\.ly|s\.id|lnkd\.in|qr1\.be|me-qr\.com|qr-code-generator\.com)$/i;
export function qrFacts(text) {                        // what a code holds, in plain words, and what is odd about it
  const t = text.trim(), low = t.toLowerCase(), out = { kind: "Plain words", rows: [], odd: [], open: "" };
  const get = (k) => (t.match(new RegExp(`(?:^|[;:])${k}:((?:\\\\.|[^;\\\\])*)`, "i")) || [])[1]?.replace(/\\(.)/g, "$1") || "";
  if (/^https?:\/\//.test(low)) {
    let u; try { u = new URL(t); } catch { out.odd.push("The address is broken"); return out; }
    const host = u.hostname.replace(/^www\./, ""); out.kind = "A web address"; out.open = u.href; out.rows.push(["Goes to", host]); if (u.pathname !== "/" || u.search) out.rows.push(["Page", (u.pathname + u.search).slice(0, 200)]);
    if (u.protocol === "http:") out.odd.push("Not a secure address (http, not https)"); if (SHORT.test(host)) out.odd.push("A short link, so the real address is hidden until you open it"); if (/^[\d.]+$|^\[/.test(u.hostname)) out.odd.push("A bare number instead of a name"); if (/(^|\.)xn--/.test(u.hostname)) out.odd.push("Letters from another alphabet that can imitate a known name"); if (u.username || /@/.test(u.host)) out.odd.push("A name placed before the real address to mislead"); if (u.hostname.split(".").length > 4) out.odd.push("Many parts in the name. The real owner is at the end: " + u.hostname.split(".").slice(-2).join(".")); if (u.port) out.odd.push("An unusual port: " + u.port);
    const inside = [...u.searchParams.values()].find((v) => /^https?:\/\//i.test(v)); if (inside) out.odd.push("It passes you on to " + inside.replace(/^https?:\/\//i, "").split("/")[0]);
  } else if (/^wifi:/.test(low)) { out.kind = "Wi-Fi"; out.rows.push(["Network", get("S")], ["Password", get("P") || "none"], ["Security", get("T") || "none"]); if (!get("P")) out.odd.push("An open network: others on it can see more of what you do"); }
  else if (/^tel:/.test(low)) { out.kind = "A phone number"; out.rows.push(["Number", t.slice(4)]); out.open = t; } else if (/^(sms|smsto):/.test(low)) { const [n, ...m] = t.replace(/^\w+:/, "").split(/:|\?body=/i); out.kind = "A text message, ready to send"; out.rows.push(["To", n], ["Words", decodeURIComponent(m.join(":") || "")]); out.odd.push("Sending it can sign you up for something or cost money"); }
  else if (/^mailto:|^matmsg:/.test(low)) { out.kind = "An email"; out.rows.push(["To", (t.match(/[\w.+-]+@[\w.-]+/) || [""])[0]]); } else if (/^begin:vcard/.test(low) || /^mecard:/.test(low)) { out.kind = "A contact card"; out.rows.push(["Name", (t.match(/^FN:(.*)$/m) || [])[1] || get("N")], ["Phone", (t.match(/TEL[^:]*:([+\d().\- ]+)/i) || [])[1] || ""]); }
  else if (/^(bitcoin|ethereum|litecoin|solana|cashapp|venmo|upi):/.test(low)) { out.kind = "A payment request"; out.odd.push("Money sent this way usually can't be taken back"); }
  out.rows = out.rows.filter(([, v]) => v); return out;
}
function qr() {
  const out = h("div", { role: "status" }), t = h("textarea", { rows: 3, placeholder: "An address, a phone number, or any words", "aria-label": "What the code should hold", value: ui.qr || "", oninput: (e) => { ui.qr = e.target.value; } }), made = h("div");
  const look = async () => {
    out.replaceChildren(h("p", { class: "soft" }, "Looking for a code"));
    try {
      const { find } = await import("./qr.js?v=8bf5c1cd40ef"), im = await image(); let hit = null;
      for (const size of [900, 1600, 500, 2400]) { const k = Math.min(size / Math.max(im.naturalWidth, im.naturalHeight), size > 900 ? 1 : 3), w = Math.round(im.naturalWidth * k), H = Math.round(im.naturalHeight * k), c = document.createElement("canvas"); c.width = w; c.height = H; const g = c.getContext("2d", { willReadFrequently: true }); g.fillStyle = "#fff"; g.fillRect(0, 0, w, H); g.drawImage(im, 0, 0, w, H); hit = find(g.getImageData(0, 0, w, H).data, w, H); c.width = c.height = 0; if (hit) break; }
      if (!hit) return out.replaceChildren(empty("No QR code found", "Crop the picture close to the code, or take a sharper one."));
      const f = qrFacts(hit.text); out.replaceChildren(h("div", { class: "box", id: "qrsays" }, h("h2", {}, f.kind), h("table", { class: "table" }, h("tbody", {}, f.rows.map(([a, b]) => h("tr", {}, h("th", { scope: "row" }, a), h("td", {}, b))))), f.odd.length ? f.odd.map((x) => h("p", { class: "bad" }, x)) : h("p", { class: "ok" }, "Nothing odd about it. That doesn't prove the place is honest."), h("code", { class: "cmd" }, hit.text.slice(0, 600))), h("div", { class: "acts grow" }, btn("Copy it", () => copy(hit.text), "main", "copy"), f.open && link("Open it", f.open, "btn", { target: "_blank", rel: "noopener noreferrer" })));
    } catch (e) { out.replaceChildren(empty("Couldn't look", e.message)); }
  };
  const make = async () => {
    const v = t.value.trim(); if (!v) return toast("Type what it should hold"); let m; try { m = (await import("./qr.js?v=8bf5c1cd40ef")).draw(v); } catch { return toast("That's too long for one code"); }
    const n = m.length, s = 12, c = document.createElement("canvas"); c.width = c.height = (n + 8) * s; const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); g.fillStyle = "#000"; m.forEach((r, y) => r.forEach((on, x) => { if (on) g.fillRect((x + 4) * s, (y + 4) * s, s, s); }));
    c.id = "qrmade"; c.setAttribute("role", "img"); c.setAttribute("aria-label", "QR code of: " + v.slice(0, 80)); c.style.cssText = "width:min(100%,17rem);height:auto;border-radius:10px;display:block;margin:0.9rem auto"; made.replaceChildren(c, h("div", { class: "acts" }, btn("Save the picture", () => c.toBlob((b) => hand("QR code.png", "image/png", new File([b], "QR code.png", { type: "image/png" }))), "main", "share")));
  };
  if (shot && ui.qrAsked) look();
  return h("div", {}, btn("Choose a picture with a code", () => { ui.qrAsked = true; $("picture").click(); }, "main big", "qr"), h("p", { class: "soft", style: "margin:0.6rem 0" }, "A screenshot or a photo. The code is read here and nothing is opened."), out, h("section", {}, h("h2", {}, "Make one"), t, h("div", { class: "acts" }, btn("Make the code", make, "", "qr"), S.mine.prefs.number && btn("My number", () => { t.value = "tel:" + S.mine.prefs.number.replace(/[^\d+]/g, ""); make(); }), btn("This page", () => { t.value = new URL("./", document.baseURI).href; make(); })), made));
}

// ---------------------------------------------------------------- one message, and phone numbers
const KIND = { reaction: "a reaction", call: "a call", match: "a new match", like: "a like", request: "a message request", photo: "a photo", video: "a video", voice: "a voice message", receipt: "a read or delivery note", system: "a note from the app", gone: "a note that someone left or blocked", money: "a payment", contact: "a shared contact", failed: "a message that did not send" };
function check() {
  const t = h("textarea", { rows: 4, placeholder: "Paste or type one message", "aria-label": "The message", value: ui.check || "" }), out = h("div", { role: "status" });
  const run = async () => {
    ui.check = t.value; if (!t.value.trim()) return toast("Paste a message first");
    out.replaceChildren(h("p", { class: "soft", style: "margin-top:0.8rem" }, S.ready ? "Looking" : "Getting the reader ready")); await getReady(); S.ready ||= await python("ready");
    const r = JSON.parse(await python("check_line", [t.value, "", local()])), row = (a, ...b) => h("tr", {}, h("th", { scope: "row" }, a), h("td", {}, b));
    const rows = [r.app ? row("Who wrote it", `Probably the app, not a person: ${KIND[r.app.kind] || r.app.kind}${r.app.what ? ` (${r.app.what})` : ""}${r.app.name ? `, about ${r.app.name}` : ""}.${r.app.sure ? "" : " A person could type this too."}`) : row("Who wrote it", "A person"),
      row("Scam signs", r.level === "none" ? h("span", { class: "ok" }, "None found") : h("span", { class: "bad" }, `${r.level}: ${r.why.join(", ")}`)), r.stop && row("Leave alone", h("span", { class: "bad" }, "They're asking you to stop or saying goodbye")), r.questions.length ? row("Asks you", r.questions.map((x) => h("div", {}, face(x)))) : row("Asks you", "Nothing"),
      r.plans.length ? row("Plans", r.plans.map((p) => h("div", {}, `${p.date ? dayName(p.date) : "Day not given"}${p.time ? ", " + clockOf((p.date || local().slice(0, 10)) + "T" + p.time) : ""}`))) : null, r.phones.length ? row("Phone number", r.phones.map((p) => h("div", {}, h("a", { href: "tel:" + p.e164 }, p.pretty), ` ${[p.area, p.check && "check the digits"].filter(Boolean).join(", ")}`))) : r.coming ? row("Phone number", "Says it's coming, maybe in a picture") : null, r.name && row("Says they are", r.name), r.towns.length ? row("Places", r.towns.join(", ")) : null, r.money.length ? row("Money", r.money.join(", ")) : null, r.apps.length ? row("Wants to move to", r.apps.join(", ")) : null, r.handles.length ? row("Usernames", r.handles.join(", ")) : null, r.links.length ? row("Links", r.links.join(", ")) : null].filter(Boolean);
    out.replaceChildren(h("div", { class: "box", style: "margin-top:1rem" }, h("table", { class: "table", id: "verdict" }, h("tbody", {}, rows))), h("p", { class: "soft", style: "margin-top:0.6rem" }, "It looks for known wording and patterns. No sign found doesn't prove a person is honest."));
  };
  if (ui.check) setTimeout(run, 0);
  return h("div", {}, t, h("div", { class: "acts" }, btn("Check it", run, "main"), btn("Paste", async () => { try { t.value = await navigator.clipboard.readText(); run(); } catch { t.focus(); toast("Tap in the box and choose Paste"); } }, "", "copy")), out);
}
function numbers() {
  const t = h("textarea", { rows: 3, placeholder: "An area code, a number, or any text with numbers in it", "aria-label": "Text with phone numbers", inputmode: "text" }), n = h("input", { type: "text", placeholder: "Name for the contact card", autocomplete: "off", "aria-label": "Name for the contact card" }), out = h("div", { role: "status" });
  const run = async () => { if (!t.value.trim()) return toast("Type a number first"); await getReady(); S.ready ||= await python("ready"); const xs = JSON.parse(await python("numbers", [t.value, S.mine.prefs.number || ""])); out.replaceChildren(xs.length ? h("ul", { class: "rows", style: "margin-top:1rem" }, xs.map((x) => h("li", {}, h("div", { class: "row two" }, h("div", {}, h("b", {}, x.pretty), h("p", {}, x.area || (x.toll_free ? "Toll-free: a business, not a personal phone" : "Not a US area code this knows"), x.check && ". Check the digits, it isn't a usual number.")), x.e164 && h("div", { class: "acts", style: "margin:0" }, btn("Copy", () => copy(x.e164)), btn("Save card", () => cardFor(n.value.trim() || x.pretty, "", x.e164), "main")))))) : empty("No number in that", "US numbers need 10 digits. Numbers spelled out in words work too.")); };
  return h("div", {}, t, h("div", { style: "margin-top:0.6rem" }, n), h("div", { class: "acts" }, btn("Look it up", run, "main")), out, h("p", { class: "soft", style: "margin-top:0.9rem" }, "It says where an area code belongs. It doesn't look anyone up."));
}
