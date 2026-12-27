#!/usr/bin/env python3
"""Drives Paper Desk (all/index.html) in a real browser at iPhone size, the way a person would,
and opens every file it makes with other programs.   python3 checks/desk_checks.py [words of a check]
BROWSER=webkit uses the engine Safari is built on; SITE=https://... checks a published copy."""
import contextlib
import functools
import http.server
import io
import json
import mimetypes
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import zipfile

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ICTRL = os.path.dirname(HERE)
ALL = os.path.join(ICTRL, "all") if os.path.isdir(os.path.join(ICTRL, "all")) else os.path.dirname(ICTRL)
BROWSER = os.environ.get("BROWSER", "chromium")
LINE = "curl -fsSL https://ryanhebert0511.github.io/h/install.sh | sh"
CHECKS = []
for ext, kind in ((".mjs", "text/javascript"), (".js", "text/javascript"), (".wasm", "application/wasm"), (".webmanifest", "application/manifest+json")):
    mimetypes.add_type(kind, ext)


def check(name):
    def keep(f):
        CHECKS.append((name, f))
        return f
    return keep


class Site(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        return super().translate_path(path[2:] if path.startswith("/h/") else path)

    def log_message(self, *a):
        pass


def serve():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Site, directory=ALL))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d/h/" % s.server_port


class Desk:
    """One phone with Paper Desk open."""
    def __init__(self, browser, url, width=390, height=844, scheme="light", workers="block", ready=True, init=None):
        phone = {"is_mobile": True} if BROWSER != "firefox" else {}
        self.c = browser.new_context(viewport={"width": width, "height": height}, has_touch=True, color_scheme=scheme, service_workers=workers, accept_downloads=True, **(phone if width < 700 else {}))
        self.p = self.c.new_page()
        self.p.set_default_timeout(60000)
        self.url, self.errors, self.asked = url, [], []
        self.p.on("pageerror", lambda e: self.errors.append("page error: %s" % e))
        self.p.on("console", lambda m: self.errors.append("console: " + m.text) if m.type in ("error", "warning") and not re.search("GPU|blocked by Playwright", m.text) else None)
        self.p.on("request", lambda r: self.asked.append(r.url))
        if BROWSER == "webkit":  # the share sheet would wait for a person
            self.p.add_init_script("Object.defineProperty(Navigator.prototype, 'canShare', { value: undefined })")
        if init:
            self.p.add_init_script(init)
        self.p.goto(url)
        if ready:
            self.ready()

    def ready(self):
        self.p.wait_for_selector("html[data-ready]", state="attached")

    def js(self, body, arg=None):
        """Runs in the page with M (model), T (text), S (state) at hand."""
        return self.p.evaluate("async (a) => { const M = await import('%spaper/model.js'), T = await import('%spaper/text.js'), S = M.S; %s }" % (self.url, self.url, body), arg)

    def go(self, hash_):
        name = hash_.split("--")[0]
        self.p.evaluate("(h) => { location.hash = h; }", hash_)
        self.p.wait_for_selector(".view[data-view='%s']" % name)
        self.p.wait_for_timeout(150)

    def samples(self):
        self.p.click("#samples")
        self.p.wait_for_selector("#clear")
        return self

    def id(self, start):
        return self.js("return S.docs.find((d) => d.name.startsWith(a))?.id", start)

    def tap(self, text, within="main"):
        self.p.locator(within).get_by_role("button", name=text, exact=True).first.click()

    def files(self, press, *paths):
        with self.p.expect_file_chooser() as f:
            press()
        f.value.set_files(list(paths))

    def download(self, press):
        with self.p.expect_download() as d:
            press()
        path = os.path.join(TMP, "%d-%s" % (time.time_ns(), d.value.suggested_filename))
        d.value.save_as(path)
        return path

    def text(self, q="main"):
        return self.p.inner_text(q)

    def close(self, allow=()):
        bad = [e for e in self.errors if not any(re.search(a, e) for a in allow)]
        outside = sorted({u for u in self.asked if not u.startswith((self.url, "blob:", "data:"))})
        self.c.close()
        assert not bad, bad[:4]
        assert not outside, "asked other sites: %s" % outside[:4]


@contextlib.contextmanager
def desk(*a, allow=(), **k):
    d = Desk(BROWSER_, URL, *a, **k)
    try:
        yield d
    except Exception:
        with contextlib.suppress(Exception):
            d.p.screenshot(path=os.path.join(tempfile.gettempdir(), "desk-failed.png"))
        if d.errors:
            print("      the page said:", d.errors[:3])
        d.c.close()
        raise
    d.close(allow)


def font(size):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size)


def picture(name, lines, size=(1100, 900), at=36, ink="#111", paper="white", **save):
    im = Image.new("RGB", size, paper)
    d = ImageDraw.Draw(im)
    for i, t in enumerate(lines):
        d.text((70, 60 + i * int(at * 1.8)), t, fill=ink, font=font(at))
    path = os.path.join(TMP, name)
    if save.pop("turn", 0):
        im = im.transpose(Image.Transpose.ROTATE_90)
    im.save(path, **save)
    return path


@check("its text and file builders give the right answers")
def _():
    out = os.path.join(TMP, "built")
    os.makedirs(out, exist_ok=True)
    jpg = os.path.join(TMP, "small.jpg")
    Image.new("RGB", (60, 40), "#3366cc").save(jpg)
    r = subprocess.run(["node", os.path.join(HERE, "desk_text.mjs"), os.path.join(ALL, "paper"), out, jpg], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-800:]
    return r.stdout.strip().splitlines()[-1]


@check("every screen opens empty and full, in light and dark, from 320 to 1280 wide, with nothing cut off sideways and every control named")
def _():
    names = ["home", "chats", "receipts", "dates", "blackout", "compare", "forms", "evidence", "search", "tool", "install", "options", "help", "selftest", "tools"]
    for width, scheme in ((320, "light"), (390, "dark"), (820, "light"), (1280, "dark")):
        with desk(width=width, scheme=scheme) as d:
            for full in (False, True):
                if full:
                    d.go("home")
                    d.samples()
                for v in names + (["page--" + d.id("Rent"), "page--" + d.id("Couch"), "chats--" + d.id("Couch"), "blackout--" + d.id("Rent"), "forms--" + d.id("Assist"), "compare--" + d.id("Rent")] if full else []):
                    d.go(v)
                    wide = d.p.evaluate("document.documentElement.scrollWidth")
                    assert wide <= width, "%s is %d wide on a %d screen" % (v, wide, width)
                    nameless = d.p.evaluate("""[...document.querySelectorAll('button, a[href], input, select, textarea')].filter((e) => e.offsetParent && !(e.innerText || '').trim() && !e.getAttribute('aria-label') && !e.closest('label')?.innerText.trim() && !document.querySelector(`label[for="${e.id}"]`)).map((e) => e.outerHTML.slice(0, 120))""")
                    assert not nameless, (v, nameless[:3])
                    small = d.p.evaluate("""[...document.querySelectorAll('.btn, .tick, .tabs a, .tabs button, .list a.go')].filter((e) => e.offsetParent && e.getBoundingClientRect().height < 43).map((e) => e.innerText)""")
                    assert not small, (v, small[:3])
                    assert d.p.locator("main h1").count() == 1, v
    return "%d screens" % (len(names) + 6)


