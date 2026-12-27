#!/usr/bin/env python3
"""Checks of the one-tap install of all three tools (all/install.sh, all/mytools.py,
all/index.html), in a pretend a-Shell, against a stand-in of the whole site.

  python3 checks/all_checks.py            against the files here and the site as published
  LIVE=1 python3 checks/all_checks.py     also: the published files are these, and install

Each run gets a home folder of its own, an `ocr` command that reads the test
picture right, and a `pbcopy` that writes down what it was given.
"""
import contextlib
import functools
import hashlib
import html.parser
import http.server
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(HERE)
ALL = os.path.join(SITE, "all")
HOME_URL = "https://ryanhebert0511.github.io/h"
LINE = "curl -fsSL %s/install.sh | sh" % HOME_URL
THEIRS = ("ocr/ocr_plus.py", "ocr/version.json", "claudekey/claudekey.py", "claudekey/install.sh")
CHECKS = []


def check(name):
    def add(f):
        CHECKS.append((name, f))
        return f
    return add


def read(path, mode="r"):
    with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
        return f.read()


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())


@functools.lru_cache(None)
def theirs(name):
    """A file of the two other tools, as it is published now."""
    with urllib.request.urlopen("%s/%s" % (HOME_URL, name), timeout=60) as r:
        return r.read()


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path in self.server.cut:            # promises the whole file, sends half
            body = read(os.path.join(self.directory, self.path[1:]), "rb")
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            with contextlib.suppress(OSError):
                self.wfile.write(body[:len(body) // 2])
            self.close_connection = True
            return
        super().do_GET()


class Phone:
    """A pretend a-Shell with a stand-in of the site."""

    def __init__(self):
        self.home = tempfile.mkdtemp(prefix="mytools-")
        self.docs = os.path.join(self.home, "Documents")
        self.site = os.path.join(self.home, "site")
        os.makedirs(self.docs)
        for name in ("install.sh", "mytools.py", "tools.json"):
            write(os.path.join(self.site, name), read(os.path.join(ALL, name), "rb"))
        write(self.site + "/ictrl/ictrl_ocr.py", read(os.path.join(SITE, "ictrl_ocr.py"), "rb"))
        for name in THEIRS:
            write(os.path.join(self.site, name), theirs(name))
        self.command("ocr", "echo 'Reading works on this iPhone'")
        self.command("pbcopy", 'cat > "%s/clipboard"' % self.home)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=self.site))
        self.server.cut = set()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d" % self.server.server_port

    def command(self, name, body):
        path = os.path.join(self.home, "tools", name)
        write(path, "#!/bin/sh\n%s\n" % body)
        os.chmod(path, 0o755)

    def env(self, **more):
        env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
        env.update(HOME=self.home, TERM_PROGRAM="a-Shell", MYTOOLS_BASE=self.base, no_proxy="127.0.0.1",
                   PATH=os.pathsep.join([self.home + "/tools", self.docs + "/bin", os.path.dirname(sys.executable), os.environ["PATH"]]))
        env.update(more)
        return env

    def type(self, line, **more):
        r = subprocess.run(["dash", "-c", line], cwd=self.docs, env=self.env(**more), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        r.out, r.err = r.stdout.decode(), r.stderr.decode()
        assert "Traceback" not in r.out + r.err, r.out + r.err
        return r

    def install(self, **more):
        return self.type("curl -fsSL %s/install.sh | sh" % self.base, **more)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.home, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def three_in(phone, r):
    assert r.returncode == 0 and "DONE: 3 of 3 installed and tested." in r.out and "PROBLEM" not in r.out and not r.err, r.out + r.err
    for name in ("bin/ictrl-ocr", "bin/ocrplus", "bin/mytools", "claudekey.py", "ocrplus/ocr_plus.py"):
        assert os.path.isfile(os.path.join(phone.docs, name)), name
    for name in ("ictrl-ocr", "ocrplus", "mytools"):
        assert os.access(os.path.join(phone.docs, "bin", name), os.X_OK), name
    left = [x for x in os.listdir(phone.docs) + os.listdir(phone.docs + "/bin") + os.listdir(phone.docs + "/ocrplus") + os.listdir(phone.docs + "/mytools") if x.endswith((".new", ".part"))]
    assert not left, left


@check("one line, nothing asked: all three in, tested, working as commands, and nothing half-done left behind")
def _():
    with Phone() as p:
        r = p.install()
        three_in(p, r)
        assert max(len(x) for x in r.out.splitlines()) <= 54, [x for x in r.out.splitlines() if len(x) > 54]
        assert "ictrl-ocr" in p.type("ictrl-ocr --version").out
        assert p.type("ocrplus --selftest").returncode == 0
        assert p.type("python3 claudekey.py selftest").returncode == 0
        assert not os.path.exists(p.home + "/clipboard"), "the install must leave the clipboard alone"
        said = read(p.docs + "/mytools/last-result.txt")
        assert re.search(r"\d{4}-\d\d-\d\d \d\d:\d\d$", said.strip()) and said.count("OK  ") == 3, said


@check("again, and over older copies: updates in place, and the person's own settings stay")
def _():
    with Phone() as p:
        three_in(p, p.install())
        conf = p.docs + "/ocrplus/ocr_plus_config.json"
        mine = json.loads(read(conf))
        mine["names"] = ["Zebulon"]
        write(conf, json.dumps(mine))
        write(p.docs + "/bin/ictrl-ocr", "old")
        write(p.docs + "/claudekey.py", "old")
        write(p.docs + "/mytools/mytools.py", "old")
        three_in(p, p.install())
        assert json.loads(read(conf))["names"] == ["Zebulon"]
        assert read(p.docs + "/bin/ictrl-ocr", "rb") == read(SITE + "/ictrl_ocr.py", "rb") and read(p.docs + "/claudekey.py", "rb") == theirs("claudekey/claudekey.py")
        three_in(p, p.type("mytools"))
        three_in(p, p.type("mytools update"))


@check("one tool in trouble never stops the other two, and says why: missing, changed, cut short, crashing, failing its test, closing its output")
def _():
    crash = b'VERSION = "9.9"\nprint("mail me at a.b@example.com or 225-555-0142, key sk-ant-abc123_x")\nraise RuntimeError("boom")\n'
    cases = (
        ("missing", lambda p: os.remove(p.site + "/ocr/ocr_plus.py"), "OCR Plus", "the site answered 404"),
        ("changed", lambda p: write(p.site + "/claudekey/claudekey.py", theirs("claudekey/claudekey.py") + b"\n#"), "claudekey", "doesn't match its fingerprint"),
        ("no fingerprint", lambda p: write(p.site + "/claudekey/install.sh", b"echo hi\n"), "claudekey", "doesn't match its fingerprint"),
        ("no list", lambda p: write(p.site + "/tools.json", b"<html>"), "ictrl-ocr", "JSONDecodeError"),
        ("odd list", lambda p: write(p.site + "/tools.json", b"[]"), "ictrl-ocr", "AttributeError"),
        ("cut short", lambda p: p.server.cut.add("/ictrl/ictrl_ocr.py"), "ictrl-ocr", "Couldn't download it"),
        ("crashing", lambda p: (write(p.site + "/ictrl/ictrl_ocr.py", crash), write(p.site + "/tools.json", json.dumps({"ictrl-ocr": {"sha256": hashlib.sha256(crash).hexdigest()}}))), "ictrl-ocr", "RuntimeError: boom"),
        ("closing", lambda p: (write(p.site + "/ictrl/ictrl_ocr.py", b"import sys\nsys.stdout.close()\nsys.exit('no')\n"),
                               write(p.site + "/tools.json", json.dumps({"ictrl-ocr": {"sha256": hashlib.sha256(b"import sys\nsys.stdout.close()\nsys.exit('no')\n").hexdigest()}}))), "ictrl-ocr", "PROBLEM"),
        ("no reading", lambda p: p.command("ocr", "exit 1"), "ictrl-ocr", "its test found a problem"),
    )
    for label, spoil, name, why in cases:
        with Phone() as p:
            spoil(p)
            r = p.install()
            assert r.returncode == 1 and "2 of 3 installed and tested." in r.out and why in r.out and not r.err, (label, r.out, r.err)
            said = read(p.docs + "/mytools/last-result.txt")
            assert re.findall(r"(?m)^PROBLEM  (\S+(?: Plus)?)", said) == [name], (label, said)
            everything = r.out + said + read(p.docs + "/mytools/last-install.log")
            for private in ("a.b@example.com", "555-0142", "sk-ant-abc"):
                assert private not in everything, (label, private)


@check("no connection: says so, keeps what was there, and a first install leaves nothing broken")
def _():
    with Phone() as p:
        three_in(p, p.install())
        before = {n: read(os.path.join(p.docs, n), "rb") for n in ("bin/ictrl-ocr", "ocrplus/ocr_plus.py", "claudekey.py")}
        off = "http://127.0.0.1:9"
        r = p.type("sh %s/install.sh" % p.site, MYTOOLS_BASE=off)
        assert "using the copy already here" in r.out and "0 of 3" in r.out and r.out.count("Couldn't download it") >= 4, r.out + r.err
        assert before == {n: read(os.path.join(p.docs, n), "rb") for n in before}
        assert p.type("ocrplus --selftest").returncode == 0
    with Phone() as p:
        r = p.type("sh %s/install.sh" % p.site, MYTOOLS_BASE="http://127.0.0.1:9")
        assert "Check the connection" in r.out and "3 tools" not in r.out and os.listdir(p.docs + "/mytools") == [], r.out + r.err


@check("outside a-Shell it installs nothing and says where it runs")
def _():
    with Phone() as p:
        r = p.install(TERM_PROGRAM="xterm")
        assert "This runs in a-Shell" in r.out and os.listdir(p.docs) == [], r.out


@check("mytools: report copies the result, help explains, a wrong word shows the help, | head ends quietly, no clipboard is no error")
def _():
    with Phone() as p:
        r = p.type("python3 %s/mytools.py report" % p.site)
        assert r.returncode == 1 and "Nothing is installed yet" in r.out, r.out
        three_in(p, p.install())
        r = p.type("mytools report")
        assert r.returncode == 0 and "Copied." in r.out and read(p.home + "/clipboard") == read(p.docs + "/mytools/last-result.txt"), r.out + r.err
        assert p.type("mytools help").out.startswith("mytools: installs") and p.type("mytools nonsense").returncode == 2
        r = p.type("mytools help | head -1")
        assert not r.err, r.err
        p.command("pbcopy", "exit 1")
        r = p.type("mytools report")
        assert r.returncode == 0 and "Select the lines above" in r.out and not r.err, r.out + r.err


@check("the script is a-Shell's kind of script, and the Python is standard library, 3.7 or later, and reaches only its own site")
def _():
    path = os.path.join(ALL, "install.sh")
    assert subprocess.run(["dash", "-n", path]).returncode == 0
    if shutil.which("shellcheck"):
        r = subprocess.run(["shellcheck", "-s", "dash", path], stdout=subprocess.PIPE)
        assert r.returncode == 0, r.stdout.decode()
    code = "\n".join(x for x in read(path).splitlines() if not x.lstrip().startswith("#"))
    assert not re.search(r"(?m)^\s*(?:exit|cd)\b|<<|(?<!\|)\|(?!\|)|python3 -c", code), code
    assert "#   " + LINE in read(path)
    text = read(os.path.join(ALL, "mytools.py"))
    compile(text, "mytools.py", "exec", dont_inherit=True)
    assert set(re.findall(r"https?://[^\s/\"']+", text)) == {"https://ryanhebert0511.github.io"}, text
    if hasattr(sys, "stdlib_module_names"):
        used = set(re.findall(r"(?m)^\s*import (\w+)", text))
        assert used - set(sys.stdlib_module_names) == {"certifi"}, used
    assert "input(" not in text and "eval(" not in text


@check("tools.json names the very ictrl-ocr that is published next to it")
def _():
    listed = json.loads(read(os.path.join(ALL, "tools.json")))
    data = read(os.path.join(SITE, "ictrl_ocr.py"), "rb")
    m = runpy.run_path(os.path.join(ALL, "mytools.py"), run_name="x")
    assert listed == {"ictrl-ocr": {"version": m["version_in"](data), "sha256": hashlib.sha256(data).hexdigest()}}, listed


class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids, self.script, self.inside = [], [], "", ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.inside = tag
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "a":
            self.links.append(attrs.get("href", ""))

    def handle_endtag(self, tag):
        self.inside = ""

    def handle_data(self, data):
        if self.inside == "script":
            self.script += data


@check("the page: its button is the one line, every other button runs what exists, its links work, and it claims no iPhone run")
def _():
    text = read(os.path.join(ALL, "index.html"))
    p = Page()
    p.feed(text)
    commands = dict(re.findall(r'"?([\w-]+)"?: "([^"]+)"', re.search(r"const run = \{(.*?)\};", p.script, re.S).group(1)))
    assert commands["install"] == LINE, commands
    assert set(commands) <= set(p.ids) and len(p.ids) == len(set(p.ids)), (commands, p.ids)
    assert {x.split()[0] for x in commands.values()} == {"curl", "ictrl-ocr", "mytools"}, commands
    for link in p.links:
        assert link == "#" or link.startswith("https://"), link
        if link.startswith("https://ryanhebert0511.github.io/h/"):
            with urllib.request.urlopen(link, timeout=30) as r:
                assert r.status == 200, link
    assert "not yet run on an iPhone" in text.replace("\n", " ") or "None of this has run on an iPhone yet" in text, "the page must say what is unproven"
    assert "—" not in text and "sideinstaller.com" not in text
    try:
        import html5lib
    except ImportError:
        return
    html5lib.HTMLParser(strict=True).parse(text)


@check("no private data in what is published: no phone number, no mail address, no key")
def _():
    for name in os.listdir(ALL):
        text = read(os.path.join(ALL, name), "rb").decode("utf-8", "replace")
        assert not re.search(r"225[-. )]*\d{3}[-. ]?\d{4}|[\w.]+@(?:gmail|icloud|yahoo|muse)\.|sk-ant-[A-Za-z0-9]{4}", text), name


@check("live: the published files are the ones checked here, and the published line installs all three")
def _():
    if not os.environ.get("LIVE"):
        return "skipped: LIVE=1 runs it"
    for name, mine in (("", "index.html"), ("install.sh",) * 2, ("mytools.py",) * 2, ("tools.json",) * 2):
        with urllib.request.urlopen(urllib.request.Request("%s/%s" % (HOME_URL, name), headers={"Cache-Control": "no-cache"}), timeout=60) as r:
            assert r.read() == read(os.path.join(ALL, mine), "rb"), "%s differs from the published copy" % mine
    with Phone() as p:
        env = {k: v for k, v in os.environ.items() if k.lower().endswith("_proxy")}
        three_in(p, p.type(LINE, MYTOOLS_BASE="", **env))


def main():
    bad = 0
    for name, f in CHECKS:
        try:
            note = f()
            print("PASS  %s%s" % (name, " (%s)" % note if note else ""), flush=True)
        except Exception as e:
            bad += 1
            print("FAIL  %s\n      %s: %s" % (name, type(e).__name__, str(e)[:3000]), flush=True)
            if not isinstance(e, AssertionError):
                traceback.print_exc()
    print("\n%d checks, %d failed" % (len(CHECKS), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
