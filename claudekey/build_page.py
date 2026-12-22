#!/usr/bin/env python3
"""Build the install page for claudekey.py.

    python3 build_page.py claudekey.py dist/

Writes dist/index.html (the page) and dist/claudekey.py (an exact copy of the tool).
The page carries the whole tool inside it, so it needs no other download.
"""
import base64
import hashlib
import html
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import zlib

SAFE_COMMAND = re.compile(r"^[A-Za-z0-9 _\-=.,'()\"]+$")
SITE = "https://ryanhebert0511.github.io/h/claudekey"
INSTALL_LINE = "curl -fsSL %s/install.sh | sh" % SITE
INSTALL_ALL_LINE = "curl -fsSL %s/install-all.sh | sh" % SITE
TOOL_ON_PHONE = "python3 ~/Documents/claudekey.py"

# a-Shell's sh is dash running inside the app. The scripts already on this site
# keep to these rules, so this one does too: no exit, no cd, no pipes, no
# heredocs, no python3 -c, and Python starts on the last line.
INSTALL_SH = """#!/bin/sh
# One-tap install of claudekey for a-Shell (free on the App Store).
# Tap Install on __SITE__/ or paste this line into a-Shell:
#   __LINE__
# It downloads one Python file into Documents. That file checks itself against
# the fingerprint below, swaps itself in and runs a practice run. An older copy
# stays in place until the new one has passed. Run it again at any time to update.
CK_BASE="${CK_BASE:-__SITE__}"
CK_SHA="__SHA__"
CK_DIR="$HOME/Documents"
ck_ok=1
if [ ! -d "$CK_DIR" ]; then
  CK_DIR="$HOME"
fi
echo "Downloading claudekey __VERSION__ ..."
rm -f "$CK_DIR/claudekey.new"
if ! curl -fsSL "$CK_BASE/claudekey.py" -o "$CK_DIR/claudekey.new"; then
  echo "The download failed. Check the internet connection, then tap Install again."
  rm -f "$CK_DIR/claudekey.new"
  ck_ok=0
fi
if [ "$ck_ok" = 1 ]; then python3 "$CK_DIR/claudekey.new" finish-install "$CK_SHA"__ALL__; fi
"""
ALL_NOTE = """# This is the Install all script: after claudekey has passed its practice run,
# claudekey downloads OCR Plus from https://ryanhebert0511.github.io/h/ocr/,
# checks it against that page's fingerprint and lets it install itself.
"""

# The command builder on the page is made from this list, and the page tests run
# every entry against the tool, so the page cannot offer a command the tool lacks.
READ_OPTIONS = [["--chat", "It is a chat: mark who said what"], ["--drafts", "Three reply drafts to pick from"],
                ["--plus", "Also run OCR Plus on it"], ["--no-save", "Do not keep a text copy"]]
READ_FIELDS = [{"flag": "--name", "label": "Her name, for a contact card", "kind": "word"},
               {"flag": "--app", "label": "App she is on", "kind": "word"}]
TASKS = [
    {"id": "latest", "label": "Read my newest screenshot", "base": "read --latest", "options": READ_OPTIONS,
     "fields": READ_FIELDS, "on": ["--chat"], "paid": True},
    {"id": "new", "label": "Read everything saved since last time", "base": "read --new", "options": READ_OPTIONS,
     "fields": READ_FIELDS, "on": ["--chat"], "paid": True},
    {"id": "file", "label": "Read one picture, PDF or screen recording", "base": "read", "files": 1, "options": READ_OPTIONS,
     "fields": READ_FIELDS, "on": ["--chat"], "paid": True},
    {"id": "join", "label": "Read several screenshots as one chat", "base": "read", "files": 2, "fixed": ["--join"],
     "options": READ_OPTIONS, "fields": READ_FIELDS, "on": ["--chat"], "paid": True},
    {"id": "check", "label": "Check my setup", "base": "check",
     "options": [["--copy", "Copy the report for Claude"], ["--offline", "Skip the live check"]], "on": ["--copy"]},
    {"id": "test", "label": "Send one tiny test message", "base": "test", "paid": True},
    {"id": "usage", "label": "Show this month's use", "base": "usage"},
    {"id": "cap", "label": "Stop after a number of requests a month", "base": "cap",
     "value": {"kind": "int", "label": "Requests a month", "hint": "100", "need": "Give a number of requests."}},
    {"id": "me", "label": "Save my own number on this phone", "base": "me",
     "value": {"kind": "phone", "label": "Your ten digit number", "hint": "2255550100", "need": "Give your ten digit number."}},
    {"id": "tone", "label": "Save notes on how I write", "base": "tone",
     "value": {"kind": "words", "label": "Notes the drafts follow", "hint": "short, warm, a little playful", "need": "Write a few words."}},
    {"id": "getplus", "label": "Install OCR Plus", "base": "get-plus"},
    {"id": "keys", "label": "List my saved keys", "base": "keys"},
    {"id": "selftest", "label": "Practice run, no key needed", "base": "selftest"},
    {"id": "forget", "label": "Remove every key from this phone", "base": "forget", "danger": True},
]