@check("words are readable on their backgrounds, light and dark (4.5 to 1 or better)")
def _():
    css = open(os.path.join(ALL, "paper", "app.css"), encoding="utf-8").read()
    light = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{3,6});", css.split(":root {")[1].split("}")[0]))
    dark = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{3,6});", css.split(':root[data-theme="dark"] {')[1].split("}")[0]))
    auto = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{3,6});", css.split(':root:not([data-theme="light"]) {')[1].split("}")[0]))
    assert dark == auto, "the two dark palettes differ: %s" % {k for k in dark if dark[k] != auto.get(k)}

    def lum(h):
        h = "".join(c * 2 for c in h[1:]) if len(h) == 4 else h[1:]
        v = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    for c in (light, {**light, **dark}):
        for a, b in (("ink", "desk"), ("ink", "sheet"), ("soft", "desk"), ("soft", "sheet"), ("pen", "sheet"), ("pen", "desk"), ("pen", "wash"), ("on-pen", "pen"), ("on-canary", "canary"), ("ink", "pink"), ("pink-deep", "pink"), ("stamp", "sheet"), ("stamp", "desk"), ("ok", "sheet"), ("ok", "desk"), ("soft", "pink")):
            x, y = sorted((lum(c[a]), lum(c[b])), reverse=True)
            assert (x + 0.05) / (y + 0.05) >= 4.5, "%s on %s: %.2f" % (a, b, (x + 0.05) / (y + 0.05))


@check("the sample pages are read right: kinds, totals, dates, blanks, both sides of a chat")
def _():
    with desk() as d:
        d.samples()
        got = d.js("return S.docs.map((d) => ({ n: d.name, k: d.kind, t: d.receipt?.total, a: d.receipt?.adds, due: (d.due || []).map((x) => x.iso), f: d.form?.list, c: d.chat?.messages.map((m) => [m.who, m.text]) }))")
        by = {x["k"] + (x["n"] if x["k"] == "Receipt" else ""): x for x in got}
        assert len(got) == 6 and by["Letter"]["due"] == ["2027-01-15"], got
        assert [(x["n"], x["t"], x["a"], x["due"]) for x in got if x["k"] == "Receipt"] == [("Riverside Pharmacy 2026-12-02", 18.65, True, ["2027-01-01"]), ("Bayou Hardware 2026-11-08", 12.86, True, ["2026-12-08"]), ("Corner Market 2026-12-20", 22.61, True, ["2027-01-19"])], got
        assert [x["q"] for x in by["Form"]["f"] if not x["a"]] == ["E-mail", "Employer"], by["Form"]["f"]
        assert [m[0] for m in by["Chat"]["c"] if m[0] != "note"] == ["them", "me", "them", "me", "me", "them", "me", "them", "them"] and by["Chat"]["c"][-1][1] == "Do you take cash?", by["Chat"]["c"]
        d.go("home")
        assert "Clear the samples" in d.text()
        d.p.click("#clear")
        d.p.wait_for_selector("#samples")
        assert d.js("return [S.docs.length, (await (await import('%spaper/store.js')).keys('files')).length]" % URL) == [0, 0]


@check("a page: correct a word up close, change a line, rename, tag, mark done, turn a sideways photo, delete")
def _():
    side = picture("side.png", ["Water bill for December", "Amount due $48.10 by January 9, 2027", "Account number 5550001234"], turn=1)
    with desk() as d:
        d.files(lambda: d.p.click("#pick"), picture("IMG_1.png", ["Hearing notice", "The hearing is on March 3, 2027 at 9:30 AM", "Bring your papers to 1200 Main Street"]))
        d.p.wait_for_selector(".view[data-view=page]")
        assert "Hearing notice" == d.p.inner_text("h1") and "Mar" in d.text(), d.text()[:300]
        d.p.locator(".page .w[aria-label='Hearing']").click()
        box = d.p.locator("dialog input")
        assert box.input_value() == "Hearing" and d.p.locator("dialog canvas").count() == 1
        box.fill("Eviction")
        d.p.get_by_role("button", name="That's right").click()
        d.p.wait_for_selector("#text p:has-text('Eviction notice')")
        line = d.p.locator("#text p").nth(2)
        line.fill("Bring your papers to 1300 Oak Street")
        line.blur()
        d.p.wait_for_timeout(300)
        d.p.get_by_label("Name", exact=True).fill("Court letter")
        d.p.get_by_label("Name", exact=True).blur()
        d.p.wait_for_selector("h1:has-text('Court letter')")
        d.p.get_by_label("Tags, with commas between").fill("court, house")
        d.p.get_by_label("Tags, with commas between").blur()
        d.tap("Done")
        d.p.wait_for_selector("button:has-text('Not done')")
        d.p.reload()
        d.ready()
        d.p.wait_for_selector("h1:has-text('Court letter')")
        x = d.js("const p = S.docs[0]; return [p.name, p.tags, p.due[0].done, p.due[0].iso, p.due[0].time, M.linesOf(p)]")
        assert x == ["Court letter", ["court", "house"], True, "2027-03-03", "09:30", ["Eviction notice", "The hearing is on March 3, 2027 at 9:30 AM", "Bring your papers to 1300 Oak Street"]], x
        d.go("home")
        d.files(lambda: d.p.click("#pick"), side)
        d.p.wait_for_selector(".view[data-view=page]")
        d.p.get_by_label("Turn it").select_option("90")
        d.p.click("#again")
        d.p.wait_for_selector("#text p:has-text('Water bill for December')")
        b = d.js("const p = S.docs[0].pages[0]; return [p.w, p.h, p.lines[0].box, S.docs[0].due.map((x) => x.iso)]")
        assert b[0] == 900 and b[1] == 1100 and b[3] == ["2027-01-09"] and b[2][3] - b[2][1] > b[2][2] - b[2][0], "the boxes belong on the unturned picture: %s" % b
        d.tap("Delete this page")
        d.p.locator("dialog").get_by_role("button", name="Delete it").click()
        d.p.wait_for_selector(".view[data-view=home]")
        assert d.js("return S.docs.length") == 1


