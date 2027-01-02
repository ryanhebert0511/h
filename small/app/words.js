// Small tools for words and days: tidy a text, compare two, count days. They need no reader, so they open at once.
import { h, copy, toast, btn, field, plural, today, dayDiff, dayName, hand, choose, awake } from "./core.js?v=9e84d16a818a";
import { S, fileData, changed } from "./state.js?v=9e84d16a818a";
import { ui, ics } from "./views.js?v=9e84d16a818a";
import { readPaper } from "./engine.js?v=9e84d16a818a";

// ---------------------------------------------------------------- tidy a text
export const TIDY = [["join", "Join broken lines"], ["spaces", "Extra spaces out"], ["quotes", "Straight quotes"], ["dashes", "Long dashes out"], ["emoji", "Emoji out"], ["blank", "Empty lines out"], ["twice", "Repeated lines out"]];
const EMOJI = /(?:\p{Extended_Pictographic}|\p{Regional_Indicator})(?:[\u200D\uFE0F\u20E3\u{1F3FB}-\u{1F3FF}]|\p{Extended_Pictographic}|\p{Regional_Indicator})*/gu, BULLET = /^\s*(?:[-*•▪◦‣]|\(?\d{1,3}[.)]|\(?[a-z][.)]|[A-Z][.)])\s/;
export function tidied(text, on) {
  const has = (k) => on.includes(k); let t = String(text).replace(/\r\n?/g, "\n").replace(/[\u200B\u2060\uFEFF\u00AD]/g, "");
  if (has("quotes")) t = t.replace(/[\u2018\u2019\u201A\u201B\u2032]/g, "'").replace(/[\u201C\u201D\u201E\u2033]/g, '"').replace(/\u2026/g, "...");
  if (has("dashes")) t = t.replace(/(\d)\s?[\u2013\u2014]\s?(?=\d)/g, "$1-").replace(/^[ \t]*[\u2013\u2014][ \t]*/gm, "- ").replace(/[ \t]*[\u2013\u2014][ \t]*(?=\n|$)/g, "").replace(/[ \t]*[\u2013\u2014][ \t]*/g, ", ").replace(/([,.;:!?]), /g, "$1 ");
  if (has("emoji")) t = t.replace(EMOJI, (m) => /^[\u00A9\u00AE\u2122]$/.test(m) ? m : "");
  if (has("spaces")) t = t.split("\n").map((l) => l.replace(/[ \t\u00A0\u2000-\u200A\u202F\u3000]+/g, " ").replace(/ +([,.;:!?])(?=\s|$)/g, "$1").trim()).join("\n").replace(/\n{3,}/g, "\n\n");
  if (has("join")) t = t.split(/\n[ \t]*\n/).map((p) => {                                       // each paragraph by itself; two lines are joined when the next word didn't fit on the first; a list stays a list
    const ls = p.split("\n"), long = Math.max(...ls.map((l) => l.trim().length)), out = [];
    for (const [k, l] of ls.entries()) { const a = out.at(-1); if (a === undefined || BULLET.test(l) || !l.trim() || !a.trim()) { out.push(l); continue; } const part = ls[k - 1].trim(), room = part.length + 1 + l.trim().split(/\s/)[0].length, wrapped = /^\s*\p{Ll}/u.test(l) || !/:$/.test(part) && room > long * (/[.!?]["')\]]?$/.test(part) ? 0.92 : 0.66); if (!wrapped) out.push(l); else out[out.length - 1] = /\p{L}-$/u.test(a) && /^\s*\p{Ll}/u.test(l) ? a.slice(0, -1) + l.trim() : a.trimEnd() + " " + l.trim(); }
    return out.join("\n");
  }).join("\n\n");
  if (has("blank")) t = t.split("\n").filter((l) => l.trim()).join("\n");
  if (has("twice")) { const seen = new Set(); t = t.split("\n").filter((l) => { const k = l.trim().toLowerCase(); if (!k) return true; if (seen.has(k)) return false; seen.add(k); return true; }).join("\n"); }
  return t.replace(/^\n+|\s+$/g, "");
}
const seg = window.Intl?.Segmenter ? new Intl.Segmenter("en", { granularity: "grapheme" }) : null;
export const letters = (t) => seg ? [...seg.segment(t)].length : [...t].length;                  // what you'd count yourself: an emoji is one
const LIMITS = [[0, "No limit"], [50, "50, a Dating intro"], [150, "150"], [160, "160, one plain text message"], [280, "280"], [500, "500"], [1000, "1,000"], [2000, "2,000"], [5000, "5,000"]];
const CASES = [["Sentence case", (t) => t.toLowerCase().replace(/(^|[.!?]\s+|\n\s*)(\p{L})/gu, (m, a, b) => a + b.toUpperCase()).replace(/\bi\b/g, "I")], ["ALL CAPS", (t) => t.toUpperCase()], ["all small", (t) => t.toLowerCase()]];
export function tidyTool() {
  ui.tidyOn ??= ["join", "spaces", "quotes"]; ui.tidyMax ??= 0;
  const t = h("textarea", { rows: 9, placeholder: "Paste a text here", "aria-label": "The text", value: ui.tidy || "", oninput: () => { ui.tidy = t.value; count(); } }), said = h("p", { role: "status", id: "tidycount" }), over = h("p", { class: "bad", id: "tidyover" });
  const count = () => { const x = t.value, n = letters(x), w = (x.match(/[\p{L}\p{N}]+(?:['’.-][\p{L}\p{N}]+)*/gu) || []).length, max = ui.tidyMax; said.textContent = `${plural(n, "character")}, ${plural(w, "word")}, ${plural(x ? x.split("\n").length : 0, "line")}${max ? `. ${n <= max ? `${(max - n).toLocaleString("en-US")} left of ${max.toLocaleString("en-US")}` : ""}` : ""}`; over.textContent = max && n > max ? `${plural(n - max, "character")} too many for ${max.toLocaleString("en-US")}` : ""; over.hidden = !over.textContent; };
  const put = (v, what) => { const old = t.value; if (v === old) return toast("Nothing to change"); t.value = ui.tidy = v; count(); toast(what, "Undo", () => { t.value = ui.tidy = old; count(); }); };
  const chips = h("div", { class: "chips wrap", role: "group", "aria-label": "What to do" }, TIDY.map(([k, label]) => h("button", { type: "button", "aria-pressed": String(ui.tidyOn.includes(k)), onclick: (e) => { ui.tidyOn = ui.tidyOn.includes(k) ? ui.tidyOn.filter((x) => x !== k) : [...ui.tidyOn, k]; e.currentTarget.setAttribute("aria-pressed", String(ui.tidyOn.includes(k))); } }, label)));
  setTimeout(count, 0);
  return h("div", {}, t, said, over, chips, h("div", { class: "acts grow" }, btn("Tidy it", () => t.value.trim() ? put(tidied(t.value, ui.tidyOn), "Tidied") : toast("Paste a text first"), "main"), btn("Copy it", () => t.value ? copy(t.value) : toast("There's nothing to copy yet"), "", "copy")),
    h("div", { class: "acts" }, CASES.map(([n, f]) => btn(n, () => put(f(t.value), n)))), field("Fits in", h("select", { onchange: (e) => { ui.tidyMax = +e.target.value; count(); } }, LIMITS.map(([n, l]) => h("option", { value: n, selected: n === ui.tidyMax }, l)))), h("p", { class: "soft", style: "margin-top:0.7rem" }, "An emoji counts as one here. Some apps count it as two."));
}

// ---------------------------------------------------------------- compare two texts
function myers(a, b, most) {                            // the shortest way from a to b, or null when it would take too long
  let top = 0, end = 0; while (top < a.length && top < b.length && a[top] === b[top]) top++; while (end < a.length - top && end < b.length - top && a[a.length - 1 - end] === b[b.length - 1 - end]) end++;
  const N = a.length - top - end, M = b.length - top - end, max = N + M, off = max + 1, v = new Int32Array(2 * max + 3), trace = [], mid = [];
  const done = () => [...Array.from({ length: top }, (_, i) => ["=", i, i]), ...mid.reverse(), ...Array.from({ length: end }, (_, i) => ["=", a.length - end + i, b.length - end + i])];
  if (max) search: for (let d = 0, work = 0; ; d++) {
    if ((work += d) > most) return null; trace.push(v.slice(off - d - 1, off + d + 2));                    // how far each diagonal had come before this round
    for (let k = -d; k <= d; k += 2) {
      let x = k === -d || k !== d && v[off + k - 1] < v[off + k + 1] ? v[off + k + 1] : v[off + k - 1] + 1, y = x - k;
      while (x < N && y < M && a[top + x] === b[top + y]) { x++; y++; } v[off + k] = x; if (x < N || y < M) continue;
      for (let e = d; e >= 0; e--) {
        const w = trace[e], at = (q) => w[q + e + 1], q = x - y, p = q === -e || q !== e && at(q - 1) < at(q + 1) ? q + 1 : q - 1, px = e ? at(p) : 0, py = e ? px - p : 0;
        while (x > px && y > py) { x--; y--; mid.push(["=", top + x, top + y]); } if (e) { mid.push(x === px ? ["+", -1, top + y - 1] : ["-", top + x - 1, -1]); x = px; y = py; }
      }
      break search;
    }
  }
  return done();
}
const group = (ops, a, b, put = (x) => x) => { const out = []; for (const [op, i, j] of ops) { const t = op === "-" ? a[i] : b[j], l = out.at(-1); if (l && l.op === op) l.t.push(put(t)); else out.push({ op, t: [put(t)] }); } return out; };
export function compared(a, b, loose = true) {          // -> [{ op: "=", "-" or "+", t }], sentence by sentence first, then word by word where they differ
  const cut = (t) => (loose ? t.replace(/\s+/g, " ") : t).trim().match(loose ? /(?:[^.!?]|[.!?](?!\s|$))+[.!?]*\s*|[.!?]+\s*/g : /[^\n]*\n|[^\n]+$/g) || [], A = cut(a), B = cut(b), key = (s) => loose ? s.trim().toLowerCase().replace(/[\u2018\u2019]/g, "'").replace(/[\u201C\u201D]/g, '"') : s, words = (s) => s.match(/\s+|[\p{L}\p{N}$€£%@#&]+(?:['’.,:/-][\p{L}\p{N}]+)*|[^\s\p{L}\p{N}]/gu) || [];
  const big = group(myers(A.map(key), B.map(key), 4e6) || [...A.map((_, i) => ["-", i, -1]), ...B.map((_, i) => ["+", -1, i])], A, B), out = [], add = (op, t) => { if (!t) return; const l = out.at(-1); if (l && l.op === op) l.t += t; else out.push({ op, t }); };
  for (let i = 0; i < big.length; i++) {
    const x = big[i], y = big[i + 1], pair = y && (x.op === "-" && y.op === "+" || x.op === "+" && y.op === "-") ? [x, y] : null; if (!pair) { add(x.op, x.t.join("")); continue; }
    i++; const [o, n] = x.op === "-" ? [x, y] : [y, x], u = words(o.t.join("")), w = words(n.t.join("")), ops = myers(u.map(key), w.map(key), 3e6), fine = ops && group(ops, u, w);
    if (!fine || fine.filter((q) => q.op === "=").reduce((s, q) => s + q.t.join("").trim().length, 0) < 0.25 * Math.min(o.t.join("").length, n.t.join("").length)) { add("-", o.t.join("")); add("+", n.t.join("")); continue; }      // hardly anything in common: a whole new sentence reads better than confetti
    for (let q = 0; q < fine.length; q++) { const f = fine[q], gap = f.op === "=" && !f.t.join("").trim() && fine[q - 1] && fine[q + 1]; if (gap) { add("-", f.t.join("")); add("+", f.t.join("")); } else add(f.op, f.t.join("")); }
  }
  // what was taken out and what came for it, side by side, stay in that order
  const neat = []; let del = "", ins = ""; const flush = () => { if (del && ins && del.trim() === ins.trim()) neat.push({ op: "=", t: ins }); else { if (del.trim() || del && !ins) neat.push({ op: "-", t: del }); if (ins.trim() || ins && !del) neat.push({ op: "+", t: ins }); } del = ins = ""; };
  for (const s of out) { if (s.op === "-") del += s.t; else if (s.op === "+") ins += s.t; else { flush(); neat.push(s); } } flush();
  return neat.reduce((o, s) => { const l = o.at(-1); if (l && l.op === s.op) l.t += s.t; else o.push({ ...s }); return o; }, []);
}
const wordsOf = (t) => (t.match(/[\p{L}\p{N}]+(?:['’.,-][\p{L}\p{N}]+)*/gu) || []).length;
export function compareTool() {
  const c = ui.cmp ??= { a: "", b: "", loose: true, all: false }, out = h("div", { id: "diff", role: "status" }), papers = S.files.filter((f) => f.kind === "paper" || f.kind === "voice");
  const side = (k, label) => {
    const t = h("textarea", { rows: 5, placeholder: "Paste it, or pick a file", "aria-label": label, value: c[k], oninput: () => { c[k] = t.value; } }), line = h("p", { class: "soft", role: "status" }), read = async ([x]) => { try { const got = (await awake(() => readPaper(x, (s) => { line.textContent = s; }))).join("\n").trim(); c[k] = t.value = got; line.textContent = got ? `${x.name}: ${plural(wordsOf(got), "word")}` : `No words were found in ${x.name}`; if (!t.isConnected) changed("tool/compare"); } catch (er) { line.textContent = er.message; } };
    const from = papers.length ? h("select", { "aria-label": `${label}, from what's kept here`, onchange: async (e) => { const r = S.files.find((x) => x.id === e.target.value); if (!r) return; const d = await fileData(r).catch(() => null); c[k] = t.value = d ? (d.lines || d.parts.map((p) => p.text)).join("\n") : ""; line.textContent = r.name; } }, h("option", { value: "" }, "From what's kept here"), papers.map((r) => h("option", { value: r.id }, r.name))) : null;
    return h("div", { class: "box" }, h("h2", {}, label), t, h("div", { class: "acts grow" }, btn("Pick a file", () => choose("application/pdf,.pdf,.docx,.txt,.md,image/*", read), "", "doc"), from), line);
  };
  const run = () => {
    if (!c.a.trim() || !c.b.trim()) return toast("Fill in both sides first"); const ds = compared(c.a, c.b, c.loose), plus = ds.filter((d) => d.op === "+"), minus = ds.filter((d) => d.op === "-"), n = ds.reduce((k, d, i) => k + (d.op !== "=" && (!i || ds[i - 1].op === "=") ? 1 : 0), 0), same = ds.filter((d) => d.op === "=").reduce((k, d) => k + wordsOf(d.t), 0), all = Math.max(wordsOf(c.a), wordsOf(c.b));
    const short = (t, i) => { const w = t.length; if (c.all || w < 420) return [t]; return [i ? t.slice(0, 150) : "", h("span", { class: "skipped" }, ` ${plural(wordsOf(t.slice(i ? 150 : 0, i === ds.length - 1 ? w : w - 150)), "word")} the same `), i === ds.length - 1 ? "" : t.slice(w - 150)]; };
    const list = () => ds.map((d, i) => d.op === "=" ? null : `${d.op === "+" ? "Added" : "Taken out"}: ${d.t.trim()}`).filter(Boolean).join("\n");
    out.replaceChildren(h("h2", { style: "margin-top:1.4rem" }, n ? `${plural(n, "difference")}` : "They say the same"), h("p", { class: "soft" }, n ? `${plural(plus.reduce((k, d) => k + wordsOf(d.t), 0), "word")} added, ${plural(minus.reduce((k, d) => k + wordsOf(d.t), 0), "word")} taken out, ${all ? Math.floor(100 * same / all) : 100}% the same.` : c.loose ? "Only spaces, line breaks, capitals or quote marks could differ." : "Letter for letter."),
      n ? h("div", { class: "box diff" }, h("p", {}, ds.map((d, i) => d.op === "=" ? short(d.t, i) : h(d.op === "+" ? "ins" : "del", {}, h("span", { class: "vh" }, d.op === "+" ? "added: " : "taken out: "), d.t)))) : null, n ? h("div", { class: "acts" }, btn("Copy the differences", () => copy(list()), "", "copy"), btn(c.all ? "Shorten the parts that match" : "Show everything", () => { c.all = !c.all; run(); })) : null);
  };
  return h("div", {}, side("a", "The old one"), side("b", "The new one"), h("label", { class: "switch", style: "margin-top:0.6rem;border:0" }, h("span", {}, "Look past line breaks and capitals"), h("input", { type: "checkbox", role: "switch", checked: c.loose, onchange: (e) => { c.loose = e.target.checked; } })), h("div", { class: "acts" }, btn("Compare", run, "main big")), out);
}

// ---------------------------------------------------------------- count days
const day = (iso) => new Date(iso + "T12:00:00Z"), iso = (d) => d.toISOString().slice(0, 10), plusDays = (s, n) => { const d = day(s); d.setUTCDate(d.getUTCDate() + n); return iso(d); }, wd = (s) => day(s).getUTCDay();
const nth = (y, m, w, n) => { const first = wd(`${y}-${String(m).padStart(2, "0")}-01`); return `${y}-${String(m).padStart(2, "0")}-${String(1 + (w - first + 7) % 7 + 7 * (n - 1)).padStart(2, "0")}`; }, lastMon = (y) => { let s = `${y}-05-31`; while (wd(s) !== 1) s = plusDays(s, -1); return s; };
const seenOn = (s) => wd(s) === 6 ? plusDays(s, -1) : wd(s) === 0 ? plusDays(s, 1) : s, years = {};
export function holidays(y) {                            // the eleven US federal holidays, on the day offices close for them
  return years[y] ??= (() => { const o = {}, on = (s, n) => { o[seenOn(s)] = n + (seenOn(s) === s ? "" : ", observed"); }; on(`${y}-01-01`, "New Year's Day"); on(`${y + 1}-01-01`, "New Year's Day"); on(nth(y, 1, 1, 3), "Martin Luther King Jr. Day"); on(nth(y, 2, 1, 3), "Washington's Birthday"); on(lastMon(y), "Memorial Day"); on(`${y}-06-19`, "Juneteenth"); on(`${y}-07-04`, "Independence Day"); on(nth(y, 9, 1, 1), "Labor Day"); on(nth(y, 10, 1, 2), "Columbus Day"); on(`${y}-11-11`, "Veterans Day"); on(nth(y, 11, 4, 4), "Thanksgiving Day"); on(`${y}-12-25`, "Christmas Day"); return o; })();
}
export const offDay = (s) => wd(s) === 0 ? "a Sunday" : wd(s) === 6 ? "a Saturday" : holidays(+s.slice(0, 4))[s] || "";
export const nextWorkday = (s) => { while (offDay(s)) s = plusDays(s, 1); return s; };
export function counted(from, n, unit = "days") {        // the day you start from isn't counted
  if (unit === "months") { const d = day(from), k = d.getUTCDate(); d.setUTCDate(1); d.setUTCMonth(d.getUTCMonth() + n); const last = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate(); d.setUTCDate(Math.min(k, last)); return iso(d); }
  if (unit !== "workdays") return plusDays(from, unit === "weeks" ? 7 * n : n); let s = from, left = Math.abs(n); while (left) { s = plusDays(s, n < 0 ? -1 : 1); if (!offDay(s)) left--; } return s;
}
export const workdays = (a, b) => { let n = 0; for (let s = a < b ? a : b, e = a < b ? b : a; s < e;) { s = plusDays(s, 1); if (!offDay(s)) n++; } return n; };
const longDay = (s) => day(s).toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", year: "numeric", timeZone: "UTC" }), good = (s) => /^\d{4}-\d\d-\d\d$/.test(s || "") && s > "1900" && s < "2200";
export function dayTool() {
  const c = ui.days2 ??= { from: today(), n: 30, unit: "days", back: false, a: today(), b: plusDays(today(), 30), why: "" }, one = h("div", { role: "status", id: "dayout" }), two = h("p", { role: "status", id: "between", style: "margin-top:0.8rem;font-weight:650" });
  const draw = () => {
    const n = Math.max(0, Math.min(20000, Math.round(+c.n) || 0)), end = good(c.from) ? counted(c.from, c.back ? -n : n, c.unit) : "", off = end && offDay(end), next = off && nextWorkday(end);
    one.replaceChildren(...(end ? [h("p", { class: "bigday" }, longDay(end)), h("p", { class: "soft" }, [dayName(end) === longDay(end) ? "" : dayDiff(end, today()) === 0 ? "That's today." : dayDiff(end, today()) > 0 ? `${plural(dayDiff(end, today()), "day")} from now.` : `${plural(-dayDiff(end, today()), "day")} ago.`, off ? ` It's ${off}. The next working day is ${longDay(next)}.` : ""].join("")), h("div", { class: "acts" }, btn("Put it in Calendar", () => hand("day.ics", "text/calendar", ics([{ title: c.why.trim() || `${n} ${c.unit === "workdays" ? "working days" : c.unit} ${c.back ? "before" : "after"} ${dayName(c.from)}`, text: "Counted with OCR Plus", at: end, alarm: true, lead: 1440 }])), "", "cal"), btn("Copy the day", () => copy(longDay(end)), "", "copy"))] : [h("p", { class: "soft" }, "Pick a day to start from.")]));
    if (good(c.a) && good(c.b)) { const d = Math.abs(dayDiff(c.b, c.a)), w = Math.floor(d / 7), r = d % 7; two.textContent = `${plural(d, "day")}${d > 6 ? `, that's ${plural(w, "week")}${r ? ` and ${plural(r, "day")}` : ""}` : ""}. ${plural(workdays(c.a, c.b), "working day")}.`; } else two.textContent = "Pick two days.";
  };
  const num = h("input", { type: "number", inputmode: "numeric", min: 0, max: 20000, value: c.n, "aria-label": "How many", oninput: (e) => { c.n = e.target.value; draw(); } }), date = (k) => h("input", { type: "date", value: c[k], onchange: (e) => { c[k] = e.target.value; draw(); } }); draw();
  return h("div", {}, h("div", { class: "box" }, h("h2", {}, "What day is it then?"), field("Start from", date("from")), h("div", { class: "pair" }, field("Count", num), field("Of", h("select", { onchange: (e) => { c.unit = e.target.value; draw(); } }, [["days", "days"], ["workdays", "working days"], ["weeks", "weeks"], ["months", "months"]].map(([v, t]) => h("option", { value: v, selected: v === c.unit }, t))))), h("div", { class: "chips wrap", style: "margin-top:0.7rem" }, [7, 10, 14, 30, 45, 60, 90, 180].map((n) => btn(String(n), () => { c.n = num.value = n; draw(); }))), h("label", { class: "switch" }, h("span", {}, "Count back instead"), h("input", { type: "checkbox", role: "switch", checked: c.back, onchange: (e) => { c.back = e.target.checked; draw(); } })), field("What it's for", h("input", { type: "text", value: c.why, placeholder: "Goes in the calendar", autocomplete: "off", oninput: (e) => { c.why = e.target.value; } })), one),
    h("div", { class: "box" }, h("h2", {}, "How long between two days?"), h("div", { class: "pair" }, field("From", date("a")), field("To", date("b"))), two), h("p", { class: "soft", style: "margin-top:0.8rem" }, "The first day isn't counted. Working days leave out weekends and the eleven US federal holidays. Courts and offices each have their own way of counting, so go by what the letter says."));
}
