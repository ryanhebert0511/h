"""Joins the web page to ocr_plus.py. Runs in Pyodide, inside the page's own worker. Nothing here touches the network."""
import datetime
import json

import ocr_plus as o

job, lib, prints = {}, {}, {}      # the file being read; every file kept, as JSON text; the picture prints of the kept ones


def begin():
    """The next file."""
    job.clear()
    job.update(screens=[], odd=[], errors=[], skipped=[], print=None, gen=None, name="", pics=[], videos=[], mark=(0, 0, 0), small=None, reader=None)


def taken(label=""):
    """What the file just read gave, as JSON to keep, under the name it goes by here. A later visit hands it back with keep()."""
    d = {k: job[k] for k in ("screens", "odd", "errors", "skipped", "videos")}
    if label:
        for s in d["screens"] + d["videos"]:
            s["file"] = label
            for m in (s.get("messages") or []) + (s.get("rows") or []):
                m["file"] = label
    if job["print"] and job["screens"]:
        d["print"] = [round(x, 1) for x in job["print"]]
    begin()
    return json.dumps(d, default=lambda x: sorted(x) if isinstance(x, (set, frozenset)) else str(x))


def keep(rid, text):
    lib[rid] = text
    try:
        p = json.loads(text).get("print") if '"print"' in text else None
        if isinstance(p, list) and all(isinstance(x, (int, float)) for x in p):
            prints[rid] = p
    except (ValueError, AttributeError):         # damaged: finish() leaves it out and says so
        pass


def drop(rid):
    lib.pop(rid, None)
    prints.pop(rid, None)


def clear():
    """Nothing kept any more. The file being read, if any, is not touched."""
    lib.clear()
    prints.clear()


def _same(m):
    return (m.get("side"), m.get("ts") or "", " ".join(str(m.get("text") or "").split()))


def _who(s):
    return (_low(s.get("app")), s.get("key") or _low(s.get("name")), bool(s.get("group")))


def against(now):
    """The log or download just read, beside the ones kept before -> which one already holds all of it ("have"), or which ones it holds itself ("over").
    A newer copy takes the place of an older one, and brings along the older messages that only the older copy still had."""
    new = [s for s in job["screens"] if s.get("imported")]
    if not new or len(new) != len(job["screens"]):
        return "{}"
    since = (datetime.datetime.fromisoformat(now) - datetime.timedelta(days=o.KEEP_DAYS)).isoformat(timespec="minutes")
    mine = {}
    for s in new:
        mine.setdefault(_who(s), set()).update(_same(m) for m in s["messages"])
    count, over = sum(len(v) for v in mine.values()), []
    for rid in sorted(lib):
        if '"imported": true' not in lib[rid]:
            continue
        try:
            old = [s for s in json.loads(lib[rid])["screens"] if s.get("imported")]
            theirs = {}
            for s in old:
                theirs.setdefault(_who(s), set()).update(_same(m) for m in s["messages"])
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if not theirs or not set(theirs) & set(mine):
            continue
        if all(v <= theirs.get(k, set()) for k, v in mine.items()):
            if count < sum(len(v) for v in theirs.values()) or set(mine) == set(theirs):
                return json.dumps({"have": rid})
        if all(m in mine.get(k, ()) or m[1] and m[1] < since for k, v in theirs.items() for m in v):       # only messages too old for a new download are missing
            over.append(rid)
            for s in old:
                extra = [m for m in s["messages"] if _same(m) not in mine.get(_who(s), ())]
                if not extra:
                    continue
                home = next((x for x in new if _who(x) == _who(s)), None)
                if home is None:
                    home = dict(s, messages=[])
                    new.append(home)
                    job["screens"].append(home)
                home["messages"] = sorted(extra + home["messages"], key=lambda m: m.get("ts") or "")
                for n, m in enumerate(home["messages"]):
                    m["index"] = n
                mine.setdefault(_who(s), set()).update(_same(m) for m in extra)
    return json.dumps({"over": over})


def _opts(name, head, modified):
    d, _ = o.shot_time("/none/" + name, head=bytes(head))
    if d is None and modified:
        d = datetime.datetime.fromisoformat(modified)
    return o.default_opts(shot=d, shot_iso=d.isoformat() if d else None)


def _open(im, name, opts, note=""):
    job.update(gen=o.read_steps(im, name, opts, "boxes"), end=_done, name=name, note=note)
    return _pump(lambda: next(job["gen"]))


