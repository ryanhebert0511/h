// Uses the page the way a person does, in the engines of Chrome and Safari.
//   npm install playwright && npx playwright install chromium webkit
//   node tests/test_browser.mjs
// ONLY=words runs the checks whose name has those words, ENGINE=webkit uses one engine, FAST=1 stops at the first failure.
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require_ = createRequire(process.env.PLAYWRIGHT ? process.env.PLAYWRIGHT + "/" : import.meta.url);
const { chromium, webkit } = require_("playwright");
const HERE = path.dirname(fileURLToPath(import.meta.url)), SITE = path.resolve(HERE, "../..");
const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 27_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/27.4 Mobile/15E148 Safari/604.1";
const KEY = "sk-ant-api03-" + "Ab3_-".repeat(18) + "FAKE", ALL_IN = "curl -fsSL https://ryanhebert0511.github.io/h/tackle/install.sh | sh";
// What the page was built with, and an answer from a-Shell that has the newest of everything
const FACTS = JSON.parse(/^var FACTS=(.*);$/m.exec(fs.readFileSync(path.join(SITE, "keydesk/index.html"), "utf8"))[1]), dotted = (text) => text.replace(/\./g, "%2E");
const NEWEST = { claudekey: FACTS.claudekey, "ictrl-ocr": FACTS.ictrl, "OCR Plus": FACTS.ocrplus, "Reply Desk": FACTS.desk, siri_find: FACTS.siri, "Deal Desk": FACTS.deals };
const said = (told, code = "x2345678b", have = Object.values(NEWEST).join(":"), version = FACTS.version) => "r-" + dotted(version) + "-" + told + "-at:" + code + "-have:" + dotted(have);
const PAGES = ["desk", "tags", "tags/new", "tags/new/ck-setup", "practice", "practice/deny", "fix", "fix/m-refused", "more", "tools", "tools/oprun", "tools/reply-desk", "commands", "commands/ocr-total", "commands/st-email", "care", "care/k-GITHUB_TOKEN", "1password", "shortcuts", "proof", "news", "settings"];
const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".json": "application/json", ".png": "image/png", ".webmanifest": "application/manifest+json", ".py": "text/plain; charset=utf-8", ".sh": "text/plain; charset=utf-8" };

let changed = {}, down = false;
const server = http.createServer((ask, answer) => {
  const name = decodeURIComponent(ask.url.split("?")[0]).replace(/^\/h\//, "").replace(/\/$/, "/index.html");
  const file = path.join(SITE, name);
  if (down) { ask.socket.destroy(); return; }
  if (name in changed) { answer.writeHead(changed[name] === null ? 404 : 200, { "content-type": TYPES[path.extname(name)] || "text/plain" }); answer.end(changed[name] || ""); return; }
  if (!file.startsWith(SITE) || !fs.existsSync(file) || !fs.statSync(file).isFile()) { answer.writeHead(404); answer.end(); return; }
  answer.writeHead(200, { "content-type": TYPES[path.extname(file)] || "text/plain" });
  answer.end(fs.readFileSync(file));
});
await new Promise((done) => server.listen(0, "127.0.0.1", done));
const URL_ = "http://127.0.0.1:" + server.address().port + "/h/keydesk/";

const tests = [], failed = [];
let count = 0, engine, name;
const test = (title, run) => tests.push([title, run]);
function same(got, wanted, why = "") { count++; const a = JSON.stringify(got), b = JSON.stringify(wanted); if (a !== b) throw new Error(why + "\n     got " + a + "\n  wanted " + b); }
function ok(value, why = "") { count++; if (!value) throw new Error(why || "not so"); }
const sleep = (time) => new Promise((done) => setTimeout(done, time));
async function until(run, why, limit = 6000) { const end = Date.now() + limit; let last; for (;;) { try { last = await run(); if (last) return last; } catch (error) { last = error; } if (Date.now() > end) throw new Error("waited for " + why + (last instanceof Error ? ": " + last.message : "")); await sleep(40); } }

// What a-Shell would be opened with is written down instead. The page's own click handler has run by then.
const RECORD = () => {
  window.opened = [];
  window.copied = [];
  window.addEventListener("click", (event) => { const node = event.target.closest && event.target.closest('a[href^="ashell:"]'); if (node) { event.preventDefault(); window.opened.push(decodeURIComponent(node.getAttribute("href").slice(7)).split("\n")); } });
  try { Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: async (text) => { window.copied.push(text); }, readText: async () => window.toPaste || "" } }); } catch { /* read-only here */ }
};
const open = [];
// To another place on the open page. Ends when the page has drawn it, not when the address has changed.
const to = (page, hash) => page.evaluate((next) => new Promise((drawn) => {
  if (location.hash === next) return drawn();
  addEventListener("hashchange", () => drawn(), { once: true });
  location.hash = next;
}), "#" + hash);
async function visit(hash = "", about = {}) {
  const { context: given, state, script, errors = true, keep, ...more } = about;
  const context = given || await engine.newContext({ viewport: { width: 390, height: 844 }, userAgent: IPHONE, hasTouch: true, isMobile: true, serviceWorkers: "block", reducedMotion: "reduce", ...more });
  if (!given) open.push(context);
  if (!given) await context.addInitScript(RECORD);
  if (script) await context.addInitScript(script);
  if (state) await context.addInitScript((text) => { if (!sessionStorage.getItem("started")) { localStorage.setItem("keydesk", text); sessionStorage.setItem("started", "1"); } }, JSON.stringify(state));
  const page = await context.newPage();
  page.wrong = [];
  if (errors) { page.on("console", (line) => { if (line.type() === "error" && !/Failed to load resource/.test(line.text())) page.wrong.push(line.text()); }); page.on("pageerror", (error) => page.wrong.push(String(error))); }
  await page.goto(URL_ + (hash ? "#" + hash : ""));
  return page;
}
const text = (page, what) => page.locator(what).first().innerText();
const heading = (page, words) => until(async () => (await text(page, "h1")) === words, "the page “" + words + "”");
const memory = (page) => page.evaluate(() => JSON.parse(localStorage.getItem("keydesk")));
const opened = (page) => page.evaluate(() => window.opened);
const copied = (page) => page.evaluate(() => window.copied);
const toast = (page) => page.locator("#toast.up").innerText();
const press = (page, words, where = "main") => page.locator(where).getByRole("button", { name: words, exact: typeof words === "string" }).first().click();
const backWord = (lines) => { const at = lines[lines.length - 1].split(" "); return at[at.indexOf("--desk") + 1]; };
const seen = { token: "aaaaaaaa", oprun: FACTS.version, others: Object.fromEntries(Object.entries(NEWEST).map(([one, version]) => [one, { version }])) };

/* ---- every page, at every size ---- */

