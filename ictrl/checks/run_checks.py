#!/usr/bin/env python3
"""Every check on the installer's three files, in one run. Exit status is the
number of failures. Nothing here runs third-party code: upstream projects
are read as text (their checked-out sources), and the setup is exercised
against stand-ins written for the purpose.

    python3 run_checks.py            all checks
    python3 run_checks.py --offline  skip the ones that need the network
    ICTRL_ONLY="status|reset" python3 run_checks.py --offline    only those
"""

import ast
import hashlib
import html.parser
import json
import os
import plistlib
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
# Published, this file is ictrl/checks/run_checks.py and checks the ictrl folder it sits in.
SITE = os.environ.get("ICTRL_SITE") or (
    os.path.dirname(HERE) if os.path.basename(os.path.dirname(HERE)) == "ictrl" and os.path.basename(HERE) == "checks"
    else "/home/claude/work/site/ictrl")
SH = os.path.join(SITE, "install.sh")
PY = os.path.join(SITE, "ictrl_setup.py")
PAGE = os.path.join(SITE, "index.html")
UP = os.environ.get("ICTRL_UPSTREAM") or "/home/claude/dl"
SIBOOT = UP + "/siboot_src/repo/ashell"
SIBOOT_230 = "899a486"      # siboot 2.3.0, whose logs are already on phones
SIBOOT_240 = "8ca90ee"      # siboot 2.4.0, the one before the three-part "running" file


def siboot_at(rev, path):
    """A file of siboot's source at `rev`, `path` from its ashell folder."""
    return subprocess.run(["git", "-C", SIBOOT, "show", "%s:ashell/%s" % (rev, path)],
                          capture_output=True, text=True, check=True).stdout
ASHELL = UP + "/ashell_src/repo"
IOS_SYSTEM = UP + "/ashell_src/ios_system/ios_system.m"
ICTRL = UP + "/ictrl_src/repo"
SIDESTORE = UP + "/sidestore_src"
IPA = UP + "/ictrl/iCTRLUITests-Runner.ipa"
RAW = "https://raw.githubusercontent.com/ryanhebert0511/h/main/ictrl/"
OFFLINE = "--offline" in sys.argv

results = []


ONLY = os.environ.get("ICTRL_ONLY", "")     # run just the checks whose name has one of these |-separated words


def check(name):
    def wrap(fn):
        if ONLY and not any(word in name for word in ONLY.split("|")):
            return fn
        try:
            fn()
            results.append((True, name, ""))
        except Exception as e:  # a failed check, reported by name
            at = e.__traceback__
            while at.tb_next and at.tb_next.tb_frame.f_code.co_filename == __file__:
                at = at.tb_next
            results.append((False, name, "line %d, %s: %s" % (at.tb_lineno, type(e).__name__, str(e)[:400])))
        return fn
    return wrap


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def run(args, env=None, data=None, timeout=120):
    full = dict(os.environ)
    full.update(env or {})
    return subprocess.run(args, env=full, input=data, capture_output=True, text=True, timeout=timeout)


def setup_module():
    """ictrl_setup.py's constants, read without running its main."""
    return runpy.run_path(PY, run_name="ictrl_setup_checks")


# ------------------------------------------------------------------ static

@check("install.sh: dash accepts the syntax")
def _():
    r = run(["dash", "-n", SH])
    assert r.returncode == 0, r.stderr


@check("install.sh: shellcheck (dash) is clean")
def _():
    # SC1090/SC1091: the sourced file is a download. SC2034: SIBOOT_NO_START is read by it.
    r = run(["shellcheck", "-s", "dash", "-e", "SC1090,SC1091,SC2034", SH])
    assert r.returncode == 0, r.stdout


@check("install.sh: nothing a-Shell's in-app dash can't do (exit, cd, pipes, heredocs, python3 -c)")
def _():
    for n, line in enumerate(read(SH).splitlines(), 1):
        code = line.split("#", 1)[0] if not line.lstrip().startswith("#") else ""
        code = re.sub(r'"[^"]*"', '""', code)
        assert not re.search(r"(^|[;&\s])exit(\s|$)", code), "exit on line %d" % n
        assert not re.search(r"(^|[;&\s])cd\s", code), "cd on line %d" % n
        assert "|" not in code.replace("||", ""), "pipe on line %d" % n
        assert "<<" not in code, "heredoc on line %d" % n
        assert "python3 -c" not in code, "python3 -c on line %d" % n


@check("install.sh: its variables can't collide with the script it sources")
def _():
    mine = set(re.findall(r"^\s*([A-Za-z_][A-Za-z0-9_]*)=", read(SH), re.M)) - {"SIBOOT_NO_START"}
    assert all(v.startswith(("ICTRL_", "ictrl_")) for v in mine), mine
    theirs = set(re.findall(r"^\s*([A-Za-z_][A-Za-z0-9_]*)=", read(SIBOOT + "/install.sh"), re.M))
    assert not (mine & theirs), mine & theirs


@check("ictrl_setup.py: compiles, and pyflakes finds nothing")
def _():
    compile(read(PY), PY, "exec")
    r = run([sys.executable, "-m", "pyflakes", PY])
    assert r.returncode == 0 and not r.stdout.strip(), r.stdout + r.stderr


@check("ictrl_setup.py: parses as Python 3.9, standard library only, never reads typed input")
def _():
    tree = ast.parse(read(PY), feature_version=(3, 9))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id != "input", "input() on line %d" % node.lineno
    outside = names - set(sys.stdlib_module_names) - {"siboot", "certifi"}
    assert not outside, outside


@check("ictrl_setup.py: every place that sets HOME puts it back")
def _():
    src = read(PY)
    assert src.count('os.environ["HOME"] = work') == 1 and src.count('os.environ["HOME"] = WORK') == 1
    assert src.count('os.environ["HOME"] = home') == 2 and src.count('os.environ.pop("HOME", None)') == 2
    assert "os.environ.setdefault" not in src


class Page(html.parser.HTMLParser):
    VOID = {"meta", "br", "img", "input", "link", "hr"}

    def __init__(self):
        super().__init__()
        self.stack, self.ids, self.script, self.in_script = [], [], [], False

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if "id" in d:
            self.ids.append(d["id"])
        if tag not in self.VOID:
            self.stack.append(tag)
        self.in_script = tag == "script"

    def handle_endtag(self, tag):
        assert self.stack and self.stack[-1] == tag, "unbalanced </%s>" % tag
        self.stack.pop()
        self.in_script = False

    def handle_data(self, data):
        if self.in_script:
            self.script.append(data)


START = os.path.join(SITE, "start.html")
ICON = os.path.join(SITE, "apple-touch-icon.png")


def page(path=PAGE):
    p = Page()
    p.feed(read(path))
    assert not p.stack, p.stack
    return p


def page_commands(js):
    """The ictrl-setup commands a page's script turns into ashell: links."""
    names = set(re.findall(r'encodeURIComponent\("ictrl-setup ([a-z-]+)"\)', js))
    loop = re.search(r'for \(const name of \[([^\]]+)\]\) \{\s*document.getElementById\(name\).href = '
                     r'"ashell:" \+ encodeURIComponent\("ictrl-setup " \+ name\);', js)
    return names | (set(re.findall(r'"([a-z-]+)"', loop.group(1))) if loop else set())


@check("index.html: balanced markup, unique ids, every id the script uses exists")
def _():
    p = page()
    assert len(p.ids) == len(set(p.ids)), p.ids
    js = "".join(p.script)
    used = set(re.findall(r'getElementById\("([^"]+)"\)', js)) | page_commands(js)
    assert {"go", "line", "copy", "status", "minis-verified"} <= used and used <= set(p.ids), used - set(p.ids)


@check("index.html: the script is valid JavaScript")
def _():
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write("".join(page().script))
    try:
        r = run(["node", "--check", f.name])
        assert r.returncode == 0, r.stderr
    finally:
        os.remove(f.name)


@check("index.html: its links decode to the exact commands and addresses the setup uses")
def _():
    js = "".join(page().script)
    m = setup_module()
    line = re.search(r'const line = "([^"]+)"', js).group(1)
    assert line == "curl -fsSL %sinstall.sh | sh" % RAW, line
    assert line in read(SH), "the page's line isn't the one install.sh documents"
    assert urllib.parse.unquote(urllib.parse.quote(line, safe="")) == line
    assert "Setup %s for iCTRL %s." % (m["VERSION"], m["RELEASE"]) in read(PAGE), "the page names another version"
    table = re.search(r"commands = \{(.*?)\}", read(PY), re.S).group(1)
    have = set(re.findall(r'"([a-z-]+)":', table))
    asked = page_commands(js)
    assert asked == {"finish", "check", "status", "doctor", "runner", "report", "help", "minis", "minis-basic",
                     "minis-verified", "minis-latest", "preview"}, asked
    assert asked <= have, asked - have
    # Minis goes through the setup, so its checksum check is never skipped: the page itself hands SideStore nothing.
    assert "sidestore://" not in read(PAGE) and "sideinstaller.com" not in read(PAGE)
    # every command the page prints is one the setup or the ictrl command has
    text = read(PAGE)
    for name in set(re.findall(r"<code>ictrl-setup ([a-z-]+)", text)):
        assert name in have, name
    wrapper = m["CLIENT_WRAPPER"]
    for verb in set(re.findall(r"<code>ictrl ([a-z]+)", text)):
        assert verb == "call" or 'verb == "%s"' % verb in wrapper or (verb == "run" and 'typed[:1] == ["run"]' in wrapper), verb
    assert '<a class="alt" href="minis://">Open Minis</a>' in text and m["MINIS_ID"] in text
    assert len(re.findall(r'<span class="say">[^<]{20,}</span><button class="cp" type="button">Copy</button>', text)) == 6
    assert "They have not been run on an iPhone" in text and "have run only against stand-ins, not on an iPhone" in text


@check("start.html: a Home Screen page whose two buttons run the setup's own commands, with its icon in place")
def _():
    p = page(START)
    js = "".join(p.script)
    assert len(p.ids) == len(set(p.ids)) and set(re.findall(r'getElementById\("([^"]+)"\)', js)) == {"start", "status"} <= set(p.ids)
    assert page_commands(js) == {"go", "status"}, page_commands(js)
    text = read(START)
    assert '<link rel="apple-touch-icon" href="apple-touch-icon.png">' in text and '<a class="alt" href="./">' in text
    assert "apple-mobile-web-app-capable" not in text and "Turn Loopback on in WireGuard" in text
    assert '<a href="start.html">' in read(PAGE)
    data = open(ICON, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR", "not a PNG"
    assert int.from_bytes(data[16:20], "big") == 180 and int.from_bytes(data[20:24], "big") == 180
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(js)
    try:
        assert run(["node", "--check", f.name]).returncode == 0
    finally:
        os.remove(f.name)
    try:
        import html5lib
    except ImportError:
        return
    html5lib.HTMLParser(strict=True).parse(text)


# --------------------------------------------- contracts with the upstreams

@check("siboot: the engine calls the setup makes exist with the shapes it uses")
def _():
    def funcs(path, cls=None):
        tree = ast.parse(read(path))
        body = tree.body
        if cls:
            body = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls).body
        return {n.name: [a.arg for a in n.args.args] for n in body if isinstance(n, ast.FunctionDef)}

    app = funcs(SIBOOT + "/siboot/app.py", "App")
    assert app["spawn_task"][1:4] == ["tool", "title", "job"], app["spawn_task"]
    tree = ast.parse(read(SIBOOT + "/siboot/app.py"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "App")
    spawn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "spawn_task")
    assert len(spawn.args.args) - len(spawn.args.defaults) == 4, "spawn_task needs more than tool, title, job"
    init = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "__init__")
    assert len(init.args.args) - len(init.args.defaults) == 1, "App() needs arguments"
    assert len(app["answer"]) == 3, app["answer"]
    for name, n in (("device_for_tool", 1), ("drop_session", 1), ("snapshot", 1), ("status", 2)):
        assert len(app[name]) == n, (name, app[name])
    src = read(SIBOOT + "/siboot/app.py")
    assert "self.headless" in src and '"task"' in src and '"question"' in src
    for key in ('"running"', '"error"', '"result"', '"status"'):
        assert key in src, key
    assert len(funcs(SIBOOT + "/siboot/main.py")["loopback"]) == 1
    held = funcs(SIBOOT + "/siboot/held.py")
    assert held["start"] == [] and held["stop"] == []
    assert funcs(SIBOOT + "/siboot/sources.py")["client"] == []
    assert funcs(SIBOOT + "/siboot/device/jit.py")["ensure_ddi"][:3] == ["session", "client", "progress"]
    assert "def ensure_ddi(session, client, progress, size=0):" in read(SIBOOT + "/siboot/device/jit.py")
    assert len(funcs(SIBOOT + "/siboot/device/services.py")["installed_apps"]) == 1
    assert "CFBundleIdentifier" in read(SIBOOT + "/siboot/device/services.py")


@check("siboot: the setup's pageless mount follows siboot's own pageless routine, call for call")
def _():
    src = read(SIBOOT + "/siboot/main.py")
    if "def run_here(" in src:      # 2.4.0 and later: shared by refresh, JIT and openjit
        theirs = src[src.index("def run_here("):src.index("def refresh_here")]
    else:
        theirs = src[src.index("def refresh_here"):src.index("def refresh_typed")]
    for step in ("held.start()", "loopback(True)", "app = app_mod.App()", "app.headless = True", "app.spawn_task(",
                 'app.answer(q.get("id"), None)', 'q.get("title")', "app.drop_session()", "loopback(False)", "held.stop()"):
        assert step in theirs, step
    ends = theirs.rindex("else:")           # 2.6.0 ends another way under Shortcuts; this is the way typed commands end
    order = [theirs.index(x) for x in ("held.start()", "loopback(True)", "app_mod.App()", "app.spawn_task(")] + [
        theirs.index(x, ends) for x in ("app.drop_session()", "loopback(False)", "held.stop()")]
    assert order == sorted(order)
    mine = read(PY)
    mine = mine[mine.index("def mount_and_look"):mine.index("# ------------------------------------------------------------------- runner")]
    order = [mine.index(x) for x in ('sb["held"].start()', 'sb["main"].loopback(True)', 'sb["app"].App()', "app.spawn_task(",
                                     "app.drop_session()", 'sb["main"].loopback(False)', 'sb["held"].stop()')]
    assert order == sorted(order)
    jit = app_src = read(SIBOOT + "/siboot/app.py")
    jit = jit[jit.index("def enable_jit"):jit.index("def refresh_catalog")]
    assert "jit.ensure_ddi(s, sources.client()," in app_src and "self.drop_session()" in jit
    assert "return self.device_for_tool()" in jit


@check("iCTRL client: asked to call with no key it stops at once instead of waiting on a pairing")
def _():
    with zipfile.ZipFile(IPA) as z:
        client = z.read(setup_module()["CLIENT_IN_IPA"]).decode()
    assert "run `pair` first" in client and "sys.exit(main())" in client


@check("siboot: where its command, build and install record live is where the setup looks")
def _():
    cmd = read(SIBOOT + "/siboot/command.py")
    assert '".siboot", "app"' in cmd and '"current"' in cmd and 'startswith("siboot-")' in cmd
    assert "launcher.run(sys.argv[1:], build)" in cmd
    assert '"installed.json"' in read(SIBOOT + "/siboot/install.py")
    assert '"bundle_id"' in read(SIBOOT + "/siboot/install.py")


@check("siboot: its install script can be sourced with the start switched off")
def _():
    src = read(SIBOOT + "/install.sh")
    assert '[ -z "$SIBOOT_NO_START" ]' in src
    assert '"$DOCS/bin"' in src and 'DOCS="$HOME/Documents"' in src
    for n, line in enumerate(src.splitlines(), 1):
        code = "" if line.lstrip().startswith("#") else line
        assert not re.search(r"^\s*(exit|return|cd)\b", code), "line %d: %s" % (n, line)
    assert read(SH).count("https://raw.githubusercontent.com/FrizzleM/siboot/main/ashell/install.sh") == 1


@check("a-Shell: the ashell: link scheme exists and runs the link's text as a command")
def _():
    plist = read(ASHELL + "/a-Shell/Info.plist")
    assert "<string>ashell</string>" in plist
    scene = read(ASHELL + "/a-Shell/SceneDelegate.swift")
    assert '(fileURL.scheme ?? "").hasPrefix("ashell")' in scene
    assert 'command.removeFirst((fileURL.scheme ?? "").count + 1)' in scene
    assert "command = command.removingPercentEncoding!" in scene and "self.executeCommand(command: command)" in scene
    assert read(ASHELL + "/a-Shell-mini-Info.plist").count("<string>ashell</string>") >= 1


@check("a-Shell: openurl passes other apps' links through, and TERM_PROGRAM / APPNAME are as assumed")
def _():
    extra = read(ASHELL + "/a-Shell/ExtraCommands.swift")
    assert "func openurl" in extra or "openurl" in extra
    body = extra[extra.index("func __browser_app_url"):][:600]
    assert 'scheme == "http"' in body and "return inputUrl" in body
    env = read(ASHELL + "/Util/CommandEnvironment.swift")
    assert 'setenv("TERM_PROGRAM", "a-Shell", 1)' in env
    assert 'setenv("APPNAME", name, 1)' in env and "a-Shell-mini" in env


@check("a-Shell's command engine: '?' in an argument is left alone when nothing matches; a spaceless name=value is a command")
def _():
    src = read(IOS_SYSTEM)
    assert "for (int i = 1; i < argc; i++) if (!dontExpand[i]) {\n            if (strstrquoted (argv[i],\"*\")" in src
    assert "If there is no match, leave parameter as is" in src
    block = src[src.index("// Environment variables before alias expansion:"):][:900]
    assert "while (firstSpace != NULL)" in block and "if (equalSign == NULL) break;" in block
    assert "#! python" in src or "#!" in src


@check("iCTRL: the runner starts from ictrl://start and opens the callback with status added")
def _():
    src = read(ICTRL + "/iCTRLUITests/iCTRLUITests.swift")
    assert '"start"' in src and '"callback"' in src and '"status"' in src
    assert "URLQueryItem(name: \"status\"" in src or 'name: "status"' in src
    m = setup_module()
    cb = urllib.parse.parse_qs(urllib.parse.urlsplit(m["START_URL"]).query)["callback"]
    assert cb == ["ashell:ictrl-finish"], cb
    assert m["START_URL"].startswith("ictrl://start?callback=") and "&" not in m["START_URL"]


@check("iCTRL package: bundle id, link scheme and client path are what the setup expects")
def _():
    m = setup_module()
    with zipfile.ZipFile(IPA) as z:
        info = plistlib.loads(z.read("Payload/iCTRLUITests-Runner.app/Info.plist"))
        assert m["CLIENT_IN_IPA"] in z.namelist()
        client = z.read(m["CLIENT_IN_IPA"]).decode()
    assert info["CFBundleIdentifier"].startswith(m["RUNNER_ID"]), info["CFBundleIdentifier"]
    schemes = [s for t in info.get("CFBundleURLTypes", []) for s in t.get("CFBundleURLSchemes", [])]
    assert "ictrl" in schemes, schemes
    assert hashlib.sha256(open(IPA, "rb").read()).hexdigest() == m["RUNNER_SHA256"]
    for needle in ('"--host"', '"pair"', '"call"', '"--plain"', '"--name"', 'expanduser("~/.ictrl'):
        assert needle in client, needle
    assert not m["RUNNER_ID"] == "com.openminis.ictrl", "would also match the companion app"


@check("SideStore: sidestore://install?url= is handled, and the setup's links fit it")
def _():
    src = read(SIDESTORE + "/SideStore/DeepLinks/URLHandler.swift")
    assert 'case "install":' in src and 'queryItems["url"]' in src
    released = subprocess.run(["git", "-C", SIDESTORE, "show", "0.6.4:SideStore/DeepLinks/URLHandler.swift"],
                              capture_output=True, text=True, check=True).stdout     # the release siboot installs
    assert 'case "install":' in released and 'guard let downloadURLString = queryItems["url"]' in released
    assert "<string>sidestore</string>" in read(SIDESTORE + "/AltStore/Info.plist")
    m = setup_module()
    urls = [m["SIDESTORE_URL"]] + ["sidestore://install?url=" + m["MINIS_BASE"] + n for n, _ in m["MINIS"].values()]
    for url in urls:
        parts = urllib.parse.urlsplit(url)
        assert parts.scheme == "sidestore" and parts.netloc == "install", url
        inner = urllib.parse.parse_qs(parts.query)["url"][0]
        assert inner.startswith("https://github.com/") and inner.endswith(".ipa"), inner
        assert not set(inner) & set(" &#\"'<>|;"), inner


# ------------------------------------------------- behaviour, on stand-ins

