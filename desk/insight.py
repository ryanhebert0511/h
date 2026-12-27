#!/usr/bin/env python3
"""insight: what the saved chats add up to. Plans, who to answer first, the numbers, a fresh opener, a reminder.

Reads and counts. It never sends, posts or opens a chat. Standard library only.
"""
import datetime
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import replydesk as rd  # noqa: E402

VERSION = "1.0.2"
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
_DAY = re.compile(r"\b(mon|tues?|wed(?:nes)?|thur?s?|fri|sat(?:ur)?|sun)(day)?s?\b", re.I)
_REL = re.compile(r"\b(tonight|this evening|tomorrow|tmrw|tmr|today)\b", re.I)
_DATE = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)[a-z]*\.? (\d{1,2})(?:st|nd|rd|th)?\b(?! ?(?:years|kids|minutes))", re.I)
_SLASH = re.compile(r"(?<![\d/])(1[0-2]|0?[1-9])/(3[01]|[12]\d|0?[1-9])(?![\d/])")
_TIME = re.compile(r"\b(?:at|around|by|say|@|till|until|like)? ?\b(1[0-2]|0?[1-9])(?::([0-5]\d))? ?([ap])\.?m\b\.?|(?:\b(?:at|around|by|say|like)|@) ?(1[0-2]|0?[1-9])(?::([0-5]\d))?\b(?! ?(?:am|pm|years|kids|miles|minutes|%|/))|\b(noon|midnight)\b", re.I)
_ACT = re.compile(r"\b(meet|meeting|dinner|lunch|brunch|breakfast|coffee|drinks?|beer|date|movie|concert|show|game|festival|boil|parade|walk|hike|ride|come over|hang ?out|get together|go out|grab|see you|pick you up|call me|call you|free|available|works? for)\b", re.I)
_ASKS = re.compile(r"\b(want|wanna|would|let'?s|free|available|how about|can you|are you|could|should we|shall we|see you|meet|works? for|up for|join|love to|like to)\b", re.I)
_YES = re.compile(r"^\W*(yes|yeah|yep|yup|sure|ok(ay)?|sounds (good|great|fun|like a plan)|perfect|deal|works( for me)?|that works|see you|i'?m in|i'?d (like|love) that|let'?s do it|absolutely|definitely|can'?t wait)\b", re.I)
_NO = re.compile(r"\b(can'?t|cannot|won'?t|not (free|able|this|that)|rain ?check|have to work|gotta work|busy|another time|some other time|maybe next)\b", re.I)
_PAST = re.compile(r"\b(last|yesterday|was|were|had|went|did|used to|every|usually|always|since|ago)\b", re.I)


def _hour(m, text):
    """(hour, minute, sure) from a time match. A bare 9 to 11 is taken as morning, any other bare number as afternoon or evening."""
    if m.group(6):
        return (12 if m.group(6).lower() == "noon" else 0), 0, True
    if m.group(3):
        h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "p" else 0)
        return h, int(m.group(2) or 0), True
    h = int(m.group(4))
    if (6 if re.search(r"\b(breakfast|morning|coffee|brunch|church)\b", text, re.I) else 9) <= h <= 11 and not re.search(r"\b(night|tonight|evening|drinks?|bar|show|concert|party|pm)\b", text, re.I):
        return h, int(m.group(5) or 0), False
    return (h % 12) + 12, int(m.group(5) or 0), False


def day_in(text, sent):
    """The day a line talks about, counted from the day it was sent: (date, words) or (None, "")."""
    if sent is None:
        m = _REL.search(text) or _DAY.search(text) or _DATE.search(text)
        return None, m.group(0) if m else ""
    base = sent.date()
    m = _DATE.search(text)
    if m:
        mon = [x[:3] for x in MONTHS].index(m.group(1).lower()[:3]) + 1
        for y in (base.year, base.year + 1):
            try:
                d = datetime.date(y, mon, int(m.group(2)))
            except ValueError:
                return None, ""
            if (d - base).days >= -1:
                return d, m.group(0)
        return None, ""
    m = _SLASH.search(text)
    if m and not re.search(r"24/7|50/50|1/2", text):
        for y in (base.year, base.year + 1):
            try:
                d = datetime.date(y, int(m.group(1)), int(m.group(2)))
            except ValueError:
                break
            if 0 <= (d - base).days <= 120:
                return d, m.group(0)
    m = _REL.search(text)
    if m:
        w = m.group(1).lower()
        return base + datetime.timedelta(days=1 if w.startswith(("tom", "tm")) else 0), m.group(0)
    m = _DAY.search(text)
    if m and (m.group(2) or m.group(1).lower() not in ("sat", "sun", "wed", "mon") or m.group(1)[:1].isupper()):
        n = [d[:3] for d in DAYS].index(m.group(1).lower()[:3])
        ahead = (n - base.weekday()) % 7
        if re.search(r"\bnext " + re.escape(m.group(0)), text, re.I):
            ahead += 7
        return base + datetime.timedelta(days=ahead), m.group(0)
    return None, ""


