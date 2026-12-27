#!/usr/bin/env python3
"""desk: one command for the whole set. In a-Shell:

    desk                       what is installed and what you can type
    desk photos                read your screenshots, then say who is waiting on you
    desk shots FOLDER          the same, for a folder of screenshots
    pbpaste | desk clean       tidy the text you copied from a screenshot
    desk numbers EXPORT.zip    phone numbers in a Facebook export (also writes contact cards and a list)
    pbpaste | desk numbers     phone numbers in the text you copied
    desk facebook EXPORT.zip   read a Facebook download, then say who is waiting
    desk next                  the one chat to answer first, and why
    desk board                 every chat: where it stands and the next step
    desk plans                 days and times you two talked about
    desk stats                 who writes when, how fast each side answers
    desk find WORDS            every line that holds those words
    desk waiting RESULT.json   who is waiting, from a saved result
    desk check DRAFTS.txt      look over a Drafts file before you paste from it
    pbpaste | desk tone        measure one draft: length, questions, who it is about
    desk opener two dogs       first lines for what is on her profile, 50 characters or less
    desk remind "Answer Ann" 2026-12-28 18:30     a calendar reminder to tap and add
    desk card NAME APP NUMBER  make a contact card for a number she sent (add --scam to name it DO NOT REPLY)
    desk own 225-555-0100      remember your own number, so it is never listed as hers
    desk test                  run every built-in check
    desk update                get the newest version, checked before it goes in
    desk all                   install or update every public tool in one go
    desk undo                  go back to the copy before the last install
    desk remove                take this set off the phone

Reads and prints. It never sends, posts or opens a chat.
"""
import io
import json
import os
import re
import shutil
import sys

VERSION = "1.2.0"
BASE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.dirname(BASE)
OUT = os.path.join(BASE, "out")
CFG = os.path.join(BASE, "desk.json")
PLUS = os.path.join(DOCS, "ocrplus", "ocr_plus.py")
PARTS = ("ocrfix.py", "fbphones.py", "replydesk.py", "insight.py", "desk.py")
SITE = (os.environ.get("DESK_BASE") or "https://raw.githubusercontent.com/ryanhebert0511/h/main/desk").rstrip("/")


def load():
    try:
        with io.open(CFG, encoding="utf-8") as f:
            c = json.load(f)
        return c if isinstance(c, dict) else {}
    except (IOError, OSError, ValueError):
        return {}


def save(c):
    with io.open(CFG + ".new", "w", encoding="utf-8") as f:
        f.write(json.dumps(c, indent=1))
    os.replace(CFG + ".new", CFG)


def call(name, args):
    """Run one of the tools inside this Python: a-Shell cannot always start a second one."""
    import importlib
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    try:
        return importlib.import_module(name).main(list(args)) or 0
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 0 if e.code is None else 1


def call_plus(args):
    import runpy
    if not os.path.isfile(PLUS):
        print("OCR Plus is not on this phone yet. Install the set again and it comes along.")
        return 2
    was = sys.argv
    sys.argv = [PLUS] + list(args)
    try:
        runpy.run_path(PLUS, run_name="__main__")
        return 0
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 0 if e.code is None else 1
    finally:
        sys.argv = was


def own_args():
    n = load().get("own")
    return ["--own", n] if isinstance(n, str) and n else []


def mark_scam_cards(rep, vcf):
    """OCR Plus writes a card for every number it reads. A number from a chat with scam signs gets DO NOT REPLY in its name, as the rules say."""
    if not (os.path.isfile(rep) and os.path.isfile(vcf)):
        return []
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    try:
        import replydesk as rd
        with io.open(rep, encoding="utf-8") as f:
            data = rd.load(json.load(f))
        with io.open(vcf, encoding="utf-8", newline="") as f:
            text = f.read()
    except (IOError, OSError, ValueError, ImportError):
        return []
    bad = set()
    for chat in data["chats"]:
        st = rd.state(chat)
        if st["block"].startswith(("Scam signs", "She says she is under 18")):
            bad.update(re.sub(r"\D", "", n)[-10:] for n in st["numbers"])
    bad.discard("")
    if not bad:
        return []
    done, out = [], []
    for part in re.split(r"(?<=END:VCARD)(?:\r?\n)?", text):
        tel = [re.sub(r"\D", "", m)[-10:] for m in re.findall(r"(?mi)^TEL[^:\r\n]*:([^\r\n]+)", part)]
        if part.strip() and any(t in bad for t in tel) and "DO NOT REPLY" not in part:
            part = re.sub(r"(?mi)^(FN:[^\r\n]*)", lambda m: m.group(1) + " DO NOT REPLY", part, count=1)
            part = re.sub(r"(?mi)^(N:;?[^;\r\n]*)", lambda m: m.group(1) + " DO NOT REPLY", part, count=1)
            fn = re.search(r"(?mi)^FN:([^\r\n]*)", part)
            done.append(fn.group(1) if fn else "a card")
        out.append(part)
    if done:
        nl = "\r\n" if "\r\n" in text else "\n"
        new = nl.join(p.strip("\r\n") for p in out if p.strip()) + nl
        with io.open(vcf + ".new", "w", encoding="utf-8", newline="") as f:
            f.write(new)
        os.replace(vcf + ".new", vcf)
    return done