FAKE = {
    "siboot/__init__.py": 'VERSION = "9.9.9"\n',
    "siboot/pairing/__init__.py": "",
    "siboot/pairing/netinfo.py": (
        "import os\n"
        "class Links:\n"
        "    mobile_only = os.environ.get('FAKE_LINKS') == 'mobile'\n"
        "    wifi = os.environ.get('FAKE_LINKS', '') == ''\n"
        "    known = os.environ.get('FAKE_LINKS') != 'unknown'\n"
        "def links():\n"
        "    return Links()\n"),
    "siboot/held.py": "def start(): pass\ndef stop(): pass\n",
    "siboot/main.py": (
        "import os\n"
        "def loopback(on):\n"
        "    if os.environ.get('FAKE_LOOPBACK_LOG'):\n"
        "        with open(os.environ['FAKE_LOOPBACK_LOG'], 'a') as f: f.write('on\\n' if on else 'off\\n')\n"),
    "siboot/sources.py": "def client(): return 'client'\n",
    "siboot/device/__init__.py": "",
    "siboot/device/jit.py": (
        "import os\n"
        "def ensure_ddi(session, client, progress):\n"
        "    mode = os.environ.get('FAKE_MODE', '')\n"
        "    if 'fail' in mode: raise RuntimeError('Loopback is off.\\n Turn it on.')\n"
        "    progress('Downloading the developer disk image')\n"
        "    return 'already' not in mode\n"),
    "siboot/device/services.py": (
        "import os\n"
        "def installed_apps(session):\n"
        "    apps = [{'CFBundleIdentifier': 'com.SideStore.SideStore.TEAM'}, {'CFBundleIdentifier': 'com.openminis.ictrl.TEAM'}]\n"
        "    if 'runner' in os.environ.get('FAKE_MODE', ''):\n"
        "        apps.append({'CFBundleIdentifier': 'com.openminis.ictrl.uitests.xctrunner.TEAM'})\n"
        "    if 'minis' in os.environ.get('FAKE_MODE', ''):\n"
        "        apps.append({'CFBundleIdentifier': 'com.openminis.app.TEAM9', 'CFBundleName': 'Minis'})\n"
        "    if 'lookalike' in os.environ.get('FAKE_MODE', ''):\n"
        "        apps.append({'CFBundleIdentifier': 'com.openminis.application.TEAM9'})\n"
        "    return apps\n"),
    "siboot/state.py": (
        "import os\n"
        "def path(name): return os.path.join(os.environ['SIBOOT_HOME'], name)\n"
        "def read_text(name, default=''):\n"
        "    try:\n"
        "        with open(path(name), encoding='utf-8') as f: return f.read()\n"
        "    except OSError: return default\n"
        "def write_private(target, data):\n"
        "    with open(target, 'wb') as f: f.write(data.encode() if isinstance(data, str) else data)\n"),
    "siboot/update.py": (
        "import os\n"
        "def run(progress):\n"
        "    with open(os.path.join(os.environ['SIBOOT_HOME'], 'update-asked'), 'a') as f: f.write('x')\n"
        "    mode = os.environ.get('FAKE_UPDATE', '')\n"
        "    if mode == 'fail': raise RuntimeError('offline')\n"
        "    progress('Checking')\n"
        "    return '9.9.10' if mode == 'new' else None\n"),
    "siboot/device/session.py": (
        "import os\n"
        "ANSWERED, CLOSED, SILENT = 'answered', 'closed', 'silent'\n"
        "MODE = os.environ.get('FAKE_PAIR', '')\n"
        "asked = {}\n"
        "def vpn_up(tries=2, quiet=False):\n"
        "    if 'boom' in MODE: raise RuntimeError('the tunnel\\nfell over')\n"
        "    return 'novpn' not in MODE\n"
        "def knock(host, port, answer):\n"
        "    asked[port] = asked.get(port, 0) + 1\n"
        "    if 'echo' in MODE and asked[port] > 1: return CLOSED\n"
        "    want = os.environ.get('FAKE_PAIR_PORT', '')\n"
        "    return ANSWERED if want and port == int(want) else CLOSED\n"
        "if 'alone' in MODE:\n"
        "    def endpoint(progress=lambda pct: None): return ('10.7.0.1', 49152)\n"
        "else:\n"
        "    def endpoint(): return ('10.7.0.1', 49152)\n"),
    "siboot/app.py": (
        "import os, threading, time\n"
        "class App:\n"
        "    def __init__(self):\n"
        "        self.headless = False; self.i = {'task': None, 'question': None}; self.ev = threading.Event()\n"
        "    def device_for_tool(self): return object()\n"
        "    def drop_session(self): pass\n"
        "    def status(self, text): self.i['task']['status'] = text; time.sleep(0.6)\n"
        "    def answer(self, qid, value): self.i['question'] = None; self.ev.set(); return True\n"
        "    def snapshot(self): return {'task': dict(self.i['task']) if self.i['task'] else None, 'question': self.i['question']}\n"
        "    def spawn_task(self, tool, title, job):\n"
        "        self.i['task'] = {'tool': tool, 'title': title, 'status': '', 'running': True, 'error': '', 'result': ''}\n"
        "        def run():\n"
        "            try:\n"
        "                if 'ask' in os.environ.get('FAKE_MODE', ''):\n"
        "                    self.i['question'] = {'id': 7, 'title': 'Sign in'}; self.ev.wait(5); raise RuntimeError('Cancelled.')\n"
        "                self.i['task'].update(running=False, result=job(self))\n"
        "            except Exception as e:\n"
        "                self.i['task'].update(running=False, error=str(e))\n"
        "        threading.Thread(target=run, daemon=True).start(); return True\n"),
}


class Sandbox:
    """A pretend a-Shell home: Documents with the setup's files in place."""

    def __init__(self, siboot=True, sidestore=True):
        self.home = tempfile.mkdtemp(prefix="ictrl-check-")
        self.docs = os.path.join(self.home, "Documents")
        self.work = os.path.join(self.docs, "ictrl")
        os.makedirs(self.work)
        shutil.copy(IPA, self.work)          # so no test needs the network
        if siboot:
            app = os.path.join(self.docs, ".siboot", "app")
            os.makedirs(app)
            with zipfile.ZipFile(os.path.join(app, "siboot-9.9.9.zip"), "w") as z:
                for name, text in FAKE.items():
                    z.writestr(name, text)
            with open(os.path.join(app, "current"), "w") as f:
                f.write("siboot-9.9.9.zip\n")
            if sidestore:
                with open(os.path.join(self.docs, ".siboot", "installed.json"), "w") as f:
                    json.dump([{"bundle_id": "com.SideStore.SideStore", "name": "SideStore"}], f)

    def env(self, **more):
        env = {"HOME": self.home, "ICTRL_SETUP_DOCS": self.docs, "SIBOOT_HOME": os.path.join(self.docs, ".siboot"),
               "TERM_PROGRAM": "xterm", "FAKE_MODE": "", "ICTRL_OFFLINE": "1"}
        # Only the stand-in servers on this machine can be reached from a sandbox: anything else is refused at once.
        for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
            env[name] = "http://127.0.0.1:9"
        env["no_proxy"] = env["NO_PROXY"] = "127.0.0.1,localhost"
        env.update(more)
        return env

    def setup(self, *args, **more):
        return run([sys.executable, PY] + list(args), env=self.env(**more))

    def close(self):
        shutil.rmtree(self.home, ignore_errors=True)


RUNNER_KEY = bytes.fromhex("ab" * 32)


def _client_crypto():
    """The iCTRL client's own envelope helpers, read from the runner package."""
    with zipfile.ZipFile(IPA) as z:
        src = z.read(setup_module()["CLIENT_IN_IPA"]).decode()
    ns = {"__name__": "ictrl_rpc_for_checks"}
    exec(compile(src, "ictrl_rpc.py", "exec"), ns)
    return ns


def sealed_answer(req):
    """A /rpc answer as the runner seals it, for a call sealed with RUNNER_KEY;
    None when the call isn't (the runner then answers 401)."""
    import base64
    import hashlib
    import hmac as hm
    c = _client_crypto()
    key = RUNNER_KEY
    try:
        if req.get("tok") != hashlib.sha256(key).digest()[:4].hex():
            return None
        nonce, ct = bytes.fromhex(req["nonce"]), base64.b64decode(req["ct"])
        k_mac = c["_hmac"](key, c["LABEL_MAC"] + nonce)
        signed = b"v1" + bytes.fromhex(req["tok"]) + int(req["ts"]).to_bytes(8, "big") + nonce + ct
        if not hm.compare_digest(c["_hmac"](k_mac, signed), bytes.fromhex(req["tag"])):
            return None
        call = json.loads(c["_keystream_xor"](c["_hmac"](key, c["LABEL_ENC_REQ"] + nonce), nonce, ct))
    except (KeyError, ValueError, TypeError):
        return None
    body = json.dumps({"jsonrpc": "2.0", "id": call.get("id"),
                       "result": {"method": call.get("method"), "params": call.get("params"),
                                  "name": "Stand-in iPhone"}}).encode()
    resp_ct = c["_keystream_xor"](c["_hmac"](key, c["LABEL_ENC_RESP"] + nonce), nonce, body)
    return {"ct": base64.b64encode(resp_ct).decode(), "tag": c["_hmac"](k_mac, b"resp" + nonce + resp_ct).hex()}


class Runner(BaseHTTPRequestHandler):
    """Enough of the runner for pairing: /schema, /whoami, /pair."""

    def _send(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-ICTRL-Device", "checkdevice01")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/schema"):
            self._send({"methods": []})
        elif self.path.startswith("/whoami"):
            self._send({"device_id": "checkdevice01", "server_version": "1.98.16"})
        else:
            self._send({"error": "no"}, 404)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path.startswith("/pair"):
            self._send({"token": RUNNER_KEY.hex(), "device_id": "checkdevice01"})
        elif self.path.startswith("/rpc"):
            answer = sealed_answer(json.loads(raw or b"{}"))
            self._send(answer) if answer else self._send({"error": "unauthorized"}, 401)
        else:
            self._send({"error": "unauthorized"}, 401)

    def log_message(self, *a):
        pass


class FakeRunner:
    def __enter__(self):
        self.server = HTTPServer(("127.0.0.1", 8200), Runner)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *a):
        self.server.shutdown()
        self.server.server_close()


@check("install.sh: outside a-Shell it installs nothing and says where it runs")
def _():
    box = Sandbox(siboot=False)
    try:
        r = run(["dash", SH], env={"HOME": box.home, "TERM_PROGRAM": "xterm"})
        assert "a-Shell" in r.stdout and not os.path.exists(os.path.join(box.work, "ictrl_setup.py")), r.stdout
    finally:
        box.close()


@check("install.sh: in a-Shell it fetches the setup, sources the siboot installer with start off, and runs the setup")
def _():
    box = Sandbox(siboot=False)
    stub = os.path.join(box.home, "stub.sh")
    with open(stub, "w") as f:
        f.write('echo "stub installer ran, start switch=[$SIBOOT_NO_START]"\nok=0\ninstalled=0\n')
    try:
        r = run(["dash", SH], env={"HOME": box.home, "TERM_PROGRAM": "a-Shell", "ICTRL_BASE": "file://" + SITE,
                                   "ICTRL_SIBOOT": "file://" + stub})
        assert "stub installer ran, start switch=[1]" in r.stdout, r.stdout + r.stderr
        assert "ictrl-setup " in r.stdout and "siboot isn't installed" in r.stdout, r.stdout
        assert read(os.path.join(box.work, "ictrl_setup.py")) == read(PY)
        assert os.path.isfile(os.path.join(box.docs, "bin", "ictrl-setup"))
    finally:
        box.close()


@check("install.sh: with no connection it keeps and runs the copy already there")
def _():
    box = Sandbox(siboot=False)
    shutil.copy(PY, os.path.join(box.work, "ictrl_setup.py"))
    with open(os.path.join(box.docs, "bin-marker"), "w") as f:
        f.write("")
    os.makedirs(os.path.join(box.docs, "bin"))
    with open(os.path.join(box.docs, "bin", "siboot"), "w") as f:
        f.write("#!/usr/bin/env python3\n")
    try:
        r = run(["dash", SH], env={"HOME": box.home, "TERM_PROGRAM": "a-Shell", "ICTRL_BASE": "file:///nonexistent"})
        assert "using the copy already here" in r.stdout and "ictrl-setup " in r.stdout, r.stdout + r.stderr
    finally:
        box.close()


@check("setup: installs its commands; the callback names exist and are executable")
def _():
    box = Sandbox()
    try:
        box.setup("check")       # check alone installs nothing
        assert not os.path.exists(os.path.join(box.docs, "bin"))
        box.setup("go", FAKE_MODE="fail")
        for name in ("ictrl", "ictrl-setup", "ictrl-finish", "ictrl-finish?status=ready", "ictrl-finish?status=failed"):
            path = os.path.join(box.docs, "bin", name)
            assert os.access(path, os.X_OK) and read(path).startswith("#!/usr/bin/env python3\n"), name
            compile(read(path), path, "exec")
    finally:
        box.close()


@check("setup: without siboot it gives siboot's official line and stops")
def _():
    box = Sandbox(siboot=False)
    try:
        r = box.setup("go")
        assert r.returncode == 1 and "FrizzleM/siboot/main/ashell/install.sh | sh" in r.stdout, r.stdout
    finally:
        box.close()


@check("setup: each state of the phone leads to the right next step")
def _():
    box = Sandbox()
    want = {
        "": ("Developer disk image mounted.", "STEP 3 of 4", 0),
        "runner": ("Developer disk image mounted.", "Starting the runner", 0),
        "already-runner": ("already mounted", "Starting the runner", 0),
        "fail": ("It didn't mount: Loopback is off. Turn it on.", "Enable JIT next to SideStore", 1),
        "ask": ("Sign in needs an answer on siboot's page.", "It didn't mount", 1),
    }
    try:
        for mode, (first, second, code) in want.items():
            r = box.setup("go", FAKE_MODE=mode)
            assert first in r.stdout and second in r.stdout and r.returncode == code, (mode, r.returncode, r.stdout, r.stderr)
            assert not r.stderr.strip(), (mode, r.stderr)
    finally:
        box.close()


@check("setup: SideStore not recorded opens step 1, and have-sidestore gets past it")
def _():
    box = Sandbox(sidestore=False)
    os.makedirs(os.path.join(box.docs, "bin"))
    with open(os.path.join(box.docs, "bin", "siboot"), "w") as f:
        f.write("#!/usr/bin/env python3\nimport sys\nprint('[stand-in siboot ran]')\nsys.exit(0)\n")
    try:
        r = box.setup("go")
        assert "STEP 1 of 4" in r.stdout and "[stand-in siboot ran]" in r.stdout and "siboot closed." in r.stdout, r.stdout
        r = box.setup("have-sidestore")
        assert r.returncode == 0 and "Tap Install again" in r.stdout, r.stdout
        r = box.setup("go")
        assert "STEP 2 of 4" in r.stdout and "STEP 1 of 4" not in r.stdout, r.stdout
    finally:
        box.close()


NO_ROUTE_TEXT = "No connection to the device. Join Wi-Fi and turn on Loopback in WireGuard."
# Lines in the shapes siboot 2.3.0 writes them (its issues #20 and SideInstaller #215 show real ones).
WHY_LOGS = {
    "refused": ("""11:26:00.000Z siboot 2.3.0 starting on port 51268
11:26:05.000Z page: install
11:26:06.000Z pair: announcing "siboot" on port 53429 through uni-wifi, bc-subnet, uni6; A 192.168.0.248, TTL 120 s
11:26:40.000Z pair: paired with Test Phone (iPhone19,1) in 34.0 s
11:26:40.100Z pair: announcement withdrawn
11:26:40.200Z device: port 49152 refused
11:26:40.200Z device: 49152 is not the pairing service; knocking on the other dynamic ports
11:27:25.300Z install: stopped: %s
""" % NO_ROUTE_TEXT, ["Loopback is fine", "refused port 49152", "ran out of", "(45 s)", "1. Restart the iPhone.", "Developer Mode off"]),
    "silent": ("""11:31:00.000Z page: choose
11:31:58.000Z page: install
11:32:01.400Z install: stopped: %s
""" % NO_ROUTE_TEXT, ["Loopback is fine", "pairing port (49152) gave no answer", "(3 s)", "1. Restart the iPhone.", "Wi-Fi on and joined"]),
    "notfound": ("""09:10:00.000Z siboot 2.4.0 starting on port 51268
09:10:02.000Z page: install
09:10:05.000Z device: port 49152 refused
09:10:05.100Z device: 49152 is not the pairing service; searching the other dynamic ports
09:11:12.000Z device: searched 16382 ports in 67 s
09:11:12.100Z install: stopped: The device's pairing service doesn't answer. Restart the device, then try again.
""", ["siboot looked on every port", "1. Restart the iPhone.", "Developer Mode off"]),
    "swept": ("""09:20:02.000Z page: install
09:20:05.000Z device: port 49152 refused
09:20:05.100Z device: 49152 is not the pairing service; searching the other dynamic ports
09:21:12.000Z device: searched 16382 ports in 67 s
09:21:12.100Z install: stopped: %s
""" % NO_ROUTE_TEXT, ["Loopback is fine", "tried all 16382 other ports", "1. Restart the iPhone."]),
    "stopped": ("""09:30:02.000Z page: install
09:30:40.000Z install: stopped: The device stopped answering. Turn Loopback off and on, then try again.
""", ["The link to the iPhone went quiet", "Loopback off and on"]),
    "moved": ("""09:40:02.000Z page: install
09:40:09.000Z install: stopped: The device's pairing service moved. Try again.
""", ["Its port changed while siboot connected"]),
    "limit": ("""11:48:00.000Z page: install
11:48:45.600Z install: stopped: %s
""" % NO_ROUTE_TEXT, ["time limit (46 s)", "1. Restart the iPhone."]),
    "quiet": ("""11:48:00.000Z page: install
11:48:08.500Z device: 10.7.0.1:49152 did not answer (is the loopback on?)
11:48:08.600Z install: stopped: %s
""" % NO_ROUTE_TEXT, ["took the first knock, then went quiet", "10.7.0.1:49152 did not answer", "1. Restart the iPhone."]),
    "held": ("""23:59:50.000Z page: install
23:59:58.000Z pair: paired with Test Phone (iPhone19,1) in 8.0 s
00:00:40.000Z held: iOS stopped a-Shell mini for 27 s
00:00:41.000Z install: stopped: %s
""" % NO_ROUTE_TEXT, ["(43 s)", "iOS also paused", "for 27 s", "1. Restart the iPhone."]),
    "off": ("""08:26:24.833Z siboot 2.3.0 starting on port 51268
08:26:26.215Z page: install
08:26:26.910Z device: nothing came back from 10.7.0.1
08:26:28.167Z device: nothing came back from 10.7.0.1
08:26:29.000Z install: stopped: Loopback isn't on. Turn it on in WireGuard, then try again.
""", ["Loopback carried nothing", "delete the Loopback tunnel", "ow01dGyr"]),
    "taken": ("""08:26:26.215Z page: install
08:26:26.300Z wireguard: 127.0.0.1:51820 is taken: Address already in use
08:26:29.000Z install: stopped: WireGuard is on, but another app answers it (SideStore or SideInstaller), so siboot can't. Close that app: swipe it away in the App Switcher. Then try again.
""", ["Another app holds Loopback's port", "Swipe SideStore"]),
    "mobile": ("""06:27:31.930Z page: install
06:27:31.965Z device: on mobile data, not Wi-Fi (Wi-Fi off, mobile data on)
06:27:31.966Z install: stopped: This iPhone is on mobile data, not Wi-Fi, and iOS doesn't accept new connections through the loopback then. Join Wi-Fi: WireGuard stops in Airplane Mode, so Mobile Data Mode can't use it.
""", ["Join Wi-Fi, then Install again."]),
    "later": ("""06:30:51.241Z page: install
06:31:20.359Z pair: paired with Test Phone (iPhone19,2) in 27.5 s
06:31:20.578Z device: pair-verify ok
06:31:20.665Z device: TLS-PSK tunnel up on port 65167
06:33:29.800Z gsa: Apple answered -22406 Enter the correct password for this Apple Account.
06:33:29.801Z install: stopped: Apple rejected the email or password (-22406 Enter the correct password for this Apple Account.). If they are right, Apple may be limiting sign-ins: wait a while
""", ["the device link opened this time", "later step"]),
}


def why_box(log):
    box = Sandbox(sidestore=False)
    if log is not None:
        with open(os.path.join(box.docs, ".siboot", "siboot.log"), "w", encoding="utf-8") as f:
            f.write(log)
    return box


@check("why: each kind of stop in siboot's log gets its own cause and its own fix")
def _():
    for name, (log, wanted) in WHY_LOGS.items():
        box = why_box(log)
        try:
            r = box.setup("why")
            assert r.returncode == 0 and not r.stderr.strip(), (name, r.returncode, r.stderr)
            for phrase in wanted:
                assert phrase in r.stdout, (name, phrase, r.stdout)
            if name not in ("refused", "silent", "limit", "quiet", "held", "swept"):
                assert "Loopback is fine" not in r.stdout, (name, r.stdout)
            assert max(len(line) for line in r.stdout.splitlines() if not line.startswith(("It said:", "  "))) <= 62, (name, r.stdout)
        finally:
            box.close()


@check("why: no log, a finished install and a cancelled one are reported as such, and nothing is written")
def _():
    done = WHY_LOGS["silent"][0] + "11:40:00.000Z page: install\n11:44:00.000Z install: done: SideStore 0.6.4\n"
    cancelled = WHY_LOGS["silent"][0] + "11:40:00.000Z page: install\n11:40:09.000Z install: cancelled\n"
    for log, phrase, code in ((None, "no log yet", 1), (done, "did not stop on an error", 0), (cancelled, "did not stop on an error", 0)):
        box = why_box(log)
        try:
            before = sorted(os.listdir(box.work))
            r = box.setup("why")
            assert phrase in r.stdout and r.returncode == code, (phrase, r.returncode, r.stdout, r.stderr)
            assert sorted(os.listdir(box.work)) == before, os.listdir(box.work)
        finally:
            box.close()


@check("why: only the newest install counts, and an earlier one's lines are left out of it")
def _():
    log = WHY_LOGS["refused"][0] + WHY_LOGS["silent"][0]
    box = why_box(log)
    try:
        r = box.setup("why")
        assert "gave no answer" in r.stdout and "refused port" not in r.stdout, r.stdout
    finally:
        box.close()


@check("why: what goes to the clipboard leaves out siboot's Apple Account lines")
def _():
    m = setup_module()
    entries = m["read_log"].__globals__["read_log"]
    path = os.path.join(tempfile.mkdtemp(prefix="ictrl-why-"), "siboot.log")
    with open(path, "w", encoding="utf-8") as f:
        f.write(WHY_LOGS["later"][0])
    attempt, message = m["last_stop"](entries(path))
    kept = [raw for _, text, raw in attempt if text.startswith(m["WHY_KEEP"])]
    assert kept and not any("gsa:" in k or "anisette" in k for k in kept), kept
    assert message.startswith("Apple rejected"), message
    shutil.rmtree(os.path.dirname(path), ignore_errors=True)


def plain_siboot(box):
    os.makedirs(os.path.join(box.docs, "bin"), exist_ok=True)
    with open(os.path.join(box.docs, "bin", "siboot"), "w") as f:
        f.write("#!/usr/bin/env python3\nimport sys\nprint('[stand-in siboot ran]')\nsys.exit(0)\n")