def find_plans(chat, now=None):
    """Days and times the two of you talked about. A plan counts as agreed only when the other side said yes to it."""
    now = now or rd.local_now()
    out = []
    ms = [m for m in chat["messages"] if m["who"] in ("HER", "ME")]
    for i, m in enumerate(ms):
        t = m["text"]
        if len(t) > 600:
            continue
        sent = rd.when(m.get("ts") or "")
        day, words = day_in(t, sent)
        tm = _TIME.search(t)
        if not words or not (tm or (_ACT.search(t) and _ASKS.search(t))):
            continue
        if _PAST.search(t) and not re.search(r"\b(want|would|let'?s|free|how about|can you|are you|we could|see you)\b", t, re.I):
            continue
        h = _hour(tm, t) if tm else None
        state, after = "asked", [x for x in ms[i + 1:i + 7] if x["who"] != m["who"]][:2]
        for x in after:
            if _NO.search(x["text"]):
                state = "off"
                break
            if _YES.search(x["text"]):
                state = "agreed"
                break
        at = datetime.datetime.combine(day, datetime.time(h[0], h[1])) if day and h else None
        past = (at or (datetime.datetime.combine(day, datetime.time(23, 59)) if day else None))
        key = (day, h[:2] if h else None)
        twin = next((p for p in out if p["_k"][0] == key[0] and (p["_k"][1] == key[1] or not key[1] or not p["_k"][1])), None)
        if twin and day:
            if h and not twin["_k"][1]:
                twin.update(time="%02d:%02d" % h[:2], sure=h[2], _k=key, text=t, who=m["who"])
            if state != "asked" or twin["state"] == "asked":
                twin["state"] = state if state != "asked" else twin["state"]
            continue
        out.append({"who": m["who"], "text": t, "words": words, "day": day.isoformat() if day else "", "time": "%02d:%02d" % h[:2] if h else "", "sure": bool(h and h[2]),
                    "state": state, "past": bool(past and past < now), "sent": m.get("ts") or "", "_k": key})
    for p in out:
        p.pop("_k")
    return out


_SOFT = re.compile(r"her number|^You have written")                              # blocks that hold a reply back but are no reason to drop her


def stage(chat, st, plans, now=None):
    """Where a chat stands, from its own words: new, talking, number, plan, quiet, stop or closed."""
    now = now or rd.local_now()
    if chat.get("status") == "closed":
        return "closed"
    b = st["block"]
    if b and not _SOFT.search(b):
        return "stop"
    if any(p["state"] != "off" and not p["past"] and p["day"] for p in plans):
        return "plan"
    if st["numbers"]:
        return "number"
    if not any(m["who"] == "HER" for m in chat["messages"]):
        return "new"
    if st["hours"] is not None and st["hours"] > 24 * 14:
        return "quiet"
    return "talking"


def next_step(chat, st, plans, now=None):
    """One plain next step for a chat and how pressing it is (0 to 100)."""
    now = now or rd.local_now()
    b, hrs = st["block"], st["hours"]
    soon = [p for p in plans if p["day"] and not p["past"] and p["state"] != "off"]
    if b and not _SOFT.search(b):
        return {"do": "Leave it", "why": b, "rank": 0}
    if b.startswith("You have written"):
        return {"do": "Let it rest", "why": b, "rank": 3}
    if st["numbers"]:
        return {"do": "Save her number", "why": "She sent it. Text there, not in the app.", "rank": 92}
    if soon and soon[0]["state"] == "asked" and soon[0]["who"] == "HER":
        return {"do": "Answer about %s" % soon[0]["words"], "why": "She named a day. It goes stale.", "rank": 96}
    if st["last"] == "HER":
        rank = min(90, 35 + (0 if hrs is None else int(min(hrs, 96) / 96.0 * 40)) + (15 if st["asked"] else 0))
        if hrs is not None and hrs > 24 * 21:
            return {"do": "Answer, and say it has been a while", "why": "She wrote %s ago." % rd.ago(hrs), "rank": 30}
        return {"do": "Answer her question" if st["asked"] else "Answer her", "why": st["asked"][-1] if st["asked"] else "She spoke last, %s ago." % rd.ago(hrs) if hrs is not None else "She spoke last.", "rank": rank}
    if st["last"] == "ME":
        if hrs is None or hrs < 24 * 4:
            return {"do": "Wait", "why": "You spoke last.", "rank": 5}
        return {"do": "One fresh line, once", "why": "Quiet for %s. Bring something new, not \"still there?\"" % rd.ago(hrs), "rank": 20}
    return {"do": "Say who sent the last line", "why": "The screenshot did not show it.", "rank": 25}


