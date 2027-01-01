/* app.js: what you see and tap. Everything is built from the words in content.js with the logic in core.js.
   Text only ever goes in as text, never as HTML. */

var STORE = SHELL_STORE;
var MEMORY = "keydesk", DRAFT = "keydesk-draft";
var KITS = {
  all: { name: "Everything", label: "Install everything", about: "All seven tools: oprun, claudekey, ictrl-ocr, OCR Plus, Reply Desk, siri_find and Deal Desk. Each one is tested on your iPhone.", tools: OTHERS },
  keys: { name: "Key tools", label: "Install the key tools", about: "oprun, which lends a key, and claudekey, which keeps one.", tools: ["claudekey"] },
  oprun: { name: "Just oprun", label: "Install oprun", about: "One small file and nothing else.", tools: [] }
};

/* The newest version of each tool this page knows of. lookForUpdate() brings in what the site says today. */
var LATEST = { oprun: FACTS.version, claudekey: FACTS.claudekey, "ictrl-ocr": FACTS.ictrl, "OCR Plus": FACTS.ocrplus, "Reply Desk": FACTS.desk, siri_find: FACTS.siri, "Deal Desk": FACTS.deals };

/* ---- making things ------------------------------------------------------ */

function $(id) { return document.getElementById(id); }
function exact(text) { return document.createTextNode(text); }   /* a-Shell's own words and commands: not a letter changed */
function nice(text) { return String(text).replace(/'/g, "\u2019"); }
function put(node, parts) {
  parts.forEach(function (part) {
    if (Array.isArray(part)) put(node, part);
    else if (part === null || part === undefined || part === false) return;
    else if (typeof part === "object") node.appendChild(part);
    else if (node.tagName === "TEXTAREA" || node.tagName === "CODE") node.appendChild(exact(part));
    else if (node.tagName === "OPTION") node.appendChild(exact(nice(part)));
    else nice(part).split(/(a-Shell|ictrl-ocr)/).forEach(function (text, at) { /* never broken at their hyphen */
      if (text) node.appendChild(at % 2 ? el("span", { "class": "nowrap" }, exact(text)) : exact(text));
    });
  });
  return node;
}
function dress(node, about, parts) {
  Object.keys(about || {}).forEach(function (name) {
    var value = about[name];
    if (value === null || value === undefined || value === false) return;
    if (typeof value === "function") node.addEventListener(name, value);
    else if (name === "value" || name === "checked" || name === "disabled" || name === "open") node[name] = value;
    else node.setAttribute(name, value === true ? "" : value);
  });
  return put(node, parts);
}
function el(kind, about) { return dress(document.createElement(kind), about, [].slice.call(arguments, 2)); }
function svg(kind, about) { return dress(document.createElementNS("http://www.w3.org/2000/svg", kind), about, [].slice.call(arguments, 2)); }
function icon(name) { return svg("svg", { "class": "i", "aria-hidden": "true" }, svg("use", { href: "#i-" + name })); }
/* `Backquotes` around a command, as in the words in content.js, make it look like one. */
function rich(text) {
  return String(text).split("`").map(function (part, at) { return at % 2 ? el("code", { translate: "no" }, part) : part; });
}
function button(name, act, about, mark) { return el("button", Object.assign({ type: "button", "class": "btn", click: act }, about || {}), mark ? icon(mark) : null, el("span", null, name)); }
function link(name, href, about, mark) {
  var out = /^https:/.test(href);
  return el("a", Object.assign({ href: href, "class": "btn quiet", rel: out ? "noopener" : null }, about || {}), el("span", null, name), mark ? icon(mark) : out ? icon("out") : null);
}
function title(level, text) { return el("h" + level, null, text); }
function steps(list, about) { return el("ol", about || { "class": "steps" }, list.map(function (one) { return el("li", null, el("div", null, Array.isArray(one) ? one : el("p", null, rich(one)))); })); }
function todo(list) { return list.length ? el("ul", { "class": "do" }, list.map(function (one) { return el("li", null, rich(one)); })) : null; }
function fold(name, inside, about) { return el("details", about || null, el("summary", null, typeof name === "string" ? el("span", null, name) : name), el("div", { "class": "in" }, inside)); }
function hidden(text) { return el("span", { "class": "vh" }, text); }

/* A key tag is a diamond with soft corners. r says how much of each side the corner takes. */
function diamond(x, y, w, h, r) {
  var points = [[x, y - h], [x + w, y], [x, y + h], [x - w, y]], path = "";
  points.forEach(function (point, at) {
    function toward(other) { return (point[0] + (other[0] - point[0]) * r).toFixed(1) + " " + (point[1] + (other[1] - point[1]) * r).toFixed(1); }
    path += (at ? "L" : "M") + toward(points[(at + 3) % 4]) + "Q" + point[0] + " " + point[1] + " " + toward(points[(at + 1) % 4]);
  });
  return path + "Z";
}

/* A tool's color, as a small mark next to its name. It is not a tag, so nothing opens. */
function gem(color, extra) { return svg("svg", { "class": "gem " + color + (extra ? " " + extra : ""), viewBox: "0 0 160 150", "aria-hidden": "true" }, svg("path", { d: diamond(80, 75, 76, 72, 0.17), fill: "url(#g-" + color + ")" })); }
function toolNamed(name) { return TOOLS.filter(function (one) { return one.name === name; })[0]; }
function colorOf(from) { var tool = toolNamed(from); return tool ? tool.color : "bone"; }

/* The ring goes through a real hole: one half of it runs behind the tag, the other in front. */
function ring(x, y, r, thick) { return { cx: x, cy: y, r: r, fill: "none", stroke: "url(#g-steel)", "stroke-width": thick }; }
function hole(x, y, r) { return "M" + (x - r) + " " + y + "a" + r + " " + r + " 0 1 0 " + 2 * r + " 0a" + r + " " + r + " 0 1 0 " + -2 * r + " 0z"; }

function hookTag(color) {
  return svg("svg", { "class": "shape", viewBox: "0 0 160 172", "aria-hidden": "true" },
    svg("circle", ring(80, 25, 16.5, 3.4)),
    svg("path", { d: diamond(80, 95, 78, 75, 0.17) + hole(80, 42, 7), fill: "url(#g-" + color + ")", "fill-rule": "evenodd" }),
    svg("path", { "class": "edge", d: diamond(80, 95, 68, 65.5, 0.16) }),
    svg("circle", { "class": "rim", cx: 80, cy: 42, r: 7 }),
    svg("path", { d: "M80 41.5A16.5 16.5 0 0 0 96.5 25", fill: "none", stroke: "url(#g-steel)", "stroke-width": 3.4 }),
    svg("circle", { cx: 80, cy: 9, r: 5.2, fill: "url(#g-brass)" }));
}

/* The big one, with its key */
function bigShape(color) {
  return svg("svg", { "class": "shape", viewBox: "0 0 400 452", "aria-hidden": "true" },
    svg("g", { transform: "translate(203 66) rotate(-71)" },
      svg("path", { fill: "url(#g-steel)", "fill-rule": "evenodd", d: "M0-8a37 37 0 0 1 13.500 71.500V176l-7 9H-1l-12-11v-9l8-7-8-7v-9l8-7-8-7v-9l5-4V64.500A37 37 0 0 1 0-8zM0 6a12 12 0 1 0 0 24 12 12 0 0 0 0-24z" }),
      svg("path", { d: "M5 74v98", fill: "none", stroke: "rgba(20,40,46,.28)", "stroke-width": 3 })),
    svg("circle", ring(200, 58, 45, 7.5)),
    svg("path", { d: diamond(200, 262, 197, 187, 0.13) + hole(200, 107, 15.5), fill: "url(#g-" + color + ")", "fill-rule": "evenodd" }),
    svg("path", { "class": "edge", d: diamond(200, 262, 177, 168, 0.125) }),
    svg("circle", { "class": "rim", cx: 200, cy: 107, r: 15.5 }),
    svg("path", { d: "M200 103A45 45 0 0 0 245 58", fill: "none", stroke: "url(#g-steel)", "stroke-width": 7.5 }),
    svg("circle", { cx: 200, cy: 13, r: 11, fill: "url(#g-brass)" }), svg("circle", { cx: 197, cy: 10, r: 3.2, fill: "rgba(255,255,255,.75)" }));
}

/* ---- what the page remembers -------------------------------------------- */

var state, remembers = true;
function load() {
  var kept;
  try { kept = localStorage.getItem(MEMORY); } catch (error) { remembers = false; return null; }
  try { return cleanState(JSON.parse(kept)); } catch (error) { return cleanState(null); }   /* damaged: start afresh */
}
function change(edit) {
  if (remembers) state = load() || state;
  edit(state);
  try { localStorage.setItem(MEMORY, JSON.stringify(state)); } catch (error) { remembers = false; }
  dressPage();
}
function token(first) {
  var random = new Uint8Array(8);
  try { crypto.getRandomValues(random); } catch (error) { for (var i = 0; i < 8; i++) random[i] = Math.random() * 256; }
  return newToken(random, first);
}

/* ---- small answers: the toast, the question box, copying ----------------- */

var toastTimer = 0;
function toast(text, name, act) {
  var box = $("toast");
  clearTimeout(toastTimer);
  box.textContent = "";
  put(box, [el("span", null, text), name ? el("button", { type: "button", click: function () { quiet(); act(); } }, name) : null]);
  box.classList.add("up");
  toastTimer = setTimeout(quiet, name ? 9000 : 4200);
}
function quiet() { clearTimeout(toastTimer); $("toast").classList.remove("up"); }

/* inside: what to show. Gives the box back. Buttons in it close it with shut(). The box itself gets the focus, or what is marked in it. */
function openBox(name, inside, marked) {
  var from = document.activeElement;
  var box = el("dialog", { "class": "box", "aria-label": name, tabindex: "-1" }, el("div", { "class": "boxin" }, title(2, name), inside));
  box.shut = function () { if (box.open) box.close(); };
  box.addEventListener("click", function (event) { if (event.target === box) box.shut(); });
  box.addEventListener("close", function () { box.remove(); if (from && from.isConnected) from.focus({ preventScroll: true }); });
  document.body.appendChild(box);
  box.showModal();
  if (!marked) box.focus();
  return box;
}
function ask(name, text, yes, act, danger) {
  var box = openBox(name, [
    el("div", null, text),
    el("div", { "class": "row" },
      button(yes, function () { box.shut(); act(); }, { "class": "btn " + (danger ? "danger" : "main") }),
      button("Leave it", function () { box.shut(); }, { "class": "btn quiet", autofocus: true }))
  ], true);
}

function copy(text, done) {
  function told() { toast(done || "Copied"); }
  function byHand() {
    var box = openBox("Copy it by hand", [el("p", null, "This browser does not let the page copy. Touch and hold the text, tap Select All, then Copy."), el("textarea", { readonly: true, "class": "mono", "aria-label": "Text to copy" }, text), el("div", { "class": "row" }, button("Done", function () { box.shut(); }))]);
  }
  function oldWay() {
    var area = el("textarea", { readonly: true, "class": "vh", "aria-hidden": "true" }), went = false;
    area.value = text;
    document.body.appendChild(area);
    area.select();
    try { went = document.execCommand("copy"); } catch (error) { went = false; }
    area.remove();
    if (went) told(); else byHand();
  }
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(told, oldWay); else oldWay();
}
function copyButton(text, name, about) { return button(name || "Copy", function () { copy(typeof text === "function" ? text() : text, "Copied. Paste it into a-Shell."); }, about || { "class": "btn quiet tight" }, "copy"); }
function commandBox(line) { return el("code", { "class": "cmd", translate: "no" }, line); }

function when_(time) {
  var minutes = Math.round((Date.now() - time) / 6e4);
  if (minutes < 1) return "just now";
  if (minutes < 60) return minutes + (minutes === 1 ? " minute ago" : " minutes ago");
  var sameDay = new Date(time).toDateString() === new Date().toDateString();
  return new Intl.DateTimeFormat(undefined, sameDay ? { hour: "numeric", minute: "2-digit" } : { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(time);
}
function day_(text) { return new Intl.DateTimeFormat(undefined, { year: "numeric", month: "long", day: "numeric", timeZone: "UTC" }).format(Date.parse(text + "T00:00:00Z")); }
function today() { var now = new Date(); return now.getFullYear() + "-" + ("0" + (now.getMonth() + 1)).slice(-2) + "-" + ("0" + now.getDate()).slice(-2); }

/* ---- opening a-Shell ---------------------------------------------------- */

var IPHONE = /iPhone|iPod|iPad/.test(navigator.userAgent) || (/Mac/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
var INSIDE = IPHONE && !/Safari\//.test(navigator.userAgent) && !navigator.standalone;   /* a browser inside another app */
var ALONE = navigator.standalone === true || (window.matchMedia && matchMedia("(display-mode: standalone)").matches);
var opening = 0, redraw = 0;

/* Turns a link into a tag. about: { what, label(), lines(back), back(), first() }. The link is made fresh at each tap,
   with a new code for the answer, and is right before the first tap too. */
function aim(node, about) {
  function make() { var code = about.back() ? token(about.first && about.first()) : ""; node.href = shellLink(about.lines(wayBack(code, ALONE))); return code; }
  make();
  node.addEventListener("click", function () {
    var code = make();
    change(function (now) {
      now.fresh = false;
      now.pending = code ? { token: code, at: Date.now(), what: about.what, label: about.label(), tab: here.page, back: true } : null;
    });
    clearTimeout(opening);
    opening = setTimeout(function () {
      if (document.visibilityState === "visible") toast("Did a-Shell not open?", "What to do", nothingOpened);
    }, 4000);
    clearTimeout(redraw);
    if (here.page === "desk") redraw = setTimeout(function () { if (here.page === "desk") refresh(); }, 700);   /* shows that it waits */
  });
  node.appendChild(hidden(" (opens a-Shell)"));
  return node;
}

function nothingOpened() {
  var box = openBox("If a-Shell did not open", [
    el("ul", { "class": "list" },
      el("li", null, el("div", { "class": "stack" }, el("b", null, "It is not on this iPhone yet"), el("p", null, "a-Shell is free on the App Store. Get it, open it once, then tap the tag again."), link("Get a-Shell", STORE, { "class": "btn main tight" }))),
      el("li", null, el("div", { "class": "stack" }, el("b", null, "This page is open inside another app"), el("p", null, "Messages, mail and chat apps often block such links. Open the page in Safari."), button("Copy the address", function () { copy(DESK, "Copied. Paste it into Safari."); }, { "class": "btn quiet tight" }))),
      el("li", null, el("div", { "class": "stack" }, el("b", null, "iPhone asked first and it was canceled"), el("p", null, "Tap the tag again, then tap Open."))),
      el("li", null, el("div", { "class": "stack" }, el("b", null, "a-Shell opened and nothing ran"), el("p", null, "An earlier command may still be waiting there. Type q and press return.")))),
    el("div", { "class": "row" }, button("Close", function () { box.shut(); }))
  ]);
}

function installAbout(kit) {
  function chosen() { return kit || state.kit; }
  return { what: "install", label: function () { return KITS[chosen()].label; }, first: function () { return Object.keys(INSTALLS).filter(function (letter) { return INSTALLS[letter] === chosen(); })[0]; }, back: function () { return state.back; }, lines: function (back) { return installLines(chosen(), back, state.after); } };
}
function tagAbout(tag) {
  if (isInstall(tag)) return Object.assign(installAbout("all"), { lines: function (back) { return tagLines(tag, back).lines; } });
  return {
    what: tag.mode === "line" ? "line" : tag.mode, label: function () { return tag.name; },
    back: function () { return state.back && (tag.mode === "test" || tag.mode === "check" || (tag.mode === "line" && comesBack(tagLines(tag, "").line))); },
    lines: function (back) { return tagLines(tag, back).lines; }
  };
}
var TEST = { id: "test", name: "Test my key", color: "red", mode: "test", key: "" };
function bar(name, about, extra) { return aim(el("a", { "class": "bar" + (extra ? " " + extra : "") }, el("span", null, name)), about); }
function testBar(extra) { return bar("Test my key", tagAbout(TEST), extra); }

/* ---- what a-Shell answered ----------------------------------------------- */

function message(id) { return MESSAGES.filter(function (one) { return one.id === id; })[0]; }
function act(what, extra) {
  if (!what) return null;
  if (what.tag === "test") return testBar(extra);
  if (what.tag === "install") return bar(what.label, installAbout(/everything/.test(what.label) ? "all" : ""), extra);
  if (what.go) return link(what.label, "#" + what.go, null, "right");
  return link(what.label, what.href);
}

function kitOf(label) { return Object.keys(KITS).map(function (id) { return KITS[id]; }).filter(function (one) { return one.label === label; })[0]; }
function listed(names) { return names.length < 2 ? names.join("") : names.slice(0, -1).join(", ") + " and " + names[names.length - 1]; }
var ABOUT_KEY = { works: "Your {c} key works", refused: "{c} refused the key", limited: "Your {c} key is real, with limits", blocked: "Your {c} key is switched off", billing: "{c} reports a billing problem", busy: "{c} had too many requests", unsure: "{c} gave no clear answer", looksright: "The copied text looks like a {c} key" };
function runName(path) { return "Run " + cut(path.split("/").pop().replace(/\.py$/i, "").replace(/[_-]+/g, " "), 20); }

/* One look at an answer: { kind, title, what, todo, act, next } */
function verdict(said, label) {
  var kit = kitOf(label);
  if (said.kind === "own") return { kind: "good", title: "Done, by your word", what: "You marked this one as finished." + (kit ? " Now copy your key in 1Password, then tap Test my key." : ""), todo: [], next: kit ? "test" : "" };
  var bad = OTHERS.filter(function (name) { return said.others[name].problem; }), away = (kit ? kit.tools : []).filter(function (name) { return !said.others[name].version; });
  var trouble = (away.length ? listed(away) + (away.length > 1 ? " were" : " was") + " not found on the iPhone. " : "") + (bad.length ? listed(bad) + (bad.length > 1 ? " are" : " is") + " there, but the installer noted a problem. " : "");
  if (said.kind === "tools" || said.kind === "setup") {
    if (said.word === "problem") return { kind: "stop", title: "oprun found a problem with itself", what: "One of its own checks failed on this iPhone.", todo: ["Look in a-Shell for the line that says PROBLEM.", "Update a-Shell in the App Store, open it once, then tap Install again."], next: "install" };
    if (trouble) {
      return {
        kind: "warn", title: "oprun is in. " + listed(away.concat(bad)) + (away.concat(bad).length > 1 ? " need" : " needs") + " another try", what: trouble + "Everything else is ready to use.",
        todo: ["Tap Install again. If it stops at the same place, copy the text in a-Shell and paste it into Fix it."], next: "install"
      };
    }
    var all = OTHERS.filter(function (name) { return said.others[name].version; }).length;
    return {
      kind: "good", title: kit ? (kit === KITS.all ? "All seven are installed and tested" : kit.tools.length ? "Both key tools are installed" : "oprun is installed") : all === OTHERS.length ? "All seven tools are here" : "oprun " + said.oprun + " is here",
      what: kit ? "Now copy a key in 1Password, then tap Test my key. Or pick any other command." : all === OTHERS.length ? "Each one answered with its version." : all ? "So " + (all === 1 ? "is one other tool." : "are " + all + " other tools.") : "No other tool was found.", todo: [], next: kit ? "test" : all < OTHERS.length ? "install" : ""
    };
  }
  if (said.kind === "find") {
    var keyed = said.files.filter(function (file) { return file.key; }).length, leaks = said.files.filter(function (file) { return file.written; }).length;
    return {
      kind: leaks ? "warn" : "good", title: keyed ? (keyed === 1 ? "One script asks for a key" : keyed + " scripts ask for a key") : "No script here asks for a key yet",
      what: leaks ? "Careful: a key is written in " + (leaks === 1 ? "one of them" : leaks + " of them") + ". Take it out and replace that key." : keyed ? "Make a tag for one, and it runs with a tap and the key you copied." : "Copy one in your Claude chat, then use Save copied code as a script.",
      todo: [], act: leaks ? { go: "care", label: "What to do about a leaked key" } : keyed ? null : { go: "commands/op-save", label: "Save copied code" }, next: ""
    };
  }
  if (said.kind === "save") {
    var file = said.files[0];
    return { kind: "good", title: file.path + " is saved", what: file.key ? "It asks for " + file.key + ". Make a tag for it, and it runs with a tap." : "It does not ask for a key, so it runs without oprun: python3 " + file.path, todo: [], next: "" };
  }
  var words = message(said.word), service = aboutKey(said.key || ""), company = service && service.company, open = words.act;
  if (service && (said.word === "refused" || said.word === "blocked")) open = { href: service.page, label: "Open " + company + "'s key page" };
  if (said.word === "billing" && said.key !== CLAUDE) open = null;
  return {
    kind: words.kind, title: company && has(ABOUT_KEY, said.word) ? ABOUT_KEY[said.word].replace("{c}", company) : words.title, what: words.what + (kit ? trouble ? " " + trouble.trim() : " The install went well too." : ""), todo: words.todo, act: open,
    next: said.word !== "works" && said.word !== "limited" && said.word !== "unknown" ? "test" : kit && trouble ? "install" : ""
  };
}
var SEALS = { good: "check", stop: "cross", warn: "alert", info: "info" };
function seal(kind) { return el("span", { "class": "seal " + kind }, icon(SEALS[kind])); }

function toolRows(said) {
  return el("ul", { "class": "list" }, [["oprun", said.oprun, false]].concat(OTHERS.map(function (name) { return [name, said.others[name].version, said.others[name].problem]; })).map(function (one) {
    return el("li", null, el("div", { "class": "line slim" }, el("b", { "class": "grow", translate: "no" }, one[0]), el("span", { "class": "pill " + (one[2] ? "bad" : one[1] ? "good" : "") }, one[2] ? one[1] + ", look again" : one[1] || "Not here")));
  }));
}

/* Scripts oprun found or saved, each with a way to make it a tag */
function fileRows(files) {
  return el("ul", { "class": "list" }, files.map(function (file) {
    var there = state.tags.some(function (tag) { return tag.mode === "run" && scriptPath(tag.script) === scriptPath(file.path); });
    return el("li", null, el("div", { "class": "line wrap" }, el("div", { "class": "grow" }, el("b", { translate: "no" }, exact(file.path)), el("span", { "class": "soft small" }, file.key ? ["Wants ", el("span", { translate: "no" }, file.key)] : "Asks for no key"), file.written ? el("span", { "class": "err" }, "A key is written in this file.") : null),
      there ? el("span", { "class": "pill good" }, "On your board") : file.key ? button("Make a tag", function () { addTag({ name: runName(file.path), color: COLORS[state.tags.length % COLORS.length], mode: "run", key: file.key, script: file.path }, true); refresh(); }, { "class": "btn quiet tight" }, "plus") : null));
  }));
}

/* For the copy on the Home Screen: a-Shell cannot open it, so the answer comes by way of the clipboard. */
function bringIn() {
  if (!navigator.clipboard || !navigator.clipboard.readText) { toast("The clipboard cannot be read here. Look in a-Shell for the answer."); return; }
  navigator.clipboard.readText().then(function (text) {
    if (hear(text)) { if (here.page === "desk") { refresh(); window.scrollTo(0, 0); } else location.hash = "#desk"; } else toast("There is no answer on the clipboard yet");
  }, function () { toast("iPhone did not share the clipboard. Tap the button again, then tap Paste."); });
}

function slip() {
  var waiting = state.pending, last = state.log[0];
  if (waiting) {
    var late = Date.now() - waiting.at > 9e5;
    return el("section", { "class": "slip", "aria-label": "Waiting for a-Shell" },
      el("div", { "class": "head" }, seal(late ? "warn" : "info"), el("h2", { "class": late ? "" : "dots" }, late ? "No answer to “" + waiting.label + "”" : "Waiting for a-Shell")),
      late ? el("p", null, "It was started " + when_(waiting.at) + ". If a-Shell finished, its answer did not get here.")
        : el("p", null, waiting.what === "install" ? "It gets the tools and tests each one. That takes a few minutes, so keep a-Shell open." : "When iPhone asks, tap Allow Paste."),
      ALONE ? el("p", { "class": "small soft" }, "a-Shell cannot open your Home Screen copy. When it says the result is on the clipboard, come back here and tap the button.") : late ? null : el("p", { "class": "small soft" }, "a-Shell then opens this page again with the answer."),
      ALONE ? button("Bring in the result", bringIn, { "class": "btn main", id: "bring" }) : null,
      el("div", { "class": "row" },
        link("a-Shell shows an error", "#fix", { "class": "btn quiet tight" }, "right"), button("It did not open", nothingOpened, { "class": "btn quiet tight" }),
        button("It worked", function () { change(function (now) { now.log.unshift({ at: Date.now(), label: waiting.label, said: { kind: "own" } }); now.pending = null; now.fresh = true; }); refresh(); }, { "class": "btn quiet tight" })),
      el("button", { type: "button", "class": "iconbtn away", "aria-label": "Stop waiting", click: function () { change(function (now) { now.pending = null; }); refresh(); } }, icon("cross")));
  }
  if (!state.fresh || !last) return null;
  var found = verdict(last.said, last.label);
  return el("section", { "class": "slip", "aria-label": "Answer from a-Shell" },
    el("div", { "class": "head" }, seal(found.kind), title(2, found.title)),
    el("p", null, found.what),
    todo(found.todo),
    last.said.files && last.said.files.length ? fileRows(last.said.files) : null,
    last.said.others && (last.said.kind === "tools" || kitOf(last.label)) ? toolRows(last.said) : null,
    found.next === "test" ? testBar() : found.next === "install" ? bar("Install again", installAbout("all")) : null,
    found.act && !found.act.tag ? act(found.act) : null,
    el("p", { "class": "small soft" }, last.label ? "Answer to “" + last.label + "”, " + when_(last.at) + "." : "This was started in another browser or from your Home Screen copy. Received " + when_(last.at) + "."),
    el("button", { type: "button", "class": "iconbtn away", "aria-label": "Put this away", click: function () { change(function (now) { now.fresh = false; }); refresh(); } }, icon("cross")));
}

/* An address such as #r-3%2E1-test-ANTHROPIC_API_KEY-works-at:k3v9x2mq-have:..., opened by a-Shell, or the same from the clipboard */
function hear(text) {
  var said = parseSaid(text);
  if (!said) return false;
  change(function (now) {
    var mine = now.pending && now.pending.token === said.token, known = now.log.some(function (one) { return one.said.token === said.token; });
    var install = INSTALLS[said.token.charAt(0)];
    if (!known) {
      now.log.unshift({ at: Date.now(), label: mine ? now.pending.label : install ? KITS[install].label : "", said: said });
      now.seen = learn(now.seen, said);
      now.scripts = learnScripts(now.scripts, said);
    }
    if (mine) now.pending = null;
    now.log = now.log.slice(0, 30);
    now.fresh = true;
  });
  return true;
}

/* ---- Desk --------------------------------------------------------------- */

/* The first word on a line of its own, so that the rest stays inside the tag's edge */
function twoLines(name) { var at = name.indexOf(" "); return [name.slice(0, at), el("br"), name.slice(at + 1)]; }
function bigTag(name, small, about) {
  var words = el("span", { "class": "label" }, el("span", { "class": "name" }, twoLines(name)), el("small", null, small));
  return aim(el("a", { "class": "tag bigtag" }, bigShape("red"), words), about);
}

function chooser(changed) {
  var about = el("p", { "class": "small soft", id: "kit-about" }, KITS[state.kit].about);
  function tick(name, note, field) {
    return el("label", { "class": "switch" }, el("input", { type: "checkbox", role: "switch", id: "set-" + field, checked: state[field], change: function (event) { var on = event.target.checked; change(function (now) { now[field] = on; }); changed(); } }), el("span", null, name, el("small", null, note)));
  }
  return el("div", { "class": "choose" },
    el("fieldset", null, el("legend", { "class": "vh" }, "What to install"),
      el("div", { "class": "seg" }, Object.keys(KITS).map(function (id) {
        return el("label", null, el("input", { type: "radio", name: "kit", value: id, checked: state.kit === id, change: function () { change(function (now) { now.kit = id; }); about.textContent = KITS[id].about; changed(); } }), KITS[id].name);
      })), about),
    tick("Test my key right after", "Copy the key in 1Password before you tap.", "after"),
    tick("Come back here when it is done", "a-Shell opens this page again with the result.", "back"));
}

function theLine() {
  return installLines(state.kit, "", false).slice(1).join("\n");
}

function hero() {
  var old = outdated(), behind = old.length > 0, ready = state.seen && !behind;
  var big = ready ? bigTag("Test my key", "Copy it in 1Password first", tagAbout(TEST))
    : bigTag(behind ? "Update everything" : KITS[state.kit].label, behind ? "New: " + (old.length === 1 ? old[0].name + " " + LATEST[old[0].name] : old.length + " tools") : "Opens a-Shell", installAbout(behind ? "all" : ""));
  var line = el("div", null, commandBox(theLine()));
  function changed() {
    if (!ready && !behind) { var name = big.querySelector(".name"); name.replaceChildren(); put(name, twoLines(KITS[state.kit].label)); }
    line.replaceChildren(commandBox(theLine()));
  }
  var byHand = fold("Rather paste a line yourself?", [
    el("p", { "class": "small soft" }, "Open a-Shell, paste this, press return. It does the same."), line, copyButton(theLine)
  ]);
  var again = ready ? fold("Install again, or install more", [chooser(changed), bar("Install", installAbout("")), byHand]) : null;
  return el("div", { "class": "hero" },
    el("div", { "class": "say" }, title(1, "Seven tools, one tap."),
      el("p", { "class": "lead" }, "The front desk for a-Shell on your iPhone. One tap installs the tools, tests each one and brings you back. After that, every command hangs here as a tag.")),
    el("div", { "class": "hang" + (drawn ? "" : " first") }, big),
    el("div", { "class": "choose" },
      INSIDE ? el("p", { "class": "note small" }, el("b", null, "This page is open inside another app. "), "Tags work best from Safari. ", el("button", { type: "button", "class": "asLink", click: function () { copy(DESK, "Copied. Paste it into Safari."); } }, "Copy the address")) : null,
      ready ? again : [chooser(changed),
        el("div", { "class": "row store" }, el("span", null, "No a-Shell yet? It is free."), link("Get a-Shell", STORE, { "class": "btn quiet tight" })), byHand]),
    IPHONE || !FACTS.qr ? null : el("div", { "class": "qr" }, svg("svg", { viewBox: "0 0 " + FACTS.qr.size + " " + FACTS.qr.size, role: "img", "aria-label": "QR code with the address of this page" }, svg("path", { d: FACTS.qr.path })), el("p", null, el("b", null, "On a computer?"), el("br"), "Point your iPhone’s camera here. The tags work there.")));
}

function deskSteps() {
  return el("section", null, title(2, "How it goes"), steps([
    [el("p", null, el("b", null, "Tap the red tag.")), el("p", { "class": "soft" }, "a-Shell opens, gets the tools, tests each one and brings you back. It takes a few minutes, once.")],
    [el("p", null, el("b", null, "Pick what you need.")), el("p", { "class": "soft" }, "Read a picture, see who waits for an answer, find a deal: ", el("a", { href: "#tools" }, "each tool has its own page here"), ". Most of them need no key.")],
    [el("p", null, el("b", null, "Have a Claude key? Copy it in 1Password, then tap this.")), el("p", { "class": "soft" }, "When iPhone asks, tap Allow Paste. You get a clear yes or no, and it costs nothing. No key yet? ", el("a", { href: KEYPAGE, rel: "noopener" }, "Make one on Claude’s key page"), " and ", el("a", { href: "#1password" }, "save it in 1Password"), "."), testBar("onwall")]
  ]));
}

function deskTags() {
  return el("section", null, el("div", { "class": "row spread" }, title(2, "Your tags"), link("All tags", "#tags", { "class": "btn quiet tight" }, "right")),
    el("div", { "class": "board" }, el("ul", { "class": "hooks" }, state.tags.slice(0, 4).map(function (tag) { return hook(tag); }), state.tags.length < 4 ? newHook() : null)));
}

function deskTools() {
  return el("section", null, title(2, state.seen ? "On your iPhone" : "What you get"), toolList(),
    state.seen ? el("div", { "class": "row" }, askAgain(), button("Copy a report", function () { copy(report(), "Copied. Paste it into your Claude chat."); }, { "class": "btn quiet" }, "copy")) : null);
}
function askAgain() { return bar("Ask a-Shell again", tagAbout({ name: "What is installed?", mode: "line", line: "op-tools" }), "slim onwall fit"); }

/* What this iPhone has of one tool: { version, problem }, or null when nothing was heard yet */
function mineOf(name) { return !state.seen ? null : name === "oprun" ? { version: state.seen.oprun, problem: false } : state.seen.others[name]; }
function outdated() { return TOOLS.filter(function (tool) { var mine = mineOf(tool.name); return mine && mine.version && compareVersions(mine.version, LATEST[tool.name]) < 0; }); }
function toolPill(name) {
  var mine = mineOf(name), pill;
  if (!mine) pill = ["", LATEST[name]];
  else if (!mine.version) pill = ["", "Not here"];
  else if (mine.problem) pill = ["bad", "Look again"];
  else pill = compareVersions(mine.version, LATEST[name]) < 0 ? ["new", "Update to " + LATEST[name]] : ["good", mine.version];
  return el("span", { "class": "pill num " + pill[0] }, pill[1]);
}
function toolList() {
  return el("ul", { "class": "list" }, TOOLS.map(function (tool) {
    return el("li", null, el("a", { "class": "line go tool", href: "#tools/" + slugOf(tool.name) }, gem(tool.color), el("span", { "class": "grow" }, el("b", { translate: "no" }, tool.name), el("span", { "class": "soft" }, tool.what)), toolPill(tool.name), icon("right")));
  }));
}

/* Plain text for a chat with Claude, or for somebody who helps. No key is in it. */
function report() {
  var lines = ["Key Desk " + FACTS.page + ", build " + FACTS.build, "Browser: " + navigator.userAgent, ""];
  TOOLS.forEach(function (tool) {
    var mine = mineOf(tool.name);
    lines.push(tool.name + ": " + (!mine ? "not asked yet" : !mine.version ? "not installed" : mine.version + (mine.problem ? ", its installer noted a problem" : "")) + ", newest known " + LATEST[tool.name]);
  });
  if (state.pending) lines.push("", "Still waiting for a-Shell: " + state.pending.label + ", started " + new Date(state.pending.at).toISOString());
  if (state.log.length) lines.push("", "Last answers:");
  state.log.slice(0, 5).forEach(function (one) { lines.push(new Date(one.at).toISOString() + " " + (one.label || "(not started here)") + ": " + verdict(one.said, one.label).title); });
  return lines.join("\n") + "\n";
}

function deskLog() {
  if (!state.log.length) return null;
  return el("section", null, el("div", { "class": "row spread" }, title(2, "Earlier answers"), button("Clear", function () {
    var old = state.log;
    change(function (now) { now.log = []; now.fresh = false; });
    refresh();
    toast("Cleared", "Undo", function () { change(function (now) { now.log = old; }); refresh(); });
  }, { "class": "btn quiet tight" })), el("ul", { "class": "list" }, state.log.slice(0, 8).map(function (one) {
    var found = verdict(one.said, one.label);
    return el("li", null, el("div", { "class": "line slim" }, seal(found.kind), el("div", { "class": "grow" }, el("b", null, found.title), el("span", { "class": "soft small" }, (one.label ? one.label + ", " : "") + when_(one.at)))));
  })));
}

function doors(ids) {
  return el("ul", { "class": "list" }, ids.map(function (id) {
    var one = PAGES.filter(function (page) { return page.id === id; })[0];
    return el("li", null, el("a", { "class": "line go", href: "#" + id }, icon(one.icon), el("span", { "class": "grow" }, el("b", null, one.name), el("span", { "class": "soft" }, one.about)), icon("right")));
  }));
}

function drawDesk() {
  var ready = Boolean(state.seen), paper = slip();
  if (paper) paper.classList.add("slipbox");
  return [paper, hero(), ready ? null : deskSteps(), deskTags(), el("div", { "class": "two" }, deskTools(), el("section", null, title(2, "Next"), doors(ready ? ["tools", "commands", "shortcuts", "care", "fix"] : ["tools", "practice", "proof", "shortcuts", "fix"]))), deskLog()];
}

/* ---- Tags --------------------------------------------------------------- */

var arranging = false;
function captionOf(tag) {
  if (tag.mode === "test") return tag.key ? "Asks " + aboutKey(tag.key).company : "Asks the key’s company";
  if (tag.mode === "check") return "Looks at the copied " + (aboutKey(tag.key) ? aboutKey(tag.key).company + " key" : tag.key);
  if (isInstall(tag)) return "All seven tools";
  if (tag.mode === "line") return tagLines(tag, "").line.replace("python3 ~/Documents/", "");
  return tag.script.replace(/^~\/Documents\//, "") + (tag.words ? " " + tag.words : "");
}
function tagShape(tag, node) {
  var size = tag.name.length > 19 ? " longer" : tag.name.length > 12 ? " long" : "";
  return dress(node, { "class": "tag " + tag.color }, [hookTag(tag.color), el("span", { "class": "label" + size }, tag.name)]);
}
function move(id, by) {
  change(function (now) {
    var at = now.tags.map(function (one) { return one.id; }).indexOf(id), to = at + by;
    if (at < 0 || to < 0 || to >= now.tags.length) return;
    now.tags.splice(to, 0, now.tags.splice(at, 1)[0]);
  });
  refresh();
}
function takeDown(tag) {
  var old = state.tags;
  change(function (now) { now.tags = now.tags.filter(function (one) { return one.id !== tag.id; }); });
  refresh();
  toast("“" + tag.name + "” is off the board", "Undo", function () { change(function (now) { now.tags = old; }); refresh(); });
}
function hook(tag, at) {
  function tool(name, mark, act, off) { return el("button", { type: "button", "class": "iconbtn", id: mark + "-" + tag.id, "aria-label": name + " “" + tag.name + "”", disabled: off, click: act }, icon(mark)); }
  return el("li", null, aim(tagShape(tag, el("a")), tagAbout(tag)), el("span", { "class": "cap", translate: "no" }, captionOf(tag)),
    at === undefined ? null : el("div", { "class": "tools" }, arranging
      ? [tool("Move left:", "left", function () { move(tag.id, -1); }, at === 0), tool("Take down", "cross", function () { takeDown(tag); }), tool("Move right:", "right", function () { move(tag.id, 1); }, at === state.tags.length - 1)]
      : el("a", { "class": "iconbtn", href: "#tags/" + tag.id, "aria-label": "Change “" + tag.name + "”" }, icon("edit"))));
}
function newHook() { return el("li", null, el("a", { "class": "blank", href: "#tags/new" }, el("span", null, icon("plus")), "New tag")); }

function addTag(raw, told) {
  var tag = cleanTag(raw);
  if (!tag) return null;
  tag.id = token();
  change(function (now) { now.tags.push(tag); now.tags = cleanTags(now.tags); });
  if (told) toast("“" + tag.name + "” is on the board", "Undo", function () { change(function (now) { now.tags = now.tags.filter(function (one) { return one.id !== tag.id; }); }); refresh(); });
  return tag;
}
function lineTag(item, fill) {
  var short = item.tag || item.name;
  return { name: short, color: colorOf(from_(item)), mode: "line", line: item.id, fill: fill };
}
function from_(item) { return LIBRARY.filter(function (group) { return group.items.indexOf(item) >= 0; })[0].from; }

var READY = ["op-tools", "op-ask", "op-find", "desk-next", "ocr-last", "ocr-total", "ck-page", "plus-waiting", "st-sumup", "siri-ask", "deal-now", "deal-clear", "op-all", "sh-clear"];
function drawTags(rest) {
  if (rest) return drawBuilder(rest);
  var mine = state.tags, ideas = READY.map(libraryItem).filter(function (item) { return !mine.some(function (tag) { return tag.line === item.id; }); });
  return [title(1, "Your tags"), el("p", { "class": "lead" }, "One tap, one command. A tag can know the name of a key, never the key itself."),
    remembers ? null : el("p", { "class": "note" }, "This browser is not keeping anything for this page, so new tags are gone when you close it. Private Browsing does that."),
    el("div", { "class": "board" },
      el("div", { "class": "row spread boardhead" }, el("p", { "class": "small" }, mine.length ? "Tap a tag to run it in a-Shell." : "No tags. Make the first one."), mine.length > 1 ? button(arranging ? "Done" : "Arrange", function () { arranging = !arranging; refresh(); }, { "class": "btn tight", id: "arrange", "aria-pressed": String(arranging) }) : null),
      el("ul", { "class": "hooks" }, mine.map(hook), arranging ? null : newHook())),
    ideas.length ? el("section", null, title(2, "Ready to hang up"), el("p", { "class": "soft" }, "Tap one to add it. The rest are under ", el("a", { href: "#commands" }, "Commands"), "."),
      el("div", { "class": "chips" }, ideas.map(function (item) { return el("button", { type: "button", "class": "chip", id: "idea-" + item.id, "aria-label": "Add “" + (item.tag || item.name) + "”" + (item.tag ? ": " + item.name : ""), title: item.name, click: function () { addTag(lineTag(item), true); refresh(); } }, gem(colorOf(from_(item))), el("span", null, item.tag || item.name)); }))) : null,
    el("section", null, title(2, "Keep a copy"), el("p", null, "Safari can clear what a page remembers when you have not opened it for about a week. A page on your Home Screen is safe from that, and so is a copy in your Notes."),
      el("div", { "class": "row" },
        button("Copy a link with my tags", function () { copy(DESK + "#restore/" + packTags(state.tags), "Copied. Paste it into Notes."); }, null, "copy"),
        button("Save as a file", saveFile, { "class": "btn quiet" }),
        el("label", { "class": "btn quiet" }, el("span", null, "Load a file"), el("input", { type: "file", accept: ".json,application/json", "class": "vh", change: loadFile }))))];
}

function handOver(name, kind, text, how) {
  var file = null, blob = new Blob([text], { type: kind });
  try { file = new File([text], name, { type: kind }); } catch (error) { file = null; }
  function download() {
    var url = URL.createObjectURL(blob), node = el("a", { href: url, download: name });
    document.body.appendChild(node);
    node.click();
    node.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 6e4);
    toast("Saved as " + name);
  }
  if (IPHONE && file && navigator.canShare && navigator.canShare({ files: [file] })) {
    if (how) toast(how);
    navigator.share({ files: [file] }).catch(function (error) { if (error && error.name !== "AbortError") download(); });
  } else download();
}
function saveFile() { handOver("key-desk-tags.json", "application/json", JSON.stringify({ keyDesk: 1, tags: state.tags, care: state.care }, null, 1)); }
function loadFile(event) {
  var file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  var reader = new FileReader();
  reader.onload = function () {
    var data = null;
    try { data = JSON.parse(reader.result); } catch (error) { data = null; }
    var tags = data && data.keyDesk === 1 ? cleanTags(data.tags) : null;
    if (!tags || !tags.length) { toast("That file has no tags from this page"); return; }
    offer = { tags: tags, care: (Array.isArray(data.care) ? data.care : []).map(cleanCare).filter(Boolean) };
    location.hash = "#restore/file";
  };
  reader.onerror = function () { toast("The file could not be read"); };
  reader.readAsText(file);
}

var offer = null;
function drawRestore(rest) {
  var found = rest === "file" ? offer : { tags: unpackTags(rest) || [], care: [] };
  if (!found || !found.tags.length) return [title(1, "No tags in this link"), el("p", { "class": "lead" }, "Part of it may be missing. Copy the whole link again, from https to the end."), link("Go to Tags", "#tags", { "class": "btn main" }, "right")];
  function put_(replace) {
    var before = state.tags, notes = state.care.slice();
    change(function (now) {
      now.tags = cleanTags((replace ? [] : now.tags).concat(found.tags.map(function (tag) { return Object.assign({}, tag, { id: token() }); })));
      found.care.forEach(function (entry) { if (!now.care.some(function (one) { return one.name === entry.name; })) now.care.push(entry); });
    });
    offer = null;
    location.hash = "#tags";
    toast(found.tags.length === 1 ? "One tag is on the board" : found.tags.length + " tags are on the board", "Undo", function () { change(function (now) { now.tags = before; now.care = notes; }); refresh(); });
  }
  return [title(1, "Put these on your board?"), el("p", { "class": "lead" }, "Nothing has been added yet. These are the commands behind them."),
    el("ul", { "class": "list" }, found.tags.map(function (tag) { return el("li", null, el("div", { "class": "stack" }, el("b", null, tag.name), commandBox(tagLines(tag, "").line))); })),
    el("div", { "class": "row" }, button("Add them", function () { put_(false); }, { "class": "btn main" }), state.tags.length ? button("Replace mine", function () { ask("Replace your tags?", "The " + state.tags.length + " on your board now go away.", "Replace", function () { put_(true); }, true); }) : null, link("Leave it", "#tags", null, "right"))];
}

/* The builder keeps what you typed while you look something up in another app. */
function readDraft(id) {
  try { var kept = JSON.parse(sessionStorage.getItem(DRAFT)); return kept && kept.id === id ? kept.tag : null; } catch (error) { return null; }
}
function keepDraft(id, tag) {
  try {
    if (!tag) sessionStorage.removeItem(DRAFT);
    else if (!looksLikeKey([tag.name, tag.key, tag.script, tag.words].join(" "))) sessionStorage.setItem(DRAFT, JSON.stringify({ id: id, tag: tag }));
  } catch (error) { /* it only means the draft is not kept */ }
}

function explained(parts) {
  var words = el("p", { "class": "small", "aria-live": "polite" }, "Tap a word to see what it does."), box = el("div", { "class": "parts", translate: "no", role: "group", "aria-label": "The command, word by word" });
  parts.forEach(function (part) {
    box.appendChild(el("button", { type: "button", "aria-pressed": "false", click: function (event) {
      [].forEach.call(box.children, function (one) { one.setAttribute("aria-pressed", String(one === event.currentTarget)); });
      words.textContent = nice(part[1]);
    } }, exact(part[0])));
  });
  return [box, words];
}

function drawBuilder(id) {
  var old = state.tags.filter(function (tag) { return tag.id === id; })[0];
  if (!old && id !== "new" && id.indexOf("new/") !== 0) return [title(1, "That tag is gone"), el("p", { "class": "lead" }, "It may have been taken down in another tab."), link("See your tags", "#tags", { "class": "btn main" }, "right")];
  var fromLine = id.indexOf("new/") === 0 ? libraryItem(id.slice(4)) : null;
  var tag = readDraft(id) || Object.assign({ name: "", color: COLORS[state.tags.length % COLORS.length], mode: "run", key: "ANTHROPIC_API_KEY", script: "", words: "", paste: false, line: "op-tools", fill: {} }, fromLine ? lineTag(fromLine, {}) : null, old ? JSON.parse(JSON.stringify(old)) : null);
  if (!tag.fill) tag.fill = {};
  var touched = {}, preview = el("div", { "class": "preview" }), fields = el("div", { "class": "form" }), blanks = el("div", { "class": "form" });
  var autoName = !tag.name;

  function suggested() {
    if (tag.mode === "test") return "Test my key";
    if (tag.mode === "check") return "Check my key";
    if (tag.mode === "line") return lineTag(libraryItem(tag.line)).name;
    var path = scriptPath(tag.script || "");
    return strip(runName(path)) === "Run" ? "Run my script" : runName(path);
  }
  function made() { return Object.assign({}, tag, { name: strip(tag.name) || suggested() }); }
  function field(name, label, about, note) {
    var error = el("p", { "class": "err", id: "err-" + name, hidden: true }), input = el("input", Object.assign({
      type: "text", id: "in-" + name, value: tag[name] || "", autocomplete: "off", autocapitalize: "off", autocorrect: "off", spellcheck: "false", "aria-describedby": "note-" + name + " err-" + name,
      input: function (event) { tag[name] = event.target.value; touched[name] = true; if (name === "name") autoName = false; update(); }
    }, about));
    return el("div", { "class": "field", "data-field": name }, el("label", { "for": "in-" + name }, label), input, note ? el("small", { id: "note-" + name }, note) : null, error);
  }
  function problemAt(name, text) {
    var error = $("err-" + name), input = $("in-" + name);
    if (!error || !input) return;
    error.hidden = !text;
    error.textContent = nice(text || "");
    input.setAttribute("aria-invalid", String(Boolean(text)));
  }
  function save() {
    var result = tagLines(made(), "");
    if (result.error) {
      touched[result.field] = true;
      update();
      var input = $("in-" + result.field) || $("fill-" + result.field);
      if (input) input.focus();
      return;
    }
    keepDraft();
    if (old) { change(function (now) { now.tags = now.tags.map(function (one) { return one.id === old.id ? cleanTag(Object.assign(made(), { id: old.id })) || one : one; }); }); toast("“" + made().name + "” is changed"); }
    else addTag(made(), true);
    location.hash = "#tags";
  }
  function update() {
    var result = tagLines(made(), ""), now = made();
    ["key", "script", "words"].forEach(function (name) { problemAt(name, result.error && result.field === name && touched[name] ? result.error : ""); });
    [].forEach.call(fields.querySelectorAll("[data-for]"), function (node) { node.hidden = node.getAttribute("data-for").split(" ").indexOf(tag.mode) < 0; });
    if (autoName) $("in-name").placeholder = suggested();
    keepDraft(id, tag);
    preview.replaceChildren();
    put(preview, [
      el("div", { "class": "board one" }, el("ul", { "class": "hooks" }, el("li", null, result.error ? tagShape(now, el("span")) : aim(tagShape(now, el("a")), tagAbout(now)), el("span", { "class": "cap" }, result.error ? "Not ready yet" : "Tap it to try it")))),
      result.error ? el("p", { "class": "note" }, result.error) : result.parts ? explained(result.parts) : commandBox(result.line),
      result.error ? null : el("div", { "class": "row" }, copyButton(result.line, "Copy the command")),
      el("div", { "class": "row" }, button(old ? "Save the changes" : "Hang it up", save, { "class": "btn main", id: "save" }), link("Cancel", "#tags", { click: function () { keepDraft(); } }), old ? button("Take it down", function () { keepDraft(); location.hash = "#tags"; takeDown(old); }, { "class": "btn danger" }) : null)
    ]);
  }
  function drawBlanks() {
    var item = libraryItem(tag.line);
    blanks.replaceChildren();
    put(blanks, [el("p", { "class": "small soft" }, item.about), Object.keys(item.blanks || {}).map(function (name) {
      var blank = item.blanks[name];
      if (!has(tag.fill, name)) tag.fill[name] = blank.start;
      return el("div", { "class": "field" }, el("label", { "for": "fill-" + name }, blank.label), el("input", { type: "text", id: "fill-" + name, inputmode: blank.kind === "number" ? "numeric" : null, value: tag.fill[name], autocomplete: "off", autocapitalize: "off", autocorrect: "off", spellcheck: "false", input: function (event) { tag.fill[name] = event.target.value; update(); } }));
    })]);
  }
  function choice(value, name, note) {
    return el("label", { "class": "pick" }, el("input", { type: "radio", name: "mode", value: value, checked: tag.mode === value, change: function () { if (value === "test") tag.key = ""; else if (!tag.key) { tag.key = CLAUDE; $("in-key").value = CLAUDE; } tag.mode = value; update(); } }), el("span", null, el("b", null, name), el("small", null, note)));
  }

  /* Scripts oprun found before: one tap fills in the name and the key */
  var known = state.scripts.length ? el("div", { "class": "field" }, el("p", { "class": "small soft" }, "Found on your iPhone:"), el("div", { "class": "chips" }, state.scripts.map(function (file) {
    return el("button", { type: "button", "class": "chip", translate: "no", click: function () {
      tag.script = file.path;
      if (file.key) tag.key = file.key;
      $("in-script").value = tag.script;
      $("in-key").value = tag.key;
      touched.script = true;
      update();
    } }, exact(file.path));
  }))) : null;
  drawBlanks();
  put(fields, [
    el("fieldset", null, el("legend", null, "What should it do?"), el("div", { "class": "picks" },
      choice("run", "Run my script", "With the key you copied"), choice("test", "Test my key", "Its company says yes or no"), choice("check", "Check what I copied", "Is it a whole key?"), choice("line", "Something else", "Pick from every command"))),
    el("div", { "data-for": "line" }, el("div", { "class": "field" }, el("label", { "for": "in-line" }, "Which command?"), el("select", { id: "in-line", change: function (event) { tag.line = event.target.value; tag.fill = {}; drawBlanks(); update(); } }, LIBRARY.map(function (group) { return el("optgroup", { label: group.group }, group.items.map(function (item) { return el("option", { value: item.id, selected: item.id === tag.line }, item.name); })); }))), blanks),
    el("div", { "data-for": "run check", "class": "form" }, field("key", "The key’s name", { "class": "mono", list: "key-names", placeholder: "ANTHROPIC_API_KEY…" }, "Only the name. Your script looks for the key under it."), el("datalist", { id: "key-names" }, Object.keys(SERVICES).map(function (name) { return el("option", { value: name }); }))),
    el("div", { "data-for": "run", "class": "form" }, field("script", "The script", { "class": "mono", placeholder: "myscript.py…" }, "A file in a-Shell’s Documents. For a folder inside it: folder/myscript.py"), known, field("words", "Anything after it (optional)", { "class": "mono", placeholder: "--month \"March 2027\"…" }, "Passed on to the script. Keep words that belong together in quotes.")),
    el("label", { "class": "switch", "data-for": "run test check" }, el("input", { type: "checkbox", role: "switch", id: "in-paste", checked: tag.paste, change: function (event) { tag.paste = event.target.checked; update(); } }), el("span", null, "I paste the key by hand", el("small", null, "Only if iPhone will not share the clipboard with a-Shell."))),
    field("name", "Name on the tag", { maxlength: 24 }, "Up to 24 letters."),
    el("fieldset", null, el("legend", null, "Color"), el("div", { "class": "colors" }, COLORS.map(function (color) {
      return el("label", null, el("input", { type: "radio", name: "color", value: color, checked: tag.color === color, "aria-label": { red: "Red", mustard: "Mustard", teal: "Teal", ink: "Blue", rose: "Rose", bone: "White", olive: "Olive", brown: "Brown" }[color], change: function () { tag.color = color; update(); } }), gem(color));
    })))
  ]);
  if (old) autoName = false;
  after = update;
  return [el("a", { "class": "back", href: "#tags" }, icon("left"), "Tags"), title(1, old ? "Change a tag" : "Make a tag"), el("div", { "class": "bench" }, fields, el("div", { "class": "stick" }, preview))];
}

/* ---- Practice: a pretend a-Shell ----------------------------------------- */

var SHELL = "[Documents]$ ", FOLDER = "/private/var/mobile/…/Documents";
var PRETEND = { "claudekey.py": 1, "hello.py": 1, "oprun.py": 1, "photo.png": 1 };
function pretendPhone() {
  return {
    help: FACTS.help, version: FACTS.version, savedKey: false,
    others: OTHERS.map(function (name) { return [name, LATEST[name]]; }),
    script: function (typed) {
      var name = typed.replace(/^(~\/Documents\/|\.\/)+/, "").replace(/^\/private\/var\/mobile\/…\/Documents\//, ""), path = FOLDER + "/" + name;
      return { path: path, name: name.split("/").pop(), real: name, missing: !has(PRETEND, name), wrong: name === "photo.png" ? "it is not plain text" : "" };
    }
  };
}

function drawPractice(rest) {
  var scene = SCENES.filter(function (one) { return one.id === rest; })[0] || SCENES[0];
  var log = el("div", { "class": "log", translate: "no", role: "log", "aria-label": "What the pretend a-Shell shows" }), about = el("div", { "class": "sheet", "aria-live": "polite" });
  var input = el("input", { type: "text", id: "practice-in", "aria-label": "Type here, as you would in a-Shell", autocomplete: "off", autocapitalize: "off", autocorrect: "off", spellcheck: "false", enterkeyhint: "send" });
  var phone, screen, tools = el("div", { "class": "row" });
  var run = null, waiting = "shell", clip, copied, asked, alive = 0, picked = null;

  function explain(text) {
    var found = diagnose(text, MESSAGES).main;
    about.replaceChildren();
    put(about, found ? [el("div", { "class": "head" }, seal(found.message.kind), title(2, found.message.title)), el("p", null, found.message.what), todo(found.message.todo)] : [title(2, "Tap a line"), el("p", { "class": "soft" }, "Every line a-Shell shows has an explanation here.")]);
  }
  function print(text, look) {
    String(text).split("\n").forEach(function (line) {
      var known = line && diagnose(line, MESSAGES).main, node;
      if (known) {
        node = el("button", { type: "button", "class": known.message.kind === "good" ? "fine" : look || "", "aria-pressed": "false", click: function () { pick(node, line); } }, exact(line));
        pick(node, line);
      } else node = el("span", { "class": "t " + (look || "") }, exact(line || " "));
      log.appendChild(node);
    });
    log.scrollTop = log.scrollHeight;
  }
  function pick(node, line) {
    if (picked) picked.setAttribute("aria-pressed", "false");
    picked = node;
    node.setAttribute("aria-pressed", "true");
    explain(line);
  }
  function later(act, wait) { var turn = alive; setTimeout(function () { if (turn === alive && log.isConnected) act(); }, wait); }
  function prompt() { waiting = "shell"; run = null; print(SHELL, "you"); refit(); }
  function refit() {
    var next = scene.clip[Math.min(copied + 1, scene.clip.length - 1)], more = copied + 1 < scene.clip.length || clip === CLEARED;
    tools.replaceChildren();
    put(tools, [
      waiting === "ask" && more ? button("Copy the key in 1Password", function () { copied = Math.min(copied + 1, scene.clip.length - 1); clip = next; toast("Pretend key copied"); refit(); }, { "class": "btn tight" }, "copy") : null,
      waiting === "ask" ? button("Paste", function () { input.value = clip === null ? "" : clip; input.focus(); }, { "class": "btn tight" }) : null,
      waiting === "shell" && log.childNodes.length > 2 ? button("Start over", start, { "class": "btn tight" }) : null
    ]);
  }
  function step(answer) {
    var next = run.next(answer);
    if (next.done) { prompt(); return; }
    var now = next.value;
    if (has(now, "say")) { print(now.say); later(step, 160); }
    else if (has(now, "ask")) { print(now.ask, "you"); waiting = "ask"; refit(); }
    else if (now.wipe) { log.replaceChildren(); later(step, 200); }
    else if (has(now, "copy")) { clip = now.copy; later(step, 40); }
    else if (now.claude) later(function () { step(scene.claude); }, 900);
    else if (now.open) { toast("On the iPhone, this page would open now, with the answer"); later(step, 200); }
    else if (now.skip) { print("Practice stops here. On the iPhone, oprun goes on."); later(step, 200); }
    else if (now.run) {
      if (now.run.real === "hello.py") print("hello.py: the key arrived. It has " + now.key.length + " characters.");
      else print(now.run.real + " would run now, with the key.");
      later(prompt, 200);
    } else if (now.paste) {
      if (now.again) { step(clip); return; }
      later(function () { allow(function (yes) { asked = true; step(yes ? clip : "(null)"); }); }, 350);
    }
  }
  function allow(done) {
    var no = el("button", { type: "button", click: function () { sheet.remove(); done(false); input.focus({ preventScroll: true }); } }, "Don’t Allow Paste"), yes = el("button", { type: "button", click: function () { sheet.remove(); done(true); } }, "Allow Paste");
    var sheet = el("div", { "class": "ask", role: "alertdialog", "aria-label": "Allow paste" }, el("div", null, el("b", null, "“a-Shell” would like to paste from “1Password”"), el("p", null, scene.ask === "deny" && !asked ? "Practice: tap Don’t Allow Paste this time." : "Do you want to allow this?"), scene.ask === "deny" && !asked ? [no, yes] : [yes, no]));
    screen.appendChild(sheet);
    sheet.firstChild.scrollIntoView({ block: "nearest", behavior: calm() ? "auto" : "smooth" });
    (scene.ask === "deny" && !asked ? no : yes).focus({ preventScroll: true });
  }
  function shell(line) {
    var split = splitWords(line), words = split.words;
    if (split.error) { print("a-Shell: " + split.error); prompt(); return; }
    if (!words.length) { prompt(); return; }
    var python = /^python3?$/.test(words[0]), file = python && words[1] ? words[1].replace(/^(~\/Documents\/|\.\/)/, "") : "";
    if (python && file === "oprun.py") { waiting = "busy"; run = program(words.slice(2), phone); refit(); later(step, 200); return; }
    if (python && words[1] === "--version") print("Python 3.13");
    else if (python && !words[1]) print("Practice has no Python prompt. Try one of the commands under the screen.");
    else if (python && file === "hello.py") print("hello.py: there is no ANTHROPIC_API_KEY here. Start it with oprun.py.");
    else if (python && !has(PRETEND, file)) print("python3: can't open file '" + FOLDER + "/" + file + "': [Errno 2] No such file or directory");
    else if (python) print("Practice only runs oprun.py and hello.py.");
    else if (words[0] === "ls") print(Object.keys(PRETEND).join("   "));
    else if (words[0] === "pwd") print(FOLDER);
    else if (words[0] === "clear") log.replaceChildren();
    else if (words[0] === "cd") { if (words[1] && !/^(~|~\/Documents\/?|\.)$/.test(words[1])) print("cd: " + words[1] + ": no such file or directory"); }
    else if (words[0] === "help") print("Practice knows: python3 oprun.py, python3 hello.py, ls, pwd, cd, clear.");
    else if (words[0] === "curl" || words[0] === "sh") print("Practice does not download anything. On the iPhone this would run.");
    else print(words[0] + ": command not found");
    prompt();
  }
  function enter(event) {
    if (event) event.preventDefault();
    if (waiting === "busy") return;
    var typed = input.value, last = log.lastChild;
    input.value = "";
    if (looksLikeKey(typed) && typed.indexOf("practice") < 0) { toast("That looks like a real key. Practice never needs one, so it was not kept."); return; }
    if (last) last.textContent += typed;
    if (waiting === "ask") { waiting = "busy"; refit(); step(typed); } else shell(typed);
    log.scrollTop = log.scrollHeight;
  }
  function start() {
    alive++;
    copied = 0; clip = scene.clip[0]; asked = false; picked = null; run = null;
    phone = pretendPhone();
    [].forEach.call(screen.querySelectorAll(".ask"), function (one) { one.remove(); });
    log.replaceChildren();
    explain("");
    print(SHELL + scene.run, "you");
    shell(scene.run);
  }

  screen = el("div", { "class": "phone" }, el("div", { "class": "cap" }, icon("practice"), el("span", null, "Pretend a-Shell")), log,
    el("form", { "class": "keys", submit: enter }, input, el("button", { type: "submit", "class": "btn main" }, "Return")));
  after = function () { start(); };
  var at = SCENES.indexOf(scene), next = SCENES[(at + 1) % SCENES.length];
  return [title(1, "Practice first"), el("p", { "class": "lead" }, "The same program, a pretend key. Nothing can go wrong here."),
    el("div", { "class": "bench" },
      el("div", { "class": "pair one" },
        el("div", { "class": "field" }, el("label", { "for": "scene" }, "What should happen?"), el("select", { id: "scene", change: function (event) { location.hash = "#practice/" + event.target.value; } }, SCENES.map(function (one) { return el("option", { value: one.id, selected: one === scene }, one.name); }))),
        el("p", { "class": "soft" }, scene.about), screen, tools),
      el("div", { "class": "stick pair one" }, about, el("a", { "class": "line go", href: "#practice/" + next.id }, icon("practice"), el("span", { "class": "grow" }, el("b", null, "Next: " + next.name), el("span", { "class": "soft" }, next.about)), icon("right"))))];
}

/* ---- Fix it -------------------------------------------------------------- */

var pasted = "";   /* kept only while the page is open, with any key covered */
function drawFix(rest) {
  var results = el("div", { "class": "results", "aria-live": "polite" }), box = el("textarea", { id: "said-in", placeholder: "[Documents]$ python3 oprun.py …", autocomplete: "off", autocapitalize: "off", autocorrect: "off", spellcheck: "false", translate: "no", value: pasted, input: function () { read(false); } });
  var samples = el("div", { "class": "field" }, el("p", { "class": "small soft" }, "Nothing to paste? See how it works with one of these."), el("div", { "class": "chips" }, SAMPLES.map(function (one) { return el("button", { type: "button", "class": "chip", click: function () { box.value = one[1]; read(true); } }, one[0]); })));
  var covered = 0;
  function read(jump) {
    var cover = coverKeys(box.value);
    if (cover.found) { covered += cover.found; box.value = cover.text; }
    pasted = box.value;
    results.replaceChildren();
    samples.hidden = Boolean(pasted.trim());
    if (!pasted.trim()) { covered = 0; return; }
    var found = diagnose(pasted, MESSAGES), main = found.main, others = found.hits.filter(function (hit) { return hit !== main; });
    put(results, [
      covered ? el("div", { "class": "note bad" }, el("b", null, "There was a key in that text."), el("p", null, "It is covered here and was not kept or sent. If the same text went into a chat, a note or an email, treat the key as known to others."), link("What to do about a leaked key", "#care", null, "right")) : null,
      main ? el("section", { "class": "slip" }, el("div", { "class": "head" }, seal(main.message.kind), title(2, main.message.title)), el("p", null, main.message.what), todo(main.message.todo), act(main.message.act))
        : el("div", { "class": "note" }, el("b", null, "Fix it does not know these lines yet."), el("p", null, "Copy more of the text, from the command you typed to the end. If it comes from your own script, ask Claude and paste the text there. There is no key in it now.")),
      others.length ? fold(others.length === 1 ? "One more line, explained" : others.length + " more lines, explained", el("ul", { "class": "list" }, others.map(function (hit) { return el("li", null, el("div", { "class": "line slim" }, seal(hit.message.kind), el("div", { "class": "grow" }, el("b", null, hit.message.title), el("span", { "class": "soft" }, hit.message.what)))); })), { open: others.length < 3 }) : null
    ]);
    if (jump && main) results.scrollIntoView({ block: "nearest", behavior: calm() ? "auto" : "smooth" });
  }
  function paste() {
    if (!navigator.clipboard || !navigator.clipboard.readText) { box.focus(); toast("Touch and hold the box, then tap Paste"); return; }
    navigator.clipboard.readText().then(function (text) {
      if (!text.trim()) { toast("The clipboard has no text"); return; }
      box.value = text;
      read(true);
    }, function () { box.focus(); toast("Touch and hold the box, then tap Paste"); });
  }
  var list = el("ul", { "class": "list" }), count = el("p", { "class": "small soft", "aria-live": "polite" }), kind = "all", first = 10;
  var whole = button("Show all of them", function () { first = MESSAGES.length; fill(); list.children[10].querySelector("summary").focus({ preventScroll: true }); }, { "class": "btn quiet" });
  var find = el("input", { type: "search", id: "find-message", "aria-label": "Search the messages", placeholder: "Search all " + MESSAGES.length + " messages…", autocomplete: "off", spellcheck: "false", input: fill });
  function fill() {
    var fits = matcher(find.value), shown = MESSAGES.filter(function (one) { return (kind === "all" || one.kind === kind) && fits(one.title + " " + one.what + " " + one.todo.join(" ")); });
    list.replaceChildren();
    put(list, shown.slice(0, first).map(function (one) { return el("li", null, fold([seal(one.kind), el("span", null, one.title)], [el("p", null, one.what), todo(one.todo), act(one.act, "slim onwall")], { id: "m-" + one.id })); }));
    whole.hidden = shown.length <= first;
    count.textContent = shown.length ? shown.length + " of " + MESSAGES.length : "Nothing found. Try one word, such as clipboard.";
  }
  if (/^m-/.test(rest)) first = MESSAGES.length;
  fill();
  after = function () {
    read(false);
    var target = /^m-/.test(rest) && $(rest);
    if (target) { target.open = true; target.scrollIntoView({ block: "center" }); target.querySelector("summary").focus({ preventScroll: true }); }
    var question = /^q-/.test(rest) && $(rest);
    if (question) { question.open = true; question.scrollIntoView({ block: "center" }); question.querySelector("summary").focus({ preventScroll: true }); }
  };
  return [title(1, "What did a-Shell say?"),
    el("section", null, el("p", { "class": "lead" }, "Paste it here. You get what it means and what to do next. The text stays on this page, and a key in it is covered at once."),
      el("div", { "class": "field" }, el("label", { "for": "said-in" }, "Text from a-Shell"), box),
      el("div", { "class": "row" }, button("Paste", paste, { "class": "btn main" }), button("Clear", function () { box.value = ""; read(false); box.focus(); }, { "class": "btn quiet" })), samples, results),
    el("section", null, title(2, "Questions"), el("div", { "class": "folds" }, FAQ.map(function (one, at) { return fold(one[0], el("p", null, rich(one[1])), { id: "q-" + at }); }))),
    el("section", null, title(2, "Every message"), el("div", { "class": "finder" }, icon("search"), find),
      el("div", { "class": "chips", role: "group", "aria-label": "Kind of message" }, [["all", "All"], ["stop", "Stopped"], ["warn", "Careful"], ["good", "Good news"], ["info", "Just saying"]].map(function (one) {
        return el("button", { type: "button", "class": "chip", "aria-pressed": String(one[0] === kind), click: function (event) { kind = one[0]; [].forEach.call(event.currentTarget.parentNode.children, function (chip) { chip.setAttribute("aria-pressed", String(chip === event.currentTarget)); }); fill(); } }, one[1]);
      })), count, list, whole)];
}

/* ---- More: a list of pages, and one search over everything ----------------- */

function everything() {
  var all = [];
  PAGES.forEach(function (one) { if (one.about) all.push({ group: "Pages", title: one.name, text: one.about, to: one.id }); });
  TOOLS.forEach(function (tool) { all.push({ group: "Tools", title: tool.name, text: tool.what, more: tool.more, to: "tools/" + slugOf(tool.name) }); });
  Object.keys(SERVICES).forEach(function (name) { all.push({ group: "Keys", title: SERVICES[name].company + " key", text: "Test it, or open the page where it is made.", more: name, to: "care/k-" + name }); });
  JOBS.forEach(function (job) { all.push({ group: "How to", title: job.title, text: job.about, more: job.items.map(function (id) { return libraryItem(id).name; }).join(" "), to: "tools" }); });
  LIBRARY.forEach(function (group) { group.items.forEach(function (item) { all.push({ group: "Commands", title: item.name, text: item.about, more: item.line + " " + group.from + " " + group.group, to: "commands/" + item.id }); }); });
  FAQ.forEach(function (one, at) { all.push({ group: "Questions", title: one[0], text: one[1], to: "fix/q-" + at }); });
  MESSAGES.forEach(function (one) { all.push({ group: "Messages", title: one.title, text: one.what, more: one.todo.join(" "), to: "fix/m-" + one.id }); });
  ONEPASSWORD.concat().forEach(function (one) { all.push({ group: "How to", title: one.title, text: one.steps.join(" "), to: "1password" }); });
  SHORTCUTS.forEach(function (one) { all.push({ group: "How to", title: one.title, text: one.steps.join(" "), to: "shortcuts" }); });
  all.push({ group: "How to", title: "Put Key Desk on the Home Screen", text: HOMESCREEN.join(" "), to: "shortcuts" });
  LEAK.forEach(function (one) { all.push({ group: "How to", title: "Leaked key: " + one[0].toLowerCase(), text: one[1], to: "care" }); });
  SCENES.forEach(function (one) { all.push({ group: "Practice", title: one.name, text: one.about, to: "practice/" + one.id }); });
  state.tags.forEach(function (tag) { all.push({ group: "Your tags", title: tag.name, text: captionOf(tag), to: "tags/" + tag.id }); });
  return all;
}
var looked = "";
function drawMore() {
  var results = el("div", { "class": "results", "aria-live": "polite" }), all = everything(), directory = doors(PAGES.filter(function (one) { return one.about; }).map(function (one) { return one.id; }));
  function look() {
    looked = find.value;
    var fits = matcher(looked), empty = !looked.trim(), groups = {}, count = 0;
    directory.hidden = !empty;
    results.replaceChildren();
    if (empty) return;
    all.forEach(function (one) { if (fits(one.title + " " + one.text + " " + (one.more || ""))) { count++; (groups[one.group] = groups[one.group] || []).push(one); } });
    if (!count) { put(results, [el("p", { "class": "note" }, "Nothing found for “" + looked + "”. Try one word, or paste what a-Shell said into ", el("a", { href: "#fix" }, "Fix it"), ".")]); return; }
    put(results, Object.keys(groups).map(function (name) {
      var found = groups[name].sort(function (a, b) { return Number(fits(b.title)) - Number(fits(a.title)); });
      function rows(list) { return list.map(function (one) { return el("li", null, el("a", { "class": "line go", href: "#" + one.to }, el("span", { "class": "grow" }, el("b", null, one.title), el("span", { "class": "soft clip" }, one.text)), icon("right"))); }); }
      return el("section", null, title(2, name), el("ul", { "class": "list" }, rows(found.slice(0, 6))), found.length > 6 ? fold(found.length - 6 + " more", el("ul", { "class": "list" }, rows(found.slice(6)))) : null);
    }));
  }
  var find = el("input", { type: "search", id: "find-all", "aria-label": "Search everything on this page", placeholder: "Clipboard, due date, Siri…", autocomplete: "off", spellcheck: "false", value: looked, input: look });
  after = look;
  return [title(1, "Find anything"), el("div", { "class": "finder" }, icon("search"), find), results, directory];
}

/* ---- Tools ------------------------------------------------------------------ */

function slugOf(name) { return name.toLowerCase().replace(/ /g, "-"); }
function itemsOf(from) { return [].concat.apply([], LIBRARY.filter(function (group) { return group.from === from; }).map(function (group) { return group.items; })); }

function drawTools(rest) {
  var at = TOOLS.map(function (one) { return slugOf(one.name); }).indexOf(rest.toLowerCase().replace(/ /g, "-")), tool = TOOLS[at], missing = TOOLS.filter(function (one) { var mine = mineOf(one.name); return !mine || !mine.version; });
  if (!tool) {
    return [title(1, "The seven tools"), el("p", { "class": "lead" }, "Each one works by itself, and together they do more. Tap a name to see what it can do and to start it."),
      el("section", null, toolList(), missing.length ? bar(missing.length === TOOLS.length ? "Install everything" : "Install what is missing", installAbout("all"), "onwall") : askAgain()),
      el("section", null, title(2, "What they do together"), el("p", { "class": "soft" }, "Open a job and tap its steps in order."),
        el("div", { "class": "folds" }, JOBS.map(function (job) {
          return fold(job.title, [el("p", null, job.about), steps(job.items.map(function (id) { var item = libraryItem(id); return [el("p", null, el("b", null, item.name)), el("p", { "class": "soft" }, item.about), runBar(item)]; }))]);
        }))),
      el("section", null, title(2, "When something is off"), el("p", null, "Copy a report of what this page knows and paste it into your Claude chat. There is no key in it."), el("div", { "class": "row" }, button("Copy a report", function () { copy(report(), "Copied. Paste it into your Claude chat."); }, { "class": "btn quiet" }, "copy")))];
  }
  var next = TOOLS[(at + 1) % TOOLS.length], mine = mineOf(tool.name), items = itemsOf(tool.name);
  return [el("a", { "class": "back", href: "#tools" }, icon("left"), "Tools"),
    el("div", { "class": "named" }, gem(tool.color, "large"), el("h1", { translate: "no" }, tool.name)),
    el("p", { "class": "lead" }, tool.what),
    el("section", null, el("p", null, tool.more),
      el("div", { "class": "row" }, toolPill(tool.name), el("span", { "class": "soft small" }, !mine ? "The newest version. Install everything brings it." : !mine.version ? "a-Shell did not find it. Install everything brings it." : mine.problem ? "Installed, but its installer noted a problem." : compareVersions(mine.version, LATEST[tool.name]) < 0 ? "You have " + mine.version + "." : "Installed on your iPhone.")),
      mine && mine.version && !mine.problem && compareVersions(mine.version, LATEST[tool.name]) >= 0 ? null : bar("Install everything", installAbout("all"), "onwall")),
    el("section", null, title(2, "Start here"), el("div", { "class": "board" }, el("ul", { "class": "hooks" }, tool.try.map(function (id) {
      var item = libraryItem(id), tag = lineTag(item);
      return el("li", null, aim(tagShape(tag, el("a")), tagAbout(tag)), el("span", { "class": "cap" }, item.about));
    })))),
    el("section", null, title(2, "Everything it can do"), el("ul", { "class": "list" }, items.map(function (item) { return el("li", null, commandFold(item)); }))),
    el("ul", { "class": "list" },
      el("li", null, el("a", { "class": "line go", href: tool.page, rel: "noopener" }, icon("lines"), el("span", { "class": "grow" }, el("b", null, "Its own page"), el("span", { "class": "soft clip" }, tool.page.replace("https://", ""))), icon("out"))),
      tool.name === "oprun" ? el("li", null, el("a", { "class": "line go", href: "#proof" }, icon("proof"), el("span", { "class": "grow" }, el("b", null, "Proof"), el("span", { "class": "soft" }, "Its code, line by line, and what it does with your key")), icon("right"))) : null,
      el("li", null, el("a", { "class": "line go", href: "#tools/" + slugOf(next.name) }, gem(next.color), el("span", { "class": "grow" }, el("b", { translate: "no" }, next.name), el("span", { "class": "soft" }, next.what)), icon("right"))))];
}

/* ---- Commands -------------------------------------------------------------- */

/* Runs one command of the library. fill() gives what stands in its blanks, when they can be changed */
function runBar(item, fill) {
  function tag() { return Object.assign(lineTag(item, Object.assign({}, fill ? fill() : null)), { id: "try" }); }
  return bar("Run it", isInstall(tag()) ? tagAbout(tag()) : { what: "line", label: function () { return item.name; }, back: function () { return state.back && comesBack(item.line); }, lines: function (back) { var made = tagLines(tag(), back); return made.error ? ["cd"] : made.lines; } }, "slim onwall fit");
}

function commandFold(item) {
  var fill = {}, line = el("div"), row = el("div", { "class": "row" });
  Object.keys(item.blanks || {}).forEach(function (name) { fill[name] = item.blanks[name].start; });
  function tag() { return Object.assign(lineTag(item, Object.assign({}, fill)), { id: "try" }); }
  function update() {
    var result = libraryLine(item, fill), both = [].concat(item.first || [], result.line || []).join("\n");
    line.replaceChildren(result.error ? el("p", { "class": "err" }, result.error) : commandBox(both));
    row.replaceChildren();
    if (!result.error) put(row, [copyButton(both), button("Hang on my board", function () { addTag(tag(), true); }, { "class": "btn quiet tight" }, "plus")]);
  }
  update();
  return fold(item.name, [
    el("p", null, item.about),
    item.key ? el("p", { "class": "small soft" }, aboutKey(item.key) ? "Copy your " + aboutKey(item.key).company + " key in 1Password first." : "Copy the key in 1Password first.") : null,
    item.careful ? el("p", { "class": "note" }, "This takes something away. Read what a-Shell says before you go on.") : null,
    Object.keys(item.blanks || {}).map(function (name) {
      var id = "blank-" + item.id + "-" + name;
      return el("div", { "class": "field" }, el("label", { "for": id }, item.blanks[name].label), el("input", { type: "text", "class": "mono", id: id, inputmode: item.blanks[name].kind === "number" ? "numeric" : null, value: fill[name], autocomplete: "off", autocapitalize: "off", autocorrect: "off", spellcheck: "false", input: function (event) { fill[name] = event.target.value; update(); } }));
    }),
    line, runBar(item, function () { return fill; }), row
  ], { id: "c-" + item.id });
}

function drawCommands(rest) {
  var find = el("input", { type: "search", id: "find-command", "aria-label": "Search the commands", placeholder: "Search the commands…", autocomplete: "off", spellcheck: "false", input: look }), none = el("p", { "class": "note", hidden: true }, "No command fits. Try one word, such as picture, or tap All.");
  var only = "";
  var groups = LIBRARY.map(function (group) {
    var rows = group.items.map(function (item) { return { node: el("li", null, commandFold(item)), text: item.name + " " + item.about + " " + item.line + " " + group.from + " " + group.group }; });
    return { rows: rows, from: group.from, node: el("section", null, title(2, group.group), el("p", { "class": "by soft small" }, gem(colorOf(group.from)), group.from === "a-Shell" ? "Part of a-Shell itself" : group.from === "mytools" ? "Done by mytools and Reply Desk" : ["Done by ", el("a", { href: "#tools/" + slugOf(group.from), translate: "no" }, group.from)]), el("ul", { "class": "list" }, rows.map(function (row) { return row.node; }))) };
  });
  var chips = el("div", { "class": "chips", role: "group", "aria-label": "Whose commands" }, [""].concat(LIBRARY.map(function (group) { return group.from; }).filter(function (from, at, all) { return all.indexOf(from) === at; })).map(function (from) {
    return el("button", { type: "button", "class": "chip", "aria-pressed": String(from === only), click: function (event) {
      only = from;
      [].forEach.call(chips.children, function (chip) { chip.setAttribute("aria-pressed", String(chip === event.currentTarget)); });
      look();
    } }, from ? gem(colorOf(from)) : null, el("span", null, from || "All"));
  }));
  function look() {
    var fits = matcher(find.value), any = false;
    groups.forEach(function (group) {
      var shown = 0;
      group.rows.forEach(function (row) { var ok = (!only || group.from === only) && fits(row.text); row.node.hidden = !ok; if (ok) shown++; });
      group.node.hidden = !shown;
      any = any || shown > 0;
    });
    none.hidden = any;
  }
  after = function () {
    var target = rest && $("c-" + rest);
    if (target) { target.open = true; target.scrollIntoView({ block: "center" }); target.querySelector("summary").focus({ preventScroll: true }); }
  };
  return [title(1, "Every command"), el("section", null, el("p", { "class": "lead" }, "Open one to run it, copy it, or hang it on your board."), el("div", { "class": "finder" }, icon("search"), find), chips, none), groups.map(function (group) { return group.node; })];
}

/* ---- Key care --------------------------------------------------------------- */

function daysRing(left, days) {
  var part = Math.max(0, Math.min(1, left / days)) * 100;
  return el("div", { "class": "ring" + (left < 0 ? " over" : left < 15 ? " soon" : ""), "aria-hidden": "true" },
    svg("svg", { viewBox: "0 0 100 100", "aria-hidden": "true" }, svg("circle", { "class": "all", cx: 50, cy: 50, r: 44 }), part > 0 ? svg("circle", { "class": "left", cx: 50, cy: 50, r: 44, pathLength: 100, "stroke-dasharray": part.toFixed(1) + " 100" }) : null),
    el("b", null, String(Math.abs(left))));
}
function remind(entry) { handOver("replace-key.ics", "text/calendar", calendarFile(entry, new Date().toISOString()), "Pick Calendar. Not in the list? Save to Files, then tap the file there."); }
/* The companies whose keys oprun can test */
function keyFold(name) {
  var one = SERVICES[name], test = { id: "try", name: cut("Test " + one.company + " key", 24), color: "red", mode: "test", key: name };
  return fold(one.company, [
    el("p", null, "Its name is ", el("code", { translate: "no" }, name), one.starts.length ? [", and it starts with ", one.starts.map(function (start, at) { return [at ? " or " : "", el("code", { translate: "no" }, start)]; }), "."] : ". It does not show whose it is, so the tag below says it to oprun."),
    bar("Test this key", tagAbout(test), "slim onwall fit"), el("div", { "class": "row" }, link("Make or delete one", one.page, { "class": "btn quiet tight" }), button("Hang on my board", function () { addTag(test, true); }, { "class": "btn quiet tight" }, "plus"))
  ], { id: "k-" + name });
}
function drawCare(rest) {
  var entries = state.care.slice().sort(function (a, b) { return daysLeft(a, today()) - daysLeft(b, today()); });
  var name = el("input", { type: "text", id: "care-name", autocomplete: "off", spellcheck: "false", maxlength: 60, placeholder: "Claude key, iPhone…" }), made = el("input", { type: "date", id: "care-made", value: today(), max: today() }), where = el("input", { type: "text", id: "care-where", autocomplete: "off", spellcheck: "false", maxlength: 80, placeholder: "a-Shell, my notes script…" });
  var days = el("select", { id: "care-days" }, [[30, "30 days"], [90, "90 days"], [180, "6 months"], [365, "1 year"]].map(function (one) { return el("option", { value: one[0], selected: one[0] === 90 }, one[1]); })), error = el("p", { "class": "err", role: "alert", hidden: true });
  function add(event) {
    event.preventDefault();
    var entry = cleanCare({ name: name.value, made: made.value, days: Number(days.value), where: where.value });
    error.hidden = Boolean(entry);
    error.textContent = entry ? "" : looksLikeKey(name.value + " " + where.value) ? "That is a key itself. Write only a name for it." : !strip(name.value) ? "Give it a name." : "Pick the day you made it.";
    if (!entry) { name.focus(); return; }
    change(function (now) { now.care = now.care.filter(function (one) { return one.name !== entry.name; }).concat(entry); });
    refresh();
    toast("Noted. Add a reminder too?", "Add it", function () { remind(entry); });
  }
  after = function () {
    var target = /^k-/.test(rest) && $(rest);
    if (target) { target.open = true; target.scrollIntoView({ block: "center" }); target.querySelector("summary").focus({ preventScroll: true }); }
  };
  return [title(1, "Key care"), el("p", { "class": "lead" }, "A key is a password for your money. Replace it now and then, and at once when someone else may have seen it."),
    el("section", null, title(2, "Your keys"), entries.length ? el("ul", { "class": "list" }, entries.map(function (entry) {
      var left = daysLeft(entry, today());
      return el("li", null, el("div", { "class": "line wrap" }, daysRing(left, entry.days), el("div", { "class": "grow" }, el("b", null, entry.name),
        el("span", null, left < 0 ? (left === -1 ? "1 day late" : -left + " days late") + ". Replace it now." : left === 0 ? "Replace it today." : (left === 1 ? "1 day left" : left + " days left") + ", until " + day_(new Date(Date.parse(today() + "T00:00:00Z") + left * 864e5).toISOString().slice(0, 10)) + "."),
        el("span", { "class": "soft small" }, "Made " + day_(entry.made) + (entry.where ? ". Used in " + entry.where : "") + ".")),
        el("span", { "class": "row" }, button("Remind me", function () { remind(entry); }, { "class": "btn quiet tight" }), button("Made a new one", function () { change(function (now) { now.care.forEach(function (one) { if (one.name === entry.name) one.made = today(); }); }); refresh(); toast("Counting from today"); }, { "class": "btn quiet tight" }),
          el("button", { type: "button", "class": "iconbtn", "aria-label": "Take “" + entry.name + "” off the list", click: function () { var old = state.care; change(function (now) { now.care = now.care.filter(function (one) { return one.name !== entry.name; }); }); refresh(); toast("Off the list", "Undo", function () { change(function (now) { now.care = old; }); refresh(); }); } }, icon("cross")))));
    })) : el("p", { "class": "soft" }, "Nothing here yet. Note a key’s name and the day you made it, and this page counts the days. The key itself never goes in here."),
      fold(entries.length ? "Add another" : "Add one", el("form", { "class": "form", submit: add },
        el("div", { "class": "field" }, el("label", { "for": "care-name" }, "A name for the key"), name), el("div", { "class": "pair" }, el("div", { "class": "field" }, el("label", { "for": "care-made" }, "Made on"), made), el("div", { "class": "field" }, el("label", { "for": "care-days" }, "Replace after"), days)),
        el("div", { "class": "field" }, el("label", { "for": "care-where" }, "Where you use it (optional)"), where), error, el("div", { "class": "row" }, el("button", { type: "submit", "class": "btn main" }, "Add"))), { id: "care-add", open: !entries.length })),
    el("section", null, title(2, "If a key got out"), el("p", null, "It was in a chat, a screenshot, an email or a file you shared? Do these in order. The first one ends the danger."),
      steps(LEAK.map(function (one) { return [el("p", null, el("b", null, one[0] + ".")), el("p", { "class": "soft" }, one[1]), one[2] === "tag:test" ? testBar("slim onwall") : one[2] ? link(one[3], one[2], { "class": "btn quiet tight" }) : null]; }))),
    el("section", null, title(2, "Whose keys can be tested?"), el("p", null, "Those of " + Object.keys(SERVICES).length + " companies. Open one for its key page, or to test that key. Testing is free."),
      el("div", { "class": "folds" }, Object.keys(SERVICES).map(keyFold)))];
}

/* ---- the guides --------------------------------------------------------------- */

function guide(one) { return el("section", null, title(2, one.title), steps(one.steps), one.link ? el("p", { "class": "small" }, "From ", el("a", { href: one.link[0], rel: "noopener" }, one.link[1])) : null); }
function drawOnePassword() {
  return [title(1, "1Password and your key"), el("p", { "class": "lead" }, "Keep the key there and nowhere else. oprun works with every way of copying from it."), el("div", { "class": "two" }, ONEPASSWORD.slice(0, 2).map(guide)), el("div", { "class": "two" }, ONEPASSWORD.slice(2).map(guide))];
}
/* What it looks like in the end: the page and three tags between other apps */
function homeScreen() {
  var mine = state.tags.slice(0, 3), spots = [[null, ""], [null, ""], ["desk", "Key Desk"], [null, ""]].concat([0, 1, 2].map(function (at) { return mine[at] ? [mine[at].color, mine[at].name.length > 11 ? strip(cut(mine[at].name, 9)) + "…" : mine[at].name] : [null, ""]; }), [[null, ""]]);
  return svg("svg", { "class": "home", viewBox: "0 0 320 232", role: "img", "aria-label": "A Home Screen with Key Desk and your tags as icons" },
    svg("rect", { width: 320, height: 232, rx: 34, fill: "#123c43" }),
    spots.map(function (spot, at) {
      var x = 24 + (at % 4) * 72, y = 28 + Math.floor(at / 4) * 98;
      return svg("g", { transform: "translate(" + x + " " + y + ")" },
        svg("rect", { width: 56, height: 56, rx: 13, fill: spot[0] === "desk" ? "#e4efec" : spot[0] ? "#0b272d" : "rgba(255,255,255,.1)" }),
        spot[0] ? svg("path", { d: diamond(28, 28, 20, 21, 0.17), fill: "url(#g-" + (spot[0] === "desk" ? "red" : spot[0]) + ")" }) : null,
        spot[0] === "desk" ? svg("path", { d: "M28 20.5a4.6 4.6 0 1 0-1.5 9v8.5h3v-2.5h2.5v-3h-2.5v-3a4.6 4.6 0 0 0-1.5-9z", fill: "#fff" }) : null,
        svg("text", { x: 28, y: 73 }, exact(spot[1])));
    }));
}
function drawShortcuts() {
  return [title(1, "One tap from anywhere"), el("p", { "class": "lead" }, "Put this page on your Home Screen, or give a single tag its own icon, a Siri phrase or a button."),
    el("section", null, title(2, "This page on the Home Screen"), ALONE ? el("p", { "class": "note good" }, "You are using it right now.") : el("div", { "class": "bench" }, steps(HOMESCREEN), homeScreen()), el("p", { "class": "small soft" }, "It then opens without a connection, and iPhone keeps what it remembers.")),
    el("div", { "class": "two" }, SHORTCUTS.slice(0, 2).map(guide)), el("div", { "class": "two" }, SHORTCUTS.slice(2).map(guide)),
    el("section", null, title(2, "Links for your tags"), el("p", null, "Each link opens a-Shell and runs that one command."), el("ul", { "class": "list" }, state.tags.concat([{ id: "inst", name: "Install everything", install: true }]).map(function (tag) {
      return el("li", null, el("div", { "class": "line" }, el("b", { "class": "grow" }, tag.name), button("Copy the link", function () { copy(shellLink(tag.install ? installLines("all", "", false) : tagLines(tag, "").lines), "Copied. Paste it into Open URLs."); }, { "class": "btn quiet tight" }, "copy")));
    })))];
}

/* ---- Proof ---------------------------------------------------------------------- */

function hex(buffer) { return [].map.call(new Uint8Array(buffer), function (byte) { return ("0" + byte.toString(16)).slice(-2); }).join(""); }
/* The programs on this site, and the list each installer compares them with */
var PRINTS = [
  { name: "oprun", file: "../oprun/oprun.py", list: "../oprun/version.json", read: function (text) { return JSON.parse(text).sha256; } },
  { name: "claudekey", file: "../claudekey/claudekey.py", list: "../claudekey/install.sh", read: function (text) { return (/^CK_SHA="([0-9a-f]{64})"$/m.exec(text) || [])[1]; } },
  { name: "ictrl-ocr", file: "../ictrl/ictrl_ocr.py", list: "../tools.json", read: function (text) { return JSON.parse(text)["ictrl-ocr"].sha256; } },
  { name: "OCR Plus", file: "../ocr/ocr_plus.py", list: "../ocr/version.json", read: function (text) { return JSON.parse(text).sha256; } },
  { name: "mytools", file: "../mytools.py", list: "../tools.json", read: function (text) { return JSON.parse(text).mytools.sha256; } }
];
function drawProof() {
  var rows = {}, told = el("p", { "class": "small soft", "aria-live": "polite" }), code = el("div", { "class": "code", translate: "no", tabindex: "0", role: "region", "aria-label": "oprun.py, line by line" }), tour = el("div", { "class": "folds" });
  function get(name, kind) { return fetch(name, { cache: "no-store" }).then(function (answer) { if (!answer.ok) throw new Error("no file"); return answer[kind](); }); }
  function check() {
    if (!(window.crypto && crypto.subtle)) { told.textContent = "This browser cannot work out fingerprints here. Open the page in Safari."; return; }
    told.textContent = "Getting the files …";
    Promise.all(PRINTS.map(function (one) {
      var row = rows[one.name];
      row.pill.className = "pill";
      row.pill.textContent = "Checking …";
      return Promise.all([get(one.list, "text").then(one.read), get(one.file, "arrayBuffer").then(function (data) { return crypto.subtle.digest("SHA-256", data); }).then(hex)]).then(function (prints) {
        if (!/^[0-9a-f]{64}$/.test(prints[0])) throw new Error("no fingerprint");
        var same = prints[0] === prints[1];
        row.pill.className = "pill " + (same ? "good" : "bad");
        row.pill.textContent = same ? "Same" : "Different";
        row.print.textContent = prints[1];
        return same;
      }).catch(function () { row.pill.textContent = "Not loaded"; return null; });
    })).then(function (answers) {
      told.textContent = answers.every(function (one) { return one === true; }) ? "All " + PRINTS.length + " programs are exactly the ones their installers expect."
        : answers.indexOf(false) >= 0 ? "One program is not the one its installer expects. That happens for a few minutes while a new version goes online. If it still says so in an hour, do not install."
        : "Some files could not be loaded. Check the internet connection and try again.";
    });
  }
  function showCode() {
    get("../oprun/oprun.py", "text").then(function (text) {
      var lines = text.replace(/\n$/, "").split("\n");
      code.replaceChildren();
      put(code, lines.map(function (line) { return el("i", null, exact(line || " ")); }));
      put(tour, TOUR.map(function (one) {
        var at = lines.indexOf(one[0]);
        if (at < 0) return null;
        return el("button", { type: "button", "class": "line go", click: function () {
          var end = at + 1;
          while (end < lines.length && !/^\S/.test(lines[end])) end++;
          [].forEach.call(code.children, function (node, line) { node.classList.toggle("on", line >= at && line < end); });
          code.scrollTo({ top: code.children[at].offsetTop - 12, left: 0, behavior: calm() ? "auto" : "smooth" });
          if (window.innerWidth < 960) code.scrollIntoView({ block: "nearest", behavior: calm() ? "auto" : "smooth" });
        } }, el("span", { "class": "grow" }, el("b", null, one[1]), el("span", { "class": "soft" }, one[2])), el("span", { "class": "small soft num" }, "Line " + (at + 1)));
      }));
    }).catch(function () { code.replaceChildren(el("i", null, "The code could not be loaded. Check the internet connection.")); });
  }
  after = showCode;
  var report = FACTS.report;
  return [title(1, "Do not take my word for it"), el("p", { "class": "lead" }, "oprun is one file of plain Python. Here is what it does with your key, the code itself, and a check of the files the installers use."),
    el("section", null, title(2, "Where your key goes"), el("ol", { "class": "way" }, JOURNEY.map(function (one, at) { return el("li", null, el("span", { "class": "stop" }, icon(["lock", "copy", "desk", "lines", "out", "check"][at])), el("div", null, title(3, one[0]), el("p", null, one[1]), el("p", { "class": "small soft" }, "Who can see it: " + one[2]))); }))),
    el("section", null, title(2, "Are the files the right ones?"), el("p", null, "A fingerprint changes when a single letter of a file changes. Each installer compares it before it uses the file. This button does the same with the site’s copies, right now."),
      el("ul", { "class": "list" }, PRINTS.map(function (one) { var row = rows[one.name] = { pill: el("span", { "class": "pill" }, "Not checked"), print: el("span", { "class": "hash soft", translate: "no" }) }; return el("li", null, el("div", { "class": "line" }, el("div", { "class": "grow" }, el("b", { translate: "no" }, one.name), row.print), row.pill)); })),
      el("div", { "class": "row" }, button("Check them now", check, { "class": "btn main" })), told),
    el("section", null, title(2, "Read the code"), el("p", null, "Tap a point to jump to its lines."), el("div", { "class": "bench" }, tour, el("div", { "class": "stick" }, code))),
    el("div", { "class": "two" },
      el("section", null, title(2, "What a-Shell itself keeps"), el("p", { "class": "soft" }, "a-Shell saves three things when you leave it. None of them has your key."), el("ul", { "class": "list" }, KEPT.map(function (one) { return el("li", null, el("div", { "class": "stack" }, el("b", null, one[0]), el("p", { "class": "soft" }, one[1]))); }))),
      el("section", null, title(2, "How it was tested"), el("p", { "class": "soft" }, "On a computer, with a stand-in for a-Shell, on " + day_(report.date) + ". Not on an iPhone yet, so your first tap is a first for it too."),
        el("table", null, el("tbody", null, [["Tests of oprun and its installer", report.oprun], ["Tests of claudekey", report.claudekey], ["Checks of this page", report.page + report.browser], ["Practice compared with the real program", report.practice], ["Bugs planted on purpose, to test the tests", report.planted], ["of those, caught", report.caught]].map(function (one) { return el("tr", null, el("th", { scope: "row" }, one[0]), el("td", { "class": "num" }, new Intl.NumberFormat().format(one[1]))); }))),
        report.caught < report.planted ? el("p", { "class": "small soft" }, "The others changed nothing that matters.") : null),
      el("section", null, title(2, "Where to read on"), el("ul", { "class": "list" }, PLACES.map(function (one) { return el("li", null, el("a", { "class": "line go", href: one[0], rel: /^https:/.test(one[0]) ? "noopener" : null }, icon("lines"), el("span", { "class": "grow" }, el("b", { translate: "no" }, one[1]), el("span", { "class": "soft" }, one[2])), icon("out"))); }))))];
}

/* ---- What's new, Settings --------------------------------------------------------- */

function drawNews() {
  var old = outdated();
  return [title(1, "What’s new"), el("p", { "class": "lead" }, !state.seen ? "Install everything brings the newest of each tool." : old.length ? "There is something newer than what you have: " + listed(old.map(function (tool) { return tool.name + " " + LATEST[tool.name]; })) + "." : "Nothing on your iPhone needs an update."),
    old.length ? bar("Update everything", installAbout("all"), "onwall") : null,
    el("section", null, NEWS.map(function (one) { return el("div", { "class": "version" }, el("h2", { translate: "no" }, one[0] + " " + one[1]), el("p", { "class": "small soft" }, one[2]), todo(one[3])); })),
    el("p", { "class": "small soft" }, "This page: " + FACTS.page + ", build " + FACTS.build + ".")];
}

function radios(name, label, now, choices, pick) {
  return el("fieldset", null, el("legend", null, label), el("div", { "class": "seg" }, choices.map(function (one) { return el("label", null, el("input", { type: "radio", name: name, value: one[0], checked: one[0] === now, change: function () { pick(one[0]); } }), one[1]); })));
}
function drawSettings() {
  return [title(1, "Settings"),
    el("section", { "class": "form" }, title(2, "How it looks"),
      radios("night", "Day or night", state.night, [["auto", "Like iPhone"], ["off", "Day"], ["on", "Night"]], function (value) { change(function (now) { now.night = value; }); }),
      radios("size", "Text size", state.size, [["normal", "Normal"], ["big", "Larger"], ["huge", "Largest"]], function (value) { change(function (now) { now.size = value; }); })),
    el("section", null, title(2, "The Install tag"), chooser(function () {})),
    el("section", null, title(2, "What this page remembers"), el("p", null, state.tags.length + (state.tags.length === 1 ? " tag, " : " tags, ") + state.log.length + (state.log.length === 1 ? " answer from a-Shell and " : " answers from a-Shell and ") + state.care.length + (state.care.length === 1 ? " key name. " : " key names. ") + (remembers ? "All of it is in this browser only. Nothing is sent anywhere, and there is no counter of visitors." : "This browser is not keeping it, so it goes when you close the page.")),
      el("div", { "class": "row" }, button("Save as a file", saveFile, { "class": "btn quiet" }), button("Erase", function () {
        ask("Erase what this page remembers?", "Your tags, the answers and the list of key names go away. Nothing changes in a-Shell or 1Password.", "Erase", function () {
          try { localStorage.removeItem(MEMORY); sessionStorage.removeItem(DRAFT); } catch (error) { /* nothing was kept then */ }
          state = cleanState(null);
          dressPage();
          refresh();
          toast("Erased");
        }, true);
      }, { "class": "btn danger" }))),
    el("section", null, title(2, "This page"), el("p", null, "Version " + FACTS.page + ", build " + FACTS.build + ". It works without a connection once it has been open."), el("div", { "class": "row" }, button("Look for an update", function () { lookForUpdate(true); }, { "class": "btn quiet" })))];
}

/* ---- pages, the bar and getting around ----------------------------------------------- */

var PAGES = [
  { id: "desk", name: "Desk", icon: "desk", about: "Install, test your key, see the answers", draw: drawDesk },
  { id: "tags", name: "Tags", icon: "tags", about: "Your own one-tap buttons for a-Shell", draw: drawTags },
  { id: "practice", name: "Practice", icon: "practice", about: "Try oprun here with a pretend key", draw: drawPractice },
  { id: "fix", name: "Fix it", icon: "fix", about: "Paste what a-Shell said, get the next step", draw: drawFix },
  { id: "more", name: "More", icon: "more", draw: drawMore },
  { id: "tools", name: "Tools", icon: "tools", about: "The seven tools: what each one does, and a tap to start it", draw: drawTools },
  { id: "commands", name: "Commands", icon: "lines", about: "Every command of all seven tools", draw: drawCommands },
  { id: "care", name: "Key care", icon: "care", about: "Test any company’s key, replace it in time, and what to do if one got out", draw: drawCare },
  { id: "1password", name: "1Password", icon: "lock", about: "Save a key there and copy it in one tap", draw: drawOnePassword },
  { id: "shortcuts", name: "Shortcuts", icon: "wand", about: "Home Screen, Siri, Action button, Back Tap", draw: drawShortcuts },
  { id: "proof", name: "Proof", icon: "proof", about: "Follow your key, read the code, check the files", draw: drawProof },
  { id: "news", name: "What’s new", icon: "news", about: "Every version and what changed", draw: drawNews },
  { id: "settings", name: "Settings", icon: "gear", about: "Day or night, text size, backup, erase", draw: drawSettings }
];
var HIDDEN = { restore: { id: "restore", name: "Restore", draw: drawRestore, tab: "tags" } };
var here = { page: "", rest: "" }, after = null, drawn = false, places = {}, byTap = false, spot = 0;

/* Somebody is typing or reading something opened. The page is then not drawn again by itself. */
function busy() { return Boolean(document.querySelector("main details[open] input:focus, main input[type=text]:focus, main textarea:focus, main .list details[open], dialog[open]")); }
function calm() { return Boolean(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches); }
function findPage(id) { return has(HIDDEN, id) ? HIDDEN[id] : PAGES.filter(function (one) { return one.id === id; })[0]; }

function paint() {
  var main = $("main"), one = findPage(here.page);
  after = null;
  main.replaceChildren();
  put(main, one.draw(here.rest));
  main.setAttribute("data-page", one.id);
  if (after) after();
  drawn = true;
}
/* Draw the same page again, and stay where the reader is, with everything open that was open */
function refresh() {
  function folds() { return [].slice.call(document.querySelectorAll("main details")); }
  function nameOf(one) { return one.firstChild.textContent; }
  var at = window.scrollY, focused = document.activeElement && document.activeElement.id, unfolded = folds().filter(function (one) { return one.open; }).map(nameOf);
  paint();
  folds().forEach(function (one) { if (unfolded.indexOf(nameOf(one)) >= 0) one.open = true; });
  window.scrollTo(0, at);
  var again = focused && $(focused);
  if (again && again !== document.activeElement) again.focus({ preventScroll: true });
}

function go(hash, tapped) {
  var text = String(hash).replace(/^#/, "");
  if (text === "main") { $("main").focus(); return; }
  if (/^r(-|%2d)[0-9]/i.test(text)) {
    var heard = hear(text);
    try { history.replaceState(null, "", "#desk"); } catch (error) { /* the address keeps the answer, which does no harm */ }
    text = "desk";
    if (!heard) toast("That address has no answer this page knows");
    tapped = true;
  }
  try { text = decodeURIComponent(text); } catch (error) { text = ""; }
  var cut_ = text.indexOf("/"), id = cut_ < 0 ? text : text.slice(0, cut_), rest = cut_ < 0 ? "" : text.slice(cut_ + 1), first = !here.page;
  if (here.page) places[here.page + "/" + here.rest] = spot;
  if (!findPage(id)) { id = "desk"; rest = ""; }
  var turned = here.page !== id;
  here = { page: id, rest: rest };
  if (turned) arranging = false;
  quietly(paint);
  var one = findPage(id);
  document.title = id === "desk" ? "Key Desk: seven tools, one tap" : one.name + ", Key Desk";
  [].forEach.call(document.querySelectorAll("#tabs a"), function (node) {
    if (node.getAttribute("data-page") === (one.tab || id) || (node.classList.contains("narrow") && PAGES.indexOf(one) > 4)) node.setAttribute("aria-current", "page"); else node.removeAttribute("aria-current");
  });
  if (rest && /^(fix|commands|care)$/.test(id)) return;   /* these scroll to the entry by themselves */
  window.scrollTo(0, tapped || first ? 0 : places[id + "/" + rest] || 0);
  if (!first && !(id === "practice" && !turned)) $("main").focus({ preventScroll: true });
}
/* A mistake in one page must not take the others with it */
function quietly(draw) {
  try { draw(); } catch (error) {
    var main = $("main");
    main.replaceChildren();
    put(main, [title(1, "This page did not open"), el("p", { "class": "lead" }, "Something in it went wrong. The others still work."), el("p", { "class": "small mono" }, String(error && error.message)), el("div", { "class": "row" }, link("Go to the Desk", "#desk", { "class": "btn main" }, "right"), button("Load it again", function () { location.reload(); }))]);
    if (window.console) console.error(error);
  }
}

function dressPage() {
  var dark = state.night === "on" || (state.night === "auto" && Boolean(window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches)), root = document.documentElement;
  root.setAttribute("data-night", dark ? "on" : "off");
  if (state.size === "normal") root.removeAttribute("data-size"); else root.setAttribute("data-size", state.size);
  [].forEach.call(document.querySelectorAll('meta[name="theme-color"]'), function (node) { node.content = dark ? "#0b1c21" : "#e4efec"; });
  var night = $("night"), have = $("have"), old = outdated();
  night.querySelector("use").setAttribute("href", dark ? "#i-sun" : "#i-moon");
  night.setAttribute("aria-label", dark ? "Switch to day" : "Switch to night");
  have.replaceChildren();
  if (newer) { have.hidden = false; have.className = "have old new"; have.href = "#news"; put(have, ["There is a newer page. Load it"]); }
  else if (state.seen) {
    have.hidden = false;
    have.href = "#desk";
    have.className = "have" + (old.length ? " old" : "");
    put(have, old.length ? [old.length === 1 ? "1 update" : old.length + " updates"] : [icon("check"), TOOLS.filter(function (tool) { return mineOf(tool.name).version; }).length + " of " + TOOLS.length + " tools"]);
  } else have.hidden = true;
}

var newer = false, asked_ = 0;
function lookForUpdate(tell) {
  if (!tell && Date.now() - asked_ < 6e5) return;
  asked_ = Date.now();
  if (!window.fetch) return;
  fetch("version.json", { cache: "no-store" }).then(function (answer) { if (!answer.ok) throw new Error("no file"); return answer.json(); }).then(function (live) {
    if (live && typeof live.build === "string" && live.build !== FACTS.build) {
      newer = true;
      dressPage();
      if (tell) toast("There is a newer page", "Load it", function () { location.reload(); });
    } else if (tell) toast("This is the newest page");
  }).catch(function () { if (tell) toast("The site could not be reached"); });
  lookForVersions();
}

/* The other tools get newer versions between two builds of this page. Only a higher number counts, and nobody loses what they are typing. */
function lookForVersions() {
  function read(name, kind) { return fetch(name, { cache: "no-store" }).then(function (answer) { return answer.ok ? answer[kind]() : null; }).catch(function () { return null; }); }
  Promise.all([read("../tools.json", "json"), read("../ocr/version.json", "json"), read("../claudekey/install.sh", "text"), read("../oprun/version.json", "json")]).then(function (found) {
    var now = versionsFrom(found[0], found[1], found[2], found[3]), changed = Object.keys(now).filter(function (name) { return compareVersions(now[name], LATEST[name]) > 0; });
    changed.forEach(function (name) { LATEST[name] = now[name]; });
    if (changed.length) dressPage();
    if (changed.length && /^(desk|tools|news)$/.test(here.page) && !busy()) refresh();
  });
}

function build() {
  var nav = $("tabs");
  PAGES.forEach(function (one, at) {
    nav.appendChild(el("a", { href: "#" + one.id, "data-page": one.id, "class": one.id === "more" ? "narrow" : at > 4 ? "wide" + (at === 5 ? " gap" : "") : "" }, icon(one.icon), el("span", null, one.name)));
    if (one.id === "more") nav.appendChild(el("a", { href: "#more", "data-page": "more", "class": "wide" }, icon("search"), el("span", null, "Search")));
  });
  $("night").addEventListener("click", function () { var dark = document.documentElement.getAttribute("data-night") === "on"; change(function (now) { now.night = dark ? "off" : "on"; }); });
  $("have").addEventListener("click", function (event) { if (newer) { event.preventDefault(); location.reload(); } });
  document.addEventListener("click", function (event) {
    var node = event.target.closest && event.target.closest('a[href^="#"]');
    if (!node) return;
    byTap = true;
    if (node.getAttribute("href") === "#main") { event.preventDefault(); $("main").focus(); byTap = false; }
    else if (node.getAttribute("href") === location.hash) { byTap = false; window.scrollTo({ top: 0, behavior: calm() ? "auto" : "smooth" }); }
  });
  window.addEventListener("scroll", function () { spot = window.scrollY; }, { passive: true });
  window.addEventListener("hashchange", function () { var tapped = byTap; byTap = false; go(location.hash, tapped); });
  window.addEventListener("storage", function (event) {
    if (event.key !== MEMORY && event.key !== null) return;
    var before = state.log[0], heard;
    state = load() || state;
    dressPage();
    heard = state.log[0];
    if (heard && state.fresh && (!before || before.at !== heard.at)) toast("a-Shell answered: " + verdict(heard.said, heard.label).title, here.page === "desk" ? "" : "See it", function () { location.hash = "#desk"; });
    if ((/^(desk|settings|care)$/.test(here.page) || (here.page === "tags" && !here.rest)) && !busy()) refresh();
  });
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState !== "visible") { clearTimeout(opening); return; }
    lookForUpdate(false);
    if (here.page === "desk" && (state.pending || state.fresh)) refresh();
  });
  window.addEventListener("pagehide", function () { clearTimeout(opening); });
  if (window.matchMedia) { var night = matchMedia("(prefers-color-scheme: dark)"); if (night.addEventListener) night.addEventListener("change", dressPage); }
}

(function () {
  state = load() || cleanState(null);
  try { history.scrollRestoration = "manual"; } catch (error) { /* the browser then scrolls by itself */ }
  build();
  dressPage();
  go(location.hash, true);
  lookForUpdate(false);
  if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("sw.js").catch(function () { /* the page works without it */ });
})();