def read_shots(where, more):
    os.makedirs(OUT, exist_ok=True)
    rep = os.path.join(OUT, "report.json")
    if os.path.exists(rep):
        os.replace(rep, os.path.join(OUT, "report_old.json"))
    mine = load().get("own")
    rc = call_plus(where + ["-o", OUT, "--format", "json"] + (["--my-number", mine] if isinstance(mine, str) and mine else []) + list(more))
    if not os.path.isfile(rep):
        print("No new screenshots were read." if rc == 0 else "Nothing could be read. The lines above say why.")
        return rc or 0
    marked = mark_scam_cards(rep, os.path.join(OUT, "new_contacts.vcf"))
    if marked:
        print("Contact cards renamed, scam signs in the chat: " + "; ".join(marked))
    print("")
    return call("replydesk", [rep] + own_args())


def numbers(args):
    if args and not args[0].startswith("-"):
        stem = os.path.join(OUT, re.sub(r"[^\w.-]+", "_", os.path.splitext(os.path.basename(args[0].rstrip("/")))[0])[:60])
        os.makedirs(OUT, exist_ok=True)
        have = " ".join(args)
        more = ([] if "--vcf" in have else ["--vcf", stem + "_contacts.vcf"]) + ([] if "--csv" in have else ["--csv", stem + "_numbers.csv"])
        rc = call("fbphones", list(args) + more + own_args())
        for p in (stem + "_contacts.vcf", stem + "_numbers.csv"):
            if os.path.isfile(p):
                print("Saved: Files > a-Shell > %s" % os.path.relpath(p, DOCS))
        return rc
    text = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read(4000000)
    if not text.strip():
        print("Copy some text first, then:  pbpaste | desk numbers      or give the export:  desk numbers EXPORT.zip")
        return 2
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    import fbphones as fp
    mine = re.sub(r"\D", "", str(load().get("own") or ""))[-10:]
    got = []
    for f in fp.find_phones(text, ocr=True):
        n = fp.pretty(f["digits"])
        if n not in got and not (mine and f["digits"][-10:] == mine):
            got.append(n)
    print("\n".join(got) if got else "No phone number in that text.")
    return 0


def saved():
    """The chats from the last read, or None after saying what to do."""
    rep = os.path.join(OUT, "report.json")
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    import replydesk as rd
    try:
        with io.open(rep, encoding="utf-8") as f:
            return rd.load(json.load(f))["chats"]
    except (IOError, OSError):
        print("Nothing saved yet. Run  desk photos  first.")
    except ValueError:
        print("The saved result is damaged. Run  desk photos  again.")
    return None


def look(what, rest):
    """next, board, plans, stats, find: all read the last saved result."""
    chats = saved()
    if chats is None:
        return 2
    import insight as ins
    import replydesk as rd
    now = rd.local_now()
    if what == "find":
        if not rest:
            print("Give the words:  desk find crawfish boil")
            return 2
        got = ins.search(chats, " ".join(rest))
        for m in got:
            print("%s | %s | %s\n  %s" % (m["name"] or "no name", {"HER": "she", "ME": "you"}.get(m["who"], "side unknown"), m["ts"].replace("T", " ") or "no time", m["text"]))
        print("%d line%s." % (len(got), "" if len(got) == 1 else "s") if got else "No line holds all of those words.")
        return 0
    if what == "stats":
        print(ins.report_stats(ins.stats(chats, now)))
        return 0
    rows = ins.board(chats, now)
    if what == "plans":
        got = sorted(((p["day"] or "9999", p["time"] or "99", r["name"], p) for r in rows for p in r["plans"] if not p["past"] and p["state"] != "off"), key=lambda x: x[:3])
        for _, _, name, p in got:
            print("%s%s | %s | %s\n  %s: %s" % (ins.nice_day(p["day"], now) if p["day"] else p["words"], " at " + ins.clock(p["time"]) if p["time"] else "", name or "no name", {"agreed": "agreed", "asked": "asked, no yes yet"}[p["state"]], "She" if p["who"] == "HER" else "You", p["text"]))
        if not got:
            print("No day or time ahead was found in the saved chats.")
        return 0
    if what == "next":
        rows = [r for r in rows if r["next"]["rank"] >= 20][:1]
        if not rows:
            print("Nobody needs you right now.")
            return 0
    for r in rows:
        print("%s | %s | %s\n  %s" % (r["name"] or "no name", r["stage"], r["next"]["do"], r["next"]["why"]))
    return 0