def _median(xs):
    xs = sorted(xs)
    n = len(xs)
    return None if not n else xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def stats(chats, now=None, weeks=12):
    """Totals over every chat. Only lines with a time count toward anything about time."""
    now = now or rd.local_now()
    monday = (now - datetime.timedelta(days=now.weekday())).date()
    wk = [{"start": (monday - datetime.timedelta(days=7 * i)).isoformat(), "her": 0, "me": 0} for i in range(weeks - 1, -1, -1)]
    heat = [[0] * 24 for _ in range(7)]
    mine, hers, my_len, my_q, her_q, tot = [], [], [], 0, 0, {"her": 0, "me": 0, "side_unknown": 0}
    apps = {}
    for c in chats:
        apps[c.get("app") or "Facebook Dating"] = apps.get(c.get("app") or "Facebook Dating", 0) + 1
        prev = None
        for m in c["messages"]:
            w = m["who"]
            if w == "?":
                tot["side_unknown"] += 1
                prev = None
                continue
            tot["her" if w == "HER" else "me"] += 1
            q = "?" in m["text"]
            if w == "ME":
                my_len.append(len(m["text"].split()))
                my_q += q
            else:
                her_q += q
            t = rd.when(m.get("ts") or "")
            if t is None:
                prev = None
                continue
            back = (monday - (t - datetime.timedelta(days=t.weekday())).date()).days // 7
            if 0 <= back < weeks:
                wk[weeks - 1 - back]["her" if w == "HER" else "me"] += 1
            if w == "HER" and len(m.get("ts") or "") > 10:
                heat[t.weekday()][t.hour] += 1
            if prev and prev[0] != w:
                gap = (t - prev[1]).total_seconds() / 3600.0
                if 0 <= gap <= 24 * 60:
                    (mine if w == "ME" else hers).append(gap)
            if not prev or prev[0] != w:
                prev = (w, t)
    best = max(((heat[d][h], -d, -h) for d in range(7) for h in range(24)), default=(0, 0, 0))
    return {"totals": dict(tot, chats=len(chats)), "weeks": wk, "heat": heat, "busiest": {"day": DAYS[-best[1]].title(), "hour": -best[2], "count": best[0]} if best[0] else None,
            "my_reply_hours": _median(mine), "her_reply_hours": _median(hers), "my_replies": len(mine), "her_replies": len(hers),
            "my_words": _median(my_len), "my_questions": round(100.0 * my_q / tot["me"]) if tot["me"] else None, "her_questions": round(100.0 * her_q / tot["her"]) if tot["her"] else None,
            "apps": sorted(([k, v] for k, v in apps.items()), key=lambda x: (-x[1], x[0]))}


_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]")


