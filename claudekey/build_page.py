#!/usr/bin/env python3
"""Build the claudekey website.

    python3 build_page.py claudekey.py dist/

Writes dist/index.html (the page), dist/claudekey.py (an exact copy of the tool), the three
installers (go.sh is the one behind the big red tag), the app manifest, the offline worker
and the icons. The page carries the whole tool and its own fonts, so it needs no other site.
"""
import base64
import functools
import hashlib
import html
import http.server
import importlib.util
import json
import os
import shutil
import re
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import zlib

SAFE_COMMAND = re.compile(r"^[A-Za-z0-9 _\-=.,'()\"]+$")
SITE = "https://ryanhebert0511.github.io/h/claudekey"
INSTALL_LINE = "curl -fsSL %s/install.sh | sh" % SITE
INSTALL_ALL_LINE = "curl -fsSL %s/install-all.sh | sh" % SITE
GO_LINE = "curl -fsSL %s/go.sh | sh" % SITE
SITE_VERSION = "3.0"
TOOL_ON_PHONE = "python3 ~/Documents/claudekey.py"

# a-Shell's sh is dash running inside the app. The scripts already on this site
# keep to these rules, so this one does too: no exit, no cd, no pipes, no
# heredocs, no python3 -c, and Python starts on the last line.
INSTALL_SH = """#!/bin/sh
# One-tap install of claudekey for a-Shell (free on the App Store).
# Tap the button on __SITE__/ or paste this line into a-Shell:
#   __LINE__
# It downloads one Python file into Documents. That file checks itself against
# the fingerprint below, swaps itself in and runs a practice run. An older copy
# stays in place unless the fingerprint matches. Run it again at any time to update.
CK_BASE="${CK_BASE:-__SITE__}"
CK_SHA="__SHA__"
CK_DIR="$HOME/Documents"
ck_ok=0
if [ ! -d "$CK_DIR" ]; then
  CK_DIR="$HOME"
fi
echo "Downloading claudekey __VERSION__ ..."
rm -f "$CK_DIR/claudekey.new"
# What counts is that the file arrived, not curl's exit code: older a-Shell versions
# share one exit code between commands that run at the same time, as these do.
curl -fsSL --connect-timeout 20 --max-time 120 --retry 2 "$CK_BASE/claudekey.py" -o "$CK_DIR/claudekey.new"
if [ -s "$CK_DIR/claudekey.new" ]; then
  ck_ok=1
  echo "Checking it. If the next line does not say Installed, tap the same button again."
else
  echo "The download failed. Check the internet connection, then tap the same button again."
  rm -f "$CK_DIR/claudekey.new"
fi
if [ "$ck_ok" = 1 ]; then python3 "$CK_DIR/claudekey.new" finish-install "$CK_SHA"__ALL__; fi
"""
ALL_NOTE = """# This is the Install all script: after claudekey has passed its practice run,
# claudekey downloads OCR Plus from https://ryanhebert0511.github.io/h/ocr/,
# checks it against that page's fingerprint and lets it install itself.
"""
GO_NOTE = """# This is the one-button setup. After claudekey has passed its practice run it does the
# rest: it installs OCR Plus from https://ryanhebert0511.github.io/h/ocr/, takes the Claude
# API key from the clipboard, checks it with api.anthropic.com, saves it on this iPhone, and
# opens the website again with a short result. The key is never printed or put in the address.
"""

# The command builder on the page is made from this list, and the page tests run
# every entry against the tool, so the page cannot offer a command the tool lacks.
READ_OPTIONS = [["--chat", "It is a chat: mark who said what"], ["--drafts", "Three reply drafts to pick from"],
                ["--page", "Show it as a page with copy buttons"], ["--plus", "Also run OCR Plus on it"], ["--no-save", "Do not keep a text copy"]]
READ_FIELDS = [{"flag": "--name", "label": "Her name, for a contact card", "kind": "word"},
               {"flag": "--app", "label": "App she is on", "kind": "word"}]
