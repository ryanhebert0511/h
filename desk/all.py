#!/usr/bin/env python3
"""Installs or updates every public iPhone tool in one go, tests each one, and ends with one result.

    curl -fsSL https://raw.githubusercontent.com/ryanhebert0511/h/main/desk/all.py -o a.py
    python3 a.py

Two lines, one at a time: a-Shell has no && sign. For a-Shell, free on the App Store.
Each set comes from its own public page. One that fails never stops the others, and whatever you had before stays as it was. It only downloads; nothing on the phone is sent anywhere.
"""
import contextlib
import hashlib
import io
import json
import os
import re
import runpy
import ssl
import subprocess
import sys
import time
import urllib.request

VERSION = "1.2.0"
DESK = (os.environ.get("DESK_BASE") or "https://raw.githubusercontent.com/ryanhebert0511/h/main/desk").rstrip("/")
TOOLS = (os.environ.get("MYTOOLS_BASE") or "https://ryanhebert0511.github.io/h").rstrip("/")
SIRI = (os.environ.get("SIRI_BASE") or "https://rcheber76-siri-find.static.hf.space").rstrip("/")
DEALS = (os.environ.get("DEALS_BASE") or "https://dealdesk-install.khqg4xpthj.workers.dev").rstrip("/")


def say(text=""):
    try:
        print(text, flush=True)
    except BrokenPipeError:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")