def tone(rest):
    text = " ".join(rest)
    if not text:
        text = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read(20000)
    if not text.strip():
        print("Copy your draft first, then:  pbpaste | desk tone")
        return 2
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    import insight as ins
    t = ins.tone(text)
    for r in t["rows"]:
        print("%s  %s: %s%s" % ("ok  " if r["ok"] else "look", r["name"], r["is"], "" if r["ok"] else ". " + r["fix"]))
    return 0


def opener(rest):
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    import insight as ins
    used = []
    if os.path.isfile(os.path.join(OUT, "report.json")):
        used = [m["text"] for c in saved() or [] for m in c["messages"] if m["who"] == "ME"]
    for x in ins.opener(" ".join(rest), used=used):
        print("%-20s %s" % (x["label"], x["text"]))
    return 0


def remind(rest):
    how = 'Give the words, the day and the time:  desk remind "Answer Ann" 2026-12-28 18:30'
    m = re.match(r"(.*?)\s+(\d{4}-\d\d-\d\d)[ T](\d{1,2}):(\d\d)$", " ".join(rest).strip())
    if not m or not m.group(1).strip():
        print(how)
        return 2
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    import insight as ins
    title = m.group(1).strip()
    text = ins.ics(title, "%sT%02d:%s" % (m.group(2), int(m.group(3)), m.group(4)), 15, alarm=0)
    if not text:
        print("That day or time does not exist.\n" + how)
        return 2
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, (re.sub(r"[^\w.-]+", "_", title)[:50] or "reminder") + ".ics")
    with io.open(path, "w", encoding="utf-8", errors="replace", newline="") as f:
        f.write(text)
    print("Saved: Files > a-Shell > %s\nIn Files, tap it, then Add to Calendar." % os.path.relpath(path, DOCS))
    return 0


def fetch(url, most=8 << 20):
    """One file from the public address, whole. Python's own way first, then curl, which a-Shell always has."""
    import ssl
    import subprocess
    import urllib.request
    why = ""
    for certs in (None, "certifi"):
        try:
            ctx = ssl.create_default_context()
            if certs:
                import certifi
                ctx = ssl.create_default_context(cafile=certifi.where())
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "desk/" + VERSION, "Cache-Control": "no-cache"}), timeout=60, context=ctx if url.startswith("https") else None) as f:
                data = f.read(most + 1)
            if data and len(data) <= most:
                return data
            why = "it came empty or far too big"
        except Exception as e:
            why = " ".join(str(getattr(e, "reason", None) or e).split())[:90] or type(e).__name__
    tmp = os.path.join(BASE, "fetch.tmp")
    try:
        if subprocess.call(["curl", "-fsSL", "--connect-timeout", "20", "--max-time", "300", "-o", tmp, url]) == 0 and os.path.isfile(tmp):
            with open(tmp, "rb") as f:
                data = f.read()
            if data:
                return data
    except (OSError, ValueError):
        pass
    finally:
        if os.path.isfile(tmp):
            os.remove(tmp)
    raise IOError(why)


def from_site(name, args=()):
    """Get one published file, check it against its published fingerprint, then run it."""
    import hashlib
    import runpy
    try:
        listed = json.loads(fetch(SITE + "/version.json").decode("utf-8"))
        want = listed["files"][name]
        data = fetch(SITE + "/" + name)
    except (IOError, OSError, ValueError, KeyError, TypeError) as e:
        print("Could not get it: %s. Check the connection and try again. Nothing was changed." % (str(e) or type(e).__name__))
        return 1
    if hashlib.sha256(data).hexdigest() != want:
        print("The download does not match its fingerprint. Nothing was changed. If it was just updated, try again in ten minutes.")
        return 1
    print("Newest: %s. On this phone: %s." % (listed.get("version", "?"), VERSION))
    path = os.path.join(BASE, "get.py")
    with open(path, "wb") as f:
        f.write(data)
    was = sys.argv
    sys.argv = [path] + list(args)
    try:
        runpy.run_path(path, run_name="__main__")
        return 0
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 0 if e.code is None else 1
    finally:
        sys.argv = was
        if os.path.isfile(path):
            os.remove(path)


