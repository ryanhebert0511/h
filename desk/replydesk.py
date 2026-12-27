#!/usr/bin/env python3
"""replydesk: who is waiting on you, which openers get answers, and which drafts repeat something you already said.

Reads the result of ocrfix.py (--json) or of OCR Plus (--json). Runs in a-Shell on an iPhone, no installs.

    python3 replydesk.py batch.json                                who is waiting, longest first, and how your openers do
    python3 replydesk.py batch.json --drafts "Drafts new.txt"      also checks every new draft for repeats and mistakes
    python3 replydesk.py batch.json --drafts new.txt --old old1.txt --old old2.txt      compare with earlier drafts too
    python3 replydesk.py batch.json --plus plus.json               add chats only OCR Plus could read
    python3 replydesk.py batch.json --now "2026-12-22 16:45"       pretend it is this time
    python3 replydesk.py batch.json --json                         machine-readable result
    python3 replydesk.py --selftest                                built-in checks, no input needed

It only reads and prints. It never sends, posts or changes anything.
"""
import argparse
import datetime
import difflib
import io
import json
import os
import re
import sys

try:
    import ocrfix as _ox
except Exception:                                   # pragma: no cover - only the safety flags need it
    _ox = None
try:
    import fbphones as _fp
except Exception:                                   # pragma: no cover
    _fp = None

VERSION = "1.0.3"
LATE_HOURS = 48                                     # she has waited this long: top of the list
FEW = 10                                            # under this many sends an opener's rate says nothing
MAX_BYTES = 20 * 1024 * 1024

# ---------------------------------------------------------------- small helpers
_EMOJI_WORD = re.compile(r"\[emoji\??\]", re.I)
_PICTO = re.compile("[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff\ufe0f\u200d]")
_CUT = re.compile(r"(?:\.\.\.|\u2026)\s*$")


def _s(x):
    return x if isinstance(x, str) else ""


def _rows(x):
    return [r for r in x if isinstance(r, dict)] if isinstance(x, list) else []


def _list(x):
    return x if isinstance(x, (list, tuple)) else []


def norm(text):
    """Lower case, no emoji, no punctuation, single spaces: two lines that differ only in those are the same line."""
    t = _PICTO.sub(" ", _EMOJI_WORD.sub(" ", _s(text))).lower().replace("\u2019", "'").replace("'", "")
    t = re.sub(r"(.)\1{2,}", r"\1\1", t)            # hiiiii = hii
    return " ".join(re.findall(r"[^\W_]+", t))


def alike(a, b):
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if max(len(a), len(b)) > 600:                                          # word by word: letter by letter would take a minute
        a, b = a.split()[:400], b.split()[:400]
    m = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return m.ratio() if m.real_quick_ratio() > 0.5 and m.quick_ratio() > 0.5 else 0.0


def when(ts):
    """A naive local time from '2026-12-06T14:41' and near relatives, or None."""
    m = re.match(r"\s*(\d{4})-(\d\d?)-(\d\d?)(?:[T ](\d\d?):(\d\d))?", _s(ts))
    if not m or not 1970 <= int(m.group(1)) <= 2199:                        # a misread year is no time at all
        return None
    try:
        return datetime.datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 12), int(m.group(5) or 0))
    except ValueError:
        return None


def local_now(tz="America/Chicago"):
    try:
        import zoneinfo
        return datetime.datetime.now(zoneinfo.ZoneInfo(tz)).replace(tzinfo=None)
    except Exception:
        return datetime.datetime.now()