def fetch(url, most=12 << 20):
    """One file, whole. Python first, then curl, which a-Shell always has."""
    why = ""
    for certs in (0, 1):
        try:
            ctx = ssl.create_default_context()
            if certs:
                import certifi
                ctx = ssl.create_default_context(cafile=certifi.where())
            req = urllib.request.Request(url, headers={"User-Agent": "desk-all/" + VERSION, "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=60, context=ctx if url.startswith("https") else None) as f:
                data = f.read(most + 1)
                size = f.headers.get("Content-Length") or ""
            if data and len(data) <= most and (not size.isdigit() or int(size) == len(data)):
                return data
            why = "it came incomplete"
        except Exception as e:
            why = " ".join(str(getattr(e, "reason", None) or e).split())[:90] or type(e).__name__
    tmp = os.path.join(HOME, "fetch.tmp")
    try:
        if subprocess.call(["curl", "-fsSL", "--connect-timeout", "20", "--max-time", "300", "-o", tmp, url], stderr=subprocess.DEVNULL) == 0 and os.path.getsize(tmp):
            with open(tmp, "rb") as f:
                return f.read()
    except (OSError, ValueError):
        pass
    finally:
        if os.path.isfile(tmp):
            os.remove(tmp)
    raise IOError("could not download it (%s)" % why)


def cwd():
    try:
        return os.getcwd()
    except OSError:                                        # the folder it was started in is gone
        return DOCS


def inside(data, words=()):
    """Run a downloaded Python file in this same Python, because a-Shell has only a few to give. (exit code, what it said)"""
    path = os.path.join(HOME, "part.py")
    with open(path, "wb") as f:
        f.write(data)
    page = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="replace", write_through=True)
    argv, stdin, where, mods, env, code = sys.argv, sys.stdin, cwd(), list(sys.path), dict(os.environ), 0
    try:
        os.chdir(DOCS)
        sys.argv, sys.stdin = [path] + list(words), io.StringIO("")
        with contextlib.redirect_stdout(page), contextlib.redirect_stderr(page):
            try:
                runpy.run_path(path, run_name="__main__")
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else 0 if e.code is None else 1
            except Exception as e:
                code = 1
                print("It stopped: %s: %s" % (type(e).__name__, " ".join(str(e).split())[:200]))
    finally:
        sys.argv, sys.stdin, sys.path[:] = argv, stdin, mods
        for k in set(os.environ) - set(env):
            del os.environ[k]
        os.environ.update(env)
        for m in ("desk", "ocrfix", "fbphones", "replydesk", "insight", "siri_find"):
            sys.modules.pop(m, None)
        os.chdir(where)
        if os.path.isfile(path):
            os.remove(path)
    try:
        return code, page.buffer.getvalue().decode("utf-8", "replace")
    except ValueError:
        return code, ""


def there(*parts):
    return os.path.isfile(os.path.join(DOCS, *parts))


def reply_desk():
    listed = json.loads(fetch(DESK + "/version.json").decode("utf-8"))
    data = fetch(DESK + "/install_desk.py")
    if hashlib.sha256(data).hexdigest() != listed["files"]["install_desk.py"]:
        raise IOError("the download does not match its fingerprint; if it was just updated, try again in ten minutes")
    code, said = inside(data, ["--to", DOCS])
    return code == 0 and there("replydesk", "desk.py") and "Done. Type:  desk" in said, listed.get("version", ""), said


def my_tools():
    data = fetch(TOOLS + "/mytools.py")
    os.makedirs(os.path.join(DOCS, "mytools"), exist_ok=True)
    keep = os.path.join(DOCS, "mytools", "mytools.py")
    with open(keep + ".new", "wb") as f:
        f.write(data)
    os.replace(keep + ".new", keep)
    code, said = inside(data, ["install"])
    return code == 0 and "3 of 3" in said, ", ".join(re.findall(r"OK, version ([\d.]+)", said)), said


def siri_find():
    data = b"".join(fetch("%s/install%d.txt" % (SIRI, n)) for n in (1, 2, 3))
    code, said = inside(data)
    m = re.search(rb"siri_find ([\d.]+)", data[:300])
    return code == 0 and there("siri_find.py") and "READY." in said, m.group(1).decode() if m else "", said


def deal_desk():
    code, said = inside(fetch(DEALS + "/i"))
    ok = code == 0 and there("dealdesk.py") and "Installed " in said and "Traceback" not in said
    return ok, "", said


def oprun():
    listed = json.loads(fetch(TOOLS + "/oprun/version.json").decode("utf-8"))
    data = fetch(TOOLS + "/oprun/oprun.py")
    if hashlib.sha256(data).hexdigest() != listed["sha256"]:
        raise IOError("the download does not match its fingerprint; if it was just updated, try again in ten minutes")
    code, said = inside(data, ["--selftest"])        # no key and no internet needed; the copy you had stays unless this passes
    if code or not re.search(r"Self-check: (\d+) of \1 passed", said):
        return False, listed["version"], said
    path = os.path.join(DOCS, "oprun.py")
    with open(path + ".new", "wb") as f:
        f.write(data)
    os.replace(path + ".new", path)
    return True, listed["version"], said


SETS = (("Reply Desk", "chats, drafts, numbers, scam check", "desk", reply_desk),
        ("Picture reader, OCR Plus, API key", "text in pictures, who is waiting, your Claude key", "ictrl-ocr last   and   ocrplus", my_tools),
        ("siri_find", "finds an old Siri talk", "siri --ask", siri_find),
        ("Deal Desk", "compares deals", "python3 dealdesk.py", deal_desk),
        ("oprun", "lends a key from 1Password to one script", "python3 oprun.py --test", oprun))


def scrub(text):
    text = re.sub(r"sk-ant-[\w-]+", "<key>", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<email>", text)
    return re.sub(r"\+?\(?\d[\d ().-]{7,}\d", "<number>", text)


def reasons(said, most=8):
    """The lines that say what went wrong: a PROBLEM line with the notes under it, or the last few lines when there is none."""
    rows, out = [x.rstrip() for x in scrub(said).splitlines() if x.strip()], []
    for i, x in enumerate(rows):
        if "PROBLEM" in x:
            out.append(x)
            for y in rows[i + 1:]:
                if not y.lstrip().startswith("|"):
                    break
                out.append(y)
    return out[:most] or rows[-most:]


def main():
    global DOCS, HOME
    args = sys.argv[1:]
    DOCS = os.path.abspath(args[args.index("--to") + 1]) if "--to" in args else os.path.join(os.path.expanduser("~"), "Documents")
    if not os.path.isdir(DOCS):
        say("Can't find %s. Run this in a-Shell." % DOCS)
        return 1
    HOME = os.path.join(DOCS, "replydesk", "out")
    os.makedirs(HOME, exist_ok=True)
    for where in {DOCS, cwd()}:                      # left behind by an older line that a-Shell read wrongly
        for stray in ("a.py&&python3", "i.py&&python3"):
            if os.path.isfile(os.path.join(where, stray)):
                os.remove(os.path.join(where, stray))
    say("Installing %d sets of tools. This takes a few minutes. Keep a-Shell open." % len(SETS))
    good, lines, log = 0, [], []
    for n, (name, what, how, get) in enumerate(SETS, 1):
        say("\n%d of %d  %s: %s" % (n, len(SETS), name, what))
        t = time.time()
        try:
            ok, version, said = get()
            why = "" if ok else "it is there, but its own check found a problem"
        except Exception as e:
            ok, version, said, why = False, "", "", str(e) or type(e).__name__
        took = max(1, round(time.time() - t))
        good += ok
        log.append("== %s, %d s: %s\n%s" % (name, took, why or "ok", scrub(said)))
        if ok:
            say("        OK%s, tested in %d s. Type:  %s" % (", version " + version if version else "", took, how))
        else:
            say("        PROBLEM: %s." % why)
            for x in reasons(said):
                say("        | " + x)
        lines.append("%s  %s%s" % ("OK      " if ok else "PROBLEM ", name, " " + version if version else ""))
    head = "DONE: %d of %d installed and tested." % (good, len(SETS))
    path = os.path.join(HOME, "all-install.txt")
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join([head] + lines + [""] + log) + "\n")
    except OSError:
        pass
    say("\n" + head)
    if good < len(SETS):
        say(("What says OK is ready to use. " if good else "") + "Run the install again for the rest.\nThe whole log: Files > a-Shell > %s" % os.path.relpath(path, DOCS))
    return 0 if good == len(SETS) else 1


if __name__ == "__main__":
    sys.exit(main())
