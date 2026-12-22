"""Joins the web page to ocr_plus.py. Runs in Pyodide, inside the page's own worker. Nothing here touches the network."""
import datetime
import json

import ocr_plus as o

job = {}


def begin():
    """A new batch."""
    job.clear()
    job.update(screens=[], odd=[], errors=[], skipped=[], prints=[], gen=None, name="", pics=[])


def _opts(name, head, modified):
    d, _ = o.shot_time("/none/" + name, head=bytes(head))
    if d is None and modified:
        d = datetime.datetime.fromisoformat(modified)
    return o.default_opts(shot=d, shot_iso=d.isoformat() if d else None)


def _open(im, name, opts, note=""):
    job.update(gen=o.read_steps(im, name, opts, "boxes"), name=name, note=note)
    return _pump(lambda: next(job["gen"]))


def _pump(step):
    """Runs until text needs reading. Returns [png, psm], or None when this picture is finished."""
    try:
        req = step()
        return [o.png_gray(*req["sheet"]), req["psm"]]
    except StopIteration as end:
        _done(end.value)
    except Exception as e:  # one bad picture never stops the rest
        job["errors"].append((job["name"], str(e) or e.__class__.__name__))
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
        if any(sum(abs(a - b) for a, b in zip(pr, q)) / len(pr) < 0.35 and max(abs(a - b) for a, b in zip(pr, q)) < 14 for q in job["prints"]):
            job["skipped"].append(name)
            return None
        job["prints"].append(pr)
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


def _done_as(name, s):
    job.update(name=name, note="read from plain text, so who said what is a guess")
    _done(s)


def fail(name, why):
    job["errors"].append((name, why))


def plan(grey, w, h):
    """Small grey frames of a recording, back to back -> which frames to read, as JSON."""
    b, n = bytes(grey), w * h
    if h <= w:
        return "sideways"
    return json.dumps(o.plan_frames([b[i:i + n] for i in range(0, len(b) - n + 1, n)], w, h))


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


def finish(settings):
    """Everything read so far -> JSON for the page."""
    c = json.loads(settings)
    now = datetime.datetime.fromisoformat(c["now"])
    opts = o.default_opts(my_number=c.get("my_number", ""), ignore=c.get("ignore", []))
    res, hist = o.wrap_up(job["screens"], job["errors"], job["skipped"], job["odd"], opts, now, c.get("history") or {})
    late = o.due([dict(i, nudged=0) for i in res["waiting"]], int(c.get("remind") or 3))
    return json.dumps({"result": o.slim(res), "history": hist, "report": o.report(res, job["errors"]),
                       "waiting": "\n".join(o.waiting_lines(res["waiting"])), "vcf": o.vcard(res), "ics": o.calendar(res), "csv": o.to_csv(res),
                       "timeline": "\n".join(o.timeline_lines(res)).strip(), "people": o.timelines(res), "late": len(late), "reminder": o.reminder_ics(late, now)})


def answered(history, name):
    """He answered her: takes her off the saved list."""
    h = json.loads(history)
    o.mark_done(h, name)
    return json.dumps(h)
