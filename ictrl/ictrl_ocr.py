#!/usr/bin/env python3
"""ictrl-ocr: read the text in pictures, PDFs and on this iPhone's screen.

    ictrl-ocr photo.png                 the text in a picture
    ictrl-ocr last                      the newest picture in Documents
    ictrl-ocr last 3 --stitch           three overlapping screenshots as one text
    ictrl-ocr bill.pdf --total --dates  just the total and the dates
    ictrl-ocr last --contact "Ann Example"    a contact card from what it finds
    ictrl-ocr screen --app com.apple.Preferences    an app's screen (iCTRL runner)
    ictrl-ocr search rent               every picture read before that has "rent"
    ictrl-ocr features                  all 100 features, numbered
    ictrl-ocr --help                    every option

The reading is done on the iPhone by Apple's text recognition, through
a-Shell's own `ocr` command (a-Shell 2.4.1, a-Shell mini 2.5.0 or later).
Pictures are never changed and nothing is sent anywhere. What was read is kept
in Documents/ictrl-ocr so that the same picture isn't read twice and `search`
works; --private keeps nothing, `ictrl-ocr forget` deletes it.
"""

import argparse
import contextlib
import csv
import datetime
import difflib
import hashlib
import html
import io
import json
import os
import re
import runpy
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from decimal import Decimal

VERSION = "1.0"
DOCS = os.environ.get("ICTRL_SETUP_DOCS") or os.path.join(os.path.expanduser("~"), "Documents")
HOME = os.path.join(DOCS, "ictrl-ocr")
SAVED = os.path.join(HOME, "readings.json")
KEPT = 500                      # readings kept, newest first
ICTRL = os.path.join(DOCS, "ictrl")
RUNNER = "127.0.0.1:8200"
ASHELL_ID = "AsheKube.app.a-Shell" + ("-mini" if os.environ.get("APPNAME") == "a-Shell-mini" else "")
PICTURES = (".png", ".jpg", ".jpeg", ".heic", ".heif", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".pdf")
ENGINE_SIDE = 4096              # a-Shell's ocr shrinks a picture whose longer side is more than this
PIECE, OVERLAP = 3000, 400      # so a taller one is read in pieces of this many pixels, overlapping

FEATURES = """
WHERE THE TEXT COMES FROM
1 pictures (PNG, JPEG, HEIC and more): ictrl-ocr photo.png
2 PDF files, every page: ictrl-ocr bill.pdf
3 several files at once, in the order given
4 a folder: every picture in it, photo2 before photo10
5 --deep: the folders inside it too
6 last: the newest picture in Documents
7 last 3: the newest three, oldest first
8 --since 2h: only pictures from the last 2 hours (m, h or d)
9 a .zip of pictures
10 the https address of a picture
11 clip: the text on the clipboard
12 a .txt file, to clean or search it the same way
13 - : text piped in from another command
14 screen: the screen now, a-Shell itself without --app (iCTRL runner)
15 screen --app BUNDLE-ID: opens that app, reads it, comes back
16 screen --pages 3: pages down and reads on
RECOGNITION
17 --lang en,es: the languages to expect
18 --fast: quicker, less exact
19 --best: reads the picture five ways and keeps the best reading
20 nothing found: tries again with the picture cleaned up, by itself
21 the same picture isn't read twice
22 --again: reads it again anyway
23 --private: keeps nothing of this reading
24 tall scrolling screenshots are read in pieces, so small text survives
25 a file that can't be read is named and the rest go on
CLEANING UP THE PICTURE (a copy; the original is never changed)
26 --gray
27 --invert: light text on dark
28 --contrast
29 --sharpen
30 --bigger 2: twice the size (1 to 4)
31 --bw 50: black and white only, split at 50%
32 --straighten: a photo tilted by up to 9 degrees
33 --denoise: speckles
34 --rotate 90
35 --crop X,Y,W,H in pixels
36 --part top|bottom|left|right|middle
37 --no-bars: cuts off the status bar and the home bar
38 --border: a white edge, for text that touches the side
39 --flatten: a see-through background becomes white
40 --keep-prepared: saves the cleaned picture to look at
CLEANING UP THE TEXT
41 odd spaces and invisible characters go (--raw keeps them)
42 joined letters such as \\ufb01 become fi
43 --straight: curly quotes and long dashes become plain ones
44 --join: wrapped lines become paragraphs
45 with --join, words split by a hyphen are put back together
46 --dedupe: a line repeated right after itself is dropped
47 --no-clock: drops the status bar's clock, signal and battery
48 --no-repeats: drops headers and footers that come back 3 times
49 --no-page-numbers
50 --fix-numbers: O and l inside numbers become 0 and 1
51 --fix-links: puts broken web and e-mail addresses back together
52 --min 3: drops lines shorter than 3 characters
53 --bullets: every kind of bullet becomes "- "
54 --stitch: overlapping screenshots become one text, once each line
55 --width 60: wraps the text to 60 characters
56 --one-line
FINDING THINGS
57 --phones
58 --emails
59 --links
60 --dates, also as 2026-12-22 (--day-first for 22/12)
61 --times, also as 21:41
62 --amounts
63 --total: the total on a receipt or bill
64 --sum: adds up every amount
65 --codes: sign-in codes
66 --addresses (US)
67 --tracking: UPS, USPS and FedEx numbers whose check digit is right
68 --handles: @names and #tags
69 --refs: invoice, case, account and order numbers
70 --fields: every "Label: value"
71 --vins: car VINs whose check digit is right
72 --rows: screen text side by side on one line, as a table
73 --todo: bullets and numbered lines as a checklist
74 --everything: all of these in one report
SEARCHING
75 --find TEXT: only the lines with it
76 --near: forgives misread letters (rn for m, 0 for O)
77 --regex: TEXT is a pattern
78 --context 2: two lines around each
79 --not TEXT: only the lines without it
80 --count: how many, per file
81 exit status 0 found, 1 not found, for Shortcuts and scripts
82 search TEXT: everything read before, newest first
83 compare A B: what changed between two pictures
84 --between "A" "B": the text between two phrases
WHAT COMES OUT
85 --json
86 --csv
87 --md
88 --html: one page to open or share
89 --out FILE: never overwrites, it numbers the new one
90 --append FILE
91 --copy: to the clipboard
92 --names and --numbers: the file's name, the lines' numbers
93 --stats: words, lines and how clean the reading looks
94 --say: read aloud
95 --contact NAME: a contact card with the phones and e-mails found
96 --redact: blanks phones, e-mails, cards, SSNs and codes
DOING THINGS
97 tap TEXT --app BUNDLE-ID: opens the app and taps that text (iCTRL runner)
98 wait TEXT 20 --app BUNDLE-ID: waits up to 20 seconds for it to appear
99 rename FILES: proposes names from what they say; --yes does it
100 forget: deletes every saved reading
""".replace("\\ufb01", "\ufb01")


class Stop(Exception):
    """Something the user can put right: said in one line, status 2."""


def say(text=""):
    print(text, flush=True)


def note(text):
    print(text, file=sys.stderr, flush=True)


def app_name():
    return "a-Shell mini" if os.environ.get("APPNAME") == "a-Shell-mini" else "a-Shell"


# ------------------------------------------------------------- a-Shell's commands

def command(args, data=None, timeout=300):
    """One of a-Shell's commands: (status, output, errors). Status 127: there is none by that name."""
    try:
        r = subprocess.run(args, input=data, capture_output=True, timeout=timeout)
    except (FileNotFoundError, PermissionError):
        return 127, b"", b""
    except (OSError, subprocess.SubprocessError) as e:
        return 1, b"", str(e).encode()
    if r.returncode and b"not found" in r.stderr and args[0].encode() in r.stderr and b"/" not in r.stderr:
        return 127, r.stdout, r.stderr
    return r.returncode, r.stdout, r.stderr


def plain_path(path, work):
    """`path`, or a copy of it with a plain name: a-Shell passes commands on
    as one line, where a quote or a bracket in a file's name could be misread."""
    path = os.path.abspath(path)
    if re.fullmatch(r"[\w./-]+", path, re.ASCII):
        return path
    copy = os.path.join(work, "in-%d%s" % (len(os.listdir(work)), os.path.splitext(path)[1].lower()))
    shutil.copyfile(path, copy)
    return copy


def engine(path, opts):
    """The lines a-Shell's text recognition finds in a picture or PDF."""
    args = ["ocr", "-l", opts.lang] + (["--fast"] if opts.fast else []) + ["--", path]
    status, out, err = command(args)
    if status == 127:
        raise Stop("This %s has no ocr command yet: update it in the App Store\n"
                   "(a-Shell 2.4.1, a-Shell mini 2.5.0 or later), then try again." % app_name())
    text = out.decode("utf-8", "replace")
    if status:
        why = " ".join(err.decode("utf-8", "replace").split())
        if "unsupported language" in why:
            raise Stop("Text recognition here doesn't know the language \"%s\"%s." % (
                why.rsplit(":", 1)[-1].strip(), " in --fast" if opts.fast else ""))
        raise OSError(re.sub(r"^ocr: (?:%s: )?" % re.escape(path), "", why) or "it can't be read")
    return [line for line in text.splitlines() if line.strip()]


