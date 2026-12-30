#!/usr/bin/env python3
"""Builds the OCR Plus web page for the website from the files in this folder.

  python3 ocr/web/build.py PUBLISHED OUT

PUBLISHED is the ocr/ folder as the website has it now (branch gh-pages). The readers, fonts and
icons are taken from there, because they are too big to keep twice; to renew one of those, put it
there first. OUT is a new folder: the whole ocr/ folder, ready to replace the published one.
Nothing is changed in place.

Every app file is named with ?v= and a build number made from the files themselves, so a phone
that has the page saved fetches the new set as soon as one letter in it differs. The big library
files keep their own number until one of them changes, so a small update stays a small download.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OCR = os.path.dirname(HERE)
TOP = ["app.css", "check.mp4", "reader.js", "web.py", "index.html", "sw.js"]          # from this folder
FROM_OCR = ["ocr_plus.py", "version.json", "install.sh"]                              # from the folder above
SHELL = ["./", "app.css", "franklin.woff2", "check.mp4", "reader.js", "web.py", "ocr_plus.py", "features.txt",
         "entries.txt", "manifest.webmanifest", "icon-180.png", "icon-192.png"]        # what a phone keeps, before app/*.js
LIBS = ("lib", "pdf", "voice")
KNOWN = {"a52f83e45e0d": "b136eac13259"}        # the number the big files got before this builder, and what they are


def stop(why):
    sys.exit("Not built: " + why)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def says(*words):
    """What ocr_plus.py prints for these words."""
    r = subprocess.run([sys.executable, os.path.join(OCR, "ocr_plus.py"), *words], capture_output=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8"))
    if r.returncode or not r.stdout.strip():
        stop("ocr_plus.py %s failed: %s" % (" ".join(words), r.stderr.decode("utf-8", "replace")[-300:]))
    return r.stdout.decode("utf-8").replace("\r\n", "\n")


def digest(pairs):
    h = hashlib.sha256()
    for name, data in pairs:
        h.update(("%s %d\n" % (name, len(data))).encode() + data)
    return h.hexdigest()[:12]


def library(folder, kept):
    """The number for the big files: the one phones already have, unless a file in there changed."""
    now = digest((os.path.relpath(p, folder).replace(os.sep, "/"), read(p)) for p in sorted(os.path.join(at, n) for d in LIBS for at, _, names in os.walk(os.path.join(folder, d)) for n in names))
    return kept if KNOWN.get(kept, kept) == now else now


def build(published, out, number=""):
    if os.path.exists(out):
        stop("%s is already there" % out)
    worker = os.path.join(published, "sw.js")
    kept = re.search(r'"ocrplus-lib-([\w-]+)"', read(worker).decode("utf-8")) if os.path.isfile(worker) else None
    if not kept:
        stop("%s doesn't look like the published ocr/ folder" % published)
    program = read(os.path.join(OCR, "ocr_plus.py"))
    version = json.loads(read(os.path.join(OCR, "version.json")))
    if hashlib.sha256(program).hexdigest() != version["sha256"] or ('\nVERSION = "%s"\n' % version["version"]).encode() not in program:
        stop("version.json doesn't belong to this ocr_plus.py")
    scripts = sorted(n for n in os.listdir(os.path.join(HERE, "app")) if n.endswith(".js"))
    files = {n: read(os.path.join(HERE, n)) for n in TOP}
    files.update({"app/" + n: read(os.path.join(HERE, "app", n)) for n in scripts})
    files.update({n: read(os.path.join(OCR, n)) for n in FROM_OCR})
    files["features.txt"] = "".join(re.sub(r"^ *\d+\. ", "", line) + "\n" for line in says("--list").splitlines()).encode("utf-8")
    files["entries.txt"] = says("--entries").encode("utf-8")
    credits = read(os.path.join(OCR, "NOTICES.txt"))
    if not read(os.path.join(published, "NOTICES.txt")).startswith(credits):
        stop("the credits in NOTICES.txt changed: add the licence texts to the new ones by hand first")
    number = number or digest(sorted(files.items()))
    fill = {"@@BUILD@@": number, "@@VERSION@@": version["version"], "@@LIB@@": library(published, kept.group(1)), "@@FILES@@": json.dumps(SHELL + ["app/" + n for n in scripts])}
    for name in files:
        if not name.endswith((".js", ".html")):
            continue
        text = files[name].decode("utf-8")
        if name.startswith("app/"):
            text = re.sub(r'(\bfrom |\bimport |\bimport\()"(\./[\w-]+\.js)"', r'\1"\2?v=%s"' % number, text)
        for mark, value in fill.items():
            text = text.replace(mark, value)
        if "@@" in text:
            stop("%s still has an unfilled @@ mark" % name)
        files[name] = text.encode("utf-8")
    shutil.copytree(published, out, ignore=lambda at, names: [n for n in names if os.path.samefile(at, published) and n == "app"])
    os.makedirs(os.path.join(out, "app"))
    for name, data in files.items():
        with open(os.path.join(out, *name.split("/")), "wb") as f:
            f.write(data)
    missing = [n for n in SHELL[1:] + ["app/" + n for n in scripts] if not os.path.isfile(os.path.join(out, *n.split("/")))]
    if missing:
        stop("the page would ask for files that aren't there: " + ", ".join(missing))
    return version["version"], number


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__.strip())
    print("OCR Plus %s built, number %s" % build(*sys.argv[1:]))
