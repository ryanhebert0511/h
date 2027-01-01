/* core.js: the page's plain logic, with nothing about the page itself in it. Tested on its own in Node.
   The first half is oprun.py again, line for line, so that Practice says what a-Shell would say.
   tests/test_practice.py runs both on the same made-up situations and compares every word. */
var HOME = "https://ryanhebert0511.github.io/h/";
var DESK = HOME + "keydesk/", LENDER = HOME + "oprun/";
var OPRUN = "~/Documents/oprun.py";
var CLAUDE = "ANTHROPIC_API_KEY";
var CLEARED = "(key cleared by oprun)";
var TRIES = 5;
/* The other six tools, in the order oprun tells about them */
var OTHERS = ["claudekey", "ictrl-ocr", "OCR Plus", "Reply Desk", "siri_find", "Deal Desk"];

function has(object, name) { return Object.prototype.hasOwnProperty.call(object, name); }

/* What oprun knows about each company's keys. build_page.py reads it out of oprun.py. */
var SERVICES = {};
FACTS.services.forEach(function (one) {
  SERVICES[one[0]] = { name: one[0], company: one[1], starts: one[2], shortest: one[3], sure: one[4] ? new RegExp("^(?:" + one[4] + ")") : null, page: one[5] };
});
var KEYISH = new RegExp(FACTS.keyish, "u"), EVERY_KEY = new RegExp("sk-ant-[A-Za-z0-9_-]{6,}|" + FACTS.keyish, "gu");
function aboutKey(name) {
  if (has(FACTS.same, name)) name = FACTS.same[name];
  return has(SERVICES, name) ? SERVICES[name] : null;
}
function size(text) { return Array.from(text).length; }
function whose(value) {
  return Object.keys(SERVICES).filter(function (name) { var one = SERVICES[name]; return one.sure && one.sure.test(value) && size(value) >= one.shortest; })[0] || "";
}

/* Python's idea of a blank, which is not quite JavaScript's */
var BLANK = "\\t-\\r\\x1c-\\x20\\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
var EDGES = new RegExp("^[" + BLANK + "]+|[" + BLANK + "]+$", "g");
var ANY_BLANK = new RegExp("[" + BLANK + "]");
function strip(text) { return text.replace(EDGES, ""); }