# ----------------------------------------------------------- pictures

def picture_size(path):
    """(width, height) from a PNG's or JPEG's own header, or None."""
    try:
        with open(path, "rb") as f:
            head = f.read(26)
            if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
                return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
            if head[:2] != b"\xff\xd8":
                return None
            f.seek(2)
            turned = False
            while True:
                mark = f.read(2)
                if len(mark) < 2 or mark[0] != 0xFF:
                    return None
                if mark[1] == 0xFF:
                    f.seek(-1, 1)
                    continue
                size = int.from_bytes(f.read(2), "big")
                if 0xC0 <= mark[1] <= 0xCF and mark[1] not in (0xC4, 0xC8, 0xCC):
                    body = f.read(5)
                    w, h = int.from_bytes(body[3:5], "big"), int.from_bytes(body[1:3], "big")
                    return (h, w) if turned else (w, h)
                body = f.read(size - 2)
                if mark[1] == 0xE1 and body[:6] == b"Exif\0\0":
                    turned = exif_turned(body[6:])
    except (OSError, ValueError):
        return None


def exif_turned(tiff):
    """Whether the camera held the picture sideways (EXIF orientation 5 to 8)."""
    order = "little" if tiff[:2] == b"II" else "big"
    at = int.from_bytes(tiff[4:8], order)
    for i in range(int.from_bytes(tiff[at:at + 2], order)):
        entry = tiff[at + 2 + 12 * i:at + 14 + 12 * i]
        if int.from_bytes(entry[:2], order) == 0x0112:
            return 5 <= int.from_bytes(entry[8:10], order) <= 8
    return False


# Darkest to black, lightest to white. Not -normalize: it leaves out the darkest
# 2%, which on a page with few words is all of the words.
STRETCH = ["-contrast-stretch", "0.15x0.15%"]
PARTS = {"top": ("north", "100%x50%+0+0"), "bottom": ("south", "100%x50%+0+0"), "left": ("west", "50%x100%+0+0"),
         "right": ("east", "50%x100%+0+0"), "middle": ("center", "100%x50%+0+0")}


def preparation(opts, size):
    """ImageMagick's arguments for the options asked for, in a fixed order."""
    args = []
    if opts.flatten:
        args += ["-background", "white", "-alpha", "remove", "-alpha", "off"]
    if opts.rotate:
        args += ["-rotate", str(opts.rotate), "+repage"]
    if opts.no_bars:
        if size is None:
            raise OSError("--no-bars needs a PNG or JPEG screenshot")
        w, h = size
        # Phones with rounded screens keep about 7% of the height for the clock and 3% for the home bar.
        top, bottom = (int(h * 0.068), int(h * 0.03)) if h >= 2 * w else (int(h * 0.03), 0)
        args += ["-crop", "%dx%d+0+%d" % (w, h - top - bottom, top), "+repage"]
    if opts.crop:
        x, y, w, h = opts.crop
        args += ["-crop", "%dx%d+%d+%d" % (w, h, x, y), "+repage"]
    if opts.part:
        side, area = PARTS[opts.part]
        args += ["-gravity", side, "-crop", area, "+repage", "+gravity"]
    if opts.gray or opts.bw is not None:
        args += ["-colorspace", "Gray"]
    if opts.invert:
        args += ["-channel", "RGB", "-negate", "+channel"]
    if opts.denoise:
        args += ["-statistic", "Median", "3x3"]
    if opts.contrast:
        args += STRETCH
    if opts.bigger and opts.bigger != 1:
        args += ["-resize", "%d%%" % round(opts.bigger * 100)]
    if opts.sharpen:
        args += ["-sharpen", "0x1"]
    if opts.straighten:
        args += ["-background", "white", "-deskew", "40%", "+repage"]
    if opts.bw is not None:
        args += ["-threshold", "%d%%" % opts.bw]
    if opts.border:
        args += ["-bordercolor", "white", "-border", "30"]
    return args


def magick(path, args, work):
    """A new picture made from `path`; `path` itself is only read."""
    out = os.path.join(work, "out-%d.png" % len(os.listdir(work)))
    status, _, err = command(["magick", path, "-auto-orient"] + args + [out])
    if status == 127:
        raise OSError("this %s has no ImageMagick (its magick command)" % app_name())
    if status or not os.path.isfile(out):
        why = " ".join(err.decode("utf-8", "replace").split())
        raise OSError("the picture can't be prepared" + (" (%s)" % why[:120] if why else ""))
    return out


