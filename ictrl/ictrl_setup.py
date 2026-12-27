#!/usr/bin/env python3
"""ictrl-setup: iPhone-only setup of iCTRL (agent control of this iPhone).

Runs in a-Shell or a-Shell mini on iOS 27+. One command, run again after each
thing iOS makes you confirm; every run does as much as it can and says what
is next:

    ictrl-setup go        advance the setup as far as it can go right now
    ictrl-setup finish    check the runner, pair if needed, make a test call
    ictrl-setup check     is the runner answering?
    ictrl-setup minis     hand Minis, the on-phone AI agent, to SideStore
    ictrl-setup minis-basic   the same, as its smallest package
    ictrl-setup have-sidestore   SideStore is already installed: skip that step
    ictrl-setup why       why siboot's last install stopped, read from its log
    ictrl-setup status    where the setup stands, on one screen
    ictrl-setup report    the same plus siboot's last log lines, on the clipboard
    ictrl-setup help      the steps, kept on this iPhone (works offline)
    ictrl-setup runner    hand the runner to SideStore again
    ictrl-setup update-runner   move to iCTRL's newest runner, checked
    ictrl-setup pinned-runner   back to the runner this setup was tested with
    ictrl-setup minis-verified  download Minis here and check it before installing
    ictrl-setup jit       open Minis with JIT through siboot
    ictrl-setup reset     what a reset removes; `reset yes` removes it
    ictrl-setup doctor    test each link in the chain and name the first to fix
    ictrl-setup minis-latest    the newest Minis build, downloaded and checked
    ictrl-setup backup-key      copy the pairing key to Documents
    ictrl-setup restore-key     put that copy back
    ictrl-setup preview   what the next tap would do, without doing it
    ictrl-setup log       what the setup said on its last runs
    ictrl-setup ocr       install ictrl-ocr, which reads the text in pictures

What a run does by itself: downloads the iCTRL packages from the project's
own GitHub release (refused unless their SHA-256 matches), installs the
`ictrl` client command, opens siboot to install SideStore, mounts the
developer disk image through siboot's engine, hands the runner to SideStore,
starts the runner and pairs with it.

What only the person can do, because iOS asks them: Developer Mode and its
restart, the pairing code, the Apple Account sign-in, trusting the developer
profile, confirming the install in SideStore, and the runner's prompts. This
program never sees or stores a password.

It never waits for typed input: started from a link or a pipe it has none.

Standard library only.
"""

import contextlib
import hashlib
import io
import json
import os
import re
import errno
import http.client
import inspect
import runpy
import selectors
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

VERSION = "2.17"
RELEASE = "v1.98.16"
BASE = "https://github.com/OpenMinis/iCTRL/releases/download/" + RELEASE + "/"
RUNNER_IPA = "iCTRLUITests-Runner.ipa"
# SHA-256 of the release asset, as GitHub lists it for v1.98.16.
RUNNER_SHA256 = "67450de1524837b137b1ba0175ed16c8850b951ef0127c7c765aa8f3c4702652"
CLIENT_IN_IPA = "Payload/iCTRLUITests-Runner.app/PlugIns/iCTRLUITests.xctest/ictrl_rpc.py"
RUNNER_ID = "com.openminis.ictrl.uitests"  # SideStore adds a team suffix to it
SIBOOT_LINE = "curl -fsSL https://raw.githubusercontent.com/FrizzleM/siboot/main/ashell/install.sh | sh"
RUNNER = "127.0.0.1:8200"
# The runner opens this once its server listens, with ?status=... added, so
# a-Shell is handed the command `ictrl-finish?status=ready` (or =failed).
START_URL = "ictrl://start?callback=" + urllib.parse.quote("ashell:ictrl-finish", safe="")
SIDESTORE_URL = "sidestore://install?url=" + BASE + RUNNER_IPA
# Minis, the OpenMinis project's on-phone agent (iCTRL's README: tuned for iCTRL), as its developer's own
# self-signing packages (github.com/OpenMinis/OpenMinis, 13 Dec 2026).
MINIS_BASE = "https://github.com/OpenMinis/OpenMinis/releases/download/ios-v1.17-beta-build16/"
# Sizes as its release page lists them.
MINIS_SIZE = {"minis": "129 MB", "minis-basic": "124 MB"}
MINIS_ID = "com.openminis.app"      # CFBundleIdentifier in both packages; SideStore adds ".<team>"
MINIS_TAG = MINIS_BASE.rstrip("/").rsplit("/", 1)[1]
MINIS_TAGS = "https://github.com/OpenMinis/OpenMinis.git/info/refs?service=git-upload-pack"
MINIS_DOWNLOADS = "https://github.com/OpenMinis/OpenMinis/releases/download/"
if os.environ.get("ICTRL_MINIS_RELEASES"):      # tests: "<tags url> <downloads url>"
    MINIS_TAGS, MINIS_DOWNLOADS = os.environ["ICTRL_MINIS_RELEASES"].split()
MINIS = {
    # for a free Apple Account: widgets, share and Files extensions; 4 App IDs
    "minis": ("Minis-1.17-16-group-jit.ipa", "f6a8c071f9bd0c4ac44bf68b8b9fae6188e2c02dbc42f677b84b440235cc6dab"),
    # the app alone, 1 App ID: the one to fall back on if the other won't open
    "minis-basic": ("Minis-1.17-16-basic-jit.ipa", "12f117af5f1257c984443c2c31e683a3c96e2543dd33fe75b2518be1bd9374a7"),
}

IN_ASHELL = os.environ.get("TERM_PROGRAM") == "a-Shell"
# a-Shell can write in Documents, not in $HOME itself.
DOCS = os.environ.get("ICTRL_SETUP_DOCS") or os.path.join(os.path.expanduser("~"), "Documents")
WORK = os.path.join(DOCS, "ictrl")
BIN = os.path.join(DOCS, "bin")
CLIENT = os.path.join(WORK, "ictrl_rpc.py")

# The runner this setup was tested with is pinned above. `update-runner` can
# move to a newer release, checked against the SHA-256 GitHub publishes for
# it, and records that here; `pinned-runner` removes the record.
TESTED_RELEASE, TESTED_SHA256 = RELEASE, RUNNER_SHA256
DOWNLOADS = "https://github.com/OpenMinis/iCTRL/releases/download/"
TAGS_URL = "https://github.com/OpenMinis/iCTRL.git/info/refs?service=git-upload-pack"
API_RELEASE = "https://api.github.com/repos/OpenMinis/iCTRL/releases/tags/"
if os.environ.get("ICTRL_RELEASES"):        # tests: "<tags url> <api url> <downloads url>"
    TAGS_URL, API_RELEASE, DOWNLOADS = os.environ["ICTRL_RELEASES"].split()
FOLLOWED = os.path.join(WORK, "runner.json")
TAG = r"v\d+(?:\.\d+){1,3}"
# Tests: no lookups that are only a courtesy (a newer release, Minis's list).
OFFLINE = os.environ.get("ICTRL_OFFLINE") == "1"