const LOOK = () => {
  const out = [], shown = (node) => { const box = node.getBoundingClientRect(); return box.width > 0 && box.height > 0 && getComputedStyle(node).visibility !== "hidden" && !node.closest(".vh"); };
  const say = (what, node) => out.push(what + ": " + (node ? node.outerHTML.slice(0, 150) : ""));
  if (document.documentElement.scrollWidth > innerWidth) say("wider than the screen by " + (document.documentElement.scrollWidth - innerWidth));
  if (document.querySelectorAll("h1").length !== 1 || !document.querySelector("h1").textContent.trim()) say("h1");
  if (/did not open/.test(document.querySelector("h1").textContent)) say("the page did not open", document.querySelector("main"));
  const ids = [...document.querySelectorAll("[id]")].map((node) => node.id);
  ids.filter((id, at) => ids.indexOf(id) !== at).forEach((id) => say("id used twice " + id));
  const named = (node) => (node.getAttribute("aria-label") || node.textContent || "").trim() || (node.labels && [...node.labels].map((one) => one.textContent).join("").trim());
  document.querySelectorAll("a, button, input, select, textarea, summary, dialog, [role=img], [role=region], [role=log], [role=group]").forEach((node) => { if (!named(node) && node.type !== "file" && !node.closest("[hidden]")) say("no name", node); });
  document.querySelectorAll("[aria-describedby], [aria-labelledby], label[for]").forEach((node) => { ["aria-describedby", "aria-labelledby", "for"].forEach((name) => { (node.getAttribute(name) || "").split(" ").filter(Boolean).forEach((id) => { if (!document.getElementById(id) && !/^note-/.test(id)) say("points at nothing: " + id, node); }); }); });
  document.querySelectorAll("button, a.btn, a.tag, a.bar, a.line, a.chip, a.back, a.blank, summary, select, input:not([type=radio]):not([type=checkbox]):not([type=file]), textarea, #tabs a, .seg label, .pick, .switch").forEach((node) => {
    const box = node.getBoundingClientRect();
    if (shown(node) && !node.classList.contains("asLink") && !node.closest(".parts, .log, #toast") && (box.height < 43.5 || box.width < 43.5)) say("small target " + Math.round(box.width) + "x" + Math.round(box.height), node);
  });
  document.querySelectorAll("svg").forEach((node) => { if (node.getAttribute("aria-hidden") !== "true" && node.getAttribute("role") !== "img") say("a picture without a role", node); });
  document.querySelectorAll("use").forEach((node) => { if (!document.querySelector(node.getAttribute("href"))) say("no such picture", node); });
  document.querySelectorAll("main a[href^='#']").forEach((node) => { if (!/^#(main|desk|tags|practice|fix|more|tools|commands|care|1password|shortcuts|proof|news|settings)(\/|$)/.test(node.getAttribute("href"))) say("leads nowhere", node); });
  // words against what is behind them
  const rgb = (text) => { const found = /rgba?\(([^)]+)\)/.exec(text); if (!found) return null; const n = found[1].split(/[ ,/]+/).map(Number); return { r: n[0], g: n[1], b: n[2], a: n.length > 3 ? n[3] : 1 }; };
  const light = (c) => { const part = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * part(c.r) + 0.7152 * part(c.g) + 0.0722 * part(c.b); };
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const judged = new Set();
  while (walk.nextNode()) {
    const node = walk.currentNode.parentElement;
    if (!walk.currentNode.nodeValue.trim() || judged.has(node) || !node.closest("main, #tabs, header") || node.closest("svg, .tag, .bar, .btn.main, .blank, option, .label, script, style") || !shown(node)) continue;
    judged.add(node);
    const style = getComputedStyle(node), front = rgb(style.color);
    let back = null, up = node, layers = [];
    while (up && !back) { const c = getComputedStyle(up), one = rgb(c.backgroundColor); if (c.backgroundImage !== "none" && up !== document.documentElement && up !== document.body) { layers = null; break; } if (one && one.a === 1) back = one; else if (one && one.a > 0) layers.push(one); up = up.parentElement; }
    if (!layers || !front) continue;
    back = back || { r: 255, g: 255, b: 255 };
    const over = (top, under) => ({ r: top.r * top.a + under.r * (1 - top.a), g: top.g * top.a + under.g * (1 - top.a), b: top.b * top.a + under.b * (1 - top.a), a: 1 });
    layers.reverse().forEach((one) => { back = over(one, back); });
    const a = light(over(front, back)) + 0.05, b = light(back) + 0.05, ratio = Math.max(a, b) / Math.min(a, b), size = parseFloat(style.fontSize), big = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700);
    if (ratio < (big ? 3 : 4.5) && !node.closest(":disabled")) say("faint words " + ratio.toFixed(2) + " “" + walk.currentNode.nodeValue.trim().slice(0, 40) + "”", node);
  }
  return out;
};

for (const [device, width, height] of [["small phone", 320, 568], ["phone", 390, 844], ["tablet", 834, 1112], ["computer", 1360, 900]]) {
  for (const colorScheme of ["light", "dark"]) {
    test("every page: " + device + ", " + colorScheme, async () => {
      const phone = width < 800, state = { size: device === "small phone" ? "huge" : "normal", seen: colorScheme === "dark" ? seen : null, tags: [{ id: "one1", name: "WWWWWWWWWWWWWWWWWWWWWWWW", color: "brown", mode: "run", key: "MY_VERY_LONG_KEY_NAME_FOR_A_TEST", script: "a/very/long/folder/name/to_a_script_with_a_long_name.py", words: "--month \"March 2027\" --another-long-word-that-does-not-break" }, { id: "two2", name: "Test my key", color: "red", mode: "test", key: "ANTHROPIC_API_KEY" }], care: [{ name: "Claude key with quite a long name, iPhone", made: "2026-11-02", days: 30, where: "a-Shell" }] };
      const page = await visit("", { viewport: { width, height }, colorScheme, state, ...(phone ? {} : { isMobile: false, hasTouch: false, userAgent: undefined }) }), wrong = [];
      for (const hash of [...PAGES, "tags/one1"]) {
        await page.evaluate((to) => { location.hash = "#" + to; }, hash);
        await until(() => page.evaluate((id) => document.querySelector("main").getAttribute("data-page") === id, hash.split("/")[0]), hash);
        await sleep(hash.startsWith("practice") ? 260 : 30);
        for (const one of await page.evaluate(LOOK)) wrong.push(hash + ": " + one);
      }
      count += PAGES.length;
      same([...new Set(wrong)], [], "looks");
      same(page.wrong, [], "console");
    });
  }
}

test("the bar on top has room for all it can say", async () => {
  for (const [width, size] of [[320, "huge"], [320, "normal"], [375, "huge"], [390, "normal"], [1024, "huge"]]) {
    for (const shown of ["7 of 7 tools", "1 update", "2 updates", "There is a newer page. Load it"]) {
      changed = shown.startsWith("There") ? { "keydesk/version.json": JSON.stringify({ build: "somethingelse" }) } : {};
      const page = await visit("", { viewport: { width, height: 700 }, state: { size, seen: / update/.test(shown) ? { ...seen, oprun: "2.1", others: { ...seen.others, siri_find: { version: shown[0] === "2" ? "1.0" : FACTS.siri } } } : seen } });
      await until(async () => (await text(page, "#have")) === shown, shown);
      const wrong = (await page.evaluate(LOOK)).filter((one) => /wider|small target/.test(one));
      const boxes = await page.evaluate(() => [".brand", "#have", "#night"].map((one) => { const box = document.querySelector(one).getBoundingClientRect(); return [box.left, box.top, box.right, box.bottom]; }));
      const apart = (a, b) => a[2] <= b[0] + 0.5 || b[2] <= a[0] + 0.5 || a[3] <= b[1] + 0.5 || b[3] <= a[1] + 0.5;
      same([wrong, apart(boxes[0], boxes[1]), apart(boxes[1], boxes[2]), apart(boxes[0], boxes[2])], [[], true, true, true], width + " " + size + " " + shown + " " + JSON.stringify(boxes));
      await page.context().close();
    }
  }
});

/* ---- installing, and the way back ---- */

test("the big tag runs what is chosen", async () => {
  const page = await visit();
  const big = page.locator("a.bigtag");
  same(await text(page, "a.bigtag .name"), "Install\neverything");
  await big.click();
  let lines = (await opened(page))[0];
  same(lines.slice(0, 2), ["cd", ALL_IN]);
  ok(/^python3 ~\/Documents\/oprun\.py --tools --desk a[a-z0-9]{8}$/.test(lines[2]), lines[2]);
  const first = backWord(lines);
  same((await memory(page)).pending.token, first);
  await until(async () => /Waiting for a-Shell/.test(await text(page, ".slip")), "the slip");
  await big.click();
  ok(backWord((await opened(page))[1]) !== first, "a new code each time");
  for (const [kit, words, letter, files] of [["Key tools", "Install the\nkey tools", "k", 2], ["Just oprun", "Install\noprun", "o", 1], ["Everything", "Install\neverything", "a", 1]]) {
    await page.locator(".seg label", { hasText: kit }).click();
    ok((await text(page, "a.bigtag .name")).replace(/\s/g, "") === words.replace(/\s/g, ""), await text(page, "a.bigtag .name"));
    await big.click();
    lines = (await opened(page)).pop();
    same([lines.length, backWord(lines)[0]], [2 + files, letter]);
  }
  await page.locator("#set-after").click();
  await big.click();
  ok(/--test --desk a\w{8}$/.test((await opened(page)).pop()[2]));
  await page.locator("#set-back").click();
  await sleep(900);   // the page has drawn itself again after the last tap
  const byHand = page.locator("main details", { hasText: "Rather paste a line yourself?" });
  await byHand.locator("summary").click();
  await until(() => byHand.evaluate((node) => node.open), "the fold");
  await byHand.evaluate((node) => { node.old = true; });
  await big.click();
  same((await opened(page)).pop(), ["cd", ALL_IN, "python3 ~/Documents/oprun.py --test"]);
  same((await memory(page)).pending, null);
  await until(() => byHand.evaluate((node) => !node.old && node.open), "the page draws itself again after the tap, and leaves open what was open");
  await press(page, "Copy");
  same(await copied(page), [ALL_IN]);
  same(page.wrong, []);
});

test("the answer arrives in a new tab, and the old one hears it", async () => {
  const page = await visit();
  await page.locator("a.bigtag").click();
  const code = backWord((await opened(page))[0]);
  const other = await visit(said("tools", code), { context: page.context() });
  same(await text(other, ".slip h2"), "All seven are installed and tested");
  same(await other.locator(".slip .list li").count(), 7);
  same(new URL(other.url()).hash, "#desk");
  same(await text(other, "a.bigtag .name"), "Test\nmy key");
  same(await text(other, "#have"), "7 of 7 tools");
  await until(async () => /All seven are installed/.test(await text(page, ".slip h2")), "the first tab");
  ok(/a-Shell answered/.test(await toast(page)));
  let kept = await memory(other);
  same([kept.log.length, kept.pending, kept.fresh, kept.seen.others["Deal Desk"].version], [1, null, true, FACTS.deals]);
  await other.reload();
  same([(await memory(other)).log.length, await text(other, ".slip h2")], [1, "All seven are installed and tested"]);
  await to(other, said("tools", code));
  same((await memory(other)).log.length, 1);   // the same answer twice is one answer
  await other.getByRole("button", { name: "Put this away" }).click();
  same(await other.locator(".slip").count(), 0);
  await heading(other, "Seven tools, one tap.");
  ok(/Earlier answers/.test(await text(other, "main")));
  same(page.wrong.concat(other.wrong), []);
});

test("an answer in a browser that did not ask is understood too", async () => {
  const page = await visit(said("tools", "a2345678b"));
  same(await text(page, ".slip h2"), "All seven are installed and tested");
  same((await memory(page)).seen.oprun, FACTS.version);
  const next = await visit(said("test-GITHUB_TOKEN-works"));
  same(await text(next, ".slip h2"), "Your GitHub key works");
  ok(/another browser/.test(await text(next, ".slip")));
  same(await text(next, "#have"), "7 of 7 tools");
});

test("every answer has its words", async () => {
  const wanted = { "test-ANTHROPIC_API_KEY-works": ["Your Claude key works", 0], "test-OPENAI_API_KEY-limited": ["Your OpenAI key is real, with limits", 0], "test-GH_TOKEN-blocked": ["Your GitHub key is switched off", 1], "test-HF_TOKEN-refused": ["Hugging Face refused the key", 1],
    "test-XAI_API_KEY-billing": ["xAI reports a billing problem", 1], "test-GROQ_API_KEY-busy": ["Groq had too many requests", 1], "test-ANTHROPIC_API_KEY-offline": ["Nobody could be reached", 1], "test-MISTRAL_API_KEY-unsure": ["Mistral gave no clear answer", 1], "test-MY_TOKEN-unknown": ["oprun does not know this kind of key", 0],
    "test-key-nokey": ["oprun stopped without a key", 1], "check-RESEND_API_KEY-looksright": ["The copied text looks like a Resend key", 1], "check-MY_TOKEN-looksright": ["The copied text looks like the key", 1], "check-MY_TOKEN-nokey": ["oprun stopped without a key", 1], tools: ["All seven tools are here", 0], "setup-ready": ["All seven tools are here", 0],
    "setup-problem": ["oprun found a problem with itself", 1], find: ["No script here asks for a key yet", 0], "find-a%2Epy:GITHUB_TOKEN-b%2Epy:MY_TOKEN": ["2 scripts ask for a key", 0], "find-a%2Epy:GITHUB_TOKEN:written": ["One script asks for a key", 0], "save-new%2Epy:": ["new.py is saved", 0] };
  for (const [words, [title, bars]] of Object.entries(wanted)) {
    const page = await visit(said(words));
    same(await text(page, ".slip h2"), title, words);
    same(await page.locator(".slip .bar").count(), bars, words);
    ok((await text(page, ".slip p")).length > 15, words);
    if (/refused|blocked/.test(words)) ok(/^Open .+.s key page$/.test((await text(page, ".slip a[href^=https]")).trim()), words + ": " + await text(page, ".slip a[href^=https]"));
    if (/written/.test(words)) ok(/a key is written in one of them/.test(await text(page, ".slip")) && await page.locator(".slip .err").count() === 1);
    same([await page.evaluate(() => location.hash), page.wrong], ["#desk", []], words);
    await page.context().close();
  }
});

test("scripts that were found become tags", async () => {
  const page = await visit(said("find-bills%2Epy:GITHUB_TOKEN-sub%20dir%2Fsum%2Dup%2Epy:ANTHROPIC_API_KEY"));
  same(await page.locator(".slip .list li").count(), 2);
  await page.locator(".slip li", { hasText: "sub dir/sum-up.py" }).getByRole("button", { name: "Make a tag" }).click();
  const tag = (await memory(page)).tags.pop();
  same([tag.name, tag.mode, tag.key, tag.script], ["Run sum up", "run", "ANTHROPIC_API_KEY", "sub dir/sum-up.py"]);
  same(await page.locator(".slip .pill.good", { hasText: "On your board" }).count(), 1);
  await to(page, "tags");
  await page.locator(".hooks a.tag", { hasText: "Run sum up" }).click();
  same((await opened(page)).pop(), ["cd", "python3 ~/Documents/oprun.py ANTHROPIC_API_KEY \"~/Documents/sub dir/sum-up.py\""]);
  await to(page, "tags/new");
  await page.locator(".chip", { hasText: "bills.py" }).click();
  same([await page.locator("#in-script").inputValue(), await page.locator("#in-key").inputValue(), await page.locator("#in-name").getAttribute("placeholder")], ["bills.py", "GITHUB_TOKEN", "Run bills"]);
  await to(page, said("save-new%2Epy:HF_TOKEN", "x2345678c"));
  same(await text(page, ".slip h2"), "new.py is saved");
  same((await memory(page)).scripts.map((one) => one.path), ["new.py", "bills.py", "sub dir/sum-up.py"]);
  same(page.wrong, []);
});

test("the copy on the Home Screen gets its answer from the clipboard", async () => {
  const page = await visit("", { script: () => Object.defineProperty(navigator, "standalone", { value: true }) });
  await page.locator("a.bigtag").click();
  const lines = (await opened(page))[0], code = backWord(lines);
  same(lines[2], "python3 ~/Documents/oprun.py --tools --clip --desk " + code);
  await until(() => page.locator("#bring").count(), "the button");
  await page.evaluate(() => { window.toPaste = "something else"; });
  await page.locator("#bring").click();
  await until(async () => /no answer on the clipboard yet/.test(await toast(page)), "the honest word");
  await page.evaluate((text) => { window.toPaste = text; }, "(key cleared by oprun) " + said("tools", code) + "\n");
  await page.locator("#bring").click();
  await until(async () => (await text(page, ".slip h2")) === "All seven are installed and tested", "the answer");
  same([(await memory(page)).pending, (await memory(page)).log[0].label], [null, "Install everything"]);
  same(page.wrong, []);
});

test("trouble in an install is named", async () => {
  const have = (changes) => Object.entries({ ...NEWEST, ...changes }).map(([, version]) => version).join(":").replace(/-/g, "%2D");
  let page = await visit(said("tools", "a2345678b", have({ "ictrl-ocr": FACTS.ictrl + "-problem", "Reply Desk": "none" })));
  same(await text(page, ".slip h2"), "oprun is in. Reply Desk and ictrl-ocr need another try");
  ok(/Reply Desk was not found on the iPhone\. ictrl-ocr is there, but the installer noted a problem\./.test(await text(page, ".slip")));
  await page.locator(".slip a.bar", { hasText: "Install again" }).click();
  same((await opened(page))[0][1], ALL_IN);
  same(await page.locator("a.tool .pill.bad", { hasText: "Look again" }).count(), 1);
  page = await visit(said("test-ANTHROPIC_API_KEY-works", "a2345678b", have({ "Reply Desk": "none" })));
  ok(/Your Claude key works/.test(await text(page, ".slip h2")) && /Reply Desk was not found on the iPhone\./.test(await text(page, ".slip")));
  same([await page.locator(".slip .list li").count(), await text(page, "#have")], [7, "6 of 7 tools"]);
  page = await visit(said("test-ANTHROPIC_API_KEY-works", "a2345678b"));
  ok(/The install went well too\./.test(await text(page, ".slip")));
  page = await visit(said("tools", "k2345678b", FACTS.claudekey));
  same(await text(page, ".slip h2"), "Both key tools are installed");
  page = await visit(said("tools", "o2345678b", "none"));
  same(await text(page, ".slip h2"), "oprun is installed");
  page = await visit(said("tools", "x2345678b", "none"));
  same([await text(page, ".slip h2"), await text(page, ".slip .bar span")], ["oprun " + FACTS.version + " is here", "Install again"]);
});

test("odd addresses do no harm", async () => {
  for (const hash of ["%E0%A4%A", "r-", "r-3", "r-3%2E1-test-%3Cb%3Ex%3C%2Fb%3E-works-at:abcd1234-have:none", "r-3%2E1-tools", "R%2D3", "said/abcd1234/test/works/5", "nonsense", "constructor", "__proto__", "tags/nope", "tags/new/nope", "restore/", "restore/xyz", "restore/file", "tools/nope", "commands/nope", "practice/nope", "fix/m-nope", "fix/q-999", "care/k-nope", "care/x", "main", "desk/x/y"]) {
    const page = await visit(hash);
    ok((await text(page, "h1")).length > 3, hash);
    ok(!/did not open/.test(await text(page, "h1")), hash + " " + await text(page, "main"));
    same(page.wrong, [], hash);
    await page.context().close();
  }
});

test("waiting can be ended, and nothing opened is explained", async () => {
  const page = await visit();
  await page.locator("a.bigtag").click();
  await until(() => page.locator(".slip").count(), "the slip");
  await page.locator(".slip").getByRole("button", { name: "It did not open" }).click();
  ok(/It is not on this iPhone yet/.test(await text(page, "dialog")));
  same(await page.evaluate(() => document.activeElement.tagName), "DIALOG");
  await page.keyboard.press("Escape");
  await until(async () => (await page.locator("dialog").count()) === 0, "the box to close");
  await press(page, "It worked");
  same(await text(page, ".slip h2"), "Done, by your word");
  ok(/then tap Test my key/.test(await text(page, ".slip")));
  same([await page.locator(".slip a.bar").count(), await page.locator(".slip .list").count()], [1, 0]);
  await page.locator("a.bigtag").click();
  await until(async () => /Did a-Shell not open/.test(await toast(page)), "the hint", 7000);
  await until(async () => /Waiting/.test(await text(page, ".slip h2")), "the slip again");
  await page.getByRole("button", { name: "Stop waiting" }).click();
  same([await page.locator(".slip").count(), (await memory(page)).pending], [0, null]);
  await to(page, "tags");
  await page.locator(".hooks a.tag").first().click();   // the same for a tag that is no install
  await to(page, "desk");
  await press(page, "It worked");
  same([await text(page, ".slip h2"), await page.locator(".slip a.bar").count()], ["Done, by your word", 0]);
  same(page.wrong, []);
  const late = await visit("", { state: { pending: { token: "x2345678b", at: Date.now() - 2e6, what: "line", label: "Test my key" } } });
  ok(/No answer to “Test my key”/.test(await text(late, ".slip")));
});

test("Update everything is the Install tag under another name", async () => {
  const page = await visit("tags");
  await page.locator("#idea-op-all").click();
  const tag = page.locator(".hooks a.tag", { hasText: "Update everything" });
  await tag.click();
  let lines = (await opened(page))[0];
  same([lines.length, lines[1], backWord(lines)[0]], [3, ALL_IN, "a"]);
  same((await memory(page)).pending.label, "Install everything");
  await to(page, "commands/op-all");
  await page.locator("#c-op-all a.bar").click();
  lines = (await opened(page)).pop();
  same([lines.length, backWord(lines)[0]], [3, "a"]);
  same(page.wrong, []);
});

/* ---- tags ---- */

test("make, change, move and take down a tag", async () => {
  const page = await visit("tags/new");
  const save = page.locator("#save");
  await save.click();
  ok(/Which script/.test(await text(page, "#err-script")));
  same(await page.evaluate(() => document.activeElement.id), "in-script");
  await page.locator("#in-key").fill(KEY);
  ok((await text(page, "#err-key")).length > 5, "a key in place of its name");
  ok(!(await page.evaluate(() => JSON.stringify(sessionStorage) + JSON.stringify(localStorage))).includes("Ab3_-Ab3_-"), "a key was kept");
  await page.locator("#in-key").fill("MY_TOKEN");
  await page.locator("#in-script").fill("bills/pay it.py");
  await page.locator("#in-words").fill("--month “March 2027” 'x y'");
  same(await page.locator("#in-name").getAttribute("placeholder"), "Run pay it");
  await page.locator('.colors input[value="olive"]').check({ force: true });
  await page.locator(".preview a.tag").click();
  same((await opened(page))[0], ["cd", "python3 ~/Documents/oprun.py MY_TOKEN \"~/Documents/bills/pay it.py\" --month \"March 2027\" \"x y\""]);
  await to(page, "commands");
  await page.goBack();
  same(await page.locator("#in-script").inputValue(), "bills/pay it.py");   // the draft was kept
  await save.click();
  ok(/“Run pay it” is on the board/.test(await toast(page)));
  await heading(page, "Your tags");
  let tags = (await memory(page)).tags;
  same([tags.length, tags[3].name, tags[3].color], [4, "Run pay it", "olive"]);
  await page.getByRole("link", { name: "Change “Run pay it”" }).click();
  await page.locator("#in-name").fill("Pay");
  await save.click();
  same((await memory(page)).tags[3].name, "Pay");
  await press(page, "Arrange");
  await page.getByRole("button", { name: "Move left: “Pay”" }).click();
  same((await memory(page)).tags.map((tag) => tag.name).indexOf("Pay"), 2);
  await page.getByRole("button", { name: "Take down “Pay”" }).click();
  same((await memory(page)).tags.length, 3);
  await page.locator("#toast").getByRole("button", { name: "Undo" }).click();
  same((await memory(page)).tags.map((tag) => tag.name).indexOf("Pay"), 2);
  await press(page, "Done");
  await page.locator("#idea-ocr-last").click();
  same([(await memory(page)).tags.length, await page.locator("#idea-ocr-last").count()], [5, 0]);
  same(page.wrong, []);
});

test("a copy of the tags comes back from a link and from a file", async () => {
  const page = await visit("tags", { state: { care: [{ name: "Claude key", made: "2026-12-27", days: 180, where: "a-Shell" }] } });
  await page.locator("#idea-desk-next").click();
  await press(page, "Copy a link with my tags");
  const link = (await copied(page))[0], names = (await memory(page)).tags.map((tag) => tag.name);
  ok(link.startsWith("https://ryanhebert0511.github.io/h/keydesk/#restore/"));
  const wait = page.waitForEvent("download");
  await press(page, "Save as a file");
  const file = await (await wait).path();
  const other = await visit(link.split("#")[1]);
  await heading(other, "Put these on your board?");
  same(await other.locator("main .cmd").count(), names.length);
  await press(other, "Replace mine");
  await other.locator("dialog").getByRole("button", { name: "Replace" }).click();
  await until(async () => (await text(other, "h1")) === "Your tags", "the board");
  same((await memory(other)).tags.map((tag) => tag.name), names);
  await other.locator("#toast").getByRole("button", { name: "Undo" }).click();
  same((await memory(other)).tags.length, 3);
  await other.locator('input[type="file"]').setInputFiles({ name: "x.json", mimeType: "application/json", buffer: fs.readFileSync(file) });
  await until(async () => /Put these/.test(await text(other, "h1")), "the file");
  await press(other, "Add them");
  await until(async () => (await memory(other)).tags.length === 3 + names.length, "both");
  same((await memory(other)).care, [{ name: "Claude key", made: "2026-12-27", days: 180, where: "a-Shell" }]);
  await other.locator("#toast").getByRole("button", { name: "Undo" }).click();
  same([(await memory(other)).tags.length, (await memory(other)).care], [3, []]);
  await other.locator('input[type="file"]').setInputFiles({ name: "x.json", mimeType: "application/json", buffer: Buffer.from("{}") });
  await until(async () => /no tags/.test(await toast(other)), "the refusal");
});

/* ---- commands, tools, search ---- */

test("commands: find one, fill it in, run it, hang it up", async () => {
  const page = await visit("commands");
  const all = await page.locator("main .list > li:visible").count();
  await page.locator("#find-command").fill("clipboard");
  const some = await page.locator("main .list > li:visible").count();
  ok(some > 0 && some < all, some + " of " + all);
  await page.locator("#find-command").fill("zzzz");
  ok(await page.locator(".note", { hasText: "No command fits" }).isVisible());
  await page.locator("#find-command").fill("");
  await page.locator(".chip", { hasText: "Deal Desk" }).click();
  ok((await page.locator("main .list > li:visible").count()) < 12);
  same(await page.locator(".chips[aria-label='Whose commands'] .chip").count(), 10);   // All, the seven tools, mytools, a-Shell
  await to(page, "commands/siri-plain");
  const card = page.locator("#c-siri-plain");
  same(await card.evaluate((node) => node.open), true);
  await card.locator("input").fill("the plumber's number");
  same(await card.locator(".cmd").innerText(), "siri --plain \"the plumber's number\"");
  await card.locator("a.bar").click();
  same((await opened(page))[0], ["cd", "siri --plain \"the plumber's number\""]);
  await card.getByRole("button", { name: "Hang on my board" }).click();
  same((await memory(page)).tags[3].fill, { question: "the plumber's number" });
  await to(page, "commands/st-sumup");
  const ready = page.locator("#c-st-sumup"), two = ["curl -fsSL https://ryanhebert0511.github.io/h/oprun/starters/sumup.py -o ~/Documents/sumup.py", "python3 ~/Documents/oprun.py ANTHROPIC_API_KEY ~/Documents/sumup.py"];
  ok(/Copy your Claude key in 1Password first\./.test(await ready.innerText()));
  await ready.locator("a.bar").click();
  same((await opened(page)).pop(), ["cd", ...two]);
  await ready.getByRole("button", { name: "Copy" }).click();
  same((await copied(page)).pop(), two.join("\n"));
  await to(page, "commands/op-save");
  await page.locator("#c-op-save input").fill("no good");
  ok(/Give a name such as myscript\.py/.test(await text(page, "#c-op-save .err")));
  await page.locator("#c-op-save input").fill("my new one.py");
  await page.locator("#c-op-save a.bar").click();
  ok(/^python3 ~\/Documents\/oprun\.py --save --desk x\w{8} "my new one\.py"$/.test((await opened(page)).pop()[1]), (await opened(page)).pop()[1]);
  same(page.wrong, []);
});

test("tools: a page for each, jobs, and the report", async () => {
  const page = await visit("tools", { state: { seen: { ...seen, others: { ...seen.others, siri_find: { version: "1.0" }, "Deal Desk": {} } } } });
  same(await page.locator("a.tool").count(), 7);
  same([await page.locator(".pill.new").innerText(), await page.locator("a.tool", { hasText: "Deal Desk" }).locator(".pill").innerText()], ["Update to " + FACTS.siri, "Not here"]);
  same(await text(page, "a.bar.onwall > span"), "Install what is missing");
  await page.locator("a.tool", { hasText: "ictrl-ocr" }).click();
  await heading(page, "ictrl-ocr");
  await page.locator(".board a.tag").first().click();
  same((await opened(page))[0][0], "cd");
  await page.goBack();
  await press(page, "Copy a report");
  const report = (await copied(page))[0];
  ok(report.includes("siri_find: 1.0, newest known " + FACTS.siri) && /Deal Desk: not installed/.test(report) && !/sk-ant/.test(report), report);
  await page.locator("summary", { hasText: "Get the numbers off a bill" }).click();
  await page.locator("details[open] a.bar").first().click();
  same((await opened(page)).length, 2);
});

test("search finds pages, commands, questions and your tags", async () => {
  const page = await visit("more");
  await page.locator("#find-all").fill("due date");
  await until(() => page.locator(".results h2").count(), "results");
  const groups = await page.locator(".results h2").allInnerTexts();
  ok(groups.includes("Commands"), groups.join());
  await page.locator("#find-all").fill("what is installed");
  ok((await page.locator(".results h2").allInnerTexts()).includes("Your tags"));
  await page.locator("#find-all").fill("qqqq");
  ok(/Nothing found for “qqqq”/.test(await text(page, ".results")));
  await page.locator("#find-all").fill("");
  same([(await page.locator(".results").innerText()).trim(), await page.locator("main a.line:visible", { hasText: "Key care" }).count()], ["", 1]);   // nothing searched: the list of pages
  await page.locator("#find-all").fill("stolen");
  await page.locator("#find-all").fill("leaked");
  await page.locator(".results a").first().click();
  ok((await text(page, "h1")).length > 3);
  await page.goBack();
  same(await page.locator("#find-all").inputValue(), "leaked");
  await page.locator("#find-all").fill("deepgram");
  await page.locator(".results a", { hasText: "Deepgram key" }).click();
  await heading(page, "Key care");
  same(await page.evaluate(() => document.querySelector("#k-DEEPGRAM_API_KEY").open), true);
});

/* ---- fix it, practice ---- */

test("fix it reads what a-Shell said and covers a key", async () => {
  const page = await visit("fix");
  await page.locator("#said-in").fill("[Documents]$ python3 oprun.py --test ANTHROPIC_API_KEY\nThe key does not work: Claude refused it.\n" + KEY);
  same(await text(page, ".results .slip h2"), "The key was refused");
  ok(/There was a key in that text/.test(await text(page, ".results")));
  ok(!(await page.locator("#said-in").inputValue()).includes("Ab3_-Ab3_"));
  ok(!(await page.evaluate(() => JSON.stringify(localStorage) + JSON.stringify(sessionStorage) + document.body.innerText)).includes("Ab3_-Ab3_"));
  await press(page, "Clear");
  for (const at of [0, 1, 2, 3]) {
    await page.locator(".field .chip").nth(at).click();
    ok(await page.locator(".results .slip").count() === 1, "example " + at);
    await press(page, "Clear");
  }
  await page.evaluate(() => { window.toPaste = "python3: can't open file '/x/oprun.py': [Errno 2] No such file or directory"; });
  await press(page, "Paste");
  await until(() => page.locator(".results a.bar").count(), "the answer has a tag");
  await page.locator("#find-message").fill("wi-fi");
  const some = await page.locator("[id^=m-]").count();
  ok(some > 0 && some < 12 && (await text(page, "main")).includes(some + " of " + /Search all (\d+) messages/.exec(await page.locator("#find-message").getAttribute("placeholder"))[1]), some);
  await page.locator("#find-message").fill("qqqq");
  ok(/Nothing found\. Try one word/.test(await text(page, "main")));
  await to(page, "desk");
  await to(page, "fix");
  ok(/^python3: can't open file/.test(await page.locator("#said-in").inputValue()) && await page.locator(".results a.bar").count() === 1, "the text is still there after a look at another page");
  await to(page, "fix/q-0");
  same(await page.evaluate(() => document.querySelector("#q-0").open), true);
  same(page.wrong, []);
});

test("practice: every situation can be played to its end", async () => {
  const page = await visit("practice");
  const scenes = await page.locator("#scene option").evaluateAll((nodes) => nodes.map((node) => node.value));
  ok(scenes.length >= 10);
  for (const scene of scenes) {
    await to(page, "practice/" + scene);
    const last = () => page.evaluate(() => document.querySelector(".log").lastChild ? document.querySelector(".log").lastChild.textContent : "");
    const done = () => page.evaluate(() => [...document.querySelectorAll("main .row button")].some((node) => node.textContent === "Start over"));
    for (let turn = 0; turn < 60 && !(await done()); turn++) {
      if (await page.locator(".phone .ask button").count()) { await page.locator(".phone .ask button").first().click(); continue; }
      const again = page.locator("main .row").getByRole("button", { name: "Copy the key in 1Password" });
      if (/\(q to stop\): $|then press return: $/.test(await last())) {
        if (/^Copy /.test(await last()) && await again.count()) await again.click();
        if (/^Paste /.test(await last())) await page.locator("main .row").getByRole("button", { name: "Paste", exact: true }).click();
        await page.locator("#practice-in").press("Enter");
      }
      await sleep(130);
    }
    ok(await done(), scene + " did not end: " + await text(page, ".log"));
    ok(await page.locator(".log button").count() > 0, scene);
  }
  for (const [typed, wanted] of [["ls", "oprun.py"], ["pwd", "Documents"], ["nope", "nope: command not found"], ["python3 other.py", "No such file or directory"], ["help", "Practice knows"]]) {
    await page.locator("#practice-in").fill(typed);
    await page.locator("#practice-in").press("Enter");
    ok((await text(page, ".log")).includes(wanted), typed);
  }
  await page.locator("#practice-in").fill(KEY);
  await page.locator("#practice-in").press("Enter");
  ok(!(await text(page, "body")).includes("Ab3_-Ab3_"), "a real key was shown");
  same(page.wrong, []);
});

test("practice: a paste that is not allowed is told apart", async () => {
  const page = await visit("practice/fine");
  await until(() => page.locator(".phone .ask button").count(), "the question");
  await page.locator(".phone .ask button", { hasText: "Don’t Allow Paste" }).click();
  await until(async () => /iOS did not allow the paste \(tap Allow Paste when it asks\)/.test(await text(page, ".log")), "the reason");
  same(page.wrong, []);
});

test("a command is explained word by word", async () => {
  const page = await visit("tags/new");
  await page.locator("#in-script").fill("my.py");
  await until(() => page.locator(".parts button").count(), "the words");
  const seen = new Set([await text(page, ".parts + p")]), all = await page.locator(".parts button").count();
  for (let at = 0; at < all; at++) {
    await page.locator(".parts button").nth(at).click();
    seen.add(await text(page, ".parts + p"));
    same(await page.locator(".parts button[aria-pressed=true]").count(), 1);
  }
  ok(all >= 4 && seen.size === all + 1, [...seen].join(" | "));
});

/* ---- key care, settings, proof ---- */

test("key care counts the days and makes a reminder", async () => {
  const page = await visit("care");
  await page.locator("#care-name").fill(KEY);
  await press(page, "Add");
  ok(/That is a key itself/.test(await text(page, ".err:visible")));
  await page.locator("#care-name").fill("Claude key");
  await page.locator("#care-made").fill("2020-01-01");
  await press(page, "Add");
  ok(/days late\. Replace it now\./.test(await text(page, "main .list")));
  await press(page, "Made a new one");
  ok(/90 days left/.test(await text(page, "main .list")));
  const wait = page.waitForEvent("download");
  await press(page, "Remind me");
  const file = fs.readFileSync(await (await wait).path(), "utf8");
  ok(/^BEGIN:VCALENDAR\r\n/.test(file) && /SUMMARY:.*Claude key/.test(file) && /END:VCALENDAR\r\n$/.test(file) && file.split("\r\n").every((line) => Buffer.byteLength(line) <= 75), file);
  await page.getByRole("button", { name: "Take “Claude key” off the list" }).click();
  same((await memory(page)).care, []);
  await page.locator("#toast").getByRole("button", { name: "Undo" }).click();
  same((await memory(page)).care.length, 1);
  ok(!JSON.stringify(await memory(page)).includes("Ab3_-Ab3_"));
});

test("key care knows every company", async () => {
  const page = await visit("care/k-MISTRAL_API_KEY"), folds = page.locator("main details[id^=k-]");
  same(await folds.count(), FACTS.services.length);
  const one = page.locator("#k-MISTRAL_API_KEY");
  same(await one.evaluate((node) => node.open), true);
  ok(/does not show whose it is/.test(await one.innerText()));
  await one.locator("a.bar").click();
  ok(/^python3 ~\/Documents\/oprun\.py --test --desk x\w{8} MISTRAL_API_KEY$/.test((await opened(page))[0][1]), (await opened(page))[0][1]);
  await one.getByRole("button", { name: "Hang on my board" }).click();
  same((await memory(page)).tags.pop().name, "Test Mistral key");
  for (const [key, company, starts, , , address] of FACTS.services) {
    const node = page.locator("#k-" + key);
    await node.evaluate((it) => { it.open = true; });
    const words = await node.innerText();
    ok(words.startsWith(company) && words.includes(key) && starts.every((start) => words.includes(start)), key + " " + words);
    same(await node.locator("a.btn").getAttribute("href"), address);
  }
  same((await page.evaluate(LOOK)), []);
  same(page.wrong, []);
});

test("settings count what is remembered", async () => {
  const page = await visit(said("tools"));
  await to(page, "settings");
  ok(/3 tags, 1 answer from a-Shell and 0 key names\./.test(await text(page, "main")), await text(page, "main"));
});

test("settings: night, text size, erase, and looking for an update", async () => {
  const page = await visit("settings", { colorScheme: "light" });
  const root = () => page.evaluate(() => [document.documentElement.dataset.night, document.documentElement.dataset.size || ""]);
  same(await root(), ["off", ""]);
  await page.locator(".seg label", { hasText: "Night" }).click();
  await page.locator(".seg label", { hasText: "Largest" }).click();
  same(await root(), ["on", "huge"]);
  await page.reload();
  same(await root(), ["on", "huge"]);
  await page.locator("#night").click();
  same((await root())[0], "off");
  await press(page, "Look for an update");
  await until(async () => /newest page/.test(await toast(page)), "no update");
  changed["keydesk/version.json"] = JSON.stringify({ build: "somethingelse" });
  try {
    await press(page, "Look for an update");
    await until(async () => /newer page/.test(await toast(page)), "an update");
    same(await text(page, "#have"), "There is a newer page. Load it");
  } finally { changed = {}; }
  await press(page, "Erase");
  await page.locator("dialog").getByRole("button", { name: "Leave it" }).click();
  same((await memory(page)).size, "huge");
  await press(page, "Erase");
  await page.locator("dialog").getByRole("button", { name: "Erase" }).click();
  same([await page.evaluate(() => localStorage.getItem("keydesk")), await root()], [null, ["off", ""]]);
});

test("proof: the files are checked and the code can be read", async () => {
  const page = await visit("proof");
  same((await page.locator("main h3").allInnerTexts()).slice(0, 3), ["In 1Password", "On the clipboard", "In oprun"]);
  ok(/Tests of oprun and its installer\s+\d+/.test(await text(page, "main")));
  await press(page, "Check them now");
  await until(async () => /All 5 programs are exactly the ones/.test(await text(page, "main")), "all the same");
  same(await page.locator(".pill.good", { hasText: "Same" }).count(), 5);
  changed["mytools.py"] = "changed";
  try {
    await press(page, "Check them now");
    await until(() => page.locator(".pill.bad", { hasText: "Different" }).count(), "a different file");
    ok(/do not install/.test(await text(page, "main")));
    changed = { "ocr/version.json": "{}" };
    await press(page, "Check them now");
    await until(async () => /Some files could not be loaded/.test(await text(page, "main")), "a list without a fingerprint");
  } finally { changed = {}; }
  const lines = fs.readFileSync(path.join(SITE, "oprun/oprun.py"), "utf8").replace(/\n$/, "").split("\n").length;
  same(await page.locator(".code i").count(), lines);
  const tour = page.locator("main .folds button.line");
  for (let at = 0; at < await tour.count(); at++) { await tour.nth(at).click(); ok(await page.locator(".code i.on").count() > 0); }
  ok(await tour.count() >= 8);
  same(page.wrong, []);
});

test("newer versions of the other tools are noticed", async () => {
  changed["tools.json"] = JSON.stringify({ "ictrl-ocr": { version: "9.1" } });
  changed["ocr/version.json"] = JSON.stringify({ version: "4.0" });   // older than known, so left out
  changed["claudekey/install.sh"] = null;
  changed["oprun/version.json"] = JSON.stringify({ version: "9.2" });
  try {
    const page = await visit("tools", { state: { seen } });
    await until(async () => (await page.locator("a.tool", { hasText: "ictrl-ocr" }).locator(".pill").innerText()) === "Update to 9.1", "the new number");
    same(await page.locator("a.tool", { hasText: "OCR Plus" }).locator(".pill").innerText(), FACTS.ocrplus);
    same(await page.locator("a.tool", { hasText: "claudekey" }).locator(".pill").innerText(), FACTS.claudekey);
    same([await page.locator("a.tool", { hasText: "oprun" }).first().locator(".pill").innerText(), await text(page, "#have")], ["Update to 9.2", "2 updates"]);
    await to(page, "news");
    ok(/oprun 9\.2 and ictrl-ocr 9\.1/.test(await text(page, ".lead")), await text(page, ".lead"));
    same(await page.locator("a.bar", { hasText: "Update everything" }).count(), 1);
  } finally { changed = {}; }
});

/* ---- when something is missing ---- */

test("without JavaScript the page still tells how to install", async () => {
  for (const colorScheme of ["light", "dark"]) {
    const page = await visit("", { javaScriptEnabled: false, colorScheme });
    const words = await page.locator("body").innerText();
    for (const one of ["tackle/install.sh | sh", "Reply Desk", "siri_find", "Deal Desk", "claudekey"]) ok(words.includes(one), one);
    ok(await page.locator('a[href^="ashell:"]').count() >= 1);
  }
});

test("without storage everything works until the page closes", async () => {
  const page = await visit("tags", { script: () => { for (const name of ["localStorage", "sessionStorage"]) Object.defineProperty(window, name, { get() { throw new DOMException("blocked", "SecurityError"); } }); } });
  ok(/not keeping anything/.test(await text(page, "main")));
  await page.locator("#idea-ocr-last").click();
  same(await page.locator(".hooks a.tag").count(), 4);
  await page.locator('#tabs a[href="#desk"]').first().click();
  await page.locator("a.bigtag").click();
  same((await opened(page)).length, 1);
  await until(() => page.locator(".slip").count(), "the slip");
  same(page.wrong, []);
});

test("damaged memory is replaced", async () => {
  for (const kept of ["{", "[]", "7", "null", '{"tags":"x","log":[1,{"at":1}],"seen":5,"care":[null],"pending":{}}', JSON.stringify({ tags: [{ mode: "run", script: "<img src=x>", name: "<b>x</b>" }], night: "<", size: 1 })]) {
    const page = await visit("tags", { script: "try { if (!sessionStorage.x) { sessionStorage.x = 1; localStorage.setItem('keydesk', " + JSON.stringify(kept) + "); } } catch (e) {}" });
    await heading(page, "Your tags");
    same(await page.locator("main b img, main b b").count(), 0);
    await page.locator("#idea-ocr-last").click();
    ok((await memory(page)).tags.length >= 1);
    same(page.wrong, []);
    await page.context().close();
  }
});

test("copying falls back when the browser refuses", async () => {
  const page = await visit("", { script: () => { Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: () => Promise.reject(new Error("no")) } }); document.execCommand = () => false; } });
  await page.locator("summary", { hasText: "Rather paste a line yourself?" }).click();
  await press(page, "Copy");
  same(await page.locator("dialog textarea").inputValue(), ALL_IN);
  await page.locator("dialog").getByRole("button", { name: "Done" }).click();
  await until(async () => (await page.locator("dialog").count()) === 0, "the box to close");
});