def in_pieces(path, size, opts, work):
    """A picture taller than the recognition takes at full size, read in overlapping pieces."""
    w, h = size
    lines, top = [], 0
    while True:
        tall = min(PIECE, h - top)
        piece = magick(path, ["-crop", "%dx%d+0+%d" % (w, tall, top), "+repage"], work)
        here = engine(piece, opts)
        lines = overlap(lines, here, 3, max(1, len(here) * OVERLAP // tall))
        os.remove(piece)
        if top + tall >= h:
            return lines
        top += PIECE - OVERLAP


def read_picture(path, opts, work):
    """(lines, how it was read) for one picture or PDF."""
    path = plain_path(path, work)
    size = picture_size(path)
    asked = preparation(opts, size)
    is_pdf = path.lower().endswith(".pdf")
    if asked and is_pdf:
        raise OSError("the picture options don't work on a PDF")
    if asked:
        path = magick(path, asked, work)
        size = picture_size(path)
        if opts.keep_prepared:
            kept = free_name(os.path.join(DOCS, "prepared.png"))
            shutil.copyfile(path, kept)
            note("The prepared picture: " + shown_path(kept))

    def once(picture, its_size):
        if its_size and its_size[1] > ENGINE_SIDE:
            try:
                return in_pieces(picture, its_size, opts, work), "in pieces"
            except OSError as e:
                note("Read whole, not in pieces: %s." % e)
        return engine(picture, opts), ""

    lines, how = once(path, size)
    if is_pdf:
        return lines, how
    if opts.best:
        tried = [(quality(lines), lines, how or "as it is")]
        for name, args in VARIANTS:
            try:
                made = magick(path, args, work)
                got, _ = once(made, picture_size(made))
            except OSError:
                continue
            tried.append((quality(got), got, name))
        _, lines, how = max(tried, key=lambda t: t[0])
        return lines, "best: " + how
    if not lines and not asked:
        for name, args in VARIANTS:
            try:
                made = magick(path, args, work)
                lines, _ = once(made, picture_size(made))
            except OSError:
                break
            if lines:
                return lines, "second try: " + name
    return lines, how


VARIANTS = (
    ("more contrast", ["-colorspace", "Gray"] + STRETCH),
    ("twice the size", ["-colorspace", "Gray", "-resize", "200%", "-sharpen", "0x1"]),
    ("light and dark swapped", ["-colorspace", "Gray", "-channel", "RGB", "-negate", "+channel"] + STRETCH),
    ("black and white", ["-colorspace", "Gray"] + STRETCH + ["-threshold", "50%"]),
)


def quality(lines):
    """How much of a reading looks like words, numbers and addresses: more is
    better, and marks that look like nothing count against it."""
    good = bad = 0
    for word in " ".join(lines).split():
        if word[0] in "|~^_\u2018\u201a`" and len(word) > 1:
            bad += 1        # specks read as a mark in front of a word
        core = word.strip(".,;:!?()[]{}\"'*-\u2013\u2014\u2022\u201c\u201d\u2018\u2019")
        if not core:
            bad += 1 if word not in ("-", "\u2013", "\u2014", "\u2022", "&") else 0
        elif re.fullmatch(r"[$\u20ac\u00a3#+(]*\d[\d,.:/()%-]*", core) or "@" in core or "://" in core or "www." in core:
            good += len(core)
        elif re.fullmatch(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*", core):
            fine = core in ("a", "A", "I") or (len(core) > 1 and (not core.isascii() or re.search("[aeiouyAEIOUY]", core) or core.isupper()))
            mixed = core.isascii() and not (core.islower() or core.isupper() or core.istitle() or re.fullmatch(r"(?:[A-Z]?[a-z']+)+(?:[A-Z][a-z]+)*", core))
            good, bad = (good + len(core), bad) if fine and not mixed else (good, bad + len(core))
        else:
            bad += len(core)
    return good - bad


# ------------------------------------------------------------- joining readings

def key(line):
    """A line for comparing: letters and digits only, look-alikes folded."""
    return re.sub(r"[\W_]+", "", line.lower())


def alike(a, b):
    """The same line read twice, give or take a letter. Never two lines whose
    numbers differ: a line kept twice does less harm than one lost."""
    if a == b:
        return True
    if re.findall(r"\d+", a) != re.findall(r"\d+", b):
        return False
    return min(len(a), len(b)) >= 4 and abs(len(a) - len(b)) <= 3 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.85


def overlap(first, second, slack, expected=None):
    """`second` after `first`, with the lines both have at the seam once.
    Up to `slack` lines on either side of the seam may differ: a line cut in
    half, or a screen's own header and footer. `expected`: about how many
    lines the two share; it decides when several seams fit (a page that says
    the same thing over and over)."""
    if not first or not second:
        return list(first) + list(second)
    a, b = [key(x) for x in first], [key(x) for x in second]
    fits = {}           # by how far the two are shifted: (letters in common, lines, end in a, end in b)
    for i in range(max(0, len(a) - 80), len(a)):
        for j in range(min(len(b), slack + 1)):
            run = letters = 0
            while i + run < len(a) and j + run < len(b) and alike(a[i + run], b[j + run]):
                letters += len(a[i + run])
                run += 1
            if run and len(a) - i - run <= slack and letters >= 5:
                fits[i - j] = max(fits.get(i - j, (0,)), (letters, run, i + run, j + run))
    if not fits:
        return list(first) + list(second)
    best = max(fits.values())
    if expected is not None:
        several = [f for f in fits.values() if f[1] >= expected]
        if len(several) > 1:
            best = min(several, key=lambda f: f[1])
    return list(first[:best[2]]) + list(second[best[3]:])


# ------------------------------------------------------------- cleaning the text

LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st"}
BULLET = r"[\u2022\u2023\u25e6\u2043\u2219\u25aa\u25ab\u25cf\u25cb\u25a0\u25a1\u00b7\u2013\u2014*\u2610\u2611\u2612\u2713\u2714-]"


def tidy(line):
    line = unicodedata.normalize("NFC", line)
    for joined, letters in LIGATURES.items():
        line = line.replace(joined, letters)
    line = re.sub("[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad]", "", line)
    return re.sub("[ \u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]+", " ", line).strip()


def straight(line):
    return line.translate({0x2018: "'", 0x2019: "'", 0x201a: "'", 0x201c: '"', 0x201d: '"', 0x201e: '"', 0x2013: "-",
                           0x2014: "-", 0x2212: "-", 0x2026: "..."})


def joined(lines):
    """Wrapped lines as paragraphs. A line goes on into the next when it is
    about as long as the longest and doesn't end a sentence."""
    longest = max([len(x) for x in lines] or [0])
    out = []
    going = False
    for line in lines:
        starts = re.match(r"(?:%s\s|\d{1,3}[.)]\s|[A-Z][\w ]{0,24}:)" % BULLET, line)
        if going and out and not starts:
            if re.search(r"[^\W\d_]-$", out[-1]) and re.match(r"[^\W\d_]", line) and line[0].islower():
                out[-1] = out[-1][:-1] + line
            else:
                out[-1] += " " + line
        else:
            out.append(line)
        going = bool(line) and len(line) >= 0.6 * longest and not re.search(r"[.!?:;][\"')\u201d\u2019]?$", line)
    return out


def without_repeats(lines):
    def shape(line):
        return re.sub(r"\d+", "#", line.lower())
    counts = {}
    for line in lines:
        counts[shape(line)] = counts.get(shape(line), 0) + 1
    return [x for x in lines if counts[shape(x)] < 3 or len(re.findall(r"[^\W\d_]", x)) < 4]


PAGE_NUMBER = r"(?:page|p\.|pg\.?)\s*\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?|\d{1,4}\s*(?:of|/)\s*\d{1,4}|[-\u2013\u2014]\s*\d{1,4}\s*[-\u2013\u2014]"
STATUS_WORD = r"(?:\d{1,2}:\d{2}[).]?|[345]G[+A-Z]{0,3}|LTE|SOS|Wi-?Fi|\d{1,3}\s?%|[.\u2022\u00b7il|!]{2,6})"


def without_clock(lines):
    """Drops the status bar: among the first four lines, those made only of a
    clock, a network and a battery. The bar's clock has no AM or PM; a line
    with one is the page's own and stays."""
    out, bar = [], False
    for i, line in enumerate(lines):
        if i < 4 and (re.fullmatch(r"%s(?:\s+(?:%s|\d{1,3}))*" % (STATUS_WORD, STATUS_WORD), line)
                      or (bar and re.fullmatch(r"\d{1,3}", line))):
            bar = True
            continue
        out.append(line)
    return out


def fix_numbers(line):
    def mend(m):
        word = m.group(0)
        digits, letters = sum(c.isdigit() for c in word), sum(c in "OoIl|" for c in word)
        if not letters or digits < letters or re.fullmatch(r"\d+l", word):
            return word
        return word.translate({ord("O"): "0", ord("o"): "0", ord("I"): "1", ord("l"): "1", ord("|"): "1"})
    return re.sub(r"(?<![^\W\d_])[\dOoIl|](?:[\dOoIl|,.:/-]*[\dOoIl|])(?![^\W\d_])", mend, line)


ENDINGS = r"(?:com|org|net|gov|edu|io|ai|app)"


def fix_links(lines):
    out = []
    for line in lines:
        line = re.sub(r"\b(https?)\s*:\s*/\s*/\s*", lambda m: m.group(1).lower() + "://", line, flags=re.I)
        line = re.sub(r"\b(www)\s*\.\s*(?=\w)", r"\1.", line, flags=re.I)
        line = re.sub(r"([\w.+-]*\w)\s?@\s?(\w[\w-]*(?:\s?\.\s?\w[\w-]*)*?)\s?\.\s?(%s)\b" % ENDINGS,
                      lambda m: "%s@%s.%s" % (m.group(1), m.group(2).replace(" ", ""), m.group(3)), line)
        line = re.sub(r"((?:://|www\.)[\w.-]*\w)\s?\.\s?(%s)\b" % ENDINGS, r"\1.\2", line)
        line = re.sub(r"((?:://|www\.)[\w.-]+\.%s)\s?/\s?(?=\w)" % ENDINGS, r"\1/", line)
        if out and re.search(r"(?:://|www\.)\S*[/?&=_-]$", out[-1]) and re.fullmatch(r"[\w%./?&=#~+-]+", line):
            out[-1] += line
        else:
            out.append(line)
    return out


def bullets(line):
    return re.sub(r"^%s\s+(?=\S)" % BULLET, "- ", line)


def wrapped(line, width):
    out, now = [], ""
    for word in line.split(" "):
        if now and len(now) + 1 + len(word) > width:
            out.append(now)
            now = word
        else:
            now = now + " " + word if now else word
    return out + [now]


def cleaned(lines, opts):
    if not opts.raw:
        lines = [tidy(x) for x in lines]
        lines = [x for x in lines if x]
    if opts.no_clock:
        lines = without_clock(lines)
    if opts.no_page_numbers:
        lines = [x for x in lines if not re.fullmatch(PAGE_NUMBER, x.strip(), re.I)]
    if opts.no_repeats:
        lines = without_repeats(lines)
    if opts.dedupe:
        lines = [x for i, x in enumerate(lines) if i == 0 or key(x) != key(lines[i - 1]) or not key(x)]
    if opts.straight:
        lines = [straight(x) for x in lines]
    if opts.fix_links:
        lines = fix_links(lines)
    if opts.fix_numbers:
        lines = [fix_numbers(x) for x in lines]
    if opts.bullets:
        lines = [bullets(x) for x in lines]
    if opts.min:
        lines = [x for x in lines if len(x.strip()) >= opts.min]
    if opts.between:
        lines = between(lines, *opts.between)
    if opts.redact:
        lines = redacted(lines)
    if opts.join:
        lines = joined(lines)
    if opts.width:
        lines = [part for x in lines for part in wrapped(x, opts.width)]
    if opts.one_line:
        lines = [" ".join(lines)] if lines else []
    return lines


def between(lines, start, end):
    text = "\n".join(lines)
    low = text.lower()
    at = low.find(start.lower())
    if at < 0:
        return []
    at += len(start)
    stop = low.find(end.lower(), at)
    if stop < 0:
        return []
    return [x.strip() for x in text[at:stop].splitlines() if x.strip()]


# ------------------------------------------------------------- finding things

MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
MONTH = r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
MONEY = r"(?:\d{1,3}(?:,\d{3})+|\d+)"
STREET = ("Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Court|Ct|Circle|Cir|Way|Place|Pl|Parkway|Pkwy"
          "|Highway|Hwy|Terrace|Ter|Trail|Trl|Square|Sq|Loop")
STREET = "(?:%s|%s)" % (STREET, STREET.upper())


def phones(lines, _opts):
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<![\w.+-])(?:\+?1[\s.-]?)?(?:\(([2-9]\d{2})\)|([2-9]\d{2}))[\s.\u2013-]{0,3}([2-9]\d{2})[\s.\u2013-]{0,2}(\d{4})(?![\w-])", line):
            yield n, "(%s) %s-%s" % (m.group(1) or m.group(2), m.group(3), m.group(4)), m.group(0)
        for m in re.finditer(r"(?<![\w.])\+(?!1[\s.(-]?[2-9])\d[\d\s().-]{6,16}\d(?![\w-])", line):
            yield n, "+" + re.sub(r"\D", "", m.group(0)), m.group(0)


def emails(lines, _opts):
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<![\w.+-])[\w.+-]*\w@\w[\w-]*(?:\.\w[\w-]*)*\.[A-Za-z]{2,}(?![\w-])", fix_links([line])[0]):
            yield n, m.group(0).lower(), m.group(0)


def links(lines, _opts):
    for n, line in enumerate(fix_links(lines), 1):
        for m in re.finditer(r"(?<![\w@.-])(?:https?://[^\s<>\"']+|(?:[A-Za-z0-9][\w-]*\.)+(?:com|org|net|gov|edu|io|ai|app|co|us|info|dev|tv)(?![\w@-])(?:/[^\s<>\"']*)?)", line):
            value = m.group(0).rstrip(".,;:!?)]}'\"")
            yield n, value if "://" in value else "https://" + value, value


def a_date(year, month, day):
    try:
        return datetime.date(year, month, day).isoformat()
    except ValueError:
        return None


def full_year(text):
    year = int(text)
    return year if len(text) == 4 else 2000 + year if year < 70 else 1900 + year


def dates(lines, opts):
    for n, line in enumerate(lines, 1):
        found = []
        for m in re.finditer(r"(?<![\d/.-])(\d{4})([-/.])(\d{1,2})\2(\d{1,2})(?![\d/-])", line):
            found.append((m, a_date(int(m.group(1)), int(m.group(3)), int(m.group(4)))))
        for m in re.finditer(r"(?<![\d/.-])(\d{1,2})([-/.])(\d{1,2})\2(\d{4}|\d{2})(?![\d/-])", line):
            one, two = int(m.group(1)), int(m.group(3))
            month, day = (two, one) if opts.day_first else (one, two)
            found.append((m, a_date(full_year(m.group(4)), month, day)))
        for m in re.finditer(r"\b%s\s?(\d{1,2})(?:st|nd|rd|th)?(?:,?\s?(\d{4}))?(?!\d|:\d)" % MONTH, line, re.I):
            month = MONTHS.index(m.group(1)[:3].lower()) + 1
            if m.group(3):
                found.append((m, a_date(int(m.group(3)), month, int(m.group(2)))))
            elif a_date(2024, month, int(m.group(2))):
                found.append((m, "%02d-%02d" % (month, int(m.group(2)))))
        for m in re.finditer(r"(?<![\d:/.-])(\d{1,2})(?:st|nd|rd|th)?\s%s,?\s(\d{4})(?!\d)" % MONTH, line, re.I):
            found.append((m, a_date(int(m.group(3)), MONTHS.index(m.group(2)[:3].lower()) + 1, int(m.group(1)))))
        for m, value in sorted(found, key=lambda f: f[0].start()):
            if value:
                yield n, value, m.group(0).strip()


def times(lines, _opts):
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<![\d:.])(\d{1,2})(?::([0-5]\d))?(?::[0-5]\d)?(?:\s?([ap])\.?\s?m\b\.?)?(?![\d:])", line, re.I):
            hour, minute, half = int(m.group(1)), m.group(2), (m.group(3) or "").lower()
            if not minute and not half:
                continue
            if half:
                if not 1 <= hour <= 12:
                    continue
                hour = hour % 12 + (12 if half == "p" else 0)
            elif hour > 23:
                continue
            yield n, "%02d:%s" % (hour, minute or "00"), m.group(0).strip()