def free_span(width=40):
    """A run of local ports with nothing listening, and a listener on one of them."""
    import socket
    while True:
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        first = probe.getsockname()[1]
        probe.close()
        if first + width > 65000:
            continue
        home = socket.socket()
        try:
            home.bind(("127.0.0.1", first + width // 2))
        except OSError:
            home.close()
            continue
        home.listen(8)
        return first, first + width, home


@check("setup: a stop not yet explained is explained once before siboot opens; the next tap opens siboot")
def _():
    box = why_box(WHY_LOGS["off"][0])
    plain_siboot(box)
    try:
        r = box.setup("go")
        assert "WHY SIBOOT STOPPED LAST TIME" in r.stdout and "[stand-in siboot ran]" not in r.stdout and r.returncode == 1, r.stdout
        assert "Tap Install again now" in r.stdout, r.stdout
        r = box.setup("go")
        assert "WHY SIBOOT STOPPED" not in r.stdout and "[stand-in siboot ran]" in r.stdout, r.stdout
        with open(os.path.join(box.docs, ".siboot", "siboot.log"), "a", encoding="utf-8") as f:
            f.write(WHY_LOGS["taken"][0])
        r = box.setup("go")
        assert "Another app holds Loopback's port" in r.stdout and "[stand-in siboot ran]" not in r.stdout, r.stdout
        r = box.setup("why")
        assert "Another app holds Loopback's port" in r.stdout, r.stdout
    finally:
        box.close()


@check("setup: after a stop at the device link, the tap looks for the pairing service itself and carries on when it finds it")
def _():
    # On its usual port again (after a restart): no search, no second tap.
    box = why_box(WHY_LOGS["refused"][0])
    plain_siboot(box)
    try:
        r = box.setup("go", ICTRL_PAIRING_AT="127.0.0.1:49152-49160", FAKE_PAIR_PORT="49152")
        assert "It answers on port 49152" in r.stdout and "[stand-in siboot ran]" in r.stdout, r.stdout
        assert "Looking through the others" not in r.stdout and "WHY SIBOOT STOPPED" not in r.stdout, r.stdout
    finally:
        box.close()
    # On another port: found, written where siboot reads it, and siboot opens.
    first, last, home = free_span()
    port = home.getsockname()[1]
    box = why_box(WHY_LOGS["refused"][0])
    plain_siboot(box)
    try:
        r = box.setup("go", ICTRL_PAIRING_AT="127.0.0.1:%d-%d" % (first, last), FAKE_PAIR_PORT=str(port))
        assert "Looking through the others" in r.stdout and "It answers on port %d" % port in r.stdout, r.stdout
        assert "[stand-in siboot ran]" in r.stdout and not r.stderr.strip(), (r.stdout, r.stderr)
        assert read(os.path.join(box.docs, ".siboot", "device-port")).strip() == str(port)
    finally:
        box.close()
    # An answer that does not repeat (a knock that reached itself) is not the service.
    box = why_box(WHY_LOGS["refused"][0])
    plain_siboot(box)
    try:
        r = box.setup("go", ICTRL_PAIRING_AT="127.0.0.1:%d-%d" % (first, last), FAKE_PAIR_PORT=str(port), FAKE_PAIR="echo")
        assert "on none of its ports" in r.stdout and "[stand-in siboot ran]" not in r.stdout, r.stdout
        assert not os.path.exists(os.path.join(box.docs, ".siboot", "device-port"))
    finally:
        box.close()
        home.close()


@check("setup: a pairing service on no port, or a Loopback that carries nothing, stops the tap with the one thing to do")
def _():
    first, last, home = free_span()
    home.close()
    box = why_box(WHY_LOGS["limit"][0])
    plain_siboot(box)
    try:
        r = box.setup("go", ICTRL_PAIRING_AT="127.0.0.1:%d-%d" % (first, last))
        assert "on none of its ports" in r.stdout and "1. Restart the iPhone." in r.stdout and r.returncode == 1, r.stdout
        assert "Developer Mode off" in r.stdout and "[stand-in siboot ran]" not in r.stdout, r.stdout
        r = box.setup("go", ICTRL_PAIRING_AT="127.0.0.1:%d-%d" % (first, last), FAKE_PAIR="novpn")
        assert "Loopback carries nothing" in r.stdout and r.returncode == 1 and "[stand-in siboot ran]" not in r.stdout, r.stdout
    finally:
        box.close()


@check("setup: a siboot build that searches every port itself is left to it")
def _():
    box = why_box(WHY_LOGS["refused"][0])
    plain_siboot(box)
    try:
        # The stop is explained once (siboot 2.4.0 now searches itself), then the next tap opens siboot.
        r = box.setup("go", ICTRL_PAIRING_AT="127.0.0.1:49152-49160", FAKE_PAIR="alone")
        assert "Looking through" not in r.stdout and "Checking it now" not in r.stdout, r.stdout
        assert "siboot 2.4.0 does it itself" in r.stdout and "[stand-in siboot ran]" not in r.stdout, r.stdout
        r = box.setup("go", ICTRL_PAIRING_AT="127.0.0.1:49152-49160", FAKE_PAIR="alone")
        assert "[stand-in siboot ran]" in r.stdout and "Looking through" not in r.stdout, r.stdout
    finally:
        box.close()
    m = setup_module()
    for rev, alone in ((SIBOOT_230, False), ("HEAD", True)):
        src = siboot_at(rev, "siboot/device/session.py")
        ns = {}
        exec(compile(src[src.index("def endpoint("):].split("\n    ")[0] + "\n    pass\n", "endpoint", "exec"), ns)
        assert m["searches_alone"](type("S", (), {"endpoint": staticmethod(ns["endpoint"])})) is alone, rev
    head = read(SIBOOT + "/siboot/device/session.py")
    assert "ports = [p for p in range(PAIRING_PORT + 1, 65536) if p != 62078 and p not in tried]" in head
    app = read(SIBOOT + "/siboot/app.py")
    assert "every dynamic port): the install or task shows how far, and can be\n        cancelled, so that isn't bounded" in app


@check("accepting: open, closed and self-reaching ports are told apart, at the pace asked")
def _():
    import time
    m = setup_module()
    first, last, home = free_span(60)
    port = home.getsockname()[1]
    try:
        began = time.time()
        accepted, refused, silent = m["accepting"]("127.0.0.1", list(range(first, last)), rate=100, window=16)
        took = time.time() - began
        assert accepted == [port] and refused == 59 and silent == [], (accepted, refused, silent)
        assert 0.4 < took < 5, took                      # 60 ports at 100 a second
    finally:
        home.close()
    src = read(PY)
    body = src[src.index("def accepting"):src.index("def searches_alone")]
    assert "if own == port:\n                        refused += 1" in body


@check("setup: siboot's own updater runs before siboot is used, at most every three hours, and a failure changes nothing")
def _():
    box = why_box(None)
    plain_siboot(box)
    asked = os.path.join(box.docs, ".siboot", "update-asked")
    try:
        r = box.setup("go", FAKE_UPDATE="new")
        assert "siboot updated itself to 9.9.10." in r.stdout and "[stand-in siboot ran]" in r.stdout, r.stdout
        r = box.setup("go", FAKE_UPDATE="new")
        assert "updated itself" not in r.stdout and read(asked) == "x", (r.stdout, read(asked))
    finally:
        box.close()
    box = why_box(None)
    plain_siboot(box)
    try:
        r = box.setup("go", FAKE_UPDATE="fail")
        assert "[stand-in siboot ran]" in r.stdout and not r.stderr.strip(), (r.stdout, r.stderr)
        assert not os.path.exists(os.path.join(box.work, "siboot-checked"))
    finally:
        box.close()
    upd = read(SIBOOT + "/siboot/update.py")
    assert "def run(progress):" in upd and "if sha256_of(current()) == want:\n            return None" in upd
    assert "if got != want:" in upd                      # siboot checks its download against the published SHA-256
    # Each build gets its own file name, so the setup's reload after an update can't reuse the old code.
    assert 'name = "siboot-%s.zip" % sha256[:16]' in upd
    assert "for name in [m for m in sys.modules if m == \"siboot\" or m.startswith(\"siboot.\")]:" in read(PY)


def _x25519_public(private):
    """RFC 7748's X25519 of the base point, to check a tunnel key without a library."""
    p, a24 = 2 ** 255 - 19, 121665
    k = bytearray(private)
    k[0] &= 248
    k[31] = (k[31] & 127) | 64
    k = int.from_bytes(k, "little")
    x1, x2, z2, x3, z3, swap = 9, 1, 0, 9, 1, 0
    for t in reversed(range(255)):
        bit = (k >> t) & 1
        if swap ^ bit:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = bit
        a, b = (x2 + z2) % p, (x2 - z2) % p
        aa, bb = a * a % p, b * b % p
        e, c, d = (aa - bb) % p, (x3 + z3) % p, (x3 - z3) % p
        da, cb = d * a % p, c * b % p
        x3, z3 = (da + cb) ** 2 % p, x1 * (da - cb) ** 2 % p
        x2, z2 = aa * bb % p, e * (aa + a24 * e) % p
    if swap:
        x2, z2 = x3, z3
    return (x2 * pow(z2, p - 2, p) % p).to_bytes(32, "little")


@check("siboot: the facts the diagnosis rests on are in its source (messages, log lines, order of checks, tunnel key)")
def _():
    import base64
    session = read(SIBOOT + "/siboot/device/session.py")
    app = read(SIBOOT + "/siboot/app.py")
    wg = read(SIBOOT + "/siboot/device/wireguard.py")
    rp = read(SIBOOT + "/siboot/device/rppairing.py")
    assert 'NO_ROUTE = "%s"' % NO_ROUTE_TEXT in session
    assert 'NO_VPN = "Loopback isn\'t on.' in session
    for line in ('log("device: port %d refused"', "searching the other dynamic ports", 'log("device: searched %d ports in %.0f s"',
                 'log("device: nothing came back from %s"'):
        assert line in session, line
    old = siboot_at(SIBOOT_230, "siboot/device/session.py")
    for line in ('log("device: port %d refused"', "knocking on the other dynamic ports", "if time.monotonic() - started > 90:"):
        assert line in old, line
    for text in ('NOT_FOUND = ("This iPhone\'s pairing service isn\'t answering, on any port. Close any other pairing or sideloading app, "',
                 'NOT_FOUND_IMPORTED = ("This iPhone\'s pairing service isn\'t answering, on any port. Check that Loopback is the VPN "',
                 'NO_ANSWER = "The device stopped answering. Turn Loopback off and on, then try again."',
                 'MOVED = "This iPhone\'s pairing service moved to another port. Try again."'):
        assert text in session, text
    before = siboot_at(SIBOOT_240, "siboot/device/session.py")                  # 2.4.0's words, on phones that have not updated
    for text in ('NOT_FOUND = "The device\'s pairing service doesn\'t answer. Restart the device, then try again."',
                 'MOVED = "The device\'s pairing service moved. Try again."'):
        assert text in before, text
    assert 'NO_ANSWER = "is the loopback on?"' in rp
    assert 'log("install: stopped: %s" % error)' in app
    assert 'log("held: iOS stopped %s for %d s"' in read(SIBOOT + "/siboot/held.py")
    assert 'self.log("paired with the iPhone (%s) in %.1f s"' in read(SIBOOT + "/siboot/pairing/announcer.py")
    # "No connection to the device" comes only after the loopback test passed, and a slow search ends in it too.
    assert app.index("self.check_route()\n                s = self._open_session(record)") > 0
    old_app = siboot_at(SIBOOT_230, "siboot/app.py")
    assert "self.check_route()\n                    s = _bounded(lambda: session_mod.Session(record), 45, session_mod.NO_ROUTE)" in old_app
    route = session[session.index("def route():"):session.index("ANSWERED, CLOSED, SILENT")]
    assert "if not vpn_up():\n        return not_up_why()" in route
    # The "Connect the VPN" tick needs that test too.
    assert "why = self.note_route(session_mod.route())" in app
    assert '"network": "Connect the VPN"' in siboot_at(SIBOOT_240, "siboot/app.py")       # the tick in his screenshots; 2.5.0 renamed it
    # A tunnel whose key was regenerated is refused by siboot's server; the right key starts ow01dGyr.
    assert "if not hmac.compare_digest(s_i, self.peer):\n            return" in wg
    private = re.search(r"PrivateKey = (\S+)", wg).group(1)
    client = re.search(r'CLIENT_PUBLIC = base64.b64decode\("([^"]+)"\)', wg).group(1)
    assert base64.b64encode(_x25519_public(base64.b64decode(private))).decode() == client
    assert client.startswith("ow01dGyr")
    setup = read(PY)
    assert "ow01dGyr" in setup and NO_ROUTE_TEXT[:27] in setup


# A stand-in for a running siboot: its page's address rules (siboot/web.py) and
# nothing else. It writes down each request and ends once Install was asked for.
FAKE_SERVING = r"""#!/usr/bin/env python3
import json, os, sys, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
HOME = os.environ["SIBOOT_HOME"]
KEY = "0123456789abcdef0123456789abcdef"
BUSY = os.environ.get("FAKE_BUSY") == "1"
ENDS = os.environ.get("FAKE_ENDS", "")      # "": ends at Install; "done": installs, message closed; "stays": installs, message left up (2.6.0); "error": stops
seen, done, began = [], threading.Event(), [None]

def record():
    with open(os.path.join(HOME, "installed.json"), "w") as f:
        json.dump([{"bundle_id": "com.SideStore.SideStore", "name": "SideStore"}], f)

class Page(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def answer(self, code, obj=None):
        body = json.dumps(obj).encode() if obj is not None else b""
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def route(self):
        port = self.server.server_address[1]
        if (self.headers.get("Host") or "") not in ("127.0.0.1:%d" % port, "localhost:%d" % port):
            self.answer(403)
            return None
        key, _, rest = self.path.lstrip("/").partition("/")
        if key != KEY:
            self.answer(404)
            return None
        return "/" + rest
    def do_GET(self):
        r = self.route()
        if r == "/api/ping":
            self.answer(200, {"siboot": True, "boot": "x", "busy": BUSY})
        elif r == "/api/state":
            run = {"running": BUSY, "build": "", "done": None, "error": ""}
            age = time.time() - began[0] if began[0] else None
            if age is not None and ENDS:
                run["build"] = "sidestore"
                if age < 1.5:
                    run["running"] = True
                elif ENDS == "error":
                    run["error"] = "It stopped."
                elif age < 3 or ENDS == "stays":
                    record()
                    run["done"] = {"title": "SideStore"}
            self.answer(200, {"run": run, "task": None, "question": None})
        elif r is not None:
            self.answer(404)
    def do_POST(self):
        r = self.route()
        if r is None:
            return
        if self.headers.get("Origin") is not None:
            return self.answer(403)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if r != "/api/action" or (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            return self.answer(404)
        request = json.loads(body)
        seen.append(request)
        self.answer(200, {"ok": True})
        if request.get("action") == "install":
            began[0] = time.time()
            if ENDS == "":
                done.set()
        if request.get("action") == "quit":
            done.set()

server = HTTPServer(("127.0.0.1", 0), Page)
threading.Thread(target=server.serve_forever, daemon=True).start()
time.sleep(float(os.environ.get("FAKE_SLOW") or 0))      # the page's address is written after it serves
with open(os.path.join(HOME, "running"), "w") as f:
    f.write("%d %s%s" % (server.server_address[1], KEY, " 4242" if ENDS == "stays" else ""))
print("[stand-in siboot serving]")
done.wait(float(os.environ.get("FAKE_WAIT") or 12))
time.sleep(0.2)
server.shutdown()
server.server_close()
with open(os.path.join(HOME, "asked.json"), "w") as f:
    json.dump(seen, f)
if os.environ.get("FAKE_INSTALLS") == "1" and done.is_set():
    record()
sys.exit(0)
"""


def serving_box():
    box = Sandbox(sidestore=False)
    os.makedirs(os.path.join(box.docs, "bin"))
    with open(os.path.join(box.docs, "bin", "siboot"), "w") as f:
        f.write(FAKE_SERVING)
    return box


def asked(box):
    with open(os.path.join(box.docs, ".siboot", "asked.json")) as f:
        return json.load(f)


@check("setup: step 1 picks SideStore and starts Install in siboot itself, by the requests siboot's page sends")
def _():
    for slow in ("0", "1.5"):
        box = serving_box()
        # A page address left by an earlier run, where nothing answers now.
        with open(os.path.join(box.docs, ".siboot", "running"), "w") as f:
            f.write("9 0123456789abcdef0123456789abcdef")
        try:
            r = box.setup("go", FAKE_SLOW=slow)
            assert "starts installing" in r.stdout and "[stand-in siboot serving]" in r.stdout, r.stdout
            assert asked(box) == [{"action": "choose", "build": "sidestore", "channel": "stable"}, {"action": "install"}], asked(box)
            assert "siboot closed." in r.stdout and not r.stderr.strip(), (r.stdout, r.stderr)
        finally:
            box.close()


@check("setup: a siboot already at work, or one already open in another window, is left alone")
def _():
    box = serving_box()
    try:
        r = box.setup("go", FAKE_BUSY="1", FAKE_WAIT="3")
        assert asked(box) == [] and "siboot closed." in r.stdout, (asked(box), r.stdout)
    finally:
        box.close()
    m = setup_module()
    src = read(PY)
    at = src.index("def run_siboot")
    body = src[at:src.index("\ndef ", at + 10)]
    assert 'if install_sidestore and not (siboot_api("api/ping", timeout=2) or {}).get("siboot") is True:' in body
    assert "stop.set()" in body and callable(m["start_sidestore"])


@check("setup: when siboot closes with SideStore installed, the same tap carries on into step 2")
def _():
    box = serving_box()
    try:
        r = box.setup("go", FAKE_INSTALLS="1")
        assert "SideStore is installed. Carrying on." in r.stdout and "STEP 2 of 4" in r.stdout, r.stdout
        assert r.stdout.index("STEP 1 of 4") < r.stdout.index("Carrying on.") < r.stdout.index("STEP 2 of 4")
        assert not r.stderr.strip(), r.stderr
    finally:
        box.close()


@check("siboot: its page's address file, address rules and the two actions are what the setup uses")
def _():
    main = read(SIBOOT + "/siboot/main.py")
    web = read(SIBOOT + "/siboot/web.py")
    catalog = read(SIBOOT + "/siboot/catalog.py")
    assert 'state.read_text("running").split()' in main and 'len(parts) in (2, 3) and len(parts[1]) == 32' in main
    assert 'return "http://127.0.0.1:%d/%s/" % (self.port, self.key)' in main
    assert 'running.ask("api/action", dict(request, alone=True) if alone else request, timeout=8)' in main      # siboot itself drives a running siboot this way
    # The file with its address: 2.4.0 writes "port key", 2.6.0 adds its process number. The setup takes both and nothing else.
    assert '"%d %s%s" % (self.port, self.key, " %d" % pid if pid else "")' in main and '"%d %s" % (self.port, self.key)' in siboot_at(SIBOOT_240, "siboot/main.py")
    assert "if len(parts) not in (2, 3)" in read(PY)
    assert 'return ("127.0.0.1:%d" % port, "localhost:%d" % port)' in web
    assert 'if origin is not None and origin not in' in web
    assert 'if route == "/api/action" and (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() == \\' in web
    assert 'if route == "/api/ping":\n            return self._json({"siboot": True' in web
    assert 'if a == "choose":\n            app.choose_build(catalog.from_key(_s(r, "build")) or catalog.SIDEINSTALLER,' in web
    assert 'catalog.NIGHTLY if _s(r, "channel") == catalog.NIGHTLY else catalog.STABLE' in web
    assert 'if a == "install":\n            app.start_install()' in web
    assert '"sideinstaller", "sidestore", "livecontainer"' in catalog and 'STABLE, NIGHTLY = "stable", "nightly"' in catalog
    app = read(SIBOOT + "/siboot/app.py")
    assert re.search(r'"run": i\["run"\],\s+"task": i\["task"\],\s+"question": i\["question"\]', app)
    setup = read(PY)
    assert "password" not in setup[setup.index("def siboot_api"):setup.index("def run_siboot")].lower()


@check("setup: when SideStore is in and its message closed, siboot is quit and the same tap goes on to step 2")
def _():
    box = serving_box()
    try:
        r = box.setup("go", FAKE_ENDS="done", FAKE_WAIT="20")
        assert asked(box) == [{"action": "choose", "build": "sidestore", "channel": "stable"}, {"action": "install"},
                              {"action": "quit"}], asked(box)
        assert "Carrying on." in r.stdout and "STEP 2 of 4" in r.stdout and not r.stderr.strip(), (r.stdout, r.stderr)
    finally:
        box.close()
    box = serving_box()                 # 2.6.0: three parts in its address file, and a message that stays up
    try:
        r = box.setup("go", FAKE_ENDS="stays", FAKE_WAIT="20", ICTRL_LINGER="2")
        assert [a["action"] for a in asked(box)] == ["choose", "install", "quit"], asked(box)
        assert "Carrying on." in r.stdout and "STEP 2 of 4" in r.stdout and not r.stderr.strip(), (r.stdout, r.stderr)
    finally:
        box.close()
    box = serving_box()
    try:
        r = box.setup("go", FAKE_ENDS="error", FAKE_WAIT="5")
        assert {"action": "quit"} not in asked(box) and "STEP 2 of 4" not in r.stdout, (asked(box), r.stdout)
    finally:
        box.close()
    web = read(SIBOOT + "/siboot/web.py")
    app = read(SIBOOT + "/siboot/app.py")
    assert 'if a == "quit":\n            log("quit from the page")' in web
    assert '"progress": None, "error": "", "guide": None, "done": None}' in app and 'r["done"] = done' in app
    assert "if not r[\"running\"] and (r[\"done\"] or r[\"error\"]):\n                self.i[\"run\"] = self._run(" in siboot_at(SIBOOT_240, "siboot/app.py")
    assert "if not r[\"running\"] and (r[\"done\"]" not in app              # 2.6.0 leaves it up: LINGER is for that


# ------------------------------------------- facts the page states, at source
# Each claim on the page or in the setup's text that rests on another project
# is pinned here to the line that says it, so a change upstream fails a check.

PAGE = os.path.join(os.path.dirname(PY), "index.html")


def sidestore_at(tag, path):
    return subprocess.run(["git", "-C", SIDESTORE, "show", "%s:%s" % (tag, path)],
                          capture_output=True, text=True, check=True).stdout


@check("facts: SideStore 0.6.4's WireGuard switch is off by default, needs a restart, and serves Loopback's address")
def _():
    defaults = sidestore_at("0.6.4", "AltStore/Core/Extensions/UserDefaults+AltStore.swift")
    assert "#keyPath(UserDefaults.enableEMPforWireguard): false," in defaults
    view = sidestore_at("0.6.4", "SideStore/Views/Settings/Advanced/UserCustomizations/UserCustomizationsView.swift")
    assert 'title: "EMProxy (WireGuard) Server",\n                            subtitle: "Restart required to apply changes",' in view
    settings = sidestore_at("0.6.4", "AltStore/Settings/SettingsViewController.swift")
    assert 'vc.title = NSLocalizedString("User Customizations", comment: "")' in settings
    consts = sidestore_at("0.6.4", "SideStore/AppConstants.swift")
    assert 'static let address = "127.0.0.1"' in consts and "static let defaultPort: UInt16 = 51820" in consts
    assert "Endpoint = 127.0.0.1:51820" in read(SIBOOT + "/siboot/device/wireguard.py")     # the same address as siboot's Loopback
    setup = read(PY)
    assert 'Customizations > turn on \\"EMProxy (WireGuard) Server\\" and let' in setup and "off by default" in setup


@check("facts: iCTRL's pairing prompt lasts 60 s, its first start asks for three things, and its client's call takes JSON")
def _():
    assert "static let approvalTimeout: TimeInterval = 60" in read(ICTRL + "/iCTRLKit/AuthManager.swift")
    readme = read(ICTRL + "/README.md")
    for phrase in ("**Your device passcode.**", "**Notifications → Allow.**", "**Local Network → Allow.**",
                   "Certificates last **7 days**", "at most **3 sideloaded apps**", "SideStore itself counts as one",
                   "Minis is\nadditionally optimized for iCTRL", "**Use the latest SideStore release.**"):
        assert phrase in readme, phrase
    with zipfile.ZipFile(IPA) as z:
        client = z.read(setup_module()["CLIENT_IN_IPA"]).decode()
    assert 'c.add_argument("params", nargs="?", default="{}")' in client
    assert "out = rpc(args.method, json.loads(args.params))" in client
    methods = read(ICTRL + "/iCTRLKit/RPCMethod.swift")
    for name in ('"device_info"', '"screen_text"', '"launch_app"'):
        assert name in methods, name
    page = read(PAGE)
    assert "you have about a minute" in read(PY)
    assert "ictrl call launch_app '{\"bundle_id\":\"com.apple.Preferences\"}'" in page
    assert "written for" not in page and "written for" not in read(PY)


@check("facts: siboot's author says a restart puts the pairing service back on 49152, and 2.3.0 stopped short")
def _():
    nxt = UP + "/siboot_src/next/ashell/siboot/device/session.py"
    if not os.path.exists(nxt):
        return
    src = read(nxt)
    assert "remembered; restarting the device gives it 49152 again." in src
    assert "siboot 2.3.0 waited for 32 at a time, gave up after 90 s and so never" in src
    assert "said to join Wi-Fi though both Wi-Fi and the\n    loopback were on" in src
    assert "on mobile data alone every port does" in src
    assert "ports = [p for p in range(PAIRING_PORT + 1, 65536) if p != 62078 and p not in tried]" in src
    setup = read(PY)
    assert "range(FIRST_PORT + 1, LAST_PORT + 1) if p != 62078" in setup and "LAST_PORT = 65535" in setup
    assert "Cellular" not in setup and "Cellular" not in read(PAGE)
    assert "that puts it back on port 49152" in read(PAGE)


@check("facts: siboot 2.3.0 reads the saved port first, names the build in its run state, and needs iOS 27 and an Apple Account")
def _():
    session = read(SIBOOT + "/siboot/device/session.py")
    assert 'p = int(state.read_text("device-port").strip())' in session
    app = read(SIBOOT + "/siboot/app.py")
    assert 'self.i["run"] = dict(self._run(c["build"]), build=c["build"], name=name, running=True)' in app
    readme = read(SIBOOT + "/../README.md")
    assert "- An iPhone or iPad on **iOS 27 or later**" in readme and "- Your Apple Account (a free one works" in readme
    assert "curl -fsSL https://raw.githubusercontent.com/FrizzleM/siboot/main/ashell/install.sh | sh" in readme
    page = read(PAGE)
    assert "Needs iOS 27 or later, Wi-Fi, an Apple Account (a free one works)" in page
    for link, app_id in (("a-Shell", "1473805438"), ("a-Shell mini", "1543537943"), ("WireGuard", "1441195209")):
        assert "https://apps.apple.com/app/id%s" % app_id in readme and "https://apps.apple.com/app/id%s" % app_id in page, link
    web = read(SIBOOT + "/siboot/web.html")
    assert "In WireGuard, tap +, then Create from file or archive" in web and "secondary('Set up Loopback'" in web
    assert 'CONFIG_NAME = "Loopback.conf"' in read(SIBOOT + "/siboot/device/wireguard.py")


@check("facts: the Minis sizes, App ID counts and pre-release date the page gives are the release page's")
def _():
    m = setup_module()
    assert m["MINIS_SIZE"] == {"minis": "129 MB", "minis-basic": "124 MB"}
    page, setup = read(PAGE), read(PY)
    assert "(129 MB)" in page and "4 of the 10 App IDs" in page and "it takes 1" in page
    assert "Pre-release, published 13 Dec 2026." in page
    assert "4 of the 10 App IDs" in setup
    # Recorded from https://github.com/OpenMinis/OpenMinis/releases/tag/ios-v1.17-beta-build16 on 15 Dec 2026:
    # group-jit 134,945,046 bytes (129 MB), basic-jit 130,213,280 bytes (124 MB), released 13 Dec 15:41 UTC,
    # "免费 Apple ID 每 7 天最多 10 个 App ID ... group 占 4 个 App ID ... basic 占 1 个".
    assert m["MINIS"]["minis"][1] == "f6a8c071f9bd0c4ac44bf68b8b9fae6188e2c02dbc42f677b84b440235cc6dab"
    assert m["MINIS"]["minis-basic"][1] == "12f117af5f1257c984443c2c31e683a3c96e2543dd33fe75b2518be1bd9374a7"


REAL = os.path.join(HERE, "load_real.py")
if not os.path.isfile(REAL):
    REAL = os.path.join(HERE, "..", "real", "load_real.py")


@check("real siboot: the published 2.6.1 build and the 2.3.0 build both load through the setup, every call matching by signature")
def _():
    current = SIBOOT + "/bin/siboot.zip"
    r = run([sys.executable, REAL, PY, current])
    assert "REAL-BUILD CHECK PASSED" in r.stdout and "loaded siboot 2.6" in r.stdout, r.stdout + r.stderr
    assert "searches every port itself: True" in r.stdout, r.stdout
    old = os.path.join(tempfile.mkdtemp(prefix="ictrl-230-"), "siboot.zip")
    with open(old, "wb") as f:
        f.write(subprocess.run(["git", "-C", SIBOOT, "show", SIBOOT_230 + ":ashell/bin/siboot.zip"],
                               capture_output=True, check=True).stdout)
    try:
        r = run([sys.executable, REAL, PY, old])
        assert "REAL-BUILD CHECK PASSED" in r.stdout and "loaded siboot 2.3.0" in r.stdout, r.stdout + r.stderr
        assert "searches every port itself: False" in r.stdout, r.stdout
    finally:
        shutil.rmtree(os.path.dirname(old), ignore_errors=True)
    # What phones download today is that same file.
    import hashlib
    sha = hashlib.sha256(open(current, "rb").read()).hexdigest()
    assert "SHA256=" + sha in read(SIBOOT + "/install.sh")


@check("why: 3000 garbage, cut-off and hostile log lines never crash the diagnosis")
def _():
    import random
    m = setup_module()
    rng = random.Random(20261222)
    stamps = ["11:26:40.200Z", "99:99:99.999Z", "", "Z", "11:26:4", "\x00\x01", "::Z", "24:00:00.000Z", "-1:-1:-1Z"]
    bits = ["install: stopped: ", "install: stopped: " + NO_ROUTE_TEXT, "page: install", "install: done", "install: cancelled",
            "device: port ", "device: port x refused", "device: port 49152 refused", "held: iOS stopped a-Shell for ",
            "held: iOS stopped a-Shell for many s", "pair: paired with ", "device: searched ", "device: searched  ports in",
            "device: the pairing service answers on ", "wireguard: 127.0.0.1:51820 is taken", "siboot 2.4.0 starting on port 1",
            "device: 10.7.0.1:49152 did not answer (is the loopback on?)", "\ud83d\ude00", "%s %d %", "{}", "\t", " " * 300]
    folder = tempfile.mkdtemp(prefix="ictrl-fuzz-")
    path = os.path.join(folder, "siboot.log")
    try:
        for round_ in range(60):
            lines = []
            for _ in range(50):
                line = rng.choice(stamps) + rng.choice([" ", "", "  "]) + "".join(rng.choice(bits) for _ in range(rng.randint(0, 3)))
                lines.append(line[:rng.randint(0, len(line))] if rng.random() < 0.2 else line)
            if round_ % 2:
                lines.append("11:27:25.300Z install: stopped: " + rng.choice([NO_ROUTE_TEXT, "", "x" * 500, "Loopback isn't on."]))
            with open(path, "w", encoding="utf-8", errors="replace") as f:
                f.write("\n".join(lines).encode("utf-8", "replace").decode("utf-8", "replace"))
            entries = m["read_log"](path)
            attempt, message = m["last_stop"](entries)
            assert (attempt is None) == (message is None)
            if attempt is not None:
                out = m["explain"](attempt, message)
                assert out and all(isinstance(x, str) for x in out), out
                m["stop_facts"](attempt)
        with open(path, "wb") as f:                      # not text at all
            f.write(bytes(rng.randrange(256) for _ in range(4000)))
        m["last_stop"](m["read_log"](path))
        assert m["read_log"](os.path.join(folder, "missing.log")) == []
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@check("setup: an error nobody expected ends in one plain line and a next step, never a traceback")
def _():
    box = Sandbox()
    try:
        broken = os.path.join(box.home, "broken_setup.py")
        src = read(PY)
        marker = "def check():\n"
        assert src.count(marker) == 1
        with open(broken, "w") as f:
            f.write(src.replace(marker, marker + "    raise RuntimeError('boom\\nsecond line')\n"))
        r = run([sys.executable, broken, "check"], env=box.env())
        assert r.returncode == 1 and "Traceback" not in r.stdout + r.stderr, r.stdout + r.stderr
        assert "RuntimeError: boom second line" in r.stdout and "tap Install again" in r.stdout, r.stdout
        r = run([sys.executable, PY, "nonsense"], env=box.env())
        assert r.returncode == 2 and "ictrl-setup why" in r.stdout, r.stdout
        r = run([sys.executable, PY, "go", "extra"], env=box.env())
        assert r.returncode == 2, r.returncode
    finally:
        box.close()


@check("lint: ruff's bug rules, bandit's high findings and the page's script and markup are all clean")
def _():
    import shutil as sh
    if sh.which("ruff"):
        r = run(["ruff", "check", "--isolated", "--select", "F,E9,B,RET,PLE,ARG,A,PIE,ISC,ASYNC",
                 "--ignore", "ARG005,RET505,RET504", "--output-format", "concise", PY])
        assert r.returncode == 0, r.stdout
    if sh.which("bandit"):
        r = run(["bandit", "-q", "-lll", PY])
        assert r.returncode == 0, r.stdout
    if sh.which("vermin"):
        r = run(["vermin", "--no-tips", PY])
        assert "Minimum required versions: 3.7" in r.stdout or "Minimum required versions: 3.6" in r.stdout, r.stdout
    page = read(PAGE)
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    if sh.which("node"):
        for js in scripts:
            f = tempfile.NamedTemporaryFile("w", suffix=".js", delete=False)
            f.write(js)
            f.close()
            try:
                r = run(["node", "--check", f.name])
                assert r.returncode == 0, r.stderr
            finally:
                os.unlink(f.name)
    try:
        import html5lib
    except ImportError:
        return
    html5lib.HTMLParser(strict=True).parse(page)


def ashell_box(**kw):
    """A sandbox that looks like a-Shell: TERM_PROGRAM set, and stand-ins for
    its openurl and pbcopy commands that write down what they were given."""
    box = Sandbox(**kw)
    tools = os.path.join(box.home, "tools")
    os.makedirs(tools)
    for name, body in (("openurl", 'printf "%s\\n" "$1" >> "$ICTRL_SEEN/opened"\n'), ("pbcopy", 'cat > "$ICTRL_SEEN/clipboard"\n')):
        path = os.path.join(tools, name)
        with open(path, "w") as f:
            f.write("#!/bin/sh\n" + body)
        os.chmod(path, 0o755)
    box.shell = {"TERM_PROGRAM": "a-Shell", "PATH": tools + os.pathsep + os.environ.get("PATH", ""), "ICTRL_SEEN": box.home}
    box.opened = lambda: [x for x in read(os.path.join(box.home, "opened")).splitlines() if x] \
        if os.path.exists(os.path.join(box.home, "opened")) else []
    return box


@check("in a-Shell: the links handed to iOS are exactly SideStore's install link and the runner's start link")
def _():
    runner_link = "sidestore://install?url=https://github.com/OpenMinis/iCTRL/releases/download/v1.98.16/iCTRLUITests-Runner.ipa"
    minis_link = ("sidestore://install?url=https://github.com/OpenMinis/OpenMinis/releases/download/"
                  "ios-v1.17-beta-build16/Minis-1.17-16-%s-jit.ipa")
    box = ashell_box()
    try:
        r = box.setup("go", **box.shell)
        assert "STEP 3 of 4" in r.stdout and not r.stderr.strip(), r.stdout + r.stderr
        assert box.opened() == [runner_link], box.opened()
        r = box.setup("go", FAKE_MODE="runner", **box.shell)
        assert "Starting the runner" in r.stdout, r.stdout
        assert box.opened()[-1] == "ictrl://start?callback=ashell%3Aictrl-finish", box.opened()
        box.setup("minis", **box.shell)
        box.setup("minis-basic", **box.shell)
        assert box.opened()[-2:] == [minis_link % "group", minis_link % "basic"], box.opened()
        for link in box.opened():
            assert " " not in link and "\n" not in link and link.isascii(), link
        # The callback is a command a-Shell has: the setup installed it under the very names iCTRL calls back with.
        names = sorted(os.listdir(os.path.join(box.docs, "bin")))
        for name in ("ictrl", "ictrl-setup", "ictrl-finish", "ictrl-finish?status=ready", "ictrl-finish?status=failed"):
            assert name in names and os.access(os.path.join(box.docs, "bin", name), os.X_OK), (name, names)
    finally:
        box.close()
    m = setup_module()
    assert urllib.parse.unquote(m["START_URL"].split("callback=")[1]) == "ashell:ictrl-finish"


@check("in a-Shell: why puts the log lines on the clipboard, without siboot's Apple Account lines")
def _():
    box = ashell_box(sidestore=False)
    with open(os.path.join(box.docs, ".siboot", "siboot.log"), "w", encoding="utf-8") as f:
        f.write(WHY_LOGS["later"][0])
    try:
        r = box.setup("why", **box.shell)
        clip = read(os.path.join(box.home, "clipboard"))
        assert "log lines behind this are on your clipboard" in r.stdout, r.stdout
        assert "install: stopped: Apple rejected" in clip and "pair-verify ok" in clip, clip
        assert "gsa:" not in clip and "anisette" not in clip, clip
        assert "The %d log lines" % len(clip.strip().splitlines()) in r.stdout, (r.stdout, clip)
    finally:
        box.close()


class Download(BaseHTTPRequestHandler):
    """Serves the runner package badly, in the way the path's first part names."""

    def do_GET(self):
        how = self.path.split("/")[1]
        good = open(IPA, "rb").read()
        if how == "missing":
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif how == "wrong":
            body = b"not the runner" * 100
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif how == "cut":
            self.send_response(200)
            self.send_header("Content-Length", str(len(good)))
            self.end_headers()
            self.wfile.write(good[:5000])
            self.wfile.flush()
            self.connection.close()
        elif how == "junk":
            self.wfile.write(b"this is not HTTP at all\r\n\r\n")
        else:
            self.send_response(200)
            self.send_header("Content-Length", str(len(good)))
            self.end_headers()
            self.wfile.write(good)

    def log_message(self, *a):
        pass


@check("setup: a missing, wrong, cut-off or garbled download is refused, nothing is kept, and a good one is taken")
def _():
    server = HTTPServer(("127.0.0.1", 0), Download)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    src = read(PY)
    base = '"https://github.com/OpenMinis/iCTRL/releases/download/" + RELEASE + "/"'
    assert src.count("BASE = " + base) == 1
    box = Sandbox()
    kept = os.path.join(box.work, "iCTRLUITests-Runner.ipa")
    try:
        wants = {"missing": "The download failed (HTTP Error 404", "wrong": "CHECKSUM MISMATCH",
                 "cut": "CHECKSUM MISMATCH", "junk": "The download failed ("}
        for how, phrase in wants.items():
            os.remove(kept) if os.path.exists(kept) else None
            copy = os.path.join(box.home, "dl_setup.py")
            with open(copy, "w") as f:
                f.write(src.replace("BASE = " + base, 'BASE = "http://127.0.0.1:%d/%s/"' % (server.server_address[1], how)))
            r = run([sys.executable, copy, "go"], env=box.env())
            assert phrase in r.stdout and r.returncode == 1, (how, r.returncode, r.stdout, r.stderr)
            assert "Traceback" not in r.stdout + r.stderr and "tap Install again" in r.stdout, (how, r.stdout, r.stderr)
            assert not os.path.exists(kept) and not os.path.exists(kept + ".part"), (how, os.listdir(box.work))
        with open(copy, "w") as f:
            f.write(src.replace("BASE = " + base, 'BASE = "http://127.0.0.1:%d/good/"' % server.server_address[1]))
        r = run([sys.executable, copy, "go"], env=box.env())
        assert "checksum OK." in r.stdout and os.path.isfile(kept), r.stdout + r.stderr
    finally:
        server.shutdown()
        server.server_close()
        box.close()


@check("setup: Ctrl-C ends in one line and status 130, never a traceback")
def _():
    box = Sandbox()
    try:
        copy = os.path.join(box.home, "stop_setup.py")
        marker = "def check():\n"
        with open(copy, "w") as f:
            f.write(read(PY).replace(marker, marker + "    raise KeyboardInterrupt\n"))
        r = run([sys.executable, copy, "check"], env=box.env())
        assert r.returncode == 130 and "Stopped." in r.stdout and "Traceback" not in r.stdout + r.stderr, r.stdout + r.stderr
    finally:
        box.close()


@check("setup: a package with the wrong checksum is refused and deleted")
def _():
    server = HTTPServer(("127.0.0.1", 0), Download)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    box = Sandbox()
    kept = os.path.join(box.work, "iCTRLUITests-Runner.ipa")
    try:
        base = '"https://github.com/OpenMinis/iCTRL/releases/download/" + RELEASE + "/"'
        src = read(PY).replace(setup_module()["RUNNER_SHA256"], "0" * 64)
        assert src.count("BASE = " + base) == 1
        bad = os.path.join(box.home, "bad_setup.py")
        with open(bad, "w") as f:               # the real package, served from here, against a pinned checksum it does not have
            f.write(src.replace("BASE = " + base, 'BASE = "http://127.0.0.1:%d/good/"' % server.server_address[1]))
        with open(kept, "ab") as f:
            f.write(b"tampered")
        r = run([sys.executable, bad, "go"], env=box.env())
        assert "CHECKSUM MISMATCH" in r.stdout and r.returncode == 1, r.stdout + r.stderr
        assert "expected " + "0" * 64 in r.stdout and "got      " + setup_module()["RUNNER_SHA256"] in r.stdout, r.stdout
        assert not os.path.exists(kept + ".part")
        assert open(kept, "rb").read().endswith(b"tampered"), "the refused download replaced the file"
    finally:
        server.shutdown()
        server.server_close()
        box.close()


@check("setup: with the runner up it pairs, keeps the key in Documents, and never touches the real home")
def _():
    box = Sandbox()
    try:
        with FakeRunner():
            r = box.setup("finish")
            assert "Pairing." in r.stdout and "paired" in r.stdout and "checkdev" in r.stdout, r.stdout + r.stderr
            # The same tap goes on to Minis, once: SideStore opens with its free-account package.
            assert "STEP 4 of 4: Minis" in r.stdout and "Minis-1.17-16-group-jit.ipa" in r.stdout, r.stdout
            assert r.stdout.index("iCTRL is installed, running and paired") < r.stdout.index("STEP 4 of 4")
            assert os.path.isfile(os.path.join(box.work, "minis-offered"))
            assert '"name": "Stand-in iPhone"' in r.stdout and "Pairing." in r.stdout, r.stdout
            r = box.setup("finish")
            assert "Pairing." not in r.stdout, r.stdout          # the kept key is used, no second pairing
            assert "STEP 4" not in r.stdout and "opened in SideStore earlier" in r.stdout and "ictrl-setup minis-basic" in r.stdout, r.stdout
            assert os.path.isfile(os.path.join(box.work, ".ictrl", "token.json"))
            assert not os.path.exists(os.path.join(box.home, ".ictrl"))
            box.setup("go", FAKE_MODE="fail")
            r = run([sys.executable, os.path.join(box.docs, "bin", "ictrl-finish?status=ready")], env=box.env())
            assert "Test call (device_info):" in r.stdout, r.stdout + r.stderr
            r = box.setup("go")
            assert "Test call (device_info):" in r.stdout and "STEP" not in r.stdout, r.stdout
        r = box.setup("check")
        assert r.returncode == 1 and "Nothing is answering" in r.stdout
    finally:
        box.close()


@check("one Python for every command, as in a-Shell: HOME, argv, stdout and the import path come back unchanged")
def _():
    box = Sandbox()
    probe = r'''
import os, runpy, sys, io, contextlib
docs = os.environ["ICTRL_SETUP_DOCS"]
home, argv, out = os.environ["HOME"], list(sys.argv), sys.stdout
def cmd(path, *args):
    sys.argv = [path] + list(args)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            runpy.run_path(path, run_name="__main__")
    except SystemExit:
        pass
    finally:
        sys.argv = list(argv)
    assert os.environ["HOME"] == home, ("HOME changed by", path, args, os.environ["HOME"])
    assert sys.stdout is out, ("stdout changed by", path, args)
    return buf.getvalue()
setup = %r
for _ in range(3):
    cmd(setup, "go")
cmd(setup, "finish")
cmd(setup, "check")
cmd(setup, "minis")
for name in ("ictrl", "ictrl-setup", "ictrl-finish", "ictrl-finish?status=ready"):
    cmd(os.path.join(docs, "bin", name), *(["list"] if name == "ictrl" else ["check"] if name == "ictrl-setup" else []))
zips = [p for p in sys.path if "siboot-" in p]
assert len(zips) <= 1, zips
assert "SIBOOT_PROBE" not in os.environ
print("probe ok")
''' % PY
    try:
        with FakeRunner():
            r = run([sys.executable, "-c", probe], env=box.env())
        assert r.returncode == 0 and "probe ok" in r.stdout, r.stdout[-600:] + r.stderr[-900:]
    finally:
        box.close()


@check("setup: the Minis commands hand SideStore the developer's own package names")
def _():
    box = Sandbox()
    try:
        a, b = box.setup("minis").stdout, box.setup("minis-basic").stdout
        assert "Minis-1.17-16-group-jit.ipa" in a and "ictrl-setup minis-basic" in a
        assert "Minis-1.17-16-basic-jit.ipa" in b and "ictrl-setup minis-basic" not in b
        assert box.setup("nonsense").returncode == 2 and box.setup("go", "extra").returncode == 2
    finally:
        box.close()


# ------------------------------------------------------------ 2.13 additions

def ictrl_methods():
    """iCTRL's methods and each one's parameters {name: required}, from its source."""
    src = read(ICTRL + "/iCTRLKit/RPCMethod.swift")
    out = {}
    for block in src.split("RPCMethodDef(")[1:]:
        name = re.search(r'name: "([^"]+)"', block).group(1)
        out[name] = {m.group(1): m.group(2) == "true"
                     for m in re.finditer(r'RPCParamDef\(name: "([^"]+)", type: "[^"]+", required: (true|false)', block)}
    return out


def wrapper_short(box):
    """The installed ictrl command's own `short` function, and where it keeps its files."""
    src = read(os.path.join(box.docs, "bin", "ictrl"))
    head = src[:src.index('home = os.environ.get("HOME")')]
    ns = {"__name__": "ictrl_wrapper_for_checks"}
    exec(compile(head, "ictrl", "exec"), ns)
    return ns["short"], ns["work"]


@check("ictrl: each short form becomes the client's own call, with a method and parameters iCTRL has")
def _():
    box = Sandbox()
    j = json.dumps
    try:
        box.setup("go", FAKE_MODE="fail")
        short, work = wrapper_short(box)
        assert work == box.work, work
        table = {
            ("tap", "Settings"): ["call", "tap_element", j({"element_id": "Settings"})],
            ("tap", "120", "300.5"): ["call", "tap", j({"x": 120.0, "y": 300.5})],
            ("type", "hello there"): ["call", "type", j({"text": "hello there"})],
            ("home",): ["call", "home", "{}"],
            ("open", "https://example.com/a?b=1"): ["call", "open_url", j({"url": "https://example.com/a?b=1"})],
            ("launch", "com.apple.Preferences"): ["call", "launch_app", j({"bundle_id": "com.apple.Preferences"})],
            ("text",): ["call", "screen_text", "{}"],
            ("info",): ["call", "device_info", "{}"],
            ("screenshot",): ["shot", os.path.join(box.docs, "screenshot.jpg")],
            ("screenshot", "/x/y.jpg"): ["shot", "/x/y.jpg"],
            ("--host", "127.0.0.1:8200", "tap", "OK"): ["--host", "127.0.0.1:8200", "call", "tap_element", j({"element_id": "OK"})],
            # a label that is two numbers apart is still a label; the client's own forms and anything else pass through
            ("tap", "12", "noon"): ["tap", "12", "noon"],
            ("call", "tap", '{"x":1,"y":2}'): ["call", "tap", '{"x":1,"y":2}'],
            ("pair", "--plain", "--name", "a-Shell"): ["pair", "--plain", "--name", "a-Shell"],
            ("list",): ["list"], ("shot", "a.jpg"): ["shot", "a.jpg"], ("scan",): ["scan"],
            ("tap",): ["tap"], ("type", "a", "b"): ["type", "a", "b"], ("home", "x"): ["home", "x"], (): [],
        }
        methods = ictrl_methods()
        for typed, want in table.items():
            got = short(list(typed))
            assert got == want, (typed, got, want)
            if "call" in got and typed[0] != "call":
                method, params = got[got.index("call") + 1], json.loads(got[got.index("call") + 2])
                assert method in methods, method
                assert set(params) <= set(methods[method]), (method, params, methods[method])
                missing = [k for k, needed in methods[method].items() if needed and k not in params]
                assert not missing, (method, missing)
        # the client has the subcommands and the default address the short forms lean on
        with zipfile.ZipFile(IPA) as z:
            client = z.read(setup_module()["CLIENT_IN_IPA"]).decode()
        assert 'ap.add_argument("--host", default="127.0.0.1:8200")' in client
        assert 'sub.add_parser("shot"' in client and 'c.add_argument("params", nargs="?", default="{}")' in client
        # and through the real client to a stand-in runner
        with FakeRunner():
            assert box.setup("finish").returncode == 0
            tool = os.path.join(box.docs, "bin", "ictrl")
            for typed, method, params in ((["tap", "Settings"], "tap_element", {"element_id": "Settings"}),
                                          (["type", "hi"], "type", {"text": "hi"}), (["home"], "home", {})):
                r = run([sys.executable, tool] + typed, env=box.env())
                assert r.returncode == 0 and '"method": "%s"' % method in r.stdout, (typed, r.stdout, r.stderr)
                answer = json.loads(r.stdout[r.stdout.index("{"):])
                assert answer["result"]["params"] == params, (typed, answer)
    finally:
        box.close()


def at(box, name, when):
    with open(os.path.join(box.work, name), "w") as f:
        f.write("%d\n" % when)


@check("status: one screen that follows the phone's state, with dates only where they are known")
def _():
    import socket
    import time
    now = time.time()
    box = Sandbox(siboot=False)
    try:
        out = box.setup("status").stdout
        for line in ("ictrl-setup 2.17, runner package v1.98.16", "siboot      not installed", "SideStore   not installed yet",
                     "Runner      not answering on 127.0.0.1:8200", "Minis       not handed to SideStore yet",
                     "Next        tap Install / Continue"):
            assert line in out, (line, out)
        assert "Traceback" not in out and "certificate" not in out, out
    finally:
        box.close()
    box = Sandbox()
    record = os.path.join(box.docs, ".siboot", "installed.json")
    try:
        cases = ((now + 5.2 * 86400, "certificate runs out in 5 days", False), (now + 1.5 * 86400, "runs out in 1 day", True),
                 (now + 3600, "runs out today", True), (now - 2.5 * 86400, "ran out 2 days ago", False),
                 (0, "SideStore   installed by siboot\n", False), ("soon", "SideStore   installed by siboot\n", False))
        for expires, phrase, nudge in cases:
            with open(record, "w") as f:
                json.dump([{"bundle_id": "com.SideStore.SideStore.ABC123", "name": "SideStore", "expires": expires}], f)
            out = box.setup("status").stdout
            assert phrase in out and "siboot      9.9.9 installed" in out, (expires, out)
            assert ("refresh it now: siboot refresh" in out) == nudge, (expires, out)
        os.remove(record)
        box.setup("have-sidestore")
        assert "installed (you said so)" in box.setup("status").stdout
        for junk in ("not json", '{"a": 1}', '[1, "x", null]', '[{"name": null, "bundle_id": 7, "expires": "x"}]'):
            with open(record, "w") as f:
                f.write(junk)
            r = box.setup("status")
            assert r.returncode == 0 and "Traceback" not in r.stdout + r.stderr and "SideStore   installed (you said so)" in r.stdout, (junk, r.stdout, r.stderr)
        os.remove(record)
        at(box, "runner-offered", now - 3.2 * 86400)
        at(box, "minis-offered", now - 86400 * 1.1)
        out = box.setup("status").stdout
        assert "handed to SideStore 3 days ago; its 7-day certificate" in out and "runs out in 3 days unless SideStore refreshed" in out, out
        assert "Minis       handed to SideStore 1 day ago" in out, out
        at(box, "runner-offered", now - 9 * 86400)
        assert "ran out 2 days ago unless SideStore refreshed" in box.setup("status").stdout
        for junk in ("", "abc", "-5 x", "9" * 40):
            with open(os.path.join(box.work, "runner-offered"), "w") as f:
                f.write(junk)
            r = box.setup("status")
            assert r.returncode == 0 and "Traceback" not in r.stdout + r.stderr, (junk, r.stdout, r.stderr)
        # Loopback's port, bound the way siboot binds it
        held = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        held.bind(("127.0.0.1", 0))
        port = str(held.getsockname()[1])
        try:
            assert "port %s held by another app" % port in box.setup("status", ICTRL_LOOPBACK_PORT=port).stdout
        finally:
            held.close()
        assert "port %s free for siboot" % port in box.setup("status", ICTRL_LOOPBACK_PORT=port).stdout
        build = os.path.join(box.docs, ".siboot", "app", "siboot-9.9.9.zip")
        good = open(build, "rb").read()
        with open(build, "wb") as f:
            f.write(b"this is not a zip")
        r = box.setup("status")
        assert "siboot      ? installed" in r.stdout and "Traceback" not in r.stdout + r.stderr, r.stdout + r.stderr
        with open(build, "wb") as f:
            f.write(good)
        with FakeRunner():
            out = box.setup("status").stdout
            assert "answering on 127.0.0.1:8200, not paired yet" in out and "Disk image  mounted" in out, out
            box.setup("finish")
            out = box.setup("status").stdout
            assert "answering on 127.0.0.1:8200, paired with a-Shell" in out and "Next        nothing: it is running" in out, out
    finally:
        box.close()


@check("facts: siboot records a certificate's end in seconds, binds Loopback's port plainly, and has refresh and openjit")
def _():
    install = read(SIBOOT + "/siboot/install.py")
    assert '"expires": 0' in install and "expires = _unix(p.get(\"ExpirationDate\"))" in install
    assert "return calendar.timegm(v.utctimetuple())" in install
    assert "state.write_private(_registry(), json.dumps([e.json() for e in entries], indent=2))" in install
    wg = read(SIBOOT + "/siboot/device/wireguard.py")
    assert 'HOST, PORT = "127.0.0.1", 51820' in wg and "socket.socket(socket.AF_INET, socket.SOCK_DGRAM)" in wg
    assert "SO_REUSE" not in wg and "while another app holds the port" in wg
    assert "LOOPBACK_PORT = int(os.environ.get(\"ICTRL_LOOPBACK_PORT\") or 51820)" in read(PY)
    main = read(SIBOOT + "/siboot/main.py")
    assert "siboot refresh  refresh your apps" in main and "siboot openjit APP [script]" in main and "def open_jit(name, script, there):" in main
    assert 'VERSION = "2.6.1"' in read(SIBOOT + "/siboot/__init__.py")
    assert "def open_jit" not in siboot_at(SIBOOT_230, "siboot/main.py")
    net = read(SIBOOT + "/siboot/pairing/netinfo.py")
    assert "def mobile_only(self):" in net and "def links():\n    return links_of(run_ifconfig()[0])" in net
    old = siboot_at(SIBOOT_230, "siboot/pairing/netinfo.py")            # 2.3.0 has the same check
    assert "def mobile_only(self):" in old and "def links():" in old
    # SideStore 0.6.4's action for the weekly refresh the page describes
    assert "<string>Refresh All Apps</string>" in sidestore_at("0.6.4", "AltStore/Intents/Legacy/Intents.intentdefinition")
    assert "<string>RefreshAllIntent</string>" in sidestore_at("0.6.4", "AltStore/Info.plist")


@check("setup: on mobile data alone, or with Loopback's port held, the tap stops with the one thing to do")
def _():
    import socket
    import time
    box = Sandbox(sidestore=False)
    try:
        plain_siboot(box)
        r = box.setup("go", FAKE_LINKS="mobile")
        assert r.returncode == 1 and "mobile data without Wi-Fi" in r.stdout and "Join Wi-Fi" in r.stdout, r.stdout
        assert "STEP 1" not in r.stdout and "[stand-in siboot ran]" not in r.stdout, r.stdout
    finally:
        box.close()
    box = Sandbox()
    try:
        r = box.setup("go", FAKE_LINKS="mobile")
        assert r.returncode == 1 and "mobile data without Wi-Fi" in r.stdout and "STEP 3" not in r.stdout, r.stdout
        held = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        held.bind(("127.0.0.1", 0))
        port = str(held.getsockname()[1])
        try:
            start = time.time()
            r = box.setup("go", ICTRL_LOOPBACK_PORT=port)
            assert r.returncode == 1 and "Another app holds Loopback's port (%s)" % port in r.stdout, r.stdout
            assert "Swipe SideStore away" in r.stdout and "STEP 3" not in r.stdout and 5 < time.time() - start < 20, r.stdout
        finally:
            held.close()
        r = box.setup("go", ICTRL_LOOPBACK_PORT=port)
        assert "STEP 3 of 4" in r.stdout and os.path.isfile(os.path.join(box.work, "runner-offered")), r.stdout
        # a siboot build laid out without that module is not held up by this
        app = os.path.join(box.docs, ".siboot", "app")
        with zipfile.ZipFile(os.path.join(app, "siboot-9.9.9.zip"), "w") as z:
            for name, text in FAKE.items():
                if "pairing" not in name:
                    z.writestr(name, text)
        assert "STEP 3 of 4" in box.setup("go", FAKE_LINKS="mobile").stdout
    finally:
        box.close()


@check("setup: too little free space stops a download before it starts, and a download shows how far it is")
def _():
    server = HTTPServer(("127.0.0.1", 0), Download)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    src = read(PY)
    base = '"https://github.com/OpenMinis/iCTRL/releases/download/" + RELEASE + "/"'
    box = Sandbox()
    kept = os.path.join(box.work, "iCTRLUITests-Runner.ipa")
    copy = os.path.join(box.home, "dl_setup.py")
    try:
        os.remove(kept)
        with open(copy, "w") as f:
            f.write(src.replace("BASE = " + base, 'BASE = "http://127.0.0.1:%d/good/"' % server.server_address[1]))
        r = run([sys.executable, copy, "go"], env=box.env(ICTRL_FREE_MB="20"))
        assert r.returncode == 1 and "Only 20 MB are free" in r.stdout and "Downloading" not in r.stdout, r.stdout
        assert not os.path.exists(kept) and not os.path.exists(kept + ".part")
        r = run([sys.executable, copy, "go"], env=box.env(ICTRL_FREE_MB="5000"))
        size = os.path.getsize(IPA) // 1048576
        marks = re.findall(r"^  (\d+)% of (\d+) MB$", r.stdout, re.M)
        assert marks == [(str(p), str(max(1, size))) for p in (20, 40, 60, 80)], (marks, r.stdout[:600])
        assert os.path.getsize(IPA) < 3 << 20, "the runner package is small: the setup must not call it large"
        assert "80 MB" not in read(PY) and "76 MB" not in read(PY) + read(PAGE)
        assert "checksum OK." in r.stdout and os.path.isfile(kept), r.stdout
    finally:
        server.shutdown()
        server.server_close()
        box.close()


def io_zip(files):
    import io
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


class Releases(BaseHTTPRequestHandler):
    """GitHub as the runner update sees it: the tag list, a release's asset list, the download."""
    tags = ["v1.98.15", "v1.98.16"]
    digest = None           # what the asset list says for the runner package
    body = b""              # what the download gives
    sums = None             # the Minis release's checksum list, or None for a 404
    asked = []              # the downloads asked for
    api = None              # the asset list word for word, when a test wants a broken one
    mtags = ["ios-v1.17-beta-build15", "ios-v1.17-beta-build16"]     # the Minis project's tags

    def do_GET(self):
        cls = type(self)
        if self.path.startswith("/tags"):
            lines = ["001e# service=git-upload-pack", "0000"]
            for i, tag in enumerate(cls.tags + ["v9.0.0-beta", "ios-v1.17-beta-build16", "v1.2"]):
                lines.append("%040x refs/tags/%s" % (i + 1, tag))
                lines.append("%040x refs/tags/%s^{}" % (i + 100, tag))
            body, kind = "\n".join(lines).encode(), "application/x-git-upload-pack-advertisement"
        elif self.path.startswith("/api/") and cls.api is not None:
            body, kind = cls.api.encode(), "application/json"
        elif self.path.startswith("/api/"):
            asset = {"name": "iCTRLUITests-Runner.ipa", "size": len(cls.body)}
            if cls.digest is not None:
                asset["digest"] = cls.digest
            body, kind = json.dumps({"tag_name": self.path[5:], "assets": [{"name": "iCTRL.ipa", "digest": "sha256:" + "0" * 64},
                                                                           asset]}).encode(), "application/json"
        elif self.path.startswith("/mtags"):
            lines = ["001e# service=git-upload-pack", "0000"]
            for i, tag in enumerate(cls.mtags + ["android-v9.9-build99", "v3.0"]):
                lines.append("%040x refs/tags/%s" % (i + 1, tag))
                lines.append("%040x refs/tags/%s^{}" % (i + 100, tag))
            body, kind = "\n".join(lines).encode(), "application/x-git-upload-pack-advertisement"
        elif self.path.startswith("/dl/") and self.path.endswith("/SHA256SUMS.txt") and cls.sums is not None:
            body, kind = cls.sums.encode(), "text/plain"
        elif self.path.startswith("/dl/") and not self.path.endswith("/SHA256SUMS.txt"):
            cls.asked.append(self.path)
            body, kind = cls.body, "application/octet-stream"
        elif self.path.startswith("/sums") and cls.sums is not None:
            body, kind = cls.sums.encode(), "text/plain"
        else:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def releases():
    server = HTTPServer(("127.0.0.1", 0), Releases)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    root = "http://127.0.0.1:%d" % server.server_address[1]
    Releases.tags, Releases.digest, Releases.body, Releases.sums = ["v1.98.15", "v1.98.16"], None, b"", None
    Releases.api, Releases.asked = None, []
    Releases.mtags = ["ios-v1.17-beta-build15", "ios-v1.17-beta-build16"]
    return server, root, {"ICTRL_RELEASES": "%s/tags %s/api/ %s/dl/" % (root, root, root), "ICTRL_OFFLINE": "",
                          "ICTRL_MINIS_RELEASES": "%s/mtags %s/dl/" % (root, root)}


@check("update-runner: only a newer release whose published checksum the download matches is taken; anything else changes nothing")
def _():
    server, root, env = releases()
    box = ashell_box()
    env.update(box.shell)
    pinned = open(IPA, "rb").read()
    kept = os.path.join(box.work, "iCTRLUITests-Runner.ipa")
    note = os.path.join(box.work, "runner.json")
    m = setup_module()

    def unchanged():
        assert not os.path.exists(note) and open(kept, "rb").read() == pinned, os.listdir(box.work)
        assert not os.path.exists(os.path.join(box.work, "runner-new.ipa")) and not os.path.exists(os.path.join(box.work, "runner-new.ipa.part"))
        assert box.opened() == [], box.opened()
    try:
        box.setup("go", FAKE_MODE="fail", **box.shell)
        r = box.setup("update-runner", **env)
        assert r.returncode == 0 and "v1.98.16 is the newest. Nothing to do." in r.stdout, r.stdout + r.stderr
        unchanged()
        Releases.tags = ["v1.98.16", "v1.99.0", "v1.100.2", "v1.98.9"]     # 1.100.2 is the newest by number, not by spelling
        r = box.setup("update-runner", **env)
        assert r.returncode == 1 and "v1.100.2 is out, but GitHub gave no checksum" in r.stdout and "Nothing changed" in r.stdout, r.stdout
        unchanged()
        for bad in ("sha256:xyz", "md5:" + "a" * 32, "", 7):
            Releases.digest = bad
            r = box.setup("update-runner", **env)
            assert r.returncode == 1 and "gave no checksum" in r.stdout, (bad, r.stdout)
            unchanged()
        for broken in ("not json", "[]", '{"assets": "none"}', '{"assets": [5, null, "x"]}', '{"assets": [{"name": 5}]}',
                       '{"message": "API rate limit exceeded"}', ""):
            Releases.api = broken
            r = box.setup("update-runner", **env)
            assert r.returncode == 1 and "gave no checksum" in r.stdout and "Traceback" not in r.stdout + r.stderr, (broken, r.stdout, r.stderr)
            unchanged()
        Releases.api = None
        newer = io_zip({m["CLIENT_IN_IPA"]: b"print('the newer client')\n", "Payload/x": b"y" * 5000})
        Releases.body, Releases.digest = newer, "sha256:" + "ab" * 32
        r = box.setup("update-runner", **env)
        assert r.returncode == 1 and "CHECKSUM MISMATCH" in r.stdout and "Staying on v1.98.16" in r.stdout, r.stdout
        unchanged()
        empty = io_zip({"Payload/x": b"y"})
        Releases.body, Releases.digest = empty, "sha256:" + hashlib.sha256(empty).hexdigest()
        r = box.setup("update-runner", **env)
        assert r.returncode == 1 and "has no client inside" in r.stdout, r.stdout
        unchanged()
        Releases.body, Releases.digest = b"not a zip at all", "sha256:" + hashlib.sha256(b"not a zip at all").hexdigest()
        assert "has no client inside" in box.setup("update-runner", **env).stdout
        unchanged()
        r = box.setup("update-runner", ICTRL_FREE_MB="20", **env)
        assert r.returncode == 1 and "Only 20 MB are free" in r.stdout, r.stdout
        unchanged()
        dead = dict(env, ICTRL_RELEASES="http://127.0.0.1:9/tags http://127.0.0.1:9/api/ http://127.0.0.1:9/dl/")
        r = box.setup("update-runner", **dead)
        assert r.returncode == 1 and "can't be read right now. Nothing changed." in r.stdout, r.stdout
        unchanged()
        # a change that can't be finished is undone: the note is not written, so the tested package is what counts
        Releases.body, Releases.digest = newer, "sha256:" + hashlib.sha256(newer).hexdigest()
        os.mkdir(note)
        r = box.setup("update-runner", **env)
        assert r.returncode == 1 and "could not be put in place" in r.stdout and "ictrl-setup runner" in r.stdout, r.stdout + r.stderr
        assert "Traceback" not in r.stdout + r.stderr and box.opened() == [], r.stdout + r.stderr
        assert "runner package v1.98.16\n" in box.setup("status", ICTRL_OFFLINE="1").stdout
        os.rmdir(note)
        shutil.copy(IPA, kept)
        unchanged()
        # the good one
        r = box.setup("update-runner", **env)
        assert r.returncode == 0 and "The runner package is now v1.100.2" in r.stdout and "tested with v1.98.16 only" in r.stdout, r.stdout + r.stderr
        assert json.load(open(note)) == {"release": "v1.100.2", "sha256": hashlib.sha256(newer).hexdigest()}
        assert open(kept, "rb").read() == newer and read(os.path.join(box.work, "ictrl_rpc.py")) == "print('the newer client')\n"
        assert box.opened() == ["sidestore://install?url=%s/dl/v1.100.2/iCTRLUITests-Runner.ipa" % root], box.opened()
        out = box.setup("status", **env).stdout
        assert "runner package v1.100.2 (newer than the tested v1.98.16)" in out and "is out" not in out, out
        r = box.setup("go", FAKE_MODE="fail", **env)             # the followed package is kept, not replaced by the pinned one
        assert "Downloading" not in r.stdout and open(kept, "rb").read() == newer, r.stdout
        assert "v1.100.2 is the newest" in box.setup("update-runner", **env).stdout
        r = box.setup("runner", **env)                           # handing it over again hands over the followed one
        assert r.returncode == 0 and "the runner (v1.100.2)" in r.stdout and "Downloading" not in r.stdout, r.stdout + r.stderr
        assert box.opened()[-1] == "sidestore://install?url=%s/dl/v1.100.2/iCTRLUITests-Runner.ipa" % root, box.opened()
        # and back
        r = box.setup("pinned-runner", **env)
        assert "Back to the tested runner, v1.98.16" in r.stdout and not os.path.exists(note), r.stdout
        assert "Already on the tested runner" in box.setup("pinned-runner", **env).stdout
        # a note someone tampered with is not believed
        for junk in ('{"release": "../../evil", "sha256": "%s"}' % ("a" * 64), '{"release": "v2.0", "sha256": "short"}',
                     '["v2.0"]', "not json", '{"release": 5, "sha256": 6}', '{"release": "v2.0\\n", "sha256": "%s"}' % ("a" * 64)):
            with open(note, "w") as f:
                f.write(junk)
            out = box.setup("status", ICTRL_OFFLINE="1").stdout
            assert "runner package v1.98.16\n" in out, (junk, out)
    finally:
        server.shutdown()
        server.server_close()
        box.close()


@check("setup: a newer iCTRL release is mentioned in one line, looked up at most once a day, and never when offline")
def _():
    server, root, env = releases()
    box = Sandbox()
    try:
        Releases.tags = ["v1.98.16", "v1.99.0"]
        out = box.setup("status", **env).stdout
        assert "iCTRL v1.99.0 is out (this uses v1.98.16). To move to it: ictrl-setup update-runner" in out, out
        assert "is out" not in box.setup("status", **env).stdout            # asked once today
        at(box, "release-checked", __import__("time").time() - 90000)
        assert "v1.99.0 is out" in box.setup("status", **env).stdout
        os.remove(os.path.join(box.work, "release-checked"))
        assert "is out" not in box.setup("status", **dict(env, ICTRL_OFFLINE="1")).stdout
        assert not os.path.exists(os.path.join(box.work, "release-checked"))
        Releases.tags = ["v1.98.16"]
        assert "is out" not in box.setup("status", **env).stdout
        os.remove(os.path.join(box.work, "release-checked"))
        dead = dict(env, ICTRL_RELEASES="http://127.0.0.1:9/tags http://127.0.0.1:9/api/ http://127.0.0.1:9/dl/")
        r = box.setup("status", **dead)
        assert r.returncode == 0 and "is out" not in r.stdout and "Traceback" not in r.stdout + r.stderr, r.stdout + r.stderr
    finally:
        server.shutdown()
        server.server_close()
        box.close()


@check("minis: SideStore is opened only while the release's own checksum list still gives the recorded checksum")
def _():
    server, root, env = releases()
    m = setup_module()
    name, digest = m["MINIS"]["minis"]
    basic, basic_digest = m["MINIS"]["minis-basic"]
    link = "sidestore://install?url=" + m["MINIS_BASE"]
    env["ICTRL_MINIS_SUMS"] = root + "/sums"
    box = ashell_box()
    env.update(box.shell)
    try:
        Releases.sums = "%s  %s\n%s  %s\n%s  other.ipa\n" % (basic_digest, basic, digest, name, "0" * 64)
        r = box.setup("minis", **env)
        assert r.returncode == 0 and "the release's checksum list still says the same" in r.stdout, r.stdout + r.stderr
        assert box.opened() == [link + name] and os.path.isfile(os.path.join(box.work, "minis-offered"))
        os.remove(os.path.join(box.work, "minis-offered"))
        for sums in ("%s  %s\n" % ("f" * 64, name), "%s  %s\n" % (basic_digest, basic), "", "%s *%s\n" % ("e" * 64, name)):
            Releases.sums = sums
            r = box.setup("minis", **env)
            assert r.returncode == 1 and "Stopped: the Minis release no longer lists the checksum" in r.stdout, (sums, r.stdout)
            assert "ictrl-setup minis-verified" in r.stdout and box.opened() == [link + name], (sums, box.opened())
            assert not os.path.exists(os.path.join(box.work, "minis-offered"))
        Releases.sums = "%s *%s\n" % (digest.upper(), name)             # sha256sum's binary mark, and capitals
        assert box.setup("minis", **env).returncode == 0
        Releases.sums = None                                             # the list can't be read: said, and it goes on
        r = box.setup("minis-basic", **env)
        assert r.returncode == 0 and "its checksum list could not be read just now" in r.stdout, r.stdout
        assert box.opened()[-1] == link + basic
        with FakeRunner():                                               # step 4 stops the same way, and asks again next time
            os.remove(os.path.join(box.work, "minis-offered"))
            Releases.sums = "%s  %s\n" % ("f" * 64, name)
            r = box.setup("finish", **env)
            assert "iCTRL is installed, running and paired" in r.stdout and "Stopped: the Minis release" in r.stdout, r.stdout
            assert "STEP 4 of 4" in box.setup("finish", **env).stdout
    finally:
        server.shutdown()
        server.server_close()
        box.close()


@check("minis-verified: the package is downloaded here, kept only if its checksum is the recorded one, and that file is what SideStore is pointed at")
def _():
    server, root, env = releases()
    src = read(PY)
    m = setup_module()
    name, real = m["MINIS"]["minis"]
    basic, real_basic = m["MINIS"]["minis-basic"]
    package = b"a stand-in for the Minis package " * 4000
    line = 'MINIS_BASE = "%s"' % m["MINIS_BASE"]
    assert src.count(line) == 1 and src.count(real) == 1 and src.count(real_basic) == 1
    box = ashell_box()
    copy = os.path.join(box.home, "mv_setup.py")
    kept = os.path.join(box.work, name)
    try:
        Releases.body = package
        patched = src.replace(line, 'MINIS_BASE = "%s/dl/"' % root)
        with open(copy, "w") as f:
            f.write(patched)                                             # the recorded checksum is not this file's
        r = run([sys.executable, copy, "minis-verified"], env=box.env(**box.shell))
        assert r.returncode == 1 and "CHECKSUM MISMATCH" in r.stdout and not os.path.exists(kept), r.stdout + r.stderr
        assert box.opened() == [] and not os.path.exists(os.path.join(box.work, "minis-offered"))
        with open(copy, "w") as f:
            f.write(patched.replace(real, hashlib.sha256(package).hexdigest()).replace(real_basic, hashlib.sha256(package).hexdigest()))
        r = run([sys.executable, copy, "minis-verified"], env=box.env(ICTRL_FREE_MB="300", **box.shell))
        assert r.returncode == 1 and "Only 300 MB are free" in r.stdout and not os.path.exists(kept), r.stdout
        r = run([sys.executable, copy, "minis-verified"], env=box.env(**box.shell))
        assert r.returncode == 0 and open(kept, "rb").read() == package, r.stdout + r.stderr
        assert "its SHA-256 is the recorded one" in r.stdout and "On My iPhone" in r.stdout and "ictrl > %s" % name in r.stdout, r.stdout
        assert box.opened() == ["sidestore://"], box.opened()
        Releases.body = b"changed since"                                 # already here and right: not fetched again
        r = run([sys.executable, copy, "minis-verified"], env=box.env(**box.shell))
        assert r.returncode == 0 and "Downloading" not in r.stdout, r.stdout
        Releases.body = package
        r = run([sys.executable, copy, "minis-verified", "basic"], env=box.env(**box.shell))
        assert r.returncode == 0 and os.path.isfile(os.path.join(box.work, basic)), r.stdout + r.stderr
        assert run([sys.executable, copy, "minis-verified", "huge"], env=box.env(**box.shell)).returncode == 2
    finally:
        server.shutdown()
        server.server_close()
        box.close()


@check("report: status and the last stop's log lines go to the clipboard, with addresses and phone numbers blanked")
def _():
    log = WHY_LOGS["refused"][0].replace(
        "11:26:40.100Z pair: announcement withdrawn",
        "11:26:40.100Z pair: announcement withdrawn\n11:26:40.150Z device: owner ryan.h+test@example.co.uk at 225-555-0142 id 123456789012")
    box = ashell_box(sidestore=False)
    try:
        with open(os.path.join(box.docs, ".siboot", "siboot.log"), "w", encoding="utf-8") as f:
            f.write(log)
        r = box.setup("report", **box.shell)
        clip = read(os.path.join(box.home, "clipboard"))
        assert r.returncode == 0 and "on the clipboard" in r.stdout, r.stdout + r.stderr
        for text in (r.stdout, clip):
            assert "example.co.uk" not in text and "555-0142" not in text and "123456789012" not in text, text
            assert "owner <email> at <number> id <number>" in text, text
            assert "ictrl-setup 2.17, runner package v1.98.16" in text and "siboot's last stop: No connection to the device" in text, text
            assert "device: port 49152 refused" in text and "siboot      9.9.9 installed" in text, text
        assert re.match(r"ictrl-setup report, \d{4}-\d\d-\d\d \d\d:\d\d\n", clip), clip[:60]
        m = setup_module()
        for text, want in (("2026-12-22 11:40:03 pair: ok", None), ("port 49152 key 0123abcd", None), ("v1.98.16 10.7.0.1:51820", None),
                           ("(225) 555-0142", "<number>"), ("+12255550142", "<number>"), ("a@b.io", "<email>")):
            assert m["scrub"](text) == (text if want is None else want), (text, m["scrub"](text))
    finally:
        box.close()
    box = Sandbox(sidestore=False)                                       # no log, not a-Shell: still a report
    try:
        r = box.setup("report")
        assert r.returncode == 0 and "shows no stopped install" in r.stdout and "Copy the lines above" in r.stdout, r.stdout
    finally:
        box.close()


@check("help: the steps are kept on the phone, fit a phone's width, and name every command the setup has, and no other")
def _():
    box = Sandbox()
    try:
        out = box.setup("help")
        guide = setup_module()["GUIDE"]
        assert out.returncode == 0 and out.stdout == "\n".join(guide) + "\n"
        assert max(len(line) for line in guide) <= 66, max(guide, key=len)
        assert not os.path.exists(os.path.join(box.work, "README.txt"))
        box.setup("go", FAKE_MODE="fail")
        assert read(os.path.join(box.work, "README.txt")) == out.stdout
        table = re.search(r"commands = \{(.*?)\}", read(PY), re.S).group(1)
        have = set(re.findall(r'"([a-z-]+)":', table))
        assert have >= {"go", "status", "report", "help", "runner", "update-runner", "pinned-runner", "minis-verified", "jit", "reset",
                        "doctor", "minis-latest", "backup-key", "restore-key", "preview", "log", "ocr"}, have
        told = set(re.findall(r"ictrl-setup ([a-z][a-z-]*)", out.stdout))
        usage = set(re.findall(r"^    ictrl-setup ([a-z][a-z-]*)", read(PY), re.M))
        assert told <= have and usage <= have, (told - have, usage - have)
        assert have - usage == set() and have - told <= {"go", "have-sidestore", "help"}, (have - usage, have - told)
        for name in have:                                                # every one of them runs to an end, none with a traceback
            if name in ("go", "finish", "runner", "update-runner", "minis-verified", "minis-latest"):
                continue
            r = box.setup(name)
            assert "Traceback" not in r.stdout + r.stderr and r.returncode in (0, 1, 2), (name, r.stdout, r.stderr)
        assert "sideinstaller.net (never sideinstaller.com)" in out.stdout
    finally:
        box.close()


@check("runner: the package is handed to SideStore again by its exact link, with the by-hand way and the date kept")
def _():
    box = ashell_box()
    try:
        r = box.setup("runner", **box.shell)
        assert r.returncode == 0 and "SideStore opens now with the runner (v1.98.16)" in r.stdout, r.stdout + r.stderr
        assert "On My iPhone" in r.stdout and "ictrl > iCTRLUITests-Runner.ipa" in r.stdout, r.stdout
        assert box.opened() == ["sidestore://install?url=https://github.com/OpenMinis/iCTRL/releases/download/v1.98.16/iCTRLUITests-Runner.ipa"]
        assert "handed to SideStore today" in box.setup("status", **box.shell).stdout
        assert os.access(os.path.join(box.docs, "bin", "ictrl"), os.X_OK)        # it also puts the commands in place
    finally:
        box.close()


@check("reset: it says what it would remove, removes only on 'yes', and only what the setup itself put there")
def _():
    box = Sandbox()
    try:
        box.setup("go", FAKE_MODE="fail")
        plain_siboot(box)
        with open(os.path.join(box.docs, "bin", "mine"), "w") as f:
            f.write("#!/bin/sh\n")
        with open(os.path.join(box.docs, "notes.txt"), "w") as f:
            f.write("keep me\n")
        ours = {"ictrl", "ictrl-setup", "ictrl-finish", "ictrl-finish?status=ready", "ictrl-finish?status=failed"}
        assert set(os.listdir(os.path.join(box.docs, "bin"))) == ours | {"siboot", "mine"}
        before = sorted(os.listdir(box.work))
        r = box.setup("reset")
        assert r.returncode == 0 and "ictrl-setup reset yes" in r.stdout and "It does not touch siboot" in r.stdout, r.stdout
        assert sorted(os.listdir(box.work)) == before and set(os.listdir(os.path.join(box.docs, "bin"))) == ours | {"siboot", "mine"}
        for word in ("no", "YES", "y", "yes please"):
            assert box.setup("reset", word).returncode == 2 and sorted(os.listdir(box.work)) == before, word
        assert box.setup("reset", "yes", "yes").returncode == 2
        r = box.setup("reset", "yes")
        assert r.returncode == 0 and "Removed." in r.stdout, r.stdout + r.stderr
        assert not os.path.exists(box.work) and set(os.listdir(os.path.join(box.docs, "bin"))) == {"siboot", "mine"}
        assert os.path.isdir(os.path.join(box.docs, ".siboot", "app")) and read(os.path.join(box.docs, "notes.txt")) == "keep me\n"
        assert box.setup("reset", "yes").returncode == 0                 # twice is harmless
    finally:
        box.close()


@check("jit: with no id it opens Minis by the id this iPhone has it under; with one, that app; always through siboot's own command")
def _():
    box = Sandbox(siboot=False)
    try:
        r = box.setup("jit", "com.example.app")
        assert r.returncode == 1 and "needs siboot 2.4.0 or later" in r.stdout, r.stdout
    finally:
        box.close()
    box = Sandbox()
    try:
        r = box.setup("jit", "com.example.app")                          # the stand-in is a siboot without openjit
        assert r.returncode == 1 and "needs siboot 2.4.0 or later" in r.stdout, r.stdout
        app = os.path.join(box.docs, ".siboot", "app")
        with zipfile.ZipFile(os.path.join(app, "siboot-9.9.9.zip"), "w") as z:
            for name, text in FAKE.items():
                z.writestr(name, text + ("def open_jit(name, script, there): pass\n" if name == "siboot/main.py" else ""))
        os.makedirs(os.path.join(box.docs, "bin"), exist_ok=True)
        with open(os.path.join(box.docs, "bin", "siboot"), "w") as f:
            f.write("import sys\nprint('[siboot got %s]' % sys.argv[1:])\nsys.exit(int(__import__('os').environ.get('FAKE_EXIT', '0')))\n")
        seen = os.path.join(box.work, "minis-id")
        log = os.path.join(box.home, "loopback.log")
        # Minis is not on the phone: said, nothing run
        r = box.setup("jit", FAKE_LOOPBACK_LOG=log)
        assert r.returncode == 1 and "Minis is not installed on this iPhone." in r.stdout and "[siboot got" not in r.stdout, r.stdout + r.stderr
        assert read(log) == "on\noff\n" and not os.path.exists(seen)
        r = box.setup("jit", FAKE_MODE="lookalike")                       # a longer id that only starts the same is not Minis
        assert r.returncode == 1 and "[siboot got" not in r.stdout and not os.path.exists(seen), r.stdout
        r = box.setup("jit", FAKE_MODE="fail")                            # the list can't be read: the reason is given
        assert r.returncode == 1 and "The list could not be read: Loopback is off." in r.stdout, r.stdout
        # it is there: found, remembered, opened
        r = box.setup("jit", FAKE_MODE="minis runner")
        assert r.returncode == 0 and "Looking for Minis" in r.stdout, r.stdout + r.stderr
        assert "[siboot got ['openjit', 'com.openminis.app.TEAM9']]" in r.stdout and read(seen) == "com.openminis.app.TEAM9\n", r.stdout
        r = box.setup("jit")
        assert r.returncode == 0 and "Looking for Minis" not in r.stdout and "'com.openminis.app.TEAM9']]" in r.stdout, r.stdout
        assert "on this iPhone as com.openminis.app.TEAM9" in box.setup("status").stdout
        for junk in ("../../etc/passwd", "com.other.app", "com.openminis.app.X; rm -rf /", ""):
            with open(seen, "w") as f:
                f.write(junk)
            r = box.setup("jit", FAKE_MODE="minis")                       # a note that isn't Minis's id is not used: it looks again
            assert "'com.openminis.app.TEAM9']]" in r.stdout and "Looking for Minis" in r.stdout, (junk, r.stdout)
        # the setup's own look at the phone keeps the note true: Minis gone, note gone
        box.setup("go")
        assert not os.path.exists(seen) and "on this iPhone as" not in box.setup("status").stdout
        box.setup("go", FAKE_MODE="minis")
        assert read(seen) == "com.openminis.app.TEAM9\n"
        # another app, by id
        r = box.setup("jit", "com.example.other.ABC123")
        assert r.returncode == 0 and "[siboot got ['openjit', 'com.example.other.ABC123']]" in r.stdout, r.stdout + r.stderr
        assert box.setup("jit", "com.x.y", FAKE_EXIT="3").returncode == 3
        for bad in ("a/b", "x y", "-rf", "a;b", "$(id)"):
            r = box.setup("jit", bad)
            assert r.returncode == 2 and "Usage: ictrl-setup jit [BUNDLE-ID]" in r.stdout and "[siboot got" not in r.stdout, (bad, r.stdout)
        assert box.setup("jit", "a", "b").returncode == 2
        probe = ("import runpy, sys\nsys.argv = ['keep', 'these']\n"
                 "m = runpy.run_path(%r, run_name='probe')\nm['jit']('com.x.y')\nassert sys.argv == ['keep', 'these'], sys.argv\nprint('argv ok')\n" % PY)
        r = run([sys.executable, "-c", probe], env=box.env())
        assert "argv ok" in r.stdout, r.stdout + r.stderr
        m = setup_module()
        assert m["MINIS_ID"] == "com.openminis.app" and "CFBundleIdentifier" in read(SIBOOT + "/siboot/device/services.py")
    finally:
        box.close()


@check("doctor: each link is tested in order, the first broken one is named with its fix, and every line fits a phone")
def _():
    import socket
    box = Sandbox(siboot=False)
    outputs = []

    def doctor(**env):
        r = box.setup("doctor", **env)
        assert "Traceback" not in r.stdout + r.stderr and not r.stderr.strip(), r.stdout + r.stderr
        outputs.append(r.stdout)
        return r
    try:
        r = doctor()
        assert r.returncode == 1 and re.search(r"^NO siboot +not installed$", r.stdout, re.M), r.stdout
        assert "First thing to fix:\n  Tap Install / Continue: it installs siboot." in r.stdout, r.stdout
        box.close()
        box = Sandbox()
        log = os.path.join(box.home, "loopback.log")
        r = doctor(FAKE_PAIR_PORT="49152", FAKE_LOOPBACK_LOG=log)
        want = [r"^\?  a-Shell +this is not a-Shell$", r"^ok Free space +\d+ MB$", r"^ok siboot +9\.9\.9$", r"^ok Network +on Wi-Fi$",
                r"^ok Loopback's port \d+ is free$", r"^ok Loopback +carries traffic$", r"^ok Pairing service answers on port 49152$",
                r"^\?  Runner +not answering \(not started yet\?\)$"]
        found = [bool(re.search(w, r.stdout, re.M)) for w in want]
        assert all(found) and r.returncode == 0 and "Nothing here stands in the way." in r.stdout, (found, r.stdout)
        order = [re.search(w, r.stdout, re.M).start() for w in want]
        assert order == sorted(order) and "GitHub" not in r.stdout and read(log) == "on\noff\n", (order, r.stdout)
        with open(os.path.join(box.docs, ".siboot", "device-port"), "w") as f:
            f.write("50123\n")
        assert "answers on port 50123" in doctor(FAKE_PAIR_PORT="50123").stdout          # the port siboot saved is asked first
        r = doctor()                                                                       # on neither: not a fault, and why
        assert r.returncode == 0 and re.search(r"^\?  Pairing service not on its usual port$", r.stdout, re.M), r.stdout
        assert "A restart of the iPhone puts it back on 49152." in r.stdout, r.stdout
        r = doctor(FAKE_PAIR="novpn")
        assert r.returncode == 1 and re.search(r"^NO Loopback +carries nothing$", r.stdout, re.M) and "Pairing service" not in r.stdout, r.stdout
        assert "First thing to fix:\n  Turn Loopback on in WireGuard" in r.stdout, r.stdout
        os.remove(log)
        r = doctor(FAKE_PAIR="boom", FAKE_LOOPBACK_LOG=log)                                # siboot failing inside: said, and Loopback let go
        assert r.returncode == 0 and re.search(r"^\?  Loopback +can't be asked: RuntimeError$", r.stdout, re.M), r.stdout
        assert read(log) == "on\noff\n"
        for links, phrase in (("mobile", "mobile data without Wi-Fi"), ("none", "no Wi-Fi address")):
            r = doctor(FAKE_LINKS=links, FAKE_PAIR="novpn")
            assert r.returncode == 1 and re.search(r"^NO Network +%s$" % phrase, r.stdout, re.M), (links, r.stdout)
            assert "First thing to fix:\n  Join Wi-Fi." in r.stdout and "NO Loopback" in r.stdout, r.stdout   # the first, with the rest shown
        assert re.search(r"^\?  Network +can't be read here$", doctor(FAKE_LINKS="unknown").stdout, re.M)
        r = doctor(ICTRL_FREE_MB="20", FAKE_PAIR="novpn")
        assert re.search(r"^NO Free space +20 MB$", r.stdout, re.M) and "First thing to fix:\n  Free some space" in r.stdout, r.stdout
        held = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        held.bind(("127.0.0.1", 0))
        port = str(held.getsockname()[1])
        os.remove(log)
        try:
            r = doctor(ICTRL_LOOPBACK_PORT=port, FAKE_LOOPBACK_LOG=log)
            assert r.returncode == 1 and re.search(r"^NO Loopback's port %s is held by another app$" % port, r.stdout, re.M), r.stdout
            assert re.search(r"^\?  Loopback +not tested while its port is held$", r.stdout, re.M) and "Swipe SideStore away" in r.stdout, r.stdout
            assert not os.path.exists(log), "siboot's Loopback server was started on a held port"
        finally:
            held.close()
        with FakeRunner():
            r = doctor()
            assert re.search(r"^ok Runner +answering, not paired yet$", r.stdout, re.M) and "To pair: ictrl-setup finish" in r.stdout, r.stdout
            box.setup("finish")
            r = doctor(FAKE_PAIR_PORT="49152")
            assert re.search(r"^ok Runner +answering, paired$", r.stdout, re.M) and r.returncode == 0, r.stdout
            assert "The runner answers and is paired: nothing to fix." in r.stdout and "Tap Install" not in r.stdout, r.stdout
        server, root, env = releases()
        try:
            assert re.search(r"^ok GitHub +reachable$", doctor(**env).stdout, re.M)
            dead = dict(env, ICTRL_RELEASES="http://127.0.0.1:9/tags http://127.0.0.1:9/api/ http://127.0.0.1:9/dl/")
            r = doctor(**dead)
            assert r.returncode == 1 and re.search(r"^NO GitHub +can't be reached$", r.stdout, re.M), r.stdout
            assert "First thing to fix:\n  Check the internet connection." in r.stdout, r.stdout
        finally:
            server.shutdown()
            server.server_close()
        build = os.path.join(box.docs, ".siboot", "app", "siboot-9.9.9.zip")       # a build that can't be loaded
        with zipfile.ZipFile(build, "w") as z:
            z.writestr("siboot/__init__.py", 'VERSION = "9.9.9"\n')
        r = doctor()
        assert r.returncode == 1 and "Open siboot once (type: siboot) so it updates itself." in r.stdout, r.stdout
        for out in outputs:
            for line in out.splitlines():
                assert len(line) <= 66 or line.startswith("This siboot build can't be used"), line
    finally:
        box.close()
    assert "state.read_text(\"device-port\")" in read(PY) and "def read_text" in read(SIBOOT + "/siboot/state.py")


@check("the pairing key: a copy is made only of a real key, kept private, left by a reset, and put back only if it is one")
def _():
    box = Sandbox()
    key = os.path.join(box.work, ".ictrl", "token.json")
    copy = os.path.join(box.docs, "ictrl-key-backup.json")
    try:
        r = box.setup("backup-key")
        assert r.returncode == 1 and "There is no pairing key yet" in r.stdout and not os.path.exists(copy), r.stdout
        r = box.setup("restore-key")
        assert r.returncode == 1 and "There is no copy of the key" in r.stdout, r.stdout
        with FakeRunner():
            box.setup("finish")
            paired = open(key, "rb").read()
            r = box.setup("backup-key")
            assert r.returncode == 0 and "keep it out of shared folders" in r.stdout, r.stdout + r.stderr
            assert open(copy, "rb").read() == paired and os.stat(copy).st_mode & 0o777 == 0o600
            r = box.setup("reset")
            assert "ictrl-key-backup.json" in r.stdout and "stays too" in r.stdout, r.stdout
            r = box.setup("reset", "yes")
            assert "Documents/ictrl-key-backup.json was left where it is." in r.stdout and not os.path.exists(box.work), r.stdout
            assert open(copy, "rb").read() == paired
            os.makedirs(box.work)
            shutil.copy(IPA, box.work)                                   # as the next tap of the button would
            r = box.setup("restore-key")
            assert r.returncode == 0 and "back in place" in r.stdout and "The runner accepts it." in r.stdout, r.stdout + r.stderr
            assert open(key, "rb").read() == paired and os.stat(key).st_mode & 0o777 == 0o600
            r = run([sys.executable, os.path.join(box.docs, "bin", "ictrl"), "info"], env=box.env())
            assert r.returncode == 0 and '"method": "device_info"' in r.stdout and "Pairing" not in r.stdout, r.stdout + r.stderr
            # a key the runner no longer knows
            stale = json.loads(paired)
            stale = {k: (v[::-1] if isinstance(v, str) else v) for k, v in stale.items()} if all(isinstance(v, str) for v in stale.values()) \
                else json.loads(json.dumps(stale).replace(RUNNER_KEY.hex(), "cd" * 32))
            with open(copy, "w") as f:
                json.dump(stale, f)
            r = box.setup("restore-key")
            assert r.returncode == 1 and "The runner does not accept it" in r.stdout and "ictrl-setup finish" in r.stdout, r.stdout
        with open(copy, "wb") as f:
            f.write(paired)
        r = box.setup("restore-key")                                     # runner down: back in place, nothing claimed about it
        assert r.returncode == 0 and "back in place" in r.stdout and "accept" not in r.stdout, r.stdout
        for junk in (b"", b"not json", b"[]", b"{}", b'"a string"', b"\xff\xfe\x00"):
            with open(copy, "wb") as f:
                f.write(junk)
            if os.path.exists(key):
                os.remove(key)
            r = box.setup("restore-key")
            assert r.returncode == 1 and "There is no copy of the key" in r.stdout and not os.path.exists(key), (junk, r.stdout)
        os.makedirs(os.path.dirname(key), exist_ok=True)
        with open(key, "w") as f:
            f.write("{}")
        assert box.setup("backup-key").returncode == 1                   # an empty key file is not a key
    finally:
        box.close()


@check("minis-latest: a newer build is taken only if its own release lists one checksum for it and the download matches")
def _():
    server, root, env = releases()
    box = ashell_box()
    env.update(box.shell)
    package = b"a newer Minis package, for a check " * 3000
    good = hashlib.sha256(package).hexdigest()
    group, basic = "Minis-1.18-2-group-jit.ipa", "Minis-1.18-2-basic-jit.ipa"

    def nothing():
        left = [n for n in os.listdir(box.work) if n.startswith("Minis") or n.endswith(".part")]
        assert not left and box.opened() == [] and not os.path.exists(os.path.join(box.work, "minis-offered")), (left, box.opened())
    try:
        r = box.setup("minis-latest", **env)
        assert r.returncode == 0 and "ios-v1.17-beta-build16 is the newest." in r.stdout and "ictrl-setup minis-verified" in r.stdout, r.stdout + r.stderr
        nothing()
        Releases.mtags = ["ios-v1.17-beta-build16", "ios-v1.17-beta-build17", "ios-v1.18-beta-build2", "ios-v1.9-beta-build40"]
        r = box.setup("minis-latest", **env)                             # no checksum list in that release
        assert r.returncode == 1 and "ios-v1.18-beta-build2 is out, but its release lists no checksum" in r.stdout, r.stdout
        nothing()
        refused = ("", "%s  Minis-1.18-2-full-jit.ipa\n" % good, "%s  %s\n%s  Other-group-jit.ipa\n" % (good, group, good),
                   "%s  ../../%s\n" % (good, group), "%s  sub/%s\n" % (good, group), "short  %s\n" % group, "%s\n" % group,
                   "%s  .%s\n" % (good, group))
        for sums in refused:
            Releases.sums, Releases.asked = sums, []
            r = box.setup("minis-latest", **env)
            assert r.returncode == 1 and "lists no checksum for a group-jit.ipa" in r.stdout, (sums, r.stdout)
            assert Releases.asked == [], (sums, Releases.asked)
            nothing()
        Releases.sums = "%s  %s\n%s  %s\n" % ("ab" * 32, group, good, basic)
        Releases.body = package
        r = box.setup("minis-latest", **env)
        assert r.returncode == 1 and "CHECKSUM MISMATCH" in r.stdout, r.stdout
        nothing()
        Releases.sums = "%s  %s\n%s *%s\n" % (good.upper(), group, good, basic)
        r = box.setup("minis-latest", ICTRL_FREE_MB="300", **env)
        assert r.returncode == 1 and "Only 300 MB are free" in r.stdout, r.stdout
        nothing()
        Releases.asked = []
        r = box.setup("minis-latest", **env)
        assert r.returncode == 0 and open(os.path.join(box.work, group), "rb").read() == package, r.stdout + r.stderr
        assert Releases.asked == ["/dl/ios-v1.18-beta-build2/" + group], Releases.asked
        assert "the one its own" in r.stdout and "checks ran with ios-v1.17-beta-build16 only" in r.stdout and "On My iPhone" in r.stdout, r.stdout
        assert "ictrl > %s" % group in r.stdout and box.opened() == ["sidestore://"], (r.stdout, box.opened())
        Releases.asked = []
        r = box.setup("minis-latest", **env)                             # already here and right: not fetched again
        assert r.returncode == 0 and Releases.asked == [] and "Downloading" not in r.stdout, r.stdout
        r = box.setup("minis-latest", "basic", **env)
        assert r.returncode == 0 and os.path.isfile(os.path.join(box.work, basic)), r.stdout + r.stderr
        assert box.setup("minis-latest", "huge", **env).returncode == 2
        # the one line a day that says so
        os.remove(os.path.join(box.work, "release-checked")) if os.path.exists(os.path.join(box.work, "release-checked")) else None
        out = box.setup("status", **env).stdout
        assert "A newer Minis is out (ios-v1.18-beta-build2). To get it, checked: ictrl-setup minis-latest" in out, out
        assert "newer Minis" not in box.setup("status", **env).stdout
        dead = dict(env, ICTRL_MINIS_RELEASES="http://127.0.0.1:9/mtags http://127.0.0.1:9/dl/")
        r = box.setup("minis-latest", **dead)
        assert r.returncode == 1 and "can't be read right now. Nothing changed." in r.stdout, r.stdout
    finally:
        server.shutdown()
        server.server_close()
        box.close()


@check("ictrl run: a file is read whole before anything runs, played line by line, and a stop says where to carry on")
def _():
    box = Sandbox()
    tool = os.path.join(box.docs, "bin", "ictrl")
    steps = os.path.join(box.docs, "my steps.txt")

    def play(text, *more):
        with open(steps, "w", encoding="utf-8") as f:
            f.write(text)
        return run([sys.executable, tool, "run", steps] + list(more), env=box.env())

    def methods(out):
        return re.findall(r'"method": "([a-z_]+)"', out)
    try:
        with FakeRunner():
            assert box.setup("finish").returncode == 0
            r = play('# open Settings, then look\nlaunch com.apple.Preferences\n\nwait 0.2\ntap "Wi-Fi & more"   # a label with spaces\n'
                     'tap 10 20\ntype "it\'s here"\ncall screen_text \'{}\'\nhome\n')
            assert r.returncode == 0 and not r.stderr.strip(), r.stdout + r.stderr
            assert methods(r.stdout) == ["launch_app", "tap_element", "tap", "type", "screen_text", "home"], r.stdout
            assert '"element_id": "Wi-Fi & more"' in r.stdout and '"text": "it\'s here"' in r.stdout, r.stdout
            shown = re.findall(r"^(\d+): ", r.stdout, re.M)
            assert shown == ["2", "4", "5", "6", "7", "8", "9"], shown
            # a line the client refuses stops the file there, and says how to go on
            r = play("home\nnonsense here\ntext\ninfo\n")
            assert r.returncode != 0 and methods(r.stdout) == ["home"], r.stdout + r.stderr
            assert "Stopped at line 2." in r.stdout and "To carry on from there: ictrl run '%s' 2" % steps in r.stdout, r.stdout
            r = play("home\nnonsense here\ntext\ninfo\n", "3")
            assert r.returncode == 0 and methods(r.stdout) == ["screen_text", "device_info"], r.stdout + r.stderr
            # slips are caught before the first line runs
            for text, phrase in (('home\ntap "unclosed\n', "line 2: No closing quotation"), ("home\nrun other.txt\n", "line 2: a file can't run a file"),
                                 ("home\nwait\n", "line 2: wait takes seconds"), ("home\nwait 999\n", "wait takes seconds"),
                                 ("home\nwait -1\n", "wait takes seconds"), ("home\nwait soon\n", "wait takes seconds")):
                r = play(text)
                assert r.returncode == 2 and phrase in r.stdout and "Nothing was run." in r.stdout and methods(r.stdout) == [], (text, r.stdout)
            assert "nothing to run" in play("# only a comment\n\n").stdout
            assert "nothing to run" in play("home\n", "5").stdout
            for more in (["0"], ["x"], ["1", "2"], ["-3"]):
                r = play("home\n", *more)
                assert r.returncode == 2 and "Usage: ictrl run FILE [LINE]" in r.stdout and methods(r.stdout) == [], (more, r.stdout)
            r = run([sys.executable, tool, "run", os.path.join(box.docs, "missing.txt")], env=box.env())
            assert r.returncode == 2 and "can't read" in r.stdout and "Traceback" not in r.stdout + r.stderr, r.stdout + r.stderr
            assert run([sys.executable, tool, "run"], env=box.env()).returncode == 2
        r = play("home\ntext\n")                                         # the runner gone: one line, not a traceback
        assert r.returncode != 0 and "Stopped at line 1." in r.stdout and "Traceback" not in r.stdout + r.stderr, r.stdout + r.stderr
        # as a-Shell runs it, in one Python: HOME and argv come back, also after a stop
        probe = ("import os, runpy, sys\nhome, sys.argv = os.environ['HOME'], [%r, 'run', %r]\nkept = list(sys.argv)\n"
                 "try:\n    runpy.run_path(%r, run_name='__main__')\nexcept SystemExit as e:\n    print('status', e.code)\n"
                 "assert os.environ['HOME'] == home and sys.argv == kept, (os.environ['HOME'], sys.argv)\nprint('state ok')\n" % (tool, steps, tool))
        r = run([sys.executable, "-c", probe], env=box.env())
        assert "state ok" in r.stdout and "status" in r.stdout, r.stdout + r.stderr
    finally:
        box.close()


# ------------------------------------------------------------ 2.15 additions

OCR_PY = os.path.join(SITE, "ictrl_ocr.py")
OCR_SH = os.path.join(SITE, "ocr.sh")


@check("ictrl-ocr: the setup pins the very file published next to it; the file is clean, stdlib only, and never reads typed input")
def _():
    m = setup_module()
    body = open(OCR_PY, "rb").read()
    assert hashlib.sha256(body).hexdigest() == m["OCR_SHA256"], "ictrl_ocr.py changed: pin it again in ictrl_setup.py"
    assert m["RAW"] == RAW, m["RAW"]
    tree = ast.parse(body.decode(), feature_version=(3, 7))
    used = {(n.module or "").split(".")[0] if isinstance(n, ast.ImportFrom) else a.name.split(".")[0]
            for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    assert used - {"certifi"} <= set(sys.stdlib_module_names), used
    calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert not calls & {"input", "eval", "exec", "compile", "__import__"}, calls
    # The addresses it can open or fetch: its own, and what the person asks to hand over.
    hosts = set(re.findall(r"https?://([\w.-]+)", "\n".join(n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str))))
    assert hosts <= {"raw.githubusercontent.com", "translate.google.com", "maps.apple.com", "schemas.openxmlformats.org"}, hosts
    if shutil.which("ruff"):
        r = run(["ruff", "check", "--isolated", "--select", "F,E9,B,RET,PLE,ARG,A,PIE,ISC,ASYNC", "--ignore", "B905,RET505,RET504,ARG005",
                 "--output-format", "concise", OCR_PY, os.path.join(HERE, "ocr_checks.py")])
        assert r.returncode == 0, r.stdout
    if shutil.which("bandit"):
        r = run(["bandit", "-q", "-lll", OCR_PY])
        assert r.returncode == 0, r.stdout
    if shutil.which("vermin"):
        assert "Minimum required versions: 3.7" in run(["vermin", "--no-tips", OCR_PY]).stdout


@check("ictrl-ocr: what it relies on in a-Shell is in a-Shell's source (ocr's arguments, limit and messages, say -f, the commands' names)")
def _():
    swift = read(ASHELL + "/a-Shell/ExtraCommands.swift")
    assert 'let usage = "Usage: ocr [-l language[,language...]] [--fast] [--] file ...\\n"' in swift
    for needle in ('case "-h", "--help":', 'case "--fast":', 'case "-l":', "unsupported language for \\(mode) recognition: \\(language)",
                   "kCGImageSourceThumbnailMaxPixelSize: 4096]", 'fputs("ocr: \\(path): \\(error.localizedDescription)\\n", thread_stderr)'):
        assert needle in swift, needle
    assert 'replaceCommand("ocr", "ocr_main", false)' in read(ASHELL + "/a-Shell/AppDelegate.swift")
    system = os.path.dirname(IOS_SYSTEM)
    assert 'getopt(argc, argv, "v:f:r:")' in read(system + "/text_cmds_grp/say.m")
    tool = read(OCR_PY)
    assert "ENGINE_SIDE = 4096" in tool and '["say"] + how + ["-f", path]' in tool and '["magick", path, "-auto-orient"]' in tool


def stand_in_ocr(home):
    """A folder with an `ocr` command that reads the tool's own test picture right."""
    folder = os.path.join(home, "stand-in")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "ocr"), "w") as f:
        f.write("#!/bin/sh\necho 'Reading works on this iPhone'\n")
    os.chmod(os.path.join(folder, "ocr"), 0o755)
    return folder


