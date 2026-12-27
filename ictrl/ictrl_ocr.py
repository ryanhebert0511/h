#!/usr/bin/env python3
"""ictrl-ocr: read the text in pictures, PDFs and on this iPhone's screen.

    ictrl-ocr photo.png                 the text in a picture
    ictrl-ocr last                      the newest picture in Documents
    ictrl-ocr last 3 --stitch           three overlapping screenshots as one text
    ictrl-ocr bill.pdf --total --dates  just the total and the dates
    ictrl-ocr last --contact "Ann Example"    a contact card from what it finds
    ictrl-ocr screen --app com.apple.Preferences    an app's screen (iCTRL runner)
    ictrl-ocr last 3 --chat             who wrote what in three chat screenshots
    ictrl-ocr receipts Receipts --xlsx spending    a folder of receipts as a sheet
    ictrl-ocr evidence photo.png --note "leak under the sink"    dated, fingerprinted
    ictrl-ocr search rent               every picture read before that has "rent"
    ictrl-ocr test                      proves that it works on this iPhone
    ictrl-ocr blackout letter.png       a copy with the private lines covered
    ictrl-ocr coming                    every due date in what was read
    ictrl-ocr features                  all 212 features, numbered
    ictrl-ocr --help                    every option

The reading is done on the iPhone by Apple's text recognition, through
a-Shell's own `ocr` command (a-Shell 2.4.1, a-Shell mini 2.5.0 or later).
Pictures are never changed. Nothing is sent anywhere unless you ask for it:
--translate, --shortcut and the options that open another app hand the text to
it. What was read is kept in Documents/ictrl-ocr so that the same picture isn't
read twice and `search` works; --private keeps nothing, `ictrl-ocr forget`
deletes it.
"""

import argparse
import ast
import base64
import collections
import contextlib
import csv
import datetime
import difflib
import hashlib
import html
import io
import itertools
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

