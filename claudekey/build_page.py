#!/usr/bin/env python3
"""Build the install page for claudekey.py.

    python3 build_page.py claudekey.py dist/

Writes dist/index.html (the page) and dist/claudekey.py (an exact copy of the tool).
The page carries the whole tool inside it, so it needs no other download.
"""
import base64
import hashlib
import html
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
if [ "$ck_ok" = 1 ]; then python3 "$CK_DIR/claudekey.new" finish-install "$CK_SHA"; fi
"""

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
<meta name="claude:search" content="Install page for claudekey, a one-file tool that puts a Claude API key into the a-Shell app on iPhone. It has numbered steps with tap buttons that install the tool, save the key and run a check, plus typed commands as a fallback. Also called an API key installer or ANTHROPIC_API_KEY setup.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@400;600&display=swap" rel="stylesheet">
<style>
/* Layout idea: one narrow column of numbered steps, each with one big button and a typed fallback. */
:root{--paper:#f3f6f9;--card:#ffffff;--ink:#17212b;--muted:#566473;--line:#d3dbe3;--accent:#1c5cb8;--on-accent:#ffffff;--good:#1b7a4e;--code:#e8edf2;
--body:"IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif;--mono:"IBM Plex Mono",ui-monospace,Menlo,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark;--paper:#0f151b;--card:#161e27;--ink:#e5ecf2;--muted:#9babb9;--line:#2a3643;--accent:#86b4ff;--on-accent:#0b121a;--good:#62d39c;--code:#1d2732}}
:root[data-theme="dark"]{color-scheme:dark;--paper:#0f151b;--card:#161e27;--ink:#e5ecf2;--muted:#9babb9;--line:#2a3643;--accent:#86b4ff;--on-accent:#0b121a;--good:#62d39c;--code:#1d2732}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font:400 1rem/1.5 var(--body)}
main{max-width:34rem;margin:0 auto;padding:1.5rem 1rem 3rem;display:flex;flex-direction:column;gap:1.25rem}
h1,h2{margin:0;text-wrap:balance;line-height:1.2}
p{margin:0}
a{color:var(--accent)}
code{font:400 .92em/1.4 var(--mono);background:var(--code);padding:.1em .35em;border-radius:4px;overflow-wrap:anywhere}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
</style>
</head>
<body>
<main>

<style>
.top{display:flex;flex-direction:column;gap:.6rem}
.top h1{font-size:1.6rem;font-weight:600}
.top p{color:var(--muted)}
.chip{align-self:flex-start;font:600 .78rem/1 var(--mono);color:var(--good);border:1px solid var(--good);border-radius:999px;padding:.4rem .7rem}
</style>
<header class="top">
<span class="chip">claudekey __VERSION__ &middot; tested on a computer, not yet on an iPhone</span>
<h1>Claude key setup for iPhone</h1>
<p>Puts your Claude API key into a-Shell, checks it with Claude's servers, and never shows it on screen. Do steps 1 to 5 in order. Each one is a single tap.</p>
</header>

<style>
ol.steps{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:1rem;counter-reset:step}
ol.steps>li{counter-increment:step;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:1rem;display:flex;flex-direction:column;gap:.7rem}
ol.steps h2{font-size:1.1rem;font-weight:600;display:flex;gap:.6rem;align-items:baseline}
ol.steps h2::before{content:counter(step);font:600 1rem/1 var(--mono);color:var(--on-accent);background:var(--accent);border-radius:6px;padding:.3rem .5rem}
.go{display:block;text-align:center;text-decoration:none;font:600 1.05rem/1.2 var(--body);color:var(--on-accent);background:var(--accent);border:0;border-radius:8px;padding:.95rem 1rem;width:100%;cursor:pointer}
.go.quiet{color:var(--accent);background:transparent;border:1.5px solid var(--accent)}
.else{font-size:.9rem;color:var(--muted);border-top:1px dashed var(--line);padding-top:.6rem;display:flex;flex-direction:column;gap:.4rem}
.else b{color:var(--ink);font-weight:600}
.said{font-size:.9rem;color:var(--good);min-height:1.2em}
textarea{width:100%;height:7rem;font:400 .7rem/1.3 var(--mono);background:var(--code);color:var(--ink);border:1px solid var(--line);border-radius:6px;padding:.5rem}
[hidden]{display:none!important}
</style>
<ol class="steps">

<li>
<h2>Get a-Shell</h2>
<p>A free terminal app. Skip this step if it is already on your iPhone.</p>
<a class="go quiet" href="https://apps.apple.com/app/id1473805438">Open a-Shell in the App Store</a>
</li>

<li>
<h2>Install the tool</h2>
<p>Safari asks to open a-Shell: tap Open. It downloads the tool, checks it, then a practice run prints <code>PRACTICE RUN: __CHECKS__ of __CHECKS__ passed</code>. No key is needed for this step.</p>
<a class="go" id="install" href="__INSTALL_LINK__">Install in a-Shell</a>
<div class="else">
<p><b>If that fails:</b> this second button carries the whole tool in the link, so it needs no download. A long line of letters scrolls past first.</p>
<a class="go quiet" id="install-offline" href="__OFFLINE_LINK__">Install without a download</a>
<p><b>If neither button does anything:</b> tap Copy installer, open a-Shell, and type these two lines.</p>
<button class="go quiet" id="copy" type="button">Copy installer</button>
<p class="said" id="copied" role="status"></p>
<textarea id="source" readonly hidden aria-label="Installer code"></textarea>
<p><code>pbpaste &gt; claudekey.py</code></p>
<p><code>python3 claudekey.py selftest</code></p>
</div>
</li>

<li>
<h2>Copy your key</h2>
<p>Sign in, tap <b>Create key</b>, then tap Copy. Leave the key on the clipboard and come back here. API use is billed apart from a Claude app plan.</p>
<a class="go quiet" href="https://platform.claude.com/settings/keys">Open the API keys page</a>
</li>

<li>
<h2>Save the key</h2>
<p>The tool takes the key from the clipboard, checks it with Claude's servers, saves it for every new a-Shell window, and clears the clipboard. It prints only the last 4 characters.</p>
<a class="go" id="save" href="__SAVE_LINK__">Save my key in a-Shell</a>
<div class="else">
<p><b>If the button does nothing:</b> open a-Shell and type</p>
<p><code>python3 claudekey.py</code></p>
<p>If it says it cannot read the clipboard, type <code>pbpaste | python3 claudekey.py --stdin</code></p>
</div>
</li>

<li>
<h2>Check it and tell Claude</h2>
<p>Prints a report and copies it. The key is not in the report. Paste it into your Claude chat so the setup can be confirmed.</p>
<a class="go" id="check" href="__CHECK_LINK__">Run the check</a>
<div class="else">
<p><b>If the button does nothing:</b> open a-Shell and type</p>
<p><code>python3 claudekey.py check --copy</code></p>
</div>
</li>

<li>
<h2>Read your newest screenshot</h2>
<p>Optional, any time after setup. In Photos, tap Share, then Save to Files, then a-Shell. This button reads the newest picture in that folder as a chat and flags any phone number. It is one paid request.</p>
<a class="go quiet" id="latest" href="__LATEST_LINK__">Read newest screenshot</a>
<div class="else">
<p><b>If the button does nothing:</b> open a-Shell and type</p>
<p><code>python3 claudekey.py read --latest --chat</code></p>
</div>
</li>

</ol>

<style>
.more{display:flex;flex-direction:column;gap:.6rem;font-size:.95rem}
.more h2{font-size:1.05rem;font-weight:600}
.more ul{margin:0;padding-left:1.1rem;display:flex;flex-direction:column;gap:.45rem}
.more .fine{color:var(--muted);font-size:.85rem}
</style>
<section class="more">
<h2>After setup</h2>
<ul>
<li><code>python3 claudekey.py test</code> sends one tiny message to prove the account can be used. It costs a fraction of a cent.</li>
<li><code>python3 claudekey.py read shot.png --chat</code> reads the text in a chat screenshot and flags any phone number in it. Save the picture into the a-Shell folder in Files first. Each picture is a paid request.</li>
<li>Add <code>--name Anna --app Hinge</code> to save a contact card when her number is in the picture. Your own number is left out.</li>
<li><code>python3 claudekey.py read a.png b.png --join --chat</code> reads several screenshots as one conversation.</li>
<li><code>python3 claudekey.py cap 100</code> stops the tool after 100 paid requests in a month. <code>python3 claudekey.py usage</code> shows the count.</li>
<li>Add <code>--drafts</code> for three reply drafts to pick from. Nothing is sent for you, and none are written when her number is in the picture.</li>
<li>Add <code>--plus</code> to pass the chat to <a href="https://ryanhebert0511.github.io/h/ocr/">OCR Plus</a> for its full report, if OCR Plus is installed.</li>
<li><code>python3 claudekey.py read letter.pdf</code> reads a PDF the same way.</li>
<li><code>python3 claudekey.py rates 1 5</code> saves your prices per million tokens, so <code>usage</code> shows dollars and <code>cap --dollars 5</code> can stop at about $5 a month.</li>
<li><code>python3 claudekey.py save-as work</code> keeps the key in use under a name. <code>python3 claudekey.py use work</code> switches back to it.</li>
<li><code>python3 claudekey.py forget</code> removes every key from this iPhone.</li>
<li>For a Home Screen icon, open this page in Safari, tap Share, then Add to Home Screen.</li>
</ul>
<p class="fine">The key is stored only in a-Shell's own folder on this iPhone and is sent only to api.anthropic.com. This page holds the tool's code and nothing else. Tool fingerprint (SHA-256): <code>__SHA__</code></p>
</section>

</main>
<script id="packed" type="text/plain">__SOURCE_B64__</script>
<script>
(function () {
  function sourceText() {
    var bytes = Uint8Array.from(atob(document.getElementById("packed").textContent.trim()), function (c) { return c.charCodeAt(0); });
    return new TextDecoder("utf-8").decode(bytes);
  }
  var button = document.getElementById("copy");
  var said = document.getElementById("copied");
  var box = document.getElementById("source");
  function showBox(text) {
    box.value = text;
    box.hidden = false;
    box.focus();
    box.select();
    said.textContent = "Copy did not work here. The code is selected below: tap Copy on it.";
  }
  button.addEventListener("click", function () {
    var text = sourceText();
    try {
      navigator.clipboard.writeText(text).then(function () {
        said.textContent = "Copied. Now open a-Shell and type the two lines below.";
      }, function () { showBox(text); });
    } catch (error) { showBox(text); }
  });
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
    script = INSTALL_SH
    for mark, value in (("__SITE__", SITE), ("__LINE__", INSTALL_LINE), ("__SHA__", sha), ("__VERSION__", version)):
        script = script.replace(mark, value)
    with open(os.path.join(out_dir, "install.sh"), "w", encoding="utf-8", newline="\n") as stream:
        stream.write(script)
    icon = os.path.join(out_dir, "icon-180.png")
    if not os.path.exists(icon):
        make_icon(icon)
    return {"version": version, "checks": checks, "sha": sha, "page_bytes": len(page.encode("utf-8")),
            "install_link_chars": len(fill["__INSTALL_LINK__"])}


if __name__ == "__main__":
    info = build(sys.argv[1], sys.argv[2])
    for name in sorted(info):
        print("%s: %s" % (name, info[name]))