test("the keyboard reaches everything and comes back from a box", async () => {
  const page = await visit("tags", { viewport: { width: 1360, height: 900 }, isMobile: false, hasTouch: false, userAgent: undefined, reducedMotion: "no-preference" });
  const key = name === "webkit" ? "Alt+Tab" : "Tab";
  await page.keyboard.press(key);
  ok(/Skip/.test(await page.evaluate(() => document.activeElement.textContent)));
  await page.keyboard.press("Enter");
  same(await page.evaluate(() => document.activeElement.id), "main");
  await page.keyboard.press(key);
  const ring = await page.evaluate(() => { const style = getComputedStyle(document.activeElement); return [document.activeElement.tagName, style.outlineStyle, parseFloat(style.outlineWidth)]; });
  ok(ring[1] !== "none" && ring[2] >= 2, ring.join());
  await to(page, "settings");
  await page.getByRole("button", { name: "Erase" }).focus();
  await page.keyboard.press("Enter");
  same(await page.evaluate(() => document.activeElement.textContent), "Leave it");
  await page.keyboard.press("Escape");
  same(await page.evaluate(() => document.activeElement.textContent), "Erase");
});

test("less motion means none", async () => {
  const page = await visit("");
  same(await page.evaluate(() => document.getAnimations().filter((one) => one.playState === "running" && one.effect.getComputedTiming().duration > 1).length), 0);
});

