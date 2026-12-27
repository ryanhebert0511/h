#!/usr/bin/env python3
"""fbphones: list every phone number in a Facebook export (Messenger and Dating).

Standard library only, so it runs in a-Shell on an iPhone as well as on a computer.

    python3 fbphones.py facebook-export.zip
    python3 fbphones.py export-folder --own 2255550142 --csv numbers.csv --vcf contacts.vcf --json numbers.json

It reads the export. It never sends, posts or changes anything.
"""
import argparse
import csv
import datetime
import io
import json
import os
import re
import sys
import unicodedata
import zipfile
from html.parser import HTMLParser

VERSION = "2.2.6"

_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d"), "-")
_SPACES = dict.fromkeys(map(ord, "\u00a0\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"), " ")
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)

_LINK = re.compile(
    r"(?:wa\.me/|whatsapp\.com/send/?\?(?:[^\s\"'<>]*&)?phone=|(?:tel|sms|facetime|facetime-audio|imessage):(?://)?)"
    r"(\+?[\d().\-]{7,22})",
    re.I,
)
_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
_INTL = re.compile(r"(?<![\w+])\+\d[\d ().\-]{6,20}\d(?!\d)")
_US = re.compile(
    r"(?<![A-Za-z0-9_])(?:1[ .\-]{0,3})?\(?([2-9]\d{2})\)?[ .\-]{0,3}([2-9]\d{2})[ .\-]{0,3}(\d{4})(?![A-Za-z0-9_])"
)
_SPACED = re.compile(r"(?<![\w])(?:\d[ ]){9,14}\d(?![\w])")
_WORDS = {
    "zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
_WORD_RUN = re.compile(
    r"(?<![A-Za-z0-9])(?:(?:zero|oh|o|one|two|three|four|five|six|seven|eight|nine|\d{1,4})(?![A-Za-z0-9])[ ,.\-]{0,3}){4,11}",
    re.I,
)
_WORD_TOKEN = re.compile(r"[A-Za-z]+|\d+")


def normalize(text):
    """Fold full-width digits, odd dashes and odd spaces into plain ASCII forms."""
    if not isinstance(text, str):
        return ""
    text = unicodedata.normalize("NFKC", text)
    return text.translate(_DASHES).translate(_SPACES).translate(_ZERO_WIDTH)


def _nanp(digits):
    """True for a US/Canada number: 10 digits, or 11 starting with 1, valid area and exchange."""
    if len(digits) == 11 and digits[0] == "1":
        digits = digits[1:]
    return len(digits) == 10 and digits[0] in "23456789" and digits[3] in "23456789"


def key_of(digits):
    """One key per real number, so +1 225 555 0142 and 225-555-0142 count once."""
    if len(digits) == 11 and digits[0] == "1" and _nanp(digits):
        return digits[1:]
    return digits


def pretty(digits):
    k = key_of(digits)
    if _nanp(k):
        return "%s-%s-%s" % (k[:3], k[3:6], k[6:])
    return "+" + digits


def e164(digits):
    k = key_of(digits)
    return "+1" + k if _nanp(k) else "+" + digits


# What OCR commonly turns a digit into, and back. Only used inside a digit-heavy run.
_OCR_TO_DIGIT = {"o": "0", "O": "0", "Q": "0", "D": "0", "l": "1", "I": "1", "i": "1", "|": "1", "!": "1",
                 "L": "1", "z": "2", "Z": "2", "e": "3", "E": "3", "A": "4", "h": "4", "s": "5", "S": "5",
                 "G": "6", "b": "6", "T": "7", "B": "8", "g": "9", "q": "9"}
_OCR_CHARS = set("0123456789OoQDlIi|!LzZeEAhsSGbTBgq+().- ")


def _ocr_fix(run):
    """Digits for an OCR-garbled run: map confusables, then find a valid 10/11-digit number inside.
    Returns the number, or '' if none is found. A window search lets an adjacent short word that
    got merged in (e.g. 'is' -> '15') fall away instead of breaking the real number."""
    out, guessed = [], []
    for ch in run:
        if ch.isdigit():
            out.append(ch)
            guessed.append(0)
        elif ch in _OCR_TO_DIGIT:
            out.append(_OCR_TO_DIGIT[ch])
            guessed.append(1)
        elif ch in "+().- ":
            continue
        else:
            return ""                        # a letter we don't treat as a digit: not a number
    d = "".join(out)
    if _nanp(d):
        return d
    if len(d) > 15:                           # a real number, even with a merged short word, is short
        return ""
    best = None                               # a valid number inside a slightly longer run; only guessed characters may fall away
    real = len(guessed) - sum(guessed)
    for n in (11, 10):
        for i in range(0, len(d) - n + 1):
            w = d[i:i + n]
            if n - sum(guessed[i:i + n]) != real:
                continue                      # a real digit would be thrown away, so this is not the number that was typed
            if _nanp(w) and (n == 10 or w[0] == "1"):
                rank = (i > 0 and i + n < len(d), sum(guessed[i:i + n]))      # a stuck word sits at one end, not at both
                if best is None or rank < best[0]:
                    best = (rank, w)
    return best[1] if best else ""


# Punctuation that can touch a number without being part of it. It also ends the run, so "2005," or a
# list of numbers cannot lend digits to the number beside it.
_OCR_LEAD = re.compile(r"^(?:[A-Za-z]{2,}[,:=/]|[,;:=/\"'\u201c\u201d\u2018\u2019*_~\[\]<>{}\u2026])+(?=[+(]?[0-9OoQDlIiS])")
_OCR_TAIL = re.compile(r"(?:[,;:=/\"'\u201c\u201d\u2018\u2019*_~\[\]<>{}\u2026]|/[A-Za-z]{2,}[.,;:!?]*)+$")
_SHAPES = {(3, 3, 4), (3, 7), (6, 4), (10,), (1, 3, 3, 4), (1, 3, 7), (1, 10), (11,), (4, 3, 4)}   # digits per piece


def _maybe_digits(t):
    """Could this piece be digits? "All", "big" and "his" are words, "SSS" and "OO" can be 555 and 00."""
    letters = re.sub(r"[^A-Za-z]", "", t)
    if len(letters) < 2 or any(c.isdigit() for c in t):
        return True
    return re.match(r"^[OoQlISZB]+$", letters) is not None and letters.lower() not in ("ill", "bill", "lol", "solo", "soo", "boo", "bo", "so", "is", "loll")


def _ocr_tokens(text):
    """Words of the text, with None where touching punctuation means "the number stops here"."""
    out = []
    words = text.split()
    for i, t in enumerate(words):
        if re.match(r"^\d+\.$", t) and i + 1 < len(words) and not any(c.isdigit() for c in words[i + 1]):
            out += [t[:-1], None]                    # "1843. All two": a sentence ended here
            continue
        body = _OCR_TAIL.sub("", _OCR_LEAD.sub("", t))
        if not body or body == t or not any(c.isdigit() for c in body):
            out.append(t)
            continue
        out += ([None] if not t.startswith(body) else []) + [body] + ([None] if not t.endswith(body) else [])
    return out


def _ocr_whole(group):
    """A valid number made of whole neighbouring words, laid out like a phone number and holding a misread letter."""
    for words in ([t.rstrip("!|") or t for t in group], group):       # "0142!" ends a sentence; "014!" ends in a misread 1
        got = _ocr_span(words)
        if got:
            return got
    return None


def _ocr_span(group):
    parts = [(t, [_ocr_fix_digits(p) for p in re.split(r"[+().\- ]+", t) if p]) for t in group]
    for a in range(len(parts)):
        if not parts[a][1]:
            continue                                 # a lone "." or "-" between two things starts no number
        run = []
        for b in range(a, len(parts)):
            run += parts[b][1]
            if sum(len(p) for p in run) > 11:
                break
            d = "".join(run)
            words = " ".join(t for t, _ in parts[a:b + 1])
            if len(run[0]) == 11 and _STUCK.match(parts[a][0]):
                break                                # "is225555015" is a word and a number, not 1-522-555-5015
            if tuple(len(p) for p in run) in _SHAPES and _nanp(d) and (len(d) == 10 or d[0] == "1") and any(c.isalpha() for c in words):
                return words, d, b + 1
    return None


_STUCK = re.compile(r"^(?:[Ii]s|IS|[Ss]o|[Oo]h|[Hh]i|[Bb]e)(?=[(+]?[0-9OQDlI|LzZSGBg])")


def _ocr_glued(group):
    """Fallback for a word stuck to the number ("is225 555 O142"): the reading that needs the fewest guessed digits.
    The stuck word is taken off first; only if no number is left are its letters tried as digits ("SO5" for 505)."""
    ends = ([t.rstrip("!|") or t for t in group], group)
    if _STUCK.match(group[0]):
        for words in ends:
            got = _ocr_best_glued([_STUCK.sub("", words[0])] + words[1:], stuck=True)
            if got:
                return got
    for words in ends:
        got = _ocr_best_glued(words)
        if got:
            return got
    return None


def _ocr_best_glued(group, stuck=False):
    best = None
    for a in range(len(group)):
        for b in range(a, len(group)):
            raw = " ".join(group[a:b + 1])
            if not (stuck and a == 0 or any(c.isalpha() for c in raw)) or sum(c.isdigit() for c in raw) < 5:
                continue
            d = _ocr_fix(raw)
            area = re.search(r"\(([^() ]{3})\)", raw)
            if d and area and _ocr_fix_digits(area.group(1)) != d[-10:-7]:
                continue                              # the three digits in brackets are the area code, or this is not the number
            n = sum(c not in "+().- " and not c.isdigit() for c in raw)
            if d and (best is None or n < best[0]):
                best = (n, raw, d)
    return best and best[1:]


def _ocr_fix_digits(part):
    return "".join(c if c.isdigit() else _OCR_TO_DIGIT.get(c, "") for c in part)


def find_phones(text, ocr=False):
    """Return [{'raw', 'digits', 'kind'}] for every phone number in one piece of text."""
    text = normalize(text)
    found, seen = [], set()

    def add(raw, digits, kind):
        k = key_of(digits)
        if k and k not in seen:
            seen.add(k)
            found.append({"raw": raw.strip(), "digits": digits, "kind": kind})

    for m in _LINK.finditer(text):
        d = re.sub(r"\D", "", m.group(1))
        if 8 <= len(d) <= 15:
            add(m.group(0), d, "link")
    plain = _URL.sub(" ", text)
    plain = re.sub(r"(?:tel|sms|facetime|facetime-audio|imessage):\S+", " ", plain, flags=re.I)
    for m in _INTL.finditer(plain):
        d = re.sub(r"\D", "", m.group(0))
        if 8 <= len(d) <= 15:
            add(m.group(0), d, "intl")
    # the tail of "+234 816 555 0100" is not a US number of its own
    plain = _INTL.sub(lambda m: " " if 8 <= len(re.sub(r"\D", "", m.group(0))) <= 15 else m.group(0), plain)
    for m in _US.finditer(plain):
        add(m.group(0), m.group(1) + m.group(2) + m.group(3), "us")
    for m in _SPACED.finditer(plain):
        d = re.sub(r"\D", "", m.group(0))
        if _nanp(d):
            add(m.group(0), d, "spaced")
    if ocr:
        # last, so clean matches above win. Join runs of number-shaped tokens; a confusable letter is
        # only read as a digit when the token it sits in holds a real digit or is wedged between tokens
        # that do. Edge tokens with no real digit (a merged "is", "so") are trimmed off.
        toks = _ocr_tokens(plain)
        numish = [bool(t) and all(c in _OCR_CHARS for c in t) and _maybe_digits(t) for t in toks]
        i = 0
        while i < len(toks):
            if not numish[i]:
                i += 1
                continue
            j = i
            while j < len(toks) and numish[j]:
                j += 1
            group = toks[i:j]
            while group and not any(c.isdigit() for c in group[0]):
                group.pop(0)
            while group and not any(c.isdigit() for c in group[-1]):
                group.pop()
            raw = " ".join(group)
            # Only un-garble a run that actually has a letter to fix. A run of pure digits (e.g. a long
            # Facebook attachment id) is not OCR noise; the clean passes above already judged it, and
            # mining it for a 10-digit window would invent numbers.
            if any(c.isalpha() for c in raw) and sum(c.isdigit() for c in raw) >= 5:
                whole = _ocr_whole(group)             # whole words first: "2026 225 555 O142" is not 202-622-5555
                if whole is None:
                    glued = _ocr_glued(group) if len(group) <= 12 else None
                    if glued:
                        add(glued[0], glued[1], "ocr")
                while whole is not None:              # and the next one, if two numbers follow each other
                    add(whole[0], whole[1], "ocr")
                    group = group[whole[2]:]
                    whole = _ocr_whole(group)
            i = j
    for m in _WORD_RUN.finditer(plain):
        toks = _WORD_TOKEN.findall(m.group(0))
        words = sum(1 for t in toks if t.isalpha())
        mixed = any(len(t) > 1 for t in toks if t.isdigit())
        if words < (2 if mixed else 1):       # "two two five 555 0142" counts, a lone word beside digits does not
            continue
        d = "".join(_WORDS.get(t.lower(), t if t.isdigit() else "") for t in toks)
        if _nanp(d):
            add(m.group(0), d, "words")
    return found


def fix_mojibake(s):
    """Facebook's JSON export stores UTF-8 text as Latin-1 escapes; undo that when it applies."""
    if not isinstance(s, str):
        return ""
    try:
        return s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


class _ThreadHTML(HTMLParser):
    """Pull title, export window and (sender, text, when) messages out of one export page."""

    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.title, self.window, self.messages = "", [], []
        self._stack = []          # open message sections
        self._capture = None      # 'h1' | 'h2' | 'body' | 'footer'
        self._div_depth = 0
        self._skip = 0            # inside <style> / <script>
        self._all = []

    @staticmethod
    def _cls(attrs):
        return (dict(attrs).get("class") or "").split()

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self._skip += 1
            return
        cls = self._cls(attrs)
        if tag == "time":
            dt = dict(attrs).get("datetime")
            if dt:
                self.window.append(dt)
        if tag == "h1" and not self.title:
            self._capture = "h1"
        elif tag == "section" and "_a6-g" in cls:
            if self._stack:
                self._stack[-1]["child"] = True
            self._stack.append({"sender": [], "body": [], "when": [], "child": False})
        elif self._stack:
            cur = self._stack[-1]
            if tag == "h2":
                self._capture = "h2"
            elif tag == "footer":
                self._capture = "footer"
            elif tag == "div" and self._capture == "body":
                self._div_depth += 1
            elif tag == "div" and "_a6-p" in cls and self._capture is None:
                self._capture, self._div_depth = "body", 1
            elif tag == "a" and self._capture == "body":
                href = dict(attrs).get("href") or ""
                if _LINK.search(href):
                    cur["body"].append(" " + href + " ")
            elif tag == "br" and self._capture == "body":
                cur["body"].append(" ")

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self._skip = max(0, self._skip - 1)
            return
        if tag == "h1" and self._capture == "h1":
            self._capture = None
        elif tag == "h2" and self._capture == "h2":
            self._capture = None
        elif tag == "footer" and self._capture == "footer":
            self._capture = None
        elif tag == "div" and self._capture == "body":
            self._div_depth -= 1
            if self._div_depth <= 0:
                self._capture = None
        elif tag == "section" and self._stack:
            sec = self._stack.pop()
            self._capture, self._div_depth = None, 0
            if not sec["child"]:
                self.messages.append({
                    "sender": " ".join("".join(sec["sender"]).split()),
                    "text": " ".join("".join(sec["body"]).split()),
                    "when": " ".join("".join(sec["when"]).split()),
                })

    def handle_data(self, data):
        if self._skip:
            return
        self._all.append(data)
        if self._capture == "h1":
            self.title += data
        elif self._stack and self._capture in ("h2", "body", "footer"):
            field = {"h2": "sender", "body": "body", "footer": "when"}[self._capture]
            self._stack[-1][field].append(data + (" " if field == "body" else ""))


def parse_html(text):
    p = _ThreadHTML()
    try:
        p.feed(text)
        p.close()
    except Exception:  # a damaged page must not stop the whole scan
        pass
    msgs = p.messages
    if not msgs:
        whole = " ".join(" ".join(p._all).split())
        if whole:
            msgs = [{"sender": "", "text": whole, "when": ""}]
    msgs = list(reversed(msgs))  # export pages list newest first
    return {"title": " ".join(p.title.split()), "window": p.window, "messages": msgs}


def parse_json(text, tz=None):
    try:
        j = json.loads(text)
    except (ValueError, RecursionError):
        return None
    if not isinstance(j, dict) or not isinstance(j.get("messages"), list):
        return None
    msgs = []
    for m in j["messages"]:
        if not isinstance(m, dict):
            continue
        parts = [fix_mojibake(m.get("content") or "")]
        share = m.get("share")
        if isinstance(share, dict):
            parts.append(fix_mojibake(share.get("link") or ""))
            parts.append(fix_mojibake(share.get("share_text") or ""))
        ts = m.get("timestamp_ms")
        when = ""
        if isinstance(ts, (int, float)) and ts > 0:
            try:
                when = datetime.datetime.fromtimestamp(ts / 1000.0, tz).strftime("%b %d, %Y %I:%M %p")
            except (OverflowError, OSError, ValueError):
                when = ""
        msgs.append({"sender": fix_mojibake(m.get("sender_name") or ""), "text": " ".join(p for p in parts if p),
                     "when": when, "ts": ts if isinstance(ts, (int, float)) else 0})
    msgs.sort(key=lambda m: m["ts"])
    return {"title": fix_mojibake(j.get("title") or ""), "window": [], "messages": msgs}


_SHORT_DIGITS = re.compile(r"^[\d ().+\-]{1,12}$")
_APP = r"(whats\s?app|telegram|signal|zangi|google\s?chat|hangouts|viber|wechat|kik|snap\s?chat)"
_APP_NEG = re.compile(r"\b(?:not|no|don'?t|do not|never|isn'?t|without)\b[^.?!,\n]{0,20}" + _APP, re.I)
_APP_PUSH = [re.compile(p.replace("APP", _APP), re.I) for p in (
    r"\b(?:text|message|msg|chat|add|reach|contact|hit|find|write|talk|call|send)\b[^.?!\n]{0,40}\b(?:on|via|through|in|at|to)\s+(?:my\s+)?APP\b",
    r"\bdo\s+(?:you|u)\s+(?:use|have|got)\s+APP\b",
    r"\b(?:are|r)\s+(?:you|u)\s+on\s+APP\b",
    r"\bAPP\b[^.?!\n]{0,20}\b(?:number|id|username|handle)\b",
    r"\bmy\s+(?!signal\b)APP\b",
    r"\b(?:move|continue|switch|go|come)\b[^.?!\n]{0,30}\b(?:to|on|over)\s+APP\b",
)]


def off_app_push(text):
    """Name of the outside app a message asks to move to, or '' (a bare or negated mention is not a push)."""
    t = normalize(text).replace("\u2019", "'")
    if re.search(r"wa\.me/|whatsapp\.com/send", t, re.I):
        return "WhatsApp"
    if _APP_NEG.search(t):
        return ""
    for p in _APP_PUSH:
        m = p.search(t)
        if m:
            name = " ".join(m.group(1).split()).title()
            return {"Whats App": "WhatsApp", "Whatsapp": "WhatsApp", "Wechat": "WeChat", "Snap Chat": "Snapchat"}.get(name, name)
    return ""


def scan_thread(thread, path, app, ocr=False):
    """All numbers in one thread, including a number sent as several short messages in a row."""
    rows, have = [], set()
    msgs = thread["messages"]
    pushers = {}
    for m in msgs:
        app_name = off_app_push(m["text"])
        if app_name and m["sender"] not in pushers:
            pushers[m["sender"]] = app_name
    for m in msgs:
        for hit in find_phones(m["text"], ocr=ocr):
            rows.append(dict(hit, sender=m["sender"], when=m["when"], thread=thread["title"], path=path, app=app,
                             text=m["text"][:200]))
            have.add((key_of(hit["digits"]), m["sender"]))
    for i in range(len(msgs)):
        if not _SHORT_DIGITS.match(normalize(msgs[i]["text"])):
            continue
        joined = normalize(msgs[i]["text"])
        for j in range(i + 1, min(i + 4, len(msgs))):
            nxt = normalize(msgs[j]["text"])
            if msgs[j]["sender"] != msgs[i]["sender"] or not _SHORT_DIGITS.match(nxt):
                break
            joined += " " + nxt
            digits = re.sub(r"\D", "", joined)
            if (_nanp(digits) or (joined.lstrip().startswith("+") and 8 <= len(digits) <= 15)) \
                    and (key_of(digits), msgs[i]["sender"]) not in have:
                have.add((key_of(digits), msgs[i]["sender"]))
                rows.append({"raw": joined, "digits": digits, "kind": "split", "sender": msgs[i]["sender"],
                             "when": msgs[j]["when"], "thread": thread["title"], "path": path, "app": app,
                             "text": joined})
    for r in rows:
        r["push"] = pushers.get(r["sender"], "")
    return rows


def _app_for(path):
    p = "/" + path.replace("\\", "/").lower()
    if "/dating/" in p:
        return "Dating"
    if "/messages/" in p or "/inbox/" in p or "message_" in p:
        return "Messenger"
    return ""


def _wanted(path):
    low = path.lower()
    return low.endswith((".html", ".htm", ".json")) and _app_for(path) != ""


def iter_sources(target):
    """Yield (path, text) for every Messenger or Dating page in a zip, a folder or one file."""
    if os.path.isdir(target):
        for dp, _dn, fn in os.walk(target):
            for f in sorted(fn):
                full = os.path.join(dp, f)
                rel = os.path.relpath(full, target)
                if _wanted(rel):
                    with open(full, "rb") as fh:
                        yield rel, fh.read().decode("utf-8", "replace")
    elif zipfile.is_zipfile(target):
        with zipfile.ZipFile(target) as z:
            for info in z.infolist():
                if not info.is_dir() and _wanted(info.filename) and info.file_size <= 200 * 1024 * 1024:
                    yield info.filename, z.read(info).decode("utf-8", "replace")
    elif os.path.isfile(target):
        with open(target, "rb") as fh:
            yield os.path.basename(target), fh.read().decode("utf-8", "replace")
    else:
        raise FileNotFoundError(target)


def scan(targets, tz=None, ocr=False):
    """Scan exports. Returns (rows, stats)."""
    rows = []
    stats = {"files": 0, "threads": 0, "messages": 0, "window": set(), "unreadable": 0}
    for target in targets:
        for path, text in iter_sources(target):
            stats["files"] += 1
            loose = os.path.isfile(target) and not zipfile.is_zipfile(target)
            app = _app_for(path) or ("Messenger" if loose else "")
            if path.lower().endswith(".json"):
                thread = parse_json(text, tz)
                if thread is None:
                    stats["unreadable"] += 1
                    continue
            else:
                thread = parse_html(text)
            if not thread["messages"]:
                continue
            stats["threads"] += 1
            stats["messages"] += len(thread["messages"])
            stats["window"].update(w for w in thread["window"] if w)
            rows.extend(scan_thread(thread, path, app or "Messenger", ocr=ocr))
    return rows, stats


def summarize(rows, own=()):
    """One entry per number: who sent it first, how many threads, whether it is the owner's own."""
    own_keys = {key_of(re.sub(r"\D", "", o)) for o in own if o}
    out = {}
    for r in rows:
        k = key_of(r["digits"])
        e = out.setdefault(k, {"number": pretty(r["digits"]), "e164": e164(r["digits"]), "own": k in own_keys,
                               "senders": [], "threads": set(), "first_when": r["when"], "kinds": set(),
                               "app": r["app"], "example": r["text"], "notes": []})
        if r.get("push") and ("asked to move to " + r["push"]) not in e["notes"]:
            e["notes"].append("asked to move to " + r["push"])
        if not _nanp(k) and "number is outside the US and Canada" not in e["notes"]:
            e["notes"].append("number is outside the US and Canada")
        if r["sender"] and r["sender"] not in e["senders"]:
            e["senders"].append(r["sender"])
        e["threads"].add(r["path"])
        e["kinds"].add(r["kind"])
    return sorted(out.values(), key=lambda e: (e["own"], e["number"]))


def _vcf_escape(s):
    return s.replace("\\", "\\\\").replace("\n", " ").replace("\r", " ").replace(",", "\\,").replace(";", "\\;")


def write_vcf(entries, fh):
    n = 0
    for e in entries:
        if e["own"] or not e["senders"]:
            continue
        name = _vcf_escape("%s %s" % (e["senders"][0], e["app"]))
        note = _vcf_escape("Facebook %s. Number first seen %s.%s" % (e["app"], e["first_when"] or "date unknown",
                                                                      (" Note: " + "; ".join(e["notes"]) + ".") if e["notes"] else ""))
        fh.write("BEGIN:VCARD\r\nVERSION:3.0\r\nN:;%s;;;\r\nFN:%s\r\nTEL;TYPE=CELL:%s\r\nNOTE:%s\r\nEND:VCARD\r\n"
                 % (name, name, e["e164"], note))
        n += 1
    return n


def write_csv(entries, fh):
    w = csv.writer(fh)
    w.writerow(["number", "e164", "own", "sent_by", "app", "threads", "first_seen", "found_as", "notes"])
    for e in entries:
        w.writerow([e["number"], e["e164"], "yes" if e["own"] else "no", "; ".join(e["senders"]), e["app"],
                    len(e["threads"]), e["first_when"], "+".join(sorted(e["kinds"])), "; ".join(e["notes"])])


SELFTEST = [
    ("call me at 225-555-0142", ["225-555-0142"]),
    ("(337) 555 0187 is my cell", ["337-555-0187"]),
    ("+1 707 555 0141", ["707-555-0141"]),
    ("2 2 5 5 5 5 0 1 4 2", ["225-555-0142"]),
    ("two two five 555 0142", ["225-555-0142"]),
    ("https://wa.me/2348165550100", ["+2348165550100"]),
    ("order 1234567890123 shipped", []),
    ("see you at 7:30 on 12/21/2026", []),
    ("123-555-0142 is not a real area code", []),
]


def selftest():
    bad = 0
    for text, want in SELFTEST:
        got = [pretty(f["digits"]) for f in find_phones(text)]
        ok = got == want
        bad += 0 if ok else 1
        print("%s  %s" % ("ok  " if ok else "FAIL", text if ok else "%s -> %r, wanted %r" % (text, got, want)))
    for text, want in (("Add me on Telegram", "Telegram"), ("this is not WhatsApp", "")):
        ok = off_app_push(text) == want
        bad += 0 if ok else 1
        print("%s  %s" % ("ok  " if ok else "FAIL", text))
    print("fbphones %s self-test: %d check(s), %d failure(s)" % (VERSION, len(SELFTEST) + 2, bad))
    return 1 if bad else 0


def to_json(entries):
    return [{"number": e["number"], "e164": e["e164"], "own": e["own"], "sent_by": e["senders"], "app": e["app"],
             "threads": len(e["threads"]), "first_seen": e["first_when"], "found_as": sorted(e["kinds"]), "notes": e["notes"]}
            for e in entries]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fbphones", description="List phone numbers in a Facebook export.")
    ap.add_argument("targets", nargs="*", help="export .zip, export folder, or message file")
    ap.add_argument("--own", action="append", default=[], help="your own number, listed separately (repeatable)")
    ap.add_argument("--csv", help="write the list to this CSV file")
    ap.add_argument("--vcf", help="write contact cards (not your own number) to this .vcf file")
    ap.add_argument("--json", help="write the list to this JSON file")
    ap.add_argument("--selftest", action="store_true", help="run the built-in checks and exit (no export needed)")
    ap.add_argument("--ocr", action="store_true", help="also read numbers out of messy OCR text (screenshots); may be less exact")
    ap.add_argument("--version", action="version", version="fbphones " + VERSION)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return int(e.code or 0)
    if args.selftest:
        return selftest()
    if not args.targets:
        print("Give an export .zip, an export folder, or a message file (or --selftest).", file=sys.stderr)
        return 2
    try:
        rows, stats = scan(args.targets, ocr=args.ocr)
    except FileNotFoundError as e:
        print("Not found: %s" % e, file=sys.stderr)
        return 2
    except (zipfile.BadZipFile, OSError) as e:
        print("Could not read the export: %s" % e, file=sys.stderr)
        return 2
    entries = summarize(rows, args.own)
    win = sorted(stats["window"])
    print("Scanned %d files, %d threads, %d messages." % (stats["files"], stats["threads"], stats["messages"]))
    if win:
        print("Dates stamped in the export: %s to %s" % (win[0], win[-1]))
    if stats["unreadable"]:
        print("Skipped %d file(s) that were not message files." % stats["unreadable"])
    others = [e for e in entries if not e["own"]]
    print("%d number(s) from other people:" % len(others))
    for e in others:
        print("  %-16s %-28s %s  (%d thread%s, %s)" % (e["number"], (e["senders"] or ["?"])[0][:28], e["first_when"],
              len(e["threads"]), "" if len(e["threads"]) == 1 else "s", e["app"]))
        if e["notes"]:
            print("  %-16s note: %s" % ("", "; ".join(e["notes"])))
    for e in entries:
        if e["own"]:
            print("Your own number %s appears in %d thread(s)." % (e["number"], len(e["threads"])))
    try:
        if args.csv:
            with io.open(args.csv, "w", newline="", encoding="utf-8") as fh:
                write_csv(entries, fh)
            print("Wrote %s" % args.csv)
        if args.vcf:
            with io.open(args.vcf, "w", newline="", encoding="utf-8") as fh:
                n = write_vcf(entries, fh)
            print("Wrote %s (%d contact%s)" % (args.vcf, n, "" if n == 1 else "s"))
        if args.json:
            with io.open(args.json, "w", encoding="utf-8") as fh:
                json.dump(to_json(entries), fh, indent=1, ensure_ascii=False)
            print("Wrote %s" % args.json)
    except OSError as e:
        print("Could not write the file: %s" % e, file=sys.stderr)
        return 2
    return 0


def _quiet_main():
    """main(), but a reader that stops early (| head) is not an error."""
    try:
        rc = main()
        sys.stdout.flush()
        return rc
    except BrokenPipeError:
        try:
            sys.stdout = io.open(os.devnull, "w")        # nothing more can be written; keeps Python quiet on the way out
        except (IOError, OSError):
            pass
        return 0


if __name__ == "__main__":
    sys.exit(_quiet_main())
