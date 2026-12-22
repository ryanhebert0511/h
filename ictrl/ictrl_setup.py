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

import hashlib
import json
import os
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

VERSION = "2.12"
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
SIBOOT_HOME = os.environ.get("SIBOOT_HOME") or os.path.join(DOCS, ".siboot")
AGAIN = "Then tap Install again (or type: ictrl-setup go)."
# Written once the last step has opened SideStore with Minis, so it opens once.
MINIS_OFFERED = os.path.join(WORK, "minis-offered")

CLIENT_WRAPPER = '''#!/usr/bin/env python3
"""ictrl: the iCTRL client that ships inside the runner package, run so that
its keys land in Documents (a-Shell cannot write in its home folder)."""
import os, runpy, sys
work = %r
home = os.environ.get("HOME")
os.environ["HOME"] = work
sys.argv = [os.path.join(work, "ictrl_rpc.py")] + sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    # a-Shell runs every command in one process: put HOME back.
    if home is None:
        os.environ.pop("HOME", None)
    else:
        os.environ["HOME"] = home
'''

SETUP_WRAPPER = '''#!/usr/bin/env python3
"""%s: runs ictrl_setup.py%s."""
import runpy, sys
sys.argv = [%r] + %s
runpy.run_path(sys.argv[0], run_name="__main__")
'''


def say(text=""):
    print(text, flush=True)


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

def fetch_runner():
    """The runner package in Documents/ictrl, checked; False if it can't be had."""
    path = os.path.join(WORK, RUNNER_IPA)
    if os.path.isfile(path) and sha256(path) == RUNNER_SHA256:
        return True
    part = path + ".part"
    say("Downloading %s..." % RUNNER_IPA)
    try:
        with urllib.request.urlopen(BASE + RUNNER_IPA, timeout=60, context=tls_context()) as r, \
                open(part, "wb") as f:
            shutil.copyfileobj(r, f)
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
        say("The download failed (%s)." % (" ".join(str(e).split()) or type(e).__name__))
        try:
            os.remove(part)             # a cut-off download is not kept
        except OSError:
            pass
        return False
    got = sha256(part)
    if got != RUNNER_SHA256:
        os.remove(part)
        say("CHECKSUM MISMATCH: the file was deleted.")
        say("  expected %s" % RUNNER_SHA256)
        say("  got      %s" % got)
        return False
    os.replace(part, path)
    say("%s: checksum OK." % RUNNER_IPA)
    return True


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
    write_command("ictrl", CLIENT_WRAPPER % WORK)
    write_command("ictrl-setup", SETUP_WRAPPER % ("ictrl-setup", "", me, "sys.argv[1:]"))
    # What the runner's callback makes a-Shell run, status and all.
    for status in ("ready", "failed"):
        name = "ictrl-finish?status=" + status
        write_command(name, SETUP_WRAPPER % (name, " finish", me, repr(["finish"])))
    write_command("ictrl-finish", SETUP_WRAPPER % ("ictrl-finish", " finish", me, repr(["finish"])))


def prepare():
    try:
        os.makedirs(WORK, exist_ok=True)
    except OSError as e:
        say("Can't write in %s: %s" % (DOCS, e))
        return False
    if not fetch_runner():
        say("Check the connection. " + AGAIN)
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
    if len(parts) != 2 or len(key) != 32 or not key.isalnum():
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
    # Settings > Quit siboot does, so the setup carries on by itself.
    finished = False
    while not stop.wait(1):
        run = (siboot_api("api/state", timeout=3) or {}).get("run")
        if not isinstance(run, dict) or run.get("running"):
            continue
        if run.get("done") and run.get("build") == "sidestore":
            finished = True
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
    return {"app": app, "held": held, "main": main, "sources": sources, "jit": jit, "services": services,
            "state": state, "update": update, "session": session}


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
    say("iOS pauses a-Shell a few seconds after another app comes to the")
    say("front, so a script run from here can stall mid-task.")
    say()
    if os.path.exists(MINIS_OFFERED):
        say("Minis was opened in SideStore earlier. If SideStore couldn't")
        say("install it, or it won't open, use the smaller package:")
        say("  ictrl-setup minis-basic")
        return 0
    try:
        os.makedirs(WORK, exist_ok=True)
        with open(MINIS_OFFERED, "w", encoding="utf-8") as f:
            f.write("%d\n" % time.time())
    except OSError:
        pass
    say("STEP 4 of 4: Minis, the AI that drives the phone.")
    say("(Didn't open? Type: ictrl-setup minis)")
    return minis("minis")


def minis(which="minis"):
    name, digest = MINIS[which]
    say("Minis is the OpenMinis project's on-phone AI agent, tuned for")
    say("iCTRL. SideStore opens now with %s (%s)." % (name, MINIS_SIZE[which]))
    say("SHA-256 on its release page: %s" % digest)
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
              "The device's pairing service moved")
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
    elif message.startswith("The device's pairing service doesn't answer"):
        out += ["siboot looked on every port: the iPhone's pairing",
                "service isn't running. Fix, in this order:"] + restart
    elif message.startswith("The device stopped answering"):
        out += ["The link to the iPhone went quiet. WireGuard: turn",
                "Loopback off and on. Then Install again and stay in",
                "%s while it runs." % app_name()]
    elif message.startswith("The device's pairing service moved"):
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


def explain_new_stop():
    """Before siboot opens again: when its last install stopped and that stop
    hasn't been explained yet, explains it. True if it did."""
    attempt, message = last_stop(read_log())
    if attempt is None:
        return False
    mark = attempt[-1][2]
    try:
        with open(WHY_SHOWN, encoding="utf-8") as f:
            if f.read().strip() == mark.strip():
                return False
    except OSError:
        pass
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
        say("When it says SideStore is installed, close that message: siboot")
        say("quits by itself and this carries on.")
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
        open_app(SIDESTORE_URL)
        return 0

    say("Starting the runner. The first time it asks for your passcode,")
    say("notifications and Local Network: allow all three. It brings you")
    say("back here by itself; if it doesn't, come back and type:")
    say("  ictrl-setup finish")
    open_app(START_URL)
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
                "have-sidestore": have_sidestore}
    name = argv[0] if argv else "go"
    if name not in commands or len(argv) > 1:
        say(__doc__)
        return 2
    try:
        return commands[name]()
    except KeyboardInterrupt:
        say()
        say("Stopped. " + AGAIN)
        return 130
    except Exception as e:  # never a Python traceback on the phone: one line, and what to do
        say()
        say("The setup hit an error it didn't expect:")
        say("  %s: %s" % (type(e).__name__, " ".join(str(e).split())[:200]))
        say("Nothing was changed by that. " + AGAIN)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