APPS = (("facebook dating", "Facebook Dating"), ("fb dating", "Facebook Dating"), ("dating", "Facebook Dating"), ("messenger", "Messenger"), ("imessage", "iMessage"),
        ("messages", "iMessage"), ("text", "iMessage"), ("sms", "iMessage"), ("whatsapp", "WhatsApp"), ("instagram", "Instagram"), ("telegram", "Telegram"),
        ("tinder", "Tinder"), ("bumble", "Bumble"), ("hinge", "Hinge"), ("match", "Match"))


def _vtext(t):
    return t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", " ")


def card(args):
    """A contact card named "her name + the app", for a number she sent. Never made for your own number."""
    scam = any(a in ("--scam", "--donotreply", "--do-not-reply") for a in args)
    words = [a for a in args if not a.startswith("--")]
    how = "desk card \"Kristen Lea\" Messenger 225-555-0142      add --scam to name it DO NOT REPLY"
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    import fbphones as fp
    i = len(words)
    while i > 0 and re.fullmatch(r"[\d+().\- ]+", words[i - 1]) and re.search(r"\d", words[i - 1]):
        i -= 1
    raw = " ".join(words[i:])
    digits = re.sub(r"\D", "", raw)
    words = words[:i]
    if not words or not digits:
        print("Give her name, the app and the number:\n  " + how)
        return 2
    intl = raw.strip().startswith("+") and not (len(digits) == 11 and digits.startswith("1"))
    if not intl:
        digits = digits[-10:] if len(digits) == 11 and digits.startswith("1") else digits
        if len(digits) != 10 or digits[0] in "01" or digits[3] in "01":
            print("\"%s\" is not a full phone number. Ten digits, or + and the country code for a number abroad.\n  %s" % (raw, how))
            return 2
    elif not 8 <= len(digits) <= 15:
        print("\"%s\" is not a full phone number.\n  %s" % (raw, how))
        return 2
    mine = re.sub(r"\D", "", str(load().get("own") or ""))[-10:]
    if mine and digits[-10:] == mine:
        print("That is your own number. No card was made.")
        return 2
    name, app = " ".join(" ".join(words).split()), ""
    for key, label in APPS:
        m = re.search(r"(?:^|\s)%s$" % key, name, re.I | re.A)
        if m:
            name, app = name[:m.start()].strip(), label
            break
    if not name:
        print("Give her name too:\n  " + how)
        return 2
    full = " ".join(x for x in (name, app, "DO NOT REPLY" if scam else "") if x)
    tel = "+" + digits if intl else "+1" + digits
    shown = tel if intl else fp.pretty(digits)
    text = "BEGIN:VCARD\r\nVERSION:3.0\r\nN:;%s;;;\r\nFN:%s\r\nTEL;TYPE=CELL:%s\r\nNOTE:%s\r\nEND:VCARD\r\n" % (
        _vtext(full), _vtext(full), tel, _vtext("Made by desk card. App: %s.%s" % (app or "unknown", " Scam signs: do not reply, text or call." if scam else "")))
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, re.sub(r"[^\w.-]+", "_", full)[:80] + ".vcf")
    with io.open(path + ".new", "w", encoding="utf-8", errors="replace", newline="") as f:
        f.write(text)
    os.replace(path + ".new", path)
    print("Card: %s | %s%s" % (full, shown, "" if app else " | app unknown, so the name stands alone"))
    print("Saved: Files > a-Shell > %s\nIn Files, tap it, then Create New Contact." % os.path.relpath(path, DOCS))
    return 0


def versions():
    """ocrfix 2.3.0, fbphones 2.2.6 ... read from the files, without running them."""
    out = []
    for name, path in [(p[:-3], os.path.join(BASE, p)) for p in PARTS if p != "desk.py"] + [("OCR Plus", PLUS)]:
        try:
            with io.open(path, encoding="utf-8", errors="replace") as f:
                m = re.search(r'^VERSION\s*=\s*"([\d.]+)"', f.read(20000), re.M)
        except (IOError, OSError):
            m = None
            if name != "OCR Plus":
                out.append(name + " (missing)")
            continue
        out.append("%s %s" % (name, m.group(1)) if m else name)
    return out


def test():
    bad = 0
    for n in ("fbphones", "ocrfix", "replydesk"):
        bad += 1 if call(n, ["--selftest"]) else 0
    import insight
    bad += 1 if insight.selftest() else 0
    if os.path.isfile(PLUS):
        bad += 1 if call_plus(["--selftest"]) else 0
    print("Everything passed." if not bad else "%d of the tools reported a problem. Copy the lines above and send them back." % bad)
    return 1 if bad else 0