function problemWith(name, value) {
  if (value === null) return "the clipboard could not be read";
  if (!value) return "there is no text to use";
  if (value === "(null)") return "iOS did not allow the paste (tap Allow Paste when it asks)";
  if (value.indexOf(CLEARED) === 0) return "the key was used and cleared, so copy it again";
  if (ANY_BLANK.test(value)) return "that text has spaces or more than one line, so it is not a key";
  if (!/^[!-~]+$/.test(value)) return "that text has a character no key contains, so copy the key again";
  if (/^[a-z]+:\/\//i.test(value)) return "that is a link, not a key";
  if (value.indexOf("sk-ant-admin") === 0) return "that is a Claude Admin key, and scripts need a normal API key";
  var service = aboutKey(name), owner = aboutKey(whose(value));
  if (service && owner && owner !== service) return "that is a key for " + owner.company + ", not for " + service.company;
  if (service && service.starts.length && !service.starts.some(function (start) { return value.indexOf(start) === 0; })) return name + " should start with " + service.starts.join(" or ");
  if (value.length < (service ? service.shortest : 8)) return "it is only " + value.length + " characters, so part of it is missing";
  if (!name && !owner) return "oprun can't tell which company that is for, so add its name, such as  --test OPENAI_API_KEY";
  return null;
}

/* One word for what the company said */
function judge(status, body) {
  var text = body === null ? "" : JSON.stringify(body).toLowerCase();
  function says() { return [].some.call(arguments, function (word) { return text.indexOf(word) >= 0; }); }
  if (status === 200) {
    if (!body || typeof body !== "object" || Array.isArray(body)) return "unsure";
    var state = body.result, off = state && typeof state === "object" && (state.status === "disabled" || state.status === "expired");
    if (off || body.api_key_blocked === true || body.api_key_disabled === true || body.team_blocked === true) return "blocked";
    return body.success === false ? "refused" : "works";
  }
  if (status === 402 || says("credit balance")) return "billing";
  if (status === 429) return "busy";
  if (says("restricted_api_key", "missing_permissions", "insufficient permissions", "missing scopes")) return "limited";
  if (status === 403) return says("permission", "scope") ? "limited" : "unsure";
  if (status === 401 || (status === 400 && says("api key", "api_key", "request headers", "authorization header"))) return "refused";
  return "unsure";
}

/* The command's words, read the way oprun reads them */
var MODES = ["--check", "--test", "--ask", "--file", "--models", "--find", "--save", "--selftest", "--setup", "--tools", "--version"];
function readWords(argv) {
  var words = argv.slice(), asked = { mode: "", byHand: false, back: false, clip: false, desk: "", help: false }, told = "";
  while (words.length && words[0][0] === "-") {
    var word = words.shift();
    if (MODES.indexOf(word) >= 0 && !asked.mode) asked.mode = word;
    else if (word === "--paste") asked.byHand = true;
    else if (word === "--back") asked.back = true;
    else if (word === "--clip") asked.clip = true;
    else if (word === "--model" && words.length) words.shift();
    else if (word === "--desk" && words.length && /^[a-z0-9]{4,16}$/.test(words[0])) asked.desk = words.shift();
    else { words = ["-"]; break; }
  }
  asked.help = words[0] === "-" || (!words.length && ["", "--check", "--file", "--save"].indexOf(asked.mode) >= 0) || (!asked.mode && words.length < 2);
  if (asked.mode === "--version") asked.help = false;
  asked.words = words;
  asked.leak = words.some(function (one) { return KEYISH.test(one) || one.indexOf("sk-ant-") >= 0; }) || (words.length > 0 && words[0].indexOf("re_") === 0 && size(words[0]) > 20);
  return asked;
}

/* phone: what the program can see. script(name) gives { path, name, missing } */
function whyNot(asked, phone) {
  if (asked.leak) return ["Stopped: that has the key itself in it. Give its name only, such as ANTHROPIC_API_KEY.", "a-Shell saves the commands you type, so replace that key with a new one."];
  if (["", "--test", "--check"].indexOf(asked.mode) < 0) return [];
  var name = asked.words[0] || "";
  if (name && !/^[A-Za-z_][A-Za-z0-9_]*$/.test(name)) return ["Stopped: start with the key's name, such as ANTHROPIC_API_KEY."];
  if (asked.mode) return [];
  var script = phone.script(asked.words[1]);
  if (script.missing) return ["Stopped: there is no file at " + script.path];
  if (script.name === "claudekey.py" && asked.words.length === 2) return ["Stopped: claudekey.py with nothing after it saves the key on this phone.", "If you want that, run:  python3 claudekey.py", "If not, add a command after it, such as:  claudekey.py test"];
  if (script.name === "claudekey.py" && phone.savedKey) return ["Stopped: claudekey.py has a key saved on this phone, and uses that one instead.", "Run it without oprun. To test the key you copied:  oprun.py --test ANTHROPIC_API_KEY"];
  return [];
}

/* The program itself. It hands out one step at a time and waits for the answer:
   say (a line), ask (a question to the person), paste, copy, wipe, claude (ask the key's company), open (the page), run (the script). */
function* wipeScreen() {
  yield { wipe: true };
  yield { say: "The screen was cleared so that no typed key is saved with it." };
  yield { say: "If you can still see a key, type  clear  before you leave a-Shell." };
}

function* fromTyping(name) {
  var typed = yield { ask: "Paste " + (name || "the key") + " here, then press return: " };
  if (typed !== null) typed = strip(typed);
  if (typed) yield* wipeScreen();
  var problem = problemWith(name, typed || "");
  if (!problem) return typed;
  yield { say: "Not used: " + problem + "." };
  return null;
}

function* fromClipboard(name) {
  for (var left = TRIES; left >= 0; left--) {
    var value = yield { paste: true };
    if (value !== null) value = strip(value);
    var problem = problemWith(name, value);
    if (problem === null) return value;
    yield { say: "No key yet: " + problem + "." };
    if (value === null) { yield { say: "To paste it by hand, run this again with --paste right after oprun.py." }; return null; }
    if (!left) return null;
    if (left === TRIES) yield { say: "If a-Shell restarts while you are away, just start oprun again." };
    var typed = yield { ask: "Copy " + (name || "the key") + " in 1Password, come back, press return (q to stop): " };
    if (typed !== null) typed = strip(typed);
    if (typed === null || ["q", "quit", "exit"].indexOf(typed.toLowerCase()) >= 0) return null;
    if (size(typed) >= 8) yield* wipeScreen();
    if (typed && (aboutKey(name) || whose(typed)) && problemWith(name, typed) === null) return typed;
    if (typed) yield { say: "Leave that line empty: copy the key, then press return." };
  }
  return null;
}

/* Put text on the clipboard and look whether it is there */
function* swap(text) {
  yield { copy: text };
  var now = yield { paste: true, again: true };
  return now !== null && strip(now) === text;
}

function coded(text) { return encodeURIComponent(text).replace(/[-.~!*'()]/g, function (c) { return "%" + c.charCodeAt(0).toString(16).toUpperCase(); }); }
function marked(version, parts) {
  return ["r", coded(version)].concat(parts.map(function (part) { return (Array.isArray(part) ? part : [part]).map(coded).join(":"); })).join("-");
}
function* tell(asked, phone, parts) {
  if (asked.desk) parts = parts.concat([["at", asked.desk], ["have"].concat(phone.others.map(function (other) { return other[1]; }))]);
  var mark = marked(phone.version, parts);
  if (asked.clip && (yield* swap(CLEARED + " " + mark))) yield { say: "The result is on the clipboard. Go back to the app and tap  Bring in the result." };
  if (asked.desk && !asked.clip) yield { open: DESK + "#" + mark };
  else if (asked.back) yield { open: LENDER + "#" + mark };
}

function* testKey(name, value, asked, phone) {
  var service = aboutKey(name);
  if (!service) {
    yield { say: "oprun can't test " + name + ": it does not know that key's company. Its shape looks fine." };
    yield* tell(asked, phone, ["test", name, "unknown"]);
    return 1;
  }
  if (value.indexOf("cfat_") === 0) {
    yield { say: "Not tested: that is a Cloudflare account token, and testing one needs your account's number too." };
    yield* tell(asked, phone, ["test", name, "unsure"]);
    return 1;
  }
  yield { say: "Asking " + service.company + " ..." };
  var answer = yield { claude: true };   /* [status, body], the status null when there was no answer */
  var word = answer[0] === null ? "offline" : judge(answer[0], answer[1]);
  yield { say: {
    works: "The key works: " + service.company + " accepted it.",
    limited: "The key is real: " + service.company + " knows it, but limits what it may do.",
    blocked: "The key is real, but it is switched off or out of date at " + service.company + ".",
    refused: "The key does not work: " + service.company + " refused it.",
    billing: service.company + " reports a billing problem on that account.",
    busy: "Not tested: " + service.company + " says there were too many requests. Wait a minute, then try again.",
    offline: "Not tested: no usable answer. Check the internet connection, then try again.",
    unsure: "Not tested: " + service.company + " gave an answer oprun can't read (code " + answer[0] + "). Try again in a few minutes."
  }[word] };
  if (word === "works") yield { say: "This does not check how much credit the account has." };
  if (word === "refused" || word === "blocked") yield { say: "Copy the whole key again, or make a new one at " + service.page };
  yield* tell(asked, phone, ["test", name, word]);
  return word === "works" || word === "limited" ? 0 : 1;
}

function padded(text, width) { while (text.length < width) text += " "; return text; }
function* program(argv, phone) {
  var asked = readWords(argv);
  if (asked.mode === "--version") { yield { say: "oprun " + phone.version }; return 0; }
  if (asked.help) { yield { say: phone.help }; return 2; }
  yield { say: "oprun " + phone.version };
  var lines = whyNot(asked, phone);
  if (lines.length) { for (var n = 0; n < lines.length; n++) yield { say: lines[n] }; return 2; }
  if (asked.mode === "--tools") {
    var all = [["oprun", phone.version]].concat(phone.others);
    for (var i = 0; i < all.length; i++) {
      var state = all[i][1].split("-");
      yield { say: "  " + padded(all[i][0], 10) + " " + (state[0] === "none" ? "not here" : state[0] + (state[1] ? "   its installer noted a problem" : "")) };
    }
    yield* tell(asked, phone, ["tools"]);
    return 0;
  }
  if (["", "--test", "--check"].indexOf(asked.mode) < 0) { yield { skip: asked.mode }; return 0; }
  var name = asked.words[0] || "", mode = asked.mode.slice(2);
  var value = asked.byHand ? yield* fromTyping(name) : yield* fromClipboard(name);
  if (value === null) {
    yield { say: "Stopped: no key, so nothing was run." };
    if (mode) yield* tell(asked, phone, [mode, name || "key", "nokey"]);
    return 1;
  }
  if (!(yield* swap(CLEARED))) yield { say: "The clipboard could not be cleared. Copy any other text to replace the key." };
  name = name || whose(value);
  yield { say: name + " looks right: " + value.length + " characters." };
  if (mode === "check") { yield* tell(asked, phone, ["check", name, "looksright"]); return 0; }
  if (mode === "test") return yield* testKey(name, value, asked, phone);
  return yield { run: phone.script(asked.words[1]), words: asked.words.slice(2), key: value };
}

/* ---- words and commands a-Shell can run --------------------------------- */

/* iPhone keyboards write curly quotes and long dashes. Commands need the plain ones. */
function plainTyping(text) {
  return String(text).replace(/[\u201c\u201d\u201e\u2033]/g, '"').replace(/[\u2018\u2019\u201a\u2032]/g, "'").replace(/\u2014/g, "--").replace(/[\u00a0\u202f]/g, " ");
}

/* One line of words the way a person types them, quotes included. Gives { words } or { error }. */
function splitWords(text) {
  var line = plainTyping(text), words = [], word = null, quote = "";
  for (var i = 0; i < line.length; i++) {
    var c = line[i];
    if (quote) { if (c === quote) quote = ""; else word += c; continue; }
    if (c === '"' || (c === "'" && word === null)) { quote = c; if (word === null) word = ""; continue; }
    if (/\s/.test(c)) { if (word !== null) { words.push(word); word = null; } continue; }
    word = (word === null ? "" : word) + c;
  }
  if (quote) return { words: [], error: "One quote mark has no partner. Add the second one, or take the first one out." };
  if (word !== null) words.push(word);
  return { words: words };
}

/* Read in a-Shell's own source: a word that starts with a quote is passed on as it is, up to the closing quote.
   Nothing inside can be escaped, so a word with both kinds of quote cannot be written. */
function quoteWord(word) {
  if (/[\u0000-\u001f\u007f]/.test(word)) return { error: "That has a character a-Shell cannot take." };
  if (/^[A-Za-z0-9_@%+=:,.\/-][A-Za-z0-9_@%+=:,.\/~-]*$/.test(word)) return { text: word };
  if (word.indexOf("\\") >= 0) return { error: "A backslash cannot go in a tag. Rename the file or leave it out." };
  if (!/["$`!]/.test(word)) return { text: '"' + word + '"' };
  if (word.indexOf("'") < 0) return { text: "'" + word + "'" };
  return { error: "a-Shell cannot take an apostrophe together with a double quote, a dollar sign, a backtick or an exclamation mark in one word." };
}

/* Text that is almost certainly somebody's key: the same rule oprun uses */
function looksLikeKey(text) { return /sk-ant-/.test(text) || KEYISH.test(text); }

/* Where a script is: a bare name means Documents, the folder a-Shell opens in. */
function scriptPath(name) {
  var path = strip(plainTyping(name));
  if (!path || /^[~\/]/.test(path)) return path;
  return "~/Documents/" + path.replace(/^(\.\/)+/, "");
}

/* How oprun brings its answer back: it opens the page in the browser, or leaves it on the clipboard for a copy of the
   page on the Home Screen, which a-Shell cannot open. Goes into a command as it is. */
function wayBack(token, clip) { return token ? (clip ? "--clip " : "") + "--desk " + token : ""; }

/* A tag is a short record, never a line of code: { mode, key, script, words, paste }. back is what wayBack() gives.
   Gives { line, parts, lines } or { error, field }. */
function commandFor(tag, back) {
  var parts = [["python3", "Start Python."], [OPRUN, "The oprun file in your Documents folder."]];
  function fail(field, error) { return { error: error, field: field }; }
  if (tag.paste) parts.push(["--paste", "Ask you to paste the key by hand, for when iOS will not share the clipboard."]);
  var key = strip(tag.key || "");
  if (looksLikeKey(key) || /^re_.{18}/.test(key)) return fail("key", "That is a key itself. Take it out: a tag holds only the key's name, such as ANTHROPIC_API_KEY.");
  if (looksLikeKey(tag.script || "") || looksLikeKey(tag.words || "")) return fail(looksLikeKey(tag.script || "") ? "script" : "words", "That is a key itself. Take it out: a tag holds only the key's name, such as ANTHROPIC_API_KEY.");
  if (!key && tag.mode !== "test") return fail("key", "Give the key's name, such as ANTHROPIC_API_KEY.");
  if (key && !/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) return fail("key", "A key's name has only letters, numbers and _, and does not start with a number.");
  if (key && !aboutKey(key) && aboutKey(key.toUpperCase())) return fail("key", "Write it in capital letters: " + key.toUpperCase());
  if (tag.mode === "test" || tag.mode === "check") {
    if (tag.mode === "test" && key && !aboutKey(key)) return fail("key", "oprun does not know whose key that is, so it has nobody to ask. Use Check for it, or leave the name out.");
    parts.push(["--" + tag.mode, tag.mode === "test" ? "Ask the key's company whether it accepts the key. Nothing is sent but the key, so it costs nothing." : "Look at the copied text only, without the internet."]);
    if (back) parts.push([back, back[2] === "c" ? "Leave the result on the clipboard for this page. The code at the end only tells the page which tag you tapped." : "Come back to this page with the result. The code at the end only tells the page which tag you tapped."]);
    if (key) parts.push([key, "The key's name. The key itself never goes in a command."]);
  } else {
    parts.push([key, "The key's name. Your script finds the key under this name. The key itself never goes in a command."]);
    var path = scriptPath(tag.script || "");
    if (!path) return fail("script", "Which script? For example myscript.py.");
    if (/\/$/.test(path)) return fail("script", "That is a folder. Add the script's name.");
    var quoted = quoteWord(path);
    if (path[0] === "~" && !quoted.error) quoted = /^~\/[A-Za-z0-9_@%+=:,.\/-]+$/.test(path) ? { text: path } : quoteWord(path);
    if (quoted.error) return fail("script", quoted.error);
    parts.push([quoted.text, "The script to run."]);
    var split = splitWords(tag.words || "");
    if (split.error) return fail("words", split.error);
    for (var i = 0; i < split.words.length; i++) {
      var word = quoteWord(split.words[i]);
      if (word.error) return fail("words", word.error);
      parts.push([word.text, "Passed on to the script."]);
    }
    if (/(^|\/)claudekey\.py$/.test(path) && !split.words.length) return fail("words", "claudekey.py with nothing after it saves the key. Add what it should do, such as test.");
  }
  var line = parts.map(function (part) { return part[0]; }).join(" ");
  return { line: line, parts: parts, lines: ["cd", line] };
}

/* a-Shell takes one command for each line of the link. encodeURIComponent never makes a link a-Shell cannot decode. */
function shellLink(lines) { return "ashell:" + encodeURIComponent(lines.join("\n")); }

function curlLine(path) { return "curl -fsSL " + HOME + path + " | sh"; }

/* What the Install tag runs. kit: "all" (seven tools), "keys" (oprun and claudekey) or "oprun". Each line is the
   installer of that tool's own page. The last one lets oprun tell this page what is there now. */
function installLines(kit, back, testAfter) {
  var lines = ["cd", curlLine(kit === "all" ? "tackle/install.sh" : "oprun/install.sh")];
  if (kit === "keys") lines.push(curlLine("claudekey/install.sh"));
  if (testAfter || back) lines.push("python3 " + OPRUN + (testAfter ? " --test" : " --tools") + (back ? " " + back : ""));
  return lines;
}

/* The code that ties an answer to the tap that asked for it. Its first letter says which install it was, so the answer
   is also clear in another browser: a page opened from a chat app and Safari do not share what they remember. */
var INSTALLS = { a: "all", k: "keys", o: "oprun" };
function newToken(random, first) {
  var letters = "abcdefghijkmnpqrstuvwxyz23456789", out = first || "x";
  for (var i = 0; i < 8; i++) out += letters[random[i] % letters.length];
  return out;
}

/* ---- what a-Shell sends back ------------------------------------------- */

var PLAIN = /^[0-9]{1,4}(\.[0-9]{1,4}){0,3}$/;
var WORDS = { test: /^(works|limited|blocked|refused|billing|busy|offline|unsure|unknown|nokey)$/, check: /^(looksright|nokey)$/, setup: /^(ready|problem)$/ };
function plainName(text) { return /^[A-Za-z_][A-Za-z0-9_]{0,60}$/.test(text || "") && !looksLikeKey(text); }

/* A script oprun found: [path, the key it wants, "written" when a key stands in it] */
function cleanFile(part) {
  if (!Array.isArray(part) || typeof part[0] !== "string" || size(part[0]) > 200 || !/\.py$/.test(part[0]) || /(^|\/)\.\.(\/|$)/.test(part[0])) return null;
  var key = part[1] || "", file = { path: part[0], key: key, written: part[2] === "written" };
  if (key ? !plainName(key) : false) return null;
  return commandFor({ mode: "run", key: key || CLAUDE, script: part[0], words: "test" }).error ? null : file;
}

/* The part of the address after #, or the same text from the clipboard. Gives null, or what oprun reported.
   Nothing in it is shown before it has passed the rules here. */
function parseSaid(text) {
  var parts;
  try {
    parts = strip(String(text)).replace(CLEARED, "").replace(/^\s*#?/, "").split("-").map(function (part) { return part.split(":").map(decodeURIComponent); });
  } catch (error) { return null; }
  if (parts.length < 5 || parts.length > 60 || parts[0].join(":") !== "r" || parts[1].length !== 1 || !PLAIN.test(parts[1][0])) return null;
  var have = parts.pop(), at = parts.pop(), told = parts.slice(3), said = { token: at[1], oprun: parts[1][0], kind: parts[2].join(":"), others: {} };
  if (have[0] !== "have" || at[0] !== "at" || at.length !== 2 || !/^[a-z0-9]{4,16}$/.test(at[1])) return null;
  /* One word for each other tool. A shorter list comes from an oprun that knew fewer of them, a longer one from one that knows more. */
  for (var i = 0; i < OTHERS.length; i++) {
    var match = /^(none|[0-9]{1,4}(?:\.[0-9]{1,4}){0,3})(-problem)?$/.exec(have[i + 1] || "none");
    if (!match) return null;
    said.others[OTHERS[i]] = { version: match[1] === "none" ? "" : match[1], problem: Boolean(match[2]) };
  }
  if (said.kind === "tools") return told.length ? null : said;
  if (said.kind === "find" || said.kind === "save") {
    if (said.kind === "save" && told.length !== 1) return null;
    said.files = told.map(cleanFile).filter(Boolean);
    return said.kind === "save" && !said.files.length ? null : said;
  }
  if (!has(WORDS, said.kind)) return null;
  var words = told.map(function (part) { return part.join(":"); }), word = words.pop() || "";
  if (!WORDS[said.kind].test(word) || words.length !== (said.kind === "setup" ? 0 : 1)) return null;
  said.word = word;
  if (said.kind !== "setup") {
    if (!plainName(words[0])) return null;
    said.key = word === "nokey" && words[0] === "key" ? "" : words[0];
  }
  return said;
}

/* The same answer as text again, for what the page keeps */
function sayAgain(said) {
  var told = said.kind === "find" || said.kind === "save" ? (said.files || []).map(function (file) { return [file.path, file.key].concat(file.written ? "written" : []); })
    : said.kind === "tools" ? [] : said.kind === "setup" ? [said.word] : [said.key || "key", said.word];
  return marked(said.oprun, [said.kind].concat(told, [["at", said.token || "none"], ["have"].concat(OTHERS.map(function (name) {
    var other = (said.others || {})[name] || {};
    return (other.version || "none") + (other.problem ? "-problem" : "");
  }))]));
}

/* -1, 0 or 1, comparing 1.10 and 1.9 as numbers */
function compareVersions(a, b) {
  var x = String(a).split("."), y = String(b).split(".");
  for (var i = 0; i < Math.max(x.length, y.length); i++) {
    var d = (parseInt(x[i], 10) || 0) - (parseInt(y[i], 10) || 0);
    if (d) return d < 0 ? -1 : 1;
  }
  return 0;
}

/* The versions this site offers right now, read from its own small files. Whatever is not a plain version number is left out. */
function versionsFrom(tools, plus, keeper, lender) {
  var out = {};
  function take(name, value) { if (typeof value === "string" && PLAIN.test(value)) out[name] = value; }
  take("oprun", lender && lender.version);
  take("ictrl-ocr", tools && tools["ictrl-ocr"] && tools["ictrl-ocr"].version);
  take("OCR Plus", plus && plus.version);
  take("claudekey", (/^echo "Downloading claudekey ([0-9.]+) \.\.\."$/m.exec(String(keeper || "")) || [])[1]);
  return out;
}

/* ---- saved tags --------------------------------------------------------- */

/* New colors go at the end: a saved link holds only their place in this list. */
var COLORS = ["red", "mustard", "teal", "ink", "rose", "bone", "olive", "brown"];
function cut(text, length) { return Array.from(String(text === undefined || text === null ? "" : text).replace(/[\u0000-\u001f\u007f]+/g, " ")).slice(0, length).join(""); }

/* Whatever came out of storage, a link or a file: a tag that is safe to show and use, or null. */
function cleanTag(raw) {
  if (!raw || typeof raw !== "object") return null;
  var tag = {
    id: /^[a-z0-9]{4,16}$/.test(raw.id) ? String(raw.id) : "", name: strip(cut(raw.name, 24)) || "Untitled",
    color: COLORS.indexOf(raw.color) >= 0 ? raw.color : "red", mode: raw.mode
  };
  if (raw.mode === "line") {
    var item = libraryItem(raw.line);
    if (!item) return null;
    tag.line = item.id;
    if (item.blanks) {
      tag.fill = {};
      Object.keys(item.blanks).forEach(function (name) { tag.fill[name] = strip(cut(raw.fill && typeof raw.fill === "object" && has(raw.fill, name) ? raw.fill[name] : item.blanks[name].start, 120)); });
    }
    return libraryLine(item, tag.fill).error ? null : tag;
  }
  if (["test", "check", "run"].indexOf(raw.mode) < 0) return null;
  tag.key = strip(cut(raw.key, 80));
  tag.script = raw.mode === "run" ? strip(cut(raw.script, 200)) : "";
  tag.words = raw.mode === "run" ? strip(cut(raw.words, 400)) : "";
  tag.paste = raw.paste === true;
  return commandFor(tag).error ? null : tag;
}

function cleanTags(raw) {
  var seen = {}, out = [];
  (Array.isArray(raw) ? raw : []).slice(0, 60).forEach(function (one, at) {
    var tag = cleanTag(one);
    if (!tag) return;
    if (!tag.id || has(seen, tag.id)) tag.id = "tag" + at + "x" + out.length;
    seen[tag.id] = true;
    out.push(tag);
  });
  return out;
}

/* A link that holds the tags, for a bookmark or a note. Safari can clear a page's storage after a week without a visit. */
function packTags(tags) {
  var small = tags.map(function (tag) {
    return tag.mode === "line" ? [tag.name, COLORS.indexOf(tag.color), "l", tag.line, tag.fill || 0] : [tag.name, COLORS.indexOf(tag.color), tag.mode[0], tag.key, tag.script, tag.words, tag.paste ? 1 : 0];
  });
  var bytes = unescape(encodeURIComponent(JSON.stringify([1, small])));
  return btoa(bytes).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function unpackTags(text) {
  try {
    var data = JSON.parse(decodeURIComponent(escape(atob(String(text).replace(/-/g, "+").replace(/_/g, "/")))));
    if (!Array.isArray(data) || data[0] !== 1) return null;
    var modes = { t: "test", c: "check", r: "run", l: "line" };
    return cleanTags(data[1].map(function (part) {
      return { name: part[0], color: COLORS[part[1]], mode: modes[part[2]], line: part[3], fill: part[4], key: part[3], script: part[4], words: part[5], paste: part[6] === 1 };
    }));
  } catch (error) { return null; }
}

/* ---- reading what a-Shell said ------------------------------------------ */

function coverKeys(text) {
  var found = 0, covered = String(text).replace(EVERY_KEY, function () { found++; return "[key covered]"; });
  return { text: covered, found: found };
}

/* messages: [{ id, re, kind, ... }]. Gives the entries found, in the order they were printed, and the one that matters most. */
function diagnose(text, messages) {
  var lines = plainPaste(text).split("\n"), hits = [], seen = {};
  lines.forEach(function (line, at) {
    messages.some(function (message) { /* the first entry that fits a line is the one for it */
      var match = message.re.exec(line);
      if (!match) return false;
      if (has(seen, message.id)) { seen[message.id].line = at; seen[message.id].match = match; }
      else hits.push(seen[message.id] = { message: message, line: at, match: match });
      return true;
    });
  });
  hits.sort(function (a, b) { return a.line - b.line; });
  var rank = { info: 0, warn: 1, good: 2, stop: 3 }, main = null;
  hits.forEach(function (hit) { if (!main || rank[hit.message.kind] >= rank[main.message.kind]) main = hit; });
  /* something that went well after a problem means the problem was dealt with */
  if (main && main.message.kind === "stop") {
    hits.forEach(function (hit) { if (hit.message.kind === "good" && hit.line > main.line && main.message.kind === "stop") main = hit; });
  }
  return { hits: hits, main: main, lines: lines };
}

/* Copied text with a-Shell's prompt, line ends and invisible characters taken off */
function plainPaste(text) {
  return String(text).replace(/\r\n?/g, "\n").replace(/\u001b\[[0-9;?]*[A-Za-z]/g, "").replace(/[\u200b\u200e\u200f\u2060\ufeff]/g, "").replace(/\u00a0/g, " ")
    .split("\n").map(function (line) { return line.replace(/^\s*\[[^\]]*\]\$ ?/, "").replace(/\s+$/, ""); }).join("\n");
}

/* ---- commands from the library ------------------------------------------ */

function libraryItem(id) {
  for (var g = 0; g < LIBRARY.length; g++) {
    for (var i = 0; i < LIBRARY[g].items.length; i++) if (LIBRARY[g].items[i].id === id) return LIBRARY[g].items[i];
  }
  return null;
}

/* Put what was typed into the blanks. Gives { line } or { error, field } */
function libraryLine(item, fill) {
  var problem = null, line = item.line.replace(/\{(\w+)\}/g, function (all, name) {
    var blank = item.blanks[name], text = strip(plainTyping(fill && has(fill, name) ? fill[name] : blank.start));
    if (problem) return "";
    if (!text) problem = { error: blank.label + " is empty.", field: name };
    else if (blank.kind === "number" && !/^[1-9][0-9]{0,5}$/.test(text)) problem = { error: "Type a whole number.", field: name };
    else if (text[0] === "-") problem = { error: "That starts with a hyphen, so it would be read as an option.", field: name };
    else if (blank.kind === "script" && (!/^[A-Za-z0-9_][A-Za-z0-9_. -]*\.py$/.test(text) || text === "oprun.py")) problem = { error: "Give a name such as myscript.py, with only letters, numbers, spaces, dots, _ and - in it.", field: name };
    else if (blank.kind === "key" && !aboutKey(text)) problem = { error: aboutKey(text.toUpperCase()) ? "Write it in capital letters: " + text.toUpperCase() : "oprun does not know that name, so it has nobody to ask.", field: name };
    else if (looksLikeKey(text)) problem = { error: "That is a key itself. Take it out.", field: name };
    if (problem) return "";
    var quoted = quoteWord(text);
    if (quoted.error) { problem = { error: quoted.error, field: name }; return ""; }
    return quoted.text;
  });
  return problem || { line: line };
}

/* Ask oprun to come back to the page, where it can */
function withBack(line, back) {
  if (!back) return line;
  return line.replace(/^(python3 ~\/Documents\/oprun\.py(?: --paste)? --(?:test|check|tools|find|save))(?= |$)/, "$1 " + back);
}

/* The lines a tag runs, whatever kind it is. Gives { lines, line } or { error } */
function tagLines(tag, back) {
  if (tag.mode !== "line") return commandFor(tag, back);
  var item = libraryItem(tag.line), filled = item ? libraryLine(item, tag.fill) : { error: "This command is not on the page any more." };
  if (filled.error) return filled;
  if (isInstall(tag)) return { line: filled.line, lines: installLines("all", back, false) };
  return { line: filled.line, lines: ["cd"].concat(item.first || [], withBack(filled.line, back)) };
}
function isInstall(tag) { return tag.mode === "line" && tag.line === "op-all"; }
function comesBack(line) { return line === curlLine("tackle/install.sh") || withBack(line, "x") !== line; }

/* ---- everything the page remembers, made safe before it is used ---------- */

var FIRST_TAGS = [
  { id: "first1", name: "Test my key", color: "red", mode: "test", key: "" },
  { id: "first2", name: "Ask Claude", color: "mustard", mode: "line", line: "op-ask" },
  { id: "first3", name: "What is installed?", color: "teal", mode: "line", line: "op-tools" }
];

function one(value, allowed, otherwise) { return allowed.indexOf(value) >= 0 ? value : otherwise; }
function when(value) { return typeof value === "number" && isFinite(value) && value > 0 && value < 8e15 ? value : 0; }

function cleanSaid(raw) {
  if (!raw || typeof raw !== "object") return null;
  if (raw.kind === "own") return { kind: "own" };
  try { return parseSaid(sayAgain(raw)); } catch (error) { return null; }   /* not even the right shape */
}

function cleanCare(raw) {
  if (!raw || typeof raw !== "object") return null;
  var entry = { name: strip(cut(raw.name, 60)), made: /^\d{4}-\d\d-\d\d$/.test(raw.made) && !isNaN(Date.parse(raw.made)) ? raw.made : "", days: one(raw.days, [30, 90, 180, 365], 90), where: strip(cut(raw.where, 80)) };
  return entry.name && entry.made && !looksLikeKey(entry.name + " " + entry.where) ? entry : null;
}

function cleanState(raw) {
  raw = raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {};
  var pending = raw.pending && typeof raw.pending === "object" ? raw.pending : null;
  return {
    v: 1, night: one(raw.night, ["auto", "on", "off"], "auto"), size: one(raw.size, ["normal", "big", "huge"], "normal"),
    kit: one(raw.kit, ["all", "keys", "oprun"], "all"), after: raw.after === true, back: raw.back !== false,
    tags: Array.isArray(raw.tags) ? cleanTags(raw.tags) : cleanTags(FIRST_TAGS),
    pending: pending && /^[a-z0-9]{4,16}$/.test(pending.token) && when(pending.at) ? { token: pending.token, at: pending.at, what: one(pending.what, ["install", "test", "check", "run", "line"], "line"), label: strip(cut(pending.label, 60)) || "a command", tab: /^[a-z]{2,12}$/.test(pending.tab) ? pending.tab : "desk", back: pending.back === true } : null,
    log: (Array.isArray(raw.log) ? raw.log : []).slice(0, 30).map(function (entry) {
      var said = entry && cleanSaid(entry.said);
      return said && when(entry.at) ? { at: entry.at, label: strip(cut(entry.label, 60)), said: said } : null;
    }).filter(Boolean),
    fresh: raw.fresh === true, care: (Array.isArray(raw.care) ? raw.care : []).slice(0, 40).map(cleanCare).filter(Boolean),
    seen: cleanSaid(raw.seen && Object.assign({}, raw.seen, { kind: "tools" })), build: cut(raw.build, 20),
    scripts: (Array.isArray(raw.scripts) ? raw.scripts : []).slice(0, 12).map(function (file) { return file ? cleanFile([file.path, file.key, file.written ? "written" : ""]) : null; }).filter(Boolean)
  };
}

/* What the page knows about the tools on this iPhone, after one more answer. Every answer tells about all of them. */
function learn(seen, said) { return said && said.oprun ? { token: said.token, kind: "tools", oprun: said.oprun, others: said.others } : seen; }
/* And about your scripts, after a look for them or a new one */
function learnScripts(old, said) {
  if (said.kind === "find") return said.files;
  if (said.kind !== "save") return old;
  return said.files.concat(old.filter(function (file) { return file.path !== said.files[0].path; })).slice(0, 12);
}

/* ---- small things -------------------------------------------------------- */

function daysLeft(entry, today) {
  return Math.round((Date.parse(entry.made + "T00:00:00Z") + entry.days * 864e5 - Date.parse(today + "T00:00:00Z")) / 864e5);
}

/* A calendar file with one all-day reminder. Lines are cut at 75 bytes, as calendars expect. */
function calendarFile(entry, stamp) {
  function escapeText(text) { return text.replace(/\\/g, "\\\\").replace(/\n/g, "\\n").replace(/[,;]/g, "\\$&"); }
  function fold(line) {
    var out = "", size = 0;
    Array.from(line).forEach(function (c) {
      var bytes = unescape(encodeURIComponent(c)).length;
      if (size + bytes > 73) { out += "\r\n "; size = 1; }
      out += c; size += bytes;
    });
    return out;
  }
  function day(time) { return new Date(time).toISOString().slice(0, 10).replace(/-/g, ""); }
  var due = Date.parse(entry.made + "T00:00:00Z") + entry.days * 864e5;
  return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Key Desk//EN", "BEGIN:VEVENT", "UID:" + stamp.replace(/\W/g, "") + "-" + day(due) + "@key-desk",
    "DTSTAMP:" + stamp.replace(/[-:]|\.\d+/g, ""), "DTSTART;VALUE=DATE:" + day(due), "DTEND;VALUE=DATE:" + day(due + 864e5),
    "SUMMARY:" + escapeText("Replace the key: " + entry.name), "DESCRIPTION:" + escapeText("Make a new key, save it in 1Password over the old one, test it, then delete the old one.\n" + DESK + "#care"),
    "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + escapeText("Replace the key: " + entry.name), "TRIGGER:PT9H", "END:VALARM", "END:VEVENT", "END:VCALENDAR", ""].map(fold).join("\r\n");
}

/* Find words anywhere on the page. Every word has to be there; capitals and accents do not matter. */
function plainWords(text) { return String(text).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[\u2018\u2019]/g, "'"); }
function matcher(query) {
  var words = plainWords(query).split(/\s+/).filter(Boolean);
  return function (text) { var plain = plainWords(text); return words.every(function (word) { return plain.indexOf(word) >= 0; }); };
}