TASKS = [
    {"id": "latest", "label": "Read my newest screenshot", "base": "read --latest", "options": READ_OPTIONS,
     "fields": READ_FIELDS, "on": ["--chat", "--page"], "paid": True},
    {"id": "new", "label": "Read everything saved since last time", "base": "read --new", "options": READ_OPTIONS,
     "fields": READ_FIELDS, "on": ["--chat", "--page"], "paid": True},
    {"id": "file", "label": "Read one picture, PDF or screen recording", "base": "read", "files": 1, "options": READ_OPTIONS,
     "fields": READ_FIELDS, "on": ["--chat"], "paid": True},
    {"id": "join", "label": "Read several screenshots as one chat", "base": "read", "files": 2, "fixed": ["--join"],
     "options": READ_OPTIONS, "fields": READ_FIELDS, "on": ["--chat"], "paid": True},
    {"id": "go", "label": "Finish or repair my setup", "base": "go",
     "options": [["--stay", "Stay in a-Shell at the end"]]},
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
    ("One thing is left: your key.", "Make a key, tap Copy, then tap the red tag on Home again. Everything else is already done.", ""),
    ("iPhone did not allow the paste.", "Tap the red tag again. When iPhone asks, tap Allow Paste. To stop the question, open Settings, Apps, a-Shell, Paste from Other Apps, and pick Allow.", ""),
    ("What you copied cannot be used", "The reason is on the same line. Go back to the keys page and tap Copy beside the key. It starts with sk-ant-. Then tap the red tag again.", ""),
    ("The key could not be checked.", "The connection or Claude's servers had a problem. Wait a few minutes, then tap the red tag again.", "python3 ~/Documents/claudekey.py go"),
    ("This device did not let the tool read the clipboard.", "Type the key in instead. The tool asks for it and never shows it.", "python3 ~/Documents/claudekey.py --type"),
    ("No key on the clipboard.", "Go back to the API keys page, tap Copy beside the key, then tap Save a key again.", ""),
    ("That does not look like a Claude API key", "Part of the key was missed. Copy the whole key again. It starts with sk-ant-.", ""),
    ("NOT ACCEPTED: Claude's servers do not know this key", "The key was mistyped, deleted or has expired. Create a new key and save that one.", ""),
    ("ACCEPTED, but the account has a billing problem", "Add credit under Billing in the Claude Console. With a Max, Ultra or Team plan, claim its monthly API credits first: claude.ai, Settings, Billing, API credits.", ""),
    ("COULD NOT CHECK: the request was turned down", "The line under it in the report says why. Look at Billing and Limits in the Claude Console, then run the check again.", "python3 ~/Documents/claudekey.py check"),
    ("COULD NOT CHECK: no connection to api.anthropic.com", "The phone is offline or a filter blocks the address. Check Wi-Fi or cellular, then run the check again.", "python3 ~/Documents/claudekey.py check"),
    ("COULD NOT CHECK: the secure connection failed", "Set the date and time to automatic in Settings, then run the check again.", "python3 ~/Documents/claudekey.py check"),
    ("ACCEPTED, but this key is not allowed to list models", "The key is real, but its workspace or organization blocks this request. In the Claude Console, look at the key's workspace and what it may use, or create a key in another workspace.", ""),
    ("COULD NOT CHECK: Claude's servers are busy or down", "Nothing is wrong on your side. Wait a few minutes, then run the check again.", "python3 ~/Documents/claudekey.py check"),
    ("COULD NOT CHECK: the connection timed out", "The connection is slow or blocked. Move to a better signal or another Wi-Fi, then run the check again.", "python3 ~/Documents/claudekey.py check"),
    ("COULD NOT CHECK: unexpected reply", "Claude's servers sent something the tool did not expect. The line under it in the report has the HTTP code. Run the check again. If it repeats, paste the report to Claude.", "python3 ~/Documents/claudekey.py check"),
    ("ACCEPTED, but you are being rate limited right now", "Wait a minute and try again. Nothing is wrong with the key.", ""),
    ("ACCEPTED, but a spend limit is used up", "The key is fine. A spending limit on the account was reached. Raise it under Limits in the Claude Console, or wait until it starts over.", ""),
    ("NOT USABLE HERE: this key is for the whole organization", "Make another key. Under Scope pick one workspace, not Organization. Then copy it and tap Save a key.", ""),
    ("COULD NOT CHECK: the connection broke off before the whole answer arrived", "The signal dropped half way. Run it again. If it repeats, try another Wi-Fi or switch a VPN off.", "python3 ~/Documents/claudekey.py check"),
    ("NOT SENT: your own monthly limit is used up", "Your own limit stopped it. See the count, then raise the limit or switch it off.", "python3 ~/Documents/claudekey.py usage"),
    ("This key cannot use any model that fits.", "The key's workspace does not allow a model that reads pictures. Check the workspace in the Claude Console.", ""),
    ("No key on this device yet.", "Do steps 3 and 4 on the Setup tab.", ""),
    ("Do not put the key on the command line", "a-Shell keeps typed commands in its history. Copy the key, then run the tool with nothing after it.", "python3 ~/Documents/claudekey.py"),
    ("The download does not match this page yet", "The site was still updating. Wait a few minutes and tap the same button again. Your old copy is untouched.", ""),
    ("The OCR Plus download does not match its fingerprint", "The OCR Plus page was still updating. Try again in a few minutes.", "python3 ~/Documents/claudekey.py get-plus"),
    ("it is not installed; its page is", "OCR Plus is not on this phone yet. Install it, then read with --plus again.", "python3 ~/Documents/claudekey.py get-plus"),
    ("it is a HEIC photo and it could not be converted on this device", "Take a screenshot of the photo and read that. Screenshots are PNG and always work.", ""),
    ("only part of it converted on this device", "This phone's converter cannot open the whole photo. Take a screenshot of it and read that.", ""),
    ("no pictures could be taken from this video on this device", "The recording could not be opened here. Take screenshots while you scroll and read them together.", "python3 ~/Documents/claudekey.py read a.png b.png --join --chat"),
    ("the reply ran out of room before any words came back", "Run the same read again. If it repeats, crop the picture in two and read each half.", ""),
    ("Claude declined this one", "Claude chose not to read this picture. Try a crop that shows only the text you need.", ""),
    ("STOPPED: this device could not write or read a file", "The iPhone is out of storage or the file is locked. Free some space under Settings, General, iPhone Storage, then run it again.", ""),
    ("NOT SAVED: this device could not write the key", "Nothing was stored. Free some space under Settings, General, iPhone Storage, then tap Save a key again.", ""),
    ("The key may still be on the clipboard.", "Copy any other word so it takes the place of the key.", ""),
    ("It could not be copied on this device.", "Press and hold the report in a-Shell, tap Copy, and paste it to Claude.", ""),
    ("The page is saved as claudekey_page.html, but it could not be opened here.", "The words are all in a-Shell above that line. The page is also in the Files app under a-Shell.", ""),
    ("There is no picture in the a-Shell folder yet.", "In Photos, tap Share, then Save to Files, then a-Shell.", ""),
    ("They sent a phone number, so no reply was drafted.", "That is on purpose. Text or call her. Add her name and app to save a contact card.", ""),
    ("Stopped here. Run it again to carry on from this picture.", "A request was turned down part way. Fix the cause shown above it, then run the same command. Nothing is read twice.", "python3 ~/Documents/claudekey.py read --new --chat"),
]
OTHER_FIXES = [
    ("The website did not come back by itself", "Setup still finished. The last lines in a-Shell say SETUP: and what is left. Press and hold the address under them and open it, or just come back here."),
    ("A button on this page does nothing", "Open this page in Safari itself, not inside another app, and check a-Shell is installed. Every button also has a typed command under it."),
    ("can't open file 'claudekey.py'", "The buttons on this page leave a-Shell in another folder, where the short name is not found. Type the whole path: python3 ~/Documents/claudekey.py"),
    ("Not an actual shell", "This copy of a-Shell is too old for the install line. Update a-Shell in the App Store, or use the button that installs without a download."),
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


def report_html(folder):
    """The last full test run, from report.json beside the tool when there is one."""
    try:
        with open(os.path.join(folder, "report.json"), encoding="utf-8") as stream:
            r = json.load(stream)
        browser = ""
        if r.get("browser_checks"):
            browser = " A phone-size browser ran %d checks on this page with no errors%s." % (
                int(r["browser_checks"]), ", in Chromium and again in the Safari engine (WebKit)" if r.get("safari_engine") else "")
        if r.get("site_planted"):
            browser += " %d of %d bugs planted in this page's script were caught by those checks." % (int(r["site_planted_caught"]), int(r["site_planted"]))
        if r.get("fuzz_rounds"):
            browser += " %d odd pastes were thrown at the readers on the Tools tab without a wrong answer or an error." % int(r["fuzz_rounds"])
        return ("<p>Last full test run, %s: %d tool tests and %d page tests passed on Python %s. "
                "%d of %d planted bugs were caught by the tests.%s</p>" % (
                    html.escape(str(r["date"])), int(r["tool_tests"]), int(r["page_tests"]), html.escape(str(r["pythons"])),
                    int(r["planted_caught"]), int(r["planted"]), browser))
    except (OSError, ValueError, KeyError, TypeError):
        return "<p>The tests are in the source folder, linked below.</p>"


def make_icons(out_dir):
    """The app icons: a red key tag with a white key on the wall's teal. The maskable one keeps
    the picture inside the middle so no shape cuts into it."""
    from PIL import Image, ImageDraw
    for name, size, scale in (("icon-180.png", 180, 1.0), ("icon-512.png", 512, 1.0), ("icon-maskable-512.png", 512, 0.78)):
        big = 1024
        image = Image.new("RGB", (big, big), "#0b4f5c")
        draw = ImageDraw.Draw(image)

        def at(x, y, scale=scale):
            return (512 + (x - 512) * scale, 512 + (y - 512) * scale)

        draw.polygon([at(330, 110), at(694, 110), at(850, 300), at(850, 914), at(174, 914), at(174, 300)], fill="#c4321a")
        draw.ellipse(at(462, 160) + at(562, 260), fill="#0b4f5c", outline="#f0c465", width=int(22 * scale))
        draw.ellipse(at(392, 340) + at(632, 580), outline="white", width=int(62 * scale))
        draw.rectangle(at(484, 560) + at(540, 850), fill="white")
        draw.rectangle(at(540, 700) + at(626, 750), fill="white")
        draw.rectangle(at(540, 800) + at(600, 850), fill="white")
        image.resize((size, size), Image.LANCZOS).save(os.path.join(out_dir, name), "PNG", optimize=True)


MANIFEST = {
    "id": "/h/claudekey/", "name": "Claude key setup", "short_name": "Claude key", "start_url": "./", "scope": "./", "display": "standalone",
    "description": "Sets up a Claude API key in a-Shell on iPhone and reads screenshots with one tap.",
    "background_color": "#0b4f5c", "theme_color": "#0b4f5c",
    "icons": [{"src": "icon-180.png", "sizes": "180x180", "type": "image/png"}, {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"},
              {"src": "icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
    "shortcuts": [{"name": "Tools", "url": "./#tools"}, {"name": "Commands", "url": "./#commands"}, {"name": "Help", "url": "./#help"}],
}


def fonts_css():
    """The page's own fonts, written into it, so nothing is fetched from another site."""
    rules = []
    for family, weight, name in (("Zilla Slab", 700, "zilla-700"), ("Atkinson Hyperlegible", 400, "atkinson-400"),
                                 ("Atkinson Hyperlegible", 700, "atkinson-700"), ("JetBrains Mono", 400, "mono-400")):
        with open(os.path.join(SITE_DIR, "fonts", name + ".woff2"), "rb") as stream:
            data = base64.b64encode(stream.read()).decode("ascii")
        rules.append('@font-face{font-family:"%s";font-weight:%d;font-style:normal;font-display:swap;src:url(data:font/woff2;base64,%s) format("woff2")}' % (family, weight, data))
    return "\n".join(rules)


# What changed, newest first.
NEWS = [
    ("Tool 1.5.1", "Take as long as you like to answer Allow Paste. Before, a-Shell could close if the question stayed open for a minute and a half."),
    ("Site 3.0", "One red tag does the whole setup and brings you back with the result filled in. The site is now an app you can keep on the Home Screen, works with no signal, carries its own fonts, and tells you when the tool on the phone is older. New tools: Reply, Remind and Backup."),
    ("Tool 1.5.0", "go does everything in one run: both tools, the key, the check and the trip back here. Reads can open as a page with chat bubbles and copy buttons. The tiny test can report back here too."),
    ("Site 2.2", "Step 3 covers Scope and Expires, which Claude's key page asks for. A key pasted into any box is removed at once. The browser itself blocks this page from sending anything."),
    ("Tool 1.4.0", "Thinking can no longer use up a reply before any words come back. Names a whole-organization key, a used-up spend limit, a dropped connection and a full iPhone in plain words. Tells an empty clipboard from a refused paste."),
    ("Site 2.1", "Checked in the Safari engine too. Help has a fix for every live-check message."),
    ("Site 2.0", "Setup progress, one-tap buttons, the preview panel, report reader, chat view and usage meter, saved buttons, whole-site search and text size."),
    ("Tool 1.3.0", "Your own number and tone notes for drafts, read everything new, HEIC photos, screen recordings and OCR Plus install."),
    ("Tool 1.2.0", "Reply drafts, PDF reading, a dollar limit, named keys and the one-line installer."),
    ("Tool 1.1.0", "Reading screenshots, chat mode, joining several pictures, contact cards and a request limit."),
    ("Tool 1.0.0", "Key setup from the clipboard, the live check and the report."),
]


def news_html():
    return "\n".join("<li><b>%s</b><span>%s</span></li>" % (html.escape(what), html.escape(told)) for what, told in NEWS)


SITE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")

# Questions people ask. Each answer is one or two plain sentences.
FAQ = [
    ("Do I need Developer Mode or a beta iOS?", "No. a-Shell is an ordinary App Store app and nothing in the tool uses Developer Mode. It has not been tried on an iPhone yet, so your first practice run is the real test."),
    ("Is API use part of my Claude plan?", "Max, Ultra and Team plans include API credits each month. Claim them on claude.ai under Settings, Billing, API credits, by linking the organization your key belongs to. That link cannot be changed later. Free and Pro plans buy credits in the Claude Console."),
    ("Why can't the website install itself?", "iPhone does not let a page add itself to the Home Screen or run anything in another app without a tap. So one tap opens a-Shell, one allows the paste, and three taps make the icon. Everything between those taps is automatic."),
    ("What does the red tag do, exactly?", "It downloads claudekey, checks its fingerprint, runs a practice run, installs OCR Plus, takes the key from the clipboard, checks it with Claude's servers, saves it, clears the clipboard and opens this page with the result."),
    ("Is it safe to tap the tag twice?", "Yes. It only does what is still missing, keeps a saved key that works, and never sends a paid request."),
    ("Where is my key kept?", "Only in a-Shell's own folder on this iPhone. The tool prints just the last 4 characters and never writes the key into a report."),
    ("Can this website see my key?", "No. No box on this site takes a key, and nothing you type or paste here is sent anywhere. If a key is pasted into a box by mistake, the page empties the box at once."),
    ("What does one read cost?", "It depends on your prices and the size of the picture. The Cost tool gives a monthly estimate, and the usage command shows the real count."),
    ("What happens when she sends her number?", "The tool prints it on a line by itself, makes a contact card when you gave her name and app, and writes no reply."),
    ("Does it send messages for me?", "No. It writes drafts and you paste the one you pick."),
    ("What is OCR Plus, and do I need it?", "It is your other tool on this site. It reads screenshots on the phone with no paid requests. It is optional, and the red tag adds it."),
    ("How do I update?", "The page compares versions by itself and turns the tag into Update now. The new copy replaces the old one only after it passes its fingerprint check, and your saved key stays."),
    ("How do I remove everything?", "Run the forget command, then delete claudekey.py in the Files app under a-Shell. Forget also tells you if a line you wrote yourself still holds a key."),
    ("Why did a button do nothing?", "The buttons open a-Shell. Open this page in Safari itself and check a-Shell is installed. Every button also has a typed command under it."),
    ("Can it read a photo or a screen recording?", "It tries, using a-Shell's ffmpeg. A photo that only partly converts is refused, and a screenshot always works."),
]
GLOSS = [
    ("API key", "A long password that starts with sk-ant-. It lets a program use Claude and is billed to your Claude Console account."),
    ("a-Shell", "A free terminal app for iPhone. The tool runs inside it."),
    ("Clipboard", "Where iOS keeps the last thing you copied. The tool reads your key from it once, then clears it."),
    ("Token", "The unit Claude's prices use. A word is about one token, and a screenshot is counted as many."),
    ("Paid request", "One message sent to Claude with your key. Reads, drafts and the tiny test each count as one."),
    ("Practice run", "The tool testing itself against a stand-in server on the phone. It needs no key and costs nothing."),
    ("Fingerprint", "A SHA-256 code worked out from a file. If one letter of the file changes, the code changes, so a bad download is caught."),
    ("HEIC", "The format iPhone photos use. Screenshots are PNG, which always works."),
]
GROUPS = ("setup", "reading", "money", "keys", "extras")


def command_group(command):
    """Which kind chip a help line belongs under."""
    words = command.replace("pbpaste | ", "").split()
    if words[0].startswith("--"):
        return "reading"
    word = words[2] if len(words) > 2 else ""
    if word == "read":
        return "reading"
    if word in ("usage", "cap", "rates"):
        return "money"
    if word in ("keys", "save-as", "use"):
        return "keys"
    if word in ("me", "tone", "get-plus"):
        return "extras"
    return "setup"


def command_badges(command):
    badges = []
    words = command.split()
    if (len(words) > 2 and words[2] in ("read", "test")) or words[0] in ("--drafts",):
        badges.append(("paid", "paid request"))
    if "clip.mov" in command:
        badges.append(("", "needs ffmpeg"))
    if "--plus" in command or "--clean" in command:
        badges.append(("", "needs OCR Plus"))
    return badges


def commands_html(rows):
    items = []
    for command, does in rows:
        badges = "".join('<i class="badge%s">%s</i>' % (" " + kind if kind else "", text) for kind, text in command_badges(command))
        items.append('<li data-group="%s"><code>%s</code><span>%s</span>%s</li>' % (
            command_group(command), html.escape(command), html.escape(does),
            '<div class="badges">%s</div>' % badges if badges else ""))
    return "\n".join(items)


def faq_html():
    return "\n".join("<details><summary>%s</summary><p>%s</p></details>" % (html.escape(q), html.escape(a)) for q, a in FAQ)


def gloss_html():
    return "\n".join("<dt>%s</dt><dd>%s</dd>" % (html.escape(word), html.escape(means)) for word, means in GLOSS)


PRACTICE_KEY = "sk-ant-api03-" + "PRACTICEpractice0123456789abcdefghijklmnopqrstuvwxyzAB_-DEMO"


class _QuietFiles(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def make_samples(tool_path):
    """Real output of the tool, recorded against its own practice server, for the preview
    panel and the Try a sample buttons. Nothing here is typed by hand."""
    spec = importlib.util.spec_from_file_location("claudekey_for_samples", tool_path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    home = tempfile.mkdtemp(prefix="ck-samples-")
    shelf = tempfile.mkdtemp(prefix="ck-samples-plus-")
    server, root = tool.start_practice_server()
    # stand-ins for the commands a-Shell has and this computer lacks
    commands = os.path.join(shelf, "bin")
    os.mkdir(commands)
    held = os.path.join(shelf, "clipboard.txt")
    with open(held, "w", encoding="utf-8") as stream:
        stream.write(PRACTICE_KEY)
    for name, body in (("pbpaste", "if [ \"$1\" = -h ]; then echo usage; else cat '%s'; fi" % held), ("pbcopy", "cat >'%s'" % held),
                       ("openurl", "exit 0"), ("internalbrowser", "exit 0")):
        with open(os.path.join(commands, name), "w", encoding="utf-8") as stream:
            stream.write("#!/bin/sh\n%s\n" % body)
        os.chmod(os.path.join(commands, name), 0o755)  # noqa: S103
    env = dict(os.environ, CLAUDEKEY_HOME=home, CLAUDEKEY_BASE_URL=root, PATH=commands + ":/usr/bin:/bin")
    env.pop("ANTHROPIC_API_KEY", None)

    def run(*args, **more):
        done = subprocess.run([sys.executable, os.path.abspath(tool_path)] + list(args), input=more.get("stdin", ""), env=env, cwd=home,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=180, check=False)
        text = done.stdout.replace(home, "~/Documents").strip("\n")
        if PRACTICE_KEY in text or done.returncode not in more.get("codes", (0,)):
            raise ValueError("sample run went wrong: %s\n%s" % (" ".join(args), text[-400:]))
        return text

    try:
        selftest = run("selftest")
        setup = run()
        with open(os.path.join(home, "IMG_0001.png"), "wb") as stream:
            stream.write(tool.tiny_png())
        run("rates", "3", "15")
        run("cap", "--dollars", "5")
        run("cap", "200")
        latest = run("read", "--latest", "--chat", "--page")
        chat = run("read", "IMG_0001.png", "--chat", "--name", "Anna", "--app", "Hinge", "--no-save")
        drafts = run("read", "IMG_0001.png", "--chat", "--drafts", "--skip", "2255550142", "--no-save")
        fresh = run("read", "--new", "--chat", "--page")
        usage = run("usage")
        check = run("check", "--copy")
        # OCR Plus is another tool, so its part is played by a stand-in served from this computer.
        stand_in = ("import os, sys\nhere = os.path.abspath(__file__)\n"
                    "os.replace(here, os.path.join(os.path.dirname(here), 'ocr_plus.py'))\n"
                    "print('(OCR Plus prints its own setup and check lines here)')\n")
        with open(os.path.join(shelf, "ocr_plus.py"), "w", encoding="utf-8") as stream:
            stream.write(stand_in)
        with open(os.path.join(shelf, "version.json"), "w", encoding="utf-8") as stream:
            json.dump({"sha256": hashlib.sha256(stand_in.encode("utf-8")).hexdigest()}, stream)
        site = http.server.HTTPServer(("127.0.0.1", 0), functools.partial(_QuietFiles, directory=shelf))
        thread = threading.Thread(target=site.serve_forever, kwargs={"poll_interval": 0.02})
        thread.daemon = True
        thread.start()
        try:
            env["CLAUDEKEY_PLUS_URL"] = "http://127.0.0.1:%d/" % site.server_address[1]
            plus = run("get-plus")
            fresh_home = os.path.join(shelf, "phone")
            os.mkdir(fresh_home)
            arrived = os.path.join(fresh_home, "claudekey.new")
            shutil.copyfile(tool_path, arrived)
            with open(held, "w", encoding="utf-8") as stream:
                stream.write(PRACTICE_KEY)
            with open(arrived, "rb") as stream:
                sha = hashlib.sha256(stream.read()).hexdigest()
            done = subprocess.run([sys.executable, arrived, "finish-install", sha, "go"], env=dict(env, CLAUDEKEY_HOME=fresh_home), cwd=fresh_home,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=180, check=False)
            setup_all = done.stdout.replace(fresh_home, "~/Documents").strip("\n")
            if PRACTICE_KEY in setup_all or done.returncode != 0 or "key ok" not in setup_all:
                raise ValueError("sample run went wrong: go\n" + setup_all[-600:])
        finally:
            site.shutdown()
            site.server_close()
    finally:
        server.shutdown()
        server.server_close()
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(shelf, ignore_errors=True)
    report = check.split("\n\n")[1] if "\n\n" in check else check
    tail = "\n".join(selftest.split("\n")[-6:])
    lines = setup_all.split("\n")
    first = next(i for i, line in enumerate(lines) if line.startswith("PRACTICE RUN:"))
    previews = [
        {"id": "go", "label": "The red tag", "command": GO_LINE,
         "output": "Downloading claudekey %s ...\n%s\n\n(%s lines of the practice run)\n%s" % (tool.VERSION, lines[0], first - 2, "\n".join(lines[first:]))},
        {"id": "all", "label": "Install only", "command": INSTALL_ALL_LINE,
         "output": "Downloading claudekey %s ...\nInstalled claudekey %s. Running a practice run ...\n\n%s\n\nDownloading OCR Plus ...\n(OCR Plus prints its own setup and check lines here)\n\nINSTALL ALL: claudekey ok, OCR Plus ok" % (tool.VERSION, tool.VERSION, tail)},
        {"id": "save", "label": "Save a key", "command": TOOL_ON_PHONE, "output": setup},
        {"id": "check", "label": "Full check", "command": run_command("check", "--copy"), "output": check},
        {"id": "latest", "label": "Read newest", "command": run_command("read", "--latest", "--chat", "--page"), "output": latest},
        {"id": "drafts", "label": "Read with drafts", "command": run_command("read", "--latest", "--chat", "--drafts"), "output": drafts},
        {"id": "new", "label": "Read all new", "command": run_command("read", "--new", "--chat", "--page"), "output": fresh},
        {"id": "usage", "label": "My use", "command": run_command("usage"), "output": usage},
        {"id": "selftest", "label": "Practice run", "command": run_command("selftest"), "output": selftest},
        {"id": "plus", "label": "Get OCR Plus", "command": run_command("get-plus"), "output": plus},
    ]
    return {"previews": previews, "report": report, "chat": chat, "drafts": drafts, "usage": usage}


def read_site(name):
    with open(os.path.join(SITE_DIR, name), encoding="utf-8") as stream:
        return stream.read()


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
        "__LATEST_LINK__": html.escape(plain_link(run_command("read", "--latest", "--chat", "--page")), quote=True),
        "__GO_LINK__": html.escape(plain_link(GO_LINE), quote=True),
        "__TINY_LINK__": html.escape(plain_link(run_command("test", "--back")), quote=True),
        "__NEWS_HTML__": news_html(),
        "__SOURCE_B64__": base64.b64encode(source.encode("utf-8")).decode("ascii"),
        "__NEW_LINK__": html.escape(plain_link(run_command("read", "--new", "--chat", "--page")), quote=True),
        "__USAGE_LINK__": html.escape(plain_link(run_command("usage")), quote=True),
        "__SELFTEST_LINK__": html.escape(plain_link(run_command("selftest")), quote=True),
        "__PLUS_LINK__": html.escape(plain_link(run_command("get-plus")), quote=True),
        "__FAQ_HTML__": faq_html(),
        "__GLOSS_HTML__": gloss_html(),
        "__SAMPLES_JSON__": json.dumps(make_samples(tool_path)).replace("</", "<\\/"),
        "__CSS__": read_site("app.css").strip().replace("__FONTS__", fonts_css()),
        "__JS__": read_site("app.js").strip(),
    }
    template = read_site("page.html")
    for mark in fill:
        if mark not in template:
            raise ValueError("page is missing %s" % mark)
    if "</script" in fill["__JS__"].lower() or "</style" in fill["__CSS__"].lower():
        raise ValueError("the script or the styles would end their own tag")
    # one pass, so text that was just filled in is never searched again
    page = re.sub("|".join(re.escape(mark) for mark in fill), lambda found: fill[found.group(0)], template)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8", newline="\n") as stream:
        stream.write(page)
    with open(os.path.join(out_dir, "claudekey.py"), "w", encoding="utf-8", newline="") as stream:
        stream.write(source)
    for name, line, extra, note in (("install.sh", INSTALL_LINE, "", ""), ("install-all.sh", INSTALL_ALL_LINE, " all", ALL_NOTE), ("go.sh", GO_LINE, " go", GO_NOTE)):
        script = INSTALL_SH.replace('CK_BASE="${CK_BASE', note + 'CK_BASE="${CK_BASE')
        for mark, value in (("__SITE__", SITE), ("__LINE__", line), ("__SHA__", sha), ("__VERSION__", version), ("__ALL__", extra)):
            script = script.replace(mark, value)
        with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="\n") as stream:
            stream.write(script)
    with open(os.path.join(out_dir, "manifest.webmanifest"), "w", encoding="utf-8", newline="\n") as stream:
        json.dump(MANIFEST, stream, indent=1)
        stream.write("\n")
    worker = read_site("sw.js").replace("__STAMP__", hashlib.sha256(page.encode("utf-8")).hexdigest()[:12])
    with open(os.path.join(out_dir, "sw.js"), "w", encoding="utf-8", newline="\n") as stream:
        stream.write(worker)
    report = os.path.join(os.path.dirname(os.path.abspath(tool_path)), "report.json")
    if os.path.exists(report):
        with open(report, "rb") as source_file:
            told = source_file.read()  # before the copy is opened, because it can be the same file
        with open(os.path.join(out_dir, "report.json"), "wb") as copy_file:
            copy_file.write(told)
    if not os.path.exists(os.path.join(out_dir, "icon-maskable-512.png")):
        make_icons(out_dir)
    return {"version": version, "checks": checks, "sha": sha, "page_bytes": len(page.encode("utf-8")),
            "install_link_chars": len(fill["__INSTALL_LINK__"])}


if __name__ == "__main__":
    info = build(sys.argv[1], sys.argv[2])
    for name in sorted(info):
        print("%s: %s" % (name, info[name]))
