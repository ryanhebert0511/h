// Checks of all/desk/text.js and all/desk/files.js, run by desk_checks.py: node desk_text.mjs FOLDER OUT
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
const [folder, out] = process.argv.slice(2);
const load = (name) => import("data:text/javascript;base64," + Buffer.from(readFileSync(`${folder}/${name}.js`)).toString("base64"));
const T = await load("text"), F = await load("files");
let bad = 0, n = 0;
const eq = (name, got, want) => { n++; const a = JSON.stringify(got), b = JSON.stringify(want); if (a !== b) { bad++; console.log(`FAIL ${name}\n  got  ${a}\n  want ${b}`); } };
const ok = (name, yes, more = "") => { n++; if (!yes) { bad++; console.log("FAIL " + name, more); } };
const isos = (l, y) => T.dates(l, y).map((d) => d.iso);
eq("dates: every way of writing one", isos("2026-12-01, 12/5/26, Dec. 7, 2026; 9 March 2027 and January 3rd, 2027"), ["2026-12-01", "2026-12-05", "2026-12-07", "2027-03-09", "2027-01-03"]);
eq("dates: not dates", isos("13/45/2026 1.2.3 10-15 225-555-0142 February 30, 2026 12/5/26/3 v1.2.2026"), []);
eq("dates: a space the reader lost", isos("from February 1,2027 to Jan.5, 2028 or 3 March,2029 not May 12027"), ["2027-02-01", "2028-01-05", "2029-03-03"]);
{ const slip = (tax, two = "WOOD SCREWS 5.25") => { const r = T.receipt(["Bayou Hardware", "11/08/2026", "PAINT BRUSH 6.49", two, "SUBTOTAL 11.74", tax, "TOTAL 12.86", "VISA ending in 4242"]); return [r.tax, r.items.length, r.adds]; };
  eq("receipt: a lost point comes back only when the sum proves it", [slip("TAX 1.12"), slip("TAX 112"), slip("TAX 118"), slip("TAX 1.12", "WOOD SCREWS 525")], [[1.12, 2, true], [1.12, 2, true], [null, 2, false], [1.12, 2, true]]); }
{ const l = ["Bayou Hardware", "11/08/2026", "PAINT BRUSH 6.49", "WOOD SCREWS 9.25", "SUBTOTAL 1.74", "TAX 1.72", "TOTAL 12.86"], r = T.receiptOf(l, ["", "", "", "WOOD SCREWS 5.25", "SUBTOTAL 11.74", "TAX 1.12", "TOTAL 72.86"]), no = T.receiptOf(l, ["", "", "", "", "SUBTOTAL 11.74", "", ""]);
  eq("receipt: of two readings, those the sum proves", [r.adds, r.swapped, r.items[1].price, r.tax, no.adds, no.swapped], [true, [3, 5], 5.25, 1.12, false, []]); }
