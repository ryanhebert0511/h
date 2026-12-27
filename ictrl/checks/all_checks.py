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
        assert p.type("mytools help").out.startswith("mytools: your iPhone tools") and p.type("mytools nonsense").returncode == 2
        r = p.type("mytools help | head -1")
        assert not r.err, r.err
        p.command("pbcopy", "exit 1")
        r = p.type("mytools report")
        assert r.returncode == 0 and "Select the lines above" in r.out and not r.err, r.out + r.err


@check("mytools is the front door: read, chats, key, any ictrl-ocr command and any file go to the right tool; phone says where to start")
def _():
    with Phone() as p:
        r = p.type("python3 %s/mytools.py read last" % p.site)
        assert r.returncode == 1 and "isn't installed yet" in r.out, r.out
        three_in(p, p.install())
        write(p.docs + "/a note.txt", "Rent due 02/01/2091\n")
        r = p.type("mytools read --version")
        assert r.out.startswith("ictrl-ocr "), r.out + r.err
        r = p.type("mytools chats --help")
        assert "ocr" in (r.out + r.err).lower(), r.out + r.err
        r = p.type("mytools key help")
        assert "claudekey" in r.out.lower(), r.out + r.err
        r = p.type("mytools 'a note.txt' --dates")
        assert r.out.startswith("2091-02-01"), r.out + r.err
        r = p.type("mytools form 'a note.txt'")
        assert r.returncode == 1, (r.returncode, r.out + r.err)                       # an ictrl-ocr command, exit code and all
        assert len(p.type("mytools features").out.splitlines()) > 212
        r = p.type("mytools phone")
        assert r.returncode == 1 and "h/ictrl/" in r.out, r.out
        write(p.docs + "/ictrl/ictrl_setup.py", "import sys\nprint('setup got', sys.argv[1:])\nsys.exit(3)\n")
        r = p.type("mytools phone status")
        assert r.returncode == 3 and "setup got ['status']" in r.out, r.out
        p.command("openurl", 'echo "$1" > "%s/opened"' % p.home)
        assert p.type("mytools site").returncode == 0 and read(p.home + "/opened").strip() == HOME_URL + "/"


@check("mytools status tells installed from newest, without a connection too; remove asks first and leaves what is the person's")
def _():
    with Phone() as p:
        three_in(p, p.install())
        out = p.type("mytools status").out
        assert out.count("  newest") == 4 and "update ready" not in out, out
        write(p.docs + "/bin/ictrl-ocr", 'VERSION = "1.0"\n')
        os.remove(p.docs + "/claudekey.py")
        out = p.type("mytools status").out
        assert re.search(r"ictrl-ocr +1\.0  update ready: ", out) and re.search(r"claudekey +not installed", out) and "To install what is missing" in out, out
        out = p.type("mytools status", MYTOOLS_BASE="http://127.0.0.1:9").out
        assert "couldn't be asked" in out and "OCR Plus" in out, out
        write(p.docs + "/Evidence/general/log.jsonl", "{}\n")
        write(p.docs + "/ictrl-ocr/readings.json", "[]")
        before = sorted(os.listdir(p.docs))
        r = p.type("mytools remove")
        assert "This would remove" in r.out and sorted(os.listdir(p.docs)) == before, r.out
        r = p.type("mytools remove --yes")
        assert r.returncode == 0 and "Removed." in r.out, r.out + r.err
        assert sorted(os.listdir(p.docs)) == ["Evidence", "bin", "ictrl-ocr"] and os.listdir(p.docs + "/bin") == [], os.listdir(p.docs)


@check("the iOS version comes from the kernel as Apple numbers it")
def _():
    m = runpy.run_path(os.path.join(ALL, "mytools.py"), run_name="x")
    kept, platform = os.uname, sys.platform
    try:
        sys.platform = "ios"
        for release, want in (("24.6.0", "iOS 18.6"), ("25.4.0", "iOS 26.4"), ("27.4.0", "iOS 27.4"), ("odd", "not an iPhone")):
            os.uname = lambda r=release: os.uname_result(("Darwin", "iPhone", r, "v", "iPhone18,1"))
            assert m["ios"]() == want, (release, m["ios"]())
    finally:
        os.uname, sys.platform = kept, platform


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
    mine = read(os.path.join(ALL, "mytools.py"), "rb")
    assert listed == {name: {"version": m["version_in"](body), "sha256": hashlib.sha256(body).hexdigest()} for name, body in (("ictrl-ocr", data), ("mytools", mine))}, listed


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


@check("the page: its install button is the one line, before and after its program loads, and its links to the other tools work")
def _():
    text = read(os.path.join(ALL, "index.html"))
    p = Page()
    p.feed(text)
    lines = dict(re.findall(r'"([\w-]+)": "([^"]+)"', re.search(r"export const run = \{(.*?)\};", read(os.path.join(ALL, "paper", "commands.js")), re.S).group(1)))
    assert lines["install"] == LINE and {x.split()[0] for x in lines.values()} == {"curl", "ictrl-ocr", "mytools"}, lines
    from urllib.parse import unquote
    assert [unquote(x) for x in p.links if x.startswith("ashell:")] == ["ashell:" + LINE], p.links
    screens = "".join(read(os.path.join(ALL, "paper", n)) for n in os.listdir(os.path.join(ALL, "paper")) if n.startswith("view-"))
    for part in ("ocr/", "claudekey/", "ictrl/"):
        assert 'SITE + "%s"' % part in screens, part
        with urllib.request.urlopen(HOME_URL.rstrip("/") + "/" + part, timeout=30) as r:
            assert r.status == 200, part
    try:
        import html5lib
    except ImportError:
        return
    html5lib.HTMLParser(strict=True).parse(text)


@check("no private data in what is published: no phone number, no mail address, no key")
def _():
    for root, _, names in os.walk(ALL):
        for name in names:
            if os.sep + "lib" in root:  # other people's code, unchanged
                continue
            text = read(os.path.join(root, name), "rb").decode("utf-8", "replace")
            assert not [x for x in re.findall(r"225[-. )]*\d{3}[-. ]?\d{4}", text) if "555-01" not in x], name
            assert not re.search(r"[\w.]+@(?:gmail|icloud|yahoo|muse)\.|sk-ant-[A-Za-z0-9]{4}", text), name


@check("live: the published files are the ones checked here, and the published line installs all three")
def _():
    if not os.environ.get("LIVE"):
        return "skipped: LIVE=1 runs it"
    every = [os.path.relpath(os.path.join(r, n), ALL).replace(os.sep, "/") for r, _, ns in os.walk(ALL) for n in ns]
    for name, mine in [("", "index.html")] + [(n, n) for n in every if n != "index.html"]:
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
