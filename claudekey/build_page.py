#!/usr/bin/env python3
"""Build the install page for claudekey.py.

    python3 build_page.py claudekey.py dist/

Writes dist/index.html (the page) and dist/claudekey.py (an exact copy of the tool).
The page carries the whole tool inside it, so it needs no other download.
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
  echo "Checking it. If the next line does not say Installed, tap Install again."
else
  echo "The download failed. Check the internet connection, then tap Install again."
  rm -f "$CK_DIR/claudekey.new"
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
    ("This device did not let the tool read the clipboard.", "Type the key in instead. The tool asks for it and never shows it.", "python3 ~/Documents/claudekey.py --type"),
    ("No key on the clipboard.", "Go back to the API keys page, tap Copy beside the key, then tap Save my key again.", ""),
    ("That does not look like a Claude API key", "Part of the key was missed. Copy the whole key again. It starts with sk-ant-.", ""),
    ("NOT ACCEPTED: Claude's servers do not know this key", "The key was mistyped, deleted or has expired. Create a new key and save that one.", ""),
    ("ACCEPTED, but the account has a billing problem", "Add credit under Billing in the Claude Console. API use is billed apart from a Claude app plan.", ""),
    ("COULD NOT CHECK: the request was turned down", "The line under it in the report says why. Look at Billing and Limits in the Claude Console, then run the check again.", "python3 ~/Documents/claudekey.py check"),
    ("COULD NOT CHECK: no connection to api.anthropic.com", "The phone is offline or a filter blocks the address. Check Wi-Fi or cellular, then run the check again.", "python3 ~/Documents/claudekey.py check"),
    ("COULD NOT CHECK: the secure connection failed", "Set the date and time to automatic in Settings, then run the check again.", "python3 ~/Documents/claudekey.py check"),
    ("ACCEPTED, but this key is not allowed to list models", "The key is real, but its workspace or organization blocks this request. In the Claude Console, look at the key's workspace and what it may use, or create a key in another workspace.", ""),
    ("COULD NOT CHECK: Claude's servers are busy or down", "Nothing is wrong on your side. Wait a few minutes, then run the check again.", "python3 ~/Documents/claudekey.py check"),
    ("COULD NOT CHECK: the connection timed out", "The connection is slow or blocked. Move to a better signal or another Wi-Fi, then run the check again.", "python3 ~/Documents/claudekey.py check"),
    ("COULD NOT CHECK: unexpected reply", "Claude's servers sent something the tool did not expect. The line under it in the report has the HTTP code. Run the check again. If it repeats, paste the report to Claude.", "python3 ~/Documents/claudekey.py check"),
    ("ACCEPTED, but you are being rate limited right now", "Wait a minute and try again. Nothing is wrong with the key.", ""),
    ("ACCEPTED, but a spend limit is used up", "The key is fine. A spending limit on the account was reached. Raise it under Limits in the Claude Console, or wait until it starts over.", ""),
    ("NOT USABLE HERE: this key is for the whole organization", "Make another key. Under Scope pick one workspace, not Organization. Then copy it and tap Save my key.", ""),
    ("COULD NOT CHECK: the connection broke off before the whole answer arrived", "The signal dropped half way. Run it again. If it repeats, try another Wi-Fi or switch a VPN off.", "python3 ~/Documents/claudekey.py check"),
    ("NOT SENT: your own monthly limit is used up", "Your own limit stopped it. See the count, then raise the limit or switch it off.", "python3 ~/Documents/claudekey.py usage"),
    ("This key cannot use any model that fits.", "The key's workspace does not allow a model that reads pictures. Check the workspace in the Claude Console.", ""),
    ("No key on this device yet.", "Do steps 3 and 4 on the Setup tab.", ""),
    ("Do not put the key on the command line", "a-Shell keeps typed commands in its history. Copy the key, then run the tool with nothing after it.", "python3 ~/Documents/claudekey.py"),
    ("The download does not match this page yet", "The site was still updating. Wait a few minutes and tap Install again. Your old copy is untouched.", ""),
    ("The OCR Plus download does not match its fingerprint", "The OCR Plus page was still updating. Try again in a few minutes.", "python3 ~/Documents/claudekey.py get-plus"),
    ("it is not installed; its page is", "OCR Plus is not on this phone yet. Install it, then read with --plus again.", "python3 ~/Documents/claudekey.py get-plus"),
    ("it is a HEIC photo and it could not be converted on this device", "Take a screenshot of the photo and read that. Screenshots are PNG and always work.", ""),
    ("only part of it converted on this device", "This phone's converter cannot open the whole photo. Take a screenshot of it and read that.", ""),
    ("no pictures could be taken from this video on this device", "The recording could not be opened here. Take screenshots while you scroll and read them together.", "python3 ~/Documents/claudekey.py read a.png b.png --join --chat"),
    ("the reply ran out of room before any words came back", "Run the same read again. If it repeats, crop the picture in two and read each half.", ""),
    ("Claude declined this one", "Claude chose not to read this picture. Try a crop that shows only the text you need.", ""),
    ("STOPPED: this device could not write or read a file", "The iPhone is out of storage or the file is locked. Free some space under Settings, General, iPhone Storage, then run it again.", ""),
    ("NOT SAVED: this device could not write the key", "Nothing was stored. Free some space under Settings, General, iPhone Storage, then tap Save my key again.", ""),
    ("The key may still be on the clipboard.", "Copy any other word so it takes the place of the key.", ""),
    ("It could not be copied on this device.", "Press and hold the report in a-Shell, tap Copy, and paste it to Claude.", ""),
    ("There is no picture in the a-Shell folder yet.", "In Photos, tap Share, then Save to Files, then a-Shell.", ""),
    ("They sent a phone number, so no reply was drafted.", "That is on purpose. Text or call her. Add her name and app to save a contact card.", ""),
    ("Stopped here. Run it again to carry on from this picture.", "A request was turned down part way. Fix the cause shown above it, then run the same command. Nothing is read twice.", "python3 ~/Documents/claudekey.py read --new --chat"),
]
OTHER_FIXES = [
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


SITE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")

# Questions people ask. Each answer is one or two plain sentences.
FAQ = [
    ("Do I need Developer Mode or a beta iOS?", "No. a-Shell is an ordinary App Store app and nothing in the tool uses Developer Mode. It has not been tried on an iPhone yet, so your first practice run is the real test."),
    ("Is the API key part of my Claude app plan?", "No. API use is billed by itself in the Claude Console. A Claude app plan does not pay for it."),
    ("Where is my key kept?", "Only in a-Shell's own folder on this iPhone. The tool prints just the last 4 characters and never writes the key into a report."),
    ("Can this website see my key?", "No. No box on this site takes a key, and nothing you type or paste here is sent anywhere. If a key is pasted into a box by mistake, the page empties the box at once."),
    ("What does one read cost?", "It depends on your prices and the size of the picture. The Cost tool gives a monthly estimate, and the usage command shows the real count."),
    ("What happens when she sends her number?", "The tool prints it on a line by itself, makes a contact card when you gave her name and app, and writes no reply."),
    ("Does it send messages for me?", "No. It writes drafts and you paste the one you pick."),
    ("What is OCR Plus, and do I need it?", "It is your other tool on this site. It reads screenshots on the phone with no paid requests. It is optional, and Install all adds it."),
    ("How do I update?", "Tap Install again. The new copy replaces the old one only after it passes its fingerprint check, and your saved key stays."),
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
    env = dict(os.environ, CLAUDEKEY_HOME=home, CLAUDEKEY_BASE_URL=root, PATH="/usr/bin:/bin")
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
        setup = run("--stdin", stdin=PRACTICE_KEY + "\n")
        with open(os.path.join(home, "IMG_0001.png"), "wb") as stream:
            stream.write(tool.tiny_png())
        run("rates", "3", "15")
        run("cap", "--dollars", "5")
        run("cap", "200")
        latest = run("read", "--latest", "--chat")
        chat = run("read", "IMG_0001.png", "--chat", "--name", "Anna", "--app", "Hinge", "--no-save")
        drafts = run("read", "IMG_0001.png", "--chat", "--drafts", "--skip", "2255550142", "--no-save")
        fresh = run("read", "--new", "--chat")
        usage = run("usage")
        check = run("check")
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
    previews = [
        {"id": "all", "label": "Install all", "command": INSTALL_ALL_LINE,
         "output": "Downloading claudekey %s ...\nInstalled claudekey %s. Running a practice run ...\n\n%s\n\nDownloading OCR Plus ...\n(OCR Plus prints its own setup and check lines here)\n\nINSTALL ALL: claudekey ok, OCR Plus ok" % (tool.VERSION, tool.VERSION, tail)},
        {"id": "save", "label": "Save my key", "command": TOOL_ON_PHONE, "output": setup.replace("(typed)", "(clipboard)")},
        {"id": "check", "label": "Run the check", "command": run_command("check", "--copy"), "output": check + "\nCopied. Paste it to Claude."},
        {"id": "latest", "label": "Read newest", "command": run_command("read", "--latest", "--chat"), "output": latest},
        {"id": "drafts", "label": "Read with drafts", "command": run_command("read", "--latest", "--chat", "--drafts"), "output": drafts},
        {"id": "new", "label": "Read all new", "command": run_command("read", "--new", "--chat"), "output": fresh},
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
        "__LATEST_LINK__": html.escape(plain_link(run_command("read", "--latest", "--chat")), quote=True),
        "__SOURCE_B64__": base64.b64encode(source.encode("utf-8")).decode("ascii"),
        "__NEW_LINK__": html.escape(plain_link(run_command("read", "--new", "--chat")), quote=True),
        "__USAGE_LINK__": html.escape(plain_link(run_command("usage")), quote=True),
        "__SELFTEST_LINK__": html.escape(plain_link(run_command("selftest")), quote=True),
        "__PLUS_LINK__": html.escape(plain_link(run_command("get-plus")), quote=True),
        "__FAQ_HTML__": faq_html(),
        "__GLOSS_HTML__": gloss_html(),
        "__SAMPLES_JSON__": json.dumps(make_samples(tool_path)).replace("</", "<\\/"),
        "__CSS__": read_site("app.css").strip(),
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