def _pump(step):
    """Runs until text needs reading. Returns [png, psm], or None when this picture is finished."""
    try:
        req = step()
        return [o.png_gray(*req["sheet"]), req["psm"]]
    except StopIteration as end:
        job["end"](end.value)
    except Exception as e:  # one bad picture never stops the rest
        bad = (job["name"], str(e) or e.__class__.__name__)
        if bad not in job["errors"]:
            job["errors"].append(bad)
    return None


def _done(s):
    name = job["name"]
    if s is None or o.looks_empty(s):
        job["odd"].append({"file": name, "why": "no chat bubbles or inbox rows in this picture"})
        return
    why = o.private_kind(" ".join([m["text"] for m in s.get("messages", [])] + [r["preview"] for r in s.get("rows", [])]))
    if why:
        job["odd"].append({"file": name, "why": "skipped on purpose: this looks like %s, so nothing from it was kept" % why})
        return
    if job.get("note"):
        s["notes"].append(job["note"])
    s["engine"] = "tesseract"
    job["screens"].append(s)


def start(rgb, w, h, name, head, modified):
    try:
        im = o.Pix(w, h, bytes(rgb))
        if h < w:
            job["odd"].append({"file": name, "why": "this picture is sideways or not a phone screenshot"})
            return None
        pr = o.small_print(im)
        if any(sum(abs(a - b) for a, b in zip(pr, q)) / len(pr) < 0.35 and max(abs(a - b) for a, b in zip(pr, q)) < 14 for q in prints.values()):
            job["skipped"].append(name)
            return None
        job["print"] = list(pr)
        return _open(im, name, _opts(name, head, modified))
    except Exception as e:
        job["errors"].append((name, str(e) or e.__class__.__name__))
        return None


def feed(tsv):
    return _pump(lambda: job["gen"].send(o.read_tsv(tsv)))


def text(t, modified):
    """Writing another reader already took off a screenshot, handed over by a Shortcut or the clipboard."""
    d = datetime.datetime.fromisoformat(modified)
    name = "pasted text"
    try:
        _done_as(name, o.read_screen(name, text=t[:200000], opts=o.default_opts(shot=d, shot_iso=d.isoformat())))
    except o.NotAChat as e:
        job["odd"].append({"file": name, "why": str(e)})
    except Exception as e:
        job["errors"].append((name, str(e) or e.__class__.__name__))


def source(path, name, number, modified):
    """A Facebook download, Messenger's encrypted chats or a message log. It is opened where it lies, and pictures inside are never touched."""
    try:
        got = o.read_source(path, o.default_opts(my_number=number, now=datetime.datetime.fromisoformat(modified), lost=job["errors"]))
        for s in got:
            s["file"] = name
        job["screens"] += got
        if not got:
            job["odd"].append({"file": name, "why": "no messages from the last %d days in it" % o.KEEP_DAYS})
        return str(len(got))
    except Exception as e:
        job["errors"].append((name, str(e) or e.__class__.__name__))
    return "0"


def _done_as(name, s):
    job.update(name=name, note="read from plain text, so who said what is a guess")
    _done(s)


def note(name, why):
    job["odd"].append({"file": name, "why": why})


def video():
    """The next frames belong to a new video."""
    job.update(mark=(len(job["screens"]), len(job["odd"]), len(job["errors"])), small=None, reader=None, pics=[])


def plan(grey, w, h):
    """Small grey frames of an upright recording, six a second, back to back -> which frames to read as chat screens, as JSON."""
    b, n = bytes(grey), w * h
    job["small"] = (b, w, h)
    return json.dumps(o.plan_frames([b[i:i + n] for i in range(0, len(b) - n + 1, n)], w, h))


def chats(peek=0):
    """Did the last video turn out to be a chat or an inbox? If not, what was said about it is dropped: its words are read instead."""
    a, b, c = job["mark"]
    if len(job["screens"]) > a:
        return "yes"
    if peek:
        return ""
    del job["odd"][b:], job["errors"][c:]
    return ""


def scenes(grey, w, h, gap):
    """Small grey frames, `gap` seconds apart (empty: the ones sent to plan, every third) -> the frames whose words to read, as JSON."""
    if not len(grey):
        b, w, h = job["small"]
        n, step = w * h, 3
    else:
        b, n, step = bytes(grey), w * h, 1
    job.update(small=None, reader=o.FrameReader("boxes"))
    picks, found = o.pick_scenes([b[i:i + n] for i in range(0, len(b) - n + 1, n * step)], w, h, gap)
    return json.dumps({"picks": picks, "found": found})


