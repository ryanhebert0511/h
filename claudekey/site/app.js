(function () {
  "use strict";
  var doc = document, root = doc.documentElement;
  var TOOL = "python3 ~/Documents/claudekey.py";
  var SAFE = /^[A-Za-z0-9 ._,~\/-]+$/;
  function $(id) { return doc.getElementById(id); }
  function all(selector, within) { return [].slice.call((within || doc).querySelectorAll(selector)); }
  function link(command) { return "ashell:" + encodeURIComponent(command); }
  function make(tag, className, text) {
    var node = doc.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }
  function commas(value) { return Math.round(value).toLocaleString("en-US"); }

  /* Small things this browser remembers: theme, text size, ticks and saved buttons. Nothing else is kept. */
  function recall(name, fallback) {
    try { var kept = localStorage.getItem("claudekey-" + name); return kept === null ? fallback : JSON.parse(kept); } catch (error) { return fallback; }
  }
  function keep(name, value) {
    try { localStorage.setItem("claudekey-" + name, JSON.stringify(value)); } catch (error) { /* not remembered here */ }
  }

  /* Copy with a fallback: where the clipboard is refused, the text is selected for a manual copy. */
  function copy(text, said, done, box) {
    function fail() {
      if (box) { box.value = text; box.hidden = false; box.focus(); box.select(); }
      said.textContent = box ? "Copy did not work here. The code is selected below: tap Copy on it." : "Copy did not work here. Press and hold the text, then tap Copy.";
    }
    try { navigator.clipboard.writeText(text).then(function () { said.textContent = done; }, fail); } catch (error) { fail(); }
  }
  function showBox(text) { copy(text, $("copied"), "", $("source")); }
  $("copy").addEventListener("click", function () {
    var bytes = Uint8Array.from(atob($("packed").textContent.trim()), function (c) { return c.charCodeAt(0); });
    var text = new TextDecoder("utf-8").decode(bytes);
    if (!navigator.clipboard) { showBox(text); return; }
    copy(text, $("copied"), "Copied. Now open a-Shell and type the two lines below.", $("source"));
  });
  $("copy-shortcut").addEventListener("click", function () {
    copy($("shortcut-line").textContent, $("shortcut-said"), "Copied. Paste it into the Execute Command action.");
  });

  /* A key pasted into any box here is taken out at once, before anything on the page reads it. */
  doc.addEventListener("input", function (event) {
    var box = event.target, found = box && typeof box.value === "string" && /sk-ant-[A-Za-z0-9_-]{20,}/.test(box.value.replace(/[\r\n]+/g, ""));
    if (found) { box.value = ""; }
    $("key-guard").hidden = !found;
    $("key-guard").textContent = found ? "That was an API key, so the box was emptied. It was not sent or kept. Paste the key only in a-Shell." : "";
  }, true);
  doc.addEventListener("click", function () { $("key-guard").hidden = true; }, true);

  /* A link that is switched off does nothing, by tap or by keyboard. */
  doc.addEventListener("click", function (event) {
    var node = event.target;
    while (node && node !== doc) {
      if (node.nodeName === "A" && node.getAttribute("aria-disabled") === "true") { event.preventDefault(); return; }
      node = node.parentNode;
    }
  });

  /* Tabs. Old links to #cost, #fix and #more still land in the right place. */
  var tabs = all("section.tab"), navs = all("nav.tabs a");
  var moved = { cost: ["tools", "cost"], fix: ["help"], more: ["help"] };
  function show(name) {
    if (moved[name]) { if (moved[name][1]) { pickTool(moved[name][1]); } name = moved[name][0]; }
    if (!tabs.some(function (tab) { return tab.id === name; })) { name = "home"; }
    tabs.forEach(function (tab) { tab.classList.toggle("on", tab.id === name); });
    doc.body.setAttribute("data-tab", name);
    navs.forEach(function (a) {
      var on = a.getAttribute("href") === "#" + name;
      a.classList.toggle("on", on);
      if (on) { a.setAttribute("aria-current", "page"); } else { a.removeAttribute("aria-current"); }
    });
    return name;
  }
  function pickTool(name) {
    all("#tool-pick .chip").forEach(function (chip) { chip.setAttribute("aria-pressed", String(chip.getAttribute("data-tool") === name)); });
    all(".tool").forEach(function (panel) { panel.hidden = panel.id !== "tool-" + name; });
  }
  all("#tool-pick .chip").forEach(function (chip) {
    chip.addEventListener("click", function () { pickTool(chip.getAttribute("data-tool")); });
  });
  root.classList.add("js");
  function setHash(name) { try { history.replaceState(null, "", "#" + name); } catch (error) { /* stays as it is */ } }
  function fromHash() {
    if (takeResult(location.hash)) { setHash("home"); }
    show((location.hash || "#home").slice(1));
    window.scrollTo(0, 0);
  }
  window.addEventListener("hashchange", fromHash);
  function goTo(tab, node, before) {
    show(tab);
    if (location.hash !== "#" + tab) { setHash(tab); }
    if (before) { before(); }
    if (node) {
      node.scrollIntoView({ block: "start" });
      node.classList.add("flash");
      setTimeout(function () { node.classList.remove("flash"); }, 1600);
    }
  }

  /* Theme and text size */
  var themes = ["auto", "light", "dark"], theme = recall("theme", "auto");
  if (themes.indexOf(theme) < 0) { theme = "auto"; }
  function paint() {
    if (theme === "auto") { root.removeAttribute("data-theme"); } else { root.setAttribute("data-theme", theme); }
    $("theme").textContent = "Theme: " + theme;
  }
  $("theme").addEventListener("click", function () {
    theme = themes[(themes.indexOf(theme) + 1) % themes.length];
    keep("theme", theme);
    paint();
  });
  paint();
  var sizes = [100, 112.5, 125, 140], size = recall("size", 0);
  if (typeof size !== "number" || sizes[size] === undefined) { size = 0; }
  function resize(step) {
    size = Math.max(0, Math.min(sizes.length - 1, size + step));
    root.style.fontSize = sizes[size] + "%";
    $("size-down").disabled = size === 0;
    $("size-up").disabled = size === sizes.length - 1;
    if (step) { keep("size", size); }
  }
  $("size-down").addEventListener("click", function () { resize(-1); });
  $("size-up").addEventListener("click", function () { resize(1); });
  resize(0);

  /* Setup progress: five ticks on the Setup steps. A result from a-Shell fills them in by itself. */
  function cleanSteps(kept) { return [1, 2, 3, 4, 5].map(function (n) { return Array.isArray(kept) && kept[n - 1] === true; }); }
  var steps = cleanSteps(recall("steps", []));
  function progress() {
    var done = steps.filter(Boolean).length, next = steps.indexOf(false) + 1;
    all("input[data-step]").forEach(function (box) { box.checked = steps[Number(box.getAttribute("data-step")) - 1]; });
    [1, 2, 3, 4, 5].forEach(function (n) { $("step-" + n).classList.toggle("done", steps[n - 1]); });
    $("progress-bar").firstElementChild.style.width = (done * 20) + "%";
    $("progress-text").textContent = done === 5 ? "All five done. You are set up." : done + " of 5 done.";
    $("next-step").textContent = done === 5 ? "Read a screenshot" : "Go to step " + next;
    $("next-step").setAttribute("data-go", "step-" + (done === 5 ? 6 : next));
  }
  all("input[data-step]").forEach(function (box) {
    box.addEventListener("change", function () {
      steps[Number(box.getAttribute("data-step")) - 1] = box.checked;
      keep("steps", steps);
      progress();
    });
  });
  $("next-step").addEventListener("click", function (event) {
    event.preventDefault();
    goTo("setup", $($("next-step").getAttribute("data-go")));
  });
  progress();

  /* The result. When setup ends, a-Shell opens this page with a few words after the # in the address.
     Only words on these two lists are accepted; anything else is ignored. */
  var CONSOLE = { key: "https://platform.claude.com/keys/api-keys", billing: "https://platform.claude.com/settings/billing" };
  var SAVED = ["valid", "busy", "billing", "spend_limit", "no_permission"];
  var KEY = {
    valid: ["ok", "Your key is saved and works", "Claude's servers accepted it. Every new a-Shell window has it."],
    busy: ["ok", "Your key is saved", "Claude's servers asked for a short wait. Nothing is wrong with the key."],
    billing: ["look", "Your key is saved, but the account needs credit", "Add credit, or claim the API credits in a Max, Ultra or Team plan. Then tap Check again.", "Open Billing", CONSOLE.billing],
    spend_limit: ["look", "Your key is saved, but a spend limit is used up", "Raise it under Limits in the Claude Console, or wait until it starts over.", "Open Billing", CONSOLE.billing],
    no_permission: ["look", "Your key is saved, but its workspace blocks the check", "Send one tiny test below. If that fails too, make a key in another workspace.", "Make another key", CONSOLE.key],
    none: ["todo", "No key yet", "Make one, tap Copy, come back here and tap the red tag.", "Make a key", CONSOLE.key],
    blocked: ["fix", "iPhone did not allow the paste", "Tap the red tag again. When iPhone asks, tap Allow Paste."],
    shape: ["fix", "What was copied is not a whole key", "Copy the key again. It starts with sk-ant-. Then tap the red tag.", "Open the keys page", CONSOLE.key],
    not_saved: ["fix", "The key works but could not be saved", "Free some space under Settings, General, iPhone Storage. Then tap the red tag."],
    bad_key: ["fix", "Claude's servers do not know this key", "It was mistyped, deleted or has expired. Make a new one, copy it, then tap the red tag.", "Make a new key", CONSOLE.key],
    needs_workspace: ["fix", "This key is for the whole organization", "Make another one with Scope set to one workspace, copy it, then tap the red tag.", "Make another key", CONSOLE.key],
    rejected: ["look", "Claude's servers turned the check down", "This is often a spend limit or no credit. Look at Billing, then tap Check again.", "Open Billing", CONSOLE.billing],
    service_down: ["look", "Claude's servers are busy or down", "Nothing is wrong on your side. Wait a few minutes, then tap Check again."],
    offline: ["look", "The phone could not reach Claude's servers", "Check Wi-Fi or cellular, then tap Check again."],
    timeout: ["look", "The connection was too slow", "Move to a better signal, then tap Check again."],
    cut_off: ["look", "The connection dropped half way", "Tap Check again. If it repeats, try another Wi-Fi or switch a VPN off."],
    tls: ["look", "The secure connection failed", "Set the date and time to automatic in Settings, then tap Check again."],
    unexpected: ["look", "Claude's servers sent something unexpected", "Tap Check again. If it repeats, run Full check and paste the report to Claude."]
  };
  var TESTED = { ok: "Claude answered a real message", none: "The test needs a saved key first", no_model: "This key cannot use any model that fits", capped: "Your own monthly limit stopped the test" };
  var PAGE_VERSION = doc.body.getAttribute("data-version");
  var GO_LINK = $("go").getAttribute("href"), READ_LINK = $("t-latest").getAttribute("href");
  function has(list, word) { return Object.prototype.hasOwnProperty.call(list, word); }
  function older(a, b) {
    var x = a.split(".").map(Number), y = b.split(".").map(Number), i;
    for (i = 0; i < 3; i += 1) { if (x[i] !== y[i]) { return x[i] < y[i]; } }
    return false;
  }
  function cleanLast(kept) {
    var ok = kept && typeof kept === "object" && typeof kept.version === "string" && /^\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(kept.version) && typeof kept.passed === "number" && typeof kept.total === "number" &&
      kept.passed >= 0 && kept.passed <= kept.total && kept.total < 1000 && (kept.plus === "ok" || kept.plus === "problem") && typeof kept.key === "string" && has(KEY, kept.key);
    if (!ok) { return null; }
    return { version: kept.version, passed: kept.passed, total: kept.total, plus: kept.plus, key: kept.key, at: typeof kept.at === "number" && kept.at > 0 && kept.at < 8e15 ? kept.at : 0,
      tested: typeof kept.tested === "string" && (has(TESTED, kept.tested) || has(KEY, kept.tested)) ? kept.tested : "" };
  }
  var last = cleanLast(recall("last", null));
  function takeResult(hash) {
    var words = "", m, found;
    try { words = decodeURIComponent(String(hash).slice(1)); } catch (error) { return false; }
    m = /^setup-(\d{1,3}\.\d{1,3}\.\d{1,3})-(\d{1,3})-(\d{1,3})-(ok|problem)-([a-z_]{2,20})$/.exec(words);
    if (m) {
      found = cleanLast({ version: m[1], passed: Number(m[2]), total: Number(m[3]), plus: m[4], key: m[5], at: Date.now(), tested: "" });
      if (!found) { return false; }
      if (last && last.version === found.version && !found.total) { found.passed = last.passed; found.total = last.total; }  /* the practice run was not repeated */
      if (last && last.tested === "ok" && found.key === "valid") { found.tested = "ok"; }
      last = found;
    } else {
      m = /^tested-([a-z_]{2,20})$/.exec(words);
      if (!m || !last || !(has(TESTED, m[1]) || has(KEY, m[1]))) { return false; }
      last.tested = m[1]; last.at = Date.now();
      if (m[1] === "ok") { last.key = "valid"; } else if (has(KEY, m[1]) && m[1] !== "valid") { last.key = m[1]; }
    }
    keep("last", last);
    var saved = SAVED.indexOf(last.key) >= 0;
    steps = [true, last.passed === last.total, saved || last.key === "not_saved", saved, last.key === "valid" && last.plus === "ok" && last.passed === last.total];
    keep("steps", steps);
    progress();
    drawResult();
    return true;
  }
  function icon(name) { var node = doc.createElementNS("http://www.w3.org/2000/svg", "svg"), use = doc.createElementNS("http://www.w3.org/2000/svg", "use"); node.setAttribute("class", "ico"); node.setAttribute("aria-hidden", "true"); use.setAttribute("href", "#i-" + name); node.appendChild(use); return node; }
  function facts() {
    var ran = last.total > 0, good = last.passed === last.total, key = KEY[last.key], list = [];
    list.push([good ? "ok" : "fix", "claudekey " + last.version + (good ? " is installed" : " has a problem"),
      ran ? "Its practice run passed " + last.passed + " of " + last.total + "." + (good ? "" : " Tap the red tag to install it again.") : "The practice run was not repeated this time."]);
    list.push(last.plus === "ok" ? ["ok", "OCR Plus is installed", "It reads screenshots on the phone with no paid requests."] : ["fix", "OCR Plus did not install", "Tap the red tag to try it again."]);
    list.push([key[0], key[1], key[2]]);
    if (last.tested) {
      list.push(last.tested === "ok" ? ["ok", TESTED.ok, "The key works from end to end."]
        : ["fix", "The tiny test did not go through", (has(TESTED, last.tested) ? TESTED[last.tested] : KEY[last.tested][1]) + "."]);
    } else if (SAVED.indexOf(last.key) >= 0) { list.push(["todo", "No real message sent yet", "One tiny test proves the key from end to end. It costs a fraction of a cent."]); }
    return list;
  }
  function drawResult() {
    var tag = { title: "Set up everything", sub: "Tap Open, then Allow Paste", href: GO_LINK, ready: false };
    var head = "Copy your key. Tap the tag.", text = "The tag installs everything in a-Shell, checks your Claude key, saves it, and brings you back here with the result.";
    $("result").hidden = !last;
    $("before").hidden = false;
    $("n-1").textContent = "1";
    if (last) {
      var broken = last.plus !== "ok" || last.passed !== last.total, old = older(last.version, PAGE_VERSION), key = KEY[last.key], saved = SAVED.indexOf(last.key) >= 0;
      var needsKey = ["none", "shape", "bad_key", "needs_workspace"].indexOf(last.key) >= 0, ready = last.key === "valid" || last.key === "busy";
      if (!broken && !old) { tag.href = link(TOOL + " go"); }
      if (needsKey) { tag.title = "Finish with my key"; tag.sub = "Copy it first, then tap here"; head = last.key === "none" ? "One thing left: your key." : "This key needs another try."; }
      else if (last.key === "blocked") { tag.title = "Try again"; tag.sub = "Tap Allow Paste when it asks"; head = "Almost. Allow the paste."; }
      else if (last.key === "not_saved") { tag.title = "Try again"; tag.sub = "Free some storage first"; head = "The key was not saved."; }
      else if (broken) { tag.title = "Repair it"; tag.sub = "Installs both tools again"; head = "One part needs another try."; }
      else if (old) { tag.title = "Update now"; tag.sub = "From " + last.version + " to " + PAGE_VERSION; head = "A newer version is ready."; }
      else if (!ready) { tag.title = "Check again"; tag.sub = "Nothing is installed twice"; head = saved ? "Saved. One thing to look at." : "Almost there."; }
      else { tag = { title: "Read my newest screenshot", sub: "One paid request, shown as a chat", href: READ_LINK, ready: true }; head = "You are set up."; }
      text = tag.ready ? "In Photos, tap Share, Save to Files, a-Shell. Then tap the tag to read it."
        : broken && !needsKey && last.key !== "blocked" && last.key !== "not_saved" ? "The list below says which part. Your saved key stays where it is."
          : old && tag.title === "Update now" ? "The tag brings both tools up to date. Your saved key stays where it is." : key[2];
      $("before").hidden = !needsKey;
      $("n-1").textContent = "";
      $("n-1").appendChild(icon("ok"));
      $("result").className = "panel" + (tag.ready ? "" : key[0] === "fix" || broken ? " stop" : " look");
      $("result-title").textContent = tag.ready ? "Everything is ready" : "What a-Shell reported";
      $("result-when").textContent = last.at ? "Last result: " + new Date(last.at).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "";
      $("facts").textContent = "";
      facts().forEach(function (fact) {
        var item = make("li", fact[0]);
        item.appendChild(icon(fact[0]));
        item.appendChild(make("b", "", fact[1]));
        item.appendChild(make("span", "", fact[2]));
        $("facts").appendChild(item);
      });
      $("result-next").hidden = !key[3];
      $("result-next").textContent = key[3] || "";
      $("result-next").setAttribute("href", key[4] || "#home");
      $("tiny").hidden = !saved || last.tested === "ok";
      $("result-said").textContent = "";
    }
    $("hello-title").textContent = head;
    $("hello-text").textContent = text;
    $("go-title").textContent = tag.title;
    $("go-sub").textContent = tag.sub;
    $("go").setAttribute("href", tag.href);
    $("shade").classList.toggle("ready", tag.ready);
  }
  $("copy-result").addEventListener("click", function () {
    var lines = ["My claudekey setup result, " + $("result-when").textContent.replace("Last result: ", "")];
    facts().forEach(function (fact) { lines.push("- " + { ok: "OK", look: "LOOK", fix: "FIX", todo: "TO DO" }[fact[0]] + ": " + fact[1] + ". " + fact[2]); });
    copy(lines.join("\n"), $("result-said"), "Copied. Paste it into your Claude chat.");
  });
  drawResult();

  /* This site as an app: a small worker keeps a copy for when there is no signal. */
  var standing = (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) || navigator.standalone === true;
  $("app-card").hidden = standing;
  var offer = null;
  window.addEventListener("beforeinstallprompt", function (event) { event.preventDefault(); offer = event; $("app-install").hidden = false; });
  $("app-install").addEventListener("click", function () { if (offer) { offer.prompt(); offer = null; $("app-install").hidden = true; } });
  window.addEventListener("appinstalled", function () { $("app-card").hidden = true; });
  if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "127.0.0.1")) {
    navigator.serviceWorker.register("sw.js").catch(function () { /* the site works without it */ });
  }

  /* Terminal preview: recorded output of a practice run, picked by name. */
  var samples = JSON.parse($("samples").textContent);
  samples.previews.forEach(function (preview) {
    var option = make("option", "", preview.label);
    option.value = preview.id;
    $("term-pick").appendChild(option);
  });
  function preview() {
    var chosen = samples.previews.filter(function (p) { return p.id === $("term-pick").value; })[0] || samples.previews[0];
    var out = $("term-out");
    out.textContent = "";
    out.appendChild(make("span", "cmd", "$ " + chosen.command + "\n"));
    out.appendChild(doc.createTextNode(chosen.output));
    out.scrollTop = 0;
  }
  $("term-pick").addEventListener("change", preview);
  preview();

  /* Command builder. Every typed value is reduced to plain characters, so a name can never add a second command. */
  var tasks = JSON.parse($("tasks").textContent), current = tasks[0];
  var clean = {
    word: function (v) { return v.replace(/[^A-Za-z0-9_-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 30); },
    "int": function (v) { return v.replace(/\D/g, "").replace(/^0+/, "").slice(0, 6); },
    phone: function (v) { var d = v.replace(/\D/g, "").slice(0, 11); return (d.length === 10 || (d.length === 11 && d[0] === "1")) ? d : ""; },
    words: function (v) { return v.replace(/[^A-Za-z0-9 ,.-]+/g, " ").replace(/\s+/g, " ").replace(/^[ -]+/, "").trim().slice(0, 300); },
    files: function (v) {
      return v.split(/[\s,]+/).map(function (n) { return n.replace(/[^A-Za-z0-9._-]+/g, "").replace(/^-+/, ""); })
        .filter(Boolean).slice(0, 8).join(" ");
    }
  };
  function field(label, id, hint) {
    var wrap = make("label", "", label), input = doc.createElement("input");
    input.type = "text"; input.id = id; input.placeholder = hint || ""; input.autocomplete = "off";
    input.setAttribute("autocapitalize", "off"); input.spellcheck = false;
    wrap.appendChild(input);
    return wrap;
  }
  var drawing = false;
  function draw() {
    var form = $("task-form");
    drawing = true;  /* removing a field that was being edited fires a change event; ignore it until the new form is in place */
    form.textContent = "";
    if (current.files) { form.appendChild(field(current.files > 1 ? "File names, in order, with spaces between" : "File name", "f-files", current.files > 1 ? "a.png b.png" : "shot.png")); }
    if (current.value) { form.appendChild(field(current.value.label, "f-value", current.value.hint)); }
    (current.options || []).forEach(function (option) {
      var wrap = make("label", "tick"), box = doc.createElement("input");
      box.type = "checkbox"; box.id = "o" + option[0]; box.checked = (current.on || []).indexOf(option[0]) >= 0;
      wrap.appendChild(box);
      wrap.appendChild(doc.createTextNode(option[1]));
      form.appendChild(wrap);
    });
    (current.fields || []).forEach(function (f) { form.appendChild(field(f.label, "f" + f.flag, "")); });
    drawing = false;
    build();
  }
  function build() {
    if (drawing) { return; }
    var parts = [TOOL, current.base], missing = "";
    if (current.files) {
      var names = clean.files($("f-files").value);
      if (!names) { missing = "Name the file. It must be in the a-Shell folder."; }
      else if (current.files > 1 && names.split(" ").length < 2) { missing = "Name two or more pictures, in order."; }
      else { parts.push(names); }
    }
    (current.fixed || []).forEach(function (flag) { parts.push(flag); });
    if (current.value) {
      var value = clean[current.value.kind]($("f-value").value);
      if (!value) { missing = current.value.need; } else { parts.push(value); }
    }
    (current.options || []).forEach(function (option) { if ($("o" + option[0]).checked) { parts.push(option[0]); } });
    (current.fields || []).forEach(function (f) {
      var typed = clean[f.kind]($("f" + f.flag).value);
      if (typed) { parts.push(f.flag, typed); }
    });
    var command = parts.join(" "), run = $("run"), note = "";
    $("built").textContent = missing ? "" : command;
    $("built").hidden = !!missing;
    if (missing) { note = missing; }
    else if (current.danger) { note = "This cannot be undone, so there is no run button. Copy it and paste it in a-Shell yourself."; }
    else if (current.paid) { note = "This is a paid request."; }
    $("built-note").textContent = note;
    $("built-said").textContent = "";
    if (missing || current.danger) { run.setAttribute("aria-disabled", "true"); run.setAttribute("href", "#commands"); run.hidden = !!current.danger; }
    else { run.removeAttribute("aria-disabled"); run.setAttribute("href", link(command)); run.hidden = false; }
    $("copy-built").disabled = !!missing;
    $("fav-add").disabled = !!missing || !!current.danger;
  }
  tasks.forEach(function (task) {
    var option = make("option", "", task.label);
    option.value = task.id;
    $("task").appendChild(option);
  });
  $("task").addEventListener("change", function () {
    current = tasks.filter(function (task) { return task.id === $("task").value; })[0] || tasks[0];
    draw();
  });
  $("task-form").addEventListener("input", build);
  $("task-form").addEventListener("change", build);
  $("copy-built").addEventListener("click", function () {
    if ($("built").textContent) { copy($("built").textContent, $("built-said"), "Copied. Paste it in a-Shell."); }
  });

  /* My buttons: commands kept in this browser. Anything that is not a plain claudekey command is dropped on load. */
  function cleanFavs(kept) {
    return (Array.isArray(kept) ? kept : []).filter(function (fav) {
      return fav && typeof fav.name === "string" && typeof fav.command === "string" &&
        fav.command.indexOf(TOOL + " ") === 0 && SAFE.test(fav.command) && fav.command.slice(TOOL.length + 1).split(" ")[0] !== "forget";
    }).slice(0, 12).map(function (fav) { return { name: fav.name.slice(0, 60), command: fav.command }; });
  }
  var favs = cleanFavs(recall("favs", []));
  function drawFavs() {
    var list = $("favs");
    list.textContent = "";
    $("fav-empty").hidden = favs.length > 0;
    favs.forEach(function (fav, index) {
      var item = make("li"), acts = make("div", "acts");
      var run = make("a", "", "Run"), copyIt = make("button", "", "Copy"), drop = make("button", "", "Remove");
      item.appendChild(make("b", "", fav.name));
      item.appendChild(make("code", "", fav.command));
      run.setAttribute("href", link(fav.command));
      copyIt.type = "button"; drop.type = "button";
      copyIt.addEventListener("click", function () { copy(fav.command, $("built-said"), "Copied. Paste it in a-Shell."); });
      drop.addEventListener("click", function () { favs.splice(index, 1); keep("favs", favs); drawFavs(); });
      acts.appendChild(run); acts.appendChild(copyIt); acts.appendChild(drop);
      item.appendChild(acts);
      list.appendChild(item);
    });
  }
  $("fav-add").addEventListener("click", function () {
    var command = $("built").textContent;
    if (!command || current.danger || !SAFE.test(command)) { return; }
    if (favs.some(function (fav) { return fav.command === command; })) { $("built-said").textContent = "That one is already in My buttons."; return; }
    if (favs.length >= 12) { $("built-said").textContent = "My buttons holds 12. Remove one first."; return; }
    favs.push({ name: current.label, command: command });
    keep("favs", favs);
    drawFavs();
    $("built-said").textContent = "Kept. It is under My buttons.";
  });
  draw();
  drawFavs();

  /* Lists with a search box, and the command list's kind chips. */
  var group = "all";
  function filterList(inputId, listId, noneId, extra) {
    var words = $(inputId).value.toLowerCase().split(/\s+/).filter(Boolean), shown = 0;
    all("#" + listId + " > li").forEach(function (item) {
      var text = item.textContent.toLowerCase();
      var hit = words.every(function (word) { return text.indexOf(word) >= 0; }) && (!extra || extra(item));
      item.hidden = !hit;
      if (hit) { shown += 1; }
    });
    $(noneId).hidden = shown > 0;
  }
  function filterCommands() {
    filterList("cmd-q", "all-commands", "cmd-none", function (item) { return group === "all" || item.getAttribute("data-group") === group; });
  }
  $("cmd-q").addEventListener("input", filterCommands);
  all("#cmd-groups .chip").forEach(function (chip) {
    chip.addEventListener("click", function () {
      group = chip.getAttribute("data-group");
      all("#cmd-groups .chip").forEach(function (other) { other.setAttribute("aria-pressed", String(other === chip)); });
      filterCommands();
    });
  });
  $("fix-q").addEventListener("input", function () { filterList("fix-q", "fixes", "fix-none"); });
  $("print").addEventListener("click", function () {
    allCommands();
    try { window.print(); } catch (error) { /* no printer here */ }
  });

  /* Report reader: turns the check report into a list of lines marked OK, Look, Fix or Note. */
  function fixFor(value) {
    var found = "";
    all("#fixes > li").forEach(function (item) {
      var says = item.querySelector("b").textContent;
      if (!found && value.indexOf(says) >= 0) { found = item.querySelector("span").textContent; }
    });
    return found;
  }
  function share(used, limit, unit) {
    var part = limit > 0 ? used / limit : 0;
    var hint = Math.round(part * 100) + "% of your " + unit + " limit is used.";
    if (part >= 1) { hint += " Paid requests stop at the limit. Raise it with the Cost tool, or wait for next month."; }
    return { state: part >= 1 ? "bad" : part >= 0.8 ? "warn" : "good", hint: hint };
  }
  var OK = { state: "good" };
  function say(state, hint, command) { return { state: state, hint: hint || "", command: command || "" }; }
  var rules = [
    ["folder writable", function (v) { return v === "yes" ? OK : say("bad", "a-Shell cannot write in its folder. Free some storage, then run the check again."); }],
    ["key shape", function (v) { return v === "ok" ? OK : say("bad", "The saved key is damaged. Copy the key again and tap Save a key on Home."); }],
    ["key saved", function (v) { return /over \d+ days/.test(v) ? say("warn", "This key is old. Think about making a fresh one and deleting this one in the Claude Console.") : OK; }],
    ["key", function (v) { return /^NONE/.test(v) ? say("bad", "No key is saved yet. Do steps 3 and 4 on the Setup tab.") : OK; }],
    ["start-up file", function (v) {
      if (/^ok/.test(v)) { return OK; }
      return say("bad", /DIFFERENT/.test(v) ? "New a-Shell windows get another key than the saved one. Save the key again." : "New a-Shell windows will not have the key. Save the key again.", TOOL);
    }],
    ["this window", function (v) {
      if (/matches/.test(v)) { return OK; }
      return /DIFFERENT/.test(v) ? say("bad", "This window holds another key. Close it and open a new a-Shell window.")
        : say("warn", "Normal right after setup. Open a new a-Shell window and it will be set.");
    }],
    ["paid requests this month", function (v) {
      var m = /^(\d+) of your limit of (\d+)/.exec(v);
      return m ? share(Number(m[1]), Number(m[2]), "request") : say("info", "No request limit is set. You can set one with the Cost tool.");
    }],
    ["estimated cost this month", function (v) {
      var m = /^\$([\d.]+) of your \$([\d.]+) limit/.exec(v);
      return m ? share(Number(m[1]), Number(m[2]), "dollar") : say("info", "No dollar limit is set. You can set one with the Cost tool.");
    }],
    ["OCR Plus", function (v) { return v === "found" ? OK : say("info", "Optional. Install it to add its report to a read.", TOOL + " get-plus"); }],
    ["your number", function (v) { return /^saved/.test(v) ? OK : say("info", "Optional. Save it so drafts can invite her to text you."); }],
    ["tone notes", function (v) { return v === "saved" ? OK : say("info", "Optional. Notes on how you write, which the drafts follow."); }],
    ["ffmpeg", function (v) { return v === "found" ? OK : say("warn", "HEIC photos and screen recordings cannot be read on this phone. Screenshots still work."); }],
    ["clipboard tools", function (v) { return v === "ok" ? OK : say("warn", "The tool cannot read the clipboard here. Type the key in instead.", TOOL + " --type"); }],
    ["live check", function (v) { return /^VALID/.test(v) ? OK : say("bad", fixFor(v) || "The key did not pass the live check. Look this message up under Help."); }],
    ["models this key can use", function (v) { return /screenshots: none/.test(v) ? say("bad", "This key cannot use a model that reads pictures. Check the workspace in the Claude Console.") : OK; }],
    ["RESULT", function (v) { return v === "ALL GOOD" ? OK : say("bad", ""); }]
  ];
  var marks = { good: "OK", warn: "Look", bad: "Fix", info: "Note" };
  function readReport(text) {
    var list = $("rep-lines"), verdict = $("rep-verdict"), count = 0, bad = 0, result = null, live = false, noKey = false;
    list.textContent = "";
    text.replace(/\r/g, "").split("\n").forEach(function (line) {
      var m = /^([A-Za-z][^:]*): (.*)$/.exec(line), last = list.lastElementChild;
      if (!m) {
        if (/^ {2}\S/.test(line) && last) { last.insertBefore(make("span", "", line.trim()), last.querySelector(".hint")); }
        return;
      }
      var label = m[1], value = m[2].trim(), verdictFor = say("info", "");
      rules.some(function (rule) { if (label.indexOf(rule[0]) === 0) { verdictFor = rule[1](value); return true; } return false; });
      if (label === "RESULT") { result = value; }
      if (label === "live check") { live = true; }
      if (label === "key" && /^NONE/.test(value)) { noKey = true; }
      if (verdictFor.state === "bad" && label !== "RESULT") { bad += 1; }
      var item = make("li", verdictFor.state);
      item.appendChild(make("span", "mark", marks[verdictFor.state]));
      item.appendChild(make("span", "what", label));
      item.appendChild(make("span", "", value));
      if (verdictFor.hint) { item.appendChild(make("span", "hint", verdictFor.hint)); }
      if (verdictFor.command) { item.appendChild(make("code", "", verdictFor.command)); }
      list.appendChild(item);
      count += 1;
    });
    if (count < 3 || !/claudekey [\d.]+ report/.test(text)) {
      list.textContent = "";
      verdict.className = "verdict bad";
      verdict.textContent = "That does not look like a check report. Tap Full check on Home, then paste all of what it prints.";
      return;
    }
    if (result === null) {
      verdict.className = "verdict bad";
      verdict.textContent = "The report is cut off: its last line, RESULT, is missing. Paste all of it." + (bad ? " So far: " + bad + (bad > 1 ? " things to fix." : " thing to fix.") : "");
      return;
    }
    var good = result === "ALL GOOD" && bad === 0;
    verdict.className = "verdict " + (good ? (live || noKey ? "good" : "warn") : "bad");
    if (!good) { verdict.textContent = (bad || 1) + (bad > 1 ? " things to fix." : " thing to fix."); }
    else if (live || noKey) { verdict.textContent = "All good."; }
    else { verdict.textContent = "Nothing to fix on this phone, but the key was not tested with Claude's servers (an offline check). Run the check again without --offline."; }
  }
  $("rep-go").addEventListener("click", function () { readReport($("rep-in").value); });
  $("rep-sample").addEventListener("click", function () { $("rep-in").value = samples.report; readReport(samples.report); });

  /* Chat view: the transcript as bubbles, any number she sent, a contact card, and the drafts. */
  function numbersIn(text) {
    var found = [], pattern = /(?:\+?1[\s.-]?)?\(?(\d{3})\)?[\s.-]?(\d{3})[\s.-]?(\d{4})/g, m;
    while ((m = pattern.exec(text))) {
      var before = text.charAt(m.index - 1), after = text.charAt(m.index + m[0].length);
      if (/\d/.test(before) || /\d/.test(after)) { continue; }
      found.push(m[1] + "-" + m[2] + "-" + m[3]);
    }
    return found;
  }
  var skipLine = /^(PHONE NUMBER\(S\)|CONTACT CARD|\(saved as|\([\d?]+ tokens|STOPPED:|\(your own side|They sent a phone number|OCR Plus not run|Heads up:|No drafts:|Replies are only drafted|Could not read it|Skipped:|Stopped here|First run:|To make a contact card|\d+ more new pictures|\(\d+ pictures?|Opened as a page|The page is saved as|The page could not be written)/;
  function parseRead(text) {
    var items = [], drafts = [], mode = "chat", last = null;
    text.replace(/\r/g, "").split("\n").forEach(function (line) {
      var t = line.trim(), who, draft;
      if (/^THREE REPLY DRAFTS/.test(t)) { mode = "drafts"; last = null; return; }
      if (/^== OCR Plus report/.test(t)) { mode = "skip"; last = null; return; }
      if (/^== /.test(t)) { mode = "chat"; last = null; items.push({ kind: "when", text: t.slice(3), header: true }); return; }
      if (skipLine.test(t) || mode === "skip") { last = null; return; }
      if (mode === "drafts") {
        draft = /^(\d)[.)]\s+(.*)$/.exec(t);
        if (draft) { drafts.push(draft[2]); } else if (t && drafts.length && t.charAt(0) !== "(") { drafts[drafts.length - 1] += "\n" + t; }
        return;
      }
      if (!t) { last = null; return; }
      who = /^(ME|THEM):\s?(.*)$/i.exec(t);
      if (who) { last = { kind: who[1].toUpperCase() === "ME" ? "me" : "them", text: who[2] }; items.push(last); return; }
      if (/^\[.*\]$/.test(t)) { items.push({ kind: "when", text: t.slice(1, -1) }); last = null; return; }
      if (last) { last.text += "\n" + t; } else { items.push({ kind: "other", text: t }); }
    });
    return { items: items, drafts: drafts.slice(0, 3) };
  }
  /* Whose number it is follows the tool's own rule: the side that writes a number first owns it.
     The tool knows your own number, so its own line wins; drafts mean it found none of theirs. */
  function numbersTheySent(text, parsed) {
    var side = "them", theirs = [], mine = [], told = [], line = /PHONE NUMBER\(S\) IN THIS PICTURE: ([^\n]*)/g, said;
    parsed.items.forEach(function (item) {
      if (item.header) { return; }  /* a file name is not part of the chat */
      if (item.kind === "me" || item.kind === "them") { side = item.kind; }
      numbersIn(item.text).forEach(function (n) {
        if (mine.indexOf(n) < 0 && theirs.indexOf(n) < 0) { (side === "me" ? mine : theirs).push(n); }
      });
    });
    while ((said = line.exec(text))) { told = told.concat(numbersIn(said[1])); }
    if (told.length) { theirs = told; } else if (parsed.drafts.length) { theirs = []; }
    return theirs.filter(function (n, i) { return theirs.indexOf(n) === i; });
  }
  var cardNumber = "";
  function cardName(value) { return value.replace(/[^A-Za-z0-9 .'-]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 40); }
  function drawCard() {
    var full = (cardName($("card-name").value) + " " + cardName($("card-app").value)).trim(), save = $("card-save");
    var digits = cardNumber.replace(/-/g, "");
    $("card-call").setAttribute("href", "tel:+1" + digits);
    $("card-text").setAttribute("href", "sms:+1" + digits);
    if (!cardName($("card-name").value)) { save.setAttribute("aria-disabled", "true"); save.setAttribute("href", "#tools"); save.removeAttribute("download"); return; }
    var safe = full.replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,");
    var card = ["BEGIN:VCARD", "VERSION:3.0", "N:;" + safe + ";;;", "FN:" + safe, "TEL;TYPE=CELL:+1" + digits, "END:VCARD"].join("\r\n") + "\r\n";
    save.removeAttribute("aria-disabled");
    save.setAttribute("href", "data:text/vcard;charset=utf-8," + encodeURIComponent(card));
    save.setAttribute("download", full + ".vcf");
  }
  function showChat(text) {
    var parsed = parseRead(text), box = $("chat-bubbles"), alertBox = $("chat-alert"), theirs;
    box.textContent = "";
    $("chat-drafts").textContent = "";
    $("card-said").textContent = ""; $("draft-said").textContent = "";
    var talk = parsed.items.filter(function (item) { return item.kind === "me" || item.kind === "them"; });
    if (!talk.length) {
      alertBox.hidden = false;
      alertBox.textContent = "That does not look like a chat read. Paste everything a read printed, starting at the line that begins with ==. Use --chat so the sides are marked.";
      $("chat-card").hidden = true; $("chat-drafts-box").hidden = true;
      return;
    }
    parsed.items.forEach(function (item) { box.appendChild(make("div", item.kind, item.text)); });
    theirs = numbersTheySent(text, parsed);
    alertBox.hidden = theirs.length === 0;
    $("chat-card").hidden = theirs.length === 0;
    if (theirs.length) {
      cardNumber = theirs[0];
      alertBox.textContent = "They sent " + (theirs.length > 1 ? "numbers: " : "a number: ") + theirs.join(", ") + ". Text or call instead. No reply is drafted when a number arrives.";
      drawCard();
    }
    $("chat-drafts-box").hidden = parsed.drafts.length === 0;
    parsed.drafts.forEach(function (draft) {
      var item = make("li"), button = make("button", "go quiet", "Copy this one");
      button.type = "button";
      button.addEventListener("click", function () { copy(draft, $("draft-said"), "Copied. Paste it into the chat yourself."); });
      item.appendChild(make("span", "", draft));
      item.appendChild(button);
      $("chat-drafts").appendChild(item);
    });
  }
  $("chat-go").addEventListener("click", function () { showChat($("chat-in").value); });
  $("chat-sample").addEventListener("click", function () {
    var which = $("chat-sample").getAttribute("data-next") === "drafts" ? "drafts" : "chat";
    $("chat-in").value = samples[which];
    showChat(samples[which]);
    $("chat-sample").setAttribute("data-next", which === "chat" ? "drafts" : "chat");
    $("chat-sample").textContent = which === "chat" ? "Try a sample with drafts" : "Try a sample";
  });
  $("card-name").addEventListener("input", drawCard);
  $("card-app").addEventListener("input", drawCard);
  $("card-copy").addEventListener("click", function () { copy(cardNumber, $("card-said"), "Copied " + cardNumber + "."); });

  /* Usage viewer */
  function setMeter(id, part) {
    var meter = $(id);
    meter.classList.toggle("near", part >= 0.8 && part < 1);
    meter.classList.toggle("over", part >= 1);
    meter.firstElementChild.style.width = Math.max(0, Math.min(100, part * 100)) + "%";
  }
  function showUsage(text) {
    var m = /This month \((\d{4})-(\d{2})\): (\d+) paid requests?, (\d+) tokens in, (\d+) out/.exec(text);
    var usd = /About \$([\d.]+) at your rates/.exec(text);
    var capReq = /Your limit: (\d+) paid requests a month/.exec(text), capUsd = /Your limit: \$([\d.]+) a month/.exec(text);
    $("use-stats").hidden = !m; $("use-req-box").hidden = true; $("use-usd-box").hidden = true; $("use-pace").textContent = "";
    if (!m) { $("use-note").textContent = "That does not look like the usage lines. Tap My use on Home, then paste what it prints."; return; }
    var used = Number(m[3]);
    $("use-note").textContent = "";
    $("use-req").textContent = commas(used); $("use-in-t").textContent = commas(Number(m[4])); $("use-out-t").textContent = commas(Number(m[5]));
    if (capReq && Number(capReq[1]) === 0) { capReq = null; }
    if (capUsd && !(Number(capUsd[1]) > 0)) { capUsd = null; }
    if (capReq) {
      $("use-req-box").hidden = false;
      $("use-req-text").textContent = commas(used) + " of " + commas(Number(capReq[1])) + " paid requests (" + Math.round(used / Number(capReq[1]) * 100) + "%)";
      setMeter("use-req-meter", used / Number(capReq[1]));
    }
    if (usd && capUsd) {
      $("use-usd-box").hidden = false;
      $("use-usd-text").textContent = "$" + usd[1] + " of $" + capUsd[1] + " (" + Math.round(Number(usd[1]) / Number(capUsd[1]) * 100) + "%)";
      setMeter("use-usd-meter", Number(usd[1]) / Number(capUsd[1]));
    }
    var now = new Date();
    if (Number(m[1]) === now.getFullYear() && Number(m[2]) === now.getMonth() + 1) {
      var days = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate();
      var pace = "At this pace: about " + commas(used / now.getDate() * days) + " paid requests by the end of the month";
      if (usd) { pace += ", about $" + (Number(usd[1]) / now.getDate() * days).toFixed(2); }
      $("use-pace").textContent = pace + ".";
    } else {
      $("use-pace").textContent = "These lines are from " + m[1] + "-" + m[2] + ", not this month.";
    }
    if (!capReq && !capUsd) { $("use-note").textContent = "No monthly limit is set. The Cost tool can set one."; }
  }
  $("use-go").addEventListener("click", function () { showUsage($("use-in").value); });
  $("use-sample").addEventListener("click", function () { $("use-in").value = samples.usage; showUsage(samples.usage); });

  /* Cost estimate. A reply draft is counted as one more request of about 600 tokens in and 200 out. */
  function number(id) { var v = parseFloat($(id).value); return isFinite(v) && v >= 0 && v <= 1e6 ? v : NaN; }
  function tidy(v) { return String(+v.toFixed(4)); }
  function month(shots, tin, tout, pin, pout, drafts) {
    var reads = Math.round(shots * 30), extra = drafts ? reads : 0;
    var tokensIn = reads * tin + extra * 600, tokensOut = reads * tout + extra * 200;
    return { requests: reads + extra, tokensIn: tokensIn, tokensOut: tokensOut, dollars: (tokensIn * pin + tokensOut * pout) / 1e6 };
  }
  var NS = "http://www.w3.org/2000/svg";
  function svg(tag, attrs, text) {
    var node = doc.createElementNS(NS, tag), name;
    for (name in attrs) { if (Object.prototype.hasOwnProperty.call(attrs, name)) { node.setAttribute(name, attrs[name]); } }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }
  function chart(shots, tin, tout, pin, pout, drafts) {
    var counts = [1, 5, 10, 20, 50], picture = $("c-chart"), rows = $("c-table").tBodies[0];
    if (shots > 0 && counts.indexOf(shots) < 0) { counts.push(shots); }
    counts.sort(function (a, b) { return a - b; });
    var values = counts.map(function (count) { return month(count, tin, tout, pin, pout, drafts).dollars; });
    var top = Math.max.apply(null, values) || 1, slot = 304 / counts.length, width = Math.min(26, slot * 0.5);
    picture.textContent = ""; rows.textContent = "";
    picture.appendChild(svg("line", { "class": "base", x1: 8, x2: 312, y1: 118.5, y2: 118.5 }));
    counts.forEach(function (count, index) {
      var value = values[index], high = Math.max(2, value / top * 92), x = 8 + slot * index + (slot - width) / 2, y = 118 - high, you = count === shots;
      var r = Math.min(4, high / 2), label = count + " a day: about $" + value.toFixed(2) + " a month";
      var path = "M" + x + " 118V" + (y + r) + "Q" + x + " " + y + " " + (x + r) + " " + y + "H" + (x + width - r) + "Q" + (x + width) + " " + y + " " + (x + width) + " " + (y + r) + "V118Z";
      var hit = svg("rect", { x: 8 + slot * index, y: 6, width: slot, height: 136, fill: "transparent", tabindex: 0, role: "button", "aria-label": label });
      picture.appendChild(svg("path", { "class": you ? "bar you" : "bar", d: path }));
      picture.appendChild(svg("text", { x: x + width / 2, y: 134, "text-anchor": "middle" }, String(count)));
      if (you) { picture.appendChild(svg("text", { "class": "val", x: x + width / 2, y: y - 5, "text-anchor": "middle" }, "$" + value.toFixed(2))); }
      hit.appendChild(svg("title", {}, label));
      hit.addEventListener("click", function () { $("c-chart-said").textContent = label + "."; });
      hit.addEventListener("focus", function () { $("c-chart-said").textContent = label + "."; });
      picture.appendChild(hit);
      var row = doc.createElement("tr");
      row.appendChild(make("td", "", count + (you ? " (yours)" : "")));
      row.appendChild(make("td", "", "$" + value.toFixed(2)));
      rows.appendChild(row);
    });
    $("c-chart-said").textContent = "";
  }
  var lastChart = "";
  function cost() {
    var shots = number("c-shots"), tin = number("c-in"), tout = number("c-out"), pin = number("c-pin"), pout = number("c-pout");
    var set = $("c-set");
    if (isNaN(shots) || isNaN(tin) || isNaN(tout)) { $("c-sum").textContent = "Fill in the first three numbers."; $("c-detail").textContent = ""; set.hidden = true; return; }
    var drafts = $("c-drafts").checked, base = month(shots, tin, tout, 0, 0, drafts);
    $("c-detail").textContent = "About " + commas(base.requests) + " paid requests a month: " + commas(base.tokensIn) + " tokens in and " + commas(base.tokensOut) + " out.";
    if (isNaN(pin) || isNaN(pout)) { $("c-sum").textContent = "Enter your two prices to see dollars."; set.hidden = true; return; }
    var dollars = month(shots, tin, tout, pin, pout, drafts).dollars, limit = Math.max(1, Math.ceil(dollars * 1.5));
    $("c-sum").textContent = "About $" + dollars.toFixed(2) + " a month";
    var rates = TOOL + " rates " + tidy(pin) + " " + tidy(pout), cap = TOOL + " cap --dollars " + limit;
    $("c-rates").textContent = rates; $("c-rates-run").setAttribute("href", link(rates));
    $("c-cap").textContent = cap; $("c-cap-run").setAttribute("href", link(cap));
    var drawn = [shots, tin, tout, pin, pout, drafts].join("/");
    if (drawn !== lastChart) { chart(shots, tin, tout, pin, pout, drafts); lastChart = drawn; }
    set.hidden = false;
  }
  ["c-shots", "c-in", "c-out", "c-pin", "c-pout", "c-drafts"].forEach(function (id) {
    $(id).addEventListener("input", cost); $(id).addEventListener("change", cost);
  });
  cost();

  /* Reply: writes a request for the Claude app out of a pasted chat. Nothing is sent from here. */
  function askFor(chat) {
    var limit = Number($("re-limit").value), rules = [];
    if (limit) { rules.push("Each reply is at most " + limit + " characters, counting spaces."); }
    rules.push("Sound " + $("re-tone").value + ".", "Answer what she said last. No generic compliments and no pet names.", "Do not make up facts about me or her.");
    rules.push($("re-meet").checked ? "End each one with one easy plan to meet." : "Do not push for a date yet.");
    rules.push("Give three different replies, numbered, and nothing else.");
    return "Below is a chat from a dating app, newest line last. Write the next message I could send.\n\nRules:\n- " + rules.join("\n- ") + "\n\nThe chat:\n" + chat;
  }
  function writeRequest(text) {
    var chat = text.replace(/\r/g, "").trim().slice(-6000), parsed = parseRead(chat), talk = parsed.items.some(function (item) { return item.kind === "me" || item.kind === "them"; });
    var numbers = talk ? numbersTheySent(chat, parsed) : numbersIn(chat), box = $("re-alert");
    $("re-said").textContent = "";
    $("re-box").hidden = true;
    box.hidden = false;
    if (!chat) { box.textContent = "Paste the chat first."; return; }
    if (numbers.length) {
      box.textContent = "There is a phone number in here: " + numbers.join(", ") + ". Text or call her instead, so no reply is written." + (talk ? "" : " If it is your own, start your lines with ME: and hers with THEM:.");
      return;
    }
    box.hidden = true;
    $("re-out").textContent = askFor(chat);
    $("re-box").hidden = false;
  }
  $("re-go").addEventListener("click", function () { writeRequest($("re-in").value); });
  $("re-sample").addEventListener("click", function () {
    $("re-in").value = "THEM: ok but you still owe me a verdict on the best crawfish in town\nME: I need more data first\nTHEM: haha convenient. how much data";
    writeRequest($("re-in").value);
  });
  $("re-copy").addEventListener("click", function () { copy($("re-out").textContent, $("re-said"), "Copied. Open Claude and paste it."); });
  function counted() {
    var n = Array.from($("re-count-in").value).length, limit = Number($("re-limit").value), over = limit > 0 && n > limit;
    $("re-count").classList.toggle("over", over);
    $("re-count").textContent = n + (limit ? " of " + limit : "") + (n === 1 && !limit ? " character" : " characters") + (over ? ". Cut " + (n - limit) + "." : "");
  }
  $("re-count-in").addEventListener("input", counted);
  $("re-limit").addEventListener("change", function () { counted(); if (!$("re-box").hidden) { writeRequest($("re-in").value); } });
  $("re-tone").addEventListener("change", function () { if (!$("re-box").hidden) { writeRequest($("re-in").value); } });
  $("re-meet").addEventListener("change", function () { if (!$("re-box").hidden) { writeRequest($("re-in").value); } });
  counted();

  /* Remind: a calendar file made on this phone. All-day events with an alert at 9 in the morning. */
  function two(n) { return (n < 10 ? "0" : "") + n; }
  function day(date) { return date.getFullYear() + two(date.getMonth() + 1) + two(date.getDate()); }
  function calendarEvent(id, date, title, note, repeat) {
    return ["BEGIN:VEVENT", "UID:claudekey-" + id + "@ryanhebert0511.github.io", "DTSTAMP:" + day(new Date()) + "T000000Z", "DTSTART;VALUE=DATE:" + day(date)]
      .concat(repeat ? ["RRULE:FREQ=MONTHLY;BYMONTHDAY=1"] : [], ["SUMMARY:" + title, "DESCRIPTION:" + note, "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + title, "TRIGGER:PT9H", "END:VALARM", "END:VEVENT"]);
  }
  function remind() {
    var today = new Date(), m = /^(\d{4})-(\d{2})-(\d{2})$/.exec($("rm-date").value), events = [], note = "", save = $("rm-save");
    today = new Date(today.getFullYear(), today.getMonth(), today.getDate());
    if ($("rm-key").checked) {
      var end = m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : null;
      if (!end || isNaN(end.getTime())) { note = "Pick the day your key expires, or untick the first box."; }
      else if (end <= today) { note = "That day has passed or is today. Make a new key, then pick its day."; }
      else {
        var before = new Date(end.getFullYear(), end.getMonth(), end.getDate() - 7);
        if (before > today) { events = events.concat(calendarEvent("week-" + day(end), before, "Claude key expires in a week", "Make a new key and tap the red tag on the claudekey site.")); }
        events = events.concat(calendarEvent("day-" + day(end), end, "Claude key expires today", "Make a new key and tap the red tag on the claudekey site."));
      }
    }
    if ($("rm-use").checked) { events = events.concat(calendarEvent("use", new Date(today.getFullYear(), today.getMonth() + 1, 1), "Look at my Claude API use", "Tap My use on the claudekey site.", true)); }
    if (!note && !events.length) { note = "Tick at least one box."; }
    $("rm-note").textContent = note;
    if (note) { save.setAttribute("aria-disabled", "true"); save.setAttribute("href", "#tools"); save.removeAttribute("download"); return; }
    save.removeAttribute("aria-disabled");
    save.setAttribute("href", "data:text/calendar;charset=utf-8," + encodeURIComponent(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//claudekey//reminders//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH"].concat(events, ["END:VCALENDAR"]).join("\r\n") + "\r\n"));
    save.setAttribute("download", "claude-key-reminders.ics");
  }
  ["rm-date", "rm-key", "rm-use"].forEach(function (id) { $(id).addEventListener("input", remind); $(id).addEventListener("change", remind); });
  remind();

  /* Backup: what this page remembers, as text. Coming back in, it goes through the same cleaning as on load. */
  function putBack(kept) {
    steps = cleanSteps(kept.steps); favs = cleanFavs(kept.favs); last = cleanLast(kept.last);
    theme = themes.indexOf(kept.theme) >= 0 ? kept.theme : "auto";
    size = typeof kept.size === "number" && sizes[kept.size] !== undefined ? kept.size : 0;
    paint(); resize(0); progress(); drawFavs(); drawResult();
  }
  $("bk-make").addEventListener("click", function () {
    copy(JSON.stringify({ claudekey: 1, steps: steps, favs: favs, last: last, theme: theme, size: size }), $("bk-said"), "Copied. Open the other copy of this site and paste it under Backup.", $("bk-in"));
  });
  $("bk-load").addEventListener("click", function () {
    var kept = null;
    try { kept = JSON.parse($("bk-in").value); } catch (error) { /* said below */ }
    if (!kept || kept.claudekey !== 1) { $("bk-said").textContent = "That is not a backup from this page."; return; }
    putBack(kept);
    keep("steps", steps); keep("favs", favs); keep("last", last); keep("theme", theme); keep("size", size);
    $("bk-in").value = "";
    $("bk-said").textContent = "Done. Buttons, ticks and the last result are back.";
  });
  $("bk-clear").addEventListener("click", function () {
    var button = $("bk-clear");
    if (button.textContent !== "Tap again to clear") { button.textContent = "Tap again to clear"; return; }
    button.textContent = "Clear this page";
    putBack({});
    ["steps", "favs", "last", "theme", "size"].forEach(function (name) { try { localStorage.removeItem("claudekey-" + name); } catch (error) { /* nothing was kept */ } });
    $("bk-said").textContent = "Cleared. Nothing on the phone's a-Shell was touched.";
  });

  /* Whole-site search: commands, problems, questions, words, setup steps, tools and this page's own parts. */
  var entries = [];
  function allCommands() {
    $("cmd-q").value = ""; group = "all";
    all("#cmd-groups .chip").forEach(function (chip) { chip.setAttribute("aria-pressed", String(chip.getAttribute("data-group") === "all")); });
    filterCommands();
  }
  function allFixes() { $("fix-q").value = ""; filterList("fix-q", "fixes", "fix-none"); }
  all("#all-commands > li").forEach(function (item) { entries.push({ tab: "commands", node: item, title: item.querySelector("code").textContent, text: item.querySelector("span").textContent, kind: "Command", before: allCommands }); });
  all("#fixes > li").forEach(function (item) { entries.push({ tab: "help", node: item, title: item.querySelector("b").textContent, text: item.querySelector("span").textContent, kind: "Problem", before: allFixes }); });
  all("#faq > details").forEach(function (item) { entries.push({ tab: "help", node: item, title: item.querySelector("summary").textContent, text: item.textContent, kind: "Question", before: function () { item.open = true; } }); });
  all("#gloss > dt").forEach(function (item) { entries.push({ tab: "help", node: item.parentNode.parentNode, title: item.textContent, text: item.nextElementSibling.textContent, kind: "Word", before: function () { item.parentNode.parentNode.open = true; } }); });
  all("ol.steps > li").forEach(function (item) { entries.push({ tab: "setup", node: item, title: item.querySelector("h3").textContent, text: item.textContent, kind: "Setup step" }); });
  [["report", "Read a check report", "paste the report and see each line marked OK or Fix"], ["chat", "See a read as a chat", "bubbles, her number, a contact card and reply drafts"],
    ["reply", "Get a reply written", "a request for the Claude app from a pasted chat, no key, 50 characters, length"],
    ["usage", "See this month's use", "paid requests, tokens and limits as meters"], ["cost", "Estimate a month", "cost in dollars, prices, limit, chart"],
    ["remind", "Put reminders in your calendar", "key expires, monthly use, calendar file"], ["backup", "Move or clear what this page remembers", "backup, restore, saved buttons, ticks"]].forEach(function (tool) {
    entries.push({ tab: "tools", node: $("tool-" + tool[0]), title: tool[1], text: tool[2], kind: "Tool", before: function () { pickTool(tool[0]); } });
  });
  entries.push({ tab: "home", node: $("app-card"), title: "Keep this as an app", text: "Home Screen icon install offline Add to Home Screen", kind: "Home" });
  $("site-q").addEventListener("input", function () {
    var words = $("site-q").value.toLowerCase().split(/\s+/).filter(Boolean), list = $("site-hits"), hits = [];
    list.textContent = "";
    if (words.length) {
      var inTitle = [], inText = [];
      entries.forEach(function (entry) {
        var title = entry.title.toLowerCase(), text = title + " " + entry.text.toLowerCase();
        if (words.every(function (word) { return title.indexOf(word) >= 0; })) { inTitle.push(entry); }
        else if (words.every(function (word) { return text.indexOf(word) >= 0; })) { inText.push(entry); }
      });
      hits = inTitle.concat(inText).slice(0, 12);
    }
    hits.forEach(function (entry) {
      var item = make("li"), anchor = make("a", "", entry.title.slice(0, 90));
      anchor.setAttribute("href", "#" + entry.tab);
      anchor.appendChild(make("small", "", entry.kind));
      anchor.addEventListener("click", function (event) { event.preventDefault(); goTo(entry.tab, entry.node, entry.before); });
      item.appendChild(anchor);
      list.appendChild(item);
    });
    list.hidden = hits.length === 0;
    $("site-none").hidden = !words.length || hits.length > 0;
  });

  fromHash();
})();