def amounts(lines, _opts):
    pattern = (r"(?<![\w.,])(\(?-?\s?)(?:US\$|USD\s?|\$)\s?(-?)(%s)(?:\.(\d{2}))?(?![\d%%]|[.,]\d)(\)?)"
               r"|(?<![\w.,$/:-])(-?)(\d{1,3}(?:,\d{3})+|\d+)\.(\d{2})(?![\d%%\w]|[.,/]\d)") % MONEY
    for n, line in enumerate(lines, 1):
        for m in re.finditer(pattern, line):
            if m.group(3):
                minus = "-" in m.group(1) or m.group(2) or (m.group(1).startswith("(") and m.group(5))
                number, cents = m.group(3), m.group(4) or "00"
            else:
                minus, number, cents = m.group(6), m.group(7), m.group(8)
            yield n, "%s%s.%s" % ("-" if minus else "", number.replace(",", ""), cents), m.group(0).strip()


def total(lines, opts):
    """The amount beside "total": the strongest wording, the last of its kind.
    None is guessed when no line says so."""
    ranks = ((3, r"\b(?:grand total|total due|amount due|balance due|total amount|order total|total paid)\b"),
             (2, r"(?<!sub)(?<!sub )(?<!sub-)\btotal\b"))
    best = None
    for n, line in enumerate(lines, 1):
        for rank, words in ranks:
            if not re.search(words, line, re.I) or re.search(r"\btotal (?:savings|items|saved|tax|discount)", line, re.I):
                continue
            here = list(amounts([line], opts))
            if not here and n < len(lines) and re.fullmatch(r"[^\w]*(?:USD\s?)?[$\d][\d,.\s$-]*", lines[n]):
                here = [(2, v, s) for _, v, s in amounts([lines[n]], opts)]
            if here and (best is None or rank >= best[0]):
                best = (rank, n, here[-1][1], here[-1][2])
            break
    if best:
        yield best[1:]


def summed(lines, opts):
    found = [Decimal(v) for _, v, _ in amounts(lines, opts)]
    if found:
        yield 0, "%.2f" % sum(found), "%d amount%s" % (len(found), "" if len(found) == 1 else "s")


CODE_WORDS = r"\b(?:code|passcode|otp|one[- ]time|verification|verify|2fa|security pin)\b"


def codes(lines, _opts):
    for n, line in enumerate(lines, 1):
        near = " ".join(lines[max(0, n - 2):n + 1])
        if not re.search(CODE_WORDS, near, re.I) or re.search(r"\b(?:zip|area|postal|promo|dress|bar)\s?code\b", near, re.I):
            continue
        for m in re.finditer(r"(?<![\w$.,:/#+(-])(?<!\d )(?:[A-Z]-)?(\d{3}[ -]\d{3}|\d{4,8})(?![\w%:/,-]|\.\d| ?(?:\d|minutes|hours|days))", line):
            digits = re.sub(r"\D", "", m.group(1))
            if not (len(digits) == 4 and re.search(r"\b(?:19|20)\d{2}\b", m.group(0)) and not re.search(CODE_WORDS, line, re.I)):
                yield n, digits, m.group(0)


def addresses(lines, _opts):
    street = re.compile(r"(?<![\w$.,-])\d{1,6}[A-Z]?\s+(?:[NSEW]{1,2}\.?\s+)?(?:[A-Z0-9][\w'.-]*\s+){1,4}%s\b\.?(?:,?\s*(?:Apt|APT|Unit|UNIT|Suite|SUITE|Ste|STE|Bldg|BLDG|#)\.?\s*#?\s?[\w-]+)?" % STREET)
    city = re.compile(r"([A-Za-z][A-Za-z .'-]+?),?\s+([A-Z]{2})\.?,?\s+(\d{5}(?:-\d{4})?)(?!\d)")
    for n, line in enumerate(lines, 1):
        for m in street.finditer(line):
            place = city.match(line[m.end():].lstrip(" ,"))
            if place is None and n < len(lines) and not line[m.end():].strip(" ,."):
                place = city.match(lines[n].lstrip(" ,"))
            value = m.group(0).strip()
            yield n, value + (", %s, %s %s" % place.groups() if place else ""), value


def luhn(digits):
    total_, double = 0, False
    for c in reversed(digits):
        v = int(c) * (2 if double else 1)
        total_ += v - 9 if v > 9 else v
        double = not double
    return total_ % 10 == 0


def ups_ok(code):
    values = [int(c) if c.isdigit() else (ord(c) - 63) % 10 for c in code[2:]]
    s = sum(v * (2 if i % 2 else 1) for i, v in enumerate(values[:-1]))
    return (10 - s % 10) % 10 == values[-1]


def usps_ok(code):
    s = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(code[:-1])))
    return (10 - s % 10) % 10 == int(code[-1])


def fedex_ok(code):
    s = sum(int(c) * (3, 1, 7)[i % 3] for i, c in enumerate(code[:11]))
    return s % 11 % 10 == int(code[11])


def tracking(lines, _opts):
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<!\w)1Z(?:\s?[0-9A-Z]){16}(?!\w)", line):
            code = m.group(0).replace(" ", "")
            if ups_ok(code):
                yield n, "UPS " + code, m.group(0)
        for m in re.finditer(r"(?<![\w-])9(?:\s?\d){19,21}(?![\w-])", line):
            code = m.group(0).replace(" ", "")
            if len(code) in (20, 22) and usps_ok(code):
                yield n, "USPS " + code, m.group(0)
        for m in re.finditer(r"(?<![\w-])\d{4}\s?\d{4}\s?\d{4}(?!\s?\d|[\w-])", line):
            code = m.group(0).replace(" ", "")
            if fedex_ok(code) and re.search(r"fedex|track", " ".join(lines[max(0, n - 3):n + 1]), re.I):
                yield n, "FedEx " + code, m.group(0)


def handles(lines, _opts):
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<![\w@.])(@[A-Za-z0-9_][\w.]{1,29}|#[A-Za-z]{2}\w{0,48})", line):
            value = m.group(1).rstrip(".")
            yield n, value, value


def refs(lines, _opts):
    kinds = r"(invoice|order|case|docket|account|acct|claim|policy|confirmation|reference|ref|ticket|member|permit|suit|check|loan)"
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"\b%s\s*(?:(?:no|num|number|id)\b\.?\s*[:#]{0,2}|[:#]{1,2})\s*#?\s*([A-Z0-9][A-Z0-9/-]{2,}[A-Z0-9])\b" % kinds, line, re.I):
            if re.search(r"\d", m.group(2)):
                kind = {"acct": "account", "ref": "reference"}.get(m.group(1).lower(), m.group(1).lower())
                yield n, "%s %s" % (kind, m.group(2)), m.group(0)


