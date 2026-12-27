// What a page of text says: dates, money, private details, receipts, forms, chats and what changed.
// No page and no storage in here: every function takes text and gives back plain values.
const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
const MONTH = "(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)";
const STREETS = "(?:street|st|avenue|ave|road|rd|boulevard|blvd|drive|dr|lane|ln|court|ct|circle|cir|way|place|pl|highway|hwy|parkway|pkwy|terrace|ter|trail|loop|square|sq)";
export const tidy = (s) => String(s ?? "").replace(/[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad]/g, "").replace(/[ \t\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]+/g, " ").trim();
// Small letters and straight quotes, each still at its own place. The iPhone's keyboard types \u201cthis\u201d and don\u2019t; print has either.
export const low = (s) => { const l = s.toLowerCase(); return (l.length === s.length ? l : [...s].map((c) => c.toLowerCase().length === c.length ? c.toLowerCase() : c).join("")).replace(/[\u2018\u2019\u201b\u02bc\u2032]/g, "'").replace(/[\u201c\u201d\u201e\u201f\u2033]/g, '"'); };
export const pad = (n, w = 2) => String(n).padStart(w, "0");
export function isoDay(d = new Date()) { return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; }
export function asDate(iso) { const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d); }
export function addDays(iso, n) { const d = asDate(iso); d.setDate(d.getDate() + n); return isoDay(d); }
export function daysUntil(iso, from = isoDay()) { return Math.round((asDate(iso) - asDate(from)) / 86400000); }
export function longDay(iso, year = true) { return asDate(iso).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", ...(year ? { year: "numeric" } : {}) }); }
function real(y, m, d) { if (y < 100) y += y < 70 ? 2000 : 1900; const t = new Date(y, m - 1, d); return y >= 1900 && y < 2200 && t.getMonth() === m - 1 && t.getDate() === d ? `${y}-${pad(m)}-${pad(d)}` : ""; }

// The year of a day that was written without one: the year that puts it nearest to `near`, the day of the letter. Letters look ahead: up to nine months on, two and a half back.
function yearBy(near, m, d) { const y = +near.slice(0, 4); for (const x of [y, y + 1, y - 1]) { const iso = real(x, m, d), n = iso && daysUntil(iso, near); if (iso && n >= -75 && n < 290) return x; } return y; }
// [{iso, shown, at}] for every full date in a line; "March 3" without a year takes the year given, or is put by the day given ("2026-12-14").
export function dates(line, year = 0) {
  const out = [], add = (iso, m) => { if (iso && !out.some((o) => m.index < o.at + o.shown.length && o.at < m.index + m[0].length)) out.push({ iso, shown: m[0], at: m.index }); };
  let m, r;
  r = /(?<![\d.])(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)/g; while ((m = r.exec(line))) add(real(+m[1], +m[2], +m[3]), m);
  r = /(?<![\w./-])(\d{1,2})([/.-])(\d{1,2})\2(\d{4}|\d{2})(?![\d/-]|\.\d)/g; while ((m = r.exec(line))) if (m[2] !== "." || m[4].length === 4) add(real(+m[4], +m[1], +m[3]), m);
  r = new RegExp(`\\b(${MONTH})(?:\\. ?| )(\\d{1,2})(?:st|nd|rd|th)?(?:(?:[,.] ?| )(\\d{4}))?(?![\\d:])`, "gi");
  while ((m = r.exec(line))) if (m[3] || year) { const mo = MONTHS.indexOf(m[1].slice(0, 3).toLowerCase()) + 1; add(real(+(m[3] || (typeof year === "string" ? yearBy(year, mo, +m[2]) : year)), mo, +m[2]), m); }
  r = new RegExp(`(?<!\\d)(\\d{1,2})(?:st|nd|rd|th)? (${MONTH})(?:[.,]{1,2} ?| )(\\d{4})(?!\\d)`, "gi");
  while ((m = r.exec(line))) add(real(+m[3], MONTHS.indexOf(m[2].slice(0, 3).toLowerCase()) + 1, +m[1]), m);
  return out.sort((a, b) => a.at - b.at);
}
export function times(line) { const out = []; for (const m of line.matchAll(/(?<![\d:.])(\d{1,2})(?::(\d\d))?\s?([ap])\.?\s?m\b\.?|(?<![\d:.])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])/gi)) { let h = +(m[1] ?? m[4]); const min = m[2] ?? m[5] ?? "00"; if (m[3]) { if (h < 1 || h > 12) continue; h = (h % 12) + (/p/i.test(m[3]) ? 12 : 0); } if (+min < 60) out.push(`${pad(h)}:${min}`); } return out; }
export function amounts(line) {
  const out = [];
  for (const m of line.matchAll(/([-(])?\s?\$\s?([-(])?(\d{1,3}(?:,\d{3})+|\d+)(\.\d{2})?(?!\d)|(?<![\d.,/:$-])([-(])?(\d{1,3}(?:,\d{3})+|\d+)\.(\d{2})(?![\d.%]|,\d)/g)) {
    const v = m[3] ? Number(m[3].replace(/,/g, "") + (m[4] || "")) : Number(m[6].replace(/,/g, "") + "." + m[7]), rest = line.slice(m.index + m[0].length), sign = [m[1], m[2], m[5]]; // "($5.00)", "(5.00)" and the "5.00-" of a refund are less than nothing; "($25 a month)" isn't
    const minus = sign.includes("-") || (sign.includes("(") && /^\s?\)/.test(rest)) || /^-(?![\w-])/.test(rest), open = sign.includes("(") && !minus && !m[3] ? 1 : 0;
    if (v < 1e9) out.push({ value: minus ? -v : v, shown: m[0].trim().slice(open), at: m.index + m[0].search(/\S/) + open });
  }
  return out;
}
export const money = (v, sign = "$") => (v < 0 ? "-" : "") + sign + Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export function phones(line) { const out = []; for (const m of line.matchAll(/(?<![\w.-])(?:\+?1[ .-]?)?\(?([2-9]\d{2})\)?[ .\u2010-\u2015-]{0,3}([2-9]\d{2})[ .\u2010-\u2015-]{0,3}(\d{4})(?![\w-])/g)) if (/[ .()+\u2010-\u2015-]/.test(m[0]) || m[0].length === 10) out.push({ value: `${m[1]}-${m[2]}-${m[3]}`, shown: m[0], at: m.index }); return out; }
export function emails(line) { return [...line.matchAll(/(?<![\w.+-])[\w.+-]+\s?@\s?\w[\w-]*(?:\.\w[\w-]*)*\.[a-z]{2,10}\b/gi)].map((m) => ({ value: m[0].replace(/\s/g, "").toLowerCase(), shown: m[0], at: m.index })); }
export function links(line) { return [...line.matchAll(/\b(?:https?:\/\/|www\.)[^\s<>"')\]]+[^\s<>"')\].,;:!?]/gi)].map((m) => ({ value: /^http/i.test(m[0]) ? m[0] : "https://" + m[0], shown: m[0], at: m.index })); }
export function addresses(lines) {
  const out = [], r = new RegExp(`(?<![\\d-])\\d{1,6} (?:[NSEW]\\.? |North |South |East |West )?(?:[A-Z0-9][\\w'.-]* ){1,4}${STREETS}\\b\\.?(?:,? (?:apt|suite|ste|unit|#)\\.? ?[\\w-]+)?`, "gi");
  const city = /^,?\s*([A-Z][A-Za-z.' -]+,? [A-Z]{2}\.? \d{5}(?:-\d{4})?)/;
  lines.forEach((line, i) => { for (const m of line.matchAll(r)) { const after = line.slice(m.index + m[0].length), c = after.match(city) || (after.trim().length < 3 && (lines[i + 1] || "").match(city)); out.push({ value: tidy(m[0] + (c ? ", " + c[1] : "")), shown: m[0], at: m.index, line: i, next: !after.match(city) && !!c }); } });
  return out;
}
export function luhn(d) { let s = 0; for (let i = 0; i < d.length; i++) { let n = +d[d.length - 1 - i]; if (i % 2) { n *= 2; if (n > 9) n -= 9; } s += n; } return s % 10 === 0; }
export function percents(line) { return [...line.matchAll(/(?<![\d.])\d{1,3}(?:\.\d+)?\s?%/g)].map((m) => ({ value: m[0].replace(/\s/g, ""), shown: m[0], at: m.index })); }
export function people(line) { const N = "[A-Z][a-z\u00c0-\u024f'\u2019-]+", out = []; for (const m of line.matchAll(new RegExp(`\\b(?:Dear|Mr\\.?|Mrs\\.?|Ms\\.?|Dr\\.?|Judge|From:?|To:?|Attn:?|Name:?|Sincerely,?|Attorney|Patient:?|Client:?)\\s+(?:(?:Mr|Mrs|Ms|Dr)\\.?\\s+)?(${N}(?: [A-Z]\\.?(?= ))?(?: ${N}){0,2})`, "g"))) if (!/^(Sir|Madam|The|Our|Your|Customer|Resident|Whom|All|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b/.test(m[1])) out.push({ value: m[1].replace(/\s+/g, " "), shown: m[1], at: m.index + m[0].indexOf(m[1]) }); return out; }
export function references(line) { return [...line.matchAll(/\b(?:invoice|order|case|claim|account|acct|ref(?:erence)?|docket|policy|member|confirmation|ticket|permit)\s*(?:id|no|number|num|#)?\.?\s*[:#]?\s*#?([A-Z0-9][A-Z0-9-]{3,24})(?![\w-])/gi)].filter((m) => /\d/.test(m[1])).map((m) => ({ value: m[1].toUpperCase(), shown: m[1], at: m.index + m[0].lastIndexOf(m[1]) })); }

// Everything worth pulling out of a page: [{kind, value, line}], each once.
export function facts(lines) {
  const out = [], seen = new Set(), put = (kind, value, line) => { const k = kind + "|" + value; if (value && !seen.has(k)) { seen.add(k); out.push({ kind, value, line }); } };
  lines.forEach((t, i) => {
    dates(t).forEach((d) => put("date", d.iso, i)); times(t).forEach((v) => put("time", v, i)); amounts(t).forEach((a) => put("amount", money(a.value), i)); percents(t).forEach((p) => put("percent", p.value, i));
    phones(t).forEach((p) => put("phone", p.value, i)); emails(t).forEach((e) => put("email", e.value, i)); links(t).forEach((l) => put("link", l.value, i)); people(t).forEach((p) => put("person", p.value, i)); references(t).forEach((r) => put("number", r.value, i));
  });
  addresses(lines).forEach((a) => put("address", a.value, a.line));
  return out;
}
export const FACT_NAMES = { date: "Dates", time: "Times", amount: "Amounts", percent: "Percents", phone: "Phone numbers", email: "E-mail addresses", link: "Web links", address: "Addresses", person: "People", number: "Reference numbers" };

// The day a page is from: its first full date that isn't someone's birthday, else the day given.
export function dayOf(lines, else_ = isoDay()) { for (const [i, l] of lines.entries()) for (const d of dates(l)) if (!BORN.test(l.slice(0, d.at)) && !(i && !l.slice(0, d.at).trim() && BORN.test(lines[i - 1]))) return d.iso; return else_; }
const BORN = /\b(?:date of birth|birth ?date|birthday|d\.?o\.?b\.?|born)\b[^\d]{0,8}$/i;
// [{iso, what, line}] for dates something is wanted by.
const WANTS = /\b(?:due|by|before|deadline|expires?|expiration|until|no later than|on or before|ends?|last day|respond|valid thr(?:u|ough)|exp|hearing|appointment|court date|scheduled|return)\b\W*(?:\w+\W+){0,3}$/i;
export function deadlines(lines, year = isoDay()) {
  const out = [];
  lines.forEach((line, i) => { for (const d of dates(line, year)) { let before = line.slice(0, d.at); if (!before.replace(/[ :]/g, "") && i) before = lines[i - 1]; if (WANTS.test(before)) out.push({ iso: d.iso, what: line.length > 12 || !i ? line : tidy(lines[i - 1] + " " + line), line: i, time: times(line)[0] || "" }); } });
  const text = lines.join(" "), first = lines.flatMap((l) => dates(l))[0], m = text.match(/\b(?:returns?|refunds?|exchanges?|returned|refunded|exchanged)\b[^.]{0,60}?\b(\d{1,3})[ -]days?\b/i) || text.match(/\b(\d{1,3})[ -]days?\b[^.]{0,30}?\b(?:returns?|refunds?|exchanges?)\b/i);
  if (first && m) out.push({ iso: addDays(first.iso, +m[1]), what: `Last day to return it (bought ${first.iso}, ${m[1]} days)`, line: -1, time: "" });
  return out;
}

// ---------------------------------------------------------------- private details
export const PRIVATE = { ssn: "Social Security numbers", card: "Card numbers", account: "Account numbers", birth: "Dates of birth", phone: "Phone numbers", email: "E-mail addresses", address: "Street addresses", secret: "Passwords and codes", number: "Case and ID numbers", person: "Names after Dear, Mr, Dr ..." };
// Where a line has card numbers: [[at, length]]. Set out like a card it is one, even when a digit was misread; other long numbers have to add up like one. A number that stands beside another is still found.
export function cards(t) {
  const out = [], D = "[ \u2010-\u2015-]"; for (const run of t.matchAll(new RegExp(`(?<![\\w-])\\d(?:${D}?\\d){12,}(?![\\w-])`, "g"))) {
    const g = [...run[0].matchAll(/\d+/g)]; for (let i = 0; i < g.length; i++) { let digits = "", hit = 0; for (let j = i; j < g.length && digits.length < 20; j++) { digits += g[j][0]; const n = g[j].index + g[j][0].length - g[i].index, x = run[0].slice(g[i].index, g[i].index + n); if ((digits.length >= 13 && digits.length <= 19 && "23456".includes(digits[0]) && luhn(digits)) || CARD.test(x)) hit = [n, j]; } if (hit) { out.push([run.index + g[i].index, hit[0]]); i = hit[1]; } }
  } return out;
}
const CARD = /^[2-6]\d{3}([ \u2010-\u2015-])\d{4}\1\d{4}\1\d{4}$|^3[47]\d\d([ \u2010-\u2015-])\d{6}\2\d{5}$/;
// [{line, start, end, what}] for what identifies someone.
export function privateSpans(lines, kinds = ["ssn", "card", "account", "birth", "phone", "email", "address", "secret"], words = []) { // looked at again with what was found covered: words that the camera ran together hide one thing behind another
  const out = []; let now = lines; for (let n = 0; n < 6; n++) { const more = privateOnce(now, kinds, words); if (!more.length) break; out.push(...more); now = now.map((t, i) => more.filter((s) => s.line === i).reduce((l, s) => l.slice(0, s.start) + "\u2588".repeat(s.end - s.start) + l.slice(s.end), t)); } return out;
}
function privateOnce(lines, kinds, words) {
  const out = [], on = (k) => kinds.includes(k), put = (line, start, len, what) => { if (len > 0 && /[^\u2588\s]/.test(lines[line].slice(start, start + len))) out.push({ line, start, end: start + len, what }); };
  const value = /^\W*([A-Z]{0,4}[ -]?\d[\d -]{3,})\W*$/i; // a line that is only a number: what a form has under its label
  lines.forEach((t, i) => {
    const next = lines[i + 1] || "";
    if (on("ssn")) { for (const m of t.matchAll(/(?<![\w-])(?:\d{3}|[xX*]{3})(?:( ?[-\u2010-\u2015.] ?)(?:\d{2}|[xX*]{2}) ?[-\u2010-\u2015.] ?| (?:\d{2}|[xX*]{2}) )\d{4}(?![\w-])/g)) put(i, m.index, m[0].length, "ssn"); for (const m of t.matchAll(/\b(?:ssn|ss ?#|s\.s\.n?\.?|social security(?: (?:number|no\.?|num|#))?)[^\n\d]{0,14}(\d{9})(?!\d)/gi)) put(i, m.index + m[0].length - 9, 9, "ssn"); if (/\b(?:ssn|social security(?: (?:number|no\.?|#))?)\W*$/i.test(t)) { const m = next.match(/^\W*(\d{9})\W*$/); if (m) put(i + 1, next.indexOf(m[1]), 9, "ssn"); } }
    if (on("card")) for (const [at, n] of cards(t)) put(i, at, n, "card");
    if (on("account")) { const of = "(?:account|acct|routing|iban|member id|policy)"; for (const m of t.matchAll(new RegExp(`\\b${of}\\b[^\\n\\d]{0,15}?([A-Z]{0,4}[ -]?\\d[\\d -]{4,})`, "gi"))) { const v = m[1].replace(/^[a-z]{1,4} (?=\d)/, "").replace(/^[ -]+/, ""); put(i, m.index + m[0].length - v.length, v.trimEnd().length, "account"); } if (new RegExp(`\\b${of}(?: (?:number|no\\.?|num|id|#))?\\W*$`, "i").test(t)) { const m = next.match(value); if (m) put(i + 1, next.indexOf(m[1]), m[1].trimEnd().length, "account"); } }
    if (on("birth")) for (const m of t.matchAll(/\b(?:date of birth|birth ?date|birthday|d\.?o\.?b\.?|born)(?![a-z])[^\n\d]{0,14}/gi)) { const at = m.index + m[0].length, here = dates(t.slice(m.index)).slice(0, 1); if (here.length) put(i, m.index + here[0].at, here[0].shown.length, "birth"); else if (!t.slice(at).trim()) for (const d of dates(next).slice(0, 1)) if (!/[A-Za-z]{3}/.test(next.slice(0, d.at))) put(i + 1, d.at, d.shown.length, "birth"); }
    if (on("phone")) phones(t).forEach((p) => put(i, p.at, p.shown.length, "phone"));
    if (on("email")) emails(t).forEach((e) => put(i, e.at, e.shown.length, "email"));
    if (on("secret")) for (const m of t.matchAll(/\b(?:password|passcode|pass|pin|security code|verification code|login code|code)\b\s*(?:is|[:=#])\s*(\S+)/gi)) put(i, m.index + m[0].length - m[1].length, m[1].length, "secret");
    if (on("number")) references(t).forEach((r) => put(i, r.at, r.shown.length, "number"));
    if (on("person")) people(t).forEach((p) => put(i, p.at, p.shown.length, "person"));
    for (const w of words) { const q = low(tidy(w)); if (!q) continue; const l = low(t); for (let at = l.indexOf(q); at >= 0; at = l.indexOf(q, at + q.length)) put(i, at, q.length, "word"); }
  });
  if (on("address")) addresses(lines).forEach((a) => { put(a.line, a.at, a.next ? lines[a.line].length - a.at : a.value.length > a.shown.length ? lines[a.line].length - a.at : a.shown.length, "address"); if (a.next) put(a.line + 1, 0, lines[a.line + 1].length, "address"); });
  return out;
}
export function redactText(lines, kinds, words) { // parts that overlap are one part: cut one after the other they would leave a piece of each other standing
  const cut = privateSpans(lines, kinds, words).sort((a, b) => a.start - b.start), of = lines.map(() => []); for (const c of cut) { const l = of[c.line], last = l[l.length - 1]; if (last && c.start <= last[1]) last[1] = Math.max(last[1], c.end); else l.push([c.start, c.end]); }
  return lines.map((t, i) => of[i].reduceRight((s, [a, b]) => s.slice(0, a) + "\u2588".repeat(Math.max(3, Math.min(12, b - a))) + s.slice(b), t));
}

// ---------------------------------------------------------------- what kind of page
export function kindOf(lines) {
  const t = lines.join("\n"), has = (r) => r.test(t), score = { Receipt: 0, Bill: 0, Letter: 0, Form: 0, Ticket: 0, Medical: 0, Court: 0 };
  const prices = lines.filter((l) => /\d\.\d\d\s*[A-Z]?$/.test(l)).length;
  if (has(/\b(subtotal|sub total|change due|cashier|visa|mastercard|debit|items? sold|thank you for shopping|tender)\b/i)) score.Receipt += 2; if (prices >= 3) score.Receipt += 1; if (has(/^\W*total\b/im) && prices >= 2) score.Receipt += 1;
  if (has(/\b(amount due|balance due|payment due|please pay|statement date|minimum payment|billing period|invoice)\b/i)) score.Bill += 3;
  if (has(/^\s*dear\b/im)) score.Letter += 2; if (has(/\b(sincerely|regards|respectfully|yours truly)\b/i)) score.Letter += 2;
  if (formAnswers(lines).length >= 3) score.Form += 2; if (has(/\b(application|applicant|form [A-Z\d-]+|signature|please print)\b/i)) score.Form += 1;
  if (has(/\b(boarding|gate|seat|admit one|row \w+)\b/i)) score.Ticket += 2;
  if (has(/\b(patient|diagnosis|lab results?|prescription|mg\b|physician|medicaid|medicare)\b/i)) score.Medical += 2;
  if (has(/\b(plaintiff|defendant|petitioner|docket|judicial district|hearing|court of|vs?\.)\b/i)) score.Court += 2; if (has(/\bLa\. ?R\.S\.|\bcourt\b/i)) score.Court += 1;
  const [best, n] = Object.entries(score).sort((a, b) => b[1] - a[1])[0];
  return n >= 2 ? best : "Other";
}
export const KINDS = ["Receipt", "Bill", "Letter", "Form", "Court", "Medical", "Ticket", "Chat", "Other"];

// ---------------------------------------------------------------- receipts
const SPEND = [["Gas", /\b(gas|fuel|unleaded|diesel|gallons?|shell|exxon|chevron|racetrac|circle k|texaco|valero|murphy)\b/i], ["Pharmacy", /\b(pharmacy|walgreens|cvs|rite aid|rx)\b/i],
  ["Eating out", /\b(restaurant|cafe|caf\u00e9|grill|pizza|burger|coffee|server|gratuity|tip|dine|diner|bar|taco|sonic|mcdonald|popeyes|raising cane)\b/i],
  ["Groceries", /\b(grocer(?:y|ies)|market|supermarket|foods?|rouses|albertsons|winn.?dixie|kroger|aldi|milk|bread|eggs|produce)\b/i],
  ["Home", /\b(home depot|lowe'?s|hardware|ace|furniture|paint|lumber)\b/i], ["Clothes", /\b(apparel|clothing|shoes|shirt|ross|marshalls|tj ?maxx|old navy)\b/i]];
export const SPENDING = [...SPEND.map((s) => s[0]), "Other"];
const NOT_ITEM = /\b(sub ?total|total|tax|tip|gratuity|change|cash|visa|mastercard|debit|credit|amex|discover|balance|due|tender|payment|auth|approval|saved|savings|card|account|points|rounding)\b/i;
export function receipt(lines) {
  const r = { store: "", date: "", total: null, tax: null, tip: null, paid: "", items: [], spend: "Other", adds: null };
  r.store = lines.slice(0, 5).find((l) => /[A-Za-z]{3}/.test(l) && !dates(l).length && !phones(l).length && !/\d{3,}.*\b(st|ave|rd|blvd|hwy)\b/i.test(l) && !/^(receipt|welcome|thank|order|invoice)\b/i.test(l)) || "";
  r.store = tidy(r.store.replace(/\s*(?:store|#)\s*#?\d+.*$/i, "")) || r.store;
  r.date = lines.flatMap((l) => dates(l))[0]?.iso || "";
  const last = (l, i) => { const a = amounts(l); if (a.length) return a[a.length - 1].value; const b = amounts(lines[i + 1] || ""); return b.length === 1 && /^\W*\$?[\d.,]+\W*$/.test(lines[i + 1]) ? b[0].value : null; };
  lines.forEach((l, i) => {
    const v = last(l, i); if (v === null) return;
    if (/\b(?:sales )?tax\b/i.test(l) && !/\btotal\b/i.test(l)) r.tax = (r.tax || 0) + v;
    else if (/\b(tip|gratuity)\b/i.test(l)) r.tip = v;
    else if (/\b(grand total|total due|amount paid|balance due|total)\b/i.test(l) && !/\b(sub ?total|total (?:items|savings|saved|tax|number))\b/i.test(l)) r.total = r.total === null ? v : Math.max(r.total, v);
    else if (!NOT_ITEM.test(l) && amounts(l).length) { const a = amounts(l).pop(), name = tidy(l.slice(0, a.at).replace(/[.\s$]+$/, "").replace(/^\d{6,}\s*/, "")); if (/[A-Za-z]{2}/.test(name) && !dates(l).length) r.items.push({ name, price: a.value }); }
  });
  const t = lines.join("\n"), pay = [["Apple Pay", /apple pay/i], ["Visa", /\bvisa\b/i], ["Mastercard", /\bmaster ?card\b/i], ["Amex", /\bam(?:erican )?ex(?:press)?\b/i], ["Discover", /\bdiscover\b/i], ["EBT", /\bebt|snap\b/i], ["Debit", /\bdebit\b/i], ["Cash", /\bcash\b(?! ?back)/i], ["Check", /\bcheck #?\d/i]].find((p) => p[1].test(t));
  const tail = t.match(/(?:[*xX\u2022.]{2,}\s?|ending in\s|acct\D{0,8})(\d{4})(?!\d)/); r.paid = pay ? pay[0] + (tail ? " " + tail[1] : "") : tail ? "Card " + tail[1] : "";
  const sum = r.items.reduce((s, x) => s + x.price, 0);
  const short = r.total === null ? 0 : Math.round((r.total - sum - (r.tax || 0) - (r.tip || 0)) * 100); // a price whose point got lost ("TAX 112") is taken only when it is exactly what is missing
  if (short > 0) for (const l of lines) { const m = l.match(/^(.*[A-Za-z]{2}.*?)\s+\$?(\d{1,4})[ ,]?(\d\d)$/); if (!m || amounts(l).length || dates(l).length || +(m[2] + m[3]) !== short || /\b(sub ?total|total|visa|mastercard|debit|card|ending|store|#)\b/i.test(l)) continue; if (/\btax\b/i.test(l)) r.tax = (r.tax || 0) + short / 100; else if (!NOT_ITEM.test(l)) r.items.push({ name: tidy(m[1]), price: short / 100 }); else continue; break; }
  const whole = r.items.reduce((s, x) => s + x.price, 0) + (r.tax || 0) + (r.tip || 0);
  if (r.total !== null && r.items.length > 1) r.adds = Math.abs(whole - r.total) < 0.015;
  r.spend = (SPEND.find((s) => s[1].test(r.store)) || SPEND.find((s) => s[1].test(t)) || ["Other"])[0];
  return r;
}
// The same, for lines some of which have a second reading (alts[i], or ""): when the sum doesn't come out, the readings with which it does are taken.
export function receiptOf(lines, alts) {
  const r = receipt(lines), open = alts.map((a, i) => a ? i : -1).filter((i) => i >= 0).slice(0, 8); r.swapped = []; if (r.adds === true || !open.length) return r;
  const ways = Array.from({ length: (1 << open.length) - 1 }, (_, n) => n + 1).sort((a, b) => a.toString(2).replace(/0/g, "").length - b.toString(2).replace(/0/g, "").length || a - b);
  for (const way of ways) { const on = open.filter((_, k) => way >> k & 1), x = receipt(lines.map((l, i) => on.includes(i) ? alts[i] : l)); if (x.adds === true) return { ...x, swapped: on }; } return r;
}
// {months: [[yyyy-mm, sum]], stores: [[name, sum, count]], kinds: ..., total, count}
export function spending(list) {
  const by = (f) => { const m = new Map(); for (const r of list) { if (typeof r.total !== "number") continue; const k = f(r); if (!k) continue; const o = m.get(k) || [k, 0, 0]; o[1] += r.total; o[2]++; m.set(k, o); } return [...m.values()].map((o) => [o[0], Math.round(o[1] * 100) / 100, o[2]]); };
  const total = Math.round(list.reduce((s, r) => s + (typeof r.total === "number" ? r.total : 0), 0) * 100) / 100;
  return { months: by((r) => (r.date || "").slice(0, 7)).sort((a, b) => a[0] < b[0] ? -1 : 1), stores: by((r) => r.store || "Unknown store").sort((a, b) => b[1] - a[1]), kinds: by((r) => r.spend || "Other").sort((a, b) => b[1] - a[1]), total, count: list.length };
}
export const sameReceipt = (a, b) => a.date === b.date && a.total === b.total && a.total !== null && nearly(a.store, b.store) > 0.7;

// ---------------------------------------------------------------- forms
const Q = "[A-Z0-9][\\w /&'\u2019()#.,-]{1,58}?", BOX = "(?:\\[([xXvV*\u2713\u2714])\\]|\\(([xXvV*])\\)|([\u2611\u2612\u2713\u2714\u25a0])|\\[\\s?\\]|\\(\\s?\\)|[\u2610\u25a1])";
export function formAnswers(lines) {
  const out = [], label = new RegExp(`^${Q}\\s*(?::|_{3,}|\\.{4,})|${BOX}`);
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i], boxes = [...line.matchAll(new RegExp(`${BOX}\\s*([^\\[\\](){}\u2610-\u2612\u2713\u2714\u25a0\u25a1]+)`, "g"))];
    if (boxes.length) { out.push({ q: line.slice(0, boxes[0].index).replace(/[ :?]+$/, "").trim() || "Ticked", a: boxes.filter((m) => m[1] || m[2] || m[3]).map((m) => m[4].trim()).join(", "), line: i, options: boxes.map((m) => m[4].trim()) }); continue; }
    const m = line.match(new RegExp(`^(${Q})\\s*(?:[:?](?!//)\\s?|(?=_{3,}|\\.{4,}))[ _.\u2026]*(.*?)[ _\u2026]*$`));
    if (!m || /\d:\d\d\b/.test(line.split(":")[0] + ":" + (line.split(":")[1] || "").slice(0, 2)) && !/[A-Za-z]{3}/.test(m[1]) || /^https?$/i.test(m[1])) continue;
    let a = m[2].trim(); const at = i;
    if (!a && i + 1 < lines.length && !line.includes("_") && !label.test(lines[i + 1])) { a = lines[i + 1].replace(/^[ _]+|[ _]+$/g, ""); i++; }
    out.push({ q: m[1].trim(), a, line: at });
  }
  return out;
}

// ---------------------------------------------------------------- how alike, and what changed
const key = (s) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");
export function nearly(a, b) { // 0 to 1
  a = key(a || ""); b = key(b || ""); if (!a || !b) return a === b ? 1 : 0; if (a === b) return 1; if (a.length > 400 || b.length > 400) { a = a.slice(0, 400); b = b.slice(0, 400); }
  let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) { const row = [i]; for (let j = 1; j <= b.length; j++) row[j] = Math.min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); prev = row; }
  return 1 - prev[b.length] / Math.max(a.length, b.length);
}
// The shortest way from one list of numbers to another (Myers): [["same"|"cut"|"new", i, j]], or null when it takes more than `most` steps.
function steps(A, B, most) {
  const N = A.length, M = B.length, max = Math.min(N + M, most), V = new Int32Array(2 * max + 3), off = max + 1, trace = []; let done = -1;
  for (let d = 0; d <= max && done < 0; d++) { trace.push(V.slice(off - d - 1, off + d + 2)); for (let k = -d; k <= d; k += 2) { let x = k === -d || (k !== d && V[off + k - 1] < V[off + k + 1]) ? V[off + k + 1] : V[off + k - 1] + 1, y = x - k; while (x < N && y < M && A[x] === B[y]) { x++; y++; } V[off + k] = x; if (x >= N && y >= M) { done = d; break; } } }
  if (done < 0) return null; const out = []; let x = N, y = M;
  for (let d = done; d > 0; d--) { const v = trace[d], o = d + 1, k = x - y, pk = k === -d || (k !== d && v[o + k - 1] < v[o + k + 1]) ? k + 1 : k - 1, px = v[o + pk], py = px - pk; while (x > px && y > py) out.push(["same", --x, --y]); if (x === px) out.push(["new", x, --y]); else out.push(["cut", --x, y]); }
  while (x > 0 && y > 0) out.push(["same", --x, --y]); return out.reverse();
}
// [{op: "same"|"cut"|"new", text}] word by word; two long letters with little in common line by line first, so that a phone has room for it.
export function diffWords(a, b) {
  const A = a.match(/\S+|\n/g) || [], B = b.match(/\S+|\n/g) || [], ids = new Map(), id = (w) => { const k = key(w), n = k ? k + "\0" + w.replace(/[\p{L}\p{N}]/gu, "") : w; if (!ids.has(n)) ids.set(n, ids.size); return ids.get(n); }, X = A.map(id), Y = B.map(id), ops = [];
  let head = 0, tail = 0; while (head < X.length && head < Y.length && X[head] === Y[head]) head++; while (tail < X.length - head && tail < Y.length - head && X[X.length - 1 - tail] === Y[Y.length - 1 - tail]) tail++;
  const put = (list, i, j) => { for (const [op, x, y] of list) ops.push([op, op === "cut" ? A[i + x] : B[j + y]]); }, cut = (i, e) => { for (; i < e; i++) ops.push(["cut", A[i]]); }, add = (j, e) => { for (; j < e; j++) ops.push(["new", B[j]]); };
  for (let i = 0; i < head; i++) ops.push(["same", B[i]]);
  const ax = X.slice(head, X.length - tail), bx = Y.slice(head, Y.length - tail), whole = steps(ax, bx, 1600); if (whole) put(whole, head, head);
  else {
    const lines = (l) => { const out = []; let at = 0; const end = ids.get("\n"); l.forEach((n, i) => { if (n === end || i === l.length - 1) { out.push([at, i + 1]); at = i + 1; } }); return out; }, la = lines(ax), lb = lines(bx), names = new Map(), name = (l, [s, e]) => { const k = l.slice(s, e).join(","); if (!names.has(k)) names.set(k, names.size); return names.get(k); }, way = steps(la.map((r) => name(ax, r)), lb.map((r) => name(bx, r)), 1600);
    if (!way) { cut(head, X.length - tail); add(head, Y.length - tail); }
    else for (let n = 0; n < way.length;) { if (way[n][0] === "same") { const [s, e] = lb[way[n][2]]; for (let j = s; j < e; j++) ops.push(["same", B[head + j]]); n++; continue; } const c = [], w = []; while (n < way.length && way[n][0] !== "same") { if (way[n][0] === "cut") c.push(la[way[n][1]]); else w.push(lb[way[n][2]]); n++; } const [cs, ce] = c.length ? [c[0][0], c.at(-1)[1]] : [0, 0], [ws, we] = w.length ? [w[0][0], w.at(-1)[1]] : [0, 0], part = c.length && w.length ? steps(ax.slice(cs, ce), bx.slice(ws, we), 500) : null; if (part) put(part, head + cs, head + ws); else { if (c.length) cut(head + cs, head + ce); if (w.length) add(head + ws, head + we); } }
  }
  for (let j = Y.length - tail; j < Y.length; j++) ops.push(["same", B[j]]);
  const out = []; for (const [op, w] of ops) { const l = out[out.length - 1]; if (l && l.op === op) l.text += (w === "\n" || l.text.endsWith("\n") ? "" : " ") + w; else out.push({ op, text: w }); } return out;
}
export function factsChanged(a, b) { const f = (t) => new Map(facts(t).filter((x) => x.kind !== "link").map((x) => [x.kind + "|" + x.value, x])), A = f(a), B = f(b); return { gone: [...A].filter(([k]) => !B.has(k)).map((x) => x[1]), added: [...B].filter(([k]) => !A.has(k)).map((x) => x[1]) }; }

// ---------------------------------------------------------------- chats
// Lines with boxes, {t, box: [x0, y0, x1, y1]}, on a page `width` wide: [{who: "me"|"them"|"note", text}]
export function bubbles(lines, width, height) {
  const clean = lines.filter((l) => l.t && !(l.box[1] < height * 0.055 && /\d:\d\d|%|5G|LTE/.test(l.t)) && !(l.box[1] > height * 0.93 && /^(\W*(i?message|text message|aa|type a message)\W*)$/i.test(l.t)) && !/^(delivered|read|sent)(\s+\d.*)?$/i.test(l.t)), out = [];
  for (const l of clean) {
    const left = l.box[0] / width, right = 1 - l.box[2] / width, h = l.box[3] - l.box[1], last = out[out.length - 1];
    const gap = last ? l.box[1] - last.y1 : 1e9;
    const joins = last && gap < Math.max(h, last.h) * 0.85 && (Math.abs(last.x0 - l.box[0]) < width * 0.035 || (last.who === "me" && right < 0.3 && Math.abs(last.x0 - l.box[0]) < width * 0.12)) && last.who !== "note";
    if (joins) { last.text += " " + l.t; last.y1 = l.box[3]; last.x0 = Math.min(last.x0, l.box[0]); last.x1 = Math.max(last.x1, l.box[2]); last.n++; continue; }
    const middle = Math.abs(left - right) < 0.09 && left > 0.2, stamp = /^(today|yesterday|mon|tue|wed|thu|fri|sat|sun|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|\d{1,2}[:/])/i.test(l.t) && l.t.length < 34;
    out.push({ who: middle && (stamp || left > 0.3) ? "note" : left > right + 0.015 ? "me" : "them", text: l.t, x0: l.box[0], x1: l.box[2], y0: l.box[1], y1: l.box[3], h, n: 1 });
  }
  return out.map(({ who, text, y0, y1 }) => ({ who, text: tidy(text), cutTop: y0 < height * 0.02, cutEnd: y1 > height * 0.98 }));
}
// The order in which screenshots follow each other, by what the end of one and the start of another both show: [0, 2, 1]. As given, when that joins as many.
export function chatOrder(parts) {
  const n = parts.length, as = parts.map((_, i) => i); if (n < 2 || n > 60) return as; const joins = (o) => mergeChats(o.map((i) => parts[i])).joined, given = joins(as); if (given === n - 1) return as;
  const after = as.map((i) => as.map((j) => { if (i === j) return 0; const r = mergeChats([parts[i], parts[j]]); return r.joined ? parts[i].length + parts[j].length - r.messages.length : 0; })), pairs = as.flatMap((i) => as.map((j) => [after[i][j], i, j])).filter((p) => p[0]).sort((a, b) => b[0] - a[0] || Math.abs(a[2] - a[1] - 1) - Math.abs(b[2] - b[1] - 1)), next = new Map(), prev = new Map(), end = (i) => { while (next.has(i)) i = next.get(i); return i; };
  for (const [, i, j] of pairs) if (!next.has(i) && !prev.has(j) && end(j) !== i) { next.set(i, j); prev.set(j, i); }
  const out = []; for (const i of as) if (!prev.has(i)) for (let k = i; k !== undefined; k = next.get(k)) out.push(k); return out.length === n && joins(out) > given ? out : as;
}
// Several screenshots of one chat, in order, as one conversation: what two of them both show comes once.
export function mergeChats(parts) {
  let all = [], joined = 0, gaps = 0;
  parts.forEach((part, n) => {
    if (!n) { all = part.map((m) => ({ ...m, shot: 1 })); return; }
    const same = (a, b, edge) => { if (a.who !== b.who && a.who !== "note" && b.who !== "note") return false; const x = key(a.text), y = key(b.text); return x === y || nearly(a.text, b.text) >= 0.82 || (edge && Math.min(x.length, y.length) >= 6 && (x.includes(y) || y.includes(x))); };
    // "See you at 5" and "See you at 6" are nearly the same letters and still two messages: where the numbers differ, half of the shared ones have to be exactly the same.
    const digits = (t) => t.replace(/\D/g, ""), sure = (tail, now) => tail.every((m, i) => digits(m.text) === digits(now[i].text) || nearly(m.text, now[i].text) < 0.82) || tail.filter((m, i) => key(m.text) === key(now[i].text)).length * 2 >= tail.length;
    let best = 0;
    for (let k = Math.min(all.length, part.length); k > 0 && !best; k--) { const tail = all.slice(-k); if (tail.every((m, i) => same(m, part[i], i === 0 || i === k - 1)) && (k > 1 || key(part[0].text).length >= 4) && sure(tail, part)) best = k; }
    if (best) { joined++; for (let i = 0; i < best; i++) { const a = all[all.length - best + i], b = part[i]; if (b.text.length > a.text.length) a.text = b.text; } } else gaps++;
    if (!best) all.push({ who: "note", text: "(these two screenshots don't overlap)", gap: true, shot: n + 1 });
    all.push(...part.slice(best).map((m) => ({ ...m, shot: n + 1 })));
  });
  return { messages: all.map(({ who, text, shot, gap }) => ({ who, text, shot, ...(gap ? { gap } : {}) })), joined, gaps };
}
export function chatFacts(messages) { const c = { me: 0, them: 0, meWords: 0, themWords: 0 }; for (const m of messages) if (m.who !== "note") { c[m.who]++; c[m.who + "Words"] += m.text.split(/\s+/).length; } const last = messages.map((m) => m.who).lastIndexOf("me"), open = messages.slice(last + 1).filter((m) => m.who === "them" && m.text.includes("?")).map((m) => m.text); const end = [...messages].reverse().find((m) => m.who !== "note"); return { ...c, unanswered: open, waiting: end?.who === "them" }; }

// ---------------------------------------------------------------- searching what was read
const wanted = (query) => (low(query).match(/"[^"]+"|\S+/g) || []).map((w) => w.replace(/"/g, "").trim()).filter(Boolean);
export function finder(query, mode = "all") { const words = wanted(query); return (text) => { if (!words.length) return true; const t = low(text); return mode === "any" ? words.some((w) => t.includes(w)) : words.every((w) => t.includes(w)); }; }
export function snippets(lines, query, most = 3) { const words = wanted(query); if (!words.length) return lines.slice(0, 2).map((t) => ({ t, hits: [] })); const out = []; for (const t of lines) { const l = low(t), hits = []; for (const w of words) for (let at = l.indexOf(w); at >= 0; at = l.indexOf(w, at + w.length)) hits.push([at, at + w.length]); if (hits.length) { hits.sort((a, b) => a[0] - b[0]); const flat = []; for (const h of hits) { const e = flat[flat.length - 1]; if (e && h[0] <= e[1]) e[1] = Math.max(e[1], h[1]); else flat.push(h); } out.push({ t, hits: flat }); if (out.length >= most) break; } } return out; }
export function shorten(lines, n = 3) { // the sentences that say the most
  const text = lines.join(" "), all = (text.match(/[^.!?]+(?:[.!?]+(?=\s|$)|$)/g) || []).map(tidy).filter((s) => s.split(" ").length >= 4); if (all.length <= n) return all;
  const stop = new Set("the a an and or of to in on at for with is are was were be been this that it as by from your you we our i my not no if will can may have has had do does".split(" ")), count = {}; for (const s of all) for (const w of new Set(s.toLowerCase().match(/[a-z]{3,}/g) || [])) if (!stop.has(w)) count[w] = (count[w] || 0) + 1;
  return all.map((s, i) => { const w = (s.toLowerCase().match(/[a-z]{3,}/g) || []).filter((x) => !stop.has(x)); return [(w.reduce((t, x) => t + count[x], 0) + 3 * (s.match(/\$?\d[\d,./-]*/g) || []).length) / Math.sqrt(4 + w.length), i, s]; }).sort((a, b) => b[0] - a[0]).slice(0, n).sort((a, b) => a[1] - b[1]).map((x) => x[2]);
}
// JSON the way Python's json.dumps(sort_keys=True, ensure_ascii=False, separators=(",", ":")) writes it: a log's fingerprints match on both sides.
export function sortedJson(v) { if (Array.isArray(v)) return "[" + v.map(sortedJson).join(",") + "]"; if (v && typeof v === "object") return "{" + Object.keys(v).sort((a, b) => a < b ? -1 : 1).map((k) => JSON.stringify(k) + ":" + sortedJson(v[k])).join(",") + "}"; return JSON.stringify(v); }