test("the page opens without a connection", async () => {
  const page = await visit("", { serviceWorkers: "allow" });
  if (!(await page.evaluate(() => "serviceWorker" in navigator))) { console.log("     (this engine has no offline copies here)"); return; }
  await page.evaluate(async () => { await navigator.serviceWorker.register("sw.js"); await navigator.serviceWorker.ready; });
  await until(() => page.evaluate(async () => { for (const name of await caches.keys()) if ((await (await caches.open(name)).keys()).length >= 4) return true; return false; }), "the copies", 9000);
  await page.reload();
  await until(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller)), "the worker");
  down = true;
  try {
    await page.reload();
    await heading(page, "Seven tools, one tap.");
    await to(page, "proof");
    await until(async () => /The code could not be loaded/.test(await text(page, ".code")), "the honest word about the code");
    await press(page, "Check them now");
    await until(async () => /could not be loaded/.test(await text(page, "main")), "the honest answer");
  } finally { down = false; }
  changed["keydesk/index.html"] = "<!doctype html><title>new</title><h1>A newer page</h1>";
  try { await page.reload(); await heading(page, "A newer page"); } finally { changed = {}; }
});

const only = process.env.ONLY || "", engines = Object.entries({ chromium, webkit }).filter(([one]) => !process.env.ENGINE || process.env.ENGINE === one);
if (process.env.FAST) tests.sort((a, b) => Number(/every situation/.test(a[0])) - Number(/every situation/.test(b[0])));
for (const [one, kind] of engines) {
  name = one;
  engine = await kind.launch();
  for (const [title, run] of tests) {
    if (!title.includes(only) || (process.env.FAST && failed.length)) continue;
    const from = Date.now();
    try { await run(); console.log("ok   " + one + "  " + title + "  " + ((Date.now() - from) / 1000).toFixed(1) + " s"); } catch (error) { failed.push(one + "  " + title); console.log("FAIL " + one + "  " + title + "\n     " + String(error.message).slice(0, 3000)); }
    changed = {};
    down = false;
    for (const context of open.splice(0)) await context.close().catch(() => {});
  }
  await engine.close();
}
server.close();
console.log("\n" + count + " checks, " + (failed.length ? failed.length + " tests failed:\n  " + failed.join("\n  ") : "all passed"));
process.exit(failed.length ? 1 : 0);