def tone(draft, limit=0):
    """A draft measured line by line: what is good, what to change. No made-up score, only things you can see in the text."""
    d = (draft or "").strip()
    words = re.findall(r"[A-Za-z0-9'\u2019]+", d)
    q = len(re.findall(r"\?+", d))
    me = len(re.findall(r"\b(I|I'm|I've|I'd|I'll|me|my|mine)\b", d.replace("\u2019", "'")))
    you = len(re.findall(r"\b(you|your|you're|yours|you've|you'd)\b", d.replace("\u2019", "'"), re.I))
    long_ = max([len(re.findall(r"\S+", s)) for s in re.split(r"[.!?\n]+", d)] or [0])
    rows = [
        ("Length", len(words) <= 45, "%d words" % len(words), "Cut it to about 45 words. Long ones get put off."),
        ("One question", q == 1, "%d question%s" % (q, "" if q == 1 else "s"), "Ask one thing she can answer in a few words." if q == 0 else "Keep the best question, drop the rest."),
        ("About her", you >= me or me <= 1, "you %d, I %d" % (you, me), "More about her than about you."),
        ("Easy to read", long_ <= 20, "longest sentence %d words" % long_, "Split the longest sentence."),
        ("Calm", d.count("!") <= 1 and not re.search(r"\b[A-Z]{4,}\b", d), "%d exclamation mark%s" % (d.count("!"), "" if d.count("!") == 1 else "s"), "One exclamation mark at most, and no capitals."),
        ("No emoji", not _EMOJI.search(d), "%d emoji" % len(_EMOJI.findall(d)), "You write without them."),
    ]
    if limit:
        rows.append(("Fits %d characters" % limit, len(d) <= limit, "%d characters" % len(d), "Over by %d." % max(0, len(d) - limit)))
    return {"characters": len(d), "words": len(words), "seconds": int(math.ceil(len(words) / 3.3)), "rows": [{"name": n, "ok": bool(ok and d), "is": was, "fix": "" if ok else fix} for n, ok, was, fix in rows]}


# each line stands alone, asks one thing and stays under 50 characters, which is what a Facebook Dating intro takes
OPENERS = (
    ("dog dogs puppy pup lab retriever hound beagle", "Your dog", ("Who trained who, you or the dog?", "Does the dog get a vote on who you date?", "What does your dog get away with?", "Is the dog named after anybody?")),
    ("cat cats kitten", "Your cat", ("Does the cat know it is not the landlord?", "How long before the cat approves of me?", "What did the cat break last?")),
    ("fish fishing bass redfish speckled trout catfish", "Fishing", ("Did you catch that or just hold it?", "Bait your own hook or make somebody do it?", "Best fish you ever lied about?", "Where do you fish that you won't tell me?")),
    ("crawfish boil boils", "Crawfish", ("How many pounds before you slow down?", "Do you peel for other people or no?", "Corn in the pot or is that wrong?", "Who taught you to season a boil?")),
    ("cook cooking gumbo kitchen bake baking recipe food roux", "Cooking", ("What do you cook when nobody is looking?", "Potato salad in the gumbo or beside it?", "What dish are you banned from making?", "How dark do you take a roux?")),
    ("lsu tigers football tailgate saints game", "Football", ("Do you watch the game or yell at it?", "Best tailgate food, and don't say chips?", "Who in your family takes losses worst?")),
    ("music band concert dance dancing zydeco blues country singing", "Music", ("Last song you turned up too loud?", "Do you dance or point at people who do?", "Best live show you ever stood in rain for?")),
    ("beach gulf ocean sand vacation", "The beach", ("Read at the beach or fall asleep trying?", "Which beach is that, and is it a secret?", "Who carried all the chairs?")),
    ("travel traveling trip trips airport passport mountains", "Travel", ("What did you pack and never use?", "Window seat or aisle, and why?", "Which trip would you do over tomorrow?")),
    ("garden gardening plants flowers tomatoes", "The garden", ("What have you kept alive the longest?", "Tomatoes or flowers, if you only get one?", "Do your plants get talked to?")),
    ("boat kayak lake river water camp", "The water", ("Is that your boat or a friend's boat?", "Who backs the trailer down the ramp?", "Lake or river, if you had to pick?")),
    ("truck jeep car motorcycle bike ride", "The ride", ("Who picks the music when you drive?", "Longest drive you did for no good reason?", "Does it have a name?")),
    ("book books read reading library", "Books", ("What book did you quit without shame?", "Last book that kept you up too late?", "Paper book or the phone?")),
    ("hike hiking outdoors camping woods trail", "Outdoors", ("Tent or a cabin with a real door?", "Best snack to carry on a trail?", "How lost have you been, honestly?")),
    ("gym workout run running yoga fitness", "Working out", ("Morning person or just stubborn?", "What do you listen to for the last mile?")),
    ("coffee tea", "Coffee", ("How do you take your coffee, and judge mine?", "Cup number one or number four right now?")),
    ("work nurse teacher job retired business", "Work", ("What do people get wrong about your job?", "Best part of a day off?")),
    ("grandkids grandma kids mom family", "Family", ("Who in your family tells the best stories?", "Which one of them runs the house?")),
    ("church faith god", "Church", ("Best cook at your church, no names?", "Front pew or back by the door?")),
    ("mardi gras parade king cake", "Mardi Gras", ("Best throw you ever caught?", "Did you ever get the baby, and did you hide it?", "Parade spot you would fight for?")),
    ("horse horses farm ranch cows chickens", "The farm", ("Which animal runs that place?", "Who gets up first, you or the rooster?")),
    ("porch swing sunset evening", "The porch", ("What does that porch look out on?", "What is in the glass on the porch?")),
)
PLAIN = ("What was the best part of your day?", "Sweet or salty, and be honest?", "What is the last thing that made you laugh?", "Early bird or somebody to leave alone till ten?", "What should I know about the third photo?",
         "What are you good at that nobody asks about?", "Best meal within ten miles of you?")