def frame(rgb, w, h, t, end, name):
    """One full-size frame of a video that is not a chat."""
    im = o.Pix(w, h, bytes(rgb))
    job.update(gen=job["reader"].steps(im, t, end), end=lambda lines: None, name=name)
    return _pump(lambda: next(job["gen"]))


def words(name, seconds, found, note):
    """The video is finished."""
    v = o.video_result(name, seconds, job["reader"], found, note)
    job["reader"] = None
    if v["lines"]:
        job["videos"].append(v)
        return "yes"
    if not any(f == name for f, _ in job["errors"]):
        job["odd"].append({"file": name, "why": "; ".join(["no words were found in this video"] + v["notes"])})
    return ""


def add_frame(rgb, w, h):
    job["pics"].append(o.Pix(w, h, bytes(rgb)))


def join(offsets, name, modified):
    """The full-size frames sent with add_frame -> one tall picture, then read it."""
    pics, job["pics"] = job["pics"], []
    offs = json.loads(offsets)
    try:
        tall = o.join_frames(pics, offs) if len(pics) > 1 else pics[0]
        return _open(tall or pics[-1], name, _opts(name, b"", modified), "read from a screen recording (%d frames joined)" % len(pics))
    except Exception as e:
        job["errors"].append((name, str(e) or e.__class__.__name__))
        return None


def _low(x):
    return str(x or "").strip().lower()


def _fix(screens, fixes, number, now):
    """What he put right by hand, in the order he did it: a name, who said a line, its words, or a line that should go."""
    for f in fixes:
        app, name, do = _low(f.get("app")), _low(f.get("name")), f.get("do")
        for s in screens:
            if _low(s.get("app")) != app and s["type"] == "chat":
                continue
            if s["type"] != "chat":
                for r in s["rows"] if do == "rename" else ():
                    if _low(r.get("name")) == name and _low(r.get("app") or s.get("app")) == app:
                        r.update(name=f["to"], hidden_name=False, name_missing=False)
                continue
            if _low(s["name"] or "Unknown") != name:
                continue
            if do == "rename":
                s["name"] = f["to"]
                continue
            stay = []
            for m in s["messages"]:
                if m["text"] == f.get("was") and m["side"] == f.get("side") and (not f.get("ts") or m["ts"] == f["ts"]):
                    if do == "drop":
                        continue
                    m["needs_review"] = False
                    if do == "side":
                        m["side"] = f["to"]
                    elif do == "text":
                        m.update(text=f["to"], raw=f["to"], kind="text", flags=[])
                        m.pop("event", None)
                        o.annotate(m, number, o.when_dt(m["ts"]) or now)
                stay.append(m)
            s["messages"] = stay


def _name_all(res):
    """A name to show and a lasting key for everyone. The program numbers two people of one name; here a number is only shown when they are in the same app."""
    seen, info = {}, {}
    for c in res["chats"]:
        k = "%s|%s" % (_low(c["app"]), _low(c["name"]))
        n = seen[k] = seen.get(k, 0) + 1
        c["show"] = c["name"] if n == 1 else "%s %d" % (c["name"], n)
        c["pk"] = k if n == 1 else "%s|%s" % (k, c.get("key") or n)
        info[(c["app"], c["label"])] = c
    for r in res["inbox"]:
        who = r["person"] or r["label"]
        c = info.get((r["app"], who))
        r["show"], r["pk"] = (c["show"], c["pk"]) if c else (who, "%s|%s" % (_low(r["app"]), _low(who)))
    for part in ("waiting", "quiet", "alone", "news"):
        for i in res[part]:
            c = info.get((i["app"], i["name"]))
            i["show"], i["pk"] = (c["show"], c["pk"]) if c else (i["name"], "%s|%s" % (_low(i["app"]), _low(i["name"])))