@check("ocr.sh: clean for a-Shell's dash, installs the tool alone and shows it reading, and with no connection keeps the copy already there")
def _():
    assert run(["dash", "-n", OCR_SH]).returncode == 0
    if shutil.which("shellcheck"):
        r = run(["shellcheck", "-s", "dash", OCR_SH])
        assert r.returncode == 0, r.stdout
    code = "\n".join(x for x in read(OCR_SH).splitlines() if not x.lstrip().startswith("#"))
    assert not re.search(r"(?m)^\s*(?:exit|cd)\b|<<|(?<!\|)\|(?!\|)|python3 -c", code), code
    line = re.search(r"#   (curl .*)", read(OCR_SH)).group(1)
    assert line == "curl -fsSL %socr.sh | sh" % RAW, line
    page_ = read(os.path.join(SITE, "ocr.html"))
    assert 'const line = "%s";' % line in page_ and 'getElementById("install").href = "ashell:" + encodeURIComponent(line)' in page_
    home = tempfile.mkdtemp(prefix="ictrl-ocrsh-")
    tool = os.path.join(home, "Documents", "bin", "ictrl-ocr")
    try:
        env = {"HOME": home, "ICTRL_BASE": "file://" + SITE, "TERM_PROGRAM": "xterm"}
        r = run(["dash", OCR_SH], env=env)
        assert "This runs in a-Shell" in r.stdout and not os.path.exists(tool), r.stdout + r.stderr
        assert code.rstrip().endswith('python3 "$OCR_BIN/ictrl-ocr" test\nfi'), code[-90:]            # on the last line, once dash has read it all
        env["TERM_PROGRAM"] = "a-Shell"
        r = run(["dash", OCR_SH], env=dict(env, PATH=stand_in_ocr(home) + ":" + os.environ["PATH"]))
        assert r.returncode == 0 and "Installed." in r.stdout and open(tool, "rb").read() == open(OCR_PY, "rb").read(), r.stdout + r.stderr
        assert "Text recognition: works" in r.stdout and "is ready. Try: ictrl-ocr last" in r.stdout, r.stdout
        r = run(["dash", OCR_SH], env=env)                                  # an a-Shell from before there was an ocr command
        assert "Installed." in r.stdout and "update it in the App Store" in r.stderr, r.stdout + r.stderr
        assert os.access(tool, os.X_OK) and os.listdir(os.path.dirname(tool)) == ["ictrl-ocr"]
        assert run([sys.executable, tool, "features"], env=env).stdout.count("\n") > 200
        r = run(["dash", OCR_SH], env=dict(env, ICTRL_BASE="file:///nowhere"))
        assert "Couldn't download it" in r.stdout and os.path.isfile(tool) and "ready" not in r.stdout, r.stdout
    finally:
        shutil.rmtree(home, ignore_errors=True)