def opener(cue="", used=(), limit=50, many=5):
    """Openers for what is on her profile, never one you already used. The same cue gives the same list until you use some of them."""
    low = " " + re.sub(r"[^a-z]+", " ", (cue or "").lower()) + " "
    got = []
    for keys, label, lines in OPENERS:
        hits = [k for k in keys.split() if " %s " % k in low]
        if hits:
            got += [(-len(hits), i, label, t) for i, t in enumerate(lines)]
    got.sort(key=lambda x: (x[1], x[0]))
    rows = [(lab, t) for _, _, lab, t in got] + [("Works for anybody", t) for t in PLAIN]
    old = [rd.norm(u) for u in used if u]
    out = []
    for lab, t in rows:
        if len(t) > (limit or 999) or any(rd.alike(rd.norm(t), o) >= 0.86 for o in old) or t in [x["text"] for x in out]:
            continue
        out.append({"label": lab, "text": t})
    return out[:many]


def search(chats, words, most=60):
    """Every line that holds all the words, newest first."""
    want = [w for w in re.findall(r"[^\s]+", (words or "").lower()) if w]
    out = []
    for c in chats:
        for m in c["messages"]:
            if want and all(w in m["text"].lower() for w in want):
                out.append({"name": c["name"], "id": c.get("id"), "who": m["who"], "text": m["text"], "ts": m.get("ts") or ""})
    out.sort(key=lambda x: x["ts"], reverse=True)
    return out[:most]