def followed():
    """The newer runner chosen with `update-runner`: (release, sha256), or None."""
    try:
        with open(FOLLOWED, encoding="utf-8") as f:
            d = json.load(f)
        release, digest = d["release"], d["sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if isinstance(release, str) and re.fullmatch(TAG, release) and isinstance(digest, str) \
            and re.fullmatch("[0-9a-f]{64}", digest):
        return release, digest
    return None


if followed():
    RELEASE, RUNNER_SHA256 = followed()
    BASE = DOWNLOADS + RELEASE + "/"
    SIDESTORE_URL = "sidestore://install?url=" + BASE + RUNNER_IPA
SIBOOT_HOME = os.environ.get("SIBOOT_HOME") or os.path.join(DOCS, ".siboot")
AGAIN = "Then tap Install again (or type: ictrl-setup go)."
# Written once the last step has opened SideStore with Minis, so it opens once.
MINIS_OFFERED = os.path.join(WORK, "minis-offered")

CLIENT_WRAPPER = '''#!/usr/bin/env python3
"""ictrl: the iCTRL client that ships inside the runner package, run so that
its keys land in Documents (a-Shell cannot write in its home folder).

Short forms, besides the client's own (call, pair, list, shot, scan):
    ictrl tap "Settings"      tap what is labelled Settings
    ictrl tap 120 300         tap a point
    ictrl type "hello"        type into the focused field
    ictrl home                the Home Screen
    ictrl open URL            open a link
    ictrl launch BUNDLE-ID    open an app
    ictrl text                the text on screen
    ictrl info                the device
    ictrl screenshot [FILE]   save a screenshot (Documents/screenshot.jpg)
    ictrl run FILE [LINE]     play FILE: one of the above per line, from LINE on;
                              "wait 2" pauses 2 seconds, # starts a comment
"""
import json, os, runpy, shlex, sys, time
work = WORK_PATH


def number(text):
    try:
        float(text)
        return True
    except ValueError:
        return False


def short(args):
    """The client's own arguments for a short form; anything else as it is."""
    opts, a = [], list(args)
    while len(a) >= 2 and a[0] in ("--host", "--nearby"):
        opts, a = opts + a[:2], a[2:]
    if not a:
        return opts
    verb, rest, call = a[0], a[1:], None
    if verb == "tap" and len(rest) == 2 and number(rest[0]) and number(rest[1]):
        call = ("tap", {"x": float(rest[0]), "y": float(rest[1])})
    elif verb == "tap" and len(rest) == 1:
        call = ("tap_element", {"element_id": rest[0]})
    elif verb == "type" and len(rest) == 1:
        call = ("type", {"text": rest[0]})
    elif verb == "home" and not rest:
        call = ("home", {})
    elif verb == "open" and len(rest) == 1:
        call = ("open_url", {"url": rest[0]})
    elif verb == "launch" and len(rest) == 1:
        call = ("launch_app", {"bundle_id": rest[0]})
    elif verb == "text" and not rest:
        call = ("screen_text", {})
    elif verb == "info" and not rest:
        call = ("device_info", {})
    elif verb == "screenshot" and len(rest) <= 1:
        return opts + ["shot"] + (rest or [os.path.join(os.path.dirname(work), "screenshot.jpg")])
    if call is None:
        return opts + a
    return opts + ["call", call[0], json.dumps(call[1])]


def client(args):
    """The client, once: its exit status, an error as one line."""
    sys.argv = [os.path.join(work, "ictrl_rpc.py")] + list(args)
    try:
        runpy.run_path(sys.argv[0], run_name="__main__")
    except SystemExit as e:
        if e.code is None or isinstance(e.code, int):
            return e.code or 0
        print(e.code)
        return 1
    except Exception as e:
        print("%s: %s" % (type(e).__name__, e))
        return 1
    return 0


def play(path, first):
    """FILE's lines, one command each, from line `first`. Every line is read
    before the first one runs, so a slip on line 9 stops nothing halfway."""
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except (OSError, UnicodeDecodeError) as e:
        print("ictrl run: can't read %s: %s" % (path, getattr(e, "strerror", None) or e))
        return 2
    steps = []
    for at, line in enumerate(lines, 1):
        try:
            words = shlex.split(line, comments=True)
        except ValueError as e:
            print("ictrl run: line %d: %s. Nothing was run." % (at, e))
            return 2
        if words and words[0] == "run":
            print("ictrl run: line %d: a file can't run a file. Nothing was run." % at)
            return 2
        if words and words[0] == "wait" and not (len(words) == 2 and number(words[1]) and 0 <= float(words[1]) <= 60):
            print("ictrl run: line %d: wait takes seconds, 0 to 60. Nothing was run." % at)
            return 2
        if words and at >= first:
            steps.append((at, line.strip(), words))
    if not steps:
        print("ictrl run: nothing to run in %s from line %d." % (path, first))
        return 2
    for at, shown, words in steps:
        print("%d: %s" % (at, shown), flush=True)
        if words[0] == "wait":
            time.sleep(float(words[1]))
            continue
        began = time.time()
        code = client(short(words))
        if code:
            print("Stopped at line %d." % at)
            if time.time() - began >= 5:
                print("iOS pauses a-Shell a few seconds after another app comes to the")
                print("front; that may be what cut this line short.")
            print("To carry on from there: ictrl run %s %d" % (shlex.quote(path), at))
            return code
    return 0


home = os.environ.get("HOME")
kept = list(sys.argv)
os.environ["HOME"] = work
try:
    typed = kept[1:]
    if typed[:1] == ["run"]:
        if len(typed) == 2 or (len(typed) == 3 and typed[2].isdigit() and int(typed[2]) >= 1):
            status = play(typed[1], int(typed[2]) if len(typed) == 3 else 1)
        else:
            print("Usage: ictrl run FILE [LINE]")
            status = 2
    else:
        status = client(short(typed))
finally:
    # a-Shell runs every command in one process: put HOME and argv back.
    sys.argv = kept
    if home is None:
        os.environ.pop("HOME", None)
    else:
        os.environ["HOME"] = home
if status:
    sys.exit(status)
'''

SETUP_WRAPPER = '''#!/usr/bin/env python3
"""%s: runs ictrl_setup.py%s."""
import runpy, sys
sys.argv = [%r] + %s
runpy.run_path(sys.argv[0], run_name="__main__")
'''


SETUP_LOG = os.path.join(WORK, "setup.log")
logging = {"on": False, "held": []}


def say(text=""):
    try:
        print(text, flush=True)
    except BrokenPipeError:         # "| head -5" has seen enough: the work itself goes on
        try:
            sys.stdout.close()
        except OSError:
            pass
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    logged(text)


def logged(text):
    """Keeps what the setup says in Documents/ictrl/setup.log, without e-mail
    addresses or long numbers. Lines wait until that folder exists."""
    if not logging["on"]:
        return
    logging["held"] += [scrub(line) for line in str(text).splitlines() or [""]]
    if os.path.isdir(WORK):
        try:
            with open(SETUP_LOG, "a", encoding="utf-8") as f:
                f.write("".join(line + "\n" for line in logging["held"]))
            logging["held"] = []
        except OSError:
            pass


def trim_log(limit=200000, keep=100000):
    try:
        if os.path.getsize(SETUP_LOG) > limit:
            with open(SETUP_LOG, "rb") as f:
                f.seek(-keep, 2)
                rest = f.read()
            with open(SETUP_LOG, "wb") as f:
                f.write(rest[rest.find(b"\n") + 1:])
    except OSError:
        pass


def log_lines(count):
    try:
        with open(SETUP_LOG, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()[-count:]
    except OSError:
        return []


def ios_version():
    """This iPhone's iOS as (major, minor) from the Darwin kernel, as siboot
    tells it (siboot/ashell.py): Darwin 23 is iOS 17, 24 is 18, 25 is 26, and
    from 27 on it is iOS's own number, minor too. None where it can't be told."""
    text = os.environ.get("ICTRL_IOS")          # tests: "27.4"
    try:
        if text:
            major, minor = (int(x) for x in text.split("."))
            return major, minor
        kernel = os.uname()
        if kernel.sysname != "Darwin":
            return None
        major, minor = (int(x) for x in (kernel.release + ".0").split(".")[:2])
    except (ValueError, OSError, AttributeError):
        return None
    return (major - 6 if major <= 24 else major + 1 if major <= 26 else major), minor


def too_old():
    """iOS as text when it is older than 27, else ""."""
    v = ios_version()
    return "%d.%d" % v if v and v < (27, 0) else ""


def ashell(args, data=None):
    """Runs one of a-Shell's own commands (openurl, pbcopy); True if it ran."""
    if not IN_ASHELL:
        return False
    try:
        return subprocess.run(args, input=data, capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def open_app(url):
    """Hands a link to iOS. a-Shell's openurl does not say whether an app took it."""
    return ashell(["openurl", url])


def tls_context():
    """Python's own trust store, or certifi's where it has none (a-Shell)."""
    ctx = ssl.create_default_context()
    if not ctx.cert_store_stats().get("x509_ca"):
        try:
            import certifi
            ctx.load_verify_locations(certifi.where())
        except (ImportError, OSError):
            pass
    return ctx


LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def app_name():
    """a-Shell or a-Shell mini, as Files names its folder."""
    return "a-Shell mini" if os.environ.get("APPNAME") == "a-Shell-mini" else "a-Shell"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ------------------------------------------------------------------ prepare

def free_mb():
    """Megabytes free where a-Shell keeps its files, or None if it can't be read."""
    if os.environ.get("ICTRL_FREE_MB"):         # tests
        return int(os.environ["ICTRL_FREE_MB"])
    try:
        return shutil.disk_usage(DOCS).free // 1048576
    except OSError:
        return None


def download(url, path, name, want):
    """`url` into `path`, kept only if its SHA-256 is `want`. Shows how far it
    is every fifth of the way. True if the file is in place."""
    part = path + ".part"
    say("Downloading %s..." % name)
    h = hashlib.sha256()
    try:
        with urllib.request.urlopen(url, timeout=60, context=tls_context()) as r, open(part, "wb") as f:
            try:
                total = int(r.headers.get("Content-Length") or 0)
            except ValueError:
                total = 0
            got, shown = 0, 0
            while True:
                block = r.read(1 << 16)
                if not block:
                    break
                f.write(block)
                h.update(block)
                got += len(block)
                pct = got * 100 // total // 20 * 20 if total else 0
                if shown < pct < 100:
                    shown = pct
                    say("  %d%% of %d MB" % (pct, max(1, total // 1048576)))
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
        say("The download failed (%s)." % (" ".join(str(e).split()) or type(e).__name__))
        try:
            os.remove(part)             # a cut-off download is not kept
        except OSError:
            pass
        return False
    got = h.hexdigest()
    if got != want:
        os.remove(part)
        say("CHECKSUM MISMATCH: the file was deleted.")
        say("  expected %s" % want)
        say("  got      %s" % got)
        return False
    os.replace(part, path)
    say("%s: checksum OK." % name)
    return True


def fetch_runner():
    """The runner package in Documents/ictrl, checked; False if it can't be had."""
    path = os.path.join(WORK, RUNNER_IPA)
    if os.path.isfile(path) and sha256(path) == RUNNER_SHA256:
        return True
    free = free_mb()
    if free is not None and free < 50:
        say("Only %d MB are free on this iPhone: too little to download and" % free)
        say("install anything. Free some space.")
        return False
    return download(BASE + RUNNER_IPA, path, RUNNER_IPA, RUNNER_SHA256)


def write_command(name, text):
    target = os.path.join(BIN, name)
    with open(target, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(target, 0o755)


def install_commands():
    """The client, and the commands a-Shell finds in Documents/bin."""
    with zipfile.ZipFile(os.path.join(WORK, RUNNER_IPA)) as z:
        data = z.read(CLIENT_IN_IPA)
    with open(CLIENT, "wb") as f:
        f.write(data)
    os.makedirs(BIN, exist_ok=True)
    me = os.path.join(WORK, "ictrl_setup.py")
    if os.path.abspath(__file__) != me:
        shutil.copyfile(os.path.abspath(__file__), me)
    write_command("ictrl", CLIENT_WRAPPER.replace("WORK_PATH", repr(WORK)))
    try:
        with open(os.path.join(WORK, "README.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(GUIDE) + "\n")       # the steps, readable in Files, offline
    except OSError:
        pass
    write_command("ictrl-setup", SETUP_WRAPPER % ("ictrl-setup", "", me, "sys.argv[1:]"))
    # What the runner's callback makes a-Shell run, status and all.
    for status in ("ready", "failed"):
        name = "ictrl-finish?status=" + status
        write_command(name, SETUP_WRAPPER % (name, " finish", me, repr(["finish"])))
    write_command("ictrl-finish", SETUP_WRAPPER % ("ictrl-finish", " finish", me, repr(["finish"])))


RAW = os.environ.get("ICTRL_RAW") or "https://raw.githubusercontent.com/ryanhebert0511/h/main/ictrl/"
OCR = os.path.join(BIN, "ictrl-ocr")
OCR_SHA256 = "f565e53aefdf3d5dd63fc9e1b4b6f0e18b0faf88bda5e6c10554508e5feddc98"


def ocr_installed():
    return os.path.isfile(OCR) and sha256(OCR) == OCR_SHA256


def install_ocr():
    """ictrl-ocr, in place and the one this setup was checked with. Never
    stands in the way of the install: False if it can't be had just now."""
    if ocr_installed():
        return True
    if OFFLINE:
        return False
    try:
        with urllib.request.urlopen(RAW + "ictrl_ocr.py", timeout=20, context=tls_context()) as r:
            body = r.read(1 << 20)
        if hashlib.sha256(body).hexdigest() != OCR_SHA256:
            return False
        os.makedirs(BIN, exist_ok=True)
        with open(OCR + ".new", "wb") as f:
            f.write(body)
        os.chmod(OCR + ".new", 0o755)
        os.replace(OCR + ".new", OCR)
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
        return False
    return True


def try_ocr():
    """ictrl-ocr reading the picture it carries: whether it works on this iPhone, in its own words."""
    said, works = io.StringIO(), False
    try:
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            works = runpy.run_path(OCR, run_name="ictrl_ocr")["main"](["test"]) == 0
    except Exception as e:
        said.write("ictrl-ocr is installed, but its test stopped: %s\n" % type(e).__name__)
    for line in said.getvalue().splitlines():
        say(line)
    return works


def ocr():
    if not install_ocr():
        say("ictrl-ocr could not be fetched and checked just now. If it was")
        say("updated in the last few minutes, wait five and try again.")
        return 1
    say("ictrl-ocr is installed: it reads the text in pictures and PDFs, on")
    say("this iPhone, and needs neither the runner nor SideStore.")
    works = try_ocr()
    say("More to try:")
    say("  ictrl-ocr last --phones --dates")
    say("  ictrl-ocr last 3 --chat         who wrote what in chat screenshots")
    say("  ictrl-ocr features              all 212 things it does")
    return 0 if works else 1


def prepare():
    try:
        os.makedirs(WORK, exist_ok=True)
    except OSError as e:
        say("Can't write in %s: %s" % (DOCS, e))
        return False
    # Picture reading first: it needs nothing of what follows, so one tap
    # leaves that much working whatever the rest still asks for.
    had = ocr_installed()
    if install_ocr():
        if not had:
            say("PICTURE READING (ictrl-ocr):")
            try_ocr()
            say()
            say("PHONE CONTROL (iCTRL):")
    elif not OFFLINE:
        say("(ictrl-ocr, the picture reader, comes on a later tap.)")
    if not fetch_runner():
        say("Check the connection and the space. " + AGAIN)
        return False
    install_commands()
    return True


# ------------------------------------------------------------------- siboot

def siboot_build():
    """The installed siboot build's zip, as its own command finds it, or ""."""
    app = os.path.join(SIBOOT_HOME, "app")
    try:
        with open(os.path.join(app, "current"), encoding="utf-8") as f:
            name = f.read().strip()
    except OSError:
        return ""
    path = os.path.join(app, name)
    return path if name.startswith("siboot-") and os.path.isfile(path) else ""


def sidestore_recorded():
    """Whether siboot's own record of what it installed names SideStore, or
    the person said it is installed (`ictrl-setup have-sidestore`)."""
    if os.path.isfile(os.path.join(WORK, "have-sidestore")):
        return True
    try:
        with open(os.path.join(SIBOOT_HOME, "installed.json"), encoding="utf-8") as f:
            return "sidestore" in f.read().lower()
    except OSError:
        return False


# siboot keeps "<port> <key>" in ~/Documents/.siboot/running and answers its own
# page there; `siboot refresh` typed in a second window reaches a running siboot
# the same way (siboot/main.py, Running). The two requests sent below are the
# ones its page sends for a tap on SideStore and a tap on Install. The Apple
# Account sign-in stays on siboot's page: nothing here sees or sends it.

def siboot_api(path, body=None, timeout=4):
    """The running siboot's JSON answer (a POST of `body`, else a GET), or None."""
    try:
        with open(os.path.join(SIBOOT_HOME, "running"), encoding="utf-8") as f:
            parts = f.read().split()
        port, key = int(parts[0]), parts[1]
    except (OSError, ValueError, IndexError):
        return None
    if len(parts) not in (2, 3) or len(key) != 32 or not key.isalnum():     # 2.6.0 adds its process number
        return None
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request("http://127.0.0.1:%d/%s/%s" % (port, key, path), data=data,
                                     headers={"Content-Type": "application/json"} if data else {})
    try:
        with LOCAL.open(request, timeout=timeout) as r:
            answer = json.loads(r.read().decode("utf-8", "replace") or "null")
    except Exception:  # not up yet, gone, or not siboot: all the same here
        return None
    return answer if isinstance(answer, dict) else None


LINGER = float(os.environ.get("ICTRL_LINGER") or 45)


def start_sidestore(stop, patience=900):
    """Waits for the siboot this command opens to answer, then picks SideStore
    and starts its install, as two taps on its page would, and quits siboot
    when that install is done and its message closed. Leaves a siboot that is
    already doing something alone. Runs beside siboot; `stop` ends it."""
    until = time.time() + patience
    while not (siboot_api("api/ping", timeout=2) or {}).get("siboot") is True:
        if stop.wait(0.5) or time.time() > until:
            return False
    state = siboot_api("api/state") or {}
    if (state.get("run") or {}).get("running") or (state.get("task") or {}).get("running") or state.get("question"):
        return False
    picked = siboot_api("api/action", {"action": "choose", "build": "sidestore", "channel": "stable"})
    if not picked or picked.get("ok") is not True:
        return False
    started = siboot_api("api/action", {"action": "install"})
    if not started or started.get("ok") is not True:
        return False
    # Once that install is done and its message closed, quit siboot as its
    # Settings > Quit siboot does, so the setup carries on by itself. From
    # 2.5.0 on the message stays on the page: LINGER seconds to read it, then.
    finished = 0
    while not stop.wait(1):
        state = siboot_api("api/state", timeout=3) or {}
        run = state.get("run")
        if not isinstance(run, dict) or run.get("running"):
            continue
        if run.get("done") and run.get("build") == "sidestore":
            finished = finished or time.time()
            if time.time() - finished >= LINGER and sidestore_recorded() and not state.get("question") \
                    and not (state.get("task") or {}).get("running"):
                siboot_api("api/action", {"action": "quit"})
                return True
        elif run.get("error"):
            return True                      # it stopped: the page says why, and stays
        elif finished and sidestore_recorded():
            siboot_api("api/action", {"action": "quit"})
            return True
    return True


def run_siboot(install_sidestore=False):
    """siboot in this Python, as a-Shell runs one command per window. With
    `install_sidestore`, its SideStore install is started for the user."""
    command = os.path.join(BIN, "siboot")
    kept = sys.argv
    sys.argv = [command]
    stop = threading.Event()
    # Not when a siboot already answers (one left open in another window).
    if install_sidestore and not (siboot_api("api/ping", timeout=2) or {}).get("siboot") is True:
        threading.Thread(target=start_sidestore, args=(stop,), daemon=True, name="ictrl-start").start()
    try:
        runpy.run_path(command, run_name="__main__")
    except SystemExit:
        pass
    finally:
        stop.set()
        sys.argv = kept


def load_siboot():
    """Imports the installed siboot build afresh; None if it can't be."""
    build = siboot_build()
    if not build:
        return None
    for name in [m for m in sys.modules if m == "siboot" or m.startswith("siboot.")]:
        del sys.modules[name]
    sys.path[:] = [p for p in sys.path if not (p.endswith(".zip") and "siboot-" in p)]
    sys.path.insert(0, build)
    try:
        from siboot import app, held, main, sources, state, update
        from siboot.device import jit, services, session
    except Exception as e:  # a build laid out differently from 2.3.0
        say("This siboot build can't be used from here (%s: %s)." % (type(e).__name__, e))
        return None
    try:
        from siboot.pairing import netinfo      # siboot's own Wi-Fi / mobile data check
    except Exception:
        netinfo = None
    return {"app": app, "held": held, "main": main, "sources": sources, "jit": jit, "services": services,
            "state": state, "update": update, "session": session, "netinfo": netinfo}


def update_siboot(sb):
    """siboot's own updater (what `siboot update` runs: the published build,
    checked against the SHA-256 its install line carries), at most every three
    hours. Returns siboot loaded again when it updated, else `sb`."""
    mark = os.path.join(WORK, "siboot-checked")
    try:
        if time.time() - os.path.getmtime(mark) < 3 * 3600:
            return sb
    except OSError:
        pass
    try:
        version = sb["update"].run(lambda step: None)
    except Exception:   # offline, or a build that updates another way: the next tap asks again
        return sb
    try:
        os.makedirs(WORK, exist_ok=True)
        with open(mark, "w", encoding="utf-8") as f:
            f.write("%d\n" % time.time())
    except OSError:
        pass
    if version is None:
        return sb
    say("siboot updated itself to %s." % version)
    return load_siboot() or sb


# --------------------------------------------- the iPhone's pairing service
#
# siboot reaches the iPhone through its pairing service, on 10.7.0.1 through
# Loopback. That service is on port 49152 when it starts with the iPhone, and
# on any other dynamic port when it started later. siboot 2.3.0 looks for it
# for 45 s, which covers a small part of the ports, and then says "No
# connection to the device". This looks at every port, at the pace iOS answers
# closed ports, and leaves the port where siboot reads it (its device-port
# file). A siboot build that searches without that limit is left to do it.

LOOPBACK_IP = "10.7.0.1"
FIRST_PORT = 49152
LAST_PORT = 65535
if os.environ.get("ICTRL_PAIRING_AT"):      # tests: "host:first-last", a stand-in for the iPhone
    LOOPBACK_IP, _, _span = os.environ["ICTRL_PAIRING_AT"].partition(":")
    FIRST_PORT, LAST_PORT = (int(n) for n in _span.split("-"))


def accepting(host, ports, progress=lambda done: None, rate=240, window=64, wait=2.0):
    """Which of `ports` on `host` accept a TCP connection, opened `window` at
    a time and at most `rate` a second. Returns (accepted, refused, silent):
    ports, a count, ports. A connection that reached its own port through
    Loopback (the port dialled is its own) is no answer."""
    sel = selectors.DefaultSelector()
    pending, accepted, silent, refused = {}, [], [], 0
    left, more, started, done = iter(ports), True, 0, 0
    begun = time.monotonic()
    try:
        while more or pending:
            now = time.monotonic()
            while more and len(pending) < window and started < (now - begun) * rate + 1:
                port = next(left, None)
                if port is None:
                    more = False
                    break
                started += 1
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.setblocking(False)
                code = sock.connect_ex((host, port))
                if code in (0, errno.EINPROGRESS, errno.EWOULDBLOCK, errno.EALREADY):
                    pending[sock] = (port, now)
                    sel.register(sock, selectors.EVENT_WRITE)
                    continue
                sock.close()
                done += 1
                if code in (errno.ECONNREFUSED, errno.ECONNRESET):
                    refused += 1
                else:
                    silent.append(port)
            for key, _ in sel.select(0.02) if pending else ():
                sock = key.fileobj
                port, _ = pending.pop(sock)
                sel.unregister(sock)
                code = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                if code == 0:
                    try:
                        own = sock.getsockname()[1]
                    except OSError:
                        own = port
                    if own == port:
                        refused += 1
                    else:
                        accepted.append(port)
                elif code in (errno.ECONNREFUSED, errno.ECONNRESET):
                    refused += 1
                else:
                    silent.append(port)
                sock.close()
                done += 1
            now = time.monotonic()
            for sock, (port, since) in list(pending.items()):
                if now - since > wait:
                    sel.unregister(sock)
                    del pending[sock]
                    sock.close()
                    silent.append(port)
                    done += 1
            if not pending and more:
                time.sleep(0.004)
            progress(done)
    finally:
        for sock in pending:
            sock.close()
        sel.close()
    return accepted, refused, silent


def searches_alone(session):
    """Whether this siboot build looks through every port by itself."""
    try:
        return "progress" in inspect.signature(session.endpoint).parameters
    except (TypeError, ValueError, AttributeError):
        return False


def find_pairing(sb, ports=None):
    """Looks for the iPhone's pairing service through Loopback. Returns
    ("ok", port), ("alone", None) when this siboot searches by itself,
    ("loopback", None) when Loopback carries nothing, or ("none", None)."""
    session, state = sb["session"], sb["state"]
    if searches_alone(session):
        return "alone", None
    answers = lambda port: session.knock(LOOPBACK_IP, port, 5) == session.ANSWERED
    sb["held"].start()
    sb["main"].loopback(True)
    try:
        if not session.vpn_up():
            return "loopback", None
        try:
            saved = int(state.read_text("device-port").strip())
        except ValueError:
            saved = None
        for port in (saved, FIRST_PORT):
            if port and answers(port):
                return "ok", port
        say("  It is not on its usual port. Looking through the others:")
        say("  about a minute. Stay in %s." % app_name())
        ports = ports or [p for p in range(FIRST_PORT + 1, LAST_PORT + 1) if p != 62078]
        shown = [0]

        total = len(ports)

        def progress(done):
            pct = done * 100 // max(total, 1) // 20 * 20
            if shown[0] < pct < 100:
                shown[0] = pct
                say("  %d%%" % pct)

        accepted, refused, silent = accepting(LOOPBACK_IP, ports, progress)
        if silent and (accepted or refused):
            more, again, _ = accepting(LOOPBACK_IP, silent, rate=50, window=16)
            accepted, refused = accepted + more, refused + again
        if not accepted and not refused:
            return "loopback", None
        for port in accepted:
            # Twice: in siboot 2.3.0 one answer can be the knock's own echo.
            if answers(port) and answers(port):
                try:
                    state.write_private(state.path("device-port"), str(port))
                except OSError:
                    pass
                return "ok", port
        return "none", None
    finally:
        sb["main"].loopback(False)
        sb["held"].stop()


def mount_and_look(sb):
    """Mounts the developer disk image and looks for the runner, as one
    siboot task without its page. Returns (error or None, runner installed)."""
    found = {"runner": False}

    def job(x):
        s = x.device_for_tool()
        mounted = sb["jit"].ensure_ddi(s, sb["sources"].client(), x.status)
        if mounted:
            x.drop_session()
            s = x.device_for_tool()
        ids = [str(a.get("CFBundleIdentifier") or "") for a in sb["services"].installed_apps(s)]
        found["runner"] = any(i.startswith(RUNNER_ID) for i in ids)
        note_minis(ids)
        return "Developer disk image mounted." if mounted else "Developer disk image already mounted."

    sb["held"].start()
    sb["main"].loopback(True)
    app = sb["app"].App()
    app.headless = True
    error, shown, asked, lost = None, None, None, 0
    try:
        if not app.spawn_task("jit", "Mounting the developer disk image", job):
            return "siboot is busy.", False
        while True:
            time.sleep(0.5)
            state = app.snapshot()
            task = (state or {}).get("task")
            if not task:
                lost += 1
                if lost >= 20:
                    return "siboot stopped answering.", False
                continue
            lost = 0
            q = state.get("question")
            if q and q.get("id") != asked:
                # No page to answer on: Cancel, and say what it asked.
                asked = q.get("id")
                app.answer(asked, None)
                error = "%s needs an answer on siboot's page." % (q.get("title") or "A question")
            status = task.get("status")
            if status and status != shown:
                shown = status
                say("  " + status)
            if not task.get("running"):
                if task.get("error"):
                    error = error or " ".join(str(task["error"]).split())
                else:
                    say("  " + (task.get("result") or "Done."))
                return error, found["runner"]
    finally:
        app.drop_session()
        sb["main"].loopback(False)
        sb["held"].stop()


# ------------------------------------------------------------------- runner

def runner_up():
    """The runner's unauthenticated schema endpoint answering with JSON."""
    try:
        with LOCAL.open("http://%s/schema" % RUNNER, timeout=3) as r:
            json.loads(r.read().decode("utf-8", "replace"))
        return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


def wait_for_runner(seconds):
    end = time.time() + seconds
    while True:
        if runner_up():
            return True
        if time.time() >= end:
            return False
        time.sleep(1)


def client(*args, quiet=False):
    """Runs the bundled client in this Python; True if it ended well."""
    if not os.path.isfile(CLIENT):
        return False
    home = os.environ.get("HOME")
    os.environ["HOME"] = WORK
    kept = sys.argv, sys.stdout
    sys.argv = [CLIENT] + list(args)
    if quiet:
        sys.stdout = open(os.devnull, "w")
    try:
        runpy.run_path(CLIENT, run_name="__main__")
        return True
    except SystemExit as e:
        if e.code in (None, 0):
            return True
        if not quiet and not isinstance(e.code, int):
            print(e.code, file=kept[1], flush=True)
        return False
    except Exception as e:  # the client's own network errors
        if not quiet:
            print("%s: %s" % (type(e).__name__, e), file=kept[1], flush=True)
        return False
    finally:
        if quiet:
            sys.stdout.close()
        sys.argv, sys.stdout = kept
        if home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = home


def check():
    if runner_up():
        say("The runner is answering on %s." % RUNNER)
        return 0
    say("Nothing is answering on %s." % RUNNER)
    say(" - After a reboot the developer disk image is gone: tap Install")
    say("   again (or type: ictrl-setup go) and it is mounted again.")
    say(" - The runner opens and closes at once: its test bundle wasn't")
    say("   signed. Update SideStore to its latest release, install again.")
    say(" - It ran before and stopped: the 7-day certificate ran out.")
    say("   Refresh it in SideStore.")
    return 1


def finish():
    # Run on its own (not after `go`), the client may not be in place yet.
    if not os.path.isfile(CLIENT) and not prepare():
        return 1
    if not wait_for_runner(12):
        return check()
    if not client("--host", RUNNER, "call", "device_info", quiet=True):
        say("Pairing. A notification appears on this iPhone: long-press it")
        say("and choose Allow (you have about a minute).")
        if not client("--host", RUNNER, "pair", "--plain", "--name", "a-Shell"):
            say("Pairing didn't complete. Type: ictrl-setup finish")
            return 1
    say("Test call (device_info):")
    if not client("--host", RUNNER, "call", "device_info"):
        return 1
    say()
    say("iCTRL is installed, running and paired. Examples:")
    say("  ictrl call screen_text")
    say("  ictrl call launch_app '{\"bundle_id\":\"com.apple.Preferences\"}'")
    say("Shorter: ictrl tap \"Settings\", ictrl type \"hello\", ictrl screenshot")
    say("iOS pauses a-Shell a few seconds after another app comes to the")
    say("front, so a script run from here can stall mid-task.")
    say("Everything on one screen: ictrl-setup status")
    release_notice()
    say()
    if os.path.exists(MINIS_OFFERED):
        say("Minis was opened in SideStore earlier. If SideStore couldn't")
        say("install it, or it won't open, use the smaller package:")
        say("  ictrl-setup minis-basic")
        return 0
    say("STEP 4 of 4: Minis, the AI that drives the phone.")
    say("(Didn't open? Type: ictrl-setup minis)")
    return minis("minis")


def minis(which="minis"):
    name, digest = MINIS[which]
    listed = minis_listed(name, digest)
    if listed == "differs":
        say("Stopped: the Minis release no longer lists the checksum this setup")
        say("recorded for %s on 13 Dec 2026, so the file there has" % name)
        say("changed since it was looked at. SideStore was not opened.")
        say("To install only a file that matches the recorded checksum:")
        say("  ictrl-setup minis-verified")
        return 1
    say("Minis is the OpenMinis project's on-phone AI agent, tuned for")
    say("iCTRL. SideStore opens now with %s (%s)." % (name, MINIS_SIZE[which]))
    say("SHA-256 on its release page: %s" % digest)
    say("(%s)" % ("the release's checksum list still says the same" if listed == "same"
                  else "its checksum list could not be read just now"))
    say("SideStore downloads it itself. To check the very file that gets")
    say("installed, use instead: ictrl-setup minis-verified")
    say("It is the third and last free sideloading slot (SideStore, the")
    say("runner, Minis). Loopback must be on in WireGuard.")
    if which == "minis":
        say("It uses 4 of the 10 App IDs a free account gets each 7 days;")
        say("if SideStore says you are out of them: ictrl-setup minis-basic (1).")
    say("In Minis: add a model account or API key, then tell it:")
    say("  My iPhone is running iCTRL at 127.0.0.1:8200, figure out how")
    say("  to drive it.")
    say("and Allow the pairing notification.")
    if which == "minis":
        say("If it won't open after installing: ictrl-setup minis-basic")
    stamp(MINIS_OFFERED)
    open_app("sidestore://install?url=" + MINIS_BASE + name)
    return 0


# ------------------------------------------------------- why siboot stopped
#
# siboot writes what it did to ~/Documents/.siboot/siboot.log. Its messages on
# screen are few; the log says which of several causes it was. This reads the
# log, on the iPhone, and says the cause and the fix. It sends nothing anywhere.

LOG = os.path.join(SIBOOT_HOME, "siboot.log")
WHY_SHOWN = os.path.join(WORK, "why-shown")
# The lines `why` puts on the clipboard: none of siboot's Apple Account lines.
WHY_KEEP = ("siboot ", "page: ", "pair: ", "device: ", "wireguard: ", "held: ", "loopback: ",
            "install: stopped", "install: done", "install: cancelled", "install: the iPhone")
STOPPED = "install: stopped: "
ENDS = ("install: done", "install: cancelled", "install: ended", STOPPED)


def _clock(stamp):
    """Seconds of the day in a siboot log stamp (HH:MM:SS.mmmZ), or None."""
    if not stamp.endswith("Z"):
        return None
    try:
        h, m, s = stamp[:-1].split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    except ValueError:
        return None


def read_log(path=None):
    """siboot's log as (seconds, text, line) triples, oldest first."""
    try:
        with open(path or LOG, encoding="utf-8", errors="replace") as f:
            raw = f.read().splitlines()
    except OSError:
        return []
    out = []
    for line in raw:
        stamp, _, text = line.partition(" ")
        clock = _clock(stamp)
        out.append((clock, text if clock is not None else line, line))
    return out


def last_stop(entries):
    """The install siboot gave up on last: (its lines, what it said). (None,
    None) when no install ran, or the newest one finished or was cancelled."""
    stop = None
    for i in range(len(entries) - 1, -1, -1):
        text = entries[i][1]
        if text.startswith(STOPPED):
            stop = i
            break
        if text.startswith(ENDS):
            return None, None
    if stop is None:
        return None, None
    start = 0
    for i in range(stop - 1, -1, -1):
        text = entries[i][1]
        if text == "page: install":
            start = i
            break
        if text.startswith(ENDS) or (text.startswith("siboot ") and " starting " in text):
            start = i + 1
            break
    return entries[start:stop + 1], entries[stop][1][len(STOPPED):]


def stop_facts(attempt):
    """What the log's lines of one install say happened."""
    f = {"refused": [], "held": [], "searched": False, "swept": "", "found": "", "quiet": "", "nothing": 0,
         "taken": False, "paired": "", "verified": False, "secs": None}
    began = attempt[0][0]
    for clock, text, _ in attempt:
        if text.startswith("device: port ") and text.endswith(" refused"):
            f["refused"].append(text.split()[2])
        elif "knocking on the other dynamic ports" in text or "searching the other dynamic ports" in text:
            f["searched"] = True          # 2.3.0's words, then 2.4.0's
        elif text.startswith("device: searched ") and " ports in " in text:
            f["swept"] = text.split()[2]  # 2.4.0: it looked on every port
        elif text.startswith("device: the pairing service answers on "):
            f["found"] = text.split()[-1]
        elif text.startswith("device: ") and "(is the loopback on?)" in text:
            f["quiet"] = text[len("device: "):]
        elif text.startswith("device: nothing came back"):
            f["nothing"] += 1
        elif text.startswith("wireguard: ") and " is taken" in text:
            f["taken"] = True
        elif text.startswith("held: iOS stopped "):
            try:
                f["held"].append(int(text.split()[-2]))
            except (ValueError, IndexError):
                pass
        elif text.startswith("pair: paired with "):
            f["paired"] = text[len("pair: paired with "):]
            began = clock
        elif text == "device: pair-verify ok":
            f["verified"] = True
    end = attempt[-1][0]
    if began is not None and end is not None:
        f["secs"] = int((end - began) % 86400 + 0.5)
    return f


# siboot's messages for an iPhone whose pairing service it could not reach.
LINK_STOPS = ("No connection to the device", "The device does not answer through the loopback",
              "The device's pairing service moved", "This iPhone's pairing service moved")
RESTART = ["1. Restart the iPhone.",
           "2. Settings: Wi-Fi on and joined (on mobile data alone",
           "   the iPhone refuses every port).",
           "3. WireGuard: turn Loopback on. Change nothing in it.",
           "4. Tap Install again. Stay in a-Shell while it runs.",
           "Same stop after that: Settings > Privacy & Security >",
           "Developer Mode off, then on (iOS restarts to turn it on,",
           "then asks you to confirm). Install again; siboot pairs",
           "again by itself."]


def explain(attempt, message):
    """The cause and the fix, as lines for a phone screen."""
    f = stop_facts(attempt)
    took = " (%d s)" % f["secs"] if f["secs"] is not None else ""
    out = ["WHY SIBOOT STOPPED LAST TIME", "It said: " + message, ""]
    restart = RESTART

    if message.startswith("No connection to the device"):
        # siboot only says this after its own test connection came back
        # through Loopback (session.route, then session.endpoint).
        out += ["Loopback is fine: siboot's test connection through",
                "WireGuard came back just before this."]
        if f["refused"]:
            out += ["The iPhone refused port %s, where its pairing service" % f["refused"][0], "normally is."]
            if f["swept"]:
                out += ["siboot then tried all %s other ports, and none" % f["swept"],
                        "answered at all: the iPhone isn't being reached."]
            elif f["searched"]:
                out += ["siboot searched the other ports and ran out of", "time%s." % took]
        elif f["quiet"]:
            out += ["The pairing port took the first knock, then went quiet:", "  " + f["quiet"]]
        elif f["secs"] is not None and f["secs"] >= 40:
            out += ["The iPhone's pairing service gave no usable answer", "before siboot's time limit%s." % took]
        else:
            out += ["The iPhone's pairing port (49152) gave no answer", "at all%s." % took]
        if f["held"]:
            out += ["iOS also paused %s for %d s during it: stay in" % (app_name(), max(f["held"])),
                    "%s until the step is done." % app_name()]
        out += ["", "So the fault is the iPhone's own pairing service, not",
                "WireGuard. Tap Install / Continue: every port is now",
                "searched for it (siboot 2.4.0 does it itself). If none",
                "answers:"] + restart
    elif message.startswith("This iPhone's pairing service isn't answering"):      # siboot 2.5.0 and later
        out += ["siboot looked on every port: the iPhone's pairing",
                "service isn't answering. Fix, in this order:",
                "1. Swipe away SideStore, SideInstaller and any other",
                "   pairing app in the App Switcher.",
                "2. siboot: Tools > Pairing, and pair this iPhone again.",
                "3. Tap Install again. If it says the same:"] + restart
    elif message.startswith("The device's pairing service doesn't answer"):
        out += ["siboot looked on every port: the iPhone's pairing",
                "service isn't running. Fix, in this order:"] + restart
    elif message.startswith("The device stopped answering"):
        out += ["The link to the iPhone went quiet. WireGuard: turn",
                "Loopback off and on. Then Install again and stay in",
                "%s while it runs." % app_name()]
    elif message.startswith(("The device's pairing service moved", "This iPhone's pairing service moved")):
        out += ["Its port changed while siboot connected. Install again."]
    elif message.startswith("The device does not answer through the loopback"):
        out += ["The iPhone's pairing service is on none of its ports.", "Fix, in this order:"] + restart
    elif message.startswith("WireGuard is on, but another app answers") or f["taken"]:
        out += ["Another app holds Loopback's port. Swipe SideStore and",
                "SideInstaller away in the App Switcher. Install again."]
    elif message.startswith("Loopback isn't on"):
        out += ["Loopback carried nothing: off, or its keys were changed.",
                "1. WireGuard: delete the Loopback tunnel.",
                "2. siboot: Set up Loopback > Save Loopback.conf.",
                "3. WireGuard: + > Create from file or archive > pick",
                "   Loopback.conf (Files > On My iPhone > %s >" % app_name(),
                "   siboot). Do not edit it. Its public key starts ow01dGyr.",
                "4. Turn it on. Come back here. Install again."]
    elif message.startswith("This iPhone is on mobile data"):
        out += ["Join Wi-Fi, then Install again."]
    elif f["verified"]:
        out += ["Good news: the device link opened this time. It stopped",
                "at a later step. Follow what it said above, then Install",
                "again."]
    else:
        out += ["Follow what it said above, then Install again. If it",
                "names the device or Loopback, this usually clears it:"] + restart
    return out


def why():
    entries = read_log()
    if not entries:
        say("siboot has no log yet: it hasn't run in this %s." % app_name())
        return 1
    attempt, message = last_stop(entries)
    if attempt is None:
        say("siboot's last install did not stop on an error.")
        return 0
    for line in explain(attempt, message):
        say(line)
    kept = [raw for _, text, raw in attempt if text.startswith(WHY_KEEP)]
    if kept and ashell(["pbcopy"], data=("\n".join(kept) + "\n").encode()):
        say()
        say("The %d log lines behind this are on your clipboard." % len(kept))
    return 0


def new_stop():
    """siboot's last stop, (its log lines, its message), if it hasn't been explained yet."""
    attempt, message = last_stop(read_log())
    if attempt is None:
        return None
    try:
        with open(WHY_SHOWN, encoding="utf-8") as f:
            if f.read().strip() == attempt[-1][2].strip():
                return None
    except OSError:
        pass
    return attempt, message


def explain_new_stop():
    """Before siboot opens again: when its last install stopped and that stop
    hasn't been explained yet, explains it. True if it did."""
    stopped = new_stop()
    if stopped is None:
        return False
    attempt, message = stopped
    mark = attempt[-1][2]
    say()
    for line in explain(attempt, message):
        say(line)
    try:
        os.makedirs(WORK, exist_ok=True)
        with open(WHY_SHOWN, "w", encoding="utf-8") as f:
            f.write(mark + "\n")
    except OSError:
        pass
    return True


# ----------------------------------------------------------------- the flow

def go():
    say("ictrl-setup %s, iCTRL %s. Needs iOS 27+, Wi-Fi, a-Shell in front." % (VERSION, RELEASE))
    if not prepare():
        return 1

    if runner_up():
        return finish()

    if too_old() and not sidestore_recorded():
        say("This iPhone runs iOS %s. Pairing on the phone itself, without a" % too_old())
        say("computer, needs iOS 27 or later: update in Settings > General >")
        say("Software Update. " + AGAIN)
        say("(ictrl-ocr reads pictures on any iOS: ictrl-ocr last)")
        return 1

    if not siboot_build():
        copied = ashell(["pbcopy"], data=SIBOOT_LINE.encode())
        say("siboot isn't installed. Paste its official line here%s:" % (" (it is on your clipboard)" if copied else ""))
        say("  " + SIBOOT_LINE)
        say(AGAIN)
        return 1

    if not sidestore_recorded():
        sb = load_siboot()
        if sb is not None:
            sb = update_siboot(sb)
        if sb is not None and mobile_only(sb):
            say()
            say("This iPhone is on mobile data without Wi-Fi. On mobile data")
            say("alone iOS refuses every connection siboot needs. Join Wi-Fi.")
            say(AGAIN)
            return 1
        attempt, message = last_stop(read_log())
        # siboot 2.4.0 and later look on every port themselves, with no time
        # limit; this search is for an older siboot (2.3.0 gave up after 45 s).
        alone = sb is not None and searches_alone(sb["session"])
        if attempt is not None and sb is not None and not alone and message.startswith(LINK_STOPS):
            say()
            say("Last time siboot could not reach the iPhone's pairing service.")
            say("Checking it now (Loopback must be on in WireGuard):")
            try:
                found, port = find_pairing(sb)
            except Exception:   # siboot's internals moved: siboot's own page will say
                found, port = "error", None
            if found == "ok":
                say("  It answers on port %d. siboot will reach it there." % port)
            elif found == "loopback":
                say("  Loopback carries nothing. Turn Loopback on in WireGuard,")
                say("  come back and tap Install again.")
                say("  Still this? Type: ictrl-setup why")
                return 1
            elif found == "none":
                say("  It is on none of its ports: it is not running.")
                for line in RESTART:
                    say("  " + line)
                return 1
            time.sleep(2)   # siboot's Loopback server lets go of its port
        elif explain_new_stop():
            say()
            say("Done that already? Tap Install again now: siboot opens.")
            say("(To read this again later, type: ictrl-setup why)")
            return 1
        say()
        say("STEP 1 of 4: SideStore. siboot opens now and starts installing")
        say("SideStore by itself. Do what its page asks:")
        say("Loopback in WireGuard, Developer Mode (the iPhone restarts), the")
        say("pairing code, your Apple Account sign-in, and trusting it in")
        say("Settings > General > VPN & Device Management.")
        say("If the install has not started after a few seconds, tap:")
        say("  Install tab > SideStore > Install.")
        say("When it says SideStore is installed, trust it in Settings as it")
        say("says and come back here: siboot closes by itself within a minute")
        say("and this carries on.")
        say("(SideStore already installed another way? Type: ictrl-setup have-sidestore)")
        say()
        run_siboot(install_sidestore=True)
        say()
        if not sidestore_recorded():
            say("siboot closed. " + AGAIN)
            return 0
        say("siboot closed. SideStore is installed. Carrying on.")
        time.sleep(3)   # siboot's Loopback server lets go of its port

    say()
    say("STEP 2 of 4: the developer disk image (Loopback must be on in WireGuard).")
    sb = load_siboot()
    if sb is None:
        say("Do it by hand: type siboot, then Tools > JIT > Enable JIT next to")
        say("SideStore. " + AGAIN)
        return 1
    if mobile_only(sb):
        say("This iPhone is on mobile data without Wi-Fi: the disk image can't")
        say("be mounted that way. Join Wi-Fi. " + AGAIN)
        return 1
    if not port_free():
        say("Another app holds Loopback's port (%d), so siboot can't use it." % LOOPBACK_PORT)
        say("Swipe SideStore away in the App Switcher (and SideInstaller, or a")
        say("siboot left open in another a-Shell window). " + AGAIN)
        return 1
    try:
        error, runner = mount_and_look(sb)
    except Exception as e:  # siboot's internals moved
        error, runner = "%s: %s" % (type(e).__name__, e), False
    if error:
        say("It didn't mount: " + error)
        say("Check: Wi-Fi on, Loopback on in WireGuard, SideStore swiped away")
        say("(with its EMProxy WireGuard server on, it holds Loopback's port")
        say("while open). " + AGAIN)
        say("By hand instead: siboot > Tools > JIT > Enable JIT next to SideStore.")
        return 1

    say()
    if not runner:
        say("STEP 3 of 4: the runner. SideStore opens now with the install.")
        say("First time in SideStore: sign in. Then Settings > User")
        say("Customizations > turn on \"EMProxy (WireGuard) Server\" and let")
        say("SideStore restart: it is off by default, and SideStore needs it to")
        say("reach the iPhone through Loopback. Confirm the install there.")
        say("Install gone after the restart? Swipe SideStore away in the App")
        say("Switcher, then tap Install again: it reopens the install.")
        say("If SideStore doesn't offer it: My Apps > + > On My iPhone >")
        say("%s > ictrl > %s." % (app_name(), RUNNER_IPA))
        say(AGAIN)
        stamp(RUNNER_OFFERED)
        open_app(SIDESTORE_URL)
        return 0

    say("Starting the runner. The first time it asks for your passcode,")
    say("notifications and Local Network: allow all three. It brings you")
    say("back here by itself; if it doesn't, come back and type:")
    say("  ictrl-setup finish")
    open_app(START_URL)
    return 0


# ----------------------------------------------------------- more commands

GUIDE = [
    "iCTRL on this iPhone: the steps, kept here so they read offline.",
    "(Documents/ictrl/README.txt in Files; ictrl-setup help prints it.)",
    "",
    "INSTALL OR CONTINUE",
    "  Tap the page's button, or type: ictrl-setup go",
    "  It carries on from wherever it stopped. Loopback must be on in",
    "  WireGuard and the iPhone on Wi-Fi.",
    "  1 SideStore   siboot opens and installs it; you sign in there.",
    "  2 disk image  mounted for you.",
    "  3 the runner  SideStore opens with it; confirm the install.",
    "  4 Minis       SideStore opens with it; confirm the install.",
    "",
    "AFTER A RESTART OF THE IPHONE",
    "  Turn Loopback on, then: ictrl-setup go",
    "  It mounts the disk image again and starts the runner.",
    "",
    "EVERY 7 DAYS (free Apple Account)",
    "  The runner and Minis: SideStore > My Apps > Refresh All.",
    "  SideStore itself, if siboot installed it: siboot refresh",
    "  ictrl-setup status shows what is known about the dates.",
    "",
    "COMMANDS",
    "  ictrl-setup status          where everything stands",
    "  ictrl-setup doctor          test each link, say what to fix",
    "  ictrl-setup preview         what the next tap would do",
    "  ictrl-setup log             what the setup said last",
    "  ictrl-setup why             why siboot's last install stopped",
    "  ictrl-setup report          status and log lines, to paste",
    "  ictrl-setup check           is the runner answering",
    "  ictrl-setup finish          pair with the runner and test it",
    "  ictrl-setup runner          hand the runner to SideStore again",
    "  ictrl-setup minis           hand Minis to SideStore (4 App IDs)",
    "  ictrl-setup minis-basic     the smaller Minis (1 App ID)",
    "  ictrl-setup minis-verified  download Minis here, check it, then",
    "                              install that file from SideStore",
    "  ictrl-setup minis-latest    the newest Minis build, checked the",
    "                              same way against its own release",
    "  ictrl-setup jit             open Minis with JIT through siboot",
    "  ictrl-setup backup-key      copy the pairing key to Documents",
    "  ictrl-setup restore-key     put that copy back",
    "  ictrl-setup update-runner   move to iCTRL's newest runner",
    "  ictrl-setup pinned-runner   back to the tested runner",
    "  ictrl-setup reset           what a reset removes (reset yes)",
    "",
    "DRIVING THE PHONE FROM a-Shell",
    "  ictrl tap \"Settings\"        ictrl type \"hello\"",
    "  ictrl tap 120 300           ictrl home",
    "  ictrl text                  ictrl screenshot",
    "  ictrl launch com.apple.Preferences",
    "  ictrl open https://example.com",
    "  ictrl call METHOD '{json}'  any other iCTRL method",
    "  ictrl run steps.txt         play a file of these, one per line;",
    "                              wait 2 pauses, # starts a comment.",
    "                              iOS pauses a-Shell soon after",
    "                              another app comes to the front:",
    "                              a file that stops says how to",
    "                              carry on.",
    "",
    "READING PICTURES (needs no runner)",
    "  ictrl-ocr last              the newest picture in Documents",
    "  ictrl-ocr bill.pdf --total  just the total",
    "  ictrl-ocr last 3 --chat     who wrote what in chat screenshots",
    "  ictrl-ocr receipts FOLDER   a table of receipts (--xlsx NAME)",
    "  ictrl-ocr shortcut          how to make a one-tap Shortcut",
    "  ictrl-ocr features          all 212 things it does",
    "  ictrl-setup ocr             installs or updates it",
    "",
    "IF SOMETHING STOPS",
    "  ictrl-setup why reads siboot's log and says the cause.",
    "  Port refused or no connection: restart the iPhone, Wi-Fi on,",
    "  Loopback on, try again.",
    "  SideStore must be swiped away while siboot or this setup works:",
    "  with its EMProxy WireGuard server on it holds Loopback's port.",
    "",
    "ONLY FROM THE OFFICIAL PLACES",
    "  siboot: github.com/FrizzleM/siboot",
    "  SideInstaller: sideinstaller.net (never sideinstaller.com)",
    "  iCTRL and Minis: github.com/OpenMinis",
    "  Your Apple Account password goes only into siboot or SideStore.",
]

LOOPBACK_PORT = int(os.environ.get("ICTRL_LOOPBACK_PORT") or 51820)     # siboot/device/wireguard.py
RUNNER_OFFERED = os.path.join(WORK, "runner-offered")
RELEASE_CHECKED = os.path.join(WORK, "release-checked")
MINIS_SUMS = os.environ.get("ICTRL_MINIS_SUMS") or MINIS_BASE + "SHA256SUMS.txt"
OURS = ("ictrl", "ictrl-setup", "ictrl-finish", "ictrl-finish?status=ready", "ictrl-finish?status=failed", "ictrl-ocr")
READINGS = os.path.join(DOCS, "ictrl-ocr")      # what ictrl-ocr keeps


def show_help():
    for line in GUIDE:
        say(line)
    return 0


def fetch_text(url, limit=1 << 20, timeout=8):
    """A small page's text, or None. Never raises: these lookups are a courtesy."""
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "ictrl-setup/" + VERSION,
                                                       "Accept": "application/vnd.github+json, */*"})
        with urllib.request.urlopen(request, timeout=timeout, context=tls_context()) as r:
            return r.read(limit).decode("utf-8", "replace")
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
        return None


def stamp(path):
    try:
        os.makedirs(WORK, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("%d\n" % time.time())
    except OSError:
        pass


def stamped(path):
    """When `path` was stamped (seconds), or None."""
    try:
        with open(path, encoding="utf-8") as f:
            return int(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        return None


def days(seconds):
    n = int(abs(seconds) // 86400)
    return "today" if n == 0 else "1 day" if n == 1 else "%d days" % n


def version_key(tag):
    return tuple(int(x) for x in tag[1:].split("."))


def newest_release():
    """iCTRL's newest release tag, from its repository's own tag list; None
    if it can't be read."""
    text = fetch_text(TAGS_URL)
    if text is None:
        return None
    tags = set(re.findall(r"refs/tags/(%s)(?![\w.^-])" % TAG, text))
    return max(tags, key=version_key) if tags else None


def newer_release():
    """A release newer than the one in use, or None."""
    tag = newest_release()
    return tag if tag and version_key(tag) > version_key(RELEASE) else None


def release_notice():
    """One line when iCTRL has a newer runner. At most one lookup a day."""
    if OFFLINE:
        return
    last = stamped(RELEASE_CHECKED)
    if last is not None and 0 <= time.time() - last < 86400:
        return
    stamp(RELEASE_CHECKED)
    tag = newer_release()
    if tag:
        say("iCTRL %s is out (this uses %s). To move to it: ictrl-setup update-runner" % (tag, RELEASE))
    tag = newest_minis()
    if tag and tag_numbers(tag) > tag_numbers(MINIS_TAG):
        say("A newer Minis is out (%s). To get it, checked: ictrl-setup minis-latest" % tag)


def published_digest(tag):
    """The SHA-256 GitHub lists for the runner package of release `tag`, or None."""
    text = fetch_text(API_RELEASE + tag)
    try:
        assets = json.loads(text or "")["assets"]
        for asset in assets:
            if asset.get("name") == RUNNER_IPA:
                digest = str(asset.get("digest") or "")
                if re.fullmatch("sha256:[0-9a-f]{64}", digest):
                    return digest[7:]
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def has_client(path):
    try:
        with zipfile.ZipFile(path) as z:
            return CLIENT_IN_IPA in z.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


def update_runner():
    say("Looking for iCTRL's newest runner (now: %s)..." % RELEASE)
    tag = newest_release()
    if tag is None:
        say("GitHub's list of releases can't be read right now. Nothing changed.")
        return 1
    if version_key(tag) <= version_key(RELEASE):
        say("%s is the newest. Nothing to do." % RELEASE)
        return 0
    digest = published_digest(tag)
    if digest is None:
        say("%s is out, but GitHub gave no checksum for its runner package," % tag)
        say("so it can't be checked. Staying on %s. Nothing changed." % RELEASE)
        return 1
    free = free_mb()
    if free is not None and free < 50:
        say("Only %d MB are free. Free some space first. Nothing changed." % free)
        return 1
    fresh = os.path.join(WORK, "runner-new.ipa")
    if not download(DOWNLOADS + tag + "/" + RUNNER_IPA, fresh, "%s %s" % (RUNNER_IPA, tag), digest):
        say("Staying on %s. Nothing changed." % RELEASE)
        return 1
    if not has_client(fresh):
        os.remove(fresh)
        say("%s's package has no client inside where this setup expects it." % tag)
        say("Staying on %s. Nothing changed." % RELEASE)
        return 1
    try:
        os.replace(fresh, os.path.join(WORK, RUNNER_IPA))
        with open(FOLLOWED, "w", encoding="utf-8") as f:
            json.dump({"release": tag, "sha256": digest}, f)
        with zipfile.ZipFile(os.path.join(WORK, RUNNER_IPA)) as z, open(CLIENT, "wb") as out:
            out.write(z.read(CLIENT_IN_IPA))
    except (OSError, zipfile.BadZipFile) as e:
        # Half done is not done: forget the new release, and the tested
        # package comes back with the next ictrl-setup runner or go.
        for path in (FOLLOWED, fresh):
            try:
                os.remove(path)
            except OSError:
                pass
        say("The new package could not be put in place (%s)." % e)
        say("To put the tested one back, type: ictrl-setup runner")
        return 1
    say("The runner package is now %s, and its client is in place." % tag)
    say("Its checksum is the one GitHub lists for that release. This setup")
    say("was tested with %s only; to go back: ictrl-setup pinned-runner" % TESTED_RELEASE)
    say("Install it over the old one: SideStore opens now (Loopback on).")
    stamp(RUNNER_OFFERED)
    open_app("sidestore://install?url=" + DOWNLOADS + tag + "/" + RUNNER_IPA)
    return 0


def pinned_runner():
    if followed() is None:
        say("Already on the tested runner (%s)." % TESTED_RELEASE)
        return 0
    os.remove(FOLLOWED)
    say("Back to the tested runner, %s. It downloads on the next step:" % TESTED_RELEASE)
    say("  ictrl-setup runner")
    return 0


def runner_again():
    if not prepare():
        return 1
    say("SideStore opens now with the runner (%s). Loopback must be on." % RELEASE)
    say("If SideStore doesn't offer it: My Apps > + > On My iPhone >")
    say("%s > ictrl > %s." % (app_name(), RUNNER_IPA))
    stamp(RUNNER_OFFERED)
    open_app(SIDESTORE_URL)
    return 0


def minis_listed(name, digest):
    """Whether the Minis release's own checksum list still gives `digest` for
    `name`: "same", "differs", or "unknown" (the list can't be read)."""
    text = None if OFFLINE else fetch_text(MINIS_SUMS)
    if text is None:
        return "unknown"
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:
            return "same" if parts[0].lower() == digest else "differs"
    return "differs"


def minis_verified(which="minis"):
    name, digest = MINIS[which]
    try:
        os.makedirs(WORK, exist_ok=True)
    except OSError as e:
        say("Can't write in %s: %s" % (DOCS, e))
        return 1
    path = os.path.join(WORK, name)
    if not (os.path.isfile(path) and sha256(path) == digest):
        free = free_mb()
        if free is not None and free < 400:
            say("Only %d MB are free. Minis is %s to download and needs" % (free, MINIS_SIZE[which]))
            say("more than that again to install. Free some space first.")
            return 1
        if not download(MINIS_BASE + name, path, "%s (%s)" % (name, MINIS_SIZE[which]), digest):
            return 1
    say("%s is in Documents/ictrl and its SHA-256 is the recorded one:" % name)
    say("  " + digest)
    say("Install that exact file: SideStore > My Apps > + > On My iPhone >")
    say("%s > ictrl > %s. Loopback must be on." % (app_name(), name))
    say("Afterwards the file can go: it is %s." % MINIS_SIZE[which])
    stamp(MINIS_OFFERED)
    open_app("sidestore://")
    return 0


def tag_numbers(tag):
    """A Minis tag's numbers, for telling newer from older: version, then build."""
    return tuple(int(x) for x in re.findall(r"\d+", tag))


def newest_minis():
    """The Minis project's newest iOS release tag, from its repository's own
    tag list; None if it can't be read."""
    text = fetch_text(MINIS_TAGS)
    if text is None:
        return None
    tags = set(re.findall(r"refs/tags/(ios-v[\w.-]+)(?![\w.^-])", text))
    return max(tags, key=tag_numbers) if tags else None


def minis_latest(which="minis"):
    kind = "-group-jit.ipa" if which == "minis" else "-basic-jit.ipa"
    say("Looking for the newest Minis build...")
    tag = newest_minis()
    if tag is None:
        say("Its list of releases can't be read right now. Nothing changed.")
        return 1
    if tag_numbers(tag) <= tag_numbers(MINIS_TAG):
        say("%s is the newest." % MINIS_TAG)
        say("For that one: ictrl-setup minis-verified")
        return 0
    sums = fetch_text(MINIS_DOWNLOADS + tag + "/SHA256SUMS.txt") or ""
    listed = []
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) == 2 and re.fullmatch("[0-9a-fA-F]{64}", parts[0]):
            name = parts[1].lstrip("*")
            if name.endswith(kind) and re.fullmatch(r"[A-Za-z0-9][\w.-]*", name):
                listed.append((name, parts[0].lower()))
    if len(listed) != 1:
        say("%s is out, but its release lists no checksum for a %s" % (tag, kind[1:]))
        say("package, so it can't be checked. Nothing was downloaded.")
        return 1
    name, digest = listed[0]
    try:
        os.makedirs(WORK, exist_ok=True)
    except OSError as e:
        say("Can't write in %s: %s" % (DOCS, e))
        return 1
    path = os.path.join(WORK, name)
    if not (os.path.isfile(path) and sha256(path) == digest):
        free = free_mb()
        if free is not None and free < 400:
            say("Only %d MB are free. Minis needs about 130 MB to download and" % free)
            say("more than that again to install. Free some space first.")
            return 1
        if not download(MINIS_DOWNLOADS + tag + "/" + name, path, "%s (%s)" % (name, tag), digest):
            return 1
    say("%s is in Documents/ictrl. Its SHA-256 is the one its own" % name)
    say("release lists:")
    say("  " + digest)
    say("This setup's checks ran with %s only." % MINIS_TAG)
    say("Install that exact file: SideStore > My Apps > + > On My iPhone >")
    say("%s > ictrl > %s. Loopback must be on." % (app_name(), name))
    stamp(MINIS_OFFERED)
    open_app("sidestore://")
    return 0


MINIS_SEEN = os.path.join(WORK, "minis-id")


def note_minis(ids):
    """Keeps Minis's bundle id as this iPhone has it installed (SideStore adds
    the team to it), from the phone's own list of apps; forgets it when the
    list no longer has it."""
    mine = [i for i in ids if i == MINIS_ID or i.startswith(MINIS_ID + ".")]
    try:
        if mine:
            os.makedirs(WORK, exist_ok=True)
            with open(MINIS_SEEN, "w", encoding="utf-8") as f:
                f.write(mine[0] + "\n")
        elif os.path.exists(MINIS_SEEN):
            os.remove(MINIS_SEEN)
    except OSError:
        pass


def minis_id():
    try:
        with open(MINIS_SEEN, encoding="utf-8") as f:
            found = f.read().strip()
    except OSError:
        return None
    return found if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", found) and found.startswith(MINIS_ID) else None


def network(sb):
    """"wifi", "mobile" (mobile data without Wi-Fi), "none" or "unknown", by siboot's own check."""
    try:
        links = sb["netinfo"].links()
        if links.mobile_only:
            return "mobile"
        if getattr(links, "known", True) is False:
            return "unknown"
        return "wifi" if links.wifi else "none"
    except Exception:
        return "unknown"


def probe(sb):
    """Loopback and the pairing service, asked as siboot asks them: (Loopback
    carries traffic, the port the service answers on or None). Only the saved
    port and the usual one are tried: the install looks through the rest."""
    session, state = sb["session"], sb["state"]
    sb["held"].start()
    sb["main"].loopback(True)
    try:
        if not session.vpn_up():
            return False, None
        try:
            saved = int(state.read_text("device-port").strip())
        except ValueError:
            saved = None
        for port in (saved, FIRST_PORT):
            if port and session.knock(LOOPBACK_IP, port, 5) == session.ANSWERED:
                return True, port
        return True, None
    finally:
        sb["main"].loopback(False)
        sb["held"].stop()


def doctor():
    fixes = []

    def row(name, ok, text, *fix):
        say("%-2s %-15s %s" % ("ok" if ok else "?" if ok is None else "NO", name, text))
        if ok is False and fix:
            fixes.append(fix)

    row("a-Shell", True if IN_ASHELL else None, app_name() if IN_ASHELL else "this is not a-Shell")
    ios = ios_version()
    if ios:
        row("iOS", not too_old(), "%d.%d" % ios, "Update iOS: pairing on the phone needs iOS 27 or later.")
    free = free_mb()
    if free is not None:
        row("Free space", free >= 50, "%d MB" % free, "Free some space on the iPhone.")
    version = siboot_version()
    sb = load_siboot() if version else None
    if sb is None and not version:
        row("siboot", False, "not installed", "Tap Install / Continue: it installs siboot.")
    elif sb is None:
        row("siboot", False, "can't be used from here", "Open siboot once (type: siboot) so it updates itself.")
    else:
        row("siboot", True, version)
        net = network(sb)
        row("Network", {"wifi": True, "unknown": None}.get(net, False),
            {"wifi": "on Wi-Fi", "mobile": "mobile data without Wi-Fi", "none": "no Wi-Fi address",
             "unknown": "can't be read here"}[net], "Join Wi-Fi.")
        if port_held():
            row("Loopback's port", False, "%d is held by another app" % LOOPBACK_PORT,
                "Swipe SideStore away in the App Switcher (and", "SideInstaller, or a siboot left open in another window).")
            row("Loopback", None, "not tested while its port is held")
        else:
            row("Loopback's port", True, "%d is free" % LOOPBACK_PORT)
            try:
                carries, port = probe(sb)
            except Exception as e:      # siboot's internals moved
                row("Loopback", None, ("can't be asked: %s" % type(e).__name__)[:46])
            else:
                row("Loopback", carries, "carries traffic" if carries else "carries nothing",
                    "Turn Loopback on in WireGuard, then come back to", "%s and run this again." % app_name())
                if carries and port:
                    row("Pairing service", True, "answers on port %d" % port)
                elif carries:
                    row("Pairing service", None, "not on its usual port")
                    say("   The install looks through the other ports itself.")
                    say("   A restart of the iPhone puts it back on %d." % FIRST_PORT)
    working = False
    if runner_up():
        working = client("--host", RUNNER, "call", "device_info", quiet=True)
        row("Runner", True, "answering, " + ("paired" if working else "not paired yet"))
        if not working:
            say("   To pair: ictrl-setup finish")
    else:
        row("Runner", None, "not answering (not started yet?)")
    if IN_ASHELL:
        reads = ashell(["ocr", "--help"])
        row("Picture reading", True if reads else None, "a-Shell's ocr command is here" if reads else "needs a newer a-Shell")
    if not OFFLINE:
        online = fetch_text(TAGS_URL, timeout=6) is not None
        row("GitHub", online, "reachable" if online else "can't be reached", "Check the internet connection.")
    say()
    if fixes:
        say("First thing to fix:")
        for line in fixes[0]:
            say("  " + line)
        return 1
    if working:
        say("The runner answers and is paired: nothing to fix.")
        return 0
    say("Nothing here stands in the way.")
    say("Tap Install / Continue (or type: ictrl-setup go).")
    return 0


KEY = os.path.join(WORK, ".ictrl", "token.json")
KEY_BACKUP = os.path.join(DOCS, "ictrl-key-backup.json")


def read_key(path):
    """A pairing-key file's bytes if it holds keys, else None."""
    try:
        with open(path, "rb") as f:
            data = f.read(1 << 20)
        keys = json.loads(data.decode("utf-8"))
        return data if isinstance(keys, dict) and keys else None
    except (OSError, ValueError):
        return None


def write_private(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(path, 0o600)


def backup_key():
    data = read_key(KEY)
    if data is None:
        say("There is no pairing key yet. Pair first: ictrl-setup finish")
        return 1
    try:
        write_private(KEY_BACKUP, data)
    except OSError as e:
        say("The copy could not be written: %s" % (e.strerror or e))
        return 1
    say("The pairing key is copied to Documents/ictrl-key-backup.json.")
    say("Whoever holds that file can drive this iPhone through iCTRL while")
    say("the runner is up: keep it out of shared folders. A reset leaves it.")
    say("To put it back: ictrl-setup restore-key")
    say("(Pairing again instead means allowing one notification.)")
    return 0


def restore_key():
    data = read_key(KEY_BACKUP)
    if data is None:
        say("There is no copy of the key at Documents/ictrl-key-backup.json.")
        say("To make one: ictrl-setup backup-key. To pair afresh: ictrl-setup finish")
        return 1
    try:
        os.makedirs(os.path.dirname(KEY), exist_ok=True)
        write_private(KEY, data)
    except OSError as e:
        say("The key could not be put back: %s" % (e.strerror or e))
        return 1
    say("The pairing key is back in place.")
    if runner_up():
        if not os.path.isfile(CLIENT) and not prepare():
            return 1
        if client("--host", RUNNER, "call", "device_info", quiet=True):
            say("The runner accepts it.")
        else:
            say("The runner does not accept it: it was reinstalled or the pairing")
            say("was removed since. To pair again: ictrl-setup finish")
            return 1
    return 0


def port_held():
    """Whether another app holds Loopback's port, bound as siboot binds it."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(("127.0.0.1", LOOPBACK_PORT))
    except OSError as e:
        return e.errno == errno.EADDRINUSE
    finally:
        s.close()
    return False


def port_free(patience=6.0):
    """True once Loopback's port is free; False if it is still held after `patience` s."""
    end = time.time() + patience
    while port_held():
        if time.time() >= end:
            return False
        time.sleep(0.5)
    return True


def mobile_only(sb):
    """True when siboot's own network check says mobile data without Wi-Fi."""
    try:
        return bool(sb["netinfo"].links().mobile_only)
    except Exception:       # a siboot without that check, or not an iPhone: not known
        return False


def installed_apps():
    """siboot's own record of the apps it installed: a list of dicts."""
    try:
        with open(os.path.join(SIBOOT_HOME, "installed.json"), encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return []
    return [d for d in raw if isinstance(d, dict)] if isinstance(raw, list) else []


def siboot_version():
    build = siboot_build()
    if not build:
        return ""
    try:
        with zipfile.ZipFile(build) as z:
            found = re.search(r'^VERSION = "([^"]+)"', z.read("siboot/__init__.py").decode("utf-8", "replace"), re.M)
        return found.group(1) if found else "?"
    except (OSError, KeyError, zipfile.BadZipFile):
        return "?"


def runs_out(when, now):
    left = when - now
    return "ran out %s ago" % days(left) if left < 0 else "runs out " + (
        "today" if left < 86400 else "in " + days(left))


def status_lines(now=None):
    now = time.time() if now is None else now
    lines = ["ictrl-setup %s, runner package %s%s" % (
        VERSION, RELEASE, "" if RELEASE == TESTED_RELEASE else " (newer than the tested %s)" % TESTED_RELEASE)]
    ios = ios_version()
    if ios:
        lines.append("iPhone      iOS %d.%d%s" % (ios + (" (27 or later is needed)" if too_old() else "",)))
    version = siboot_version()
    lines.append("siboot      " + ("%s installed" % version if version else "not installed"))
    store = [a for a in installed_apps() if "sidestore" in ("%s %s" % (a.get("name"), a.get("bundle_id"))).lower()]
    if store:
        expires = store[0].get("expires")
        lines.append("SideStore   installed by siboot" + (
            ", certificate " + runs_out(expires, now) if isinstance(expires, (int, float)) and expires > 0 else ""))
        if isinstance(expires, (int, float)) and 0 < expires - now < 2 * 86400:
            lines.append("            refresh it now: siboot refresh")
    elif sidestore_recorded():
        lines.append("SideStore   installed (you said so); its dates are in SideStore")
    else:
        lines.append("SideStore   not installed yet")
    up = runner_up()
    if up:
        paired = client("--host", RUNNER, "call", "device_info", quiet=True)
        lines.append("Runner      answering on %s, %s" % (RUNNER, "paired with a-Shell" if paired else "not paired yet"))
        lines.append("Disk image  mounted (the runner could not run without it)")
    else:
        lines.append("Runner      not answering on %s" % RUNNER)
        lines.append("Disk image  not known until the next ictrl-setup go")
    offered = stamped(RUNNER_OFFERED)
    if offered is not None:
        lines.append("            handed to SideStore %s; its 7-day certificate" % (
            "today" if now - offered < 86400 else days(now - offered) + " ago"))
        lines.append("            %s unless SideStore refreshed it since" % runs_out(offered + 7 * 86400, now))
    minis_at = stamped(MINIS_OFFERED)
    if minis_at is not None:
        lines.append("Minis       handed to SideStore %s" % (
            "today" if now - minis_at < 86400 else days(now - minis_at) + " ago"))
        lines.append("            the real dates: SideStore > My Apps")
    else:
        lines.append("Minis       not handed to SideStore yet")
    if minis_id():
        lines.append("            on this iPhone as " + minis_id())
    lines.append("Pictures    " + ("ictrl-ocr is installed" if ocr_installed() else
                                   "another ictrl-ocr is installed; for the checked one: ictrl-setup ocr" if os.path.isfile(OCR) else
                                   "ictrl-ocr is not installed: ictrl-setup ocr"))
    lines.append("Loopback    port %d %s" % (LOOPBACK_PORT, "held by another app (SideStore open?)"
                                             if port_held() else "free for siboot"))
    free = free_mb()
    if free is not None:
        lines.append("Free space  %d MB" % free)
    lines.append("Next        " + ("nothing: it is running" + ("" if minis_at else "; Minis: ictrl-setup minis")
                                   if up else "tap Install / Continue (or: ictrl-setup go)"))
    return lines


def status():
    for line in status_lines():
        say(line)
    release_notice()
    return 0


def next_tap():
    """What `go` would do now, found without changing anything: (a name for
    it, the lines that say it)."""
    package = os.path.join(WORK, RUNNER_IPA)
    if not (os.path.isfile(package) and sha256(package) == RUNNER_SHA256):
        free = free_mb()
        if free is not None and free < 50:
            return "space", ["It would stop: only %d MB are free." % free]
        first = ["First: download the iCTRL runner (about 2 MB) and check it."]
    else:
        first = []
    if runner_up():
        if not client("--host", RUNNER, "call", "device_info", quiet=True):
            return "pair", first + ["Pair a-Shell with the runner: a notification to allow.",
                                    "Then make a test call."]
        if os.path.exists(MINIS_OFFERED):
            return "test", first + ["Make a test call. Everything is installed."]
        return "minis", first + ["Make a test call, then open SideStore with Minis."]
    if too_old() and not sidestore_recorded():
        return "ios", first + ["Stop: this iPhone runs iOS %s, and iOS 27 is needed." % too_old()]
    if not siboot_build():
        return "siboot", first + ["Install siboot from its author's script.",
                                  "(ictrl-setup go alone would only show the line for it.)"]
    sb = load_siboot()
    if sb is not None and mobile_only(sb):
        return "wifi", first + ["Stop: mobile data without Wi-Fi. Join Wi-Fi first."]
    if not sidestore_recorded():
        stopped = new_stop()
        if stopped and sb is not None and not searches_alone(sb["session"]) and stopped[1].startswith(LINK_STOPS):
            return "search", first + ["Update siboot if there is a newer one, look for the",
                                      "iPhone's pairing service, then open siboot."]
        if stopped:
            return "explain", first + ["Update siboot if there is a newer one, then say why it",
                                       "stopped last time and what to do. siboot opens on the",
                                       "tap after that."]
        return "siboot-opens", first + ["Update siboot if there is a newer one, open it and start",
                                        "the SideStore install. You: Loopback, pairing code,",
                                        "Apple Account sign-in, trust."]
    if port_held():
        return "port", first + ["Stop: another app holds Loopback's port. Swipe SideStore",
                                "away in the App Switcher first."]
    return "mount", first + ["Mount the developer disk image (Loopback must be on).",
                             "Then start the runner; or, if it isn't on this iPhone yet,",
                             "open SideStore with it to install."]


def preview():
    _, lines = next_tap()
    say("The next tap of Install / Continue would:")
    for line in lines:
        say("  " + line)
    say("Nothing was changed. To do it: ictrl-setup go")
    return 0


def show_log():
    lines = log_lines(80)
    if not lines:
        say("The setup has no log yet: it starts with the next tap.")
        return 1
    for line in lines:
        print(line, flush=True)
    return 0


def scrub(text):
    """Log lines without e-mail addresses or long digit runs (an Apple Account
    name or a phone number has no business on a clipboard)."""
    text = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "<email>", text)
    text = re.sub(r"(?<![\w.])\+?\d{9,}(?![\w.])", "<number>", text)
    return re.sub(r"(?<![\w.-])\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}(?![\w-])", "<number>", text)


def report():
    lines = ["ictrl-setup report, %s" % time.strftime("%Y-%m-%d %H:%M")] + status_lines()
    attempt, message = last_stop(read_log())
    if attempt is not None:
        lines += ["", "siboot's last stop: " + message]
        kept = [text for _, text, _raw in attempt if text.startswith(WHY_KEEP) or text.startswith("install: ")]
        lines += ["  " + text for text in kept[-60:]]
    else:
        lines += ["", "siboot's log shows no stopped install."]
    own = log_lines(60)
    if own:
        lines += ["", "What the setup said last:"] + ["  " + x for x in own if x.strip()]
    text = scrub("\n".join(lines)) + "\n"
    for line in text.splitlines():
        say(line)
    say()
    if ashell(["pbcopy"], data=text.encode()):
        say("That is on the clipboard: paste it where you are getting help.")
    else:
        say("Copy the lines above to share them.")
    say("It holds no password and no key; e-mail addresses and long numbers")
    say("are blanked.")
    return 0


def jit(app=None):
    sb = load_siboot()
    if sb is None or not hasattr(sb["main"], "open_jit"):
        say("This needs siboot 2.4.0 or later (its openjit command). Open siboot")
        say("once so it updates itself, then try again.")
        return 1
    if app is None:
        app = minis_id()
        if app is None:
            say("Looking for Minis among this iPhone's apps (Loopback must be on):")
            try:
                error, _ = mount_and_look(sb)
            except Exception as e:      # siboot's internals moved
                error = "%s: %s" % (type(e).__name__, e)
            app = minis_id()
            if app is None:
                say(("The list could not be read: " + error) if error else "Minis is not installed on this iPhone.")
                say("For another app: ictrl-setup jit BUNDLE-ID")
                return 1
            time.sleep(2)   # siboot's Loopback server lets go of its port
    elif not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", app):
        say("Usage: ictrl-setup jit [BUNDLE-ID]")
        say("With no id it opens Minis. A bundle id has letters, digits, dots")
        say("and hyphens only.")
        return 2
    say("siboot opens %s with JIT now (Loopback on, SideStore swiped away)." % app)
    command = os.path.join(BIN, "siboot")
    kept = sys.argv
    sys.argv = [command, "openjit", app]
    try:
        runpy.run_path(command, run_name="__main__")
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 0 if e.code is None else 1
    finally:
        sys.argv = kept
    return 0


def reset(confirm=None):
    here = [name for name in OURS if os.path.isfile(os.path.join(BIN, name))]
    if confirm != "yes":
        say("A reset removes what this setup put in a-Shell:")
        say("  Documents/ictrl (the runner package, the client, its pairing")
        say("  key, a downloaded Minis, this setup's notes)")
        say("  the commands: " + (", ".join(here) or "none are installed"))
        if os.path.isdir(READINGS):
            say("  Documents/ictrl-ocr (the text ictrl-ocr has read so far)")
        say("It does not touch siboot, SideStore, the runner app, Minis or")
        say("WireGuard: delete those from the Home Screen like any app.")
        say("siboot's own files are Documents/.siboot and Documents/bin/siboot.")
        if os.path.isfile(KEY_BACKUP):
            say("Your copy of the pairing key, Documents/ictrl-key-backup.json,")
            say("stays too: delete it in Files if you no longer want it.")
        say("To do it, type: ictrl-setup reset yes")
        return 0
    for name in here:
        os.remove(os.path.join(BIN, name))
    shutil.rmtree(WORK, ignore_errors=True)
    shutil.rmtree(READINGS, ignore_errors=True)
    say("Removed. To install again, tap the page's button.")
    if os.path.isfile(KEY_BACKUP):
        say("Documents/ictrl-key-backup.json was left where it is.")
    return 0


def have_sidestore():
    os.makedirs(WORK, exist_ok=True)
    with open(os.path.join(WORK, "have-sidestore"), "w", encoding="utf-8") as f:
        f.write("yes\n")
    say("Noted: SideStore is installed. Tap Install again (or type: ictrl-setup go).")
    return 0


def main(argv):
    commands = {"go": go, "finish": finish, "check": check, "why": why,
                "minis": minis, "minis-basic": lambda: minis("minis-basic"),
                "have-sidestore": have_sidestore, "status": status, "report": report, "help": show_help,
                "runner": runner_again, "update-runner": update_runner, "pinned-runner": pinned_runner,
                "minis-verified": minis_verified, "jit": jit, "reset": reset, "doctor": doctor,
                "minis-latest": minis_latest, "backup-key": backup_key, "restore-key": restore_key,
                "preview": preview, "log": show_log, "ocr": ocr}
    # the few that take one more word
    takes = {"jit": None, "reset": ("yes",), "minis-verified": ("basic",), "minis-latest": ("basic",)}
    name = argv[0] if argv else "go"
    extra = argv[1:]
    if name not in commands or len(extra) > (1 if name in takes else 0) or (
            extra and takes[name] is not None and extra[0] not in takes[name]):
        say(__doc__)
        return 2
    if name not in ("status", "why", "report", "help", "log", "preview", "reset"):      # these only look, or remove the log
        trim_log()
        logging["on"] = True
        logged("== %s  ictrl-setup %s, %s%s" % (time.strftime("%Y-%m-%d %H:%M:%S"), VERSION, name, "".join(" " + x for x in extra)))
    try:
        if name in ("minis-verified", "minis-latest") and extra:
            return commands[name]("minis-basic")
        return commands[name](*extra)
    except KeyboardInterrupt:
        say()
        say("Stopped. " + AGAIN)
        return 130
    except Exception as e:  # never a Python traceback on the phone: one line, and what to do
        say()
        say("The setup hit an error it didn't expect:")
        say("  %s: %s" % (type(e).__name__, " ".join(str(e).split())[:200]))
        say("To see where things stand, type: ictrl-setup status")
        say(AGAIN)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