def _people(res, aliases):
    """One entry for each person: the chats and inbox rows that are theirs, in every app."""
    chats = res["chats"]
    at = {id(c): i for i, c in enumerate(chats)}
    out, home = [], {}

    def new(name):
        out.append({"name": name, "chats": [], "rows": [], "numbers": [], "apps": [], "keys": []})
        return out[-1]
    for g in o.same_people([c for c in chats if not c.get("group")], aliases):
        nums, p = {}, new(g[0]["show"])
        for c in g:
            for n in c["numbers"]:
                nums.setdefault(n["e164"], n)
            if c.get("number") and c["number"] not in nums:
                d = o.digits_only(c["number"])[-10:]
                nums[c["number"]] = dict({"e164": c["number"], "pretty": "%s-%s-%s" % (d[:3], d[3:6], d[6:]) if len(d) == 10 else c["number"], "check": False}, **o.phone_facts(c["number"]))
            home[c["pk"]] = p
        p.update(chats=[at[id(c)] for c in g], numbers=list(nums.values()))
    for i, r in enumerate(res["inbox"]):
        if not r["person"] and (r["hidden_name"] or r["name_missing"] or r.get("assistant") or r.get("group")):
            continue
        if r["pk"] not in home:
            home[r["pk"]] = new(r["show"])
        home[r["pk"]]["rows"].append(i)
    for i in res["waiting"] + res["quiet"] + res["alone"]:          # someone kept from version 3 has no chat here
        if i["pk"] not in home:
            home[i["pk"]] = new(i["show"])
            home[i["pk"]].update(apps=[i["app"]], keys=[i["pk"]])
    for p in out:
        for x in [chats[i] for i in p["chats"]] + [res["inbox"][i] for i in p["rows"]]:
            if x["app"] not in p["apps"]:
                p["apps"].append(x["app"])
            if x["pk"] not in p["keys"]:
                p["keys"].append(x["pk"])
        p["keys"] += ["tel:" + n["e164"] for n in p["numbers"]]
    return out


def _parts(text):
    """One kept file, opened. Raises when what was kept of it is damaged."""
    d = json.loads(text)
    screens, videos = d["screens"], d.get("videos") or []
    for s in screens:
        if s["type"] not in ("chat", "inbox"):
            raise ValueError("an unknown kind of screen")
        k = "messages" if s["type"] == "chat" else "rows"
        s[k] = s.get(k) or []
        if not all(isinstance(m, dict) for m in s[k]):
            raise ValueError("a line that is not one")
    if not all(isinstance(v, dict) and isinstance(v.get("lines"), list) for v in videos):
        raise ValueError("a video without its words")
    return screens, videos, d.get("odd") or [], [tuple(e) for e in d.get("errors") or []], d.get("skipped") or []


def finish(settings):
    """Every file kept -> JSON for the page. A damaged file is left out and named in "bad", so one of them never hides the rest."""
    c, bad = json.loads(settings), []
    good = []
    for rid in sorted(lib):                     # the same order on every visit, however the files came in
        try:
            _parts(lib[rid])
            good.append(rid)
        except (ValueError, KeyError, TypeError, AttributeError):
            bad.append(rid)
    try:
        out = _finish(c, good)
    except Exception:
        worse = []
        for rid in good:
            try:
                _finish(c, [rid])
            except Exception:
                worse.append(rid)
        if not worse:                           # none of them is to blame alone
            raise
        bad += worse
        out = _finish(c, [r for r in good if r not in worse])
    return json.dumps(dict(out, bad=bad))


def _finish(c, ids):
    now = datetime.datetime.fromisoformat(c["now"])
    number, aliases = c.get("my_number", ""), {k: v for k, v in (c.get("aliases") or {}).items() if isinstance(v, list)}
    opts = o.default_opts(my_number=number, ignore=c.get("ignore", []), my_names=c.get("my_names", []), usernames=c.get("usernames") or {})
    screens, videos, odd, errors, skipped, src = [], [], [], [], [], []
    for rid in ids:
        a, v, x, e, k = _parts(lib[rid])
        screens += a
        videos += v
        src += [rid] * len(v)
        odd += x
        errors += e
        skipped += k
    last = ""
    for s in screens:                       # an older screenshot added later still goes before the newer ones
        last = s["_at"] = s.get("shot") or last
    screens.sort(key=lambda s: s.pop("_at"))
    _fix(screens, c.get("fixes") or [], number, now)
    old = c.get("carried") or []
    res, _ = o.wrap_up(o.join_sources(screens), errors, skipped, odd, opts, now, {"people": old} if old else None)
    res["videos"] = videos
    names = {str(k).lower(): v for k, v in (c.get("usernames") or {}).items()}
    for i in res["waiting"]:
        i["links"] = [list(x) for x in o.tap_links(i["app"], i.get("number", ""), names.get(_low(i["name"]), ""))]
    for x in res["chats"]:
        x["links"] = [] if x["stop"] or x.get("group") else [list(y) for y in o.tap_links(x["app"], x.get("number") or (x["numbers"][0]["e164"] if x["numbers"] else ""), names.get(_low(x["name"]), ""))]
    _name_all(res)
    people = _people(res, aliases)
    gone = set(c.get("done") or [])
    left = [i for i in res["waiting"] if "%s|%s" % (i["pk"], i["last"]) not in gone]
    late = o.due([dict(i, nudged=0) for i in left], int(c.get("remind") or 3))
    out = dict(res, waiting=left)
    return {"result": o.slim(res), "people": people, "report": o.report(out, errors), "waiting": "\n".join(o.waiting_lines(left)), "vcf": o.vcard(res), "ics": o.calendar(res),
                       "csv": o.to_csv(out), "timeline": "\n".join(o.timeline_lines(res, aliases)).strip(), "late": len(late), "reminder": o.reminder_ics(late, now),
                       "clips": [{"from": rid, "words": o.video_words(v), "srt": o.video_srt(v), "clocks": [o.clock(x["t"]) for x in v["lines"]]} for v, rid in zip(videos, src)]}