eq("dates: no year", [isos("Due March 3"), isos("Due March 3", 2026), isos("May 5 people", 2026)], [[], ["2026-03-03"], ["2026-05-05"]]);
eq("times", T.times("9:30 AM to 5 p.m., 13:05, 25:00, 12 am, 1:23:45"), ["09:30", "17:00", "13:05", "00:00"]);
eq("amounts", T.amounts("$1,234.50 and -$5.00, 12.99 (3.4%) 10.5 1.2.3 12/05/2026 $7").map((a) => a.value), [1234.5, -5, 12.99, 7]);
eq("money", [T.money(1234.5), T.money(-3)], ["$1,234.50", "-$3.00"]);
eq("phones", T.phones("Call (225) 555-0142 or 225.555.0143, +1 225 555 0144; order 2255550145678, 123-456-7890").map((p) => p.value), ["225-555-0142", "225-555-0143", "225-555-0144"]);
eq("emails", T.emails("Ann.B+x@mail.example.com, a @ b.org. no@where").map((e) => e.value), ["ann.b+x@mail.example.com", "a@b.org"]);
eq("address over two lines", T.addresses(["Mail to 1200 Main Street", "Baton Rouge, LA 70802", "123 N. Oak Ave Apt 4, Gretna, LA 70053"]).map((a) => a.value), ["1200 Main Street, Baton Rouge, LA 70802", "123 N. Oak Ave Apt 4, Gretna, LA 70053"]);
eq("people", T.people("Dear Ann Example, From: Robert Stone  Dear Sir").map((p) => p.value), ["Ann Example", "Robert Stone"]);
eq("references", T.references("Invoice #A-10442, Case No. 82345, order today, Docket: C-7781").map((r) => r.value), ["A-10442", "82345", "C-7781"]);
eq("deadlines", T.deadlines(["Printed 12/01/2026", "Respond by March 3, 2027", "Payment due:", "01/15/2027", "Hearing on 02/02/2027 at 9:30 AM"]).map((d) => [d.iso, d.what, d.time]), [["2027-03-03", "Respond by March 3, 2027", ""], ["2027-01-15", "Payment due: 01/15/2027", ""], ["2027-02-02", "Hearing on 02/02/2027 at 9:30 AM", "09:30"]]);
eq("last day to return", T.deadlines(["Corner Market 12/20/2026", "Returns within 30 days with receipt"]).map((d) => d.iso), ["2027-01-19"]);
const secret = ["SSN 123-45-6789 on file", "Card 4111 1111 1111 1111", "not a card 1234 5678 9012 3456", "Account number: 00123456789", "DOB: 04/05/1980", "Call 225-555-0142", "ann@example.com", "Password: hunter22", "1200 Main Street", "Baton Rouge, LA 70802", "Nothing here at 5 pm"];
eq("private: each kind, and nothing else", T.privateSpans(secret).map((s) => [s.line, s.what, secret[s.line].slice(s.start, s.end)]), [[0, "ssn", "123-45-6789"], [1, "card", "4111 1111 1111 1111"], [3, "account", "00123456789"], [4, "birth", "04/05/1980"], [5, "phone", "225-555-0142"], [6, "email", "ann@example.com"], [7, "secret", "hunter22"], [8, "address", "1200 Main Street"], [9, "address", "Baton Rouge, LA 70802"]]);
eq("private: my own words", T.privateSpans(["Ann saw ann at Annex"], [], ["ann"]).length, 3);
ok("private: covered text says none of it", !/6789|4111|hunter|0142|example|1200|70802/.test(T.redactText(secret, undefined, []).join("\n")), T.redactText(secret));
const shop = ["Corner Market #12", "1200 Main Street", "Baton Rouge, LA 70802", "12/20/2026 1:06 PM", "Milk 4.29", "Bread $3.50", "Eggs", "SUBTOTAL 7.79", "TAX 0.39", "TOTAL 8.18", "VISA ************4242", "Thank you"];
const r = T.receipt(shop);
eq("receipt", [r.store, r.date, r.total, r.tax, r.paid, r.items, r.adds, r.spend], ["Corner Market", "2026-12-20", 8.18, 0.39, "Visa 4242", [{ name: "Milk", price: 4.29 }, { name: "Bread", price: 3.5 }], true, "Groceries"]);
eq("receipt: total on the line below", T.receipt(["Shell", "11/02/2026", "Fuel 40.00", "TOTAL", "$40.00"]).total, 40);
eq("receipt: no total stays empty", T.receipt(["Some Store", "Milk 4.29"]).total, null);
const sp = T.spending([{ ...r }, { store: "Shell", date: "2026-11-02", total: 40.1, spend: "Gas" }, { store: "Shell", date: "2026-12-02", total: 20.2, spend: "Gas" }, { store: "x", total: null }]);
eq("spending", sp, { months: [["2026-11", 40.1, 1], ["2026-12", 28.38, 2]], stores: [["Shell", 60.3, 2], ["Corner Market", 8.18, 1]], kinds: [["Gas", 60.3, 2], ["Groceries", 8.18, 1]], total: 68.48, count: 4 });
ok("same receipt twice", T.sameReceipt(r, { ...r, store: "Corner Markt" }) && !T.sameReceipt(r, { ...r, total: 9 }));
eq("kinds", [shop, ["Dear Ann,", "We write about rent.", "Sincerely,"], ["Amount due $40", "Statement date 12/1/2026"], ["Hearing before the 18th Judicial District", "Plaintiff"], ["hello"]].map(T.kindOf), ["Receipt", "Letter", "Bill", "Court", "Other"]);
eq("form", T.formAnswers(["Application for Assistance", "Name: Ann Example", "Date of birth:", "Phone ______________", "Household size ....... 4", "Married? [ ] Yes [x] No", "Reason:", "I lost my job in May", "See https://example.com now", "Hours: 9:30 to 5"]).map((x) => [x.q, x.a]), [["Name", "Ann Example"], ["Date of birth", ""], ["Phone", ""], ["Household size", "4"], ["Married", "No"], ["Reason", "I lost my job in May"], ["Hours", "9:30 to 5"]]);
eq("diff", T.diffWords("Rent is $950 a month now", "Rent will be $975 a month now"), [{ op: "same", text: "Rent" }, { op: "cut", text: "is $950" }, { op: "new", text: "will be $975" }, { op: "same", text: "a month now" }]);
eq("diff: nothing changed", T.diffWords("a b\nc", "a b\nc"), [{ op: "same", text: "a b\nc" }]);
for (const [a, b] of [["", "x y"], ["x y", ""], ["a b c d", "d c b a"], ["one two two three", "two one three two"]]) { const d = T.diffWords(a, b), side = (o) => d.filter((x) => x.op !== o).map((x) => x.text).join(" ").split(/\s+/).filter(Boolean).join(" "); eq(`diff rebuilds both sides: ${a}|${b}`, [side("new"), side("cut")], [a, b]); }
{ const long = Array.from({ length: 1500 }, (_, i) => "word" + (i % 97)).join(" "), t = Date.now(); T.diffWords(long, long.replace(/word5 /g, "other ")); ok("diff of long pages is quick", Date.now() - t < 4000, Date.now() - t); }
const fc = T.factsChanged(["Rent $950.00 due 12/01/2026", "Call 225-555-0142"], ["Rent $975.00 due 12/01/2026", "Call 225-555-0142"]);
eq("facts changed", [fc.gone.map((f) => f.value), fc.added.map((f) => f.value)], [["$950.00"], ["$975.00"]]);
const L = (t, x0, y, x1) => ({ t, box: [x0, y, x1, y + 40] });
eq("bubbles", T.bubbles([L("9:41 100%", 40, 20, 900), L("Today 9:41 AM", 400, 200, 600), L("Hey are you coming", 60, 300, 560), L("to the game?", 60, 350, 380), L("Yes on my way", 560, 480, 940), L("Delivered", 820, 540, 940), L("Great", 60, 640, 200)], 1000, 2000).map((b) => [b.who, b.text]), [["note", "Today 9:41 AM"], ["them", "Hey are you coming to the game?"], ["me", "Yes on my way"], ["them", "Great"]]);
const m = (w, ...t) => t.map((x) => ({ who: w, text: x }));
const merged = T.mergeChats([[...m("them", "Hi there", "Are you home?"), ...m("me", "Yes I am", "Come over any time after five")], [...m("me", "Yes l am", "Come over any time after five or six"), ...m("them", "Ok see you")], m("them", "A new day")]);
eq("chat: overlap comes once, the longer of a cut message stays, a gap is said", merged.messages.map((x) => x.text), ["Hi there", "Are you home?", "Yes I am", "Come over any time after five or six", "Ok see you", "(these two screenshots don't overlap)", "A new day"]);
eq("chat: counts", [merged.joined, merged.gaps], [1, 1]);
eq("chat: same words from the other side are not the same message", T.mergeChats([m("them", "Okay then"), m("me", "Okay then")]).joined, 0);
const cf = T.chatFacts([...m("me", "hello you"), ...m("them", "hi", "when are you free?")]); eq("chat facts", [cf.me, cf.them, cf.themWords, cf.unanswered, cf.waiting], [1, 2, 5, ["when are you free?"], true]);
eq("search", [T.finder('rent "due by"')("RENT is due by May"), T.finder('rent "due by"')("rent by due"), T.finder("rent car", "any")("a car")], [true, false, true]);
eq("snippets", T.snippets(["nothing", "The rent, the RENT"], "rent"), [{ t: "The rent, the RENT", hits: [[4, 8], [14, 18]] }]);
eq("shorten keeps order and facts", T.shorten(["Hello there my good friend today. The rent of $950 is due on 12/01/2026 at the office. Weather is nice and so are you. Pay the rent at the office before noon."], 2).length, 2);
eq("sorted json as python writes it", T.sortedJson({ b: 1, a: ["\u00e9", 'x"y'], c: "" }), '{"a":["\u00e9","x\\"y"],"b":1,"c":""}');
eq("csv", F.csv(["a", "b"], [["x,y", '=SUM(1)'], ["-5.00", 'q"q']]), '\ufeffa,b\r\n"x,y",\'=SUM(1)\r\n-5.00,"q""q"\r\n');
{ const z = F.zip([["a/b.txt", "hello"], ["caf\u00e9.bin", new Uint8Array([0, 1, 255])]]); eq("zip and back", F.unzip(z).map(([k, v]) => [k, [...v]]), [["a/b.txt", [104, 101, 108, 108, 111]], ["caf\u00e9.bin", [0, 1, 255]]]); let e = ""; try { F.unzip(new Uint8Array(50)); } catch (x) { e = x.message; } eq("not a zip", e, "This isn't a zip file, or part of it is missing."); }
// Each of these was wrong once (found December 27, 2026).
const cut = (...l) => T.redactText(l, ["ssn", "card", "account", "birth", "phone"], []), clean = (...l) => cut(...l).every((t) => !/\d{4}/.test(t.replace(/[$]?\d+\.\d\d/g, "")));
for (const l of [["SSN 123\u201345\u20136789"], ["SSN: 123 - 45 - 6789"], ["Social Security Number", "123-45-6789"], ["SSN 123456789"], ["XXX-XX-6789"], ["4111 1111 1111 1112"], ["3782 822463 10005"], ["447 88 991 4111111111111111"], ["Account number", "00123456789"], ["Member ID: XYZ 12345678"], ["Date of birth", "04/05/1980"], ["Call 225\u2013555\u20130142"], ["Call 225 - 555 - 0142"], ["don\u2019t 4111 1111 1111 1111 225-555-0142"]]) ok("private and covered: " + l.join(" / "), clean(...l), cut(...l).join(" / "));
eq("nothing covered that isn't private", cut("Order 1234 5678 of 2026-12-20", "Total $1,234.56 on 12/20/2026"), ["Order 1234 5678 of 2026-12-20", "Total $1,234.56 on 12/20/2026"]);
eq("two private parts that overlap leave nothing between them", T.redactText(["4422 2709 9692 3455 830 Main Ave 96925"], ["card", "address"], []), ["\u2588".repeat(12) + " 96925"]);
eq("amounts below zero", ["(5.00)", "5.00-", "(5.00 a month)", "$-5.00", "1,250.00"].map((t) => T.amounts(t)[0]?.value), [-5, -5, 5, -5, 1250]);
eq("the day of a page isn't somebody's birthday", T.dayOf(["Date of birth: 04/05/1980", "December 14, 2026"], "2026-12-20"), "2026-12-14");
eq("by January 5, written in December", T.deadlines(["Please pay by January 5"], "2026-12-14").map((d) => d.iso), ["2027-01-05"]);
eq("by December 30, written in January", T.deadlines(["It was due December 30"], "2027-01-04").map((d) => d.iso), ["2026-12-30"]);
eq("curly quotes are quotes", [T.finder("don't")("I don\u2019t know"), T.finder("\u201crent due\u201d")("the rent due now"), T.snippets(["I don\u2019t know"], "don't")[0].hits.length], [true, true, 1]);
eq("messages that differ in a number stay two", T.mergeChats([m("them", "See you at the house at 5"), m("them", "See you at the house at 6")]).joined, 0);
{ const w = (s) => Array.from({ length: 6000 }, (_, i) => s + (i * 7919 % 4000)).join(" "), t = Date.now(); T.diffWords(w("a"), w("b")); ok("two different long letters are compared fast", Date.now() - t < 3000, Date.now() - t); }
{ const t = F.ics([{ iso: "2027-01-05", title: "a" }, { iso: "2027-01-05", time: "23:30", title: "a" }], 2); ok("a whole day's reminder comes at nine in the morning, and one near midnight lasts an hour", /TRIGGER:-P1DT15H/.test(t) && /TRIGGER:-P2D/.test(t) && /DTEND:20270106T003000/.test(t) && new Set(t.match(/UID:.*/g)).size === 2, t); eq("one day before", /TRIGGER:-PT15H/.test(F.ics([{ iso: "2027-01-05", title: "a" }], 1)), true); }
{ const p = new F.Pdf("Sure \ud83d\udc4d\ud83c\udffd"); p.text("Sure \ud83d\udc4d see you \ud83c\uddfa\ud83c\uddf8 \u00a9 2026"); p.row(["Text", "long words ".repeat(2500)], [80, 424]); const ys = p.pages.flat().map((o) => +(o.match(/Tf [\d.]+ (-?[\d.]+) Td/) || [])[1]).filter((y) => !isNaN(y)); ok("emoji are named, not turned into a question; long cells go on on the next page", /Sure \[emoji\] see you \[emoji\] \u00a9/.test(p.pages[0][0]) || /Sure \[emoji\] see you \[emoji\] ./.test(p.pages[0].join("")) && !/\?/.test(p.pages[0][0]) && Math.min(...ys) >= 50 && p.pages.length > 3, [p.pages[0][0], Math.min(...ys), p.pages.length]); }
{ const z = F.zip([["a.txt", "hello there"]]); z[40] ^= 1; let e = ""; try { F.unzip(z); } catch (x) { e = x.message; } ok("a damaged zip is noticed", /damaged/.test(e), e); }
{ const b = await F.zipBlob([["a.txt", () => "hello"], ["b/c.bin", async () => new Uint8Array([1, 2, 3])]]); eq("the zip made piece by piece is the same kind of zip", (await F.openZip(new Uint8Array(await b.arrayBuffer()))).map(([k, v]) => [k, v.length]), [["a.txt", 5], ["b/c.bin", 3]]); }
for (let i = 0; i < 400; i++) { // odd text never throws and never hangs
  const junk = Array.from({ length: 6 }, () => Array.from({ length: Math.random() * 90 | 0 }, () => String.fromCodePoint([32, 36, 45, 46, 47, 48, 49, 57, 58, 64, 65, 91, 93, 95, 97, 101, 120, 0x2014, 0x2610, 0x1f600][Math.random() * 20 | 0])).join(""));
  try { T.facts(junk); T.receipt(junk); T.formAnswers(junk); T.privateSpans(junk, Object.keys(T.PRIVATE), ["a"]); T.deadlines(junk); T.kindOf(junk); T.redactText(junk); T.shorten(junk); } catch (e) { ok("odd text " + e.message, false, JSON.stringify(junk)); break; } }
