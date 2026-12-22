#!/usr/bin/env python3
"""Checks on ictrl-ocr: one for each of its 100 numbered features, and more on
what must never happen. Exit status is the number of failures.

    python3 ocr_checks.py            all of them
    python3 ocr_checks.py 24 54      only those numbers

Pictures are drawn here and read for real, by Tesseract behind a stand-in for
a-Shell's `ocr` command that takes the same arguments, shrinks to the same
4096 pixels and gives the same messages (read from a-Shell's source). Apple's
own text recognition runs only on an iPhone: it is not what is checked here.
The screen is a stand-in for the iCTRL runner behind iCTRL's real client.
Needs: Pillow, tesseract (eng, spa), ImageMagick, pdftoppm.
"""

import base64
import csv
import hashlib
import hmac
import io
import json
import os
import random
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.environ.get("ICTRL_SITE") or os.path.dirname(HERE)
TOOL = os.path.join(SITE, "ictrl_ocr.py")
UP = os.environ.get("ICTRL_UPSTREAM") or "/home/claude/dl"
IPA = UP + "/ictrl/iCTRLUITests-Runner.ipa"
FONT = next(p for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",) if os.path.isfile(p))
ONLY = [int(x) for x in sys.argv[1:] if x.isdigit()]

OCR = r'''#!%s
import os, shutil, subprocess, sys, tempfile
from PIL import Image, ImageOps
args, langs, fast, i = sys.argv[1:], ["en"], False, 0
usage = "Usage: ocr [-l language[,language...]] [--fast] [--] file ...\n"
while i < len(args):
    if args[i] == "--":
        i += 1
        break
    if args[i] in ("-h", "--help"):
        print(usage, end="")
        sys.exit(0)
    if args[i] == "--fast":
        fast = True
    elif args[i] == "-l":
        i += 1
        langs = args[i].split(",")
    elif args[i].startswith("-"):
        sys.exit("ocr: unknown option: " + args[i] + "\n" + usage)
    else:
        break
    i += 1
with open(os.path.join(os.environ["SEEN"], "asked"), "a") as f:
    f.write(repr(sys.argv[1:]) + "\n")
known = {"en": "eng", "es": "spa"}
for l in langs:
    if l.lower().split("-")[0] not in known:
        sys.stderr.write("ocr: unsupported language for %%s recognition: %%s\n" %% ("fast" if fast else "accurate", l))
        sys.exit(1)
lang, status = "+".join(known[l.lower().split("-")[0]] for l in langs), 0
for path in args[i:]:
    work = tempfile.mkdtemp()
    try:
        if not os.path.exists(path):
            raise OSError("The file doesn\u2019t exist.")
        if open(path, "rb").read(5) == b"%%PDF-":
            subprocess.run(["pdftoppm", "-r", "200", "-png", path, work + "/p"], check=True, stderr=subprocess.DEVNULL)
            pages = [Image.open(os.path.join(work, n)) for n in sorted(os.listdir(work))]
        else:
            try:
                im = Image.open(path)
                im.load()
            except Exception:
                raise OSError("The file isn\u2019t in the correct format.") from None
            im = ImageOps.exif_transpose(im)
            im.thumbnail((4096, 4096))
            low, high = im.convert("L").getextrema()
            pages = [im] if high - low >= int(os.environ.get("ENGINE_NEEDS", "0")) else []     # an engine that misses faint words
        for im in pages:
            page = os.path.join(work, "page.png")
            if im.mode in ("RGBA", "LA"):
                under = Image.new("RGB", im.size, (0, 0, 0))
                under.paste(im, mask=im.getchannel("A"))
                im = under
            im.convert("RGB").save(page)
            out = subprocess.run(["tesseract", page, "-", "-l", lang, "--psm", "6"], capture_output=True, text=True,
                                 env=dict(os.environ, OMP_THREAD_LIMIT="1")).stdout
            for line in out.splitlines():
                if line.strip():
                    print(line)
    except (OSError, subprocess.CalledProcessError) as e:
        sys.stderr.write("ocr: %%s: %%s\n" %% (path, e))
        status = 1
    finally:
        shutil.rmtree(work, ignore_errors=True)
sys.exit(status)
''' % sys.executable
SHIMS = {"ocr": OCR,
         "magick": "#!/bin/sh\necho \"$@\" >> \"$SEEN/magick\"\nif command -v /usr/bin/magick >/dev/null 2>&1; then exec /usr/bin/magick \"$@\"; fi\nexec convert \"$@\"\n",
         "pbcopy": "#!/bin/sh\ncat > \"$SEEN/clipboard\"\n",
         "pbpaste": "#!/bin/sh\ncat \"$SEEN/clipboard\" 2>/dev/null\n",
         "say": "#!/bin/sh\n[ \"$1\" = -f ] && cp \"$2\" \"$SEEN/spoken\"\n"}

results, numbered = [], {}


def record(name, fn):
    began = time.time()
    try:
        fn()
        results.append((True, name, "", time.time() - began))
    except Exception as e:
        results.append((False, name, "%s: %s" % (type(e).__name__, str(e)[:700]), time.time() - began))


def feature(number):
    def wrap(fn):
        assert number not in numbered, number
        numbered[number] = fn
        if not ONLY or number in ONLY:
            record("%3d %s" % (number, fn.__name__.strip("_").replace("_", " ")), fn)
        return fn
    return wrap


def also(name):
    def wrap(fn):
        if not ONLY:
            record("    " + name, fn)
        return fn
    return wrap


class Phone:
    """A pretend a-Shell: Documents, and its commands on the PATH."""

    def __init__(self, without=()):
        self.home = tempfile.mkdtemp(prefix="ictrl-ocr-check-")
        self.docs = os.path.join(self.home, "Documents")
        self.tools = os.path.join(self.home, "tools")
        os.makedirs(self.docs)
        os.makedirs(self.tools)
        for name, body in SHIMS.items():
            if name not in without:
                path = os.path.join(self.tools, name)
                with open(path, "w") as f:
                    f.write(body)
                os.chmod(path, 0o755)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        shutil.rmtree(self.home, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.docs, name)

    def env(self, **more):
        env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
        env.update({"HOME": self.home, "ICTRL_SETUP_DOCS": self.docs, "SEEN": self.home, "TERM_PROGRAM": "a-Shell",
                    "PATH": self.tools + os.pathsep + env.get("PATH", ""), "PYTHONIOENCODING": "utf-8",
                    "https_proxy": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9", "no_proxy": "127.0.0.1"})
        env.update(more)
        return env

    def run(self, *args, **more):
        data = more.pop("data", "")
        r = subprocess.run([sys.executable, TOOL] + [str(a) for a in args], env=self.env(**more), cwd=self.docs, input=data,
                           capture_output=True, text=True, timeout=240)
        assert "Traceback" not in r.stdout + r.stderr and "didn't expect" not in r.stderr, (args, r.stdout, r.stderr)
        return r

    def lines(self, *args, **more):
        r = self.run(*args, **more)
        assert r.returncode == 0, (args, r.returncode, r.stdout, r.stderr)
        return r.stdout.splitlines()

    def seen(self, name):
        try:
            with open(os.path.join(self.home, name), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def asked(self):
        return len(self.seen("asked").splitlines())

    def write(self, name, lines):
        with open(self.path(name), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return name

    def draw(self, name, lines, size=44, ink=(20, 20, 20), paper=(255, 255, 255), width=1206, top=60, gap=1.6, height=None, left=60, mode="RGB"):
        font = ImageFont.truetype(FONT, size)
        im = Image.new(mode, (width, height or int(top * 2 + len(lines) * size * gap)), paper)
        pen = ImageDraw.Draw(im)
        for i, line in enumerate(lines):
            pen.text((left, top + int(i * size * gap)), line, font=font, fill=ink)
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        im.save(self.path(name))
        return im


def eq(got, want):
    assert got == want, "got %r, want %r" % (got, want)


def text_only(*args, lines, **more):
    """What the tool prints for a .txt of `lines`: the text features, without a picture."""
    with Phone() as phone:
        phone.write("in.txt", lines)
        return phone.lines("in.txt", *args, **more)


GREETING = ["The library closes at noon", "Bring your card on Monday"]

# --------------------------------------------------------------- 1 to 16: where the text comes from


@feature(1)
def pictures():
    with Phone() as phone:
        im = phone.draw("a.png", GREETING)
        im.save(phone.path("b.jpg"), quality=95)
        im.save(phone.path("c.webp"))
        im.save(phone.path("d.gif"))
        im.save(phone.path("e.tiff"))
        for name in ("a.png", "b.jpg", "c.webp", "d.gif", "e.tiff"):
            eq(phone.lines(name), GREETING)
        with open(phone.path("photo.HEIC"), "wb") as f:       # the engine reads HEIC itself: the tool only has to hand it over as it is
            f.write(b"\0\0\0\x18ftypheic")
        phone.run("photo.HEIC")
        assert "photo.HEIC'" in phone.seen("asked").splitlines()[-1], phone.seen("asked")


@feature(2)
def pdf_every_page():
    with Phone() as phone:
        one = phone.draw("1.png", ["First page words here"])
        two = phone.draw("2.png", ["Second page words here"])
        one.save(phone.path("bill.pdf"), save_all=True, append_images=[two], resolution=150)
        eq(phone.lines("bill.pdf"), ["First page words here", "Second page words here"])


@feature(3)
def several_in_order():
    with Phone() as phone:
        phone.draw("z.png", ["Zebra comes first"])
        phone.draw("a.png", ["Apple comes second"])
        eq(phone.lines("z.png", "a.png"), ["== z.png ==", "Zebra comes first", "", "== a.png ==", "Apple comes second"])


@feature(4)
def folder_in_natural_order():
    with Phone() as phone:
        for n in (10, 2, 1):
            phone.draw("trip/photo%d.png" % n, ["Picture number %d" % n])
        phone.write("trip/notes.doc", ["not a picture"])
        phone.draw("trip/.hidden.png", ["Hidden words"])
        phone.draw("trip/inner/deep.png", ["Inner words"])
        eq([x for x in phone.lines("trip") if x and not x.startswith("==")], ["Picture number 1", "Picture number 2", "Picture number 10"])


@feature(5)
def deep_folders():
    with Phone() as phone:
        phone.draw("trip/a.png", ["Outer words"])
        phone.draw("trip/inner/b.png", ["Inner words"])
        out = phone.lines("trip", "--deep")
        assert "Inner words" in out and "Outer words" in out and "== inner/b.png ==" in out, out


def aged(phone, name, hours):
    when = time.time() - hours * 3600
    os.utime(phone.path(name), (when, when))


@feature(6)
def last_picture():
    with Phone() as phone:
        phone.draw("old.png", ["Old words"])
        phone.draw("new.png", ["New words"])
        aged(phone, "old.png", 1)
        phone.write("newer.txt", ["not a picture"])
        eq(phone.lines("last"), ["New words"])
        shutil.rmtree(phone.docs)
        os.makedirs(phone.docs)
        r = phone.run("last")
        assert r.returncode == 2 and "there is no picture in Documents" in r.stderr, r.stderr


@feature(7)
def last_three_oldest_first():
    with Phone() as phone:
        for hours, word in ((4, "One"), (3, "Two"), (2, "Three"), (1, "Four")):
            phone.draw(word + ".png", [word + " words"])
            aged(phone, word + ".png", hours)
        eq([x for x in phone.lines("last", "3") if x.endswith("words")], ["Two words", "Three words", "Four words"])


@feature(8)
def since_two_hours():
    with Phone() as phone:
        for hours, word in ((50, "Days"), (3, "Three"), (0.2, "Fresh")):
            phone.draw("p/%s.png" % word, [word + " words"])
            aged(phone, "p/%s.png" % word, hours)
        eq(phone.lines("p", "--since", "2h"), ["Fresh words"])
        eq(len([x for x in phone.lines("p", "--since", "1d") if x.endswith("words")]), 2)
        eq(phone.lines("p", "--since", "30m"), ["Fresh words"])
        assert "--since takes a number" in phone.run("p", "--since", "soon").stderr


@feature(9)
def zip_of_pictures():
    with Phone() as phone:
        phone.draw("a.png", ["Packed words one"])
        phone.draw("b.png", ["Packed words two"])
        with zipfile.ZipFile(phone.path("pics.zip"), "w") as z:
            z.write(phone.path("b.png"), "in/p10.png")
            z.write(phone.path("a.png"), "../../p2.png")            # a name that tries to climb out
            z.writestr("__MACOSX/._p2.png", b"junk")
            z.writestr("read.me", b"no")
        before = sorted(os.listdir(phone.home)) + sorted(os.listdir(os.path.dirname(phone.home)))
        out = phone.lines("pics.zip")
        eq([x for x in out if x.startswith("Packed")], ["Packed words one", "Packed words two"])
        assert not os.path.exists(os.path.join(os.path.dirname(phone.home), "p2.png")), before
        with open(phone.path("bad.zip"), "wb") as f:
            f.write(b"PK\x03\x04 not really")
        assert "can't be opened" in phone.run("bad.zip").stderr
        with zipfile.ZipFile(phone.path("none.zip"), "w") as z:
            z.writestr("a.txt", "x")
        assert "no picture in this .zip" in phone.run("none.zip").stderr


class Web(BaseHTTPRequestHandler):
    pages = {}

    def do_GET(self):
        kind, body = self.pages.get(self.path.split("?")[0], (None, b""))
        self.send_response(200 if kind else 404)
        self.send_header("Content-Type", kind or "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


@feature(10)
def web_address():
    server = HTTPServer(("127.0.0.1", 0), Web)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    root = "http://127.0.0.1:%d" % server.server_address[1]
    try:
        with Phone() as phone:
            phone.draw("a.png", GREETING)
            with open(phone.path("a.png"), "rb") as f:
                body = f.read()
            Web.pages = {"/a.png": ("image/png", body), "/show": ("image/png", body), "/page.png": ("text/html", b"<html>")}
            eq(phone.lines(root + "/a.png"), GREETING)
            eq(phone.lines(root + "/show?id=1"), GREETING)            # no ending: the server's word for it
            for path, why in (("/page.png", "isn't a picture"), ("/gone.png", "can't be fetched")):
                r = phone.run(root + path)
                assert r.returncode == 2 and why in r.stderr, (path, r.stderr)
            assert "only https addresses" in phone.run("http://example.com/a.png").stderr
    finally:
        server.shutdown()
        server.server_close()


@feature(11)
def clipboard_text():
    with Phone() as phone:
        with open(os.path.join(phone.home, "clipboard"), "w") as f:
            f.write("Call 225-555-0142\nor write\n")
        eq(phone.lines("clip"), ["Call 225-555-0142", "or write"])
        eq(phone.lines("clip", "--phones"), ["(225) 555-0142"])
        os.remove(os.path.join(phone.home, "clipboard"))
        assert "no text on the clipboard" in phone.run("clip").stderr


@feature(12)
def text_file():
    with Phone() as phone:
        phone.write("in.txt", ["Total   $5.00", "", "Thanks"])
        eq(phone.lines("in.txt"), ["Total $5.00", "Thanks"])
        eq(phone.asked(), 0)


@feature(13)
def piped_text():
    with Phone() as phone:
        eq(phone.lines("-", "--emails", data="Write to Ann@Example.com now\n"), ["ann@example.com"])


SCREEN_KEY = bytes.fromhex("ab" * 32)


class Screen(BaseHTTPRequestHandler):
    """The iCTRL runner as its real client sees it: sealed answers, and a screen drawn from `boxes`."""
    boxes, calls, client, after = [], [], None, None

    def send(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-ICTRL-Device", "checkdevice01")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.send({"device_id": "checkdevice01", "server_version": "1.98.16"} if self.path.startswith("/whoami") else {"methods": []})

    def do_POST(self):
        cls, c = type(self), type(self).client
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path.startswith("/pair"):
            return self.send({"token": SCREEN_KEY.hex(), "device_id": "checkdevice01"})
        nonce, ct = bytes.fromhex(req["nonce"]), base64.b64decode(req["ct"])
        k_mac = c["_hmac"](SCREEN_KEY, c["LABEL_MAC"] + nonce)
        signed = b"v1" + bytes.fromhex(req["tok"]) + int(req["ts"]).to_bytes(8, "big") + nonce + ct
        if not hmac.compare_digest(c["_hmac"](k_mac, signed), bytes.fromhex(req["tag"])):
            return self.send({"error": "unauthorized"}, 401)
        call = json.loads(c["_keystream_xor"](c["_hmac"](SCREEN_KEY, c["LABEL_ENC_REQ"] + nonce), nonce, ct))
        method, params = call["method"], call.get("params") or {}
        cls.calls.append((method, params))
        answer = {"jsonrpc": "2.0", "id": call.get("id")}
        if method == "screen_text":
            boxes = cls.after[1] if cls.after and len([m for m, _ in cls.calls if m == "screen_text"]) > cls.after[0] else cls.boxes
            answer["result"] = {"count": len(boxes), "items": [
                {"label": t, "confidence": 1.0, "x": x, "y": y, "width": w, "height": h, "center_x": x + w / 2, "center_y": y + h / 2,
                 "element_type": "OCRText", "source": "ocr", "is_text_input": False, "exists": True} for t, x, y, w, h in boxes]}
        elif method == "collect":
            answer["result"] = {"items": [{"text": "%s on screen %d" % (t, n), "type": "OCRText", "screen": n}
                                          for n in range(params["pages"] + 1) for t in ("Row one", "Row two")], "at_end": False}
        elif method == "launch_app" and params.get("bundle_id") == "com.none":
            answer["error"] = {"code": -32000, "message": "No app has the bundle id com.none"}
        else:
            answer["result"] = {"message": "ok"}
        body = json.dumps(answer).encode()
        out = c["_keystream_xor"](c["_hmac"](SCREEN_KEY, c["LABEL_ENC_RESP"] + nonce), nonce, body)
        return self.send({"ct": base64.b64encode(out).decode(), "tag": c["_hmac"](k_mac, b"resp" + nonce + out).hex()})

    def log_message(self, *_):
        pass


SETTINGS = [("Settings", 20, 60, 120, 30), ("Wi-Fi", 60, 120, 60, 22), ("Home", 300, 122, 60, 20), ("Bluetooth", 60, 170, 90, 22),
            ("On", 320, 171, 30, 20), ("Done", 320, 62, 50, 22), ("Done", 60, 700, 50, 22)]


class RunnerUp:
    """A phone with the runner up, iCTRL's real client in place and paired."""

    def __enter__(self):
        self.phone = Phone()
        folder = os.path.join(self.phone.docs, "ictrl")
        os.makedirs(folder)
        with zipfile.ZipFile(IPA) as z:
            source = z.read(next(n for n in z.namelist() if n.endswith("/ictrl_rpc.py")))
        with open(os.path.join(folder, "ictrl_rpc.py"), "wb") as f:
            f.write(source)
        ns = {"__name__": "ictrl_rpc_for_checks"}
        exec(compile(source.decode(), "ictrl_rpc.py", "exec"), ns)
        Screen.client, Screen.boxes, Screen.calls, Screen.after = ns, list(SETTINGS), [], None
        self.server = HTTPServer(("127.0.0.1", 8200), Screen)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        r = subprocess.run([sys.executable, os.path.join(folder, "ictrl_rpc.py"), "--host", "127.0.0.1:8200", "pair", "--plain", "--name", "a-Shell"],
                           env=self.phone.env(HOME=folder), capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stdout + r.stderr
        return self.phone

    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()
        self.phone.__exit__()


@feature(14)
def the_screen():
    with RunnerUp() as phone:
        eq(phone.lines("screen"), [b[0] for b in SETTINGS])
        eq(phone.lines("screen", "--find", "wi-fi"), ["Wi-Fi"])
        assert ("screen_text", {}) in Screen.calls and phone.asked() == 0
    with Phone() as phone:
        r = phone.run("screen")
        assert r.returncode == 2 and "needs the iCTRL runner" in r.stderr and "ictrl-ocr last" in r.stderr, r.stderr
    swift = open(UP + "/ictrl_src/repo/iCTRLUITests/ActionHandler.swift", encoding="utf-8").read()
    for name in ("label", "x", "y", "width", "height", "center_x", "center_y"):
        assert '"%s": .' % name in swift, name


@feature(15)
def screen_of_an_app():
    with RunnerUp() as phone:
        eq(phone.lines("screen", "--app", "com.apple.Preferences")[0], "Settings")
        eq(Screen.calls, [("launch_app", {"bundle_id": "com.apple.Preferences"}), ("screen_text", {}),
                          ("launch_app", {"bundle_id": "AsheKube.app.a-Shell"})])
        Screen.calls.clear()
        phone.lines("screen", "--app", "com.apple.Preferences", APPNAME="a-Shell-mini")
        eq(Screen.calls[-1][1]["bundle_id"], "AsheKube.app.a-Shell-mini")
        r = phone.run("screen", "--app", "com.none")
        assert r.returncode == 2 and "No app has the bundle id com.none" in r.stderr and "ictrl-setup doctor" in r.stderr, r.stderr
    project = open(UP + "/ashell_src/repo/a-Shell.xcodeproj/project.pbxproj", encoding="utf-8").read()
    assert 'default=AsheKube.app).a-Shell"' in project and 'default=AsheKube.app).a-Shell-mini"' in project


@feature(16)
def screen_pages():
    with RunnerUp() as phone:
        eq(phone.lines("screen", "--pages", "2"), ["Row %s on screen %d" % (w, n) for n in range(3) for w in ("one", "two")])
        eq(Screen.calls, [("collect", {"source": "ocr", "pages": 2, "fresh": True})])
        assert phone.run("screen", "--pages", "9").returncode == 2
    swift = open(UP + "/ictrl_src/repo/iCTRLKit/RPCMethod.swift", encoding="utf-8").read()
    block = swift[swift.index('name: "collect"'):]
    for name in ("pages", "fresh", "source"):
        assert 'RPCParamDef(name: "%s"' % name in block[:4000], name


# --------------------------------------------------------------- 17 to 25: recognition

@feature(17)
def languages():
    with Phone() as phone:
        phone.draw("es.png", ["El ni\u00f1o durmi\u00f3 aqu\u00ed", "ma\u00f1ana vendr\u00e1 el se\u00f1or"])
        eq(phone.lines("es.png", "--lang", "es,en"), ["El ni\u00f1o durmi\u00f3 aqu\u00ed", "ma\u00f1ana vendr\u00e1 el se\u00f1or"])
        assert "'-l', 'es,en'" in phone.seen("asked")
        r = phone.run("es.png", "--lang", "xx")
        assert r.returncode == 2 and 'doesn\'t know the language "xx"' in r.stderr, r.stderr
        for bad in ("en;ls", "e", "", "--"):
            assert phone.run("es.png", "--lang=" + bad).returncode == 2, bad


@feature(18)
def fast():
    with Phone() as phone:
        phone.draw("a.png", GREETING)
        phone.lines("a.png")
        assert "--fast" not in phone.seen("asked")
        eq(phone.lines("a.png", "--fast"), GREETING)
        assert "'--fast', '--'" in phone.seen("asked"), phone.seen("asked")


@feature(19)
def best():
    with Phone() as phone:
        phone.draw("small.png", ["Small print applies here", "See page nine for terms"], size=11, width=300, top=14)
        plain, better = phone.lines("small.png"), phone.lines("small.png", "--best", "--stats")
        assert plain != ["Small print applies here", "See page nine for terms"], "the plain reading has no fault to improve on"
        eq(better[:2], ["Small print applies here", "See page nine for terms"])
        assert "best: " in better[2], better
        # A dark chat with gray and blue bubbles: read plainly this engine skips the blue ones, without a word about it.
        im = Image.new("RGB", (1206, 1100), (0, 0, 0))
        pen, font, y = ImageDraw.Draw(im), ImageFont.truetype(FONT, 42), 60
        chat_ = [(0, "Hey! Are we still on for Friday?"), (1, "Yes. Patio at the market"), (0, "Perfect. Text me if you are late"), (1, "Will do")]
        for mine, words in chat_:
            wide = pen.textlength(words, font=font) + 80
            x = 1146 - wide if mine else 60
            pen.rounded_rectangle((x, y, x + wide, y + 110), 40, fill=(10, 132, 255) if mine else (58, 58, 60))
            pen.text((x + 40, y + 26), words, font=font, fill=(255, 255, 255))
            y += 220
        im.save(phone.path("chat.png"))
        eq(phone.lines("chat.png", "--best"), [w for _, w in chat_])
        phone.draw("fine.png", GREETING)
        assert "best: as it is" in phone.lines("fine.png", "--best", "--stats")[-1]     # nothing to gain: the picture as it is


@feature(20)
def second_try():
    with Phone() as phone:
        # Words so faint that the engine sees an empty page.
        phone.draw("faint.png", ["Pay by Friday", "Thank you"], ink=(235, 235, 235), paper=(255, 255, 255))
        raw = subprocess.run([os.path.join(phone.tools, "ocr"), phone.path("faint.png")], env=phone.env(ENGINE_NEEDS="60"), capture_output=True, text=True).stdout
        eq(raw.strip(), "")
        out = phone.lines("faint.png", "--stats", ENGINE_NEEDS="60")
        eq(out[:2], ["Pay by Friday", "Thank you"])
        assert "second try: more contrast" in out[-1], out
        phone.draw("blank.png", [])
        r = phone.run("blank.png")
        assert r.returncode == 1 and "No text was found." in r.stderr and not r.stdout, (r.stdout, r.stderr)


@feature(21)
def not_read_twice():
    with Phone() as phone:
        phone.draw("a.png", GREETING)
        phone.lines("a.png")
        shutil.copyfile(phone.path("a.png"), phone.path("copy.png"))        # the same picture under another name
        out = phone.lines("copy.png", "--stats")
        assert out[:2] == GREETING and "read before" in out[2] and phone.asked() == 1, out
        phone.lines("a.png", "--fast")                                      # asked for differently: read again
        eq(phone.asked(), 2)
        eq(os.stat(phone.path("ictrl-ocr/readings.json")).st_mode & 0o777, 0o600)


@feature(22)
def again():
    with Phone() as phone:
        phone.draw("a.png", GREETING)
        phone.lines("a.png")
        eq(phone.lines("a.png", "--again"), GREETING)
        eq(phone.asked(), 2)


@feature(23)
def private():
    with Phone() as phone:
        phone.draw("a.png", GREETING)
        eq(phone.lines("a.png", "--private"), GREETING)
        eq(sorted(os.listdir(phone.docs)), ["a.png"])
        assert phone.run("search", "library").returncode == 1
        left = [n for n in os.listdir(tempfile.gettempdir()) if n.startswith("ictrl-ocr-") and not n.startswith("ictrl-ocr-check-")]
        eq(left, [])


@feature(24)
def tall_in_pieces():
    with Phone() as phone:
        lines = ["Line number %d of the long page" % n for n in range(1, 331)]
        phone.draw("tall.png", lines, size=26, gap=1.7, width=700)
        height = Image.open(phone.path("tall.png")).size[1]
        assert height > 3 * 4096, height
        whole = subprocess.run([os.path.join(phone.tools, "ocr"), phone.path("tall.png")], env=phone.env(), capture_output=True, text=True).stdout.splitlines()
        out = phone.lines("tall.png", "--stats")
        eq([int(re.search(r"\d+", x).group(0)) for x in out[:-1]], list(range(1, 331)))      # every line, once, in order
        read_whole = sum(a == b for a, b in zip(whole, lines))
        assert "in pieces" in out[-1] and read_whole < 100, (out[-1], read_whole)     # shrunk to 4096, most of it is lost
        # the same line over and over is not taken for the seam
        phone.draw("same.png", ["Nothing to see here"] * 130, size=40)
        got = len(phone.lines("same.png"))
        assert 130 <= got <= 134, got                                       # none lost; at most one twice at each seam
        # few words above, many at the seam: the seam is still found
        im = phone.draw("dense.png", ["Heading words"], height=5200, width=700)
        pen, font = ImageDraw.Draw(im), ImageFont.truetype(FONT, 24)
        for n in range(30):
            pen.text((60, 2500 + 34 * n), "Entry %d in the list" % (n + 1), font=font, fill=(0, 0, 0))
        im.save(phone.path("dense.png"))
        eq([int(re.search(r"\d+", x).group(0)) for x in phone.lines("dense.png")[1:]], list(range(1, 31)))
        with open(os.path.join(phone.tools, "magick"), "w") as f:           # none, as a-Shell says it, whatever this machine has
            f.write("#!/bin/sh\necho 'magick: command not found' >&2\nexit 127\n")
        r = phone.run("tall.png", "--again")
        assert r.returncode == 0 and "Read whole, not in pieces: this a-Shell has no ImageMagick" in r.stderr, r.stderr
    swift = open(UP + "/ashell_src/repo/a-Shell/ExtraCommands.swift", encoding="utf-8").read()
    assert "kCGImageSourceThumbnailMaxPixelSize: 4096]" in swift and '@_cdecl("ocr_main")' in swift


@feature(25)
def an_unreadable_file():
    with Phone() as phone:
        phone.draw("good.png", GREETING)
        with open(phone.path("bad.png"), "wb") as f:
            f.write(b"this is no picture")
        r = phone.run("bad.png", "missing.png", "good.png")
        assert r.returncode == 2 and GREETING[0] in r.stdout, (r.returncode, r.stdout)
        assert "bad.png: The file isn\u2019t in the correct format" in r.stderr and "missing.png: there is no such file." in r.stderr, r.stderr


# --------------------------------------------------------------- 26 to 40: the picture

def prepared(phone, name, *args):
    """The picture the options make of `name`, through --keep-prepared."""
    for old in [n for n in os.listdir(phone.docs) if n.startswith("prepared")]:
        os.remove(phone.path(old))
    r = phone.run(name, *(args + ("--keep-prepared", "--private")))
    assert "The prepared picture: Documents/prepared.png" in r.stderr, (r.stdout, r.stderr)
    im = Image.open(phone.path("prepared.png"))
    im.load()
    return im, r.stdout.splitlines()


@feature(26)
def gray():
    with Phone() as phone:
        phone.draw("a.png", GREETING, ink=(200, 30, 30), paper=(240, 240, 120))
        im, out = prepared(phone, "a.png", "--gray")
        rgb = im.convert("RGB")
        assert all(len(set(rgb.getpixel((x, 5)))) == 1 for x in range(0, 1200, 100)) and out == GREETING, out


@feature(27)
def invert():
    with Phone() as phone:
        phone.draw("a.png", GREETING, ink=(255, 255, 255), paper=(10, 20, 30))
        im, out = prepared(phone, "a.png", "--invert")
        eq((im.convert("RGB").getpixel((2, 2)), out), ((245, 235, 225), GREETING))


@feature(28)
def contrast():
    with Phone() as phone:
        phone.draw("a.png", GREETING, ink=(120, 120, 120), paper=(140, 140, 140))
        im, out = prepared(phone, "a.png", "--contrast")
        low, high = im.convert("L").getextrema()
        assert low < 20 and high > 235 and out == GREETING, (low, high, out)


@feature(29)
def sharpen():
    with Phone() as phone:
        phone.draw("a.png", GREETING, ink=(80, 80, 80), paper=(200, 200, 200))
        im, out = prepared(phone, "a.png", "--sharpen")
        assert im.convert("L").getextrema()[1] > 205 and out == GREETING, out      # the edges overshoot: that is what sharpening is


@feature(30)
def bigger():
    with Phone() as phone:
        phone.draw("a.png", GREETING, size=20, width=500)
        size = Image.open(phone.path("a.png")).size
        im, out = prepared(phone, "a.png", "--bigger", "2.5")
        eq((im.size, out), ((round(size[0] * 2.5), round(size[1] * 2.5)), GREETING))
        for bad in ("0", "5", "x", "-2"):
            assert "takes a number from 1 to 4" in phone.run("a.png", "--bigger=" + bad).stderr, bad


@feature(31)
def black_and_white():
    with Phone() as phone:
        phone.draw("a.png", GREETING, ink=(90, 60, 60), paper=(200, 210, 180))
        im, out = prepared(phone, "a.png", "--bw")
        eq((sorted(set(im.convert("L").tobytes())), out), ([0, 255], GREETING))
        im, _ = prepared(phone, "a.png", "--bw", "90")                     # split so high that the paper turns black too
        eq(sorted(set(im.convert("L").tobytes())), [0])


@feature(32)
def straighten():
    with Phone() as phone:
        lines = ["The quick brown fox jumps over", "the lazy dog again and again", "until Monday morning comes round"]
        phone.draw("a.png", lines).rotate(9, fillcolor=(255, 255, 255), expand=True, resample=Image.BICUBIC).save(phone.path("a.png"))
        assert phone.run("a.png").stdout.splitlines() != lines
        eq(phone.lines("a.png", "--straighten"), lines)


@feature(33)
def denoise():
    with Phone() as phone:
        im = phone.draw("a.png", GREETING)
        dots = random.Random(4)
        for _ in range(9000):
            im.putpixel((dots.randrange(im.size[0]), dots.randrange(im.size[1])), (0, 0, 0))
        im.save(phone.path("a.png"))
        assert phone.run("a.png").stdout.splitlines() != GREETING
        eq(phone.lines("a.png", "--denoise"), GREETING)


@feature(34)
def rotate():
    with Phone() as phone:
        phone.draw("a.png", GREETING).rotate(90, expand=True).save(phone.path("a.png"))
        eq(phone.lines("a.png", "--rotate", "90"), GREETING)
        phone.draw("b.png", GREETING).rotate(180).save(phone.path("b.png"))
        eq(phone.lines("b.png", "--rotate", "-180"), GREETING)
        assert "--rotate takes a whole number" in phone.run("a.png", "--rotate", "side").stderr


@feature(35)
def crop():
    with Phone() as phone:
        phone.draw("a.png", ["Top line words", "Middle line words", "Bottom line words"], size=50, gap=3)
        im, out = prepared(phone, "a.png", "--crop", "0,180,1206,150")
        eq((im.size, out), ((1206, 150), ["Middle line words"]))
        for bad in ("1,2,3", "0,0,0,5", "a,b,c,d", "0 0 5 5"):
            assert "takes" in phone.run("a.png", "--crop", bad).stderr, bad


@feature(36)
def part():
    with Phone() as phone:
        im = phone.draw("a.png", [], height=800)
        pen, font = ImageDraw.Draw(im), ImageFont.truetype(FONT, 44)
        for x, y, words in ((60, 60, "North west"), (700, 60, "North east"), (60, 640, "South west"), (700, 640, "South east")):
            pen.text((x, y), words, font=font, fill=(0, 0, 0))
        im.save(phone.path("a.png"))
        phone.draw("b.png", ["Upper words", "Center words", "Lower words"], gap=6.4, top=90, height=750)
        for side, want in (("top", ["North west North east"]), ("bottom", ["South west South east"]), ("left", ["North west", "South west"]),
                           ("right", ["North east", "South east"])):
            eq((side, phone.lines("a.png", "--part", side)), (side, want))
        eq(phone.lines("b.png", "--part", "middle"), ["Center words"])
        assert phone.run("a.png", "--part", "corner").returncode == 2


@feature(37)
def no_bars():
    with Phone() as phone:
        im = phone.draw("a.png", ["9:41   5G 87"], height=2622, top=60, left=90, size=48)
        pen, font = ImageDraw.Draw(im), ImageFont.truetype(FONT, 48)
        pen.text((90, 700), "The page itself", font=font, fill=(0, 0, 0))
        pen.rectangle((400, 2580, 806, 2592), fill=(0, 0, 0))
        im.save(phone.path("a.png"))
        made, out = prepared(phone, "a.png", "--no-bars")
        eq((made.size, out), ((1206, 2622 - 178 - 78), ["The page itself"]))
        with open(phone.path("x.heic"), "wb") as f:
            f.write(b"\0\0\0\x18ftypheic")
        assert "--no-bars needs a PNG or JPEG" in phone.run("x.heic", "--no-bars").stderr


@feature(38)
def border():
    with Phone() as phone:
        phone.draw("a.png", GREETING, top=2, left=0)
        size = Image.open(phone.path("a.png")).size
        im, out = prepared(phone, "a.png", "--border")
        eq((im.size, im.convert("RGB").getpixel((1, 1)), out), ((size[0] + 60, size[1] + 60), (255, 255, 255), GREETING))


@feature(39)
def flatten():
    with Phone() as phone:
        phone.draw("a.png", GREETING, ink=(0, 0, 0, 255), paper=(0, 0, 0, 0), mode="RGBA")      # black on see-through: black on black to the engine
        raw = subprocess.run([os.path.join(phone.tools, "ocr"), phone.path("a.png")], env=phone.env(), capture_output=True, text=True).stdout
        eq(raw, "")
        im, out = prepared(phone, "a.png", "--flatten")
        eq((im.convert("RGB").getpixel((2, 2)), out), ((255, 255, 255), GREETING))


@feature(40)
def keep_prepared():
    with Phone() as phone:
        phone.draw("a.png", GREETING)
        with open(phone.path("a.png"), "rb") as f:
            before = f.read()
        phone.lines("a.png", "--gray", "--keep-prepared")
        phone.lines("a.png", "--invert", "--keep-prepared")
        assert os.path.isfile(phone.path("prepared.png")) and os.path.isfile(phone.path("prepared-2.png"))
        with open(phone.path("a.png"), "rb") as f:
            assert f.read() == before, "the original changed"
        aged(phone, "a.png", 5)
        eq(phone.lines("last"), GREETING)                                   # a prepared copy is not "the newest picture"


# --------------------------------------------------------------- 41 to 56: the text

@feature(41)
def odd_spaces():
    odd = ["A\u00a0\u2003b\u200b\ufeffc", "  \u3000 ", "so\u00adft \u202fend  "]
    eq(text_only(lines=odd), ["A bc", "soft end"])
    assert "\u00a0" in text_only("--raw", lines=odd)[0]


@feature(42)
def ligatures():
    eq(text_only(lines=["\ufb01nal o\ufb00er: \ufb02oor, a\ufb03x, ra\ufb04e, e\u0301te\u0301"]), ["final offer: floor, affix, raffle, \u00e9t\u00e9"])


@feature(43)
def straight():
    curly = ["\u201cIt\u2019s 5\u201310\u201d \u2014 he said\u2026"]
    eq((text_only(lines=curly), text_only("--straight", lines=curly)), (curly, ['"It\'s 5-10" - he said...']))


WRAPPED = ["The tenant must give notice in", "writing at least thirty days be-", "fore moving out of the unit.", "Rent is due on the first of the",
           "month.", "- keys", "- parking tag", "Name: Ann"]


@feature(44)
def join():
    eq(text_only("--join", lines=[x.replace("be-", "be").replace("fore", "fore") for x in WRAPPED]),
       ["The tenant must give notice in writing at least thirty days be fore moving out of the unit.",
        "Rent is due on the first of the month.", "- keys", "- parking tag", "Name: Ann"])


@feature(45)
def hyphens():
    out = text_only("--join", lines=WRAPPED)
    eq(out[0], "The tenant must give notice in writing at least thirty days before moving out of the unit.")
    eq(text_only("--join", lines=["This is a long line about Smith-", "Jones and the others who came"])[0],
       "This is a long line about Smith- Jones and the others who came")            # a capital after it: a name, left as it was


@feature(46)
def dedupe():
    eq(text_only("--dedupe", lines=["Hello there", "Hello there", "hello, there", "Bye", "Hello there", "--", "--"]),
       ["Hello there", "Bye", "Hello there", "--", "--"])


@feature(47)
def no_clock():
    eq(text_only("--no-clock", lines=["9:41", "5G 87%", "< Messages", "Ann", "9:41 AM", "See you at 5:30", "87%"]),
       ["< Messages", "Ann", "9:41 AM", "See you at 5:30", "87%"])
    eq(text_only("--no-clock", lines=["10:02 LTE 54", "Hello"]), ["Hello"])
    eq(text_only("--no-clock", lines=["12", "Main Street"]), ["12", "Main Street"])       # a number alone is no status bar
    eq(text_only("--no-clock", lines=["9:41 AM Ann wrote", "Hi"]), ["9:41 AM Ann wrote", "Hi"])


@feature(48)
def no_repeats():
    page = lambda n: ["Lease agreement - page %d" % n, "Words of page %s" % "abc"[n - 1], "$5.00", "Initials here"]     # noqa: E731
    eq(text_only("--no-repeats", lines=page(1) + page(2) + page(3)), ["Words of page a", "$5.00", "Words of page b", "$5.00", "Words of page c", "$5.00"])
    eq(text_only("--no-repeats", lines=["Twice is fine", "Other", "Twice is fine"]), ["Twice is fine", "Other", "Twice is fine"])


@feature(49)
def no_page_numbers():
    eq(text_only("--no-page-numbers", lines=["Page 3 of 10", "text", "- 4 -", "5 / 12", "p. 7", "Page 3 of the lease says", "42", "3 of 4"]),
       ["text", "Page 3 of the lease says", "42"])


@feature(50)
def fix_numbers():
    eq(text_only("--fix-numbers", lines=["Total $1O5.2O", "Call 225-55S-0l42 or 225-555-Ol42", "Oil and 1o1l", "I owe 10l of milk", "l00% of IO", "12/2O/2O26"]),
       ["Total $105.20", "Call 225-55S-0142 or 225-555-0142", "Oil and 1011", "I owe 10l of milk", "100% of IO", "12/20/2026"])     # IO has no figure in it: left alone


@feature(51)
def fix_links():
    eq(text_only("--fix-links", lines=["Go to https : //www. example .com / help now", "ann . lee @ example . com", "Meet me @ home. Then call",
                                       "See https://example.com/a/", "very-long-page.html", "End. Come again"]),
       ["Go to https://www.example.com/help now", "ann . lee@example.com", "Meet me @ home. Then call", "See https://example.com/a/very-long-page.html",
        "End. Come again"])


@feature(52)
def shortest():
    eq(text_only("--min", "3", lines=["a", "ab", "abc", "abcd"]), ["abc", "abcd"])
    with Phone() as phone:
        phone.write("in.txt", ["x"])
        assert "--min takes a whole number" in phone.run("in.txt", "--min", "few").stderr


@feature(53)
def bullets():
    eq(text_only("--bullets", lines=["\u2022 one", "\u00b7 two", "* three", "\u25aa four", "- five", "\u2014 six", "7. seven", "-5 degrees", "*star*"]),
       ["- one", "- two", "- three", "- four", "- five", "- six", "7. seven", "-5 degrees", "*star*"])


@feature(54)
def stitch():
    words = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar papa quebec romeo tango".split()
    said = ["Message about %s" % w for w in words]
    with Phone() as phone:
        for n, (a, b) in enumerate(((0, 9), (6, 15), (12, 19)), 1):
            phone.draw("s%d.png" % n, ["9:41 5G 87%", "Ann Example"] + said[a:b] + ["Write a reply"])
            aged(phone, "s%d.png" % n, 5 - n)
        out = phone.lines("last", "3", "--stitch")
        eq(out, ["Ann Example"] + said + ["Write a reply"])
        phone.write("a.txt", ["One thing", "Room 101 is free"])
        phone.write("b.txt", ["Room 102 is free", "Last thing"])            # alike but for the number: both stay
        eq(phone.lines("a.txt", "b.txt", "--stitch"), ["One thing", "Room 101 is free", "Room 102 is free", "Last thing"])


@feature(55)
def width():
    out = text_only("--join", "--width", "20", lines=WRAPPED)
    assert max(len(x) for x in out) <= 20 and " ".join(out).startswith("The tenant must give notice"), out
    eq(text_only("--width", "10", lines=["supercalifragilistic is long"]), ["supercalifragilistic", "is long"])


@feature(56)
def one_line():
    eq(text_only("--one-line", lines=["One", "two", "three"]), ["One two three"])


# --------------------------------------------------------------- 57 to 74: finding things

@feature(57)
def phones():
    eq(text_only("--phones", lines=["(225) 555-0142 or 225.555.0143", "+1 225 555 0144, 2255550145", "+44 20 7946 0958", "order 12255550146789", "1-225-555-0147",
                                    "225-555-014", "125-555-0148", "v2.225.555.0149"]),
       ["(225) 555-0142", "(225) 555-0143", "(225) 555-0144", "(225) 555-0145", "+442079460958", "(225) 555-0147"])


@feature(58)
def emails():
    eq(text_only("--emails", lines=["Ann.Lee+x@Example.co.uk; bob @ example . com", "not@home", "@handle", "ANN.LEE+X@example.co.uk"]),
       ["ann.lee+x@example.co.uk", "bob@example.com"])


@feature(59)
def links():
    eq(text_only("--links", lines=["See https://example.com/a?b=1, or www.example.org/help.", "example.net (new)", "ann@example.com", "3.5 com", "e.g. this"]),
       ["https://example.com/a?b=1", "https://www.example.org/help", "https://example.net"])


@feature(60)
def dates():
    lines = ["Due 12/22/2026", "or 2026-12-23, Dec 24, 2026", "25 December 2026", "Jan 5th", "13/45/2026", "1/2/26", "call 225-555-0142", "version 1.2.3"]
    eq(text_only("--dates", lines=lines), ["2026-12-22 (12/22/2026)", "2026-12-23", "2026-12-24 (Dec 24, 2026)", "2026-12-25 (25 December 2026)",
                                           "01-05 (Jan 5th)", "2026-01-02 (1/2/26)"])
    eq(text_only("--dates", "--day-first", lines=["22/12/2026", "1/2/26"]), ["2026-12-22 (22/12/2026)", "2026-02-01 (1/2/26)"])
    with Phone() as phone:
        phone.write("in.txt", ["31/31/2026", "Feb 30, 2026", "May the best win"])
        eq(phone.run("in.txt", "--dates").returncode, 1)


@feature(61)
def times():
    eq(text_only("--times", lines=["9:41 PM", "at 13:05 and 7 a.m.", "25:00", "12:00 AM", "ratio 3:2", "8:15:30", "13 PM"]),
       ["21:41 (9:41 PM)", "13:05", "07:00 (7 a.m.)", "00:00 (12:00 AM)", "08:15 (8:15:30)"])


@feature(62)
def amounts():
    eq(text_only("--amounts", lines=["$1,234.50 and $5", "-$3.25 ($7.00)", "USD 40", "12.99", "3.14159", "10.50%", "Lot 45.123", "1.2.34", "$1.5"]),
       ["$1,234.50", "$5.00", "-$3.25", "-$7.00", "$40.00", "$12.99"])


@feature(63)
def the_total():
    eq(text_only("--total", lines=["Subtotal $10.00", "Tax $1.00", "Total $11.00", "Total savings $4.00", "Cash $20.00"]), ["$11.00"])
    eq(text_only("--total", lines=["Total $90.00", "Balance due", "$45.10", "Total items 4"]), ["$45.10"])
    with Phone() as phone:
        phone.write("in.txt", ["Milk $4.00", "Bread $3.00", "Subtotal $7.00"])
        r = phone.run("in.txt", "--total")                                   # no line says total: none is guessed
        assert r.returncode == 1 and not r.stdout and "Nothing like that was found." in r.stderr, (r.stdout, r.stderr)


@feature(64)
def the_sum():
    eq(text_only("--sum", lines=["$0.10", "$0.20", "refund -$0.05"]), ["$0.25 (3 amounts)"])


@feature(65)
def codes():
    eq(text_only("--codes", lines=["Your verification code is 482913", "It expires in 10 minutes"]), ["482913"])
    eq(text_only("--codes", lines=["G-771204 is your code"]), ["771204"])
    eq(text_only("--codes", lines=["Enter this passcode", "904 118"]), ["904118"])
    with Phone() as phone:
        phone.write("in.txt", ["Zip code 70802", "Call 225-555-0142", "Copyright 2026", "Order 482913"])
        eq(phone.run("in.txt", "--codes").returncode, 1)


@feature(66)
def addresses():
    eq(text_only("--addresses", lines=["Mail to 1200 Main Street", "Baton Rouge, LA 70802", "123 N. Oak Ave Apt 4, Gretna, LA 70053-1234", "5 days on the road", "10 St"]),
       ["1200 Main Street, Baton Rouge, LA 70802", "123 N. Oak Ave Apt 4, Gretna, LA 70053-1234"])


def usps_check(body):
    """The check digit by the published rule: from the right, digits count 3 and 1 in turn."""
    s = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(body)))
    return str((10 - s % 10) % 10)


@feature(67)
def tracking():
    eq(text_only("--tracking", lines=["1Z999AA10123456784", "1Z999AA10123456785", "1Z 999 AA1 01 2345 6784"]), ["UPS 1Z999AA10123456784"])
    body = "940011089922385412345"
    good = body + usps_check(body)
    bad = body + str((int(good[-1]) + 1) % 10)
    eq(text_only("--tracking", lines=[good, bad, "FedEx tracking", "9865 7878 8855", "9865 7878 8856"]), ["USPS " + good, "FedEx 986578788855"])


@feature(68)
def handles():
    eq(text_only("--handles", lines=["Follow @ann_lee. and #GeauxTigers", "ann@example.com", "Order #A10442", "#1"]), ["@ann_lee", "#GeauxTigers"])


@feature(69)
def refs():
    eq(text_only("--refs", lines=["Invoice No. INV-2044", "Case Number: 2026-CV-0117", "Acct #: 88-1290", "Order #A10442", "in case of fire", "order now", "Policy: none"]),
       ["invoice INV-2044", "case 2026-CV-0117", "account 88-1290", "order A10442"])


@feature(70)
def fields():
    eq(text_only("--fields", lines=["Name: Ann Example", "Date of birth: 1/2/80", "Phone:", "225-555-0142", "At 9:41 we left", "https://example.com", "Notes:", "City: Gretna"]),
       ["Name: Ann Example", "Date of birth: 1/2/80", "Phone: 225-555-0142", "City: Gretna"])


@feature(71)
def vins():
    eq(text_only("--vins", lines=["VIN 1HGCM82633A004352", "1HGCM82633AOO4352 again", "1HGCM82633A004353", "1M8GDM9AXKP042788", "12345678901234567"]),
       ["1HGCM82633A004352", "1M8GDM9AXKP042788"])


@feature(72)
def rows():
    with RunnerUp() as phone:
        eq(phone.lines("screen", "--rows"), ["Settings\tDone", "Wi-Fi\tHome", "Bluetooth\tOn", "Done"])


@feature(73)
def todo():
    eq(text_only("--todo", lines=["Groceries", "- milk", "\u2611 bread", "2. eggs", "[x] tea", "[ ] jam", "2026 was fine"]),
       ["[ ] milk", "[x] bread", "[ ] eggs", "[x] tea", "[ ] jam"])


@feature(74)
def everything():
    with Phone() as phone:
        phone.draw("r.png", ["Corner Market", "1200 Main Street", "Baton Rouge, LA 70802", "Date: 12/22/2026 1:06 PM", "Milk $4.29", "Total $4.29",
                             "Call 225-555-0142", "help@example.com", "Order #A10442"])
        out = "\n".join(phone.lines("r.png", "--everything"))
        for want in ("PHONES\n  (225) 555-0142", "EMAILS\n  help@example.com", "DATES\n  2026-12-22", "TIMES\n  13:06", "TOTAL\n  $4.29",
                     "ADDRESSES\n  1200 Main Street, Baton Rouge, LA 70802", "REFS\n  order A10442"):
            assert want in out, (want, out)
        found = json.loads("\n".join(phone.lines("r.png", "--everything", "--json")))[0]["found"]
        module = runpy.run_path(TOOL, run_name="x")
        eq(list(found), [n for n, _ in module["FINDERS"]])


# --------------------------------------------------------------- 75 to 84: searching

NOTES = ["Rent is due Friday", "Pay the modern way", "No pets", "RENT was late", "Bye"]


@feature(75)
def find():
    eq(text_only("--find", "rent", lines=NOTES), ["Rent is due Friday", "RENT was late"])


@feature(76)
def near():
    eq(text_only("--find", "modem", "--near", lines=["Pay the modern way", "The rnodem is off", "Mode"]), ["Pay the modern way", "The rnodem is off"])
    eq(text_only("--find", "Invoice 1001", "--near", lines=["lnvoice lOO1", "Invoice 2002", "Invoce 1001"]), ["lnvoice lOO1", "Invoce 1001"])


@feature(77)
def regex():
    eq(text_only("--find", r"^(rent|no) ", "--regex", lines=NOTES), ["Rent is due Friday", "No pets", "RENT was late"])
    with Phone() as phone:
        phone.write("in.txt", NOTES)
        assert "That pattern isn't valid" in phone.run("in.txt", "--find", "(", "--regex").stderr


@feature(78)
def context():
    eq(text_only("--find", "pets", "--context", "1", "--numbers", lines=NOTES), ["2- Pay the modern way", "3: No pets", "4- RENT was late"])
    eq(text_only("--find", "b", "--context", "1", lines=["b", "x", "y", "z", "b"]), ["b", "x", "...", "z", "b"])


@feature(79)
def without():
    eq(text_only("--not", "rent", lines=NOTES), ["Pay the modern way", "No pets", "Bye"])
    eq(text_only("--find", "a", "--not", "rent", lines=NOTES), ["Pay the modern way"])


@feature(80)
def count():
    with Phone() as phone:
        phone.write("a.txt", NOTES)
        phone.write("b.txt", ["none"])
        eq(phone.lines("a.txt", "--find", "rent", "--count"), ["2"])
        eq(phone.lines("a.txt", "b.txt", "--find", "rent", "--count"), ["a.txt: 2", "b.txt: 0"])
        phone.write("c.txt", ["$1.00 $2.00"])
        eq(phone.lines("c.txt", "--amounts", "--count"), ["2"])


@feature(81)
def exit_status():
    with Phone() as phone:
        phone.write("in.txt", NOTES)
        eq([phone.run("in.txt", "--find", w).returncode for w in ("rent", "zebra")], [0, 1])
        eq([phone.run("in.txt", "--phones").returncode, phone.run("missing.txt").returncode, phone.run("in.txt", "--bogus").returncode, phone.run().returncode], [1, 2, 2, 2])


@feature(82)
def search():
    with Phone() as phone:
        phone.draw("one.png", ["The rent receipt"])
        phone.draw("two.png", ["Another rent note", "with more words"])
        phone.draw("three.png", ["Nothing of the kind"])
        phone.lines("one.png", "two.png", "three.png")
        out = phone.lines("search", "rent")
        eq([x[12:] for x in out if not x.startswith(" ")], ["two.png", "one.png"])
        assert "  1: Another rent note" in out and re.match(r"\d{4}-\d\d-\d\d  two\.png", out[0]), out
        eq(phone.lines("search", "more", "words")[1], "  2: with more words")
        r = phone.run("search", "zebra")
        assert r.returncode == 1 and "Nothing read before has that." in r.stdout
        eq(phone.run("search").returncode, 2)


@feature(83)
def compare():
    with Phone() as phone:
        phone.draw("old.png", ["Rent $900", "Water included", "No pets"])
        phone.draw("new.png", ["Rent $950", "Water included", "No pets", "Fee $20"])
        r = phone.run("compare", "old.png", "new.png")
        eq((r.stdout.splitlines(), r.returncode), (["- Rent $900", "+ Rent $950", "+ Fee $20"], 1))
        r = phone.run("compare", "old.png", "old.png")
        eq((r.stdout, r.returncode), ("They say the same.\n", 0))
        eq((phone.run("compare", "old.png").returncode, phone.run("compare", "old.png", "gone.png").returncode), (2, 2))


@feature(84)
def between():
    lines = ["Header", "Special terms: no smoking", "and no parties", "Signed by Ann", "Footer"]
    eq(text_only("--between", "special terms:", "signed", lines=lines), ["no smoking", "and no parties"])
    with Phone() as phone:
        phone.write("in.txt", lines)
        eq(phone.run("in.txt", "--between", "signed", "header").returncode, 1)
        assert "two phrases" in phone.run("in.txt", "--between", "one").stderr


# --------------------------------------------------------------- 85 to 96: what comes out

@feature(85)
def as_json():
    with Phone() as phone:
        phone.draw("a.png", GREETING)
        got = json.loads("\n".join(phone.lines("a.png", "--json", "--stats")))
        eq((got[0]["file"], got[0]["text"], got[0]["lines"][1]), ("a.png", "\n".join(GREETING), {"line": 2, "text": GREETING[1]}))
        eq(got[0]["stats"]["lines"], 2)
        phone.write("in.txt", ["nothing here"])
        r = phone.run("in.txt", "--phones", "--json")                        # nothing found is still valid JSON
        eq((json.loads(r.stdout)[0]["found"], r.returncode), ({"phones": []}, 1))


@feature(86)
def as_csv():
    with Phone() as phone:
        phone.write("in.txt", ['He said "hi", twice', "=1+1", "Total $1,234.50", "-5 left"])
        got = list(csv.reader(io.StringIO("\n".join(phone.lines("in.txt", "--csv")))))
        eq(got, [["file", "line", "text"], ["in.txt", "1", 'He said "hi", twice'], ["in.txt", "2", "'=1+1"], ["in.txt", "3", "Total $1,234.50"], ["in.txt", "4", "'-5 left"]])
        got = list(csv.reader(io.StringIO("\n".join(phone.lines("in.txt", "--amounts", "--csv")))))
        eq(got, [["file", "kind", "value", "as_written", "line"], ["in.txt", "amounts", "1234.50", "$1,234.50", "3"]])


@feature(87)
def as_markdown():
    with Phone() as phone:
        phone.write("in.txt", ["One", "Two"])
        eq(phone.lines("in.txt", "--md"), ["## in.txt", "", "One  ", "Two  "])


@feature(88)
def as_html():
    with Phone() as phone:
        phone.write("in.txt", ["<script>alert(1)</script> & more"])
        out = "\n".join(phone.lines("in.txt", "--html"))
        assert "<p>&lt;script&gt;alert(1)&lt;/script&gt; &amp; more</p>" in out and "<script>" not in out and out.startswith("<!DOCTYPE html>"), out
        try:
            import html5lib
        except ImportError:
            return
        html5lib.HTMLParser(strict=True).parse(out)


@feature(89)
def to_a_file():
    with Phone() as phone:
        phone.write("in.txt", ["Words"])
        eq(phone.lines("in.txt", "--out", "result.txt"), ["Saved: Documents/result.txt"])
        eq(phone.lines("in.txt", "--out", "result.txt"), ["Saved: Documents/result-2.txt"])
        eq(phone.lines("in.txt", "--out", "in.txt"), ["Saved: Documents/in-2.txt"])          # never over its own source
        eq(open(phone.path("result.txt")).read(), "Words\n")
        r = phone.run("in.txt", "--out", "nowhere/x.txt")
        assert r.returncode == 2 and "Documents/nowhere/x.txt can't be written" in r.stderr, r.stderr


@feature(90)
def appended():
    with Phone() as phone:
        phone.write("in.txt", ["Words"])
        phone.write("log.txt", ["Before"])
        eq(phone.lines("in.txt", "--append", "log.txt"), ["Added to: Documents/log.txt"])
        eq(open(phone.path("log.txt")).read(), "Before\nWords\n")


@feature(91)
def copied():
    with Phone() as phone:
        phone.write("in.txt", ["Caf\u00e9", "Two"])
        eq(phone.lines("in.txt", "--copy"), ["Copied: 2 lines."])
        eq(phone.seen("clipboard"), "Caf\u00e9\nTwo\n")
    with Phone(without=("pbcopy",)) as phone:
        phone.write("in.txt", ["x"])
        assert "clipboard can't be reached" in phone.run("in.txt", "--copy", PATH=phone.tools + ":/usr/bin:/bin").stderr


@feature(92)
def names_and_numbers():
    eq(text_only("--names", "--numbers", lines=["One", "Two"]), ["== in.txt ==", "1: One", "2: Two"])


@feature(93)
def stats():
    out = text_only("--stats", lines=["One two", "three"])
    assert re.fullmatch(r"\(2 lines, 3 words, 12 characters; looks 100% clean; [\d.]+ s\)", out[-1]), out
    assert "looks 0% clean" in text_only("--stats", lines=["~|_ {}[] ^^ xqzt#"])[-1]


@feature(94)
def aloud():
    with Phone() as phone:
        phone.write("in.txt", ["Read this", "to me"])
        phone.lines("in.txt", "--say")
        eq(phone.seen("spoken"), "Read this\nto me")


@feature(95)
def contact():
    with Phone() as phone:
        phone.draw("card.png", ["Ann Example", "225-555-0142", "ann@example.com"])
        out = phone.lines("card.png", "--contact", "Ann Example, Hinge")
        assert "(225) 555-0142" in out and "Contact card: Documents/Ann Example Hinge.vcf" in out, out
        with open(phone.path("Ann Example Hinge.vcf"), newline="") as f:
            eq(f.read(), "BEGIN:VCARD\r\nVERSION:3.0\r\nN:Example\\, Hinge;Ann;;;\r\nFN:Ann Example\\, Hinge\r\nTEL;TYPE=CELL:+12255550142\r\n"
                         "EMAIL:ann@example.com\r\nEND:VCARD\r\n")
        phone.write("in.txt", ["no number here"])
        r = phone.run("in.txt", "--contact", "Bob")
        assert r.returncode == 1 and "so no card was made" in r.stdout and not os.path.exists(phone.path("Bob.vcf"))
        phone.lines("card.png", "--contact", "../../x")
        eq([n for n in os.listdir(phone.home) if n.endswith(".vcf")], [])


@feature(96)
def redact():
    lines = ["Call 225-555-0142 or ann@example.com", "SSN 123-45-6789", "Card 4111 1111 1111 1111 exp 12/28", "Your code is 482913", "Order 4111 1111 1111 1112"]
    eq(text_only("--redact", lines=lines), ["Call [phone] or [email]", "SSN [SSN]", "Card [card] exp 12/28", "Your code is [code]", "Order 4111 1111 1111 1112"])
    with Phone() as phone:
        phone.draw("a.png", lines[:2])
        for how in ((), ("--json",), ("--html",), ("--csv",)):
            out = phone.run("a.png", "--redact", *how).stdout
            assert "0142" not in out and "6789" not in out and "[phone]" in out, out
        assert not os.path.exists(phone.path("ictrl-ocr")), "a redacted reading was saved with everything in it"


# --------------------------------------------------------------- 97 to 100: doing things

@feature(97)
def tap():
    with RunnerUp() as phone:
        eq(phone.lines("tap", "Bluetooth"), ['Tapped "Bluetooth" at 105, 181.'])
        eq(Screen.calls[-1], ("tap", {"x": 105.0, "y": 181.0}))
        Screen.calls.clear()
        r = phone.run("tap", "Done")                                          # two of them: it asks, and taps neither
        assert r.returncode == 1 and "there 2 times. Nothing was tapped" in r.stdout and "tap" not in [m for m, _ in Screen.calls], r.stdout
        eq(phone.lines("tap", "Done", "--nth", "2"), ['Tapped "Done" at 85, 711.'])
        Screen.calls.clear()
        for words, status in ((("tap", "Zebra"), 1), (("tap", "Done", "--nth", "3"), 1), (("tap",), 2)):
            eq(phone.run(*words).returncode, status)
        eq([m for m, _ in Screen.calls if m == "tap"], [])
        eq(phone.lines("tap", "Bluet0oth", "--near"), ['Tapped "Bluetooth" at 105, 181.'])
        Screen.calls.clear()
        phone.lines("tap", "Wi-Fi", "--app", "com.apple.Preferences")
        eq([m for m, _ in Screen.calls], ["launch_app", "screen_text", "tap"])     # and it stays in that app
        eq(phone.run("tap", "Wi-Fi", "--app", "com.none").returncode, 2)


@feature(98)
def wait():
    with RunnerUp() as phone:
        Screen.after = (2, [("All done", 10, 10, 50, 20)])
        eq(phone.lines("wait", "All done", "10"), ['"All done" is on the screen.'])
        eq(len(Screen.calls), 3)
        began = time.time()
        r = phone.run("wait", "Never", "1")
        assert r.returncode == 1 and "did not appear within 1 seconds" in r.stdout and time.time() - began < 6, r.stdout
        Screen.calls.clear()
        phone.lines("wait", "All done", "--app", "com.apple.Preferences")
        eq(Screen.calls[0], ("launch_app", {"bundle_id": "com.apple.Preferences"}))


@feature(99)
def rename():
    with Phone() as phone:
        phone.draw("IMG_1.png", ["9:41 5G 87%", "Electric bill: December/2026"])
        phone.draw("IMG_2.png", ["Electric bill: December/2026", "again"])
        phone.draw("IMG_3.png", ["12345"])
        want = ["IMG_1.png -> Electric bill December 2026.png", "IMG_2.png -> Electric bill December 2026-2.png", "IMG_3.png: no text to name it by"]
        out = phone.lines("rename", "IMG_1.png", "IMG_2.png", "IMG_3.png")
        eq((sorted(out[:-1]), out[-1]), (sorted(want), "Nothing is renamed yet. To do it, add --yes"))
        eq(sorted(n for n in os.listdir(phone.docs) if n.endswith(".png")), ["IMG_1.png", "IMG_2.png", "IMG_3.png"])
        phone.lines("rename", "IMG_1.png", "IMG_2.png", "IMG_3.png", "--yes")
        eq(sorted(n for n in os.listdir(phone.docs) if n.endswith(".png")), ["Electric bill December 2026-2.png", "Electric bill December 2026.png", "IMG_3.png"])


@feature(100)
def forget():
    with Phone() as phone:
        phone.draw("a.png", GREETING)
        phone.lines("a.png")
        eq(phone.lines("forget"), ["1 saved reading deleted."])
        assert not os.path.exists(phone.path("ictrl-ocr/readings.json")) and phone.run("search", "library").returncode == 1
        eq(phone.lines("forget"), ["There were no saved readings."])
        assert os.path.isfile(phone.path("a.png"))


# --------------------------------------------------------------- and what must hold for all of them

@also("the list the tool prints is numbered 1 to 100, each number is checked here, and every option in it exists")
def _():
    module = runpy.run_path(TOOL, run_name="x")
    listed = [int(m) for m in re.findall(r"^(\d+) ", module["FEATURES"], re.M)]
    eq(listed, list(range(1, 101)))
    eq(sorted(numbered), listed)
    have = {o for a in module["options"]()._actions for o in a.option_strings}
    said = set(re.findall(r"(?<![\w-])--[a-z][a-z-]+", module["FEATURES"] + module["__doc__"]))
    assert said <= have, said - have
    internal = {"--help", "--version", "--raw", "--day-first", "--nth", "--yes"}
    assert have - said - {"-h"} <= internal, have - said - internal
    with Phone() as phone:
        eq(phone.lines("features"), module["FEATURES"].strip().splitlines())
        assert phone.lines("--help")[-1].startswith("100 ")
        eq(phone.lines("--version"), ["ictrl-ocr " + module["VERSION"]])
        assert max(len(x) for x in phone.lines("features")) <= 80


@also("an a-Shell without the ocr command: told to update, not left with an empty page")
def _():
    with Phone(without=("ocr",)) as phone:
        phone.draw("a.png", GREETING)
        r = phone.run("a.png")
        assert r.returncode == 2 and "has no ocr command yet: update it in the App Store" in r.stderr and "2.4.1" in r.stderr, r.stderr
        # as a-Shell itself says it
        with open(os.path.join(phone.tools, "ocr"), "w") as f:
            f.write("#!/bin/sh\necho 'ocr: command not found' >&2\nexit 127\n")
        os.chmod(os.path.join(phone.tools, "ocr"), 0o755)
        assert "a-Shell mini has no ocr command yet" in phone.run("a.png", APPNAME="a-Shell-mini").stderr


@also("file names with spaces, quotes, brackets, accents and dashes are read, and reach the engine under a plain name")
def _():
    names = ["my photo.png", "it's \"here\".png", "a(1)[2]{3}.png", "caf\u00e9 \u4e2d.png", "$HOME;ls.png", "-dash.png", "a>b|c&d.png", "star*?.png"]
    with Phone() as phone:
        for n, name in enumerate(names, 1):
            phone.draw("x/" + name, ["Words of file %d here" % n])
            eq((name, phone.lines("x/" + name)), (name, ["Words of file %d here" % n]))
        for line in phone.seen("asked").splitlines():
            assert re.fullmatch(r"\['-l', 'en', '--', '[\w./-]+'\]", line, re.ASCII), line
        phone.lines("x/my photo.png", "--gray")
        for line in phone.seen("magick").splitlines():
            assert not re.search(r"[<>|&;*?\"'()\[\]{}$]", line), line       # nothing a shell line could take for its own


@also("no original is ever changed, whatever the options")
def _():
    with Phone() as phone:
        phone.draw("a.png", GREETING)
        with open(phone.path("a.png"), "rb") as f:
            before = hashlib.sha256(f.read()).hexdigest()
        phone.run("a.png", "--gray", "--contrast", "--sharpen", "--bigger", "2", "--border", "--best", "--everything", "--json")
        phone.lines("a.png", "--flatten", "--denoise", "--straighten", "--bw", "60", "--out", "a.png")
        with open(phone.path("a.png"), "rb") as f:
            eq(hashlib.sha256(f.read()).hexdigest(), before)


@also("a sideways phone photo (EXIF) is turned before it is cut")
def _():
    with Phone() as phone:
        im = phone.draw("a.png", ["Upright words here"] + ["Row %d of the photo" % n for n in range(1, 8)])
        exif = Image.Exif()
        exif[0x0112] = 6
        im.rotate(90, expand=True).save(phone.path("a.jpg"), exif=exif, quality=95)
        module = runpy.run_path(TOOL, run_name="x")
        eq(module["picture_size"](phone.path("a.jpg")), im.size)
        eq(phone.lines("a.jpg")[0], "Upright words here")
        eq(phone.lines("a.jpg", "--part", "top")[0], "Upright words here")


@also("3000 garbage lines through every finder and every clean-up: no crash, and nothing invented by a check digit")
def _():
    module = runpy.run_path(TOOL, run_name="x")
    dice = random.Random(7)
    chars = "0123456789 -.:/$()#@+,OolI|abcXYZ%\u2022\u00a0\u2013\ufb01\u4e2d'\"[]=\\*?"
    lines = ["".join(dice.choice(chars) for _ in range(dice.randrange(0, 60))) for _ in range(3000)]
    opts = module["parsed"](["x", "--join", "--dedupe", "--no-clock", "--no-repeats", "--no-page-numbers", "--fix-numbers", "--fix-links",
                             "--bullets", "--straight", "--redact", "--width", "40"])
    began = time.time()
    module["cleaned"](lines, opts)
    for name, finder in module["FINDERS"]:
        for n, value, shown in finder(lines, opts):
            assert 0 <= n <= 3000 and isinstance(value, str) and isinstance(shown, str) and value, (name, n, value)
    for hard in ("1" * 5000, "a." * 4000, "www." * 3000, "@" * 5000, "(" * 5000, "1Z" + "9 " * 4000, "A " * 4000 + "St", "-" * 5000, "$1," * 3000):
        module["cleaned"]([hard], opts)
        for _, finder in module["FINDERS"]:
            list(finder([hard], opts))
    spent = time.time() - began
    assert spent < 60, "%.0f s: a pattern that runs away" % spent


@also("mistakes in the options: one or two plain lines, status 2, no traceback")
def _():
    with Phone() as phone:
        phone.write("in.txt", ["x"])
        for args in (["in.txt", "--colour"], ["in.txt", "--find"], ["in.txt", "--json", "--csv"], ["in.txt", "--width", "3"], ["in.txt", "--contact", " "],
                     ["in.txt", "--context", "-1"], ["in.txt", "--phone"], [], ["search"], ["wait"], ["rename"]):
            r = phone.run(*args)
            assert r.returncode == 2 and 1 <= len(r.stderr.strip().splitlines()) <= 2 and not r.stdout, (args, r.returncode, r.stdout, r.stderr)


@also("in one Python, as a-Shell runs it: HOME, argv and stdout come back, also after a failure, and nothing is left behind")
def _():
    with RunnerUp() as phone:
        phone.draw("a.png", GREETING)
        probe = ("import os, runpy, sys\nhome, out, argv = os.environ['HOME'], sys.stdout, ['keep']\nsys.argv = argv\n"
                 "m = runpy.run_path(%r, run_name='probe')\nfor a in (['a.png'], ['screen'], ['screen', '--app', 'com.none'], ['gone.png'], ['--bad'], ['tap', 'Zebra']):\n"
                 "    m['main'](a)\n    assert os.environ['HOME'] == home and sys.stdout is out and sys.argv is argv, a\nprint('state ok')\n" % TOOL)
        r = subprocess.run([sys.executable, "-c", probe], env=phone.env(), cwd=phone.docs, capture_output=True, text=True, timeout=120)
        assert "state ok" in r.stdout, r.stdout + r.stderr
        left = [n for n in os.listdir(tempfile.gettempdir()) if n.startswith("ictrl-ocr-") and not n.startswith("ictrl-ocr-check-")]
        eq(left, [])


@also("damaged saved readings are put aside, not tripped over")
def _():
    with Phone() as phone:
        phone.draw("a.png", GREETING)
        os.makedirs(phone.path("ictrl-ocr"))
        for junk in ("", "{", "[]", "{}", "[1, null, {}]", '[{"id": 5, "lines": "x"}]', '[{"id": "a", "lines": [null, 5]}]'):
            with open(phone.path("ictrl-ocr/readings.json"), "w") as f:
                f.write(junk)
            assert phone.run("search", "zebra").returncode == 1, junk
            eq(phone.lines("a.png"), GREETING)


failed = [r for r in results if not r[0]]
for ok, name, why, _ in results:
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "\n      " + why))
print("\n%d checks on ictrl-ocr (%d of its 100 features), %d failed" % (len(results), sum(1 for r in results if r[1][:3].strip().isdigit()), len(failed)))
sys.exit(min(len(failed), 100))
