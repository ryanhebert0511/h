#!/usr/bin/env python3
"""ocrfix: tidy the text that OCR reads off a chat screenshot.

Works on text, not pictures, so it runs in a-Shell on an iPhone. Get the text from the
Shortcuts action "Extract Text from Image" (or any OCR, including the text Google Drive
reads off a picture), then:

    pbpaste | python3 ocrfix.py                 text on the clipboard
    python3 ocrfix.py shot1.txt shot2.txt       one or more saved texts (overlaps are merged)
    python3 ocrfix.py shot.txt --json           machine-readable result
    python3 ocrfix.py shot.txt --vcf new.vcf --app "Facebook Dating" --own 2255550100
    python3 ocrfix.py drive.json                many screenshots at once: a saved Google Drive search or
                                                metadata result that holds each picture's contentSnippet
    python3 ocrfix.py drive.json --dating-only  the same, but only Facebook Dating screens; the rest are left out unread
    python3 ocrfix.py drive.json --sides plus.json   the same, with who sent each line taken from OCR Plus's --json result
    python3 ocrfix.py --rules                   list every rule
    python3 ocrfix.py --selftest                built-in checks, no input needed

It only reads and prints. It never sends, posts or changes anything. Needs fbphones.py
in the same folder (the phone-number finder).
"""
import argparse
import datetime
import difflib
import io
import json
import os
import re
import sys
import unicodedata

try:
    import fbphones as _fp
except Exception:                                   # pragma: no cover - reported by main()
    _fp = None

VERSION = "2.3.0"
MAX_BYTES = 2 * 1024 * 1024
MAX_JSON = 20 * 1024 * 1024                                 # a saved Google Drive result can hold many screenshots

# ---------------------------------------------------------------------------------------------
# Every behaviour is a named rule that can be switched off (the tests switch each one off in
# turn and check that its example then comes out wrong, so no rule is dead weight).
RULES = {}
for _i, _d in (
    # A: characters
    ("A01", "Windows and old-Mac line endings become plain line breaks"),
    ("A02", "invisible zero-width characters and byte-order marks are removed"),
    ("A03", "hidden text-direction marks are removed"),
    ("A04", "non-breaking and other odd spaces become ordinary spaces"),
    ("A05", "tabs become spaces"),
    ("A06", "page-break characters become line breaks"),
    ("A07", "other control characters are removed"),
    ("A08", "soft hyphens are removed"),
    ("A09", "curly single quotes and prime marks become a plain apostrophe"),
    ("A10", "curly double quotes become plain double quotes"),
    ("A11", "long and odd dashes become a plain hyphen"),
    ("A12", "the single ellipsis character becomes three dots"),
    ("A13", "ligatures (fi, fl, ff, ffi, ffl, st) become separate letters"),
    ("A14", "full-width letters and digits become ordinary ones"),
    ("A15", "bullet and middle-dot separators become one kind of dot"),
    ("A16", "a lone | read in place of the word I becomes I"),
    ("A17", "a lone lowercase l read in place of the word I becomes I"),
    ("A19", "a zero inside a word (g0od) becomes the letter o"),
    ("A23", "a stray space before , . ! ? ; : is removed"),
    ("A24", "runs of spaces become one space"),
    ("A25", "spaces at the start and end of a line are removed"),
    ("A27", "spaced-out dots (. . .) become ..."),
    ("A30", "backslashes that Google's OCR puts in front of punctuation are removed"),
    ("A28", "symbol junk at the start of a line (from avatars and icons) is removed"),
    ("A29", "symbol junk at the end of a line (from badges and buttons) is removed"),
    # T: times
    ("T01", "6:52PM gets its space: 6:52 PM"),
    ("T02", "am and pm after a time become AM and PM"),
    ("T03", "a dot or semicolon read in place of the colon in a time is fixed"),
    ("T04", "letters read in place of digits inside a time (8:O0 PM) are fixed"),
    ("T05", "a full date-and-time line is marked as a time, not a message"),
    ("T06", "Today and Yesterday time lines are marked as times"),
    ("T07", "weekday time lines are marked as times"),
    ("T08", "a line that is only a clock time is marked as a time"),
    ("T09", "numeric date-and-time lines are marked as times"),
    ("T10", "a line that is only a date is marked as a time"),
    ("T12", "time marks are written one way (the word 'at' is dropped)"),
    ("T13", "in an inbox list, the clock time or weekday after a preview is split off"),
    ("T14", "in an inbox list, short ages (5m, 2h, 3d, Just now) after a preview are split off"),
    ("T15", "a full stop read in place of the dot before a time is removed"),
    ("T17", "in an inbox list, a time glued to the preview's dots (d...Sun) is split off"),
    ("T16", "in an inbox list, a time with no dot in front of it is still split off"),
    # C: screen furniture
    ("C01", "the status-bar clock line at the top is removed"),
    ("C02", "a battery percentage line at the top is removed"),
    ("C03", "a carrier or network line at the top is removed"),
    ("C04", "the empty typing box (Write a message..., iMessage, Aa) is removed"),
    ("C05", "delivery receipts (Delivered, Read 9:41 AM, Seen, Sent) are removed"),
    ("C06", "the Edited label is removed"),
    ("C07", "Facebook Dating's safety banner is removed"),
    ("C08", "Facebook Dating's 'Wondering how to start the conversation' hint is removed"),
    ("C09", "the 'is located in' line is taken as her name and place, not a message"),
    ("C10", "screen titles (Matches, Conversations, Messenger, Chats) are removed"),
    ("C11", "the Your Turn badge is removed and remembered"),
    ("C12", "activity lines (Active now, Active 5m ago) are removed"),
    ("C13", "system notes (You matched with, You can now message and call) are removed"),
    ("C14", "call notices are kept as [call] marks, call buttons are removed"),
    ("C15", "tapback and reaction lines are removed"),
    ("C16", "Tap to load / Tap to download lines are removed"),
    ("C17", "keyboard rows caught in the screenshot are removed"),
    ("C19", "Translate / See translation lines are removed"),
    ("C20", "the header line that repeats her name is removed"),
    ("C21", "lines with no letters or digits are removed (a lone ? or ! is kept)"),
    ("C22", "lines of scattered letters and symbols read off a photo are removed"),
    ("C23", "everything between the safety banner and the hint (her photo strip) is removed"),
    ("C24", "a long line repeated straight after itself is kept once"),
    ("C25", "menu words (Report, Block, Unmatch) are removed"),
    ("C26", "a lone emoji that OCR turned into a symbol is shown as [emoji?]"),
    ("C27", "notification banner headers (MESSENGER now) are removed"),
    ("C28", "attachment labels (Photo, Sticker, GIF, Voice message) become [attachment] marks"),
    ("C29", "lines read after the typing box are marked as out of order"),
    ("C33", "'You and Ann matched!' and 'Ann smiled and you sent a heart' notes are removed"),
    ("C34", "photo and profile scraps above the hint line are removed, unless they hold a phone number"),
    ("C35", "a status-bar clock pushed down a few lines by OCR is still removed"),
    ("C30", "the 'Image labels' line Google adds is removed"),
    ("C31", "a bare battery number is removed"),
    ("C32", "the back-arrow character at the top is removed"),
    # J: joining and small word repairs
    ("J01", "a word split by a hyphen at a line break is joined"),
    ("J02", "the wrapped lines of one long bubble are joined into one message"),
    ("J03", "a wrapped line ending in a comma or a joining word is joined to the next"),
    ("J10", "a line ending in a joining word (at, the, and) is joined even beside a much longer bubble"),
    ("J04", "a missing space after a full stop (tired.It's) is put back"),
    ("J05", "an inbox preview starting with You: is marked as sent by you"),
    ("J06", "a preview cut off with ... is marked as cut off"),
    ("J07", "l'm, l'll, l've, l'd read with a lowercase L become I'm, I'll, I've, I'd"),
    ("J08", "lt, ls, ln, lf at the start of a sentence become It, Is, In, If"),
    ("J09", "I'm glued to the next word (I'mR) gets its space back"),
    # P: phone numbers
    ("P01", "phone numbers are found, including ones with OCR letter-for-digit mistakes"),
    ("P02", "a number split across two lines is put back together"),
    ("P03", "your own number is never reported"),
    ("P04", "a 7-digit number with no area code is flagged as partial"),
    ("P05", "a found number puts a NUMBER FOUND line at the top"),
    ("P06", "a found number is rewritten in the message as 225-555-0142"),
    ("P07", "contact cards are named with her name plus the app"),
    # S: safety
    ("S01", "a login or verification code is withheld, never printed"),
    ("S02", "a request to move to WhatsApp, Telegram, Signal, Zangi or Google Chat is flagged"),
    ("S03", "requests involving gift cards, Cash App, Zelle, wire transfers or crypto are flagged"),
    ("S04", "a request for a code you received is flagged"),
    ("S05", "a link broken by OCR (https: //) is repaired"),
    ("S06", "links are flagged"),
    ("S07", "email addresses are flagged"),
    ("S08", "a request to move to Snapchat or Instagram is flagged separately"),
    ("S09", "common romance-scam phrases (oil rig, customs fee, allowance) are flagged"),
    # M: structure
    ("M01", "the screen is recognised as an inbox list, a chat, or plain text"),
    ("M02", "inbox lists are split into rows: name, preview, time"),
    ("M03", "rows where Facebook showed 'Chat' in place of a name are counted"),
    ("M04", "her name is read from the chat header when there is no location line"),
    ("M05", "her town and state are kept"),
    ("M06", "icon junk around a name in the inbox list is removed"),
    ("M07", "the inbox list ends with who is waiting on you"),
    ("M08", "overlapping screenshots of one chat are merged without repeats"),
    ("M09", "avatar scraps in front of an inbox preview are removed"),
    ("M12", "a time on its own line is given to the row that is waiting for one"),
    ("M13", "a preview split over two lines is put back together"),
    ("M14", "a name and its preview read as one line are split apart"),
    ("M15", "her name is read from its own line under the status bar"),
    ("M16", "a Your Turn badge on its own line is counted, not pinned to a guessed row"),
    ("M17", "her name is taken from Facebook's own 'about Ann's profile' hint when the header is unclear"),
    ("M18", "reactions, Dating assistant rows and 'You sent' rows are not counted as waiting on you"),
    ("M19", "a time that arrives late is given to the row that never got one"),
    ("M20", "a time OCR read against the wrong row is replaced by the row's own time"),
    ("M21", "a row with no time between two rows with the same time gets that time"),
    ("M22", "a line that ends with a full stop or ! is never taken for a name"),
    ("M23", "overlapping inbox screenshots are lined up, so nobody is counted twice"),
    ("M24", "a list joined from several screenshots is put back in time order"),
    ("M25", "two names in a row mean the first one's preview was lost (usually an emoji), not that the second is her message"),
    ("M10", "everything removed is listed with the reason, so nothing vanishes silently"),
    ("M11", "a one-line count of lines kept and removed is given"),
):
    RULES[_i] = _d

_TIME = r"\d{1,2}:\d{2}\s?[AaPp][Mm]"
_MON = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)[a-z]*\.?"
_DOW = r"(?:Mon|Tues|Tue|Wed|Thurs|Thur|Thu|Fri|Sat|Sun)(?:nesday|rsday|urday|sday|day)?"
_RE_T05 = re.compile(r"^%s \d{1,2},? \d{4},?(?: at)? %s$" % (_MON, _TIME))
_RE_T06 = re.compile(r"^(?:Today|Yesterday),?(?: at)? %s$" % _TIME, re.I)
_RE_T07 = re.compile(r"^%s,?(?: %s \d{1,2},?)?(?: at)? %s$" % (_DOW, _MON, _TIME))
_RE_T08 = re.compile(r"^%s$" % _TIME)
_RE_T09 = re.compile(r"^\d{1,2}/\d{1,2}/\d{2,4},?(?: at)? %s$" % _TIME)
_RE_T10 = re.compile(r"^%s \d{1,2}, \d{4}$" % _MON)
_SEP = r"(?:\s|(?<=[!?.\w)]))[\u00b7\-]\s?"
_RE_TAIL_CLOCK = re.compile(_SEP + r"(%s|%s)$" % (_TIME, _DOW))
_RE_TAIL_AGE = re.compile(_SEP + r"(\d{1,2}\s?[mhdw]|Just now|Yesterday|Now|%s \d{1,2}|\d{1,2}/\d{1,2}/\d{2,4})$" % _MON, re.I)
_RE_TAIL_STOP = re.compile(r"\s?\.\s(%s|%s)$" % (_TIME, _DOW))
_RE_TAIL_GLUED = re.compile(r"(?<=\.\.\.)\.?(%s|%s)$" % (_TIME, _DOW))
_RE_TAIL_BARE = re.compile(r"\s(%s|%s)$" % (_TIME, _DOW))
_RE_TIME_ONLY = re.compile(r"^[\u00b7.\-]?\s?(%s|%s|\d{1,2}\s?[mhdw]|Just now|Yesterday)$" % (_TIME, _DOW))
_ARROWS = {"<", ">", "\u2039", "\u203a", "\u304f", "\u3008", "\u300a", "(<)", "\u2190"}
_RE_TM = re.compile(r"(?<![\w:.])([0-9OoIl|SsBZz]{1,2})([:.;])([0-9OoIl|SsBZz]{2})(\s?)([AaPp])\.?([Mm])\.?(?![A-Za-z])")
_TM_MAP = {"O": "0", "o": "0", "I": "1", "l": "1", "|": "1", "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2"}

_SQ = dict.fromkeys(map(ord, "\u2018\u2019\u201a\u201b\u2032\u02bc`\u00b4"), "'")
_DQ = dict.fromkeys(map(ord, "\u201c\u201d\u201e\u201f\u2033\u00ab\u00bb"), '"')
_DASH = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63"), "-")
_SPACE = dict.fromkeys(map(ord, "\u00a0\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"), " ")
_ZW = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)
_BIDI = dict.fromkeys(map(ord, "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"), None)
_LIG = {0xfb00: "ff", 0xfb01: "fi", 0xfb02: "fl", 0xfb03: "ffi", 0xfb04: "ffl", 0xfb05: "st", 0xfb06: "st"}
_BULLET = dict.fromkeys(map(ord, "\u2022\u2219\u2027\u25cf\u30fb\u22c5\u26ab\u2b24\u25cb"), "\u00b7")
_CTRL = dict.fromkeys([c for c in range(32) if c not in (9, 10, 11, 12, 13)] + [127], None)

_EMOTICON = re.compile(r"^(?:[:;=8xX][\-o^']?[)(DPpOo3/\\|*\]\[]|<3+|\^_?\^|:'\(|[)(]:|[?!]+|xo+|XO+)$")
_JUNK_CH = set("\u00a9\u00ae\u00a2\u00a5\u00a7\u00b6\u00b0\u00ab\u00bb@&*|\\/~^_=+<>{}[]()#%$'\"`.,;:-\u00b7")
_BRACKETS = set(")(><|\\{}[]")
_TITLES = {"matches", "conversations", "dating", "likedyou", "secondlook", "messenger", "chats", "messages", "search", "edit", "filters", "newmessage"}
_CONNECT = {"and", "or", "but", "the", "a", "an", "to", "of", "in", "on", "for", "with", "that", "is", "was", "my", "your", "i", "so", "at", "as", "if"}

_RE_CODE = [
    re.compile(r"\b(?:code|otp|passcode|pin|password)\b\s*(?:is|was|:|=|-)?\s*[A-Z]?-?\d{4,8}\b", re.I),
    re.compile(r"\b\d{4,8}\b\s+is\s+your\b[^.!?\n]{0,60}\b(?:code|passcode|pin|otp|password|verification)\b", re.I),
    re.compile(r"\b(?:use|enter|type)\b[^.!?\n]{0,25}?\b\d{4,8}\b[^.!?\n]{0,60}\b(?:verif\w*|log ?in|sign ?in|confirm\w*|reset)\b", re.I),
    re.compile(r"\b(?:verification|security|login|sign-?in|one[- ]?time|2fa|otp)\b[^.!?\n]{0,40}?\b\d{4,8}\b", re.I),
]
_RE_BENIGN_CODE = re.compile(r"\b(?:zip|area|dress|promo|coupon|discount|gate|door|postal|dial(?:ing)?|country)\s+codes?\b", re.I)
_RE_MONEY = re.compile(r"\b(?:gift\s?cards?|cash\s?app|zelle|venmo|western\s+union|money\s?gram|wire\s+(?:me|transfer|the\s+money)|bitcoin|btc|usdt|crypto(?:currency)?|steam\s+cards?|apple\s+cards?|itunes\s+cards?)\b", re.I)
_RE_CODE_ASK = re.compile(r"\b(?:send|give|tell|text|forward|share)\b[^.!?\n]{0,25}\b(?:the|that|a|your)\s+(?:\d-digit\s+|verification\s+|security\s+)?code\b|\bcode\s+(?:you|u)\s+(?:got|received|get)\b|\bwhat(?:'s| is)\s+the\s+code\b", re.I)
_RE_URL = re.compile(r"(?:https?://|www\.)[^\s]+", re.I)
_RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]{2,}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")
_RE_SOCIAL = re.compile(r"\b(?:add|find|follow|message|msg|dm|hit)\b[^.!?\n]{0,30}\b(?:on|at)\s+(?:my\s+)?(snap(?:chat)?|insta(?:gram)?|ig)\b|\bmy\s+(snap(?:chat)?|insta(?:gram)?|ig)\s+(?:is|:|name|handle)", re.I)
_RE_SCAM = re.compile(r"\b(?:oil\s+rig|deployed\s+overseas|customs\s+fee|clearance\s+fee|investment\s+platform|sugar\s+(?:daddy|momm?a|baby)|weekly\s+allowance|federal\s+grant|inheritance\s+funds?|trading\s+platform)\b", re.I)
_RE_PARTIAL = re.compile(r"(?<![\d\-.(/:$])\b\d{3}[-. ]\d{4}\b(?![\d\-/:%])")


def _key(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


class _Run(object):
    def __init__(self, off=()):
        self.off = set(off)
        unknown = self.off - set(RULES)
        if unknown:
            raise ValueError("unknown rule: %s" % ", ".join(sorted(unknown)))
        self.dropped = []

    def on(self, rule):
        return rule not in self.off

    def drop(self, line, why):
        self.dropped.append({"line": line, "why": why})


# ------------------------------------------------------------------------------- characters
def _chars(text, run):
    on = run.on
    text = _chars_early(text, run)
    if on("A01"):
        text = text.replace("\r\n", "\n").replace("\r", "\n")
    if on("A06"):
        text = text.replace("\x0c", "\n").replace("\x0b", "\n")
    if on("A02"):
        text = text.translate(_ZW)
    if on("A03"):
        text = text.translate(_BIDI)
    if on("A04"):
        text = text.translate(_SPACE)
    if on("A05"):
        text = text.replace("\t", " ")
    if on("A07"):
        text = text.translate(_CTRL)
    if on("A08"):
        text = text.replace("\u00ad", "")
    if on("X53"):
        text = re.sub("(?<=\\w)\u201a(?=\\s|$)", ",", text)
    if on("A09"):
        text = text.translate(_SQ)
    if on("A10"):
        text = text.translate(_DQ)
    if on("A11"):
        text = text.translate(_DASH)
    if on("A12"):
        text = text.replace("\u2026", "...")
    if on("A13"):
        text = text.translate(_LIG)
    if on("A14"):
        text = "".join(chr(ord(c) - 0xfee0) if 0xff01 <= ord(c) <= 0xff5e else c for c in text)
    if on("A15"):
        text = text.translate(_BULLET)
    if on("S05"):
        text = re.sub(r"\b(https?):\s+//\s?", r"\1://", text, flags=re.I)
    return _chars_late(text, run)


def _is_junk_token(tok):
    if not tok or _EMOTICON.match(tok):
        return False
    if all(c in _JUNK_CH for c in tok):
        return not re.match(r"^[.?!]+$", tok)            # sentence punctuation is not junk
    letters = sum(c.isalpha() for c in tok)
    if any(c.isdigit() for c in tok):
        return False
    return len(tok) <= 4 and letters <= 2 and any(c in _BRACKETS for c in tok) or (len(tok) <= 3 and letters <= 1 and any(c in "\u00a9\u00ae@&" for c in tok))


def _fix_time(m, run):
    h, sep, mi, sp, a, mm = m.groups()
    if not any(c.isdigit() for c in h + mi):
        return m.group(0)
    if any(not c.isdigit() for c in h + mi):
        if not run.on("T04"):
            return m.group(0)
        h = "".join(_TM_MAP.get(c, c) for c in h)
        mi = "".join(_TM_MAP.get(c, c) for c in mi)
    if not (h.isdigit() and mi.isdigit() and 0 <= int(h) <= 23 and int(mi) <= 59):
        return m.group(0)
    if sep != ":":
        if not run.on("T03"):
            return m.group(0)
        sep = ":"
    ap = a + mm
    if run.on("T02"):
        ap = ap.upper()
    if run.on("T01"):
        sp = " "
    return h + sep + mi + sp + ap


# ------------------------------------------------------------------ 2.0: word repairs, more times, more screen furniture
NEW_RULES = (
    ("A31", "Cyrillic letters that look like English ones (\u041d\u0435llo) become English letters"),
    ("A32", "Greek letters that look like English ones become English letters"),
    ("A33", "fancy bold and script letters become ordinary letters"),
    ("A34", "circled letters and digits become ordinary ones"),
    ("A35", "raised and lowered digits become ordinary digits"),
    ("A36", "keycap emoji digits become ordinary digits, so numbers typed that way are found"),
    ("A37", "one-character fractions become 1/2, 1/4, 3/4"),
    ("A38", "accents OCR puts on plain English words (wh\u00e0t) are removed; real accented words are kept"),
    ("A39", "stray strike-through and combining marks are removed"),
    ("A40", "emoji style marks left behind with no emoji are removed"),
    ("A41", "a doubled comma becomes one"),
    ("A42", "mixed dots and commas (.,.) become three dots"),
    ("A43", "two single quotes read for one double quote are put back"),
    ("A44", "placeholder characters for pictures OCR could not read are removed"),
    ("A45", "more invisible filler characters are removed"),
    ("A46", "joined emoji (a woman at a computer) stay one emoji"),
    ("W01", "rn read for m (tirne) is fixed"), ("W02", "m read for rn (retum) is fixed"), ("W03", "vv read for w (vvhat) is fixed"),
    ("W04", "cl read for d (goocl) is fixed"), ("W05", "d read for cl (dothes) is fixed"), ("W06", "1 read for l (he11o) is fixed"),
    ("W07", "1 read for i (th1s) is fixed"), ("W08", "| read for l (we|l) is fixed"), ("W09", "| read for i (th|s) is fixed"),
    ("W10", "! read for l or i inside a word (he!lo) is fixed"), ("W11", "5 read for s (thi5) is fixed"), ("W12", "3 read for e (f3el) is fixed"),
    ("W13", "4 read for a (th4t) is fixed"), ("W14", "6 read for b or G (a6out, 6ood) is fixed"), ("W15", "9 read for g (9ood) is fixed"),
    ("W16", "8 read for b (a8out) is fixed"), ("W17", "@ read for a (th@t) is fixed"), ("W18", "$ read for s (plea$e) is fixed"),
    ("W19", "the euro sign read for e is fixed"), ("W20", "li read for h (tliat) is fixed"), ("W21", "b and h mixed up (tbat) are fixed"),
    ("W22", "c read for e (likc) is fixed"), ("W23", "e read for c (eall) is fixed"), ("W24", "u read for n (aud) is fixed"),
    ("W25", "n read for u (yon) is fixed"), ("W26", "f read for t (jusf) is fixed"), ("W27", "t read for f (betore) is fixed"),
    ("W28", "a capital I inside a word or name (KeIsey) becomes l"), ("W29", "q read for g (niqht) is fixed"), ("W30", "v and y mixed up (verv) are fixed"),
    ("W31", "ni read for m (conie) is fixed"), ("W32", "a zero at the start of a word (0kay) becomes O"), ("W33", "a word split in two (beca use) is joined"),
    ("W34", "two words run together (howare) are split"), ("W35", "a final ! read as l (Thank youl) is put back"), ("W36", "a final ? read as 7 (How are you7) is put back"),
    ("W37", "the lost space after a comma is put back"), ("W38", "the lost space in at7pm is put back"), ("W39", "a space before an apostrophe (don 't) is removed"),
    ("W40", "a space after an apostrophe (don' t) is removed"), ("W41", "a comma, dot or star read for an apostrophe (can,t) is fixed"), ("W42", "1'm, |'m and !'m become I'm"),
    ("W43", "lm, lve and lll at the start of a thought become I'm, I've, I'll"), ("W44", "1 think, 1 have, 1 am become I think, I have, I am"), ("W45", "[ think and ] think become I think"),
    ("W46", "lo1, 1ol, Iol and Imao become lol and lmao"), ("W47", "smileys split by a space ( : ) ) are joined"), ("W48", "a word read letter by letter (H e y) is joined"),
    ("W49", "I'rn becomes I'm"), ("W50", "a lost space before I (whenI) is put back"),
    ("T18", "Messenger's all-capital time lines (SAT AT 5:15 PM) are marked as times"), ("T19", "a date with no year (Nov 3 at 5:15 PM) is marked as a time"),
    ("T20", "24-hour times (Today 19:06) are read"), ("T21", "day-first dates (7 Dec 2026) are read"), ("T22", "2026-12-07 style dates are read"),
    ("T23", "a misread weekday (5at) is fixed"), ("T24", "a misread month (0ct) is fixed"), ("T25", "P M becomes PM"), ("T26", "a lost colon (706 PM) is put back"),
    ("T27", "a comma, space or quote read for the colon (7,06 PM) is fixed"), ("T28", "a dot between the day and the time is accepted"),
    ("T29", "written-out ages in an inbox list (5 mins ago) are read"), ("T30", "a misread age in an inbox list (l5m) is fixed"),
    ("T31", "a misread Today or Yesterday is fixed"), ("T32", "time-first lines (5:15 PM, Nov 3) are read"),
    ("C36", "SMS, MMS and RCS labels are removed"), ("C37", "iPhone's 'sender is not in your contact list' notes are removed"), ("C39", "reply counts (2 Replies) are removed"),
    ("C40", "'Dana replied to you' labels are removed"), ("C41", "'unsent a message' is kept as a note"), ("C42", "'message is unavailable' is kept as a note"),
    ("C43", "Forwarded labels are removed"), ("C44", "pinned-message labels are removed"), ("C45", "the end-to-end encryption notice is removed"),
    ("C46", "the New Messages divider is removed"), ("C47", "'is typing' lines are removed"), ("C48", "theme, emoji and nickname notices are removed"),
    ("C49", "disappearing-message notices are removed"), ("C50", "more call lines (missed your call, video chat ended) are kept as [call] marks"),
    ("C51", "a length after a call or clip (5 min, 0:12) is attached to it"), ("C52", "'sent a photo' lines are kept as [attachment] marks"),
    ("C53", "Messenger waves are kept as a note, not taken for her words"), ("C54", "newer iPhone reaction lines are removed"), ("C55", "message-effect labels are removed"),
    ("C56", "edit-history labels are removed"), ("C57", "'has notifications silenced' is removed"), ("C58", "the back-to-app label at the top is removed"),
    ("C59", "Copied and Saved pop-ups are removed"), ("C60", "View photo and Play video buttons are removed"), ("C61", "GIF search labels are removed"),
    ("C62", "Messenger's profile card lines above the chat are removed"), ("C63", "the leftover half of 'You can now message and call' is removed"), ("C64", "'Seen by' lines are removed"),
    ("C65", "contact buttons are removed"), ("C66", "the long-press menu (Reply, Copy, Forward) is removed"), ("C67", "connection notices are removed"),
    ("C68", "emoji-keyboard labels are removed"), ("C69", "'Translated from' labels are removed"), ("C71", "location-sharing notices are kept as a note"),
    ("M26", "her name is read from iPhone's 'Maybe: Dana'"), ("M27", "her town is read from Messenger's 'Lives in' line"), ("M28", "her name is read from 'this is Dana from Facebook' when nothing else shows it"),
    ("M29", "a phone number in the header is taken as hers"), ("M30", "a misread 'is located in' line is still understood"), ("M31", "a misread state name is fixed"),
    ("M32", "a 'Dana, 44' header gives her name"), ("M33", "with --dating-only, screenshots that are not Facebook Dating are left out unread"),
    ("P08", "a number split up by emoji is found"), ("P09", "a number split up by stars, slashes or other marks is found"), ("P10", "a number sent in three separate lines is put together"),
    ("P11", "a 7-digit number is completed when the area code is in another message"),
    ("S10", "misspelled chat apps (watsapp, telegrm) are still flagged"), ("S11", "links that open Telegram are flagged"), ("S12", "shortened links are flagged"), ("S13", "asking for money is flagged"),
    ("S14", "asking for photos is flagged"), ("S15", "asking for ID or bank details is flagged"), ("S16", "'I already texted you' from a stranger is flagged"),
    ("S17", "anyone who gives an age under 18 is flagged, her number is dropped and no contact card is made"),
    ("S18", "payment card numbers are withheld"), ("S19", "Social Security style numbers are withheld"), ("S20", "'verify you are real' and safety-ID requests are flagged"), ("S21", "scripted wording (kindly, my dear) is flagged"),
    ("S22", "deployment and similar stories are flagged"), ("S23", "trading and investing talk is flagged"), ("S25", "requests to scan a QR code are flagged"), ("S26", "payment tags ($name) are flagged"),
)
for _i, _d in NEW_RULES:
    RULES[_i] = _d

_CYR = dict(zip(map(ord, "\u0410\u0412\u0415\u041a\u041c\u041d\u041e\u0420\u0421\u0422\u0425\u0423\u0406\u0408\u0405\u0430\u0435\u043e\u0440\u0441\u0443\u0445\u0456\u0458\u0455\u04bb\u0501\u051b\u051d"), "ABEKMHOPCTXYIJSaeopcyxijshdqw"))
_GRK = dict(zip(map(ord, "\u0391\u0392\u0395\u0396\u0397\u0399\u039a\u039c\u039d\u039f\u03a1\u03a4\u03a5\u03a7\u03b1\u03bf\u03bd\u03c1\u03c5\u03b9\u03ba\u03c4\u03c9"), "ABEZHIKMNOPTYXaovpuiktw"))
_RAISED = dict(zip(map(ord, "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089"), "01234567890123456789"))
_FRAC = {"\u00bd": "1/2", "\u00bc": "1/4", "\u00be": "3/4", "\u2153": "1/3", "\u2154": "2/3"}
_FILLER = dict.fromkeys([0x115f, 0x1160, 0x180e, 0x3164, 0xffa0, 0x2061, 0x2062, 0x2063, 0x2064, 0x2800], None)
_ACCENT = re.compile("[\u0300-\u036f\u0489]")


def _chars_early(text, run):
    """Before the older character rules, so nothing they remove is needed here."""
    if run.on("A36"):
        text = re.sub("([0-9])\ufe0f?\u20e3", r"\1", text)
    if run.on("X55") and "&" in text:
        text = re.sub(r"&(amp|quot|apos|lt|gt|nbsp|#39|#x27|#34);", lambda m: {"amp": "&", "quot": '"', "lt": "<", "gt": ">", "nbsp": " ", "#34": '"'}.get(m.group(1), "'"), text)
    if run.on("X52"):
        text = re.sub("(?m)(?<!\\S)[\u2039\u00ab] ?3(?=[ .!]*$)", "<3", text)
    if run.on("A46"):
        text = re.sub("(?<=[^\\x00-\u2000])\u200d(?=[^\\x00-\u2000])", "\ue0fd", text)
    return text


def _chars_late(text, run):
    on = run.on
    if on("A44"):
        text = re.sub("[\ufffc\ufffd\ue000-\ue0fc\ue0fe-\uf8ff]", "", text)
    text = text.replace("\ue0fd", "\u200d")
    if on("A45"):
        text = text.translate(_FILLER)
    if on("A40"):
        text = re.sub("(^|[\\x00-\u00a8\u00aa-\u00ad\u00af-\u2000])[\ufe0e\ufe0f]+", r"\1", text)
    if on("A33"):
        text = re.sub("[\U0001d400-\U0001d7ff]", lambda m: unicodedata.normalize("NFKC", m.group(0)), text)
    if on("A34"):
        text = re.sub("[\u2460-\u2473\u24b6-\u24e9]", lambda m: unicodedata.normalize("NFKC", m.group(0)), text)
    if on("A35"):
        text = re.sub("[%s]{3,}" % "".join(map(chr, _RAISED)), lambda m: m.group(0).translate(_RAISED), text)
    if on("A37"):
        text = re.sub("(\\d)?\\s?([%s])" % "".join(_FRAC), lambda m: (m.group(1) + " " if m.group(1) else "" if m.start() == 0 or not text[m.start()].isspace() else " ") + _FRAC[m.group(2)], text)
    if on("A39") and _ACCENT.search(text):
        text = _ACCENT.sub("", unicodedata.normalize("NFC", text))
    for rule, table in (("A31", _CYR), ("A32", _GRK)):
        if on(rule) and any(ord(c) in table for c in text):
            out = []
            for ln in text.split("\n"):
                english = len(re.findall("[A-Za-z]", ln)) >= 3                  # a line that is really Russian or Greek is left alone
                out.append(" ".join(t.translate(table) if english and all(ord(c) in table or ord(c) < 128 for c in t) else t for t in ln.split(" ")))
            text = "\n".join(out)
    if on("X54"):
        text = re.sub("(?<!\\S)\u00a1(?=[ ']['a-z])", "I", re.sub("(?<=[a-z])\u00a1|(?<![A-Za-z])\u00a1(?=[a-z])", "i", text))
    if on("A43"):
        text = re.sub(r"(?<![A-Za-z'])''(?=\w)|(?<=[\w.!?,])''(?![A-Za-z'])", '"', text)
    if on("A42"):
        text = re.sub(r"(?=,*\.)(?=\.*,)[.,]{3,}", "...", text)
    if on("A41"):
        text = re.sub(r",{2,}(?=\s|$)", ",", text)
    return text


_DIGITISH = {"W06": (("1", "l"),), "W07": (("1", "i"),), "W08": (("|", "l"),), "W09": (("|", "i"),), "W10": (("!", "l"), ("!", "i")), "W11": (("5", "s"),), "W12": (("3", "e"),),
             "W13": (("4", "a"),), "W14": (("6", "b"), ("6", "g")), "W15": (("9", "g"),), "W16": (("8", "b"),), "W17": (("@", "a"),), "W18": (("$", "s"),), "W19": (("\u20ac", "e"),), "W32": (("0", "o"),)}
_LETTERISH = {"W01": (("rn", "m"),), "W02": (("m", "rn"),), "W03": (("vv", "w"),), "W04": (("cl", "d"),), "W05": (("d", "cl"),), "W20": (("li", "h"),), "W21": (("b", "h"), ("h", "b")), "W22": (("c", "e"),),
              "W23": (("e", "c"),), "W24": (("u", "n"),), "W25": (("n", "u"),), "W26": (("f", "t"),), "W27": (("t", "f"),), "W29": (("q", "g"),), "W30": (("y", "v"), ("v", "y")), "W31": (("ni", "m"),)}
_RE_UNIT = re.compile(r"^\d+(?:am|pm|a|p|th|st|nd|rd|k|m|x|s|ft|lbs?|oz|in|cm|mm|mph|mins?|hrs?|h|d|w|yrs?|yo|gb?|mg|ml|g|ish|some|ever|day)$", re.I)
_RE_CORE = re.compile(r"^([(\"'\[]*)(.*?)([.,!?;:)\"'\]]*)$")
_I_VERBS = "think|am|have|was|will|love|like|hope|would|could|can|do|don't|did|just|know|mean|guess|want|need|feel|went|got|live|work|said|had|should|really|wish|miss|see|thought|used|never|always|also|enjoy|agree|appreciate"
_NAME = r"(?!(?:I|He|She|They|We|It|Who|My|Nobody|Someone|Somebody|Everyone|People|This|That|There|What|Your?|Mom|Mama|Momma|Dad|Daddy|Grandma|Grandpa|God|Work|School)\b)[A-Z][\w'\-]*(?: [A-Z][\w'\-]*){0,2}"


_NOT_STEM = r"\b([Dd]on|[Cc]an|[Ww]on|[Dd]idn|[Ii]sn|[Dd]oesn|[Ww]asn|[Aa]ren|[Cc]ouldn|[Ww]ouldn|[Ss]houldn|[Hh]aven|[Hh]asn|[Hh]adn|[Aa]in|[Ww]eren)"


def _forms(word, bad, good):
    """The word with one, then every, misread piece put right."""
    spots = [i for i in range(len(word)) if word.startswith(bad, i)]
    out = [word[:i] + good + word[i + len(bad):] for i in spots]
    if len(spots) > 1:
        out.append(word.replace(bad, good))
    return out


def _words_before(line, run):
    """Repairs that must happen before symbols and stray spaces are tidied."""
    on = run.on
    if on("W47"):
        line = re.sub(r"(?<!\S)([:;]) ([)(DP])(?!\S)", r"\1\2", line)
        line = re.sub(r"(?<!\S)< 3(?=$|[.!?])", "<3", line)
    if on("W45"):
        line = re.sub(r"(?:(?<=^)|(?<=[.!?,] ))[\[\]] (?=(?:%s)\b)" % _I_VERBS, "I ", line)
    if on("W44"):
        line = re.sub(r"(?:(?<=^)|(?<=[.!?,] )|(?<= and )|(?<= but )|(?<= so )|(?<= if )|(?<= when ))1 (?=(?:%s)\b(?! (?:on|from|of)\b) [a-z])" % _I_VERBS, "I ", line)
    if on("W42"):
        line = re.sub(r"(?<!\S)[1|!]'(m|ll|ve|d)\b", r"I'\1", line)
    if on("W49"):
        line = re.sub(r"\bI'rn\b", "I'm", line)
    if on("W43"):
        line = re.sub(r"(?:(?<=^)|(?<=[.!?,] )|(?<= and )|(?<= but )|(?<= so )|(?<= if )|(?<= when ))l(m|ve|ll) (?=[a-z])", r"I'\1 ", line)
    if on("W41"):
        line = re.sub(_NOT_STEM + r"[,.*\"]t\b(?!\.)", r"\1't", line)
        line = re.sub(r"(?<!\S)I[,.*\"](m|ve|ll)\b", r"I'\1", line)
    if on("W39"):
        line = re.sub(_NOT_STEM + r" 't\b", r"\1't", line)
        line = re.sub(r"\b(I|you|we|they|he|she|it|that|what|You|We|They|He|She|It|That|What) '(m|re|ll|ve|d|s)\b", r"\1'\2", line)
    if on("W40"):
        line = re.sub(_NOT_STEM + r"' t\b", r"\1't", line)
        line = re.sub(r"\b(I|you|we|they|he|she|it|that|what|You|We|They|He|She|It|That|What)' (m|re|ll|ve|d|s)\b", r"\1'\2", line)
    if on("W46"):
        line = re.sub(r"(?<!\S)(?=\S*[lI])(?![lL][oO][lL](?!\w))[l1I|][o0][l1I|](?![\w])", "lol", line)
        line = re.sub(r"(?<!\S)I(m[af]+o)(?!\w)", r"l\1", line)
    if on("W48"):
        line = re.sub(r"(?<!\S)(?:[A-Za-z] ){2,}[A-Za-z](?!\S)", lambda m: m.group(0).replace(" ", "") if m.group(0).replace(" ", "").lower() in _WORDS else m.group(0), line)
    return line


def _inner_i(tok):
    """KeIsey -> Kelsey, aII -> all; SayIt and McIntyre stay."""
    m = re.match(r"^(\W*[A-Z]?[a-z]+)(I+)([a-z]*)(\W*)$", tok)
    if not m or re.search(r"(?:^|\W)Ma?c$", m.group(1)):
        return tok
    front, back = re.sub(r"\W", "", m.group(1)).lower(), ("i" + m.group(3)).lower()
    if (front in _WORDS or front in _SHORT) and (back in _WORDS or back in _SHORT or not m.group(3)):
        return tok
    fixed = m.group(1) + "l" * len(m.group(2)) + m.group(3) + m.group(4)
    return fixed if m.group(3) or re.sub(r"\W", "", fixed).lower() in _WORDS else tok


def _words_after(line, run):
    on = run.on
    if re.match(r"^\S*(?:https?:|www\.)\S*$", line):
        return line
    if on("W38"):
        line = re.sub(r"(?<![\w/.,:&?=#@-])(at|around|by|till?|until|before|after)(\d{1,2}(?::\d{2})?\s?(?:am|pm)|(?:1[0-2]|[1-9])(?::\d{2})?)(?![\w:])", r"\1 \2", line, flags=re.I)
    if on("W37"):
        line = " ".join(t if re.search(r"[/@]|www\.|\d,\d", t) else re.sub(r"(?<=[a-z]),(?=[A-Za-z]{2,})|(?<=[a-z]{2}),(?=[IaAu]\b)", ", ", t) for t in line.split(" "))
    if on("W28"):
        line = " ".join(t if re.search(r"[/#@\d]|www\.", t) else _inner_i(t) for t in line.split(" "))
    if on("W50") and "/" not in line:
        line = re.sub(r"\b([a-z]{2,})I(?=$|[ ',.!?])", lambda m: m.group(1) + " I" if m.group(1) in _WORDS or m.group(1) in _SHORT else m.group(0), line)
    plain = [t for t in re.findall(r"[A-Za-z\u00c0-\u017f]+", line) if len(t) >= 2]
    english = sum(1 for t in plain if t.lower() in _WORDS or t.lower() in _SHORT) * 2 >= len(plain)
    fixed, first = [], True
    for t in line.split(" "):
        fixed.append(_repair_word(t, run, english, first))
        first = bool(re.search(r"[.!?]$", t))
    line = " ".join(fixed)
    toks = line.split(" ")
    if on("W33"):
        i = 0
        while i < len(toks) - 1:
            lead, core, tail = _RE_CORE.match(toks[i + 1]).groups()
            a, b = toks[i], core
            if not lead and a.isalpha() and b.isalpha() and b.islower() and a[1:] == a[1:].lower() and (a.lower() + b) in _HOT and (a.lower() in _FRAG and len(a) > 1 or b in _FRAG and len(b) > 1):
                toks[i:i + 2] = [a + b + tail]
            i += 1
    if on("W34"):
        for i, t in enumerate(toks):
            lead, core, tail = _RE_CORE.match(t).groups()
            if len(core) >= 5 and core.isalpha() and core.islower() and core not in _WORDS and core not in _REAL and core not in _GLUE_OK and core not in _HERS:
                cuts = [(core[:k], core[k:]) for k in range(2, len(core) - 1) if core[:k] in _GLUE and core[k:] in _GLUE]
                if len(cuts) == 1:
                    toks[i] = lead + cuts[0][0] + " " + cuts[0][1] + tail
    if on("W95"):
        for i, t in enumerate(toks):
            lead, core, tail = _RE_CORE.match(t).groups()
            if len(core) >= 8 and core.isalpha() and core.islower() and not _known(core) and core not in _GLUE_OK and core not in _HERS:
                cuts = [(core[:k], core[k:]) for k in range(4, len(core) - 3) if core[:k] in _WORDS and core[k:] in _WORDS and core[:k] not in _PREFIX and core[k:] not in _PREFIX]
                if len(cuts) == 1:
                    toks[i] = lead + cuts[0][0] + " " + cuts[0][1] + tail
    if on("W35") and len(toks) >= 2:
        m = re.match(r"^([a-z]{3,})[l1|]$", toks[-1])
        if m and m.group(1) in _WORDS and toks[-1] not in _WORDS and toks[-1] not in _REAL:
            toks[-1] = m.group(1) + "!"
    line = " ".join(toks)
    if on("W36") and re.match(r"^(?:how|what|where|who|when|why|which|are|do|does|did|is|can|could|would|will|have|you|u|and you|wanna|want)\b", line, re.I):
        line = re.sub(r"(?<=[a-z]{2})7$", "?", line)
    return line


_DAYS = ("sun", "mon", "tue", "wed", "thu", "fri", "sat", "sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "tues", "thur", "thurs")
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "january", "february", "march", "april", "june", "july", "august", "september", "october", "november", "december")


def _shape(s):
    s = s.lower().replace("rn", "m").replace("cl", "d").replace("ii", "n")
    return s.translate({ord(a): b for a, b in zip("051|!lv8", "osiiiiyb")}).replace("j", "i")


_SHAPE_DAY = {_shape(d): d for d in _DAYS}
_SHAPE_MON = {_shape(m): m for m in _MONTHS}
_SHAPE_REL = {_shape(d): d for d in ("today", "yesterday")}


def _time_norm(line, run):
    """A line that turns out to be nothing but a time is rewritten in the usual form; any other line comes back untouched."""
    on = run.on
    if len(line) > 44 or not re.search(r"[0-9]", line) or not re.search(r"[AaPp] ?\.?[Mm]\b|\d[:.]\d\d$|\d[:.]\d\d ?[A-Z]{2}$|\d{4}-\d\d-\d\d", line):
        return line
    s = line
    if on("T28"):
        s = re.sub(r" ?\u00b7 ?", " ", s)
    s = _time_mend(s, run)
    toks = s.split(" ")
    for i, t in enumerate(toks[:4]):
        core = t.rstrip(",.")
        end = t[len(core):].replace(".", "")
        if not core or core.isdigit() or re.match(r"^\d{1,2}[:.]\d\d", core) or re.match(r"^\d{4}-\d\d-\d\d$", core) or re.match(r"^\d+(?:am|pm)$", core, re.I) or not re.search("[A-Za-z]", core):
            continue
        low = core.lower()
        for table, rule in ((_SHAPE_DAY, "T23"), (_SHAPE_MON, "T24"), (_SHAPE_REL, "T31")):
            want = table.get(_shape(core))
            if want is None:
                continue
            if low == want:
                if core.isupper() and len(core) > 2 and on("T18") or core.islower() and on(rule):
                    toks[i] = want.capitalize() + end
            elif on(rule):
                toks[i] = want.capitalize() + end
            break
        else:
            if core == "AT" and on("T18"):
                toks[i] = "at" + end
    s = " ".join(toks)
    if on("T25"):
        s = re.sub(r"\b([AaPp]) [Mm]$", lambda m: m.group(1).upper() + "M", s)
    if on("T27"):
        s = re.sub(r"(?<![\d,])(\d{1,2})[,' ](\d{2}) ?([AaPp][Mm])$", r"\1:\2 \3", s)
    if on("T26"):
        s = re.sub(r"(?<![\d:.])(1[0-2]|[1-9])([0-5]\d) ?([AaPp][Mm])$", r"\1:\2 \3", s)
    if on("T20"):
        def half(m):
            h = int(m.group(1))
            return "%d:%s %s" % (h % 12 or 12, m.group(2), "PM" if h >= 12 else "AM")
        s = re.sub(r"(?<=[A-Za-z0-9,] )([01]?\d|2[0-3])[:.]([0-5]\d)$", half, s)
    if on("T22"):
        s = re.sub(r"^(\d{4})-(\d\d)-(\d\d)(?=[ ,T]|$)", lambda m: "%s %d, %s" % (_MONTHS[(0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12)[int(m.group(2)) - 1]].capitalize(), int(m.group(3)), m.group(1)) if 1 <= int(m.group(2)) <= 12 else m.group(0), s)
    if on("T21"):
        s = re.sub(r"^(\d{1,2}) (%s),? (\d{4}),?" % _MON, r"\2 \1, \3", s)
    if on("T32"):
        s = re.sub(r"^(%s),? ?-? ?(.*[A-Za-z].*)$" % _TIME, lambda m: m.group(2) + " " + m.group(1) if re.match(r"^(?:%s|%s \d{1,2}(?:, \d{4})?|Today|Yesterday)$" % (_DOW, _MON), m.group(2)) else m.group(0), s)
    s = re.sub(r" {2,}", " ", s).strip()
    s = _RE_TM.sub(lambda m: _fix_time(m, run), s)
    if on("T19") and _RE_T19.match(s):
        return s
    return s if any(on(r) and rx.match(s) for r, rx in (("T05", _RE_T05), ("T06", _RE_T06), ("T07", _RE_T07), ("T08", _RE_T08), ("T09", _RE_T09))) else line


_RE_T19 = re.compile(r"^%s \d{1,2},?(?: at)? %s$" % (_MON, _TIME))
_AGE_UNIT = {"m": "m", "h": "h", "d": "d", "w": "w"}


def _ages(line, run):
    if run.on("T29"):
        line = re.sub(r"(\u00b7 ?)(\d{1,2}) ?(m|h|d|w)(?:in(?:ute)?s?|rs?|ours?|ays?|ks?|eeks?)(?: ago)?$", r"\1\2\3", line)
    if run.on("T30"):
        line = re.sub(r"(\u00b7 ?)(?=[lI|O]*\d|\d[lI|O]*)([0-9lI|O]{2})([mhdw])$", lambda m: m.group(1) + m.group(2).translate({ord("l"): "1", ord("I"): "1", ord("|"): "1", ord("O"): "0"}) + m.group(3), line)
    return line


_K = lambda *w: frozenset(w)
_FURNITURE = (
    ("C36", re.compile(r"^(?:RCS|SMS|MMS)(?: Message)?$"), None, "service label"),
    ("C37", None, re.compile(r"^(?:thes|this)enderisnotinyourcontact|^ifyoudidnotexpectthismessagefrom|^(?:deleteand)?reportjunk$"), "unknown-sender note"),
    ("C39", re.compile(r"^\d+ Repl(?:y|ies)$"), None, "reply count"),
    ("C40", re.compile(r"^(?:%s|You) replied to (?:you|yourself|themself|themselves|herself|himself|%s)$" % (_NAME, _NAME)), None, "reply label"),
    ("C43", re.compile(r"^(?:Forwarded|(?:%s|You) forwarded a message)\.?$" % _NAME), None, "forwarded label"),
    ("C44", re.compile(r"^(?:%s|You) pinned a message\.?$|^Pinned [Mm]essages?$" % _NAME), None, "pinned label"),
    ("C45", None, re.compile(r"^(?:messagesandcallsare|newmessagesandcallsare|chatsandcallsare|onlypeopleinthischat).*(?:endtoendencr|canread|listento)|^messagesandcallsaresecuredwith|^learnmore$"), "encryption notice"),
    ("C46", re.compile(r"^(?:\d+ )?(?:New|Unread) Messages?$"), None, "new-message divider"),
    ("C47", re.compile(r"^(?:(?:%s) is )?[Tt]yping ?(?:\.{2,3})?$" % _NAME), None, "typing note"),
    ("C48", re.compile(r"^(?:%s|You) (?:(?:changed|set|cleared) (?:the|your|his|her|their|%s's) (?:own )?(?:chat )?(?:theme|quick reaction|emoji|nickname|group photo|chat photo)\b.*|named the group\b.*)$" % (_NAME, _NAME)), None, "chat-setting note"),
    ("C49", re.compile(r"^(?:%s|You) (?:turned (?:on|off)|set) (?:disappearing messages|vanish mode)\b.*$|^Disappearing messages (?:are )?(?:on|off)\b.*$" % _NAME), None, "disappearing-message note"),
    ("C54", re.compile(r"^(?:(?:%s|You) )?[Rr]eacted \S{1,8} to (?:\"|your |a |an ).*$|^Removed (?:a|an) .{2,20} from (?:\"|a |an ).*$" % _NAME), None, "reaction"),
    ("C55", re.compile(r"^Sent with (?:Slam|Loud|Gentle|Invisible Ink|Echo|Spotlight|Balloons|Confetti|Love|Lasers|Fireworks|Celebration|Heart)(?: Effect)?$|^Replay$"), None, "message effect"),
    ("C56", re.compile(r"^(?:Hide|Show) Edits$|^Edited to \".*$"), None, "edited label"),
    ("C57", re.compile(r"^(?:%s) has notifications silenced$|^Notify Anyway$" % _NAME), None, "focus note"),
    ("C59", None, _K("messagecopied", "copied", "copiedtoclipboard", "linkcopied", "savedtophotos", "savedtocameraroll", "screenshotsaved", "photosaved"), "pop-up"),
    ("C60", re.compile(r"^(?:View|Open|Play) (?:[Pp]hoto|[Vv]ideo|[Ii]mage|[Rr]eel|[Pp]ost|[Ss]tory)s?$"), None, "button"),
    ("C61", None, _K("searchgifs", "searchgiphy", "giphy", "poweredbygiphy", "tenor", "viatenor", "searchtenor", "searchstickers", "searchgifsandstickers"), "gif search"),
    ("C63", None, re.compile(r"^(?:and)?(?:see)?infolikeactivestatus|^activestatusandwhenyou"), "system note"),
    ("C64", re.compile(r"^(?:Seen|Read|Opened) by (?:%s|everyone)(?:, .*| and .*)?$" % _NAME), None, "receipt"),
    ("C65", None, _K("addtocontacts", "createnewcontact", "addtoexistingcontact", "sharecontact", "blockcontact", "blockcaller", "unblockcaller", "unblockcontact"), "contact button"),
    ("C67", None, _K("waitingfornetwork", "connecting", "nointernetconnection", "loading", "couldntsend", "couldntsendtaptoretry", "notsenttaptoretry", "sendingfailed", "updating", "messagefailedtosend"), "connection note"),
    ("C68", None, _K("frequentlyused", "searchemoji", "smileyspeople", "animalsnature", "fooddrink", "recentlyused", "suggestedstickers"), "emoji keyboard"),
    ("C69", re.compile(r"^Translated from [A-Z][a-z]+$|^(?:Show original|View translation|Hide translation)$"), None, "translate label"),
)
_NOTES = (
    ("C41", re.compile(r"^(?:%s|You) (?:unsent|deleted) a message\.?$" % _NAME)),
    ("C42", re.compile(r"^(?:This message is (?:unavailable|no longer available)|Message unavailable|This message was (?:deleted|removed))\.?$")),
    ("C53", re.compile(r"^(?:%s) waved (?:at|to) you ?!?$|^You waved (?:at|to) (?:%s) ?!?$" % (_NAME, _NAME))),
    ("C71", re.compile(r"^(?:%s|You) (?:started|stopped) sharing (?:live |their |your )?location(?: with (?:you|%s))?\.?$" % (_NAME, _NAME))),
)
_RE_C50 = re.compile(r"^(?:(?:%s) missed your (?:video |audio )?(?:call|chat)|You missed an? (?:video |audio )?(?:call|chat) from (?:%s)|(?:The )?(?:[Vv]ideo|[Aa]udio) (?:chat|call) ended|(?:%s) called you|You called (?:%s)|(?:%s|You) started an? (?:audio|video) (?:call|chat)|Missed (?:audio |video |voice )?call at %s)\.?$" % (_NAME, _NAME, _NAME, _NAME, _NAME, _TIME))
_RE_C51 = re.compile(r"^(?:\d{1,2}:\d{2}|\d{1,3} ?(?:secs?|seconds?|mins?|minutes?|hrs?|hours?)(?:,? \d{1,2} ?(?:secs?|seconds?|mins?|minutes?))?)$")
_RE_C52 = re.compile(r"^(?:%s|You) sent (?:a|an|\d{1,2}) (?:photo|video|voice message|audio message|voice clip|attachment|sticker|GIF|link|file|location|reel)s?\.?$" % _NAME)
_RE_C62 = re.compile(r"^You're (?:not )?friends on Facebook$|^\d+ mutual friends?\b.*$|^(?:Works|Worked|Studies|Studied|Went) (?:at|to) [A-Z].*$|^Lives in [A-Z][\w .'\-]+(?:, [A-Z][a-z]+(?: [A-Z][a-z]+)?)?$|^From [A-Z][\w .'\-]+, [A-Z][a-z]+(?: [A-Z][a-z]+)?$")
_MENU = {"reply", "copy", "forward", "unsend", "remove", "more", "react", "pin", "translate", "delete", "selecttext", "bump", "report"}


def _furniture(line, run, prev, top, inbox):
    """The 2.0 screen-furniture rules. Same answers as _chrome."""
    on = run.on
    k = _key(line)
    for rule, rx, keys, why in _FURNITURE:
        if on(rule) and (rx is not None and rx.match(line) or keys is not None and (k in keys if isinstance(keys, frozenset) else keys.match(k))):
            return why
    if on("C36") and top and re.match(r"^(?:text|i)message(?:sms|mms|rcs)?$", k):          # the header of an iPhone chat, not its typing box
        return "service label"
    if on("C53") and not inbox and (k == "waveback" or re.match(r"^sayhito.{2,30}withawave$", k)):
        return "wave button"
    more = _furniture_3(line, run, top, inbox)
    if more:
        return more
    if not inbox:
        for rule, rx in _NOTES:
            if on(rule) and rx.match(line):
                return ("note", line)
        if on("C50") and _RE_C50.match(line):
            return ("call", line)
        if on("C52") and _RE_C52.match(line):
            return ("attach", line)
    if on("C62") and top and _RE_C62.match(line):
        return "profile card"
    return None


_STATES = ("Alabama Alaska Arizona Arkansas California Colorado Connecticut Delaware Florida Georgia Hawaii Idaho Illinois Indiana Iowa Kansas Kentucky Louisiana Maine Maryland Massachusetts Michigan Minnesota Mississippi "
           "Missouri Montana Nebraska Nevada Ohio Oklahoma Oregon Pennsylvania Tennessee Texas Utah Vermont Virginia Washington Wisconsin Wyoming").split() + ["New Hampshire", "New Jersey", "New Mexico", "New York", "North Carolina",
           "North Dakota", "Rhode Island", "South Carolina", "South Dakota", "West Virginia"]
_RE_LOC_LOOSE = re.compile(r"^(.{1,40}?) ?[iIl1|]s ?[Il1|i]ocated ?[iIl1|]n (.+?)\.?$")


def _fix_state(place):
    head, comma, st = place.rpartition(",")
    st = st.strip()
    if not st or st in _STATES or len(st) < 4:
        return place
    near = difflib.get_close_matches(st, _STATES, 1, 0.8)
    return (head + comma + " " + near[0]).strip() if near else place


_RE_AGE = re.compile(r"\b(?:i'?m|i am|im|i just turned|i'll be|i turn)\s+(?:only\s+|just\s+)?(1[0-7])(?=\s*(?:$|[.!,?)]|btw|yo\b|y/o|yrs?\b|years? old|and (?:in|still)|but|lol|f\b|female|so\b|turning|in (?:high|\w+ grade)))(?!\s*(?:years? (?:in|into|sober|clean|divorced|married)))", re.I)
_RE_MONEY_ASK = re.compile(r"\b(?:send|loan|lend|give|wire|spot|borrow|help)\b[^.!?\n]{0,30}(?:\$\s?\d+|\bmoney\b|\bcash\b(?!\s?app)|\b\d+ (?:dollars|bucks)\b|\bmy (?:rent|bills?|phone bill|light bill)\b)", re.I)
_RE_PHOTO_ASK = re.compile(r"(?<!\bi'll )(?<!\bi will )(?<!\bi can )(?<!\blet me )(?<!\bdidn't )\b(?:send|show)\s+(?:me|us)\b[^.!?\n]{0,20}\b(?:pics?|photos?|pictures?|selfies?|nudes?)\b", re.I)
_RE_ID_ASK = re.compile(r"\b(?:ssn|social security (?:number|#|card)|bank (?:account|details|info|login)|routing number|account number|(?:credit|debit) card (?:number|info|details)|mother'?s maiden|online banking)\b", re.I)
_RE_ALREADY = re.compile(r"\bI(?:'ve| have)? already (?:text(?:ed)?|messaged) (?:you|your|u|ur)\b|\bI (?:just )?texted (?:your|ur) (?:phone|number|cell)\b|\bI (?:just )?(?:texted|messaged) you on (?:telegram|whats ?app|signal|zangi|google chat|hangouts)\b", re.I)
_RE_VERIFY = re.compile(r"\bverify (?:that )?(?:you(?:'re| are)|u are|your (?:identity|age|account)|yourself)|\bsafety (?:id|pass|badge)\b|\bhook ?up id\b|\bdat(?:e|ing) (?:id|pass)\b|\bbackground check badge\b|\bverification (?:link|site|website|badge)\b", re.I)
_RE_SCRIPT = re.compile(r"\bkindly\b|\bmy dear\b|\bhello dear\b|\bdearest\b|\bgod[- ]fearing\b|\bapple of my eye\b", re.I)
_RE_STORY = re.compile(r"\bdeployed (?:in|to|at)\b|\bpeace ?keeping\b|\bon a (?:un|united nations) mission\b|\b(?:orthopedic|military) surgeon\b|\bstuck (?:at|in) customs\b|\bgold bars?\b", re.I)
_RE_TRADE = re.compile(r"\b(?:teach|show|help) (?:you|u) (?:how )?(?:to )?(?:trade|invest|earn|make (?:extra )?money)\b|\bforex\b|\bday ?trading\b|\btrading signals?\b|\bbinary options\b|\bpassive income\b|\bfinancial freedom\b", re.I)
_RE_QR = re.compile(r"\bscan (?:this|my|that) (?:qr ?)?code\b|\bmy qr ?code\b", re.I)
_RE_TAG = re.compile(r"(?<![\w$])\$[a-z][a-z0-9_-]{3,20}\b", re.I)
_RE_SHORTENER = re.compile(r"\b(?:bit\.ly|tinyurl\.com|t\.co|goo\.gl|is\.gd|cutt\.ly|rb\.gy|ow\.ly|shorturl\.at|rebrand\.ly|linktr\.ee)/\w", re.I)
_RE_TME = re.compile(r"\b(?:t\.me|telegram\.me|telegram\.dog)/\w", re.I)
_RE_BADAPP = re.compile(r"\b(whats ?-?ap|wats ?-?app?|watsap?p?|whatsaap+|wass?ap+|whatapp|what'?s[ -]app)\b|\b(telegr[em]m?|telegrame|tele gram|telagram|tellegram)\b", re.I)
_RE_NOAPP = re.compile(r"\b(?:don'?t|do not|not|never|no|without|instead of)\b[^.!?\n]{0,20}$", re.I)
_RE_CARD = re.compile(r"(?<![\w\-/=+])(?:(?:4\d{3}|5[1-5]\d\d|2[2-7]\d\d|6011|65\d\d)(?:[ \-]?\d{4}){3}|3[47]\d\d[ \-]?\d{6}[ \-]?\d{5})(?![\w\-/])")
_RE_SSN = re.compile(r"(?<![\d\-])\d{3}-\d{2}-\d{4}(?![\d\-])")
UNDER_18 = "SAYS SHE IS UNDER 18. DO NOT REPLY"
TWINS = "two numbers differ by one digit: check the picture"
FLAGS_2 = (("S12", _RE_SHORTENER, "has a shortened link"), ("S13", _RE_MONEY_ASK, "asks for money"), ("S14", _RE_PHOTO_ASK, "asks for photos"), ("S15", _RE_ID_ASK, "asks for personal or bank details"), ("S16", _RE_ALREADY, "says she already texted you"),
           ("S20", _RE_VERIFY, "asks you to verify yourself on a site"), ("S21", _RE_SCRIPT, "scripted wording"), ("S22", _RE_STORY, "romance-scam wording"), ("S23", _RE_TRADE, "talks about trading or investing"), ("S25", _RE_QR, "asks you to scan a code"),
           ("S26", _RE_TAG, "gives a payment tag"))
RISKY = ("asks to move to", "gift cards", "scam", "asks for a code", "asks for money", "personal or bank", "verify yourself", "trading", "scan a code", "payment tag", "UNDER 18")


def _flags_2(messages, run, add):
    for msg in messages:
        if run.on("S17") and _RE_AGE.search(msg):
            add(UNDER_18)
        for rule, rx, words in FLAGS_2:
            if run.on(rule) and rx.search(msg):
                add(words)
        if run.on("S11") and _RE_TME.search(msg):
            add("asks to move to Telegram")
        if run.on("S10"):
            m = _RE_BADAPP.search(msg)
            if m and not _RE_NOAPP.search(msg[:m.start()]):
                add("asks to move to " + ("WhatsApp" if m.group(1) else "Telegram"))


def _luhn(d):
    s = 0
    for i, c in enumerate(reversed(d)):
        n = int(c) * (1 + i % 2)
        s += n - 9 if n > 9 else n
    return s % 10 == 0


def _withhold(t, run):
    if run.on("S18"):
        t = _RE_CARD.sub(lambda m: "[card number withheld]" if _luhn(re.sub(r"\D", "", m.group(0))) else m.group(0), t)
    if run.on("S19"):
        t = _RE_SSN.sub("[ID number withheld]", t)
    return t


_RE_BROKEN_NUM = re.compile(r"(?<![\w.])\(?(\d{3})\)?([^\w\s().\-]{1,4})(\d{3})([^\w\s().\-]{1,4})(\d{4})(?!\w)")


def _mend_numbers(items, run):
    """Numbers broken up on purpose: with emoji or stars between the parts, or sent as three short messages."""
    def join(m):
        plain = all(ord(c) < 128 for c in m.group(2) + m.group(4))
        if not run.on("P09" if plain else "P08") or not _fp._nanp(m.group(1) + m.group(3) + m.group(5)):
            return m.group(0)
        return "%s-%s-%s" % (m.group(1), m.group(3), m.group(5))
    items = [(k, _RE_BROKEN_NUM.sub(join, _odd_numbers(t, run)) if k == "msg" and _fp is not None else t) for k, t in items]
    if run.on("P10") and _fp is not None:
        i = 0
        while i < len(items) - 2:
            (k1, a), (k2, b), (k3, c) = items[i:i + 3]
            m = re.search(r"(?:^|[^\d\-])(\d{3})$", a) if (k1, k2, k3) == ("msg",) * 3 else None
            if m and re.match(r"^\d{3}$", b) and re.match(r"^\d{4}\b", c) and _fp._nanp(m.group(1) + b + c[:4]):
                items[i:i + 3] = [("msg", a + "-" + b + "-" + c)]
            i += 1
    return items


DATING_MARKS = (("islocatedin", "writeamessage"), ("wonderinghowtostarttheconversation",), ("chathereuntilyou",))


_RE_DATED = re.compile(r"(?m)^\s*%s \d{1,2}, \d{4} at \d{1,2}:\d\d\s?[AP]M\s*$" % _MON)


def is_dating(text, off=()):
    """True only when the text itself shows a Facebook Dating screen."""
    k = _key(text)
    if any(all(p in k for p in marks) for marks in DATING_MARKS):
        return True
    if "M41" not in off and "writeamessage" in k and _RE_DATED.search(text.replace("\\", "")):
        return True
    lines = [_key(ln) for ln in text.split("\n") if ln.strip()]
    return "matches" in lines[:14] and clean(text)["kind"] == "inbox"


# ------------------------------------------------------------------ 2.1: more misreadings, misread screen labels, sides from OCR Plus
NEW_RULES_21 = (
    ("W51", "a capital I read for l at the start of a word (Ieft) is fixed"), ("W52", "ri read for n (riever) is fixed"), ("W53", "nn read for m (sonne) is fixed"), ("W54", "in read for m (tiine) is fixed"),
    ("W55", "m read for in (thmk) is fixed"), ("W56", "m read for nn (fumy) is fixed"), ("W57", "h read for li (beheve) is fixed"), ("W58", "a capital U read for ll (wiU) is fixed"),
    ("W59", "lc read for k (thanlcs) is fixed"), ("W60", "iv read for w (knoiv) is fixed"), ("W61", "e read for o (semething) is fixed"), ("W62", "o read for e (evor) is fixed"),
    ("W63", "a read for o (gaod) is fixed"), ("W64", "o read for a (whot) is fixed"), ("W65", "l read for t (whal) is fixed"), ("W66", "t read for l (tove) is fixed"), ("W67", "i read for l (reaiiy) is fixed"),
    ("W68", "l read for i (thls) is fixed"), ("W69", "j read for i (thjs) is fixed"), ("W70", "i read for j (iust) is fixed"), ("W71", "r read for t (rhat) is fixed"), ("W72", "g read for y (todag) is fixed"),
    ("W73", "y read for g (goiny) is fixed"), ("W74", "c read for o (cnly) is fixed"), ("W75", "o read for c (oalling) is fixed"), ("W76", "s read for a (wss) is fixed"), ("W77", "a read for s (thia) is fixed"),
    ("W78", "2 read for z (cra2y) is fixed"), ("W79", "7 read for t (wha7) is fixed"), ("W80", "Iam and lam become I am"), ("W81", "the cent sign read for c is fixed"), ("W82", "the pound sign read for e is fixed"),
    ("W83", "the section sign read for s is fixed"), ("W84", "the copyright sign read for o is fixed"), ("W85", "the degree sign read for o is fixed"), ("W86", "+ read for t (wha+) is fixed"),
    ("W87", "the yen sign read for y is fixed"), ("W88", "a German sharp s read for b is fixed"), ("W89", "an i with no dot is fixed"), ("W90", "a hooked f is fixed"), ("W91", "an o with a slash is fixed"),
    ("W92", "a crossed d is fixed"), ("W93", "two different misreadings in one word (somcthlng) are fixed"), ("W94", "a misread first word of a sentence (Thls) is fixed"), ("W95", "two longer words run together (birthdayparty) are split"),
    ("W96", "! read for I (Then! went) is fixed"), ("W97", "a lost space before a (I ama fan) is put back"), ("W98", "a lost space after I (Ihave) is put back"),
    ("A47", "$ 50 becomes $50"), ("A48", "100 % becomes 100%"), ("A49", "1 ,200 becomes 1,200"), ("A50", "3 . 5 becomes 3.5"), ("A51", "1 st becomes 1st"), ("A52", "5 ' 4 becomes 5'4"), ("A53", "spaces just inside brackets are removed"),
    ("A54", "spaces just inside quotes are removed"), ("A55", "# 1 becomes #1"), ("A56", "a second ! read as l is fixed"), ("A57", "?! read as ?l is fixed"), ("A58", "1 / 2 becomes 1/2"), ("A59", "Mary 's becomes Mary's"),
    ("A60", "an email address split at the @ is joined"), ("A61", "a web address split before com is joined"), ("A62", "a comma and full stop together become a full stop"),
    ("T33", "spaces around the colon in a time are removed"), ("T34", "FM, PN and RM read for PM are fixed"), ("T35", "a lost space in a date (Dec7) is put back"), ("T36", "letters read for digits in a date (Dec l7, 2O26) are fixed"),
    ("T37", "a misread weekday in an inbox list is fixed"), ("T38", "al and a1 read for at in a time line are fixed"), ("T41", "a doubled colon in a time is fixed"),
    ("J11", "a misread 'You:' (Vou:) in an inbox list still counts as yours"),
    ("C72", "a misread Your Turn badge is still recognised"), ("C73", "a misread Matches title is still recognised"), ("C74", "a misread typing box is still removed"), ("C75", "a misread Delivered is still removed"),
    ("C76", "a misread safety banner is still removed"), ("C77", "a misread starter hint is still removed"), ("C78", "a misread 'You matched with' note is still removed"),
    ("M34", "a misread first name (Jennlfer) is fixed"), ("M35", "a misread 'Chat' in place of a name is still counted"), ("M36", "a line OCR read twice, once badly, is kept once"), ("M37", "a line OCR read twice, once cut short, is kept once"),
    ("M38", "with OCR Plus's result, each line says who sent it, in screen order, in the better wording"), ("M39", "with OCR Plus's result, rows that only say Chat get the name OCR Plus matched by photo"),
    ("M40", "with --dating-only, the accepted screenshots are listed with their Drive ids"), ("M41", "a chat scrolled past its header is known as Facebook Dating by its typing box and date lines"),
    ("M42", "text from the iPhone's own reader is known as a whole screen by its clock and its back arrow or typing box, so the battery number goes and her name is read"),
    ("M43", "a Matches list whose row ages (2d, Yesterday) were read on lines of their own is still read as a list"),
    ("P12", "'triple five' and 'double two' in a number are read"), ("P13", "'dot' and 'dash' spelled out in a number are read"),
    ("S27", "letters typed in disguise (fancy or look-alike) are flagged"), ("S28", "adult and webcam pitches are flagged"), ("S29", "grant, lottery and prize pitches are flagged"), ("S30", "asking for your number with a country code is flagged"),
    ("S31", "orphan and charity appeals are flagged"), ("S32", "a number from abroad is flagged with its country"), ("S33", "a script with its blanks left in ([Your number]) is flagged"), ("S35", "a bulk opener (Hello handsome how are you) is flagged"),
    ("S36", "links to throwaway or prize sites are flagged"), ("S37", "asking for your address is flagged"), ("S38", "next-of-kin and unclaimed-money stories are flagged"),
)
for _i, _d in NEW_RULES_21:
    RULES[_i] = _d

_LETTERISH.update({"W52": (("ri", "n"),), "W53": (("nn", "m"),), "W54": (("in", "m"),), "W55": (("m", "in"),), "W56": (("m", "nn"),), "W57": (("h", "li"),), "W59": (("lc", "k"),), "W60": (("iv", "w"),), "W67": (("i", "l"),), "W68": (("l", "i"),), "W70": (("i", "j"),)})
_LESS_LIKELY = {"W61": (("e", "o"),), "W62": (("o", "e"),), "W63": (("a", "o"),), "W64": (("o", "a"),), "W65": (("l", "t"),), "W66": (("t", "l"),), "W69": (("j", "i"),), "W71": (("r", "t"),), "W72": (("g", "y"),), "W73": (("y", "g"),), "W74": (("c", "o"),),
                "W75": (("o", "c"),), "W76": (("s", "a"),), "W77": (("a", "s"),)}
_DIGITISH.update({"W78": (("2", "z"),), "W79": (("7", "t"),), "W81": (("\u00a2", "c"),), "W82": (("\u00a3", "e"),), "W83": (("\u00a7", "s"),), "W84": (("\u00a9", "o"),), "W85": (("\u00b0", "o"),), "W86": (("+", "t"),), "W87": (("\u00a5", "y"),),
                  "W88": (("\u00df", "b"),), "W89": (("\u0131", "i"),), "W90": (("\u0192", "f"), ("\u017f", "s")), "W91": (("\u00f8", "o"),), "W92": (("\u00f0", "d"), ("\u0111", "d"))})
_ODD = "|!@$\u20ac\u00a2\u00a3\u00a7\u00a9\u00b0+\u00a5\u00df\u0131\u0192\u017f\u00f8\u00f0\u0111"
_OPENERS = frozenset("the hey hello thanks thank yes yeah good great how what where when why who are you your this that it's have been just love nice cool okay sure sorry maybe but and not can will would could did does".split())
_PREFIX = frozenset("over under counter super inter hyper self semi anti non pre post out sub trans multi micro mini mega back down ship ness less able ment like wise ward wards some times town ville land".split())
_RE_ODD_WORD = re.compile("^[A-Za-z0-9%s]+$" % re.escape(_ODD))


def _found(low, table, run):
    out = set()
    for rule, pairs in table.items():
        if run.on(rule):
            for bad, good in pairs:
                if bad in low:
                    if rule == "W32":
                        forms = [good + low[1:]] if low[0] == "0" else []
                    else:
                        forms = _forms(low, bad, good)
                    out.update(f for f in forms if f in _WORDS)
    return out


def _found_twice(low, run, table):
    """Two different misreadings in one word. Only for longer words, and only if exactly one common word fits."""
    first = set()
    for rule, pairs in table.items():
        if run.on(rule) and rule != "W32":
            for bad, good in pairs:
                if bad in low:
                    first.update(_forms(low, bad, good))
    out = set()
    for f in first:
        if len(f) >= 5:
            out |= _found(f, _LETTERISH if f.isalpha() else _DIGITISH, run)
    return out


def _repair_word(tok, run, english=True, first=False):
    lead, core, tail = _RE_CORE.match(tok).groups()
    if len(core) < 3 or len(core) > 20 or core[0] in "$@#" or re.search(r"[/\\_=]|\.\w|\w@\w+\.", core) or _RE_UNIT.match(core):
        return tok
    low = core.lower()
    if low in _WORDS:
        return tok
    alpha = core.isalpha() and all(ord(c) < 128 for c in core)
    if re.search("[\u00c0-\u00de\u00e0-\u00ef\u00f1-\u00f6\u00f9-\u0110\u0112-\u0130\u0132-\u017e]", core):
        if run.on("A38") and english:
            plain = _ACCENT.sub("", unicodedata.normalize("NFD", core))
            if plain.isalpha() and plain in _WORDS and core not in _ACCENTED:
                return lead + plain + tail
        return tok
    if alpha:
        if low in _REAL or low in _HERS or low in _REAL_23 or tail.startswith((".." , "'")):   # cut off, a possessive, or how she types: do not guess
            return tok
        if run.on("X42") and re.match(r"^O[a-z]{2,}$", core) and "d" + core[1:] in _WORDS:
            return lead + "D" + core[1:] + tail
        if run.on("W51") and core[0] == "I" and core[1:].islower() and "l" + core[1:] in _WORDS:
            return lead + "l" + core[1:] + tail
        if run.on("W58") and re.match(r"^[A-Z]?[a-z]+U[a-z]*$", core) and core.replace("U", "ll").lower() in _WORDS:
            return lead + core.replace("U", "ll") + tail
        if not (core.islower() or first and run.on("W94") and core[1:].islower()):
            return tok
        found = _found(low, _LETTERISH, run)
        if not core.islower():                                          # a capitalised first word may be a name: only everyday words
            found = set(f for f in found if (f in _HOT or f in _OPENERS) and f.capitalize() not in _NAMES)
        found = found or core.islower() and (_found(low, _LESS_LIKELY, run) or _found_more(low, run)) or found
        if not found and core.islower() and len(low) >= 6 and run.on("W93"):
            found = _found_twice(low, run, _LETTERISH)
    elif _RE_ODD_WORD.match(core) and re.search("[A-Za-z]", core):
        if not english and re.search("[\u00c0-\u017f]", core):
            return tok
        found = _found(low, _DIGITISH, run)
        if not found and len(low) >= 6 and run.on("W93") and sum(c.isalpha() for c in core) >= 4:
            found = _found_twice(low, run, _DIGITISH)
    else:
        return tok
    if len(found) > 1 and run.on("X18"):                   # two words fit: the everyday one, if there is just one
        found = set(f for f in found if f in _HOT) or found
    if len(found) != 1:                                    # nothing fits, or it could be two words: leave it alone
        return tok
    new = found.pop()
    if core[:1].isupper() or core[:1] in "068" and not (core[0] == "6" and new[0] == "b"):
        new = new[0].upper() + new[1:]
    return lead + new + tail


_GLUED_I = "have|think|was|will|love|like|hope|would|could|can|don't|did|didn't|can't|just|know|mean|guess|want|need|feel|went|got|live|work|said|had|should|really|wish|miss|saw|thought|used|never|always|also|enjoy|agree|appreciate"


def _spacing(line, run):
    """Small gaps OCR opens up or closes."""
    on = run.on
    if on("W96"):
        line = re.sub(r"\b([Tt]hen|[Bb]ut|[Aa]nd|[Ss]o|[Ii]f|[Ww]hen|[Bb]ecause|[Tt]hat|[Ww]hat)! (?=(?:went|am|was|have|had|think|will|got|just|love|need|want|said|did|saw|like|feel|hope|know|can|could|would)\b)", r"\1 I ", line)
    if on("W97"):
        line = re.sub(r"\bI (am|was|had|have|got|need|want|saw|took|made|like|love)a (?=[a-z])", r"I \1 a ", line)
    if on("W98"):
        line = re.sub(r"(?<!\S)[Il](%s)(?![\w'])" % _GLUED_I, r"I \1", line)
    if on("W80"):
        line = re.sub(r"(?<!\S)Iam(?= [a-z])", "I am", line)
        line = re.sub(r"(^|[.!?,] |\b(?:and|but|so|because|if|when|think|know|where|what|how|who|yes|yeah|no|sure|like|than) )lam(?= [a-z])", r"\1I am", line)      # not "the lam was good"
    if on("A47"):
        line = re.sub(r"(?<!\S)\$ (?=\d)", "$", line)
    if on("A48"):
        line = re.sub(r"(?<=\d) %(?!\w)", "%", line)
    if on("A49"):
        line = re.sub(r"(?<![\d,.])(\d{1,3}) ,(\d{3})(?!\d)", r"\1,\2", line)
    if on("A50"):
        line = re.sub(r"(?<![\d.])(\d{1,3}) \. (\d{1,2})(?![\d.])", r"\1.\2", line)
    if on("A51"):
        line = re.sub(r"\b(\d?1 st|\d?2 nd|\d?3 rd|\d{1,2} th)\b", lambda m: m.group(1).replace(" ", ""), line)
    if on("A52"):
        line = re.sub(r"\b([4-7]) ' (\d|1[01])\b", r"\1'\2", line)
    if on("A53"):
        line = re.sub(r"(?<!\S)\( (\w[^()]*?) \)", r"(\1)", line)
    if on("A54"):
        line = re.sub(r'(?<!\S)" ([^"]*?\S) "(?!\w)', r'"\1"', line)
    if on("A55"):
        line = re.sub(r"(?<!\S)# (?=\d)", "#", line)
    if on("A56"):
        line = re.sub(r"(?<=[a-z])(!+)[l1|]$", r"\1!", line)
    if on("A57"):
        line = re.sub(r"(?<=[a-z])\?[l1|]$", "?!", line)
    if on("A58"):
        line = re.sub(r"(?<![\d/] )(?<![\d/])(\d) / (\d)(?![\d/])(?! /)", r"\1/\2", line)
    if on("A59"):
        line = re.sub(r"\b([A-Z][a-z]+) 's\b", r"\1's", line)
    if on("A60"):
        line = re.sub(r"(?<![\w.+-])([\w.+-]{2,}) ?@ ?([A-Za-z0-9-]+\.(?:com|net|org|edu|gov|us))\b", r"\1@\2", line)
    if on("A61"):
        line = re.sub(r"(?<![\w-])([a-z0-9-]{4,})\. (com|net|org)\b", r"\1.\2", line)
    if on("A62"):
        line = re.sub(r"(?<=[a-z]),\.(?=\s|$)", ".", line)
    if on("J11"):
        line = re.sub(r"^(?:Vou|Yau|Yov|Vau|Yon|Y0u): |^You; ", "You: ", line)
    return line


def _time_mend(s, run):
    on = run.on
    if on("T41"):
        s = re.sub(r"(?<=\d)::(?=\d)", ":", s)
    if on("T33"):
        s = re.sub(r"(?<=\d) ?: (?=\d\d\b)|(?<=\d) :(?=\d\d\b)", ":", s)
    if on("T35"):
        s = re.sub(r"^((?:%s,? )?%s) ?(\d{1,2}),? ?(\d{4})\b" % (_DOW, _MON), r"\1 \2, \3", s)
    if on("T36"):
        s = re.sub(r"^(%s) ([0-9lIOSB]{1,2}),? ([0-9lIOSB]{4})\b" % _MON, lambda m: "%s %s, %s" % (m.group(1), m.group(2).translate(_DAYDIG), m.group(3).translate(_DAYDIG)), s)
    if on("T38"):
        s = re.sub(r"(?<=[\dy,]) (?:al|a1|af|ot) (?=\d{1,2}[:.]\d\d)", " at ", s)
    if on("T34"):
        s = re.sub(r"(?<=\d:\d\d) ?(?:FM|PN|RM|PH|RN|PW)$", " PM", s)
        s = re.sub(r"(?<=\d:\d\d) ?(?:AN|AH|AW)$", " AM", s)
    return s


_DAYDIG = {ord("l"): "1", ord("I"): "1", ord("O"): "0", ord("S"): "5", ord("B"): "8"}


def _tail_day(line, run):
    if run.on("T37"):
        m = re.search(r"(\u00b7 ?)([\w|!]{3,9})$", line)
        want = _SHAPE_DAY.get(_shape(m.group(2))) if m else None
        if want and m.group(2) != want.capitalize():
            return line[:m.start(2)] + want.capitalize()
    return line


_LABELS = (("C72", "yourturn", "your turn badge"), ("C73", "matches", "screen title"), ("C73", "conversations", "screen title"), ("C74", "writeamessage", "typing box"), ("C75", "delivered", "receipt"), ("C76", "chathereuntilyourereadytoexchangenumbers", "safety banner"),
           ("C76", "reportanyonewhoasksformoneyorsensitiveinfo", "safety banner"), ("C77", "wonderinghowtostarttheconversationtaptopick", "starter hint"))


def _known(word):
    w = word.lower()
    return w in _WORDS or w in _SHORT or w in _REAL


def _misread_label(line, run, top, inbox):
    """A screen label OCR got a letter or two wrong. Only for lines that hold a word that is not a word."""
    k = _key(line)
    if run.on("C72") and k != "yourturn" and re.match(r"^[yv]ou?rt(?:um|urn|ur|unn|uin|uni).?$", k):
        return "your turn badge"
    words = re.findall(r"[A-Za-z0-9|]{2,}", line)
    if not 5 <= len(k) <= 60 or all(_known(w) for w in words):
        return None
    for rule, want, why in _LABELS:
        if run.on(rule) and abs(len(k) - len(want)) <= max(2, len(want) // 6) and k != want and (why != "screen title" or top):
            if difflib.SequenceMatcher(None, k, want, autojunk=False).ratio() >= (0.8 if len(want) < 20 else 0.85):
                return why
    if run.on("C78") and not k.startswith("youmatchedwith") and re.match(r"^You m\w{4,6} w\w{2,3} [A-Z][\w'-]+(?: [A-Z][\w'-]*)?[!.]?$", line) and difflib.SequenceMatcher(None, _key(" ".join(line.split(" ")[:3])), "youmatchedwith", autojunk=False).ratio() >= 0.8:
        return "system note"
    return None


def _fix_name(name, run):
    if not run.on("M34") or not name:
        return name
    out = []
    for part in name.split(" "):
        if part and part not in _NAMES and part not in _NAMES_OK and part.lower() not in _WORDS:
            part = _NAME_SHAPE().get(_shape(part), part)
        out.append(part)
    return " ".join(out)


def _NAME_SHAPE(cache={}):
    if not cache:
        for n in _NAMES:
            s = _shape(n)
            cache[s] = None if s in cache else n
        for s in [s for s, n in cache.items() if n is None]:
            del cache[s]
        cache.setdefault("", "")
    return cache


def _how_near(a, b):
    """How alike two lines are, 0 to 1. Letter by letter, or word by word once they are long: two lines of 2,000 letters took a minute."""
    if max(len(a), len(b)) > 600:
        a, b = a.split()[:400], b.split()[:400]
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _read_twice(old, new, run):
    """'new' when the first line is a bad or cut-short reading of the second, 'old' for the other way round, else ''."""
    if run.on("M37") and len(old) >= 15 and len(new) > len(old) + 3 and new.startswith(old) and len(old.split(" ")) >= 4:
        return "new"
    if run.on("M36") and len(old) >= 20 and old != new and abs(len(old) - len(new)) <= 4:
        a, b = old.split(" "), new.split(" ")
        if len(a) == len(b) and _how_near(old, new) >= 0.88:
            odd = [(x, y) for x, y in zip(a, b) if x != y]
            if odd and not any(re.search(r"\d", x + y) for x, y in odd):
                bad_a = all(not _known(re.sub(r"\W", "", x)) for x, y in odd)
                bad_b = all(not _known(re.sub(r"\W", "", y)) for x, y in odd)
                if bad_a != bad_b:
                    return "new" if bad_a else "old"
    return ""


_SPOKEN = {"zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}


def _spoken_numbers(t, run):
    if run.on("P12") and sum(c.isdigit() for c in t) >= 4:
        t = re.sub(r"\b(double|triple) (%s|\d)\b" % "|".join(_SPOKEN), lambda m: _SPOKEN.get(m.group(2).lower(), m.group(2)) * (2 if m.group(1).lower() == "double" else 3), t, flags=re.I)
    if run.on("P13"):
        t = re.sub(r"(?<!\d)(\d{3}) ?(?:dot|dash|hyphen|period|point) ?(\d{3}) ?(?:dot|dash|hyphen|period|point) ?(\d{4})(?!\d)", r"\1-\2-\3", t, flags=re.I)
    return t


_RE_ADULT = re.compile(r"\blive (?:cam )?shows?\b|\bweb ?cams\b|\b(?:private|solo|free) web ?cam\b|\bwebcam (?:show|chat|girl)|\busing your webcam\b|\bmy cam\b|\bonly ?fans\b|\bchaturbate\b|\bprivate show\b|\bnaked\b[^.!?\n]{0,30}\b(?:live|cam|camera|video|stream\w*)\b", re.I)
_RE_GRANT = re.compile(r"\b(?:dhhs|cfbc)\b|\b(?:government|federal|empowerment|community) (?:grant|empowerment program|assistance program)\b|\bgrant (?:money|program)\b|\bfacebook lottery\b|\byou(?:'ve| have)? won\b[^.!?\n]{0,20}\$|\bclaim(?:s|ing)? agent\b", re.I)
_RE_KIN = re.compile(r"\bnext of kin\b|\bunclaimed (?:funds?|money|property)\b|\bestate of the late\b", re.I)
_RE_CC = re.compile(r"\bcountry code\b", re.I)
_RE_CHARITY = re.compile(r"\borphan(?:s|age|ages)\b|\bsponsor a child\b", re.I)
_RE_BLANKS = re.compile(r"\[(?:your|my|insert|phone|her|his)\s?(?:name|number|phone number|city|age)\]|\[(?:name|number|city)\]|\{\{?\s?(?:first_?name|name|number)\s?\}?\}", re.I)
_RE_BULK = re.compile(r"^(?:hello|hi|hey|good (?:morning|evening)) (?:handsome|dear|beautiful|sweetie|gorgeous|sexy|pretty)\b[^\n]{0,30}\bhow (?:are|is) (?:you|your|u)\b", re.I)
_RE_BADLINK = re.compile(r"[a-z0-9-]\.(?:xyz|top|click|icu|buzz|cyou|monster|quest|sbs|cfd|vip|bet)\b(?:/|\s|$)|(?:surprise|reward|prize|winner|giveaway|freegift)[a-z0-9-]*\.(?:com|net|org|co|info)\b", re.I)
_RE_ADDRESS = re.compile(r"\b(?:what(?:'s| is)|send me|give me|need|text me) (?:your|ur) (?:home |mailing |full |house |street )?address\b", re.I)
_ABROAD = {"234": "Nigeria", "233": "Ghana", "225": "Ivory Coast", "229": "Benin", "228": "Togo", "237": "Cameroon", "254": "Kenya", "256": "Uganda", "27": "South Africa", "212": "Morocco", "44": "the UK", "33": "France", "49": "Germany",
           "7": "Russia", "380": "Ukraine", "90": "Turkey", "91": "India", "92": "Pakistan", "880": "Bangladesh", "60": "Malaysia", "62": "Indonesia", "63": "the Philippines", "66": "Thailand", "84": "Vietnam", "86": "China", "852": "Hong Kong", "971": "the UAE"}
FLAGS_3 = (("S28", _RE_ADULT, "adult or webcam pitch"), ("S29", _RE_GRANT, "grant or prize pitch"), ("S38", _RE_KIN, "grant or prize pitch"), ("S30", _RE_CC, "asks for your number with a country code"), ("S31", _RE_CHARITY, "charity appeal"),
           ("S33", _RE_BLANKS, "unfilled script"), ("S35", _RE_BULK, "generic opener"), ("S36", _RE_BADLINK, "suspicious link"), ("S37", _RE_ADDRESS, "asks for your address"))
RISKY = RISKY + ("webcam pitch", "prize pitch", "unfilled script", "suspicious link", "disguised letters")


def _flags_3(messages, run, add):
    for msg in messages:
        for rule, rx, words in FLAGS_3:
            if run.on(rule) and rx.search(msg):
                add(words)


def _disguised(text):
    """Letters typed in fancy or look-alike characters, on purpose. Text read off a picture is not judged by single look-alikes."""
    fancy = len(re.findall("[\U0001d400-\U0001d7ff\u24b6-\u24e9]", text))
    mixed = [t for t in re.findall(r"\w+", text) if re.search("[A-Za-z]", t) and any(ord(c) in _CYR or ord(c) in _GRK for c in t)]
    return fancy >= 4 or len(mixed) >= 3


def _abroad(numbers, run, add):
    for n in numbers:
        d = n["e164"].lstrip("+")
        if run.on("S32") and not (len(d) == 11 and d[0] == "1"):
            for size in (3, 2, 1):
                if d[:size] in _ABROAD:
                    add("number is from " + _ABROAD[d[:size]])
                    break


# ------------------------------------------------------------------ 2.3: what a real OCR run over chat pictures still got wrong
# Found by drawing thousands of chat bubbles, reading them back with a real OCR engine and comparing the two.
NEW_RULES_23 = (
    ("X01", "a stray quote mark at the start of a bubble ('You) is removed"), ("X02", "'m, 'll and 've at the start become I'm, I'll and I've"), ("X03", "fm, tm, rm and 1m read for I'm (fm at work) are fixed"),
    ("X04", "a wrong letter before 'm or 'll (T'm, f'll) becomes I"), ("X05", "I'l, Nl, Hl, Pll and Til read for I'll (Til be there) are fixed"), ("X06", "W's, I's and 1's read for It's are fixed"),
    ("X07", "a bracket before 'm or 'll ({'m) becomes I"), ("X08", "{f, {t, {n and {s become If, It, In and Is"), ("X09", "a brace in front of a verb ({really like) becomes I"), ("X10", "J, L, T and t read for I before a verb (J think) are fixed"),
    ("X11", "1 before more verbs (1 left early) becomes I"), ("X12", "1 be and | be (1 be there) become I'll be"), ("X13", "a bar glued to the end of a word (All| want) becomes I"), ("X14", "the first letter lost at the edge of a bubble (ust got home) is put back"),
    ("X15", "a double letter read once (stil, finaly) is fixed"), ("X16", "a thin letter lost inside a word (tonght) is put back"), ("X17", "an extra thin letter in a word (alwarys) is removed"), ("X18", "when two words fit a misreading, the everyday one is taken"),
    ("X19", "y'all read with gaps or bars (Y' all, y'a11) is fixed"), ("X20", "o'dock and 0'clock become o'clock"), ("X21", "ma 'am and c' mon become ma'am and c'mon"), ("X22", "Ibs after a number becomes lbs"),
    ("X23", "1-10 read for the interstate I-10 is fixed"), ("X24", "tol, fol and Jol at the start or end become lol"), ("X25", "rn read for m in texting words (srnh, ornw, nvrn) is fixed"), ("X26", "l read for i in texting words (ldk, lkr) is fixed"),
    ("X27", "I read for l in texting words (Imk) is fixed"), ("X28", "v and y mixed up in texting words (wvd, ttvl) are fixed"), ("X29", "ts, 1s and Js read for is are fixed"), ("X30", "a zero in a two-letter word (s0, t0) becomes o"),
    ("X31", "1t, 1f and 1n become it, if and in"), ("X32", "ot and oF become of"), ("X33", "tn and ln become in"), ("X34", "af and al before a place or time become at"), ("X35", "ail, alt and al before the, my or of become all"),
    ("X36", "cal me and cail me become call me"), ("X37", "haw are you becomes how are you"), ("X38", "bom after was or were becomes born"), ("X39", "Ave you and Ate you become Are you"), ("X40", "Ted me becomes Tell me"), ("X41", "Weil at the start becomes Well"),
    ("X42", "a capital O read for D at the start of a word (Oid, Oinner) is fixed"), ("X43", "Ob and Qk at the start become Ok"), ("X44", "a final l read as ! (schoo!) is fixed"), ("X45", "a final ! read as t (thank yout) is put back"),
    ("X46", "a lone 7, 2 or > after a question becomes ?"), ("X47", "a question mark read as 7 after an hour (after 97) is put back"), ("X48", "a full stop after ? or ! is removed"), ("X49", "an underscore at the end (well _.) becomes ..."),
    ("X50", "a smile that lost its colon (when you are )) is put back"), ("X51", ":J and :} become :)"), ("X52", "a heart with a wrong arrow (\u00ab3) becomes <3"), ("X53", "a low quote mark read for a comma becomes a comma"),
    ("X54", "an upside-down ! read for i is fixed"), ("X55", "web codes left in the text (&amp;, &#39;) become the real marks"), ("X56", "\u00b0/o and o/o after a number become %"), ("X57", "S45.50 becomes $45.50"),
    ("X58", "letters inside a money amount ($2O, $l00) become digits"), ("X59", "letters inside a number with a unit (1O minutes) become digits"), ("X60", "Ist, 2lst and llth become 1st, 21st and 11th"), ("X61", "a height ending in a star or ring (5'7*) gets its mark back"),
    ("X62", "a height that lost its foot mark (I'm 57\") is fixed"), ("X63", "a bracket read for 1 at the end of a number (Dec 3]) is fixed"), ("X64", "a capital I on a small word mid-sentence (school Is out) becomes small"), ("X65", "a space before a comma moves behind it (yes ,that)"),
    ("X66", "a lost space after ! or ? (hey!how) is put back"), ("X67", "a lost space before I after a full stop (you.I) is put back"), ("X68", "a lost space before a number (in10) is put back"), ("X69", "a lost space after a number (14and) is put back"),
    ("X70", "a lost space before a (ina few) is put back"), ("X71", "t read for r (yout phone) is fixed"), ("X72", "f read for l (feft, fittle) is fixed"), ("X73", "n read for h (exnausted) is fixed"), ("X74", "n read for ri (favonte) is fixed"),
    ("X75", "e read for i (finesh) is fixed"), ("X76", "a read for i (tonaght) is fixed"), ("X77", "t read for i (worrtes) is fixed"), ("X78", "j read for l (junch) is fixed"), ("X79", "a read for e (chack) is fixed"), ("X80", "more smileys are kept: >:( O:-) ;_; T_T"),
    ("X81", "short words in brackets at the edge of a line ((I, me)) are kept"), ("X82", "a smiley glued to the last word (so:)) is kept"),
    ("T42", "a gap beside the colon of a time in a message (7 :30) is closed"), ("T43", "a semicolon in a time with no AM or PM (at 7;30) is fixed"), ("T44", "letters in a time with no AM or PM (7:3O) are fixed"), ("T45", "letters in an hour (lO AM) are fixed"),
    ("T46", "a misread weekday in a message (Fridav) is fixed"), ("T47", "a misread month before a day (Oec 31) is fixed"), ("T48", "S read for 5 after at, by or after (after S) is fixed"), ("T49", "a hyphen read for the colon (7-15 PM) is fixed; ranges like 7-10 PM stay"),
    ("P14", "a number with a digit missing or one too many is flagged, not lost"), ("P15", "a number with the wrong brackets ([225] or {225)) is found"), ("P16", "a number with mixed marks or underscores is found"), ("P17", "a number with its digits oddly spaced is found after words like text me"),
    ("P18", "a number with a mark between every digit is found"), ("P19", "a number with x12 stuck to it is found"), ("P20", "two numbers one digit apart are flagged, as one may be a misreading"),
    ("C79", "match notes of dating apps (It's a match, You liked each other) are removed"), ("C80", "like notes (Dana liked your photo) are removed"), ("C81", "turn and timer labels (Their turn, Expires in 12 hours) are removed"),
    ("C82", "say-hi prompts (Say hi to Dana, Break the ice) are removed"), ("C83", "the typing boxes of other apps (Send a message, Message Dana...) are removed"), ("C84", "distance lines above the chat (2 miles away) are removed"),
    ("C85", "verified badges are removed"), ("C86", "profile facts above the chat (Looking for a relationship) are removed"), ("C87", "upgrade adverts (See who likes you) are removed"), ("C88", "safety links and report buttons are removed"),
    ("C89", "the message-request screen's notes and buttons are removed"), ("C90", "'accepted your message request' notes are removed"), ("C91", "Encrypted labels (RCS, iMessage) are removed"), ("C92", "last-seen lines are removed"),
    ("C93", "more receipts (Seen 5m ago, Opened, Received) are removed"), ("C94", "reaction lines with a name (Dana loved your message) are removed"), ("C95", "an emoji with a count is taken for a reaction, not a message"), ("C96", "AI buttons (Ask Meta AI, Write with AI) are removed"),
    ("C97", "See more, Show less and Load more buttons are removed"), ("C98", "voice-message controls (View transcription, 1.5x) are removed"), ("C99", "'took a screenshot' is kept as a note and vanish-mode lines are removed"), ("D01", "No answer, Declined call and Outgoing call are kept as [call] marks"),
    ("D02", "photo counts (3 Photos) are kept as [attachment] marks"), ("D03", "Send Later labels are removed"), ("D04", "Check In cards are removed"), ("D05", "notification prompts (Don't Allow) are removed"), ("D06", "more status-bar words (No SIM, 5G+, VPN) are removed"),
    ("D07", "the bottom tab bar (Home, Marketplace, Menu) is removed"), ("D08", "loose keyboard keys (space, return, 123) are removed"),
    ("M44", "a misread Louisiana town (Baton Rauge) is fixed"),
)
for _i, _d in NEW_RULES_23:
    RULES[_i] = _d

# Real words the 2.3 rules would otherwise take for misreadings (from wordfreq and an English word list).
_REAL_23 = frozenset(("4ward fiting foward starer temales toking worc abe acces actes acton addams addie adnan ads affective ahmad alders alexandra allay allusion alumna aly amply ana andersson angina anima animas anning anterior aright artest asean aso assay "
    "assays atten austen avant avenges avent avery aways bagger bagging bakes bal ballon bankes barbet bards barnard barres barron barth bast batches batter battier beak bean beasts bedding began "
    "begining believer bellow bending berth billon bing binging biter bobs bok boling boras bores bos bothers bots bowser bras breading bred brede breen brest bret brody brook brooker broth "
    "buffet buffets buffs buffy burka busses caches caching calf canter cantered cants carer carers caries carnage carte cartier carton cary casa casas cashed cashes cashing casing cass caste "
    "cates catharine catties catty cavil cel centra chanel changer chaps chasse chater chatter cher choses chroma clacking claps claver cleary cleat coffins coked coking col coll collages collin "
    "coma comas comet comets commandeer comming commited commiting competed complains computes comte confidant constrains consumes contactor contactors continua controled controling convection "
    "convos cooing cornet cornets corral counselling counsellor countess coupe coupes coupler couplet coved covet coveted coveting covets creak creed creme crises cub currant cushing custer cutty "
    "dae damon dany darby dashes dat datas deads deaf deane dearth deary denis denner dented dep dependant der descant despatch devel developped devine diagnoses dict diner dinning discus "
    "distract distracts ditty divers dodges dol doling dols domed dona dong dor dors downing dragoon dragoons dread droops droped edie eject ejected ejection ejections elise elliot elsa elsie "
    "elven elves ema emphases employes empress enquiries enquiry enrolment ensuing entrees equiped ese evan evert expanse expanses expansive extant extrema faber facet facie factional falter "
    "falters famers fane fared fares faring fasted fasting fasts fatness fatted fatter fave faxed faxing feather feats feds feeing fel felled fenland fes fess fet fetter fetters fibber fiend "
    "fiends fife fifes filers filles fina fined finer fining finks finnish fist fisted fisting fists fived fiver fives flatts flor flout focal focussed focusses fogging fol fong font fords "
    "forgave forrest fortuna frances francesco francs franky fre freer fright ful fulfil gabbing galley gamer gander ganger gasses gelling gil giver glen goers goner goring gras griff groove gros "
    "gv haar halen halfs hallo halve halving hance happer hara hatted havre hazzard heald heals heathy hebert hee hel hering hgh hight hilary holliday homie hooped hoopes hooping hopped hopping "
    "hosing houser hutts hv hypotheses immoral injures inquires intestate intro issuer jacked jacking jacks jammy jarred jase jemmy jess jetting jinks jive jives jocks jogging jonas jong kang "
    "karan keller ken kidnaped knaves labelled laner laning lasser lata laterally latte laugher laval leaned leaver lefts lewes licensees lifer lina littler livre locket lok looser looses loosing "
    "lossing louisa louts lovie lst mach machina mackey macro madre maidan maines mal malin malls malted malting mana mane manes manly mannes mano manson manufactures manus marcy mare marge marin "
    "marinas marred marta marten marty mas masson massy mat mater maters mathew mathews matin mattes matty maxed maxing meddle medea mediation meles meller mend mended mends menes ment menus mes "
    "messes meting mets metter michele mil miler milfs millar milles millet mils minas minster mis mists moan moat modelling moe mohamed mohammad moist moly mooney mora moro mortis mousse mover "
    "mss mulch nagel nand nappy natalia natura nave naver nearing nears neatest neath neatly ned nether nicer nigh nite nobby norse nots notting observes occured occuring oder olave onna origen "
    "outage outsider overt pacing pained paining palmar panned panning pans panter papes paras pares parity parris parrish parson parsons partes parti pas patched patcher patching patenting pater "
    "patten patties patty payer pears peasant pease pecked pecking pecks peper pepes personaly philips pierson pinter pis placer planed planing plata platte pleaser poisson polices poling pont "
    "poofs posers posing posit potable potion potions pouted pouting prance predicable prefered pres prima princes programing propper prost protean provence pubic publishes puffed puffs pupal "
    "puting quack quartet quartets quota quotas rader ranted raper rapped ratted ratting ravers redes reding reefer reefers refered refering refuges remand remanded repped requite requited "
    "researches retuned retuning ridder ridding riffle riffles rivet rivets roald robbin robed roms rood rook rooster ros rot ruber ruining russel saad sade safes salas saling salles saloon "
    "salver sama sampler sanding sanger sansa sating scala scant scarred schema schemas scot seamed seams sed seeping selfs sem sems sensei serous settles sevens severs shafted shafting shafts "
    "shaka shear sher sherif shinning shinny shogun shooing shorty shotts sider siding sie sightly sill simper singe singlet sipped sitar siting skiff skiffs slade slapped smalls snaking snape "
    "snare snared snares snaring snark snarks sneer snell snipped snipping snips snook snoot snore snores snort snorts snot snout snouted snowed snowing snows socal sofar solder solders soled "
    "soma sop sopping spacer spader spalling spanning sped spica spiff spina spital spitting splat spotting sprang stacking staid stair stale stang stanger stat stater ste steaming steams steen "
    "steeps stephan stings stipes stoops stoped stoping straker strapped straps stray strep striped sturdy subscribes sue sumer summat sunning suny supper suprised sura swatch swatched swatches "
    "syntheses tabla tager tailer tak taka taker tal talas tally tamely taming tamper tandy tanger tanked tanking tapas taped taping tapper tappet tares targetted targetting teached tel tendered "
    "tendering tennant tented thames thani thay ther thes theses thn thnk ths thts tides tigger til timer timers tings tipped tobin tock tod tok tolled toller tong tonnes tooted topical toutes "
    "touting touts transfered travellers tre treas tres triad trish truer tubas tue tumors tunas tuning turin tuttle twatter uttar valentina vance vanes vantage varus vassal vassals ventura versa "
    "vey victorias vila wacked wadding wader wal walling wands wanes wares washes wast wat wats watters weakly wed wee weighs weill welling wends wenner wetness whiter whr wiling willi winer "
    "wining witten wok wold wong wrack wrest wresting writting wth yeats").split())

_ST = r"(?:(?<=^)|(?<=[.!?,] ))"                                       # where a thought starts
_V23 = ("get|got|paid|weigh|left|teach|taught|grew|fell|found|lost|ain't|haven't|wasn't|didn't|don't|can't|won't|wouldn't|couldn't|shouldn't|call|called|make|made|take|took|saw|see|say|said|tell|told|ask|asked|buy|bought|drive|drove|eat|ate|drink|"
        "play|played|run|ran|read|send|sent|sleep|slept|start|started|stay|stayed|stop|stopped|talk|text|texted|try|tried|use|used|wait|waited|walk|walked|watch|watched|wear|woke|wonder|work|worked|write|wrote|come|came|cook|cooked|dunno|figured|forgot|gave|give|"
        "gotta|hate|hear|heard|keep|kept|let|liked|lived|looked|loved|met|moved|needed|plan|prefer|promise|put|remember|speak|spent|swear|tend|travel|wanna|wanted|were|was|am|been|think|have|will|love|like|hope|would|could|can|do|did|just|know|mean|guess|want|need|"
        "feel|went|live|had|should|really|wish|miss|thought|never|always|also|enjoy|agree|appreciate")
_V_ONE = ("get|got|paid|weigh|left|teach|taught|grew|fell|found|lost|ain't|haven't|wasn't|didn't|won't|wouldn't|couldn't|shouldn't|made|saw|tell|told|asked|bought|drove|ate|sent|slept|stayed|tried|wrote|came|dunno|figured|forgot|gave|gotta|hate|heard|kept|"
          "moved|needed|prefer|promise|remember|wanna|wanted|were")       # words that never follow the number 1
_AFTER_IM = (r"(?= (?:(?:already|not|at|in|on|so|a|an|the|gonna|good|fine|ok|okay|sorry|from|just|really|ready|free|still|all|here|home|off|very|too|also|about|sure|glad|happy|bored|tired|single|divorced|allergic|always|never|back|done|out|sick|cold|hot|late|early|busy|"
             r"proud|serious|new|old|born|currently|actually|like|kinda|pretty|super|your|his|her|my|right|over|with|excited|starving|hungry|nervous)\b|1/2\b|\d{2}\b|[45]'\d|[a-z]{3,}in[g']?\b))")
_AFTER_ILL = r"(?= (?:be|call|let|take|bring|tell|text|see|pick|go|have|do|get|send|try|give|come|wait|talk|make|treat|leave|never|always|probably|believe|cook|meet|check|find|pay|ask|keep|drive|stop|start|just|still)\b)"
_EDGE = {"ust": "Just", "ello": "Hello", "hanks": "Thanks", "hank": "Thank", "orry": "Sorry", "aybe": "Maybe", "ood": "Good", "eah": "Yeah", "onight": "Tonight", "omorrow": "Tomorrow", "ounds": "Sounds", "ongrats": "Congrats", "ahaha": "Hahaha", "wesome": "Awesome", "appy": "Happy", "esterday": "Yesterday"}
_TEXTING = (("X25", {"srnh": "smh", "ornw": "omw", "orng": "omg", "nvrn": "nvm", "lrnk": "lmk", "lrnao": "lmao", "lrnfao": "lmfao", "hrnu": "hmu", "rnsg": "msg"}), ("X26", {"ldk": "idk", "1dk": "idk", "|dk": "idk", "lkr": "ikr", "1kr": "ikr", "lmma": "imma", "1mma": "imma", "ldc": "idc", "1dc": "idc"}),
            ("X27", {"imk": "lmk", "1mk": "lmk", "|mk": "lmk", "iil": "lil", "1il": "lil", "iuv": "luv", "1uv": "luv"}), ("X28", {"wvd": "wyd", "wyci": "wyd", "wvcl": "wyd", "wva": "wya", "hbv": "hbu", "wbv": "wbu", "ttvl": "ttyl", "tty1": "ttyl", "btvv": "btw", "otvv": "otw", "omvv": "omw"}))
_HERS = frozenset("lmk cld wld shld donno dats hunny befor thm sinco spile sef gep ayo tru gud nuff thang thangs wuz luvs hubby bestie besties tmr tmrw thas destress rly srsly obvs deffo gawd dang danged".split())     # people type these; they are not misreadings
_EMO_MORE = re.compile(r"^(?:>[:;]-?[()DPp]+|[Oo0]:-?\)|;_+;|T_+T|-_+-|\^[_.]?\^|:'-?[()]+|[:;=8]-?[()DPp]{1,4}(?:[:;=8]-?[()DPp]{1,4})*|[:;=8xX]-[()DPpOo/\\|*]+)[.,!?]*$")
_DIG23 = {ord("O"): "0", ord("o"): "0", ord("l"): "1", ord("I"): "1", ord("i"): "1", ord("|"): "1", ord("S"): "5", ord("B"): "8"}
_UNITS = r"(?:mins?|minutes?|hrs?|hours?|days?|weeks?|months?|years?|yrs?|miles?|lbs|pounds|dollars|bucks|people|kids|times|degrees|percent)\b"
_ASKS = re.compile(r"^(?:how|what|what's|whats|where|where's|who|who's|when|why|which|are|do|does|did|is|can|could|would|will|have|has|you|u|ur|and you|wanna|want|any|r)\b", re.I)
_NOT_LAST = re.compile(r"\b(?:at|for|is|are|of|in|by|have|has|got|only|just|like|about|than|or|and|to|after|around|before|until|til|page|room|number|the|a|my|your|his|her|need|want|take|with|on|be|was|were|turn|turned|say|says|part|season|apt|exit|route|hwy|highway)$", re.I)
_CLOCK_23 = re.compile(r"(?<![\w:])([\dOolI|]{1,2}):([0-5SO][\dOolI|SB])(?![\w:])(?! ?[AaPp]\.? ?[Mm]\b)")
_TOWNS = ("Abbeville Alexandria Addis Amite Arcadia Baldwin Bastrop Baton_Rouge Bayou_Vista Benton Bogalusa Bossier_City Breaux_Bridge Broussard Brusly Bunkie Carencro Central Chalmette Church_Point Clinton Convent Covington Crowley Cut_Off Delhi Denham_Springs DeRidder "
          "Destrehan Donaldsonville Dutchtown Erath Eunice Farmerville Ferriday Franklin Franklinton French_Settlement Galliano Geismar Golden_Meadow Gonzales Gramercy Gray Greensburg Greenwell_Springs Gretna Grosse_Tete Hammond Harahan Harvey Haughton Homer Houma Independence "
          "Jackson Jeanerette Jena Jennings Kaplan Kenner Kentwood Kinder Lafayette Lake_Arthur Lake_Charles Laplace Larose Leesville Livingston Lockport Loranger Luling Lutcher Madisonville Mamou Mandeville Mansfield Mansura Maringouin Marksville Marrero Maurice Metairie Minden "
          "Monroe Morgan_City Moss_Bluff Napoleonville Natchitoches New_Iberia New_Orleans New_Roads Oakdale Opelousas Patterson Paulina Pearl_River Pierre_Part Pineville Plaquemine Ponchatoula Port_Allen Port_Vincent Prairieville Rayne Rayville Reserve River_Ridge Ruston "
          "Saint_Francisville Saint_Gabriel Saint_Martinville Schriever Scott Shreveport Slidell Springfield Sulphur Sunset Terrytown Thibodaux Tickfaw Vidalia Ville_Platte Vinton Vivian Walker Watson Welsh Westlake Westwego White_Castle Winnfield Winnsboro Youngsville Zachary").replace("_", "\u00a0").split(" ")
_TOWNS = tuple(t.replace("\u00a0", " ") for t in _TOWNS)
_TOWN_SET = frozenset(_TOWNS)


def _fix_town(place, run):
    """Her town, when OCR got a letter or two of a Louisiana town wrong."""
    town, comma, st = place.partition(",")
    if not run.on("M44") or st.strip() != "Louisiana" or town in _TOWN_SET or len(town) < 5:
        return place
    near = difflib.get_close_matches(town.replace("St. ", "Saint "), _TOWNS, 2, 0.82)
    if not near or len(near) == 2 and difflib.SequenceMatcher(None, town, near[0]).ratio() - difflib.SequenceMatcher(None, town, near[1]).ratio() < 0.05:
        return place
    return near[0] + comma + st


def _stray_quote(line):
    """'You + me: the edge of the bubble read as an opening quote. A quote that is closed later stays."""
    if not re.match(r"^'[A-Za-z0-9$(]", line) or re.match(r"^'(?![IAa] )[A-Za-z] ", line) or re.match(r"^'(?:twas|tis|til|till|bout|cause|cuz|coz|em|n|round|nother|sup|kay|m|ll|ve|d|re|s|t)\b|^'\d0s\b", line, re.I):
        return line
    rest = line[1:]
    if rest.endswith("'") or re.search(r"[.!?,]'(?!\w)|[^\Wsn]'(?![\w])", rest):       # closed later on (kids' and goin' do not close it)
        return line
    return rest


def _real_before(line, run):
    """Repairs that must come before the older ones, on one line."""
    on = run.on
    if on("X41"):
        line = re.sub(_ST + r"Wei[l1](?=[ ,.!])", "Well", line)
    if on("X02"):
        line = re.sub(r"(?:(?<=^)|(?<=[.!?,] )|(?<= yes )|(?<= and )|(?<= but ))'{1,2}(m|ll|ve)\b(?= [a-z])", r"I'\1", line)
    if on("X07"):
        line = re.sub(_ST + r"[{(\[] ?'(m|ll|ve|d)\b", r"I'\1", line)
    if on("X01"):
        line = _stray_quote(line)
    if on("X04"):
        line = re.sub(r"(?<!\S)[TtFfHhJjVr]'(m|ll|ve)\b(?!')", r"I'\1", line)
    if on("X03"):
        line = re.sub(r"(?:(?<=^)|(?<=[.!?,] )|(?<= and )|(?<= but )|(?<= yes )|(?<=^yes ))(?:[FfTtr1Jj]m|'tm|[Tt]im|[FfTt]rn|\{m)" + _AFTER_IM, "I'm", line)
        line = re.sub(_ST + r"[Hh]m(?= (?:gonna|going|coming|at|allergic)\b)", "I'm", line)
    if on("X05"):
        line = re.sub(_ST + r"(?:[NHT]l|[HPTF]ll|Til|I1l|l1l|[\"']ll|I\"ll|1'l|fll|ll|1l)" + _AFTER_ILL, "I'll", line)
        line = re.sub(r"(?<!\S)[I1l|]'[lI1|](?= )", "I'll", line)
    if on("X06"):
        line = re.sub(_ST + r"(?:[WI1TtJf|]|\{t|ft|1t|Lt)'s(?= \S)", "It's", line)
    if on("X08") and "}" not in line:
        line = re.sub(_ST + r"\{('s|[tfns])(?= )", lambda m: "It's" if m.group(1) == "'s" else "I" + m.group(1), line)
    if on("X09") and "}" not in line:
        line = re.sub(r"(?:(?<=^)|(?<= ))\{ ?(?=(?:%s)\b)" % _V23, "I ", line)
    if on("X10"):
        line = re.sub(_ST + r"[JLTt](?= (?:%s)\b)" % _V23, "I", line)
    if on("X11"):
        line = re.sub(_ST + r"1(?= (?:%s)\b)" % _V_ONE, "I", line)
    if on("X12"):
        line = re.sub(_ST + r"[1|l] be(?= (?:there|back|home|late|in|at|on|right|free|off|done|ready|here|over|around|out|up|by|waiting|working|gone|fine|ok)\b)", "I'll be", line)
    if on("X13") and "[" not in line:
        line = re.sub(r"\b([A-Za-z]{2,})[|\]](?= (?:%s)\b)" % _V23, lambda m: m.group(1) + " I" if _known(m.group(1)) else m.group(0), line)
    if on("X14"):
        m = re.match(r"^([a-z]{2,8})(?=[ ,.!?])", line)
        if m and m.group(1) in _EDGE:
            line = _EDGE[m.group(1)] + line[m.end():]
        line = re.sub(r"^id (?=(?:you|he|she|they|we|your|u)\b)", "Did ", line)
        line = re.sub(r"^ow (?=(?:are|is|was|about|do|did|much|long|old|have)\b)", "How ", line)
        line = re.sub(r"^o (?=(?:you|u|we|they)\b)", "Do ", line)
    if on("X19"):
        line = re.sub(r"(?<!\w)([Yy])(?:' | ')(all)\b", r"\1'\2", line)
        line = re.sub(r"(?<!\w)([Yy])['i]a(?:II|11|il|li|l1|1l|lI|Il|I1|1I)\b", r"\1'all", line)
    if on("X20"):
        line = re.sub(r"(?<![\w'])(?!o'clock)[oO0Q] ?' ?(?:c[1Il]ock|dock|clook|ciock|cloek)\b", "o'clock", line)
    if on("X21"):
        line = re.sub(r"\b([Mm]a)(?:' | ')am\b|\b([Mm]a)'arn\b", lambda m: (m.group(1) or m.group(2)) + "'am", line)
        line = re.sub(r"\b([Cc])(?:' | ')mon\b|\b([Cc])'rnon\b", lambda m: (m.group(1) or m.group(2)) + "'mon", line)
    if on("X22"):
        line = re.sub(r"(?<=\d)( ?)[I1i|]bs\b", r"\1lbs", line)
    if on("X23"):
        line = re.sub(r"\b([Oo]ff|[Dd]own|[Tt]ake|[Tt]ook|[Vv]ia|[Aa]long|[Oo]nto|[Oo]n|[Nn]ear) [1l|]-(10|12|49|55|59|110|210|310|510|610|910|220|20)\b(?=(?: (?:east|west|north|south|eastbound|westbound|exit|bridge|traffic|near|and|by|in|to|past|toward|towards)\b)|[.,!?]?$)", r"\1 I-\2", line)
    if on("X24"):
        line = re.sub(r"^[TtFfJj]o[l1](?=$|[ ,.!])|(?<=[a-z?!,.] )[tfj]o[l1](?=[.!]*$)", lambda m: "Lol" if m.start() == 0 and m.group(0)[0].isupper() else "lol", line)
    for rule, table in _TEXTING:
        if on(rule):
            line = re.sub(r"(?<![^\s(])([A-Za-z1|]{3,6})(?![^\s.,!?)])", lambda m: table.get(m.group(1).lower(), m.group(1)), line)
    if on("X29"):
        line = re.sub(_ST + r"(?:ts|1s|Js|fs|Ls)(?= (?:this|that|it|there|your|he|she|the|anyone|everything|everyone|my|his|her|a|an)\b)", "Is", line)
        line = re.sub(r"(?<=[a-z] )(?:ts|1s|fs|\u00e9s|\{s)(?= [a-z])", "is", line)
    if on("X30"):
        line = re.sub(r"(?<![\w.,:$/#'-])([stngd])0(?![\w:/'-])", r"\1o", line)
        line = re.sub(r"(?<![\w.,:$/#'-])0([fnrkh])(?![\w:/'-])", lambda m: ("O" if m.start() == 0 else "o") + m.group(1), line)
    if on("X31"):
        line = re.sub(r"(?<=[a-z] )1([tfn])(?= [a-z])", r"i\1", line)
        line = re.sub(_ST + r"1([tfn])(?= [a-z])", r"I\1", line)
    if on("X32"):
        line = re.sub(r"(?<=[a-z] )(?:ot|oF|0F|OF)(?= [a-z])", "of", line)
    if on("X33"):
        line = re.sub(r"(?<=[a-z] )[tl]n(?= [a-z])", "in", line)
        line = re.sub(r"^[Ttl]n(?= (?:the|my|a|an|your|about|case)\b)", "In", line)
    if on("X34"):
        line = re.sub(r"(?<=[a-z] )(?:af|a1)(?= (?:the|my|your|a|least|home|work|noon|night|first|\d{1,2})\b)|(?<=[a-z] )al(?= (?:least|home|work|noon|first|\d{1,2})\b)", "at", line)
    if on("X35"):
        line = re.sub(r"(?<!\w)a(?:(?:il|lt|fl|i1|II|ii|11)(?= the\b)|(?:l|il|lt|fl|i1|II|ii|11)(?= (?:of|my|day|night|I|your|that|this|these|those|good|about|over|weekend|week|we|you|kinds|done|set|alone)\b))", "all", line)
        line = re.sub(r"(?<!\w)A(?:il|lt|fl|II|11)(?= (?:the|of|my|day|night|I|your|that|this|these|those|good|we|you|is|done|set)\b)", "All", line)
    if on("X71"):
        line = re.sub(r"(?<!hank )(?<!love )(?<!miss )(?<!with )(?<!hanks )\b([Yy])out (?=[a-z]{2,})", r"\1our ", line)
        line = re.sub(r"(?<=[a-z] )fot (?=[a-z])", "for ", line)
    if on("X36"):
        line = re.sub(r"\b([Cc])a(?:l|il|li|I|1)(?= (?:me|you|him|her|them|us|ya|u|later|back|tomorrow|tonight)\b)", r"\1all", line)
    if on("X37"):
        line = re.sub(r"\b([Hh])aw(?= (?:are|is|was|about|do|did|much|many|long|old|have|you)\b)", r"\1ow", line)
    if on("X38"):
        line = re.sub(r"\b(was|were|been|I'm|are|is) bom\b|\bbom (?=(?:in|on|and raised)\b)", lambda m: m.group(1) + " born" if m.group(1) else "born ", line)
    if on("X39"):
        line = re.sub(_ST + r"A[vtn]e(?= (?:you|your|u|we|they)\b)", "Are", line)
    if on("X40"):
        line = re.sub(_ST + r"Te(?:d|l|1l|l1|il|U)(?= (?:me|him|her|them|your|us|ya)\b)", "Tell", line)
    if on("X43"):
        line = re.sub(r"^[OQ0D][bk](?=$|[,.!]| (?:sounds|see|cool|good|that|then|I|so|well|thanks|thank)\b)", lambda m: "Ok" if m.group(0) != "Ok" else m.group(0), line)
    return _real_marks(line, run)


def _real_marks(line, run):
    """Numbers, money, heights and punctuation."""
    on = run.on
    if on("X56"):
        line = re.sub(r"(?<=\d) ?(?:[\u00b0\u00ba]/[o0O]|o/o)(?!\w)", "%", line)
    if on("X57"):
        line = re.sub(r"(?<![\w$])S(?=\d{1,3}(?:,\d{3})+(?!\d)|\d+\.\d\d(?!\d))", "$", line)
    if on("X58"):
        line = re.sub(r"(?<![\w$])\$(?=[OoIlSB|.,]*\d|[lI][O0\d])([\dOoIlSB|]+(?:[.,][\dOoIlSB|]+)*)(?!\w)", lambda m: "$" + m.group(1).translate(_DIG23), line)
    if on("X59"):
        line = re.sub(r"(?<![\w$.,:/-])(?=[\dOolI|S]*\d)(?=\d*[OolI|S])([\dOolI|S]{2,3})(?= %s)" % _UNITS, lambda m: m.group(1).translate(_DIG23), line)
    if on("X60"):
        def nth(m):
            d = m.group(1).translate(_DIG23)
            n = int(d)
            good = "th" if n % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
            return d + m.group(2) if d[0] != "0" and good == m.group(2) and n <= 31 and not m.group(1).isdigit() else m.group(0)
        line = re.sub(r"(?<![\w$'-])([\dlIO|]{1,2})(st|nd|rd|th)\b(?! (?:night|nite|week|year|month|time|weekend|one)\b)", nth, line)
    if on("X61"):
        line = re.sub(r"(?<![\w'])([4-7]'(?:\d|1[01]))(?:\*|\u00b0|\u00ba|'')(?![\w'])", r'\1"', line)
    if on("X62"):
        line = re.sub(r"\b([Ii]'m|[Hh]e's|[Ss]he's|am|is|tall|only|about|be) ([4-7])(\d|1[01])\"(?!\w)", lambda m: "%s %s'%s\"" % m.groups(), line)
        line = re.sub(r"(?<![\w'.])([4-7])\"(\d|1[01])(?![\w\"'.])", r"\1'\2", line)
    if on("X63") and "[" not in line:
        line = re.sub(r"(?<![\w{(<.,:-])(\d{1,2})\](?!\w)", r"\g<1>1", line)
    if on("X48"):
        line = re.sub(r"(?<=[a-z\d'])([?!]+)[.,]$", r"\1", line)
    if on("X49"):
        line = re.sub(r"(?<=[A-Za-z]) ?(?:_[.,_-]*|-\.{2,}|\.\.,|\.,\.)$", "...", line)
    if on("X51"):
        line = re.sub(r"(?<!\S)([:;])[J}](?=$| )", r"\1)", line)
    if on("X65"):
        line = re.sub(r"(?<=\w) ,(?=[A-Za-z])", ", ", line)
    if on("X67"):
        line = re.sub(r"(?<=[a-z]{2})([.!?])(?=I(?:'\w|\b))", r"\1 ", line)
    if on("X66") and "/" not in line and "=" not in line:
        line = re.sub(r"(?<![\w'])([A-Za-z']{2,})([!?]+)(?=([a-z]{2,})\b)", lambda m: m.group(0) + " " if _known(m.group(1)) and _known(m.group(3)) else m.group(0), line)
    if on("X68"):
        line = re.sub(r"(?<![\w.,:&?=#@/-])(in|for|about|like|only|just|since|until|all|and|am|is)(\d{1,4})(?![\w:.,/-]*\w)", r"\1 \2", line)
    if on("X69"):
        line = re.sub(r"(?<![\w.,:/$'-])(\d{1,3})(and|or|but|with|for|years|minutes|people|miles)\b", r"\1 \2", line)
    if on("X70"):
        line = re.sub(r"(?<![\w'])(in|on|for|had|is|was|has|have|like|with|take|make|just|such)a (?=[a-z])", r"\1 a ", line)
    if on("X46") and _ASKS.match(line):
        line = re.sub(r"(?<=[a-z]) ?>$", "?", line)
        m = re.match(r"^(.*[a-z]) [72]$", line)
        if m and len(line) >= 10 and not _NOT_LAST.search(m.group(1)):
            line = m.group(1) + "?"
    if on("X47") and _ASKS.match(line):
        line = re.sub(r"\b(at|around|after|before|by|til|till|until|about) (1[0-2]|[1-9])7$", r"\1 \2?", line)
    return _real_times(line, run)


def _real_times(line, run):
    on = run.on
    if on("T42"):
        line = re.sub(r"(?<![\w:.])(1[0-2]|0?[1-9])(?: :|: )([0-5]\d)(?![\w:])(?!\s?:)", r"\1:\2", line)
    if on("T43"):
        line = re.sub(r"\b(at|around|by|til|till|until|before|after|from|about) (1[0-2]|0?[1-9]);([0-5]\d)(?![\w;])", r"\1 \2:\3", line)
    if on("T44"):
        def clock(m):
            a, b = m.group(1), m.group(2)
            if a.isdigit() and b.isdigit() or not re.search(r"\d", a + b):
                return m.group(0)
            h, mi = a.translate(_DIG23), b.translate(_DIG23)
            return h + ":" + mi if 1 <= int(h) <= 23 and int(mi) <= 59 else m.group(0)
        line = _CLOCK_23.sub(clock, line)
    if on("T45"):
        line = re.sub(r"(?<![\w:.,$'-])(?=[lIO|]*[lIO|])([1lI|][0-2Oo1lI|])( ?)([AaPp][Mm])\b", lambda m: m.group(1).translate(_DIG23) + m.group(2) + m.group(3) if 1 <= int(m.group(1).translate(_DIG23)) <= 12 and not m.group(1).isdigit() else m.group(0), line)
    if on("T49"):
        line = re.sub(r"(?<![\w-])(1[0-2]|[1-9])-(00|05|1[3-9]|[2-5]\d)( ?[AaPp][Mm])\b", r"\1:\2\3", line)
    if on("T48"):
        line = re.sub(r"\b(at|after|around|by|until|til|till|before) S(?=$|[.!?,]| (?:today|tonight|tomorrow|or|on|pm|am|PM|AM|if|and|maybe)\b)", r"\1 5", line)
    if on("T46"):
        line = re.sub(r"(?<!\S)[A-Z0-9][A-Za-z0-9|!]{3,7}[A-Za-z0-9|](?![\w'])", _weekday, line)
    if on("T47"):
        line = re.sub(r"(?<!\S)([A-Z0-9][A-Za-z0-9|]{2,8})(?= \d{1,2}(?:st|nd|rd|th)?(?![\w:/%-]))", _monthname, line)
    return line


def _near(tok, names):
    got = difflib.get_close_matches(tok.lower(), names, 1, 0.8)
    return got[0].capitalize() if got and abs(len(got[0]) - len(tok)) <= 1 else ""


def _weekday(m):
    t = m.group(0)
    if _known(t) or t in _NAMES or t in _NAMES_OK or t.lower() in _DAYS or t[-1] == "s" and t[:-1].lower() in _DAYS or not t[1:].islower() and not re.search(r"\d|\|", t):
        return t
    want = _SHAPE_DAY.get(_shape(t), "").capitalize() or _near(t, _DAYS[7:14])
    return want if len(want) >= 6 else t


def _monthname(m):
    t = m.group(1)
    if _known(t) or t in _NAMES or t in _NAMES_OK or t.lower() in _MONTHS or _shape(t) in _SHAPE_MON and re.match(r" \d{1,2},? \d{4}", m.string[m.end():]):
        return t                                                          # a full date line is put right by the older time rules
    return {"Oec": "Dec", "0ec": "Dec", "Dcc": "Dec", "Noy": "Nov", "Nev": "Nov", "Ocl": "Oct", "Ocf": "Oct", "Scp": "Sep"}.get(t) or _SHAPE_MON.get(_shape(t), "").capitalize() or (_near(t, _MONTHS[13:]) if len(t) >= 6 else "") or t


def _real_after(line, run):
    """Repairs that need the words already mended."""
    on = run.on
    if on("X64"):
        line = re.sub(r"(?<=[a-z]{2} )(Is|It|If|In|It's|Isn't|It'll)(?= [a-z])", lambda m: m.group(1)[0].lower() + m.group(1)[1:], line)
    if on("X44"):
        line = re.sub(r"(?<![\w'])([A-Za-z]{3,})!(?=$|[ ,.])", lambda m: m.group(1) + "l" if not _known(m.group(1)) and m.group(1).lower() + "l" in _WORDS else m.group(0), line)
    if on("X45"):
        m = re.match(r"^(.* )?([a-z]{3,})t$", line)
        if m and (m.group(2) in _HOT or m.group(2) in ("you", "love", "bed")) and not _known(m.group(2) + "t"):
            line = (m.group(1) or "") + m.group(2) + "!"
        line = re.sub(r"\b(with|for|to|about|miss|call|text|love|like|from) met$", r"\1 me!", line)
    return line


_SMILE_LEFT = re.compile(r"(?<=[A-Za-z!?.]{2}) ?\)(?= [a-z]|$)")


def _smiles(lines, run):
    """A ) with no ( anywhere near it is a smile that lost its eyes."""
    if not run.on("X50"):
        return lines
    out = []
    for i, ln in enumerate(lines):
        if ln.count(")") == 1 and "(" not in ln and "[" not in ln and not any("(" in x for x in lines[max(0, i - 4):i]) and len(re.findall(r"[A-Za-z']{2,}", ln)) >= 2 and not re.search(r"[:;=8xXB'^\-.]\)|\)[:;=]|\d\)", ln):
            ln = _SMILE_LEFT.sub(" :)", ln, 1)
        out.append(ln)
    return out


def _kept_word(tok, run):
    """Is this short token a word with a bracket or a smiley on it, and not a scrap of an avatar?"""
    if run.on("X80") and _EMO_MORE.match(tok):
        return True
    if run.on("X82") and re.match(r"^[A-Za-z']{1,12}[:;=]-?[)(DP]+[A-Za-z']{0,12}[.,!?]*$", tok):
        return True
    m = re.match(r"^\(([A-Za-z']{1,4})$|^\(?([A-Za-z']{1,4})\)[.,!?]?$", tok) if run.on("X81") else None
    w = (m.group(1) or m.group(2)) if m else ""
    return w == "I" or len(w) >= 2 and _known(w)


def _twin_letter(low):
    """stil -> still: one of the letters was really two."""
    return set(f for f in (low[:i] + low[i] + low[i:] for i in range(1, len(low))) if f in _WORDS and (len(low) >= 5 or f in _HOT))


def _thin_lost(low):
    """tonght -> tonight, frst -> first: only everyday words, or long ones."""
    return set(f for f in (low[:i] + c + low[i:] for i in range(1, len(low)) for c in "ilrt") if f in _WORDS and (f in _HOT and len(f) >= 5 or len(f) >= 7))


def _thin_extra(low):
    """alwarys -> always, carreer -> career."""
    if low[-3:] == low[-1] * 3:
        return set()                                                      # calll: stretched on purpose
    out = set(low[:i] + low[i + 1:] for i in range(1, len(low) - 1) if low[i] in "iltrf")
    twice = set(low[:i] + low[i + 1:] for i in range(1, len(low) - 1) if low[i] == low[i - 1])
    return set(f for f in out if f in _HOT and len(f) >= 4) | set(f for f in twice if f in _WORDS and len(f) >= 5)


_RARE_MIX = {"X72": (("f", "l"),), "X73": (("n", "h"),), "X74": (("n", "ri"),), "X75": (("e", "i"),), "X76": (("a", "i"),), "X77": (("t", "i"),), "X78": (("j", "l"),), "X79": (("a", "e"),)}


def _found_more(low, run):
    """For a word nothing else explained. When two everyday words fit equally well (nght: night, right) it is left alone."""
    if low.capitalize() in _NAMES or low.capitalize() in _NAMES_OK:
        return set()
    got = set(f for f in _found(low, _RARE_MIX, run) if f in _HOT or len(f) >= 6 and low not in ("yout", "sayt"))
    for rule, find in (("X15", _twin_letter), ("X16", _thin_lost)):
        if run.on(rule):
            got |= find(low)
    if run.on("X17") and len(low) >= 5:
        got |= _thin_extra(low)
    return got


_N1 = r"[A-Z][\w'\-]*(?: [A-Z][\w'\-]*)?"
_FURNITURE_3 = (
    ("C79", re.compile(r"^(?:It'?s a [Mm]atch|You matched|You (?:both )?liked each other|You and %s (?:both )?liked each other|Matched (?:on [A-Z]\w+.*|with %s|\d+ \w+ ago)|You matched on [A-Z]\w+.{0,20})[!.]?$" % (_N1, _N1)), False, "match note"),
    ("C80", re.compile(r"^(?:%s liked your|You liked %s's|Liked your) (?:photo|profile|prompt|answer|video|story|voice prompt)$" % (_N1, _N1)), False, "like note"),
    ("C81", re.compile(r"^(?:Their [Tt]urn|Your [Mm]ove|Expires in \d+ \w+|Match expires .{1,24}|\d{1,2} (?:hours?|hrs?|mins?|minutes?|days?) left(?: to (?:reply|respond|message))?)$"), False, "turn label"),
    ("C82", re.compile(r"^(?:Say (?:hi|hello|hey|something) to %s|Say something nice|Send (?:a|an) (?:wave|like|icebreaker|opener|compliment)|Break the ice|Start the chat with %s|Send %s a message)[!.]?$" % (_N1, _N1, _N1)), False, "say-hi prompt"),
    ("C83", re.compile(r"^(?:Send a message|Send a chat|Start a message|Enter message|Type something|Add a message|Write a reply|Reply|Message %s|Reply to %s)(?:\.\.\.)$|^(?:Send a message|Send a chat|Start a message|Enter message)$" % (_N1, _N1)), False, "typing box"),
    ("C84", re.compile(r"^(?:Less than )?(?:a|\d{1,3}) (?:miles?|mi|km|kilometers?) (?:away|from you)$"), True, "distance line"),
    ("C85", re.compile(r"^(?:(?:Photo|ID|Selfie|Profile|Phone) [Vv]erified|Verified(?: [Pp]rofile)?)$"), False, "verified badge"),
    ("C86", re.compile(r"^(?:Interested in (?:dating|friendship|men|women|chatting|a relationship)|(?:Looking|Here) for (?:a |an )?[\w -]{3,40}|Compatibility.{0,20}|Open to (?:kids|short|long).{0,24})$"), True, "profile fact"),
    ("C87", re.compile(r"^(?:See who (?:likes|liked) you|Upgrade to .{2,30}|(?:Get|Go|Try) (?:Premium|Gold|Plus|Platinum)|Unlock .{2,30})[!.]?$"), False, "advert"),
    ("C88", re.compile(r"^(?:(?:See )?[Ss]afety (?:[Tt]ips|[Cc]enter)|(?:Block|Unmatch) and report|Report and (?:unmatch|block)|Share (?:[Dd]ate|[Mm]y [Dd]ate|[Dd]ate [Pp]lans))$"), False, "safety button"),
    ("C89", re.compile(r"^(?:%s wants to send you a message|If you (?:accept|reply),? (?:they|%s)(?:'ll| will) .*|Do you want to let %s send you messages.*|Someone new wants to chat|Message [Rr]equests?)[.?]?$" % (_N1, _N1, _N1)), False, "message request"),
    ("C90", re.compile(r"^(?:You're now friends(?: on Facebook)?|You are now (?:friends|connected)(?: on \w+)?|%s accepted your (?:message|friend) request|You accepted %s's (?:message|friend) request)[.!]?$" % (_N1, _N1)), False, "system note"),
    ("C91", re.compile(r"^(?:(?:RCS|iMessage|SMS|Text Message) ?[\u00b7|-] ?)?(?:[Ee]nd-to-[Ee]nd )?[Ee]ncrypted(?: chat| conversation)?$"), False, "encryption notice"),
    ("C92", re.compile(r"^[Ll]ast (?:seen|active) (?:recently|today|yesterday|just now|at |on |\d|within ).{0,30}$|^[Ll]ast (?:seen|active) (?:recently|today|yesterday|just now)$|^Active recently$|^Online now$"), False, "activity"),
    ("C93", re.compile(r"^(?:Seen|Opened|Received|Delivered|Read) (?:just now|\d{1,2} ?[mhdw](?: ago)?|a (?:minute|while) ago|to (?:Mac|iPad|iPhone|Watch))$|^(?:Opened|Received)$"), False, "receipt"),
    ("C94", re.compile(r"^(?:%s|You) (?:liked|loved|laughed at|emphasized|disliked|questioned|reacted \S{1,8} to) (?:a message|an image|a photo|your message|%s's message)\.?$" % (_N1, _N1)), False, "reaction"),
    ("C96", re.compile(r"^(?:Ask Meta AI.{0,16}|Meta AI|Write with AI|Smart [Rr]eply|Suggested [Rr]epl(?:y|ies)|Help me write|Draft with AI|Writing Tools|Summarize|Rewrite)$"), False, "ai button"),
    ("C97", re.compile(r"^(?:\.\.\. ?)?(?:See|Show|Load|View) (?:more|less|earlier messages|more messages|previous messages|More Messages|More|Less)$|^(?:Tap to reveal|Tap for more info|View (?:[Cc]ontact|[Pp]rofile|[Dd]etails|in Messenger)|See profile)$"), False, "button"),
    ("C98", re.compile(r"^(?:(?:View|Show|Hide) transcription|Transcribe|Transcription (?:unavailable|failed)|(?:0\.5|1|1\.5|2)x)$"), False, "voice control"),
    ("C99", re.compile(r"^(?:Vanish mode (?:is )?(?:on|off)|Swipe up to turn (?:on|off) vanish mode|This chat is protected.{0,60})\.?$"), False, "vanish-mode note"),
    ("D03", re.compile(r"^Send Later$|^Scheduled(?: for .{3,30}| message)?$|^.{4,30} \(Send Later\)$"), False, "send-later label"),
    ("D04", re.compile(r"^Check In(?:: .{2,24}| (?:ended|started|cancelled|canceled))?$|^%s's Check In .{2,30}$" % _N1), False, "check-in card"),
    ("D05", re.compile(r"^(?:Turn on [Nn]otifications|Don't Allow|Allow (?:Notifications|Once|While Using App)|\"?\w+\"? Would Like to Send You Notifications)$"), False, "phone prompt"),
    ("D06", re.compile(r"^(?:SOS only|No SIM|5G ?\+|5GUC|5G UW|LTE\+|VPN|Low Battery|Low Power Mode|\d{1,2}% of battery remaining\.?|Airplane Mode)$"), False, "network"),
)
_RE_D01 = re.compile(r"^(?:No answer|Call declined|(?:Declined|Outgoing|Incoming|Canceled|Cancelled) (?:audio |video |voice )?call|Call (?:failed|ended))$")
_RE_D02 = re.compile(r"^\d{1,2} (?:Photos?|Videos?|Attachments|Items|Voice Messages)$")
_RE_SHOT = re.compile(r"^(?:%s|You) took a screenshot[.!]?$" % _N1)
_TABS = frozenset("home friends marketplace notifications menu video profile matches likes explore chats stories people calls dating gaming reels feeds".split())
_KEYS = frozenset("space return 123 abc paste autofill selectall dictation emoji gif next done undo go search".split())
_REQUEST = frozenset("accept decline delete block ignore report".split())
_GROUPS_3 = (("C89", _REQUEST, 2, ("accept", "decline"), "request buttons"), ("D07", _TABS, 3, ("marketplace", "notifications", "menu", "explore", "likes", "dating", "reels"), "tab bar"), ("D08", _KEYS, 2, ("space", "return", "123", "autofill"), "keyboard"))


def _furniture_3(line, run, top, inbox):
    on = run.on
    for rule, rx, only_top, why in _FURNITURE_3:
        if on(rule) and (top or not only_top) and rx.match(line):
            return why
    if inbox:
        return None
    if on("D01") and _RE_D01.match(line):
        return ("call", line)
    if on("D02") and _RE_D02.match(line):
        return ("attach", line)
    if on("C99") and _RE_SHOT.match(line):
        return ("note", line)
    if on("C95"):
        m = re.match(r"^(\S{1,4}) (\d{1,2})$", line)
        if m and ord(m.group(1)[0]) > 0x2190:
            return "reaction"
    return None


def _button_rows(pre, run):
    """Words that are buttons only when several of them stand together."""
    for rule, words, need, sure, why in _GROUPS_3:
        if run.on(rule):
            at = [i for i, p in enumerate(pre) if p[0] == "msg" and _key(p[1]) in words]
            near = [i for i in at if any(j != i and abs(j - i) <= need + 1 for j in at)]
            seen = set(_key(pre[i][1]) for i in near)
            if len(seen) >= need and seen & set(sure):
                for i in near:
                    pre[i] = ("drop", pre[i][1], why)


# ---------------------------------------------------------------- 2.3: phone numbers in odd shapes
_RE_P15 = re.compile(r"(?<![\w.])[\[{(<] ?(\d{3}) ?[\]})>](?= ?[-.]? ?\d{3} ?[-. ] ?\d{4}(?!\d))")
_RE_P16 = re.compile(r"(?<![\d$.,:/_-])(\d{3})( ?[_.,:;=~\u00b7 -] ?)(\d{3})( ?[_.,:;=~\u00b7 -] ?)(\d{4})(?![\d_/:%-]|[.,]\d)")
_RE_P17 = re.compile(r"\b((?:number(?:'s| is)?|text me(?: at)?|call me(?: at)?|cell(?:'s| is)?|phone(?:'s| is)?|reach me at|hit me up(?: at)?|digits(?: are)?)\W{1,3})(\(?\d(?:[ ().-]{0,2}\d){9,10})(?!\d)", re.I)
_RE_P18 = re.compile(r"(?<![\w.\-*])(?:\d ?[-.*_/] ?){9,10}\d(?![\w*]|[-./]\d)")
_RE_P19 = re.compile(r"(\d{3}[-. ]\d{4})(x|ext\.?)(?=\d{1,5}\b)", re.I)
_RE_P14 = re.compile(r"(?<![\d\-.(/:$])(?:\(\d{3}\) ?|\d{3}[-. ])(?:\d{2,4})[-. ]\d{3,5}(?![\d/:%]|-\d)")
_RE_ABOUT_PHONE = re.compile(r"\b(?:number|call|text|cell|phone|reach me|digits|hit me up|hmu)\b", re.I)


def _odd_numbers(t, run):
    """Rewrites a number in an odd shape as 225-555-0142, so the finder and the reader both see it."""
    if _fp is None or sum(c.isdigit() for c in t) < 10:
        return t
    on = run.on

    def pretty(d):
        return "%s-%s-%s" % (d[-10:-7], d[-7:-4], d[-4:]) if _fp._nanp(d) else ""
    if on("P19"):
        t = _RE_P19.sub(r"\1 \2", t)
    if on("P15"):
        t = _RE_P15.sub(lambda m: m.group(0) if m.group(0)[0] == "(" and m.group(0)[-1] == ")" else "(%s)" % m.group(1), t)
    if on("P18"):
        t = _RE_P18.sub(lambda m: pretty(re.sub(r"\D", "", m.group(0))) or m.group(0), t)
    if on("P16"):
        def mixed(m):
            a, b = m.group(2).strip(), m.group(4).strip()
            if a in ("-", ".", "") and b in ("-", ".", ""):
                return m.group(0)                                      # the finder reads these by itself
            return pretty(m.group(1) + m.group(3) + m.group(5)) or m.group(0)
        t = _RE_P16.sub(mixed, t)
    if on("P17"):
        def spaced(m):
            if _fp.find_phones(m.group(2)):
                return m.group(0)
            d, area = re.sub(r"\D", "", m.group(2)), re.search(r"\((\d{3})\)", m.group(2))
            if len(d) == 11 and not re.match(r"1[ .(-]", m.group(2)) or area and area.group(1) != d[-10:-7]:
                return m.group(0)                                      # "14 (225) 55-0142" is a number with a digit missing, not 422-555-0142
            new = pretty(d)
            return m.group(1) + new if new else m.group(0)
        t = _RE_P17.sub(spaced, t)
    return t


def _short_number(t, run):
    """A phone number that lost or gained a digit: worth a look at the picture, never a guess."""
    if not run.on("P14") or _fp is None or not _RE_ABOUT_PHONE.search(t) or _fp.find_phones(t, ocr=True):
        return []
    return [m.group(0) for m in _RE_P14.finditer(t) if len(re.sub(r"\D", "", m.group(0))) in (9, 11) and m.group(0)[:1] != "1"]


def _twins(numbers, run):
    """Two numbers that differ in one digit are often one number read twice."""
    d = [re.sub(r"\D", "", n["number"])[-10:] for n in numbers]
    return run.on("P20") and any(len(a) == len(b) == 10 and sum(x != y for x, y in zip(a, b)) == 1 for i, a in enumerate(d) for b in d[i + 1:])


# ---------------------------------------------------------------- who sent what, from OCR Plus (its --json result)
def _alike(a, b):
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if min(len(a), len(b)) >= 4 and (a in b or b in a):
        return 0.6 + 0.35 * min(len(a), len(b)) / float(max(len(a), len(b)))
    return _how_near(a, b)


def tidy_plus(plus):
    """OCR Plus's result with anything that is not in its usual shape left out, so a damaged file cannot stop the run."""
    rows = lambda x: [r for r in x if isinstance(r, dict)] if isinstance(x, list) else []
    text = lambda r, *keys: dict(r, **dict((k, r[k]) if isinstance(r.get(k), str) else (k, "") for k in keys))
    chats = [dict(c, messages=[text(m, "side", "text", "ts", "file") for m in rows(c.get("messages"))]) for c in rows(plus.get("chats"))]
    return dict(plus, chats=chats, inbox=[text(r, "person", "preview", "when") for r in rows(plus.get("inbox"))])


def with_sides(res, files, plus):
    """[(who, when, words, sure)] in the order the bubbles stand on the screen. Who and order come from OCR Plus, which sees the picture;
    the words come from this script's text when both read the same bubble."""
    want = set(files)
    seen = [m for c in plus.get("chats") or [] for m in c.get("messages") or [] if m.get("file") in want and m.get("text") and str(m.get("side") or "").upper() not in ("", "SYSTEM", "TIME")]      # a lone emoji or photo counts: it can be the last word
    mine = [t for k, t in res["items"] if k == "msg"]
    if not seen:
        return []
    keys = [_key(m["text"].replace("[emoji]", "")) for m in seen]
    got = [[] for _ in seen]
    loose = []
    for t in mine:
        k = _key(t.replace("[emoji?]", ""))
        best = max(range(len(seen)), key=lambda i: (_alike(k, keys[i]), -len(got[i])))
        if _alike(k, keys[best]) >= 0.6 and not (len(k) > 1.5 * len(keys[best]) and sum(1 for q in keys if len(q) >= 4 and q in k) >= 2):
            got[best].append(t)
        elif k and not any(len(q) >= 4 and q in k for q in keys):
            loose.append(t)
    out = []
    for m, parts in zip(seen, got):
        side = str(m.get("side") or "").upper()
        who = "HER" if side == "HER" else "ME" if side else "?"
        words = " ".join(parts)
        if not words or len(_key(words)) < 0.5 * len(_key(m["text"])):
            words, sure = m["text"], not m.get("needs_review")
        else:
            sure = True
            if m["text"].rstrip().endswith("[emoji]") and "[emoji" not in words:
                words += " [emoji]"
        out.append((who, str(m.get("ts") or ""), words, sure))
    out += [("?", "", t, False) for t in loose]
    return out


def name_hidden(rows, plus):
    """Fill in rows that only say Chat with the name OCR Plus matched by photo. Returns how many."""
    n = 0
    for r in rows:
        if r["name"] not in ("", "Chat"):
            continue
        p = _key(re.sub(r"^You: ", "", r["preview"]).rstrip("."))
        hits = set(x.get("person") for x in plus.get("inbox") or [] if x.get("person") and x.get("when") == r["when"] and p and _key(str(x.get("preview") or "").rstrip(".")) == p)
        if len(hits) == 1:
            r["name"] = hits.pop() + " (matched by photo)"
            n += 1
    return n


def _line_fix(line, run):
    """Word-level repairs on one line."""
    on = run.on
    if on("A24"):
        line = re.sub(r" {2,}", " ", line)
    if on("A25"):
        line = line.strip()
    if on("A27"):
        line = re.sub(r"\.(?: \.){2,}", "...", line)
    line = _real_before(line, run)
    line = _RE_TM.sub(lambda m: _fix_time(m, run), line)
    line = _spacing(_words_before(line, run), run)
    words = len(re.findall(r"[A-Za-z']{2,}", line))
    if words >= 2:
        if on("A16"):
            line = re.sub(r"(?<!\S)\|(?= [a-z']|$)", "I", line)
        if on("A17"):
            line = re.sub(r"(?<!\S)l(?!\S)", "I", line)
    if on("J07"):
        line = re.sub(r"\bl('(?:m|ll|ve|d)\b)", r"I\1", line)
    if on("J08"):
        line = re.sub(r"(?:(?<=^)|(?<=[.!?] ))l(t's|t|s|n|f)\b", r"I\1", line)
    if on("J09"):
        line = re.sub(r"\b(I'(?:m|ll|ve))(?=[A-Za-z])|\b(I'd)(?=[A-Z])", lambda m: (m.group(1) or m.group(2)) + " ", line)
    if on("A19"):
        line = " ".join(re.sub(r"^([A-Za-z]+(?:0+[A-Za-z]+)+)(?=[.,!?]*$)", lambda m: m.group(1).replace("0", "o"), t) for t in line.split(" "))
        line = re.sub(r"(?<![\w])([A-Za-z]*[oO])(0{2,})(?![\w])", lambda m: m.group(1) + "o" * len(m.group(2)), line)
    if on("J04"):
        line = " ".join(t if re.search(r"[/@]|www\.", t) else re.sub(r"(?<=[a-z]{2})([.!?])(?=[A-Z][a-z])", r"\1 ", t) for t in line.split(" "))
    if on("A23"):
        line = re.sub(r"(?<=\w) ([,.!?;:])(?=\s|$)", r"\1", line)
    return _tail_day(_ages(_real_after(_words_after(line, run), run), run), run)


def _strip_junk(line, run):
    toks = line.split(" ")
    if run.on("A28"):
        while len(toks) > 1 and _is_junk_token(toks[0]) and not _kept_word(toks[0], run):
            toks.pop(0)
    if run.on("A29"):
        while len(toks) > 1 and _is_junk_token(toks[-1]) and not _kept_word(toks[-1], run):
            toks.pop()
    return " ".join(toks)


def _time_mark(line, run):
    for rid, rx in (("T05", _RE_T05), ("T06", _RE_T06), ("T07", _RE_T07), ("T08", _RE_T08), ("T09", _RE_T09), ("T10", _RE_T10), ("T19", _RE_T19)):
        if run.on(rid) and rx.match(line):
            return re.sub(r",? at ", " ", line) if run.on("T12") else line
    return None


def _chrome(line, raw, idx, run, full=None, inbox=False, many=True, top=None, screen=False, after_box=False):
    """Reason this line is screen furniture, a ('call'|'attach', text) mark, or None for a message."""
    on = run.on
    k = _key(line)
    full = line if full is None else full
    top = (idx == 0) if top is None else top
    if on("C30") and k.startswith("imagelabels"):
        return "image labels"
    if on("C31") and screen and re.match(r"^\d{1,3}$", line) and int(line) <= 100 and (idx <= 5 or inbox or after_box):
        return "battery"
    if on("C35") and not top and screen and idx <= 5 and re.match(r"^\d{1,2}:\d{2}(?: \d)?$", line):
        return "status bar"
    if on("C01") and top and many and re.match(r"^\d{1,2}:\d{2}(?!\s?[AaPp][Mm])(?!\d).{0,18}$", line) and not re.search(r"[A-Za-z]{3,}", line):
        return "status bar"
    if on("C02") and idx <= 2 and re.match(r"^\d{1,3}\s?%$", line):
        return "battery"
    if on("C03") and idx <= 3 and re.match(r"^(?:5G|5GE|LTE|4G|3G|Wi-?Fi|SOS|No Service|AT&T|Verizon|T-Mobile)(?:\s(?:5G|LTE|Wi-?Fi|UC))*$", line, re.I):
        return "network"
    if on("C04") and ("writeamessage" in k or "typeamessage" in k or k in ("message", "imessage", "textmessage", "textmessagerc", "textmessagercs", "textmessagesms") or line == "Aa"):
        return "typing box"
    if on("C05") and (k in ("delivered", "read", "sent", "seen", "notdelivered", "sentastextmessage", "deliveredquietly", "sending") or re.match(r"^(?:Read|Seen|Delivered|Sent)\s+(?:%s|Yesterday|%s|\d{1,2}/\d{1,2}/\d{2,4})$" % (_TIME, _DOW), line)):
        return "receipt"
    if on("C06") and k == "edited":
        return "edited label"
    if on("C07") and ("chathereuntilyou" in k or "reportanyonewhoasksfor" in k or "moneyorsensitiveinfo" in k or "seesafetytips" in k):
        return "safety banner"
    if on("C08") and ("wonderinghowtostarttheconversation" in k or k.startswith("somethingtosayabout")):
        return "starter hint"
    if on("C10"):
        big = [w for w in re.findall(r"[A-Za-z]+", line) if len(w) >= 3]
        rest = [w for w in line.split(" ") if re.sub(r"[^A-Za-z]", "", w) not in big]
        if 1 <= len(big) <= 2 and "".join(big).lower() in _TITLES and len(k) <= len("".join(big)) + 3 and not any(re.match(r"^[a-z]{2,}$", w) for w in rest):
            return "screen title"
    if on("C11") and re.match(r"^yourtur.?$", k):
        return "your turn badge"
    if on("C12") and (re.match(r"^Active (?:now|today|yesterday|\d+\s?[mhd] ago|\d+ (?:minutes?|hours?|days?) ago)$", line, re.I) or k == "online"):
        return "activity"
    if on("C13") and ("youcannowmessageandcalleachother" in k or "yourenowconnectedonmessenger" in k or k.startswith("youmatchedwith") or k in ("newmatch", "sayhitoyournewmatch", "youarenowconnected")):
        return "system note"
    if on("C33") and (re.match(r"^You and [A-Z][\w' -]{0,30} mat[a-z]{3,6}[!.]?$", line) or re.match(r"^[A-Z][\w' -]{0,30} smiled and you sent a heart\.?$", line)):
        return "system note"
    if on("C14"):
        if re.match(r"^Missed (?:audio |video )?call$", line, re.I) or re.match(r"^(?:Audio|Video) call$", line, re.I):
            return ("call", line)
        if k in ("callback", "callagain"):
            return "call button"
    if on("C15") and (re.match(r"^(?:Liked|Loved|Laughed at|Emphasized|Disliked|Questioned) (?:\"|an image|a photo|a message|an attachment|a video)", line) or re.search(r"\breacted\b.*\bto your message$", line)):
        return "reaction"
    if on("C16") and k in ("taptoloadpreview", "taptodownload", "taptoview", "taptoretry"):
        return "tap label"
    if on("C17") and k in ("qwertyuiop", "asdfghjkl", "zxcvbnm", "123spacereturn", "spacereturn", "abcspacereturn"):
        return "keyboard"
    if on("C19") and k in ("translate", "seetranslation", "seeoriginal"):
        return "translate label"
    if on("C25") and k in ("report", "block", "unmatch", "viewprofile", "mute"):
        return "menu word"
    if on("C27") and re.match(r"^(?:MESSENGER|MESSAGES|DATING|FACEBOOK)\s+(?:now|\d+\s?[mh] ago)$", line):
        return "notification header"
    if on("C28") and k in ("photo", "sticker", "gif", "voicemessage", "audiomessage", "keptaudiomessage", "attachment1image", "video"):
        return ("attach", line)
    if on("C26") and len(raw) <= 5 and re.match(r"^[\u00a9\u00ae@&e=() ]+$", raw) and re.search(r"[\u00a9\u00ae@]", raw):
        return ("emoji", "[emoji?]")
    if not re.search(r"[A-Za-z0-9]", line):
        if re.match(r"^[?!]+$", line) or _EMOTICON.match(line) or on("X80") and _EMO_MORE.match(line.replace(" ", "")) or any(ord(c) > 0x2190 for c in line):
            return None
        if on("C21"):
            return "no letters or digits"
        return None
    if on("C22") and not inbox:
        toks = [t for t in full.split(" ") if t]
        junk = sum(1 for t in toks if not _EMOTICON.match(t) and t not in ("-", "\u00b7") and (all(c in _JUNK_CH or ord(c) > 0xa0 and not c.isalnum() for c in t) and not re.match(r"^[.?!,]+$", t)))
        single = sum(1 for t in toks if len(t) == 1 and t.isalpha() and t not in "aAI")
        words = [re.sub(r"[^A-Za-z]", "", t) for t in toks]
        words = [w for w in words if w]
        longest = max([len(w) for w in words] or [0])
        avg = sum(len(w) for w in words) / float(len(words)) if words else 0
        sense = sum(1 for w in words if len(w) >= 2 and _known(w) or w in ("I", "a", "u"))                       # "* Am on my way" is short words all known, not a scrap of a photo
        if longest < 5 and not re.search(r"\d{3}", full) and not (len(words) >= 3 and sense >= 0.75 * len(words)):
            if len(toks) >= 3 and junk >= 1 and (junk + single) * 2 >= len(toks):
                return "photo noise"
            if len(toks) >= 5 and junk >= 1 and len(words) >= 4 and avg <= 2.4:
                return "photo noise"
            # a scrap of two or three letters with symbol junk after it (never a short reply with an avatar mark before it)
            if junk >= 1 and len(_key(line)) <= 3 and toks and _is_junk_token(toks[-1]) and not _is_junk_token(toks[0]) and not re.match(r"^\d+$", _key(line)):
                return "photo noise"
    return None


def _flags(messages, run):
    on = run.on
    flags = []

    def add(f):
        if f not in flags:
            flags.append(f)
    for msg in messages:
        if on("S02") and _fp is not None:
            app = _fp.off_app_push(msg)
            if app:
                add("asks to move to " + app)
        if on("S03") and _RE_MONEY.search(msg):
            add("mentions gift cards, payment apps or crypto")
        if on("S04") and _RE_CODE_ASK.search(msg):
            add("asks for a code")
        if on("S06") and _RE_URL.search(msg):
            add("has a link")
        if on("S07") and _RE_EMAIL.search(msg):
            add("has an email address")
        if on("S08"):
            m = _RE_SOCIAL.search(msg)
            if m:
                name = (m.group(1) or m.group(2)).lower()
                add("asks to move to " + ("Snapchat" if name.startswith("snap") else "Instagram"))
        if on("S09") and _RE_SCAM.search(msg):
            add("romance-scam wording")
    _flags_2(messages, run, add)
    _flags_3(messages, run, add)
    return flags


def _looks_code(msg):
    s = _RE_BENIGN_CODE.sub(" ", msg)
    return any(p.search(s) for p in _RE_CODE)


def _name_from(line):
    if re.match(r"^[A-Z][a-z]+(?: [A-Z][a-z]+)?$", line):
        return line
    caps = re.findall(r"\b[A-Z][a-z]{2,}\b", line)
    return " ".join(caps[-2:]) if len(caps) >= 2 and re.search(r"\b%s %s\b" % (re.escape(caps[-2]), re.escape(caps[-1])), line) else (caps[-1] if caps else "")


def _preview_clean(preview, run):
    """Drop symbol scraps OCR leaves in front of an inbox preview, and tidy what an emoji turned into.
    Only tokens holding a symbol are dropped: short all-letter tokens may be real words (ur, wyd, bet)."""
    if preview.endswith("[emoji?]"):
        return preview
    toks = preview.split(" ")
    cut = 0
    while cut < 2 and len(toks) - cut >= 2:
        t = toks[cut]
        if t in (".", ",") or t[:1] in "'\"" and len(t) <= 3 or len(t) <= 3 and t != "You:" and not _EMOTICON.match(t) and re.search(r"[^A-Za-z0-9'.,!?:]", t[:-1] + (t[-1] if t[-1] not in ".,!?:" else "")) is not None:
            cut += 1
        else:
            break
    toks = toks[cut:]
    while len(toks) > 1 and _is_junk_token(toks[-1]):
        toks.pop()
    out = re.sub(r"(?<=[A-Za-z!?.])[\]\[)(}{|\\<>]+$", "", " ".join(toks))
    m = re.match(r"^You:\s*(.*)$", out)
    if m and len(m.group(1)) <= 4 and not re.search(r"[A-Za-z]{3,}", m.group(1)) and not re.search(r"\d", m.group(1)):
        out = "You: [emoji?]"
    return out


def _has_number(t):
    return _fp is not None and bool(_fp.find_phones(t, ocr=True)) or bool(_RE_PARTIAL.search(t))


def _own_keys(own):
    keys = set()
    for o in own or ():
        d = re.sub(r"\D", "", str(o))
        if d and _fp is not None:
            keys.add(_fp.key_of(d))
    return keys


# ----------------------------------------------------------------------------------- clean
def clean(text, off=(), own=()):
    """Clean one screenshot's OCR text. Returns a dict (see --json)."""
    run = _Run(off)
    on = run.on
    if not isinstance(text, str):
        text = ""
    disguised = run.on("S27") and _disguised(text)
    text = _chars(text, run)
    google = bool(re.search(r"(?m)^\s*Image labels:", text))             # the text Google Drive reads off a picture
    head = [ln.strip() for ln in text.replace("\r", "\n").split("\n") if ln.strip()]
    whole = google or on("M42") and len(head) >= 4 and any(re.match(r"^\d{1,2}:\d{2}(?![ \d]*[AaPp][Mm])(?: \d)?\D{0,18}$", ln) for ln in head[:3]) and (
        any(re.match(r"^\\?[<\u2039\u304f\u276e]$", ln) for ln in head[:5]) or any(re.match(r"^(?:Write|Type) a message", ln, re.I) for ln in head[-4:]))
    if google and on("A30"):
        text = re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", text)
    raw_lines = [ln for ln in text.split("\n")]
    lines_in = sum(1 for ln in raw_lines if ln.strip())
    res = {"version": VERSION, "kind": "text", "name": "", "location": "", "items": [], "rows": [], "numbers": [], "partial_numbers": [],
           "flags": [], "your_turn": False, "badges": 0, "names_missing": 0, "dropped": run.dropped, "stats": {}}

    # pass 1: per-line repair and classification
    pre = []                                             # (kind, text, raw)
    fixed = _smiles([_line_fix(ln, run) for ln in raw_lines if ln.strip()], run)
    inboxish = sum(1 for ln in fixed if _RE_TAIL_CLOCK.search(ln) or _RE_TAIL_AGE.search(ln)) >= 3 or any(_key(ln) in ("matches", "conversations") or _key(ln).startswith(("matches", "conversations")) and len(_key(ln)) <= 15 for ln in fixed[:6])
    emoji_row = re.compile(r"^(?:[^A-Za-z0-9\s\u00b7.\-]{1,3}|[\u00a9\u00ae@&][a-z&]?)\s[\u00b7\-]\s?(%s|%s|\d{1,2}\s?[mhdw]|Just now|Yesterday)$" % (_TIME, _DOW), re.I)
    idx = -1
    young, head_num, fresh = False, None, True
    for raw in raw_lines:
        if not raw.strip():
            continue
        idx += 1
        raw_s = raw.strip()
        if on("C32") and idx <= 3 and raw_s in _ARROWS:
            pre.append(("drop", raw_s, "back arrow"))
            continue
        line = fixed[idx]
        header = idx <= 2 and re.match(r"^\(?[<\u2039]\)?\s", raw_s)
        stripped = _strip_junk(line, run)
        if on("C33"):
            sm = re.match(r"^([A-Z][\w' -]{0,30} smiled and you sent a heart\.) (?=[A-Z].* is located in )", stripped)
            if sm:
                pre.append(("drop", sm.group(1), "system note"))
                stripped = stripped[sm.end():]
        m = re.match(r"^(.{1,40}?) is located in (.+?)\.?$", stripped) if on("C09") else None
        if not m and on("C09") and on("M30") and "ocated" in stripped:
            m = _RE_LOC_LOOSE.match(stripped)
            if m and not re.match(r"^[A-Z]", m.group(1)):
                m = None
        if m:
            res["name"] = m.group(1).strip()
            if on("M05"):
                res["location"] = _fix_town(_fix_state(m.group(2).strip()) if on("M31") else m.group(2).strip(), run)
            pre.append(("drop", stripped, "location line"))
            continue
        if header and on("M04") and not res["name"]:
            nm = _name_from(stripped)
            if nm and _key(nm) not in _TITLES:
                res["name"] = nm
                pre.append(("drop", stripped, "header"))
                continue
        em = emoji_row.match(line.strip()) if inboxish else None
        if em:
            pre.append(("msg", "[emoji?] \u00b7 " + em.group(1), raw_s))
            continue
        lone = None
        if fresh:                                            # still above the first bubble; a lone name does not count as one
            said = [i for i, p in enumerate(pre) if p[0] in ("msg", "time")]
            lone = len(said) == 1 and pre[said[0]][0] == "msg" and re.match(r"^%s$" % _NAME, pre[said[0]][1])
            fresh = len(pre) < 40 and (not said or bool(lone))
        if on("C58") and idx <= 3 and re.match("^[\u25c0\u25c4\u25c2\u23f4] ?\\w+", raw_s):
            pre.append(("drop", raw_s, "back-to-app label"))
            continue
        if not inboxish and fresh:
            mb = re.match(r"^Maybe: (%s)$" % _NAME, stripped) if on("M26") else None
            ag = re.match(r"^(%s), (\d{2})$" % _NAME, stripped) if on("M32") and not res["name"] and len(fixed) >= 3 else None
            if mb or ag:
                res["name"] = (mb or ag).group(1)
                if ag and int(ag.group(2)) < 18 and on("S17"):
                    young = True
                pre.append(("drop", stripped, "header"))
                continue
            lv = re.match(r"^Lives in ([A-Z][\w .'-]+(?:, [A-Z][a-z]+(?: [A-Z][a-z]+)?)?)$", stripped) if on("M27") else None
            if lv:
                res["location"] = res["location"] or lv.group(1)
                if lone and not res["name"]:
                    res["name"] = pre[said[0]][1]
                    pre[said[0]] = ("drop", res["name"], "header")
                pre.append(("drop", stripped, "profile card"))
                continue
            if on("M29") and _fp is not None and idx <= 4 and len(fixed) >= 3 and re.match(r"^\+?1?[ .\-]*\(?\d{3}\)?[ .\-]*\d{3}[ .\-]*\d{4}$", stripped) and _fp.find_phones(stripped):
                head_num = _fp.find_phones(stripped)[0]
                pre.append(("drop", stripped, "header"))
                continue
        if on("C51") and pre and pre[-1][0] in ("call", "attach") and _RE_C51.match(stripped):
            pre[-1] = (pre[-1][0], pre[-1][1] + ", " + stripped, pre[-1][2])
            continue
        stripped = _time_norm(stripped, run)
        tm = _time_mark(stripped, run)
        if tm is not None:
            pre.append(("time", tm, raw_s))
            continue
        if inboxish and on("C11") and re.match(r"^yourtur.?$", _key(stripped)):
            pre.append(("badge", stripped, raw_s))
            continue
        why = _furniture(stripped, run, pre[-1] if pre else None, fresh, inboxish) or _chrome(stripped, raw_s, idx, run, full=line.strip(), inbox=inboxish, many=len(fixed) >= 3, top=idx == 0 or (idx <= 2 and all(p[0] == "drop" and p[2] in ("back arrow", "no letters or digits") for p in pre)),
                      screen=(google or whole and not any(p[0] == "drop" and p[2] == "battery" for p in pre)) or inboxish, after_box=bool(pre) and pre[-1][0] == "drop" and pre[-1][2] == "typing box") or _misread_label(stripped, run, fresh, inboxish)
        if isinstance(why, tuple):
            pre.append((why[0], why[1], raw_s))
        elif why == "your turn badge" and inboxish and on("C72"):
            pre.append(("badge", stripped, raw_s))
        elif why:
            if why == "your turn badge":
                res["your_turn"] = True
            pre.append(("drop", stripped, why))
        else:
            pre.append(("msg", stripped, raw_s))

    if on("M15") and whole and not inboxish and not res["name"]:
        first = [i for i, p in enumerate(pre) if p[0] != "drop"][:1]
        if first and first[0] <= 3 and pre[first[0]][0] == "msg" and re.match(r"^[A-Z][a-z]+(?: [A-Z][a-z]+)?$", pre[first[0]][1]) and any(p[2] in ("status bar", "back arrow") for p in pre[:first[0]]):
            res["name"] = pre[first[0]][1]
            pre[first[0]] = ("drop", pre[first[0]][1], "header")
    if on("M17") and not res["name"]:
        for p in pre:
            hm = re.search(r"something to say about (.{1,40}?)'s profile", p[1]) if p[0] == "drop" else None
            if hm:
                res["name"] = hm.group(1).strip()
                break
    # the header line that repeats her name (above the location line)
    if on("C20") and res["name"]:
        want = _key(res["name"])
        for i, (kind, t, r) in enumerate(pre):
            if kind == "drop" and r == "location line":
                break
            if kind == "msg" and want and want in _key(t) and len(_key(t)) <= len(want) + 6:
                pre[i] = ("drop", t, "header")
    # her photo strip between the banner and the hint
    if on("C23"):
        ban = [i for i, p in enumerate(pre) if p[0] == "drop" and p[2] == "safety banner"]
        hint = [i for i, p in enumerate(pre) if p[0] == "drop" and p[2] == "starter hint"]
        if ban and hint and hint[0] > ban[-1]:
            for i in range(ban[-1] + 1, hint[0]):
                if pre[i][0] != "drop" and not _has_number(pre[i][1]):
                    pre[i] = ("drop", pre[i][1], "photo strip")
    if on("C34"):
        hint = [i for i, p in enumerate(pre) if p[0] == "drop" and p[2] == "starter hint"]
        for i in range(hint[0] if hint else 0):
            if pre[i][0] == "msg" and len(pre[i][1]) <= 40 and not _has_number(pre[i][1]):
                pre[i] = ("drop", pre[i][1], "photo strip")

    _button_rows(pre, run)
    if on("C66"):
        menu = [i for i, p in enumerate(pre) if p[0] == "msg" and _key(p[1]) in _MENU]
        if len(set(_key(pre[i][1]) for i in menu)) >= 3:
            for i in menu:
                pre[i] = ("drop", pre[i][1], "long-press menu")

    # screen kind
    tails = sum(1 for p in pre if p[0] == "msg" and (_RE_TAIL_CLOCK.search(p[1]) or _RE_TAIL_AGE.search(p[1])))
    loose = sum(1 for p in pre if p[0] in ("msg", "time") and (_RE_TAIL_BARE.search(" " + p[1]) or p[0] == "time"))
    titled = any(p[0] == "drop" and p[2] == "screen title" for p in pre)
    alone = sum(1 for p in pre if p[0] == "msg" and _RE_TIME_ONLY.match(p[1])) if on("M43") else 0
    if on("M01"):
        if tails >= 3 or (titled and (tails >= 1 or loose >= 2 or alone >= 2)):
            res["kind"] = "inbox"
        elif res["name"] or any(p[0] == "time" for p in pre) or any(p[0] == "drop" and p[2] in ("typing box", "safety banner", "receipt") for p in pre):
            res["kind"] = "chat"

    for kind, t, r in pre:
        if kind == "drop":
            run.drop(t, r)
    live = []
    for p in pre:
        if p[0] != "drop":
            live.append(p)
        elif p[2] == "typing box":
            live.append(("box", "", ""))

    if res["kind"] == "inbox" and on("M02"):
        _inbox(live, res, run)
    else:
        _chat(live, res, run)

    res["name"] = _fix_name(res["name"], run)
    res["items"] = _mend_numbers([(k, _spoken_numbers(t, run) if k == "msg" else t) for k, t in res["items"]], run)
    if on("M28") and not res["name"] and res["kind"] != "inbox":
        for k, t in res["items"]:
            who = re.search(r"\b(?:[Tt]his is|[Ii]t'?s|I'?m|I am|[Nn]ame is) ([A-Z][a-z]{2,})\b(?= .{0,20}\b(?:from|off|on)\b .{0,8}\b(?:facebook|fb|dating|messenger)\b)", t) if k == "msg" else None
            who = who or (re.search(r"\b(?:[Tt]his is|[Ii]t'?s|I'?m|I am|[Nn]ame is) ([A-Z][a-z]{2,}) (?:from|off|on) (?:[Ff]acebook|FB|[Ff]b|[Dd]ating|[Mm]essenger)\b", t) if k == "msg" else None)
            if who:
                res["name"] = who.group(1)
                break
    res["items"] = [(k, _withhold(t, run) if k == "msg" else t) for k, t in res["items"]]
    for r in res["rows"]:
        r["preview"] = _withhold(r["preview"], run)
    msgs = [t for k, t in res["items"] if k == "msg"] + [r["preview"] for r in res["rows"]]
    # codes
    if on("S01"):
        res["items"] = [(k, "[code withheld]" if k == "msg" and _looks_code(t) else t) for k, t in res["items"]]
        for r in res["rows"]:
            if _looks_code(r["preview"]):
                r["preview"] = "[code withheld]"
    safe = [t for k, t in res["items"] if k == "msg"] + [r["preview"] for r in res["rows"]]
    # numbers
    own_keys = _own_keys(own) if on("P03") else set()
    if on("P01") and _fp is not None:
        seen = set()
        new_items = []
        if head_num is not None and _fp.key_of(head_num["digits"]) not in own_keys:
            seen.add(_fp.key_of(head_num["digits"]))
            res["numbers"].append({"number": _fp.pretty(head_num["digits"]), "e164": _fp.e164(head_num["digits"]), "read_as": head_num["raw"]})
        for k, t in res["items"]:
            if k == "msg" and t != "[code withheld]":
                for hit in _fp.find_phones(t, ocr=True):
                    key = _fp.key_of(hit["digits"])
                    if key in own_keys:
                        continue
                    if on("P06") and hit["raw"] and hit["raw"] in t:
                        t = t.replace(hit["raw"], _fp.pretty(hit["digits"]))
                    if key not in seen:
                        seen.add(key)
                        res["numbers"].append({"number": _fp.pretty(hit["digits"]), "e164": _fp.e164(hit["digits"]), "read_as": hit["raw"]})
            new_items.append((k, t))
        res["items"] = new_items
        for r in res["rows"]:
            for hit in _fp.find_phones(r["preview"], ocr=True):
                key = _fp.key_of(hit["digits"])
                if key not in own_keys and key not in seen:
                    seen.add(key)
                    res["numbers"].append({"number": _fp.pretty(hit["digits"]), "e164": _fp.e164(hit["digits"]), "read_as": hit["raw"], "row": r["name"]})
    if on("P04"):
        full = "".join(n["number"] for n in res["numbers"])
        for t in safe:
            for m in _RE_PARTIAL.finditer(t):
                p = re.sub(r"\D", "", m.group(0))
                if p not in re.sub(r"\D", "", full) and m.group(0) not in res["partial_numbers"] and not (_fp and _fp.find_phones(t, ocr=True)):
                    res["partial_numbers"].append(m.group(0))
    for t in safe:
        res["partial_numbers"] += [p for p in _short_number(t, run) if p not in res["partial_numbers"]]
    if on("P11") and _fp is not None and len(res["partial_numbers"]) == 1 and len(re.sub(r"\D", "", res["partial_numbers"][0])) == 7:
        area = [m.group(1) for t in safe for m in re.finditer(r"\barea code(?: is|:)? \(?([2-9]\d{2})\b", t, re.I)]
        if len(set(area)) == 1:
            d = area[0] + re.sub(r"\D", "", res["partial_numbers"][0])
            if _fp._nanp(d) and _fp.key_of(d) not in own_keys:
                res["numbers"].append({"number": _fp.pretty(d), "e164": _fp.e164(d), "read_as": "area code %s + %s" % (area[0], res["partial_numbers"][0])})
                res["partial_numbers"] = []
    res["flags"] = _flags([m for m in msgs if m], run)
    if disguised:
        res["flags"].append("disguised letters")
    _abroad(res["numbers"], run, lambda f: res["flags"].append(f) if f not in res["flags"] else None)
    if _twins(res["numbers"], run):
        res["flags"].append(TWINS)
    if young and UNDER_18 not in res["flags"]:
        res["flags"].insert(0, UNDER_18)
    if UNDER_18 in res["flags"]:                                          # no number, no card, no draft
        res["numbers"], res["partial_numbers"] = [], []
    kept = len(res["items"]) + len(res["rows"])
    if on("M11"):
        res["stats"] = {"lines_in": lines_in, "kept": kept, "removed": len(run.dropped)}
    if not on("M10"):
        res["dropped"] = []
    return res


def _chat(live, res, run):
    on = run.on
    items = []
    widest = max([len(t) for k, t, r in live if k == "msg"] or [0])     # a wrapped line is close to the widest line
    after_box = False
    noted = False
    for kind, t, raw in live:
        if kind == "box":
            after_box = True
            continue
        if kind == "badge":
            res["your_turn"] = True
            continue
        if after_box and not noted and kind in ("msg", "emoji") and on("C29"):
            items.append(["note", "OCR read the lines below out of order"])
            noted = True
        if kind == "time":
            items.append(["time", t])
        elif kind == "call":
            items.append(["call", t])
        elif kind in ("attach", "note"):
            items.append([kind, t])
        elif kind == "emoji":
            items.append(["msg", t])
        else:
            if on("C11") and re.search(r"\bYour Turn$", t):
                t = re.sub(r"\s*\bYour Turn$", "", t)
                res["your_turn"] = True
            prev = items[-1] if items and items[-1][0] == "msg" else None
            if prev is not None and prev[1] != "[emoji?]":
                p = prev[1]
                last = (p.split(" ") or [""])[-1].lower().rstrip(",")
                twice = _read_twice(p, t, run)
                if twice:
                    run.drop(p if twice == "new" else t, "read twice")
                    prev[1] = t if twice == "new" else p
                    continue
                if on("J01") and re.search(r"[a-z]-$", p) and re.match(r"^[a-z]", t):
                    prev[1] = p[:-1] + t
                    continue
                if on("P02") and re.search(r"\d[\-. ]?$", p) and re.match(r"^[\dOolI(]", t) and _fp is not None and not _fp.find_phones(p, ocr=True) and not _fp.find_phones(t, ocr=True) and _fp.find_phones(p + t if p.endswith(("-", ".")) else p + " " + t, ocr=True):
                    prev[1] = p + t if p.endswith(("-", ".")) else p + " " + t
                    continue
                if on("C24") and len(t) >= 12 and t == p:
                    run.drop(t, "repeated line")
                    continue
                long_enough = len(p) >= max(18, int(0.7 * widest))
                if on("J02") and long_enough and not re.search(r"[.!?\"')]$", p) and re.match(r"^[a-z]", t):
                    prev[1] = p + " " + t
                    continue
                if on("J10") and len(p) >= 18 and last in _CONNECT and last != "so" and re.match(r"^[a-z]", t):
                    prev[1] = p + " " + t
                    continue
                if on("J03") and long_enough and (p.endswith(",") or last in _CONNECT) and not re.search(r"[.!?]$", p):
                    prev[1] = p + " " + t
                    continue
                # a bubble line that ended a sentence mid-line, then wrapped: "...late. We drove a" + "borrowed truck..."
                if on("J02") and long_enough and re.match(r"^[a-z]", t) and re.search(r"[.!?] [A-Z][^.!?]*$", p):
                    prev[1] = p + " " + t
                    continue
            items.append(["msg", t])
    res["items"] = [(k, t) for k, t in items]


def _as_name(t, run):
    """The name on a line that is a name line, or ''."""
    if re.match(r"^[A-Z][a-z]+(?: [A-Z][a-z]+)?$", t):
        return t
    if not run.on("M06"):
        return ""
    if run.on("M22") and re.search(r"[.!?]$", t):
        return ""
    nm = _name_from(t)
    if nm and len(t.split(" ")) <= 5:
        rest = t.replace(nm, "", 1)
        if len(_key(rest)) <= 6 and not re.search(r"[a-z]{4,}", rest):
            return nm
    return ""


def _inbox(live, res, run):
    """Rows of an inbox list. OCR often reads a row's name, preview and time in the wrong order or on
    separate lines, so this keeps the rows that still lack a time and hands each later lone time to them."""
    on = run.on
    rows = []
    if on("M35"):
        live = [(k, "Chat" if k == "msg" and re.match(r"^(?:Chal|Cnat|Ghat|Chaf|Cbat|Chat[.,])$", t) else t, r) for k, t, r in live]
    waiting = []                                         # rows with no time yet, oldest first
    blank = []                                           # rows given up on, still without a time
    guessed = [None]                                     # a row made only from a name and a lone time
    pending = [None]                                     # a name line with no preview yet

    def add(name, preview, when, turn=False):
        row = {"name": name or "", "preview": preview, "when": when, "you_last": False, "your_turn": turn, "cut_off": False}
        rows.append(row)
        if not when:
            waiting.append(row)
        return row

    def orphan(last=False):
        if pending[0] is not None:
            if last or not on("M12"):
                run.drop(pending[0], "row with no preview")
            else:
                add(pending[0], "", "")
                blank.append(waiting.pop())
            pending[0] = None

    def timed_next(i):
        """True when the next text line is a preview that carries its own time."""
        for k2, t2, r2 in live[i + 1:i + 3]:
            if k2 == "badge":
                continue
            return k2 == "msg" and not _RE_TIME_ONLY.match(t2) and bool(_RE_TAIL_CLOCK.search(t2) or _RE_TAIL_AGE.search(t2) or _RE_TAIL_BARE.search(t2))
        return False

    def lone_next(i):
        """True when the next text line is a time or an age standing alone."""
        for k2, t2, r2 in live[i + 1:i + 3]:
            if k2 == "badge":
                continue
            return k2 == "time" or (k2 == "msg" and bool(_RE_TIME_ONLY.match(t2)))
        return False

    for pos, (kind, t, raw) in enumerate(live):
        if kind == "badge":
            if on("M16"):
                res["badges"] += 1
            elif rows:
                rows[-1]["your_turn"] = True
            continue
        if kind == "emoji":
            t = "[emoji?]"
        elif kind not in ("msg", "time"):
            continue
        turn = False
        if kind == "msg" and on("C11") and re.search(r"\bYour Turn$", t):
            t = re.sub(r"\s*\bYour Turn$", "", t)
            turn = True
            if not t:
                continue
        lone = _RE_TIME_ONLY.match(t) if kind == "msg" else None
        if kind == "time" or lone:
            when = t if kind == "time" else lone.group(1)
            if waiting and on("M12"):
                waiting.pop(0)["when"] = when
            elif pending[0] is not None:
                guessed[0] = add(pending[0], "", when, turn)
                pending[0] = None
            elif blank and on("M19"):
                blank.pop(0)["when"] = when
            else:
                run.drop(t, "time with no row")
            continue
        m = (_RE_TAIL_CLOCK.search(t) if on("T13") else None) or (_RE_TAIL_AGE.search(t) if on("T14") else None)
        if not m and on("T15") and not re.search(r"(?<![.\s])\.\.\.\s\S+(?:\s[AP]M)?$", t):
            m = _RE_TAIL_STOP.search(t)
        if not m and on("T17"):
            m = _RE_TAIL_GLUED.search(t)
        if not m and on("T16"):
            m = _RE_TAIL_BARE.search(t)
        if m:
            preview, when = t[:m.start()].strip(), m.group(1)
            own = re.match(r"^(Chat[a-z0-9]?|[A-Z][a-z]+(?: [A-Z][a-z]+)?) (You:.*)$", preview) or re.match(r"^(Chat[a-z0-9]?) (.+)$", preview)
            if own and on("M14"):
                orphan()
                add(own.group(1), own.group(2), when, turn)
            elif pending[0] is not None:
                add(pending[0], preview, when, turn)
                pending[0] = None
            elif waiting and on("M13"):
                row = waiting.pop()
                row["preview"] = (row["preview"] + " " + preview).strip()
                row["when"] = when
            elif guessed[0] is not None and rows and rows[-1] is guessed[0] and on("M20"):
                if blank and on("M19"):
                    blank.pop(0)["when"] = guessed[0]["when"]
                else:
                    run.drop(guessed[0]["when"], "time read against the wrong row")
                guessed[0]["preview"], guessed[0]["when"] = preview, when
                guessed[0] = None
            else:
                add("", preview, when, turn)
            continue
        own = re.match(r"^([A-Z][a-z]+(?: [A-Z][a-z]+)?) (You:.*)$", t) if on("M14") else None
        if own:
            orphan()
            add(own.group(1), own.group(2), "", turn)
            continue
        name = _as_name(t, run)
        if (on("M43") and guessed[0] is not None and rows and rows[-1] is guessed[0] and not guessed[0]["preview"] and pending[0] is None
                and not (name and (timed_next(pos) or lone_next(pos)))):
            guessed[0]["preview"] = t                    # name, age, then the preview on a line of its own
            guessed[0]["your_turn"] = guessed[0]["your_turn"] or turn
            guessed[0] = None
            continue
        if name and (pending[0] is None or re.match(r"^Chat[a-z0-9]?$", name) or on("M25") and timed_next(pos)):
            orphan()
            pending[0] = name
        elif pending[0] is not None:
            add(pending[0], t, "", turn)
            pending[0] = None
        elif waiting and rows and rows[-1] is waiting[-1] and not waiting[-1]["preview"].endswith("...") and len(_key(t)) >= 4 and on("M13"):
            waiting[-1]["preview"] = (waiting[-1]["preview"] + " " + t).strip()
        elif t.startswith("You:") and not rows:
            add("", t, "", turn)
            blank.append(waiting.pop())
        else:
            run.drop(t, "unreadable row")
        if turn and rows:
            rows[-1]["your_turn"] = True
    orphan(last=True)
    if on("M21"):
        for i in range(1, len(rows) - 1):
            if not rows[i]["when"] and rows[i - 1]["when"] and rows[i - 1]["when"] == rows[i + 1]["when"]:
                rows[i]["when"] = rows[i - 1]["when"]
    for row in rows:
        row["name"] = _fix_name(row["name"], run)
        if on("M03") and re.match(r"^Chat[a-z0-9]?$", row["name"]):
            row["name"] = "Chat"
            res["names_missing"] += 1
        p = row["preview"]
        if "You:" in p and not p.startswith("You:") and on("M09"):
            p = p[p.index("You:"):]
        if on("M09"):
            p = _preview_clean(p, run)
        if on("J05") and re.match(r"^You:\s?", p):
            row["you_last"] = True
        row["no_reply_due"] = bool(on("M18") and re.match(r"^(?:You sent (?:a|an) |Reacted |Dating assistant |Liked a |You reacted )", p))
        if row["no_reply_due"] and p.startswith("You "):
            row["you_last"] = True
        if on("J06") and p.endswith("..."):
            row["cut_off"] = True
        if not re.search(r"[A-Za-z0-9?!]", p) or p in ("[emoji?]", "AA"):
            p = "[emoji?]" if on("C26") else ("" if p == "[emoji?]" else p)
        row["preview"] = p
    res["rows"] = rows


# ----------------------------------------------------------------------------------- merge
def _same_row(a, b):
    """The same row on two screenshots. A row cut off at the top edge has no name, and a slow-loading one says Chat."""
    if a["name"] != b["name"] and a["name"] not in ("", "Chat") and b["name"] not in ("", "Chat"):
        return False
    if a["when"] and b["when"] and a["when"] != b["when"]:
        return False
    x, y = _key(a["preview"]), _key(b["preview"])
    if not x or not y or "[emoji?]" in (a["preview"], b["preview"]):
        return True
    n = min(len(x), len(y), 14)
    return x[:n] == y[:n] and (n >= 6 or x == y)


def _best_run(a, b):
    """(start in a, start in b, length) of the stretch both lists share, or None. Needs two different
    previews with the same time, so a run of identical one-liners to different people is not enough."""
    best, score = None, 1
    for i in range(len(a)):
        for j in range(len(b)):
            if i and j and _same_row(a[i - 1], b[j - 1]):
                continue                                     # already counted from an earlier start
            k = 0
            seen = set()
            while i + k < len(a) and j + k < len(b) and _same_row(a[i + k], b[j + k]):
                x, y = a[i + k], b[j + k]
                if len(_key(y["preview"])) >= 6 and _key(x["preview"]) and x["when"] == y["when"]:
                    seen.add((_key(y["preview"])[:14], y["when"]))
                k += 1
            if len(seen) > score:
                best, score = (i, j, k), len(seen)
    return best


def _better(old, new):
    """One row from two readings of it: a real name beats 'Chat', and 'Chat' beats nothing."""
    if new["name"] and old["name"] in ("", "Chat") and not (old["name"] and new["name"] == "Chat"):
        return dict(old, name=new["name"])
    return old


def _align(a, b, after=False):
    """b is one screenshot, so its rows sit directly beside the shared stretch. Rows only b has go right
    before it, or (after=True) right after it, ahead of whatever a shows further down."""
    run = _best_run(a, b) if a and b else None
    if run is None:
        return list(b) + list(a) if after else list(a) + list(b)
    i, j, k = run
    return _align(a[:i], b[:j]) + [_better(x, y) for x, y in zip(a[i:i + k], b[j:j + k])] + _align(a[i + k:], b[j + k:], True)


def _join_rows(a, b, line_up=True):
    """Rows of two screenshots of the same list, with the ones both show counted once. Handles a normal
    scroll, a list scrolled twice, and rows one pass skipped."""
    if not line_up:
        return list(a) + list(b)
    if _best_run(a, b) is not None:
        return _align(a, b)
    for k in range(min(len(a), len(b)), 0, -1):              # a small overlap: b carries on from the end of a
        if all(_same_row(x, y) for x, y in zip(a[-k:], b[:k])) and any(len(_key(x["preview"])) >= 6 or x["name"] not in ("", "Chat") for x in b[:k]):
            if all(x["name"] in ("", "Chat") for x in b[:k]) and len(set((_key(x["preview"]), x["when"]) for x in b[:k])) == 1:
                k = 1                                        # the same opener to several nameless people: assume the smallest overlap
            return list(a[:-k]) + [_better(x, y) for x, y in zip(a[-k:], b[:k])] + list(b[k:])
    return list(a) + list(b)


def _time_order(rows):
    """Newest first, the way the app shows them: clock times, then weekdays in the order they first appear.
    Left alone if any row has a kind of time this cannot rank."""
    days, keys = {}, []
    for r in rows:
        m = re.match(r"^(\d{1,2}):(\d{2}) ([AP])M$", r["when"])
        if m:
            keys.append((0, -((int(m.group(1)) % 12 + (12 if m.group(3) == "P" else 0)) * 60 + int(m.group(2)))))
        elif re.match(r"^%s$" % _DOW, r["when"]):
            keys.append((1, days.setdefault(r["when"][:3], len(days))))
        else:
            return rows
    if keys == sorted(keys):
        return rows
    out = []
    for i in sorted(range(len(rows)), key=lambda n: keys[n]):
        r = rows[i]
        twin = [n for n, x in enumerate(out) if (not x["name"] or not r["name"]) and x["when"] == r["when"] and len(_key(r["preview"])) >= 6 and _same_row(x, r)]
        if twin:                                             # a row cut off at the top edge, seen whole elsewhere
            out[twin[0]] = _better(out[twin[0]], r)
        else:
            out.append(r)
    return out


def merge(results, off=()):
    """Join several cleaned screenshots of one chat, dropping the overlap between neighbours."""
    if len(results) == 1 or "M08" in set(off):
        out = dict(results[0])
        if len(results) > 1:
            for r in results[1:]:
                out["items"] = list(out["items"]) + list(r["items"])
                out["rows"] = list(out["rows"]) + list(r["rows"])
        return out
    out = dict(results[0])
    out["flags"] = list(out["flags"])
    out["items"] = list(out["items"])
    out["rows"] = list(out["rows"])
    for r in results[1:]:
        a, b = out["items"], list(r["items"])
        best = 0
        for k in range(min(len(a), len(b)), 0, -1):
            if a[-k:] == b[:k] and (k >= 2 or len(b[0][1]) >= 25):
                best = k
                break
        out["items"] = a + b[best:]
        out["rows"] = _join_rows(out["rows"], r["rows"], "M23" not in set(off))
        if "M24" not in set(off):                            # now, so the next screenshot can line up with it
            out["rows"] = _time_order(out["rows"])
        for f in r["flags"]:
            if f not in out["flags"]:
                out["flags"].append(f)
        have_n = set(n["number"] for n in out["numbers"])
        out["numbers"] = out["numbers"] + [n for n in r["numbers"] if n["number"] not in have_n]
        if TWINS not in out["flags"] and _twins(out["numbers"], _Run(off)):
            out["flags"].append(TWINS)
        out["partial_numbers"] = out["partial_numbers"] + [p for p in r["partial_numbers"] if p not in out["partial_numbers"]]
        out["dropped"] = list(out["dropped"]) + list(r["dropped"])
        out["name"] = out["name"] or r["name"]
        out["location"] = out["location"] or r["location"]
        out["your_turn"] = out["your_turn"] or r["your_turn"]
        out["names_missing"] = sum(1 for x in out["rows"] if x["name"] == "Chat")
        out["badges"] = out.get("badges", 0) + r.get("badges", 0)
        if out["kind"] == "text":
            out["kind"] = r["kind"]
        out["names_missing"] = sum(1 for x in out["rows"] if x["name"] == "Chat")
        if out.get("stats") and r.get("stats"):
            out["stats"] = {k: out["stats"][k] + r["stats"][k] for k in out["stats"]}
    return out


# ---------------------------------------------------------------------------------- output
def thread_text(res):
    lines = []
    for k, t in res["items"]:
        lines.append(t if k == "msg" else "[%s] %s" % ({"time": "time", "call": "call", "attach": "attachment", "note": "note"}[k], t))
    for r in res["rows"]:
        lines.append("%s | %s | %s" % (r["name"] or "(no name)", r["preview"], r["when"]))
    return "\n".join(lines)


def waiting_on_you(rows):
    return [r["name"] or "(no name)" for r in rows if not r["you_last"] and not r.get("no_reply_due")]


def report(res, off=()):
    off = set(off)
    head = "ocrfix %s | " % VERSION
    if res["kind"] == "inbox":
        head += "inbox list, %d row%s" % (len(res["rows"]), "" if len(res["rows"]) == 1 else "s")
    elif res["kind"] == "chat":
        head += "chat" + (" with " + res["name"] if res["name"] else "") + (" (%s)" % res["location"] if res["location"] else "")
    else:
        head += "plain text"
    out = [head]
    if res["numbers"] and "P05" not in off:
        out.append("NUMBER FOUND: %s. Save the contact. No reply draft for this person." % ", ".join(n["number"] for n in res["numbers"]))
    if res["partial_numbers"]:
        out.append("PARTIAL NUMBER (check the picture): " + ", ".join(res["partial_numbers"]))
    if res["flags"]:
        out.append("FLAGS: " + "; ".join(res["flags"]))
    if res["your_turn"]:
        out.append("Marked Your Turn.")
    if res.get("badges"):
        out.append("%d Your Turn badge%s on this screen. OCR lost which row%s." % (res["badges"], "" if res["badges"] == 1 else "s", "" if res["badges"] == 1 else "s"))
    out.append("---")
    out.append(thread_text(res) or "(nothing readable)")
    if res["kind"] == "inbox" and "M07" not in off:
        waiting = waiting_on_you(res["rows"])
        out.append("---")
        out.append("Waiting on you (%d): %s" % (len(waiting), ", ".join(waiting) if waiting else "nobody"))
        if res["names_missing"]:
            out.append("%d row%s showed 'Chat' in place of a name. Pause a second before the screenshot so names load." % (res["names_missing"], "" if res["names_missing"] == 1 else "s"))
    if res.get("stats"):
        s = res["stats"]
        out.append("---")
        out.append("%d lines read, %d kept, %d removed%s" % (s["lines_in"], s["kept"], s["removed"], " (see --show-removed)" if s["removed"] else ""))
    return "\n".join(out)


def _vcf_escape(s):
    return s.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", " ")


def vcards(res, app="Facebook Dating", off=()):
    if UNDER_18 in res["flags"]:
        return ""
    risky = any(r in f for f in res["flags"] for r in RISKY)
    cards = []
    for n in res["numbers"]:
        who = n.get("row") or res["name"] or "Unknown"
        name = ("%s %s" % (who, app)).strip() if "P07" not in set(off) else who
        if risky:
            name += " DO NOT REPLY"
        note = "Found by ocrfix in a screenshot. Read as: %s." % n["read_as"] + (" Flags: %s." % "; ".join(res["flags"]) if res["flags"] else "")
        cards.append("BEGIN:VCARD\r\nVERSION:3.0\r\nN:%s;;;;\r\nFN:%s\r\nTEL;TYPE=CELL:%s\r\nNOTE:%s\r\nEND:VCARD\r\n" % (_vcf_escape(name), _vcf_escape(name), n["e164"], _vcf_escape(note)))
    return "".join(cards)


def decode(data):
    """Text from bytes, whatever the encoding; never raises."""
    if data[:3] == b"\xef\xbb\xbf":
        return data[3:].decode("utf-8", "replace")
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    if len(data) >= 4 and data[1:2] == b"\x00" and data[3:4] == b"\x00":
        return data.decode("utf-16-le", "replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


_MAGIC = ((b"\x89PNG", "a picture"), (b"\xff\xd8\xff", "a picture"), (b"GIF8", "a picture"), (b"BM", "a picture"), (b"II*\x00", "a picture"), (b"MM\x00*", "a picture"),
          (b"%PDF", "a PDF"), (b"PK\x03\x04", "a zip file"))


def not_text(data):
    """What a file is when it is plainly not text ("a picture", "a PDF", "a zip file", "not text"), else "". Never raises."""
    head = bytes(data[:4096])
    for sig, what in _MAGIC:
        if head.startswith(sig):
            return what
    if head[4:8] == b"ftyp":
        return "a picture" if head[8:12] in (b"heic", b"heix", b"hevc", b"mif1", b"msf1", b"avif") else "a video"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "a picture"
    if head[:3] == b"\xef\xbb\xbf" or head[:2] in (b"\xff\xfe", b"\xfe\xff") or (len(head) >= 4 and head[1:2] == b"\x00" and head[3:4] == b"\x00"):
        return ""                                        # text with a byte-order mark, or UTF-16
    if b"\x00" in head:
        for enc in ("utf-16-le", "utf-16-be"):           # UTF-16 with no mark that opens with an emoji or an accent
            try:
                t = head[:len(head) & ~1].decode(enc)
            except UnicodeDecodeError:
                continue
            ok = sum(1 for c in t if c in "\t\r\n" or (c >= " " and unicodedata.category(c) not in ("Cc", "Cn", "Co", "Cs")))
            if t and ok >= 0.95 * len(t) and sum(1 for c in t if c < "\u0250") >= 0.3 * len(t):
                return ""
        return "not text"
    if sum(1 for b in head if b < 9 or 13 < b < 32) > max(8, len(head) // 20):
        return "not text"
    return ""


def _say_not_text(name, what):
    if what in ("a picture", "a video"):
        print("%s is %s, not text. Pictures go to OCR Plus:  ocrplus \"%s\"   (or: python3 ocr_plus.py \"%s\")\n"
              "ocrfix tidies the text that was already read off a picture." % (name, what, name, name), file=sys.stderr)
    elif what == "a zip file":
        print("%s is a zip file. A Facebook export goes to:  desk numbers \"%s\"   (or: python3 fbphones.py \"%s\")" % (name, name, name), file=sys.stderr)
    else:
        print("%s is %s, so nothing was read. Give the text that was read off the screenshot." % (name, what), file=sys.stderr)


# ------------------------------------------------------------------------- many screenshots
SKIP_ALWAYS = ("pipeline_test_screenshot.png",)


def _listed(x):
    return x if isinstance(x, list) else []


def dating_files(text, folder="", off=()):
    """(screens to read, how many were left out). Keeps a picture from a saved Drive result only if its own text shows a Facebook
    Dating screen, it sits in the given folder, or it came in with one: same folder, same ten minutes, same typing box or list title."""
    data = json.loads(text)
    files = [f for f in _listed(data.get("files") if isinstance(data, dict) else data) if isinstance(f, dict)]
    body = [f.get("contentSnippet") if isinstance(f.get("contentSnippet"), str) else "" for f in files]
    sure = [bool(folder) and f.get("parentId") == folder or is_dating(b, off) for f, b in zip(files, body)]

    def minute(f):
        m = re.match(r"^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)", str(f.get("createdTime") or ""))
        try:
            return None if not m else (datetime.date(*map(int, m.groups()[:3])).toordinal() * 1440 + int(m.group(4)) * 60 + int(m.group(5)))
        except ValueError:
            return None
    keep = []
    for i, f in enumerate(files):
        k = _key(body[i])
        with_one = ("writeamessage" in k or "matches" in k) and any(sure[j] and g.get("parentId") and g.get("parentId") == f.get("parentId") and minute(f) is not None and minute(g) is not None and abs(minute(f) - minute(g)) <= 10
                                                                   for j, g in enumerate(files) if j != i)
        if sure[i] or with_one:
            keep.append((str(f.get("title") or "untitled"), body[i], str(f.get("createdTime") or ""), str(f.get("id") or "")))
    return keep, len(files) - len(keep)


def drive_screens(text):
    """[(title, text, created)] from a saved Google Drive result (one file, or a search with "files"), else None."""
    t = text.lstrip()
    if t[:1] not in "{[":
        return None
    try:
        data = json.loads(t)
    except (ValueError, RecursionError):                       # not whole, or thousands of brackets inside each other
        return None
    if isinstance(data, dict):
        files = data.get("files") if isinstance(data.get("files"), list) else [data]
    else:
        files = data
    if data in ({}, []) or files == []:
        return []                                            # Drive's answer when no screenshot matches
    files = [f for f in files if isinstance(f, dict) and ("contentSnippet" in f or "title" in f)]
    if not files:
        return None
    return [(str(f.get("title") or "untitled"), f.get("contentSnippet") if isinstance(f.get("contentSnippet"), str) else "", str(f.get("createdTime") or "")) for f in files]


def _natural(title):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", title)]


def _in_order(screens):
    """iPhone names (IMG_5678) count up in the order the shots were taken; Drive's upload times do not."""
    if all(re.match(r"^IMG_\d+", s[0]) for s in screens):
        return sorted(screens, key=lambda s: _natural(s[0]))
    return sorted(screens, key=lambda s: (s[2], _natural(s[0])))


def _shares_text(a, b):
    mine = set(t for k, t in a["items"] if k == "time" or k == "msg" and len(t) >= 12)
    return any(t in mine for k, t in b["items"])


def batch(screens, off=(), own=(), skip=()):
    """Clean many screenshots and put them together: one entry per chat, one joined inbox list."""
    skip = set(skip) | set(SKIP_ALWAYS)
    out = {"version": VERSION, "screens": [], "threads": [], "inbox": None, "numbers": [], "unreadable": [], "skipped": []}
    lists = []
    for title, text, created in _in_order(list(screens)):
        if title in skip:
            out["skipped"].append(title)
            continue
        body = re.sub(r"(?s)Image labels:.*$", "", text)
        if not re.search(r"[A-Za-z0-9]", body):
            out["unreadable"].append(title)
            continue
        res = clean(text, off=off, own=own)
        out["screens"].append({"file": title, "kind": res["kind"], "name": res["name"], "kept": len(res["items"]) + len(res["rows"])})
        for n in res["numbers"]:
            entry = {"number": n["number"], "e164": n["e164"], "read_as": n["read_as"], "name": n.get("row") or res["name"], "file": title, "flags": list(res["flags"])}
            if not any(x["number"] == entry["number"] and x["name"] == entry["name"] for x in out["numbers"]):
                out["numbers"].append(entry)
        if res["kind"] == "inbox":
            lists.append(res)
            continue
        home = None
        for th in out["threads"]:
            r = th["result"]
            if res["name"] and _key(r["name"]) == _key(res["name"]) and (_shares_text(r, res) or res["location"] and r["location"] == res["location"]):
                home = th
        if home is not None:
            home["result"] = merge([home["result"], res], off=off)
            home["files"].append(title)
        else:
            out["threads"].append({"files": [title], "result": res, "same_name": False})
    names = [_key(th["result"]["name"]) for th in out["threads"]]
    for th, k in zip(out["threads"], names):
        th["same_name"] = bool(k) and names.count(k) > 1
    if lists:
        out["inbox"] = merge(lists, off=off)
    return out


def batch_report(b, off=()):
    kinds = [x["kind"] for x in b["screens"]]
    out = ["ocrfix %s | %d screenshot%s read: %d chat, %d inbox list, %d other. %d unreadable, %d skipped." % (
        VERSION, len(kinds), "" if len(kinds) == 1 else "s", kinds.count("chat"), kinds.count("inbox"), kinds.count("text"), len(b["unreadable"]), len(b["skipped"]))]
    if "not_dating" in b:
        out[0] += " %d not Dating, left out unread." % b["not_dating"]
    if b["numbers"]:
        out.append("")
        out.append("NUMBERS FOUND (save the contact, no reply draft)")
        for n in b["numbers"]:
            out.append("  %s | %s | %s%s" % (n["name"] or "(no name)", n["number"], n["file"], " | " + "; ".join(n["flags"]) if n["flags"] else ""))
    for th in b["threads"]:
        r = th["result"]
        out.append("")
        out.append("CHAT: %s%s" % (r["name"] or "(no name)", " (%s)" % r["location"] if r["location"] else ""))
        out.append("  files: " + ", ".join(th["files"]))
        if th["same_name"]:
            out.append("  note: another chat here has the same first name. They may be two people.")
        if r["flags"]:
            out.append("  flags: " + "; ".join(r["flags"]))
        if r["partial_numbers"]:
            out.append("  partial number, check the picture: " + ", ".join(r["partial_numbers"]))
        if th.get("sides"):
            out.append("  sides and order from OCR Plus. (check) means: look at the picture. ? means: side unknown.")
            for who, when, words, sure in th["sides"]:
                out.append("  %-3s | %s | %s%s" % (who, when.replace("T", " ") or "-", words.replace("\n", " "), "" if sure else " (check)"))
            known = [x for x in th["sides"] if x[0] != "?"]
            if known:
                out.append("  last word: %s" % known[-1][0])
            continue
        for ln in (thread_text(r) or "(nothing readable)").split("\n"):
            out.append("  > " + ln)
    if b["inbox"] is not None:
        r = b["inbox"]
        out.append("")
        out.append("INBOX LIST: %d rows" % len(r["rows"]))
        for x in r["rows"]:
            out.append("  %s | %s | %s" % (x["name"] or "(no name)", x["preview"], x["when"] or "?"))
        w = waiting_on_you(r["rows"])
        named = [n for n in w if n not in ("(no name)", "Chat")]
        out.append("Waiting on you: %s%s" % (", ".join(named) if named else "nobody with a name", "; plus %d row%s with no name" % (len(w) - len(named), "" if len(w) - len(named) == 1 else "s") if len(w) > len(named) else ""))
        if r["names_missing"]:
            out.append("%d row%s showed 'Chat' in place of a name. Pause a second before the screenshot so names load." % (r["names_missing"], "" if r["names_missing"] == 1 else "s"))
    if b.get("same_title"):
        out.append("Different pictures share these titles, so no sides are given for them: " + ", ".join(b["same_title"]))
        out.append("")
    if b.get("accepted"):
        out.append("")
        out.append("DATING SCREENSHOTS (title | Drive id)")
        for title, fid in b["accepted"]:
            out.append("  %s | %s" % (title, fid or "?"))
    if b["unreadable"]:
        out.append("")
        out.append("UNREADABLE: " + ", ".join(b["unreadable"]))
    return "\n".join(out)


def batch_vcards(b, app="Facebook Dating", off=()):
    cards = []
    for n in b["numbers"]:
        cards.append(vcards({"numbers": [{"number": n["number"], "e164": n["e164"], "read_as": n["read_as"]}], "flags": n["flags"], "name": n["name"]}, app=app, off=off))
    return "".join(cards)


# Word tables, built from wordfreq (Apache-2.0 code, open data) and an English word list. A word is repaired only when it is not in them.
_WORDS = frozenset(("aaron abandon abandoned abbey aberdeen abilities ability able aboard aboriginal abortion about above abraham abroad absence absent absolute absolutely absorb absorbed abstract absurd "
    "abundance abundant abuse abused abusive academic academics academy accelerated accent accept acceptable acceptance accepted accepting accepts access accessed accessible accessories accident "
    "accidental accidentally accidents accommodate accommodation accompanied accompany accompanying accomplish accomplished accomplishments accord accordance according accordingly account "
    "accountability accountable accountant accounted accounting accounts accuracy accurate accurately accusations accused achieve achieved achievement achievements achieving acid acids "
    "acknowledge acknowledged acoustic acquire acquired acquiring acquisition acres across act acted acting action actions activate activated activation active actively activist activists "
    "activities activity actor actors actress acts actual actually acute adam adams adapt adaptation adapted add added addicted addiction adding addition additional additionally additions address "
    "addressed addresses addressing adds adelaide adequate adjacent adjust adjusted adjustment adjustments admin administered administration administrative administrator administrators admiral "
    "admire admission admissions admit admits admitted admitting adopt adopted adopting adoption adorable adrian adult adults advance advanced advancement advances advancing advantage advantages "
    "adventure adventures adverse advertised advertisement advertisements advertising advice advise advised adviser advisor advisory advocacy advocate advocates aerial aesthetic affair affairs "
    "affect affected affecting affection affects affiliate affiliated afford affordable afghan afghanistan afraid african africans after aftermath afternoon afterward afterwards again against age "
    "aged agencies agency agenda agent agents ages aggregate aggression aggressive aging ago agree agreed agreeing agreement agreements agrees agricultural agriculture ahead ahmed aid aids aim "
    "aimed aiming aims air aircraft aired airline airlines airplane airport airports alabama alan alarm alaska albany albeit albert alberta album albums alcohol alcoholic alert alex alexander "
    "alexandria alfred algebra algorithm algorithms alice alien aliens aligned alignment alike alison alive all allah allan allegations alleged allegedly allen allergic alley alliance allied "
    "allies allocated allow allowance allowed allowing allows ally almost alone along alongside alpha already alright also altar alter altered alternate alternative alternatively alternatives "
    "although altitude altogether aluminum alumni always amanda amateur amazed amazing amazon ambassador amber ambition ambitious ambulance amended amendment amendments america american americans "
    "ammunition among amongst amount amounts amsterdam amusing analyses analysis analyst analysts analytics analyze analyzed anatomy ancestors anchor ancient and anderson andre andrea andrew "
    "andrews android andy angel angela angeles angels anger angle angles angry animal animals animated animation anime ankle ann anna anne annie anniversary announce announced announcement "
    "announces announcing annoyed annoying annual annually anonymous another answer answered answering answers antenna anthem anthony anti anticipated antique antonio anxiety anxious any anybody "
    "anyone anything anyway anyways anywhere apart apartment apartments apollo apologies apologize apology apparatus apparent apparently appeal appealed appealing appeals appear appearance "
    "appearances appeared appearing appears appetite applause apple apples applicable applicants application applications applied applies apply applying appointed appointment appointments "
    "appreciate appreciated appreciation approach approached approaches approaching appropriate approval approve approved approximately april arab arabic arabs arbitrary archbishop archer "
    "architect architects architectural architecture archive archives arctic are area areas arena argentina argue argued argues arguing argument arguments arise arizona arkansas arm armed armies "
    "armor arms army arnold around arrange arranged arrangement arrangements array arrest arrested arrival arrive arrived arrives arriving arrow arrows arsenal art arthur article articles "
    "artificial artillery artist artistic artists arts artwork ashamed ashes asian aside ask asked asking asks asleep aspect aspects ass assassination assault assaulted assembled assembly asses "
    "assess assessed assessment assessments asset assets assigned assignment assignments assist assistance assistant assisted assisting assists associate associated associates association "
    "associations assume assumed assumes assuming assumption assumptions assurance assure assured asylum athens athlete athletes athletic athletics atlanta atlantic atlas atmosphere atmospheric "
    "atomic atoms attach attached attachment attack attacked attacking attacks attempt attempted attempting attempts attend attendance attended attending attention attitude attitudes attorney "
    "attorneys attract attracted attraction attractions attractive attribute attributed attributes auction audience audiences audio audit audition august aunt austin australia australian austria "
    "austrian authentic author authorities authority authorized authors autism auto automated automatic automatically automobile automotive autonomous autonomy autumn availability available "
    "avengers avenue average averaged aviation avoid avoided avoiding awaiting awake award awarded awards aware awareness away awesome awful awhile awkward babe babies baby bachelor back backed "
    "background backgrounds backing backpack backs backup backwards bacon bacteria bad badge badly bag bags bailey baked baker baking balance balanced balancing balcony baldwin ball ballet "
    "balloon ballot balls baltimore ban banana band bands bang bangkok bangladesh bank banker bankers banking bankruptcy banks banned banner banning baptist bar barbara barber barcelona bare "
    "barely bargain barnes baron barrel barrels barrier barriers barry bars base baseball based basement bases basic basically basics basin basis basket basketball bass bastard batch bath "
    "bathroom batman baton battalion batteries battery batting battle battlefield battles bay beach beaches beam beams beans bear beard bearing bears beast beat beaten beating beats beautiful "
    "beautifully beauty became because become becomes becoming bed bedroom beds beef been beer beers before begging begin beginning begins begun behalf behave behavior behavioral behaviors behind "
    "behold beijing being beings belfast belgian belief beliefs believe believed believes believing bell belle bells belly belong belonged belonging belongs beloved below belt ben bench bend "
    "beneath beneficial benefit benefits benjamin berkeley berlin bernard bernie berry beside besides best bet beta betrayed better betting betty between beverly beyond bias biased bible biblical "
    "bibliography bicycle bid bidding big bigger biggest bike bikes bill billboard billion billionaire billions bills billy binary binding biography biological biology bird birds birmingham birth "
    "birthday bishop bishops bit bitch bitches bite bites biting bits bitter bizarre black blacks blade blades blair blake blame blamed blaming blank blanket blast bleeding blend bless blessed "
    "blessing blessings blew blind bliss block blocked blocking blocks blonde blood bloody bloom blow blowing blown blows blue blues blunt board boarding boards boat boats bob bobby bodies bodily "
    "body boiling bold bomb bomber bombers bombing bombs bond bonds bone bones bonus bonuses boobs book booked booking books boom boost boot booth boots border borders bored boring boris born "
    "borough borrow borrowed borrowing boss bosses boston both bother bothered bottle bottles bottom bought bounce bound boundaries boundary bout bowl bowling bowls box boxes boxing boy boycott "
    "boys bracket brad bradford bradley brain brains brake brakes branch branches brand branded branding brandon brands brass brave bravo brazil brazilian breach bread break breakdown breakfast "
    "breaking breaks breakthrough breast breasts breath breathe breathing breed breeding breeze brett brewing brian brick bricks bride bridge bridges brief briefly brigade bright brilliant bring "
    "bringing brings bristol britain british broad broadcast broadcasting broader broadly broadway broke broken broker bronze brooke brooks brother brotherhood brothers brought brown browns "
    "browser bruce bruno brush brussels brutal bryan bubble bubbles bucket bucks buddha buddhist buddies buddy budget buffalo buffer build builder builders building buildings builds built "
    "bulgarian bulk bull bullet bulletin bullets bulls bullshit bully bullying bunch bundle bunny burden bureau burial buried burke burn burned burning burns burnt burst burton bus buses bush "
    "business businesses businessman busted busy but butcher butler butt butter butterfly button buttons buy buyer buyers buying buzz bye bypass cabin cabinet cable cables caesar cafe cage cairo "
    "cake cakes calcium calculate calculated calculation calculations calendar calif california call called calling calls calm calories calvin came camera cameras camp campaign campaigns camping "
    "camps campus can canada canadian canadians canal cancel canceled cancellation cancelled cancer candidate candidates candle candles candy cannabis cannon cannot canon cant canvas canyon cap "
    "capabilities capability capable capacity cape capital capitalism capitalist capitol caps captain capture captured capturing car carbon card cardiac cardinal cardinals cards care cared career "
    "careers careful carefully cares cargo caribbean caring carl carlos carnival carol carolina caroline carpenter carpet carriage carrie carried carrier carriers carries carry carrying cars "
    "carter cartoon carved case cases casey cash casino cast casting castle casual casualties cat catalog catalogue catalyst catch catches catching categories category cathedral catherine "
    "catholic catholics cats cattle caught cause caused causes causing caution cautious cavalry cave cease ceased cedar ceiling celebrate celebrated celebrates celebrating celebration "
    "celebrations celebrities celebrity cell cells cellular celtic cement cemetery censorship census cent center centered centers central centre centres cents centuries century ceremony certain "
    "certainly certainty certificate certificates certification certified chain chains chair chairman chairs challenge challenged challenges challenging chamber chambers champ champagne champion "
    "champions championship championships chance chancellor chances chandler change changed changes changing channel channels chaos chapel chapman chapter chapters character characteristic "
    "characteristics characterized characters charge charged charges charging charitable charities charity charles charleston charlie charlotte charm charming chart charter charts chase chasing "
    "chat chatting cheap cheaper cheapest cheat cheated cheating check checked checking checks cheek cheeks cheer cheering cheers cheese chef chemical chemicals chemistry cherry chess chest "
    "chester chick chicken chickens chicks chief chiefs child childhood children chile chill china chinese chip chips chloe chocolate choice choices choir choose chooses choosing chopped chorus "
    "chose chosen chris christ christian christianity christians christina christine christmas christopher chrome chronic chuck church churches cigarette cigarettes cincinnati cinema circle "
    "circles circuit circuits circular circulation circumstances circus citation cited cities citing citizen citizens citizenship city civic civil civilian civilians civilization claim claimed "
    "claiming claims claire clara clarify clarity clark clash class classes classic classical classics classification classified classroom claude clause clay clean cleaned cleaner cleaning clear "
    "clearance cleared clearing clearly clerk clever click clicking client clients cliff clifford climate climb climbed climbing clinic clinical clinics clinton clip clips clock close closed "
    "closely closer closes closest closet closing closure cloth clothes clothing cloud clouds clown club clubs clue clues cluster clutch coach coaches coaching coal coalition coast coastal coat "
    "cocaine cock cocktail coconut code codes coding coffee coffin cognitive cohen coin coincidence coins coke cold cole colin collaboration collaborative collapse collapsed collar colleague "
    "colleagues collect collected collecting collection collections collective collectively collector collectors college colleges collins collision colonel colonial colonies colony color colorado "
    "colored colorful colors colour coloured colours columbia column columns combat combination combinations combine combined combining combo come comeback comedian comedy comes comfort "
    "comfortable comic comics coming command commanded commander commanding commands commenced comment commentary commented commenting comments commerce commercial commercials commission "
    "commissioned commissioner commissioners commissions commit commitment commitments committed committee committees committing commodity common commonly commons commonwealth communicate "
    "communicating communication communications communism communist communists communities community compact companies companion companions company comparable comparative compare compared "
    "compares comparing comparison comparisons compassion compatible compelling compensate compensation compete competent competing competition competitions competitive competitor competitors "
    "compilation compiled complain complained complaining complaint complaints complement complete completed completely completing completion complex complexity compliance complicated "
    "complications compliment comply component components composed composer composite composition compound compounds comprehensive compression comprised comprises comprising compromise "
    "compromised computer computers computing conceived concentrate concentrated concentration concentrations concept conception concepts concern concerned concerning concerns concert concerts "
    "conclude concluded concludes conclusion conclusions concrete condemned condition conditioning conditions conduct conducted conducting conductor conference conferences confess confession "
    "confidence confident confidential configuration confined confirm confirmation confirmed confirms conflict conflicts confront confronted confused confusing confusion congo congregation "
    "congress congressional congressman conjunction connect connected connecting connection connections connects conquer conquest conscience conscious consciousness consecutive consensus consent "
    "consequence consequences consequently conservation conservative conservatives consider considerable considerably consideration considered considering considers consist consisted consistency "
    "consistent consistently consisting consists console consolidated conspiracy constable constant constantly constitute constitution constitutional constraints construct constructed "
    "construction constructive consult consultant consultation consulting consume consumed consumer consumers consuming consumption contact contacted contacts contain contained container "
    "containers containing contains contemporary content contents contest contested context continent continental continually continue continued continues continuing continuity continuous "
    "continuously contract contracted contractor contractors contracts contrary contrast contribute contributed contributing contribution contributions control controlled controller controlling "
    "controls controversial controversy convenience convenient convention conventional conventions conversation conversations conversion convert converted convey convicted conviction convince "
    "convinced convincing cook cooked cookie cookies cooking cool cooler cooling cooper cooperate cooperation cooperative coordinate coordinated coordinates coordination cop copied copies copper "
    "cops copy copyright coral core corn corner corners corp corporate corporation corporations corps corpse correct corrected correction correctly correlation correspondence correspondent "
    "corresponding corridor corrupt corruption cosmic cost costa costly costs costume costumes cottage cotton couch cough could council councils counsel counseling counselor count counted counter "
    "counterparts counties counting countless countries country countryside counts county couple coupled couples coupon courage course courses court courtesy courts cousin cousins cover coverage "
    "covered covering covers covid cowboy cowboys crack cracked cracking cracks craft craig crane crap crash crashed crashes crashing crawfish crawford crawl crazy cream create created creates "
    "creating creation creative creativity creator creators creature creatures credibility credible credit credited credits creek creep creepy crew crews cricket cried crime crimes criminal "
    "criminals crisis criteria critic critical critically criticism criticized critics critique crop crops cross crossed crosses crossing crowd crowded crowds crown crucial crude cruel cruelty "
    "cruise crush crushed crushing cry crying crystal crystals cuba cuban cuisine cult cultural culture cultures cup cups cure curiosity curious currency current currently curriculum curry curse "
    "cursed curtain curtis curve curved curves custody custom customer customers customs cut cute cuts cutting cycle cycles cycling cylinder cyrus czech dad daddy daily dairy daisy dakota damage "
    "damaged damages damaging damn damned dan dance dancer dancers dances dancing danger dangerous dangers daniel danish danny dare dark darker darkness darling darren data database date dated "
    "dates dating daughter daughters dave david davies dawn dawson day daylight days dead deadline deadly deal dealer dealers dealing deals dealt dean dear death deaths debate debates debris debt "
    "debts debut decade decades decay deceased december decent decide decided decides deciding decision decisions decisive deck declaration declare declared declaring decline declined declining "
    "decorated decoration decorations decorative decrease decreased decree dedicated dedication deeds deemed deep deeper deepest deeply deer default defeat defeated defects defence defend "
    "defendant defendants defended defender defenders defending defense defensive deficit define defined defines defining definite definitely definition definitions definitive degree degrees "
    "delaware delay delayed delays delegates delegation delete deleted delhi deliberate deliberately delicate delicious delight delighted delightful deliver delivered delivering delivers delivery "
    "delta demand demanded demanding demands dementia democracy democrat democratic democrats demographic demon demons demonstrate demonstrated demonstrates demonstrating demonstration "
    "demonstrations denham denial denied denmark dennis dense density dental dentist deny denying departed department departments departure depend dependent depending depends depicted deployed "
    "deployment deposit deposits depot depressed depressing depression depth depths deputy derby derek derived descent describe described describes describing description descriptions desert "
    "deserve deserved deserves design designated designation designed designer designers designing designs desirable desire desired desires desk despair desperate desperately despite dessert "
    "destination destinations destiny destroy destroyed destroying destruction destructive detached detail detailed details detained detect detected detection detective detention determination "
    "determine determined determines determining devastating develop developed developer developers developing development developmental developments develops device devices devil devils devon "
    "devoted diabetes diagnosed diagnosis diagnostic diagram dialogue diameter diamond diamonds diana diane diary dick dictionary did didnt die diego dies diesel diet differ difference "
    "differences different differential differently difficult difficulties difficulty digging digit digital dignity dimension dimensional dimensions dining dinner dinosaur dioxide diploma "
    "diplomatic direct directed directing direction directions directly director directors directory dirt dirty disabilities disability disabled disagree disappear disappeared disappointed "
    "disappointing disappointment disaster disasters disc discharge discharged disciplinary discipline disclose disclosed disclosure discount discounts discourse discover discovered discovering "
    "discovery discretion discrimination discuss discussed discusses discussing discussion discussions disease diseases disgusting dish dishes dislike dismiss dismissed disorder disorders "
    "dispatch display displayed displays disposal dispute disputed disputes dissolved distance distances distant distinct distinction distinctive distinguish distinguished distracted distraction "
    "distress distribute distributed distribution district districts disturbed disturbing ditch dive diverse diversity divide divided dividend divine diving division divisions divorce divorced "
    "dna doc doctor doctors doctrine document documentary documentation documented documents dodge dodgers does doesnt dog dogs doing doll dollar dollars dolls dolphins domain domestic dominance "
    "dominant dominate dominated don donald donate donated donation donations done donna donor donors dont doomed door doors dorothy dose doses double doubled doubles doubt doubts dough douglas "
    "down downs downtown dozen dozens draft drafted drag dragged dragging dragon dragons drain drainage drake drama dramatic dramatically drank draw drawer drawing drawings drawn draws dream "
    "dreamed dreaming dreams dress dressed dresses dressing drew dried drift drill drilling drink drinking drinks drive driven driver drivers drives driving drone drones drop dropped dropping "
    "drops drought drove drowning drug drugs drum drums drunk dry dual dubbed dublin duchess duck ducks dude dudes due duke dumb dump dumped duncan dunno duration durham during dust dutch duties "
    "duty dwarf dying dylan dynamic dynamics dynasty each eager eagle eagles ear earl earlier earliest early earn earned earning earnings ears earth earthquake ease easier easiest easily east "
    "easter eastern easy eat eaten eating eclipse ecological economic economically economics economies economist economists economy ecosystem eddie edgar edge edges edit edited editing edition "
    "editions editor editorial editors educate educated education educational educators edward edwards effect effective effectively effectiveness effects efficiency efficient efficiently effort "
    "efforts egg eggs egypt egyptian eight eighteen eighth eighty either elaborate elbow elder elderly elders eleanor elect elected election elections electoral electric electrical electricity "
    "electron electronic electronics elegant element elementary elements elephant elephants elevated elevation elevator eleven eligibility eligible eliminate eliminated eliminating elimination "
    "elite elizabeth ellen elliott else elsewhere elvis email emails embarrassed embarrassing embarrassment embassy embedded embrace embraced emerge emerged emergency emerging emily emissions "
    "emma emotion emotional emotionally emotions emperor emphasis empire employ employed employee employees employer employers employment empty enable enabled enables enabling enacted encounter "
    "encountered encounters encourage encouraged encouragement encourages encouraging end endangered ended ending endless endorsed endorsement ends endure enemies enemy energy enforce enforced "
    "enforcement engage engaged engagement engaging engine engineer engineering engineers engines english enhance enhanced enjoy enjoyable enjoyed enjoying enjoyment enjoys enlisted enormous "
    "enough enrolled enrollment ensure ensuring enter entered entering enterprise enterprises enters entertain entertaining entertainment enthusiasm enthusiastic entire entirely entities entity "
    "entrance entrepreneur entrepreneurs entries entry envelope environment environmental environments enzyme epic epidemic episode episodes equal equality equally equation equations equipment "
    "equipped equity equivalent era erected eric error errors escape escaped escort especially essay essays essence essential essentially essex establish established establishing establishment "
    "establishments estate estates esteem estimate estimated estimates eternal eternity ethical ethics ethnic eugene european europeans evaluate evaluated evaluation evans even evening event "
    "events eventually ever every everybody everyday everyone everything everywhere evidence evident evil evolution evolutionary evolve evolved evolving exact exactly exam examination examine "
    "examined examining example examples exams exceed exceeded excellence excellent except exception exceptional exceptions excess excessive exchange exchanges excited excitement exciting exclude "
    "excluded excluding exclusive exclusively excuse excuses execute executed execution executive executives exempt exercise exercises exhaust exhausted exhibit exhibited exhibition exhibits "
    "exile exist existed existence existing exists exit exotic expand expanded expanding expansion expect expectation expectations expected expecting expects expedition expense expenses expensive "
    "experience experienced experiences experiencing experiment experimental experiments expert experts expired explain explained explaining explains explanation explanations explicit explicitly "
    "explode exploded exploit exploitation exploration explore explored explorer exploring explosion explosive explosives export exports expose exposed exposing exposure express expressed "
    "expressing expression expressions extend extended extending extends extension extensions extensive extensively extent exterior external extinction extra extract extraction extraordinary "
    "extreme extremely eye eyebrows eyes fabric fabulous face facebook faced faces facial facilitate facilities facility facing fact faction factions factor factories factors factory facts "
    "faculty fail failed failing fails failure failures faint fair fairly fairness fairy faith faithful fake fall fallen falling falls false fame familiar families family famous fan fancy fans "
    "fantastic fantasy far farewell farm farmer farmers farming farms farther fascinating fascist fashion fashioned fast faster fastest fat fatal fate father fathers fatigue fatty fault favor "
    "favorable favored favorite favorites fear feared fears feast feathers feature featured features featuring february fed federal federation fee feed feedback feeding feeds feel feeling "
    "feelings feels fees feet felix fell fellow fellows fellowship felony felt female females feminine feminism feminist fence ferguson ferry fertility festival festivals fever few fewer fiber "
    "fiction fictional field fields fierce fifteen fifth fifty fight fighter fighters fighting fights figure figured figures file filed files filing fill filled filling film filmed filming films "
    "filter filters filthy final finale finally finals finance finances financial financially financing find finding findings finds fine fines finest finger fingers finish finished finishes "
    "finishing finite finland fire firearms fired fires firing firm firmly firms first fiscal fish fisher fishing fit fitness fits fitted fitting five fix fixed fixing fixtures flag flags "
    "flagship flame flames flash flat flats flavor flaws fled fleet flesh fletcher flew flexibility flexible flight flights flint flip float floating flood flooded flooding floods floor floors "
    "floral florence florida flour flow flower flowers flowing flown flows floyd fluid flush fly flying focus focused focuses focusing fold folded folk folks follow followed followers following "
    "follows food foods fool foolish fools foot footage football for forbidden force forced forces forcing ford forecast forehead foreign foreigners foremost forensic forest forests forever forge "
    "forget forgetting forgive forgiveness forgot forgotten form formal formally format formation formats formed former formerly forming forms formula fort forth forthcoming fortress fortunate "
    "fortunately fortune forty forum forums forward forwards fossil foster fought foul found foundation foundations founded founder founders founding fountain four fourteen fourth fox fraction "
    "fragile fragments frame framed frames framework franchise francis francisco frank franklin frankly fraud freak freaking fred freddie frederick free freed freedom freely freeman freeze "
    "freezing freight french frequency frequent frequently fresh freshman friday fridge fried friend friendly friends friendship fringe from front frontier frost frozen fruit fruits frustrating "
    "frustration fuck fucked fucking fucks fuel fuels fulfill fulfilled full fuller fully fun function functional functioning functions fund fundamental fundamentally funded funding funds funeral "
    "funny furious furniture further furthermore fusion future futures gabriel gain gained gaining gains galaxy galleries gallery gallon gamble gambling game games gaming gandhi gang gap garage "
    "garbage garden gardens garlic gary gas gasoline gate gates gateway gather gathered gathering gauge gave gay gear gender gene general generally generate generated generating generation "
    "generations generator generic generous genes genesis genetic genetics geneva genius genocide genre gentle gentleman gently genuine genuinely geographic geographical geography geological "
    "geology geometry george georgia gerald german germans gesture get gets getting ghana ghost ghosts giant giants gibson gift gifted gifts gilbert ginger girl girlfriend girls give given gives "
    "giving glad glance glasgow glass glasses glenn glimpse global globally globe glorious glory gloves glowing glucose goal goalkeeper goals god goddamn goddess gods goes going gold golden golf "
    "gone gonna gonzales good goodness goods google goose gordon gorgeous gospel gossip got gotta gotten governance governed governing government governmental governments governor governors grab "
    "grabbed grabbing grace grade grades gradually graduate graduated graduates graduating graduation graham grain grammar grams grand grandfather grandma grandmother grandpa grandson granite "
    "grant granted grants graph graphic graphics grasp grass grateful gratitude grave graves gravity gray great greater greatest greatly greece greedy greek green greenhouse greens greg gregory "
    "grew grey grid grief griffin grill grind grinding grip grocery gross ground grounded grounds group groups grove grow growing grown grows growth guarantee guaranteed guarantees guard guardian "
    "guardians guards guess guessing guest guests guidance guide guided guidelines guides guild guilt guilty guinea guitar gulf gumbo gun guns guy guys gym habit habitat habits hack hacked "
    "hacking had haha hahaha hair hairs hairy half halfway hall halloween halls hamilton hammer hampshire hand handbook handed handful handing handle handled handles handling hands handsome handy "
    "hang hanging happen happened happening happens happier happily happiness happy harassment harbor hard harder hardest hardly hardware hardy harm harmful harmless harmony harold harper harris "
    "harry harsh harvard harvest harvey has hat hatch hate hated hates hating hatred haunted have haven having hawks hayes hazard head headache headed header heading headline headlines headphones "
    "headquarters heads heal healing health healthier healthy hear heard hearing hearings hears heart hearted hearts heat heated heath heather heating heaven heavenly heavier heavily heavy hebrew "
    "heels height heights held helen helicopter hell hello helmet help helped helpful helping helps hence henry her herald herbert here heritage hero heroes heroic heroin herself hesitate hey "
    "hidden hide hiding hierarchy high higher highest highlight highlighted highlights highly highway highways hiking hilarious hill hillary hills him himself hindi hindu hint hints hip hire "
    "hired hiring his hispanic historian historians historic historical historically history hit hits hitting hiya hobby hockey hold holder holders holding holdings holds hole holes holiday "
    "holidays holland hollow holly hollywood holmes holocaust holy home homeland homeless homemade homer homes hometown homework homicide honda honest honestly honesty honey hong honor honorable "
    "honored honors honour hood hook hooked hop hope hoped hopeful hopefully hopes hoping horizon horizontal hormone hormones horn horns horny horrible horrific horror horse horses hospital "
    "hospitality hospitals host hostage hosted hostile hosting hosts hot hotel hotels hottest hour hours house household households houses housing how howard howdy however huge hughes hull human "
    "humanitarian humanity humans humble humidity humor humour hundred hundreds hung hungarian hungary hunger hungry hunt hunter hunters hunting hurricane hurry hurt hurting hurts husband "
    "husbands hybrid hydrogen hygiene hypothesis ice iceland icon iconic idaho idea ideal ideally ideals ideas identical identification identified identifies identify identifying identities "
    "identity ideological ideology idiot idiots ignorance ignorant ignore ignored ignoring ill illegal illegally illinois illness illusion illustrated illustration illustrations image imagery "
    "images imaginary imagination imagine imagined imaging immediate immediately immense immigrant immigrants immigration immortal immune immunity impact impacts imperial implement implementation "
    "implemented implementing implications implied implies imply import importance important importantly imported imports impose imposed impossible impress impressed impression impressive "
    "imprisonment improve improved improvement improvements improves improving inability inadequate inappropriate inc incentive incentives inch inches incident incidents inclined include included "
    "includes including inclusion inclusive income incoming incomplete inconsistent incorporate incorporated incorrect increase increased increases increasing increasingly incredible incredibly "
    "incumbent indeed independence independent independently index india indian indiana indians indicate indicated indicates indicating indication indicator indicators indigenous indirect "
    "individual individually individuals indonesian indoor induced industrial industries industry inequality inevitable inevitably infamous infant infantry infants infected infection infections "
    "infectious inferior infinite infinity inflation influence influenced influences influential inform informal information informed infrastructure ingredients inherent inheritance inherited "
    "initial initially initiated initiative initiatives injection injured injuries injury injustice inland inmates inner inning innings innocence innocent innovation innovative input inquiries "
    "inquiry insane insect insects insert inside insider insight insights insist insisted inspection inspector inspiration inspirational inspire inspired inspiring install installation "
    "installations installed instance instances instant instantly instead instinct institute institution institutional institutions instructed instruction instructions instructor instrument "
    "instrumental instruments insufficient insulin insult insurance intact intake integral integrated integration integrity intellectual intelligence intelligent intend intended intense intensity "
    "intensive intent intention intentionally intentions inter interact interaction interactions interactive interest interested interesting interests interface interfere interference interim "
    "interior intermediate internal internally international internationally internet interpret interpretation interpreted interrupted intersection interstate interval intervention interview "
    "interviewed interviews intimate into introduce introduced introduces introducing introduction invalid invasion invented invention inventory invest invested investigate investigated "
    "investigating investigation investigations investigator investigators investing investment investments investor investors invisible invitation invite invited inviting involve involved "
    "involvement involves involving iowa iran iranian iraq iraqi irish iron ironic irony irrelevant isaac isis islam islamic island islands isolated isolation israel israeli issue issued issues "
    "issuing italian italy item items its itself ivory jack jacket jackets jackson jacob jail jake jamaica james jamie jane janet january japan japanese jared jason jay jazz jealous jean jeans "
    "jeff jeffrey jelly jenkins jennifer jenny jeremy jerry jersey jerusalem jesse jessica jesus jets jewelry jewish jews jim jimmy job jobs joe john johnny johns join joined joining joins joint "
    "jointly joints joke jokes joking jonathan jones jordan jose joseph josh joshua journal journalism journalist journalists journals journey joy joyce juan judge judged judges judging judgment "
    "judicial judiciary juice julia julian julie july jump jumped jumping jumps junction june jungle junior jurisdiction jury just justice justification justified justify justin juvenile kansas "
    "karen karma kate katie keen keep keeper keeping keeps keith kelly kenneth kent kentucky kenya kept kerry kevin key keyboard keys khan kick kicked kicking kicks kid kidding kidnapped "
    "kidnapping kidney kids kill killed killer killers killing kills kilometers kilometres kim kind kinda kindergarten kindle kindly kindness kinds king kingdom kings kiss kissed kissing kit "
    "kitchen kitty knee knees knew knife knight knights knives knock knocked knocking know knowing knowledge known knows korea korean kyle lab label labeled labels labor laboratory labour lack "
    "lacked lacking lacks ladder ladies lady lafayette laid lake lakes lamp lancaster lance land landed landing landlord landmark lands landscape lane lanes language languages large largely "
    "larger largest larry laser last lasted lasting lasts late lately later lateral latest latin latter laugh laughed laughing laughs laughter launch launched launches launching laundry laura law "
    "lawrence laws lawsuit lawyer lawyers lay layer layers laying layout lazy lead leader leaders leadership leading leads leaf league leagues leak leaked leaks lean leaning learn learned "
    "learning learnt lease least leather leave leaves leaving lecture lectures led lee left leg legacy legal legally legend legendary legends legion legislation legislative legislature legit "
    "legitimate legs leicester leigh leisure lemon lending length lengths lengthy lens lenses leonard lesbian leslie less lesser lesson lessons let lethal lets letter letters letting level levels "
    "leverage lewis liability liable liberal liberals liberation liberty libraries library libya licence license licensed licenses licensing lie lied lies lieutenant life lifelong lifetime lift "
    "lifted lifting lifts light lighter lighting lightly lightning lights lightweight like liked likelihood likely likes likewise liking limestone limit limitations limited limiting limits "
    "lincoln linda lindsay line linear lined liner lines lineup lining link linked linking links lion lions lips liquid liquor lisa list listed listen listened listening listing listings lists "
    "literacy literal literally literary literature litigation little live lived lively liver lives livestock living lloyd lmao load loaded loading loads loan loans lobby local locally locals "
    "locate located location locations lock locked locker locking locks lodge log logan logging logic logical logistics logo lol london lonely long longer longest look looked looking looks loop "
    "loose lord lords los lose loser losers loses losing loss losses lost lot lots lottery loud louder loudly louis louise louisiana lounge love loved lovely lover lovers loves loving low lower "
    "lowered lowering lowest loyal loyalty luck luckily lucky lucy luggage luke lunar lunch lung lungs luther luxury lying lynch lyrics mac machine machinery machines mad madame made madness "
    "madrid mafia magazine magazines maggie magic magical magnetic magnificent magnitude maiden mail main maine mainland mainly mainstream maintain maintained maintaining maintains maintenance "
    "majesty major majority majors make maker makers makes makeup making malaysia malaysian malcolm male males mall mama man manage managed management manager managers manages managing manchester "
    "mandate mandatory manga manhattan manila manipulation mankind manner manners manning manor mansion manual manuel manufacture manufactured manufacturer manufacturers manufacturing manuscript "
    "many map maple mapping maps marathon marble march marched marching marco margaret margin margins maria marie marijuana marina marine marines mario marion maritime mark marked marker market "
    "marketing marketplace markets marking marks marriage marriages married marry marrying mars marsh marshal marshall martha martial martin marvel mary maryland mask masks mason mass "
    "massachusetts massacre massage masses massive master masterpiece masters match matched matches matching mate material materials maternal mates math mathematical mathematics maths matrix matt "
    "matter matters matthew matthews mature maturity maurice max maximum maxwell may maybe mayor meal meals mean meaning meaningful means meant meantime meanwhile measure measured measurement "
    "measurements measures measuring meat mechanic mechanical mechanics mechanism mechanisms medal medals media median medical medication medications medicine medicines medieval meditation "
    "mediterranean medium meet meeting meetings meets melissa melody melted melting member members membership membrane memoir memorable memorial memories memory men mental mentality mentally "
    "mention mentioned mentioning mentions mentor menu mercedes merchandise merchant merchants mercury mercy mere merely merge merger merit merry mess message messages messaging messed messenger "
    "messing messy met metabolism metal metallic metals meter meters method methodology methods metre metres metric metropolitan mexican miami mice michael michelle michigan mickey micro "
    "microwave mid middle midfielder midnight midst midwest might mighty migrant migrants migration miguel mike milan mild mile miles military militia milk mill miller million millions mills min "
    "mind minded minds mine mineral minerals miners mines minimal minimize minimum mining minister ministers ministry minor minorities minority minus minute minutes miracle miracles miranda "
    "mirror mirrors miserable misery misleading miss missed misses missile missiles missing mission missionary missions mississippi missouri mistake mistaken mistakes mistress mitch mitchell mix "
    "mixed mixing mixture mobile mobility mode model modeling models moderate modern modes modest modification modifications modified modify module mohammed moisture molecular molecules molly "
    "moment moments momentum mommy monday monetary money monica monitor monitored monitoring monitors monkey monkeys monopoly monster monsters montana month monthly months monument mood moon "
    "moore moral morality more moreover morgan morning morocco moron morris mortal mortality mortar mortgage moscow moses mosque most mostly mother mothers motion motivated motivation motive "
    "motor motorcycle motors mount mountain mountains mounted mounting mouse mouth move moved movement movements moves movie movies moving mrs much multiple mum munich municipal murder murdered "
    "murderer murders murphy murray muscle muscles museum museums music musical musician musicians muslim muslims must mutual myself mysterious mystery myth myths nail nailed nails naive naked "
    "name named namely names naming nancy napoleon narrative narrator narrow nasty natalie nathan nation national nationalism nationalist nationally nationals nations nationwide native natural "
    "naturally nature naughty naval navigation navy nazi nazis near nearby nearest nearly necessarily necessary necessity neck necklace need needed needing needle needs negative neglect neglected "
    "negotiate negotiated negotiating negotiation negotiations neighbor neighborhood neighborhoods neighboring neighbors neighbourhood neighbouring neighbours neil neither nelson nepal nephew "
    "nerve nerves nervous nest net network networking networks neural neutral nevada never nevertheless new newborn newcastle newer newest newly newport news newsletter newspaper newspapers "
    "newton next nice nicely niche nicholas nick nickel nickname niece nigel nigerian night nightmare nights nine nineteenth ninja ninth nitrogen noble nobody nodes noise noises nominated "
    "nomination nominations nominee non none nonetheless nonprofit nonsense noon nope nor norfolk normal normally norman norms north northeast northern northwest northwestern norway norwegian "
    "nose not notable notably notch note noted notes nothing notice noticeable noticed notices notification notified noting notion notorious novel novels november now nowadays nowhere nuclear "
    "number numbered numbers numerous nurse nursery nurses nursing nutrition nuts obesity object objection objective objectives objects obligation obligations obliged obscure observation "
    "observations observe observed observer observers observing obsessed obsession obstacles obtain obtained obtaining obvious obviously occasion occasional occasionally occasions occupation "
    "occupied occupy occur occurred occurrence occurring occurs ocean oceans october odd odds off offence offended offenders offense offensive offer offered offering offerings offers office "
    "officer officers offices official officially officials offset offshore offspring often ohio oil okay oklahoma old older oldest olive oliver olivia olympic olympics omega omg once one ones "
    "ongoing onion onions online only onto open opened opener opening openly opens opera operate operated operates operating operation operational operations operative operator operators opinion "
    "opinions opponent opponents opportunities opportunity oppose opposed opposing opposite opposition oppression opted optical optimal optimistic option optional options oral orange orbit "
    "orchestra order ordered ordering orders ordinary organ organic organised organisms organization organizational organizations organize organized organizing organs orientation oriented origin "
    "original originally originated origins orlando orleans orthodox oscar other others otherwise ottawa ought ounce our ours ourselves out outbreak outcome outcomes outdoor outer outfit outfits "
    "outlet outlets outline outlined outlook output outrage outrageous outright outside outstanding oven over overall overcome overhead overlooked overly overnight overseas oversight overtime "
    "overview overwhelmed overwhelming owen own owned owner owners ownership owning owns oxford oxygen pablo pace pacific pack package packages packaging packed packers packet packing packs page "
    "pages paid pain painful pains paint painted painter painting paintings pair paired pairs pakistan pakistani palace pale palestinian palestinians palm palmer pan panama panel panels panic "
    "panthers pants paper papers paperwork parade paradise paragraph parallel parameters pardon parent parental parenting parents paris parish park parked parker parking parks parliament "
    "parliamentary parody parole part partial partially participant participants participate participated participating participation particle particles particular particularly parties partisan "
    "partly partner partners partnership partnerships parts party pass passage passed passenger passengers passes passing passion passionate passive passport password past pasta paste pastor "
    "patch patches patent patents path pathetic paths pathway patience patient patients patricia patrick patriotic patriots patrol pattern patterns paul paula pause pay paying payment payments "
    "payroll pays peace peaceful peach peak peaks peanut pearl pedro peer peers pen penalties penalty pencil pending penguin peninsula penis pennsylvania penny pension pensions people peoples "
    "pepper per perceived percent percentage perception perfect perfection perfectly perform performance performances performed performer performers performing performs perfume perhaps period "
    "periods permanent permanently permission permit permits permitted perry persian persistent person personal personalities personality personally personnel persons perspective perspectives "
    "persuade persuaded pet pete peter petition petroleum pets petty phantom pharmaceutical pharmacy phase phases phenomenal phenomenon phil philip philippine philippines phillip phillips "
    "philosophical philosophy phoenix phone phones photo photograph photographer photographers photographic photographs photography photos phrase phrases physical physically physician physicians "
    "physics piano pick picked picking picks pickup picnic pics picture pictured pictures piece pieces pierce pierre pile pillow pills pilot pilots pinch pine pink pioneer pipe pipeline pipes "
    "pirate pirates piss pissed pistol pitch pitched pitcher pitching pizza place placed placement places placing plague plain plains plan plane planes planet planets planned planning plans plant "
    "planted planting plants plasma plastic plate plates platform platforms platinum play played player players playground playing plays plaza pleasant please pleased pleasing pleasure pledge "
    "plenty plot plots plug plus pocket pockets poem poems poet poetry poets point pointed pointing pointless points poison poisoning poker polar pole poles police policies policy polish polished "
    "polite political politically politician politicians politics poll polling polls pollution pool pools poor poorly pop pope popped popping popular popularity population populations porch port "
    "portable portal porter portfolio portion portions portrait portraits portrayed ports portugal portuguese pose posed poses position positioned positions positive positively possess possessed "
    "possession possessions possibilities possibility possible possibly post postal posted poster posters posting posts pot potato potatoes potential potentially potter pound pounds pour poured "
    "pouring poverty powder power powered powerful powers practical practically practice practiced practices practicing practitioners prairieville praise praised pray prayer prayers praying "
    "precedent precious precise precisely precision predecessor predict predictable predicted prediction predictions predominantly prefer preference preferences preferred pregnancy pregnant "
    "prejudice preliminary premier premiere premise premises premium premiums preparation preparations prepare prepared preparing prescribed prescription presence present presentation presented "
    "presenter presenting presents preservation preserve preserved presidency president presidential presidents press pressed pressing pressure pressures prestige prestigious presumably pretend "
    "pretending pretty prevalent prevent prevented preventing prevention prevents preview previous previously price priced prices pricing pride priest priests primarily primary prime primitive "
    "prince princess principal principle principles print printed printer printing prints prior priorities priority prison prisoner prisoners prisons privacy private privately privilege "
    "privileged privileges prize prizes pro probability probable probably probation probe problem problematic problems procedure procedures proceed proceeded proceedings proceeds process "
    "processed processes processing processor proclaimed produce produced producer producers produces producing product production productions productive productivity products prof profession "
    "professional professionally professionals professor professors profile profiles profit profitable profits profound program programme programmes programming programs progress progression "
    "progressive prohibited prohibition project projected projection projects prolonged prominent promise promised promises promising promote promoted promotes promoting promotion promotional "
    "promotions prompt prompted promptly prone pronounced proof propaganda proper properly properties property prophet proportion proposal proposals propose proposed proposition prosecution "
    "prosecutor prospect prospective prospects prosperity protect protected protecting protection protective protects protein proteins protest protestant protesters protesting protests protocol "
    "protocols prototype proud prove proved proven proves provide provided providence provider providers provides providing province provinces provincial proving provision provisions proximity "
    "psychiatric psychic psychological psychologist psychology public publication publications publicity publicly publish published publisher publishers publishing pull pulled pulling pulls pulse "
    "pump pumped pumping pumpkin pumps punch punched punish punished punishment punk pupil pupils puppet puppy purchase purchased purchases purchasing pure purely purple purpose purposes purse "
    "pursue pursued pursuing pursuit push pushed pushes pushing pussy put puts putting puzzle pyramid python qualification qualifications qualified qualify qualifying qualities quality quantities "
    "quantity quantum quarter quarterback quarterly quarters queen queens queer quest question questionable questioned questioning questions queue quick quicker quickly quiet quietly quit quite "
    "quote quoted quotes rabbit race races rachel racial racing racism racist radar radiation radical radio radius rage raid raiders raids rail railroad rails railway railways rain rainbow "
    "rainfall rains raise raised raises raising rally ralph ran ranch random randomly randy range ranger rangers ranges ranging rank ranked ranking ranks rape raped rapid rapidly rapper rare "
    "rarely rate rated rates rather rating ratings ratio rational rats raven raw ray raymond reach reached reaches reaching react reaction reactions reactor read reader readers readily reading "
    "readings reads ready real realistic reality realize realized realizes realizing really realm rear reason reasonable reasonably reasoning reasons rebecca rebel rebellion rebels rebounds "
    "rebuild recall recalled receipt receive received receiver receives receiving recent recently reception receptor recession recipe recipes recipient recipients reckless reckon recognition "
    "recognize recognized recognizing recommend recommendation recommendations recommended recommends reconstruction record recorded recording recordings records recover recovered recovering "
    "recovery recreation recreational recruit recruited recruiting recruitment recycling red redemption reduce reduced reduces reducing reduction reed refer referee reference references "
    "referendum referred referring refers refined reflect reflected reflecting reflection reflects reform reforms refreshing refuge refugee refugees refund refusal refuse refused refuses refusing "
    "regard regarded regarding regardless regards regime regiment region regional regions register registered registration registry regret regrets regular regularly regulate regulated regulation "
    "regulations regulatory rehabilitation reign reinforced reject rejected rejection relate related relates relating relation relations relationship relationships relative relatively relatives "
    "relax relaxed relaxing relay release released releases releasing relevance relevant reliability reliable reliance relied relief relies relieve relieved religion religions religious reluctant "
    "rely relying remain remainder remained remaining remains remake remarkable remarkably remarks remedies remedy remember remembered remembering remembers remind reminded reminder reminds remix "
    "remote remotely removal remove removed removing renaissance render rendered rendering renewable renewal renewed renowned rent rental rented rep repair repaired repairs repeal repeat repeated "
    "repeatedly repeating replace replaced replacement replacing replay replied replies reply report reported reportedly reporter reporters reporting reports represent representation "
    "representative representatives represented representing represents reproduction reproductive republic republican republicans reputation request requested requesting requests require required "
    "requirement requirements requires requiring rescue rescued research researcher researchers reservation reservations reserve reserved reserves reservoir reset residence resident residential "
    "residents resign resignation resigned resist resistance resistant resolution resolve resolved resort resorts resource resources respect respected respective respectively respects respiratory "
    "respond responded respondents responding responds response responses responsibilities responsibility responsible rest restaurant restaurants resting restoration restore restored restrict "
    "restricted restriction restrictions result resulted resulting results resume resumed resurrection retail retailer retailers retain retained retaining retention retire retired retirement "
    "retiring retreat retrieved return returned returning returns reunion reveal revealed revealing reveals revelation revenge revenue revenues reverse reversed review reviewed reviewing reviews "
    "revised revision revival revolution revolutionary reward rewarded rewards rhetoric rhythm ribbon rice rich richard richards richmond rick ricky rid ride rider riders rides ridge ridiculous "
    "riding rifle rifles right righteous rights rigid riley ring rings rio riot riots ripped rise risen rises rising risk risks risky ritual rival rivalry rivals river rivers road roads roast rob "
    "robbed robbery robert roberts robin robot robots robust rock rocket rockets rocks rocky roger rogers rogue role roles roll rolled roller rolling rolls roman romance romans romantic rome "
    "ronald roof rookie room roommate rooms roosevelt root rooted roots rope rose roses ross roster rotating rotation rotten rouge rough roughly round rounded rounds route routes routine rover "
    "row royal royalty rubber rubbish rude rugby ruin ruined ruins rule ruled ruler rules ruling rumors run runner runners running runs runway rural rush rushed rushing russell russia russian "
    "russians ruth sacramento sacred sacrifice sad sadly sadness safe safely safer safety said sailing sailor sailors saint saints sake salad salaries salary sale sales sally salmon salon salt "
    "salvation samantha same sample samples sampling samuel san sanctions sanctuary sand sanders sandra sands sandwich sandwiches sandy sang santa sarah sat satan satellite satellites "
    "satisfaction satisfied satisfy satisfying saturday sauce sausage savage save saved saves saving savings saw say saying says scale scales scan scandal scare scared scars scary scattered "
    "scenario scenarios scene scenes scent schedule scheduled schedules scheme schemes scholar scholars scholarship scholarships school schools science sciences scientific scientist scientists "
    "scope score scored scores scoring scott scottish scout scouts scrap scratch scream screaming screams screen screening screens screw screwed script scripture scroll sculpture sea seal sealed "
    "seals sean search searched searches searching season seasonal seasons seat seated seating seats sebastian second secondary secondly seconds secret secretary secretly secrets section sections "
    "sector sectors secular secure secured securing securities security see seed seeds seeing seek seeking seeks seem seemed seemingly seems seen sees segment segments seize seized select "
    "selected selecting selection selective self selfish sell seller sellers selling sells semester semi seminar senate senator senators send sending sends senior seniors sensation sense senses "
    "sensible sensitive sensitivity sensor sensors sent sentence sentenced sentences sentiment separate separated separately separation sept september sequel sequence sequences sergeant serial "
    "series serious seriously servant servants serve served server servers serves service services serving session sessions set sets setting settings settle settled settlement settlements "
    "settlers settling setup seven seventeen seventh seventy several severe severely sex sexual sexuality sexually sexy shade shades shadow shadows shaft shake shaking shall shallow shame shane "
    "shanghai shannon shape shaped shapes share shared shareholders shares sharing shark sharks sharon sharp sharply shattered shave shaw shawn she shed sheep sheer sheet sheets sheffield shelf "
    "shell shells shelter shepherd sheriff sherman shield shields shift shifted shifting shifts shine shining shiny ship shipment shipped shipping ships shirt shirts shock shocked shocking shoe "
    "shoes shook shoot shooter shooting shoots shop shopping shops shore shores short shortage shorter shortly shorts shot shotgun shots should shoulder shoulders shout shouted shouting show "
    "showcase showed shower showers showing shown shows shrimp shut shuttle siblings sick sickness side sided sides siege sierra sight sights sign signal signals signature signatures signed "
    "significance significant significantly signing signs silence silent silicon silk silly silva silver similar similarities similarly simon simple simpler simplicity simply simulation "
    "simultaneously sin since sincere sincerely sing singer singers singh singing single singles sings sink sinking sir sister sisters sit site sites sits sitting situated situation situations "
    "six sixteen sixth sixty size sized sizes skating skeleton sketch skies skiing skill skilled skills skin skinny skins skip skirt skull sky slate slaughter slave slavery slaves sleep sleeping "
    "sleeve slept slice slide slides sliding slight slightest slightly slim slip slipped slope slopes slot slots slow slower slowly small smaller smallest smart smarter smash smashed smell smells "
    "smile smiled smiles smiling smith smoke smoked smoking smooth snack snacks snake snakes snap snapped sneak snow soap sober soccer social socialism socialist socially societies society "
    "sociology socks sodium soft softly software soil solar sold soldier soldiers sole solely solid solidarity solo solomon solution solutions solve solved solving some somebody someday somehow "
    "someone somerset something sometime sometimes somewhat somewhere son song songs sonic sons soon sooner sophisticated sorry sort sorted sorts sought soul souls sound sounded sounding sounds "
    "soup source sources south southeast southern southwest sovereign sovereignty soviet space spacecraft spaces spam span spanish spare spark sparks spatial speak speaker speakers speaking "
    "speaks special specialist specialists specialized specially specialty species specific specifically specification specifications specified specify specimens spectacular spectrum speculation "
    "speech speeches speed speeds spell spelled spelling spells spencer spend spending spends spent sperm sphere spice spicy spider spiders spike spill spin spinal spine spinning spiral spirit "
    "spirits spiritual spite splash splendid split splitting spoil spoiled spoke spoken spokesman sponsor sponsored sponsors spoon sport sporting sports spot spotlight spots spotted spouse spray "
    "spread spreading spring springs sprint spurs squad square squeeze stabbed stability stable stack stadium staff stage staged stages stained stainless stairs stake stakes stall stamp stamps "
    "stan stance stand standard standards standing stands stanley star stare staring stark starring stars start started starter starting starts starving state stated statement statements states "
    "static stating station stations statistical statistics stats statue status statute statutory stay stayed staying stays steadily steady steak steal stealing steam steel steep steering stellar "
    "stem stems step stephanie stephen stepped stepping steps stereo sterling stern steve steven stevens stewart stick sticking sticks sticky stiff still stimulus sting stock stocks stole stolen "
    "stomach stone stones stood stop stopped stopping stops storage store stored stores stories storm storms story straight straightforward strain strange stranger strangers strap strategic "
    "strategies strategy straw streak stream streaming streams street streets strength strengthen strengthening strengths stress stressed stressful stretch stretched stretching strict strictly "
    "strike striker strikes striking string strings strip stripes stripped strips stroke strokes strong stronger strongest strongly struck structural structure structured structures struggle "
    "struggled struggles struggling stuart stubborn stuck student students studied studies studio studios study studying stuff stuffed stunning stunt stupid style styles sub subject subjected "
    "subjective subjects submarine submission submit submitted subscribe subscribers subscription subsequent subsequently subsidiary substance substances substantial substantially substitute "
    "subtle suburb suburban suburbs subway succeed succeeded success successes successful successfully succession successive successor such suck sucked sucking sucks sudan sudden suddenly suffer "
    "suffered suffering suffers sufficient sufficiently sugar suggest suggested suggesting suggestion suggestions suggests suicide suit suitable suite suited suits summary summer summers summit "
    "summoned sun sunday sundays sunlight sunny sunrise sunset sunshine super superb superhero superintendent superior superman supermarket supernatural supervision supervisor supplement "
    "supplements supplied supplier suppliers supplies supply supplying support supported supporter supporters supporting supportive supports suppose supposed supposedly supreme sure surely "
    "surface surfaces surge surgeon surgeons surgery surgical surplus surprise surprised surprises surprising surprisingly surrender surrey surround surrounded surrounding surroundings "
    "surveillance survey surveys survival survive survived surviving survivor survivors susan suspect suspected suspects suspended suspension suspicion suspicious sussex sustain sustainable "
    "sustained swallow swamp swear sweat sweater swedish sweep sweeping sweet swept swift swim swimming swing swinging swiss switch switched switches switching sword swords sworn symbol symbolic "
    "symbols sympathetic sympathy symphony symptoms syndrome synthesis synthetic syrian syrup system systematic systems table tables tablet tablets tackle tackles tactical tactics tag tagged tail "
    "take taken takes taking tale talent talented talents tales talk talked talking talks tall tamil tank tanks tape tapes tapping target targeted targeting targets task tasks taste tastes tasty "
    "tattoo tattoos taught tax taxation taxes taxi taxpayer taxpayers taylor tea teach teacher teachers teaches teaching teachings team teammate teammates teams tear tearing tears tech technical "
    "technically technique techniques technological technologies technology teddy teen teenage teenager teenagers teens teeth telecommunications telegraph telephone telescope television tell "
    "telling tells temper temperature temperatures temple temporarily temporary tempted ten tenant tenants tend tended tendency tender tends tennis tense tension tensions tent tenth tenure term "
    "terminal terminated terms terrace terrain terrible terribly terrific terrifying territorial territories territory terror terrorism terrorist terrorists terry test testament tested testified "
    "testify testimony testing tests texas text textbook textile texting texts texture thai than thank thankful thankfully thanks thanksgiving that thats the theater theaters theatre theft their "
    "theirs them theme themed themes themselves then theological theology theoretical theories theory therapeutic therapist therapy there thereafter thereby therefore theres thermal these thesis "
    "they thick thickness thief thin thing things think thinking thinks third thirds thirteen thirty this tho thomas thorough thoroughly those thou though thought thoughtful thoughts thousand "
    "thousands thread threads threat threaten threatened threatening threatens threats three threshold threw thrilled thriller throat throne thrones through throughout throw throwing thrown "
    "throws thrust thumb thunder thursday thus ticket tickets tide tie tied tier ties tiger tigers tight tightly till tim timber time timely times timing timothy tiny tip tips tired tires tissue "
    "tissues titans title titled titles toast tobacco today todd toddler together toilet token told tolerance tolerate toll tom tomato tomatoes tommy tomorrow tone tones tongue tonight tons tony "
    "too took tool tools tooth top topic topics topped tops tories torn tornado torture tortured tossed total totally touch touchdown touched touches touching tough tour touring tourism tourist "
    "tourists tournament tournaments tours toward towards towel tower towers town towns township toxic toys trace traced traces track tracked tracking tracks traction tractor tracy trade traded "
    "trademark trader traders trades trading tradition traditional traditionally traditions traffic tragedy tragic trail trailer trails train trained trainer training trains traits trans "
    "transaction transactions transfer transferred transfers transform transformation transformed transit transition translate translated translation transmission transmitted transparency "
    "transparent transplant transport transportation transported trap trapped traps trash trauma traumatic travel traveled travelers traveling travelled travelling travels travis treason treasure "
    "treasurer treasury treat treated treating treatment treatments treats treaty tree trees tremendous trend trends trent trevor trial trials triangle tribal tribe tribes tribunal tribute trick "
    "tricks tricky tried tries trigger triggered trillion trilogy trinity trip triple trips triumph troops trophy tropical trouble troubled troubles trout truck trucks true truly trump trunk "
    "trust trusted trustees trusts truth try trying tube tubes tucker tuesday tuition tumor tune tuned tunes tunnel tunnels turkey turkish turn turned turner turning turnover turns turtle "
    "tutorial tweet tweeted tweets twelve twentieth twenty twice twilight twin twins twist twisted twitch twitter two tyler type types typical typically typing ugly ukrainian ultimate ultimately "
    "ultra umbrella unable unacceptable unaware unbelievable uncertain uncertainty uncle unclear uncomfortable uncommon unconscious under undercover undergo undergraduate underground underlying "
    "underneath understand understanding understands understood underwater underway underwear undoubtedly unemployed unemployment unexpected unfair unfortunate unfortunately unhappy unified "
    "uniform uniforms union unions unique unit unite united units unity universal universe universities university unknown unless unlike unlikely unlimited unlock unlocked unnecessary unpleasant "
    "unprecedented unreasonable unrelated unstable unsure until unusual unusually unveiled unwanted upcoming update updated updates upgrade upgraded upgrades upload uploaded upon upper upset "
    "upside upstairs upwards uranium urban urge urged urgent urine usage use used useful useless user users uses usual usually utah utilities utility utilize utilized utter utterly vacant "
    "vacation vaccine vaccines vacuum vagina vague valentine valid valley valuable valuation value valued values valve vampire van vanilla variable variables variant variation variations varied "
    "varies varieties variety various vary varying vast vatican vault vector vegan vegas vegetable vegetables vegetarian vegetation vehicle vehicles veins velocity velvet vendor vendors venice "
    "venture ventures venue venues venus verbal verdict verified verify vermont vernon verse verses version versions versus vertical very vessel vessels veteran veterans veterinary via viable "
    "vice vicinity vicious victim victims victor victoria victorian victories victory video videos vienna vietnamese view viewed viewer viewers viewing views vikings villa village villages "
    "villain vince vincent vintage vinyl violate violated violation violations violence violent violet viral virgin virginia virtual virtually virtue virus visa visibility visible vision visions "
    "visit visited visiting visitor visitors visits visual vital vitamin vivid vladimir vocabulary vocal vocals vodka voice voiced voices vol volcano volleyball voltage volume volumes voluntary "
    "volunteer volunteers vote voted voter voters votes voting voyage vulnerable wage wages wagon waist wait waited waiting wake waking walk walked walker walking walks wall wallet walls walsh "
    "walter wandering wanna want wanted wanting wants war ward wardrobe warehouse warfare warm warmer warming warmth warned warner warning warnings warrant warren warrior warriors wars was wash "
    "washed washing washington waste wasted wasting watch watched watches watching water waters watts wave waves waving way wayne ways weak weaker weakness weaknesses wealth wealthy weapon "
    "weapons wear wearing wears weather web webster wedding weddings wednesday weed week weekend weekends weekly weeks weigh weighed weighing weight weights weird welcome welcomed welcoming "
    "welfare well wellington wells welsh wendy went were west western wet whale whales what whatever whats whatsoever wheat wheel wheeler wheels when whenever where whereas wherein wherever "
    "whether which while whilst whiskey whistle white whites who whoever whole wholesale wholly whom whore whose why wicked wide widely wider widespread widow widowed width wife wild wilderness "
    "wildlife will william williams willie willing willingness wilson win wind window windows winds wine wines wing wings winner winners winning wins winston winter wiped wire wired wireless "
    "wires wisdom wise wish wished wishes wishing witch with withdraw withdrawal withdrawn within without witness witnessed witnesses wives wizard woke wolf wolves woman women won wonder wondered "
    "wonderful wondering wonders wont wood wooden woods woody word words wore work worked worker workers working workout workplace works workshop workshops world worlds worms worn worried worries "
    "worry worrying worse worship worst worth worthless worthy would wound wounded wounds wow wrap wrapped wreck wrestling wright wrist write writer writers writes writing writings written wrong "
    "wrote yacht yahoo yankees yard yards yeah year yearly years yelled yelling yellow yemen yep yes yesterday yet yield yields yoga york yorkshire you young younger youngest your yours yourself "
    "yourselves youth zachary zero zombie zombies zone zones ").split())   # common words a misread word may be turned into
_REAL = frozenset(("aan aang aas abject aboutit aboveground absoluto abusivo abuso academically academies acceptability acl acoustically acr acta activista activo adama adaptability adapting adaption adda adept "
    "administrativo admiro adulta adulthood adverso aesthetically aff affordability africana afterbirth aftercare afterlife aftermarket afterschool aftershave aftershock aftertaste afterthought "
    "aga agencia aida aide aided aides aight aii ail ain ait aix akin alberto ald alder alene alexandre ali alight alivia aller allergie alleyways allium alloy allyl alm alms alon alot alr alt "
    "altarpiece alternation alternativo alternativos altitudes ama amando ambitions ame americana amg amie analytica andersen andres ane ang angelfish angell angelo angie anglo angola animo anion "
    "annabelle anta antonia anu aon aorta aot apace aporta applegate applejack applesauce applewood apposite arabie arable arc arca arcas archivo archivos arder areal arenal ares arf argentino "
    "argumenta arid arl arma armar armer aro arr arrowhead arrowheads arrowroot arrowsmith artista artistically asa aslan assemblywoman assessing atar athena athletically atl atomically atop "
    "atout att attar atty auch audiobook audiobooks audiotape audiovisual auger aught aun aur auspicious australis aut authentically autobiography autobuses autocontrol autocorrect autodesk "
    "autofocus autograph autoimmune autoimmunity automaker automakers automate automotor autopilot autorise autoroute autoroutes aver awn awning awoke aye bab baba babby babel babyface "
    "babysitting backspace backswing bacterial badgering baek baffle baffles baga bail bailing bails baines bair bald bali baller ballgame balling ballpark ballplayer ballpoint ballroom balt "
    "banda bandaged bandages bandanna bandcamp banded banding bandleader bandmates bandstand bandwagon bandwidth bandy bane banging banknote banknotes bankroll bankside bara barbershop bard bared "
    "barefaced barefoot bari baring baris barman barn barret barring barrow barrymore bas basa baseballs baseboard basel baseline basses basswood bastan baston bat bate bated bates bather "
    "bathhouse bathrooms batlle batt battlefields battlefront battleground battlegrounds battleships battlestar bau baud bawl bawling bax bayes beachfront beachhead beachside beachwear bead "
    "beaded beading beads beal beanstalk bearcats beards bearings bearskin beata beaton beatrice beefsteak beek beem beet beets bef beforehand beheld beit bel bela belie bella bellflower belling "
    "bello bellwood bellybutton belter belting belts benchmark benchmarking benchmarks bends bene bennie ber bere beri bering bern bess bests bestseller bestsellers bestselling beth beto bets "
    "bette bettor betts bex bey bide biding biking bil bile biliary bilis billa billboards biller billones bim bint bios bip bir birch birdcage birdhouse birdsong birthdays birthmark birthplace "
    "birthrate birthright birthstone bis bitterroot bittersweet bitty bizarro blackbeard blackberry blackbird blackbirds blackboard blackburn blacked blackface blackfeet blackfish blackfoot "
    "blackguard blackhawks blackhead blackheads blackheart blacking blackjack blacklist blacklisted blackmail blackmore blackpool blackrock blacksmith blackwater blackwell blackwood blaine blas "
    "bleed blindfold blindfolded blindside blindsided blissfully blockages blockchain blockhead blockhouse bloke blond bloodbath bloodletting bloodline bloodlines bloodshed bloodshot bloodstained "
    "bloodstock bloodstone bloodstream bloodsucking bloomfield blowfish blowhard blowhole blowjobs blowpipe blt bluebeard bluebell blueberry bluebird bluebirds bluefish bluegrass blueprint "
    "blueprints bluetooth boardinghouse boardroom boardwalk boas boathouse boating boatload boatwright bodybuilder bodybuilders bodybuilding bodyguard bodyguards bodysuit bodyweight bodywork boer "
    "boers boing bolder boldface bole boles bolling bollo bollywood bolt bom bomba bombones bondholders bonehead boneheaded boney bong bonk bonkers bonner bonnes bono bonos boof bookbinding "
    "bookcase bookkeeper bookkeeping booklets bookmaker bookmakers bookmaking bookmark bookmarked bookmarks bookmobile bookplate bookseller booksellers bookselling bookshelf bookshop bookshops "
    "bookstore bookstores bool boon bootcamp bop bor borderlands borderline bore bornes boron bosa bose bot bota botch bothwell boton bottleneck bottlenose boue bour bow bradshaw brainchild "
    "brainpower brainstem brainstorm braintree brainwash brainwashed brainwashing brainwave bram brandi brava braveheart brawn breadbasket breadboard breadfruit breadwinner breakaway breakdowns "
    "breakneck breakwater breastbone breastfeed breastfeeding breastplate breaststroke breathtaking bricklayer bricklaying brickwork brickyard bridewell bridgehead bridgeport bridget bridgewater "
    "briefcase brindle briny britton broach broadband broadchurch broadhead broadleaf broadsheet broadside broadsword brod brokenhearted brokerage brokerages brooding brownfield bruna brune "
    "brushwood brushwork bsd bsn buddhahood buff buffon bug bul bulkhead bulkheads bulla bulldogs bulletproof bullfight bullfighter bullfighting bullhead bullhorn bullshitting bum bumble bums "
    "bung bunt bunter bunting bur burdon burnside burr burris burry burt bushcraft bushfire bushmaster businesspeople businessweek businesswoman busybody butin butterball buttercream butterfield "
    "butterfingers buttermilk butterworth butthole butthurt buttonhole butts butty buzzfeed buzzword buzzwords cabinetmaker cade caf cago cain caine caire cakewalk cal cale cali calla callar "
    "callaway calor camel camo campa campbell campfire campground campgrounds campsite campsites campuses candidato candidatos candies candlelight candlestick candlesticks canne cannonball canse "
    "cantones cantwell canvassing capa capel capo capper capstone cara cardboard cardholder cardstock cardwell carefree caregiving caressing caretaking carga carles carly carne carnot caro caros "
    "carp carper carswell cart casebook caseload casework caseworker cashflow cashmere casier caso casos casta castaway caster castrate castrated casts cata catalogne catchphrase catchphrases "
    "cate catskill cautions ccp cdd ceasefire cede ceding cella cellar cellphone cellphones celt celts centerfield centerline centerpiece centrally centrepiece centring centro centros centurylink "
    "cep cere cern cerner certainties cesse cest cesta chairlift chairperson chairwoman chal cham chancel chapped char characteristically charnel charr charterhouse chartes charting chatroom "
    "cheapside cheater checkbook checklist checklists checkmate checkpoint checkpoints cheekbone cheekbones cheeked cheerfully cheerleader cheerleaders cheerleading cheesecake cheesecloth "
    "chessboard chested chesterfield chestnuts chet chic chicle chicles childbearing childbirth childcare chili chino chins chock choirmaster choirs chomp chp christchurch christiana chromebook "
    "chromecast chronically churchyard ciara cinemascope citywide clack clad clan clare clarice claro clase clases classically classmate classmates classrooms classwork clave claymore clays "
    "cleansing clearinghouse clearwater clement clements cleric cliffside clift clinica clinically clipboard clive clockmaker clockwork clog clogs clon clone cloro clothesline clough clover "
    "clowns clubbed clubhouse cluck clump cmg cne cnt cnte coastguard coastline coastlines coats coble cockburn cocked cockfighting cocking cocksure codename codenamed codo codos coffeehouse coge "
    "cognitivo cohn coiling coinbase coining cokes coldplay coldwater coleridge collage collarbone collecter colm colo colorada colorfully colton columna colvin combattent combe comebacks "
    "comedies comer comers comically commonplace commonsense como comp comparativo competitivo completo complied compote compromiso comps coms con concertmaster conch concreto conditionally "
    "confirma conga congresswoman conner connie conning consecutivo considera constitutionally constructivo consumo contacta contenta continuo continuons continuos contracter contre controla "
    "contusion conventionally convoy cookbook cookbooks cooperativo cooter copa cope copperfield copperhead copyrights copywriter copywriting cor cord cords cored cores coring cornball cornbread "
    "corne cornes cornfield cornflour cornflower corning cornmeal cornwall cornwell coro corporal corrie cosh cosmically costal costing costo cot cote cots cottonmouth cottonseed cottontail "
    "cottonwood councilwoman countrywide countywide coursework courthouse courtroom courtside courtyard courtyards couvert cove coverages cra crackhead craps crass creativo creekside cress "
    "crested cresting crimea criterio critica croate crock croft crone crook crossbones crossbreed crossfire crosshairs crossrail crossroad crossroads crosswalk crossways crossword crosswords "
    "crow crowdfunding crows crudo cruelly crystalline csiro csp csr cst cubo cubs cuit cul cull culling culs culturel curso curveball cuter cutlet dac dale dales dally dancefloor dancehall dane "
    "dangerfield dara dared daredevil dares dari daring darkroom darrin darting dash dass databases datacenter datasets dateline datos dav dawns daya dcc deadbeat deadhead deadlift deadlines "
    "deadlock deadlocked deadpool deadwood dealerships dearborn dearly deathmatch deathtrap deathwatch dec decido decime decisivo declaro decode decorativo decoy deepwater deerfield deerskin dees "
    "defamed defect defected defection defective defensivo definitivo deg delightfully dell della demain demanda dement democratically demographically den dene deng denso dent deon dependa "
    "dependability depleted deported deportment deposita derail derailed deriving derk dermis designa desktops destructivo detects devonport diamondbacks diaria dic dickhead dickheads dier "
    "dietrich diff digitally dignify dimensionally dimer dinnertime dio dione dios dip diplomatically diplomatie dips directionally directora directrice discloses disclosing discours dise "
    "dishwashing diversify diverso divino dns doan docent dock docs doctora documenta dod dodgeball doe doers doily dolla dollhouse dolt doma domestically donar donc donny dono doo doop doorbell "
    "doorframe doorkeeper doorstep doorstop doorways dore dori dork dosed dosing dota dote doted dotes doth doting doto dou doubleheader doubletree doubted doughnuts dove downswing dragonball "
    "dragones drainpipe dram dramamine drap draps draught drawbacks drawbridge drawl drawstring dray dreamcast dreamworks dreamworld dressmaker dressmaking drg driftwood drinkwater drivel "
    "driveshaft drivetrain driveways dropkick droplets dross drown drugstore drumbeat drumhead drumline drumstick drumsticks dua dub dubs duc duckworth dudo duel dues dulce duly dumbasses "
    "dumbbell dumbbells dumbfounded dunne duo durch duster dynamically eachother ealing ean eap eared earthbound earthwork earthworks earthworms easel eases eastbound easternmost eastlake "
    "eastleigh eastside eastwood easygoing eaton eats eave economica economie economista edd edgewater edgewood edil editar editora educationally eff eggshell eider eightfold elated eld "
    "elderberry eldest electrically electronica electronically eludes emg employability enda enduro ene enfer enfers enforceability englishwoman ente entera enthusiastically entirety entitles "
    "environmentally eoin epically epicenter erie ers escapo esr esse est estare esten ether ethers ethnically ethnie eur eure eut eve evensong eventide evergreen everlasting everly evermore "
    "evernote everyones everytime ewen exceptionally exclusivo exhibir exil exista exorcise experimenta experimentally experta explosivo explosivos exporta expresa extracellular extrajudicial "
    "extrasolar extraterritorial extraversion extremo eyestrain fable fables facelift facepalm faceplate facetime fag fairbanks fairchild fairfield fairground fairgrounds fairtrade fairview "
    "fairways fairytale fairytales fait faithfully faits fakes faking fal falk falla fallon fallow falsehood falso falten fameuses familles fantastically farce fard fare farine faris farmed "
    "farmhouse farmlands farmyard fart fastball fastbreak fatherhood fatten favorito favoritos fax faxes fcc fea fearfully fearing featherstone fec feedstock feelgood feld felling fellowships "
    "fells fen fend fender feo feos fer fermer ferryboat fest fester fiat fiberboard fiberglass fide fie fieldwork fier figurehead fil filename filesystem filler fillers fillmore filmmaker "
    "filmmakers filmmaking filo fils fim fingerboard fingernail fingernails fingerprint fingerprinting fingerprints fingertips finito fino finos fip fir fireball fireballs firebird firebrand "
    "firefight firefighter firefighters firefighting firehouse firelight fireplace fireplaces firepower fireproof fireside firestorm firewall firewalls firewood firework fireworks firma firs "
    "firstborn firsthand fishbone fishtail fitt fitter fitters fivefold flagpole flagstaff flashbacks flashlight flashlights flashpoint flatbread flatbush flathead flatiron flatmate flaw flay "
    "fleetwood fleur flintlock flintstones flipside flog floodgate floodgates floodlight floodlights floodplain floodwater floodwaters floorboard floorboards flot flots flowchart foal foals "
    "focussing fod foe foes foil foiled foiling foils folktale folles fon fonce fone fons foo foodservice foodstuff fook foolhardy fooling foolproof footballs footbridge footfall foothill "
    "foothills foothold footlights footlocker footloose footnote footnotes footpath footpaths footprint footprints foots footstep footsteps footwear footwork fop forcefully forensically "
    "forevermore forger forgettable forgo forma formar formers formwork forthright forthwith fortnight fot fountainhead fourfold fours foursquare fout fow frack fracking fractionally frail fram "
    "framer frameworks framing francia francisca frankfort frans frap frederic fredrick freeboard freeborn freefall freeform freehand freehold freeholder freelance freemason freeport frees "
    "freestanding freestone freestyle freeview freeways freewheel freewill frenchwoman freshwater frick fricking friedrich friendlies friendships friendzone fries frilly fromages frome frontally "
    "frontbench frontline frontlines frontrunner frosh frostbite fruitcake fry frying fucker fuckhead fullbacks fulltime fuming functionally funda fundraising funes funnel funnels furies futuro "
    "futuros gaa gaal gad gag gaines gainfully gainsborough gaius gale gales gallen gam gamecock gamekeeper gameplan gameplay gamestop gane gangbang ganglion gard gardons gare gares gat gatehouse "
    "gatekeeper gateshead gateways gato gatos gavel gaye gears gearshift ged gees gel geld gels generale generates generational generically generics genetically geno gentlewoman genuino "
    "geographically ger gers ges geta ghostwriter gingerbread girlfriends girlhood girt giveaway gladstone glasshouse glebe globo gloss glosses goad goalkeeping goalposts goalscoring goaltender "
    "goat goats goin gol goldfield goldfields goldfinger goldfish goldmine goldsmith goldstone goldwater goma gome gomes gong goodluck goodreads goodrich goodwood goodyear gooseberry gooseneck "
    "gop gor gorman gorra gory gos gots gouge gove goy gracefully gracie grado grados grains gram grama grandchild grandchildren granddaddy granddaughter granddaughters grandfathers grandkids "
    "grandmaster grandmothers grandparents grandsons grandstand grandstanding grandview granito graphically grasa grasslands grassroots gravel gravesend graveside graveyard graveyards greenbelt "
    "greenfield greenhill greenhorn greenhouses greenleaf greenlight greenpeace greensand greenside greenspan greenwood greve gridiron gridlock grindstone groat grog groin groundbreaking "
    "groundswell groundwater groundwork grovel groves growl gsp guarda guardhouse guardrail guesswork guesthouse guidebook guidebooks guideline guido guildford guildhall gulfstream guna haa habe "
    "habita habitability habitar hable hables hacks haf hag hahahaha hail hailey hails hairball hairbrush haircuts hairdressing hairline hairpiece hairstyle hairstyles hal halfhearted halfpenny "
    "halftime halla halley hallmark hallmarked hallmarks hallow hallways halt halts hame hamer hammerhead hammersmith han handbags handball handbooks handbrake handcraft handguns handheld "
    "handlebars handmade handmaiden handpicked handprint handrail handsets handshake handspring handstand handwork handwriting handwritten haney hank hanker hanks hap happenstance har harald "
    "hardaway hardball hardbound hardcore hardcover hardheaded hardline hardships hardwired hardwood hardwoods hardworking hare hares hariri harpercollins harrier harries hase hast hath hatt "
    "hattie havel havelock haves haw hay haye headband headbands headboard headbutt headdress headfirst headgear headhunter headlamp headlight headlights headlined headliner headlining headlock "
    "headlong headmaster headmistress headphone headpiece headquarter headrest headroom headsets headshot headshots headstock headstrong headteacher headwater headwaters headwear healed "
    "healthcare heartbeat heartbeats heartbreak heartbreaking heartbroken heartburn heartfelt heartstrings heartwarming heartwood heats heatstroke heatwave heavyweight heavyweights heed heer heil "
    "helder hele heli helio hella hellfire hellhole hells helly helmer helpfully helpline heme hen henceforth heng hep hera hereafter hereford herein herewith hern heroically hes het hetty hew "
    "hia hid hideaway highball highborn highgate highlands highlighter highlighting highschool hightower hike hikes hillbilly hillsborough hillside hillsides hillsong hilly hilt hindustan hir "
    "hiro hitch hitches hite hitter hlm hoar hoard hoarding hoards hob hocking hod hof hoh hol holdfast holdsworth holidaymakers holo hom homebody homebound homebuilder homebuyers homecoming "
    "homegrown homelands homemaker homemaking homeowner homeowners homeownership homepage homeroom homeschool homesick homesickness homestretch homewood homeworld homo homos homs hon hondo hone "
    "honeymoon honeywell hons hooking hooks hoot hoots hopewell hoppy hore horizontale horizontales hornbeam hornbill horne horner horrifically horsehair horseplay horsepower horseracing "
    "horseshoe horseshoes horus hos hoss hostages hotch hotly hottie hotties hound hourglass houseboat housebound housebreaking housebuilding houseguest houseguests householder householders "
    "housekeeper housekeeping housemate housemates houseplant housewarming housewife housewives housework hove howl howling howls hox hoy hps hsa hss hst hubble hugo hulk hulls humana humankind "
    "humeur hunch hundredfold hungerford hurl hurled hurling hurr hurried hurst hus hush hut hutt hutton huye hye icc ico idealist ides idiota ied ifs ignoro ils imagino imago impacta impart "
    "imparted imparts impassible importa impresa incentivo incentivos incidentally incl inclusivo incompleto indies indio ine infact infanta infer infernal infinito info informally innermost ino "
    "institutionally instituto instrumentally inte intensify intensivo intenso interactivo internat intocable intonation invito iones ios iot ironically ironie ironside ironsides ironstone "
    "ironwood ironwork ironworks irs issac ita itt ivar jab jabs jackhammer jackknife jacksons jae jag jailbird jailbreak jailhouse jain jakes janes japon jaunes jeb jee jellyfish jeon jeta jett "
    "jetty jinn jlm joan joc jock joel joffrey jog joh johnsons jolly jonathon jonny joo jordon joues judgemental juha jumpstart jumpsuit jumpsuits juno kale karina kato keepsake keg kegs kelty "
    "kev keystone kickbacks kickboxing kickstart kickstarter kil killa killy kilometros kilt kilter kindhearted kingfish kingfisher kingmaker kingwood kitt kitts klm knack kneel knighthood "
    "knightsbridge kylo ladybird lagan lager lagged lagging lago lah lakefront lakeshore lakeside lakeview lakewood lal lall lamplight lampshade landon lang langer lank lapping lard largemouth "
    "largo las lasers lass lat laud lauded lauder lauds laughingstock lav lave laver lax lcc lcd lcs lea leach leaching leaded leaderboard leaflets leales leans lear leas leasehold leat "
    "leatherhead lec lech ledge leek leeks leen leftfield leftmost lege legenda legging legislativo lego leman len lena lend lender lends leng lennon lent leo leon leonie ler les lesa lessen "
    "lessens lessor lett letterhead letterpress leve lever levers leves lew ley lian liang lias lic lien liens lier lifeblood lifeboat lifeboats lifecycle lifeguard lifeguards lifeline lifesaving "
    "lifespan lifestyle lifestyles lightfoot lightheaded lighthearted lighthouse lighthouses lightroom lightyear lill lim limber lime limes liming limita linc lindo linea lineages linkages lino "
    "lio lionheart lionsgate lip lipa liso liss lista liston lite litoral litt littlefield littlejohn livermore liverpool livestream livingstone lll loa loader loaders loaf loaning loaves lob "
    "locale lockport locksmith lockwood lod lodgepole lof loft loge logically logie logs loi loke loll lols lond longboat longfellow longford longhair longhand longhorn longhorns longleaf "
    "longshore longshot longstanding longstreet longterm longtime longue longview longwood longworth lookalike looker lool loon loons loophole loopholes lop lor lorn lorry lors losa lota lote "
    "loudon loudspeaker loudspeakers lovebirds lovecraft lovelock lovemaking lovering lovesick lowercase lowermost lowers lows loyally loyalties loyer loyers lts lube lukewarm lumped lumping "
    "lunchroom lunchtime lune lunes luthor maad maan maas madeline mado mae mag magically magie magnetically maidenhead mailboxes maillots mainframe mainline mainspring mainstay maintenant mairie "
    "makeshift mako malden malestar mali malo malos mam mame mammy mamo mandato mang mangal mango mania manier manna mao mapa mara marblehead marca marches mareo mares marg marginally mari "
    "mariage mariages marian marilla mariner mariners marinos marins maris markers marketability marketplaces marla marlin marlo marlon marnie marr marshalls marshfield mart marv masa masque "
    "massacres massaged massages massaging mast mastercard masterchef masterclass masterfully mastermind masterminded masterminds masterpieces masterplan masterwork matar matchbook matchmaker "
    "matchmaking matchstick mathematica mather mathers mato matos matterhorn mau mav mayer mcat mch mealtime meaningfully mear meatball meatballs meats mechanically medallion medallions medallist "
    "medallists mede medial mediapart medio meed meer meetinghouse mel memberships mer merc meri mero mesa meses messaged metalcore metalwork metalworking metro metros meu meuse mias mico "
    "middleweight mikel miko milch mili milkshake milkweed milla millhouse millones millwall millwork millwright milo milos milt minar mindfully mindsets minecraft minefield miner minera minerai "
    "mino minors minos minuto minutos miquel mirando miri misa mite mites mitt mitts miu mlle mln mme moaning moans moc mod modal modding modem moderated moderates moderating modo modos modulo "
    "moen moine moke mole moles moll molting moma momenta momo moneybags mongo monumentally moonbeam moonlight moonlighting moonrise moonshine moonstone moonwalk moot mop mopping mops moran "
    "morehead morehouse morel moria morley morningside morningstar mosses mossy mot mote moth motherboard motherboards motherfucking motherhood motherwell moths motivo motorbike motorbikes "
    "motorboat motorcycles motorcycling motorways mott mountainside mousetrap mouthpiece mouths mouthwash moy moyes mra msc msd msn msp msps muni munn musically naan nall nameplate namesake namo "
    "nan nape nar narine narrativo nat natch nate nationhood nativo naturel navel naw ncr nct neat neckline needlework nef negativo neill nel nell nen nene neon nevado neverending nevermind "
    "nevermore newscast newsfeed newsflash newsletters newsnight newsprint newsreader newsroom newsstand newsstands newsweek newswire newsworthy niall niceties niches nicho nicknamed nicknames "
    "nico nightclub nightclubs nightdress nightfall nightlife nightshade nightstand nightwear nightwing nineteen nineties nino niue nme noblewoman nock nodos nof nole nome nonesuch nono noodle "
    "noontime nori norma northbound northeastern northernmost northfield northridge northside northstar northwood nosedive notebook notebooks noteworthy notional notionally notions noto nou "
    "novela novelties nse nuls nutritionally nutshell oakes oases oats observo occident occidental oceana oceanfront oceanside oct odom oft ogg oir oit olay olivo olly omissions ongle ongles onn "
    "ono ont ontological ony oop oops opencast openwork operationally operativo optimistically optionally ora orchestral ore oreo oreos organically organizationally orgue origina orm ort ory oss "
    "otf otherworld ott otter otters ouf oups outermost outerwear outs overage overcame ovoid oye oyen oyes oyo paar paas pacemaker pacemakers packaged packer packets paco pag paging pago pagos "
    "paie painfully painkiller painkillers painstaking paintball paintbrush paints pales palin pall palo pam panicking panthera pap pape paperbacks paperboard paperclip papermaking paperweight "
    "paradiso parado parches parenthood pari pariah parka parklands parles parr parry parta partagent partages parter partridge pasa pase pases passages passageways passbook passcode passible "
    "passports passwords pasted pastel pasting pastoral pat patchwork pate patentability pathetically pathways patricio patriota patter pau paulo pauls pauta pav paving paye payes paysages "
    "paysanne pcp pcr pct peacefully peacekeeper peacekeeping peacemaker peacemaking peacetime peachtree peart peel peels peet peint peints pelar pell pennyworth pep pepe peppercorn percentages "
    "perch pere peri perils perl permita pers persona personhood pert pese pest pester pests peta peterborough peto petter peu peur phill phillies phono photochemical photochemistry photocopies "
    "photocopy photoelectric photoelectron photographically photographie photojournalism photojournalist photometric photoreceptor photosensitive photoshoot photoshop photosphere photosynthesis "
    "photosynthetic phototherapy pian pica pickford pickpocket piecemeal pieles pies pilcher pilla pillowcase pineapple pineapples pinewood pino pipelines pipework pirie pisa pitts pius pizzagate "
    "placeholder plainfield plana planea planer planeta planking plano planos planta plantear plaque plat platelets plato platos plats playa playability playbill playbook playera playfield "
    "playfully playgrounds playhouse playlist playlists playmaker playmaking playmate playmates playroom playstation plaything playthrough playtime playwright playwriting plazo plotline ploy pme "
    "poach pock pocketbook pocketknife poema poeta pof poil poils pointer pol polestar poli policewoman policyholder policyholders policymakers policymaking polis politica polla polo polos ponts "
    "poolside poorhouse popper pork porta portability porterhouse porthole portly portside portsmouth posea positivo poss posses poste potent potes pots pott potting potts potty poursuit "
    "poursuite powerball powerboat powerfully powerhouse powerhouses powerlifting powerplant powerplay powerpoint powertrain poy pra practico praiseworthy prc pre preciso predictability "
    "preferring premierships preparo preposition presa prescrit presenta presidenta pretest prier priesthood primetime primitivo primo princesa printmaking prissy problema procesa productivo "
    "productrice profil profils profitability profite profites programa progresa promete proofread proofreader proofreading proportionally proscribed proscription prot protectrice protesta "
    "protestors provisionally provo psn psst psy psychiatrie psychically publically publie puffing pul puli pulis pulso punchline pupper pur puro purposefully purring purs puta putt putts "
    "qualifies quantify quarterbacks quarterfinal quarterfinals quartermaster queensberry quests quicksand quicksilver quickstep quier quil quilt quire quitar quito quittent raad raaf rab rabat "
    "rabin racecourse racehorse racehorses racetrack rack racket rackets racks radioactive radioactivity radiocarbon radiograph radiographic radiohead radiologic radiological radiometer "
    "radiometric radiosurgery radiotelephone radiotherapy rafe rager ragged railroads raina raincoat raindrop raindrops rainforest rainforests rainstorm rainwater rake rakes raking ram raman rame "
    "rams rangel rango rangos rapes rapeseed rapping rares raring raro rase rask raster rata rato ratos ratty rau rav raver rax rcd rcp rea reacher readability readied readjust readmission "
    "realistically reallocate reallocation realtime realty ream reams rearguard rearing rearrange rearranging rears rearview reb rebellions reck reddy reef reem reet reforma regarda regionally "
    "regretfully regrettable relativo relativos relato relatos relics relict relire reman remate reme remedios remoto ren rend rends rentrent repart repealed repealing repeatability reporta "
    "reportages reportera representa representativo representativos republicana respecta respectability respectfully respectivo responda restarts rested rester restrain restroom restrooms rests "
    "resulta retiro reverso rew reword rhe rheology rhetorically rhin rho rhus ria ric ricker rickets rickshaw rico rieles ries rightfully rightly rightmost rightwing rim rime ringleader "
    "ringmaster ringside ringtone ringtones ringwood rioting rip ripper rips rires risers ritter rivera riverbank riverboat riverfront riverhead riverside riverview roach roaches roadblock "
    "roadblocks roadhouse roading roadkill roadmaster roadshow roadside roadways roadworks roam roams roar roberta robinsons roce rockaway rocker rockers rockfish rockford rockstar rockwell "
    "rockwood rod rodar rodd roh roid roleplay roleplaying rom romain romains romana romantically romo ron rone roo roofed roofs rooftops rooks roommates roost rootstock roped roque rosa roseanne "
    "rosehill rosemary rosewood rost rother rots rotted rotter rotting roule roundabout roundhouse roundtable rower rowers roy royally royalties rube rucker rudo ruina ruiner ruines rulebook "
    "rulemaking rum rumor rune runes rushmore saber sacks saf safari safeguard safeguards safekeeping safeties sag sail sailer saine sainthood sait sal sala salar salarios salen salesforce "
    "salespeople salesperson saleswoman salman salomon saltpeter saltwater salty salve sandbags sandbank sandford sandpaper sandro sandstorm sans santo sar saran sari sate sau saud saul sav saya "
    "sayed sayings sca scaled scape scares scaring scat scc schoolboys schoolchildren schoolcraft schoolgirl schoolgirls schoolhouse schoolmaster schoolmate schoolmates schoolroom schoolteacher "
    "schoolwork schoolyard scientifically scoff scone scones scoreboard scorecard scoreline scour scoutmaster scrapbook screenplay screenplays screenshot screenshots screenwriter screenwriters "
    "screenwriting screwball screwdriver sealing sear searchlight seared searing sears seasonally seatbelt seau sec secondhand secreta secretory secs seein seel seema sel selectivo sella sels "
    "seme sen senda seng sens sensationally sentimentally seok ser serions serios sers sert serviceability servo ses seta sett setter setters seul seuls sevenfold seventies severity severo shack "
    "shadowbanned shae shalt shamefully shap sharan shareholder shareholding sharepoint sharpshooter shat shawl shee sheepskin sheeting sheil shel shellfish shep shew shing shitting sho shockwave "
    "shod shoehorn shoemaker shoeshine shoestring shone shoo shoop shopkeeper shoplifting shor shored shoreditch shoreline shorelines shoring shortages shortbread shortcake shortcoming shortcuts "
    "shortfall shortfalls shorthand shorthanded shortlist shortlisted shortstop shortwave shotguns shove showboat showcases showpiece showroom showrooms showrunner showtime shuffle shul shutdowns "
    "shuttlecock sid sideboard sideburns sidekick sidekicks sideline sidelined sidelines sidenote sidereal sideshow sidestep sidetrack sidetracked sidewalk sidewalks sideways sido sids siegel sif "
    "sifting sightseeing signboard sil sile silting silty silverfish silversmith silverstone sim sims sincerest sincero singsong sinkhole sire sired sires siri sirs sisterhood sita sito siu "
    "sketchbook skillfully skincare skinhead skinheads skintight skipjack slack slake slat slated slates slating slaughterhouse slaw slay slayed slaying slays sleepwalk sleepwalker sleepwalking "
    "slew slicer slick slideshow sling slippage slipstream sliver sloop slop slr smallholder smallmouth smallwood smartphone smartphones smartwatch smartwatches smelt smg smite smithfield smiting "
    "smokehouse smokescreen smokestack snakebite snakeskin snapchat snapdragon snapshot snapshots snd snoke snowball snowballs snowbank snowbird snowboard snowboarding snowbound snowdrift "
    "snowdrop snowfall snowmobile snowshoe snowstorm sny soa soapstone soared soars sod soe softball softbank softcore softwood soie soiling soit soke sola soles solon sona songbird songbook "
    "songstress songwriter songwriters songwriting sonically sont sony soo sook sori sorta soto sou soulever soulmate soulmates soundboard soundcloud soundproof soundtrack soundtracks sourcebook "
    "sous southbank southbound southeastern southernmost southgate southport southside southwell southwestern sow sox soy spaceflight spaceport spaceships spacetime spain spake spanking spann "
    "spat spats speakeasy specialties speedboat speedwell speke spellbinding spellbound spelt spenser spilt spinel spire spm sponsorships spor spore sported sportscenter sportswoman spotlights "
    "spreadsheet spreadsheets springboard springfield springsteen springtime springwood squarepants sres srt ssd ssn sss sst stacks stag stagecoach stagecraft stagehand staging stags stakeholder "
    "stakeholders standalone standish standpoint stane stanfield stanford stanhope stap starboard starbucks starburst starcraft stardust starfire starfish starfleet stargate starlight starling "
    "starr starred starships statecraft statehood statehouse stateroom stateside statewide statically stationmaster stature stave staves staving steakhouse steamboat steamboats steampunk steed "
    "steelhead steelmaking steelwork steelworker steelworkers steelworks stein stele stepbrother stepchild stepdaughter stepfather stepladder stepmother stepsister stereochemistry stereotype "
    "stereotypes stereotypical stereotyping stillbirth stillborn stillwater stilt stim stockbridge stockbroker stockholder stockholders stockpile stockport stockwell stockyard stoke stokes stoll "
    "stomp stomps stonemason stonewall stonework stool stoop stoppage stoppages stopwatch stor storefront storehouse storekeeper storeroom storing stork stormwater storyboard storybook storyline "
    "storylines storytelling stove stow straightaway straightedge strang strangest strategically strawberry streamline streamlined streamlining streetcars streetlights streetwear strick strident "
    "stronghold strongholds strop structurel studia stylo submarino subtleties subunit suction suh suitability suitcase suitcases summerhouse summertime sunnyside sunt supervisar supremo surefire "
    "surety suri suspicions sustainability sutter suu swallowtail sway sweatpants sweatshirt sweatshirts sweatshop sweepstake sweepstakes sweetheart sweethearts sweetwater swimsuit swimsuits "
    "swimwear switchboard switchgear swoop swooping swordfish swordplay symbolically sympathetically synthetically systematically taa taal tab tablecloth tablespoon tableta tabor tack tacked "
    "tacking tacks tact tailed tailgate tailing taillight tailpiece tailpipe tails taint tait takeaway talc tali tam tame tammy tamp tan tanka tans tao tap tapering tapestries tapped taps tar "
    "tarik tarn tarry taser taskforce taskmaster tasted tastefully taster tasting tat tate tater tates tatty taw tca tcm tcp teague teak teal teamwork teardrop teared tearfully tease teat ted tee "
    "teel teenaged tees teg teil telltale tem templo tenderfoot tending tenes tenses tenso teri tern terrifically territorios terrorista tes tess testa tet tew textbooks tha thanking thar thc "
    "therapeutically therefrom therethrough thereupon therewith thinnest thom thon thot thoughtfully thrawn threadbare threefold threepenny throats throwaway thumbnail thumbnails thumbprint "
    "thunderball thunderbird thunderbirds thunderstorm thunderstorms thunderstruck tiber tic ticker ticketmaster tics tidewater tierce tighter tightrope tights tile tiled tiles tiling tilt "
    "timberlake timberwolves timeframe timekeeper timeline timelines timepiece timescale timescales timeshare timeslot timestamp timetable timetables timezone timo tine ting tink tio tion tios "
    "tipa tire tiring tiros tish tit titleholder tits tittle tivo tix toad toads toastmaster toc tocan toddy toe togo togs toil toke tol tole tollbooth tolling tolls tomado tomate ton toni tonk "
    "tono tonos toon toons toot toothbrush toothpaste toothpick toothpicks toots tope topically topping tor tord tornade tort toru tos toss tosses tots touchdowns touchline touchscreen touchstone "
    "tought tous tow towered towering townsfolk townspeople tox traceability tracklist trackside tracksuit tradecraft trademarked trademarks tradespeople trafficking tragically trailhead traine "
    "trainor trait traiter tram trame trams transferring trapdoor treed treehouse trench tributo trios tripa tripadvisor triplets trop troublemaker troublemakers troubleshoot troubleshooting truc "
    "truckload truelove trustworthy truthfully tsx tubo tubos tuck tucked tucking tucks tuke tull tully tum tun tung turnabout turnaround turnbull turncoat turntable turntables turtleneck twa twc "
    "tying typecast typeface typescript typesetting typewriter typewriters typo typos uae ultralight ultramarine ultramodern ultrasonic ultrasound ultraviolet uncertainly uncertainties unde unify "
    "unir universel universo untill uppercase uppermost usc username usernames uso usos utilizo uttermost vaginal val valentino vampiro vari varios veiled veiling vel vender verity verso versos "
    "ves vet vete vial viceroyalty victima victimhood videoclip videogame videogames videotape videotapes viewpoint viewpoints vio violer virat virtuel vis visita visitar visiter vocation vogue "
    "voicemail vole voler voles volley von voto votos vou waa wafer wafers wag wagering wags waif wail wailing wails waistband waistcoat waistline waiter waitrose wakefield wali walkabout "
    "walkaway walkthrough walkways walla wallflower wallpaper wallpapers wallsend walt wan wander wandered wanders wantonly wards ware wark warms warn warship warts washboard washburn washcloth "
    "washroom wastebasket wastewater watchdogs watchlist watchmaker watchmaking watchtower watchword waterboarding watercolor watercolors watercolour watercolours watercourse watercraft waterfall "
    "waterfalls waterford waterfront watergate waterhouse waterline watermark waterpark waterproof watershed waterside watertight waterways waterworks watt wav waveform waveforms waveguide "
    "wavelength wavelengths wavering waw wbo wcw weatherford weatherproof weeds weedy weekdays weeknight weightlifting weil wel welf wellbeing wellcome wellhead wellspring welt wen wentworth wer "
    "werewolf werewolves werk westbound westchester westernmost westfield westgate westlake westport westside westwood westworld wha whalebone wham whare whata whe wheal wheelbase wheelchair "
    "wheelchairs wheelhouse wheelwright whereupon whichever whiles whitebeard whiteboard whitecaps whitechapel whiteface whitefield whitefish whitehall whitehaven whitehead whitehorse whitehouse "
    "whitepaper whiteside whitetail whitewash whitewashed whitewashing whitewater whitewood wholehearted whomever whoso widescreen widowhood wildcard wildcats wildfire wildfires wildflower "
    "wildflowers wildwood willfully willpower wilt windfall windmill windmills windpipe windproof windscreen windshield windstorm winehouse winemaker winemakers winemaking wingfield wingspan "
    "winterfell wintergreen wintertime wiretapping wishbone wishlist witchcraft withdrawing withdraws withdrew withheld withhold withholding withstand withstanding withstood witt wmd woking "
    "wolfgang wolfpack wolter womanhood womankind womenfolk wonderfully woodbridge woodchuck woodcock woodcraft woodford woodhead woodhouse woodlands woodshed woodshop woodside woodstock woodwind "
    "woodwork woodworker woodworking woodyard wook wor wordplay wordpress wordsmith wordsworth workability workaround workbench workbook workflow workflows workforce workhorse workhouse workload "
    "workloads workpiece workplaces workroom worksheet worksheets workstation workstations workweek worldnews worldview worldviews worldwide worm worming worthwhile wot wove woy wraparound "
    "wristband wristbands wristwatch wrongdoing wrongfully yan yang yap yardstick yas yate yates yau yay yea yearbook yearbooks yearlong yellowknife yellowstone yellowtail yenes yer yeung "
    "youngblood yun zane ").split())   # real words that would otherwise be changed: never touched
_GLUE = frozenset(("about and are at back be been but call can come could day did do does for from get go going good got great had has have he hey home hope how in is it just know let like love me miss morning "
    "much my need nice night no not of on out really right see she so talk text thank that the they think this time to up very want was we were what when where who why will with would yes you "
    "your ").split())   # words that OCR runs together
_GLUE_OK = frozenset(("aboveboard abovementioned absentminded accountabilities actionscript activewear adjustability africanamerican afterburn aftereffect aftereffects afterhours afterimage afterlives aftermaths "
    "afterparty aftershow afterthoughts afterworld albertsons allenwood alongwith altarpieces alternations ambassadorships amberjack anchorages anchorwoman annabell annalisa annamaria annemarie "
    "answerphone applecare applecross applescript appleseed appletalk appletree applewhite appleyard approachability archerfield arraylist arrowverse artscape artspace assemblymember "
    "assistantships atmospherically audiofile audioslave audiotapes authorhouse autobody autocannon autocomplete autocorrected autocorrelation autocross autofill automates autonation autopilots "
    "autoplay autosave autosport autotrader autotune autotuned autoworkers autozone babycakes babydoll babygirl babyhood babymetal babymoon babysits babywearing bachelorhood backare backlet "
    "backshall backstopped backstories backstrap backtalk backup ballclub ballgames ballparks ballplayers ballrooms bandaging bandaids bandleaders bandmaster bandmate bandpass bandwith bangalter "
    "bankcard bankhead bankrate bankrolled bankrolling bankrolls bankwest barbershops barebacking bareboat barebone barebones barehanded bareheaded bareminerals barenaked barstool barstools "
    "baseband baseboards basecamp basecoat baselines baseload basepaths baseplate baserunner baserunners baserunning basketballs basshunter bassline basslines bassmaster batchelder bathgate "
    "bathhouses bathtime bathwater battleborn battlefleet battleford battlegroup battletech battlezone beachbody beachheads beachwood beamforming beamline beardmore beartooth beastmaster "
    "beastmode beatboxing beathard beatport beback becall become beday beefcake beefheart beenleigh beget begot behave behaviorally beknow belike belleview bellfield bellmore bellport bellshill "
    "bellsouth bellydance belove beltline benchmade benchmarked benchwarmer bendgate benight berryhill besee bestfriend betalk bethink betime bewith bikeshare bikeways billfish billfold birdbath "
    "birdhouses birdlife birdseed birdshot birdwatch birdwatching birdwell birdwood birthdate birthdates birthmarks birthplaces birthrates birthweight bishopsgate bitesize blackball blackbear "
    "blackbelt blackboards blackbody blackbook blackcaps blackfire blackford blackgate blackguards blackhall blackhand blackhearts blackheath blackhole blackhorse blacklight blacklisting "
    "blacklists blacklock blackmagic blackmarket blackpink blackshaw blackshear blackshirts blackspot blackstar blackstock blackstreet blacktail blackwall blackwatch blackwells blackwidow "
    "blackwing bladerunner blakelock blakemore blameworthy blindsight blindspot blockchains blockheads blockhouses blocklist bloodgood bloodmoon bloodroot bloodsport bloodwork bloodworth "
    "blowholes bluebells blueblood bluebook bluebottle bluecoat bluecross bluefield bluefields bluegreen bluehost bluejacket bluejackets bluejeans blueline bluenose bluescreen blueshield "
    "blueshirts bluestar bluestem bluetongue bluewater bluewave boardgame boardgames boardrooms boardshorts boardwalks boatbuilding boatloads boatright boatshed boatyard bodyboard bodyboarding "
    "bodyline bodyshop bodysuits boldfaced bomblets bombproof bombshells bombsite bondholder bonefish boneheads boneyard bookcases bookclub bookended bookends booklist booklovers bookmarking "
    "bookplates bookworms bootcamps bootlegs bootmaker bootstrapped bootstraps borderlines bossbabe bosstones bottomlands bottomline boutwell bradberry bradburn bradfield bradlaugh bradstock "
    "bradstreet bradwell braincase braincells braindead brainstorms brainwaves branchlets brandname bravehearts breadline breadstick breadsticks breadwinners breakages breakbeat breakbeats "
    "breakdance breakdancing breakeven breakpoint breakpoints breakroom breakwaters breastfeeds breastmilk breastplates breastworks breathability breedlove brickhouse bricklayers brickworks "
    "bridgegate bridgepoint bridgeview bridgework briefcases brightside brightstar brightwell brightwood broadbeach broadcloth broadfoot broadford broadgate broadlands broadminded broadridge "
    "broadsheets broadsides broadstairs broadswords broadview broadwater broadwell broadwood brokering brooksbank brookshire brookstone brownfields brownshirts brownwood brushfire brushstroke "
    "brushstrokes buckethead bullcrap bullfighters bullfights bullheaded bullhorns bullring bullshits burntisland burntwood bushfires bushmeat bushmills bushranger bushrangers bushwalking "
    "businessperson businesswomen busybodies busywork buttcheeks butterbeer buttercups butterfinger buttermere buttfuck buttfucking butthead buttholes buttload buttonholes buttonwood buttplug "
    "buttstock buzzkill buzzworthy cabinetmakers cablevision cafepress callat callback callbacks callin callsign callused calluses camerawoman camerawork campbells campfires camphill canalside "
    "cancan candid candleford candlewood canis cannonballs cannot canon canongate canso canto canyonlands capslock cardholders careerbuilder carefull caremark careworn carriageways casebooks "
    "caseloads casemate casemates caseworkers cashflows cashmore cashpoint castleberry castlefield castleford castlegate castlemaine castlemilk castlerock castlewood castmate castmates castrates "
    "castrating catchpole catskills causeways ceasefires cedarwood cellblock cellmate cellmates centerboard centerfire centerfold centerpieces centerpoint centreline centrelink centrepieces "
    "centrepoint chainlink chainmail chainring chairlifts chairmanships chairpersons changemakers chapterhouse chargebacks chargesheet charlesworth chartwell chatfield chatrooms chatwood "
    "cheatsheet checkbooks checkboxes checkmark cheerlead cheeseball cheeseboard cheesecakes cheesehead cheesemaker cheesemakers cheesemaking cheesesteak cherrywood chessmaster chickweed "
    "childfree childline childproof chillwave chinatowns chipboard chipmaker chipsets chiptune choirboys chrissake christies christmastime christoffer chromebooks chuckwagon churchgate "
    "churchgoing churchyards cinemascore citizenships citylife citylink citywalk civically clarabelle clayborn clayface clayfield claygate claypole claypool claystone cleanroom cleantech "
    "clearcoat clearcutting clearfield clearheaded clearinghouses clearlake clearstream clearview clerkships clickbank climategate clipboards clockmakers clocktower clockworks clotheslines "
    "cloudberry cloudburst clownfish clubcard clubfoot clubhead clubhouses clubroom clubrooms clusterfuck coachwork coalface coalfield coalfields coalgate coalmine coalminers coalmines coalmining "
    "coalport coastguards coatbridge cockblock cockblocking cockfield cockfight cockfights cocksucking codebase codebook codemasters codenames codeshare codeword codewords coffeehouses "
    "coffeemaker coffeemakers coffeescript coffeeshop coffeeshops coinages coindesk coinflip cokehead coldfield coldfusion coldhearted coldstream coldwell colebrooke colerain collarbones "
    "collegehumor collinsworth colorblind colorways colourblind colourfully colourways comeback comedo comfortability comicbook comicbooks committeewoman compactflash companywide compositionally "
    "computerworld conceptdraw congresspeople congressperson congresswomen conversationally cookhouse coolmore copperbelt copperheads coppermine copperplate coppersmith coppertone copybook "
    "copycats copyediting copyleft copypasta copywriters coralline corelogic corndogs cornerbacks cornfields cornflowers cornford cornforth cornhill cornhole cottonwoods couchbase councilmember "
    "councilmembers countdowns countryfile countrysides countrywoman courthouses courtrooms covergirl crackdowns crackheads craftwork craighead craiglist crapshoot crawlspace creamfields "
    "creditcard creditworthy creekmore creepshow creepypasta crewmate crewmates crewmember crewmembers crewneck crimewatch crimewave croplands crossbars crossbeam crossbench crossbill crossbody "
    "crossbreeding crosscheck crosscountry crosscutting crossdress crossdressing crossfield crossflow crosshair crosslink crosslinked crosslinking crosslinks crossplay crosstalk crosswalks "
    "crosswhite crosswind crosswinds crowdfund crowdfunded crowdsale crowdsource crowdstrike cruelties curveballs customhouse cycleways dailymail dailymotion daredevils darkhold darkhorse "
    "darkmoon darkside darksouls darkstar darkthrone darkwave darkwing databank databanks databook datacenters datacentre dataflow datagrams datalink datamining datapoint datasheet datasheets "
    "datastore datastream datatype datatypes datebook datejust datetime datingadvice davidsons daygoing daytime deadbeats deadfall deadheading deadheads deadlands deadlifting deadlifts deadlocks "
    "deadname deadshot deadspin deadstock deadweight dealbook dealmaker dealmakers dealmaking dealnews dearlove deathbeds deathblow deathcore deathstar deathstroke deathwing deathwish "
    "decisionmaking deckchair deckchairs deckhand deckhands deckhouse deepfake deepmind deepstate deepthroat deepwood deerfoot deerhunter deliverability detectability devilfish diagnostically "
    "dickface dickhole dickweed digitalglobe digitalocean directorships dirtbags dirtbike discoverability discworld dishcloth dishwater displayport ditchfield divesting doand dollface dollhouses "
    "doorbells doorsteps doubleclick doublethink doubtfire doubtfully doughboys downsview drafthouse draftkings dragline dragonballs dragonborn dragonfire dragonforce dragonglass dragonlance "
    "dragonslayer dragstrip drainages drainpipes drakeford dramafever drawbridges drawdowns drawstrings dreamboat dreamcoat dreamforce dreamgirls dreamhack dreamhouse dreamliner dreamscape "
    "dreamtime dressmakers driveability driveclub driveline drivetime drivetrains dropshipping dropzone drugmaker drugmakers drugstores drumbeats drumchapel drumroll dualshock duckbill duckface "
    "ducktales duckweed dumbfounding dumbfuck dumbfucks dumbstruck dumpsite dustbowl dustproof eachothers earlybird earnshaw earthjustice earthlink earthmoving earthrise earthscan eastburn "
    "eastchester easterhouse eastgate eastlands eastlink eastport eastview eastwest easybeats edgecliff edgefield edgehill edgelord edgeways edgeworth editrice eightball eldercare elderflower "
    "electability elitebook ellenborough elseworlds emmaline endsleigh enterprize entryways epicenters evenhanded eveningwear eventhough everbank everbody everchanging everclear evercore "
    "evergreens everhard everlast everlong everquest evershed eversince everthing everwhere everwood everynight everyplace everythin everythings everywoman exotically expandability expressways "
    "extralegal extratropical facebooking facebooks facelifted facelifts facemask facemasks facepaint faceplant faceplates facesitting facetiming facetune factbook factcheck factsheet factsheets "
    "failsafe failsworth fainthearted fairbank fairborn fairbridge fairbrother fairburn faircloth fairford fairhaven fairhead fairhope fairlane fairleigh fairlight fairmount fairplay fairport "
    "fairwater fairweather faithfull fakenews fallingwater familysearch fantasyfootball farmhand farmhands farmhouses farmworker farmworkers fastballs fastboot fastfood fastforward fastlane "
    "fastpass fastpitch fasttrack fatefully faultline favorability feedbacks feedforward feedlots feedstocks feedwater ferrybridge fictionally fieldhouse figureheads filemaker filenames "
    "filesharing filesize filesystems filmfestival findhorn findlater finessing fingerpicking fingerprinted fingerstyle firebase firebirds fireblade firebomb firebombing firebombs firebrands "
    "firebreak firebrick fireclay firefall firefights firehouses firelands firelord firestar firestarter firestick firestorms fireteam firetruck firetrucks firewatch firewater fireweed firewire "
    "firstclass firstenergy firstfruits firstgroup firstname firsttime fishbowl fishburn fishcake fishcakes fisherfolk fishguard fishhook fishkill fishmeal fishsticks fishtank flagpoles flagships "
    "flameproof flashbang flashcard flashcards flashdance flashforward flashpoints flatfish flatfoot flatheads flatlands flatline flatlined flatlines flatlining flatmates flatpack flatscreen "
    "flattest flatwoods flatworms fleshlight flightaware flightline flightpath flintridge flintstone flipboard flipbook floatplane floodlighting floodplains floorball floorplan floorplans "
    "flowcharts flowerbeds flowmeter flowmeters flowsheet foldaway folklife folksinger folksong folksongs folktales folkways foodbank foodbanks foodstamps foodways footages footboard footbridges "
    "footfalls footgolf footholds footlong footmarks footnoted footplate footrace footrest footsoldiers footwell forcefield fordo foreveralone forget forgo forgoing forgot forhow forlet "
    "formalwear forme formy forthe forthink forwhy fourscore framebuffer framerate frameshift framestore frankford freakshow freebase freebird freebirds freecycle freediving freedomworks "
    "freeholders freeholds freekick freeloading freephone freeplay freeride freeroll freerunning freescale freespace freestyles freethinking freethought freetime freightliner freshfields "
    "friendswood fromsoftware frontages frontcourt frontpage frontrunners frontside frontwoman fruitcakes fruitfully fuckboys fuckbuddy fuckface fuckheads fuckload fuelband fullbright fullfill "
    "fullmetal fullscreen fullsize fulltext fundraise fundraised gainsford gamecenter gamemaker gamemode gamepass gameplays gameshow gamespot gamesradar gametime gameweek gangways garageband "
    "gardenhire gatecrash gatefold gatekeeping gatewood gearbest gearboxes gearhead gearheads genderfluid genderqueer generationally gentlewomen germanwings getup ghostface ghostrider "
    "ghostwriters ghostwriting ghostwritten giftcard giftcards girlboss givingtuesday gladwell glassblowing glasscock glassdoor glassford glasshouses glassmaking glassworks globalstar globemaster "
    "gloryhole goalball goalkicking goalline goalmouth goback godstone goldcorp goldlink goldmark goldmember goldmines goldmining goldring goldrush goldstar goldtone goldwing golet gonewild "
    "goodbody goodchild goodenough goodfellow goodfriend goodgame goodhearted goodkind goodlife goodlike goodlooking goodmorning goodnight goodridge goodsell goodspeed goodtime goodwill "
    "goodwillie gothe gothey governmentally governorships gracenote grandbabies grandbaby grandjean grandmama grandmasters grandnephew grandniece grandstands granduncle grantchester grantmaking "
    "grassmarket grassroot gravesite gravesites graybill grayscale grayskull graysons graystone greatcoat greathouse greenacres greenaway greenbacks greenbank greenbush greencard greencastle "
    "greenfields greenford greenglass greengrass greenhaven greenhills greenhorns greenmount greenpoint greenport greenroom greensborough greenscreen greenshields greenstreet greentech greentree "
    "greenview greenwall greenwashing greenways greenwell greybeard greybull greylock greymouth greyscale greystone greystones greywater gridlocked grindcore grindhouse groundball groundcover "
    "groundfish groundnuts groundskeeper groundstrokes grouplove groupthink guardrails guardroom guestbook guesthouses guestlist guestroom guestrooms guideposts guidestar guidewire gulfport "
    "hackberry hackworth haddo hahahahahaha hairballs hairband haircare hairlines hairloss hairpieces halfbacks halfcourt halflife halfmoon halfpipe halftone hammerheads hammermill handballs "
    "handbasket handbell handbill handbills handcock handfull handgrip handguard handhold handholding handholds handjobs handpainted handphone handpick handpicking handpiece handprints handrails "
    "handsfree handshaking handstands handsworth handwash handwashing handwrite hanggang hangnail harbormaster harborside harborview hardbacks hardboard hardbody hardcase hardcastle hardcopy "
    "hardcourt hardcovers harddrive hardliner hardpoint hardpoints hardrock hardshell hardstyle hardtail hardtalk hardwell hardwire hardwork harmfully haslet hatchbacks hatebreed hatefully "
    "havebeen havering hawksbill hawkshead hawksworth headbang headboards headcanon headcase headcount headdresses headhunters headhunting headlands headmasters headpieces headstand headstart "
    "headteachers headwall headways headwind headwinds healthfully healthline healthsouth healthwatch heartattack heartbreaks heartgold heartier hearties heartlands heartrate heartsick heathcliff "
    "heathfield heatproof heatsink heatwaves hellbound hellcats hellgate hellmouth helloworld hellsing hellyeah helpdesk helpfull helplines helpmate henceforward heyday hidebound highbridge "
    "highchair highfield highfields highfive highgarden highgrove highjump highlife highline highmark highmore highnote highpoint highquality highrise highrises highroad highschools highscore "
    "highsmith highspeed hightail hightech highwater highwire highwood hillaryclinton hillclimb hillfort hillgrove hillhead hillhouse hilltops hillview hillwalking hillyard holdaway holidaymaker "
    "hollyweird hollywoods holydays holyfield holyhead holywell holywood homeaway homebase homebirth homeboys homebrewing homebuilders homebuilding homebuilt homebush homebuyer homebuying "
    "homecare homecooked homecourt homedepot homefield homefront homegirl homegoods homelet homelife homelike homemakers homepages homeplace homeport homeruns homescreen homesite homesites "
    "homeslice homestand homestar homestay homestays homestuck homestyle hometowns homeworks honeychurch hookworms hornbills horncastle hornchurch hornpipe horrorshow horseflesh horsehead "
    "horseheads horsemeat horserace horseriding horsetail horsewoman horsewomen hostname hourglasses hourlong houseboats housebroken housebuilder housebuilders housecleaning housecoat housefull "
    "housemade housemaster houseplants housesitting howlet howso howto hundredweight iconically idealists incan inchcape income industrywide infor informationweek ingoing ingot ingreat inlet "
    "insee internetwork internetworking intext inthe intime intonations inwith irishwoman ironborn ironbound ironbridge ironheart ironhide ironworker ironworkers islamically islet jackasses "
    "jackboot jackboots jackfruit jackrabbit jailbreaking jailbreaks jailbroken jazzmaster jeannine jellybeans johncock johnstons jonesborough josefine joseline judgeships jumpscares jumpshot "
    "justgiving justin kellyanne kentridge kentwood keystones kickball kickflip kickstand kickstarted kickstarting kickstarts killdeer killearn killingworth killstreak killzone kinghorn kinglake "
    "kingmakers kingsborough kingsbridge kingsford kingsgate kingsguard kingsize kingslayer kingsmill kingsnorth kingswood kneebone kneecaps knifepoint knightfall knockabout knockdowns knockhill "
    "knowhere knowhow knowledgebase ladybirds ladyboys ladyfingers ladykiller ladysmith ladywood lakefield lakehead lakehouse lakeport lamplighter lampposts lampshades lancefield landslips "
    "laneways largescale laserdisc lastminute lastname lastnight lastpass lateline leadbelly leadbetter leadbitter leaderboards leaderships leakages leaseholder leaseholders leatherface "
    "leatherneck leatherwood leatherwork lectureships lefthand lefthanded leftwing lemongrass lemonheads lengthways lethe letterboxes letterforms letterheads letup levelheaded lifecoach "
    "lifecycles lifeforce lifeform lifeforms lifehack lifehouse lifejacket lifejackets lifelines lifelock lifeproof lifesciences lifesize lifestream lifeways lifework lifeworld lightbody "
    "lightshow lightspeed lightwave lightweights lightwood lightyears likelyhood lincolnwood linemate linemates linewidth linework linklater linkletter lionfish lionhead lionhearted listenable "
    "littlefinger littlemore littlewood littlewoods liveability livechat livejournal liveleak livelong liveright livescience livestreaming livestreams livestrong livewell livewire livingroom "
    "livingsocial loadmaster loanword loanwords localhost lockdowns lockerroom lockridge lockscreen lockstep logansport logotype longboard longboarding longboards longboats longbottom longbridge "
    "longchamp longfield longform longhouse longhouses longlasting longlegs longline longlist longlisted longmore longreach longridge longships longshots longsight longstaff longsuffering "
    "longsword longtail longwall longwave longwell longyear lookahead lookbook loosehead looseleaf lordships loudermilk loudmouth loungewear lovebird lovechild lovefilm lovegood lovegrove "
    "lovelies lovelife loveline lovemore loveridge loveseat lovesong lovingkindness lunchboxes lunchbreak lungfish machineguns madewell maidenhair mailonline mailorder mailroom mainboard "
    "mainframes mainlines mainlining mainstage mainstays mainstem mainstreaming mainstreet maintainability makefile makepeace makerspaces malefactors mallrats manageability maplestory maplewood "
    "markdowns marketshare marketwatch markwell marshlands maryanne maryborough maryellen maryhill maryjane marymount maryport masterclasses mastercraft masternodes masterstroke masterworks "
    "matchboxes matchdays matchlock matchmakers matchplay matchroom matchsticks mathworks mealworms meathead meatheads meatpacking mediabase mediacorp mediafire merchantability merrylands "
    "merrymaking merryweather metalhead metalheads metalworker metalworkers metalworks metrically middleborough middlebrooks middleclass middleditch middlefield middlemarch middleport middletons "
    "middleweights mileages millbank millburn millcreek milledge millfield millport millwood mindblowing mindblown mindcrack mindfuck mindhunter mindscape mindshare mindstorms minefields minehead "
    "mineshaft minesweeping mineworkers mirrorball missguided missin missis missit moneyball moneyline moneymaker moneymakers moneymaking moneypenny moneysupermarket monthlies monthlong moonbase "
    "moonbeams mooncake mooncakes moonchild moondance moondust moonflower moonlights moonroof moonshot moonstones moonstruck moonwalker moonwalking moorefield moorehead morethan mothercare "
    "motherfuck motherhouse motherload motorboats motorcars motorcoach motorcraft motorhead motorhome motorhomes motormouth motorpoint mountainbike mountainsides mountaintops mountainview "
    "mountford mountstuart mousehole mousesports mousetraps mouthfeel mouthguard mouthparts mouthpieces moviegoing moviemaker moviemakers moviemaking moviepass muchwhat murrayfield musclebound "
    "mythe mythmaking nailsworth namecheap nameplates namespaces narrowband narrowboat nearshore nearside neckband neckbeard necklines neckties neckwear needlepoint neverforget neversink "
    "nevertrump neverwhere neverwinter newsagent newsagents newsbeat newsboys newschannel newscorp newsdesk newsfeeds newsgathering newsgroup newsgroups newshour newsline newsmagazine newsmaker "
    "newsmakers newspeak newspoll newsquest newsradio newsreaders newsrooms newsround newstalk newswatch newsweekly newswires newtonmore nextdoor nextstep nicknaming nightblood nightcore "
    "nighthawks nightlight nightlike nightline nightrider nightshades nightshift nightshirt nightside nightspot nightspots nightstick nightsticks nighttime nightvision nightwatch nightwish "
    "ninefold ninetales noblewomen nohow noisemaker noisemakers nonesense northanger northborough northbridge northcentral northface northfleet northgate northglenn northlake northlands northpark "
    "northpoint northport northshore northview northwind northwoods notecard notecards noteholders notepaper notetaking nothe nothey noticeboard nowhat nowhen nowhere noyes numberplate "
    "occupationally oceangoing oceanview oddsmakers officeholder officeholders officeworks ofthe oncome ongoing onlyfans ontogenetic opendemocracy openminded openoffice openreach openshaw "
    "openside opensource openstack opentable opentext opentype openworld orderlies otherhand otherside otherwords outback outcome outdid outdo outerbridge outerspace outgo outgoing outlet outlove "
    "outnight outright outsee outtalk outthink outwill outwith ovenproof ownerships packhorse packwood pagemaker pagerank pageviews painfull paintable paintballs paintwork palearctic paleface "
    "palmolive panellist panellists paperclips papercraft papercuts paperweights paperwhite parkgate parkhead parkhill parklife parkside parkview parkways parkwood particleboard parttime passband "
    "passcodes passionflower passionfruit passmore passphrase passthrough pastorally pathbreaking pathfinding pathname patriotically payslips peacebuilding peacefull peacehaven peacemakers "
    "peanutbutter peerages penistone pennycook pennyroyal peoplesoft personages personalfinance peterhead peterhouse petering petersons philbrick philhealth phonebook phonecall phonecalls "
    "photoacoustic photobomb photobombing photobombs photobook photobooks photobooth photobucket photocall photocard photocell photocopied photocurrent photodynamic photogallery photojournalists "
    "photometer photoperiod photoplay photorealistic photoresist photosensitivity photoshoots photoshoped photoshopping photoshops photosmart photostream photosystem phrasebook pickaway pickguard "
    "pickpockets picnicking picturehouse piecework pierrepoint piledriver pillowcases pilothouse pinelands pinetree pineview pinewoods pinkberry pipedream pipelined pipelining pitchford "
    "placeholders placemaking placenames plainclothes plainsong plainspoken plaintext plainview planeswalker planetside planform plantlets plantlife playacting playbills playbooks playboys "
    "playdate playdates playdough playerbase playfair playford playgirl playgroup playgroups playhouses playmakers playschool playsets playstations playstore playstyle playsuit playtech playtest "
    "playtesting playthings plotlines plughole pocketbooks pointblank pokerstars polecats policewomen policymaker pollstar popemobile portages portends porterfield portholes portmore portrush "
    "portstewart portwood positionally pottermore poundcake powderfinger powerbank powerbase powerboats powerbomb powerbook poweredge powerfull powerline powerlines powerpack powerplants "
    "powerpoints powerschool powerscourt powershot powerstroke powertrains powerwall prayerbook prayerfully pressroom priceline printmaker printmakers printshop printworks prizefighter prizemoney "
    "prizewinner prizewinners prizewinning problematically professorships proofreaders propertied prophethood prospectuses proudfoot pullbacks pumpkinhead punchbowl punchlines puppetmaster "
    "pureblood purefoods pushbutton pushchair pushchairs pussycats pussyfoot quarterbacking quarterdeck quarterlies quartermain quartermaine quartermasters quarterstaff queensborough queensbridge "
    "queenscliff queensferry questlove quickbooks quickdraw quickfire quicksort quickstart quicktime quitclaim racecars racecourses racetracks raceways radioactively radiobiology radiochemistry "
    "radiocommunication radiofrequency radiolabeled radiopharmaceutical railcard railcars railguns railhead railtrack railyard rainbird raindance rainfalls rainford rainmaker rainmakers rainsford "
    "rainstorms raintree rainwear rallycross rangelands rarefaction ravenhill ravenwood reachability readmissions readmore readonly readymade realestate reallife reallocated realnetworks "
    "realplayer realtree realworld rearmost rearranges recordkeeping recoverability recreationally relationally replayability researchgate restaging restrains richardsons richfield richlands "
    "richwood rickford ridelondon rideshare ridesharing ridgefield ridgeline ridgeview ridgewell ridgewood rightabout righthand righthanded rightmove ringgold ringleaders ringlets ringneck "
    "ringrose ringtail ringworld riverbanks riverbeds riverbend riverboats riverdance riverkeeper riverlands riverwalk riverwood roadmaps roadrunner roadrunners roadshows roadsides roadtrip "
    "roadtrips roadwork roadworthy robertshaw robertsons robinhood rockband rockbridge rockfall rockfalls rockhill rockhold rockhouse rockport rockridge rockslide rocksmith rockstars rocksteady "
    "rockwall roleplayer roleplayers roleplays rollbacks rollcall rollerball rollerblade rollerblades rollerskating roofline rootbeer rootlets rootstocks roseanna rosebank roseberry rosebush "
    "rosemarie rosemount rosewall rosewater rosewell rosewill roseworthy rossmore rotationally roughhouse roughhousing roughneck roughriders roundhead roundheads roundhouses roundtables roundtree "
    "roundtrip roundwood roundworms routemaster rubberband rubberneck rulebooks rushford rushworth russiagate safehaven safehouse safehouses safeword salesgirl saleslady salespersons salesroom "
    "saltburn saltbush salthouse saltmarsh sandbanks sandbars sandblast sandboxes sandboxing sandcastle sandgate sandhill sandhills sandpoint sandridge sandrock sandstorms sandwell sandwhich "
    "santamaria scanline schoolbook schoolbooks schoolchild schooldays schoolhouses schoolkids schoolmasters schoolmistress schoolteachers schoolwide schoolyards sciencedaily scoreboards "
    "scorecards scorekeeper scorekeeping scorelines scoresheet scrapbooking scrapbooks scrappage scrapyard scratchcard scratchcards screencaps screencast screengrab screenprint screenprinting "
    "screentime screwdrivers screwtape scriptchat scriptwriter scriptwriters scriptwriting scrollwork sealskin searchlights seatmate securityholders seein seesee seethe sellwood sendmail "
    "sensemaking servicemember servicemembers servicewomen sevendust sexytime shadowbanning shadowhunter shadowhunters shadowlands shadowplay shallcross shamefaced shapeshift shapeshifting "
    "shapeways shapewear sharealike shareblue shareholdings sharkskin sharpshooting shawcross sheat shebeen sheepdogs sheepfold sheetmetal sheetrock shellfire shellshock shellshocked shirtwaist "
    "shockproof shockwaves shoeboxes shoebridge shoemakers shoemaking shoesmith shootaround shopfront shopgirl shoplift shoplifted shopworn shorebird shorebirds shoreside shorewood shortchange "
    "shortchanged shortchanging shorthair shorthorn shortline shortlisting shortlists shortlived shortridge shotwell shoutcast showalter showbusiness showdowns showerhead showerheads "
    "showerthoughts showgirl showgirls showground showgrounds showjumping showpieces showplace showrunners showstopping showtunes shuttlecraft shuttleworth sickkids sidearms sideband sidebars "
    "sideboards sidebottom sidecars sidechain sidelight sidelights sidelining sidelong sideshows sidestepped sidestepping sidesteps sideswiped sidewall sidewalls sightline sightlines signally "
    "signboards signposted signposting signposts silkroad silkscreen silkwood silkworms silverbacks silverchair silverlake silverlight silverline silvertone silverwood simpleminded simpletons "
    "singalong singlehanded singleplayer singletons singletrack singlets sinkholes sitecore sitewide situationally sizemore sizewell sketchbooks skillsets skinflint skintone skinwalker skullcandy "
    "skullgirls slaughterhouses slaveholder slaveholders slaveholding slaveowner slaveowners slavering sleepaway sleepwalked sleepwear slideshare slideshows slimbridge slimline slipcase slipcover "
    "slipcovers slipways slopestyle slowdive slowdowns smallbone smallholders smallholding smallholdings smalltalk smartcard smartthings smartwater smashmouth smashwords smokefree snakebites "
    "snakehead snakeheads snapbacks snapchatting snapdeal snapdragons snapseed snowbanks snowbirds snowboards snowdrops snowfalls snowfield snowfields snowglobe snowmaking snowmass snowpack "
    "snowshoes snowsports snowstorms snowsuit socome softballs softcover softlayer softshell softwoods softworks soget solarcity solidworks songbirds songbooks songlines sonicwall sothe sothis "
    "soulchild soulcycle soulfully soulsilver soundbite soundbites soundcard soundcheck soundgarden soundlink soundscan soundscape soundstage soundsystem soundtracked soundwave soundwaves "
    "sourcebooks sourceforge southborough southbridge southcentral southfield southfields southlake southlands southpark southridge southshore southview southwind southwood southworth spaceballs "
    "spaceflights spaceplane spacesuit spacesuits spacewalk spacewalks spankings sparkhill sparknotes sparkplug speakerphone speechwriter speechwriters speechwriting speedball speedboats "
    "speedlight speedmaster speedrunner speedrunning speedruns speedskating speedtest speedwagon spellbook spellcasting spellcheck spikelets spillages spillways spindrift spitefully splitscreen "
    "spoilsport spoonbill spoonbills sportbike sportfishing sportsbook sportspeople sportsperson sportspersons sportstalk sportswomen sportswriter sportswriters spotlighting spotswood spraypaint "
    "springbank springboards springburn springform springhill springwatch springwater squaddies squarespace stablecoin stableford stablemate stablemates stackhouse stackpole staffroom "
    "stagecoaches stagehands stallholder stallholders stallworth standford standpipe standpipes standpoints stanfill stanmore stanwell stanwood starbase starbound starchild stardate starfall "
    "starfield starfighter starfighters starforce stargates stargirl starkiller starkweather starlets starline starliner starlink starlord starshine startalk starwars starwood statehouses "
    "stateline staterooms steakhouses steamroll steamrolled steamroller steamrolling steamships steamworks steelbook steelcase steelheads steelmaker steelmakers steelseries steelyard stepbrothers "
    "stepchildren stepdaughters stepfamily stepfathers stepford stepmothers stepparent stepparents steppingstone stepsisters stepsons stereochemical stereographic stereoscope stereotypically "
    "stickball stillwell stockfish stockmarket stockroom stocktaking stockyards stonebridge stonefield stonefish stonegate stonehaven stoneheart stonehill stonehouse stoneleigh stonestreet "
    "stonewashed stopford stoplight stoplights stopwatches storehouses storerooms stormblood stormborn stormfront stormwatch stormwind storyboarding storyboards storybooks storybrooke storytime "
    "straightjacket strangelove strangeways strapline strawbridge strawweight streamflow streamlight streamliner streamlines streamside streetball streetfighter streetlamp streetlight streetpass "
    "streetscape streetside streetview streetwalker stretchmarks strikeforce stringfellow strongpoint studentships stuntwoman stylebook stylesheet stylesheets successfactors successfull "
    "suddenlink sugarbush sugarcoat sugarfoot sugarhill sugarhouse summerfield summerhall summerhayes summerhill summerside sunnybank sureties surveymonkey swamplands swampscott sweatband "
    "sweatproof sweatshops sweatsuit sweetbread sweetcorn sweetgrass sweetmeat sweetpotato sweetspot swiftwater swingline switchbacks switchblade switchblades switchboards switchfoot switchgrass "
    "swordfight swordsmith systemwide tablelands tableside tabletops tailbacks tailbone tailcoat tailgates tailhook taillights tailpipes tailplane tailspin tailwind tailwinds takedowns talkback "
    "talkin talkshow talktalk tallgrass tapeworms taskrabbit tastemaker tastemakers taxiways taylormade teambuilding teamsheet teamviewer tearaway teardrops techdirt techradar techstars teddybear "
    "templemore tenderhearted tendring tentpole testability testflight textlet thankfull thankyou thataway theat thein theis theme themeforest theon thereabout therebetween thermaltake thinkin "
    "thinkprogress thinkstock thinktank thirtysomething thishow thislike thisweek thoroughgoing thousandfold threadneedle threescore throughputs throwbacks thundercats thundercloud thunderclouds "
    "thunderhead thundershowers tidelands tighthead timberlands timberline timberwolf timebomb timecard timecode timeframes timekeeping timelike timelord timeout timepieces timeshares timesharing "
    "timesheet timesheets timeskip timeslots timespan timestamps timestream timeworn timezones titleholders toastmasters tocome today toddlerhood tohome tollcross tollgate tollhouse tomatometer "
    "tonight toolbars toolboxes toolchain toolmaker toolroom toolshed tooltips topsfield touchpoint touchpoints touchscreens touchstones touchwood toughbook townscape traceroute trackball "
    "tracklisting tracksuits trackways trackwork trademarking tradename tradeshow tradewinds tradingview trailheads trailways trainload trainwreck transferability translationally trapdoors "
    "traumatically travelcard treebeard treehouses treeline treetops trendline trendsetting tribespeople triggerfish tripwire tripwires troublemaking troubleshooter truckloads truckstop trueblood "
    "truetype trumpcare trunkline tuberose tunecore tunnelbear turnberry tweetdeck twelvemonth twelvetrees twentyfive twentynine twentysomething twittersphere twitterverse typecasting typefaces "
    "typewriting typewritten ultrabook ultrabooks ultraboost ultracold ultraconservative ultrafast ultrafine ultrahigh ultramarathon ultranationalist ultrasensitive ultrashort ultrasounds "
    "ultrastructural ultrastructure ultrathin ultraviolence ultrawide unitedhealth unitedkingdom unitholders upcall upcome upget upperclass uppercuts upperparts upperside upright uptime upwith "
    "userbase venturebeat vicepresident videoconference videophone videorecording viewability viewport viewports viewscreen viewsonic villareal voiceprint waistbands waistlines waitlist "
    "waitlisted waitstaff wakeboard wakeboarding walkability walkaround wallboard walleyes wallflowers wallkill wallstreet wallwork wanton warmblood warmhearted warrenpoint wasat washbasin "
    "washingtons washrooms washstand wastefully wastegate wastelands wastepaper watchband watchlists watchmakers watchtowers watchwords waterbirds waterboard waterbodies waterbody waterboys "
    "watercooler watercourses waterdeep waterfield waterhole waterholes waterlogging watermarked watermarking watermarks watermill waterparks waterskiing waterslide waterslides waterview "
    "waterwheel waterworld wavefront wavefunction wavefunctions waveguides wavelets wavenumber waverider wavetable weare wearhouse wearside weatherboard weatherhead weatherspoon weathertech "
    "weedkiller weeklies weeklong weeknights weighbridge weightier weightloss wellborn wellfleet wellknown wellpoint wellsprings welshpool westaway westbank westborough westbrooks westcliff "
    "westcoast westfall westfields westford westhill westlands westleigh westlife westminister westmore westmount westpark westpoint westridge westshore westview westwater westwind whaleboat "
    "whatlike whatmore whatnot whatso wheatbelt wheatfield wheatgrass wheatstone wheelspin whenso whereabout whereat whereever wherefor wherefrom wherein whereof whereon whereout whereso whereto "
    "whereup wherewith whistleblowing whiteboards whitecross whiteford whiteheads whitehill whitehorn whitelist whitelisted whitelisting whitelock whitepapers whiterock whiterose whitesides "
    "whitesnake whitethroat whitewall wholefood wholefoods wholegrain wholemeal wholesales whoof whorehouse whoso whyfor wideawake wideband widebody wideranging widescale widowmaker wildcards "
    "wildhorse wildlands wildrose wildside wildstar wildtype willis willmore windblown windbreak windbreaks windchill windfalls windfarm windfarms windpower windrunner windrush windscale "
    "windscreens windshields windsong windspeed windstar windstorms windstream windswept wineglass winelands winepress winglets wingnuts wingstop wingsuit wingtips winsford winstone winstons "
    "winterbottom wireframe wireframes wiregrass wireimage wireline wireshark wishbones wishlists witchblade witchdoctor witchhunt withholdings withholds within withnail without withstands "
    "wolfblood wolfhard wolfmother womenswear wonderfull wonderlands wonderwall wonderwoman woodberry woodblock woodburn woodchip woodchips woodcuts woodcutting woodfield woodgate woodgrain "
    "woodhall woodhaven woodhill woodhull woodlock woodmere woodpile woodridge woodring woodroof woodwinds woodworkers woodworks woodworth wordmark wordperfect wordstar workbooks workchoices "
    "workcover workdays workforces workgroup workgroups workhorses workhouses worklife workmate workmates workpieces workrate workrooms worksafe workshopping worksite worksites workspaces "
    "worktable worktops workwear workweeks worldbuilding worldclass worldline worldstar worldtour worldwatch wrightwood wristwatches wrongheaded yardbirds yardsticks yardwork yearwood yellowcake "
    "yellowcard yellowface yellowhammer yellowhead yellowjacket yellowjackets yesso younghusband ").split())   # real words made of two of those
_HOT = frozenset(("able about above according account across action actually after again against almost along already also although always america american among another answer anyone anything april area "
    "around available away baby back based beautiful because become been before behind being believe best better between black board body book both break bring british building business call came "
    "care case cause center chance change check child children city class clear close club college come comes coming common community company control cost could country county couple course court "
    "current data date days dead deal death department design development different does doing done down during each early easy education either else energy english enough especially even event "
    "ever every everyone everything example experience face fact family father feel field fight film final finally find fine fire first five following food force form former found four free "
    "friend from front fuck fucking full further future game gave general getting girl give given goes going gold gone gonna good government great group guess half hand happen happy hard have "
    "having head health hear heard heart held help here high higher himself history hold home hope hour hours house however human idea important include industry information inside instead "
    "interest international into issue john july june just keep kids kind king knew know known land large last late later lead learn least leave left less level life light like likely line list "
    "little live living local london long look looking lost love made main major make making many march market matter maybe mean media meet member middle might military million mind miss moment "
    "money month more morning most mother move much music must myself name national near need needed needs never news next nice night north nothing number office often once online only open order "
    "other outside over part party past people perfect period person personal phone place plan play player playing please point police policy political position possible post power present "
    "president pretty price private probably problem process program project public question quite rather read ready real really reason record remember report research rest result return right "
    "road room running said same saying school season second security seen self sense series service several share short shot should show side similar since single site small social society some "
    "someone something sometimes song soon sorry south space special star start state stay still stop story street strong study such summer support sure system take taken taking talk talking team "
    "tell term test than thank thanks that their them then there these they thing think thinking third this those though thought three through time times today together told took total town "
    "training true trying turn type under understand united university until used very video view wait want watch water week well went were west what when where whether which while white whole "
    "wife will wish with within without woman women word work working works world would wrong yeah year york young your yourself ").split())   # very common words that may be split in two
_FRAG = frozenset(("abl abou abov acco ack acr acro acti afte agai ajor aken alm almo alon alr alre alth alw alwa amer amo amon ance ange ank anks anot ans answ anyo anyt appy apri ard arge arly arou ased ason "
    "asy atch ater ath ause avai aybe ayer ays bec beca beco bef befo beh behi bei bein beli bett betw bla blac ble blem blic bly bove bre brea bri bui buil busi cau caus cen chec cial ck cla "
    "clas cle clea clo clos clu comi cont cou coun cour ddle deat ded deo dep dia dif diff dle doi dren duri eac ead eady eah eak eal eam eard eart eas eck ect eded edia edu educ eed eeds eep ege "
    "ei eing eir eit eith ek elp ely ence ene ener engl eno enou ent eo eone ergy erm ery espe etty ety evel ews exa expe ext fami fath fect fiel figh fina firs fiv fol foll forc fre frie fron "
    "ften fter fuc ful furt futu gav gett gh gher ght gir giv gle gn goe gonn grea gro grou gues gy happ har hav havi hea hel hese hich hig hild hims hird hite hom hort hou hous hout hree ial "
    "ible ica ican ideo ield iend ies iety ieve iew iful igh ight ign ilar ild ilm ily ime imes impo inal ince incl indu ine inf insi inst inte iod ird irst issu ite ited ith ity iven ject joh "
    "jor jus kely kn kne kno larg leas leav lef lic licy ligh lik litt livi lk lly lm loc lon lov lse lso lth lub lude mak mayb mber mea medi mee memb midd migh mili mily mmer mmon mov mple muc "
    "musi mys myse nal nati nce nder ndon nev nex ney nge ngle nity nks nly nna nort noth nown nse nst nter ntil nto ntry nty num oard ocal oday ody offi ofte ohn oing ome omes onal onc ond oney "
    "ong onl onli onna ont onth ood ool oom ople orce orde orks orld orm orry orth otal oth othe ould ound oung ount oup ourt outh ov ove pany peo peop perf pla plac ple poin poli posi powe ppen "
    "ppy pret pri pric pril priv proc proj publ py qu ques qui ral rce rch rder reas reat reco rem repo resu retu rge rgy ries righ ril riod rity rk rket rks rld rly rmer roa rol roo rry rse rson "
    "rst rth rty runn ry sayi sch seco secu sed sel serv sev seve shar simi sinc sity smal soci som sor sorr spac spe ssue sta sti stil sto str stro stry suc sult summ supp swer sys syst tak taki "
    "tand tary tem ter tes thei ther thes thi thr thre tion tish tle toge trai trol tru tryi tter ttle tty tudy ture typ ub uch uck ude udy ue uess ught uite uld ult uly uman une ung univ unt "
    "unti uple urse urt usic uth vate vel ven ving wai watc wate wel whe whi whic whil whol wif wil wn wom woma wome wor worl wou wron ws ying yone youn ype ys ").split())   # pieces that are not words
_NAMES = frozenset(("Aaron Abby Abigail Ada Adam Addie Adele Adeline Adrian Adriana Adrienne Agnes Aida Aileen Aimee Alan Albert Alberta Alex Alexander Alexandra Alexis Alfred Alice Alicia Alisa Alisha Alison "
    "Allan Allen Allison Alma Alta Alvin Alyssa Amanda Amber Amelia Amy Ana Andre Andrea Andrew Angel Angela Angelia Angelica Angelina Angeline Angie Anita Ann Anna Anne Annette Annie Anthony "
    "Antoinette Antonia Antonio April Arlene Arnold Arthur Ashley Audrey Aurora Autumn Barbara Barry Beatrice Beatriz Becky Belinda Ben Benjamin Bernadette Bernard Bernice Bertha Bessie Beth "
    "Bethany Betsy Bette Bettie Betty Beulah Beverly Bill Billie Billy Blanca Blanche Bobbi Bobbie Bobby Bonita Bonnie Brad Bradley Brandi Brandon Brandy Brenda Brent Brett Brian Bridget Brittany "
    "Brittney Brooke Bruce Bryan Caitlin Callie Calvin Camille Candace Candice Candy Cara Carl Carla Carlos Carmela Carmen Carol Carole Carolina Caroline Carolyn Carrie Casey Cassandra Cassie "
    "Catherine Cathleen Cathy Cecelia Cecil Cecile Cecilia Celeste Celia Chad Charity Charlene Charles Charlie Charlotte Chelsea Cheri Cherie Cheryl Chester Chris Christa Christi Christian "
    "Christie Christina Christine Christopher Christy Cindy Claire Clara Clarence Clarice Claude Claudette Claudia Cleo Clifford Clinton Clyde Cody Colleen Connie Constance Consuelo Cora Corey "
    "Corinne Cory Courtney Craig Cristina Crystal Curtis Cynthia Daisy Dale Dan Dana Daniel Danielle Danny Daphne Darla Darlene Darrell Darren Darryl David Dawn Dean Deana Deanna Debbie Debora "
    "Deborah Debra Dee Delia Della Delores Deloris Dena Denise Dennis Derek Derrick Desiree Diana Diane Dianna Dianne Dina Dixie Dolly Dolores Dominique Don Donald Donna Dora Doreen Doris "
    "Dorothea Dorothy Dorthy Douglas Duane Dustin Earl Ebony Eddie Edgar Edith Edna Edward Edwin Effie Eileen Elaine Eleanor Elena Elisa Elisabeth Elise Elizabeth Ella Ellen Elma Elmer Eloise "
    "Elsa Elsie Elva Elvira Emily Emma Eric Erica Erik Erika Erin Erma Ernest Ernestine Esperanza Essie Estella Estelle Ester Esther Ethel Etta Eugene Eugenia Eula Eunice Eva Evelyn Faith Fannie "
    "Fay Faye Felicia Fern Fernando Flora Florence Floyd Frances Francine Francis Francisca Francisco Frank Frankie Franklin Fred Freda Frederick Frieda Gabriel Gabriela Gabrielle Gail Gale Gary "
    "Gayle Gene Geneva Genevieve George Georgia Gerald Geraldine Gertrude Gilbert Gina Ginger Gladys Glen Glenda Glenn Glenna Gloria Goldie Gordon Grace Gracie Graciela Greg Gregory Gretchen "
    "Guadalupe Gwen Gwendolyn Hannah Harold Harriet Harry Harvey Hattie Hazel Heather Hector Heidi Helen Helena Helene Henrietta Henry Herbert Herman Hilda Holly Hope Howard Ida Ilieya Imogene "
    "Ina Inez Ingrid Irene Iris Irma Isabel Isabelle Iva Ivy Jack Jackie Jaclyn Jacob Jacqueline Jacquelyn Jaime James Jamie Jan Jana Jane Janelle Janet Janette Janice Janie Janine Janis Jared "
    "Jasmine Jason Javier Jay Jayne Jean Jeanette Jeanine Jeanne Jeannette Jeannie Jeannine Jeff Jeffery Jeffrey Jenifer Jenna Jennie Jennifer Jenny Jeremy Jerome Jerry Jesse Jessica Jessie Jesus "
    "Jewel Jewell Jill Jillian Jim Jimmie Jimmy Jo Joan Joann Joanna Joanne Jocelyn Jodi Jodie Jody Joe Joel Johanna John Johnnie Johnny Jolene Jon Jonathan Joni Jorge Jose Josefina Joseph "
    "Josephine Joshua Josie Joy Joyce Juan Juana Juanita Judith Judy Julia Julie Julio June Justin Justine Kara Karen Kari Karin Karl Karla Kate Katharine Katherine Kathleen Kathryn Kathy Katie "
    "Katrina Kay Kayla Keisha Keith Kelley Kelli Kellie Kelly Kelsey Kendra Kenneth Keri Kerri Kerry Kevin Kim Kimberley Kimberly Kirsten Krista Kristen Kristi Kristie Kristin Kristina Kristine "
    "Kristy Krystal Kurt Kyle Lacey Ladonna Lana Lance Lara Larry Latasha Latonya Latoya Laura Laurel Lauren Laurie Laverne Lawrence Lea Leah Leanne Lee Leigh Lela Lena Lenora Leo Leola Leon "
    "Leona Leonard Leroy Lesley Leslie Lester Leticia Lewis Lila Lillian Lillie Lily Linda Lindsay Lindsey Lisa Lizzie Lloyd Lois Lola Lonnie Lora Lorena Lorene Loretta Lori Lorie Lorna Lorraine "
    "Lottie Lou Louis Louise Lourdes Lucia Lucile Lucille Lucinda Lucy Luella Luis Lula Lupe Luz Lydia Lynda Lynette Lynn Lynne Mabel Mable Madeline Mae Maggie Mamie Mandy Manuel Manuela Marc "
    "Marcella Marcia Marcus Marcy Margaret Margarita Margie Margo Margret Marguerite Maria Marian Marianne Maribel Marie Marilyn Marina Mario Marion Marisa Marisol Marissa Maritza Marjorie Mark "
    "Marla Marlene Marsha Marta Martha Martin Martina Marvin Mary Maryann Mathew Matthew Mattie Maude Maureen Maurice Mavis Maxine May Mayra Megan Meghan Melanie Melba Melinda Melissa Melody "
    "Melvin Mercedes Meredith Michael Micheal Michele Michelle Miguel Mike Mildred Millie Milton Mindy Minnie Miranda Miriam Misty Mitchell Mollie Molly Mona Monica Monique Morgan Muriel Myra "
    "Myrna Myrtle Nadine Nancy Naomi Natalie Natasha Nathan Nathaniel Neil Nell Nellie Nettie Nicholas Nichole Nicole Nikki Nina Nora Norma Norman Ola Olga Olive Olivia Ollie Opal Ora Oscar Paige "
    "Pam Pamela Pat Patrica Patrice Patricia Patrick Patsy Patti Patty Paul Paula Paulette Pauline Pearl Pedro Peggy Penny Peter Petra Philip Phillip Phyllis Polly Priscilla Rachael Rachel "
    "Rachelle Rafael Ralph Ramon Ramona Randall Randy Raquel Raul Ray Raymond Reba Rebecca Rebekah Regina Reginald Rena Rene Renee Rhonda Ricardo Richard Rick Ricky Rita Robbie Robert Roberta "
    "Roberto Robin Robyn Rochelle Rodney Roger Roland Ron Ronald Ronda Ronnie Rosa Rosalie Rosalind Rosario Rose Rosemarie Rosemary Rosetta Rosie Roxanne Roy Ruben Ruby Russell Ruth Ryan Sabrina "
    "Sadie Sallie Sally Sam Samantha Samuel Sandra Sandy Sara Sarah Scott Sean Selma Shana Shane Shanna Shannon Shari Sharon Shauna Shawn Shawna Sheena Sheila Shelby Shelia Shelley Shelly Sheri "
    "Sherri Sherrie Sherry Sheryl Shirley Silvia Socorro Sondra Sonia Sonja Sonya Sophia Sophie Stacey Staci Stacie Stacy Stanley Stefanie Stella Stephanie Stephen Steve Steven Sue Summer Susan "
    "Susana Susanne Susie Suzanne Sybil Sylvia Tabitha Tamara Tami Tamika Tammie Tammy Tanya Tara Tasha Ted Teresa Teri Terri Terry Thelma Theodore Theresa Therese Thomas Tiffany Tim Timothy Tina "
    "Todd Tom Tommy Toni Tonia Tony Tonya Tracey Traci Tracie Tracy Travis Tricia Trina Trisha Troy Trudy Tyler Tyrone Ursula Valerie Vanessa Velma Vera Verna Vernon Veronica Vicki Vickie Vicky "
    "Victor Victoria Vincent Viola Violet Virginia Vivian Wacanda Walter Wanda Warren Wayne Wendy Wesley Whitney Willa William Willie Wilma Winifred Winnie Yolanda Yvette Yvonne Zachary ").split())   # common first names (US Census)
_NAMES_OK = frozenset(("Alda Alleen Angella Bianca Cari Clora Dara Daria Elia Ian Illa Iola Jena Jonnie Kristle Lan Lanelle Lanette Lanie Layne Leia Lenna Lennie Lenny Lessie Lili Loma Lon Loni Loyce Luana Marlo "
    "Marlon Marnie Maryln Myrtie Tonja ").split())   # rarer names that look like a misread common one
_SHORT = frozenset("if so as is it am an do to of in on up us by at or be we he me my no go hi ok oh ya".split())
_ACCENTED = frozenset("fil\u00e9 caf\u00e9 caf\u00e9s fianc\u00e9 fianc\u00e9e r\u00e9sum\u00e9 jalape\u00f1o jalape\u00f1os se\u00f1or se\u00f1ora pi\u00f1ata na\u00efve clich\u00e9 d\u00e9j\u00e0 touch\u00e9 n\u00e9e souffl\u00e9 cr\u00e8me br\u00fbl\u00e9e \u00e9touff\u00e9e voil\u00e0 entr\u00e9e pur\u00e9e saut\u00e9 protég\u00e9".split())


SELFTEST = [
    ("8:10 N ol > &\n(<) 2 Sharon C-)\nSharon is located in Abbeville, Louisiana.\nNov 3, 2026 at 5:15PM\nThat is funny\nWrite a message...", "name", "Sharon"),
    ("Nov 3, 2026 at 5:15PM\nThat is funny", "text", "[time] Nov 3, 2026 5:15 PM\nThat is funny"),
    ("The porch light was out sorry\nif | sounded lost or confused |\nwas driving", "text", "The porch light was out sorry if I sounded lost or confused I was driving"),
    ("Nov 3, 2026 at 5:15 PM\nmy number is (225) 555-O142", "numbers", ["225-555-0142"]),
    ("Nov 3, 2026 at 5:15 PM\nYour code is 482913", "text", "[time] Nov 3, 2026 5:15 PM\n[code withheld]"),
    ("Nov 3, 2026 at 5:15 PM\nAdd me on WhatsApp", "flags", ["asks to move to WhatsApp"]),
    ("Matches\nConversations\nAnn\nThank you! \u00b7 8:00PM\nBea\nYou: Hey there! \u00b7 Sat\nCy\nHi \u00b7 Sat", "waiting", ["Ann", "Cy"]),
    ("Nov 3, 2026 at 5:15 PM\nsee you at 6:30", "text", "[time] Nov 3, 2026 5:15 PM\nsee you at 6:30"),
    ("\\<\n\n9:25\n\nMarlene\n\n87\n\nMarlene is located in Abbeville, Louisiana.\n\nBring a chair\n\nNov 2, 2026 at 6:42 PM\n\nWill do, neighbor\\!\n\nWrite a message...\n\nImage labels: \\[Screenshot\\]", "text", "Bring a chair\n[time] Nov 2, 2026 6:42 PM\nWill do, neighbor!"),
    ("8:09\n\nMatches\n\nAnn\n\nThanks. Sat\n\nBea\n\nSee you then\n\nCy\n\nSat\n\nYou: Hey there\\! Sun\n\nImage labels: \\[Screenshot\\]", "rows", [("Ann", "Thanks", "Sat"), ("Bea", "See you then", "Sat"), ("Cy", "You: Hey there!", "Sun")]),
]


def view(res, what):
    if what == "text":
        return thread_text(res)
    if what == "numbers":
        return [n["number"] for n in res["numbers"]]
    if what == "waiting":
        return waiting_on_you(res["rows"])
    if what == "dropped":
        return [d["why"] for d in res["dropped"]]
    if what == "rows":
        return [(r["name"], r["preview"], r["when"]) for r in res["rows"]]
    return res[what]


def selftest():
    bad = 0
    if _fp is None:
        print("FAIL  fbphones.py is not in this folder")
        return 1
    for text, what, want in SELFTEST:
        got = view(clean(text), what)
        ok = got == want
        bad += 0 if ok else 1
        print("%s  %s" % ("ok  " if ok else "FAIL", what if ok else "%s: got %r, wanted %r" % (what, got, want)))
    print("ocrfix %s self-test: %d check(s), %d failure(s), %d rules" % (VERSION, len(SELFTEST), bad, len(RULES)))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ocrfix", description="Tidy the text OCR reads off a chat screenshot.")
    ap.add_argument("files", nargs="*", help="text files holding OCR output (default: read standard input)")
    ap.add_argument("--json", action="store_true", help="print the full result as JSON")
    ap.add_argument("--plain", action="store_true", help="print only the cleaned thread")
    ap.add_argument("--show-removed", action="store_true", help="also list every removed line and why")
    ap.add_argument("--vcf", help="write contact cards for found numbers to this file")
    ap.add_argument("--app", default="Facebook Dating", help="app name added to contact names (default: Facebook Dating)")
    ap.add_argument("--name", help="her name, if the screenshot does not show it")
    ap.add_argument("--own", action="append", default=[], help="your own number, never reported (repeatable)")
    ap.add_argument("--skip", action="append", default=[], help="screenshot title to leave out of a Drive result (repeatable)")
    ap.add_argument("--dating-only", action="store_true", help="from a Drive result, read only Facebook Dating screens; leave every other picture out")
    ap.add_argument("--dating-folder", default="", help="Drive folder id whose pictures always count as Dating")
    ap.add_argument("--sides", metavar="FILE", help="OCR Plus's --json result for the same screenshots: says who sent each line")
    ap.add_argument("--off", action="append", default=[], help="switch one rule off by its id (repeatable)")
    ap.add_argument("--rules", action="store_true", help="list every rule and exit")
    ap.add_argument("--selftest", action="store_true", help="run the built-in checks and exit")
    ap.add_argument("--version", action="version", version="ocrfix " + VERSION)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return int(e.code or 0)
    if args.rules:
        for i in sorted(RULES):
            print("%s  %s" % (i, RULES[i]))
        print("%d rules" % len(RULES))
        return 0
    if args.selftest:
        return selftest()
    if _fp is None:
        print("ocrfix needs fbphones.py in the same folder.", file=sys.stderr)
        return 2
    bad = [r for r in args.off if r not in RULES]
    if bad:
        print("Unknown rule: %s (see --rules)" % ", ".join(bad), file=sys.stderr)
        return 2
    plus = None
    if args.sides:
        try:
            with io.open(args.sides, "rb") as fh:
                plus = json.loads(decode(fh.read(MAX_JSON)))
        except (IOError, OSError, ValueError, RecursionError):
            plus = None
        if not isinstance(plus, dict) or not isinstance(plus.get("chats"), list):
            print("%s is not an OCR Plus --json result, so nothing was read." % os.path.basename(args.sides), file=sys.stderr)
            return 2
        plus = tidy_plus(plus)
    texts = []
    if args.files:
        for p in args.files:
            try:
                with io.open(p, "rb") as fh:
                    data = fh.read(MAX_JSON + 1 if p.lower().endswith(".json") else MAX_BYTES + 1)
            except (IOError, OSError) as e:
                print("Could not read %s: %s" % (p, e.strerror or e), file=sys.stderr)
                return 2
            if not_text(data):
                _say_not_text(os.path.basename(p), not_text(data))
                return 2
            if p.lower().endswith(".json"):
                if len(data) > MAX_JSON or drive_screens(decode(data)) is None:
                    print("%s is not a complete Google Drive result, so nothing was read." % os.path.basename(p), file=sys.stderr)
                    return 2
            elif len(data) > MAX_BYTES:
                print("Note: %s is over 2 MB; only the first 2 MB was read." % os.path.basename(p), file=sys.stderr)
                data = data[:MAX_BYTES]
            texts.append(decode(data))
    else:
        if sys.stdin is None or sys.stdin.isatty():
            print("Give a text file, or pipe text in:  pbpaste | python3 ocrfix.py", file=sys.stderr)
            return 2
        data = (sys.stdin.buffer if hasattr(sys.stdin, "buffer") else sys.stdin).read(MAX_BYTES)
        if isinstance(data, bytes) and not_text(data):
            _say_not_text("What was piped in", not_text(data))
            return 2
        texts.append(decode(data) if isinstance(data, bytes) else data)
    if not any(t.strip() for t in texts):
        print("No text to read. On the iPhone, run the Shortcuts action 'Extract Text from Image' first.", file=sys.stderr)
        return 2
    found = [drive_screens(t) for t in texts]
    left_out, accepted = 0, []
    if args.dating_only:
        if any(f is None for f in found):
            print("--dating-only needs a saved Google Drive result, so nothing was read.", file=sys.stderr)
            return 2
        if "M33" not in args.off:
            every = []                                           # all pages together, so a batch split over two pages stays whole
            for t in texts:
                data = json.loads(t)
                every += (data.get("files") or []) if isinstance(data, dict) and "files" in data else [data] if isinstance(data, dict) and data else data if isinstance(data, list) else []
            keep, left_out = dating_files(json.dumps({"files": every}), args.dating_folder, args.off)
            accepted = [(k[0], k[3]) for k in keep if k[0] not in args.skip and k[0] not in SKIP_ALWAYS]
            found, texts = [[k[:3] for k in keep]], [""]
    if any(f is not None for f in found):
        screens = []
        for i, (f, t) in enumerate(zip(found, texts)):
            if f is not None:
                screens += f
            elif t.strip():
                screens.append((os.path.basename(args.files[i]) if args.files else "input", t, ""))
        b = batch(screens, off=args.off, own=args.own, skip=args.skip)
        if args.dating_only:
            b["not_dating"] = left_out
            if "M40" not in args.off:
                b["accepted"] = accepted
        if plus is not None:
            bodies = {}
            for title, body, _ in screens:
                bodies.setdefault(title, set()).add(_key(body))
            b["same_title"] = sorted(t for t in bodies if len(bodies[t]) > 1)
            if b["inbox"] is not None and "M39" not in args.off:
                b["named_by_photo"] = name_hidden(b["inbox"]["rows"], plus)
            for th in b["threads"]:
                if "M38" not in args.off:                              # sides are matched by file title, so a title two different pictures share is no use
                    th["sides"] = with_sides(th["result"], [f for f in th["files"] if len(bodies[f]) == 1], plus)
        if args.vcf:
            cards = batch_vcards(b, app=args.app, off=args.off)
            if cards:
                with io.open(args.vcf, "w", encoding="utf-8", newline="") as fh:
                    fh.write(cards)
        print(json.dumps(b, indent=1, ensure_ascii=False) if args.json else batch_report(b, off=args.off))
        return 0
    res = merge([clean(t, off=args.off, own=args.own) for t in texts if t.strip()], off=args.off)
    if args.name:
        res["name"] = args.name
    if args.vcf:
        cards = vcards(res, app=args.app, off=args.off)
        if cards:
            with io.open(args.vcf, "w", encoding="utf-8", newline="") as fh:
                fh.write(cards)
    if args.json:
        print(json.dumps(res, indent=1, ensure_ascii=False))
    elif args.plain:
        print(thread_text(res))
    else:
        print(report(res, off=args.off))
        if args.show_removed and res["dropped"]:
            print("---\nRemoved:")
            for d in res["dropped"]:
                print("  [%s] %s" % (d["why"], d["line"]))
        if args.vcf and res["numbers"]:
            print("Wrote %s (%d contact%s)" % (args.vcf, len(res["numbers"]), "" if len(res["numbers"]) == 1 else "s"))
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