for (const s of ["Ann ".repeat(4000), "1 ".repeat(6000), "a:b:".repeat(3000), "_".repeat(9000), "St ".repeat(3000), "due ".repeat(3000), "[x] ".repeat(3000), "$1,".repeat(3000), "a.".repeat(4000) + "@"]) { const t = Date.now(), l = [s]; T.facts(l); T.formAnswers(l); T.privateSpans(l, Object.keys(T.PRIVATE)); T.receipt(l); T.deadlines(l); T.kindOf(l); ok("long line is quick: " + s.slice(0, 8), Date.now() - t < 1500, Date.now() - t); }
mkdirSync(out, { recursive: true });
writeFileSync(out + "/a.xlsx", F.xlsx([{ name: "Receipts/2026", head: ["Date", "Store", "Total"], rows: [["2026-12-20", "Corner <Market> & \u0001Co", 8.18], ["", "Shell", 40]], money: [2], sum: true }, { name: "By month", head: ["Month", "Total"], rows: [["2026-12", 48.18]], money: [1] }]));
writeFileSync(out + "/a.docx", F.docx([{ h: "Title & <more>" }, { b: "Store", p: "Corner" }, { li: "an item" }, { p: "plain" }]));
writeFileSync(out + "/a.ics", F.ics([{ iso: "2026-12-31", title: "Pay rent, now; really", note: "line\nline" }, { iso: "2027-02-02", time: "23:30", title: "Hearing " + "very long \u00e9 ".repeat(12) }], 2));
writeFileSync(out + "/a.vcf", F.vcf({ name: "Ann Marie Example", phones: ["225-555-0142"], emails: ["a@b.org"], addresses: ["1 Main St, X"], note: "from a letter" }));
const pdf = new F.Pdf("Log: caf\u00e9 (north)"); pdf.text("Index", { size: 18, bold: true }); pdf.row(["1", "A long note that has to wrap over the width of its column, twice at least", "page 2"], [40, 380, 84]); pdf.page(); pdf.text("Entry \u201cone\u201d \\ (x) \u2713 \u2014 " + "f".repeat(300)); const jpg = readFileSync(process.argv[4]); pdf.picture(jpg, 60, 40); for (let i = 0; i < 90; i++) pdf.text("line " + i); writeFileSync(out + "/a.pdf", pdf.data());
console.log(`${n} text and file checks, ${bad} failed`); process.exit(bad ? 1 : 0);