def ago(hours):
    if hours is None:
        return "time unknown"
    if hours < 1:
        return "under an hour"
    if hours < 48:
        return "%d hour%s" % (int(hours), "" if int(hours) == 1 else "s")
    d = int(hours // 24)
    return "%d days" % d


# ---------------------------------------------------------------- reading the inputs
def _msg(who, text, ts="", sure=True):
    who = _s(who).upper()
    who = "HER" if who == "HER" else "ME" if who in ("ME", "RYAN", "YOU") else "?"
    return {"who": who, "text": _s(text).strip(), "ts": _s(ts), "sure": bool(sure)}


def load(obj):
    """{"chats": [{name, files, messages, numbers, flags}], "inbox": [{name, preview, when, mine}]} from any of the three shapes."""
    out = {"chats": [], "inbox": []}
    if not isinstance(obj, dict):
        return out
    if isinstance(obj.get("threads"), list):                                   # ocrfix --json, many screenshots
        for t in _rows(obj["threads"]):
            r = t.get("result") if isinstance(t.get("result"), dict) else {}
            sides = [x for x in _list(t.get("sides")) if isinstance(x, (list, tuple)) and len(x) >= 3]
            msgs = [_msg(x[0], x[2], x[1], x[3] if len(x) > 3 else True) for x in sides]
            if not msgs:
                msgs = [_msg("?", x[1]) for x in _list(r.get("items")) if isinstance(x, (list, tuple)) and len(x) == 2 and x[0] == "msg"]
            out["chats"].append({"name": _s(r.get("name")), "files": [f for f in _list(t.get("files")) if isinstance(f, str)], "messages": msgs,
                                 "numbers": [_s(n.get("number")) for n in _rows(r.get("numbers"))], "flags": [f for f in _list(r.get("flags")) if isinstance(f, str)],
                                 "same_name": bool(t.get("same_name")), "trusted": False})
        box = obj.get("inbox") if isinstance(obj.get("inbox"), dict) else {}
        for r in _rows(box.get("rows")):
            p = _s(r.get("preview"))
            mine = bool(r.get("you_last")) or p.lower().startswith("you:")
            out["inbox"].append({"name": _s(r.get("name")), "preview": re.sub(r"^You:\s*", "", p, flags=re.I), "when": _s(r.get("when")), "mine": mine})
        return out
    if isinstance(obj.get("chats"), list):                                     # OCR Plus --json, or the website's own backup
        for c in _rows(obj["chats"]):
            msgs = []
            for m in _rows(c.get("messages")):
                side = _s(m.get("who") or m.get("side")).upper()
                if side in ("SYSTEM", "TIME") or not _s(m.get("text")).strip():
                    continue
                msgs.append(_msg(side, m.get("text"), m.get("ts"), not m.get("needs_review") and m.get("sure") is not False))
            nums = [n if isinstance(n, str) else _s(n.get("number") or n.get("pretty")) if isinstance(n, dict) else "" for n in _list(c.get("numbers")) if n]
            out["chats"].append({"name": _s(c.get("name") or c.get("label")), "files": [f for f in _list(c.get("files")) if isinstance(f, str)], "messages": msgs,
                                 "numbers": [n for n in nums if n], "flags": [f for f in _list(c.get("flags")) if isinstance(f, str)], "same_name": False,
                                 "whole": bool(c.get("whole")), "trusted": bool(c.get("trusted"))})
        for r in _rows(obj.get("inbox")):
            out["inbox"].append({"name": _s(r.get("name")), "preview": re.sub(r"^You:\s*", "", _s(r.get("preview")), flags=re.I), "when": _s(r.get("when")),
                                 "mine": bool(r.get("from_me") or r.get("mine")) or _s(r.get("preview")).lower().startswith("you:")})
    return out


# ---------------------------------------------------------------- one chat
_END = r"(?=\s*(?:$|[.,!;:)\[]|and\b|but\b|so\b|sorry\b|thanks?\b|good luck|special|now\b|already\b))"
_STOP = re.compile(r"\b(?:stop (?:messaging|texting|contacting|writing)(?: me\b|(?=\s*(?:$|[.,!;])))|leave me alone\b|(?:do not|don'?t) (?:message|text|contact|write)(?: me)? (?:again|anymore|any more)\b|"
                   r"(?:not|no longer) interested(?:" + _END + r"| in (?:you|this|dating|talking|meeting|chatting|continuing))|"
                   r"(?:i(?:'?ve| have|'?m| am)?|just|recently) (?:already |just |recently )?(?:met|found|seeing|dating|talking to) some ?one(?: else\b|" + _END + r")|"
                   r"(?:we(?:'re| are)|this is|i don'?t think we(?:'re| are)) (?:not )?(?:a )?(?:good )?(?:match|fit)" + _END + r"|please (?:unmatch\b|stop(?=\s*(?:$|[.,!;])))|(?:going to|gonna|will) unmatch\b|"
                   r"best of luck(?: to you)?" + _END + r"|good luck (?:to you" + _END + r"|with (?:your|the) search|out there|finding)|lose my number\b)", re.I)
_NOT_STOP = re.compile(r"\b(?:have you|haven'?t|did you|ever|hope (?:you|i)|unless you|if you(?:'?ve| have)?|when (?:you|i))\b[^.?!]{0,25}$", re.I)
_HARD = ("UNDER 18",)
_SCAM = ("asks for a code", "gift cards", "romance-scam", "asks to move to WhatsApp", "asks to move to Telegram", "asks to move to Signal", "asks to move to Zangi",
         "asks to move to Google Chat", "asks to move to Hangouts", "asks for money", "personal or bank details", "verify yourself", "scan a code", "payment tag",
         "webcam pitch", "grant or prize", "unfilled script", "already texted you", "trading or investing", "charity appeal")


def said_stop(text):
    t = _s(text).replace("\u2019", "'")
    m = _STOP.search(t)
    if not m or _NOT_STOP.search(t[:m.start()]):
        return False
    if re.search(r"(?i)(?:good|great|perfect) (?:match|fit)", m.group(0)) and "not" not in m.group(0).lower() and "don" not in m.group(0).lower():
        return False                                                           # "we are a good match" is the opposite
    return not t[m.end():].lstrip().startswith("?")


def flags_of(messages):
    """The cleaner's safety flags for what SHE wrote."""
    if _ox is None:
        return []
    return _ox._flags([m["text"] for m in messages if m["who"] == "HER"], _ox._Run(()))


def numbers_of(messages, own=()):
    if _fp is None:
        return []
    mine = set(re.sub(r"\D", "", o)[-10:] for o in own if o)
    out = []
    for m in messages:
        if m["who"] != "ME":
            for f in _fp.find_phones(m["text"]):
                n = _fp.pretty(f["digits"])
                if f["digits"][-10:] not in mine and n not in out:
                    out.append(n)
    return out


def tail(chat):
    """The messages after the last change of speaker, and who sent them. Lines whose side is unknown are passed over."""
    known = [m for m in chat["messages"] if m["who"] != "?"]
    run = []
    for m in reversed(known):
        if run and m["who"] != run[0]["who"]:
            break
        run.insert(0, m)
    return (run[0]["who"], run) if run else ("", [])


def turns(run):
    """How many separate times someone wrote in a row: bubbles within ten minutes are one time."""
    n, last = 0, None
    for m in run:
        t = when(m["ts"])
        if n == 0 or t is None or last is None or abs((t - last).total_seconds()) > 600:
            n += 1
        last = t or last
    return n


def state(chat, now=None):
    """Where a chat stands, and whether a reply may be drafted at all."""
    who, run = tail(chat)
    flags = list(dict.fromkeys(list(_list(chat.get("flags"))) + flags_of(chat["messages"])))
    nums = [n for n in _list(chat.get("numbers")) if n] or numbers_of(chat["messages"])
    stop = next((m["text"] for m in reversed(chat["messages"]) if m["who"] == "HER" and said_stop(m["text"])), "")
    since = next((when(m["ts"]) for m in run if when(m["ts"])), None)
    hours = (now - since).total_seconds() / 3600.0 if now and since and now >= since else None
    block = ""
    scam = [f for f in flags if any(s.lower() in f.lower() for s in _SCAM)] if not chat.get("trusted") else []
    if any(h in f for f in flags for h in _HARD):
        block = "She says she is under 18. Do not reply."
    elif scam:                                           # before the number: a scam account's number is not one to text
        block = "Scam signs: " + "; ".join(scam) + ". Do not reply." + (" Do not text or call the number she sent." if nums else "")
    elif nums:
        block = "She gave her number. Save the contact and text her there. No reply drafted here."
    elif stop:
        block = "She said no. Leave it there."
    elif who == "ME" and turns(run) >= 2:
        block = "You have written %d times with no answer. No new ping." % turns(run)
    return {"name": chat["name"], "last": who, "last_text": run[-1]["text"] if run else "", "since": since.isoformat() if since else "", "hours": hours,
            "late": who == "HER" and hours is not None and hours >= LATE_HOURS, "asked": [m["text"] for m in run if who == "HER" and "?" in m["text"]],
            "count": len(run), "flags": flags, "numbers": nums, "block": block, "files": _list(chat.get("files")), "same_name": bool(chat.get("same_name"))}


def waiting(chats, now, hours=LATE_HOURS):
    """Chats where she spoke last, longest wait first; unknown times come last. Chats that must not be answered are left out."""
    rows = [state(c, now) for c in chats]
    rows = [r for r in rows if r["last"] == "HER" and not r["block"]]
    for r in rows:
        r["late"] = r["hours"] is not None and r["hours"] >= hours
    return sorted(rows, key=lambda r: (r["hours"] is None, -(r["hours"] or 0), r["name"].lower()))


# ---------------------------------------------------------------- openers
def _no_name(text, name):
    first = _s(name).split(" ")[0]
    return re.sub(r"(?i)\b%s\b" % re.escape(first), "NAME", text) if len(first) > 1 else text


def openers(chats, inbox=()):
    """How each first line did. Near-same wording counts as one opener, and her name in it does not make it a new one.
    A chat counts only if its first visible line is yours and has a time (a line with none is cut off by the top of the screen).
    Rows of the inbox list are counted apart as "open": the list shows only those with no answer yet, so they say nothing about the rate."""
    seen, she_first = [], 0
    for c in chats:
        known = [m for m in c["messages"] if m["who"] != "?"]
        if not known:
            continue
        if not known[0]["ts"] and not c.get("whole"):
            continue
        if known[0]["who"] == "HER":
            she_first += 1
            continue
        first = []
        for m in known:                                                        # bubbles sent together are one opener
            if m["who"] != "ME" or first and turns([first[-1], m]) > 1:
                break
            first.append(m)
        text = " ".join(m["text"] for m in first)
        seen.append({"text": text, "to": c["name"], "replied": any(m["who"] == "HER" for m in known), "key": norm(_no_name(text, c["name"])), "cut": False, "open": False})
    talked = set(_s(c["name"]).lower() for c in chats if c["name"])
    mine = [r for r in inbox if r.get("mine") and norm(r["preview"]) and not (r["name"] and r["name"].lower() in talked)]
    for r in mine:
        key = norm(_CUT.sub("", _no_name(r["preview"], r["name"])))
        cut = bool(_CUT.search(r["preview"]))
        near = lambda k: len(key) >= 8 and k.startswith(key[:max(8, len(key) - 2)])
        same = sum(1 for q in mine if norm(_CUT.sub("", _no_name(q["preview"], q["name"]))) == key)
        if same >= 2 or any(near(s["key"]) for s in seen):                     # one lone line of yours in the list could be any message, not an opener
            seen.append({"text": r["preview"], "to": r["name"], "replied": False, "key": key, "cut": cut, "open": True})
    groups = []
    for s in sorted(seen, key=lambda s: (s["cut"], -len(s["key"]))):
        home = None
        for g in groups:
            k = g["key"]
            if s["key"] == k or s["cut"] and len(s["key"]) >= 8 and k.startswith(s["key"][:max(8, len(s["key"]) - 2)]) or not s["cut"] and not g["cut"] and alike(s["key"], k) >= 0.86:
                home = g
                break
        if home is None:
            home = {"text": s["text"], "key": s["key"], "cut": s["cut"], "sent": 0, "replied": 0, "open": 0, "to": []}
            groups.append(home)
        home["open" if s["open"] else "sent"] += 1
        home["replied"] += 1 if s["replied"] else 0
        if s["to"]:
            home["to"].append(s["to"])
    for g in groups:
        g["rate"] = g["replied"] / float(g["sent"]) if g["sent"] else None
        g["few"] = g["sent"] < FEW
        g.pop("key")
    groups.sort(key=lambda g: (-g["sent"], -(g["rate"] or 0), -g["open"], g["text"]))
    return {"openers": groups, "sent": sum(1 for s in seen if not s["open"]), "replied": sum(1 for s in seen if s["replied"]), "open": sum(1 for s in seen if s["open"]), "she_wrote_first": she_first}


# ---------------------------------------------------------------- repeats
_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_COMMON = set(norm(x) for x in ("how are you doing today", "how was your day today", "how is your day going", "where are you from", "how are you doing", "what do you do for work",
                               "have a good night", "i hope you have a good day", "no pressure at all", "no pressure either way"))


def _bits(text):
    return [b.strip() for b in _SPLIT.split(_s(text)) if b.strip()]


def repeats(draft, sent, run_of=6):
    """Lines of the draft that say again what an earlier line already said: near-same sentences, or a run of six words in common."""
    out = []
    lines = [(s, b, norm(b)) for s in sent for b in _bits(s.get("text") if isinstance(s, dict) else s)]
    grams = {}
    for s, b, k in lines:
        w = k.split()
        for i in range(len(w) - run_of + 1):
            grams.setdefault(" ".join(w[i:i + run_of]), (s, b))
    for bit in _bits(draft):
        k = norm(bit)
        w = k.split()
        if len(w) < 4 or k in _COMMON:
            continue
        best, hit = 0.0, None
        for s, b, q in lines:
            if len(q.split()) >= 4:
                r = alike(k, q)
                if r > best:
                    best, hit = r, (s, b)
        if best >= 0.85:
            why = "same line" if best > 0.985 else "nearly the same line"
        else:
            hit = next((grams[g] for g in (" ".join(w[i:i + run_of]) for i in range(len(w) - run_of + 1)) if g in grams), None)
            why = "same phrase"
        if hit:
            s, b = hit
            s = s if isinstance(s, dict) else {}
            out.append({"line": bit, "earlier": b, "why": why, "to": _s(s.get("to")), "when": _s(s.get("ts")), "sent": s.get("sent") is not False})
    return out


# ---------------------------------------------------------------- checking one draft
_LOOKS = re.compile(r"\b(?:hey|hi|hello|hiya|morning|night|evening)[ ,]+(?:beautiful|gorgeous|sexy|cutie|pretty lady|good looking)\b|"
                    r"\byou(?:'re| are| look| looked)(?: \w+){0,2}? (?:beautiful|gorgeous|sexy|hot|pretty|cute|stunning|attractive)\b(?! (?:good|much|sure|well|quick|funny|smart|cool|far|close|chill))|"
                    r"\byour (?:\w+ )?(?:eyes|smile|body|figure|legs|lips|hair)\b", re.I)
_CLAIM = re.compile(r"\b(?:just|already) (?:texted|called|messaged|sent) you\b|\bI (?:texted|called) you\b", re.I)
_BLANK = re.compile(r"\[[^\]]{2,40}\]|_{3,}|<[a-z ]{3,30}>", re.I)
_NEVER = re.compile(r"(?<![A-Za-z'])(lol|(?:ha){2,}h?|ha ha|y'?all)(?![A-Za-z'])", re.I)      # words his own voice notes say he never types
_DAYWORD = re.compile(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|tonight)\b", re.I)


def check(draft, chat=None, sent=(), own=(), now=None):
    """What to look at before pasting. level: stop (do not send), fix, look."""
    notes = []

    def add(level, text, **more):
        notes.append(dict({"level": level, "text": text}, **more))
    d = _s(draft).strip()
    st = state(chat, now) if chat else None
    if st and st["block"]:
        add("stop", st["block"])
    if not d:
        add("fix", "The draft is empty.")
        return notes
    if _BLANK.search(_EMOJI_WORD.sub("", d)):
        add("fix", "Fill in the blank: " + _BLANK.search(_EMOJI_WORD.sub("", d)).group(0))
    if re.search("[\u2013\u2014]", d):
        add("fix", "Has a long dash. You never type those.")
    if _PICTO.search(d) or _EMOJI_WORD.search(d):
        add("look", "Has an emoji. Your rules say none.")
    if _LOOKS.search(d):
        add("look", "Comments on looks: \"%s\"" % _LOOKS.search(d).group(0))
    if _CLAIM.search(d):
        add("look", "Says you did something: \"%s\". Is that true?" % _CLAIM.search(d).group(0))
    if _NEVER.search(d):
        add("fix", "Has \"%s\". You never type that." % _NEVER.search(d).group(1))
    day = _DAYWORD.search(d)
    if day and chat and not any(_DAYWORD.search(x["text"]) for x in chat["messages"] if x["who"] == "HER"):
        add("look", "Names a day (\"%s\") she did not name. It reads wrong if you paste it later." % day.group(1))
    q = d.count("?")
    if q == 0:
        add("look", "No question, so nothing for her to answer.")
    elif q > 1:
        add("look", "%d questions. One is easier to answer." % q)
    if len(d) > 320:
        add("look", "%d characters. Long for a chat bubble." % len(d))
    if st and st["asked"]:
        add("look", "She asked: \"%s\" Make sure the first line answers it." % st["asked"][-1][:140])
    mine = [re.sub(r"\D", "", o)[-10:] for o in own if o]
    digits = re.sub(r"\D", "", d)
    if any(m and m in digits for m in mine) and chat and any(m and m in re.sub(r"\D", "", x["text"]) for x in chat["messages"] if x["who"] == "ME" for m in mine):
        add("look", "She already has your number.")
    for r in repeats(d, sent):
        add("look", "%s%s: \"%s\"" % (r["why"].capitalize(), " you sent" + (" " + r["to"] if r["to"] else "") if r["sent"] else " as an earlier draft" + (" for " + r["to"] if r["to"] else ""), r["earlier"][:140]), repeat=r)
    return notes


# ---------------------------------------------------------------- the Drafts files
_HEAD = re.compile(r"^[A-Z0-9][A-Z0-9 ,.:/'()&+-]{3,}(?:\([^)]*\))?:?$")
_ROW = re.compile(r"^([^|]{1,60}?)\s*\|\s*([^|]{2,40}?)\s*(?:\|\s*(.*))?$")
_LABEL = re.compile(r"^(draft|line ?\d|yes|other time|reply|opener|text|option ?\w)\b\s*(?:\([^)]*\))?\s*:\s*(.*)$", re.I)
_FIELD = re.compile(r"^(status|note|notes|from|files?|source|why|check|warning|repeat|waiting|sides|last)\b\s*:\s*(.*)$", re.I)


def read_drafts(text):
    """The blocks of a "Drafts 2026-12-21.txt" file: who, where she stands, and each line ready to copy."""
    out = {"drafts": [], "numbers": [], "blocked": [], "sections": []}
    section, cur, label = "", None, None
    for raw in _s(text).replace("\r\n", "\n").split("\n"):
        ln = re.sub(r"\\([\\!_*\-\[\]().#+>|~`])", r"\1", raw).strip()
        if not ln:
            label = None if cur and cur["lines"] else label
            continue
        if _HEAD.match(ln) and "|" not in ln and not _LABEL.match(ln) and len(ln) < 90:
            section, cur, label = ln.rstrip(":"), None, None
            out["sections"].append(section)
            continue
        low = section.lower()
        m = _ROW.match(ln)
        if m and not _LABEL.match(ln) and not _FIELD.match(ln):
            name, app, rest = m.group(1).strip(), m.group(2).strip(), (m.group(3) or "").strip()
            cur = label = None
            if "do not reply" in low or "do not reply" in rest.lower():
                out["blocked"].append({"name": name, "app": app, "why": rest})
            elif re.search(r"\+?\d[\d ().-]{8,}\d", rest) and ("number" in low or not low):
                out["numbers"].append({"name": name, "app": app, "number": re.search(r"\+?\d[\d ().-]{8,}\d", rest).group(0).strip(), "note": re.sub(r"^\s*\|\s*", "", rest[re.search(r"\+?\d[\d ().-]{8,}\d", rest).end():]).strip()})
            elif "alert" not in low:
                cur = {"name": name, "app": app, "section": section, "status": rest, "note": "", "lines": []}
                out["drafts"].append(cur)
            continue
        if cur is None:
            continue
        m = _LABEL.match(ln)
        if m:
            label = m.group(1).strip().capitalize()
            cur["lines"].append({"label": label, "text": m.group(2).strip()})
            continue
        m = _FIELD.match(ln)
        if m:
            key = "status" if m.group(1).lower() == "status" else "note"
            cur[key] = (cur[key] + " " + m.group(2)).strip()
            label = None
            continue
        if label and cur["lines"]:
            cur["lines"][-1]["text"] = (cur["lines"][-1]["text"] + " " + ln).strip()
    out["drafts"] = [d for d in out["drafts"] if any(x["text"] for x in d["lines"])]
    for d in out["drafts"]:
        d["lines"] = [x for x in d["lines"] if x["text"]]
    return out


# ---------------------------------------------------------------- the same chat, seen twice
def _same_msg(a, b):
    if a["who"] != b["who"] and "?" not in (a["who"], b["who"]):
        return False
    if a["ts"] and b["ts"] and when(a["ts"]) and when(b["ts"]) and abs((when(a["ts"]) - when(b["ts"])).total_seconds()) > 20 * 60:
        return False
    x, y = norm(a["text"]), norm(b["text"])
    if not x or not y:
        return x == y and a["text"] == b["text"]
    return x == y or min(len(x), len(y)) >= 8 and (alike(x, y) >= 0.85 or min(len(x), len(y)) >= 14 and (x in y or y in x))


def shares(a, b):
    """How many lines two sets of messages have in common, short ones like "hi" left out."""
    return sum(1 for m in b if len(norm(m["text"])) >= 6 and any(_same_msg(m, n) for n in a))


def join(old, new):
    """Two readings of one chat as one list: shared lines once, new ones where they belong, nothing already known lost."""
    out, at = [dict(m) for m in old], 0
    for m in new:
        hit = next((i for i in range(at, len(out)) if _same_msg(out[i], m)), None)
        if hit is None:
            hit = next((i for i in range(0, at) if _same_msg(out[i], m) and len(norm(m["text"])) >= 6), None)
            if hit is not None:
                continue
        if hit is not None:
            o = out[hit]
            if o["who"] == "?":
                o["who"] = m["who"]
            o["ts"] = o["ts"] or m["ts"]
            if not o.get("sure", True) and m.get("sure", True):
                o["text"], o["sure"] = m["text"], True
            at = hit + 1
            continue
        t = when(m["ts"])
        spot = at
        if t is not None:
            spot = next((i for i in range(at, len(out)) if when(out[i]["ts"]) and when(out[i]["ts"]) > t), len(out))
            while spot > 0 and when(out[spot - 1]["ts"]) and when(out[spot - 1]["ts"]) > t:
                spot -= 1
        elif at == 0 and out:
            spot = 0 if any(_same_msg(n, k) for n in new for k in out) else len(out)
        out.insert(spot, dict(m))
        at = spot + 1
    return out


def by_hour(chats):
    """When they write you: her messages by hour of the day."""
    n = [0] * 24
    for c in chats:
        for m in c["messages"]:
            t = when(m["ts"]) if m["who"] == "HER" and re.search(r"\d:\d\d", m["ts"]) else None
            if t:
                n[t.hour] += 1
    return n


# ---------------------------------------------------------------- everything together
def sent_lines(chats):
    return [{"text": m["text"], "to": c["name"], "ts": m["ts"], "sent": True} for c in chats for m in c["messages"] if m["who"] == "ME" and m["text"]]


def desk(data, now, drafts="", old=(), own=(), hours=LATE_HOURS):
    chats, inbox = data["chats"], data["inbox"]
    res = {"version": VERSION, "now": now.isoformat(timespec="minutes"), "waiting": waiting(chats, now, hours), "openers": openers(chats, inbox), "drafts": [], "held": []}
    res["held"] = [r for r in (state(c, now) for c in chats) if r["block"]]
    if drafts:
        earlier = sent_lines(chats)
        for t in old:
            for d in read_drafts(t)["drafts"]:
                earlier += [{"text": x["text"], "to": d["name"], "ts": "", "sent": False} for x in d["lines"]]
        mine = read_drafts(drafts)["drafts"]
        for i, d in enumerate(mine):
            names = [c for c in chats if c["name"] and norm(c["name"]) == norm(d["name"])]
            home = names[0] if len(names) == 1 else None                       # two women with one first name: do not guess which
            for x in d["lines"]:
                others = [{"text": y["text"], "to": e["name"], "ts": "", "sent": False} for e in mine[:i] for y in e["lines"]]
                res["drafts"].append({"name": d["name"], "label": x["label"], "text": x["text"], "notes": check(x["text"], home, earlier + others, own, now)})
    return res


def report(res):
    out = []
    late = [r for r in res["waiting"] if r["late"]]
    rest = [r for r in res["waiting"] if not r["late"]]

    def row(r):
        s = "  %s | %s | \"%s\"" % (r["name"] or "(no name)", ago(r["hours"]), " ".join(r["last_text"].split())[:90])
        if r["asked"]:
            s += " | asked you something"
        if r["same_name"]:
            s += " | two chats have this first name"
        return s
    out.append("WAITING 48 HOURS OR MORE: %d" % len(late))
    out += [row(r) for r in late] or ["  Nobody."]
    if rest:
        out += ["", "WAITING LESS THAN 48 HOURS, OR TIME UNKNOWN: %d" % len(rest)] + [row(r) for r in rest]
    if res["held"]:
        out += ["", "NO DRAFT"] + ["  %s | %s" % (r["name"] or "(no name)", r["block"]) for r in res["held"]]
    o = res["openers"]
    out += ["", "OPENERS: %d chat%s that show%s your first line, %d answered. She wrote first in %d." % (o["sent"], "" if o["sent"] == 1 else "s", "s" if o["sent"] == 1 else "", o["replied"], o["she_wrote_first"])]
    for g in o["openers"][:8]:
        n = "%d of %d answered%s" % (g["replied"], g["sent"], " (too few to judge)" if g["few"] else " (%d%%)" % round(100 * g["rate"])) if g["sent"] else ""
        w = "%d still unanswered when the screenshot was taken" % g["open"] if g["open"] else ""
        out.append("  %s | \"%s\"" % ("; ".join(x for x in (n, w) if x), " ".join(g["text"].split())[:80]))
    if res["drafts"]:
        bad = [d for d in res["drafts"] if d["notes"]]
        out += ["", "DRAFT CHECK: %d line%s, %d with something to look at" % (len(res["drafts"]), "" if len(res["drafts"]) == 1 else "s", len(bad))]
        for d in bad:
            out.append("  %s (%s)" % (d["name"], d["label"]))
            out += ["    %s: %s" % (n["level"].upper(), n["text"]) for n in d["notes"]]
    out += ["", "Times come from the screenshots. If you answered after taking one, that chat still shows here."]
    return "\n".join(out)


# ---------------------------------------------------------------- built-in checks
def _chat(name, *msgs):
    return {"name": name, "files": [], "messages": [_msg(*m) for m in msgs], "numbers": [], "flags": [], "same_name": False}


def selftest():
    now = datetime.datetime(2026, 12, 10, 12, 0)
    a = _chat("Ann", ("ME", "Hey there! Fine dog, where is that lake?", "2026-12-07T09:00"), ("HER", "Toledo Bend", "2026-12-08T10:00"), ("HER", "Do you fish?", "2026-12-09T20:00"))
    b = _chat("Bea", ("HER", "Hi", "2026-12-10T08:00"))
    c = _chat("Cat", ("ME", "Hey there! Fine dog, where is that lake?", "2026-12-07T09:00"))
    d = _chat("Dee", ("HER", "not interested, good luck", "2026-12-01T08:00"))
    w = waiting([a, b, c, d], now)
    o = openers([a, b, c, d], [{"name": "Eve", "preview": "Hey there! Fine d...", "when": "", "mine": True}])
    tests = [
        ("longest wait first", [r["name"] for r in w] == ["Ann", "Bea"]),
        ("wait counts from her first unanswered line", round(w[0]["hours"]) == 50 and w[0]["late"] and not w[1]["late"]),
        ("a no is not a wait", state(d, now)["block"].startswith("She said no")),
        ("openers grouped", (o["openers"][0]["sent"], o["openers"][0]["replied"], o["openers"][0]["open"]) == (2, 1, 1)),
        ("she wrote first is not your opener", o["she_wrote_first"] == 2),
        ("repeat found", bool(repeats("Hey there! Fine dog where is that lake", sent_lines([a])))),
        ("new line passes", not repeats("Toledo Bend is a long way to go for a catfish.", sent_lines([a]))),
        ("draft file read", read_drafts("REPLY DUE\n\nAnn | Messenger\nStatus: x\nDraft:\nGood deal, Ann\\!\n")["drafts"][0]["lines"][0]["text"] == "Good deal, Ann!"),
        ("blank caught", any(n["level"] == "fix" for n in check("Text me at [MY NUMBER]?", b))),
        ("under 18 stops", _ox is None or check("Hi?", _chat("X", ("HER", "I'm 16", "")))[0]["level"] == "stop"),
    ]
    bad = [n for n, ok in tests if not ok]
    print("replydesk %s self-test: %d passed, %d failed%s" % (VERSION, len(tests) - len(bad), len(bad), ": " + "; ".join(bad) if bad else ""))
    return 1 if bad else 0


def _read(path):
    with io.open(path, "rb") as fh:
        data = fh.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("over 20 MB")
    return data.decode("utf-8-sig", "replace")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="replydesk", description="Who is waiting, which openers get answers, which drafts repeat you.")
    ap.add_argument("result", nargs="?", help="ocrfix --json or OCR Plus --json result")
    ap.add_argument("--plus", help="OCR Plus's --json result, for chats and inbox rows the first file lacks")
    ap.add_argument("--drafts", help="the new Drafts file, to check before you paste from it")
    ap.add_argument("--old", action="append", default=[], help="an earlier Drafts file (repeatable)")
    ap.add_argument("--own", action="append", default=[], help="your own number, to say when she already has it (repeatable)")
    ap.add_argument("--now", default="", help="time to count from, like \"2026-12-22 16:45\" (default: now, Central time)")
    ap.add_argument("--hours", type=float, default=LATE_HOURS, help="hours before a chat goes to the top (default 48)")
    ap.add_argument("--json", action="store_true", help="print the full result as JSON")
    ap.add_argument("--selftest", action="store_true", help="run the built-in checks and exit")
    ap.add_argument("--version", action="version", version="replydesk " + VERSION)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return int(e.code or 0)
    if args.selftest:
        return selftest()
    if not args.result and not args.plus:
        print("Give the --json result of ocrfix.py:  python3 replydesk.py batch.json", file=sys.stderr)
        return 2
    now = when(args.now) if args.now else local_now()
    if now is None:
        print("--now needs a date and time like 2026-12-22 16:45", file=sys.stderr)
        return 2
    data, got = {"chats": [], "inbox": []}, []
    for p in (args.result, args.plus):
        if not p:
            continue
        try:
            obj = json.loads(_read(p))
        except (IOError, OSError, ValueError, RecursionError) as e:
            print("Could not read %s: %s" % (os.path.basename(p), getattr(e, "strerror", None) or "not a complete JSON result"), file=sys.stderr)
            return 2
        if not isinstance(obj, dict) or not (isinstance(obj.get("threads"), list) or isinstance(obj.get("chats"), list)):
            print("%s is not an ocrfix or OCR Plus --json result." % os.path.basename(p), file=sys.stderr)
            return 2
        got.append(load(obj))
    data = got[0]
    if len(got) > 1:                                                           # only what the first one lacks: a picture is never counted twice
        read = set(f for c in data["chats"] if any(m["who"] != "?" for m in c["messages"]) for f in c["files"])
        data["chats"] = [c for c in data["chats"] if any(m["who"] != "?" for m in c["messages"]) or not set(c["files"]) & set(f for x in got[1]["chats"] for f in x["files"])]
        data["chats"] += [c for c in got[1]["chats"] if not set(c["files"]) & read]
        data["inbox"] = data["inbox"] or got[1]["inbox"]
    texts = []
    for p in ([args.drafts] if args.drafts else []) + args.old:
        try:
            texts.append(_read(p))
        except (IOError, OSError, ValueError, RecursionError) as e:
            print("Could not read %s: %s" % (os.path.basename(p), getattr(e, "strerror", None) or e), file=sys.stderr)
            return 2
    res = desk(data, now, texts[0] if args.drafts else "", texts[1 if args.drafts else 0:], args.own, args.hours)
    print(json.dumps(res, indent=1, ensure_ascii=False) if args.json else report(res))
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