def fields(lines, _opts):
    for n, line in enumerate(lines, 1):
        m = re.fullmatch(r"([A-Z][A-Za-z0-9 /&'()#.-]{1,34}?)\s?:(?!//|\d\d\b)\s*(.*)", line)
        if not m:
            continue
        value = m.group(2).strip()
        if not value and n < len(lines) and not re.match(r"[A-Z][\w /&'()#.-]{1,34}:", lines[n]):
            value = lines[n].strip()
        if value:
            yield n, "%s: %s" % (m.group(1).strip(), value), line


def vin_ok(code):
    values = dict(zip("ABCDEFGHJKLMNPRSTUVWXYZ", (1, 2, 3, 4, 5, 6, 7, 8, 1, 2, 3, 4, 5, 7, 9, 2, 3, 4, 5, 6, 7, 8, 9)))
    weights = (8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2)
    s = sum((int(c) if c.isdigit() else values[c]) * w for c, w in zip(code, weights)) % 11
    return code[8] == ("X" if s == 10 else str(s))


def vins(lines, _opts):
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<!\w)[A-Z0-9]{17}(?!\w)", line):
            code = m.group(0).translate({ord("O"): "0", ord("Q"): "0", ord("I"): "1"})
            if re.search("[A-Z]", code) and re.search(r"\d", code) and vin_ok(code):
                yield n, code, m.group(0)


def todo(lines, _opts):
    for n, line in enumerate(lines, 1):
        m = re.match(r"(\[[ xX]?\]|%s|\d{1,3}[.)])\s+(\S.*)" % BULLET, line)
        if m:
            done = m.group(1) in ("[x]", "[X]", "\u2611", "\u2612", "\u2713", "\u2714")
            yield n, "[%s] %s" % ("x" if done else " ", m.group(2)), line


FINDERS = (("phones", phones), ("emails", emails), ("links", links), ("dates", dates), ("times", times), ("amounts", amounts),
           ("total", total), ("sum", summed), ("codes", codes), ("addresses", addresses), ("tracking", tracking),
           ("handles", handles), ("refs", refs), ("fields", fields), ("vins", vins), ("todo", todo))


def cards(line):
    for m in re.finditer(r"(?<![\w-])\d(?:[ -]?\d){12,18}(?![\w-])", line):
        digits = re.sub(r"\D", "", m.group(0))
        if luhn(digits) and digits[0] in "23456":
            yield m


def redacted(lines):
    """The lines with what identifies a person blanked. Sign-in codes are
    found with their neighbours, so all of it is looked up before any is cut."""
    cut = [[] for _ in lines]
    for name, finder in (("code", codes), ("phone", phones)):
        for n, _, shown in finder(lines, None):
            cut[n - 1].append((shown, name))
    out = []
    for i, line in enumerate(lines):
        line = re.sub(r"(?<![\w.+-])[\w.+-]*\w\s?@\s?\w[\w-]*(?:\s?\.\s?\w[\w-]*)*\s?\.\s?(?:%s|[a-z]{2,4})\b" % ENDINGS, "[email]", line, flags=re.I)
        for m in reversed(list(cards(line))):
            line = line[:m.start()] + "[card]" + line[m.end():]
        line = re.sub(r"(?<![\w-])\d{3}([- ])\d{2}\1\d{4}(?![\w-])", "[SSN]", line)
        for shown, name in cut[i]:
            line = line.replace(shown, "[%s]" % name)
        out.append(line)
    return out


# ------------------------------------------------------------- searching

LOOKALIKE = (("rn", "m"), ("vv", "w"), ("cl", "d"))


def folded(text):
    """Letters that recognition mixes up, made the same. A figure stays
    recognizable: 0 becomes a capital O where the letter becomes a small one."""
    text = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))
    for a, b in LOOKALIKE:
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text.translate({ord("0"): "O", ord("1"): "L", ord("i"): "l", ord("|"): "l", ord("!"): "l",
                                               ord("5"): "S", ord("8"): "B", ord("\u2019"): "'"})).strip()


def nearly(want, line):
    """Whether `line` has `want`, give or take a misread letter in every six.
    A different figure is never a misreading: 2002 is not 1001."""
    want, line = folded(want), folded(line).lower()
    if want.lower() in line:
        return True
    slips = len(want) // 6
    if not slips:
        return False
    # The least edits that turn `want` into some stretch of `line`.
    row = [0] * (len(line) + 1)
    for c in want:
        dear = 100 if c.isdigit() or c.isupper() else 1
        last, row = row, [row[0] + dear]
        for j, d in enumerate(line, 1):
            row.append(min(last[j] + dear, row[j - 1] + 1, last[j - 1] + (0 if c.lower() == d else dear)))
    return min(row) <= slips


def matcher(text, opts):
    if opts.regex:
        try:
            pattern = re.compile(text, re.I)
        except re.error as e:
            raise Stop("That pattern isn't valid: %s." % e) from None
        return lambda line: bool(pattern.search(line))
    if opts.near:
        return lambda line: nearly(text, line)
    low = text.lower()
    return lambda line: low in line.lower()


def searched(lines, opts):
    """(line number, line, whether it is a match) for --find, --not and --context."""
    hits = None
    if opts.find is not None:
        has = matcher(opts.find, opts)
        hits = [has(x) for x in lines]
    if opts.without is not None:
        has = matcher(opts.without, opts)
        hits = [(hits is None or hits[i]) and not has(x) for i, x in enumerate(lines)]
    if hits is None:
        return [(n, x, True) for n, x in enumerate(lines, 1)]
    return [(n, x, hits[n - 1]) for n, x in enumerate(lines, 1)
            if any(hits[max(0, n - 1 - opts.context):n + opts.context])]


# ------------------------------------------------------------- saved readings

def saved():
    try:
        with open(SAVED, encoding="utf-8") as f:
            kept = json.load(f)
    except (OSError, ValueError):
        return []
    return [r for r in kept if isinstance(r, dict) and isinstance(r.get("lines"), list) and isinstance(r.get("id"), str)] \
        if isinstance(kept, list) else []