@check("files: the same photo isn't added twice, a broken one is named and the rest go on, reading can be stopped")
def _():
    good, bad = picture("good.png", ["This page is fine and has words"]), os.path.join(TMP, "broken.jpg")
    open(bad, "wb").write(b"\xff\xd8\xff not a picture")
    with desk(allow=("InvalidState|couldn't be|isn't a picture|not be decoded|EncodingError",)) as d:
        d.files(lambda: d.p.click("#pick"), bad, good)
        d.p.wait_for_selector("dialog:has-text('1 file couldn\\'t be read')")
        assert "broken.jpg" in d.p.inner_text("dialog")
        d.p.locator("dialog").get_by_role("button", name="OK").click()
        d.p.wait_for_selector(".view[data-view=page]")
        d.go("home")
        d.files(lambda: d.p.click("#pick"), good)
        d.p.wait_for_selector(".view[data-view=page]")
        assert d.js("return S.docs.length") == 1
        d.go("home")
        many = [picture("m%d.png" % i, ["Page number %d of a long pile" % i] * 8, at=30) for i in range(12)]
        d.files(lambda: d.p.click("#pick"), *many)
        d.p.wait_for_selector("dialog p:has-text('3 of 12')")
        d.p.locator("dialog").get_by_role("button", name="Stop").click()
        d.p.wait_for_selector("dialog", state="detached")
        n = d.js("return S.docs.length")
        assert 2 <= n < 12, n
        d.go("home")
        d.files(lambda: d.p.click("#pick"), picture("after.png", ["Reading works again after a stop"]))
        d.p.wait_for_selector("h1:has-text('after')")


@check("PDFs: with text, scanned, scanned in fax and JPEG 2000 form, many pages, with a password")
def _():
    from PIL import features
    pages = [Image.open(picture("s%d.png" % i, ["Scanned page %d" % i, "Payment due February %d, 2027" % (i + 10)], at=40)).convert("RGB") for i in (1, 2, 3)]
    scan = os.path.join(TMP, "scan.pdf")
    pages[0].save(scan, save_all=True, append_images=pages[1:])
    kinds = [scan]
    fax = os.path.join(TMP, "fax.pdf")
    pages[0].convert("1").save(fax)
    kinds.append(fax)
    if features.check("jpg_2000"):
        import struct
        j = io.BytesIO()
        pages[1].save(j, "JPEG2000", no_jp2=False)
        jpx = j.getvalue()
        body = b"q 612 0 0 500 0 200 cm /P Do Q"
        objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>", b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /XObject << /P 4 0 R >> >> /Contents 5 0 R >>", b"<< /Type /XObject /Subtype /Image /Width 1100 /Height 900 /Filter /JPXDecode /Length %d >>\nstream\n" % len(jpx) + jpx + b"\nendstream", b"<< /Length %d >>\nstream\n" % len(body) + body + b"\nendstream"]
        out, at = b"%PDF-1.5\n", []
        for i, o in enumerate(objs, 1):
            at.append(len(out))
            out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
        start = len(out)
        out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % a for a in at) + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % start
        open(os.path.join(TMP, "jpx.pdf"), "wb").write(out)
        kinds.append(os.path.join(TMP, "jpx.pdf"))
    with desk(allow=("password", "standardFontDataUrl", "UnknownErrorException", "Cannot load system font")) as d:
        d.js("await M.make([{ name: 'x', w: 0, h: 0, lines: ['Typed page for a PDF', 'Please reply by April 5, 2027'].map((t) => ({ t, conf: 100 })), image: null }], { name: 'Typed' })")
        d.go("page--" + d.id("Typed"))
        typed = d.download(lambda: d.p.locator("main").get_by_role("button", name="PDF", exact=True).first.click())
        kinds.append(typed)
        for f, want in zip(kinds, (["Scanned page 1", "Scanned page 3", "February 13, 2027"], ["Scanned page 1"], ["Scanned page 2"], ["Please reply by April 5, 2027"]) if len(kinds) == 4 else (["Scanned page 3"], ["Scanned page 1"], ["April 5, 2027"])):
            d.go("home")
            d.files(lambda: d.p.click("#pick"), f)
            d.p.wait_for_selector(".view[data-view=page]")
            t = d.js("return M.linesOf(S.docs[0]).join('\\n')")
            assert all(w in t for w in want), (os.path.basename(f), t)
        assert d.js("return S.docs.find((d) => d.pages.length === 3)?.due.map((x) => x.iso)") == ["2027-02-11", "2027-02-12", "2027-02-13"]
        if not subprocess.run("command -v qpdf", shell=True, capture_output=True).returncode:
            locked = os.path.join(TMP, "locked.pdf")
            subprocess.run(["qpdf", "--encrypt", "secret", "secret", "256", "--", typed, locked], check=True)
            d.go("home")
            d.files(lambda: d.p.click("#pick"), locked)
            d.p.wait_for_selector("dialog:has-text('has a password')")
            d.p.locator("dialog").get_by_role("button", name="OK").click()
    return "%d kinds" % len(kinds)


def chat_picture(name, msgs, dark=False, green=False, width=1170, height=2532, clock=True):
    im = Image.new("RGB", (width, height), "black" if dark else "white")
    d, f, y = ImageDraw.Draw(im), font(46), 260
    if clock:
        d.text((90, 40), "9:41", fill="white" if dark else "black", font=font(44))
    for who, *t in msgs:
        w = max(d.textlength(x, font=f) for x in t) + 80
        h = 62 * len(t) + 46
        x = width - w - 45 if who == "me" else 45
        d.rounded_rectangle([x, y, x + w, y + h], 44, fill=("#34c759" if green else "#0a7cff") if who == "me" else "#262629" if dark else "#e9e9eb")
        for i, s in enumerate(t):
            d.text((x + 40, y + 22 + i * 62), s, fill="white" if who == "me" or dark else "black", font=f)
        y += h + 26
    path = os.path.join(TMP, name)
    im.save(path)
    return path