def undo():
    old = os.path.join(BASE, "old")
    have = [p for p in PARTS if os.path.isfile(os.path.join(old, p))]
    if not have:
        print("There is no earlier copy to go back to.")
        return 1
    pairs = [(os.path.join(BASE, p), os.path.join(old, p)) for p in have]
    pairs = [(a, b) for a, b in pairs if os.path.isfile(a)] + [(b, a) for a, b in pairs if not os.path.isfile(a)]
    for a, b in pairs:                      # both written out first, then swapped, so no file is ever missing
        shutil.copyfile(a, b + ".new")
        if os.path.isfile(b):
            shutil.copyfile(b, a + ".new")
    for a, b in pairs:
        for p in (a, b):
            if os.path.isfile(p + ".new"):
                os.replace(p + ".new", p)
    print("Back to the earlier copy. Type  desk undo  again to switch back.")
    return 0


def remove(args):
    if "--yes" not in args:
        print("This takes off the tools and their saved lists in %s.\nTo go ahead:  desk remove --yes" % BASE)
        return 0
    if os.path.basename(BASE) != "replydesk":
        print("This copy is not in the usual folder, so nothing was removed.")
        return 1
    cmd = os.path.join(DOCS, "bin", "desk")
    if os.path.isfile(cmd):
        os.remove(cmd)
    shutil.rmtree(BASE)
    print("Removed. OCR Plus was left alone.")
    return 0


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    what = a[0].lower() if a else ""
    rest = a[1:]
    if what in ("", "help", "-h", "--help"):
        print("Reply Desk %s | installed: %s%s" % (VERSION, ", ".join(versions()), "" if os.path.isfile(PLUS) else " (OCR Plus is missing)"))
        print(__doc__.split("\n", 2)[2].rstrip())
        return 0
    if what in ("version", "--version"):
        print("desk " + VERSION + "\n" + "\n".join(versions()))
        return 0
    if what == "card":
        return card(rest)
    if what == "photos":
        return read_shots(["--photos"], rest)
    if what == "shots":
        if not rest:
            print("Give the folder:  desk shots FOLDER")
            return 2
        return read_shots([rest[0]], rest[1:])
    if what == "facebook":
        if not rest:
            print("Give the download:  desk facebook EXPORT.zip")
            return 2
        return read_shots([rest[0]], rest[1:])
    if what in ("next", "board", "plans", "stats", "find"):
        return look(what, rest)
    if what == "tone":
        return tone(rest)
    if what == "opener":
        return opener(rest)
    if what == "remind":
        return remind(rest)
    if what == "update":
        return from_site("install_desk.py", ["--to", DOCS])
    if what == "all":
        return from_site("all.py", ["--to", DOCS])
    if what == "clean":
        return call("ocrfix", rest + own_args())
    if what == "numbers":
        return numbers(rest)
    if what == "waiting":
        rep = os.path.join(OUT, "report.json")
        if not rest and not os.path.isfile(rep):
            print("Nothing saved yet. Run  desk photos  first, or give a result:  desk waiting RESULT.json")
            return 2
        return call("replydesk", (rest or [rep]) + own_args())
    if what == "check":
        rep = os.path.join(OUT, "report.json")
        if not rest:
            print("Give the Drafts file:  desk check \"Drafts 2026-12-22.txt\"")
            return 2
        if not os.path.isfile(rep):
            os.makedirs(OUT, exist_ok=True)
            rep = os.path.join(OUT, "empty.json")
            with io.open(rep, "w", encoding="utf-8") as f:
                f.write('{"chats": []}')
        return call("replydesk", [rep, "--drafts", rest[0]] + rest[1:] + own_args())
    if what == "own":
        d = re.sub(r"\D", "", " ".join(rest))
        if len(d) not in (10, 11):
            print("Your number: %s\nTo set it:  desk own 225-555-0100" % (load().get("own") or "not set"))
            return 0 if not rest else 2
        c = load()
        c["own"] = d[-10:]
        save(c)
        print("Saved on this phone only.")
        return 0
    if what == "test":
        return test()
    if what == "undo":
        return undo()
    if what == "remove":
        return remove(rest)
    print("I don't know \"%s\". Type  desk  to see the list." % a[0])
    return 2


def _quiet_main():
    """main(), but a reader that stops early (| head) is not an error."""
    for f in (sys.stdout, sys.stderr):
        try:
            f.reconfigure(errors="replace")     # a broken emoji prints as "?" instead of stopping everything
        except (AttributeError, ValueError):
            pass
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