def save(reading):
    kept = [reading] + [r for r in saved() if r["id"] != reading["id"]]
    try:
        os.makedirs(HOME, exist_ok=True)
        fd = os.open(SAVED + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(kept[:KEPT], f, ensure_ascii=False)
        os.replace(SAVED + ".new", SAVED)
    except OSError as e:
        note("This reading wasn't saved: %s." % (e.strerror or e))


def reading_id(path, opts):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    how = [opts.lang, opts.fast, opts.best] + [getattr(opts, name) for name in PREPARED]
    h.update(json.dumps(how).encode())
    return h.hexdigest()


PREPARED = ("gray", "invert", "contrast", "sharpen", "bigger", "bw", "straighten", "denoise", "rotate", "crop", "part",
            "no_bars", "border", "flatten")


# ------------------------------------------------------------- the screen, through iCTRL

def rpc(method, params=None):
    """One iCTRL call through the client the setup installed; its result."""
    client = os.path.join(ICTRL, "ictrl_rpc.py")
    if not os.path.isfile(client):
        raise Stop("Reading the screen needs the iCTRL runner, which isn't set up here.\n"
                   "Pictures work without it: ictrl-ocr last")
    kept, home, out = sys.argv, os.environ.get("HOME"), io.StringIO()
    sys.argv = [client, "--host", RUNNER, "call", method, json.dumps(params or {})]
    os.environ["HOME"] = ICTRL
    failed = None
    try:
        with contextlib.redirect_stdout(out):
            runpy.run_path(client, run_name="__main__")
    except SystemExit as e:
        failed = None if e.code in (None, 0) else e.code
    except Exception as e:
        failed = "%s: %s" % (type(e).__name__, e)
    finally:
        sys.argv = kept
        if home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = home
    text = out.getvalue()
    try:
        answer = json.loads(text[text.index("{"):])
    except ValueError:
        answer = None
    if isinstance(answer, dict) and isinstance(answer.get("result"), dict) and failed is None:
        return answer["result"]
    why = answer["error"].get("message") if isinstance(answer, dict) and isinstance(answer.get("error"), dict) else failed
    raise Stop("The iCTRL runner didn't do it (%s).\nTo see what is missing: ictrl-setup doctor" % " ".join(str(why or "no answer").split())[:160])


def screen_boxes():
    items = rpc("screen_text").get("items") or []
    return [{"text": str(i.get("label") or ""), "x": float(i.get("x") or 0), "y": float(i.get("y") or 0),
             "w": float(i.get("width") or 0), "h": float(i.get("height") or 0),
             "cx": float(i.get("center_x") or 0), "cy": float(i.get("center_y") or 0)} for i in items if isinstance(i, dict)]


def in_rows(boxes):
    """Boxes side by side on one line, left to right, the lines top to bottom."""
    rows = []
    for box in sorted(boxes, key=lambda b: b["cy"]):
        if rows and abs(rows[-1][0]["cy"] - box["cy"]) <= max(4, 0.5 * min(rows[-1][0]["h"], box["h"])):
            rows[-1].append(box)
        else:
            rows.append([box])
    return [[b["text"] for b in sorted(row, key=lambda b: b["x"])] for row in rows]


def read_screen(opts):
    if opts.app:
        rpc("launch_app", {"bundle_id": opts.app})
    try:
        if opts.pages:
            answer = rpc("collect", {"source": "ocr", "pages": opts.pages, "fresh": True})
            return [str(i.get("text") or "") for i in answer.get("items") or [] if isinstance(i, dict)], ""
        boxes = screen_boxes()
    finally:
        if opts.app:
            with contextlib.suppress(Stop):
                rpc("launch_app", {"bundle_id": ASHELL_ID})
    if opts.rows:
        return ["\t".join(row) for row in in_rows(boxes)], ""
    return [b["text"] for b in boxes], ""


def on_screen(text, opts):
    """The boxes whose text matches: whole labels first."""
    has = matcher(text, opts)
    boxes = [b for b in screen_boxes() if has(b["text"])]
    whole = [b for b in boxes if key(b["text"]) == key(text)]
    return whole or boxes


def tap(text, opts):
    if opts.app:
        rpc("launch_app", {"bundle_id": opts.app})
    found = on_screen(text, opts)
    if not found:
        say("\"%s\" is not on the screen." % text)
        return 1
    if opts.nth is None and len(found) > 1:
        say("\"%s\" is there %d times. Nothing was tapped. Say which:" % (text, len(found)))
        for n, b in enumerate(found, 1):
            say("  --nth %d  %s  (at %d, %d)" % (n, b["text"], b["cx"], b["cy"]))
        return 1
    at = (opts.nth or 1) - 1
    if not 0 <= at < len(found):
        say("There are only %d of those. Nothing was tapped." % len(found))
        return 1
    rpc("tap", {"x": found[at]["cx"], "y": found[at]["cy"]})
    say("Tapped \"%s\" at %d, %d." % (found[at]["text"], found[at]["cx"], found[at]["cy"]))
    return 0


def wait(text, seconds, opts):
    if opts.app:
        rpc("launch_app", {"bundle_id": opts.app})
    end = time.time() + seconds
    while True:
        if on_screen(text, opts):
            say("\"%s\" is on the screen." % text)
            return 0
        if time.time() >= end:
            say("\"%s\" did not appear within %g seconds." % (text, seconds))
            return 1
        time.sleep(min(1.0, max(0.05, end - time.time())))


# ------------------------------------------------------------- the sources

def natural(name):
    return [(0, int(p), "") if p.isdigit() else (1, 0, p.lower()) for p in re.split(r"(\d+)", name) if p]


def folder_pictures(folder, deep):
    found = []
    for base, inside, names in os.walk(folder):
        inside[:] = sorted((d for d in inside if not d.startswith(".")), key=natural) if deep else []
        found += [os.path.join(base, n) for n in sorted(names, key=natural)
                  if n.lower().endswith(PICTURES) and not n.startswith(".")]
    return found


def newest(count):
    found = [p for folder in (DOCS, os.path.join(DOCS, "Inbox")) if os.path.isdir(folder) for p in folder_pictures(folder, False)]
    found = [p for p in found if os.path.basename(p) != "prepared.png"]
    return sorted(found, key=os.path.getmtime)[-count:]


def tls_context():
    context = ssl.create_default_context()
    if not context.get_ca_certs():
        with contextlib.suppress(ImportError, OSError):
            import certifi
            context = ssl.create_default_context(cafile=certifi.where())
    return context


def fetched(url, work):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" and parts.hostname != "127.0.0.1":
        raise OSError("only https addresses")
    limit = 40 << 20
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "ictrl-ocr/" + VERSION})
        with urllib.request.urlopen(request, timeout=30, context=tls_context()) as r:
            kind, body = r.headers.get_content_type(), r.read(limit + 1)
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise OSError("it can't be fetched (%s)" % " ".join(str(getattr(e, "reason", None) or e).split())) from None
    if len(body) > limit:
        raise OSError("it is larger than 40 MB")
    end = os.path.splitext(parts.path)[1].lower()
    if end not in PICTURES:
        end = {"image/png": ".png", "image/jpeg": ".jpg", "image/heic": ".heic", "image/webp": ".webp", "image/gif": ".gif",
               "application/pdf": ".pdf"}.get(kind)
    if not end or kind.startswith("text/"):
        raise OSError("that address isn't a picture (%s)" % kind)
    path = os.path.join(work, "web-%d%s" % (len(os.listdir(work)), end))
    with open(path, "wb") as f:
        f.write(body)
    return path


def unzipped(path, work):
    """The pictures in a .zip, written under names made here: a name inside
    the archive can't choose where a file goes."""
    out, room = [], 300 << 20
    try:
        with zipfile.ZipFile(path) as z:
            names = [i for i in z.infolist() if i.filename.lower().endswith(PICTURES)
                     and not os.path.basename(i.filename).startswith(".") and not i.filename.startswith("__MACOSX")]
            for info in sorted(names, key=lambda i: natural(i.filename)):
                with z.open(info) as f:
                    body = f.read(room + 1)
                room -= len(body)
                if room < 0:
                    raise OSError("the pictures in it are larger than 300 MB")
                made = os.path.join(work, "zip-%d%s" % (len(os.listdir(work)), os.path.splitext(info.filename)[1].lower()))
                with open(made, "wb") as f:
                    f.write(body)
                out.append((os.path.basename(path) + "/" + os.path.basename(info.filename), "picture", made))
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError) as e:
        raise OSError("this .zip can't be opened (%s)" % e) from None
    if not out:
        raise OSError("there is no picture in this .zip")
    return out


def since(text):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([mhd])", text.strip().lower())
    if not m:
        raise Stop("--since takes a number and m, h or d: 30m, 2h, 7d.")
    return time.time() - float(m.group(1)) * {"m": 60, "h": 3600, "d": 86400}[m.group(2)]


def sources(words, opts, work, failed):
    """[(name to show, "picture"/"text"/"screen", path or lines)] for the
    words typed. A source that can't be had is put in `failed`."""
    out, i, after = [], 0, since(opts.since) if opts.since else None

    def add(name, path):
        if after is None or os.path.getmtime(path) >= after:
            out.append((name, "picture", path))
    while i < len(words):
        word = words[i]
        i += 1
        if word == "last" and not os.path.exists(word):
            count = 1
            if i < len(words) and re.fullmatch(r"\d{1,3}", words[i]) and not os.path.exists(words[i]):
                count = int(words[i])
                i += 1
            found = newest(count) if count else []
            if not found:
                failed.append(("last", "there is no picture in Documents"))
            for path in found:
                add(os.path.basename(path), path)
            continue
        if word == "screen" and not os.path.exists(word):
            out.append(("screen", "screen", None))
            continue
        if word == "clip" and not os.path.exists(word):
            status, text, _ = command(["pbpaste"], timeout=30)
            if status == 127 or not text.strip():
                failed.append(("clip", "there is no text on the clipboard"))
            else:
                out.append(("clipboard", "text", text.decode("utf-8", "replace").splitlines()))
            continue
        if word == "-":
            out.append(("piped text", "text", sys.stdin.read().splitlines()))
            continue
        try:
            if re.match(r"https?://", word, re.I):
                out.append((word, "picture", fetched(word, work)))
                continue
            path = os.path.expanduser(word)
            if not os.path.exists(path) and not os.path.isabs(path) and os.path.exists(os.path.join(DOCS, path)):
                path = os.path.join(DOCS, path)
            low = path.lower()
            if os.path.isdir(path):
                found = folder_pictures(path, opts.deep)
                if not found:
                    raise OSError("there is no picture in this folder")
                for picture in found:
                    add(os.path.relpath(picture, path), picture)
            elif not os.path.exists(path):
                raise OSError("there is no such file")
            elif low.endswith(".zip"):
                out += unzipped(path, work)
            elif low.endswith((".txt", ".md", ".log", ".csv")):
                with open(path, encoding="utf-8-sig", errors="replace") as f:
                    out.append((os.path.basename(path), "text", f.read().splitlines()))
            else:
                add(os.path.basename(path), path)
        except OSError as e:
            failed.append((word, e.strerror or str(e)))
    return out


def read_all(words, opts, work, failed):
    """[{file, lines, how}] for everything typed; what can't be read goes in `failed`."""
    out = []
    keep = not (opts.private or opts.redact)
    for name, kind, what in sources(words, opts, work, failed):
        began = time.time()
        try:
            if kind == "text":
                lines, how = what, ""
            elif kind == "screen":
                lines, how = read_screen(opts)
            else:
                made = reading_id(what, opts)
                old = next((r for r in saved() if r["id"] == made), None) if keep and not (opts.again or opts.keep_prepared) else None
                if old:
                    lines, how = [str(x) for x in old["lines"]], "read before"
                else:
                    lines, how = read_picture(what, opts, work)
                    if keep:
                        save({"id": made, "file": name, "when": int(time.time()), "lines": lines})
        except OSError as e:
            failed.append((name, e.strerror or str(e)))
            continue
        out.append({"file": name, "lines": lines, "how": how, "seconds": round(time.time() - began, 2)})
    return out