# What the tool prints, and what to do about it. "says" is checked against the
# tool's own source by the page tests, so these cannot drift from the tool.
FIXES = [
    ("This device did not let the tool read the clipboard.", "Type the key in instead. The tool asks for it and never shows it.", "python3 claudekey.py --type"),
    ("No key on the clipboard.", "Go back to the API keys page, tap Copy beside the key, then tap Save my key again.", ""),
    ("That does not look like a Claude API key", "Part of the key was missed. Copy the whole key again. It starts with sk-ant-.", ""),
    ("NOT ACCEPTED: Claude's servers do not know this key", "The key was mistyped, deleted or has expired. Create a new key and save that one.", ""),
    ("ACCEPTED, but the account has a billing problem", "Add credit under Billing in the Claude Console. API use is billed apart from a Claude app plan.", ""),
    ("COULD NOT CHECK: the request was turned down", "This is often a spend limit or no credit. Look at Billing and Limits in the Claude Console, then run the check again.", "python3 claudekey.py check"),
    ("COULD NOT CHECK: no connection to api.anthropic.com", "The phone is offline or a filter blocks the address. Check Wi-Fi or cellular, then run the check again.", "python3 claudekey.py check"),
    ("COULD NOT CHECK: the secure connection failed", "Set the date and time to automatic in Settings, then run the check again.", "python3 claudekey.py check"),
    ("ACCEPTED, but you are being rate limited right now", "Wait a minute and try again. Nothing is wrong with the key.", ""),
    ("NOT SENT: your own monthly limit is used up", "Your own limit stopped it. See the count, then raise the limit or switch it off.", "python3 claudekey.py usage"),
    ("This key cannot use any model that fits.", "The key's workspace does not allow a model that reads pictures. Check the workspace in the Claude Console.", ""),
    ("No key on this device yet.", "Do steps 3 and 4 on the Setup tab.", ""),
    ("Do not put the key on the command line", "a-Shell keeps typed commands in its history. Copy the key, then run the tool with nothing after it.", "python3 claudekey.py"),
    ("The download does not match this page yet", "The site was still updating. Wait a few minutes and tap Install again. Your old copy is untouched.", ""),
    ("The OCR Plus download does not match its fingerprint", "The OCR Plus page was still updating. Try again in a few minutes.", "python3 claudekey.py get-plus"),
    ("it is not installed; its page is", "OCR Plus is not on this phone yet. Install it, then read with --plus again.", "python3 claudekey.py get-plus"),
    ("it is a HEIC photo and it could not be converted on this device", "Take a screenshot of the photo and read that. Screenshots are PNG and always work.", ""),
    ("only part of it converted on this device", "This phone's converter cannot open the whole photo. Take a screenshot of it and read that.", ""),
    ("no pictures could be taken from this video on this device", "The recording could not be opened here. Take screenshots while you scroll and read them together.", "python3 claudekey.py read a.png b.png --join --chat"),
    ("There is no picture in the a-Shell folder yet.", "In Photos, tap Share, then Save to Files, then a-Shell.", ""),
    ("They sent a phone number, so no reply was drafted.", "That is on purpose. Text or call her. Add her name and app to save a contact card.", ""),
    ("Stopped here. Run it again to carry on from this picture.", "A request was turned down part way. Fix the cause shown above it, then run the same command. Nothing is read twice.", "python3 claudekey.py read --new --chat"),
]
OTHER_FIXES = [
    ("A button on this page does nothing", "Open this page in Safari itself, not inside another app, and check a-Shell is installed. Every button also has a typed command under it."),
    ("The practice run shows FAIL on a line", "Copy the lines marked FAIL and paste them to Claude. Nothing on the phone is harmed by a failed practice run."),
]

BOOTSTRAP = '''
import hashlib, os, runpy, sys
data = SRC.encode("utf-8")
if hashlib.sha256(data).hexdigest() != SHA:
    print("The installer arrived damaged. Nothing was written. Open the page and try again.")
    raise SystemExit(1)
home = os.path.expanduser("~")
folder = os.path.join(home, "Documents")
if not os.path.isdir(folder):
    folder = home
path = os.path.join(folder, "claudekey.py")
with open(path, "wb") as stream:
    stream.write(data)
print("")
print("Installed claudekey.py. Running a practice run ...")
print("")
sys.argv = [path, "selftest"]
runpy.run_path(path, run_name="__main__")
'''

def ashell_link(command):
    """An ashell: link. a-Shell strips the scheme, percent-decodes, and runs the rest."""
    if not SAFE_COMMAND.match(command):
        raise ValueError("command has a character a-Shell might treat specially")
    return "ashell:" + urllib.parse.quote(command, safe="")