def _ics_text(t):
    return re.sub(r"\r?\n", "\\\\n", (t or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,"))


def _fold(line):
    raw, out = line.encode("utf-8", "replace"), []
    while len(raw) > 73:
        cut = 73
        while raw[cut] & 0xC0 == 0x80:
            cut -= 1
        out.append(raw[:cut].decode("utf-8"))
        raw = b" " + raw[cut:]
    return "\r\n".join(out + [raw.decode("utf-8")])


def ics(title, start, minutes=60, notes="", where="", alarm=60, stamp=None):
    """One calendar event as text, in the phone's own time zone. Tap the file and iPhone offers to add it."""
    s = rd.when(start) if not isinstance(start, datetime.datetime) else start
    if s is None:
        return ""
    e = s + datetime.timedelta(minutes=min(max(5, int(minutes)), 527040))
    f = "%Y%m%dT%H%M%S"
    uid = "%s-%s@replydesk" % (s.strftime(f), re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "event")
    rows = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Reply Desk//EN", "BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:" + (stamp or datetime.datetime.now(datetime.timezone.utc)).strftime(f) + "Z", "DTSTART:" + s.strftime(f), "DTEND:" + e.strftime(f), "SUMMARY:" + _ics_text(title)]
    if where:
        rows.append("LOCATION:" + _ics_text(where))
    if notes:
        rows.append("DESCRIPTION:" + _ics_text(notes))
    if alarm is not None and alarm >= 0:
        rows += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + _ics_text(title), "TRIGGER:-PT%dM" % int(alarm), "END:VALARM"]
    return "\r\n".join(_fold(r) for r in rows + ["END:VEVENT", "END:VCALENDAR"]) + "\r\n"


def board(chats, now=None):
    """Every chat with its stage, its plans and its next step, the most pressing first."""
    now = now or rd.local_now()
    out = []
    for c in chats:
        s = rd.state(c, now)
        p = find_plans(c, now)
        out.append({"id": c.get("id"), "name": c["name"], "stage": stage(c, s, p, now), "plans": p, "next": next_step(c, s, p, now), "last": s["last"], "hours": s["hours"], "ago": rd.ago(s["hours"])})
    out.sort(key=lambda r: (-r["next"]["rank"], r["name"].lower()))
    return out


def clock(hhmm):
    h, m = int(hhmm[:2]), hhmm[3:5]
    return "%d%s %s" % (h % 12 or 12, "" if m == "00" else ":" + m, "AM" if h < 12 else "PM")


def nice_day(iso, now):
    d = datetime.date(int(iso[:4]), int(iso[5:7]), int(iso[8:10]))
    n = (d - now.date()).days
    return "today" if n == 0 else "tomorrow" if n == 1 else "%s, %s %d" % (DAYS[d.weekday()].title(), MONTHS[d.month - 1][:3].title(), d.day)


def hours_words(h):
    return "not enough yet" if h is None else "%d minutes" % round(h * 60) if h < 1 else "%.0f hour%s" % (h, "" if round(h) == 1 else "s") if h < 36 else "%.1f days" % (h / 24.0)


def report_stats(s):
    t = s["totals"]
    rows = ["%d chats | she wrote %d lines, you wrote %d" % (t["chats"], t["her"], t["me"]), "You answer in about %s (half are faster). She answers in about %s." % (hours_words(s["my_reply_hours"]), hours_words(s["her_reply_hours"]))]
    if s["busiest"]:
        rows.append("They write most on %s around %s." % (s["busiest"]["day"], clock("%02d:00" % s["busiest"]["hour"])))
    if s["my_questions"] is not None:
        rows.append("%d%% of your lines ask something. Your usual line is %d words." % (s["my_questions"], round(s["my_words"] or 0)))
    top = max([w["her"] + w["me"] for w in s["weeks"]] or [0])
    if top:
        rows.append("")
        for w in s["weeks"]:
            n = w["her"] + w["me"]
            rows.append("%s  %-30s %d" % (w["start"][5:], "#" * int(round(30.0 * n / top)), n))
    return "\n".join(rows)


def selftest():
    now = datetime.datetime(2026, 11, 12, 12, 0)                                # a Thursday
    C = lambda name, *ms, **k: dict({"name": name, "messages": [rd._msg(*m) for m in ms], "numbers": [], "flags": [], "files": [], "same_name": False}, **k)
    a = C("Ann", ("ME", "Coffee Saturday at 10?", "2026-11-11T18:00"), ("HER", "Yes, that works", "2026-11-11T19:00"))
    b = C("Bea", ("HER", "Are you free Friday around 7?", "2026-11-12T08:00"))
    c = C("Cat", ("ME", "Is that your boat?", "2026-11-01T09:00"))
    d = C("Dee", ("HER", "I went to the show last Friday", "2026-11-12T08:00"))
    pa, pb = find_plans(a, now), find_plans(b, now)
    s = stats([a, b, c, d], now)
    tests = [
        ("agreed plan", len(pa) == 1 and pa[0]["day"] == "2026-11-14" and pa[0]["time"] == "10:00" and pa[0]["state"] == "agreed"),
        ("asked plan", len(pb) == 1 and pb[0]["day"] == "2026-11-13" and pb[0]["time"] == "19:00" and pb[0]["state"] == "asked"),
        ("a story is not a plan", find_plans(d, now) == []),
        ("the named day goes first", board([a, b, c, d], now)[0]["name"] == "Bea"),
        ("stages", {r["name"]: r["stage"] for r in board([a, b, c], now)} == {"Ann": "plan", "Bea": "plan", "Cat": "new"}),
        ("counts", s["totals"]["her"] == 3 and s["totals"]["me"] == 2 and s["her_reply_hours"] == 1.0),
        ("openers fit", all(len(t) <= 50 and t.endswith("?") for _, _, ls in OPENERS for t in ls) and all(len(t) <= 50 for t in PLAIN)),
        ("used openers skipped", opener("two dogs")[0]["text"] not in [x["text"] for x in opener("two dogs", used=[opener("two dogs")[0]["text"]])]),
        ("calendar text", "DTSTART:20261114T100000" in ics("Coffee", "2026-11-14T10:00") and "TRIGGER:-PT60M" in ics("Coffee", "2026-11-14T10:00")),
        ("tone", [r["ok"] for r in tone("Is that your boat or a friend's?", 50)["rows"]] == [True] * 7),
    ]
    bad = [n for n, ok in tests if not ok]
    print("insight %s self-test: %d passed, %d failed%s" % (VERSION, len(tests) - len(bad), len(bad), ": " + "; ".join(bad) if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(selftest())