@check("chats: blue, green and dark-mode bubbles, overlaps joined, wrong order noticed and fixed, sides swapped, a message changed")
def _():
    m = [("them", "Are you coming tonight?"), ("me", "Yes, around seven"), ("them", "Great. Bring the big", "speaker if you can"), ("me", "Will do"), ("them", "Mom says hello"), ("me", "Tell her I said hi"), ("them", "Can you pick up ice?")]
    for dark, green in ((False, False), (True, False), (False, True)):
        a, b = chat_picture("c1.png", m[:5], dark, green), chat_picture("c2.png", m[3:], dark, green)
        with desk() as d:
            d.go("chats")
            d.files(lambda: d.p.click("#addchat"), a, b)
            d.p.wait_for_selector(".chat .m")
            got = d.js("return S.docs[0].chat.messages.map((m) => [m.who, m.text])")
            assert got == [[w, " ".join(t)] for w, *t in m], (dark, green, got)
            assert "Can you pick up ice?" in d.p.inner_text(".canary")
            if dark or green:
                continue
            d.p.locator("li:has-text('Screenshot 1')").get_by_role("button", name="Down").click()
            d.p.wait_for_selector("text=don't overlap")
            d.p.locator("li:has-text('Screenshot 1')").get_by_role("button", name="Down").click()
            d.p.wait_for_selector("text=1 overlap joined")
            d.p.locator(".chat .m").nth(3).click()
            d.p.locator("dialog textarea").fill("Will do, boss")
            d.p.locator("dialog").get_by_role("button", name="Save").click()
            d.p.wait_for_selector(".chat .m:has-text('Will do, boss')")
            d.tap("The sides are swapped")
            d.p.wait_for_timeout(300)
            d.p.get_by_label("Their name").fill("Ann")
            d.p.get_by_label("Their name").blur()
            d.p.wait_for_selector("h1:has-text('Chat with Ann')")
            path = d.download(lambda: d.p.get_by_role("button", name="Text file").click())
            assert open(path, encoding="utf-8").read().splitlines()[:2] == ["Me: Are you coming tonight?", "Ann: Yes, around seven"], open(path).read()


@check("a very tall screenshot is read whole, each line once and in order")
def _():
    want = ["Line %d of the long page has its own number" % i for i in range(1, 121)]
    path = picture("tall.png", want, size=(1170, 9600), at=42)
    with desk() as d:
        d.files(lambda: d.p.click("#pick"), path)
        d.p.wait_for_selector(".view[data-view=page]")
        got = d.js("return M.linesOf(S.docs[0])")
        nums = [int(re.search(r"Line (\d+)", x).group(1)) if re.search(r"Line (\d+)", x) else x for x in got]
        assert nums == list(range(1, 121)), nums


@check("black out: finds private details, covers them in the picture itself, reads the copy again, and won't hand out one that leaks")
def _():
    src = picture("letter.jpg", ["Dear Ann Example,", "Call 225-555-0142 or write to office@example.com", "Account number: 00123456789", "SSN 123-45-6789", "Your visit is on May 4, 2027"], at=38, quality=95, exif=exif())
    with desk() as d:
        d.files(lambda: d.p.click("#pick"), src)
        d.p.wait_for_selector(".view[data-view=page]")
        page = d.id("letter")
        assert d.js("return S.docs[0].taken") == "2026-11-05 08:30:00", d.js("return S.docs[0].taken")
        d.go("blackout--" + page)
        assert d.p.locator(".page .bar").count() == 4, d.p.locator(".page .bar").count()
        d.p.locator(".page .w[aria-label='Cover Ann']").click()
        assert d.p.locator(".page .bar").count() == 5
        d.tap("Undo")
        d.p.wait_for_timeout(300)
        assert d.p.locator(".page .bar").count() == 4
        d.p.click("#addword")
        d.p.locator("dialog input").fill("Example")
        d.p.locator("dialog").get_by_role("button", name="Cover it").click()
        d.p.wait_for_timeout(400)
        n = d.p.locator(".page .bar").count()
        assert n >= 5, n  # Example, in the greeting
        d.p.click("#cover")
        d.p.wait_for_selector("#clean")
        out = d.download(lambda: d.tap("Share or save it"))
        im = Image.open(out)
        assert im.size == (1100, 900) and not im.getexif() and b"Exif" not in open(out, "rb").read(), "hidden photo data is still in it"
        assert Image.open(src).getexif(), "the test picture had photo data to lose"
        gray = im.convert("L")
        spots = d.js("const p = S.docs[0].pages[0]; return p.lines.flatMap((l) => l.words.filter((w) => /0142|example\\.com|00123|6789/.test(w.t)).map((w) => w.box))")
        assert len(spots) == 4, spots
        for x0, y0, x1, y1 in spots:
            assert gray.crop((x0, y0, x1, y1)).getextrema()[1] < 24, "something shows under a bar"
        back = d.js("const r = await import('%spaper/reader.js'), b = await (await fetch(a)).blob(); return (await r.readFile(new File([b], 'x.jpg', { type: 'image/jpeg' })))[0].lines.map((l) => l.t)" % URL, "data:image/jpeg;base64," + b64(out))
        assert not re.search(r"0142|office@|00123|6789", " ".join(back)) and any("May 4, 2027" in x for x in back), back
        # A line the first reading missed: the second reading catches it, and no copy is given out.
        d.js("const p = S.docs.find((d) => d.id === a); p.pages[0].lines = p.pages[0].lines.filter((l) => !/SSN/.test(l.t)); await M.save(p);", page)
        d.go("home")
        d.go("blackout--" + page)
        d.p.click("#cover")
        d.p.wait_for_selector("#leak")
        assert "123-45-6789" in d.p.inner_text("#leak") and d.p.locator("#clean").count() == 0, d.p.inner_text("#leak")
        d.tap("Cover them for me")
        d.p.wait_for_selector("#leak", state="detached")
        d.p.click("#cover")
        d.p.wait_for_selector("#clean")
        d.tap("Keep it on the desk")
        d.p.wait_for_selector(".view[data-view=page]")
        assert "6789" not in d.text() and "covered" in d.p.inner_text("h1"), d.text()[:600]


def b64(path):
    import base64
    return base64.b64encode(open(path, "rb").read()).decode()


def exif():
    e = Image.Exif()
    e[0x010F], e[0x0132] = "Example Camera", "2026:11:06 10:00:00"
    e.get_ifd(0x8769)[0x9003] = "2026:11:05 08:30:00"
    e.get_ifd(0x8825)[1] = "N"
    return e


