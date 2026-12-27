// What a page of text says: dates, money, private details, receipts, forms, chats and what changed.
// No page and no storage in here: every function takes text and gives back plain values.
const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
const MONTH = "(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)";
const STREETS = "(?:street|st|avenue|ave|road|rd|boulevard|blvd|drive|dr|lane|ln|court|ct|circle|cir|way|place|pl|highway|hwy|parkway|pkwy|terrace|ter|trail|loop|square|sq)";
export const tidy = (s) => String(s ?? "").replace(/[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad]/g, "").replace(/[ \t\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]+/g, " ").trim();
export const pad = (n, w = 2) => String(n).padStart(w, "0");
export function isoDay(d = new Date()) { return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; }
export function asDate(iso) { const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d); }
export function addDays(iso, n) { const d = asDate(iso); d.setDate(d.getDate() + n); return isoDay(d); }
export function daysUntil(iso, from = isoDay()) { return Math.round((asDate(iso) - asDate(from)) / 86400000); }
export function longDay(iso, year = true) { return asDate(iso).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", ...(year ? { year: "numeric" } : {}) }); }
function real(y, m, d) { if (y < 100) y += y < 70 ? 2000 : 1900; const t = new Date(y, m - 1, d); return y >= 1900 && y < 2200 && t.getMonth() === m - 1 && t.getDate() === d ? `${y}-${pad(m)}-${pad(d)}` : ""; }

// [{iso, shown, at}] for every full date in a line; "March 3" without a year takes the year given.
export function dates(line, year = 0) {
  const out = [], add = (iso, m) => { if (iso && !out.some((o) => m.index < o.at + o.shown.length && o.at < m.index + m[0].length)) out.push({ iso, shown: m[0], at: m.index }); };
  let m, r;
  r = /(?<![\d.])(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)/g; while ((m = r.exec(line))) add(real(+m[1], +m[2], +m[3]), m);
  r = /(?<![\w./-])(\d{1,2})([/.-])(\d{1,2})\2(\d{4}|\d{2})(?![\d/-]|\.\d)/g; while ((m = r.exec(line))) if (m[2] !== "." || m[4].length === 4) add(real(+m[4], +m[1], +m[3]), m);
  r = new RegExp(`\\b(${MONTH})(?:\\. ?| )(\\d{1,2})(?:st|nd|rd|th)?(?:(?:[,.] ?| )(\\d{4}))?(?![\\d:])`, "gi");
  while ((m = r.exec(line))) if (m[3] || year) add(real(+(m[3] || year), MONTHS.indexOf(m[1].slice(0, 3).toLowerCase()) + 1, +m[2]), m);
  r = new RegExp(`(?<!\\d)(\\d{1,2})(?:st|nd|rd|th)? (${MONTH})(?:[.,]{1,2} ?| )(\\d{4})(?!\\d)`, "gi");
  while ((m = r.exec(line))) add(real(+m[3], MONTHS.indexOf(m[2].slice(0, 3).toLowerCase()) + 1, +m[1]), m);
  return out.sort((a, b) => a.at - b.at);
}
export function times(line) { const out = []; for (const m of line.matchAll(/(?<![\d:.])(\d{1,2})(?::(\d\d))?\s?([ap])\.?\s?m\b\.?|(?<![\d:.])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])/gi)) { let h = +(m[1] ?? m[4]); const min = m[2] ?? m[5] ?? "00"; if (m[3]) { if (h < 1 || h > 12) continue; h = (h % 12) + (/p/i.test(m[3]) ? 12 : 0); } if (+min < 60) out.push(`${pad(h)}:${min}`); } return out; }
export function amounts(line) {
  const out = [];
  for (const m of line.matchAll(/(-|\()?\s?\$\s?(\d{1,3}(?:,\d{3})+|\d+)(\.\d{2})?(?!\d)|(?<![\d.,/:$-])(-)?(\d{1,3}(?:,\d{3})+|\d+)\.(\d{2})(?![\d.%]|,\d)/g)) {
    const v = m[2] ? Number(m[2].replace(/,/g, "") + (m[3] || "")) : Number(m[5].replace(/,/g, "") + "." + m[6]);
    if (v < 1e9) out.push({ value: (m[1] || m[4]) ? -v : v, shown: m[0].trim(), at: m.index });
  }
  return out;
}
export const money = (v, sign = "$") => (v < 0 ? "-" : "") + sign + Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export function phones(line) { const out = []; for (const m of line.matchAll(/(?<![\w.-])(?:\+?1[ .-]?)?\(?([2-9]\d{2})\)?[ .-]{0,2}([2-9]\d{2})[ .-]?(\d{4})(?![\w-])/g)) if (/[ .()+-]/.test(m[0]) || m[0].length === 10) out.push({ value: `${m[1]}-${m[2]}-${m[3]}`, shown: m[0], at: m.index }); return out; }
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

// [{iso, what, line}] for dates something is wanted by.
const WANTS = /\b(?:due|by|before|deadline|expires?|expiration|until|no later than|on or before|ends?|last day|respond|valid thr(?:u|ough)|exp|hearing|appointment|court date|scheduled|return)\b\W*(?:\w+\W+){0,3}$/i;
export function deadlines(lines, year = new Date().getFullYear()) {
  const out = [];
  lines.forEach((line, i) => { for (const d of dates(line, year)) { let before = line.slice(0, d.at); if (!before.replace(/[ :]/g, "") && i) before = lines[i - 1]; if (WANTS.test(before)) out.push({ iso: d.iso, what: line.length > 12 || !i ? line : tidy(lines[i - 1] + " " + line), line: i, time: times(line)[0] || "" }); } });
  const text = lines.join(" "), first = lines.flatMap((l) => dates(l))[0], m = text.match(/\b(?:returns?|refunds?|exchanges?|returned|refunded|exchanged)\b[^.]{0,60}?\b(\d{1,3})[ -]days?\b/i) || text.match(/\b(\d{1,3})[ -]days?\b[^.]{0,30}?\b(?:returns?|refunds?|exchanges?)\b/i);
  if (first && m) out.push({ iso: addDays(first.iso, +m[1]), what: `Last day to return it (bought ${first.iso}, ${m[1]} days)`, line: -1, time: "" });
  return out;
}

// ---------------------------------------------------------------- private details
export const PRIVATE = { ssn: "Social Security numbers", card: "Card numbers", account: "Account numbers", birth: "Dates of birth", phone: "Phone numbers", email: "E-mail addresses", address: "Street addresses", secret: "Passwords and codes", number: "Case and ID numbers", person: "Names after Dear, Mr, Dr ..." };
// [{line, start, end, what}] for what identifies someone.
export function privateSpans(lines, kinds = ["ssn", "card", "account", "birth", "phone", "email", "address", "secret"], words = []) {
  const out = [], on = (k) => kinds.includes(k), put = (line, start, len, what) => { if (len > 0) out.push({ line, start, end: start + len, what }); };
  lines.forEach((t, i) => {
    if (on("ssn")) for (const m of t.matchAll(/(?<![\w-])\d{3}([- ])\d{2}\1\d{4}(?![\w-])/g)) put(i, m.index, m[0].length, "ssn");
    if (on("card")) for (const m of t.matchAll(/(?<![\w-])\d(?:[ -]?\d){12,18}(?![\w-])/g)) { const d = m[0].replace(/\D/g, ""); if (luhn(d) && "23456".includes(d[0])) put(i, m.index, m[0].length, "card"); }
    if (on("account")) for (const m of t.matchAll(/\b(?:account|acct|routing|iban|member id|policy)\b[^\n\d]{0,15}(\d[\d -]{4,})/gi)) put(i, m.index + m[0].length - m[1].length, m[1].trimEnd().length, "account");
    if (on("birth")) for (const m of t.matchAll(/\b(?:date of birth|birth ?date|d\.?o\.?b\.?|born)\b[^\n\d]{0,6}/gi)) for (const d of dates(t.slice(m.index + m[0].length)).slice(0, 1)) put(i, m.index + m[0].length + d.at, d.shown.length, "birth");
    if (on("phone")) phones(t).forEach((p) => put(i, p.at, p.shown.length, "phone"));
    if (on("email")) emails(t).forEach((e) => put(i, e.at, e.shown.length, "email"));
    if (on("secret")) for (const m of t.matchAll(/\b(?:password|passcode|pass|pin|security code|verification code|login code|code)\b\s*(?:is|[:=#])\s*(\S+)/gi)) put(i, m.index + m[0].length - m[1].length, m[1].length, "secret");
    if (on("number")) references(t).forEach((r) => put(i, r.at, r.shown.length, "number"));
    if (on("person")) people(t).forEach((p) => put(i, p.at, p.shown.length, "person"));
    for (const w of words) { const q = tidy(w).toLowerCase(); if (!q) continue; const low = t.toLowerCase(); for (let at = low.indexOf(q); at >= 0; at = low.indexOf(q, at + q.length)) put(i, at, q.length, "word"); }
  });
  if (on("address")) addresses(lines).forEach((a) => { put(a.line, a.at, a.next ? lines[a.line].length - a.at : a.value.length > a.shown.length ? lines[a.line].length - a.at : a.shown.length, "address"); if (a.next) put(a.line + 1, 0, lines[a.line + 1].length, "address"); });
  return out;
}
export function redactText(lines, kinds, words) { const cut = privateSpans(lines, kinds, words); return lines.map((t, i) => cut.filter((c) => c.line === i).sort((a, b) => b.start - a.start).reduce((s, c) => s.slice(0, c.start) + "\u2588".repeat(Math.max(3, Math.min(12, c.end - c.start))) + s.slice(c.end), t)); }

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
// [{op: "same"|"cut"|"new", text}] word by word (Myers, linear in what changed).
export function diffWords(a, b) {
  const A = a.match(/\S+|\n/g) || [], B = b.match(/\S+|\n/g) || [], same = (x, y) => x === y || (key(x) && key(x) === key(y) && x.replace(/[\w]/g, "") === y.replace(/[\w]/g, "")), N = A.length, M = B.length, max = Math.min(N + M, 6000), V = new Map([[1, 0]]), trace = [];
  let done = -1;
  for (let d = 0; d <= max && done < 0; d++) { trace.push(new Map(V)); for (let k = -d; k <= d; k += 2) { let x = k === -d || (k !== d && (V.get(k - 1) ?? -1) < (V.get(k + 1) ?? -1)) ? V.get(k + 1) ?? 0 : (V.get(k - 1) ?? 0) + 1, y = x - k; while (x < N && y < M && same(A[x], B[y])) { x++; y++; } V.set(k, x); if (x >= N && y >= M) { done = d; break; } } }
  const ops = []; if (done < 0) return [{ op: "cut", text: a }, { op: "new", text: b }];
  let x = N, y = M;
  for (let d = done; d >= 0; d--) { const v = trace[d], k = x - y, pk = k === -d || (k !== d && (v.get(k - 1) ?? -1) < (v.get(k + 1) ?? -1)) ? k + 1 : k - 1, px = d ? v.get(pk) ?? 0 : 0, py = d ? px - pk : 0; while (x > px && y > py && x > 0 && y > 0) { ops.push(["same", B[y - 1]]); x--; y--; } if (d) { if (x === px) { ops.push(["new", B[y - 1]]); y--; } else { ops.push(["cut", A[x - 1]]); x--; } } }
  ops.reverse(); const out = []; for (const [op, w] of ops) { const l = out[out.length - 1]; if (l && l.op === op) l.text += (w === "\n" || l.text.endsWith("\n") ? "" : " ") + w; else out.push({ op, text: w }); }
  return out;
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
// Several screenshots of one chat, in order, as one conversation: what two of them both show comes once.
export function mergeChats(parts) {
  let all = [], joined = 0, gaps = 0;
  parts.forEach((part, n) => {
    if (!n) { all = part.map((m) => ({ ...m, shot: 1 })); return; }
    const same = (a, b, edge) => { if (a.who !== b.who && a.who !== "note" && b.who !== "note") return false; const x = key(a.text), y = key(b.text); return nearly(a.text, b.text) >= 0.82 || (edge && Math.min(x.length, y.length) >= 6 && (x.includes(y) || y.includes(x))); };
    let best = 0;
    for (let k = Math.min(all.length, part.length); k > 0 && !best; k--) { const tail = all.slice(-k); if (tail.every((m, i) => same(m, part[i], i === 0 || i === k - 1)) && (k > 1 || key(part[0].text).length >= 4)) best = k; }
    if (best) { joined++; for (let i = 0; i < best; i++) { const a = all[all.length - best + i], b = part[i]; if (b.text.length > a.text.length) a.text = b.text; } } else gaps++;
    if (!best) all.push({ who: "note", text: "(these two screenshots don't overlap)", gap: true, shot: n + 1 });
    all.push(...part.slice(best).map((m) => ({ ...m, shot: n + 1 })));
  });
  return { messages: all.map(({ who, text, shot, gap }) => ({ who, text, shot, ...(gap ? { gap } : {}) })), joined, gaps };
}
export function chatFacts(messages) { const c = { me: 0, them: 0, meWords: 0, themWords: 0 }; for (const m of messages) if (m.who !== "note") { c[m.who]++; c[m.who + "Words"] += m.text.split(/\s+/).length; } const last = messages.map((m) => m.who).lastIndexOf("me"), open = messages.slice(last + 1).filter((m) => m.who === "them" && m.text.includes("?")).map((m) => m.text); const end = [...messages].reverse().find((m) => m.who !== "note"); return { ...c, unanswered: open, waiting: end?.who === "them" }; }

// ---------------------------------------------------------------- searching what was read
export function finder(query, mode = "all") { const words = (query.match(/"[^"]+"|\S+/g) || []).map((w) => w.replace(/"/g, "").toLowerCase()).filter(Boolean); return (text) => { const t = text.toLowerCase(); if (!words.length) return true; return mode === "any" ? words.some((w) => t.includes(w)) : words.every((w) => t.includes(w)); }; }
export function snippets(lines, query, most = 3) { const words = (query.match(/"[^"]+"|\S+/g) || []).map((w) => w.replace(/"/g, "").toLowerCase()).filter(Boolean); if (!words.length) return lines.slice(0, 2).map((t) => ({ t, hits: [] })); const out = []; for (const t of lines) { const low = t.toLowerCase(), hits = []; for (const w of words) for (let at = low.indexOf(w); at >= 0; at = low.indexOf(w, at + w.length)) hits.push([at, at + w.length]); if (hits.length) { hits.sort((a, b) => a[0] - b[0]); const flat = []; for (const h of hits) { const l = flat[flat.length - 1]; if (l && h[0] <= l[1]) l[1] = Math.max(l[1], h[1]); else flat.push(h); } out.push({ t, hits: flat }); if (out.length >= most) break; } } return out; }
export function shorten(lines, n = 3) { // the sentences that say the most
  const text = lines.join(" "), all = (text.match(/[^.!?]+(?:[.!?]+(?=\s|$)|$)/g) || []).map(tidy).filter((s) => s.split(" ").length >= 4); if (all.length <= n) return all;
  const stop = new Set("the a an and or of to in on at for with is are was were be been this that it as by from your you we our i my not no if will can may have has had do does".split(" ")), count = {}; for (const s of all) for (const w of new Set(s.toLowerCase().match(/[a-z]{3,}/g) || [])) if (!stop.has(w)) count[w] = (count[w] || 0) + 1;
  return all.map((s, i) => { const w = (s.toLowerCase().match(/[a-z]{3,}/g) || []).filter((x) => !stop.has(x)); return [(w.reduce((t, x) => t + count[x], 0) + 3 * (s.match(/\$?\d[\d,./-]*/g) || []).length) / Math.sqrt(4 + w.length), i, s]; }).sort((a, b) => b[0] - a[0]).slice(0, n).sort((a, b) => a[1] - b[1]).map((x) => x[2]);
}
// JSON the way Python's json.dumps(sort_keys=True, ensure_ascii=False, separators=(",", ":")) writes it: a log's fingerprints match on both sides.
export function sortedJson(v) { if (Array.isArray(v)) return "[" + v.map(sortedJson).join(",") + "]"; if (v && typeof v === "object") return "{" + Object.keys(v).sort((a, b) => a < b ? -1 : 1).map((k) => JSON.stringify(k) + ":" + sortedJson(v[k])).join(",") + "}"; return JSON.stringify(v); }