def install_command(source):
    sha = hashlib.sha256(source.encode("utf-8")).hexdigest()
    program = "SRC = %r\nSHA = %r\n%s" % (source, sha, BOOTSTRAP)
    packed = base64.urlsafe_b64encode(zlib.compress(program.encode("utf-8"), 9)).decode("ascii")
    return ("python3 -c \"exec(__import__('zlib').decompress("
            "__import__('base64').urlsafe_b64decode('%s')))\"" % packed)


def run_command(*args):
    return (TOOL_ON_PHONE + " " + " ".join(args)).rstrip()


def plain_link(command):
    """An ashell: link for an ordinary command line, built the way this site's other pages do."""
    return "ashell:" + urllib.parse.quote(command, safe="")


def help_rows(tool_path):
    """Every line of the tool's own help text as (command, what it does)."""
    spec = importlib.util.spec_from_file_location("claudekey_for_page", tool_path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    rows = []
    for line in tool.HELP.split("\n")[1:]:
        parts = re.split(r"\s{2,}", line.strip(), maxsplit=1)
        if len(parts) == 2 and (parts[0].startswith(("python3", "pbpaste", "--"))):
            rows.append((parts[0], parts[1]))
    return rows


def fixes_html():
    items = []
    for says, do, command in FIXES:
        typed = "<code>%s</code>" % html.escape(command) if command else ""
        items.append("<li><b>%s</b><span>%s</span>%s</li>" % (html.escape(says), html.escape(do), typed))
    for says, do in OTHER_FIXES:
        items.append("<li><b>%s</b><span>%s</span></li>" % (html.escape(says), html.escape(do)))
    return "\n".join(items)


def commands_html(rows):
    return "\n".join("<li><code>%s</code><span>%s</span></li>" % (html.escape(command), html.escape(does))
                      for command, does in rows)


def report_html(folder):
    """The last full test run, from report.json beside the tool when there is one."""
    try:
        with open(os.path.join(folder, "report.json"), encoding="utf-8") as stream:
            r = json.load(stream)
        return ("<p>Last full test run, %s: %d tool tests and %d page tests passed on Python %s. "
                "%d of %d planted bugs were caught by the tests.</p>" % (
                    html.escape(str(r["date"])), int(r["tool_tests"]), int(r["page_tests"]), html.escape(str(r["pythons"])),
                    int(r["planted_caught"]), int(r["planted"])))
    except (OSError, ValueError, KeyError, TypeError):
        return "<p>The tests are in the source folder, linked below.</p>"


def make_icon(path):
    """A 180 pixel Home Screen icon: a white key on the page's blue."""
    from PIL import Image, ImageDraw
    big = 720
    image = Image.new("RGB", (big, big), "#1c5cb8")
    draw = ImageDraw.Draw(image)
    draw.ellipse((120, 240, 360, 480), outline="white", width=56)
    draw.rectangle((340, 332, 620, 388), fill="white")
    draw.rectangle((500, 388, 548, 470), fill="white")
    draw.rectangle((572, 388, 620, 446), fill="white")
    image.resize((180, 180), Image.LANCZOS).save(path, "PNG")


PAGE = r'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Claude key setup</title>
<link rel="apple-touch-icon" href="icon-180.png">
<meta name="apple-mobile-web-app-title" content="Claude key">
<meta name="claude:search" content="Site for claudekey, a one-file tool that puts a Claude API key into the a-Shell app on iPhone and reads screenshots with Claude. Tabs: setup steps with tap buttons and Install all, a command builder, a cost estimator, a problem finder, a Share sheet Shortcut guide and the full command list. Also called an API key installer or ANTHROPIC_API_KEY setup.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@400;600&display=swap" rel="stylesheet">
<style>
/* Layout idea: a phone tool. One narrow column, five tabs fixed at the bottom within thumb reach,
   each tab one job. Without scripts every tab shows, one under the other. */
:root{--paper:#f3f6f9;--card:#ffffff;--ink:#17212b;--muted:#566473;--line:#d3dbe3;--accent:#1c5cb8;--on-accent:#ffffff;--good:#1b7a4e;--warn:#9a5a00;--code:#e8edf2;
--body:"IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif;--mono:"IBM Plex Mono",ui-monospace,Menlo,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark;--paper:#0f151b;--card:#161e27;--ink:#e5ecf2;--muted:#9babb9;--line:#2a3643;--accent:#86b4ff;--on-accent:#0b121a;--good:#62d39c;--warn:#f0b35c;--code:#1d2732}}
:root[data-theme="dark"]{color-scheme:dark;--paper:#0f151b;--card:#161e27;--ink:#e5ecf2;--muted:#9babb9;--line:#2a3643;--accent:#86b4ff;--on-accent:#0b121a;--good:#62d39c;--warn:#f0b35c;--code:#1d2732}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font:400 1rem/1.5 var(--body)}
main{max-width:34rem;margin:0 auto;padding:1.25rem 1rem 6.5rem;display:flex;flex-direction:column;gap:1.25rem}
h1,h2,h3{margin:0;text-wrap:balance;line-height:1.2}
p{margin:0}
a{color:var(--accent)}
code{font:400 .92em/1.4 var(--mono);background:var(--code);padding:.1em .35em;border-radius:4px;overflow-wrap:anywhere}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
[hidden]{display:none!important}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
</style>
</head>
<body>
<main>

<style>
.top{display:flex;flex-direction:column;gap:.6rem}
.top h1{font-size:1.6rem;font-weight:600}
.top p{color:var(--muted)}
.top .row{display:flex;gap:.6rem;align-items:center;justify-content:space-between;flex-wrap:wrap}
.chip{font:600 .78rem/1.3 var(--body);color:var(--good);border:1px solid var(--good);border-radius:999px;padding:.35rem .7rem}
body[data-tab]:not([data-tab="setup"]) .top>p{display:none}
body[data-tab]:not([data-tab="setup"]) .top h1{font-size:1.2rem}
.plain{font:600 .85rem/1 var(--body);color:var(--accent);background:transparent;border:1px solid var(--line);border-radius:999px;padding:.5rem .8rem;cursor:pointer}
</style>
<header class="top">
<div class="row">
<span class="chip">claudekey __VERSION__. Tested on a computer, not yet on an iPhone.</span>
<button class="plain" id="theme" type="button">Theme: auto</button>
</div>
<h1>Claude key setup for iPhone</h1>
<p>Puts your Claude API key into a-Shell, checks it with Claude's servers, and never shows it on screen. Then it reads your screenshots.</p>
</header>

<style>
section.tab{display:flex;flex-direction:column;gap:1rem;scroll-margin-top:1rem}
section.tab>h2{font-size:1.25rem;font-weight:600}
section.tab>p.lead{color:var(--muted)}
html.js section.tab:not(.on){display:none}
ol.steps{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:1rem;counter-reset:step}
ol.steps>li,.panel{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:1rem;display:flex;flex-direction:column;gap:.7rem}
ol.steps>li{counter-increment:step}
ol.steps h3,.panel h3{font-size:1.1rem;font-weight:600}
ol.steps h3{display:flex;gap:.6rem;align-items:baseline}
ol.steps h3::before{content:counter(step);font:600 1rem/1 var(--mono);color:var(--on-accent);background:var(--accent);border-radius:6px;padding:.3rem .5rem}
.go{display:block;text-align:center;text-decoration:none;font:600 1.05rem/1.2 var(--body);color:var(--on-accent);background:var(--accent);border:0;border-radius:8px;padding:.95rem 1rem;width:100%;cursor:pointer}
.go.quiet{color:var(--accent);background:transparent;border:1.5px solid var(--accent)}
.go[aria-disabled="true"]{opacity:.45;pointer-events:none}
.else{font-size:.9rem;color:var(--muted);border-top:1px dashed var(--line);padding-top:.6rem;display:flex;flex-direction:column;gap:.4rem}
.else b{color:var(--ink);font-weight:600}
.said{font-size:.9rem;color:var(--good);min-height:1.2em}
.note{font-size:.9rem;color:var(--warn)}
textarea{width:100%;height:7rem;font:400 .7rem/1.3 var(--mono);background:var(--code);color:var(--ink);border:1px solid var(--line);border-radius:6px;padding:.5rem}
</style>

<section class="tab on" id="setup">
<h2>Setup</h2>
<p class="lead">Do steps 1 to 5 in order. Each one is a single tap.</p>
<ol class="steps">

<li>
<h3>Get a-Shell</h3>
<p>A free terminal app. Skip this step if it is already on your iPhone.</p>
<a class="go quiet" href="https://apps.apple.com/app/id1473805438">Open a-Shell in the App Store</a>
</li>

<li>
<h3>Install</h3>
<p>Safari asks to open a-Shell: tap Open. It downloads the tool, checks it, then a practice run prints <code>PRACTICE RUN: __CHECKS__ of __CHECKS__ passed</code>. No key is needed for this step.</p>
<a class="go" id="install-all" href="__ALL_LINK__">Install all: claudekey and OCR Plus</a>
<a class="go quiet" id="install" href="__INSTALL_LINK__">Install claudekey only</a>
<p>Install all ends with <code>INSTALL ALL: claudekey ok, OCR Plus ok</code>. OCR Plus runs its own check as well.</p>
<div class="else">
<p><b>If that fails:</b> this button carries the whole tool in the link, so it needs no download. A long line of letters scrolls past first.</p>
<a class="go quiet" id="install-offline" href="__OFFLINE_LINK__">Install claudekey without a download</a>
<p><b>If no button does anything:</b> tap Copy installer, open a-Shell, and type these two lines.</p>
<button class="go quiet" id="copy" type="button">Copy installer</button>
<p class="said" id="copied" role="status"></p>
<textarea id="source" readonly hidden aria-label="Installer code"></textarea>
<p><code>pbpaste &gt; claudekey.py</code></p>
<p><code>python3 claudekey.py selftest</code></p>
</div>
</li>

<li>
<h3>Copy your key</h3>
<p>Sign in, tap <b>Create key</b>, then tap Copy. Leave the key on the clipboard and come back here. API use is billed apart from a Claude app plan.</p>
<a class="go quiet" href="https://platform.claude.com/settings/keys">Open the API keys page</a>
</li>

<li>
<h3>Save the key</h3>
<p>The tool takes the key from the clipboard, checks it with Claude's servers, saves it for every new a-Shell window, and clears the clipboard. It prints only the last 4 characters.</p>
<a class="go" id="save" href="__SAVE_LINK__">Save my key in a-Shell</a>
<div class="else">
<p><b>If the button does nothing:</b> open a-Shell and type</p>
<p><code>python3 claudekey.py</code></p>
<p>If it says it cannot read the clipboard, type <code>pbpaste | python3 claudekey.py --stdin</code></p>
</div>
</li>

<li>
<h3>Check it and tell Claude</h3>
<p>Prints a report and copies it. The key is not in the report. Paste it into your Claude chat so the setup can be confirmed.</p>
<a class="go" id="check" href="__CHECK_LINK__">Run the check</a>
<div class="else">
<p><b>If the button does nothing:</b> open a-Shell and type</p>
<p><code>python3 claudekey.py check --copy</code></p>
</div>
</li>

<li>
<h3>Read your newest screenshot</h3>
<p>Any time after setup. In Photos, tap Share, then Save to Files, then a-Shell. This button reads the newest picture in that folder as a chat and flags any phone number. It is one paid request.</p>
<a class="go quiet" id="latest" href="__LATEST_LINK__">Read newest screenshot</a>
<div class="else">
<p><b>If the button does nothing:</b> open a-Shell and type</p>
<p><code>python3 claudekey.py read --latest --chat</code></p>
</div>
</li>

</ol>
</section>

<style>
.form{display:flex;flex-direction:column;gap:.8rem}
.form label{display:flex;flex-direction:column;gap:.3rem;font-size:.9rem;color:var(--muted)}
.form label.tick{flex-direction:row;align-items:center;gap:.6rem;color:var(--ink);font-size:1rem;min-height:2.75rem}
.form input[type=text],.form input[type=number],.form input[type=search],.form select{font:400 1rem/1.3 var(--body);color:var(--ink);background:var(--paper);border:1px solid var(--line);border-radius:8px;padding:.7rem;width:100%}
.form input[type=checkbox]{width:1.35rem;height:1.35rem;accent-color:var(--accent);flex:none}
.out{background:var(--code);border-radius:8px;padding:.8rem;font:400 .9rem/1.45 var(--mono);overflow-wrap:anywhere}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:.6rem}
.sum{font-size:1.15rem;font-weight:600}
</style>

<section class="tab" id="commands">
<h2>Commands</h2>
<p class="lead">Pick what you want done. The page writes the exact command and a button that runs it in a-Shell.</p>
<div class="panel form">
<label>What to do<select id="task"></select></label>
<div class="form" id="task-form"></div>
<div class="out" id="built" aria-live="polite"></div>
<p class="note" id="built-note" role="status"></p>
<a class="go" id="run" href="#commands">Run in a-Shell</a>
<button class="go quiet" id="copy-built" type="button">Copy the command</button>
<p class="said" id="built-said" role="status"></p>
</div>
<p class="lead">Nothing you type here leaves this page. Never type your key here: the tool takes it from the clipboard.</p>
</section>

<section class="tab" id="cost">
<h2>Cost</h2>
<p class="lead">API use is billed by tokens, apart from a Claude app plan. Enter your prices from the <a href="https://docs.claude.com/en/docs/about-claude/pricing">pricing page</a> to see a monthly estimate and set a limit on the phone.</p>
<div class="panel form">
<label>Screenshots read each day<input type="number" id="c-shots" inputmode="numeric" min="0" value="5"></label>
<label class="tick"><input type="checkbox" id="c-drafts">Ask for reply drafts each time</label>
<div class="pair">
<label>Tokens in, each screenshot<input type="number" id="c-in" inputmode="numeric" min="0" value="1600"></label>
<label>Tokens out, each screenshot<input type="number" id="c-out" inputmode="numeric" min="0" value="400"></label>
</div>
<div class="pair">
<label>Price in, $ per million<input type="number" id="c-pin" inputmode="decimal" min="0" step="any" placeholder="0.00"></label>
<label>Price out, $ per million<input type="number" id="c-pout" inputmode="decimal" min="0" step="any" placeholder="0.00"></label>
</div>
<p class="sum" id="c-sum" aria-live="polite"></p>
<p id="c-detail"></p>
<div id="c-set" hidden>
<p>Put the same prices and a limit on the phone, so the tool stops before the estimate is passed:</p>
<div class="out" id="c-rates"></div>
<a class="go quiet" id="c-rates-run" href="#cost">Save these prices in a-Shell</a>
<div class="out" id="c-cap"></div>
<a class="go quiet" id="c-cap-run" href="#cost">Set this limit in a-Shell</a>
</div>
</div>
<p class="lead">The token numbers are starting guesses. After a few reads, <code>python3 claudekey.py usage</code> shows your real numbers. Put those here.</p>
</section>

<style>
ul.found{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:.6rem}
ul.found>li{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:.8rem 1rem;display:flex;flex-direction:column;gap:.35rem}
ul.found>li>b{font-weight:600}
ul.found>li>span{color:var(--muted)}
ul.found>li>code{align-self:flex-start}
</style>

<section class="tab" id="fix">
<h2>Fix a problem</h2>
<p class="lead">Type a few words of what a-Shell printed.</p>
<div class="form"><label>What it said<input type="search" id="fix-q" placeholder="for example: clipboard" autocomplete="off"></label></div>
<ul class="found" id="fixes">
__FIXES_HTML__
</ul>
<p class="note" id="fix-none" hidden>Nothing matches. Run the check on the Setup tab and paste the report to Claude.</p>
</section>

<section class="tab" id="more">
<h2>More</h2>

<div class="panel">
<h3>Read straight from the Share sheet</h3>
<p>A Shortcut can hand a screenshot to the tool without opening Files. These steps follow a-Shell's own Shortcuts actions and have not been tried on an iPhone yet.</p>
<ol>
<li>In the Shortcuts app, make a new shortcut and name it Read with Claude.</li>
<li>In its details, turn on Show in Share Sheet and let it receive Images.</li>
<li>Add the a-Shell action <b>Put File</b> and set its file to the Shortcut Input.</li>
<li>Add the a-Shell action <b>Execute Command</b>, set it to run In App, and paste this line:</li>
</ol>
<div class="out" id="shortcut-line">__SHORTCUT_LINE__</div>
<button class="go quiet" id="copy-shortcut" type="button">Copy that line</button>
<p class="said" id="shortcut-said" role="status"></p>
<p>Then in Photos, tap Share and pick Read with Claude.</p>
</div>

<div class="panel form">
<h3>Every command</h3>
<label>Find a command<input type="search" id="cmd-q" placeholder="for example: drafts" autocomplete="off"></label>
<ul class="found" id="all-commands">
__COMMANDS_HTML__
</ul>
<p class="note" id="cmd-none" hidden>No command matches.</p>
</div>

<div class="panel">
<h3>What is kept, and where</h3>
<p>The key, your own number, your tone notes and your limits are kept only in a-Shell's own folder on this iPhone. The key is sent only to api.anthropic.com. Pictures you read go to Claude's servers and nowhere else. Install all and <code>python3 claudekey.py get-plus</code> download OCR Plus from this site and send nothing.</p>
<p><code>python3 claudekey.py forget</code> removes every key, your number, your notes and your limits from this iPhone.</p>
</div>

<div class="panel">
<h3>How it was tested</h3>
__REPORT_HTML__
<p>The practice run on your phone repeats __CHECKS__ of those checks with no key and no internet. Nothing here has run on an iPhone yet, so the first practice run on yours is the real test.</p>
<p>Tool fingerprint (SHA-256): <code>__SHA__</code></p>
<p><a href="https://github.com/ryanhebert0511/h/tree/gh-pages/claudekey">Source and tests</a></p>
</div>

<div class="panel">
<h3>Your other tools on this site</h3>
<p><a href="https://ryanhebert0511.github.io/h/ocr/">OCR Plus</a> reads screenshots on the phone with no paid requests. Add <code>--plus</code> to a read to get its report too.</p>
<p><a href="https://ryanhebert0511.github.io/h/ictrl/">iCTRL on this iPhone</a></p>
<p>For a Home Screen icon, open this page in Safari, tap Share, then Add to Home Screen.</p>
</div>
</section>

</main>

<style>
nav.tabs{position:fixed;left:0;right:0;bottom:0;background:var(--card);border-top:1px solid var(--line);display:grid;grid-template-columns:repeat(5,1fr);padding-bottom:env(safe-area-inset-bottom,0)}
nav.tabs a{display:block;text-align:center;text-decoration:none;color:var(--muted);font:600 .82rem/1 var(--body);padding:1.05rem .2rem 1rem;border-top:3px solid transparent;margin-top:-1px}
nav.tabs a.on{color:var(--accent);border-top-color:var(--accent)}
html:not(.js) nav.tabs{position:static}
</style>
<nav class="tabs" aria-label="Sections">
<a href="#setup" class="on">Setup</a>
<a href="#commands">Commands</a>
<a href="#cost">Cost</a>
<a href="#fix">Fix</a>
<a href="#more">More</a>
</nav>

<script id="packed" type="text/plain">__SOURCE_B64__</script>
<script id="tasks" type="application/json">__TASKS_JSON__</script>
<script>
(function () {
  var doc = document, root = doc.documentElement;
  function $(id) { return doc.getElementById(id); }
  function link(command) { return "ashell:" + encodeURIComponent(command); }

  /* Copy with a fallback: where the clipboard is refused, the text is selected for a manual copy. */
  function copy(text, said, done, box) {
    function fail() {
      if (box) { box.value = text; box.hidden = false; box.focus(); box.select(); }
      said.textContent = box ? "Copy did not work here. The code is selected below: tap Copy on it." : "Copy did not work here. Press and hold the line above, then tap Copy.";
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

  /* Tabs */
  var tabs = [].slice.call(doc.querySelectorAll("section.tab"));
  var navs = [].slice.call(doc.querySelectorAll("nav.tabs a"));
  function show(name) {
    if (!tabs.some(function (tab) { return tab.id === name; })) { name = "setup"; }
    tabs.forEach(function (tab) { tab.classList.toggle("on", tab.id === name); });
    doc.body.setAttribute("data-tab", name);
    navs.forEach(function (a) {
      var on = a.getAttribute("href") === "#" + name;
      a.classList.toggle("on", on);
      if (on) { a.setAttribute("aria-current", "page"); } else { a.removeAttribute("aria-current"); }
    });
  }
  root.classList.add("js");
  function fromHash() { show((location.hash || "#setup").slice(1)); window.scrollTo(0, 0); }
  window.addEventListener("hashchange", fromHash);
  fromHash();

  /* Theme: auto, light, dark. Remembered on this device when the browser allows it. */
  var themes = ["auto", "light", "dark"], theme = "auto";
  try { theme = localStorage.getItem("claudekey-theme") || "auto"; } catch (error) { theme = "auto"; }
  if (themes.indexOf(theme) < 0) { theme = "auto"; }
  function paint() {
    if (theme === "auto") { root.removeAttribute("data-theme"); } else { root.setAttribute("data-theme", theme); }
    $("theme").textContent = "Theme: " + theme;
  }
  $("theme").addEventListener("click", function () {
    theme = themes[(themes.indexOf(theme) + 1) % themes.length];
    try { localStorage.setItem("claudekey-theme", theme); } catch (error) { /* not remembered here */ }
    paint();
  });
  paint();

  /* Command builder. Every typed value is reduced to plain characters, so a name can never add a second command. */
  var TOOL = "python3 ~/Documents/claudekey.py";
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
    var wrap = doc.createElement("label"), input = doc.createElement("input");
    wrap.textContent = label;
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
      var wrap = doc.createElement("label"), box = doc.createElement("input");
      wrap.className = "tick";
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
  }
  tasks.forEach(function (task) {
    var option = doc.createElement("option");
    option.value = task.id; option.textContent = task.label;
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
  draw();

  /* Cost estimate. A reply draft is counted as one more request of about 600 tokens in and 200 out. */
  function number(id) { var v = parseFloat($(id).value); return isFinite(v) && v >= 0 ? v : NaN; }
  function tidy(v) { return String(+v.toFixed(4)); }
  function cost() {
    var shots = number("c-shots"), tin = number("c-in"), tout = number("c-out"), pin = number("c-pin"), pout = number("c-pout");
    var set = $("c-set");
    if (isNaN(shots) || isNaN(tin) || isNaN(tout)) { $("c-sum").textContent = "Fill in the first three numbers."; $("c-detail").textContent = ""; set.hidden = true; return; }
    var reads = Math.round(shots * 30), extra = $("c-drafts").checked ? reads : 0;
    var tokensIn = reads * tin + extra * 600, tokensOut = reads * tout + extra * 200;
    $("c-detail").textContent = "About " + (reads + extra).toLocaleString("en-US") + " paid requests a month: " +
      Math.round(tokensIn).toLocaleString("en-US") + " tokens in and " + Math.round(tokensOut).toLocaleString("en-US") + " out.";
    if (isNaN(pin) || isNaN(pout)) { $("c-sum").textContent = "Enter your two prices to see dollars."; set.hidden = true; return; }
    var dollars = (tokensIn * pin + tokensOut * pout) / 1e6, limit = Math.max(1, Math.ceil(dollars * 1.5));
    $("c-sum").textContent = "About $" + dollars.toFixed(2) + " a month";
    var rates = "python3 ~/Documents/claudekey.py rates " + tidy(pin) + " " + tidy(pout);
    var cap = "python3 ~/Documents/claudekey.py cap --dollars " + limit;
    $("c-rates").textContent = rates; $("c-rates-run").setAttribute("href", link(rates));
    $("c-cap").textContent = cap; $("c-cap-run").setAttribute("href", link(cap));
    set.hidden = false;
  }
  ["c-shots", "c-in", "c-out", "c-pin", "c-pout", "c-drafts"].forEach(function (id) {
    $(id).addEventListener("input", cost); $(id).addEventListener("change", cost);
  });
  cost();

  /* Search boxes */
  function search(inputId, listId, noneId) {
    var items = [].slice.call($(listId).children);
    $(inputId).addEventListener("input", function () {
      var words = $(inputId).value.toLowerCase().split(/\s+/).filter(Boolean), shown = 0;
      items.forEach(function (item) {
        var text = item.textContent.toLowerCase();
        var hit = words.every(function (word) { return text.indexOf(word) >= 0; });
        item.hidden = !hit; if (hit) { shown += 1; }
      });
      $(noneId).hidden = shown > 0;
    });
  }
  search("fix-q", "fixes", "fix-none");
  search("cmd-q", "all-commands", "cmd-none");
})();
</script>
</body>
</html>
'''


def practice_run_count(tool_path):
    """Run the tool's own practice run and return how many checks it reports."""
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, CLAUDEKEY_HOME=home)
        done = subprocess.run([sys.executable, tool_path, "selftest"], env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True, timeout=120, check=False)
    found = re.search(r"PRACTICE RUN: (\d+) of (\d+) passed", done.stdout)
    if done.returncode != 0 or not found or found.group(1) != found.group(2):
        raise ValueError("the practice run did not pass, so no page was built:\n" + done.stdout[-600:])
    return found.group(1)


def build(tool_path, out_dir):
    with open(tool_path, "r", encoding="utf-8", newline="") as stream:
        source = stream.read()
    version = re.search(r'^VERSION = "([^"]+)"', source, re.M).group(1)
    checks = practice_run_count(tool_path)
    sha = hashlib.sha256(source.encode("utf-8")).hexdigest()
    fill = {
        "__VERSION__": html.escape(version),
        "__CHECKS__": checks,
        "__SHA__": sha,
        "__INSTALL_LINK__": html.escape(plain_link(INSTALL_LINE), quote=True),
        "__ALL_LINK__": html.escape(plain_link(INSTALL_ALL_LINE), quote=True),
        "__TASKS_JSON__": json.dumps(TASKS).replace("</", "<\\/"),
        "__FIXES_HTML__": fixes_html(),
        "__COMMANDS_HTML__": commands_html(help_rows(tool_path)),
        "__REPORT_HTML__": report_html(os.path.dirname(os.path.abspath(tool_path))),
        "__SHORTCUT_LINE__": html.escape(run_command("read", "--latest", "--chat")),
        "__OFFLINE_LINK__": html.escape(ashell_link(install_command(source)), quote=True),
        "__SAVE_LINK__": html.escape(plain_link(run_command()), quote=True),
        "__CHECK_LINK__": html.escape(plain_link(run_command("check", "--copy")), quote=True),
        "__LATEST_LINK__": html.escape(plain_link(run_command("read", "--latest", "--chat")), quote=True),
        "__SOURCE_B64__": base64.b64encode(source.encode("utf-8")).decode("ascii"),
    }
    for mark in fill:
        if mark not in PAGE:
            raise ValueError("page is missing %s" % mark)
    # one pass, so text that was just filled in is never searched again
    page = re.sub("|".join(re.escape(mark) for mark in fill), lambda found: fill[found.group(0)], PAGE)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8", newline="\n") as stream:
        stream.write(page)
    with open(os.path.join(out_dir, "claudekey.py"), "w", encoding="utf-8", newline="") as stream:
        stream.write(source)
    for name, line, extra in (("install.sh", INSTALL_LINE, ""), ("install-all.sh", INSTALL_ALL_LINE, " all")):
        script = INSTALL_SH
        if extra:
            script = script.replace('CK_BASE="${CK_BASE', ALL_NOTE + 'CK_BASE="${CK_BASE')
        for mark, value in (("__SITE__", SITE), ("__LINE__", line), ("__SHA__", sha), ("__VERSION__", version), ("__ALL__", extra)):
            script = script.replace(mark, value)
        with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="\n") as stream:
            stream.write(script)
    report = os.path.join(os.path.dirname(os.path.abspath(tool_path)), "report.json")
    if os.path.exists(report):
        with open(report, "rb") as source_file, open(os.path.join(out_dir, "report.json"), "wb") as copy_file:
            copy_file.write(source_file.read())
    icon = os.path.join(out_dir, "icon-180.png")
    if not os.path.exists(icon):
        make_icon(icon)
    return {"version": version, "checks": checks, "sha": sha, "page_bytes": len(page.encode("utf-8")),
            "install_link_chars": len(fill["__INSTALL_LINK__"])}


if __name__ == "__main__":
    info = build(sys.argv[1], sys.argv[2])
    for name in sorted(info):
        print("%s: %s" % (name, info[name]))