@check("receipts: totals, a filter, an edit, the same one twice, one that doesn't add up, a limit, and an Excel file that opens with the right sums")
def _():
    import openpyxl
    with desk() as d:
        d.samples()
        d.go("receipts")
        assert "$54.12" in d.text() and "on 3 receipts" in d.text()
        d.p.locator(".bars .b:has-text('Nov 2026')").click()
        d.p.wait_for_selector("text=on 1 receipt: Nov 2026")
        d.tap("Show all")
        d.js("const r = S.docs.find((d) => d.name.startsWith('Corner')); await M.make(r.pages.map((p) => ({ ...p, image: null })), { kind: 'Receipt' });")
        d.go("home")
        d.go("receipts")
        assert "same receipt twice" in d.p.inner_text("#look")
        d.p.locator("#look").get_by_role("button", name="Delete the copy").click()
        d.p.locator("dialog").get_by_role("button", name="Delete the copy").click()
        d.p.wait_for_selector("#look", state="detached")
        d.p.locator("tr:has-text('Bayou')").get_by_role("button", name="Edit").click()
        d.p.fill("#total", "99.99")
        d.p.locator("dialog").get_by_role("button", name="Save").click()
        d.p.wait_for_selector("#look:has-text(\"don't add up\")")
        d.p.locator("tr:has-text('Bayou')").get_by_role("button", name="Edit").click()
        d.p.fill("#total", "$12.86")
        d.p.locator("dialog").get_by_role("button", name="Save").click()
        d.p.wait_for_selector("#look", state="detached")
        d.tap("Set a monthly limit")
        d.p.locator("dialog input").fill("30")
        d.p.locator("dialog").get_by_role("button", name="Save").click()
        d.p.wait_for_selector("text=limit this month")
        x = d.download(lambda: d.tap("Excel"))
        w = openpyxl.load_workbook(x)
        assert w.sheetnames == ["Receipts", "Items", "By month", "By store"]
        s = w["Receipts"]
        assert [c.value for c in s[1]] == ["Date", "Store", "Kind", "Tax", "Tip", "Total", "Paid with"] and s["F5"].value == "=SUM(F2:F4)", [c.value for c in s[5]]
        assert round(sum(s.cell(r, 6).value for r in (2, 3, 4)), 2) == 54.12 and str(s["A2"].value)[:10] == "2026-12-20"
        assert [round(r[2].value, 2) for r in w["By month"].iter_rows(min_row=2, max_row=3)] == [12.86, 41.26]
        c = open(d.download(lambda: d.tap("CSV")), encoding="utf-8-sig").read()
        assert "2026-12-20,Corner Market,Groceries,1.08,,22.61,Visa 4242" in c, c


@check("forms: blanks marked, filled in, an earlier answer offered, a Word file that opens")
def _():
    import docx
    with desk() as d:
        d.js("await M.make([{ name: 'old', w: 0, h: 0, lines: ['Name: Ann Example', 'Employer: Corner Market', 'Phone: 225-555-0142'].map((t) => ({ t, conf: 100 })), image: null }], { kind: 'Form', name: 'Old form' })")
        d.samples()
        d.go("forms--" + d.id("Assist"))
        assert "2 still blank" in d.text()
        d.tap('Use "Corner Market" from an earlier form')
        d.p.wait_for_selector("text=1 still blank")
        d.p.locator("label.blank input").fill("ann@example.com")
        d.p.locator("label.blank input").blur()
        d.p.wait_for_selector("text=all answered")
        t = [p.text for p in docx.Document(d.download(lambda: d.tap("Word"))).paragraphs]
        assert "Employer: Corner Market" in t and "E-mail: ann@example.com" in t, t


@check("compare: the facts that moved come first, then the words, on the two sample letters")
def _():
    with desk() as d:
        d.js("const s = await import('%spaper/samples.js'); await M.readMany([await s.letter(false), await s.letter(true)]);" % URL)
        d.go("compare--" + d.id("Rent letter, new"))
        d.p.wait_for_selector("#moved")
        t = d.p.inner_text("#moved")
        assert "Was $950.00. Now $975.00." in t and "Was Fri, Jan 15, 2027. Now Fri, Jan 22, 2027." in t, t
        cut, new = d.p.locator("#diff del").all_inner_texts(), d.p.locator("#diff ins").all_inner_texts()
        assert (cut, new) == (["$950.00", "15,"], ["$975.00", "22,"]), (cut, new)


@check("dates: from pages and by hand, done and removed, and a calendar file with its reminder")
def _():
    with desk() as d:
        d.samples()
        d.go("dates")
        d.tap("Add a date")
        d.p.get_by_label("What").fill("Pay rent, March; office")
        d.p.get_by_label("Day").fill("2091-03-01")
        d.p.get_by_label("Time, if any").fill("16:30")
        d.p.locator("dialog").get_by_role("button", name="Add it").click()
        d.p.wait_for_selector("li:has-text('Pay rent')")
        path = d.download(lambda: d.p.get_by_role("button", name=re.compile("on my calendar")).click())
        t = re.sub(r"\r\n ", "", open(path, newline="").read())
        assert t.startswith("BEGIN:VCALENDAR\r\n") and "SUMMARY:Pay rent\\, March\\; office" in t and "DTSTART:20910301T163000" in t and "TRIGGER:-P2D" in t and "DTSTART;VALUE=DATE:20270115" in t, t
        assert all(len(x.encode()) <= 75 for x in open(path, newline="").read().split("\r\n"))
        d.p.locator("li:has-text('Pay rent')").get_by_role("button", name="Calendar").click()
        d.p.locator("dialog").get_by_label("Time, if any").fill("17:30")
        link = d.p.locator("dialog").get_by_role("link", name="Google Calendar")
        link.evaluate("(a) => { a.target = '_self'; a.addEventListener('click', (e) => e.preventDefault()); }")
        link.click()
        at = urllib.parse.unquote(link.get_attribute("href") or "") if link.count() else ""
        assert not at or (at.startswith("https://calendar.google.com/calendar/render?action=TEMPLATE") and "dates=20910301T173000/20910301T183000" in at), at
        d.p.wait_for_selector("dialog", state="detached")
        d.p.locator("li:has-text('Pay rent')").get_by_role("button", name="Done", exact=True).click()
        d.p.wait_for_selector("summary:has-text('Done (1)')")
        d.p.reload()
        d.ready()
        d.p.wait_for_selector("summary:has-text('Done (1)')")