# ------------------------------------------------------------- what comes out

def shown_path(path):
    path = os.path.abspath(path)
    return "Documents/" + os.path.relpath(path, DOCS) if path.startswith(os.path.abspath(DOCS) + os.sep) else path


def free_name(path):
    base, end = os.path.splitext(path)
    n = 2
    while os.path.exists(path):
        path = "%s-%d%s" % (base, n, end)
        n += 1
    return path


def stats(lines):
    words = " ".join(lines).split()
    letters = sum(len(w) for w in words)
    clean = 0 if not letters else max(0, min(100, round(100 * quality(lines) / letters)))
    return {"lines": len(lines), "words": len(words), "characters": sum(len(x) for x in lines), "clean_percent": clean}


def finds(lines, names, opts):
    """[{kind, value, shown, line}], each value once per kind."""
    out = []
    for name, finder in FINDERS:
        if name not in names:
            continue
        seen = set()
        for n, value, shown in finder(lines, opts):
            if value not in seen or name in ("amounts", "todo", "fields"):
                seen.add(value)
                out.append({"kind": name, "value": value, "shown": shown, "line": n})
    return out


def pretty(found):
    kind, value = found["kind"], found["value"]
    if kind in ("amounts", "total", "sum"):
        value = "%s$%s" % ("-" if value.startswith("-") else "", "{:,.2f}".format(abs(Decimal(value))))
        return value + (" (%s)" % found["shown"] if kind == "sum" else "")
    if kind in ("dates", "times") and found["shown"] != value:
        return "%s (%s)" % (value, found["shown"])
    return value


def rendered(readings, names, opts):
    """The whole result as text in the format asked for."""
    asked = [n for n, _ in FINDERS if n in names]
    if opts.json:
        out = []
        for r in readings:
            item = {"file": r["file"], "how": r["how"], "seconds": r["seconds"]}
            if asked:
                item["found"] = {n: [{k: f[k] for k in ("value", "shown", "line")} for f in r["found"] if f["kind"] == n] for n in asked}
            else:
                item["lines"] = [{"line": n, "text": x} for n, x, hit in r["picked"] if hit]
                item["text"] = "\n".join(x for _, x, hit in r["picked"] if hit)
            if opts.stats:
                item["stats"] = stats(r["lines"])
            out.append(item)
        return json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    if opts.csv:
        buffer = io.StringIO()
        sheet = csv.writer(buffer, lineterminator="\n")
        sheet.writerow(["file", "kind", "value", "as_written", "line"] if asked else ["file", "line", "text"])
        for r in readings:
            if asked:
                sheet.writerows([r["file"], f["kind"], cell(f["value"]), cell(f["shown"]), f["line"] or ""] for f in r["found"])
            else:
                sheet.writerows([r["file"], n, cell(x)] for n, x, hit in r["picked"] if hit)
        return buffer.getvalue()
    if opts.html:
        parts = [("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
                 "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n<title>What the pictures say</title>\n"
                 "<style>:root{color-scheme:light dark}body{font:17px/1.5 -apple-system,system-ui,sans-serif;max-width:40rem;"
                 "margin:0 auto;padding:1.25rem}h2{font-size:1.1rem;margin:1.5rem 0 .25rem}p{margin:.15rem 0}</style>\n</head>\n<body>\n")]
        for r in readings:
            parts.append("<h2>%s</h2>\n" % html.escape(r["file"]))
            for text in plain_lines(r, asked, opts):
                parts.append("<p>%s</p>\n" % html.escape(text))
        return "".join(parts) + "</body>\n</html>\n"
    out = []
    names_shown = opts.names or len(readings) > 1
    for r in readings:
        body = plain_lines(r, asked, opts)
        if opts.count:
            out.append("%s%d" % (r["file"] + ": " if names_shown else "", len(r["found"]) if asked else sum(1 for _, _, hit in r["picked"] if hit)))
            continue
        if opts.md:
            out += ["## " + r["file"], ""] + (["- " + x for x in body] if asked else [x + "  " for x in body]) + [""]
        else:
            if names_shown:
                out += [""] * bool(out) + ["== %s ==" % r["file"]]
            out += body
        if opts.stats:
            s = stats(r["lines"])
            out.append("(%d lines, %d words, %d characters; looks %d%% clean%s; %.1f s)" % (
                s["lines"], s["words"], s["characters"], s["clean_percent"], "; " + r["how"] if r["how"] else "", r["seconds"]))
    return "\n".join(out).rstrip("\n") + "\n" if out else ""


def cell(text):
    """A value that a spreadsheet won't take for a formula."""
    return "'" + text if re.match(r"[=+@\t]|-(?!\d+(?:\.\d+)?$)", text) else text


def plain_lines(r, asked, opts):
    if asked:
        many = len(asked) > 1
        out = []
        for name in asked:
            found = [f for f in r["found"] if f["kind"] == name]
            if many and found:
                out.append(name.upper())
            out += [("  " if many else "") + pretty(f) for f in found]
        return out
    out, last = [], None
    for n, text, hit in r["picked"]:
        if last is not None and n > last + 1 and opts.context:
            out.append("...")
        last = n
        out.append(("%d%s " % (n, ":" if hit else "-") if opts.numbers else "") + text)
    return out


def card(name, found):
    """A contact card (vCard 3.0) with every phone and e-mail found."""
    def safe(text):
        return re.sub(r"([\\;,])", r"\\\1", " ".join(text.split()))
    words = name.split()
    out = ["BEGIN:VCARD", "VERSION:3.0", "N:%s;%s;;;" % (safe(" ".join(words[1:])), safe(words[0])), "FN:" + safe(name)]
    for f in found:
        if f["kind"] == "phones":
            digits = re.sub(r"\D", "", f["value"])
            out.append("TEL;TYPE=CELL:" + (f["value"] if f["value"].startswith("+") else "+1" + digits))
        elif f["kind"] == "emails":
            out.append("EMAIL:" + safe(f["value"]))
    return "\r\n".join(out + ["END:VCARD"]) + "\r\n"


def written(path, how, text):
    try:
        with open(path, how, encoding="utf-8", newline="") as f:
            f.write(text)
    except OSError as e:
        raise Stop("%s can't be written: %s." % (shown_path(path), e.strerror or e)) from None


def deliver(text, opts):
    """To a file, the clipboard, the loudspeaker or the screen."""
    if opts.out:
        path = free_name(os.path.join(DOCS, os.path.expanduser(opts.out)))
        written(path, "w", text)
        say("Saved: " + shown_path(path))
    if opts.append:
        path = os.path.join(DOCS, os.path.expanduser(opts.append))
        written(path, "a", text)
        say("Added to: " + shown_path(path))
    if opts.copy:
        status, _, _ = command(["pbcopy"], data=text.encode(), timeout=30)
        if status:
            raise Stop("The clipboard can't be reached from here.")
        say("Copied: %d line%s." % (text.count("\n"), "" if text.count("\n") == 1 else "s"))
    if not (opts.out or opts.append or opts.copy):
        sys.stdout.write(text)
        sys.stdout.flush()


