#!/usr/bin/env python3
"""mytools: your iPhone tools behind one command.

  mytools                 install or update everything, and test it
  mytools read last       the newest picture as text (ictrl-ocr)
  mytools blackout a.png  any ictrl-ocr command works like this
  mytools chats           who is waiting on a reply (ocrplus)
  mytools key check       your Claude API key (claudekey)
  mytools phone           phone control: start or continue
  mytools site            open the website, Paper Desk
  mytools status          what is installed, and what is newer
  mytools report          show the last result again and copy it
  mytools remove --yes    take the tools off this iPhone
  mytools help            this text
"""
# For a-Shell on the iPhone. Standard library only. Each tool is run inside this
# Python, one after the other, because a-Shell has only a few Pythons to give.
# Nothing is sent anywhere: it only downloads from the one site below.
import contextlib
import hashlib
import io
import json
import os
import re
import runpy
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request

VERSION = "2.0"
BASE = (os.environ.get("MYTOOLS_BASE") or "https://ryanhebert0511.github.io/h").rstrip("/")
DOCS = os.path.join(os.path.expanduser("~"), "Documents")
HERE = os.path.join(DOCS, "mytools")
BIN = os.path.join(DOCS, "bin")
RESULT = os.path.join(HERE, "last-result.txt")
LOG = os.path.join(HERE, "last-install.log")
PAGE = "https://ryanhebert0511.github.io/h/"


class Problem(Exception):
    """One plain sentence about why a tool isn't in."""


def say(text=""):
    try:
        print(text, flush=True)
    except BrokenPipeError:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")


def tls(certifi_too=False):
    context = ssl.create_default_context()
    if certifi_too or not context.cert_store_stats().get("x509_ca"):
        try:
            import certifi
            context = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            pass
    return context


def fetch(name, limit=8 << 20):
    """One file of the site, whole, or a Problem. Tried twice."""
    why = ""
    for attempt in (1, 2):
        try:
            request = urllib.request.Request("%s/%s" % (BASE, name), headers={"User-Agent": "mytools/" + VERSION, "Cache-Control": "no-cache"})
            with urllib.request.urlopen(request, timeout=60, context=tls(attempt == 2)) as reply:
                data = reply.read(limit + 1)
                size = reply.headers.get("Content-Length")
            if data and len(data) <= limit and (not size or not size.isdigit() or int(size) == len(data)):
                return data
            why = "it came incomplete"
        except urllib.error.HTTPError as e:
            why = "the site answered %d" % e.code
        except (urllib.error.URLError, OSError, ValueError) as e:
            why = " ".join(str(getattr(e, "reason", None) or e).split())[:80] or type(e).__name__
        if attempt == 1:
            time.sleep(1)
    raise Problem("Couldn't download it (%s)." % why)


def checked(name, want):
    data = fetch(name)
    if not re.fullmatch(r"[0-9a-f]{64}", want or "") or hashlib.sha256(data).hexdigest() != want:
        raise Problem("The download doesn't match its fingerprint. If the site was just updated, try again in ten minutes.")
    return data


def put(path, data, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.chmod(path + ".part", mode)
    os.replace(path + ".part", path)


def run_inside(path, words):
    """Runs a Python file as if typed in a-Shell. Gives (its exit code, what it said),
    and leaves this Python as it was."""
    page = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="replace", write_through=True)
    argv, stdin, env, modules_path = sys.argv, sys.stdin, dict(os.environ), list(sys.path)
    try:
        where = os.getcwd()
    except OSError:
        where = DOCS
    code = 0
    try:
        sys.argv, sys.stdin = [path] + words, io.StringIO("")
        with contextlib.redirect_stdout(page), contextlib.redirect_stderr(page):
            try:
                runpy.run_path(path, run_name="__main__")
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else 0 if e.code is None else 1
                if isinstance(e.code, str):
                    print(e.code)
            except Exception as e:
                code = 1
                print("It stopped: %s: %s" % (type(e).__name__, " ".join(str(e).split())[:200]))
    finally:
        sys.argv, sys.stdin, sys.path[:] = argv, stdin, modules_path
        for name in set(os.environ) - set(env):
            del os.environ[name]
        os.environ.update(env)
        try:
            os.chdir(where)
        except OSError:
            pass
    try:
        said = page.buffer.getvalue().decode("utf-8", "replace")
    except ValueError:          # the tool closed it
        said = ""
    return code, said


def version_in(data):
    m = re.search(rb'(?m)^VERSION = "([\w.]+)"', data)
    return m.group(1).decode() if m else "?"


def picture_reader():
    listed = json.loads(fetch("tools.json", 1 << 16).decode("utf-8"))
    data = checked("ictrl/ictrl_ocr.py", listed.get("ictrl-ocr", {}).get("sha256"))
    path = os.path.join(BIN, "ictrl-ocr")
    put(path, data, 0o755)
    return version_in(data), path, ["test"], path


def reply_finder():
    listed = json.loads(fetch("ocr/version.json", 1 << 16).decode("utf-8"))
    data = checked("ocr/ocr_plus.py", listed.get("sha256"))
    path = os.path.join(DOCS, "ocrplus", "ocr_plus.new")
    put(path, data)
    return version_in(data), path, ["--finish-install"], os.path.join(BIN, "ocrplus")


