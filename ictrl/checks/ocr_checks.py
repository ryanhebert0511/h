#!/usr/bin/env python3
"""Checks on ictrl-ocr: one for each of its 212 numbered features, and more on
what must never happen. Exit status is the number of failures.

    python3 ocr_checks.py            all of them
    python3 ocr_checks.py 24 54      only those numbers
    ALSO=HEIC python3 ocr_checks.py 0    of the rest, those whose name has HEIC

Pictures are drawn here and read for real. On Linux by Tesseract, behind a
stand-in for a-Shell's `ocr` command that takes the same arguments, shrinks to
the same 4096 pixels and gives the same messages (read from a-Shell's source).
On a Mac by Apple's own text recognition: a-Shell's own function, compiled for
the Mac by apple_ocr.sh and named in ICTRL_APPLE_OCR. The screen is a stand-in
for the iCTRL runner behind iCTRL's real client.
Needs: Pillow, ImageMagick; on Linux tesseract (eng, spa) and pdftoppm;
pillow-heif for the HEIC checks.
"""

import base64
import csv
import fcntl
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
import urllib.parse
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.environ.get("ICTRL_SITE") or os.path.dirname(HERE)
TOOL = os.path.join(SITE, "ictrl_ocr.py")
UP = os.environ.get("ICTRL_UPSTREAM") or "/home/claude/dl"
IPA = UP + "/ictrl/iCTRLUITests-Runner.ipa"
APPLE = os.environ.get("ICTRL_APPLE_OCR")       # a-Shell's recognition, built for a Mac
FONT = next(p for p in (os.environ.get("ICTRL_FONT") or "", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf") if os.path.isfile(p))
ONLY = [int(x) for x in sys.argv[1:] if x.isdigit()]
PART, PARTS = [int(x) for x in os.environ.get("OCR_PART", "0/1").split("/")]      # 0/2 and 1/2: each half in its own process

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
    wrong, _, right = os.environ.get("ENGINE_SLIPS", "").partition("=")       # an engine that misreads the cleaned picture
    slips = wrong and os.path.basename(path).startswith(("out-", "sample"))
    try:
        if os.environ.get("ICTRL_APPLE_OCR"):
            if os.environ.get("ENGINE_NEEDS"):      # an engine that misses faint words
                low, high = Image.open(path).convert("L").getextrema()
                if high - low < int(os.environ["ENGINE_NEEDS"]):
                    continue
            r = subprocess.run([os.environ["ICTRL_APPLE_OCR"], "-l", ",".join(langs)] + (["--fast"] if fast else []) + ["--", path], capture_output=True, text=True)
            sys.stdout.write(r.stdout.replace(wrong, right) if slips else r.stdout)
            sys.stderr.write(r.stderr)
            status = status or r.returncode
            continue
        if not os.path.exists(path):
            raise OSError("The file doesn\u2019t exist.")
        if open(path, "rb").read(5) == b"%%PDF-":
            subprocess.run(["pdftoppm", "-r", "200", "-png", path, work + "/p"], check=True, stderr=subprocess.DEVNULL)
            pages = [Image.open(os.path.join(work, n)) for n in sorted(os.listdir(work))]
        else:
            try:
                if open(path, "rb").read(12)[4:8] == b"ftyp":
                    import pillow_heif
                    pillow_heif.register_heif_opener()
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
            if slips:
                out = out.replace(wrong, right)
            if os.environ.get("ENGINE_SPLITS") and im.height > 300:      # as Apple's does: what stands far apart on a line is two lines
                import re
                out = re.sub(r" (-?\$?\d+\.\d\d.*)$", r"\n\1", out, flags=re.M)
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
         # a-Shell's ImageMagick is built with jpeg, png and tiff: HEIC and WebP are refused here as they are there
         "magick": "#!/bin/sh\ncase \"$(head -c 12 \"$1\" 2>/dev/null | tr -d '\\000')\" in *ftyp*|RIFF*WEBP*) "
                   "echo \"magick: no decode delegate for this image format \\`' @ error/constitute.c/ReadImage/562.\" >&2; exit 1;; esac\necho \"$@\" >> \"$SEEN/magick\"\nfor m in /usr/bin /opt/homebrew/bin /usr/local/bin; do [ -x $m/magick ] && exec $m/magick \"$@\"; done\nexec convert \"$@\"\n",
         "pbcopy": "#!/bin/sh\ncat > \"$SEEN/clipboard\"\n",
         "pbpaste": "#!/bin/sh\ncat \"$SEEN/clipboard\" 2>/dev/null\n",
         "openurl": "#!/bin/sh\necho \"$1\" >> \"$SEEN/opened\"\n",
         "photos": "#!/bin/sh\necho \"$@\" >> \"$SEEN/photos\"\n[ -z \"$PHOTOS\" ] || { echo \"$PHOTOS\" >&2; exit 1; }\necho '~home/Photos'\n",
         "say": "#!/bin/sh\necho \"$@\" >> \"$SEEN/said\"\nwhile getopts v:f:r: o; do [ $o = f ] && cp \"$OPTARG\" \"$SEEN/spoken\"; done\nexit 0\n"}

results, numbered, turn = [], {}, -1


def record(name, fn):
    global turn
    turn += 1
    if turn % PARTS != PART:
        return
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
        if re.search(os.environ["ALSO"], name) if os.environ.get("ALSO") else not ONLY:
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
        pages = [["The first sheet", "Rent for December", "Thank you"], ["The second sheet", "Water for December", "Goodbye"]]
        one, two = [phone.draw("%d.png" % n, lines, size=60, height=1500) for n, lines in enumerate(pages)]
        one.save(phone.path("bill.pdf"), save_all=True, append_images=[two], resolution=150)
        eq(phone.lines("bill.pdf"), pages[0] + pages[1])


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
        self.turn = open("/tmp/runner-8200.lock", "w")      # one at a time on the runner's port, also from two processes
        fcntl.flock(self.turn, fcntl.LOCK_EX)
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
        self.turn.close()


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
        assert APPLE or plain != ["Small print applies here", "See page nine for terms"], "the plain reading has no fault to improve on"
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
        # Read whole it is shrunk to a third: Tesseract still reads some of it, Apple's recognition none.
        assert r.returncode == (1 if APPLE else 0) and "Read whole, not in pieces: this a-Shell has no magick command" in r.stderr, r.stderr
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
        assert re.search("bad.png: The file .*isn\u2019t in the correct format", r.stderr) and "/" not in r.stderr and "missing.png: there is no such file." in r.stderr, r.stderr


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
        assert APPLE or phone.run("a.png").stdout.splitlines() != lines       # Apple's needs no help with this
        eq(phone.lines("a.png", "--straighten"), lines)


@feature(33)
def denoise():
    with Phone() as phone:
        im = phone.draw("a.png", GREETING)
        dots = random.Random(4)
        for _ in range(9000):
            im.putpixel((dots.randrange(im.size[0]), dots.randrange(im.size[1])), (0, 0, 0))
        im.save(phone.path("a.png"))
        assert APPLE or phone.run("a.png").stdout.splitlines() != GREETING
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
            got = phone.lines("a.png", "--part", side)
            eq((side, " ".join(got) if side in ("top", "bottom") else got), (side, want[0] if side in ("top", "bottom") else want))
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
    eq(text_only("--amounts", lines=["$1,234.50 and $5", "-$3.25 ($7.00)", "USD 40", "12.99", "3.14159", "10.50%", "Lot 45.123", "1.2.34", "$1.5", "COUPON 5.00-", "Credit (6.00)", "fee (8.00 a month)", "1.00-2.00"]),
       ["$1,234.50", "$5.00", "-$3.25", "-$7.00", "$40.00", "$12.99", "-$5.00", "-$6.00", "$8.00", "$1.00"])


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
        eq(list(found), list(module["EVERYTHING"]))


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
    with Phone() as phone:
        with open(os.path.join(phone.tools, "pbcopy"), "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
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
    lines = ["Call 225-555-0142 or ann@example.com", "SSN 123-45-6789", "Card 4111 1111 1111 1111 exp 12/28", "Your code is 482913", "Order 4111 1111 1111 1112", "Order 9111 1111 1111 1111", "Account number", "00123456789", "DOB 04/05/1980"]
    eq(text_only("--redact", lines=lines), ["Call [phone] or [email]", "SSN [SSN]", "Card [card] exp 12/28", "Your code is [code]", "Order [card]", "Order 9111 1111 1111 1111", "Account number", "[account]", "DOB [birth date]"])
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


# --------------------------------------------------------------- 101 to 110: chat screenshots

LOOKS = {"light": ((255, 255, 255), (233, 233, 235), (0, 0, 0), (0, 122, 255), (255, 255, 255), 18),       # iMessage's own colors
         "dark": ((0, 0, 0), (38, 38, 40), (255, 255, 255), (52, 199, 89), (255, 255, 255), 18),
         "beige": ((239, 234, 226), (255, 255, 255), (17, 27, 33), (217, 253, 211), (17, 27, 33), 8)}      # WhatsApp's


def chat(phone, name, items, look="light", whole=True, wide=1206, tall=2622, avatar=False):
    """A chat screenshot, drawn to a phone's measures: 402 points wide, bubbles 16 points from the side."""
    paper, theirs, ink1, mine, ink2, radius = LOOKS[look]
    k = wide / 402
    im = Image.new("RGB", (wide, tall), paper)
    pen = ImageDraw.Draw(im)
    font, small = ImageFont.truetype(FONT, int(16 * k)), ImageFont.truetype(FONT, int(11 * k))
    if whole:
        pen.text((40 * k, 20 * k), "9:41", font=font, fill=ink1)
        pen.text((330 * k, 20 * k), "87%", font=font, fill=ink1)
        pen.rounded_rectangle((50 * k, tall - 75 * k, 380 * k, tall - 40 * k), 17 * k, outline=(200, 200, 205), width=int(k))
        pen.text((64 * k, tall - 68 * k), "Message", font=font, fill=(170, 170, 175))
        pen.rounded_rectangle((134 * k, tall - 13 * k, 268 * k, tall - 8 * k), 3 * k, fill=ink1)
    y = (120 if whole else 12) * k
    for who, text in items:
        if who is None:
            pen.text(((wide - pen.textlength(text, font=small)) / 2, y + 8 * k), text, font=small, fill=(120, 120, 125))
            y += 32 * k
            continue
        lines = []
        for word in text.split():
            if lines and pen.textlength(lines[-1] + " " + word, font=font) <= 230 * k:
                lines[-1] += " " + word
            else:
                lines.append(word)
        w, h = max([pen.textlength(x, font=font) for x in lines] or [100 * k]) + 24 * k, (max(1, len(lines)) * 21 + 15) * k
        x = (52 if avatar else 16) * k if who == "them" else wide - 16 * k - w
        if avatar and who == "them":
            pen.ellipse((16 * k, y + h - 28 * k, 44 * k, y + h), fill=(180, 120, 90))
            pen.text((25 * k, y + h - 23 * k), "A", font=font, fill=(255, 255, 255))
        pen.rounded_rectangle((x, y, x + w, y + h), radius * k, fill=theirs if who == "them" else mine)
        for i, line in enumerate(lines):
            pen.text((x + 12 * k, y + (6 + 21 * i) * k), line, font=font, fill=ink1 if who == "them" else ink2)
        y += h + 3 * k
    im.save(phone.path(name))


TALK = [(None, "Today 9:41 AM"), ("them", "Are you free Friday night?"), ("me", "Yes, what did you have in mind"),
        ("them", "There is a band at the park and my cousin plays the drums with them for the first time"), ("them", "Want to come?"),
        ("me", "Sure. Call me at 225-555-0142 when you leave"), ("them", "Perfect"), ("them", "What time should we meet?")]
SAID = ["-- Today 9:41 AM --"] + ["%s: %s" % (w.title(), t) for w, t in TALK[1:]]


@feature(101)
def who_wrote_what():
    with Phone() as phone:
        for look in LOOKS:
            chat(phone, look + ".png", TALK, look)
            eq((look, phone.lines(look + ".png", "--chat")), (look, SAID))
        chat(phone, "small.png", TALK, wide=750, tall=1334)
        eq(phone.lines("small.png", "--chat"), SAID)
        chat(phone, "faces.png", TALK, avatar=True)                           # a round picture beside each of theirs
        eq(phone.lines("faces.png", "--chat"), SAID)
        im = Image.open(phone.path("light.png"))                             # what else is on such a screen
        pen, blue = ImageDraw.Draw(im), (0, 122, 255)
        rows = [y for y in range(im.height) if im.getpixel((im.width - 80, y)) == blue]
        pen.ellipse((410, rows[0] - 28, 490, rows[0] + 22), fill=(233, 233, 235))       # a heart, over the corner and onto the bubble above
        pen.text((990, rows[-1] + 8), "Delivered", font=ImageFont.truetype(FONT, 33), fill=(130, 130, 135))
        pen.rectangle((48, 1950, 600, 2150), fill=(90, 140, 70))                # a photo they sent
        im.save(phone.path("more.png"))
        eq(phone.lines("more.png", "--chat"), SAID[:6] + ["-- Delivered --"] + SAID[6:] + ["Them: (a picture or emoji)"])
        phone.draw("page.png", GREETING)
        r = phone.run("page.png", "--chat")
        assert r.returncode == 2 and "no chat bubbles can be told apart" in r.stderr and not r.stdout, r.stderr
        eq(len(phone.lines("light.png", "--chat")), 8)                        # and again from what was kept
        eq(phone.lines("search", "drums")[1], "  4: Them: " + TALK[3][1])


@feature(102)
def their_names():
    with Phone() as phone:
        chat(phone, "a.png", TALK[:3])
        eq(phone.lines("a.png", "--chat", "--me", "Ryan", "--them", "Ann B."), ["-- Today 9:41 AM --", "Ann B.: Are you free Friday night?", "Ryan: Yes, what did you have in mind"])
        assert "goes with --chat" in phone.run("a.png", "--me", "Ryan").stderr


@feature(103)
def only_one_side():
    with Phone() as phone:
        chat(phone, "a.png", TALK)
        eq(phone.lines("a.png", "--chat", "--only", "me"), [x for x in SAID if x.startswith("Me")])
        eq(phone.lines("a.png", "--chat", "--only", "them", "--count"), ["5"])
        eq(phone.lines("a.png", "--chat", "--only", "them", "--find", "come"), ["Them: Want to come?"])


@feature(104)
def notes_in_the_middle():
    with Phone() as phone:
        chat(phone, "a.png", [(None, "Mon, Dec 21 at 6:12 PM"), ("me", "Home now"), (None, "Today 9:41 AM"), ("them", "Good morning")])
        eq(phone.lines("a.png", "--chat"), ["-- Mon, Dec 21 at 6:12 PM --", "Me: Home now", "-- Today 9:41 AM --", "Them: Good morning"])


@feature(105)
def one_bubble_one_paragraph():
    with Phone() as phone:
        long = "This one goes on for a good while so that it has to wrap over several lines in the bubble and it is still only one message"
        chat(phone, "a.png", [("me", long), ("me", "Short"), ("them", ""), ("them", "K"), ("me", "7")])
        eq(phone.lines("a.png", "--chat"), ["Me: " + long, "Me: Short", "Them: (a picture or emoji)", "Them: K", "Me: 7"])


@feature(106)
def one_conversation():
    more = TALK + [("me", "Seven works for me"), ("them", "See you there then"), ("me", "Bring a jacket")]
    with Phone() as phone:
        chat(phone, "1.png", more[:6])
        chat(phone, "2.png", more[3:9])
        chat(phone, "3.png", more[7:])
        want = SAID + ["%s: %s" % (w.title(), t) for w, t in more[8:]]
        eq(phone.lines("1.png", "2.png", "3.png", "--chat"), want)


@feature(107)
def chat_as_data():
    with Phone() as phone:
        chat(phone, "a.png", TALK[:3])
        got = json.loads("\n".join(phone.lines("a.png", "--chat", "--json")))
        eq(got[1:], [{"who": "Them", "message": TALK[1][1], "file": "a.png"}, {"who": "Me", "message": TALK[2][1], "file": "a.png"}])
        got = list(csv.reader(io.StringIO("\n".join(phone.lines("a.png", "--chat", "--csv", "--them", "Ann")))))
        eq(got, [["who", "message", "file"], ["", "Today 9:41 AM", "a.png"], ["Ann", TALK[1][1], "a.png"], ["Me", TALK[2][1], "a.png"]])


@feature(108)
def chat_counts():
    with Phone() as phone:
        chat(phone, "a.png", TALK)
        eq(phone.lines("a.png", "--chat", "--stats"), ["Me: 2 messages, 15 words", "Them: 5 messages, 33 words"])


@feature(109)
def finds_with_who():
    with Phone() as phone:
        chat(phone, "a.png", TALK)
        eq(phone.lines("a.png", "--chat", "--phones"), ["Me: (225) 555-0142"])
        eq(phone.run("a.png", "--chat", "--emails").returncode, 1)


@feature(110)
def unanswered():
    with Phone() as phone:
        chat(phone, "a.png", TALK)
        eq(phone.lines("a.png", "--chat", "--unanswered"), ["Them: What time should we meet?"])
        chat(phone, "b.png", TALK[:3])
        eq(phone.run("b.png", "--chat", "--unanswered").returncode, 1)


# --------------------------------------------------------------- 111 to 119: how the page is laid out

LEFT = ["Rain is expected", "along the coast on", "Tuesday with winds", "of twenty miles an", "hour from the south", "until the evening"]
RIGHT = ["The council voted", "to repair the bridge", "before the summer", "at a cost of two", "million dollars and", "a new sidewalk"]


@feature(111)
def blocks():
    with Phone() as phone:
        phone.draw("a.png", ["The office will be", "closed on Monday for", "the holiday.", "", "Please leave pack-", "ages at the side door."])
        eq(phone.lines("a.png", "--blocks"), ["The office will be closed on Monday for the holiday.", "", "Please leave packages at the side door."])


def two_columns(phone, name, heading=None, footer=None):
    font, big = ImageFont.truetype(FONT, 36), ImageFont.truetype(FONT, 60)
    im = Image.new("RGB", (1206, 700), "white")
    pen = ImageDraw.Draw(im)
    if heading:
        pen.text((60, 40), heading, font=big, fill="black")
    for i, (a, b) in enumerate(zip(LEFT, RIGHT)):
        pen.text((60, 160 + 60 * i), a, font=font, fill="black")
        pen.text((640, 160 + 60 * i), b, font=font, fill="black")
    if footer:
        pen.text((380, 600), footer, font=font, fill="black")
    im.save(phone.path(name))


@feature(112)
def columns():
    with Phone() as phone:
        two_columns(phone, "a.png")
        eq(phone.lines("a.png", "--columns"), LEFT + RIGHT)
        two_columns(phone, "b.png", "The Morning Paper of the Parish", "Printed in Baton Rouge on Sunday")
        eq(phone.lines("b.png", "--columns"), ["The Morning Paper of the Parish"] + LEFT + RIGHT + ["Printed in Baton Rouge on Sunday"])
        phone.draw("c.png", GREETING + ["A third line is here", "and then a fourth"])          # one column: read as ever
        eq(phone.lines("c.png", "--columns")[:2], GREETING)


CELLS = [["Item", "Count", "Price"], ["Paper towels", "2", "$6.50"], ["Milk", "", "$4.29"], ["Coffee beans", "12", "$108.00"], ["Eggs", "1", "$3.10"], ["Tea", "7", "$9.00"],
         ["Salt", "0", "$0.00"]]


def grid(phone, name, ruled, filled=False):
    font = ImageFont.truetype(FONT, 38)
    im = Image.new("RGB", (1206, 120 + 100 * len(CELLS)), "white")
    pen = ImageDraw.Draw(im)
    at, tall = (40, 560, 800, 1160), 100
    if filled:
        pen.rectangle((40, 40, 1160, 140), fill=(30, 60, 120))
    for r, row in enumerate(CELLS):
        for c, text in enumerate(row):
            pen.text((at[c] + 24, 40 + r * tall + 26), text, font=font, fill="white" if filled and r == 0 else "black")
    if ruled:
        for r in range(len(CELLS) + 1):
            pen.line((40, 40 + r * tall, 1160, 40 + r * tall), fill="black", width=3)
        for x in at:
            pen.line((x, 40, x, 40 + tall * len(CELLS)), fill="black", width=3)
    im.save(phone.path(name))


@feature(113)
def table():
    with Phone() as phone:
        for name, ruled, filled in (("plain.png", False, False), ("ruled.png", True, False), ("filled.png", False, True)):
            grid(phone, name, ruled, filled)
            eq((name, [x.split("\t") for x in phone.lines(name, "--table")]), (name, CELLS))
        im = Image.open(phone.path("ruled.png"))                              # a cell of two lines is one cell when lines are ruled
        for x0, x1 in ((44, 556), (564, 796), (804, 1156)):
            ImageDraw.Draw(im).rectangle((x0, 144, x1, 236), fill="white")
        for y, words in ((146, "Paper towels,"), (188, "two rolls")):
            ImageDraw.Draw(im).text((64, y), words, font=ImageFont.truetype(FONT, 34), fill="black")
        im.save(phone.path("wrapped.png"))
        eq(phone.lines("wrapped.png", "--table")[1], "Paper towels, two rolls\t\t")
        eq(list(csv.reader(io.StringIO("\n".join(phone.lines("ruled.png", "--table", "--csv"))))), CELLS)
        eq(phone.lines("ruled.png", "--table", "--md")[:3], ["| Item | Count | Price |", "| --- | --- | --- |", "| Paper towels | 2 | $6.50 |"])
        eq(json.loads("\n".join(phone.lines("ruled.png", "--table", "--json")))[0], {"Item": "Paper towels", "Count": "2", "Price": "$6.50"})
        for angle in (2, -3):                                                 # a photo of it that leans
            Image.open(phone.path("plain.png")).rotate(angle, fillcolor="white", expand=True, resample=Image.BICUBIC).save(phone.path("leans.png"))
            eq((angle, [x.split("\t") for x in phone.lines("leans.png", "--table", "--again")]), (angle, CELLS))
        phone.draw("page.png", GREETING)
        r = phone.run("page.png", "--table")
        assert r.returncode == 2 and "no table was found" in r.stderr, (r.stdout, r.stderr)


@feature(114)
def trim():
    with Phone() as phone:
        phone.draw("a.png", ["Small words in a corner"], size=30, width=2400, height=2400, left=1500, top=1700)
        eq(phone.lines("a.png", "--trim", "--keep-prepared"), ["Small words in a corner"])
        made = Image.open(phone.path("prepared.png"))
        assert made.size[0] < 520 and made.size[1] < 100, made.size


def bad_picture(phone, name, **how):
    phone.draw(name, ["The meeting moved to Tuesday", "at the main library downtown", "Bring the signed form along"], **how)


@feature(115)
def automatic():
    with Phone() as phone:
        bad_picture(phone, "good.png")
        bad_picture(phone, "faint.png", ink=(212, 212, 212))
        bad_picture(phone, "dark.png", ink=(235, 235, 235), paper=(15, 15, 20))
        bad_picture(phone, "tiny.png", size=11, width=360, top=20, left=20)
        want = {"good.png": "nothing needed", "faint.png": "--contrast", "dark.png": "--invert", "tiny.png": "--bigger 3"}
        for name, how in want.items():
            got = json.loads("\n".join(phone.lines(name, "--auto", "--json")))[0]
            eq((name, got["how"], got["lines"][0]["text"]), (name, "auto: " + how, "The meeting moved to Tuesday"))


@feature(116)
def check_a_picture():
    with Phone() as phone:
        bad_picture(phone, "good.png")
        eq(phone.lines("check", "good.png"), ["good.png: looks fine to read"])
        bad_picture(phone, "faint one.png", ink=(212, 212, 212))
        r = phone.run("check", "faint one.png")
        eq((r.returncode, r.stdout.splitlines()), (1, ["faint one.png: the text is faint", '  Try: ictrl-ocr "faint one.png" --contrast   (or --auto)']))
        bad_picture(phone, "tiny.png", size=11, width=360, top=20, left=20)
        assert "the text is small" in phone.run("check", "tiny.png").stdout
        Image.new("RGB", (800, 600), "white").save(phone.path("blank.png"))
        assert "it looks blank" in phone.run("check", "blank.png").stdout
        from PIL import ImageFilter
        Image.open(phone.path("good.png")).filter(ImageFilter.GaussianBlur(9)).save(phone.path("blur.png"))
        assert "it is blurred" in phone.run("check", "blur.png").stdout, phone.run("check", "blur.png").stdout
        bad_picture(phone, "edge.png", left=-6)
        assert "--border" in phone.run("check", "edge.png").stdout, phone.run("check", "edge.png").stdout
        for look in LOOKS:                                                    # ordinary screenshots aren't faulted
            chat(phone, look + ".png", TALK, look)
            assert not re.search("blur|faint|blank|small", phone.run("check", look + ".png").stdout), phone.run("check", look + ".png").stdout


def heic(phone, name, im):
    """An iPhone's own kind of photo, with the EXIF of h.jpg. False: nothing here can write one."""
    try:
        import pillow_heif
    except ImportError:
        return False
    pillow_heif.register_heif_opener()
    im.save(phone.path(name), format="HEIF", quality=90, exif=Image.open(phone.path("h.jpg")).getexif().tobytes())
    return True


def camera_photo(phone, name, place=True, turned=None):
    im = phone.draw("plain.png", ["Leak under the sink"])
    exif = Image.Exif()
    exif[0x010F], exif[0x0110] = "Apple", "iPhone 17 Pro"
    if turned:
        exif[0x0112] = turned
        im = im.rotate(90, expand=True)
    exif.get_ifd(0x8769)[0x9003] = "2026:12:20 14:05:06"
    if place:
        exif.get_ifd(0x8825).update({1: "N", 2: (30.0, 27.0, 5.4), 3: "W", 4: (91.0, 11.0, 13.56)})
    im.save(phone.path(name), exif=exif, quality=95)
    return im


@feature(117)
def about():
    with Phone() as phone:
        camera_photo(phone, "a.jpg", place=False)
        out = phone.lines("about", "a.jpg")
        assert re.fullmatch(r"a\.jpg: JPG, 1206 x \d+, \d+ KB", out[0]), out
        eq(out[1:], ["  Taken: 2026-12-20 14:05:06", "  Camera: Apple iPhone 17 Pro", "  Place: none in the file"])
        phone.draw("s.png", GREETING)
        eq(phone.lines("about", "s.png")[1:], ["  Taken: it doesn't say", "  Place: none in the file"])
        camera_photo(phone, "b.png", place=False)                             # a PNG keeps its EXIF in another way
        eq(phone.lines("about", "b.png")[1], "  Taken: 2026-12-20 14:05:06")
        with open(phone.path("a.jpg"), "rb") as f:                            # HEIC: the same EXIF, somewhere inside
            data = f.read()
        with open(phone.path("c.heic"), "wb") as f:
            f.write(b"\0\0\0\x18ftypheic" + b"\0" * 900 + data[data.index(b"Exif\0\0"):][:900])
        eq(phone.lines("about", "c.heic")[1:3], ["  Taken: 2026-12-20 14:05:06", "  Camera: Apple iPhone 17 Pro"])


@feature(118)
def about_the_place():
    with Phone() as phone:
        camera_photo(phone, "a.jpg")
        out = phone.lines("about", "a.jpg")
        eq(out[3:], ["  Place: 30.45150, -91.18710. Anyone you send this file to can see it.", "  A copy without it: ictrl-ocr clean-copy a.jpg"])


@feature(119)
def clean_copy():
    with Phone() as phone:
        for name, turned in (("a.jpg", None), ("b.jpg", 6), ("c.png", None), ("d.jpg", None), ("e.tiff", None)):
            camera_photo(phone, name, turned=turned)
            with open(phone.path(name), "ab") as f:
                f.write(b"more after the end \xff\xe1Exif\0\0MM" if name in ("a.jpg", "b.jpg") else b"")
            end = "png" if name == "c.png" else "jpg"
            eq(phone.lines("clean-copy", name), ["Saved without place, date and camera: Documents/%s-clean.%s" % (name[0], end)])
            new = phone.path("%s-clean.%s" % (name[0], end))
            left = dict(Image.open(new).getexif())
            eq((left.pop(0x0112, 1) if turned else 1, left), (turned or 1, {}))
            with open(new, "rb") as f:
                body = f.read()
            assert b"iPhone" not in body and b"2026:12" not in body and b"more after" not in body, name
            if name != "e.tiff":                                              # the picture itself, dot for dot
                eq(Image.open(new).convert("RGB").tobytes(), Image.open(phone.path(name)).convert("RGB").tobytes())
            eq(phone.lines(os.path.basename(new)), ["Leak under the sink"])
        Image.new("CMYK", (40, 30)).save(phone.path("ink.jpg"))
        phone.lines("clean-copy", "ink.jpg")
        for name, body in (("bad.jpg", b"\xff\xd8\xff\xe0\0\x10"), ("none.jpg", b""), ("bad.png", b"\x89PNG\r\n\x1a\n\0\0\0")):
            with open(phone.path(name), "wb") as f:
                f.write(body)
            eq(phone.run("clean-copy", name).returncode, 2)
        if heic(phone, "h.heic", camera_photo(phone, "h.jpg")):
            eq(phone.lines("about", "h.heic")[1:4], ["  Taken: 2026-12-20 14:05:06", "  Camera: Apple iPhone 17 Pro", "  Place: 30.45150, -91.18710. Anyone you send this file to can see it."])
            eq(phone.lines("clean-copy", "h.heic"), ["Saved without place, date and camera: Documents/h-clean.heic"])
            eq(phone.lines("about", "h-clean.heic")[1:], ["  Taken: it doesn't say", "  Place: none in the file"])
            with open(phone.path("h-clean.heic"), "rb") as f, open(phone.path("h.heic"), "rb") as g:
                new, old = f.read(), g.read()
            assert len(new) == len(old) and b"iPhone" in old and b"iPhone" not in new and b"2026:12" not in new
            eq(Image.open(phone.path("h-clean.heic")).convert("RGB").tobytes(), Image.open(phone.path("h.heic")).convert("RGB").tobytes())
            eq(phone.lines("h-clean.heic"), ["Leak under the sink"])


# --------------------------------------------------------------- 120 to 133: receipts and bills

MARKET = ["Corner Market #12", "1200 Main Street", "Baton Rouge, LA 70802", "12/20/2026 1:06 PM", "Milk 4.29", "Bread $3.50", "Coffee beans 12.00 T",
          "Coupon -1.00", "Subtotal 18.79", "Sales tax 1.88", "Total $20.67", "Visa ending in 4417", "Returns within 30 days with receipt"]
GAS = ["Shell", "Date: 11/05/2026", "Regular unleaded 11.2 gallons", "Total $33.60", "DEBIT ************9012"]
SUPPER = ["The Bayou Grill", "12/21/2026 7:45 PM", "Server: Dana", "Shrimp plate 18.00", "Iced tea 3.00", "Subtotal 21.00", "Tax 2.10", "Tip 4.00", "Total 27.10", "Cash 30.00", "Change 2.90"]


def paper(phone):
    for name, lines in (("market.png", MARKET), ("gas.png", GAS), ("supper.png", SUPPER)):
        phone.draw("r/" + name, lines)
    return "r"


@feature(120)
def receipts():
    with Phone() as phone:
        out = phone.lines("receipts", paper(phone))
        eq([out[0], out[2], out[4], out[6]], ["2026-11-05  $33.60  Shell", "2026-12-20  $20.67  Corner Market", "2026-12-21  $27.10  The Bayou Grill",
                                              "   $81.37  total of 3 receipts"])
        phone.draw("page.png", GREETING)
        r = phone.run("receipts", "page.png")
        assert r.returncode == 2 and "doesn't look like a receipt" in r.stderr and not r.stdout


def told(phone, *names):
    return {r["file"]: r for r in json.loads("\n".join(phone.lines("receipts", *names, "--json")))}


@feature(121)
def store_name():
    with Phone() as phone:
        phone.write("a.txt", ["9:41 5G 87%", "RECEIPT", "Thank you!", "225-555-0142", "** WINN-DIXIE #1487 **", "Total $5.00"])
        phone.write("b.txt", ["Store #4", "12/20/2026", "Total $5.00"])
        got = told(phone, "a.txt", "b.txt")
        eq((got["a.txt"]["store"], got["b.txt"]["store"]), ("WINN-DIXIE", None))


@feature(122)
def tax_and_tip():
    with Phone() as phone:
        phone.write("a.txt", SUPPER)
        phone.write("b.txt", ["Shop", "State tax 1.00", "Local tax 0.50", "Taxable 20.00", "Total before tax 20.00", "Suggested tip 18% 3.60", "Total 21.50"])
        got = told(phone, "a.txt", "b.txt")
        eq([(r["tax"], r["tip"]) for r in got.values()], [("2.10", "4.00"), ("1.50", None)] if list(got) == ["a.txt", "b.txt"] else None)


@feature(123)
def how_paid():
    lines = {"Visa ending in 4417": "Visa 4417", "MASTERCARD XXXX-XXXX-XXXX-1881": "Mastercard 1881", "Apple Pay\nVISA ****0042": "Apple Pay 0042",
             "CASH 20.00": "Cash", "Cash back 0.00\nDebit #######9012": "Debit 9012", "EBT 5.00": "EBT", "Order 4417": None}
    with Phone() as phone:
        for i, text in enumerate(lines):
            phone.write("%d.txt" % i, ["Shop %d" % i, "Total $5.0%d" % i] + text.split("\n"))
        got = told(phone, *["%d.txt" % i for i in range(len(lines))])
        eq({t: got["%d.txt" % i]["paid"] for i, t in enumerate(lines)}, lines)


@feature(124)
def receipt_items():
    with Phone() as phone:
        phone.draw("market.png", MARKET)
        eq(phone.lines("receipts", "market.png", "--items"), ["    $4.29  Milk", "    $3.50  Bread", "   $12.00  Coffee beans", "   -$1.00  Coupon",
                                                             "   $20.67  total of 1 receipt"])


def till_roll(phone, name, lines, tilt=0):
    """A receipt as a till prints it: the prices in a column of their own at the right."""
    font = ImageFont.truetype(FONT, 40)
    im = Image.new("RGB", (1000, 120 + 64 * len(lines)), "white")
    pen = ImageDraw.Draw(im)
    for i, line in enumerate(lines):
        m = re.fullmatch(r"(.*\D) (-?\$?\d+\.\d\d(?: T)?)", line)
        pen.text((60, 60 + 64 * i), m.group(1) if m else line, font=font, fill="black")
        if m:
            pen.text((940 - pen.textlength(m.group(2), font=font), 60 + 64 * i), m.group(2), font=font, fill="black")
    if tilt:
        im = im.rotate(tilt, fillcolor="white", expand=True, resample=Image.BICUBIC)
    im.save(phone.path(name))


@also("a receipt with its prices far off at the right, straight and tilted: each price stays with its thing")
def _():
    with Phone() as phone:
        for name, tilt in (("roll.png", 0), ("tilted.png", 3), ("other.png", -4)):
            till_roll(phone, name, MARKET, tilt)
            env = {} if APPLE else {"ENGINE_SPLITS": "1"}
            assert not any(re.fullmatch(r"Milk \S*4.29", x) for x in phone.lines(name, **env)), "this engine keeps them together: nothing to check"
            got = json.loads("\n".join(phone.lines("receipts", name, "--json", **env)))[0]
            eq((name, got["store"], got["total"], got["tax"], got["paid"], got["check"]), (name, "Corner Market", "20.67", "1.88", "Visa 4417", "adds up"))
            eq(phone.lines("receipts", name, "--items", **env)[:4], ["    $4.29  Milk", "    $3.50  Bread", "   $12.00  Coffee beans", "   -$1.00  Coupon"])
        assert "Milk 4.29" in phone.lines("roll.png", "--rows", **env), phone.lines("roll.png", "--rows", **env)


@feature(125)
def adds_up():
    with Phone() as phone:
        for name, lines in (("a.txt", MARKET), ("b.txt", SUPPER), ("c.txt", [x.replace("4.29", "4.79") for x in MARKET[:4]] + ["Milk 4.79"] + MARKET[5:]), ("d.txt", GAS)):
            phone.write(name, lines)
        got = {}
        for name in ("a.txt", "b.txt", "c.txt", "d.txt"):
            got.update(told(phone, name))
        eq([got[n]["check"] for n in ("a.txt", "b.txt", "c.txt", "d.txt")], ["adds up", "adds up", "off by $0.50", None])


@feature(126)
def twice_is_once():
    with Phone() as phone:
        phone.draw("one.png", MARKET)
        phone.draw("two.png", MARKET, size=40)
        phone.write("other.txt", [x.replace("1:06 PM", "5:30 PM") for x in MARKET])      # the same shop and sum, hours later
        r = phone.run("receipts", "one.png", "two.png", "other.txt")
        eq((r.returncode, r.stdout.splitlines()[-1], r.stderr.strip()), (0, "   $41.34  total of 2 receipts", "two.png is the same receipt as one.png: counted once."))


@feature(127)
def by_month():
    with Phone() as phone:
        eq(phone.lines("receipts", paper(phone), "--by", "month"), ["   $33.60  2026-11 (1)", "   $47.77  2026-12 (2)", "   $81.37  total of 3 receipts"])


@feature(128)
def by_store():
    with Phone() as phone:
        paper(phone)
        phone.write("more.txt", ["SHELL", "12/01/2026", "Total $10.00"])
        eq(phone.lines("receipts", "r", "more.txt", "--by", "store"), ["   $43.60  Shell (2)", "   $27.10  The Bayou Grill (1)", "   $20.67  Corner Market (1)",
                                                                      "   $91.37  total of 4 receipts"])


@feature(129)
def by_kind():
    with Phone() as phone:
        paper(phone)
        phone.write("rx.txt", ["CVS", "12/02/2026", "Rx 10.00", "Total $10.00"])
        phone.write("hw.txt", ["Ace Hardware", "12/02/2026", "Total $1.00"])
        phone.write("x.txt", ["Zed", "12/02/2026", "Total $2.00"])
        eq([x[11:] for x in phone.lines("receipts", "r", "rx.txt", "hw.txt", "x.txt", "--by", "kind")[:-1]],
           ["gas (1)", "eating out (1)", "groceries (1)", "pharmacy (1)", "other (1)", "home (1)"])


def workbook(phone, name):
    """The sheet as openpyxl, a program that isn't ours, reads it; without it, the cells as they are."""
    try:
        import openpyxl
    except ImportError:
        with zipfile.ZipFile(phone.path(name)) as z:
            assert z.testzip() is None
            return None
    return openpyxl.load_workbook(phone.path(name)).active


@feature(130)
def excel():
    import datetime
    with Phone() as phone:
        out = phone.lines("receipts", paper(phone), "--xlsx", "spending")
        eq(out, ["Saved: Documents/spending.xlsx"])
        sheet = workbook(phone, "spending.xlsx")
        if sheet:
            rows = [[c.value for c in row] for row in sheet.iter_rows()]
            eq(rows[0], ["date", "store", "total", "tax", "tip", "paid", "kind", "check", "file"])
            eq(rows[2][:5], [datetime.datetime(2026, 12, 20), "Corner Market", 20.67, 1.88, None])
            eq((rows[4][0], rows[4][2]), ("Total", "=SUM(C2:C4)"))
            assert "$" in sheet["C2"].number_format and "yyyy" in sheet["A2"].number_format, (sheet["C2"].number_format, sheet["A2"].number_format)
        eq(phone.lines("receipts", "r", "--xlsx", "spending.xlsx"), ["Saved: Documents/spending-2.xlsx"])
        grid(phone, "t.png", True)
        phone.lines("t.png", "--table", "--xlsx", "table")
        phone.write("in.txt", ["=1+1 & <b>", "Due 12/28/2026: $1,234.50", "\u0001odd"])
        phone.lines("in.txt", "--xlsx", "lines")
        phone.lines("in.txt", "--amounts", "--dates", "--xlsx", "finds")
        sheet = workbook(phone, "table.xlsx")
        if sheet:
            eq([[c.value for c in row] for row in sheet.iter_rows()], [["Item", "Count", "Price"], ["Paper towels", 2, 6.5], ["Milk", None, 4.29], ["Coffee beans", 12, 108], ["Eggs", 1, 3.1], ["Tea", 7, 9], ["Salt", 0, 0]])
            sheet = workbook(phone, "lines.xlsx")
            eq((sheet["C2"].value, sheet["C2"].data_type, sheet["C4"].value), ("=1+1 & <b>", "s", "odd"))      # text, never a formula
            sheet = workbook(phone, "finds.xlsx")
            eq([sheet["C2"].value, sheet["C3"].value], [datetime.datetime(2026, 12, 28), 1234.5])


@feature(131)
def receipts_as_data():
    with Phone() as phone:
        phone.write("a.txt", MARKET)
        eq(told(phone, "a.txt")["a.txt"], {"date": "2026-12-20", "store": "Corner Market", "total": "20.67", "tax": "1.88", "tip": None, "paid": "Visa 4417",
                                          "kind": "groceries", "check": "adds up", "file": "a.txt"})
        got = list(csv.reader(io.StringIO("\n".join(phone.lines("receipts", "a.txt", "--csv")))))
        eq(got[1], ["2026-12-20", "Corner Market", "20.67", "1.88", "", "Visa 4417", "groceries", "adds up", "a.txt"])


@feature(132)
def what_is_due():
    eq(text_only("--due", lines=["Entergy Louisiana", "Statement date 12/01/2026", "Previous balance $88.00", "Amount due: $120.00", "Due date: 12/28/2026"]), ["$120.00 due 2026-12-28"])
    eq(text_only("--due", lines=["Minimum payment due $35.00", "New balance", "$1,840.22", "Payment due by January 3, 2027"]), ["$1840.22 due 2027-01-03"])
    with Phone() as phone:
        phone.write("in.txt", ["Total $5.00", "12/28/2026"])
        eq(phone.run("in.txt", "--due").returncode, 1)


@feature(133)
def last_day_to_return():
    eq(text_only("--returns", lines=MARKET), ["2027-01-19"])
    eq(text_only("--returns", lines=["12/20/2026", "90-day return policy"]), ["2027-03-20"])
    with Phone() as phone:
        phone.write("in.txt", ["12/20/2026", "Net 30 days"])
        eq(phone.run("in.txt", "--returns").returncode, 1)


# --------------------------------------------------------------- 134 to 148: an evidence log

def logged(phone, *names, **more):
    for name in names:
        camera_photo(phone, name)
        with open(phone.path(name), "ab") as f:
            f.write(name.encode())                                            # no two of them alike
    return phone.lines("evidence", *names, *more.get("options", ()))


def log_path(phone, case="general"):
    return phone.path("Evidence/%s/log.jsonl" % case)


@feature(134)
def evidence():
    with Phone() as phone:
        out = logged(phone, "a.jpg", "b.jpg")
        with open(phone.path("a.jpg"), "rb") as f:
            mark = hashlib.sha256(f.read()).hexdigest()
        assert re.match(r"#1  a\.jpg  logged \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d, taken 2026-12-20 14:05:06$", out[0]), out
        eq((out[1], out[-1]), ("    SHA-256 " + mark, "Log: Documents/Evidence/general"))
        with open(log_path(phone)) as f:
            log = [json.loads(x) for x in f]
        eq([(e["number"], e["file"], e["text"]) for e in log], [(1, "a.jpg", ["Leak under the sink"]), (2, "b.jpg", ["Leak under the sink"])])
        eq(phone.lines("evidence", "a.jpg")[0], "a.jpg is in the log already, as #1.")
        eq(len(open(log_path(phone)).readlines()), 2)
        phone.write("notes.txt", ["x"])
        eq((phone.run("evidence", "notes.txt").returncode, phone.run("evidence").returncode), (2, 2))


@feature(135)
def evidence_note():
    with Phone() as phone:
        logged(phone, "a.jpg", options=("--note", "Leak under the sink, \"unit 4\""))
        eq(json.loads(open(log_path(phone)).read())["note"], "Leak under the sink, \"unit 4\"")
        assert phone.lines("evidence", "list")[0].endswith("  a.jpg  Leak under the sink, \"unit 4\"")


@feature(136)
def evidence_case():
    with Phone() as phone:
        logged(phone, "a.jpg", options=("--case", "Moisture 2026"))
        logged(phone, "b.jpg", options=("--case", "../../out"))                # a name can't leave the folder
        eq(sorted(os.listdir(phone.path("Evidence"))), ["Moisture 2026", "out"])
        eq(len(phone.lines("evidence", "list", "--case", "Moisture 2026")), 1)
        eq(phone.run("evidence", "verify", "--case", "nothing").returncode, 2)
        assert "takes a name" in phone.run("evidence", "a.jpg", "--case", "//").stderr


@feature(137)
def evidence_copy():
    with Phone() as phone:
        logged(phone, "a.jpg")
        kept = phone.path("Evidence/general/files/0001-a.jpg")
        with open(kept, "rb") as f, open(phone.path("a.jpg"), "rb") as g:
            eq(f.read(), g.read())
        eq(os.stat(kept).st_mode & 0o222, 0)
        os.remove(phone.path("a.jpg"))                                        # the original isn't needed any more
        eq(phone.run("evidence", "verify").returncode, 0)


@feature(138)
def evidence_taken():
    with Phone() as phone:
        logged(phone, "a.jpg")
        phone.draw("s.png", GREETING)
        phone.lines("evidence", "s.png")
        with open(log_path(phone)) as f:
            eq([json.loads(x)["taken"] for x in f], ["2026-12-20 14:05:06", None])


@feature(139)
def evidence_verify():
    with Phone() as phone:
        logged(phone, "a.jpg", "b.jpg")
        eq(phone.lines("evidence", "verify"), ['2 entries in "general": every kept copy and every entry is as it was logged.'])
        kept = phone.path("Evidence/general/files/0002-b.jpg")
        os.chmod(kept, 0o644)
        with open(kept, "r+b") as f:                                          # one byte
            f.seek(500)
            byte = f.read(1)
            f.seek(500)
            f.write(bytes([byte[0] ^ 1]))
        r = phone.run("evidence", "verify")
        eq((r.returncode, r.stdout), (1, "WRONG  #2: the kept copy was changed (0002-b.jpg)\n"))
        os.remove(kept)
        eq(phone.run("evidence", "verify").stdout, "WRONG  #2: the kept copy is gone (0002-b.jpg)\n")


@feature(140)
def evidence_chain():
    with Phone() as phone:
        logged(phone, "a.jpg", "b.jpg", "c.jpg")
        with open(log_path(phone)) as f:
            log = f.read().splitlines()

        def with_log(lines):
            with open(log_path(phone), "w") as f:
                f.write("\n".join(lines) + "\n")
            return phone.run("evidence", "verify")
        r = with_log([log[0].replace('"note": ""', '"note": "added later"')] + log[1:])
        assert r.returncode == 1 and "#1: what the log says about it was changed" in r.stdout, r.stdout
        entry = json.loads(log[0])                                            # changed, and its own fingerprint made to fit
        entry["note"] = "added later"
        module = runpy.run_path(TOOL, run_name="x")
        entry["entry"] = module["entry_hash"](entry)
        r = with_log([json.dumps(entry)] + log[1:])
        assert r.returncode == 1 and "#2 doesn't follow the entry before it" in r.stdout, r.stdout
        r = with_log([log[0], log[2]])
        assert r.returncode == 1 and "#3 stands at place 2" in r.stdout, r.stdout
        r = with_log([log[0], "{broken", log[2]])
        assert r.returncode == 1 and "line 2 of the log is damaged" in r.stdout, r.stdout
        eq(phone.run("evidence", "a.jpg").returncode, 2)                       # and nothing is added to a damaged log
        eq(with_log(log).returncode, 0)


@feature(141)
def evidence_seal():
    with Phone() as phone:
        logged(phone, "a.jpg", "b.jpg")
        with open(log_path(phone)) as f:
            last = json.loads(f.read().splitlines()[-1])
        eq(phone.lines("evidence", "seal")[0], "2-" + last["entry"])
        eq(phone.run("evidence", "seal", "--case", "none").returncode, 2)


@feature(142)
def evidence_against_a_seal():
    with Phone() as phone:
        logged(phone, "a.jpg", "b.jpg")
        seal = phone.lines("evidence", "seal")[0]
        logged(phone, "c.jpg")
        eq(phone.lines("evidence", "verify", seal)[0], "The seal fits: the first 2 entries are as they were when it was made.")
        with open(log_path(phone)) as f:
            first = f.readline()
        with open(log_path(phone), "w") as f:                                  # the end cut off: only the seal shows it
            f.write(first)
        eq(phone.run("evidence", "verify").returncode, 0)
        r = phone.run("evidence", "verify", seal)
        assert r.returncode == 1 and "isn't the one that seal was made from" in r.stdout
        eq(phone.run("evidence", "verify", "5-xyz").returncode, 2)


@feature(143)
def evidence_list():
    with Phone() as phone:
        logged(phone, "a.jpg", "b.jpg", options=("--note", "Sink"))
        out = phone.lines("evidence", "list")
        assert len(out) == 2 and re.fullmatch(r"#1  \d{4}-\d\d-\d\d \d\d:\d\d  a\.jpg  Sink", out[0]), out
        eq(phone.run("evidence", "list", "--case", "none").returncode, 1)


@feature(144)
def evidence_find():
    with Phone() as phone:
        logged(phone, "a.jpg", options=("--note", "Kitchen"))
        phone.draw("s.png", ["Rent is late again"])
        phone.lines("evidence", "s.png")
        assert phone.lines("evidence", "find", "rent")[1] == "    Rent is late again" and phone.lines("evidence", "find", "kitchen")[0].startswith("#1")
        eq((phone.run("evidence", "find", "zebra").returncode, phone.run("evidence", "find").returncode), (1, 2))


@feature(145)
def evidence_page():
    with Phone() as phone:
        logged(phone, "a.jpg", "b.jpg", options=("--note", "Sink <now>"))
        os.chmod(phone.path("Evidence/general/files/0002-b.jpg"), 0o644)
        with open(phone.path("Evidence/general/files/0002-b.jpg"), "ab") as f:
            f.write(b"x")
        out = phone.lines("evidence", "export")
        name = out[0].replace("Saved: Documents/", "")
        assert re.fullmatch(r"general-log-\d{4}-\d\d-\d\d\.html", name), out
        page = open(phone.path(name), encoding="utf-8").read()
        for want in ("Sink &lt;now&gt;", "Leak under the sink", "2026-12-20 14:05:06", "the same as when it was logged", "CHANGED OR MISSING", "does not show who took the picture"):
            assert want in page, want
        eq(page.count("data:image/jpeg;base64,"), 1)                           # the changed one's picture isn't shown as if it were good
        assert b"iPhone 17" not in base64.b64decode(re.search(r"base64,([^\"]+)", page).group(1))
        try:
            import html5lib
        except ImportError:
            return
        html5lib.HTMLParser(strict=True).parse(page)


@feature(146)
def evidence_sheet():
    with Phone() as phone:
        logged(phone, "a.jpg", "b.jpg")
        eq(phone.lines("evidence", "export", "--xlsx", "log"), ["Saved: Documents/log.xlsx"])
        sheet = workbook(phone, "log.xlsx")
        if sheet:
            eq([c.value for c in sheet[1]], ["number", "logged", "taken", "file", "note", "sha256", "text"])
            eq((sheet["A3"].value, sheet["D3"].value, len(sheet["F3"].value)), (2, "b.jpg", 64))
        eq(len(list(csv.reader(io.StringIO("\n".join(phone.lines("evidence", "export", "--csv")))))), 3)
        eq([e["number"] for e in json.loads("\n".join(phone.lines("evidence", "export", "--json")))], [1, 2])


@feature(147)
def evidence_checksums():
    with Phone() as phone:
        logged(phone, "a.jpg", "b.jpg")
        name = phone.lines("evidence", "export", "--checksums")[0].replace("Saved: Documents/", "")
        if shutil.which("sha256sum"):                                         # a tool that isn't ours
            r = subprocess.run(["sha256sum", "-c", phone.path(name)], cwd=phone.path("Evidence/general/files"), capture_output=True, text=True)
            eq((r.returncode, r.stdout), (0, "0001-a.jpg: OK\n0002-b.jpg: OK\n"))


@feature(148)
def timeline():
    with Phone() as phone:
        phone.write("b.txt", ["Moved out 12/21/2026 5:30 PM", "nothing here"])
        phone.write("a.txt", ["Leak reported on Nov 3, 2026", "Call on Dec 5", "Fixed 12/21/2026 8:00 AM", "Fixed 12/21/2026 8:00 AM"])
        eq(phone.lines("timeline", "a.txt", "b.txt"), ["2026-11-03  Leak reported on Nov 3, 2026  [a.txt]", "2026-12-21 08:00  Fixed 12/21/2026 8:00 AM  [a.txt]",
                                                      "2026-12-21 17:30  Moved out 12/21/2026 5:30 PM  [b.txt]", "     12-05  Call on Dec 5  [a.txt]"])
        eq(json.loads("\n".join(phone.lines("timeline", "b.txt", "--json")))[0]["date"], "2026-12-21")
        phone.write("c.txt", ["none"])
        eq(phone.run("timeline", "c.txt").returncode, 1)


# --------------------------------------------------------------- 149 to 159: handing it over

def opened(phone):
    return phone.seen("opened").splitlines()


@feature(149)
def translate():
    with Phone() as phone:
        phone.write("in.txt", ["Where is the caf\u00e9?", "50% off & more"])
        eq(phone.lines("in.txt", "--translate", "es"), ["Opening Google Translate. The text goes to Google."])
        url = urllib.parse.urlsplit(opened(phone)[0])
        eq((url.netloc, dict(urllib.parse.parse_qsl(url.query))), ("translate.google.com", {"sl": "auto", "tl": "es", "op": "translate", "text": "Where is the caf\u00e9?\n50% off & more"}))
        assert not re.search(r"[\s\"'`$;<>|+]", opened(phone)[0])
        phone.write("long.txt", ["word " * 2000])
        assert "first 4500 characters" in phone.run("long.txt", "--translate", "fr").stderr
        eq((phone.run("in.txt", "--translate", "es&x=1").returncode, len(opened(phone))), (2, 2))
        phone.write("private.txt", ["Call 225-555-0142"])
        phone.lines("private.txt", "--redact", "--translate", "es")
        assert "0142" not in opened(phone)[-1]


@feature(150)
def which_language():
    said = {"English": "Please call the office if you have any questions about the bill", "Spanish": "Por favor llame a la oficina si tiene preguntas sobre la factura que no est\u00e1 clara",
            "French": "Merci de payer la facture dans les trente jours et de nous envoyer votre num\u00e9ro", "German": "Bitte zahlen Sie die Rechnung und schicken Sie es an das B\u00fcro mit dem Namen",
            "Italian": "Si prega di pagare la bolletta che non \u00e8 stata pagata per il mese e di inviare una copia", "Portuguese": "Por favor pague a conta do m\u00eas e n\u00e3o esque\u00e7a de enviar uma c\u00f3pia para o escrit\u00f3rio",
            "Vietnamese": "Xin vui l\u00f2ng thanh to\u00e1n h\u00f3a \u0111\u01a1n c\u1ee7a b\u1ea1n trong th\u00e1ng n\u00e0y v\u00e0 kh\u00f4ng \u0111\u01b0\u1ee3c tr\u1ec5", "Chinese": "\u8bf7\u5728\u672c\u6708\u652f\u4ed8\u8d26\u5355",
            "Japanese": "\u4eca\u6708\u306e\u8acb\u6c42\u66f8\u3092\u304a\u652f\u6255\u3044\u304f\u3060\u3055\u3044", "Arabic": "\u064a\u0631\u062c\u0649 \u062f\u0641\u0639 \u0627\u0644\u0641\u0627\u062a\u0648\u0631\u0629"}
    eq({k: text_only("--language", lines=[v]) for k, v in said.items()}, {k: [k] for k in said})
    with Phone() as phone:
        phone.write("in.txt", ["Xqz 4417"])
        eq(phone.run("in.txt", "--language").returncode, 1)


@feature(151)
def to_a_shortcut():
    with Phone() as phone:
        phone.write("in.txt", ["Milk & eggs", "2"])
        phone.lines("in.txt", "--shortcut", "Add to list")
        url = urllib.parse.urlsplit(opened(phone)[0])
        eq((url.scheme, url.netloc, dict(urllib.parse.parse_qsl(url.query))), ("shortcuts", "run-shortcut", {"name": "Add to list", "input": "text", "text": "Milk & eggs\n2"}))
        assert "+" not in opened(phone)[0]                                     # Shortcuts would show a plus as a plus


@feature(152)
def open_the_link():
    with Phone() as phone:
        phone.write("in.txt", ["See example.org/help?x=1 or www.example.com"])
        eq(phone.lines("in.txt", "--open"), ["There are 2; this is number 1 (--nth 2 takes the second).", "Opening https://example.org/help?x=1"])
        phone.lines("in.txt", "--open", "--nth", "2")
        eq(opened(phone), ["https://example.org/help?x=1", "https://www.example.com"])
        eq(phone.run("in.txt", "--open", "--nth", "3").returncode, 2)
        phone.write("none.txt", ["nothing"])
        assert "No web address was found." in phone.run("none.txt", "--open").stderr and len(opened(phone)) == 2


@feature(153)
def open_the_map():
    with Phone() as phone:
        phone.write("in.txt", ["Meet at 1200 Main Street", "Baton Rouge, LA 70802"])
        phone.lines("in.txt", "--map")
        eq(opened(phone), ["https://maps.apple.com/?q=1200%20Main%20Street%2C%20Baton%20Rouge%2C%20LA%2070802"])


@feature(154)
def call():
    with Phone() as phone:
        phone.write("in.txt", ["Call (225) 555-0142", "or +44 20 7946 0958"])
        phone.lines("in.txt", "--call")
        phone.lines("in.txt", "--call", "--nth", "2")
        eq(opened(phone), ["tel:+12255550142", "tel:+442079460958"])


@feature(155)
def new_text_message():
    with Phone() as phone:
        phone.write("in.txt", ["225.555.0142"])
        eq(phone.lines("in.txt", "--sms"), ["A new message to (225) 555-0142: the iPhone asks before anything is sent or dialed."])
        eq(opened(phone), ["sms:+12255550142"])


@feature(156)
def new_mail():
    with Phone() as phone:
        phone.write("in.txt", ["Write to Help+Desk@Example.com"])
        phone.lines("in.txt", "--mail")
        eq(opened(phone), ["mailto:help%2Bdesk@example.com"])


@feature(157)
def calendar():
    import datetime
    today = datetime.date.today()
    soon, later = today + datetime.timedelta(days=9), today + datetime.timedelta(days=40)
    with Phone() as phone:
        phone.write("in.txt", ["Dentist, Dr. Moss; bring card: %s at 2:30 PM" % soon.strftime("%m/%d/%Y"), "Rent is due", later.strftime("%B %d").replace(" 0", " "), "Moved in 01/02/2020",
                               "A very long line about the hearing that goes on and on past what one line of a calendar file may hold \u00e9\u00e9 " + later.isoformat()])
        out = phone.lines("in.txt", "--calendar")
        eq(out[0], "%s 14:30  Dentist, Dr. Moss; bring card: %s at 2:30 PM" % (soon, soon.strftime("%m/%d/%Y")))
        with open(phone.path("dates.ics"), "rb") as f:
            raw = f.read()
        assert all(len(x) <= 75 for x in raw.split(b"\r\n")) and raw.count(b"\n") == raw.count(b"\r\n"), raw
        body = raw.decode().replace("\r\n ", "")
        eq((body.count("BEGIN:VEVENT"), body.count("END:VEVENT"), body.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:"), body.endswith("END:VCALENDAR\r\n")), (2, 2, True, True))
        for want in ("DTSTART:%sT143000\r\nDTEND:%sT153000" % ((soon.strftime("%Y%m%d"),) * 2), "DTSTART;VALUE=DATE:" + later.strftime("%Y%m%d"), "SUMMARY:Dentist\\, Dr. Moss\\; bring card",
                     "SUMMARY:Rent is due ("):
            assert want in body, (want, body)
        phone.write("old.txt", ["Moved in 01/02/2020"])
        eq(phone.run("old.txt", "--calendar").returncode, 1)


@feature(158)
def pick():
    with Phone() as phone:
        phone.draw("Photos/%s/1-0-IMG_0012.png" % ("b" * 64), ["Second photo"])
        phone.draw("Photos/%s/1-0-IMG_0003.png" % ("a" * 64), ["First photo"])
        phone.write("Photos/%s/9-1-IMG_0003.MOV" % ("a" * 64), ["not a picture"])
        eq(phone.lines("pick"), ["== IMG_0003.png ==", "First photo", "", "== IMG_0012.png ==", "Second photo"])
        eq(phone.seen("photos"), "--select\n")
        r = phone.run("pick", PHOTOS="photos: --select requires limited Photos access. Choose limited access in Settings.")
        assert r.returncode == 2 and "needs Limited Access to Photos: Settings, Apps, a-Shell, Photos, Limited Access" in r.stderr, r.stderr
    with Phone(without=("photos",)) as phone:
        assert "has no photos command yet" in phone.run("pick").stderr


@feature(159)
def one_tap_shortcut():
    with Phone() as phone:
        out = phone.lines("shortcut")
        for want in ("Get Latest Screenshots", "Put File", "Execute Command", "ictrl-ocr last --copy --once", "Open the app to execute the commands?"):
            assert any(want in x for x in out), want
        eq((phone.seen("clipboard"), opened(phone), max(len(x) for x in out) <= 80), ("ictrl-ocr last --copy --once", [], True))
        phone.lines("shortcut", "--open")
        eq(opened(phone), ["shortcuts://create-shortcut"])
        # And what that Shortcut does, step by step: "Put File" leaves a copy in a-Shell's own Shortcuts folder.
        group = os.path.join(phone.home, "group")
        os.makedirs(group)
        phone.draw("newer.png", ["In Documents"])
        phone.draw("shot.png", ["From the Shortcut"])
        shutil.move(phone.path("shot.png"), group + "/IMG_9.PNG")
        aged(phone, "newer.png", 0.5)
        os.utime(group + "/IMG_9.PNG", (1e9, 1e9))                             # the copy keeps the picture's own date
        eq(phone.lines("last", "--copy", "--once", SHORTCUTS=group), ["Copied: 1 line."])
        eq((phone.seen("clipboard"), os.listdir(group)), ("From the Shortcut\n", []))
        eq(phone.lines("last", "--once", SHORTCUTS=group), ["In Documents"])   # --once never deletes anything else
        assert os.path.isfile(phone.path("newer.png"))


# --------------------------------------------------------------- 160 to 166: reading it right

@feature(160)
def doubt():
    with Phone() as phone:
        phone.draw("a.png", GREETING)
        eq(phone.lines("a.png", "--doubt"), GREETING)
        module = runpy.run_path(TOOL, run_name="x")
        eq(module["doubted"](["Pay $900 by Friday", "to Ann"], ["Pay $960 by Friday", "to Ann"]), {(0, 1)})
        eq(module["doubted"](["one two", "three"], ["one", "two three"]), set())             # where the lines break doesn't matter
        eq(phone.lines("a.png", "--doubt", "--again", ENGINE_SLIPS="noon=moon"), ["The library closes at noon[?]", "Bring your card on Monday"])


@feature(161)
def sure():
    with Phone() as phone:
        phone.draw("a.png", GREETING)
        eq(phone.lines("a.png", "--sure"), GREETING)
        eq(phone.lines("a.png", "--sure", "--again", ENGINE_SLIPS="noon=moon"), ["Bring your card on Monday"])


@feature(162)
def learn():
    with Phone() as phone:
        eq(phone.lines("learn", "Hehert", "Hebert"), ['From now on "Hehert" is given as "Hebert".'])
        phone.write("in.txt", ["Hehert v. Hehert", "Heherts"])
        eq(phone.lines("in.txt"), ["Hebert v. Hebert", "Heherts"])
        eq(phone.lines("in.txt", "--raw"), ["Hehert v. Hehert", "Heherts"])
        phone.lines("learn", "a.b", r"\1 x")                                  # as typed, not as a pattern
        phone.write("in.txt", ["a.b axb"])
        eq(phone.lines("in.txt"), [r"\1 x axb"])
        eq((phone.run("learn", "one").returncode, phone.run("learn", "x", "x").returncode), (2, 2))


@feature(163)
def what_was_learned():
    with Phone() as phone:
        eq(phone.run("learned").returncode, 1)
        phone.lines("learn", "Hehert", "Hebert")
        phone.lines("learn", "Bat0n Rouge", "Baton Rouge")
        eq(phone.lines("learned"), ["Bat0n Rouge -> Baton Rouge", "Hehert -> Hebert"])
        phone.lines("unlearn", "Bat0n", "Rouge")
        eq(phone.lines("learned"), ["Hehert -> Hebert"])
        eq(phone.run("unlearn", "zebra").returncode, 2)
        for junk in ("", "[]", '{"a": 1, "": "x"}'):
            with open(phone.path("ictrl-ocr/learned.json"), "w") as f:
                f.write(junk)
            eq(phone.run("learned").returncode, 1)


@feature(164)
def names_from():
    with Phone() as phone:
        phone.write("names.txt", ["Jessica Hebert", "Thibodeaux", "Ann Li"])
        phone.write("in.txt", ["Jessica Hebcrt called", "Th1bodeaux and Thibodeaux", "Hebert, Annie and Lisa", "the herbert file 1200"])
        eq(phone.lines("in.txt", "--names-from", "names.txt"), ["Jessica Hebert called", "Thibodeaux and Thibodeaux", "Hebert, Annie and Lisa", "the herbert file 1200"])
        phone.write("all.vcf", ["BEGIN:VCARD", "FN;CHARSET=UTF-8:Marie Thibodeaux", "TEL:5", "END:VCARD"])
        eq(phone.lines("in.txt", "--names-from", "all.vcf")[1], "Thibodeaux and Thibodeaux")
        eq(phone.run("in.txt", "--names-from", "gone.txt").returncode, 2)


@feature(165)
def no_caps():
    eq(text_only("--no-caps", lines=["YOUR BENEFITS WILL CHANGE. CALL ME IF I MISSED IT.", "FINAL NOTICE A10442B", "Ordinary Words Stay", "USA", "W-2 FORM ENCLOSED TODAY"]),
       ["Your benefits will change. Call me if I missed it.", "Final notice A10442B", "Ordinary Words Stay", "USA", "W-2 form enclosed today"])


@feature(166)
def sensitive():
    out = text_only("--sensitive", lines=["SSN 123-45-6789", "Card 4111 1111 1111 1111", "Password: hunter2", "Your code is 482913", "225-555-0142 or 225-555-0143", "ann@example.com",
                                          "DOB: 1/2/1980", "Account 0012 3456 7890", "1200 Main Street"])
    eq(out, ["1 Social Security number", "1 card number", "1 password", "1 sign-in code", "1 account number", "1 date of birth", "2 phone numbers", "1 e-mail address", "1 street address"])
    assert not re.search(r"\d{3}|hunter", "\n".join(out))                      # it says what, never which
    with Phone() as phone:
        phone.write("in.txt", ["Nothing to see"])
        eq(phone.run("in.txt", "--sensitive").returncode, 1)


# --------------------------------------------------------------- 167 to 183: more to find

@feature(167)
def percents():
    eq(text_only("--percents", lines=["Save 20% now", "up 3.5 percent", "APR 24.99%", "-2% change", "100 people", "percent"]), ["20%", "3.5%", "24.99%", "-2%"])


@feature(168)
def measures():
    eq(text_only("--measures", lines=["Net wt 12 oz (340 g)", "2 1/2 cups, 1.5 lbs", "10 ft x 12 ft", "5 in stock", "take 81 mg", "1,200 sq ft", "$5 lb", "drive 4 miles"]),
       ["12 oz", "340 g", "1.5 lb", "10 ft", "12 ft", "81 mg", "1200 sq ft", "4 mi"])


@feature(169)
def serials():
    eq(text_only("--serials", lines=["Serial No: C02XK1ZJH", "Model: MU2F3LL/A", "IMEI 49 015420 323751 8", "IMEI 490154203237519", "P/N 661-15746", "Model year", "S/N: 7F-2291-A"]),
       ["serial C02XK1ZJH", "model MU2F3LL/A", "imei 490154203237518", "part 661-15746", "serial 7F-2291-A"])


@feature(170)
def flights():
    eq(text_only("--flights", lines=["Flight DL 1482", "Gate B12", "then AA204 to MSY", "Boarding 9:41"]), ["DL 1482", "AA 204"])
    with Phone() as phone:
        phone.write("in.txt", ["Batteries AA 24 pack", "AS 400"])
        eq(phone.run("in.txt", "--flights").returncode, 1)


@feature(171)
def wifi():
    eq(text_only("--wifi", lines=["Welcome!", "WiFi name: Lake House", "Password: heron-2026!"]), ["Lake House / heron-2026!"])
    eq(text_only("--wifi", lines=["Network: Guest5G  Password: abc123"]), ["Guest5G / abc123"])
    eq(text_only("--wifi", lines=["SSID = cafe", "", "Your password is latte1"]), ["cafe / latte1"])
    with Phone() as phone:
        phone.write("in.txt", ["Password: x1y2"])                              # a password with no network isn't Wi-Fi's
        eq(phone.run("in.txt", "--wifi").returncode, 1)


@feature(172)
def people():
    eq(text_only("--people", lines=["Dear Ann Example,", "Dr. Luis de la Cruz will see you", "Judge Moss presiding", "From: Mary O'Neil", "To whom it may concern", "Dear Customer,", "from the store", "Cashier: Dana"]),
       ["Ann Example", "Dr. Luis de la Cruz", "Judge Moss", "Mary O'Neil", "Dana"])


@feature(173)
def companies():
    eq(text_only("--companies", lines=["Paid to Gulf Coast Plumbing LLC", "Acme, Inc. sent this", "Louisiana Department of Health", "Regions Bank", "the company said", "Bank of America"]),
       ["Gulf Coast Plumbing LLC", "Acme, Inc", "Department of Health", "Regions Bank", "Bank of America"])


@feature(174)
def headings():
    eq(text_only("--headings", lines=["Your Rights", "You may ask for a hearing within thirty days of this letter.", "HOW TO APPEAL", "Write to us at the address below, or call the office.", "Call 225-555-0142", "ok then"]),
       ["Your Rights", "HOW TO APPEAL"])


@feature(175)
def deadlines():
    eq(text_only("--deadlines", lines=["Statement date 12/01/2026", "Payment due 12/28/2026", "Reply no later than January 5, 2027", "Expires: 03/2027", "Respond by", "2027-02-01", "Born 1/2/1980", "Offer valid until 1/15/27"]),
       ["2026-12-28", "2027-01-05", "2027-02-01", "2027-01-15"])


@feature(176)
def laws():
    eq(text_only("--laws", lines=["See La. R.S. 9:335(A)(2)(b) and La. C.C. art. 134.", "42 U.S.C. \u00a7 1983; 45 CFR 164.524(a)", "Troxel v. Granville, 530 U.S. 57 (2000)", "Evans v. Lungrin, 708 So. 2d 731", "La. C.C.P. art. 2592", "Room 42 USC campus"]),
       ["La. R.S. 9:335(A)(2)(b)", "La. C.C. art. 134", "42 U.S.C. \u00a7 1983", "45 CFR 164.524(a)", "530 U.S. 57", "708 So. 2d 731", "La. C.C.P. art. 2592"])


@feature(177)
def hours():
    eq(text_only("--hours", lines=["Mon-Fri 9 AM - 5 PM", "Saturday: 10:00-2:00", "Sunday Closed", "Daily 8am to 9pm", "Mon 5 - 6 people", "Tuesday was fine"]),
       ["Mon-Fri: 9 AM - 5 PM", "Saturday: 10:00-2:00", "Sunday: Closed", "Daily: 8am to 9pm"])


@feature(178)
def isbns():
    eq(text_only("--isbns", lines=["ISBN 978-0-306-40615-7", "ISBN-10: 0-306-40615-2", "9780306406158", "ISBN 0306406153", "ISBN: 080442957X"]), ["9780306406157", "0306406152", "080442957X"])


@feature(179)
def barcodes():
    eq(text_only("--barcodes", lines=["0 36000 29145 2", "4006381333931", "036000291453", "9780306406157", "000000000000", "Tel 225 555 0142 12"]), ["UPC 036000291452", "EAN 4006381333931"])


@feature(180)
def ips():
    eq(text_only("--ips", lines=["Router 192.168.1.1", "300.1.1.1", "MAC a4:83:e7:0b:11:2f", "version 1.2.3.4", "8.8.8.8:53", "1.2.3.4.5"]), ["192.168.1.1", "MAC A4:83:E7:0B:11:2F", "8.8.8.8"])


@feature(181)
def questions():
    eq(text_only("--questions", lines=["Thank you for calling. Did you get the", "form we sent? Reply soon.", "What day works?", "?!", "No question here."]), ["Did you get the form we sent?", "What day works?"])


@feature(182)
def top_words():
    eq(text_only("--top-words", "2", lines=["The rent is late. Rent was late twice", "and the roof leaks: rent"]), ["3 rent", "2 late"])


@feature(183)
def short():
    lines = ["The apartment has a leak in the kitchen ceiling. We like the color of the walls.", "The leak in the ceiling was reported on 11/03/2026 and again on 12/01/2026.",
             "Birds sing outside. The landlord has not repaired the leak in the kitchen."]
    eq(text_only("--short", "3", "--one-line", lines=lines),
       ["The apartment has a leak in the kitchen ceiling. The leak in the ceiling was reported on 11/03/2026 and again on 12/01/2026. The landlord has not repaired the leak in the kitchen."])
    eq(text_only("--short", "3", lines=["Just one sentence here."]), ["Just one sentence here."])


# --------------------------------------------------------------- 184 to 192: what was read before

def library(phone):
    phone.draw("one.png", ["The rent is due", "on Friday"])
    phone.draw("two.png", ["Water is included", "in the rent"])
    phone.draw("three.png", ["The water was off"])
    phone.lines("one.png")
    phone.lines("two.png")
    phone.lines("three.png")


def names_in(out):
    return [x[12:] for x in out if not x.startswith(" ")]


@feature(184)
def search_words():
    with Phone() as phone:
        library(phone)
        eq(names_in(phone.lines("search", "rent", "water", "--all-words")), ["two.png"])
        eq(names_in(phone.lines("search", "friday", "water", "--any-word")), ["three.png", "two.png", "one.png"])
        eq(phone.run("search", "rent", "water").returncode, 1)                 # without either: the words together


def older(phone, days, name):
    path = phone.path("ictrl-ocr/readings.json")
    with open(path, encoding="utf-8") as f:
        kept = json.load(f)
    for r in kept:
        if r["file"] == name:
            r["when"] -= days * 86400
    with open(path, "w", encoding="utf-8") as f:
        json.dump(kept, f)


@feature(185)
def search_since():
    with Phone() as phone:
        library(phone)
        older(phone, 10, "one.png")
        eq(names_in(phone.lines("search", "rent", "--since", "7d")), ["two.png"])
        eq(names_in(phone.lines("search", "rent", "--since", "20d")), ["two.png", "one.png"])


@feature(186)
def search_as_data():
    with Phone() as phone:
        library(phone)
        got = json.loads("\n".join(phone.lines("search", "rent", "--json")))
        eq([(r["file"], r["line"], r["text"]) for r in got], [("two.png", 2, "in the rent"), ("one.png", 1, "The rent is due")])
        eq(phone.lines("search", "rent", "--csv")[0], "date,file,line,text")
        eq(phone.lines("search", "rent", "--xlsx", "found"), ["Saved: Documents/found.xlsx"])


@feature(187)
def recent():
    with Phone() as phone:
        eq(phone.run("recent").returncode, 1)
        library(phone)
        out = phone.lines("recent")
        assert len(out) == 3 and re.fullmatch(r"1  \d{4}-\d\d-\d\d \d\d:\d\d  three\.png: The water was off", out[0]), out
        eq(len(phone.lines("recent", "2")), 2)


@feature(188)
def show_again():
    with Phone() as phone:
        library(phone)
        before = phone.asked()
        eq(phone.lines("show", "3"), ["The rent is due", "on Friday"])
        eq(phone.lines("show", "2", "--find", "water"), ["Water is included"])
        chat(phone, "c.png", TALK[:3])
        phone.lines("c.png", "--chat")
        eq(phone.lines("show", "1", "--chat", "--only", "me"), ["Me: Yes, what did you have in mind"])
        assert phone.run("show", "9").returncode == 2 and before == 3


@feature(189)
def only_new():
    with Phone() as phone:
        library(phone)
        phone.draw("four.png", ["Something new"])
        eq(phone.lines("one.png", "two.png", "four.png", "--new"), ["Something new"])
        r = phone.run("one.png", "four.png", "--new")
        eq((r.returncode, r.stdout), (1, "Nothing new: all of these were read before.\n"))


@feature(190)
def the_same_picture():
    with Phone() as phone:
        phone.draw("a.png", GREETING + ["Third line"])
        im = Image.open(phone.path("a.png"))
        im.resize((im.width // 2, im.height // 2)).convert("RGB").save(phone.path("b.jpg"), quality=60)
        phone.draw("c.png", ["The library opens at nine", "Leave your card at home", "Third line"])
        eq(phone.lines("same", "a.png", "b.jpg", "c.png"), ["The same picture: a.png, b.jpg"])
        chat(phone, "x.png", TALK)
        chat(phone, "y.png", TALK[:-1])
        r = phone.run("same", "x.png", "y.png")
        eq((r.returncode, r.stdout), (1, "No two of these 2 look the same.\n"))


@feature(191)
def sort_into_folders():
    with Phone() as phone:
        paper(phone)
        phone.draw("r/bill.png", ["Entergy", "Amount due $120.00", "Due date 12/28/2026"])
        phone.draw("r/letter.png", ["Dear Ann,", "We got your letter.", "Sincerely, Bob"])
        phone.draw("r/trip.png", ["Boarding pass", "Flight DL 1482", "Seat 14C"])
        phone.draw("r/x.png", ["Some other words are here"])
        want = {"market.png": "Receipts", "gas.png": "Receipts", "supper.png": "Receipts", "bill.png": "Bills", "letter.png": "Letters", "trip.png": "Tickets", "x.png": "Other"}
        out = phone.lines("sort", "r")
        eq(dict(x.split(" -> ") for x in out[:-1]), {k: "%s/%s" % (v, k) for k, v in want.items()})
        eq((out[-1], sorted(os.listdir(phone.path("r")))), ("Nothing is moved yet. To do it, add --yes", sorted(want)))
        phone.lines("sort", "r", "--yes")
        assert all(os.path.isfile(phone.path("r/%s/%s" % (v, k))) for k, v in want.items())


@feature(192)
def tags():
    with Phone() as phone:
        phone.draw("a.png", GREETING)
        phone.draw("b.png", ["The rent is due"])
        phone.lines("a.png", "--tag", "town")
        phone.lines("b.png")
        phone.lines("b.png", "--tag", "home")                                  # also on a reading that is there already
        phone.lines("b.png", "--tag", "2026")
        eq(phone.asked(), 2)
        eq(phone.lines("search", "--tag", "home")[1], "  1: The rent is due")
        eq(names_in(phone.lines("search", "--tag", "2026")), ["b.png"])
        eq((phone.run("search", "library", "--tag", "home").returncode, phone.run("a.png", "--tag", "x", "--private").returncode), (1, 2))


# --------------------------------------------------------------- 193 to 200: what comes out, and the tool itself

@feature(193)
def word_document():
    with Phone() as phone:
        phone.write("a.txt", ["Milk & <eggs>", "Caf\u00e9"])
        phone.write("b.txt", ["Second"])
        eq(phone.lines("a.txt", "b.txt", "--docx", "notes"), ["Saved: Documents/notes.docx"])
        try:
            import docx
        except ImportError:
            return
        eq([p.text for p in docx.Document(phone.path("notes.docx")).paragraphs], ["a.txt", "Milk & <eggs>", "Caf\u00e9", "b.txt", "Second"])


@feature(194)
def a_file_each():
    with Phone() as phone:
        phone.draw("one.png", ["First words"])
        phone.draw("two.png", ["Second words"])
        eq(phone.lines("one.png", "two.png", "--split"), ["Saved: Documents/one.txt", "Saved: Documents/two.txt"])
        eq(open(phone.path("two.txt")).read(), "Second words\n")
        eq(phone.lines("one.png", "--split"), ["Saved: Documents/one-2.txt"])


@feature(195)
def large_print():
    with Phone() as phone:
        phone.write("in.txt", ["Words"])
        out = "\n".join(phone.lines("in.txt", "--large"))
        assert "font:32px/1.5" in out and "<p>Words</p>" in out, out


@feature(196)
def how_it_is_said():
    with Phone() as phone:
        phone.write("in.txt", ["Read this"])
        phone.lines("in.txt", "--say", "--rate", "40", "--voice", "Samantha")
        eq((phone.seen("said").split()[:5], phone.seen("spoken")), (["-r", "0.40", "-v", "Samantha", "-f"], "Read this"))


@feature(197)
def first_few():
    with Phone() as phone:
        phone.write("in.txt", ["a 1.00", "b 2.00", "c 3.00", "d"])
        eq(phone.lines("in.txt", "--first", "2"), ["a 1.00", "b 2.00"])
        eq(phone.lines("in.txt", "--first", "1", "--find", "c"), ["c 3.00"])
        eq(phone.lines("in.txt", "--first", "2", "--amounts"), ["$1.00", "$2.00"])


def installed(phone):
    """The tool where the installer puts it: `update` and `uninstall` change the file they run from."""
    os.makedirs(phone.path("bin"), exist_ok=True)
    return shutil.copy(TOOL, phone.path("bin/ictrl-ocr"))


@feature(198)
def proves_itself():
    with Phone() as phone:
        out = phone.lines("test")
        eq(out[:2], ["Text recognition: works", "Cleaning up pictures: works"])
        assert out[2].startswith("ictrl-ocr ") and "is ready" in out[2] and not os.path.exists(phone.path("ictrl-ocr"))
        r = phone.run("test", ENGINE_SLIPS="works=wonks")
        assert r.returncode == 2 and "reading doesn't work yet" in r.stdout, r.stdout
    with Phone(without=("ocr",)) as phone:
        r = phone.run("test")
        assert r.returncode == 2 and "update it in the App Store" in r.stderr


@feature(199)
def updates_itself():
    with Phone() as phone:
        here = installed(phone)
        with open(TOOL, "rb") as f:
            now = f.read()
        web = HTTPServer(("127.0.0.1", 0), Web)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d" % web.server_port

        def up(body):
            Web.pages["/ictrl_ocr.py"] = ("text/plain", body)
            return subprocess.run([sys.executable, here, "update"], env=phone.env(ICTRL_RAW=base), capture_output=True, text=True, timeout=60)
        try:
            assert "is the newest" in up(now).stdout
            version = re.search(rb'^VERSION = "([\d.]+)"', now, re.M).group(1)
            for bad in (now[:len(now) // 2], now[:now.index(b"\n\n\nWITH_WORK")], b"<html>not found</html>", b"", now.replace(b'VERSION = "%s"' % version, b'VERSION = "0.9"'), b"print('no version')\n"):
                r = up(bad)
                eq((r.returncode, "Nothing was changed" in r.stderr, open(here, "rb").read() == now), (2, True, True))
            new = now.replace(b'VERSION = "%s"' % version, b'VERSION = "99.1"')
            r = up(new)
            eq((r.returncode, "-> 99.1" in r.stdout, open(here, "rb").read() == new, os.access(here, os.X_OK), os.listdir(phone.path("bin"))), (0, True, True, True, ["ictrl-ocr"]))
        finally:
            Web.pages.pop("/ictrl_ocr.py", None)
            web.shutdown()
            web.server_close()
        r = subprocess.run([sys.executable, here, "update"], env=phone.env(ICTRL_RAW="http://example.com/x"), capture_output=True, text=True, timeout=60)
        eq((r.returncode, "only https" in r.stderr), (2, True))


@feature(200)
def removes_itself():
    with Phone() as phone:
        here = installed(phone)
        logged(phone, "a.jpg")

        def gone(*args):
            return subprocess.run([sys.executable, here, "uninstall"] + list(args), env=phone.env(), capture_output=True, text=True, timeout=60).stdout.splitlines()
        out = gone()
        eq((out[-1], os.path.exists(here)), ("Nothing is deleted yet. To do it, add --yes", True))
        phone.lines("a.jpg")
        gone("--yes")
        eq((os.path.exists(here), os.path.exists(phone.path("ictrl-ocr")), os.path.isfile(log_path(phone)), os.path.isfile(phone.path("a.jpg"))), (False, False, True, True))


# --------------------------------------------------------------- and what must hold for all of them

# --------------------------------------------------------------- 201 to 212: before it is shared; letters, forms and dates

PRIVATE = ["Dear Ann, thank you for writing", "Call me at 225-555-0142 today", "SSN 123-45-6789", "The library closes at noon"]


def words_in(phone, name):
    """What a plain, whole reading of a picture says now."""
    return " ".join(phone.lines(name, "--again", "--private"))


@feature(201)
def _blackout():
    with Phone() as phone:
        phone.draw("letter.png", PRIVATE)
        before = open(phone.path("letter.png"), "rb").read()
        out = phone.lines("blackout", "letter.png")
        eq(out[:2], ["letter.png: 2 lines covered. Read again: nothing private left.", "Saved: Documents/letter-blackout.png"])
        after = words_in(phone, "letter-blackout.png")
        assert "library closes" in after and "thank you" in after and "0142" not in after and "6789" not in after, after
        eq(open(phone.path("letter.png"), "rb").read(), before)
        phone.draw("dark.jpg", PRIVATE, ink=(235, 235, 235), paper=(20, 20, 24))           # a dark screen, and a JPEG
        phone.lines("blackout", "dark.jpg")
        after = words_in(phone, "dark-blackout.jpg")
        assert "0142" not in after and "6789" not in after and "library" in after, after
        phone.draw("fine.png", GREETING)
        eq(phone.lines("blackout", "fine.png"), ["fine.png: nothing private was found in it, so no copy was made."])
        assert not os.path.exists(phone.path("fine-blackout.png"))


@feature(202)
def _hide_a_word():
    with Phone() as phone:
        phone.draw("letter.png", PRIVATE)
        phone.lines("blackout", "letter.png", "--hide", "Ann")
        after = words_in(phone, "letter-blackout.png")
        assert "Ann" not in after and "0142" not in after and "library" in after, after
        phone.lines("blackout", "letter.png", "--hide", "library", "--hide", "thank", "--only-hide")
        after = words_in(phone, "letter-blackout-2.png")
        assert "library" not in after and "thank" not in after and "0142" in after, after
        r = phone.run("blackout", "letter.png", "--only-hide")
        assert r.returncode == 2 and "needs a word" in r.stderr, r


@feature(203)
def _proves_itself():
    with Phone() as phone:
        # an engine that finds the number only when it reads the whole page: covering a line at a time misses it, the proof doesn't
        ocr = phone.tools + "/ocr"
        body = open(ocr).read()
        with open(ocr, "w") as f:
            f.write(body.replace("sys.exit(status)\n", "print('Call me at 225-555-0142') if Image.open(args[-1]).height > 300 else None\nsys.exit(status)\n"))
        phone.draw("letter.png", ["The library closes at noon", "SSN 123-45-6789", "Bring your card on Monday"], height=500)
        r = phone.run("blackout", "letter.png")
        assert r.returncode == 2 and "could still be read after covering, so no copy was kept" in r.stderr, (r.stdout, r.stderr)
        assert not [n for n in os.listdir(phone.docs) if "blackout" in n], os.listdir(phone.docs)


@feature(204)
def _bare_copy():
    with Phone() as phone:
        logged_picture = phone.draw("a.jpg", PRIVATE)
        exif = Image.Exif()
        exif[0x010F], exif[0x0110], exif[0x0112] = "Apple", "iPhone 17", 6          # taken with the phone turned
        logged_picture.rotate(90, expand=True).save(phone.path("a.jpg"), exif=exif)
        phone.lines("blackout", "a.jpg")
        im = Image.open(phone.path("a-blackout.jpg"))
        eq(dict(im.getexif()), {})
        assert im.width == logged_picture.width and b"iPhone 17" not in open(phone.path("a-blackout.jpg"), "rb").read()
        assert "library" in words_in(phone, "a-blackout.jpg")


def pdf_text(path):
    return subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True, check=True).stdout


@feature(205)
def _evidence_pdf():
    with Phone() as phone:
        logged(phone, "a.jpg", "b.jpg", options=("--note", "Sink (north) \\ caf\u00e9 \u2713"))
        out = phone.lines("evidence", "export", "--pdf")
        name = out[0].replace("Saved: Documents/", "")
        assert re.fullmatch(r"general-log-\d{4}-\d\d-\d\d\.pdf", name), out
        text = pdf_text(phone.path(name))
        for want in ("Sink (north) \\ caf\u00e9", "Leak under the sink", "2026-12-20 14:05:06", "the same as when it was logged", "does not show who took the picture"):
            assert want in re.sub(r"\s+", " ", text), (want, text)
        checked = subprocess.run(["pdfinfo", phone.path(name)], capture_output=True, text=True)
        assert checked.returncode == 0 and not checked.stderr and re.search(r"Pages:\s+3\n", checked.stdout), (checked.stdout, checked.stderr)
        shown = subprocess.run(["pdfimages", "-list", phone.path(name)], capture_output=True, text=True).stdout
        eq(shown.count("jpeg"), 2)
        assert b"iPhone 17" not in open(phone.path(name), "rb").read()


@feature(206)
def _index_and_pages():
    with Phone() as phone:
        for n in range(1, 62):
            phone.write("n%02d.txt" % n, ["x"])
        logged(phone, "a.jpg")
        folder = phone.path("Evidence/general")
        first = json.loads(open(folder + "/log.jsonl", encoding="utf-8").readline())
        with open(folder + "/log.jsonl", "w", encoding="utf-8") as f:
            for n in range(1, 62):
                f.write(json.dumps(dict(first, number=n, note="Entry note %d" % n)) + "\n")
        name = phone.lines("evidence", "export", "--pdf")[0].replace("Saved: Documents/", "")
        pages = pdf_text(phone.path(name)).split("\f")[:-1]
        assert all("page %d of %d" % (n, len(pages)) in page for n, page in enumerate(pages, 1)), len(pages)
        listed = dict(re.findall(r"(\d+)\.\s+\d{4}-\d\d-\d\d\s+Entry note \d+\s+\(page (\d+)\)", " ".join(pages[:4])))
        eq(len(listed), 61)
        for number, page in listed.items():
            assert re.search(r"%s\. Entry note %s\n" % (number, number), pages[int(page) - 1]), (number, page)


@feature(207)
def _search_by_date():
    with Phone() as phone:
        phone.draw("a.png", ["Hearing on November 14, 2026", "Bring your card"])
        phone.draw("b.png", ["Rent due 12/01/2026"])
        phone.draw("c.png", ["No date in this"])
        phone.lines("a.png")
        phone.lines("b.png")
        phone.lines("c.png")
        out = phone.lines("search", "--from", "2026-11-01", "--to", "2026-11-30")
        assert len(out) == 2 and "a.png" in out[0] and out[1] == "  1: Hearing on November 14, 2026", out
        out = phone.lines("search", "card", "--from", "Nov 1, 2026")
        assert len(out) == 2 and out[1] == "  2: Bring your card", out
        assert len(phone.lines("search", "--from", "2026-11-01")) == 4
        eq(phone.run("search", "--to", "2026-01-01").returncode, 1)
        r = phone.run("search", "--from", "soonish")
        assert r.returncode == 2 and "takes a day" in r.stderr, r.stderr


@feature(208)
def _who():
    with Phone() as phone:
        phone.draw("a.png", ["Dear Ann Example,", "From Judge Robert Stone"])
        phone.draw("b.png", ["Dear Ann Example,"])
        phone.lines("a.png")
        phone.lines("b.png")
        day = time.strftime("%Y-%m-%d")
        out = phone.lines("people")
        assert out[0] == "Ann Example  in 2, last " + day and any("Robert Stone  in 1" in x for x in out), out
        eq(phone.lines("people", "ann", "--csv")[1:], ["Ann Example,2," + day])


@feature(209)
def _form():
    with Phone() as phone:
        phone.write("form.txt", ["Application for Assistance", "Name: Ann Example", "Date of birth:", "Phone ______________", "Household size ....... 4", "Married? [ ] Yes [x] No",
                                 "Reason:", "I lost my job in May", "See https://example.com now", "Hours: 9:30 to 5"])
        out = phone.lines("form", "form.txt")
        eq(out, ["Name: Ann Example", "Date of birth: (blank)", "Phone: (blank)", "Household size: 4", "Married: No", "Reason: I lost my job in May", "Hours: 9:30 to 5", "2 left blank."])
        eq(phone.lines("form", "form.txt", "--csv")[:3], ["file,question,answer", "form.txt,Name,Ann Example", "form.txt,Date of birth,"])
        phone.write("none.txt", ["just a line"])
        eq(phone.run("form", "none.txt").returncode, 1)


@feature(210)
def _facts_that_changed():
    with Phone() as phone:
        phone.write("old.txt", ["Rent is $950.00 a month", "Due by 12/01/2026", "Call 225-555-0142"])
        phone.write("new.txt", ["The rent will be $975.00 each month", "Due by 12/05/2026", "Call 225-555-0142"])
        r = phone.run("compare", "old.txt", "new.txt", "--facts")
        eq((r.returncode, r.stdout.splitlines()), (1, ["- amount: 950.00", "+ amount: 975.00", "- date: 2026-12-01", "+ date: 2026-12-05"]))
        r = phone.run("compare", "old.txt", "old.txt", "--facts")
        eq((r.returncode, r.stdout), (0, "The same amounts, dates and numbers are in both.\n"))


@feature(211)
def _coming_up():
    with Phone() as phone:
        eq(phone.run("coming").returncode, 1)
        phone.draw("a.png", ["Respond by March 3, 2091", "Printed 12/01/2026"])
        phone.draw("b.png", ["Payment due 02/01/2091", "Was due 01/01/2020"])
        phone.lines("a.png")
        phone.lines("b.png")
        eq(phone.lines("coming"), ["2091-02-01  Payment due 02/01/2091  [b.png]", "2091-03-03  Respond by March 3, 2091  [a.png]"])
        phone.lines("coming", "--calendar")
        text = open(phone.path("dates.ics"), encoding="utf-8").read()
        assert text.count("BEGIN:VEVENT") == 2 and text.count("TRIGGER:-P1DT15H") == 2 and "DTSTART;VALUE=DATE:20910201" in text, text


@feature(212)
def _handwriting():
    with Phone() as phone:
        phone.draw("a.png", GREETING, ink=(90, 90, 90), paper=(180, 180, 180))
        eq(phone.lines("a.png", "--handwriting"), GREETING)
        eq(phone.asked(), 2)                                   # read twice, and both times cleaned up
        assert "-contrast-stretch" in phone.seen("magick") and "150%" in phone.seen("magick")
        eq(phone.lines("a.png", "--doubt", ENGINE_SLIPS="card=cart"), ["The library closes at noon", "Bring your card[?] on Monday"])


@also("the list the tool prints is numbered 1 to 212, each number is checked here, and every option in it exists")
def _():
    module = runpy.run_path(TOOL, run_name="x")
    listed = [int(m) for m in re.findall(r"^(\d+) ", module["FEATURES"], re.M)]
    eq(listed, list(range(1, 213)))
    eq(sorted(numbered), listed)
    have = {o for a in module["options"]()._actions for o in a.option_strings}
    said = set(re.findall(r"(?<![\w-])--[a-z][a-z-]+", module["FEATURES"] + module["__doc__"]))
    assert said <= have, said - have
    internal = {"--help", "--version", "--raw", "--day-first", "--nth", "--yes", "--open"}
    assert have - said - {"-h"} <= internal, have - said - internal
    with Phone() as phone:
        eq(phone.lines("features"), module["FEATURES"].strip().splitlines())
        assert phone.lines("--help")[-1].startswith("212 ")
        eq(phone.lines("--version"), ["ictrl-ocr " + module["VERSION"]])
        assert max(len(x) for x in phone.lines("features")) <= 80


@also("private details in every way they are written, and a thousand made-up pages: nothing private is left after blanking")
def _():
    module = runpy.run_path(TOOL, run_name="x")
    for lines in (["SSN 123\u201345\u20136789"], ["SSN: 123 - 45 - 6789"], ["Social Security Number", "123-45-6789"], ["SSN 123456789"], ["XXX-XX-6789"], ["4111 1111 1111 1112"], ["3782 822463 10005"],
                  ["447 88 991 4111111111111111"], ["Account number", "00123456789"], ["Member ID: XYZ 12345678"], ["Date of birth", "04/05/1980"], ["Born March 3, 1980"], ["Call 225\u2013555\u20130142"], ["Call 225 - 555 - 0142"]):
        out = module["redacted"](lines)
        assert not re.search(r"\d{4}", " ".join(out)), (lines, out)
        opts = module["parsed"](["x"])
        opts = opts[1] if isinstance(opts, tuple) else opts
        assert module["private_lines"](lines, opts), lines
    eq(module["redacted"](["Order 1234 5678 of 2026-12-20", "Total $1,234.56 on 12/20/2026", "Return policy: 30 - 45 days"]), ["Order 1234 5678 of 2026-12-20", "Total $1,234.56 on 12/20/2026", "Return policy: 30 - 45 days"])
    eq([v for _, v, _ in module["tracking"](["FedEx tracking 1234\u00a05678\u20289012"], None)], ["FedEx 123456789012"])   # odd spaces stopped the tool once
    dice = random.Random(20261227)
    parts = [lambda: dice.choice("the rent due by account number date of birth SSN total Dear Ann PIN is password: code \u201ccourt\u201d don\u2019t caf\u00e9 \U0001f44d [x] ____ .... : ? $ \u2028 a@b.co www.b.org | - ( )".split(" ")), lambda: "%d.%02d" % (dice.randrange(9999), dice.randrange(100)),
             lambda: "%d/%d/%d" % (dice.randint(1, 14), dice.randint(1, 33), dice.randint(1900, 2100)), lambda: "%s%s%s%s%s" % (dice.randint(200, 999), dice.choice("-\u2013. "), dice.randint(200, 999), dice.choice("-\u2013. "), dice.randint(1000, 9999)),
             lambda: "%03d%s%02d%s%04d" % (dice.randrange(1000), "-", dice.randrange(100), "-", dice.randrange(10000)), lambda: "4111 1111 1111 1111", lambda: str(dice.randrange(10 ** 14)), lambda: "%d Main Street" % dice.randint(1, 9999), lambda: "March %d" % dice.randint(1, 31)]
    opts = module["parsed"](["x"])
    opts = opts[1] if isinstance(opts, tuple) else opts
    for _ in range(1000):
        lines = [dice.choice(["", " ", " ", " "]).join(dice.choice(parts)() for _ in range(dice.randrange(7))) for _ in range(dice.randrange(9))]
        out = module["redacted"](lines)
        left = [x for x in module["identifying"](out)] + list(module["phones"](out, opts))
        assert len(out) == len(lines) and not left, (lines, out, left)
        for _name, finder in module["FINDERS"]:
            list(finder(lines, opts))
        page = module["Pdf"]("t")
        for line in lines:
            page.text(line)
        page.data()
        if lines and lines[0].strip():
            word = lines[0].split()[0]
            assert module["matcher"](word, opts)(lines[0]), (word, lines[0])


@also("evidence keeps what a page says as it says it: &, picture letters, and the odd line break some apps use")
def _():
    with Phone() as phone:
        phone.draw("a.png", GREETING)
        phone.lines("evidence", "a.png", "--note", "Smith & Sons <said> no\u2028then yes \U0001f44d")
        phone.lines("evidence", "a.png", "--note", "again", "--case", "two")
        r = phone.run("evidence", "verify")
        assert r.returncode == 0, r.stdout + r.stderr
        phone.draw("b.png", ["Another page"])
        phone.lines("evidence", "b.png", "--note", "second")                  # a log called damaged takes nothing more
        phone.lines("evidence", "export", "--pdf")
        name = [n for n in os.listdir(phone.docs) if n.endswith(".pdf")][0]
        text = subprocess.run(["pdftotext", "-layout", phone.path(name), "-"], capture_output=True, text=True).stdout if shutil.which("pdftotext") else ""
        assert not text or ("Smith & Sons <said> no then yes [emoji]" in " ".join(text.split()) and "&amp;" not in text), text


@also("a date without a year belongs to the year its page was written in, or the next")
def _():
    module = runpy.run_path(TOOL, run_name="x")
    day = module["datetime"].date
    eq([module["with_year"](v, day.fromisoformat(n)) for v, n in (("01-05", "2026-12-14"), ("12-30", "2027-01-04"), ("06-01", "2026-05-01"), ("02-29", "2027-01-02"))], ["2027-01-05", "2026-12-30", "2026-06-01", "02-29"])
    today = day.today()
    soon = today + module["datetime"].timedelta(days=20)
    with Phone() as phone:
        phone.draw("a.png", ["Date of birth: 04/05/1980", "Written %s" % today.strftime("%m/%d/%Y"), "Please respond by %s %d" % (soon.strftime("%B"), soon.day)])
        phone.lines("a.png")
        eq(phone.lines("coming"), ["%s  Please respond by %s %d  [a.png]" % (soon.isoformat(), soon.strftime("%B"), soon.day)])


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


@also("an iPhone's HEIC photos: read as they are; the clean-ups go through Apple's ImageIO, and say so plainly where there is none")
def _():
    with Phone() as phone:
        if not heic(phone, "h.heic", camera_photo(phone, "h.jpg")):
            return
        eq(phone.lines("h.heic"), ["Leak under the sink"])
        r = phone.run("h.heic", "--gray", "--bigger", "2")
        if sys.platform == "darwin":
            eq((r.returncode, r.stdout), (0, "Leak under the sink\n"))
            chat(phone, "c.png", TALK)
            heic(phone, "c.heic", Image.open(phone.path("c.png")))
            eq(phone.lines("c.heic", "--chat"), SAID)
            eq(phone.lines("check", "h.heic"), ["h.heic: looks fine to read"])
        else:
            eq((r.returncode, r.stderr), (2, "h.heic: only plain reading works on a HEIC picture here; save it as a JPEG first.\n"))
        Image.open(phone.path("h.jpg")).save(phone.path("w.webp"))
        eq(phone.run("w.webp", "--gray").returncode, 0 if sys.platform == "darwin" else 2)


@also("odd, tiny and broken pictures in every new mode: a plain line at worst")
def _():
    with Phone() as phone:
        for name, size in (("dot.png", (1, 1)), ("thin.png", (3, 40)), ("flat.png", (40, 3)), ("black.png", (300, 700))):
            Image.new("RGB", size, "black").save(phone.path(name))
        Image.effect_noise((300, 420), 90).convert("RGB").save(phone.path("noise.png"))
        Image.linear_gradient("L").resize((300, 500)).save(phone.path("shade.png"))
        with open(phone.path("shade.png"), "rb") as f:
            whole = f.read()
        for name, body in (("cut.png", whole[:300]), ("words.png", b"not a picture"), ("empty.jpg", b"")):
            with open(phone.path(name), "wb") as f:
                f.write(body)
        for name in ("dot.png", "thin.png", "flat.png", "black.png", "noise.png", "shade.png", "cut.png", "words.png", "empty.jpg"):
            for mode in (("--chat",), ("--blocks",), ("--columns",), ("--table",), ("--trim",), ("--auto", "--doubt")):
                r = phone.run(name, *mode)                                     # run() itself fails on a traceback
                assert len(r.stderr.splitlines()) <= 1 and "/tmp" not in r.stderr and ".." not in r.stderr, (name, mode, r.stderr)
            for words in (("check", name), ("about", name), ("same", name, "shade.png"), ("receipts", name), ("sort", name), ("clean-copy", name)):
                r = phone.run(*words)
                assert "/tmp" not in r.stderr and ".." not in r.stderr, (words, r.stderr)


@also("nothing a shell could take for its own goes to a-Shell's commands in the new modes either")
def _():
    with Phone() as phone:
        chat(phone, "a chat (1).png", TALK)
        grid(phone, "a table's.png", True)
        phone.lines("a chat (1).png", "--chat")
        for mode in ("--table", "--blocks", "--columns", "--trim", "--auto", "--doubt"):
            phone.run("a table's.png", mode)
        phone.run("same", "a chat (1).png", "a table's.png")
        phone.run("check", "a chat (1).png")
        phone.lines("evidence", "a chat (1).png")
        phone.lines("evidence", "export")
        ran = phone.seen("magick").splitlines()
        assert len(ran) > 30, len(ran)
        for line in ran:
            assert not re.search(r"[<>|&;*?!^\"'()\[\]{}$`\\]", line), line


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
    module["receipt"](lines, opts)
    module["sort_kind"](lines, opts)
    module["shortened"](lines[:600], 5)
    module["top_words"](lines, 5)
    module["with_names"](lines[:600], ["Ann Example", "Thibodeaux", "(", "\\1"])
    module["doubted"](lines[:600], lines[5:600])
    for x in lines:
        module["without_caps"](x)
        module["as_number"](x)
    for hard in ("1" * 5000, "a." * 4000, "www." * 3000, "@" * 5000, "(" * 5000, "1Z" + "9 " * 4000, "A " * 4000 + "St", "-" * 5000, "$1," * 3000,
                 "Ann " * 3000, "La. " * 3000, "Mon - " * 2000, "returns " * 2000, "a:b:" * 2000, "Inc " * 3000, "Co of the " * 2000, "wifi " * 2000, "flight AA" * 2000, "?" * 5000, "SN " * 3000):
        module["cleaned"]([hard], opts)
        for _, finder in module["FINDERS"]:
            list(finder([hard], opts))
        module["receipt"]([hard], opts)
    spent = time.time() - began
    assert spent < 60, "%.0f s: a pattern that runs away" % spent


@also("mistakes in the options: one or two plain lines, status 2, no traceback")
def _():
    with Phone() as phone:
        phone.write("in.txt", ["x"])
        for args in (["in.txt", "--colour"], ["in.txt", "--find"], ["in.txt", "--json", "--csv"], ["in.txt", "--width", "3"], ["in.txt", "--contact", " "],
                     ["in.txt", "--context", "-1"], ["in.txt", "--phone"], [], ["search"], ["wait"], ["rename"], ["in.txt", "--only", "me"],
                     ["in.txt", "--chat", "--table"], ["in.txt", "--by", "week"], ["in.txt", "--xlsx", " "], ["in.txt", "--rate", "0"], ["in.txt", "--short", "x"], ["same"],
                     ["sort"], ["clean-copy"], ["evidence"], ["learn", "x"], ["unlearn", "x"], ["show", "1"], ["evidence", "verify"], ["in.txt", "--translate", "?"]):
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


@also("a folder that has a command's name doesn't stand in the command's way, whatever its capitals")
def _():
    with Phone() as phone:
        for name in ("receipts", "evidence", "check", "verify", "list"):
            phone.draw(name + "/a.png", ["Words of " + name])
        phone.lines("evidence", "receipts/a.png")
        eq(phone.lines("evidence", "verify"), ['1 entry in "general": every kept copy and every entry is as it was logged.'])
        assert phone.lines("evidence", "list")[0].startswith("#1")
        eq(phone.lines("check", "check/a.png"), ["a.png: looks fine to read"])
        eq(phone.lines("./receipts"), ["Words of receipts"])                  # and the folder is still there to read
        assert "doesn't look like a receipt" in phone.run("receipts", "receipts").stderr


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
print("\n%d checks on ictrl-ocr (%d of its 212 features), %d failed" % (len(results), sum(1 for r in results if re.match(r" {0,2}\d{1,3} ", r[1])), len(failed)))
sys.exit(min(len(failed), 100))
