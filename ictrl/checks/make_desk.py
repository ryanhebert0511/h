#!/usr/bin/env python3
"""Writes all/paper/features.js: ictrl-ocr's own numbered list, for the website's command finder.
Then writes the fingerprint of every file of the website into all/sw.js. Run it after each change there."""
import hashlib
import json
import os
import re
import runpy

SITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
m = runpy.run_path(os.path.join(SITE, "ictrl_ocr.py"), run_name="x")
group, out = "", []
for line in m["FEATURES"].strip().splitlines():
    found = re.match(r"(\d+) (.*)", line)
    if found:
        out.append([int(found.group(1)), group, found.group(2)])
    else:
        group = line.capitalize()
with open(os.path.join(SITE, "all", "paper", "features.js"), "w", encoding="utf-8") as f:
    f.write("// Written by checks/make_desk.py from ictrl-ocr %s's own list: [number, group, what it does]\nexport const VERSION = %s;\nexport const FEATURES = [\n%s\n];\n"
            % (m["VERSION"], json.dumps(m["VERSION"]), ",\n".join("  " + json.dumps(x, ensure_ascii=False) for x in out)))
print("features.js: %d features" % len(out))

ALL = os.path.join(SITE, "all")
names = ["", "manifest.webmanifest"] + sorted("paper/" + n for n in os.listdir(os.path.join(ALL, "paper")) if re.search(r"\.(js|css)$", n)) + ["paper/icon-180.png", "paper/lib/archivo.woff2"]
marks = {n: hashlib.sha256(open(os.path.join(ALL, n or "index.html"), "rb").read()).hexdigest()[:16] for n in names}
version = hashlib.sha256(json.dumps(marks, sort_keys=True).encode()).hexdigest()[:12]
sw = os.path.join(ALL, "sw.js")
with open(sw, encoding="utf-8") as f:
    text = f.read()
text, n = re.subn(r"const FILES = \{.*?\}; const VERSION = \"\w*\";", lambda _: "const FILES = %s; const VERSION = %s;" % (json.dumps(marks), json.dumps(version)), text)
assert n == 1, "sw.js has no place for the fingerprints"
with open(sw, "w", encoding="utf-8") as f:
    f.write(text)
print("sw.js: %d files, version %s" % (len(marks), version))