@check("evidence: originals byte for byte, a log that ictrl-ocr accepts, tampering found, a PDF with an index, and the zip comes back in")
def _():
    a, b = picture("leak.jpg", ["Water under the sink", "Photo one"], exif=exif(), quality=90), picture("wall photo #2.png", ["Mold on the wall", "Photo two"])
    with desk() as d:
        d.go("evidence")
        d.p.click("#newcase")
        d.p.locator("dialog input").fill("Apartment 3/B: water")
        d.p.locator("dialog").get_by_role("button", name="Start it").click()
        d.p.wait_for_selector("#addev")
        name = d.p.inner_text("h1")
        assert name == "Apartment 3 B water", name
        d.files(lambda: d.p.click("#addev"), a, b)
        d.p.locator("dialog input").fill("leak under the sink")
        d.p.locator("dialog").get_by_role("button", name="Log it").click()
        d.p.wait_for_selector("#seal")
        d.p.wait_for_selector("dialog", state="detached")
        d.p.click("#verify")
        d.p.wait_for_selector("#said:has-text('2 entries checked')")
        seal = d.p.inner_text("#seal")
        z = d.download(lambda: d.p.click("#evzip"))
        home = os.path.join(TMP, "home")
        folder = os.path.join(home, "Documents", "Evidence")
        os.makedirs(folder, exist_ok=True)
        with zipfile.ZipFile(z) as f:
            assert f.testzip() is None
            f.extractall(folder)
        for mine, kept in ((a, "0001-leak.jpg"), (b, "0002-wall_photo_2.png")):
            assert open(mine, "rb").read() == open(os.path.join(folder, name, "files", kept), "rb").read(), kept
        r = subprocess.run([sys.executable, os.path.join(ICTRL, "ictrl_ocr.py"), "evidence", "verify", seal, "--case", name], capture_output=True, text=True, env={**os.environ, "HOME": home, "TERM_PROGRAM": "a-Shell"})
        assert r.returncode == 0 and "The seal fits" in r.stdout and '2 entries in "%s"' % name in r.stdout, r.stdout + r.stderr
        log = [json.loads(x) for x in open(os.path.join(folder, name, "log.jsonl"), encoding="utf-8")]
        assert log[0]["taken"] == "2026-11-05 08:30:00" and log[1]["taken"] is None and "Water under the sink" in log[0]["text"], log
        pdf = d.download(lambda: d.p.click("#evpdf"))
        t = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True).stdout if have("pdftotext") else ""
        if t:
            pages = t.split("\f")
            assert "leak.jpg" in pages[0] and re.search(r"wall photo #2\.png.*\b3\b", pages[0]) and "#2 wall photo" in re.sub(" +", " ", pages[2]) and log[1]["sha256"] in t, t[:1500]
        assert not have("qpdf") or subprocess.run(["qpdf", "--check", pdf], capture_output=True).returncode == 0
        d.js("const c = S.cases[0]; c.log[0].note = 'something else';")
        d.p.click("#verify")
        d.p.wait_for_selector("#said:has-text('#1: what the log says about it was changed')")
        d.js("const c = S.cases[0], s = await import('%spaper/store.js'); c.log[0].note = 'leak under the sink'; await s.put('files', M.evKey(c, c.log[1]), new Blob(['x']));" % URL)
        d.p.click("#verify")
        d.p.wait_for_selector("#said:has-text('#2: the kept copy was changed')")
        d.tap("Delete this case")
        d.p.locator("dialog").get_by_role("button", name="Delete it").click()
        d.p.wait_for_selector("#newcase")
        d.files(lambda: d.tap("Bring in a zip"), z)
        d.p.wait_for_selector("#verify")
        d.tap("Check an old seal")
        d.p.locator("dialog input").fill(seal)
        d.p.locator("dialog").get_by_role("button", name="Check it").click()
        d.p.wait_for_selector("#said:has-text('and the seal fits')")


def have(tool):
    return subprocess.run("command -v " + tool, shell=True, capture_output=True).returncode == 0


@check("search: words, a phrase, a person, days, a kind, in OCR Plus too (which it never changes or creates)")
def _():
    with desk() as d:
        d.samples()
        assert "ocrplus" not in d.p.evaluate("indexedDB.databases().then((l) => l.map((x) => x.name))")
        d.p.fill("#q", "returns receipt")
        d.p.wait_for_selector("h1:has-text('returns receipt')")
        assert "3 matches" in d.text() and d.p.locator("mark").count() >= 6
        d.p.fill("#q", '"receipt returns"')
        d.p.wait_for_selector("text=Nothing matches")
        d.p.fill("#q", "")
        d.p.wait_for_selector("h1:text-is('Search')")
        d.p.get_by_label("Person").select_option("Ann Example")
        d.p.wait_for_selector("text=2 matches")
        d.p.get_by_label("Kind").select_option("Letter")
        d.p.wait_for_selector("text=1 match.")
        d.tap("Clear")
        d.p.wait_for_timeout(300)
        d.p.get_by_label("From day").fill("2026-11-01")
        d.p.get_by_label("To day").fill("2026-11-30")
        d.p.get_by_label("To day").blur()
        d.p.wait_for_selector("text=1 match.")
        assert "Bayou Hardware" in d.text()
    with desk() as d:
        d.p.evaluate("""() => new Promise((yes) => { const r = indexedDB.open("ocrplus", 1); r.onupgradeneeded = () => r.result.createObjectStore("kv"); r.onsuccess = () => { const t = r.result.transaction("kv", "readwrite"); t.objectStore("kv").put(JSON.stringify([{ id: "f1", kind: "chat", name: "IMG_1.PNG" }]), "files"); t.objectStore("kv").put(JSON.stringify({ screens: [{ app: "Messages", title: "Zelda", messages: [{ me: false, text: "the purple umbrella" }] }] }), "file:f1"); t.oncomplete = () => { r.result.close(); yes(); }; }; })""")
        d.p.fill("#q", "purple umbrella")
        d.p.wait_for_selector("text=In OCR Plus")
        assert "Zelda" in d.text()


@check("a-Shell: the install line is the published one, every command shown exists, all 212 features are there, results are explained")
def _():
    with desk() as d:
        href = lambda q: urllib.parse.unquote(d.p.get_attribute(q, "href"))
        assert href("#install") == "ashell:" + LINE, href("#install")
        d.go("install")
        assert (href("#install"), href("#report"), href("#last")) == ("ashell:" + LINE, "ashell:mytools report", "ashell:ictrl-ocr last")
        assert "not yet run on an iPhone" in d.text(), "the page must say what is unproven"
        for said, want in (("DONE: 3 of 3 installed and tested.", "All three tools are in"), ("PROBLEM  OCR Plus: The download doesn't match its fingerprint. If\n2 of 3 installed and tested.", "wasn't the file it should be"), ("curl: (6) Could not resolve host", "couldn't reach the site"), ("no platform package found for ios-arm64", "Copilot"), ("connection refused 49152", "pairing service"), ("hello", "Nothing in there is a problem")):
            d.p.fill("#result", said)
            assert want in d.p.inner_text("#verdict"), (said, d.p.inner_text("#verdict"))
        d.go("tool")
        assert d.p.locator("#features li:not(:has(h3))").count() == 212
        d.p.fill("#fq", "wifi")
        assert 1 <= d.p.locator("#features li:not(:has(h3))").count() <= 4
        d.p.select_option("#src", "file")
        d.p.get_by_label("Its name in a-Shell").fill("my bill.pdf")
        d.p.locator(".tick:has-text('The total')").click()
        assert d.p.inner_text("#line") == 'ictrl-ocr "my bill.pdf" --total', d.p.inner_text("#line")
        lines = d.p.locator("main code").all_inner_texts() + d.js("const f = await import('%spaper/features.js'), v = await import('%spaper/view-phone.js'); return f.FEATURES.map((x) => v.example(x[2])).filter(Boolean).concat(Object.values(v.OPTIONS).flat().map((o) => 'ictrl-ocr last ' + o[0]))" % (URL, URL))
    help_ = subprocess.run([sys.executable, os.path.join(ICTRL, "ictrl_ocr.py"), "--help"], capture_output=True, text=True).stdout
    known = set(re.findall(r"--[a-z][a-z-]*", help_))
    for l in lines:
        assert l.split()[0] in ("ictrl-ocr", "mytools") and set(re.findall(r"(?<!\S)--[a-z][a-z-]*", l)) <= known, l
    return "%d commands" % len(lines)