@check("ocr.html: written by its generator from the tool's own list, 212 entries, every button runs what it says, and no claim of an iPhone run")
def _():
    path = os.path.join(SITE, "ocr.html")
    p, text = page(path), read(path)
    make = runpy.run_path(os.path.join(HERE, "make_ocr_page.py"), run_name="x")
    assert text == make["page"](), "ocr.html is out of date: python3 checks/make_ocr_page.py"
    js = "".join(p.script)
    buttons = dict(re.findall(r'"([\w-]+)": "(ictrl-ocr [^"]+)"', js))
    assert len(buttons) == 9 and set(buttons) | {"install", "line", "copy"} == set(p.ids), (buttons, p.ids)
    m = runpy.run_path(OCR_PY, run_name="x")
    for command in buttons.values():
        words = command.split()[1:]
        opts = m["parsed"](words)                                            # the tool knows every option and command in it
        assert opts.words[0] in m["WITH_WORK"] or opts.words[0] in ("last", "pick", "test", "update"), command
    import html as h
    items = [h.unescape(re.sub(r"<[^>]+>", "", x)) for x in re.findall(r"<li>(.*?)</li>", text[text.index("<h2>All 212"):], re.S)]
    want = [x.split(" ", 1)[1] for x in m["FEATURES"].strip().splitlines() if x[0].isdigit()]
    assert len(want) == 212 and items == want, [a for a, b in zip(items, want) if a != b][:3]
    starts = [int(x) for x in re.findall(r'<ol start="(\d+)">', text)]
    heads = [x for x in m["FEATURES"].strip().splitlines() if not x[0].isdigit()]
    assert starts == [int(re.search(r"\n%s\n(\d+) " % re.escape(t), "\n" + m["FEATURES"]).group(1)) for t in heads], starts
    assert "None has run on an iPhone yet" in text and "Version %s." % m["VERSION"] in text and '<a class="alt" href="ocr.html">' in read(PAGE)
    steps = run([sys.executable, OCR_PY, "shortcut"]).stdout                      # what the command itself prints
    for words in ("Get Latest Screenshots", "Put File", "Execute Command", "ictrl-ocr last --copy --once"):
        assert words in text and words in steps, words
    try:
        import html5lib
    except ImportError:
        return
    html5lib.HTMLParser(strict=True).parse(text)