# ---------------------------------------------------------------- the small tools

def check_line(text, app, now):
    """One message, looked at the way the reader looks at every message."""
    t = text.strip()[:4000]
    says = o.app_line(t, app) if len(t) <= 400 else None
    m = o.make_msg(o.HER, [{"raw": t, "clean": t, "conf": -1, "flags": set()}], "check", 0, now[:16])
    m["kind"], m["event"] = "text", None
    o.annotate(m, "", datetime.datetime.fromisoformat(now))
    return json.dumps({"app": says, "phones": m["phones"], "questions": m["questions"], "plans": m["plans"], "days": m["days"], "scam": m["scam"], "why": m["scam_why"], "level": o.scam_level(m["scam"]),
                       "stop": m["stop"], "coming": m["number_coming"], "links": m["links"], "emails": m["emails"], "money": m["money"], "handles": m["handles"], "towns": m["towns"], "name": m["said_name"],
                       "text": m["text"], "apps": m["apps"]}, default=str)


def numbers(text, mine):
    """Every phone number in some words, and what its area code says."""
    t = text.strip()
    if len(o.digits_only(t)) == 3 and len(t) < 8:
        a = o.digits_only(t)
        return json.dumps([{"e164": "", "pretty": a, "area": o.AREA.get(a, ""), "toll_free": a in o.TOLL_FREE, "check": False, "ext": ""}])
    return json.dumps([dict({"e164": a, "pretty": b, "check": c}, **o.phone_facts(a, t)) for a, b, c in o.find_phones(t, mine)])


_doc = {}


def paper(lines, join):
    """The lines of a letter, bill or photo of a page -> tidied, with everything worth finding in them."""
    if not _doc:
        code = o.zlib.decompress(o.base64.b85decode(o.DOC_B85)).decode("utf-8")
        _doc.update(__name__="ocrplus_doc", __file__="/none/ictrl_ocr.py")
        exec(compile(code, "ictrl_ocr.py", "exec"), _doc)
    opts = _doc["parsed"](["x", "--everything", "--fix-links", "--fix-numbers", "--straight"] + (["--join"] if join else []))
    got = _doc["cleaned"]([str(x) for x in json.loads(lines)], opts)
    out = {}
    for f in _doc["finds"](got, [n for n, _ in _doc["FINDERS"]], opts):
        v = str(f.get("value"))
        if v not in [x["value"] for x in out.setdefault(f["kind"], [])]:
            out[f["kind"]].append({k: str(w) for k, w in f.items() if k != "kind" and w is not None})
    hide = _doc["redacted"](got)
    return json.dumps({"lines": got, "found": out, "hidden": hide}, default=str)


def word_file(path):
    """The words of a Word file, one paragraph a line."""
    import re
    import zipfile
    from html import unescape
    with zipfile.ZipFile(path) as z:
        x = z.read("word/document.xml").decode("utf-8", "replace")
    x = re.sub(r"</w:tc>(?=\s*<w:tc)|<w:tab ?/>", "<w:t>\t</w:t>", re.sub(r"<w:(?:br|cr)[^>]*/>", "<w:t>\n</w:t>", x))
    rows = ["".join(re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>", p)) for p in re.split(r"</w:p>(?!<w:t>\t)", x)]
    return json.dumps([unescape(y).rstrip() for p in rows for y in p.split("\n") if y.strip()])


def self_check():
    """The program's own test, run right here."""
    import contextlib
    import io
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = o.selftest(verbose=True)
    return json.dumps({"code": code if isinstance(code, int) else 0 if code else 1, "said": out.getvalue()[-200000:]})