@check("backup, erase, restore: everything is back as it was; other zips are refused")
def _():
    with desk(allow=("isn't a Paper Desk backup",)) as d:
        d.samples()
        d.js("const c = await M.newCase('case one'); await M.logFile(c, new File(['abc'], 'a.jpg', { type: 'image/jpeg' }), 'note', ['x']); await M.addDate('Call the clinic', '2027-02-02');")
        look = "return JSON.stringify([S.docs, S.mine, S.cases, (await (await import('%spaper/store.js')).keys('files')).sort()])" % URL
        before = d.js(look)
        d.go("options")
        z = d.download(lambda: d.p.click("#backup"))
        d.p.click("#erase")
        d.p.locator("dialog").get_by_role("button", name="Erase it all").click()
        d.p.wait_for_selector("text=0 pages")
        assert d.js(look) == "[[],[],[],[]]"
        other = os.path.join(TMP, "other.zip")
        with zipfile.ZipFile(other, "w") as f:
            f.writestr("x.txt", "x")
        d.files(lambda: d.tap("Bring a backup back"), other)
        d.p.wait_for_selector("#toast.on:has-text(\"isn't a Paper Desk backup\")")
        d.files(lambda: d.tap("Bring a backup back"), z)
        d.p.wait_for_selector("text=6 pages, 1 evidence entry")
        d.p.reload()
        d.ready()
        assert d.js(look) == before, "not the same after restoring"
        assert d.js("return (await M.verify(S.cases[0])).length") == 0


@check("options stay: dark look, larger text, no pictures kept")
def _():
    with desk() as d:
        d.go("options")
        d.p.select_option("#theme", "dark")
        d.p.select_option("#size", "125")
        d.p.locator(".tick:has-text('Keep the pictures')").click()
        d.p.wait_for_timeout(200)
        d.p.reload()
        d.ready()
        assert d.p.evaluate("[document.documentElement.dataset.theme, getComputedStyle(document.documentElement).fontSize, getComputedStyle(document.body).backgroundColor]") == ["dark", "20px", "rgb(15, 22, 48)"]
        d.go("home")
        d.files(lambda: d.p.click("#pick"), picture("np.png", ["No picture is kept of this"]))
        d.p.wait_for_selector(".view[data-view=page]")
        assert d.js("return [S.docs[0].pages[0].img, (await (await import('%spaper/store.js')).keys('files')).length]" % URL) == ["", 0]
        for v in ("page--" + d.id("np"), "receipts", "tool", "evidence"):
            d.go(v)
            assert d.p.evaluate("document.documentElement.scrollWidth") <= 390, v


@check("words from a page are only ever words: nothing in them runs, in any screen")
def _():
    evil = '<img src=x onerror="window.pwned=1"><script>window.pwned=1</script>'
    with desk() as d:
        d.js("for (const kind of ['Letter', 'Receipt', 'Form', 'Chat']) { const x = await M.make([{ name: a, w: 0, h: 0, lines: ['Name: ' + a, a + ' 4.00', 'TOTAL 4.00', 'due by May 1, 2027 ' + a].map((t) => ({ t, conf: 100 })), image: null }], { kind, name: a, tags: [a] }); if (kind === 'Chat') { x.chat = { name: a, messages: [{ who: 'them', text: a }] }; await M.save(x); } } const c = await M.newCase('x'); await M.logFile(c, new File(['q'], a + '.jpg'), a, [a]);", evil)
        ids = d.js("return S.docs.map((x) => [x.kind, x.id])")
        for v in ["home", "receipts", "dates", "forms", "chats", "search", "evidence", "evidence--x", "compare--" + ids[0][1]] + ["page--" + i for _, i in ids] + ["forms--" + i for k, i in ids if k == "Form"] + ["chats--" + i for k, i in ids if k == "Chat"]:
            d.go(v)
        d.p.fill("#q", "onerror")
        d.p.wait_for_selector("mark")
        d.p.wait_for_timeout(300)
        assert not d.p.evaluate("window.pwned") and d.p.locator("main img[src='x'], main script").count() == 0
        rule = d.p.get_attribute("meta[http-equiv=Content-Security-Policy]", "content")
        assert "'unsafe-inline'" not in rule.split("script-src")[1].split(";")[0] and "connect-src 'self'" in rule, rule
        stopped = d.p.evaluate("fetch('https://example.com/').then(() => 'sent', () => 'stopped')")
        assert stopped == "stopped"
        d.errors[:] = [e for e in d.errors if "example.com" not in e]
        d.asked[:] = [u for u in d.asked if "example.com" not in u]


@check("it opens and reads with no connection once it has been used")
def _():
    if BROWSER == "webkit":
        return "skipped: this engine's test build has no offline service workers"
    with desk(workers="allow", allow=("Failed to load resource|ERR_INTERNET|Failed to fetch",)) as d:
        d.p.evaluate("navigator.serviceWorker.ready.then(() => 1)")
        d.p.reload()
        d.ready()
        d.samples()
        d.p.wait_for_timeout(800)
        d.c.set_offline(True)
        d.p.reload()
        d.ready()
        for v in ("receipts", "evidence", "tool", "help", "options", "compare", "search", "dates", "chats", "home"):
            d.go(v)
        d.files(lambda: d.p.click("#pick"), picture("off.png", ["Read with no connection at all"]))
        d.p.wait_for_selector(".view[data-view=page]")
        assert "Read with no connection at all" in d.text()
        d.asked[:] = []