VERSION = "2.2"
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
72 --rows: what stands side by side goes on one line (screen or picture)
73 --todo: bullets and numbered lines as a checklist
74 --everything: all of these, and 132, 133 and 167 to 180, in one report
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
96 --redact: blanks phones, e-mails, cards, SSNs, accounts, birthdays and codes
DOING THINGS
97 tap TEXT --app BUNDLE-ID: opens the app and taps that text (iCTRL runner)
98 wait TEXT 20 --app BUNDLE-ID: waits up to 20 seconds for it to appear
99 rename FILES: proposes names from what they say; --yes does it
100 forget: deletes every saved reading
CHAT SCREENSHOTS
101 --chat: who wrote what, by the side each bubble is on: "Me:" and "Them:"
102 --me NAME --them NAME: with --chat, their names instead
103 --only me or --only them
104 with --chat, times and dates in the middle become notes: -- Today 9:41 AM --
105 with --chat, each bubble is one paragraph, however it was wrapped
106 --chat with several screenshots: one conversation, each message once
107 --chat --json or --csv: a "who" for each message
108 --chat --stats: messages and words of each side
109 --chat --phones (or --dates, --amounts ...): and who wrote it
110 --unanswered: what they asked since my last message (with --chat)
HOW THE PAGE IS LAID OUT
111 --blocks: each block of text as one paragraph
112 --columns: newspaper columns, the left one first
113 --table: rows and cells, with or without ruled lines (also --csv, --md)
114 --trim: cuts off the empty edges
115 --auto: looks at the picture and picks the clean-up it needs
116 check FILES: why a picture is hard to read, and what helps
117 about FILES: size, date taken and camera
118 about says when a photo carries the place it was taken
119 clean-copy FILES: a copy without place, date and camera
RECEIPTS AND BILLS
120 receipts FILES: date, store and total of each, and of all
121 receipts reads the store's name off the top
122 receipts gives tax and tip
123 receipts tells how it was paid, with the card's last four digits
124 receipts --items: every thing bought and its price
125 receipts checks that the prices add up to the total
126 receipts counts a receipt photographed twice once
127 receipts --by month
128 receipts --by store
129 receipts --by kind: groceries, gas, pharmacy, eating out, home, other
130 --xlsx FILE: an Excel sheet, money as numbers (also of tables and finds)
131 receipts --csv or --json
132 --due: what a bill asks for and by when
133 --returns: the last day to take it back
AN EVIDENCE LOG
134 evidence FILES: logs each picture with its SHA-256 fingerprint and the time
135 evidence FILES --note TEXT: what it shows
136 evidence FILES --case NAME: a log for each matter
137 evidence keeps an untouched, read-only copy of each file
138 evidence writes down the date the photo itself gives
139 evidence verify: is every file still as it was logged?
140 evidence verify also finds log entries that were changed or removed
141 evidence seal: one line that stands for the whole log, to e-mail to yourself
142 evidence verify SEAL: is the log still the one that seal was made from?
143 evidence list
144 evidence find TEXT: in the notes and in the pictures' own words
145 evidence export: one page with pictures, text and fingerprints
146 evidence export --xlsx FILE, --csv or --json
147 evidence export --checksums: a list any SHA-256 tool can check
148 timeline FILES: every dated line from all of them, in order
HANDING IT OVER
149 --translate es: opens Google Translate with the text (it goes to Google)
150 --language: which language it looks like
151 --shortcut NAME: hands the text to one of my Shortcuts
152 --open: opens the web address in it
153 --map: opens its street address in Maps
154 --call: its phone number, ready to dial
155 --sms: a new text message to its phone number
156 --mail: a new e-mail to its e-mail address
157 --calendar: a calendar file with every date still to come
158 pick: choose photos in Photos and read them (needs Limited Access)
159 shortcut: how to make a one-tap Shortcut (--once deletes its copy after)
READING IT RIGHT
160 --doubt: reads twice and marks[?] the words that came out different
161 --sure: only the lines both readings agree on
162 learn WRONG RIGHT: fixes that from now on
163 learned, and unlearn WRONG
164 --names-from FILE: spells names as in my list or contacts file (.vcf)
165 --no-caps: LINES IN CAPITALS become ordinary sentences
166 --sensitive: what private things it shows, before I share it
MORE TO FIND
167 --percents
168 --measures: weights, lengths and volumes
169 --serials: serial, model and part numbers; IMEIs with a right check digit
170 --flights
171 --wifi: network name and password
172 --people: names after Dr, Judge, Dear, From and the like
173 --companies
174 --headings
175 --deadlines: dates after due, by, until, expires
176 --laws: La. R.S., U.S.C., C.F.R. and case citations
177 --hours: opening hours
178 --isbns whose check digit is right
179 --barcodes: UPC and EAN numbers whose check digit is right
180 --ips: IP and MAC addresses
181 --questions: every question it asks
182 --top-words 10: the words that come back most
183 --short 3: the three sentences that say the most
WHAT WAS READ BEFORE
184 search A B --all-words, or --any-word
185 search TEXT --since 7d
186 search TEXT --csv, --json or --xlsx FILE
187 recent: the last ten readings
188 show 2: the second of those again, for any option here
189 --new: only pictures that weren't read before
190 same FILES: which are the same picture, also resized or saved again
191 sort FILES: into Receipts, Bills, Letters, Tickets ...; --yes does it
192 --tag WORD: a label for this reading; search --tag WORD
WHAT COMES OUT, TOO
193 --docx FILE: a Word document
194 --split: a text file for each picture
195 --large: a page in large print
196 --say --rate 40 --voice Samantha: slower, faster, another voice
197 --first 5: only the first five lines or finds
THE TOOL ITSELF
198 test: reads a picture kept inside it, to prove it works on this iPhone
199 update: puts the newest version in place, once it proves whole
200 uninstall: --yes removes it and what it kept, not the evidence log
BEFORE IT IS SHARED
201 blackout FILES: a copy with every private line covered in black
202 blackout --hide WORD: lines with that word too (--only-hide: just those)
203 blackout reads its own copy again, and keeps none that still shows them
204 a blacked-out copy carries no place, date or camera
MORE ON LETTERS, FORMS AND DATES
205 evidence export --pdf: the log as one PDF, pictures and all
206 that PDF opens with an index and numbers its pages
207 search --from 2026-11-01 --to 2026-11-30: what names a date in between
208 people: everyone named in what was read, and how often
209 form FILES: each question and its answer, and what was left blank
210 compare A B --facts: only the amounts, dates and numbers that changed
211 coming: every date still due in all that was read (--calendar reminds)
212 --handwriting: for handwriting; the words it isn't sure of get a [?]
""".replace("\\ufb01", "\ufb01")


MADE = itertools.count()        # numbers for the files made along the way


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
    copy = os.path.join(work, "in-%d%s" % (next(MADE), os.path.splitext(path)[1].lower()))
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
        why = why.rsplit("%s: " % path, 1)[-1]          # what came before it is the system's own chatter
        raise OSError(re.sub(r"^ocr: ", "", why) or "it can't be read")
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
    if opts.trim:
        args += ["-fuzz", "10%", "-trim", "+repage", "-bordercolor", "white", "-border", "20"]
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


def magick(path, args, work, end=".png"):
    """A new picture made from `path`; `path` itself is only read."""
    out = os.path.join(work, "out-%d%s" % (next(MADE), end))
    if picture_kind(path) in ("HEIC", "WebP"):
        path = by_apple(path, work)
    status, _, err = command(["magick", path, "-auto-orient"] + args + [out])
    if status == 127:
        raise OSError("this %s has no magick command" % app_name())
    if status or not os.path.isfile(out):
        if picture_kind(path) is None or re.search(rb"improper|insufficient|[Ee]xpected|corrupt|premature|zero.length|no decode delegate|unable to open", err, re.I):
            raise OSError("the picture can't be prepared: the file is damaged or isn't a picture")
        why = re.sub(r"\s*[`'/@].*", "", " ".join(err.decode("utf-8", "replace").split()))
        raise OSError("the picture can't be prepared" + (" (%s)" % why[:100] if why else ""))
    return out


def picture_kind(path):
    """What a picture is by its first bytes, whatever its name says; None: none of these."""
    try:
        with open(path, "rb") as f:
            head = f.read(32)
    except OSError:
        return None
    if head[4:8] == b"ftyp" and re.search(rb"hei[cxms]|hev[cxms]|mif1|msf1|avif", head[8:]):
        return "HEIC"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "WebP"
    for kind, begins in (("PNG", b"\x89PNG"), ("JPEG", b"\xff\xd8\xff"), ("GIF", b"GIF8"), ("BMP", b"BM"), ("TIFF", b"II*\0"), ("TIFF", b"MM\0*"),
                         ("PDF", b"%PDF"), ("PPM", b"P6")):
        if head.startswith(begins):
            return kind
    return None


def by_apple(path, work):
    """A HEIC or WebP picture as a PNG, the right way up, made by the system's own
    ImageIO: a-Shell's ImageMagick (7.0.10, with jpeg, png and tiff) opens
    neither, and an iPhone's camera takes HEIC unless it is told otherwise."""
    out = os.path.join(work, "apple-%s.png" % hashlib.sha256(os.path.abspath(path).encode()).hexdigest()[:16])
    if os.path.isfile(out):
        return out
    sorry = "only plain reading works on a %s picture here; save it as a JPEG first" % picture_kind(path)
    try:
        import ctypes
        place = "/System/Library/Frameworks/%s.framework/%s"
        cf, image_io = [ctypes.CDLL(place % (name, name)) for name in ("CoreFoundation", "ImageIO")]
    except (ImportError, OSError):
        raise OSError(sorry) from None
    ref, held = ctypes.c_void_p, []

    def call(library, name, gives, *args):
        function = getattr(library, name)
        function.restype, function.argtypes = gives, [kind for kind, _ in args]
        got = function(*[value for _, value in args])
        if gives is ref:
            if not got:
                raise OSError("the file is damaged or isn't a picture")
            held.append(got)
        return got

    def constant(library, name):
        return ref.in_dll(library, name).value

    def url(name):
        raw = os.fsencode(name)
        return call(cf, "CFURLCreateFromFileSystemRepresentation", ref, (ref, None), (ctypes.c_char_p, raw), (ctypes.c_long, len(raw)), (ctypes.c_bool, False))
    try:
        side = ctypes.c_int(8192)
        most = call(cf, "CFNumberCreate", ref, (ref, None), (ctypes.c_long, 9), (ref, ctypes.addressof(side)))
        yes = constant(cf, "kCFBooleanTrue")
        wanted = {"kCGImageSourceCreateThumbnailFromImageAlways": yes, "kCGImageSourceCreateThumbnailWithTransform": yes,
                  "kCGImageSourceThumbnailMaxPixelSize": most}
        keys, values = (ref * 3)(*[constant(image_io, k) for k in wanted]), (ref * 3)(*wanted.values())
        calls = [ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionary%sCallBacks" % k)) for k in ("Key", "Value")]
        settings = call(cf, "CFDictionaryCreate", ref, (ref, None), (ref, ctypes.addressof(keys)), (ref, ctypes.addressof(values)), (ctypes.c_long, 3),
                        (ref, calls[0]), (ref, calls[1]))
        source = call(image_io, "CGImageSourceCreateWithURL", ref, (ref, url(path)), (ref, None))
        image = call(image_io, "CGImageSourceCreateThumbnailAtIndex", ref, (ref, source), (ctypes.c_size_t, 0), (ref, settings))
        png = call(cf, "CFStringCreateWithCString", ref, (ref, None), (ctypes.c_char_p, b"public.png"), (ctypes.c_uint32, 0x08000100))
        target = call(image_io, "CGImageDestinationCreateWithURL", ref, (ref, url(out)), (ref, png), (ctypes.c_size_t, 1), (ref, None))
        call(image_io, "CGImageDestinationAddImage", None, (ref, target), (ref, image), (ref, None))
        if not call(image_io, "CGImageDestinationFinalize", ctypes.c_bool, (ref, target)):
            raise OSError(sorry)
    except (AttributeError, ValueError):
        raise OSError(sorry) from None
    finally:
        for thing in reversed(held):
            call(cf, "CFRelease", None, (ref, thing))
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
    opts, auto = automatic(path, size, opts, work)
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
    if opts.doubt or opts.sure:
        return read_twice(lines, path, opts, work, once), "read twice" + auto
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
        return lines, "best: " + how + auto
    if not lines and not asked:
        for name, args in VARIANTS:
            try:
                made = magick(path, args, work)
                lines, _ = once(made, picture_size(made))
            except OSError:
                break
            if lines:
                return lines, "second try: " + name
    return lines, (how + auto).lstrip("; ")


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


# ------------------------------------------------------------- how a picture is laid out

ACROSS = 800                    # a page is looked at in a copy this many dots wide


def raster(path, args, work):
    """(width, height, RGB bytes) of a small copy of a picture, to be looked at in here."""
    out = magick(path, ["-background", "white", "-alpha", "remove", "-alpha", "off"] + args + ["-depth", "8"], work, ".ppm")
    with open(out, "rb") as f:
        data = f.read()
    os.remove(out)
    m = re.match(rb"P6\s+(?:#[^\n]*\n)*(\d+)\s+(\d+)\s+255\s", data)
    if not m:
        raise OSError("the picture can't be looked at")
    return int(m.group(1)), int(m.group(2)), data[m.end():]


def commonest(values):
    """The value most of them are near: a page's own colour, whatever noise there is on it."""
    counts = collections.Counter(values)
    return max(counts, key=lambda v: sum(counts.get(v + d, 0) for d in range(-3, 4)))


def apart(value, least):
    """A table for bytes.translate: 1 for a byte that is `least` or more away from `value`."""
    return bytes(1 if abs(v - value) >= least else 0 for v in range(256))


def runs(flags, bridge=0):
    """[(first, after last)] of the stretches where `flags` is true, joined over gaps of up to `bridge`."""
    out = []
    for i, on in enumerate(flags):
        if not on:
            continue
        if out and i - out[-1][1] <= bridge:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    return [(a, b) for a, b in out]


class Sheet:
    """Where there is ink on a page, one byte a dot, with ruled lines taken out."""

    def __init__(self, path, size, work):
        self.path, self.work = path, work
        self.part = min(1.0, ACROSS / size[0])
        self.w, self.h, rgb = raster(path, ["-colorspace", "Gray"] + STRETCH + ["-resize", "%.4f%%" % (100 * self.part)], work)
        gray = rgb[::3]
        paper = commonest(gray[::3])
        self.dark = paper < 128
        self.ink = bytearray(gray.translate(apart(paper, 70)))
        self.level, self.upright = [], []       # ruled lines: rows and columns
        self.filled = []                        # bands of color with text left open in them
        self.take_out_rules()

    def take_out_rules(self):
        w, long = self.w, max(20, self.w * 15 // 100)
        solid = []
        for y in range(self.h):
            found = [m.span() for m in re.finditer(rb"\x01{%d,}" % long, bytes(self.ink[y * w:(y + 1) * w]))]
            solid.append(found)
        for top, end in runs([bool(s) for s in solid]):
            if end - top >= 8:                  # a filled band: what stands out in it is its text
                left, right = min(s[0][0] for s in solid[top:end]), max(s[-1][1] for s in solid[top:end])
                self.filled.append((top, end))
                for y in range(top, end):
                    row = bytes(self.ink[y * w + left:y * w + right])
                    self.ink[y * w + left:y * w + right] = row.translate(bytes([1, 0]) + bytes(254)) if y - top > 1 and end - y > 2 else bytes(len(row))
                continue
            for y in range(top, end):
                for a, b in solid[y]:
                    self.ink[y * w + a:y * w + b] = bytes(b - a)
            if any(b - a >= w * 3 // 10 for s in solid[top:end] for a, b in s):
                self.level.append((top, end))
        for x in range(w):
            for m in re.finditer(rb"\x01{48,}", bytes(self.ink[x::w])):
                self.ink[x + m.start() * w:x + m.end() * w:w] = bytes(m.end() - m.start())
                self.upright.append(x)

    def bands(self, top=0, end=None, left=0, right=None):
        """The rows of text between `top` and `end`, as (first row, after last row)."""
        right = self.w if right is None else right
        return [b for b in runs([self.ink.count(1, y * self.w + left, y * self.w + right) > 1 for y in range(top, self.h if end is None else end)], 1)
                if b[1] - b[0] >= 3]

    def across(self, top, end, least):
        """The columns of ink between two rows, apart by `least` blank dots or more."""
        used = [any(self.ink[top * self.w + x:end * self.w:self.w]) for x in range(self.w)]
        out = []
        for a, b in runs(used, least - 1):
            # A line ruled between two columns parts them, however narrow the gap.
            for x in sorted(set(self.upright)):
                if a + 4 < x < b - 4 and not any(used[x - 2:x + 3]):
                    out.append((a, x))
                    a = x
            out.append((a, b))
        return [(a, b) for a, b in out if b - a >= 3 and any(used[a:b])]

    def read(self, box, opts):
        """The lines in (left, top, right, bottom), given in this sheet's dots."""
        left, top, right, end = box
        narrow = right - left <= 1.3 * (end - top)
        left, top, right, end = max(0, left - 4), max(0, top - 3), min(self.w, right + 4), min(self.h, end + 3)
        x, y, w, h = [int(v / self.part) for v in (left, top, right - left, end - top)]
        args = ["-crop", "%dx%d+%d+%d" % (max(1, w), max(1, h), x, y), "+repage", "-colorspace", "Gray"]
        if self.dark != any(a - 3 <= top and end <= b + 3 for a, b in self.filled):
            args += ["-channel", "RGB", "-negate", "+channel"]
        piece = magick(self.path, args + ["-bordercolor", "white", "-border", "20"], self.work)
        try:
            return by_itself(piece, opts, self.work) if narrow else [t for t in (tidy(line) for line in engine(piece, opts)) if t]
        finally:
            os.remove(piece)


def by_itself(piece, opts, work):
    """The text of a piece no wider than one character. Apple's recognition
    passes over most single characters: a 2 in a cell, a K for an answer. It
    does read three of them side by side in its fast mode, so that is asked, at
    a few sizes, when the first answer isn't one letter or figure."""
    lines = [t for t in (tidy(line) for line in engine(piece, opts)) if t]
    if len(lines) == 1 and re.fullmatch(r"[^\W_]|[?!]+", lines[0]):
        return lines
    quick = argparse.Namespace(**dict(vars(opts), fast=True, lang="en"))
    three = ["-duplicate", "2", "+append"]
    for args in (three, ["-fuzz", "20%", "-trim", "+repage", "-bordercolor", "white", "-border", "10x20"] + three + ["-border", "20"], ["-resize", "60%"] + three):
        made = magick(piece, args, work)
        try:
            words = "".join(engine(made, quick)).replace(" ", "")
        except (OSError, Stop):
            break
        finally:
            os.remove(made)
        if len(words) == 3 and len(set(words)) == 1 and re.match(r"[A-Za-z0-9$?!|]", words):
            # Alone, a tall stroke is a 1 and a ring a 0 far more often than a letter.
            return [{"I": "1", "l": "1", "|": "1", "o": "0", "O": "0"}.get(words[0], words[0])]
    return lines


def shifted(bands, by):
    return [(a + by, b + by) for a, b in bands]


def in_blocks(path, size, opts, work):
    """The page's blocks of text, each as one paragraph."""
    sheet = Sheet(path, size, work)
    lines = sheet.bands()
    if not lines:
        return []
    spaces = sorted(b[0] - a[1] for a, b in zip(lines, lines[1:]))
    usual = spaces[len(spaces) // 3] if spaces else 0
    tall = sorted(b - a for a, b in lines)[len(lines) // 2]
    blocks = [[lines[0]]]
    for before, now in zip(lines, lines[1:]):
        ruled = any(before[1] <= top and end <= now[0] for top, end in sheet.level)
        if ruled or now[0] - before[1] > max(1.5 * usual, usual + 0.45 * tall):
            blocks.append([])
        blocks[-1].append(now)
    if len(blocks) > 150:
        raise OSError("this page has too many separate pieces to read block by block")
    out = []
    for block in blocks:
        text = sheet.read((0, block[0][0], sheet.w, block[-1][1]), opts)
        out += [one_paragraph(text)] if text else []
    return out


def one_paragraph(lines):
    text = ""
    for line in lines:
        if re.search(r"[^\W\d_]-$", text) and line[:1].islower():
            text = text[:-1] + line
        else:
            text = (text + " " + line).strip()
    return text


def row_by_row(path, size, opts, work):
    """The page read a row at a time, so that what stands side by side comes out
    side by side: Apple's recognition gives a receipt's things and its prices,
    far apart on one line, as separate lines."""
    sheet = Sheet(path, size, work)
    lines = sheet.bands()
    if not 2 <= len(lines) <= 200:
        return engine(path, opts)
    usual = sorted(b - a for a, b in lines)[len(lines) // 2]
    out = []
    for a, b in lines:
        here = sheet.read((0, a, sheet.w, b), opts)
        out += [" ".join(here)] if here and b - a <= 1.8 * usual else here      # taller: rows that touch, left as they are read
    return out


def parted(sheet, least, rows, steady=False):
    """(first row, after last row, columns) of the part of the page that is set in
    columns: a heading above it and a footer below are left out. None: there is
    none. `steady`: a gap between two words of a heading isn't taken for the
    gutter when the lines under it have a much wider one."""
    lines, found = sheet.bands(), []
    for left_out in range(9):
        for below in range(min(3, left_out + 1)):
            above = left_out - below
            body = lines[above:len(lines) - below]
            if len(body) < rows or len(body) < 0.4 * len(lines):
                continue
            columns = sheet.across(body[0][0], body[-1][1], least)
            if len(columns) > 1:
                found.append((min(b[0] - a[1] for a, b in zip(columns, columns[1:])), (body[0][0], body[-1][1], columns)))
                if not steady:
                    return found[0][1]
    widest = max([gap for gap, _ in found] or [0])
    return next((where for gap, where in found if gap >= 0.6 * widest), None)


def in_columns(path, size, opts, work):
    """The page's text a column at a time, left to right; the heading first, the footer last."""
    sheet = Sheet(path, size, work)
    found = parted(sheet, max(6, sheet.w * 22 // 1000), 3, True)
    if found is None:
        return engine(path, opts), "one column"
    top, end, columns = found
    out = sheet.read((0, 0, sheet.w, top - 4), opts) if sheet.bands(0, max(0, top - 1)) else []
    for a, b in columns:
        out += sheet.read((a, top, b, end), opts)
    if sheet.bands(end):
        out += sheet.read((0, end + 4, sheet.w, sheet.h), opts)
    return out, "%d columns" % len(columns)


def in_cells(path, size, opts, work):
    """A table as rows of cells. Rows are parted by ruled lines when there are
    any, else each line of text is a row."""
    sheet = Sheet(path, size, work)
    found = parted(sheet, max(5, sheet.w * 15 // 1000), 2)
    if found is None:
        raise OSError("no table was found in it: columns need a clear gap or a line between them")
    top, end, columns = found
    ruled = [line for line in sheet.level if top - 12 <= line[0] and line[1] <= end + 12]
    if len(ruled) >= 3:
        edges = [top - 1] + [b for _, b in ruled] + [end + 1]
        rows = [(a, b) for a, b in zip(edges, edges[1:]) if sheet.bands(max(0, a), b)]
    else:
        rows = shifted(sheet.bands(top, end), top)
    if len(rows) * len(columns) > 600:
        raise OSError("this table is too large to read cell by cell (%d rows, %d columns)" % (len(rows), len(columns)))
    out = []
    for a, b in rows:
        row = []
        for left, right in columns:
            inside = shifted(sheet.bands(max(0, a), b, left, right), max(0, a))
            if not inside:
                row.append("")
                continue
            y0, y1 = inside[0][0], inside[-1][1]
            used = [x for x in range(left, right) if any(sheet.ink[y0 * sheet.w + x:y1 * sheet.w:sheet.w])]
            row.append(one_paragraph(sheet.read((used[0], y0, used[-1] + 1, y1), opts)))
        if any(row):
            out.append(row)
    return out


# ------------------------------------------------------------- who wrote what in a chat

def bubbles(path, size, work):
    """([(who, box in the picture's dots, whether its text is lighter, "bubble",
    "round" or "")] down a chat screenshot, whether the page behind is light). who:
    "me" for a bubble at the right, "them" at the left, None for text that is
    in no bubble (a time, "Delivered")."""
    wide, tall = size
    # A phone's screen is about 400 points wide: 2 points a dot across, 2 dots a point down.
    w, h, rgb = raster(path, ["-resize", "%.4f%%x%.4f%%" % (100 * 201 / wide, 100 * 804 / wide)], work)
    right = [rgb[(y * w + w - 1) * 3:(y * w + w) * 3] for y in range(h)]
    left = [rgb[y * w * 3:y * w * 3 + 3] for y in range(h)]
    behind = collections.Counter(left + right).most_common(1)[0][0]
    ink = 0
    for c in range(3):
        ink |= int.from_bytes(rgb[c::3].translate(apart(behind[c], 16)), "big")
    ink = ink.to_bytes(w * h, "big")
    first, last = 0, h
    screen = tall >= 1.6 * wide         # a whole screen, with its status bar and its box to type in
    if tall >= 2 * wide:
        first, last = int(0.14 * 4 * w), h - int(0.085 * 4 * w)
    ink = bytearray(ink)
    for y in range(h):          # ink from edge to edge: the app's own bars, a keyboard
        if not first <= y < last or (ink[y * w] and ink[(y + 1) * w - 1]):
            ink[y * w:(y + 1) * w] = bytes(w)
    shapes, loose = [], []
    waiting = pieces_of(bytes(ink), w)
    while waiting:
        rows = waiting.pop()
        body = bubble_body(rows)
        if body:            # two bubbles that something joins, such as a heart on a corner, are two
            shapes.append(body)
            waiting += [part for part in ([r for r in rows if r[1] < body[1]], [r for r in rows if r[1] >= body[3]]) if part and bubble_body(part)]
        else:
            loose.append((min(r[0] for r in rows), min(rows)[1], max(r[2] for r in rows), max(rows)[1] + 1))
    # A small round picture of the writer, with a bubble beside it, isn't a bubble.
    round_ = [s for s in shapes if s[2] - s[0] <= 22 and s[3] - s[1] <= 88 and abs(2 * (s[2] - s[0]) - (s[3] - s[1]) / 2) <= 8]
    shapes = [s for s in shapes if s not in round_ or not any(o is not s and o[0] >= s[2] and o[1] < s[3] and o[3] > s[1] for o in shapes)]
    out = []
    for x0, top, x1, end in shapes:
        side = x0 - (w - x1)
        green = b"".join(rgb[(y * w + x0 + 3) * 3 + 1:(y * w + x1 - 3) * 3:3] for y in range(top + 10, end - 10))
        own = commonest(green)
        out.append((None if abs(side) < 0.06 * w else "me" if side > 0 else "them", (x0 + 3, top + 8, x1 - 3, end - 8),
                    max(green) - own > own - min(green), "round" if (x0, top, x1, end) in round_ else "bubble"))
    # What is left is text outside the bubbles: its letters, put together by rows.
    loose = [b for b in loose if not any(s[0] <= b[0] and b[2] <= s[2] and s[1] <= b[1] and b[3] <= s[3] for s in shapes)]
    tall_ = [False] * (h + 1)
    for b in loose:
        tall_[b[1]:b[3]] = [True] * (b[3] - b[1])
    for top, end in runs(tall_, 1):
        if end - top < 10 or (screen and top > 0.88 * h):
            continue
        here = [b for b in loose if b[1] >= top and b[3] <= end]
        out.append((None, (min(b[0] for b in here) - 2, top - 3, max(b[2] for b in here) + 2, end + 3), sum(behind) < 384, ""))
    out.sort(key=lambda o: o[1][1])
    return [(who, (max(0, a) * wide // w, max(0, b) * tall // h, min(w, c) * wide // w, min(h, d) * tall // h), lighter, what)
            for who, (a, b, c, d), lighter, what in out], sum(behind) >= 384


def pieces_of(ink, w):
    """The separate pieces of ink: for each, its stretches as (first dot, row, after last dot)."""
    parent, stretches, above = [], [], []

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for y in range(len(ink) // w):
        now = []
        for m in re.finditer(rb"\x01+", ink[y * w:(y + 1) * w]):
            me = len(parent)
            parent.append(me)
            stretches.append((m.start(), y, m.end()))
            now.append(me)
            for other in above:
                if stretches[other][0] < m.end() and m.start() < stretches[other][2]:
                    parent[root(other)] = root(me)
        above = now
    out = {}
    for i, stretch in enumerate(stretches):
        out.setdefault(root(i), []).append(stretch)
    return list(out.values())


def bubble_body(stretches):
    """(left, top, right, bottom) of a filled shape as tall as a line of text and
    its margins, without what sticks out of it (its tail, a heart on its corner);
    None for anything else, such as a letter."""
    rows = {}
    for a, y, b in stretches:
        left, right, count = rows.get(y, (a, b, 0))
        rows[y] = (min(left, a), max(right, b), count + b - a)
    if len(rows) < 44:
        return None
    (left, right), _ = collections.Counter((a, b) for a, b, _ in rows.values()).most_common(1)[0]
    if right - left < 12 or sum(1 for a, b, n in rows.values() if n >= 0.92 * (b - a) and b - a >= 0.6 * (right - left)) < 12:
        return None
    inside = [y for y, (a, b, _) in rows.items() if min(b, right) - max(a, left) >= 0.6 * (right - left)]
    return left, min(inside), right, max(inside) + 1


def read_chat(path, size, opts, work):
    """[[who, text]] down a chat screenshot."""
    found, light = bubbles(path, size, work)
    if not any(who for who, _, _, _ in found):
        raise OSError("no chat bubbles can be told apart in it (a photo behind the chat hides them); without --chat it is read as plain text")
    if len(found) > 400:
        raise OSError("this picture has too many pieces for a chat")
    out = []
    for who, (x0, y0, x1, y1), lighter, bubble in found:
        args = ["-crop", "%dx%d+%d+%d" % (x1 - x0, y1 - y0, x0, y0), "+repage", "-colorspace", "Gray"]
        args += (["-channel", "RGB", "-negate", "+channel"] if lighter else []) + STRETCH
        if lighter and bubble and light:        # what shows of the page at a round corner is black now: fill it in
            args += ["-bordercolor", "black", "-border", "1", "-fill", "white", "-fuzz", "35%", "-floodfill", "+0+0", "black"]
        args += (["-resize", "200%"] if size[0] < 800 else []) + ["-bordercolor", "white", "-border", "20"]
        piece = magick(path, args, work)
        text = one_paragraph(by_itself(piece, opts, work) if bubble and x1 - x0 <= 1.05 * (y1 - y0) else
                             [t for t in (tidy(line) for line in engine(piece, opts)) if t])
        os.remove(piece)
        if bubble == "round" and not text and not who:
            continue            # a button of the app's own; at a side it could be a message, so it is shown
        if bubble:
            out.append([who, text if re.search(r"[^\W_]|[?!.]", text) else "(a picture or emoji)"])
        elif without_clock([text]) and re.search(r"[^\W_]", text):
            out.append([None, text])
    return out


def laid_out(path, opts, work):
    """(lines, how it was read, what else is known) for --chat, --blocks, --columns, --table and --rows."""
    path = plain_path(path, work)
    if path.lower().endswith(".pdf"):
        raise OSError("--chat, --blocks, --columns, --table and --rows work on pictures, not on a PDF")
    size = picture_size(path)
    opts, auto = automatic(path, size, opts, work)
    if opts.rows or opts.table:     # on a page that leans, a price would meet the row above or below its own
        opts = argparse.Namespace(**dict(vars(opts), straighten=True))
    asked = preparation(opts, size)
    if asked or size is None:
        path = magick(path, asked, work)
        size = picture_size(path)
    if opts.chat:
        said = read_chat(path, size, opts, work)
        return ["%s: %s" % (who.title(), text) if who else text for who, text in said], "chat" + auto, {"chat": said}
    if opts.table:
        rows = in_cells(path, size, opts, work)
        return ["\t".join(row) for row in rows], "table" + auto, {"table": rows}
    if opts.columns:
        lines, how = in_columns(path, size, opts, work)
        return lines, how + auto, {}
    if opts.rows:
        return row_by_row(path, size, opts, work), "row by row" + auto, {}
    return in_blocks(path, size, opts, work), "blocks" + auto, {}


# ------------------------------------------------------------- how good a picture is

def measured(path, size, work):
    """What decides whether a picture can be read: {blank, dark, tall, contrast, sharp, edge}."""
    part = min(1.0, ACROSS / size[0])
    w, h, rgb = raster(path, ["-colorspace", "Gray", "-resize", "%.4f%%" % (100 * part)], work)
    gray = rgb[::3]
    paper = commonest(gray[::3])
    ink = gray.translate(apart(paper, 12))
    count = ink.count(1)
    if count < max(20, 0.0004 * w * h):
        return {"blank": True}
    lighter = sum(1 for v in gray[::3] if v > paper + 12) > sum(1 for v in gray[::3] if v < paper - 12)
    rows = [ink.count(1, y * w, (y + 1) * w) for y in range(h)]
    lines = [b - a for a, b in runs([r > 1 for r in rows], 1) if b - a >= 3]
    tall = sorted(lines)[len(lines) // 2] / part if lines else 0
    # Contrast and sharpness: at full size, where there is most to read.
    high = min(size[1], 500)
    step = max(1, int(high * part))
    best = max(range(0, max(1, h - step + 1), max(1, step // 4)), key=lambda y: sum(rows[y:y + step]))
    cols = [any(ink[best * w + x:min(h, best + step) * w:w]) for x in range(w)]
    x0 = int(cols.index(True) / part) if True in cols else 0
    cw, _, near = raster(path, ["-crop", "%dx%d+%d+%d" % (min(1000, size[0] - x0), high, x0, min(int(best / part), size[1] - high)), "+repage",
                                "-colorspace", "Gray"], work)
    near = near[::3]
    far = sorted(abs(v - paper) for v in near if abs(v - paper) >= 12)
    contrast = far[int(0.9 * (len(far) - 1))] if far else 0
    jumps = sorted((abs(a - b) for y in range(0, len(near) - cw + 1, cw) for a, b in zip(near[y:y + cw - 1], near[y + 1:y + cw]) if abs(a - b) > 3), reverse=True)
    sharp = jumps[len(jumps) // 50] / contrast if jumps and contrast else 1.0
    edge = sum(1 for y in range(h) if any(ink[y * w:y * w + 2]) or any(ink[(y + 1) * w - 2:(y + 1) * w])) > 0.02 * h
    return {"blank": False, "dark": paper < 110 and lighter, "tall": tall, "contrast": contrast, "sharp": sharp, "edge": edge}


def advice(m):
    """[(what is wrong, the option that helps or None)]"""
    if m["blank"]:
        return [("nothing stands out from the background: it looks blank", None)]
    out = []
    if 0 < m["tall"] < 17:
        out.append(("the text is small (lines about %d dots high)" % m["tall"], "--bigger 3" if m["tall"] < 12 else "--bigger 2"))
    if m["contrast"] < 90:
        out.append(("the text is faint", "--contrast"))
    if m["dark"]:
        out.append(("light text on a dark background", "--invert"))
    if m["sharp"] < 0.17:
        out.append(("it is blurred: take it again, held still", None))
    if m["edge"]:
        out.append(("something touches the side", "--border"))
    return out


def automatic(path, size, opts, work):
    """The options with what --auto adds to them, and a word on it."""
    if not opts.auto or path.lower().endswith(".pdf"):
        return opts, ""
    if size is None:
        path = magick(path, [], work)
        size = picture_size(path)
    opts = argparse.Namespace(**vars(opts))
    added = [option for _, option in advice(measured(path, size, work)) if option]
    for option in added:
        name, _, value = option[2:].partition(" ")
        setattr(opts, name, float(value) if value else True)
    return opts, "; auto: " + (" ".join(added) or "nothing needed")


def check(words, opts, work):
    failed, poor = [], 0
    for name, kind, path in sources(words or ["last"], opts, work, failed):
        if kind != "picture" or path.lower().endswith(".pdf"):
            failed.append((name, "only pictures are checked"))
            continue
        try:
            path = plain_path(path, work)
            size = picture_size(path)
            if size is None:
                path = magick(path, [], work)
                size = picture_size(path)
            said = advice(measured(path, size, work))
        except OSError as e:
            failed.append((name, e.strerror or str(e)))
            continue
        poor += bool(said)
        say("%s: %s" % (name, "; ".join(w for w, _ in said) if said else "looks fine to read"))
        fixes = [o for _, o in said if o]
        if fixes:
            say("  Try: ictrl-ocr %s %s   (or --auto)" % ('"%s"' % name if " " in name else name, " ".join(fixes)))
    return after_failures(failed, 1 if poor else 0)


def after_failures(failed, status):
    for name, why in failed:
        note("%s: %s." % (name, str(why).rstrip(".")))
    return 2 if failed else status


# ------------------------------------------------------------- what else a picture carries

def tiff_tags(data, at, order):
    """{tag: value} of one EXIF directory. Damaged ones give what can be read."""
    sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}
    out = {}
    for i in range(min(200, int.from_bytes(data[at:at + 2], order))):
        entry = data[at + 2 + 12 * i:at + 14 + 12 * i]
        if len(entry) < 12:
            break
        tag, kind, count = int.from_bytes(entry[:2], order), int.from_bytes(entry[2:4], order), int.from_bytes(entry[4:8], order)
        size = sizes.get(kind, 0) * count
        if not size or size > 65536:
            continue
        start = int.from_bytes(entry[8:12], order)
        raw = entry[8:8 + size] if size <= 4 else data[start:start + size]
        if len(raw) < size:
            continue
        if kind == 2:
            out[tag] = raw.split(b"\0")[0].decode("utf-8", "replace").strip()
        elif kind in (3, 4, 9):
            out[tag] = int.from_bytes(raw[:sizes[kind]], order)
        elif kind in (5, 10):
            parts = [int.from_bytes(raw[j:j + 4], order) for j in range(0, size, 4)]
            out[tag] = [a / b if b else 0.0 for a, b in zip(parts[::2], parts[1::2])]
        else:
            out[tag] = raw
    return out


def camera_data(path):
    """{taken, camera, place} from the EXIF in a JPEG, HEIC or PNG, as far as it is there."""
    with open(path, "rb") as f:
        data = f.read(60 << 20)
    m = re.search(rb"(?:Exif\0\0|eXIf)(?=II\*\0|MM\0\*)", data)
    if not m:
        return {}
    tiff = data[m.end():m.end() + (1 << 20)]
    order = "little" if tiff[:2] == b"II" else "big"
    main_ = tiff_tags(tiff, int.from_bytes(tiff[4:8], order), order)
    detail = tiff_tags(tiff, main_[0x8769], order) if isinstance(main_.get(0x8769), int) else {}
    where = tiff_tags(tiff, main_[0x8825], order) if isinstance(main_.get(0x8825), int) else {}
    out = {}
    taken = re.match(r"(\d{4}):(\d\d):(\d\d) (\d\d:\d\d:\d\d)", str(detail.get(0x9003) or main_.get(0x0132) or ""))
    if taken:
        out["taken"] = "%s-%s-%s %s" % taken.groups()
    camera = " ".join(str(main_[t]) for t in (0x010F, 0x0110) if main_.get(t))
    if camera:
        out["camera"] = camera
    if all(isinstance(where.get(t), list) and len(where[t]) == 3 for t in (2, 4)):
        lat, long = [sum(v / d for v, d in zip(where[t], (1, 60, 3600))) for t in (2, 4)]
        out["place"] = (round(-lat if where.get(1) == "S" else lat, 5), round(-long if where.get(3) == "W" else long, 5))
    return out


def about(words, opts, work):
    failed, shown = [], 0
    for name, kind, path in sources(words or ["last"], opts, work, failed):
        if kind != "picture":
            failed.append((name, "only pictures and PDFs"))
            continue
        try:
            known, size, big = camera_data(path), picture_size(path), os.path.getsize(path)
            if not big:
                raise OSError("the file is empty")
        except OSError as e:
            failed.append((name, e.strerror or str(e)))
            continue
        shown += 1
        say("%s: %s%s, %s" % (name, os.path.splitext(path)[1][1:].upper(), ", %d x %d" % size if size else "",
                              "%.1f MB" % (big / 1e6) if big >= 1e5 else "%d KB" % max(1, round(big / 1e3))))
        say("  Taken: " + known.get("taken", "it doesn't say"))
        if "camera" in known:
            say("  Camera: " + known["camera"])
        if "place" in known:
            say("  Place: %.5f, %.5f. Anyone you send this file to can see it." % known["place"])
            say("  A copy without it: ictrl-ocr clean-copy %s" % ('"%s"' % name if " " in name else name))
        else:
            say("  Place: none in the file")
    return after_failures(failed, 0 if shown else 1)


def bare_jpeg(data):
    """A JPEG without its camera data, comments and trailing pictures. The image
    itself is copied as it is; which way up it goes is kept."""
    if data[:2] != b"\xff\xd8":
        raise OSError("it isn't a JPEG inside")
    out, at, turned = [data[:2]], 2, None
    while True:
        while data[at:at + 2] == b"\xff\xff":
            at += 1
        if data[at:at + 2] == b"\xff\xd9":
            out.append(b"\xff\xd9")
            break
        if data[at:at + 1] != b"\xff" or at + 4 > len(data):
            raise OSError("this JPEG is damaged")
        mark = data[at + 1]
        size = int.from_bytes(data[at + 2:at + 4], "big")
        body = data[at + 4:at + 2 + size]
        if mark == 0xE1 and body[:6] == b"Exif\0\0":
            order = "little" if body[6:8] == b"II" else "big"
            turned = tiff_tags(body[6:], int.from_bytes(body[10:14], order), order).get(0x0112)
        if not (mark == 0xFE or (0xE1 <= mark <= 0xEF and mark != 0xEE and body[:11] != b"ICC_PROFILE")):
            out.append(data[at:at + 2 + size])
        at += 2 + size
        if mark == 0xDA:            # the image data runs to the next real marker
            end = at
            while True:
                end = data.find(b"\xff", end)
                if end < 0 or end + 1 >= len(data):
                    raise OSError("this JPEG is cut short")
                if data[end + 1] == 0 or 0xD0 <= data[end + 1] <= 0xD7:
                    end += 2
                elif data[end + 1] == 0xFF:
                    end += 1
                else:
                    break
            out.append(data[at:end])
            at = end
    if isinstance(turned, int) and 2 <= turned <= 8:
        tiff = b"MM\0*\0\0\0\x08\0\x01\x01\x12\0\x03\0\0\0\x01\0" + bytes([turned]) + b"\0\0\0\0\0\0"
        out.insert(1, b"\xff\xe1" + (len(tiff) + 8).to_bytes(2, "big") + b"Exif\0\0" + tiff)
    return b"".join(out)


def bare_png(data):
    """A PNG without its camera data, texts and dates; the image is copied as it is."""
    out, at = [data[:8]], 8
    while at + 12 <= len(data):
        size, kind = int.from_bytes(data[at:at + 4], "big"), data[at + 4:at + 8]
        if kind not in (b"eXIf", b"tEXt", b"iTXt", b"zTXt", b"tIME"):
            out.append(data[at:at + 12 + size])
        at += 12 + size
        if kind == b"IEND":
            return b"".join(out)
    raise OSError("this PNG is cut short")


def bare_heic(data):
    """A HEIC with its camera data written over, byte for byte in its place, so
    that nothing else in the file moves. Which way up it goes is kept elsewhere."""
    data = bytearray(data)
    for m in list(re.finditer(rb"Exif\0\0(?=II\*\0|MM\0\*)", data)):
        start = m.end()
        order = "little" if data[start:start + 2] == b"II" else "big"
        tiff, end, waiting, seen = bytes(data[start:]), 8, [int.from_bytes(data[start + 4:start + 8], order)], set()
        while waiting:
            at = waiting.pop()
            if not 8 <= at < len(tiff) - 6 or at in seen:
                continue
            seen.add(at)
            count = min(500, int.from_bytes(tiff[at:at + 2], order))
            end = max(end, at + 6 + 12 * count)
            waiting.append(int.from_bytes(tiff[at + 2 + 12 * count:at + 6 + 12 * count], order))
            picture = {}
            for i in range(count):
                entry = tiff[at + 2 + 12 * i:at + 14 + 12 * i]
                tag, kind, many, value = [int.from_bytes(entry[a:b], order) for a, b in ((0, 2), (2, 4), (4, 8), (8, 12))]
                size = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}.get(kind, 0) * many
                if 4 < size <= 1 << 20 and value + size <= len(tiff):
                    end = max(end, value + size)
                if tag in (0x8769, 0x8825, 0xA005):
                    waiting.append(value)
                picture[tag] = value
            if 0 < picture.get(0x0202, 0) <= 1 << 20:       # the small preview kept with it
                end = max(end, picture.get(0x0201, 0) + picture[0x0202])
        if end > 4 << 20 or start + end > len(data):
            raise OSError("its camera data can't be taken out")
        data[start:start + end] = b"MM\0*\0\0\0\x08" + bytes(end - 8)
    for m in list(re.finditer(rb"<x:xmpmeta\b.*?</x:xmpmeta>", data, re.S)):
        data[m.start():m.end()] = b" " * (m.end() - m.start())
    return bytes(data)


def clean_copy(words, opts, work):
    if not words:
        raise Stop("Say which: ictrl-ocr clean-copy photo.jpg")
    failed, made = [], 0
    for name, kind, path in sources(words, opts, work, failed):
        try:
            if kind != "picture" or path.lower().endswith(".pdf"):
                raise OSError("only pictures")
            with open(path, "rb") as f:
                data = f.read()
            stem = os.path.splitext(os.path.basename(name))[0]
            if data[:3] == b"\xff\xd8\xff":
                data, end = bare_jpeg(data), ".jpg"
            elif data[:8] == b"\x89PNG\r\n\x1a\n":
                data, end = bare_png(data), ".png"
            elif picture_kind(path) == "HEIC":
                data, end = bare_heic(data), ".heic"
            else:
                with open(magick(plain_path(path, work), ["-strip"], work, ".jpg"), "rb") as f:
                    data, end = f.read(), ".jpg"
            new = free_name(os.path.join(DOCS, stem + "-clean" + end))
            with open(new, "wb") as f:
                f.write(data)
            left = camera_data(new)
            if left:
                os.remove(new)
                raise OSError("its camera data can't be taken out")
        except OSError as e:
            failed.append((name, e.strerror or str(e)))
            continue
        made += 1
        say("Saved without place, date and camera: " + shown_path(new))
    return after_failures(failed, 0 if made else 1)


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
        lines = with_learned([tidy(x) for x in lines])
        lines = [x for x in lines if x]
    if opts.names_from:
        lines = with_names(lines, list_of_names(opts.names_from))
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
    if opts.no_caps:
        lines = [without_caps(x) for x in lines]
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
    if opts.top_words:
        lines = top_words(lines, opts.top_words)
    if opts.short:
        lines = shortened(lines, opts.short)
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
        for m in re.finditer(r"(?<![\w.+-])(?:\+?1[\s.-]?)?(?:\(([2-9]\d{2})\)|([2-9]\d{2}))[\s.\u2010-\u2015\u2212-]{0,3}([2-9]\d{2})[\s.\u2010-\u2015\u2212-]{0,3}(\d{4})(?![\w-])", line):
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
               r"|(?<![\w.,$/:-])(-?)(\d{1,3}(?:,\d{3})+|\d+)\.(\d{2})(?![\d%%\w]|[.,/]\d)") % MONEY   # "(5.00)" and the "5.00-" of a refund are less than nothing
    for n, line in enumerate(lines, 1):
        for m in re.finditer(pattern, line):
            if m.group(3):
                minus = "-" in m.group(1) or m.group(2) or (m.group(1).startswith("(") and m.group(5))
                number, cents = m.group(3), m.group(4) or "00"
            else:
                minus, number, cents = m.group(6), m.group(7), m.group(8)
            rest = line[m.end():]
            minus = minus or re.match(r"-(?![\w-])", rest) or (line[:m.start()].endswith("(") and rest.startswith(")"))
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
            code = re.sub(r"\s", "", m.group(0))
            if ups_ok(code):
                yield n, "UPS " + code, m.group(0)
        for m in re.finditer(r"(?<![\w-])9(?:\s?\d){19,21}(?![\w-])", line):
            code = re.sub(r"\s", "", m.group(0))
            if len(code) in (20, 22) and usps_ok(code):
                yield n, "USPS " + code, m.group(0)
        for m in re.finditer(r"(?<![\w-])\d{4}\s?\d{4}\s?\d{4}(?!\s?\d|[\w-])", line):
            code = re.sub(r"\s", "", m.group(0))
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


def percents(lines, _opts):
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<![\w.,/:-])([-+]?\d{1,4}(?:\.\d{1,4})?)\s?(?:%|percent\b)", line, re.I):
            yield n, m.group(1) + "%", m.group(0)


UNITS = {"lb": "lb", "lbs": "lb", "pound": "lb", "pounds": "lb", "oz": "oz", "ounces": "oz", "kg": "kg", "g": "g", "mg": "mg", "mcg": "mcg",
         "ml": "ml", "l": "l", "liters": "l", "gal": "gal", "gallon": "gal", "gallons": "gal", "ft": "ft", "feet": "ft", "in": "in", "inch": "in",
         "inches": "in", "yd": "yd", "yards": "yd", "mi": "mi", "miles": "mi", "km": "km", "m": "m", "cm": "cm", "mm": "mm", "mph": "mph",
         "sq ft": "sq ft", "acres": "acres", "acre": "acres"}


def measures(lines, _opts):
    units = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<![\w$.,/:-])(\d{1,3}(?:,\d{3})+|\d{1,7})(\.\d{1,4}|\s?\d/\d)?\s?(%s)(?![\w'])" % units, line, re.I):
            if m.group(3).lower() == "in" and re.match(r"\s+[a-z]", line[m.end():]):
                continue        # "5 in stock"
            yield n, "%s%s %s" % (m.group(1).replace(",", ""), (m.group(2) or "").replace(" ", "+"), UNITS[m.group(3).lower()]), m.group(0)


def serials(lines, _opts):
    words = r"(serial|s/n|sn|model|part|p/n|sku|imei|meid|eid)"
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<!\w)%s\s*(?:(?:no|num|number|#)\b\.?)?\s*[:#]{0,2}\s*([A-Z0-9][A-Z0-9 /-]{2,32}[A-Z0-9])(?!\w)" % words, line, re.I):
            kind = {"s/n": "serial", "sn": "serial", "p/n": "part"}.get(m.group(1).lower(), m.group(1).lower())
            value = m.group(2)
            if kind == "imei":
                value = re.sub(r"\D", "", value)
                if len(value) != 15 or not luhn(value):
                    continue
            else:
                value = value.split("  ")[0].split(" ")[0]
            if re.search(r"\d", value) and len(value) >= 4:
                yield n, "%s %s" % (kind, value), m.group(0)


AIRLINES = "AA|DL|UA|WN|B6|AS|NK|F9|G4|HA|SY|MX|XP|AC|WS|AM|BA|AF|KL|LH|IB|VY|FR|U2|EK|QR|TK|LX|OS|SK|AY|TP|EI|VS|CX|SQ|QF|NZ|JL|NH|KE|AV|CM|LA"


def flights(lines, _opts):
    for n, line in enumerate(lines, 1):
        said = re.search(r"\b(?:flight|flt|boarding|depart|arriv|gate|terminal)", " ".join(lines[max(0, n - 3):n + 2]), re.I)
        for m in re.finditer(r"(?<![\w$.-])(%s)\s?(\d{1,4})(?![\w.:/%%-])" % AIRLINES, line):
            if said:
                yield n, "%s %s" % (m.group(1), m.group(2)), m.group(0)


def wifi(lines, _opts):
    name = None
    for n, line in enumerate(lines, 1):
        m = re.match(r"(?:.*\b)?(?:wi-?fi|wireless|network|ssid)(?:\s+(?:network|name|ssid))*\s*(?:[:=]|\bis\b)\s*(\S.*)", line, re.I)
        if m and not re.search(r"pass|key\b", line[:m.start(1)], re.I):
            name = re.split(r"[,;]?\s+(?:wi-?fi\s+)?(?:password|passcode|pass|key)\b", m.group(1), flags=re.I)[0].strip()
        m = re.search(r"\b(?:password|passcode|pass|pw|wpa2? key|network key|security key)\s*(?:[:=]|\bis\b)\s*(\S+)", line, re.I)
        if m and name:
            yield n, "%s / %s" % (name, m.group(1)), line
            name = None


NAME = (r"[A-Z][a-z\u00c0-\u024f'\u2019-]+(?:\s+[A-Z]\.)?"
        r"(?:\s+(?:(?:de|la|del|los|van|von|der|da|di|le|St\.)\s+)*[A-Z][A-Za-z\u00c0-\u024f'\u2019-]+){0,2}")


def people(lines, _opts):
    title = r"(?:Mr|Mrs|Ms|Miss|Dr|Judge|Hon|Officer|Deputy|Sheriff|Attorney|Atty|Nurse|Pastor|Rev|Fr|Coach|Professor|Prof)\b\.?"
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<!\w)(%s)\s+(%s)" % (title, NAME), line):
            yield n, "%s %s" % (m.group(1), m.group(2)), m.group(0)
        m = re.match(r"(?:Dear|Hi|Hello|From|To|Attn|Attention|Name|Patient|Member|Customer|Cashier|Server|Prepared by|Signed|Contact)\b\s*:?\s*(%s)\s*[,:]?\s*(?:$|[<(\d])" % NAME, line)
        if m and not re.match(title, m.group(1)) and not re.match(r"(?:Sir|Madam|Customer|Member|Whom|Resident|Date)\b", m.group(1)):
            yield n, m.group(1), m.group(0)


def companies(lines, _opts):
    ends = r"(?:Inc|LLC|L\.L\.C|Corp|Corporation|Co|Company|Ltd|LLP|PLLC|Bank|Credit Union|Hospital|University|Clinic|Agency|Department|Foundation)"
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<![\w&'])((?:[A-Z0-9][\w&'.-]*,?\s+(?:(?:of|and|the|&)\s+)*){1,5}%s)\b(?!\s+(?:of|for)\s+[A-Z])\.?" % ends, line):
            yield n, m.group(1).strip(), m.group(0)
        for m in re.finditer(r"(?<!\w)((?:Bank|Department|University|Office|Bureau) of (?:the )?[A-Z]\w+(?:\s+(?:and\s+)?[A-Z]\w+){0,3})", line):
            yield n, m.group(1), m.group(0)


def headings(lines, _opts):
    for n, line in enumerate(lines, 1):
        text = line.strip().rstrip(":")
        words = [w for w in re.findall(r"[^\W\d_][\w'\u2019-]*", text)]
        if not 1 <= len(words) <= 9 or len(text) > 60 or re.search(r"[.!?,;]$", text) or re.search(r"\d{3}|[@$]|:\s", text):
            continue
        big = [w for w in words if len(w) > 3]
        after = lines[n] if n < len(lines) else ""
        if big and all(w[0].isupper() for w in big) and (text.isupper() or line.endswith(":") or len(after) >= 1.5 * len(text)):
            yield n, text, line


def deadlines(lines, opts):
    for n, line in enumerate(lines, 1):
        for _, value, shown in dates([line], opts):
            before = line[:line.find(shown)]
            if not before.strip(" :") and n > 1:
                before = lines[n - 2]
            if re.search(r"\b(?:due|by|before|deadline|expires?|expiration|until|no later than|on or before|ends?|last day|respond|valid thr(?:u|ough)|exp)\b\W*(?:\w+\W+){0,3}$", before, re.I):
                yield n, value, line.strip()


def laws(lines, _opts):
    patterns = (r"\bLa\.?\s?(?:R\.?\s?S\.?|Rev\.\s?Stat\.(?:\s?Ann\.)?)\s?(?:\u00a7\s?)?\d{1,2}:\d+(?:\.\d+)?(?:\([A-Za-z0-9]+\))*",
                r"\bLa\.?\s?(?:C\.?\s?C\.?\s?P\.?|C\.?\s?C\.?|C\.?\s?E\.?|Ch\.?\s?C\.?|Civ\.\s?Code|Code Civ\. Proc\.)\s?(?:[Aa]rts?\.?\s?)?\d+(?:\.\d+)?(?:\([A-Za-z0-9]+\))*",
                r"\b\d{1,2}\s?U\.?\s?S\.?\s?C\.?(?:\s?A\.?)?\s?(?:\u00a7{1,2}\s?)?\d+[a-z]?(?:-\d+[a-z]?)?(?:\([A-Za-z0-9]+\))*",
                r"\b\d{1,2}\s?C\.?\s?F\.?\s?R\.?\s?(?:\u00a7{1,2}\s?|[Pp]art\s?)?\d+(?:\.\d+[a-z]?)?(?:\([A-Za-z0-9]+\))*",
                r"\b\d{1,4}\s(?:U\.\s?S\.|S\.\s?Ct\.|F\.(?:\s?(?:2d|3d|4th))|F\.\s?Supp\.(?:\s?[23]d)?|So\.(?:\s?[23]d))\s\d{1,4}\b")
    for n, line in enumerate(lines, 1):
        found = [m for p in patterns for m in re.finditer(p, line)]
        for m in sorted(found, key=lambda m: m.start()):
            yield n, m.group(0), m.group(0)


DAY = r"(?:Mon|Tues?|Wed(?:nes)?|Thur?s?|Fri|Sat(?:ur)?|Sun)(?:day)?s?\.?"


def hours(lines, _opts):
    at = r"\d{1,2}(?::[0-5]\d)?\s?(?:[ap]\.?\s?m\b\.?)?"
    pattern = r"\b(%s(?:\s?(?:-|\u2013|to|thru|through|&|and)\s?%s)?|Daily|Every day|Weekdays|Weekends)\s*[:,]?\s*(%s\s?(?:-|\u2013|to)\s?%s|Closed|Open 24 hours)" % (DAY, DAY, at, at)
    for n, line in enumerate(lines, 1):
        for m in re.finditer(pattern, line, re.I):
            if re.search(r"[ap]\.?\s?m|closed|24|:", m.group(2), re.I):
                yield n, "%s: %s" % (m.group(1).strip(), re.sub(r"\s+", " ", m.group(2)).strip()), m.group(0).strip()


def ean_ok(code):
    s = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(code[:-1])))
    return (10 - s % 10) % 10 == int(code[-1])


def isbns(lines, _opts):
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<![\w-])97[89](?:[ -]?\d){10}(?![\w-])", line):
            code = re.sub(r"\D", "", m.group(0))
            if ean_ok(code):
                yield n, code, m.group(0)
        for m in re.finditer(r"ISBN(?:-10)?\s*:?\s*((?:\d[ -]?){9}[\dXx])(?![\w-])", line, re.I):
            code = re.sub(r"[ -]", "", m.group(1)).upper()
            if sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(code)) % 11 == 0:
                yield n, code, m.group(1)


def barcodes(lines, _opts):
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<![\w.,$/-])\d(?:\s?\d){11,12}(?![\w,/-]|\.\d|\s?\d)", line):
            code = re.sub(r"\D", "", m.group(0))
            if len(code) in (12, 13) and code[:3] not in ("978", "979") and len(set(code)) > 2 and ean_ok(code):
                yield n, ("UPC " if len(code) == 12 else "EAN ") + code, m.group(0)


def ips(lines, _opts):
    for n, line in enumerate(lines, 1):
        for m in re.finditer(r"(?<![\w.:-])(?:\d{1,3}\.){3}\d{1,3}(?![\w-]|\.\d)", line):
            if all(int(p) <= 255 for p in m.group(0).split(".")) and not re.search(r"\b(?:version|ver|v)\.?\s*$", line[:m.start()], re.I):
                yield n, m.group(0), m.group(0)
        for m in re.finditer(r"(?<![\w:-])[0-9A-Fa-f]{2}([:-])(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}(?![\w:-])", line):
            yield n, "MAC " + m.group(0).upper().replace("-", ":"), m.group(0)


def questions(lines, _opts):
    text = " ".join(line if re.search(r"[.!?:]$", line) else line + " " for line in lines)
    for part in re.findall(r"[^.!?]*\?", re.sub(r"\s+", " ", text)):
        part = part.strip(" \"'\u201c\u201d)-")
        if len(re.findall(r"[^\W\d_]", part)) >= 3:
            at = next((n for n, line in enumerate(lines, 1) if part[-12:] in line), 0)
            yield at, part, part


def due(lines, opts):
    """What a bill asks for and by when: the two are found apart and given together."""
    when = [v for n, v, _ in dates(lines, opts)
            if re.search(r"\b(?:due|pay(?:ment)? by|pay before|no later than)\b", " ".join(lines[max(0, n - 2):n]), re.I)]
    what = None
    for n, line in enumerate(lines, 1):
        if re.search(r"\b(?:amount due|total due|balance due|amount you owe|pay this amount|payment due|new balance|please pay|minimum (?:payment|due))\b", line, re.I):
            here = list(amounts([line], opts)) or (list(amounts([lines[n]], opts)) if n < len(lines) else [])
            if here and (what is None or not re.search("minimum", line, re.I)):
                what = (n, here[-1][1])
    if what:
        yield what[0], "$%s%s" % (what[1], " due " + when[0] if when else ""), lines[what[0] - 1].strip()


def returns(lines, opts):
    """The last day to take something back: the date on the receipt and the days its own text gives."""
    bought = next((v for _, v, _ in dates(lines, opts) if len(v) == 10), None)
    text = " ".join(lines)
    m = (re.search(r"\b(?:returns?|refunds?|exchanges?|returned|refunded|exchanged)\b[^.]{0,60}?\b(\d{1,3})[ -]days?\b", text, re.I)
         or re.search(r"\b(\d{1,3})[ -]days?\b[^.]{0,30}?\b(?:returns?|refunds?|exchanges?)\b", text, re.I))
    if bought and m:
        last = datetime.date.fromisoformat(bought) + datetime.timedelta(days=int(m.group(1)))
        yield 0, last.isoformat(), "bought %s, %s days" % (bought, m.group(1))


COMMON = {
    "English": "the and of to in is you that it for was on are with as be at this have from or by not your we can will if please",
    "Spanish": "el la de que y en un una los las por con para es su se no del al lo como m\u00e1s pero sus le ya o este s\u00ed porque est\u00e1 usted gracias",
    "French": "le la les de des et en un une que qui dans pour est sur au avec ce il ne pas vous nous par plus sont merci votre",
    "German": "der die das und ist in zu den mit von nicht ein eine auf f\u00fcr im dem sich des auch es an werden aus er bitte ihr",
    "Portuguese": "o a os as de que e do da em um uma para com n\u00e3o por mais dos como mas foi ao ele das seu sua ou voc\u00ea obrigado",
    "Italian": "il lo la gli di che e un una per con non del della sono \u00e8 da come pi\u00f9 anche nel alla questo si ma grazie",
    "Vietnamese": "v\u00e0 c\u1ee7a l\u00e0 c\u00f3 kh\u00f4ng cho c\u00e1c m\u1ed9t \u0111\u01b0\u1ee3c trong v\u1edbi ng\u01b0\u1eddi n\u00e0y \u0111\u1ec3 b\u1ea1n t\u00f4i nh\u1eefng khi c\u1ea3m \u01a1n",
}
SCRIPTS = (("Japanese", 0x3040, 0x30ff), ("Korean", 0xac00, 0xd7a3), ("Chinese", 0x4e00, 0x9fff), ("Arabic", 0x0600, 0x06ff),
           ("Russian or another Cyrillic language", 0x0400, 0x04ff), ("Greek", 0x0370, 0x03ff), ("Hebrew", 0x0590, 0x05ff),
           ("Thai", 0x0e00, 0x0e7f), ("Hindi or another Devanagari language", 0x0900, 0x097f))


def language(lines, _opts):
    text = " ".join(lines).lower()
    letters = sum(c.isalpha() for c in text)
    for name, low, high in SCRIPTS:
        if letters and sum(low <= ord(c) <= high for c in text) >= (0.05 if name == "Japanese" else 0.3) * letters:
            yield 0, name, name
            return
    words = re.findall(r"[^\W\d_]+", text)
    scores = sorted(((sum(w in set(common.split()) for w in words), name) for name, common in COMMON.items()), reverse=True)
    if words and scores[0][0] >= max(2, 0.12 * len(words)) and scores[0][0] > 1.15 * scores[1][0]:
        yield 0, scores[0][1], scores[0][1]


def sensitive(lines, opts):
    """What private kinds of thing are in it: how many, never which."""
    text = "\n".join(lines)
    known = collections.Counter(what for _, _, _, what in identifying(lines))
    counts = [(known["SSN"], "Social Security number"), (known["card"], "card number"),
              (len(re.findall(r"\b(?:password|passcode|pin)\b\s*(?:[:=]|is\b)\s*\S", text, re.I)), "password"),
              (len({v for _, v, _ in codes(lines, opts)}), "sign-in code"), (known["account"], "account number"), (known["birth date"], "date of birth"),
              (len({v for _, v, _ in phones(lines, opts)}), "phone number"), (len({v for _, v, _ in emails(lines, opts)}), "e-mail address"),
              (len({v for _, v, _ in addresses(lines, opts)}), "street address")]
    for count, what in counts:
        if count:
            yield 0, ("%d %s%s" % (count, what, "" if count == 1 else "es" if what.endswith("ss") else "s")).replace("date of births", "dates of birth"), what


PLAIN_WORDS = {w for common in ("English", "Spanish") for w in COMMON[common].split()} | set(
    "a an he she they them his her our us i me my so do does did has had been but all any there their what when who how just get got no yes am pm out up about than then".split())


def top_words(lines, count):
    words = collections.Counter(w for w in re.findall(r"[^\W\d_][\w'\u2019-]+", " ".join(lines).lower()) if w not in PLAIN_WORDS and len(w) > 2)
    return ["%d %s" % (n, w) for w, n in sorted(words.items(), key=lambda x: (-x[1], x[0]))[:count]]


def shortened(lines, count):
    """The sentences that say the most, in the order they come: those whose words come back most."""
    text = " ".join(line if re.search(r"[.!?:;,]$", line) else line for line in joined(lines))
    sentences = [s.strip() for s in re.findall(r"(?:[^.!?]|\.(?=\S))+(?:[.!?]+|$)", text) if len(s.split()) >= 3]
    if len(sentences) <= count:
        return sentences or lines[:count]
    weights = collections.Counter(w for s in sentences for w in set(re.findall(r"[^\W\d_]{3,}", s.lower())) if w not in PLAIN_WORDS)

    def worth(item):
        words = [w for w in re.findall(r"[^\W\d_]{3,}", item[1].lower()) if w not in PLAIN_WORDS]
        facts = len(re.findall(r"[$\d][\d,.:/-]*", item[1]))
        return (sum(weights[w] for w in set(words)) + 2 * facts) / (3 + len(words)) ** 0.5, -item[0]
    best = sorted(enumerate(sentences), key=worth, reverse=True)[:count]
    return [s for _, s in sorted(best)]


FINDERS = (("phones", phones), ("emails", emails), ("links", links), ("dates", dates), ("times", times), ("amounts", amounts),
           ("total", total), ("sum", summed), ("codes", codes), ("addresses", addresses), ("tracking", tracking),
           ("handles", handles), ("refs", refs), ("fields", fields), ("vins", vins), ("todo", todo),
           ("percents", percents), ("measures", measures), ("serials", serials), ("flights", flights), ("wifi", wifi), ("people", people),
           ("companies", companies), ("headings", headings), ("deadlines", deadlines), ("laws", laws), ("hours", hours), ("isbns", isbns),
           ("barcodes", barcodes), ("ips", ips), ("questions", questions), ("due", due), ("returns", returns), ("language", language),
           ("sensitive", sensitive))
EVERYTHING = tuple(n for n, _ in FINDERS if n not in ("headings", "questions", "language", "sensitive"))


def cards(line):
    """(start, end) of each card number. One set out like a card is one even
    when a digit was misread; other long numbers have to add up like one. A
    number that stands beside another is still found."""
    for run in re.finditer(r"(?<![\w-])\d(?:[ \u2010-\u2015-]?\d){12,}(?![\w-])", line):
        parts, i = list(re.finditer(r"\d+", run.group(0))), 0
        while i < len(parts):
            digits, end = "", None
            for j in range(i, len(parts)):
                digits += parts[j].group(0)
                if len(digits) > 19:
                    break
                text = run.group(0)[parts[i].start():parts[j].end()]
                if (len(digits) >= 13 and digits[0] in "23456" and luhn(digits)
                        or re.fullmatch(r"[2-6]\d{3}([ \u2010-\u2015-])\d{4}\1\d{4}\1\d{4}|3[47]\d\d([ \u2010-\u2015-])\d{6}\2\d{5}", text)):
                    end = j
            if end is not None:
                yield run.start() + parts[i].start(), run.start() + parts[end].end()
                i = end
            i += 1


DASH = r"[-\u2010-\u2015\u2212.]"
SSN = r"(?<![\w-])(?:\d{3}|[xX*]{3})(?:\s?%s\s?(?:\d{2}|[xX*]{2})\s?%s\s?|\s(?:\d{2}|[xX*]{2})\s)\d{4}(?![\w-])" % (DASH, DASH)
SSN_LABEL = r"\b(?:ssn|ss\s?#|s\.s\.n?\.?|social security(?:\s(?:number|no\.?|num|\#))?)"
ACCOUNT = r"\b(?:account|acct|routing|iban|member id|policy)\b"
BORN = r"\b(?:date of birth|birth\s?date|birthday|d\.?o\.?b\.?|born)(?![a-z])"
A_DAY = r"(?:%s\s?\d{1,2}(?:st|nd|rd|th)?(?:,?\s?\d{4})?|\d{1,2}\s%s,?\s\d{4}|\d[\d/.\s-]*\d|\d)" % (MONTH, MONTH)
ALONE = re.compile(r"\W*([A-Z]{0,4}[ -]?\d[\d -]{3,})\W*", re.I)      # what a form has under its label


def identifying(lines):
    """(line index, start, end, what) of Social Security, card and account
    numbers and dates of birth: beside their label, or on the line under it."""
    for i, line in enumerate(lines):
        under = lines[i + 1] if i + 1 < len(lines) else ""
        alone = ALONE.fullmatch(under)
        for m in re.finditer(SSN, line):
            yield i, m.start(), m.end(), "SSN"
        for m in re.finditer(SSN_LABEL + r"[^\n\d]{0,14}(\d{9})(?!\d)", line, re.I):
            yield i, m.start(1), m.end(1), "SSN"
        if alone and re.search(SSN_LABEL + r"\W*$", line, re.I) and len(re.sub(r"\D", "", under)) == 9:
            yield i + 1, alone.start(1), alone.end(1), "SSN"
        for start, end in cards(line):
            yield i, start, end, "card"
        for m in re.finditer(ACCOUNT + r"[^\n\d]{0,15}?((?:[A-Z]{1,4}[ -]?)?\d[\d -]{4,})", line, re.I):
            value = re.sub(r"^[a-z]{1,4} (?=\d)", "", m.group(1)).strip(" -")
            if len(re.sub(r"\D", "", value)) >= 5 and not re.match(r"(?:19|20)\d\d-\d\d-\d\d$", value):
                at = m.start(1) + m.group(1).index(value)
                yield i, at, at + len(value), "account"
        if alone and re.search(ACCOUNT + r"(?:\s(?:number|no\.?|num|id|\#))?\W*$", line, re.I) and len(re.sub(r"\D", "", under)) >= 5:
            yield i + 1, alone.start(1), alone.end(1), "account"
        for m in re.finditer(BORN, line, re.I):
            day = re.compile(r"[^\n\d]{0,14}?(%s)" % A_DAY, re.I).match(line, m.end())
            if day:
                yield i, day.start(1), day.end(1), "birth date"
            elif not line[m.end():].strip(" :"):
                day = re.match(r"\W*(%s)\W*$" % A_DAY, under, re.I)
                if day:
                    yield i + 1, day.start(1), day.end(1), "birth date"


MAILS = re.compile(r"(?<![\w.+-])[\w.+-]*\w\s?@\s?\w[\w-]*(?:\s?\.\s?\w[\w-]*)*\s?\.\s?(?:%s|[a-z]{2,4})\b" % ENDINGS, re.I)


def redacted(lines):
    """The lines with what identifies a person blanked. Looked at again with
    what was found covered: words that recognition ran together hide one thing
    behind another. Parts that overlap are cut as one."""
    cut, now = [[] for _ in lines], [str(x) for x in lines]
    for _ in range(6):
        new = [(i, a, b, what) for i, a, b, what in identifying(now)] + [(i, m.start(), m.end(), "email") for i, x in enumerate(now) for m in MAILS.finditer(x)]
        for name, finder in (("code", codes), ("phone", phones)):
            for n, _, shown in finder(now, None):
                new += [(n - 1, m.start(), m.end(), name) for m in re.finditer(re.escape(shown), now[n - 1])]
        new = [x for x in new if re.search(r"[^\u2588\s]", now[x[0]][x[1]:x[2]])]
        if not new:
            break
        for i, a, b, what in new:
            cut[i].append((a, b, what))
            now[i] = now[i][:a] + "\u2588" * (b - a) + now[i][b:]
    out = []
    for i, line in enumerate(lines):
        whole = []
        for a, b, what in sorted(cut[i], key=lambda x: (x[0], -x[1])):
            if whole and a < whole[-1][1]:
                whole[-1][1] = max(whole[-1][1], b)
            else:
                whole.append([a, b, what])
        for a, b, what in reversed(whole):
            line = line[:a] + "[%s]" % what + line[b:]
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


def same_quotes(text):
    """The keyboard of an iPhone types curly quotes, and a page may have either kind."""
    return text.translate({0x2018: "'", 0x2019: "'", 0x201a: "'", 0x201c: '"', 0x201d: '"', 0x201e: '"'})


def matcher(text, opts):
    if opts.regex:
        try:
            pattern = re.compile(text, re.I)
        except re.error as e:
            raise Stop("That pattern isn't valid: %s." % e) from None
        return lambda line: bool(pattern.search(line))
    if opts.near:
        return lambda line: nearly(text, line)
    low = same_quotes(text).lower()
    return lambda line: low in same_quotes(line).lower()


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
    h.update(json.dumps(how + [name for name in LAID_OUT if getattr(opts, name)]).encode())
    return h.hexdigest()


PREPARED = ("gray", "invert", "contrast", "sharpen", "bigger", "bw", "straighten", "denoise", "rotate", "crop", "part",
            "no_bars", "border", "flatten")
LAID_OUT = ("trim", "auto", "doubt", "sure", "chat", "blocks", "columns", "table", "rows", "pairs")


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
    found = [(os.path.getmtime(p), p) for p in found if os.path.basename(p) != "prepared.png"]
    # Where a-Shell's Shortcuts action "Put File" leaves things. Such a copy
    # keeps the picture's own date, so what counts is when it came.
    given = put_folder()
    if given:
        found += [(os.stat(p).st_ctime, p) for p in folder_pictures(given, False)]
    return [p for _, p in sorted(found)[-count:]]


def put_folder():
    folder = os.environ.get("SHORTCUTS")
    return folder if folder and os.path.isdir(folder) and not os.path.samefile(folder, DOCS) else None


def picked():
    """The photos chosen in the Photos picker, through a-Shell's `photos` command."""
    status, _, err = command(["photos", "--select"], timeout=1800)
    why = " ".join(err.decode("utf-8", "replace").split())
    if status == 127:
        raise OSError("this %s has no photos command yet: update it in the App Store" % app_name())
    if "limited" in why:
        raise OSError("%s needs Limited Access to Photos: Settings, Apps, %s, Photos, Limited Access" % (app_name(), app_name()))
    folder = os.path.join(DOCS, "Photos")
    found = [] if not os.path.isdir(folder) else folder_pictures(folder, True)
    if not found:
        raise OSError(re.sub("^photos: ", "", why).rstrip(".") or "no photo was chosen")
    # Kept as 1-0-IMG_0012.HEIC in a folder of its own.
    return sorted(((re.sub(r"^\d+-\d+-", "", os.path.basename(p)), p) for p in found), key=lambda f: natural(f[0]))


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
    path = os.path.join(work, "web-%d%s" % (next(MADE), end))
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
                made = os.path.join(work, "zip-%d%s" % (next(MADE), os.path.splitext(info.filename)[1].lower()))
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
        if word == "pick" and not os.path.exists(word):
            try:
                out += [(name, "picture", path) for name, path in picked()]
            except OSError as e:
                failed.append(("pick", str(e)))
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
        began, more = time.time(), {}
        try:
            if kind == "text":
                lines, how = what, ""
            elif kind == "screen":
                lines, how = read_screen(opts)
            else:
                made = reading_id(what, opts)
                old = next((r for r in saved() if r["id"] == made), None) if keep and not (opts.again or opts.keep_prepared) else None
                if old and opts.new:
                    continue
                if old:
                    lines, how, more = [str(x) for x in old["lines"]], "read before", {k: old[k] for k in ("chat", "table") if isinstance(old.get(k), list)}
                elif opts.chat or opts.table or opts.blocks or opts.columns or opts.rows:
                    lines, how, more = laid_out(what, opts, work)
                else:
                    lines, how = read_picture(what, opts, work)
                    if opts.pairs:
                        lines, how = with_prices(what, lines, how, opts, work)
                tags = [str(t) for t in (old or {}).get("tags") or []]
                if keep and (not old or (opts.tag and opts.tag not in tags)):
                    tags += [opts.tag] if opts.tag and opts.tag not in tags else []
                    save(dict({"id": made, "file": name, "when": int(time.time()), "lines": lines}, **more, **({"tags": tags} if tags else {})))
                if opts.once and put_folder() and os.path.dirname(os.path.abspath(what)) == os.path.abspath(put_folder()):
                    os.remove(what)
        except OSError as e:
            failed.append((name, e.strerror or str(e)))
            continue
        out.append(dict(more, file=name, lines=lines, how=how, seconds=round(time.time() - began, 2)))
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
        header, rows = as_rows(readings, asked)
        buffer = io.StringIO()
        sheet = csv.writer(buffer, lineterminator="\n")
        sheet.writerow(header)
        sheet.writerows([cell(v) if isinstance(v, str) else v for v in row] for row in rows)
        return buffer.getvalue()
    if opts.html or opts.large:
        parts = [("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
                 "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n<title>What the pictures say</title>\n"
                 "<style>:root{color-scheme:light dark}body{font:%s/1.5 -apple-system,system-ui,sans-serif;max-width:40rem;"
                 "margin:0 auto;padding:1.25rem}h2{font-size:1.1em;margin:1.5rem 0 .25rem}p{margin:%s 0}</style>\n</head>\n<body>\n") % (
                     ("32px", ".6rem") if opts.large else ("17px", ".15rem"))]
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


def as_rows(readings, asked):
    """(header, rows) of a result, for a sheet."""
    if asked:
        return ["file", "kind", "value", "as_written", "line"], [[r["file"], f["kind"], f["value"], f["shown"], f["line"] or ""] for r in readings for f in r["found"]
                                                                  if f["kind"] in asked]
    return ["file", "line", "text"], [[r["file"], n, x] for r in readings for n, x, hit in r["picked"] if hit]


def typed(row):
    """A find's row with its value as what it is: money as money, a full date as a date."""
    file, kind, value, shown, line = row
    if kind in ("amounts", "total", "sum"):
        value = Decimal(value)
    elif kind in ("dates", "deadlines", "returns") and len(value) == 10:
        value = datetime.date.fromisoformat(value)
    return [file, kind, value, shown, line]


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
        if last is not None and opts.blocks and not opts.numbers:
            out.append("")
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
        with open(path, how, **({} if "b" in how else {"encoding": "utf-8", "newline": ""})) as f:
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


def aloud(text, opts):
    path = os.path.join(opts.work, "say.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    how = (["-r", "%.2f" % (opts.rate / 100)] if opts.rate else []) + (["-v", opts.voice] if opts.voice else [])
    if command(["say"] + how + ["-f", path], timeout=3600)[0]:
        raise Stop("It can't be read aloud here.")


# ------------------------------------------------------------- sheets and documents

def printable(text):
    """Text that XML can hold."""
    return html.escape(re.sub("[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", str(text)), quote=False)


def packed(path, parts):
    """A .xlsx or .docx: a zip of these parts."""
    try:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for name, body in parts:
                z.writestr(name, '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + body)
    except OSError as e:
        raise Stop("%s can't be written: %s." % (shown_path(path), e.strerror or e)) from None


OPEN_XML = "http://schemas.openxmlformats.org/"
OFFICE = "application/vnd.openxmlformats-officedocument."


def related(*targets):
    return '<Relationships xmlns="%spackage/2006/relationships">%s</Relationships>' % (OPEN_XML, "".join(
        '<Relationship Id="rId%d" Type="%sofficeDocument/2006/relationships/%s" Target="%s"/>' % (i, OPEN_XML, kind, target)
        for i, (kind, target) in enumerate(targets, 1)))


def content_types(*parts):
    return ('<Types xmlns="%spackage/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>%s</Types>') % (OPEN_XML, "".join(
                '<Override PartName="/%s" ContentType="%s%s+xml"/>' % (name, OFFICE, kind) for name, kind in parts))


def column_name(i):
    name = ""
    while True:
        name = chr(65 + i % 26) + name
        i = i // 26 - 1
        if i < 0:
            return name


def write_xlsx(path, header, rows, add_up=()):
    """One sheet. A Decimal is money, a date a date, an int or float a number;
    all else is text, never a formula. `add_up`: columns with a sum below them."""
    def cell_xml(at, value, bold=False):
        if isinstance(value, bool) or value is None or value == "":
            return ""
        if isinstance(value, Decimal):
            return '<c r="%s" s="%d"><v>%s</v></c>' % (at, 5 if bold else 2, value)
        if isinstance(value, datetime.date):
            return '<c r="%s" s="3"><v>%d</v></c>' % (at, (value - datetime.date(1899, 12, 30)).days)
        if isinstance(value, (int, float)):
            return '<c r="%s"><v>%s</v></c>' % (at, value)
        return '<c r="%s" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (at, 1 if bold else 4, printable(str(value)[:32000]))
    out = []
    for n, row in enumerate([header] + rows, 1):
        out.append('<row r="%d">%s</row>' % (n, "".join(cell_xml(column_name(i) + str(n), v, n == 1) for i, v in enumerate(row))))
    if add_up and rows:
        n, cells = len(rows) + 2, cell_xml("A%d" % (len(rows) + 2), "Total", True)
        for i in add_up:
            values = [r[i] for r in rows if isinstance(r[i], Decimal)]
            at = column_name(i)
            cells += '<c r="%s%d" s="5"><f>SUM(%s2:%s%d)</f><v>%s</v></c>' % (at, n, at, at, n - 1, sum(values, Decimal(0)))
        out.append('<row r="%d">%s</row>' % (n, cells))
    widths = [min(60, max([8] + [len(str(r[i])) + 2 for r in [header] + rows if i < len(r)])) for i in range(len(header))]
    main_ = OPEN_XML + "spreadsheetml/2006/main"
    sheet = ('<worksheet xmlns="%s"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
             '</sheetView></sheetViews><cols>%s</cols><sheetData>%s</sheetData></worksheet>') % (
                 main_, "".join('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i, i, w) for i, w in enumerate(widths, 1)), "".join(out))
    styles = ('<styleSheet xmlns="%s"><numFmts count="2"><numFmt numFmtId="164" formatCode="&quot;$&quot;#,##0.00"/><numFmt numFmtId="165" formatCode="yyyy\\-mm\\-dd"/></numFmts>'
              '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
              '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
              '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
              '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="6">'
              '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
              '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
              '<xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="164" fontId="1" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>'
              '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>') % main_
    packed(path, [("[Content_Types].xml", content_types(("xl/workbook.xml", "spreadsheetml.sheet.main"), ("xl/worksheets/sheet1.xml", "spreadsheetml.worksheet"),
                                                        ("xl/styles.xml", "spreadsheetml.styles"))),
                  ("_rels/.rels", related(("officeDocument", "xl/workbook.xml"))),
                  ("xl/workbook.xml", '<workbook xmlns="%s" xmlns:r="%sofficeDocument/2006/relationships"><sheets><sheet name="ictrl-ocr" sheetId="1" r:id="rId1"/></sheets></workbook>' % (main_, OPEN_XML)),
                  ("xl/_rels/workbook.xml.rels", related(("worksheet", "worksheets/sheet1.xml"), ("styles", "styles.xml"))),
                  ("xl/styles.xml", styles), ("xl/worksheets/sheet1.xml", sheet)])


def write_docx(path, sections):
    """A Word document: [(heading or "", paragraphs)]."""
    def paragraph(text, head=False):
        look = '<w:rPr><w:b/><w:sz w:val="28"/></w:rPr>' if head else ""
        runs_ = '<w:r><w:tab/></w:r>'.join('<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (look, printable(t)) for t in text.split("\t"))
        return "<w:p>%s%s</w:p>" % ("<w:pPr><w:keepNext/></w:pPr>" if head else "", runs_)
    body = "".join((paragraph(head, True) if head else "") + "".join(paragraph(p) for p in paragraphs) for head, paragraphs in sections)
    page = '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr>'
    packed(path, [("[Content_Types].xml", content_types(("word/document.xml", "wordprocessingml.document.main"))),
                  ("_rels/.rels", related(("officeDocument", "word/document.xml"))),
                  ("word/document.xml", '<w:document xmlns:w="%swordprocessingml/2006/main"><w:body>%s%s</w:body></w:document>' % (OPEN_XML, body, page))])


def named_file(name, end):
    """A free path in Documents for a file the person named, with the right ending."""
    name = os.path.expanduser(name)
    return free_name(os.path.join(DOCS, name if name.lower().endswith(end) else name + end))


def as_text(value):
    return "" if value is None else "%.2f" % value if isinstance(value, Decimal) else value.isoformat() if isinstance(value, datetime.date) else str(value)


def hand_out(header, rows, plain, opts, add_up=(), sections=None):
    """Rows in the format asked for, or `plain` lines; to where it was asked to go."""
    done = False
    if opts.xlsx:
        path = named_file(opts.xlsx, ".xlsx")
        write_xlsx(path, header, rows, add_up)
        say("Saved: " + shown_path(path))
        done = True
    if opts.docx:
        path = named_file(opts.docx, ".docx")
        write_docx(path, sections if sections is not None else [("", plain)])
        say("Saved: " + shown_path(path))
        done = True
    if opts.json:
        text = json.dumps([dict(zip(header, [None if v is None else v if isinstance(v, (int, float)) else as_text(v) for v in row])) for row in rows],
                          ensure_ascii=False, indent=2) + "\n"
    elif opts.csv:
        buffer = io.StringIO()
        sheet = csv.writer(buffer, lineterminator="\n")
        sheet.writerow(header)
        sheet.writerows([v if isinstance(v, (int, float)) else cell(as_text(v)) for v in row] for row in rows)
        text = buffer.getvalue()
    else:
        text = "\n".join(plain) + "\n" if plain else ""
    if not done or opts.out or opts.append or opts.copy or opts.json or opts.csv:
        deliver(text, opts)


# ------------------------------------------------------------- chats

def conversation(readings, names, opts):
    """Everything asked of chat screenshots, as one conversation."""
    said, last = [], None
    for r in readings:
        here = ["%s\x1f%s\x1f%s" % (who or "", text, r["file"]) for who, text in r.get("chat") or []]
        if last is None:
            said = here
        else:       # the same message at the bottom of one and the top of the next is there once
            marks = {}
            for item in said + here:
                marks.setdefault(item.rsplit("\x1f", 1)[0], item)
            said = overlap([x.rsplit("\x1f", 1)[0] for x in said], [x.rsplit("\x1f", 1)[0] for x in here], 3)
            said = [marks[x] for x in said]
        last = r
    messages = []
    for item in said:
        who, text, file = item.split("\x1f")
        text = " ".join(cleaned([text], opts))
        if text:
            messages.append({"who": who or None, "text": text, "file": file})
    called = {"me": opts.me or "Me", "them": opts.them or "Them"}
    if opts.unanswered:
        mine = max([i for i, m in enumerate(messages) if m["who"] == "me"] or [-1])
        messages = [dict(m, text=q) for m in messages[mine + 1:] if m["who"] == "them" for _, q, _ in questions([m["text"]], opts)]
    if opts.only:
        messages = [m for m in messages if m["who"] == opts.only]
    if opts.find is not None or opts.without is not None:
        picked = searched([m["text"] for m in messages], opts)
        messages = [messages[n - 1] for n, _, _ in picked]
    if opts.stats:
        for who in ("me", "them"):
            mine = [m["text"] for m in messages if m["who"] == who]
            say("%s: %d message%s, %d words" % (called[who], len(mine), "" if len(mine) == 1 else "s", len(" ".join(mine).split())))
        return bool(messages)
    if names:
        rows = [[called.get(m["who"], ""), f["kind"], f["value"], f["shown"], m["file"]] for m in messages for f in finds([m["text"]], names, opts)]
        plain = ["%s%s" % (r[0] + ": " if r[0] else "", pretty({"kind": r[1], "value": r[2], "shown": r[3]})) for r in rows]
        header = ["who", "kind", "value", "as_written", "file"]
    else:
        rows = [[called.get(m["who"], ""), m["text"], m["file"]] for m in messages]
        plain = ["%s: %s" % (called[m["who"]], m["text"]) if m["who"] else "-- %s --" % m["text"] for m in messages]
        header = ["who", "message", "file"]
    if opts.count:
        rows, plain, header = [[len(rows)]], [str(len(rows))], ["count"]
        hand_out(header, rows, plain, opts)
        return bool(rows[0][0])
    if rows or opts.json or opts.csv:
        hand_out(header, rows, plain, opts)
        if opts.say and rows:
            aloud("\n".join(plain), opts)
    return bool(rows)


def as_number(text):
    """$1,234.50 as money and 12.5 as a number; anything else, such as 0042, stays text."""
    if re.fullmatch(r"\$(?:\d{1,3}(?:,\d{3})+|\d+)\.\d\d", text):
        return Decimal(text[1:].replace(",", ""))
    return float(text) if re.fullmatch(r"-?(?:0|[1-9]\d{0,9})(?:\.\d+)?", text) else text


def tables(readings, opts):
    """--table: the rows with their cells kept apart, whatever the format."""
    rows = [[("" if v is None else str(v)) for v in row] for r in readings for row in r.get("table") or []]
    if not rows:
        return False
    wide = max(len(row) for row in rows)
    rows = [row + [""] * (wide - len(row)) for row in rows]
    if opts.md:
        bar = [row[:] for row in rows]
        plain = ["| %s |" % " | ".join(c.replace("|", "\\|") for c in row) for row in bar]
        plain.insert(1, "|" + " --- |" * wide)
    else:
        plain = ["\t".join(row) for row in rows]
    first, rest = rows[0], rows[1:]
    if opts.xlsx:
        rest = [[as_number(v) for v in row] for row in rest]
    hand_out(first, rest, plain, opts, sections=[("", plain)])
    return True


# ------------------------------------------------------------- receipts

PAID = (("Apple Pay", r"\bapple pay\b"), ("Visa", r"\bvisa\b"), ("Mastercard", r"\bmaster\s?card\b"), ("Amex", r"\bamex\b|\bamerican express\b"),
        ("Discover", r"\bdiscover\b"), ("EBT", r"\bebt\b"), ("Debit", r"\bdebit\b"), ("Cash", r"\bcash\b(?! ?back)"))
KINDS = (("gas", r"\b(?:shell|exxon|mobil|chevron|circle k|racetrac|murphy usa|texaco|valero|unleaded|gallons?|pump)\b"),
         ("pharmacy", r"\b(?:cvs|walgreens|rite aid|pharmacy|rx)\b"),
         ("groceries", r"\b(?:walmart|wal-mart|kroger|rouses|winn-dixie|albertsons|aldi|trader joe'?s|whole foods|costco|sam'?s club|publix|grocery|market|supermarket)\b"),
         ("eating out", r"\b(?:restaurant|cafe|coffee|grill|pizza|burger|kitchen|bar|server|table \d+|guests?|gratuity|dine in|take ?out|mcdonald'?s|starbucks)\b"),
         ("home", r"\b(?:home depot|lowe'?s|hardware|ikea|furniture)\b"))
NOT_AN_ITEM = (r"\b(?:sub-?\s?total|total|tax|tip|gratuity|change|cash|tend(?:er)?(?:ed)?|visa|master\s?card|amex|discover|debit|credit|ebt|balance|due|paid|payment"
               r"|auth|approved|saved|savings|amount|points|rewards|apple pay)\b")


def receipt(lines, opts):
    """What one receipt says, by its own words; what it doesn't say stays None."""
    out = dict.fromkeys(("date", "time", "store", "total", "tax", "tip", "paid"))
    out["items"] = []
    for line in without_clock(lines)[:8]:
        if len(re.findall(r"[^\W\d_]", line)) < 3 or list(dates([line], opts)) or list(addresses([line], opts)) or list(phones([line], opts)) or list(amounts([line], opts)):
            continue
        if re.search(r"\b(?:receipt|invoice|welcome|thank you|customer copy|store #?\d|www\.|cashier|order)\b|:\s", line, re.I):
            continue
        out["store"] = re.sub(r"\s*#\s?\d+$", "", line.strip(" *-=")).strip(" *-=")
        break
    found = [v for _, v, _ in dates(lines, opts) if len(v) == 10]
    out["date"] = datetime.date.fromisoformat(found[0]) if found else None
    out["time"] = next((v for _, v, _ in times(lines, opts)), None)
    whole_ = next((v for _, v, _ in total(lines, opts)), None)
    out["total"] = Decimal(whole_) if whole_ else None
    for line in lines:
        here = list(amounts([line], opts))
        if here and re.search(r"\b(?:sales |state |city |local )?tax\b", line, re.I) and not re.search(r"\btotal\b|taxable|tax id|before tax", line, re.I):
            out["tax"] = (out["tax"] or Decimal(0)) + Decimal(here[-1][1])
        elif here and re.search(r"\b(?:tip|gratuity)\b", line, re.I) and not re.search(r"suggest|\d\s?%", line, re.I):
            out["tip"] = Decimal(here[-1][1])
        m = re.fullmatch(r"(.*[^\W\d_]{2}.*?)\s+(-?)\s?\$?\s?(\d{1,3}(?:,\d{3})+\.\d\d|\d{1,6}\.\d\d)(-?)(?:\s?[A-Z*]{1,2})?", line.strip())
        if m and not re.search(NOT_AN_ITEM, line, re.I):
            price = Decimal(m.group(3).replace(",", ""))
            out["items"].append((m.group(1).strip(" .:"), -price if m.group(2) or m.group(4) else price))
    text = "\n".join(lines)
    kind = next((name for name, words in PAID if re.search(words, text, re.I)), None)
    last = re.search(r"(?:[x*\u2022.#]{2,}[ -]?|ending (?:in|with)\s|(?:card|acct|account)\s?(?:no\.?|#|:)*\s?[x*\u2022]*)(\d{4})(?!\d)", text, re.I)
    out["paid"] = " ".join(x for x in (kind, last.group(1) if last else None) if x) or None
    out["kind"] = next((name for name, words in KINDS if re.search(words, text, re.I)), "other")
    out["check"] = None
    if out["items"] and out["total"] is not None:
        off = out["total"] - sum(p for _, p in out["items"]) - (out["tax"] or 0) - (out["tip"] or 0)
        out["check"] = "adds up" if not off else "off by $%.2f" % abs(off)
    return out


def dollars(value):
    return "" if value is None else "%s$%s" % ("-" if value < 0 else "", "{:,.2f}".format(abs(value)))


def with_prices(path, lines, how, opts, work):
    """A receipt's lines with each price beside its thing. When prices came out
    as lines of their own the picture is read again row by row; that reading
    counts if it leaves fewer of them alone and has as much text in it."""
    def alone(some):
        return sum(1 for x in some if re.fullmatch(r"-?\s?\$?\s?\d{1,3}(?:,?\d{3})*\.\d\d-?(?:\s?[A-Z]{1,2})?", x.strip()))
    if alone(lines) < 2 or path.lower().endswith(".pdf"):
        return lines, how
    try:
        rows, _, _ = laid_out(path, argparse.Namespace(**dict(vars(opts), rows=True)), work)
    except OSError:
        return lines, how
    if alone(rows) < alone(lines) and len(key("".join(rows))) >= 0.85 * len(key("".join(lines))):
        return rows, "row by row"
    return lines, how


def receipts(words, opts, work):
    opts.pairs = True
    failed, found, twice = [], [], []
    for r in read_all(words or ["last"], opts, work, failed):
        one = dict(receipt(cleaned(r["lines"], opts), opts), file=r["file"])
        if one["total"] is None and not one["items"]:
            failed.append((r["file"], "it doesn't look like a receipt: no total and no prices"))
            continue
        same = next((o for o in found if o["total"] == one["total"] and o["date"] == one["date"] and key(o["store"] or "") == key(one["store"] or "")
                     and (o["time"] is None or one["time"] is None or o["time"] == one["time"])), None)
        if same and one["total"] is not None:
            twice.append("%s is the same receipt as %s: counted once." % (one["file"], same["file"]))
        else:
            found.append(one)
    found.sort(key=lambda o: (o["date"] or datetime.date.max, o["file"]))
    whole_ = sum((o["total"] for o in found if o["total"] is not None), Decimal(0))
    if opts.items:
        header = ["date", "store", "item", "price", "file"]
        rows = [[o["date"], o["store"], name, price, o["file"]] for o in found for name, price in o["items"]]
        plain = ["%s  %s" % (dollars(price).rjust(9), name) for _, _, name, price, _ in rows]
        add_up = (3,)
    elif opts.by:
        groups = {}
        for o in found:
            name = {"month": o["date"].strftime("%Y-%m") if o["date"] else "no date", "store": o["store"] or "no name", "kind": o["kind"]}[opts.by]
            groups.setdefault(key(name) if opts.by == "store" else name, [name, 0, Decimal(0)])
            group = groups[key(name) if opts.by == "store" else name]
            group[1] += 1
            group[2] += o["total"] or 0
        header, add_up = [opts.by, "receipts", "total"], (2,)
        rows = sorted(groups.values(), key=(lambda g: g[0]) if opts.by == "month" else (lambda g: (-g[2], g[0])))
        plain = ["%s  %s (%d)" % (dollars(t).rjust(9), name, n) for name, n, t in rows]
    else:
        header, add_up = ["date", "store", "total", "tax", "tip", "paid", "kind", "check", "file"], (2, 3, 4)
        rows = [[o[k] for k in header] for o in found]
        plain = []
        for o in found:
            more = [x for x in ("tax " + dollars(o["tax"]) if o["tax"] is not None else "", "tip " + dollars(o["tip"]) if o["tip"] is not None else "",
                                o["paid"] or "", o["kind"], o["check"] or "") if x]
            plain += ["%s  %s  %s" % (o["date"] or "no date   ", dollars(o["total"]) or "no total", o["store"] or "no store name"), "  %s  [%s]" % (", ".join(more), o["file"])]
    if found:
        hand_out(header, rows, plain + ["%s  total of %d receipt%s" % (dollars(whole_).rjust(9), len(found), "" if len(found) == 1 else "s")], opts, add_up)
    for line in twice:
        note(line)
    return after_failures(failed, 0 if found else 1)


def timeline(words, opts, work):
    """Every line with a date, from all the pictures, in the order of the dates."""
    failed, found = [], []
    for r in read_all(words or ["last"], opts, work, failed):
        lines = cleaned(r["lines"], opts)
        for n, value, _ in dates(lines, opts):
            when = next((v for _, v, _ in times([lines[n - 1]], opts)), "")
            found.append((len(value) != 10, value, when, r["file"], lines[n - 1]))
    seen, rows = set(), []
    for _, value, when, file, line in sorted(found):
        if (value, when, key(line)) not in seen:
            seen.add((value, when, key(line)))
            rows.append([value, when, line, file])
    if rows:
        hand_out(["date", "time", "text", "file"], rows, ["%s%s  %s  [%s]" % (d.rjust(10), " " + t if t else "", x, f) for d, t, x, f in rows], opts)
    elif not failed:
        say("No dates were found.")
    return after_failures(failed, 0 if rows else 1)


# ------------------------------------------------------------- the evidence log

EVIDENCE = os.path.join(DOCS, "Evidence")


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def entry_hash(entry):
    """The fingerprint of a log entry: of all it says, and so of the entry before it."""
    body = {k: v for k, v in entry.items() if k != "entry"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def case_folder(opts):
    name = re.sub(r"\s+", " ", re.sub(r"[^\w .-]", " ", opts.case or "general")).strip(" .-")
    if not name:
        raise Stop("--case takes a name: --case \"custody\"")
    return name, os.path.join(EVIDENCE, name)


def log_entries(folder):
    """[(line number, entry or None when that line is damaged)]"""
    try:
        with open(os.path.join(folder, "log.jsonl"), encoding="utf-8", errors="replace") as f:
            lines = [x for x in f.read().split("\n") if x.strip()]   # splitlines() would cut an entry at a U+2028 in its text
    except FileNotFoundError:
        return []
    except OSError as e:
        raise Stop("The log can't be read: %s." % (e.strerror or e)) from None
    out = []
    for n, line in enumerate(lines, 1):
        try:
            entry = json.loads(line)
        except ValueError:
            entry = None
        out.append((n, entry if isinstance(entry, dict) and isinstance(entry.get("entry"), str) else None))
    return out


def evidence_add(words, opts, work):
    if not words:
        raise Stop("Say which: ictrl-ocr evidence photo.png --note \"what it shows\"")
    name_, folder = case_folder(opts)
    log = log_entries(folder)
    if any(e is None for _, e in log):
        raise Stop("This log has a damaged line, so nothing is added to it.\nTo see where: ictrl-ocr evidence verify --case \"%s\"" % name_)
    entries, failed, added = [e for _, e in log], [], 0
    for name, kind, path in sources(words, opts, work, failed):
        if kind != "picture":
            failed.append((name, "only pictures and PDFs"))
            continue
        try:
            mark = file_hash(path)
            old = next((e for e in entries if e.get("sha256") == mark), None)
            if old:
                say("%s is in the log already, as #%s." % (name, old.get("number")))
                added += 1
                continue
            number = len(entries) + 1
            kept = "%04d-%s" % (number, re.sub(r"[^\w.-]+", "_", os.path.basename(name)))
            os.makedirs(os.path.join(folder, "files"), exist_ok=True)
            copy = os.path.join(folder, "files", kept)
            shutil.copyfile(path, copy)
            if file_hash(copy) != mark:
                os.remove(copy)
                raise OSError("the copy didn't come out the same; nothing was logged")
            os.chmod(copy, 0o444)
            try:
                text = [tidy(x) for x in read_picture(path, opts, work)[0]]
            except OSError as e:
                note("%s: logged, but its text can't be read (%s)." % (name, e.strerror or e))
                text = []
            entry = {"number": number, "logged": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "file": os.path.basename(name),
                     "kept": kept, "size": os.path.getsize(copy), "sha256": mark, "taken": camera_data(path).get("taken"), "note": opts.note or "",
                     "text": [x for x in text if x], "before": entries[-1]["entry"] if entries else ""}
            entry["entry"] = entry_hash(entry)
            with open(os.path.join(folder, "log.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
        except OSError as e:
            failed.append((name, e.strerror or str(e)))
            continue
        entries.append(entry)
        added += 1
        say("#%d  %s  logged %s%s" % (number, name, entry["logged"], ", taken " + entry["taken"] if entry["taken"] else ""))
        say("    SHA-256 " + mark)
    if added:
        say("Log: %s" % shown_path(folder))
    return after_failures(failed, 0 if added else 1)


def evidence_verify(words, opts):
    name, folder = case_folder(opts)
    log = log_entries(folder)
    if not log:
        raise Stop("There is no log called \"%s\" here." % name)
    wrong, before, good = [], "", {}
    for n, entry in log:
        if entry is None:
            wrong.append("line %d of the log is damaged" % n)
            before = None
            continue
        if entry.get("number") != n:
            wrong.append("#%s stands at place %d: an entry was removed or moved" % (entry.get("number"), n))
        if before is not None and entry.get("before") != before:
            wrong.append("#%s doesn't follow the entry before it: one was removed, added or changed" % entry.get("number"))
        if entry_hash(entry) != entry["entry"]:
            wrong.append("#%s: what the log says about it was changed" % entry.get("number"))
        before = entry["entry"]
        good[n] = entry["entry"]
        copy = os.path.join(folder, "files", os.path.basename(str(entry.get("kept"))))
        if not os.path.isfile(copy):
            wrong.append("#%s: the kept copy is gone (%s)" % (entry.get("number"), entry.get("kept")))
        elif file_hash(copy) != entry.get("sha256"):
            wrong.append("#%s: the kept copy was changed (%s)" % (entry.get("number"), entry.get("kept")))
    for word in words:
        m = re.fullmatch(r"(\d{1,6})-([0-9a-f]{64})", word.strip().lower())
        if not m:
            raise Stop("A seal looks like 5-3f0c... as ictrl-ocr evidence seal prints it.")
        if good.get(int(m.group(1))) != m.group(2):
            wrong.append("the log isn't the one that seal was made from")
        else:
            say("The seal fits: the first %s entries are as they were when it was made." % m.group(1))
    for line in wrong:
        say("WRONG  " + line)
    if not wrong:
        say("%d entr%s in \"%s\": every kept copy and every entry is as it was logged." % (len(log), "y" if len(log) == 1 else "ies", name))
    return 1 if wrong else 0


def evidence_seal(opts):
    name, folder = case_folder(opts)
    log = log_entries(folder)
    if not log:
        raise Stop("There is no log called \"%s\" here." % name)
    if log[-1][1] is None:
        raise Stop("The last line of this log is damaged.")
    say("%d-%s" % (len(log), log[-1][1]["entry"]))
    say("Send yourself that line by e-mail: its date shows the log existed by then.")
    say("To check it later: ictrl-ocr evidence verify THAT-LINE --case \"%s\"" % name)
    return 0


def evidence_list(words, opts):
    name, folder = case_folder(opts)
    want = " ".join(words)
    has = matcher(want, opts) if want else None
    rows, plain = [], []
    for _, e in log_entries(folder):
        if e is None:
            continue
        hits = [str(x) for x in e.get("text") or [] if has and has(str(x))]
        if has and not hits and not has(str(e.get("note"))) and not has(str(e.get("file"))):
            continue
        rows.append([e.get("number"), e.get("logged"), e.get("taken"), e.get("file"), e.get("note"), e.get("sha256"), "\n".join(map(str, e.get("text") or []))])
        plain.append("#%s  %s  %s%s" % (e.get("number"), str(e.get("logged"))[:16].replace("T", " "), e.get("file"), "  " + str(e["note"]) if e.get("note") else ""))
        plain += ["    " + x for x in hits[:5]]
    if not rows:
        say("Nothing in \"%s\"%s." % (name, " has that" if want else ""))
        return 1
    hand_out(["number", "logged", "taken", "file", "note", "sha256", "text"], rows, plain, opts)
    return 0


def evidence_export(opts, work):
    """The log as one page to print or send, a sheet, or a list of checksums."""
    name, folder = case_folder(opts)
    entries = [e for _, e in log_entries(folder) if e]
    if not entries:
        raise Stop("There is no log called \"%s\" here." % name)
    day = datetime.date.today().isoformat()
    if opts.checksums:
        path = free_name(os.path.join(DOCS, "%s-SHA256SUMS-%s.txt" % (name.replace(" ", "-"), day)))
        written(path, "w", "".join("%s  %s\n" % (e.get("sha256"), e.get("kept")) for e in entries))
        say("Saved: %s\nAny SHA-256 tool can check the files in %s with it." % (shown_path(path), shown_path(os.path.join(folder, "files"))))
        return 0
    if opts.xlsx or opts.csv or opts.json:
        return evidence_list([], opts)
    if opts.pdf:
        path = free_name(os.path.join(DOCS, "%s-log-%s.pdf" % (name.replace(" ", "-"), day)))
        written(path, "wb", evidence_pdf(name, folder, entries, work))
        say("Saved: " + shown_path(path))
        return 0
    out = [("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<title>%s</title>\n<style>body{font:15px/1.45 -apple-system,system-ui,sans-serif;max-width:46rem;margin:0 auto;padding:1.25rem;color:#111;background:#fff}"
            "section{border-top:1px solid #999;padding:1rem 0;break-inside:avoid}h2{font-size:1.1rem;margin:0 0 .5rem}dl{margin:0}dt{font-weight:600}dd{margin:0 0 .4rem;overflow-wrap:anywhere}"
            "img{max-width:100%%;max-height:34rem;border:1px solid #ccc;margin:.5rem 0}</style>\n</head>\n<body>\n<h1>%s</h1>\n<p>%d entries. Made %s.</p>\n")
           % (html.escape("Log: " + name), html.escape("Log: " + name), len(entries), day)]
    for e in entries:
        copy = os.path.join(folder, "files", os.path.basename(str(e.get("kept"))))
        same = os.path.isfile(copy) and file_hash(copy) == e.get("sha256")
        picture = ""
        if same and not copy.lower().endswith(".pdf"):
            with contextlib.suppress(OSError):
                small = magick(plain_path(copy, work), ["-strip", "-resize", "900x", "-quality", "80"], work, ".jpg")
                with open(small, "rb") as f:
                    picture = '<img alt="Picture %s, shown smaller" src="data:image/jpeg;base64,%s">\n' % (e.get("number"), base64.b64encode(f.read()).decode())
        facts = [("File", e.get("file")), ("Logged", e.get("logged")), ("Taken, by the file itself", e.get("taken") or "it doesn't say"), ("Note", e.get("note")),
                 ("SHA-256", e.get("sha256")), ("Kept copy", "the same as when it was logged" if same else "CHANGED OR MISSING since it was logged"),
                 ("Text read from it", " / ".join(map(str, e.get("text") or [])) or "none")]
        out.append("<section>\n<h2>%s</h2>\n%s<dl>%s</dl>\n</section>\n" % (html.escape("%s. %s" % (e.get("number"), e.get("note") or e.get("file"))), picture, "".join(
            "<dt>%s</dt><dd>%s</dd>" % (html.escape(k), html.escape(str(v))) for k, v in facts if v)))
    out.append("<p>A matching SHA-256 shows that a file has not changed since it was logged. It does not show who took the picture or when. "
               "The dates logged are this iPhone's own clock.</p>\n</body>\n</html>\n")
    path = free_name(os.path.join(DOCS, "%s-log-%s.html" % (name.replace(" ", "-"), day)))
    written(path, "w", "".join(out))
    say("Saved: " + shown_path(path))
    return 0


def evidence(words, opts, work):
    what = words[0] if words else ""
    if what == "verify":
        return evidence_verify(words[1:], opts)
    if what == "seal":
        return evidence_seal(opts)
    if what in ("list", "find"):
        if what == "find" and len(words) < 2:
            raise Stop("Say what to find: ictrl-ocr evidence find rent")
        return evidence_list(words[1:], opts)
    if what == "export":
        return evidence_export(opts, work)
    return evidence_add(words, opts, work)


# ------------------------------------------------------------- handing it over

def open_url(url):
    if command(["openurl", url], timeout=60)[0]:
        raise Stop("That can't be opened from here.")


HAND_OVER = ("translate", "shortcut", "open", "map", "call", "sms", "mail", "calendar")


def the_one(readings, kind, what, opts):
    """The first of its kind, or the one --nth says."""
    found = finds([x for r in readings for x in r["lines"]], [kind], opts)
    if not found:
        raise Stop("No %s was found." % what)
    at = (opts.nth or 1) - 1
    if at >= len(found):
        raise Stop("There are only %d of those." % len(found))
    if len(found) > 1:
        say("There are %d; this is number %d (--nth 2 takes the second)." % (len(found), at + 1))
    return found[at]["value"]


def hand_over(readings, opts):
    text = "\n".join(x for r in readings for x in r["lines"])
    if opts.translate:
        if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z]{2,4})?", opts.translate):
            raise Stop("--translate takes a language's code: es, fr, vi, zh-CN.")
        if len(text) > 4500:
            note("Only the first 4500 characters go along: Google Translate takes no more at once.")
        say("Opening Google Translate. The text goes to Google.")
        open_url("https://translate.google.com/?" + urllib.parse.urlencode({"sl": "auto", "tl": opts.translate, "op": "translate", "text": text[:4500]},
                                                                           quote_via=urllib.parse.quote))
    if opts.shortcut:
        say("Handing the text to your Shortcut \"%s\"." % opts.shortcut)
        open_url("shortcuts://run-shortcut?" + urllib.parse.urlencode({"name": opts.shortcut, "input": "text", "text": text}, quote_via=urllib.parse.quote))
    if opts.open:
        url = the_one(readings, "links", "web address", opts)
        say("Opening " + url)
        open_url(url)
    if opts.map:
        place = the_one(readings, "addresses", "street address", opts)
        say("Opening Maps at " + place)
        open_url("https://maps.apple.com/?" + urllib.parse.urlencode({"q": place}, quote_via=urllib.parse.quote))
    for wanted, scheme, word in ((opts.call, "tel:", "Calling"), (opts.sms, "sms:", "A new message to")):
        if wanted:
            number = the_one(readings, "phones", "phone number", opts)
            say("%s %s: the iPhone asks before anything is sent or dialed." % (word, number))
            open_url(scheme + (number if number.startswith("+") else "+1" + re.sub(r"\D", "", number)))
    if opts.mail:
        address = the_one(readings, "emails", "e-mail address", opts)
        say("A new e-mail to %s: nothing is sent until you send it." % address)
        open_url("mailto:" + urllib.parse.quote(address, safe="@"))
    return calendar(readings, opts) if opts.calendar else 0


def calendar(readings, opts):
    """An .ics file with every date that is still to come."""
    today, events = datetime.date.today(), []
    for r in readings:
        for n, value, _ in dates(r["lines"], opts):
            line = r["lines"][n - 1]
            if len(value) == 5:         # no year: the next one there is
                day = None
                for year in range(today.year, today.year + 5):
                    if a_date(year, int(value[:2]), int(value[3:])) and datetime.date(year, int(value[:2]), int(value[3:])) >= today:
                        day = datetime.date(year, int(value[:2]), int(value[3:]))
                        break
            else:
                day = datetime.date.fromisoformat(value)
            if day is None or day < today:
                continue
            around = [line] + ([r["lines"][n]] if n < len(r["lines"]) else [])
            at = next((v for x in around for _, v, _ in times([x], opts)), None)
            title = line if len(re.findall(r"[^\W\d_]", re.sub(MONTH, "", line, flags=re.I))) >= 6 or n < 2 else "%s (%s)" % (r["lines"][n - 2], line)
            if (day, at) not in [e[:2] for e in events]:
                events.append((day, at, title))
    if not events:
        say("No date that is still to come was found, so no calendar file was made.")
        return 1
    return calendar_file(events)


def calendar_file(events, remind=0):
    """dates.ics from [(day, "HH:MM" or None, title)], with a reminder `remind` days ahead."""
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ictrl-ocr//EN"]
    for day, at, title in sorted(events, key=lambda e: (e[0], e[1] or "")):
        text = re.sub(r"([\\;,])", r"\\\1", title)
        out += ["BEGIN:VEVENT", "UID:%s@ictrl-ocr" % hashlib.sha256(("%s %s %s" % (day, at, title)).encode()).hexdigest()[:24], "DTSTAMP:" + stamp]
        if at:
            start = datetime.datetime.combine(day, datetime.time(int(at[:2]), int(at[3:])))
            out += ["DTSTART:" + start.strftime("%Y%m%dT%H%M%S"), "DTEND:" + (start + datetime.timedelta(hours=1)).strftime("%Y%m%dT%H%M%S")]
        else:
            out += ["DTSTART;VALUE=DATE:" + day.strftime("%Y%m%d"), "DTEND;VALUE=DATE:" + (day + datetime.timedelta(days=1)).strftime("%Y%m%d")]
        if remind:
            # A whole day begins at midnight: 15 hours before that it is nine in the morning.
            early = "-P%dD" % remind if at else "-P%sT15H" % ("%dD" % (remind - 1) if remind > 1 else "")
            out += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + text, "TRIGGER:" + early, "END:VALARM"]
        out += ["SUMMARY:" + text, "END:VEVENT"]
        say("%s%s  %s" % (day, " " + at if at else "", title))
    folded_ = []
    for line in out + ["END:VCALENDAR"]:        # the format wants lines of at most 75 bytes
        raw, first = line, True
        while raw:
            cut, room = 0, 75 if first else 74
            while cut < len(raw) and len(raw[:cut + 1].encode()) <= room:
                cut += 1
            folded_.append(("" if first else " ") + raw[:cut])
            raw, first = raw[cut:], False
    path = free_name(os.path.join(DOCS, "dates.ics"))
    written(path, "w", "\r\n".join(folded_) + "\r\n")
    say("Calendar file: %s\nOpen it in the Files app to add these to Calendar." % shown_path(path))
    return 0


def shortcut_steps(opts):
    say("""A one-tap Shortcut: it reads the newest screenshot and puts the text on the
clipboard. Make it once, in Apple's Shortcuts app:

1. Tap + for a new Shortcut.
2. Add the action "Get Latest Screenshots".
3. Add a-Shell's action "Put File". Its file: Latest Screenshots.
   "Overwrite existing file?": on.
4. Add a-Shell's action "Execute Command". The command:
     ictrl-ocr last --copy --once
   "Open the app to execute the commands?": yes.
5. Name it Read Screenshot and tap Done.

Put it on the Home Screen (Share, Add to Home Screen), on the Action Button
(Settings, Action Button, Shortcut) or on Back Tap (Settings, Accessibility,
Touch, Back Tap). --once deletes the copy that step 3 made.""")
    if command(["pbcopy"], data=b"ictrl-ocr last --copy --once", timeout=30)[0] == 0:
        say("\nThe command in step 4 is on the clipboard now.")
    if opts.open:
        open_url("shortcuts://create-shortcut")
    else:
        say("To start in Shortcuts: ictrl-ocr shortcut --open")
    return 0


# ------------------------------------------------------------- reading it twice, and learning

def bare(word):
    return re.sub(r"^\W+|\W+$", "", word).lower()


def doubted(lines, other):
    """The words of `lines` that a second reading saw differently: {(line, word)}."""
    words = [(i, j, bare(w)) for i, line in enumerate(lines) for j, w in enumerate(line.split())]
    second = [bare(w) for line in other for w in line.split()]
    out = set()
    for kind, a, b, _, _ in difflib.SequenceMatcher(None, [w for _, _, w in words], second, autojunk=False).get_opcodes():
        if kind in ("replace", "delete"):
            out.update((i, j) for i, j, w in words[a:b] if w)
    return out


def read_twice(lines, path, opts, work, once):
    """--doubt marks the words two readings disagree on; --sure keeps the lines without any."""
    lines = [tidy(x) for x in lines]
    made = magick(path, ["-colorspace", "Gray"] + STRETCH + ["-resize", "150%"], work)
    other, _ = once(made, picture_size(made))
    unsure = doubted(lines, [tidy(x) for x in other])
    if opts.sure:
        return [x for i, x in enumerate(lines) if not any(i == a for a, _ in unsure)]
    return [" ".join(w + "[?]" if (i, j) in unsure else w for j, w in enumerate(x.split())) for i, x in enumerate(lines)]


LEARNED = os.path.join(HOME, "learned.json")


def learned():
    try:
        with open(LEARNED, encoding="utf-8") as f:
            known = json.load(f)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in known.items() if isinstance(v, str) and k} if isinstance(known, dict) else {}


def keep_learned(known):
    try:
        os.makedirs(HOME, exist_ok=True)
        with open(LEARNED + ".new", "w", encoding="utf-8") as f:
            json.dump(known, f, ensure_ascii=False, indent=1)
        os.replace(LEARNED + ".new", LEARNED)
    except OSError as e:
        raise Stop("That can't be saved: %s." % (e.strerror or e)) from None


def learn(words):
    if len(words) != 2 or not words[0].strip() or words[0] == words[1]:
        raise Stop("Learn takes what is read and what it should be: ictrl-ocr learn \"Hehert\" \"Hebert\"")
    known = learned()
    known[words[0].strip()] = words[1].strip()
    keep_learned(known)
    say("From now on \"%s\" is given as \"%s\"." % (words[0].strip(), words[1].strip()))
    return 0


def show_learned():
    known = learned()
    for wrong, right in sorted(known.items()):
        say("%s -> %s" % (wrong, right))
    if not known:
        say("Nothing has been learned yet: ictrl-ocr learn WRONG RIGHT")
    return 0 if known else 1


def unlearn(words):
    known = learned()
    wrong = " ".join(words)
    if wrong not in known:
        raise Stop("\"%s\" isn't in the list. The list: ictrl-ocr learned" % wrong)
    del known[wrong]
    keep_learned(known)
    say("\"%s\" is left as it is read again." % wrong)
    return 0


def with_learned(lines):
    known = learned()
    for wrong, right in known.items():
        lines = [re.sub(r"(?<!\w)%s(?!\w)" % re.escape(wrong), lambda m, r=right: r, x) for x in lines]
    return lines


def list_of_names(path):
    """The names in a text file (one a line) or a .vcf of contacts."""
    path = os.path.expanduser(path)
    try:
        with open(path if os.path.isabs(path) or os.path.exists(path) else os.path.join(DOCS, path), encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    except OSError as e:
        raise Stop("--names-from: %s: %s." % (path, e.strerror or e)) from None
    lines = re.findall(r"^FN[^:\n]*:(.*)$", text, re.M) if "BEGIN:VCARD" in text else text.splitlines()
    return [x.strip() for x in lines if x.strip()]


def with_names(lines, names):
    """Words that are one of these names but for a misread letter, spelled as the name is."""
    known = {w for name in names for w in re.findall(r"[^\W\d_][\w'\u2019-]{2,}", name)}
    same = {}
    for w in known:
        same.setdefault(folded(w).lower(), w)

    def mend(m):
        word = m.group(0)
        if word in known or word.lower() in {w.lower() for w in known}:
            return word
        if folded(word).lower() in same and re.search(r"[^\W\d_]", word):
            return same[folded(word).lower()]
        near = [w for w in known if len(w) >= 5 and len(w) == len(word) and w[1:2] == word[1:2] and sum(a != b for a, b in zip(w.lower(), word.lower())) == 1
                and word[0].isupper() and not re.search(r"\d", word)]
        return near[0] if len(near) == 1 else word
    return [re.sub(r"[^\W_][\w'\u2019|!-]{2,}", mend, line) for line in lines]


def without_caps(line):
    """A LINE IN CAPITALS as an ordinary sentence. Words with digits stay."""
    letters = re.findall(r"[^\W\d_]", line)
    if len(letters) < 8 or len(line.split()) < 2 or any(c.islower() for c in letters):
        return line
    line = " ".join(w if re.search(r"\d", w) else w.lower() for w in line.split(" "))
    line = re.sub(r"(^\W*|[.!?]\s+)([^\W\d_])", lambda m: m.group(1) + m.group(2).upper(), line)
    return re.sub(r"\bi\b(?!\.)", "I", line)


# ------------------------------------------------------------- the pictures read before

def recent(words, opts):
    count = int(words[0]) if words and words[0].isdigit() else 10
    after = since(opts.since) if opts.since else 0
    rows, plain = [], []
    for n, r in enumerate(saved()[:count], 1):
        when = int(r.get("when") or 0)
        if when < after:
            continue
        first = next((tidy(str(x)) for x in r["lines"] if len(re.findall(r"[^\W\d_]", str(x))) >= 3), "")
        day = time.strftime("%Y-%m-%d %H:%M", time.localtime(when))
        rows.append([n, day, str(r.get("file")), first])
        plain.append("%d  %s  %s: %s" % (n, day, r.get("file"), first[:60]))
    if not rows:
        say("Nothing has been read yet.")
        return 1
    hand_out(["number", "when", "file", "begins"], rows, plain, opts)
    return 0


def show(words, opts, work):
    kept = saved()
    n = int(words[0]) if words and re.fullmatch(r"\d{1,4}", words[0]) else 1
    if not 1 <= n <= len(kept):
        raise Stop("There is no number %d. The list: ictrl-ocr recent" % n)
    r = kept[n - 1]
    return read(["show"], opts, work, [dict({k: r[k] for k in ("chat", "table") if isinstance(r.get(k), list)}, file=str(r.get("file")),
                                            lines=[str(x) for x in r["lines"]], how="read before", seconds=0.0)])


def looks(path, work):
    """(shape, 32 x 32 grays) of a picture, for telling whether two look the same."""
    size = picture_size(path)
    if size is None:
        path = magick(path, [], work)
        size = picture_size(path)
    w, h, rgb = raster(path, ["-colorspace", "Gray", "-resize", "%.5f%%x%.5f%%" % (6400 / size[0], 6400 / size[1])], work)
    gray = rgb[::3]
    cells = []
    for y in range(32):
        for x in range(32):
            y0, y1 = y * h // 32, max((y + 1) * h // 32, y * h // 32 + 1)
            x0, x1 = x * w // 32, max((x + 1) * w // 32, x * w // 32 + 1)
            part = [v for yy in range(y0, y1) for v in gray[yy * w + x0:yy * w + x1]]
            cells.append(sum(part) / max(1, len(part)))
    return size[0] / size[1], cells


def same(words, opts, work):
    if not words:
        raise Stop("Say which: ictrl-ocr same FOLDER, or two or more pictures")
    failed, seen, groups = [], [], []
    for name, kind, path in sources(words, opts, work, failed):
        try:
            if kind != "picture" or path.lower().endswith(".pdf"):
                raise OSError("only pictures are compared")
            shape, cells = looks(plain_path(path, work), work)
        except OSError as e:
            failed.append((name, e.strerror or str(e)))
            continue
        for i, (_, other, those) in enumerate(seen):
            gaps = [abs(a - b) for a, b in zip(cells, those)]
            if abs(shape / other - 1) < 0.02 and max(gaps) <= 16 and sum(gaps) / len(gaps) <= 3:
                groups[i].append(name)
                break
        else:
            seen.append((name, shape, cells))
            groups.append([name])
    alike_ = [g for g in groups if len(g) > 1]
    for g in alike_:
        say("The same picture: " + ", ".join(g))
    if not alike_ and len(seen) > 1:
        say("No two of these %d look the same." % len(seen))
    return after_failures(failed, 0 if alike_ else 1)


def sort_kind(lines, opts):
    """The folder a picture belongs in, by what it says."""
    text = "\n".join(lines)
    if list(due(lines, opts)):
        return "Bills"
    if list(total(lines, opts)) and (list(dates(lines, opts)) or re.search(r"\b(?:sub-?\s?total|tax|change|cash|visa|master\s?card|debit|receipt|items?)\b", text, re.I)):
        return "Receipts"
    if re.search(r"\b(?:flight|boarding|seat|gate|admit|ticket|confirmation)\b", text, re.I) and re.search(r"\b(?:flight|boarding|seat|admit)\b", text, re.I):
        return "Tickets"
    if re.search(r"^(?:Dear|Re:|To Whom|Sincerely)\b", text, re.M):
        return "Letters"
    if len(text.split()) < 3:
        return "Pictures"
    return "Other"


def sort_files(words, opts, work):
    if not words:
        raise Stop("Say which: ictrl-ocr sort FOLDER")
    failed, moves, taken = [], [], set()
    for name, kind, path in sources(words, opts, work, failed):
        if kind != "picture" or path.startswith(work):
            failed.append((name, "only files on this iPhone can be sorted"))
            continue
        try:
            lines = [tidy(x) for x in read_picture(path, opts, work)[0]]
        except OSError as e:
            failed.append((name, e.strerror or str(e)))
            continue
        base, end = os.path.splitext(os.path.join(os.path.dirname(os.path.abspath(path)), sort_kind(lines, opts), os.path.basename(path)))
        new, n = base + end, 2
        while os.path.exists(new) or new in taken:
            new, n = "%s-%d%s" % (base, n, end), n + 1
        taken.add(new)
        moves.append((name, path, new))
    for name, old, new in moves:
        say("%s -> %s" % (name, os.path.join(*new.split(os.sep)[-2:])))
        if opts.yes:
            os.makedirs(os.path.dirname(new), exist_ok=True)
            os.rename(old, new)
    if moves and not opts.yes:
        say("Nothing is moved yet. To do it, add --yes")
    return after_failures(failed, 0 if moves else 1)


# ------------------------------------------------------------- the tool itself

RAW = (os.environ.get("ICTRL_RAW") or "https://raw.githubusercontent.com/ryanhebert0511/h/main/ictrl/").rstrip("/")
SAYS = "Reading works on this iPhone"
SAMPLE = """
iVBORw0KGgoAAAANSUhEUgAAAoAAAABkAQAAAAA+/LwzAAADkElEQVR42u2Yu27jRhSGv5EIe4pFyNJAHImPoFJFYM2jaN/AKQIsAiMaL1SkCOC8wRp5jmAx
8hab0nmCUM4WLilji5FB8aQY6k4biWIECcCpqLl885/LnKGohJdtLRpgA2yADbABNsAG2AAbYAP894Bz+9PelPlux8Oy79ea0RYwU/ZAOXNl6hVe/w3Iw9av
23rg/cEu+7zbEQGIPpQ3iuoVXqw7zv8S6BiAPpzVA83BJqf1wJKZYWqYWmBmebscvoQZIBEwsSzC+pmFaRAhzA1TgyQsktAjkstUbCzEYk9GVzPXLXktcuUH
H0oGM+tl4hmJ0C3Oj0WsmrmuF3ss8tGPcp/FYuOy35asLSKyTGz7WfDYHDB5iQMPPJJh4cbjWJBzWwQP5WCLauW1F+u5L8kWGydFYsfgQo7fgHR90cmqFDjL
pQvjvAC6no/vAaTrkdhVwKsL4gv++J0P+SptyL7sdXB3nAzfwVDzugXGg59ohohuty3FMOIkhW9Gs6GGXh+A/KRnyt4ZrxJ+/NbapcIWJlZQpgmA8dYAZC7H
AmUvw+AxEPyOoaykKEgLUtAkkVuZ7ApYza68UyhQFFiKEFBbksrmDIAMU2KEhNFm2oyxGgSjq21DeuiQod4+kXPADSspaWsFVNXRKyojcoD0AXsHwG90CPlo
lmbSCmG7tFi83dgsKOx5pZkmO7ufV6tvkP36VtWTV6uOcrJWSFZjUbl6GpP8sMtT87BHr/bolTmw9/EhW0ZJo/eqNqG0j1wtUHlEyjjfGkmi5RaeI/ZsHvrd
noG47fK1o17oV0+/oLI9JZ3iuUvKPFvDOnCa7Tnx/XPAjrYUy3O4zHBH2gEghhbET1ZCbVkn0uY1muN8ZW0GWj8CbrWgyoXalu8qjCPH3u1gU4QIiIID7ZMv
BU4BKt9SmAkua2V5ZUNAmAQLtLIM0LhK/naWQhS0e9ZR1m/vH8gM99UF/a4yUg80oPJPjynR9XgzB8zPaytvbwC+W9i1QjVPWtNEzcOJiO5SiBLgJgF4s9AG
puHE67BksoGfjQEG0drkyFmlSLHJsjyGYB+FWH4NljbbZ319lyurQ9jNhg/Pv8A5hsMw4zKYbFVw5lf9NuDC4BEAbbtxDoY9gNO2BVT998NPp//1F87sZYEl
7nCJUtOK74/l0FYblEW0Uxv/uQ+Tgy2uTxslLxxlaf5JNcAG2AAbYANsgA3wfwn8EwtVlX6vLbr4AAAAAElFTkSuQmCC
"""


def self_test(work):
    """Reads a small picture that is kept in here: proof that all of it works on this phone."""
    path = os.path.join(work, "sample.png")
    with open(path, "wb") as f:
        f.write(base64.b64decode(SAMPLE))
    opts = parsed(["x", "--private"])
    fine = True
    try:
        lines = engine(path, opts)
        good = key(" ".join(lines)) == key(SAYS)
        say("Text recognition: " + ("works" if good else "read the test picture as \"%s\"" % " ".join(lines)))
        fine = good
    except OSError as e:
        say("Text recognition: it can't read the test picture (%s)" % e)
        fine = False
    try:
        lines = engine(magick(path, ["-colorspace", "Gray"] + STRETCH, work), opts)
        good = key(" ".join(lines)) == key(SAYS)
        say("Cleaning up pictures: " + ("works" if good else "works, but the cleaned picture read as \"%s\"" % " ".join(lines)))
    except OSError as e:
        say("Cleaning up pictures: not here (%s). Plain reading doesn't need it." % e)
    say("ictrl-ocr %s is ready. Try: ictrl-ocr last" % VERSION if fine else "ictrl-ocr %s is installed, but reading doesn't work yet." % VERSION)
    return 0 if fine else 2


def update():
    """Puts the newest version in this one's place, once it has proved to be a whole and working one."""
    url, here = RAW + "/ictrl_ocr.py", os.path.abspath(__file__)
    try:
        if not url.startswith("https://") and urllib.parse.urlsplit(url).hostname != "127.0.0.1":
            raise OSError("only https addresses")
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ictrl-ocr/" + VERSION}), timeout=30, context=tls_context()) as r:
            body = r.read(5 << 20)
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise Stop("The newest version can't be fetched (%s)." % " ".join(str(getattr(e, "reason", None) or e).split())) from None
    try:
        text = body.decode("utf-8")
        ast.parse(text)
        if not text.rstrip().endswith("sys.exit(main(sys.argv[1:]))"):      # a download cut short can still be valid Python
            raise ValueError
        new = re.search(r'^VERSION = "(\d+(?:\.\d+)+)"$', text, re.M).group(1)
    except (UnicodeDecodeError, SyntaxError, ValueError, AttributeError):
        raise Stop("What came back isn't a whole copy of ictrl-ocr. Nothing was changed.") from None
    if [int(p) for p in new.split(".")] < [int(p) for p in VERSION.split(".")]:
        raise Stop("The published version (%s) is older than this one (%s). Nothing was changed." % (new, VERSION))
    with open(here, "rb") as f:
        if f.read() == body:
            say("ictrl-ocr %s is the newest." % VERSION)
            return 0
    try:
        with open(here + ".new", "wb") as f:
            f.write(body)
        os.chmod(here + ".new", 0o755)
        os.replace(here + ".new", here)
    except OSError as e:
        raise Stop("It can't be put in place: %s." % (e.strerror or e)) from None
    say("Updated: ictrl-ocr %s -> %s. To check it: ictrl-ocr test" % (VERSION, new))
    return 0


def uninstall(opts):
    here = os.path.abspath(__file__)
    things = [p for p in (here, HOME) if os.path.exists(p)]
    for path in things:
        say(("Deleted: " if opts.yes else "Would delete: ") + shown_path(path))
        if opts.yes:
            if os.path.isdir(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.remove(path)
    if os.path.isdir(EVIDENCE):
        say("Kept: %s (your evidence log)" % shown_path(EVIDENCE))
    say("ictrl-ocr is gone." if opts.yes else "Nothing is deleted yet. To do it, add --yes")
    return 0


# ------------------------------------------------------------- the commands

def options():
    p = argparse.ArgumentParser(prog="ictrl-ocr", add_help=False, allow_abbrev=False, usage="ictrl-ocr SOURCE ... [options]")
    p.add_argument("words", nargs="*")
    on = ("help", "version", "deep", "fast", "best", "again", "private", "gray", "invert", "contrast", "sharpen", "straighten",
          "denoise", "no-bars", "border", "flatten", "keep-prepared", "raw", "straight", "join", "dedupe", "no-clock", "no-repeats",
          "no-page-numbers", "fix-numbers", "fix-links", "bullets", "stitch", "one-line", "day-first", "rows", "everything", "near",
          "regex", "count", "json", "csv", "md", "html", "copy", "names", "numbers", "stats", "say", "redact", "yes",
          "chat", "unanswered", "blocks", "columns", "table", "trim", "auto", "items", "checksums", "open", "map", "call", "sms", "mail",
          "calendar", "once", "doubt", "sure", "no-caps", "all-words", "any-word", "new", "split", "large",
          "pdf", "facts", "only-hide", "handwriting")
    for name in on + tuple(n for n, _ in FINDERS):
        p.add_argument("--" + name, action="store_true")
    p.add_argument("-h", dest="help", action="store_true")
    p.add_argument("--lang", default="en")
    for name in ("since", "app", "find", "out", "append", "contact", "me", "them", "xlsx", "docx", "note", "case", "translate", "shortcut",
                 "names-from", "tag", "voice", "from", "to"):
        p.add_argument("--" + name)
    p.add_argument("--not", dest="without")
    p.add_argument("--between", nargs=2)
    p.add_argument("--hide", action="append")
    p.add_argument("--part", choices=sorted(PARTS))
    p.add_argument("--only", choices=("me", "them"))
    p.add_argument("--by", choices=("month", "store", "kind"))
    p.add_argument("--crop", type=box)
    p.add_argument("--rotate", type=whole(-360, 360), default=0)
    p.add_argument("--bigger", type=ratio)
    p.add_argument("--bw", type=whole(1, 99), nargs="?", const=50)
    p.add_argument("--pages", type=whole(1, 8), default=0)
    p.add_argument("--min", type=whole(1, 1000), default=0)
    p.add_argument("--width", type=whole(10, 1000), default=0)
    p.add_argument("--context", type=whole(0, 100), default=0)
    p.add_argument("--nth", type=whole(1, 1000))
    p.add_argument("--rate", type=whole(1, 100), default=0)
    p.add_argument("--first", type=whole(1, 10000), default=0)
    p.add_argument("--top-words", type=whole(1, 1000), default=0)
    p.add_argument("--short", type=whole(1, 1000), default=0)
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
    opts.pairs = False          # receipts sets it: prices belong with what they are the price of
    if sum(map(bool, (opts.chat, opts.blocks, opts.columns, opts.table, opts.rows))) > 1:
        raise Stop("One of --chat, --blocks, --columns, --table and --rows at a time.")
    for name in ("me", "them", "only", "unanswered"):
        if getattr(opts, name) and not opts.chat:
            raise Stop("--%s goes with --chat." % name)
    if opts.tag and (opts.private or opts.redact):
        raise Stop("--tag labels a reading that is kept: leave out --private and --redact.")
    for name in ("tag", "me", "them", "xlsx", "docx", "shortcut"):
        if getattr(opts, name) is not None and not getattr(opts, name).strip():
            raise Stop("--%s takes something after it." % name)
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
    if not words and not opts.tag and not getattr(opts, "from") and not opts.to:
        raise Stop("Say what to look for: ictrl-ocr search rent")
    apart_ = opts.any_word or opts.all_words
    wanted = [matcher(w, opts) for w in (words if apart_ else [" ".join(words)] if words else [])]
    after = since(opts.since) if opts.since else 0
    first, last = [day_given(getattr(opts, name), "--" + name, opts) for name in ("from", "to")]
    rows, plain = [], []
    for r in saved():
        if int(r.get("when") or 0) < after or (opts.tag and opts.tag not in (r.get("tags") or [])):
            continue
        lines = [tidy(str(x)) for x in r["lines"]]
        hits = [(n, x) for n, x in enumerate(lines, 1) if not wanted or any(has(x) for has in wanted)]
        if first or last:
            named = {n for n, day, _ in dates(lines, opts) if len(day) == 10 and (first or day) <= day <= (last or day)}
            hits = [hit for hit in hits if wanted or hit[0] in named] if named else []
        if not hits or (opts.all_words and not all(any(has(x) for x in lines) for has in wanted)):
            continue
        day = time.strftime("%Y-%m-%d", time.localtime(int(r.get("when") or 0)))
        plain.append("%s  %s" % (day, r.get("file")))
        plain += ["  %d: %s" % hit for hit in hits[:5]] + (["  and %d more" % (len(hits) - 5)] if len(hits) > 5 else [])
        rows += [[day, str(r.get("file")), n, x] for n, x in hits]
    if not rows:
        say("Nothing read before has that.")
        return 1
    hand_out(["date", "file", "line", "text"], rows, plain, opts)
    return 0


def day_given(text, name, opts):
    if not text:
        return ""
    found = [v for _, v, _ in dates([text], opts) if len(v) == 10]
    if not found:
        raise Stop("%s takes a day, such as 2026-11-01." % name)
    return found[0]


def named_people(words, opts):
    """Everyone named in what was read before, how often and when last."""
    seen = {}
    for r in saved():
        lines = [tidy(str(x)) for x in r["lines"]]
        for name in {value for _, value, _ in people(lines, opts)}:
            count, last = seen.get(name, (0, 0))
            seen[name] = (count + 1, max(last, int(r.get("when") or 0)))
    if words:
        has = matcher(" ".join(words), opts)
        seen = {name: v for name, v in seen.items() if has(name)}
    if not seen:
        say("Nobody by name in what was read so far.")
        return 1
    rows = [[name, count, time.strftime("%Y-%m-%d", time.localtime(last))] for name, (count, last) in sorted(seen.items(), key=lambda x: (-x[1][0], x[0]))]
    hand_out(["name", "readings", "last"], rows, ["%s  in %d, last %s" % tuple(row) for row in rows], opts)
    return 0


def with_year(value, near):
    """"01-05" as a whole day: the one that belongs to a page of that day. "By January 5" in a letter of December is next year."""
    if len(value) == 10:
        return value
    for year in (near.year, near.year + 1, near.year - 1):
        day = a_date(year, int(value[:2]), int(value[3:]))
        if day and -75 <= (datetime.date.fromisoformat(day) - near).days < 290:
            return day
    return a_date(near.year, int(value[:2]), int(value[3:])) or value


def day_of(lines, opts, otherwise):
    """The day a page was written: its first whole date that isn't somebody's birthday."""
    born = {(i + 1, lines[i][a:b].strip()) for i, a, b, what in identifying(lines) if what == "birth date"}
    for n, value, shown in dates(lines, opts):
        if len(value) == 10 and not any(n == m and (shown in x or x in shown) for m, x in born):
            return datetime.date.fromisoformat(value)
    return otherwise


def coming(opts):
    """Every date something is due, in all that was read, soonest first."""
    today, found = datetime.date.today().isoformat(), []
    for r in saved():
        lines = [tidy(str(x)) for x in r["lines"]]
        near = day_of(lines, opts, datetime.date.fromtimestamp(int(r.get("when") or time.time())))
        for finder in (deadlines, returns):
            for _, value, line in finder(lines, opts):
                value = with_year(value, near)
                if finder is returns:
                    line = "Last day to return it (%s)" % line
                if len(value) == 10 and value >= today and (value, line) not in [f[:2] for f in found]:
                    found.append((value, line, str(r.get("file"))))
    if not found:
        say("Nothing that was read so far has a date still due.")
        return 1
    found.sort()
    if opts.calendar:
        return calendar_file([(datetime.date.fromisoformat(day), None, "%s (%s)" % (line, name)) for day, line, name in found], remind=2)
    hand_out(["due", "what", "file"], [list(f) for f in found], ["%s  %s  [%s]" % f for f in found], opts)
    return 0


BOX = r"(?:\[(?P<on>[xXvV*\u2713\u2714])\]|\((?P<on2>[xXvV*])\)|(?P<on3>[\u2611\u2612\u2713\u2714\u25a0])|\[\s?\]|\(\s?\)|[\u2610\u25a1])"
QUESTION = r"[A-Z0-9][\w /&'\u2019()#.,-]{1,58}?"


def form_answers(lines):
    """(question, answer) for each line of a form; an answer left blank is ""."""
    skip = False
    for i, line in enumerate(lines):
        if skip:
            skip = False
            continue
        boxes = list(re.finditer(BOX + r"\s*([^\[\](){}\u2610-\u2612\u2713\u2714\u25a0\u25a1]+)", line))
        if boxes:
            asked = line[:boxes[0].start()].strip(" :?") or "Ticked"
            yield asked, ", ".join(m.group(m.lastindex).strip() for m in boxes if any(m.group(n) for n in ("on", "on2", "on3")))
            continue
        m = (re.fullmatch(r"(%s)\s*(?:[:?](?!//)\s?|(?=_{3,}|\.{4,}))[ _.\u2026]*(.*?)[ _\u2026]*" % QUESTION, line)
             if not re.search(r"\d:\d\d\b", line.split(":")[0] + ":" + line.partition(":")[2][:2]) else None)
        if not m or re.match(r"https?$", m.group(1), re.I):
            continue
        answer = m.group(2).strip()
        if not answer and i + 1 < len(lines) and "_" not in line and not re.match(QUESTION + r"\s*(?::|_{3,}|\.{4,})|" + BOX, lines[i + 1]):
            answer, skip = lines[i + 1].strip(" _"), True
        yield m.group(1).strip(), answer


def form(words, opts, work):
    if not words:
        raise Stop("Say which: ictrl-ocr form application.jpg")
    failed, rows, plain = [], [], []
    opts.no_clock = True
    for r in read_all(words, opts, work, failed):
        for asked, answer in form_answers(cleaned(r["lines"], opts)):
            rows.append([r["file"], asked, answer])
            plain.append("%s: %s" % (asked, answer or "(blank)"))
    status = after_failures(failed, 0)
    if not rows:
        say("No questions with answers were found: they look like \"Name: ...\" or \"Name ____\".")
        return status or 1
    hand_out(["file", "question", "answer"], rows, plain, opts)
    blank = sum(1 for row in rows if not row[2])
    if blank and not (opts.csv or opts.json or opts.xlsx):
        say("%d left blank." % blank)
    return status


FACTS = ("amounts", "dates", "times", "percents", "phones", "emails", "addresses", "refs", "people")


# ------------------------------------------------------------- before it is shared

def private_lines(lines, opts):
    """The numbers of the lines that show something private, or a word that was asked to be hidden."""
    has = [matcher(w, opts) for w in opts.hide or []]
    out = {i for i, line in enumerate(lines) if any(f(line) for f in has)}
    if opts.only_hide:
        return out
    out |= {i for i, (a, b) in enumerate(zip(lines, redacted(lines))) if a != b}
    for i, line in enumerate(lines):
        if any(True for _ in sensitive([line], opts)):
            out.add(i)
    for n, value, _ in addresses(lines, opts):
        out |= {i for i in (n - 1, n) if i < len(lines) and (i == n - 1 or len(lines[i]) > 5 and lines[i].strip(" .,") in value)}
    return out


def covered(path, opts, work):
    """(a copy of the picture with the private lines covered, how many)"""
    size = picture_size(path)
    if not size:
        raise OSError("this kind of picture can't be covered; save it as a JPEG first")
    sheet = Sheet(path, size, work)
    found, lines, owner = [], [], []
    for band in sheet.bands():
        for text in sheet.read((0, band[0], sheet.w, band[1]), opts):
            lines.append(text)
            owner.append(band)
    for i in sorted(private_lines(lines, opts)):
        if owner[i] not in found:
            found.append(owner[i])
    if not found:
        return None, 0
    args = ["-fill", "black", "-stroke", "none"]
    for top, end in found:
        across = sheet.across(top, end, sheet.w)
        left, right = (across[0][0], across[-1][1]) if across else (0, sheet.w)
        args += ["-draw", "rectangle %d,%d %d,%d" % tuple(int(v / sheet.part) for v in (max(0, left - 6), max(0, top - 3), min(sheet.w, right + 6), min(sheet.h, end + 3)))]
    end = ".png" if picture_kind(path) == "PNG" else ".jpg"
    return magick(path, ["-auto-orient"] + args + ["-strip"] + (["-quality", "92"] if end == ".jpg" else []), work, end), len(found)


def blackout(words, opts, work):
    if not words:
        raise Stop("Say which: ictrl-ocr blackout letter.png")
    if opts.only_hide and not opts.hide:
        raise Stop("--only-hide needs a word: ictrl-ocr blackout letter.png --hide \"Ann\" --only-hide")
    failed, made = [], 0
    for name, kind, path in sources(words, opts, work, failed):
        if kind != "picture" or path.lower().endswith(".pdf"):
            failed.append((name, "blackout takes pictures; for a PDF, take a screenshot of the page"))
            continue
        try:
            plain, total = plain_path(path, work), 0
            upright = magick(plain, ["-auto-orient"], work, ".png" if picture_kind(plain) == "PNG" else ".jpg")
            now = upright
            for _ in range(3):              # what one look misses, a look at the covered copy finds
                copy, count = covered(now, opts, work)
                if not count:
                    break
                now, total = copy, total + count
            # The proof: the finished copy is read as any picture is, whole.
            seen = [t for t in (tidy(x) for x in engine(now, opts)) if t]
            still = private_lines(seen, opts)
        except OSError as e:
            failed.append((name, e))
            continue
        if still:
            failed.append((name, "%d private line%s could still be read after covering, so no copy was kept. Cover it by hand in Photos: Edit, Markup" % (len(still), "" if len(still) == 1 else "s")))
            continue
        if not total:
            say("%s: nothing private was found in it, so no copy was made." % name)
            continue
        stem = os.path.splitext(os.path.basename(path))[0]
        target = free_name(os.path.join(DOCS, stem + "-blackout" + os.path.splitext(now)[1]))
        with open(now, "rb") as f:
            written(target, "wb", f.read())
        made += 1
        say("%s: %d line%s covered. Read again: nothing private left." % (name, total, "" if total == 1 else "s"))
        say("Saved: " + shown_path(target))
    if made:
        say("Look at it before you share it: faces, signatures and handwriting aren't looked for.")
    return after_failures(failed, 0)


# ------------------------------------------------------------- a PDF of the log

# How wide Helvetica's letters are, in thousandths of the type size, from the space on.
HELVETICA = ([278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 + [278, 278, 584, 584, 584, 556, 1015]
             + [667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611]
             + [278, 278, 278, 469, 556, 333] + [556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500]
             + [334, 260, 334, 584])


class Pdf:
    """A small PDF writer: Letter pages, Helvetica, JPEG pictures."""

    WIDE, HIGH, EDGE = 612, 792, 54

    def __init__(self, title):
        self.title, self.pages, self.pictures = title, [], []
        self.page()

    def page(self):
        self.pages.append([])
        self.y = self.HIGH - self.EDGE

    @staticmethod
    def width(text, size, bold=False):
        return sum(HELVETICA[ord(c) - 32] if 32 <= ord(c) < 127 else 600 for c in text) * size / 1000 * (1.07 if bold else 1)

    @staticmethod
    def said(text):
        """The letters this font has. A picture letter is named: a "?" in its place would turn what someone said into a question."""
        text = re.sub("[\u2610\u25a1]", "[ ]", re.sub("[\u2611\u2612\u2713\u2714\u25a0]", "[x]", unicodedata.normalize("NFC", str(text))))
        text = re.sub("(?:[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff\u231a\u231b\u23e9-\u23fa][\ufe0e\ufe0f\u200d\U0001f3fb-\U0001f3ff\u2640\u2642]*)+", "[emoji]", text)
        text = re.sub("[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060\ufe0e\ufe0f\ufeff]", "", re.sub("[\u2028\u2029\u00a0\u202f]", " ", text))
        return re.sub("[\u2010\u2011\u2212]", "-", text).encode("cp1252", "replace").decode("latin-1")

    def fold(self, text, size, room, bold=False):
        out, line = [], ""
        for word in str(text).split():
            while self.width(word, size, bold) > room:          # a word longer than the line, such as a fingerprint
                cut = max(1, next((i for i in range(1, len(word)) if self.width(word[:i + 1], size, bold) > room), len(word)))
                out, line, word = out + ([line] if line else []) + [word[:cut]], "", word[cut:]
            if line and self.width(line + " " + word, size, bold) > room:
                out.append(line)
                line = word
            else:
                line = (line + " " + word).strip()
        return out + ([line] if line else [])

    def put(self, text, x, y, size, bold=False):
        shown = re.sub(r"([\\()])", r"\\\1", self.said(text))
        self.pages[-1].append("BT /F%d %g Tf %.1f %.1f Td (%s) Tj ET" % (2 if bold else 1, size, x, y, shown))

    def text(self, text, size=10.5, bold=False, indent=0, gap=0):
        for line in self.fold(text, size, self.WIDE - 2 * self.EDGE - indent, bold) or [""]:
            if self.y - size * 1.35 < self.EDGE:
                self.page()
            self.y -= size * 1.35
            self.put(line, self.EDGE + indent, self.y, size, bold)
        self.y -= gap

    def picture(self, path, most=330):
        w, h = picture_size(path)
        scale = min((self.WIDE - 2 * self.EDGE) / w, most / h, 1.5)
        wide, high = w * scale, h * scale
        if self.y - high < self.EDGE:
            self.page()
        self.y -= high
        with open(path, "rb") as f:
            self.pictures.append((w, h, f.read()))
        self.pages[-1].append("q %.1f 0 0 %.1f %.1f %.1f cm /P%d Do Q" % (wide, high, self.EDGE, self.y, len(self.pictures)))
        self.y -= 8

    def data(self):
        count = len(self.pages)
        for n, page in enumerate(self.pages, 1):
            foot = "%s   page %d of %d" % (self.title, n, count)
            shown = re.sub(r"([\\()])", r"\\\1", self.said(foot))
            page.append("BT /F1 8 Tf %d 30 Td (%s) Tj ET" % (self.EDGE, shown))
        objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
        for name in ("Helvetica", "Helvetica-Bold"):
            objects.append(("<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>" % name).encode())
        for w, h, body in self.pictures:
            at = body.find(b"\xff\xc0") if body.find(b"\xff\xc0") > 0 else body.find(b"\xff\xc2")
            color = "DeviceGray" if at > 0 and body[at + 9] == 1 else "DeviceRGB"
            objects.append(("<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /%s /BitsPerComponent 8 /Filter /DCTDecode /Length %d >>\nstream\n"
                            % (w, h, color, len(body))).encode() + body + b"\nendstream")
        shared = "/Font << /F1 3 0 R /F2 4 0 R >> /XObject << %s >>" % " ".join("/P%d %d 0 R" % (i, i + 4) for i in range(1, len(self.pictures) + 1))
        kids = []
        for page in self.pages:
            body = "\n".join(page).encode("latin-1", "replace")
            objects.append(("<< /Length %d >>\nstream\n" % len(body)).encode() + body + b"\nendstream")
            objects.append(("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Resources << %s >> /Contents %d 0 R >>" % (self.WIDE, self.HIGH, shared, len(objects))).encode())
            kids.append("%d 0 R" % len(objects))
        objects[1] = ("<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(kids), len(kids))).encode()
        out, places = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
        for n, body in enumerate(objects, 1):
            places.append(len(out))
            out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
        start = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % at for at in places)
        out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, start)
        return bytes(out)


def evidence_pdf(name, folder, entries, work):
    """The log as one PDF: an index first, then an entry at a time with its picture."""
    day = datetime.date.today().isoformat()
    first, starts = [], []
    for attempt in (1, 2):              # the index names pages, which are known once they are laid out
        pdf = Pdf("Log: " + name)
        pdf.text("Log: " + name, 20, True, gap=4)
        pdf.text("%d entries. Made %s." % (len(entries), day), gap=10)
        pdf.text("Index", 13, True, gap=2)
        for i, e in enumerate(entries):
            page = "page %d" % starts[i] if starts else "page 0"
            pdf.text("%s.  %s  %s  (%s)" % (e.get("number"), str(e.get("logged"))[:10], shortened_to(str(e.get("note") or e.get("file")), 70), page))
        pdf.y -= 8
        pdf.text("A matching SHA-256 shows that a file has not changed since it was logged. It does not show who took the picture or when. "
                 "The dates logged are this iPhone's own clock.", 9)
        starts = []
        for e in entries:
            pdf.page()
            starts.append(len(pdf.pages))
            pdf.text("%s. %s" % (e.get("number"), e.get("note") or e.get("file")), 14, True, gap=6)
            copy = os.path.join(folder, "files", os.path.basename(str(e.get("kept"))))
            same = os.path.isfile(copy) and file_hash(copy) == e.get("sha256")
            if same and not copy.lower().endswith(".pdf"):
                if attempt == 1:
                    try:
                        first.append(magick(plain_path(copy, work), ["-auto-orient", "-strip", "-colorspace", "sRGB", "-background", "white", "-alpha", "remove", "-resize", "1400x1400>", "-quality", "82"], work, ".jpg"))
                    except OSError:
                        first.append(None)
                small = first[len(starts) - 1]
                if small:
                    pdf.picture(small)
                else:
                    pdf.text("(This picture can't be shown here; its file is kept in the log.)", 9)
            elif attempt == 1:
                first.append(None)
            for label, value in (("File", e.get("file")), ("Logged", e.get("logged")), ("Taken, by the file itself", e.get("taken") or "it doesn't say"), ("SHA-256", e.get("sha256")),
                                 ("Kept copy", "the same as when it was logged" if same else "CHANGED OR MISSING since it was logged"),
                                 ("Text read from it", " / ".join(map(str, e.get("text") or [])) or "none")):
                if value:
                    pdf.text(label, 9, True)
                    pdf.text(value, 10, indent=10, gap=3)
    return pdf.data()


def shortened_to(text, most):
    return text if len(text) <= most else text[:most - 3].rstrip() + "..."


def compare(words, opts, work):
    if len(words) != 2:
        raise Stop("Compare takes two pictures: ictrl-ocr compare old.png new.png")
    failed, readings = [], []
    for word in words:
        readings += read_all([word], opts, work, failed)[:1]
    if failed or len(readings) != 2:
        for name, why in failed:
            note("%s: %s." % (name, str(why).rstrip(".")))
        return 2
    a, b = [cleaned(r["lines"], opts) for r in readings]
    changes = 0
    if opts.facts:
        old, new = [{(f["kind"], f["value"]): None for f in finds(lines, FACTS, opts)} for lines in (a, b)]
        rows = [["-", kind, value] for kind, value in old if (kind, value) not in new] + [["+", kind, value] for kind, value in new if (kind, value) not in old]
        rows.sort(key=lambda row: (FACTS.index(row[1]), row[0] == "+"))
        if not rows:
            say("The same amounts, dates and numbers are in both.")
            return 0
        hand_out(["change", "kind", "value"], rows, ["%s %s: %s" % (row[0], row[1].rstrip("s") if row[1] != "addresses" else "address", row[2]) for row in rows], opts)
        return 1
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
        note("%s: %s." % (name, str(why).rstrip(".")))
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


def read(words, opts, work, readings=None):
    if not words:
        raise Stop("Say what to read: ictrl-ocr last, or ictrl-ocr photo.png\nEvery option: ictrl-ocr --help")
    failed = []
    if readings is None:
        readings = read_all(words, opts, work, failed)
        if opts.new and not readings and not failed:
            say("Nothing new: all of these were read before.")
            return 1
    names = [n for n, _ in FINDERS if (opts.everything and n in EVERYTHING) or getattr(opts, n)]
    if opts.chat or opts.table:
        found = conversation(readings, names, opts) if opts.chat else tables(readings, opts)
        if not found and readings:
            note("Nothing like that was found.")
        return after_failures(failed, 0 if found else 1)
    if opts.stitch and len(readings) > 1:
        whole_ = []
        for r in readings:
            whole_ = overlap(whole_, without_clock([tidy(x) for x in r["lines"]]), 6)
        readings = [{"file": "%d pictures" % len(readings), "lines": whole_, "how": "stitched", "seconds": sum(r["seconds"] for r in readings)}]
    anything = False
    for r in readings:
        r["lines"] = cleaned(r["lines"], opts)
        r["picked"] = searched(r["lines"], opts)
        # The finders look through the lines --find or --not left, or all of them.
        some = [x for _, x, hit in r["picked"] if hit] if opts.find is not None or opts.without is not None else r["lines"]
        r["found"] = finds(some, names + ([n for n in ("phones", "emails") if n not in names] if opts.contact else []), opts)
        if opts.first:
            r["found"] = r["found"][:opts.first]
            r["picked"] = [p for p in r["picked"] if p[2]][:opts.first]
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
    elif readings and any(getattr(opts, name) for name in HAND_OVER):
        status = hand_over(readings, opts)
        return after_failures(failed, status)
    elif readings:
        if anything or opts.json or opts.csv or opts.count:
            publish(readings, names, opts)
            if opts.say:
                aloud("\n".join(x for r in readings for x in plain_lines(r, names, opts)), opts)
        else:
            note("No text was found." if not any(r["lines"] for r in readings) else "Nothing like that was found.")
    for name, why in failed:
        note("%s: %s." % (name, str(why).rstrip(".")))
    return 2 if failed else 0 if anything else 1


def publish(readings, names, opts):
    """The result as files, if any were asked for, else as text."""
    if opts.xlsx:
        header, rows = as_rows(readings, names)
        path = named_file(opts.xlsx, ".xlsx")
        write_xlsx(path, header, [typed(row) for row in rows] if names else rows)
        say("Saved: " + shown_path(path))
    if opts.docx:
        path = named_file(opts.docx, ".docx")
        write_docx(path, [(r["file"] if opts.names or len(readings) > 1 else "", plain_lines(r, names, opts)) for r in readings])
        say("Saved: " + shown_path(path))
    if opts.split:
        for r in readings:
            stem = re.sub(r"[^\w .-]+", "_", os.path.splitext(os.path.basename(r["file"]))[0]).strip(" .") or "text"
            path = free_name(os.path.join(DOCS, stem + ".txt"))
            written(path, "w", "\n".join(plain_lines(r, names, opts)) + "\n")
            say("Saved: " + shown_path(path))
    if not (opts.xlsx or opts.docx or opts.split) or opts.out or opts.append or opts.copy or opts.json or opts.csv:
        deliver(rendered(readings, names, opts), opts)


WITH_WORK = {"receipts": receipts, "evidence": evidence, "timeline": timeline, "check": check, "about": about, "clean-copy": clean_copy,
             "show": show, "same": same, "sort": sort_files, "blackout": blackout, "form": form}


def main(argv):
    work = tempfile.mkdtemp(prefix="ictrl-ocr-")
    try:
        opts = parsed(argv)
        opts.work = work
        if opts.handwriting:
            opts.doubt = opts.contrast = True
        words = opts.words
        if opts.version:
            say("ictrl-ocr " + VERSION)
            return 0
        # A command's name is the command, also beside a folder of that name: ./receipts is the folder.
        first = words[0] if words else ""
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
        if first in WITH_WORK:
            return WITH_WORK[first](words[1:], opts, work)
        if first == "people":
            return named_people(words[1:], opts)
        if first == "coming":
            return coming(opts)
        if first == "recent":
            return recent(words[1:], opts)
        if first == "learn":
            return learn(words[1:])
        if first == "unlearn":
            return unlearn(words[1:])
        if first == "learned":
            return show_learned()
        if first == "shortcut":
            return shortcut_steps(opts)
        if first == "test":
            return self_test(work)
        if first == "update":
            return update()
        if first == "uninstall":
            return uninstall(opts)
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
    except BrokenPipeError:     # "| head -3" has seen enough
        return 0
    except Exception as e:      # never a Python traceback on the phone
        note("ictrl-ocr hit an error it didn't expect: %s: %s" % (type(e).__name__, " ".join(str(e).split())[:200]))
        return 2
    finally:
        shutil.rmtree(work, ignore_errors=True)
        try:
            sys.stdout.flush()
        except (OSError, ValueError):
            try:
                sys.stdout.close()      # nobody reads it any more; Python would complain about it as it ends
            except (OSError, ValueError):
                pass


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