@check("both tools: a following command that stops reading (| head -1) ends them quietly, not with an error")
def _():
    home = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(home, "Documents"))
        env = dict(os.environ, HOME=home)
        for script, words in ((OCR_PY, ["features"]), (OCR_PY, ["shortcut"]), (OCR_PY, ["help"]), (os.path.join(SITE, "ictrl_setup.py"), ["help"]), (os.path.join(SITE, "ictrl_setup.py"), ["status"]), (os.path.join(SITE, "ictrl_setup.py"), ["doctor"])):
            for read_first in (True, False):
                p = subprocess.Popen([sys.executable, script] + words, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                first = p.stdout.readline() if read_first else b""
                p.stdout.close()
                err = p.stderr.read().decode()
                code = p.wait()
                assert err == "" and code in ((0,) if words != ["doctor"] else (0, 1)), (words, read_first, code, err[:300], first[:80])
    finally:
        shutil.rmtree(home, ignore_errors=True)


@check("a one-tap Shortcut: the action names and answers its steps give are a-Shell's own")
def _():
    intents = ASHELL + "/en.lproj/Intents.intentdefinition"
    text, page_ = read(intents), read(os.path.join(SITE, "ocr.html"))
    for words in ("Put File", "Execute Command", "Overwrite existing file?", "Open the app to execute the commands?"):
        assert "<string>%s</string>" % words in text, words
    assert "Overwrite existing file: on" in page_ and "Open the app to execute the commands: yes" in page_ and "<string>yes</string>" in text
    env = read(ASHELL + "/Util/CommandEnvironment.swift")
    assert 'setenv("SHORTCUTS", groupPath, 1)' in env and 'os.environ.get("SHORTCUTS")' in read(OCR_PY)
    assert "containerURL(forSecurityApplicationGroupIdentifier: appGroupID)" in read(ASHELL + "/a-Shell-Intents/PutFileIntentHandler.swift")
    swift = read(ASHELL + "/a-Shell/ExtraCommands.swift")
    for words in ('args[1] == "--select"', "--select requires limited Photos access", 'appendingPathComponent("Photos", isDirectory: true)',
                  'return "\\(resource.type.rawValue)-\\(offset)-\\((filename as NSString).lastPathComponent)"'):
        assert words in swift, words


class Raw(BaseHTTPRequestHandler):
    body = b""
    asked = 0

    def do_GET(self):
        type(self).asked += 1
        good = self.path == "/ictrl_ocr.py" and self.body
        self.send_response(200 if good else 404)
        self.send_header("Content-Length", str(len(self.body) if good else 0))
        self.end_headers()
        self.wfile.write(self.body if good else b"")

    def log_message(self, *a):
        pass


@check("setup: ictrl-ocr comes with the install, only as the pinned file, and never stands in the install's way")
def _():
    server = HTTPServer(("127.0.0.1", 0), Raw)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    root = "http://127.0.0.1:%d/" % server.server_address[1]
    box = Sandbox()
    tool = os.path.join(box.docs, "bin", "ictrl-ocr")
    dead = "http://127.0.0.1:9/tags http://127.0.0.1:9/api/ http://127.0.0.1:9/dl/"
    env = {"ICTRL_RAW": root, "ICTRL_OFFLINE": "", "ICTRL_RELEASES": dead, "ICTRL_MINIS_RELEASES": "http://127.0.0.1:9/m http://127.0.0.1:9/d/"}
    good = open(OCR_PY, "rb").read()
    try:
        for bad in (b"", b"print('something else')\n", good + b"\n"):
            Raw.body = bad
            r = box.setup("go", **env)
            assert "STEP 3 of 4" in r.stdout and "comes on a later tap" in r.stdout and not os.path.exists(tool), (bad[:20], r.stdout)
            assert not os.path.exists(tool + ".new")
        r = box.setup("ocr", **env)
        assert r.returncode == 1 and "could not be fetched and checked" in r.stdout and not os.path.exists(tool), r.stdout
        assert "ictrl-ocr is not installed: ictrl-setup ocr" in box.setup("status").stdout
        Raw.body = good
        env["PATH"] = stand_in_ocr(box.home) + ":" + os.environ["PATH"]
        r = box.setup("go", **env)
        assert "later tap" not in r.stdout and open(tool, "rb").read() == good and os.access(tool, os.X_OK), r.stdout
        said = [r.stdout.index(x) for x in ("PICTURE READING", "Text recognition: works", "is ready. Try: ictrl-ocr last", "PHONE CONTROL", "STEP 3 of 4")]
        assert said == sorted(said), r.stdout                                # one tap: the reader first, seen working, then the rest
        assert "Text recognition: works" in read(os.path.join(box.work, "setup.log"))
        assert "Pictures    ictrl-ocr is installed" in box.setup("status").stdout
        Raw.asked = 0
        r = box.setup("go", **env)
        assert Raw.asked == 0 and "PICTURE READING" not in r.stdout       # in place and right: not fetched or tried again
        with open(tool, "ab") as f:
            f.write(b"# changed\n")
        assert "another ictrl-ocr is installed" in box.setup("status").stdout
        r = box.setup("ocr", **env)
        assert r.returncode == 0 and "ictrl-ocr is installed: it reads" in r.stdout and open(tool, "rb").read() == good, r.stdout
        os.remove(tool)
        r = box.setup("go", **dict(env, PATH=os.environ["PATH"]))          # an a-Shell without the ocr command: said, and the rest goes on
        assert "update it in the App Store" in r.stdout and "STEP 3 of 4" in r.stdout and os.path.isfile(tool), r.stdout
        os.makedirs(os.path.join(box.docs, "ictrl-ocr"))
        r = box.setup("reset")
        assert "ictrl-ocr" in r.stdout and "Documents/ictrl-ocr (the text" in r.stdout, r.stdout
        box.setup("reset", "yes")
        assert not os.path.exists(tool) and not os.path.exists(os.path.join(box.docs, "ictrl-ocr"))
    finally:
        server.shutdown()
        server.server_close()
        box.close()


@check("preview: in every state it names what the next tap then does, and changes nothing itself")
def _():
    def tree(box):
        out = {}
        for base, _, names in os.walk(box.docs):
            for n in names:
                path = os.path.join(base, n)
                out[os.path.relpath(path, box.docs)] = hashlib.sha256(open(path, "rb").read()).hexdigest()
        out.pop("ictrl/.ictrl/devices.json", None)      # iCTRL's client notes which device answers at an address, whoever asks
        return out

    def agree(box, says, does, **env):
        before = tree(box)
        r = box.setup("preview", **env)
        assert r.returncode == 0 and says in r.stdout and "Nothing was changed." in r.stdout, (says, r.stdout, r.stderr)
        assert tree(box) == before, (says, set(tree(box)) ^ set(before))
        out = box.setup("go", **env).stdout
        assert does in out, (says, does, out)
        return out
    box = Sandbox(siboot=False)
    try:
        agree(box, "Install siboot from its author's script", "siboot isn't installed")
        agree(box, "Stop: this iPhone runs iOS 26.4", "This iPhone runs iOS 26.4.", ICTRL_IOS="26.4")
        os.remove(os.path.join(box.work, "iCTRLUITests-Runner.ipa"))
        r = box.setup("preview", ICTRL_FREE_MB="20")
        assert "It would stop: only 20 MB are free." in r.stdout, r.stdout
        assert "First: download the iCTRL runner (about 2 MB)" in box.setup("preview").stdout and 1 << 20 < os.path.getsize(IPA) < 2 << 20
    finally:
        box.close()
    box = Sandbox(sidestore=False)
    try:
        plain_siboot(box)
        agree(box, "open it and start", "STEP 1 of 4")
        agree(box, "Stop: mobile data without Wi-Fi", "mobile data without Wi-Fi", FAKE_LINKS="mobile")
    finally:
        box.close()
    box = why_box(WHY_LOGS["later"][0])
    try:
        plain_siboot(box)
        agree(box, "then say why it", "Done that already?")              # explained once,
        agree(box, "open it and start", "STEP 1 of 4")                   # and the tap after that opens siboot
    finally:
        box.close()
    box = why_box(WHY_LOGS["refused"][0])
    try:
        plain_siboot(box)
        first, last, home = free_span()
        try:
            agree(box, "iPhone's pairing service, then open siboot", "Checking it now", ICTRL_PAIRING_AT="127.0.0.1:%d-%d" % (first, last))
        finally:
            home.close()
    finally:
        box.close()
    box = Sandbox()
    try:
        out = agree(box, "Mount the developer disk image", "STEP 2 of 4")
        assert "STEP 3 of 4" in out
        agree(box, "Then start the runner", "Starting the runner", FAKE_MODE="runner")
        with FakeRunner():
            agree(box, "Pair a-Shell with the runner", "Pairing.")
            agree(box, "Make a test call. Everything is installed.", "Test call (device_info):")
            os.remove(os.path.join(box.work, "minis-offered"))
            agree(box, "open SideStore with Minis", "STEP 4 of 4: Minis")
        import socket
        held = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        held.bind(("127.0.0.1", 0))
        try:
            agree(box, "another app holds Loopback's port", "Another app holds Loopback's port", ICTRL_LOOPBACK_PORT=str(held.getsockname()[1]))
        finally:
            held.close()
    finally:
        box.close()


@check("iOS version: told from the kernel as siboot tells it, older than 27 stops before siboot, unknown stops nothing")
def _():
    m = setup_module()
    src = read(SIBOOT + "/siboot/ashell.py")
    assert "return (major - 6 if major <= 24 else major + 1 if major <= 26 else major), minor" in src
    kept = os.uname
    try:
        for release, want in (("26.4.0", (27, 4)), ("26.0.0", (27, 0)), ("25.4.0", (26, 4)), ("24.6.0", (18, 6)), ("27.0.0", (27, 0)), ("27.4.0", (27, 4)), ("28.1.0", (28, 1)), ("odd", None), ("26", (27, 0))):
            os.uname = lambda r=release: os.uname_result(("Darwin", "iPhone", r, "v", "iPhone19,1"))
            assert m["ios_version"]() == want, (release, m["ios_version"]())
        os.uname = lambda: os.uname_result(("Linux", "x", "6.1.0", "v", "x86_64"))
        assert m["ios_version"]() is None and m["too_old"]() == ""
    finally:
        os.uname = kept
    box = Sandbox(sidestore=False)
    try:
        plain_siboot(box)
        for text, stops in (("26.4", True), ("18.0", True), ("27.0", False), ("27.4", False), ("28.1", False), ("junk", False)):
            r = box.setup("go", ICTRL_IOS=text)
            assert ("needs iOS 27 or later" in r.stdout) == stops and ("STEP 1 of 4" in r.stdout) != stops, (text, r.stdout)
            assert r.returncode == (1 if stops else 0), (text, r.returncode)
        assert "iPhone      iOS 27.4\n" in box.setup("status", ICTRL_IOS="27.4").stdout
        assert "iPhone      iOS 26.4 (27 or later is needed)" in box.setup("status", ICTRL_IOS="26.4").stdout
        assert re.search(r"^ok iOS +27\.4$", box.setup("doctor", ICTRL_IOS="27.4").stdout, re.M)
        r = box.setup("doctor", ICTRL_IOS="26.4")
        assert re.search(r"^NO iOS +26\.4$", r.stdout, re.M) and "First thing to fix:\n  Update iOS" in r.stdout, r.stdout
    finally:
        box.close()
    box = Sandbox()                                                      # SideStore already in: an older iOS is not this setup's business
    try:
        assert "STEP 2 of 4" in box.setup("go", ICTRL_IOS="26.4").stdout
    finally:
        box.close()


@check("log: what each run said is kept, dated, blanked and short; the report carries it; looking writes nothing")
def _():
    box = Sandbox()
    log = os.path.join(box.work, "setup.log")
    try:
        r = box.setup("log")
        assert r.returncode == 1 and "has no log yet" in r.stdout and not os.path.exists(log), r.stdout
        r = box.setup("go")
        text = read(log)
        assert re.match(r"== \d{4}-\d\d-\d\d \d\d:\d\d:\d\d  ictrl-setup 2\.17, go\n", text), text[:80]
        assert text.split("\n", 1)[1] == r.stdout, (text, r.stdout)      # word for word
        for quiet in (["status"], ["why"], ["report"], ["help"], ["log"], ["preview"], ["reset"], ["nonsense"]):
            box.setup(*quiet)
            assert read(log) == text, quiet
        assert box.setup("log").stdout == "".join(x + "\n" for x in text.splitlines()[-80:])
        out = box.setup("report").stdout
        assert "What the setup said last:" in out and "  STEP 3 of 4" in out, out
        # a stop with an address and a number in it
        m = setup_module()
        m["logging"]["on"] = True
        g = m["logged"].__globals__
        g["WORK"], g["SETUP_LOG"] = box.work, log
        m["logged"]("Sign in as ann@example.com or call 225-555-0142\nid 123456789012")
        assert read(log).endswith("Sign in as <email> or call <number>\nid <number>\n"), read(log)[-90:]
        with open(log, "w") as f:
            f.write("".join("line %d of an old log\n" % n for n in range(20000)))
        box.setup("check")
        kept = read(log).splitlines()
        assert os.path.getsize(log) < 110000 and re.fullmatch(r"line \d+ of an old log", kept[0]) and "check" in kept[-7] + kept[-8] + kept[-9] + kept[-10], kept[-10:]
        with open(log, "wb") as f:
            f.write(b"\xff\xfe broken \x00\n" * 5)
        assert "Traceback" not in box.setup("report").stdout + box.setup("log").stderr
        box.setup("reset", "yes")
        assert not os.path.exists(box.work)                              # the log goes with the rest, and does not come back
    finally:
        box.close()
    box = Sandbox(siboot=False)                                          # a first run: lines said before the folder exists are kept too
    try:
        shutil.move(os.path.join(box.work, "iCTRLUITests-Runner.ipa"), box.home)
        shutil.rmtree(box.work)
        r = box.setup("go", ICTRL_FREE_MB="20")
        assert "Only 20 MB are free" in read(log.replace(os.path.dirname(box.work), box.docs).replace(log, os.path.join(box.work, "setup.log"))), r.stdout
    finally:
        box.close()


WORKFLOW = os.path.join(os.path.dirname(SITE), ".github", "workflows", "ictrl-checks.yml")
if not os.path.isfile(WORKFLOW):
    WORKFLOW = os.environ.get("ICTRL_WORKFLOW") or "/home/claude/work/site/workflow/ictrl-checks.yml"


@check("GitHub's run: the workflow runs these checks when files change, never on a schedule, with read-only rights, from the pinned upstream commits")
def _():
    text = read(WORKFLOW)
    try:
        import yaml
    except ImportError:
        yaml = None
    if yaml is not None:
        flow = yaml.safe_load(text)
        on = flow.get("on", flow.get(True))                              # YAML reads a bare `on` as true
        assert set(on) == {"workflow_dispatch", "push"}, on                  # asked for on 25 December 2026: nothing by itself
        assert flow["permissions"] == {"contents": "read"}, flow["permissions"]
        steps = flow["jobs"]["checks"]["steps"]
        assert all("uses" not in step for step in steps), "the workflow should need no third-party action"
    assert "sh ictrl/checks/upstream.sh" in text and "python ictrl/checks/run_checks.py" in text and "python ictrl/checks/ocr_checks.py" in text
    assert "secrets." not in text and "pull_request_target" not in text
    script = read(os.path.join(HERE, "upstream.sh"))
    pinned = dict(re.findall(r'^get "\$UP/([\w/]+)" [\w./-]+ ([0-9a-f]{40})', script, re.M))
    assert set(pinned) == {"siboot_src/repo", "ictrl_src/repo", "sidestore_src", "ashell_src/repo", "ashell_src/ios_system"}, pinned
    assert setup_module()["TESTED_SHA256"] in script and "set -eu" in script
    if shutil.which("dash"):
        assert run(["dash", "-n", os.path.join(HERE, "upstream.sh")]).returncode == 0
    if shutil.which("shellcheck"):
        r = run(["shellcheck", "-s", "dash", os.path.join(HERE, "upstream.sh")])
        assert r.returncode == 0, r.stdout
    # the sources being read here are at those commits
    for name, commit in pinned.items():
        head = run(["git", "-C", os.path.join(UP, name), "rev-parse", "HEAD"]).stdout.strip()
        assert head == commit, (name, head, commit)


def remote_refs(repo):
    out = subprocess.run(["git", "ls-remote", "https://github.com/%s.git" % repo], capture_output=True, text=True,
                         timeout=90, check=True).stdout
    return dict(reversed(line.split("\t")) for line in out.splitlines() if "\t" in line)


def numbers(tag):
    return tuple(int(x) for x in re.findall(r"\d+", tag))


# --------------------------------------------------------------------- live

def fetch(url, method="GET"):
    req = urllib.request.Request(url, method=method, headers={"User-Agent": "ictrl-checks"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status, (r.read() if method == "GET" else b"")


if not OFFLINE:
    @check("live: the published files are the ones checked here")
    def _():
        for name in ("install.sh", "ictrl_setup.py", "index.html", "start.html", "apple-touch-icon.png", "ictrl_ocr.py", "ocr.sh", "ocr.html",
                     "checks/run_checks.py", "checks/ocr_checks.py", "checks/load_real.py", "checks/upstream.sh", "checks/make_ocr_page.py",
                     "checks/apple_ocr.sh"):
            status, body = fetch(RAW + name + "?check=" + hashlib.sha256(open(os.path.join(SITE, name), "rb").read()).hexdigest()[:8])
            assert status == 200, (name, status)
            assert body == open(os.path.join(SITE, name), "rb").read(), name + " differs from the published copy"

    @check("upstream: siboot, iCTRL, SideStore and Minis are still the versions these checks ran against")
    def _():
        moved = []
        m = setup_module()
        refs = remote_refs("FrizzleM/siboot")
        head = refs.get("HEAD", "")
        if head != "ab05266b37d5551d46a9788cd7eeb5709e04f45b":
            moved.append("siboot's main branch moved to %s (checked: ab05266, 2.6.1)" % head[:7])
        tags = [r[10:] for r in remote_refs("OpenMinis/iCTRL") if re.fullmatch(r"refs/tags/v\d+(\.\d+){1,3}", r)]
        newest = max(tags, key=numbers)
        # v1.98.26: its source passes these checks too; the setup stays on the package whose checksum was compared with GitHub's own.
        if newest not in (m["TESTED_RELEASE"], "v1.98.26"):
            moved.append("iCTRL %s is out (checked: %s)" % (newest, m["TESTED_RELEASE"]))
        # SideStore's repository carries AltStore's old tags too (1.0 to 1.4.3): its own releases are the rest.
        altstore = {"1.0", "1.0.1", "1.1.1", "1.1.2", "1.1.3", "1.2", "1.3", "1.3.1", "1.3.2", "1.3.5", "1.4.3"}
        tags = [r[10:] for r in remote_refs("SideStore/SideStore") if re.fullmatch(r"refs/tags/\d+(\.\d+){1,2}", r)]
        newest = max((t for t in tags if t not in altstore), key=numbers)
        if newest != "0.6.4":
            moved.append("SideStore %s is out (checked: 0.6.4)" % newest)
        tags = [r[10:] for r in remote_refs("OpenMinis/OpenMinis") if re.fullmatch(r"refs/tags/ios-v[\w.-]+", r)]
        newest = max(tags, key=numbers)
        pinned = m["MINIS_BASE"].rstrip("/").rsplit("/", 1)[1]
        if newest not in (pinned, "ios-v1.17-beta-build30"):
            moved.append("Minis %s is out (the setup installs %s)" % (newest, pinned))
        assert not moved, "; ".join(moved)

    @check("live: the runner package downloads and matches the pinned SHA-256")
    def _():
        m = setup_module()
        status, body = fetch(m["BASE"] + m["RUNNER_IPA"])
        assert status == 200 and hashlib.sha256(body).hexdigest() == m["RUNNER_SHA256"]

    if os.environ.get("ICTRL_HEAVY") == "1":
        @check("live, heavy: both Minis packages match their pinned checksums byte for byte, and are the app the setup looks for")
        def _():
            m = setup_module()
            want = {"minis": (3, "129 MB"), "minis-basic": (0, "124 MB")}
            for which, (name, digest) in m["MINIS"].items():
                status, body = fetch(m["MINIS_BASE"] + name)
                assert status == 200 and hashlib.sha256(body).hexdigest() == digest, name
                assert "%.0f MB" % (len(body) / 1048576) == want[which][1] == m["MINIS_SIZE"][which], (name, len(body))
                with zipfile.ZipFile(__import__("io").BytesIO(body)) as z:
                    info = plistlib.loads(z.read("Payload/Minis.app/Info.plist"))
                    extensions = [n for n in z.namelist() if re.fullmatch(r"Payload/Minis\.app/PlugIns/[^/]+\.appex/Info\.plist", n)]
                assert info["CFBundleIdentifier"] == m["MINIS_ID"] and info["CFBundleName"] == "Minis", info["CFBundleIdentifier"]
                schemes = [x for t in info.get("CFBundleURLTypes", []) for x in t.get("CFBundleURLSchemes", [])]
                assert "minis" in schemes and len(extensions) == want[which][0], (schemes, extensions)   # 1 app + 3 extensions = 4 App IDs

    @check("live: both Minis packages and siboot's install script are where the links point")
    def _():
        m = setup_module()
        for name, _digest in m["MINIS"].values():
            assert fetch(m["MINIS_BASE"] + name, "HEAD")[0] == 200, name
        sums = fetch(m["MINIS_BASE"] + "SHA256SUMS.txt")[1].decode()
        for name, digest in m["MINIS"].values():
            assert digest in sums and name in sums, name
        status, body = fetch("https://raw.githubusercontent.com/FrizzleM/siboot/main/ashell/install.sh")
        assert status == 200 and b"SIBOOT_NO_START" in body


failed = [r for r in results if not r[0]]
for ok, name, why in results:
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "\n      " + why))
print("\n%d checks, %d failed" % (len(results), len(failed)))
sys.exit(len(failed))