@check("a private tab, where nothing can be stored: it still reads, and says that nothing is kept")
def _():
    with desk(init="Object.defineProperty(window, 'indexedDB', { get() { throw new Error('no storage here'); } });") as d:
        d.p.wait_for_selector("#toast.on:has-text(\"won't keep anything\")")
        d.samples()
        d.go("options")
        assert "isn't keeping anything" in d.text()


CLOUD = """window.calls = []; const ns = {
  downloads: { save: async (x) => { calls.push(['save', x.filename, x.data.size]); } },
  mcp: { callTool: async (server, tool, input) => { calls.push([server, tool, input]); if (window.refuse) { const e = new Error('No such server'); e.code = 'server_not_connected'; throw e; } return { payload: {} }; } },
  sample: Object.assign(async (input, o) => { calls.push(['sample', input, (o.images || []).length, o.modelTier]); o.onText?.({ text: 'It is a <b>letter</b>', delta: 'x' }); return { text: 'It is a <b>letter</b> about rent.\\nPay by **January 15**.', truncated: false }; }, { limits: async () => ({ images: true }) }) };
window.claude = { use: async (n) => ns[n] || null };"""


@check("the copy inside Claude: Claude, Google Calendar and Google Drive are asked only on a tap, with exactly what they need")
def _():
    with desk(init=CLOUD, allow=("isn't connected",)) as d:
        d.samples()
        d.go("page--" + d.id("Rent"))
        assert d.p.evaluate("calls.length") == 0, "something was sent without a tap"
        d.tap("Explain it simply")
        d.p.wait_for_selector("text=It is a <b>letter</b> about rent.")
        d.p.locator("li:has-text('Please sign')").get_by_role("button", name="Calendar").click()
        d.p.locator("dialog").get_by_role("button", name="Add to Google Calendar").click()
        d.p.wait_for_selector("#toast.on:has-text('Google Calendar')")
        d.tap("PDF to Google Drive")
        d.p.wait_for_selector("#toast.on:has-text('in your Google Drive')")
        d.tap("Read the handwriting")
        d.p.wait_for_timeout(500)
        d.tap("Word")
        d.p.wait_for_timeout(500)
        c = d.p.evaluate("calls")
        assert c[0][0] == "sample" and c[0][2] == 0 and "Account number: 00123456789" in c[0][1][0]["content"] and c[0][1][-1]["role"] == "user", c[0]
        assert c[1][:2] == ["Google Calendar", "create_event"] and c[1][2] == {"summary": "Please sign and return the lease by January 15, 2027.", "description": "From Rent letter in Paper Desk", "allDay": True, "startTime": "2027-01-15T00:00:00", "endTime": "2027-01-16T00:00:00", "overrideReminders": [{"method": "popup", "minutes": 2880}]}, c[1]
        assert c[2][:2] == ["Google Drive", "create_file"] and c[2][2]["title"] == "Rent letter.pdf" and c[2][2]["contentMimeType"] == "application/pdf" and c[2][2]["base64Content"].startswith("JVBERi0"), c[2][:2]
        assert c[3][0] == "sample" and c[3][2] == 1 and c[4][0] == "save" and c[4][1] == "Rent letter.docx" and c[4][2] > 1000, c[3:]
        d.p.evaluate("window.refuse = true")
        d.tap("PDF to Google Drive")
        d.p.wait_for_selector("#toast.on:has-text(\"isn't connected in your Claude settings\")")
        d.go("install")
        assert d.p.locator("main a[href^='ashell:']").count() == 0 and "Open it in Safari" in d.text()
        d.asked[:] = [u for u in d.asked if u.startswith(URL)]


@check("its own test, as he would run it on the phone")
def _():
    with desk() as d:
        d.go("selftest")
        d.p.click("#starttest")
        d.p.wait_for_selector("#testhead", timeout=180000)
        head = d.p.inner_text("#testhead")
        assert head == "ALL 9 PASSED", head + "\n" + d.p.inner_text("#tests")
        return head


@check("what is published says the truth, names its sources and holds nothing private")
def _():
    every = []
    for root, _, names in os.walk(os.path.join(ALL, "paper")):
        for n in names:
            if n.endswith((".js", ".css", ".txt")) and "/lib" not in root.replace(os.sep, "/"):
                every.append((n, open(os.path.join(root, n), encoding="utf-8").read()))
    every += [(n, open(os.path.join(ALL, n), encoding="utf-8").read()) for n in ("index.html", "sw.js", "manifest.webmanifest")]
    for n, t in every:
        assert not [x for x in re.findall(r"225[-. )]*\d{3}[-. ]?\d{4}", t) if "555-01" not in x], n
        assert not re.search(r"[\w.]+@(?:gmail|icloud|yahoo|muse)\.|sk-ant-[A-Za-z0-9]{4}|sideinstaller\.com", t), n
        assert n == "NOTICES.txt" or "\u2014" not in t, n
    listed = set(re.findall(r'"(paper/[\w./-]+\w)"', dict(every)["sw.js"]))
    real = {"paper/" + n for n, _ in every if n.startswith(("view-", "app.", "core", "store", "cloud", "model", "text", "files", "reader", "samples", "commands", "features"))}
    assert real <= listed and all(os.path.isfile(os.path.join(ALL, x)) for x in listed), (real - listed, [x for x in listed if not os.path.isfile(os.path.join(ALL, x))])
    json.loads(dict(every)["manifest.webmanifest"])
    for word in ("Tesseract.js", "PDF.js", "Archivo", "Apache", "SIL OPEN FONT LICENSE"):
        assert word.lower() in dict(every)["NOTICES.txt"].lower(), word


def main():
    global URL, BROWSER_, TMP
    want, bad = " ".join(sys.argv[1:]).lower(), 0
    with tempfile.TemporaryDirectory() as TMP, sync_playwright() as p:
        URL = os.environ.get("SITE") or serve()
        BROWSER_ = getattr(p, BROWSER).launch()
        todo = [c for c in CHECKS if want in c[0].lower()]
        for name, f in todo:
            t = time.time()
            try:
                note = f()
                print("PASS  %s%s [%d s]" % (name, " (%s)" % note if note else "", time.time() - t), flush=True)
            except Exception as e:
                bad += 1
                print("FAIL  %s\n      %s: %s" % (name, type(e).__name__, str(e)[:1200]), flush=True)
                if not isinstance(e, AssertionError):
                    print("      " + "\n      ".join(x for x in traceback.format_exc().splitlines() if "desk_checks.py" in x)[-600:], flush=True)
        BROWSER_.close()
    print("\n%d checks in %s, %d failed" % (len(todo), BROWSER, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