def aloud(text, work):
    path = os.path.join(work, "say.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    if command(["say", "-f", path])[0]:
        raise Stop("It can't be read aloud here.")


# ------------------------------------------------------------- the commands

def options():
    p = argparse.ArgumentParser(prog="ictrl-ocr", add_help=False, allow_abbrev=False, usage="ictrl-ocr SOURCE ... [options]")
    p.add_argument("words", nargs="*")
    on = ("help", "version", "deep", "fast", "best", "again", "private", "gray", "invert", "contrast", "sharpen", "straighten",
          "denoise", "no-bars", "border", "flatten", "keep-prepared", "raw", "straight", "join", "dedupe", "no-clock", "no-repeats",
          "no-page-numbers", "fix-numbers", "fix-links", "bullets", "stitch", "one-line", "day-first", "rows", "everything", "near",
          "regex", "count", "json", "csv", "md", "html", "copy", "names", "numbers", "stats", "say", "redact", "yes")
    for name in on + tuple(n for n, _ in FINDERS):
        p.add_argument("--" + name, action="store_true")
    p.add_argument("-h", dest="help", action="store_true")
    p.add_argument("--lang", default="en")
    for name in ("since", "app", "find", "out", "append", "contact"):
        p.add_argument("--" + name)
    p.add_argument("--not", dest="without")
    p.add_argument("--between", nargs=2)
    p.add_argument("--part", choices=sorted(PARTS))
    p.add_argument("--crop", type=box)
    p.add_argument("--rotate", type=whole(-360, 360), default=0)
    p.add_argument("--bigger", type=ratio)
    p.add_argument("--bw", type=whole(1, 99), nargs="?", const=50)
    p.add_argument("--pages", type=whole(1, 8), default=0)
    p.add_argument("--min", type=whole(1, 1000), default=0)
    p.add_argument("--width", type=whole(10, 1000), default=0)
    p.add_argument("--context", type=whole(0, 100), default=0)
    p.add_argument("--nth", type=whole(1, 1000))
    return p


def whole(low, high):
    def read(text):
        if not re.fullmatch(r"-?\d{1,6}", text) or not low <= int(text) <= high:
            raise argparse.ArgumentTypeError("a whole number from %d to %d" % (low, high))
        return int(text)
    return read


def ratio(text):
    if not re.fullmatch(r"\d(?:\.\d+)?", text) or not 1 <= float(text) <= 4:
        raise argparse.ArgumentTypeError("a number from 1 to 4")
    return float(text)


def box(text):
    if not re.fullmatch(r"\d{1,6},\d{1,6},\d{1,6},\d{1,6}", text):
        raise argparse.ArgumentTypeError("X,Y,W,H in pixels, such as 0,200,1206,900")
    values = tuple(int(x) for x in text.split(","))
    if not values[2] or not values[3]:
        raise argparse.ArgumentTypeError("a width and a height above 0")
    return values


def parsed(argv):
    """The options, or a Stop with argparse's one-line complaint."""
    p = options()

    def complain(message):
        message = re.sub(r"^argument (?:--?[\w-]+/)?(--?[\w-]+): ", r"\1 takes ", message.replace("expected one argument", "something after it")
                         .replace("expected 2 arguments", "two phrases after it"))
        raise Stop("%s\nEvery option: ictrl-ocr --help" % (message[:1].upper() + message[1:]))
    p.error = complain
    # A negative number and a lone "-" are values here, not options.
    opts = p.parse_intermixed_args(argv)
    if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*(?:,[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*)*", opts.lang):
        raise Stop("--lang takes codes such as en or en,es.")
    if sum(map(bool, (opts.json, opts.csv, opts.md, opts.html))) > 1:
        raise Stop("One of --json, --csv, --md and --html at a time.")
    return opts


def show_features():
    say(FEATURES.strip())
    return 0


def show_help():
    say(__doc__.strip())
    say()
    say(FEATURES.strip())
    return 0


def search(words, opts):
    if not words:
        raise Stop("Say what to look for: ictrl-ocr search rent")
    has = matcher(" ".join(words), opts)
    found = 0
    for r in saved():
        lines = [tidy(str(x)) for x in r["lines"]]
        hits = [(n, x) for n, x in enumerate(lines, 1) if has(x)]
        if not hits:
            continue
        found += 1
        say("%s  %s" % (time.strftime("%Y-%m-%d", time.localtime(int(r.get("when") or 0))), r.get("file")))
        for n, x in hits[:5]:
            say("  %d: %s" % (n, x))
        if len(hits) > 5:
            say("  and %d more" % (len(hits) - 5))
    if not found:
        say("Nothing read before has that.")
    return 0 if found else 1


def compare(words, opts, work):
    if len(words) != 2:
        raise Stop("Compare takes two pictures: ictrl-ocr compare old.png new.png")
    failed, readings = [], []
    for word in words:
        readings += read_all([word], opts, work, failed)[:1]
    if failed or len(readings) != 2:
        for name, why in failed:
            note("%s: %s." % (name, why))
        return 2
    a, b = [cleaned(r["lines"], opts) for r in readings]
    changes = 0
    match = difflib.SequenceMatcher(None, [key(x) for x in a], [key(x) for x in b], autojunk=False)
    for kind, i, j, k, m in match.get_opcodes():
        if kind == "equal":
            continue
        changes += 1
        for x in a[i:j]:
            say("- " + x)
        for x in b[k:m]:
            say("+ " + x)
    if not changes:
        say("They say the same.")
    return 1 if changes else 0


def rename(words, opts, work):
    failed = []
    if not words:
        raise Stop("Say which: ictrl-ocr rename photo1.png photo2.png")
    todo_, taken = [], set()
    for name, kind, path in sources(words, opts, work, failed):
        if kind != "picture" or path.startswith(work):
            failed.append((name, "only files on this iPhone can be renamed"))
            continue
        try:
            lines = without_clock([tidy(x) for x in read_picture(path, opts, work)[0]])
        except OSError as e:
            failed.append((name, e.strerror or str(e)))
            continue
        first = next((x for x in lines if len(re.findall(r"[^\W\d_]", x)) >= 3), "")
        title = re.sub(r"\s+", " ", re.sub(r"[^\w .-]", " ", first)).strip(" .-")[:50].strip(" .-")
        if not title:
            say("%s: no text to name it by" % name)
            continue
        folder, end = os.path.dirname(os.path.abspath(path)), os.path.splitext(path)[1]
        if title + end == os.path.basename(path):
            continue
        new, n = os.path.join(folder, title + end), 2
        while os.path.exists(new) or new in taken:
            new = os.path.join(folder, "%s-%d%s" % (title, n, end))
            n += 1
        taken.add(new)
        todo_.append((path, new))
    for old, new in todo_:
        say("%s -> %s" % (os.path.basename(old), os.path.basename(new)))
        if opts.yes:
            os.rename(old, new)
    for name, why in failed:
        note("%s: %s." % (name, why))
    if todo_ and not opts.yes:
        say("Nothing is renamed yet. To do it, add --yes")
    return 2 if failed else 0 if todo_ else 1


def forget():
    count = len(saved())
    for path in (SAVED, SAVED + ".new"):
        with contextlib.suppress(FileNotFoundError):
            os.remove(path)
    say("%d saved reading%s deleted." % (count, "" if count == 1 else "s") if count else "There were no saved readings.")
    return 0


def read(words, opts, work):
    if not words:
        raise Stop("Say what to read: ictrl-ocr last, or ictrl-ocr photo.png\nEvery option: ictrl-ocr --help")
    failed = []
    readings = read_all(words, opts, work, failed)
    if opts.stitch and len(readings) > 1:
        whole_ = []
        for r in readings:
            whole_ = overlap(whole_, without_clock([tidy(x) for x in r["lines"]]), 6)
        readings = [{"file": "%d pictures" % len(readings), "lines": whole_, "how": "stitched", "seconds": sum(r["seconds"] for r in readings)}]
    names = [n for n, _ in FINDERS if opts.everything or getattr(opts, n)]
    anything = False
    for r in readings:
        r["lines"] = cleaned(r["lines"], opts)
        r["picked"] = searched(r["lines"], opts)
        # The finders look through the lines --find or --not left, or all of them.
        some = [x for _, x, hit in r["picked"] if hit] if opts.find is not None or opts.without is not None else r["lines"]
        r["found"] = finds(some, names + ([n for n in ("phones", "emails") if n not in names] if opts.contact else []), opts)
        anything = anything or bool(r["found"] if names or opts.contact else any(hit for _, _, hit in r["picked"]))
    if opts.contact is not None:
        everyone = [f for r in readings for f in r["found"] if f["kind"] in ("phones", "emails")]
        if not opts.contact.strip():
            raise Stop("--contact takes the name for the card: --contact \"Ann Example\"")
        if everyone:
            title = re.sub(r"\s+", " ", re.sub(r"[^\w .-]", " ", opts.contact)).strip(" .") or "contact"
            path = free_name(os.path.join(DOCS, title + ".vcf"))
            once = {(f["kind"], f["value"]): f for f in everyone}
            written(path, "w", card(opts.contact, once.values()))
            for (_, value) in once:
                say(value)
            say("Contact card: %s" % shown_path(path))
            say("Open it in the Files app to add it to Contacts.")
        elif readings:
            say("No phone number or e-mail address was found, so no card was made.")
    elif readings:
        text = rendered(readings, names, opts)
        if anything or opts.json or opts.csv or opts.count:
            deliver(text, opts)
            if opts.say:
                aloud("\n".join(x for r in readings for x in plain_lines(r, names, opts)), work)
        else:
            note("No text was found." if not any(r["lines"] for r in readings) else "Nothing like that was found.")
    for name, why in failed:
        note("%s: %s." % (name, why))
    return 2 if failed else 0 if anything else 1


def main(argv):
    work = tempfile.mkdtemp(prefix="ictrl-ocr-")
    try:
        opts = parsed(argv)
        words = opts.words
        if opts.version:
            say("ictrl-ocr " + VERSION)
            return 0
        first = words[0] if words and not os.path.exists(words[0]) else ""
        if opts.help or first == "help":
            return show_help()
        if first == "features":
            return show_features()
        if first == "search":
            return search(words[1:], opts)
        if first == "compare":
            return compare(words[1:], opts, work)
        if first == "rename":
            return rename(words[1:], opts, work)
        if first == "forget":
            return forget()
        if first == "tap":
            if len(words) < 2:
                raise Stop("Say what to tap: ictrl-ocr tap \"Settings\"")
            return tap(" ".join(words[1:]), opts)
        if first == "wait":
            seconds = 20.0
            if len(words) > 2 and re.fullmatch(r"\d{1,3}(?:\.\d+)?", words[-1]):
                seconds = float(words.pop())
            if len(words) < 2:
                raise Stop("Say what to wait for: ictrl-ocr wait \"Done\" 20")
            return wait(" ".join(words[1:]), seconds, opts)
        return read(words, opts, work)
    except Stop as e:
        for line in str(e).splitlines():
            note(line)
        return 2
    except KeyboardInterrupt:
        note("Stopped.")
        return 130
    except Exception as e:      # never a Python traceback on the phone
        note("ictrl-ocr hit an error it didn't expect: %s: %s" % (type(e).__name__, " ".join(str(e).split())[:200]))
        return 2
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
