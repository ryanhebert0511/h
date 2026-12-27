"""Plant one bug at a time in the website's script and check the browser check notices.
Usage: python3 planted_site_bugs.py /full/path/index.html /full/path/browser_check.mjs [part/parts]"""
import os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
page, checker = sys.argv[1], sys.argv[2]
src = open(page, encoding="utf-8").read()
M = [
 ("saved buttons accept a second command", 'var SAFE = /^[A-Za-z0-9 ._,~\\/-]+$/;', 'var SAFE = /^[A-Za-z0-9 ._,~\\/;-]+$/;'),
 ("tap links are not encoded", 'function link(command) { return "ashell:" + encodeURIComponent(command); }', 'function link(command) { return "ashell:" + command; }'),
 ("a name can carry a semicolon", 'word: function (v) { return v.replace(/[^A-Za-z0-9_-]+/g, "-")', 'word: function (v) { return v.replace(/[^A-Za-z0-9_;-]+/g, "-")'),
 ("a short phone number is accepted", '(d.length === 11 && d[0] === "1")) ? d : ""; }', '(d.length === 11 && d[0] === "1")) ? d : d; }'),
 ("file names keep shell characters", 'return n.replace(/[^A-Za-z0-9._-]+/g, "").replace(/^-+/, ""); })', 'return n.replace(/[^A-Za-z0-9._$()-]+/g, "").replace(/^-+/, ""); })'),
 ("thirteen saved buttons", '}).slice(0, 12);\n  function drawFavs() {', '}).slice(0, 13);\n  function drawFavs() {'),
 ("forget can be a saved button", '.split(" ")[0] !== "forget";', '.split(" ")[0] !== "forgetx";'),
 ("a switched-off link still acts", 'node.getAttribute("aria-disabled") === "true") { event.preventDefault(); return; }', 'node.getAttribute("aria-disabled") === "true") { return; }'),
 ("report is good despite a bad line", 'var good = result === "ALL GOOD" && bad === 0;', 'var good = result === "ALL GOOD";'),
 ("offline report called all good", 'else if (live || noKey) { verdict.textContent = "All good."; }', 'else if (true) { verdict.textContent = "All good."; }'),
 ("cut-off report not noticed", 'if (result === null) {\n      verdict.className', 'if (false) {\n      verdict.className'),
 ("damaged key shape passes", '["key shape", function (v) { return v === "ok" ? OK', '["key shape", function (v) { return v !== "x" ? OK'),
 ("fix lookup needs an exact match", 'if (!found && value.indexOf(says) >= 0) {', 'if (!found && value === says) {'),
 ("a used-up limit is only a warning", 'return { state: part >= 1 ? "bad" : part >= 0.8 ? "warn" : "good", hint: hint };', 'return { state: part > 1 ? "bad" : part >= 0.8 ? "warn" : "good", hint: hint };'),
 ("number alert shown beside drafts", 'if (told.length) { theirs = told; } else if (parsed.drafts.length) { theirs = []; }', 'if (told.length) { theirs = told; }'),
 ("your own number raises the alert", 'if (mine.indexOf(n) < 0 && theirs.indexOf(n) < 0) { (side === "me" ? mine : theirs).push(n); }', 'if (theirs.indexOf(n) < 0) { (side === "me" ? mine : theirs).push(n); }'),
 ("digits in a file name count as a phone number", 'if (item.header) { return; }', 'if (false) { return; }'),
 ("the warning verdict is styled as good", '(live || noKey ? "good" : "warn")', '(live || noKey ? "good" : "good")'),
 ("a number is owned by whoever repeats it", 'if (item.kind === "me" || item.kind === "them") { side = item.kind; }', 'if (item.kind === "me" || item.kind === "them") { side = "them"; }'),
 ("part of a long number is taken for a phone", 'if (/\\d/.test(before) || /\\d/.test(after)) { continue; }', 'if (false) { continue; }'),
 ("contact card loses the cell type", '"TEL;TYPE=CELL:+1" + digits, "END:VCARD"', '"TEL:+1" + digits, "END:VCARD"'),
 ("contact name keeps markup characters", "function cardName(value) { return value.replace(/[^A-Za-z0-9 .'-]+/g, \" \")", "function cardName(value) { return value.replace(/[^A-Za-z0-9 .'<;-]+/g, \" \")"),
 ("a zero dollar limit divides by zero", 'if (capUsd && !(Number(capUsd[1]) > 0)) { capUsd = null; }', 'if (false) { capUsd = null; }'),
 ("month-end pace upside down", 'commas(used / now.getDate() * days)', 'commas(used / days * now.getDate())'),
 ("drafts counted at the wrong size", 'var tokensIn = reads * tin + extra * 600,', 'var tokensIn = reads * tin + extra * 500,'),
 ("suggested limit doubled", 'limit = Math.max(1, Math.ceil(dollars * 1.5));', 'limit = Math.max(1, Math.ceil(dollars * 2));'),
 ("huge numbers accepted", 'return isFinite(v) && v >= 0 && v <= 1e6 ? v : NaN; }', 'return isFinite(v) && v >= 0 ? v : NaN; }'),
 ("chart redrawn on every change event", 'if (drawn !== lastChart) { chart(', 'if (true) { chart('),
 ("search puts text matches first", 'hits = inTitle.concat(inText).slice(0, 12);', 'hits = inText.concat(inTitle).slice(0, 12);'),
 ("command hit leaves the filter on", 'kind: "Command", before: allCommands });', 'kind: "Command" });'),
 ("problem hit leaves the filter on", 'kind: "Problem", before: allFixes });', 'kind: "Problem" });'),
 ("text size taken from a string", 'if (typeof size !== "number" || sizes[size] === undefined) { size = 0; }', 'if (sizes[size] === undefined) { size = 0; }'),
 ("ticks are not remembered", '      keep("steps", steps);\n', '\n'),
 ("an unknown theme is kept", '  if (themes.indexOf(theme) < 0) { theme = "auto"; }\n', '\n'),
 ("next step is lost when all are done", '"step-" + (done === 5 ? 6 : next));', '"step-" + next);'),
 ("form redraw guard removed", '    if (drawing) { return; }\n', '\n'),
 ("chat bubbles render markup", 'box.appendChild(make("div", item.kind, item.text));', 'var bubble = make("div", item.kind); bubble.innerHTML = item.text; box.appendChild(bubble);'),
 ("preview loses its prompt", 'make("span", "cmd", "$ " + chosen.command + "\\n")', 'make("span", "cmd", "> " + chosen.command + "\\n")'),
 ("old cost link forgets the tool", 'cost: ["tools", "cost"],', 'cost: ["tools"],'),
 ("manual-copy box stays empty", 'if (box) { box.value = text; box.hidden = false;', 'if (box) { box.hidden = false;'),
 ("stray tool lines become bubbles", 'To make a contact card|', ''),
 ("drafts are cut to two", 'return { items: items, drafts: drafts.slice(0, 3) };', 'return { items: items, drafts: drafts.slice(0, 2) };'),
 ("usage reads the wrong number", 'var used = Number(m[3]);', 'var used = Number(m[4]);'),
 ("live check fix falls back for all", 'say("bad", fixFor(v) || "The key did not pass', 'say("bad", "" || "The key did not pass'),
 ("another start-up key is called missing", 'return say("bad", /DIFFERENT/.test(v) ? ', 'return say("bad", false ? '),
 ('a pasted key stays in the box', '    if (found) { box.value = ""; }\n', ''),
 ('the key guard stays silent', '    $("key-guard").hidden = !found;\n', ''),
 ('a key broken over lines slips by', '.test(box.value.replace(/[\\r\\n]+/g, ""))', '.test(box.value)'),
 ('the safe short form of a key is removed', '/sk-ant-[A-Za-z0-9_-]{20,}/.test(box', '/sk-ant-/.test(box'),
 ('ordinary words after the prefix are removed', '.test(box.value.replace(/[\\r\\n]+/g, ""))', '.test(box.value.replace(/\\W+/g, "x"))'),
 ('the page may send things', "connect-src 'none'; ", 'connect-src *; '),
 ('the page may load pictures from anywhere', "img-src 'self'; ", 'img-src *; '),
 ('the page may load scripts from anywhere', "script-src 'unsafe-inline'; ", "script-src * 'unsafe-inline'; "),
 ("the fonts are blocked by the page's own rule", 'font-src https://fonts.gstatic.com; ', ''),
 ('step 3 leaves out Scope', 'With Organization the tool cannot use the key.', ''),
 ('the old key page is linked', 'href="https://platform.claude.com/keys/api-keys"', 'href="https://platform.claude.com/settings/keys"'),
 ('the cost guess is for an old model', 'min="0" value="4000"', 'min="0" value="1600"'),
 ('the page is wider than a small phone', 'main{max-width:36rem;', 'main{min-width:25rem;max-width:36rem;'),
 ('a new message has no fix', '<b>NOT USABLE HERE: this key is for the whole organization</b>', '<b>something else</b>'),
 ('focus cannot be seen', ':focus-visible{outline:3px solid', ':focus-visible{outline:0 solid'),
 ('printing shows the whole site', 'section.tab:not(#commands),#commands>*:not(.sheet){display:none!important}', '#commands>*:not(.sheet){display:none!important}'),
 ('the contact card loses its file name', 'save.setAttribute("download",', 'save.setAttribute("data-download",'),
 ("the key notice covers the buttons for good", '  doc.addEventListener("click", function () { $("key-guard").hidden = true; }, true);\n', ''),
]
if len(sys.argv) > 3:
    part, parts = [int(x) for x in sys.argv[3].split("/")]
    M = M[part::parts]
def one(item):
    name, old, new = item
    if src.count(old) != 1:
        return name, None
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "index.html")
    open(path, "w", encoding="utf-8").write(src.replace(old, new))
    r = subprocess.run(["node", checker, path], env=dict(os.environ, FAILFAST="1"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, cwd=os.path.dirname(checker), timeout=400)
    return name, r.returncode != 0
# A check that already fails would make every planted bug look caught, so the untouched page must pass first.
clean = subprocess.run(["node", checker, page], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, cwd=os.path.dirname(checker), timeout=400)
if clean.returncode != 0:
    print("NOT RUN: the checks fail on the untouched page, so nothing can be learned from planted bugs.\n" + clean.stdout[-1500:])
    sys.exit(2)
caught = missed = 0
with ThreadPoolExecutor(2) as pool:
    for name, ok in pool.map(one, M):
        caught += bool(ok); missed += (not ok)
        if not ok:
            print("  %s  %s" % ("SKIPPED (text not found once)" if ok is None else "MISSED", name), flush=True)
print("planted site bugs: %d, caught: %d, missed: %d" % (len(M), caught, missed))
sys.exit(1 if missed else 0)