def key_keeper():
    m = re.search(r'(?m)^CK_SHA="([0-9a-f]{64})"', fetch("claudekey/install.sh", 1 << 16).decode("utf-8", "replace"))
    want = m.group(1) if m else ""
    data = checked("claudekey/claudekey.py", want)
    path = os.path.join(DOCS, "claudekey.new")
    put(path, data)
    return version_in(data), path, ["finish-install", want], os.path.join(DOCS, "claudekey.py")


TOOLS = (("ictrl-ocr", "reads the text in pictures", picture_reader),
         ("OCR Plus", "who is waiting on a reply", reply_finder),
         ("claudekey", "keeps your Claude API key", key_keeper))


def scrub(text):
    text = re.sub(r"sk-ant-[\w-]+", "<key>", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<email>", text)
    return re.sub(r"\+?\(?\d[\d ().-]{7,}\d", "<number>", text)


def ios():
    """The iOS version, from the kernel's: Darwin 24 is iOS 18, 25 is 26, and from 27 on the numbers are the same."""
    m = re.match(r"(\d+)\.(\d+)", os.uname().release)
    if sys.platform not in ("ios", "darwin") or not m:
        return "not an iPhone"
    major = int(m.group(1))
    return "iOS %d.%s" % (major - 6 if major <= 24 else major + 1 if major <= 26 else major, m.group(2))


def install():
    os.makedirs(BIN, exist_ok=True)
    me = os.path.join(HERE, "mytools.py")
    if os.path.isfile(me):
        put(os.path.join(BIN, "mytools"), ("#!/usr/bin/env python3\nimport runpy, sys\nsys.argv[0] = %r\nrunpy.run_path(%r, run_name=\"__main__\")\n" % (me, me)).encode(), 0o755)
    say("Installing your 3 tools. This can take a few minutes.")
    say()
    lines, details, log, good = [], [], [], 0
    for at, (name, what, get) in enumerate(TOOLS, 1):
        say("%d of 3  %s: %s" % (at, name, what))
        started, version, said, why = time.time(), "", "", ""
        try:
            say("        downloading...")
            version, script, words, proof = get()
            say("        installing and testing...")
            code, said = run_inside(script, words)
            if code or not os.path.isfile(proof):
                why = "It is there, but its test found a problem." if os.path.isfile(proof) else "It did not finish installing."
        except Problem as e:
            why = str(e)
        except (OSError, ValueError, AttributeError) as e:
            why = "%s: %s" % (type(e).__name__, " ".join(str(e).split())[:120])
        took = max(1, round(time.time() - started))
        log.append("== %s %s, %d s: %s\n%s" % (name, version, took, why or "ok", said))
        if why:
            say("        PROBLEM. " + why)
            lines.append("PROBLEM  %s %s: %s" % (name, version, why))
            last = [x.rstrip() for x in scrub(said).splitlines() if x.strip()][-12:]
            for x in last:
                say("        | " + x)
            details += ["", "%s said last:" % name] + last
        else:
            good += 1
            say("        OK, version %s, tested in %d s" % (version, took))
            lines.append("OK       %s %s" % (name, version))
        say()
    head = "DONE: 3 of 3 installed and tested." if good == 3 else "%d of 3 installed and tested." % good
    result = [head] + lines + ["mytools %s, %s, Python %s, %s" % (VERSION, ios(), sys.version.split()[0], time.strftime("%Y-%m-%d %H:%M"))] + details
    try:
        put(RESULT, ("\n".join(result) + "\n").encode("utf-8"))
        put(LOG, (scrub("\n".join(log)) + "\n").encode("utf-8"))
    except OSError:
        pass
    say(head)
    if good < 3:
        say("Tap Install everything again. If the problem stays, type")
        say("  mytools report")
        say("and paste the result into your Claude chat.")
        return 1
    say()
    say("Try it. In Photos: Share, Save to Files,")
    say("On My iPhone, a-Shell. Then type here:")
    say("  mytools read last   the picture as text")
    say("Chat screenshots go in a-Shell, ocrplus, shots:")
    say("  mytools chats       who is waiting on a reply")
    say("claudekey still needs your API key. How:")
    say("  %sclaudekey/" % PAGE)
    say("Everything else: mytools help")
    say("Copy this result for Claude: mytools report")
    return 0


def report():
    try:
        with open(RESULT, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        say("Nothing is installed yet. Type: mytools")
        return 1
    say(text.rstrip())
    try:
        done = subprocess.run(["pbcopy"], input=text.encode("utf-8"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        done = False
    say()
    say("Copied. Paste it into your Claude chat." if done else "Select the lines above and copy them.")
    return 0


PLACES = {"read": os.path.join(BIN, "ictrl-ocr"), "chats": os.path.join(DOCS, "ocrplus", "ocr_plus.py"),
          "key": os.path.join(DOCS, "claudekey.py"), "phone": os.path.join(DOCS, "ictrl", "ictrl_setup.py")}
READER = ("last", "receipts", "evidence", "timeline", "check", "about", "clean-copy", "show", "same", "sort", "blackout", "form", "search", "compare",
          "rename", "recent", "people", "coming", "pick", "clip", "screen", "tap", "wait", "learn", "learned", "unlearn", "features", "shortcut", "test")


def hand_on(which, words):
    """Runs one of the tools with the words given, in this Python, and gives its exit code."""
    path = PLACES[which]
    if not os.path.isfile(path):
        if which == "phone":
            say("Phone control isn't set up yet. Its page has the button:")
            say("  %sictrl/" % PAGE)
        else:
            say("That tool isn't installed yet. Type: mytools")
        return 1
    kept = sys.argv
    sys.argv = [path] + words
    try:
        runpy.run_path(path, run_name="__main__")
    except SystemExit as e:
        if isinstance(e.code, str):
            say(e.code)
        return e.code if isinstance(e.code, int) else 0 if e.code is None else 1
    finally:
        sys.argv = kept
    return 0


def published():
    """{tool: (version, sha256)} as the site has them now."""
    out = {}
    listed = json.loads(fetch("tools.json", 1 << 16).decode("utf-8"))
    for name in ("ictrl-ocr", "mytools"):
        out[name] = (listed.get(name, {}).get("version"), listed.get(name, {}).get("sha256"))
    info = json.loads(fetch("ocr/version.json", 1 << 16).decode("utf-8"))
    out["OCR Plus"] = (info.get("version"), info.get("sha256"))
    text = fetch("claudekey/install.sh", 1 << 16).decode("utf-8", "replace")
    sha, version = re.search(r'(?m)^CK_SHA="([0-9a-f]{64})"', text), re.search(r"claudekey (\d[\d.]*\d)", text)
    out["claudekey"] = (version.group(1) if version else None, sha.group(1) if sha else None)
    return out


def status():
    here = (("ictrl-ocr", PLACES["read"]), ("OCR Plus", PLACES["chats"]), ("claudekey", PLACES["key"]), ("mytools", os.path.join(HERE, "mytools.py")))
    try:
        newest = published()
    except (Problem, ValueError, AttributeError) as e:
        newest = {}
        say("(The site couldn't be asked: %s)" % e)
    behind = 0
    for name, path in here:
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            say("  %-10s not installed" % name)
            behind += 1
            continue
        version, sha = newest.get(name, (None, None))
        old = bool(sha) and hashlib.sha256(data).hexdigest() != sha
        behind += old
        say("  %-10s %s%s" % (name, version_in(data), "  update ready: %s" % version if old else "  newest" if sha else ""))
    say("  %-10s %s" % ("iPhone", ios()))
    say("  %-10s %s" % ("Phone control", "set up" if os.path.isfile(PLACES["phone"]) else "not set up"))
    if behind:
        say("To install what is missing or newer: mytools")
    return 0


def remove(words):
    """Takes the tools off again. What they made or were given is named and left."""
    files = [PLACES["read"], os.path.join(BIN, "ocrplus"), os.path.join(BIN, "mytools"), PLACES["key"]]
    folders = [os.path.join(DOCS, "ocrplus"), HERE]
    there = [p for p in files + folders if os.path.exists(p)]
    if not there:
        say("There is nothing to remove.")
        return 0
    if "--yes" not in words:
        say("This would remove:")
        for p in there:
            say("  " + os.path.relpath(p, DOCS) + ("/" if os.path.isdir(p) else ""))
        say("ocrplus/ holds its settings and any screenshots put in it.")
        say("It would leave: what ictrl-ocr read (ictrl-ocr/), the")
        say("evidence log (Evidence/), a saved API key, phone control.")
        say("Saved a key? First: mytools key forget")
        say("To do it: mytools remove --yes")
        return 0
    for p in there:
        try:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        except OSError as e:
            say("Couldn't remove %s: %s" % (os.path.relpath(p, DOCS), e.strerror or e))
            return 1
    say("Removed. To have them back: %s" % PAGE)
    return 0


def main(argv):
    word = argv[0].lower() if argv else "install"
    try:
        if word in ("install", "update"):
            return install()
        if word == "report":
            return report()
        if word == "status":
            return status()
        if word == "remove":
            return remove(argv[1:])
        if word == "site":
            try:
                subprocess.run(["openurl", PAGE], timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError):
                pass
            say(PAGE)
            return 0
        if word in PLACES:
            return hand_on(word, argv[1:])
        if word in READER or os.path.exists(argv[0] if argv else ""):
            return hand_on("read", argv)
        if word not in ("help", "-h", "--help"):
            say("mytools has no \"%s\". What it has:" % argv[0][:40])
            say()
        say(__doc__.strip())
        return 0 if word in ("help", "-h", "--help") else 2
    except KeyboardInterrupt:
        say()
        say("Stopped. Type mytools to carry on.")
        return 130
    except Exception as e:      # never a Python traceback on the phone
        say("The installer hit an error it didn't expect:")
        say("  %s: %s" % (type(e).__name__, " ".join(str(e).split())[:200]))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
